#!/usr/bin/env python3
"""
multi_search.py — 多平台并发搜索核心逻辑

支持：
- API 平台（BO）：直接调用 llmapi_v10.UnifiedAPIClient，天然并发
- Web 平台（DS/DB/KM/QW/GPT/GM/CD）：各自独立 Chrome 实例，asyncio.gather 并发
  - 通过 LLMCHAT_STATE_FILE / LLMCHAT_DATA_DIR 环境变量实现进程隔离
"""

import asyncio
import os
import sys
import time
import signal
import threading
from pathlib import Path
from typing import Dict, Callable, Optional

# 模块导入：
# - 开发环境: 优先从 libs/tokenless/ 加载
# - PyInstaller frozen: 共享库已打入 _internal/scripts/，由 main.py 配好 sys.path
if not getattr(sys, 'frozen', False):
    _libs_tokenless = Path(__file__).parent.parent.parent / "libs" / "tokenless"
    if _libs_tokenless.exists():
        sys.path.insert(0, str(_libs_tokenless))

from llmapi_v10 import UnifiedAPIClient
from config_loader import ConfigLoader

config = ConfigLoader("multi_search")

# Web 平台列表（type=web）
WEB_PLATFORMS = {"DS", "DB", "KM", "QW", "GPT", "GM", "CD"}

# 正在运行的进程存储 {(search_id, platform): (proc, thread_id)}
# 用于实现用户手动停止功能
RUNNING_PROCESSES = {}
RUNNING_PROCESSES_LOCK = threading.Lock()


def stop_platform_process(search_id: str, platform: str) -> bool:
    """停止指定平台的子进程

    Args:
        search_id: 搜索任务 ID
        platform: 平台代码

    Returns:
        True 如果成功停止，False 如果进程不存在
    """
    import subprocess
    key = (search_id, platform)
    with RUNNING_PROCESSES_LOCK:
        if key not in RUNNING_PROCESSES:
            return False
        proc_info = RUNNING_PROCESSES.pop(key)

    proc = proc_info.get("proc")
    pid = proc_info.get("pid")

    if proc:
        try:
            # 尝试优雅终止
            proc.terminate()
            print(f"[{platform}] 已发送终止信号")
        except Exception as e:
            print(f"[{platform}] 终止进程异常: {e}")

    # 如果有 PID，也尝试用系统命令终止（更可靠）
    if pid:
        try:
            if sys.platform == "win32":
                subprocess.run(f'taskkill /F /PID {pid}', shell=True, capture_output=True, timeout=5)
            else:
                os.kill(pid, signal.SIGTERM)
            print(f"[{platform}] 已终止进程 PID={pid}")
        except Exception as e:
            print(f"[{platform}] 终止 PID={pid} 失败: {e}")

    return True


def get_platform_type(platform: str) -> str:
    """从配置读取平台类型"""
    cfg = config.get_platform_config(platform)
    if cfg:
        return cfg.get("type", "web")
    return "web"


def apply_web_prompt_constraint(prompt: str) -> str:
    """对 Web 平台 prompt 在开头追加约束指令（防止文档生成等模式切换）

    从 config.json search.web_prompt_suffix 读取约束文本，
    非空时拼接到 prompt 开头。API 平台不需要此处理。
    """
    suffix = config.config.get("search", {}).get("web_prompt_suffix", "")
    if suffix and suffix.strip():
        return suffix.strip() + "\n\n" + prompt
    return prompt


async def call_api_platform(platform: str, prompt: str, on_result: Callable):
    """调用 API 类型平台"""
    start_ts = time.time()
    on_result(platform, {"status": "running", "content": None, "error": None, "started_at": start_ts})
    try:
        async with UnifiedAPIClient(platform) as client:
            content = await client.call_api([{"role": "user", "content": prompt}])
        elapsed = round(time.time() - start_ts, 1)
        finished_at = time.time()
        if content:
            on_result(platform, {"status": "done", "content": content, "started_at": start_ts, "finished_at": finished_at, "elapsed": elapsed})
        else:
            error_msg = getattr(client, 'last_error', None) or "API 返回空内容"
            on_result(platform, {"status": "error", "error": error_msg, "started_at": start_ts, "finished_at": finished_at, "elapsed": elapsed})
    except Exception as e:
        elapsed = round(time.time() - start_ts, 1)
        on_result(platform, {"status": "error", "error": str(e), "started_at": start_ts, "finished_at": time.time(), "elapsed": elapsed})


async def call_web_platform(platform: str, prompt: str, on_result: Callable,
                            stagger_delay: float = 0, _auto_retry: bool = True,
                            search_id: str = None):
    """调用 Web 类型平台（独立 Chrome 实例）

    Args:
        platform: 平台代码
        prompt: 用户输入
        on_result: 结果回调
        stagger_delay: 错开启动延迟（秒），避免多个浏览器同时启动
        _auto_retry: 内部参数，复制按钮失败时是否自动重试（仅限1次）
        search_id: 搜索任务 ID（用于停止功能）
    """
    start_ts = time.time()
    # 日志：启动状态
    prompt_preview = prompt[:50] + "..." if len(prompt) > 50 else prompt
    print(f"[{platform}] ========== 开始调用 ==========", flush=True)
    print(f"[{platform}] prompt 预览: {prompt_preview}", flush=True)
    print(f"[{platform}] prompt 长度: {len(prompt)} 字符", flush=True)
    on_result(platform, {"status": "running", "content": None, "error": None, "started_at": start_ts})

    # 错开启动：避免多个浏览器同时启动导致资源竞争
    if stagger_delay > 0:
        print(f"[{platform}] 等待 {stagger_delay:.1f}秒后启动（错开启动）...")
        await asyncio.sleep(stagger_delay)

    # 平台专属路径，通过环境变量传递给 llmchat_final
    # 优先读取 config.json 中 chrome_data_base_dir 配置（支持打包后复用 dev Chrome 会话）
    # 其次：frozen → EXE 同级目录；dev → 项目根目录
    chrome_data_base = config.config.get("chrome_data_base_dir", "")
    if chrome_data_base and Path(chrome_data_base).is_dir():
        base_dir = Path(chrome_data_base)
        print(f"[{platform}] 使用配置的 chrome_data_base_dir: {base_dir}")
    elif getattr(sys, 'frozen', False):
        base_dir = Path(sys.executable).parent
    else:
        base_dir = Path(__file__).parent.parent
    state_file = str(base_dir / "config" / f"browser_state_{platform}.json")
    data_dir   = str(base_dir / f"chrome_data_{platform}")
    # 确保 chrome_data 目录存在（不存在时 Chrome 静默失败不绑端口）
    os.makedirs(data_dir, exist_ok=True)

    # 设置环境变量，让 llmchat_final 使用平台专属路径
    env_backup = {}
    for k, v in [("LLMCHAT_STATE_FILE", state_file), ("LLMCHAT_DATA_DIR", data_dir)]:
        env_backup[k] = os.environ.get(k)
        os.environ[k] = v

    try:
        # llmchat_final 依赖全局变量，在并发调用时需要独立进程；
        # 此处简化为子进程调用避免全局状态冲突
        result = await _call_web_platform_subprocess(platform, prompt, state_file, data_dir, search_id)
        elapsed = round(time.time() - start_ts, 1)
        result["started_at"] = start_ts
        result["finished_at"] = time.time()
        result["elapsed"] = elapsed

        # 检测"复制按钮失败"：页面已响应但无法获取内容，自动重试1次
        if (result.get("status") == "error"
                and "COPY_FAILED" in (result.get("error") or "")
                and _auto_retry):
            print(f"[{platform}] 复制按钮定位失败，自动重试（仅1次）...")
            on_result(platform, {"status": "running", "content": None, "error": "复制按钮失败，自动重试中...",
                                 "started_at": start_ts})
            result = await _call_web_platform_subprocess(platform, prompt, state_file, data_dir, search_id)
            elapsed = round(time.time() - start_ts, 1)
            result["started_at"] = start_ts
            result["finished_at"] = time.time()
            result["elapsed"] = elapsed
            if result.get("status") == "error":
                # 重试仍然失败，附加提示
                result["error"] = (result.get("error") or "") + "\n（已自动重试1次仍失败，请手动检查平台页面）"

        on_result(platform, result)
        # 日志：调用完成
        content_len = len(result.get("content") or "")
        content_preview = (result.get("content") or "")[:100]
        print(f"[{platform}] ========== 调用完成 ==========", flush=True)
        print(f"[{platform}] 状态: {result.get('status')}, 内容长度: {content_len}", flush=True)
        if result.get("error"):
            print(f"[{platform}] 错误: {result.get('error')}", flush=True)
        if content_preview:
            print(f"[{platform}] 内容预览: {content_preview}...", flush=True)
    except Exception as e:
        elapsed = round(time.time() - start_ts, 1)
        print(f"[{platform}] 调用异常: {type(e).__name__}: {e}")
        on_result(platform, {"status": "error", "error": str(e), "started_at": start_ts, "finished_at": time.time(), "elapsed": elapsed})
    finally:
        # 清理：确保进程从字典中移除
        if search_id:
            key = (search_id, platform)
            with RUNNING_PROCESSES_LOCK:
                RUNNING_PROCESSES.pop(key, None)
        for k, v in env_backup.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


async def _call_web_platform_subprocess(platform: str, prompt: str,
                                         state_file: str, data_dir: str,
                                         search_id: str = None) -> dict:
    """通过子进程调用 llmchat_final，避免全局状态冲突

    Args:
        platform: 平台代码
        prompt: 用户输入
        state_file: 状态文件路径
        data_dir: Chrome 数据目录
        search_id: 搜索任务 ID（用于停止功能）
    """
    # 查找 llmchat_final.py：
    #   开发环境: libs/tokenless/llmchat_final.py
    #   Frozen:   _internal/scripts/llmchat_final.py 或 EXE 同级 scripts/
    llmchat_path = None
    search_paths = []
    is_frozen = getattr(sys, 'frozen', False)

    if is_frozen:
        _meipass = Path(getattr(sys, '_MEIPASS', ''))
        _exe_dir = Path(sys.executable).parent
        search_paths = [
            _meipass / "scripts" / "llmchat_final.py",
            _exe_dir / "_internal" / "scripts" / "llmchat_final.py",
            _exe_dir / "scripts" / "llmchat_final.py",
        ]
    else:
        _dev_libs = Path(__file__).parent.parent.parent / "libs" / "tokenless"
        search_paths = [
            _dev_libs / "llmchat_final.py",
            Path(__file__).parent / "llmchat_final.py",
        ]

    for p in search_paths:
        if p.exists():
            llmchat_path = p
            break

    if not llmchat_path:
        searched = ", ".join(str(p) for p in search_paths)
        return {"status": "error", "error": f"llmchat_final.py 未找到，搜索路径: {searched}"}

    env = os.environ.copy()
    env["LLMCHAT_STATE_FILE"] = state_file
    env["LLMCHAT_DATA_DIR"] = data_dir

    # macOS PyInstaller: 清理 DYLD_LIBRARY_PATH 等环境变量
    # 这些变量会被 subprocess 传给 Chrome，导致 Chrome 崩溃
    for key in list(env.keys()):
        if key.startswith(('DYLD_', '_MEIPASS', 'LD_LIBRARY')):
            del env[key]

    # 读取平台专属超时（优先 llm_platforms.XX.timeout → llm_chat.timeout → 360）
    plat_cfg = config.get_platform_config(platform) or {}
    plat_timeout = plat_cfg.get("timeout") or config.config.get("llm_chat", {}).get("timeout", 360)

    # Frozen 环境: 使用 EXE 本身作为入口，main.py 会检测参数并调用 llmchat_final
    # 开发环境: 使用 Python 解释器 + 脚本路径
    if is_frozen:
        # 打包后: EXE 会检测 --DS/--DB 等参数，自动调用 llmchat_final
        cmd = [
            sys.executable,
            f"--{platform}", "--data", prompt,
            "--timeout", str(plat_timeout)
        ]
    else:
        cmd = [
            sys.executable, str(llmchat_path),
            f"--{platform}", "--data", prompt,
            "--timeout", str(plat_timeout)
        ]

    print(f"[{platform}] 启动子进程: {' '.join(cmd[:2])} --{platform} --data ... --timeout {plat_timeout}")
    print(f"[{platform}] 状态文件: {state_file}")
    print(f"[{platform}] 数据目录: {data_dir}")

    start_time = asyncio.get_event_loop().time()
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            stdin=asyncio.subprocess.DEVNULL,  # 关闭 stdin，避免 "按回车退出" 阻塞
            env=env
        )

        # 存储进程引用（用于停止功能）
        if search_id:
            key = (search_id, platform)
            with RUNNING_PROCESSES_LOCK:
                RUNNING_PROCESSES[key] = {"proc": proc, "pid": proc.pid}

        # 外层 asyncio 超时 = 平台超时 + 60秒缓冲（留给子进程启动/关闭）
        outer_timeout = plat_timeout + 60
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=outer_timeout)
        except asyncio.TimeoutError:
            elapsed = asyncio.get_event_loop().time() - start_time
            # 超时：先尝试读取已有的 stderr，再杀进程
            print(f"[{platform}] 子进程超时({outer_timeout}秒)，已运行 {elapsed:.1f}秒，正在终止...")
            try:
                proc.kill()
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=5)
                err_output = stderr.decode("utf-8", errors="replace").strip() if stderr else ""
                if err_output:
                    for line in err_output.splitlines()[-15:]:
                        print(f"[{platform} stderr] {line}")
                err_hint = f"\n最后日志: {err_output[-500:]}" if err_output else ""
            except Exception as kill_err:
                err_hint = f"\n终止进程异常: {kill_err}"
            return {"status": "error", "error": f"调用超时（{outer_timeout}秒）{err_hint}"}

        elapsed = asyncio.get_event_loop().time() - start_time
        output = stdout.decode("utf-8", errors="replace")
        err_output = stderr.decode("utf-8", errors="replace").strip()

        # 转发子进程的关键日志到主进程终端
        # 策略：
        #   1. [性能] / [性能汇总] 行：全量转发，不受行数限制（用于性能分析）
        #   2. 其余行：转发末尾 80 行（保留调试上下文）
        if err_output:
            all_lines = err_output.splitlines()
            perf_lines = [l for l in all_lines if '[性能]' in l or '[性能汇总]' in l]
            tail_lines = all_lines[-80:]
            # 先打印所有性能行（去重，避免和 tail_lines 重复）
            tail_set = set(tail_lines)
            for line in perf_lines:
                if line not in tail_set:
                    print(f"[{platform} stderr] {line}")
            # 再打印末尾 80 行（含末尾的性能行）
            for line in tail_lines:
                print(f"[{platform} stderr] {line}")

        print(f"[{platform}] 子进程结束, exit_code={proc.returncode}, 耗时={elapsed:.1f}s, stdout={len(output)}字符")

        # 从输出中提取 ###RESULT### 标记的内容（llmchat_final 的输出格式）
        content = _extract_result_from_output(output)
        if content:
            # 检查是否为错误 JSON（复制按钮失败时 llmchat_final 保存的错误文件）
            if content.strip().startswith('{"error"') and "COPY_FAILED" in content:
                return {"status": "error", "error": "COPY_FAILED: 页面响应已完成但复制按钮定位失败"}
            return {"status": "done", "content": content}
        else:
            # 没有结果标记，返回最后几行 stdout 作为原始输出
            lines = [l for l in output.strip().splitlines() if l.strip()]
            raw = "\n".join(lines[-50:]) if lines else "(无输出)"  # 增加到 50 行，确保关键日志不被截断
            err_hint = f"\nstderr(末尾): {err_output[-1000:]}" if err_output else ""  # 增加到 1000 字符

            # 增强错误信息：检查常见问题
            error_analysis = ""
            if "COPY_FAILED" in output or "COPY_FAILED" in err_output:
                error_analysis = "\nCOPY_FAILED: 页面响应已完成但复制按钮定位失败"
            elif "BrokenPipeError" in err_output or "Broken pipe" in err_output:
                error_analysis = "\n[诊断] 管道断开，可能是父进程异常退出或浏览器启动失败"
            elif "连接失败" in err_output or "connect" in err_output.lower():
                error_analysis = "\n[诊断] 浏览器连接失败，可能是CDP端口问题"
            elif "启动失败" in err_output:
                error_analysis = "\n[诊断] 浏览器启动失败"

            return {"status": "error", "error": f"未找到结果标记{error_analysis}\n原始输出：\n{raw}{err_hint}"}
    except Exception as e:
        print(f"[{platform}] 子进程异常: {type(e).__name__}: {e}")
        return {"status": "error", "error": f"{type(e).__name__}: {e}"}


def _extract_result_from_output(output: str) -> Optional[str]:
    """从 llmchat_final 的 stdout 中提取结果内容"""
    # llmchat_final 保存结果到文件后输出 ###RESULT_PATH###:/path/to/file
    import re
    match = re.search(r'###RESULT_PATH###:(.+)', output)
    if match:
        result_path = match.group(1).strip()
        try:
            with open(result_path, "r", encoding="utf-8") as f:
                return f.read()
        except Exception:
            pass

    # 备用：查找 ###RESULT### 标记（如果有直接输出的版本）
    match2 = re.search(r'###RESULT###\n([\s\S]+?)###END###', output)
    if match2:
        return match2.group(1).strip()

    return None


async def run_multi_search(prompt: str, platforms: list, on_result: Callable, search_id: str = None):
    """
    并发搜索入口（带错开启动）

    Args:
        prompt: 用户输入的问题
        platforms: 平台列表，如 ["BO", "DS", "KM"]
        on_result: 回调函数 on_result(platform, result_dict)
                   result_dict: {"status": "done"|"error", "content": str, "error": str}
        search_id: 搜索任务 ID（用于停止功能）
    """
    # 分离 API 平台和 Web 平台
    api_platforms = [p for p in platforms if get_platform_type(p) == "api"]
    web_platforms = [p for p in platforms if get_platform_type(p) != "api"]

    # Web 平台 prompt 在开头追加约束指令（防止切换到文档生成等特殊模式）
    web_prompt = apply_web_prompt_constraint(prompt)
    if web_prompt != prompt:
        print(f"[搜索] Web 平台 prompt 已在开头追加约束指令")

    tasks = []

    # API 平台使用原始 prompt（API 不存在模式切换问题）
    for p in api_platforms:
        tasks.append(call_api_platform(p, prompt, on_result))

    # Web 平台使用追加后缀的 prompt，并错开启动
    STAGGER_INTERVAL = 1.0
    for idx, p in enumerate(web_platforms):
        stagger_delay = idx * STAGGER_INTERVAL
        tasks.append(call_web_platform(p, web_prompt, on_result, stagger_delay=stagger_delay, search_id=search_id))

    await asyncio.gather(*tasks, return_exceptions=True)


async def aggregate_results(platform_results: Dict[str, dict],
                             agg_platform: str = "BO",
                             agg_prompt_prefix: str = "",
                             prev_aggregate: str = "") -> Optional[str]:
    """
    聚合总结 + 差异分析

    Args:
        platform_results: {platform: {status, content, ...}}，首次传全量，增量时只传新增/变化的平台
        agg_platform: 用于聚合的平台（必须是 api 类型）
        agg_prompt_prefix: 聚合 prompt 前缀（不含平台回答部分），由调用方提供，不可为空
        prev_aggregate: 上次聚合结果（非空时为增量模式）

    Returns:
        聚合结果文本，失败返回 None
    """
    if not agg_prompt_prefix or not agg_prompt_prefix.strip():
        print("[聚合] 错误: agg_prompt_prefix 不能为空，调用方必须提供聚合 prompt")
        return None

    parts = []
    for p, r in platform_results.items():
        content = r.get("content") or "（无响应）"
        parts.append(f"【{p}的回答】\n{content}")

    combined = "\n\n".join(parts)
    print(f"[聚合] 平台数: {len(parts)}, 合并内容长度: {len(combined)} 字符")

    if prev_aggregate:
        # 增量模式：基于上次聚合结果，只补充新增内容
        agg_prompt = (
            "以下是已有的综合分析报告，请先阅读理解：\n\n"
            f"{prev_aggregate}\n\n"
            "---\n"
            "以下是新增的平台回答，请在已有报告基础上进行增量更新：\n"
            "1. 保留已有报告的结构和主体内容；\n"
            "2. 将新增回答中的增量信息补充到正文对应位置；\n"
            "3. 如有矛盾或过时信息，更新差异分析部分加以说明；\n"
            "4. 输出完整的更新后报告（不是差异说明，是完整报告）。\n\n"
            f"{combined}"
        )
    else:
        # 首次全量聚合
        agg_prompt = agg_prompt_prefix.strip() + "\n\n" + combined

    print(f"[聚合] 聚合 Prompt 总长度: {len(agg_prompt)} 字符")

    # 单次 API 调用超时（聚合内容可能很大，需要较长时间）
    agg_timeout = config.config.get("search", {}).get("agg_timeout", 360)

    max_retries = 2
    for attempt in range(1, max_retries + 1):
        try:
            async with UnifiedAPIClient(agg_platform) as client:
                # 临时覆盖 timeout 为聚合专用超时
                client.timeout = agg_timeout
                print(f"[聚合] 第{attempt}次调用，超时: {agg_timeout}秒")
                result = await client.call_api([{"role": "user", "content": agg_prompt}])
            if result:
                return result
            print(f"[聚合] 第{attempt}次调用返回空内容")
        except Exception as e:
            print(f"[聚合] 第{attempt}次调用失败: {e}")
        if attempt < max_retries:
            await asyncio.sleep(2)
    print(f"[聚合] {max_retries}次重试均失败")
    return None


async def generate_suggestions(aggregate_content: str, original_prompt: str,
                                agg_platform: str = "BO") -> list:
    """
    基于聚合结果生成3-4个建议的后续问题

    Args:
        aggregate_content: 聚合分析的结果文本
        original_prompt: 用户原始问题
        agg_platform: 用于生成建议的平台（必须是 api 类型）

    Returns:
        建议问题列表，失败返回空列表
    """
    suggestion_prompt = (
        "基于以下问题和综合答案，请给出3-4个有价值的后续深入问题建议。\n"
        "只输出问题列表，每行一个问题，不要编号，不要解释。\n\n"
        f"原始问题：{original_prompt}\n\n"
        f"综合答案：{aggregate_content}"
    )

    max_retries = 2
    for attempt in range(1, max_retries + 1):
        try:
            async with UnifiedAPIClient(agg_platform) as client:
                result = await client.call_api([{"role": "user", "content": suggestion_prompt}])
            if not result:
                print(f"[建议] 第{attempt}次调用返回空内容")
                if attempt < max_retries:
                    await asyncio.sleep(2)
                continue
            # 按行分割，去空行和编号前缀
            lines = [l.strip() for l in result.strip().splitlines() if l.strip()]
            # 去掉常见编号前缀：1. 2. 3. 或 1、2、3、或 - 等
            import re
            cleaned = []
            for line in lines:
                line = re.sub(r'^[\d]+[.、)\]]\s*', '', line)
                line = re.sub(r'^[-*·]\s*', '', line)
                line = line.strip()
                if line:
                    cleaned.append(line)
            return cleaned[:4]  # 最多4个
        except Exception as e:
            print(f"[建议] 第{attempt}次调用失败: {e}")
            if attempt < max_retries:
                await asyncio.sleep(2)
    return []
