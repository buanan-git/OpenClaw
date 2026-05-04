#!/usr/bin/env python3
"""
pre_validate.py — CC4DEV 提交前快速验证脚本

在提交 code_ready 给 cc4qa 前运行，在 ~3s 内捕获基础性问题：
  1. 语法检查 (py_compile)
  2. import 路径验证
  3. AST 扫描 — await get_response_length() 等关键函数的 None guard 完整性
  4. git diff 感知 — 只分析有改动的函数，降低误报

用法:
    python scripts/pre_validate.py                          # 分析整个目标文件
    python scripts/pre_validate.py --diff-only              # 只分析 git diff 涉及的函数
    python scripts/pre_validate.py --file libs/tokenless/llmchat_final.py  # 指定文件
    python scripts/pre_validate.py --check-func is_generating get_response_length  # 指定函数
    python scripts/pre_validate.py --json                   # JSON 输出（供其他工具消费）

返回值:
    0 = 全部通过
    1 = 有错误
    2 = 有警告（建议检查）
"""

import ast
import json
import os
import py_compile
import re
import subprocess
import sys
import tempfile
import textwrap
import traceback

# ── 配置 ──────────────────────────────────────────────────
DEFAULT_FILE = "libs/tokenless/llmchat_final.py"
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIBS_DIR = os.path.join(PROJECT_ROOT, "libs")

# 关键函数 —— 其返回值可能为 None，调用点需要 None guard
# 每项: (func_name, reason, guard_pattern)
CRITICAL_FUNCTIONS = [
    ("get_response_length", "页面导航时返回 None", "is None"),
    ("is_generating",       "超时时返回 None（asyncio.TimeoutError 捕获）", "is None"),
]

# 不需要 None guard 的调用模式（白名单）
GUARD_WHITELIST_PATTERNS = [
    # 直接 return 该值 —— None 会向上传播
    "return ",
    # 赋值给变量后立即 return
    # 在 except 块中调用（导航异常本身已被捕获）
    "except",
    # 作为日志/调试参数
    "dprint(",
    "print(",
    "iprint(",
    # 作为 f-string 参数
    'f"',
    # 比较操作（==, !=, <, > 等）— 需要前置 is None 检查
]


# ── 工具函数 ──────────────────────────────────────────────

def color(s, code):
    """终端着色"""
    if sys.stdout.isatty():
        return f"\033[{code}m{s}\033[0m"
    return s

def red(s):
    return color(s, "31")

def green(s):
    return color(s, "32")

def yellow(s):
    return color(s, "33")

def blue(s):
    return color(s, "34")

def dim(s):
    return color(s, "2")


# ── 检查 1: 语法检查 ─────────────────────────────────────

def check_syntax(filepath):
    """py_compile 语法检查"""
    try:
        py_compile.compile(filepath, doraise=True)
        return {"status": "pass", "msg": "语法检查通过"}
    except py_compile.PyCompileError as e:
        return {"status": "fail", "msg": str(e)}


# ── 检查 2: Import 路径验证 ──────────────────────────────

def check_imports(filepath):
    """尝试解析 import，报告缺失模块"""
    issues = []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            source = f.read()
        tree = ast.parse(source)

        # 收集所有 import
        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imports.append(node.module)

        # 去重后尝试导入
        tested = set()
        for mod in imports:
            # 跳过标准库和已知三方包
            top = mod.split(".")[0]
            if top in ("sys", "os", "json", "re", "time", "math", "random",
                       "asyncio", "pathlib", "functools", "collections",
                       "datetime", "typing", "itertools", "inspect",
                       "traceback", "copy", "textwrap", "ast",
                       "py_compile"):
                continue
            if mod in tested:
                continue
            tested.add(mod)
            try:
                __import__(mod)
            except ImportError:
                issues.append(f"import {mod} — 未找到")

    except SyntaxError as e:
        return [f"语法错误导致 import 分析中断: {e}"]

    return issues


# ── 检查 3: AST None Guard 扫描 ──────────────────────────

def get_changed_functions(filepath):
    """通过 git diff 获取有改动的函数名列表"""
    try:
        result = subprocess.run(
            ["git", "diff", "HEAD", "--", filepath],
            capture_output=True, text=True, cwd=PROJECT_ROOT, timeout=10
        )
        diff = result.stdout
    except Exception:
        return None  # 无法获取 diff，分析全部

    if not diff.strip():
        return []  # 无改动

    # 解析 diff 中的函数名
    changed_funcs = set()
    # 用 AST 解析当前文件，通过行号映射
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            source = f.read()
        tree = ast.parse(source)

        # 收集 diff 中修改的行号
        changed_lines = set()
        for line in diff.splitlines():
            if line.startswith("@@"):
                parts = line.split()
                if len(parts) >= 2:
                    # @@ -start,count +start,count @@
                    new_info = parts[1].lstrip("+")
                    try:
                        start = int(new_info.split(",")[0])
                        changed_lines.add(start)
                    except ValueError:
                        pass

        # 行号 → 函数名映射
        func_defs = {}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for lineno in changed_lines:
                    if node.lineno <= lineno <= (node.end_lineno or node.lineno):
                        func_defs[node.lineno] = node.name

        changed_funcs = set(func_defs.values())
    except Exception:
        return None

    return list(changed_funcs)


def find_call_sites(tree, source, func_names):
    """
    在 AST 中查找指定函数的所有 await 调用点。
    返回: [(lineno, func_name, col_offset, caller_func, snippet)]
    """
    source_lines = source.splitlines()
    sites = []
    # 构建函数定义范围映射
    func_map = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            func_map[node.lineno] = node.name
            # 也在所有子节点中标记
            for child in ast.walk(node):
                if child is node:
                    continue
                # 不覆盖已有映射
                if hasattr(child, 'lineno') and child.lineno not in func_map:
                    pass  # 后续用最近包围函数

    # 用更精确的包围函数查找
    def get_enclosing_func(lineno, root=tree):
        best_name = "<module>"
        best_end = float('inf')
        for node in ast.walk(root):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.lineno <= lineno <= (node.end_lineno or node.lineno):
                    if (node.end_lineno or node.lineno) < best_end:
                        best_name = node.name
                        best_end = node.end_lineno or node.lineno
        return best_name

    for node in ast.walk(tree):
        if isinstance(node, ast.Await):
            if isinstance(node.value, ast.Call):
                call = node.value
                func = call.func
                # 直接调用: await func_name()
                if isinstance(func, ast.Name) and func.id in func_names:
                    lineno = node.lineno
                    caller = get_enclosing_func(lineno)
                    # 获取源码片段（从 source_lines）
                    snippet = ""
                    if 0 <= lineno - 1 < len(source_lines):
                        snippet = source_lines[lineno - 1].strip()[:120]
                    sites.append({
                        "lineno": lineno,
                        "func": func.id,
                        "caller": caller,
                        "snippet": snippet,
                        "col_offset": node.col_offset,
                    })

    return sites


def has_none_guard(node, target_func_name, source_lines):
    """
    检查给定的 await 调用点是否有 None guard。
    node.lineno 是 1-based, source_lines 是 0-based。
    """
    lineno = node.lineno  # 1-based
    idx = lineno - 1       # 0-based

    # 情况1: return await func() — None 向上传播，安全
    if idx >= 0:
        cur = source_lines[idx].strip()
        if cur.startswith("return "):
            return True

    # 情况2: 扫描前面几行找 try:（最近包围的 try）
    # 说明在 try 块内，异常会被捕获
    try_depth = 0
    for i in range(idx - 1, max(-1, idx - 30), -1):
        line = source_lines[i].strip() if i >= 0 else ""
        if line.startswith("try:"):
            try_depth += 1
            break
        elif line.startswith(("except", "finally")):
            break
        elif line.startswith(("def ", "async def ", "class ")):
            break
    if try_depth > 0:
        return True

    # 情况3: 查找赋值变量 + 后续 guard
    # 当前行可能形如:   X = await func()
    # 或前一行:         X = await \\
    #                    func()
    assignment_var = None
    if idx >= 0:
        cur = source_lines[idx].strip()
        if "await" in cur and "=" in cur:
            # X = await func()
            parts = cur.split("= await", 1)
            assignment_var = parts[0].strip()
        elif cur == "await" or cur.startswith("await"):
            # 多行: X = \\n    await func()
            # 或前一行有赋值
            if idx > 0:
                prev = source_lines[idx - 1].strip()
                if "=" in prev and "await" not in prev.split("=")[0]:
                    assignment_var = prev.split("=")[0].strip()

    if assignment_var:
        # 检查后续行是否有 guard
        for j in range(1, min(8, len(source_lines) - idx)):
            check_line = source_lines[idx + j].strip()
            # if X is None: 出现即视为有 guard（无论 body 内是什么）
            if check_line.startswith(f"if {assignment_var} is None") or \
               check_line.startswith(f"if {assignment_var} is None:"):
                return True
            # if X is not None: ...
            if check_line.startswith(f"if {assignment_var} is not None"):
                return True
            # 情况5: truthiness guard — if X: / if not X: / elif X: / while X:
            # 适用于 is_generating() 这类返回 str/False/None 的函数
            if check_line.startswith(f"if {assignment_var} ") or \
               check_line.startswith(f"if not {assignment_var}") or \
               check_line.startswith(f"elif {assignment_var} ") or \
               check_line.startswith(f"elif not {assignment_var}") or \
               check_line.startswith(f"while {assignment_var} "):
                return True
            # 遇到新的 if/while/for/except 块开始，停止检查
            if check_line.startswith(("if ", "elif ", "while ", "for ")):
                if assignment_var not in check_line:
                    break

    # 情况4: 直接检查源码中 "is None" 出现在同一行或下一行
    if idx >= 0:
        combined = "\n".join(source_lines[idx:min(idx + 4, len(source_lines))])
        # 匹配类似: if current_length is None: continue
        if re.search(r'\bif\s+\S+\s+is\s+None\s*:\s*(continue|break|return|pass)', combined):
            return True
        if re.search(r'\bif\s+\S+\s+is\s+not\s+None\b', combined):
            return True

    return False


def scan_none_guards(filepath, func_names=None, diff_only=False):
    """
    扫描关键函数的 None guard 完整性。

    返回: {
        "status": "pass" | "warn" | "fail",
        "unguarded": [ ... ],  # 无 guard 的调用点
        "guarded": [ ... ],    # 有 guard 的调用点
        "total": int,
        "protected": int,
    }
    """
    with open(filepath, "r", encoding="utf-8") as f:
        source = f.read()
    source_lines = source.splitlines()
    tree = ast.parse(source)

    # 确定要检查的函数
    target_funcs = func_names or [f[0] for f in CRITICAL_FUNCTIONS]

    call_sites = find_call_sites(tree, source, target_funcs)

    # 如果 diff_only，过滤出改动函数内的调用
    if diff_only:
        changed_funcs = get_changed_functions(filepath)
        if changed_funcs is not None and len(changed_funcs) > 0:
            call_sites = [s for s in call_sites if s["caller"] in changed_funcs]
            if not call_sites:
                return {
                    "status": "skip",
                    "msg": "改动的函数中无关键函数调用，跳过 None guard 检查",
                    "total": 0, "protected": 0,
                    "unguarded": [], "guarded": [],
                }

    guarded = []
    unguarded = []

    for site in call_sites:
        lineno = site["lineno"]
        # 检查此调用点是否有 guard
        # 我们需要在 AST 层面找到这个节点对应的父级语句
        # 更简单的方法：用源码行分析
        is_guarded = False

        # 方法1: 找到此调用所在的语句，检查后续是否有 guard
        for node in ast.walk(tree):
            if isinstance(node, ast.Await):
                if getattr(node, 'lineno', None) == lineno:
                    # 检查这个 await 所在的上层语句
                    is_guarded = has_none_guard(
                        node, site["func"], source_lines)
                    break

        entry = {
            "lineno": lineno,
            "func": site["func"],
            "caller": site["caller"],
            "snippet": site["snippet"],
        }

        if is_guarded:
            guarded.append(entry)
        else:
            unguarded.append(entry)

    total = len(call_sites)
    protected = len(guarded)

    if not unguarded:
        status = "pass"
    elif protected / total >= 0.8:
        status = "warn"
    else:
        status = "fail"

    return {
        "status": status,
        "total": total,
        "protected": protected,
        "unguarded": unguarded,
        "guarded": guarded,
    }


# ── 检查 4: 文件结构完整性 ──────────────────────────────

def check_file_structure(filepath):
    """检查文件基本结构: 类定义、函数数量、是否有 main 入口等"""
    issues = []
    with open(filepath, "r", encoding="utf-8") as f:
        source = f.read()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return ["文件语法错误，无法分析结构"]

    classes = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
    funcs = [n.name for n in ast.walk(tree)
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]

    if not classes and not funcs:
        issues.append("文件中没有类或函数定义")

    return issues


# ── 主流程 ─────────────────────────────────────────────────

def run_all_checks(filepath, diff_only=False, check_funcs=None, output_json=False):
    """运行所有检查项"""
    abs_path = filepath if os.path.isabs(filepath) else os.path.join(PROJECT_ROOT, filepath)

    if not os.path.exists(abs_path):
        print(f"{red('FAIL')} 文件不存在: {abs_path}")
        return 1

    results = {
        "file": filepath,
        "checks": {},
        "summary": {"pass": 0, "warn": 0, "fail": 0, "skip": 0},
        "overall": "pass",
    }

    # ── 1. 语法检查 ──
    syntax = check_syntax(abs_path)
    results["checks"]["syntax"] = syntax
    results["summary"][syntax["status"]] += 1

    # ── 2. Import 检查 ──
    import_issues = check_imports(abs_path)
    if import_issues:
        results["checks"]["imports"] = {
            "status": "warn",
            "issues": import_issues,
        }
        results["summary"]["warn"] += 1
    else:
        results["checks"]["imports"] = {"status": "pass", "msg": "import 路径验证通过"}
        results["summary"]["pass"] += 1

    # ── 3. None Guard 扫描 ──
    guard_result = scan_none_guards(
        abs_path,
        func_names=check_funcs,
        diff_only=diff_only,
    )
    results["checks"]["none_guards"] = guard_result
    gs = guard_result.get("status", "fail")
    if gs == "skip":
        results["summary"]["skip"] += 1
    else:
        results["summary"][gs] = results["summary"].get(gs, 0) + 1

    # ── 4. 文件结构检查 ──
    struct_issues = check_file_structure(abs_path)
    if struct_issues:
        results["checks"]["structure"] = {
            "status": "warn",
            "issues": struct_issues,
        }
        results["summary"]["warn"] += 1
    else:
        results["checks"]["structure"] = {"status": "pass", "msg": "文件结构正常"}
        results["summary"]["pass"] += 1

    # ── 总体判定 ──
    fail_count = results["summary"].get("fail", 0)
    warn_count = results["summary"].get("warn", 0)
    if fail_count > 0:
        results["overall"] = "fail"
    elif warn_count > 0:
        results["overall"] = "warn"
    else:
        results["overall"] = "pass"

    # ── 输出 ──
    if output_json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        _print_human(results)

    # ── 返回值 ──
    if results["overall"] == "fail":
        return 1
    elif results["overall"] == "warn":
        return 2
    return 0


def _print_human(results):
    """人类可读的输出"""
    summary = results["summary"]
    filepath = results["file"]

    print(f"\n{'='*60}")
    print(f"  CC4DEV 预验证 — {os.path.basename(filepath)}")
    print(f"{'='*60}\n")

    # ── Syntax ──
    s = results["checks"].get("syntax", {})
    icon = green('OK') if s.get("status") == "pass" else red('FAIL')
    print(f"  {icon} 语法: {s.get('msg', s.get('status', 'unknown'))}")

    # ── Imports ──
    imp = results["checks"].get("imports", {})
    if imp.get("status") == "pass":
        print(f"  {green('OK')} Import: {imp.get('msg', '通过')}")
    else:
        for issue in imp.get("issues", []):
            print(f"  {yellow('!')} Import: {issue}")

    # ── None Guards ──
    ng = results["checks"].get("none_guards", {})
    ng_status = ng.get("status", "fail")
    if ng_status == "skip":
        print(f"  {dim('-')} None Guard: {ng.get('msg', '跳过')}")
    else:
        total = ng.get("total", 0)
        protected = ng.get("protected", 0)
        unguarded = ng.get("unguarded", [])
        if ng_status == "pass":
            print(f"  {green('OK')} None Guard: {protected}/{total} 调用点已防护")
        else:
            icon = yellow('!') if ng_status == "warn" else red('FAIL')
            print(f"  {icon} None Guard: {protected}/{total} 已防护 — {len(unguarded)} 处可能遗漏:")
            for u in unguarded:
                print(f"    {red('>>')} {u['caller']}() L{u['lineno']}: {u['func']}()")
                print(f"       {dim(u['snippet'][:100])}")

    # ── Structure ──
    st = results["checks"].get("structure", {})
    if st.get("status") == "pass":
        print(f"  {green('OK')} 结构: {st.get('msg', '正常')}")

    # ── Overall ──
    print(f"\n{'─'*60}")
    overall = results["overall"]
    if overall == "pass":
        print(f"  {green('OK 全部通过')} — 可以提交 code_ready")
    elif overall == "warn":
        print(f"  {yellow('! 有警告')} — 建议检查后提交")
    else:
        print(f"  {red('FAIL 有错误')} — 请修复后再提交")
    print(f"\n  摘要: {green(str(summary.get('pass', 0)))} pass, "
          f"{yellow(str(summary.get('warn', 0)))} warn, "
          f"{red(str(summary.get('fail', 0)))} fail, "
          f"{dim(str(summary.get('skip', 0)))} skip")
    print(f"{'─'*60}\n")


# ── CLI ───────────────────────────────────────────────────

def main():
    import argparse
    parser = argparse.ArgumentParser(
        description="CC4DEV 提交前快速验证脚本",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            示例:
              python scripts/pre_validate.py
              python scripts/pre_validate.py --diff-only
              python scripts/pre_validate.py --file libs/tokenless/llmchat_final.py --json
              python scripts/pre_validate.py --check-func get_response_length is_generating
        """),
    )
    parser.add_argument("--file", default=DEFAULT_FILE,
                        help=f"目标文件 (默认: {DEFAULT_FILE})")
    parser.add_argument("--diff-only", action="store_true",
                        help="只分析 git diff 涉及改动的函数")
    parser.add_argument("--check-func", nargs="*",
                        default=[f[0] for f in CRITICAL_FUNCTIONS],
                        help="要检查 None guard 的函数名")
    parser.add_argument("--json", action="store_true",
                        help="JSON 格式输出")

    args = parser.parse_args()

    sys.exit(run_all_checks(
        filepath=args.file,
        diff_only=args.diff_only,
        check_funcs=args.check_func if args.check_func else None,
        output_json=args.json,
    ))


if __name__ == "__main__":
    main()