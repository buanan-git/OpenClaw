#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Multi-LLM-Search 打包脚本
支持 Windows / macOS / Linux，基于 PyInstaller

用法：
  python scripts/build.py                   # 默认打包（当前平台）+ 自动导出 Mac 源码
  python scripts/build.py --skip-mac-export # 跳过 Mac 源码导出（加速）
  python scripts/build.py --export-mac      # 仅导出 Mac 源码，不打包
  python scripts/build.py --skip-deps       # 跳过依赖安装（加速重复打包）

输出：
  release/MultiLLMSearch_v{VERSION}_{platform}/

经验教训参考（from OKR 周报项目）：
  - PyInstaller frozen 环境下 __file__ 指向 _MEIPASS（只读），写文件用 sys.executable 父目录
  - config.json 必须同时放在 EXE 同级 config/（可写）和 _internal/config/（资源兜底）
  - 共享库放 scripts/ 子目录，通过 --add-data 打入 _internal/scripts/
  - macOS: DYLD_LIBRARY_PATH 污染会导致 Chrome 崩溃，subprocess 启动 Chrome 前必须清理
  - macOS: Chrome user-data-dir 必须 mkdir，否则静默失败不绑端口
  - macOS: SingletonLock 锁文件需清理
  - signal.SIGTERM 在 Windows 无效，用 os.kill(pid, 15)
  - aiohttp-socks 必须加入 hidden imports（SOCKS 代理支持）
  - playwright 和 pyperclip 是 llmchat_final.py 的依赖，必须安装
  - 不要用裸 except:，至少 except Exception as e: + 日志
"""

import os
import sys
import json
import shutil
import subprocess
import platform as plat
import time
from pathlib import Path
from datetime import datetime

# ==================== 版本 & 常量 ====================
VERSION = "1.0.0"
APP_NAME = "MultiLLMSearch"

SCRIPT_DIR = Path(__file__).resolve().parent           # scripts/
PROJECT_DIR = SCRIPT_DIR.parent                         # MultiLLMSearch/
LIBS_DIR = PROJECT_DIR.parent / "libs"                  # ../libs/
RELEASE_DIR = PROJECT_DIR / "release"
BUILD_DIR = PROJECT_DIR / "build"

SYSTEM = plat.system().lower()   # 'windows', 'darwin', 'linux'
PLATFORM_TAG = {"darwin": "mac", "windows": "windows"}.get(SYSTEM, "linux")

# PyPI 清华镜像（国内加速）
PIP_MIRROR = "https://pypi.tuna.tsinghua.edu.cn/simple"
PIP_HOST = "pypi.tuna.tsinghua.edu.cn"

# ==================== 依赖列表 ====================

# 运行时第三方依赖（必须安装到打包环境）
RUNTIME_PACKAGES = [
    "aiohttp>=3.9.0",
    "aiohttp-socks>=0.8.0",     # SOCKS 代理支持（macOS 跨网场景）
    "pyperclip>=1.8.0",         # llmchat_final.py 剪贴板操作
    "playwright>=1.40.0",       # llmchat_final.py Web 平台自动化
    "PyYAML>=6.0",              # ku_api_client.py 依赖（知识库 API）
    "requests>=2.31.0",         # ku_api_client.py 依赖（知识库 API HTTP 请求）
]

# 打包工具依赖
BUILD_PACKAGES = [
    "pyinstaller>=6.3.0",
]

# ==================== 源文件收集 ====================

# 项目自身源文件 → staging 目标相对路径
SOURCE_FILES = [
    ("main.py",                    "main.py"),
    ("scripts/multi_search.py",    "scripts/multi_search.py"),
]

# 共享库 libs/ → 全部收到 staging/scripts/ 下（和 main.py 的 sys.path 对齐）
SHARED_LIBS = {
    "tokenless": [
        "config_loader.py",      # 配置加载（已有 frozen 环境兼容）
        "llmapi_v10.py",         # API 平台调用
        "llmchat_final.py",      # Web 平台自动化（依赖 playwright、pyperclip）
    ],
    "browser": [
        "browser_automation.py", # 浏览器管理（Chrome CDP）
        "kb_publisher.py",       # 知识库发布
    ],
}

# 子目录下的共享库（路径特殊，单独列出）→ 同样收到 staging/scripts/
SHARED_LIBS_EXTRA = [
    # ku_api_client: 知识库 API 客户端，dev 下从 libs 子目录加载，打包后需在 scripts/ 可找到
    (LIBS_DIR / "browser" / "ku-doc-manage" / "scripts" / "ku_api_client.py", "ku_api_client.py"),
]

# ==================== PyInstaller 配置 ====================

# Hidden imports：PyInstaller 静态分析检测不到的模块
# 来源：运行时 import、动态 importlib、子进程中 import 的模块
HIDDEN_IMPORTS = [
    # aiohttp 全家桶（异步 HTTP + SOCKS 代理）
    "aiohttp",
    "aiohttp.web",
    "aiohttp_socks",
    # playwright（Web 平台自动化）
    "playwright",
    "playwright.sync_api",
    "playwright.async_api",
    # pyperclip（剪贴板）
    "pyperclip",
    # PyYAML（ku_api_client 知识库 API 依赖）
    "yaml",
    # requests（ku_api_client 知识库 API 依赖）
    "requests",
    "urllib3",
    # 标准库（PyInstaller 有时漏掉）
    "asyncio",
    "json",
    "re",
    "uuid",
    "threading",
    "webbrowser",
    "http.server",
    "socketserver",
    "multiprocessing",
    "subprocess",
    "socket",
    "signal",
    "platform",
    "pathlib",
    "argparse",
    "traceback",
    "io",
    "builtins",
    "urllib.parse",
    "datetime",
    "typing",
    # Windows 特有
    *(["ctypes", "winreg"] if SYSTEM == "windows" else []),
]

# 排除不需要的大模块（减小包体积）
EXCLUDED_MODULES = [
    "tkinter", "matplotlib", "numpy", "pandas", "scipy",
    "PIL", "Pillow", "cv2", "opencv", "pytest", "sphinx",
    "IPython", "jupyter", "notebook",
]


def log(msg, level="INFO"):
    ts = datetime.now().strftime("%H:%M:%S")
    output = f"[{ts}] [{level}] {msg}"
    try:
        print(output, flush=True)
    except UnicodeEncodeError:
        # Windows控制台编码问题处理
        safe_output = output.encode('utf-8', errors='replace').decode('utf-8', errors='replace')
        print(safe_output, flush=True)


def terminate_process(process_name, timeout=5):
    """
    终止指定进程（支持 Windows 和 macOS/Linux）

    Args:
        process_name: 进程名（不含扩展名），如 "MultiLLMSearch" 或 "chrome"
        timeout: 等待进程退出的超时时间（秒）

    Returns:
        bool: 是否成功终止（或进程本身不存在）
    """
    terminated = False

    if SYSTEM == "windows":
        # Windows: 使用 taskkill
        exe_name = f"{process_name}.exe"

        # 先检查进程是否存在
        check_cmd = f'tasklist /FI "IMAGENAME eq {exe_name}" /NH'
        result = subprocess.run(check_cmd, shell=True, capture_output=True, text=True)

        if exe_name.lower() not in result.stdout.lower():
            log(f"  {exe_name} 未运行")
            return True

        # 进程存在，尝试优雅终止
        log(f"  正在终止 {exe_name}...")
        kill_cmd = f'taskkill /IM "{exe_name}" /T'
        result = subprocess.run(kill_cmd, shell=True, capture_output=True, text=True)

        if result.returncode == 0:
            terminated = True
            log(f"  {exe_name} 已终止")
        elif "ERROR 128" in result.stderr or "not found" in result.stderr.lower():
            # 进程不存在
            return True
        else:
            # 尝试强制终止
            log(f"  优雅终止失败，尝试强制终止...", "WARN")
            force_cmd = f'taskkill /F /IM "{exe_name}" /T'
            result = subprocess.run(force_cmd, shell=True, capture_output=True, text=True)
            if result.returncode == 0:
                terminated = True
                log(f"  {exe_name} 已强制终止")
            else:
                log(f"  无法终止 {exe_name}: {result.stderr.strip()}", "WARN")
    else:
        # macOS/Linux: 使用 pkill
        check_cmd = ["pgrep", "-x", process_name]
        result = subprocess.run(check_cmd, capture_output=True, text=True)

        if result.returncode != 0:
            log(f"  {process_name} 未运行")
            return True

        # 进程存在，尝试终止
        log(f"  正在终止 {process_name}...")
        kill_cmd = ["pkill", "-x", process_name]
        result = subprocess.run(kill_cmd, capture_output=True, text=True)

        if result.returncode == 0:
            terminated = True
            log(f"  {process_name} 已终止")
        else:
            # 尝试强制终止
            log(f"  优雅终止失败，尝试强制终止...", "WARN")
            force_cmd = ["pkill", "-9", "-x", process_name]
            result = subprocess.run(force_cmd, capture_output=True, text=True)
            if result.returncode == 0:
                terminated = True
                log(f"  {process_name} 已强制终止")
            else:
                log(f"  无法终止 {process_name}", "WARN")

    # 等待进程完全退出
    if terminated:
        time.sleep(0.5)

    return terminated


def terminate_app_chrome_processes():
    """
    终止由本程序（MultiLLMSearch）启动的 Chrome 子进程。
    通过检查 Chrome 命令行中是否包含 chrome_data_ 且路径位于 release 目录下来精确识别。
    不会影响用户正常使用的 Chrome 窗口。
    """
    if SYSTEM != "windows":
        return  # macOS/Linux 上 Chrome 子进程随父进程退出，不需要额外处理

    release_marker = "chrome_data_"
    # 将 RELEASE_DIR 转为小写 Windows 路径片段用于匹配
    release_dir_str = str(RELEASE_DIR).replace("/", "\\").lower()

    try:
        result = subprocess.run(
            'wmic process where "name=\'chrome.exe\'" get ProcessId,CommandLine /FORMAT:CSV',
            shell=True, capture_output=True, text=True, timeout=10
        )
        if result.returncode != 0:
            return

        pids_to_kill = []
        for line in result.stdout.splitlines():
            line_lower = line.lower()
            if release_marker in line_lower and release_dir_str in line_lower:
                # 提取 PID（CSV 最后一列）
                parts = line.strip().split(",")
                if parts:
                    pid_str = parts[-1].strip()
                    if pid_str.isdigit():
                        pids_to_kill.append(pid_str)

        if not pids_to_kill:
            return

        log(f"  发现 {len(pids_to_kill)} 个 MultiLLMSearch 相关 Chrome 进程，正在终止...")
        for pid in pids_to_kill:
            subprocess.run(f'taskkill /F /PID {pid} /T', shell=True,
                           capture_output=True, text=True)
        time.sleep(1)
        log("  Chrome 子进程已终止")
    except Exception as e:
        log(f"  终止 Chrome 子进程时出错（忽略）: {e}", "WARN")


def rmtree_safe(path, max_retries=3, retry_delay=1):
    """
    安全删除目录，带有重试和强制删除机制

    Args:
        path: 要删除的目录路径
        max_retries: 最大重试次数
        retry_delay: 重试间隔（秒）
    """
    path = Path(path)
    if not path.exists():
        return True

    for attempt in range(1, max_retries + 1):
        try:
            shutil.rmtree(path)
            return True
        except PermissionError as e:
            log(f"  目录被锁定 (尝试 {attempt}/{max_retries}): {path.name}", "WARN")
            log(f"    原因: {e}")

            if attempt < max_retries:
                if SYSTEM == "windows" and attempt == 1:
                    log("  提示: 文件仍被锁定，稍等后重试...", "WARN")

                time.sleep(retry_delay)
        except Exception as e:
            log(f"  删除目录失败: {e}", "ERROR")
            break

    # 最后尝试系统命令强制删除
    if SYSTEM == "windows":
        log(f"  尝试系统命令强制删除: {path.name}")
        result = subprocess.run(
            f'rmdir /s /q "{path}"',
            shell=True, capture_output=True, text=True
        )
        if result.returncode == 0:
            return True
        log(f"  强制删除失败: {result.stderr.strip()}", "ERROR")
        log("  请手动关闭所有 Chrome 窗口后重试", "ERROR")
    else:
        log(f"  尝试 rm -rf 强制删除: {path.name}")
        result = subprocess.run(
            ["rm", "-rf", str(path)],
            capture_output=True, text=True
        )
        if result.returncode == 0:
            return True
        log(f"  强制删除失败: {result.stderr.strip()}", "ERROR")

    return False


def run_cmd(cmd, desc="", check=True, **kwargs):
    """运行命令并打印输出"""
    if desc:
        log(desc)
    cmd_str = cmd if isinstance(cmd, str) else " ".join(str(c) for c in cmd)
    log(f"  $ {cmd_str}")
    result = subprocess.run(
        cmd, shell=isinstance(cmd, str),
        check=False, capture_output=True, text=True, **kwargs
    )
    if result.stdout and result.stdout.strip():
        for line in result.stdout.strip().splitlines()[-5:]:
            log(f"  stdout: {line}")
    if result.returncode != 0:
        if result.stderr:
            for line in result.stderr.strip().splitlines()[-15:]:
                log(f"  stderr: {line}", "WARN")
        if check:
            raise RuntimeError(f"命令失败 (exit {result.returncode}): {cmd_str[:100]}")
    return result


def sanitize_config(config_json_path):
    """清理 config.json 中的敏感信息（API Key、代理配置等）"""
    try:
        with open(config_json_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)

        # 清空 API key
        for platform_key, platform_cfg in cfg.get("llm_platforms", {}).items():
            api_cfg = platform_cfg.get("api_config", {})
            if "api_key" in api_cfg:
                api_cfg["api_key"] = ""

        # 清空代理配置
        network = cfg.get("network", {})
        if "socks_proxy" in network:
            network["socks_proxy"] = ""

        # 清空开发者本地路径（避免打包进发行版）
        if "chrome_data_base_dir" in cfg:
            cfg["chrome_data_base_dir"] = ""

        # 关闭 debug
        cfg.setdefault("logging", {})["debug"] = False

        with open(config_json_path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
            f.write("\n")

        log("  config.json: 已清空敏感信息（API Key、代理、本地路径、debug）")
    except Exception as e:
        log(f"  config.json 清理异常: {e}", "WARN")


# ==================== Step 1: 环境检查 ====================
def check_environment():
    log("=" * 55)
    log("Step 1: 环境检查")
    log(f"  Python:   {sys.version}")
    log(f"  Platform: {SYSTEM} / {plat.machine()}")
    log(f"  Project:  {PROJECT_DIR}")
    log(f"  Libs:     {LIBS_DIR}")

    if sys.version_info < (3, 8):
        log("需要 Python 3.8+", "ERROR")
        sys.exit(1)

    # 检查 libs 目录
    for lib_name in SHARED_LIBS:
        lib_dir = LIBS_DIR / lib_name
        if not lib_dir.exists():
            log(f"  共享库目录不存在: {lib_dir}", "WARN")
            log(f"  如果是 Mac 导出包，共享库已合并到 scripts/，可忽略", "WARN")

    # macOS 特有检查
    if SYSTEM == "darwin":
        # Xcode CLI
        r = run_cmd("xcode-select -p", check=False)
        if r.returncode != 0:
            log("  未安装 Xcode Command Line Tools", "WARN")
            log("  运行: xcode-select --install")
        # Chrome
        chrome_paths = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        ]
        found_browser = any(Path(p).exists() for p in chrome_paths)
        if not found_browser:
            log("  未找到 Chrome/Edge，Web 搜索功能可能不可用", "WARN")

    # Windows: 检查长路径支持
    if SYSTEM == "windows":
        if len(str(PROJECT_DIR)) > 100:
            log(f"  项目路径较长({len(str(PROJECT_DIR))}字符)，建议使用较短路径", "WARN")


# ==================== Step 2: 安装依赖 ====================
def install_dependencies():
    log("=" * 55)
    log("Step 2: 安装依赖")

    # 跳过 Playwright 浏览器下载（用系统 Chrome via CDP）
    os.environ["PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD"] = "1"

    all_packages = RUNTIME_PACKAGES + BUILD_PACKAGES
    for pkg in all_packages:
        run_cmd(
            [sys.executable, "-m", "pip", "install", "-q",
             "-i", PIP_MIRROR, "--trusted-host", PIP_HOST, pkg],
            desc=f"  安装 {pkg}...",
            check=False,  # pip install 失败不中断，后面 import check 会发现
        )

    # 验证关键模块可导入
    critical_modules = ["aiohttp", "pyinstaller"]
    for mod in critical_modules:
        mod_import = mod.replace("-", "_")  # pyinstaller → PyInstaller
        if mod == "pyinstaller":
            mod_import = "PyInstaller"
        try:
            __import__(mod_import)
            log(f"  验证: {mod} OK")
        except ImportError:
            log(f"  {mod} 导入失败，打包可能出错", "ERROR")
            sys.exit(1)


# ==================== Step 3: 准备打包源码 ====================
def prepare_build_dir():
    log("=" * 55)
    log("Step 3: 准备打包源码")

    staging = BUILD_DIR / "staging"
    if staging.exists():
        rmtree_safe(staging)
    staging.mkdir(parents=True)

    missing_critical = []

    # ---- 1) 项目源文件 ----
    for src_rel, dst_rel in SOURCE_FILES:
        src = PROJECT_DIR / src_rel
        dst = staging / dst_rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.exists():
            shutil.copy2(src, dst)
            log(f"  复制: {src_rel}")
        else:
            log(f"  缺失: {src}", "ERROR")
            missing_critical.append(str(src))

    # ---- 2) 共享库 → staging/scripts/ ----
    scripts_dst = staging / "scripts"
    scripts_dst.mkdir(parents=True, exist_ok=True)

    for lib_name, files in SHARED_LIBS.items():
        # 优先从 libs/ 目录找，Mac 导出包则从 scripts/ 自身找
        lib_src_dir = LIBS_DIR / lib_name
        fallback_dir = PROJECT_DIR / "scripts"

        for f in files:
            src = lib_src_dir / f
            if not src.exists():
                src = fallback_dir / f   # Mac 导出包: 共享库已在 scripts/ 下

            if src.exists():
                dst_file = scripts_dst / f
                shutil.copy2(src, dst_file)
                # 注入自动生成警告头，防止误改构建产物
                try:
                    original = dst_file.read_text(encoding="utf-8")
                    header = (
                        f"# [WARN] AUTO-GENERATED — 勿直接修改！\n"
                        f"# 源头: {src.relative_to(PROJECT_DIR.parent) if src.is_relative_to(PROJECT_DIR.parent) else src}\n"
                        f"# 运行 python scripts/build.py 后自动同步\n"
                    )
                    if not original.startswith("# [WARN] AUTO-GENERATED"):
                        dst_file.write_text(header + original, encoding="utf-8")
                except Exception:
                    pass  # 注入失败不影响打包
                log(f"  复制库: {lib_name}/{f}")
            else:
                log(f"  共享库缺失: {lib_name}/{f}", "ERROR")
                missing_critical.append(f"{lib_name}/{f}")

    # ---- 2b) 额外子目录共享库 → staging/scripts/ ----
    for src_path, dst_name in SHARED_LIBS_EXTRA:
        if src_path.exists():
            dst_file = scripts_dst / dst_name
            shutil.copy2(src_path, dst_file)
            try:
                original = dst_file.read_text(encoding="utf-8")
                header = (
                    f"# [WARN] AUTO-GENERATED — 勿直接修改！\n"
                    f"# 源头: {src_path.relative_to(PROJECT_DIR.parent) if src_path.is_relative_to(PROJECT_DIR.parent) else src_path}\n"
                    f"# 运行 python scripts/build.py 后自动同步\n"
                )
                if not original.startswith("# [WARN] AUTO-GENERATED"):
                    dst_file.write_text(header + original, encoding="utf-8")
            except Exception:
                pass
            log(f"  复制库(extra): {dst_name}")
        else:
            log(f"  共享库(extra)缺失: {src_path}", "WARN")
            # extra 库缺失只警告，不中断打包（fallback 到浏览器模式仍可用）

    # ---- 3) config/ 目录 ----
    config_src = PROJECT_DIR / "config"
    config_dst = staging / "config"
    if config_src.exists():
        # 只复制 .json 文件，排除 browser_state 等运行时生成的文件
        config_dst.mkdir(parents=True, exist_ok=True)
        for f in config_src.iterdir():
            if f.suffix == ".json" and "browser_state" not in f.name:
                shutil.copy2(f, config_dst / f.name)
                log(f"  复制配置: {f.name}")
        # 清理敏感信息
        config_json = config_dst / "config.json"
        if config_json.exists():
            sanitize_config(config_json)
    else:
        log("  config/ 目录不存在", "WARN")

    # ---- 3b) docs 目录（用户手册等）----
    docs_src = PROJECT_DIR / "docs"
    docs_dst = staging / "docs"
    if docs_src.exists():
        docs_dst.mkdir(parents=True, exist_ok=True)
        for f in docs_src.iterdir():
            if f.suffix in (".md", ".txt", ".html"):
                shutil.copy2(f, docs_dst / f.name)
                log(f"  复制文档: {f.name}")

    # ---- 4) 启动脚本 ----
    # Windows: start.bat
    start_bat = staging / "start.bat"
    start_bat.write_text(
        '@echo off\r\nchcp 65001 >nul 2>&1\r\ncd /d "%~dp0"\r\n'
        f'echo [{APP_NAME}] Starting...\r\n'
        f'"{APP_NAME}.exe"\r\npause\r\n',
        encoding="utf-8"
    )

    # ---- 检查关键文件 ----
    if missing_critical:
        log(f"  缺失 {len(missing_critical)} 个关键文件:", "ERROR")
        for f in missing_critical:
            log(f"    - {f}", "ERROR")
        log("  打包中止。请确认 libs/ 目录存在且包含所有共享库。", "ERROR")
        sys.exit(1)

    # ---- 验证 staging 完整性 ----
    log("  Staging 文件清单:")
    for f in sorted(staging.rglob("*.py")):
        rel = f.relative_to(staging)
        size = f.stat().st_size
        log(f"    {rel} ({size:,} bytes)")

    return staging


# ==================== Step 4: PyInstaller 打包 ====================
def run_pyinstaller(staging_dir):
    log("=" * 55)
    log("Step 4: PyInstaller 打包")

    main_py = staging_dir / "main.py"
    if not main_py.exists():
        log("main.py 不存在于 staging 目录", "ERROR")
        sys.exit(1)

    release_name = f"{APP_NAME}_v{VERSION}_{PLATFORM_TAG}"
    output_dir = RELEASE_DIR / release_name

    if output_dir.exists():
        if not rmtree_safe(output_dir):
            log(f"  无法删除旧输出目录: {output_dir}", "ERROR")
            log("  请手动关闭所有相关进程（Chrome、MultiLLMSearch）后重试", "ERROR")
            sys.exit(1)
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)

    # ---- 构建 PyInstaller 命令 ----
    work_path = BUILD_DIR / "pyinstaller_work"
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onedir",                         # onedir 模式（不用 onefile，避免启动慢和 _MEIPASS 问题）
        "--name", APP_NAME,
        f"--distpath={RELEASE_DIR}",
        f"--workpath={work_path}",
        f"--specpath={BUILD_DIR}",
        "--noconfirm",
        "--clean",
        "--noconsole",                      # 不显示控制台窗口（日志写入 logs/ 文件）
        # 数据文件：scripts/ 和 config/ 打入 _internal/ 下
        f"--add-data={staging_dir / 'scripts'}{os.pathsep}scripts",
        f"--add-data={staging_dir / 'config'}{os.pathsep}config",
    ]
    # docs/ 目录（手册等）
    docs_staging = staging_dir / "docs"
    if docs_staging.exists():
        cmd.append(f"--add-data={docs_staging}{os.pathsep}docs")

    # Hidden imports
    for mod in HIDDEN_IMPORTS:
        cmd.extend(["--hidden-import", mod])

    # 排除大模块
    for mod in EXCLUDED_MODULES:
        cmd.extend(["--exclude-module", mod])

    # 平台特定
    if SYSTEM == "windows":
        icon_file = SCRIPT_DIR / "icon.ico"
        if icon_file.exists():
            cmd.append(f"--icon={icon_file}")
            log(f"  使用图标: {icon_file.name}")

    cmd.append(str(main_py))

    run_cmd(cmd, desc="运行 PyInstaller...")

    # PyInstaller 输出到 RELEASE_DIR/APP_NAME/，重命名为带版本号
    pyinstaller_out = RELEASE_DIR / APP_NAME
    if pyinstaller_out.exists() and not output_dir.exists():
        pyinstaller_out.rename(output_dir)
    elif not output_dir.exists():
        log(f"  PyInstaller 输出目录未找到: {pyinstaller_out}", "ERROR")
        sys.exit(1)

    # ---- 关键：确保 config/ 在 EXE 同级（可写位置） ----
    # PyInstaller --add-data 放到 _internal/ 下（只读资源），
    # 但运行时 config.json 需要可写（保存 API Key 等），
    # 所以额外复制一份到 EXE 同级
    exe_config = output_dir / "config"
    if not exe_config.exists():
        staging_config = staging_dir / "config"
        if staging_config.exists():
            shutil.copytree(staging_config, exe_config)
            log("  补充复制 config/ 到 EXE 同级目录（可写位置）")
            # 开发者专用：回填 chrome_data_base_dir 为项目根目录，
            # 使 EXE 版 chrome_data_* 存放在 release 目录外，build 时不会因文件锁冲突而杀 Chrome。
            # 路径不存在时（终端用户机器）multi_search.py 会自动 fallback 到 exe.parent，无副作用。
            _exe_cfg_path = exe_config / "config.json"
            if _exe_cfg_path.exists():
                try:
                    with open(_exe_cfg_path, encoding="utf-8") as _f:
                        _exe_cfg = json.load(_f)
                    _exe_cfg["chrome_data_base_dir"] = str(PROJECT_DIR)
                    with open(_exe_cfg_path, "w", encoding="utf-8") as _f:
                        json.dump(_exe_cfg, _f, ensure_ascii=False, indent=2)
                    log(f"  已回填 chrome_data_base_dir → {PROJECT_DIR}")
                except Exception as _e:
                    log(f"  回填 chrome_data_base_dir 失败（忽略）: {_e}", "WARN")

    # 同时确保 _internal/config/ 也存在（ConfigLoader 兜底路径）
    internal_config = output_dir / "_internal" / "config"
    if not internal_config.exists():
        staging_config = staging_dir / "config"
        if staging_config.exists():
            shutil.copytree(staging_config, internal_config)
            log("  补充复制 config/ 到 _internal/（资源兜底）")

    # ---- 复制 start.bat（Windows） ----
    if SYSTEM == "windows":
        start_bat = staging_dir / "start.bat"
        if start_bat.exists():
            shutil.copy2(start_bat, output_dir / "start.bat")

    log(f"  输出目录: {output_dir}")

    # 列出输出目录顶级内容
    log("  输出内容:")
    for item in sorted(output_dir.iterdir()):
        if item.is_dir():
            count = sum(1 for _ in item.rglob("*") if _.is_file())
            log(f"    {item.name}/ ({count} files)")
        else:
            log(f"    {item.name} ({item.stat().st_size:,} bytes)")

    return output_dir


# ==================== Step 5: macOS 签名 ====================
def macos_sign(output_dir):
    if SYSTEM != "darwin":
        return
    log("=" * 55)
    log("Step 5: macOS 签名")

    # 清除 quarantine 属性（防止"来自不明开发者"弹窗）
    run_cmd(f'xattr -cr "{output_dir}"', desc="清除 quarantine 属性", check=False)

    # 签名所有 .dylib 和 .so（必须在签名主程序之前）
    signed_count = 0
    for ext in ("*.dylib", "*.so"):
        for f in output_dir.rglob(ext):
            run_cmd(f'codesign --force --sign - "{f}"', check=False)
            signed_count += 1
    log(f"  已签名 {signed_count} 个 .dylib/.so 文件")

    # 签名主程序
    exe = output_dir / APP_NAME
    if exe.exists():
        run_cmd(f'codesign --force --sign - "{exe}"', desc="签名主程序", check=False)
        run_cmd(f'chmod +x "{exe}"', check=False)
    else:
        log(f"  未找到主程序: {exe}", "WARN")

    log("  签名完成")


# ==================== Step 6: 打 ZIP ====================
def create_zip(output_dir):
    log("=" * 55)
    log("Step 6: 创建 ZIP")

    zip_name = output_dir.name
    zip_path = RELEASE_DIR / f"{zip_name}.zip"
    if zip_path.exists():
        zip_path.unlink()

    shutil.make_archive(str(RELEASE_DIR / zip_name), "zip", RELEASE_DIR, zip_name)
    size_mb = zip_path.stat().st_size / 1024 / 1024
    log(f"  {zip_path.name} ({size_mb:.1f} MB)")
    return zip_path


# ==================== Step 7: 打包后验证 ====================
def post_build_verify(output_dir):
    log("=" * 55)
    log("Step 7: 打包后验证")

    errors = []

    # 检查主程序
    exe_name = f"{APP_NAME}.exe" if SYSTEM == "windows" else APP_NAME
    exe_path = output_dir / exe_name
    if not exe_path.exists():
        errors.append(f"主程序不存在: {exe_name}")

    # 检查 config（EXE 同级，可写）
    config_json = output_dir / "config" / "config.json"
    if not config_json.exists():
        errors.append("config/config.json 不存在（EXE 同级）")
    else:
        # 验证 config.json 有效
        try:
            with open(config_json, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            platforms = cfg.get("llm_platforms", {})
            log(f"  config.json: {len(platforms)} 个平台配置")
            # 确认 API key 已清空
            for pk, pv in platforms.items():
                ak = pv.get("api_config", {}).get("api_key", "")
                if ak:
                    errors.append(f"  config.json 中 {pk} 的 API Key 未清空!")
        except Exception as e:
            errors.append(f"config.json 解析失败: {e}")

    # 检查 _internal/scripts/ (共享库)
    internal_scripts = output_dir / "_internal" / "scripts"
    if internal_scripts.exists():
        py_files = list(internal_scripts.glob("*.py"))
        log(f"  _internal/scripts/: {len(py_files)} 个 .py 文件")
        for lib_name, files in SHARED_LIBS.items():
            for f in files:
                if not (internal_scripts / f).exists():
                    errors.append(f"_internal/scripts/{f} 缺失")
    else:
        log("  _internal/scripts/ 不存在（PyInstaller 可能使用其他结构）", "WARN")

    if errors:
        log(f"  发现 {len(errors)} 个问题:", "ERROR")
        for e in errors:
            log(f"    - {e}", "ERROR")
        return False
    else:
        log("  验证通过")
        return True


# ==================== Export Mac Source ====================
def export_mac_source():
    """
    从 Windows/WSL 导出 Mac 打包所需的完整源码。

    导出目录结构：
      MultiLLMSearch_mac_source/
        main.py
        build_mac.sh          (入口脚本)
        scripts/
          build.py            (打包脚本自身)
          multi_search.py
          config_loader.py    (共享库，已合并)
          llmapi_v10.py
          llmchat_final.py
          browser_automation.py
          kb_publisher.py
        config/
          config.json         (已清敏感信息)
    """
    log("=" * 55)
    log("导出 Mac 打包源码")

    mac_dir = PROJECT_DIR / "MultiLLMSearch_mac_source"
    if mac_dir.exists():
        rmtree_safe(mac_dir)
    mac_dir.mkdir(parents=True)

    # 1) main.py
    shutil.copy2(PROJECT_DIR / "main.py", mac_dir / "main.py")
    log("  复制: main.py")

    # 2) scripts/ — 项目源文件 + 共享库合并
    scripts_dst = mac_dir / "scripts"
    scripts_dst.mkdir()

    # 项目自身脚本
    shutil.copy2(PROJECT_DIR / "scripts" / "multi_search.py", scripts_dst / "multi_search.py")
    shutil.copy2(Path(__file__).resolve(), scripts_dst / "build.py")
    log("  复制: scripts/multi_search.py, build.py")

    # 共享库 - 优先从 build/staging/scripts/ 复制（包含最新修复）
    # 如果 staging 不存在，则从 libs/ 复制
    staging_scripts = BUILD_DIR / "staging" / "scripts"
    missing = []

    for lib_name, files in SHARED_LIBS.items():
        for f in files:
            # 优先从 staging 复制（最新修复版本）
            staging_src = staging_scripts / f
            lib_src = LIBS_DIR / lib_name / f

            if staging_src.exists():
                shutil.copy2(staging_src, scripts_dst / f)
                log(f"  复制库 (staging): {f}")
            elif lib_src.exists():
                shutil.copy2(lib_src, scripts_dst / f)
                log(f"  复制库 (libs): {lib_name}/{f}")
            else:
                log(f"  共享库缺失: {f}", "ERROR")
                missing.append(f"{lib_name}/{f}")

    if missing:
        log(f"  警告: {len(missing)} 个共享库文件缺失，Mac 打包可能失败", "WARN")

    # 3) config/
    config_src = PROJECT_DIR / "config"
    if config_src.exists():
        config_dst = mac_dir / "config"
        config_dst.mkdir()
        for f in config_src.iterdir():
            if f.suffix == ".json" and "browser_state" not in f.name:
                shutil.copy2(f, config_dst / f.name)
        sanitize_config(config_dst / "config.json")
    else:
        log("  config/ 不存在", "WARN")

    # docs
    docs_src = PROJECT_DIR / "docs"
    if docs_src.exists():
        docs_dst = mac_dir / "docs"
        docs_dst.mkdir()
        for f in docs_src.iterdir():
            if f.suffix in (".md", ".txt", ".html"):
                shutil.copy2(f, docs_dst / f.name)

    # 4) build_mac.sh
    mac_sh = SCRIPT_DIR / "build_mac.sh"
    if mac_sh.exists():
        shutil.copy2(mac_sh, mac_dir / "build_mac.sh")
        log("  复制: build_mac.sh")
    else:
        log("  build_mac.sh 不存在", "WARN")

    # 5) 验证导出完整性
    log("  导出文件清单:")
    for f in sorted(mac_dir.rglob("*")):
        if f.is_file():
            rel = f.relative_to(mac_dir)
            log(f"    {rel} ({f.stat().st_size:,} bytes)")

    log(f"\n  导出完成: {mac_dir}")
    log(f"  下一步:")
    log(f"    1. 将 {mac_dir.name}/ 复制到 Mac")
    log(f"    2. Mac 终端: cd {mac_dir.name} && chmod +x build_mac.sh && ./build_mac.sh")
    log(f"  [WARN] 复制到 Mac 后需重新运行 build_mac.sh 才能生效！")

    return mac_dir


# ==================== 同步状态检查 ====================

def _md5(path: Path) -> str:
    import hashlib
    return hashlib.md5(path.read_bytes()).hexdigest()


def check_sync_status():
    """打包前检查：所有副本是否与 libs/ 源头一致

    覆盖范围：
      1. libs/ 源头 → MultiLLMSearch/scripts/（本地工作副本）
      2. libs/ 源头 → release _internal/scripts/（上次打包产物）

    Mac source 目录（MultiLLMSearch_mac_source / WeeklyReportTool_mac_source）
    属于导出产物，由 --export-mac 生成，不在此处强制检查（只提示过期天数）。
    """
    log("=" * 55)
    log("Step 0: 同步状态检查")

    warn_count = 0

    def _check(label, src: Path, dst: Path, must_sync=False):
        """比较两个文件，不同时打印警告。must_sync=True 时列为错误。"""
        nonlocal warn_count
        if not src.exists():
            return
        if not dst.exists():
            return  # 副本不存在是允许的
        if _md5(src) == _md5(dst):
            log(f"  [OK]  {label}")
            return
        src_t = src.stat().st_mtime
        dst_t = dst.stat().st_mtime
        newer = "libs/" if src_t > dst_t else "副本"
        level = "ERROR" if must_sync else "WARN"
        log(f"  [{level}] {label}: 内容不一致，{newer} 更新", level)
        log(f"        src {src.stat().st_mtime:.0f}  {src}", level)
        log(f"        dst {dst.stat().st_mtime:.0f}  {dst}", level)
        warn_count += 1

    # 1. libs/ → MultiLLMSearch/scripts/（本地工作副本，直接影响打包）
    log("  --- libs/ → scripts/（打包直接来源）---")
    _check("browser_automation", LIBS_DIR / "browser/browser_automation.py",
           PROJECT_DIR / "scripts/browser_automation.py", must_sync=True)
    _check("kb_publisher",       LIBS_DIR / "browser/kb_publisher.py",
           PROJECT_DIR / "scripts/kb_publisher.py",       must_sync=True)
    # tokenless 库不在 scripts/ 下，打包时从 libs/ 直接取，无需检查副本

    # 2. 上次打包产物（release _internal/scripts/）
    rel_scripts = RELEASE_DIR / f"{APP_NAME}_v{VERSION}_{PLATFORM_TAG}" / "_internal" / "scripts"
    if rel_scripts.exists():
        log("  --- release _internal/scripts/（上次打包产物）---")
        for lib_name, files in SHARED_LIBS.items():
            lib_dir = LIBS_DIR / lib_name
            for f in files:
                src = lib_dir / f
                if not src.exists():
                    src = PROJECT_DIR / "scripts" / f  # multi_search 等项目文件
                _check(f"release/{f}", src, rel_scripts / f, must_sync=False)
        # multi_search.py（非 SHARED_LIBS，单独检查）
        _check("release/multi_search.py",
               PROJECT_DIR / "scripts/multi_search.py",
               rel_scripts / "multi_search.py", must_sync=False)
    else:
        log("  release 目录不存在，跳过产物检查")

    # 3. Mac source 目录（导出产物，仅提示过期天数，不算错误）
    import time
    for mac_dir_name, mac_dir in [
        ("MultiLLMSearch_mac_source", PROJECT_DIR / "MultiLLMSearch_mac_source"),
        ("WeeklyReportTool_mac_source", PROJECT_DIR.parent / "BaiduOKR_WeeklyReport/WeeklyReportTool_mac_source"),
    ]:
        if mac_dir.exists():
            # 用目录最新文件的时间估算最后导出时间
            py_files = list(mac_dir.rglob("*.py"))
            if py_files:
                last_export = max(f.stat().st_mtime for f in py_files)
                days_old = (time.time() - last_export) / 86400
                if days_old > 1:
                    log(f"  [INFO] {mac_dir_name}: 最后导出 {days_old:.0f} 天前，"
                        f"如有新改动需重新 --export-mac")

    if warn_count == 0:
        log("  所有检查通过")
    else:
        log(f"  发现 {warn_count} 处不一致，请确认后再打包", "WARN")


# ==================== Main ====================
def main():
    log(f"{'=' * 55}")
    log(f"Multi-LLM-Search Build v{VERSION}")
    log(f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    log(f"平台: {PLATFORM_TAG} ({SYSTEM} {plat.machine()})")
    log(f"{'=' * 55}")

    # 切换工作目录到项目根
    os.chdir(PROJECT_DIR)

    # 终止 MultiLLMSearch.exe 进程（可能锁定 release 目录）
    log("清理可能锁定文件的进程...")
    terminate_process(APP_NAME)  # MultiLLMSearch.exe
    terminate_app_chrome_processes()  # MultiLLMSearch 启动的 Chrome 子进程（不影响无关窗口）

    # --export-mac: 导出 Mac 源码
    if "--export-mac" in sys.argv:
        export_mac_source()
        return

    check_sync_status()
    check_environment()

    if "--skip-deps" not in sys.argv:
        install_dependencies()
    else:
        log("跳过依赖安装 (--skip-deps)")

    staging = prepare_build_dir()
    output_dir = run_pyinstaller(staging)
    macos_sign(output_dir)
    ok = post_build_verify(output_dir)
    zip_path = create_zip(output_dir)

    log("=" * 55)
    if ok:
        log("打包完成!")
    else:
        log("打包完成，但有验证警告，请检查上方日志", "WARN")
    log(f"  输出: {output_dir}")
    log(f"  ZIP:  {zip_path}")
    log(f"  平台: {PLATFORM_TAG}")

    # 自动导出 Mac 源码（与 Windows build 同步，确保 Mac 版本始终最新）
    if "--skip-mac-export" not in sys.argv:
        log("")
        export_mac_source()
    else:
        log("")
        log("跳过 Mac 源码导出 (--skip-mac-export)")
        log("如需手动导出: python scripts/build.py --export-mac")


if __name__ == "__main__":
    main()
