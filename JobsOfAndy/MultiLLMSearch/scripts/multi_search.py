#!/usr/bin/env python3
"""
multi_search.py — 多平台并发搜索核心逻辑

支持：
- API 平台（hybrid）：直接调用 llmapi_v10.UnifiedAPIClient，天然并发
- Web 平台（DB/QW/GPT/GM）：各自独立 Chrome 实例，asyncio.gather 并发
- Hybrid 平台（DS/KM/GLM/MM/CD）：优先 API，失败 fallback 到 Web
  - 通过 LLMCHAT_STATE_FILE / LLMCHAT_DATA_DIR 环境变量实现进程隔离
"""

import asyncio
import json
import os
import subprocess
import sys
import time
import signal
import threading
from pathlib import Path
from typing import Dict, Callable, Optional

# 模块导入：
# - 开发环境: pip install -e JobsOfAndy/libs/
# - PyInstaller frozen: libs 由 pip 包自动包含
from libs import llmapi_v10
from libs import config_loader

config = config_loader.ConfigLoader("multi_search")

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
                # shell=False + 列表传参 + CREATE_NO_WINDOW，避免弹出 cmd.exe 窗口
                subprocess.run(['taskkill', '/F', '/PID', str(pid)], capture_output=True, timeout=5,
                               creationflags=subprocess.CREATE_NO_WINDOW)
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
        async with llmapi_v10.UnifiedAPIClient(platform) as client:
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
                            search_id: str = None, timeout: int = None,
                            force_refresh: bool = False):
    """调用 Web 类型平台（独立 Chrome 实例）

    Args:
        platform: 平台代码
        prompt: 用户输入
        on_result: 结果回调
        stagger_delay: 错开启动延迟（秒），避免多个浏览器同时启动
        _auto_retry: 内部参数，复制按钮失败时是否自动重试（仅限1次）
        search_id: 搜索任务 ID（用于停止功能）
        timeout: 自定义超时（秒），None 时从配置读取
        force_refresh: 强制刷新页面（用户手动重试时使用）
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

    # Plan B 判断是否需要刷新页面：
    #   1. 用户手动重试（force_refresh=True）→ 刷新
    #   2. 首次搜索（状态文件无 last_search_time）→ 刷新
    #   3. 距上次搜索超过 60 分钟（硬上限保底）→ 刷新
    #   4. user_msg_count ≥ 5 且 idle ≥ 12 分钟（Plan B 核心）→ 刷新
    #   否则 → 不刷新（保留对话上下文，避免连续追问被打断）
    REFRESH_INTERVAL = 3600           # 60 分钟硬上限
    PLAN_B_COUNT = 5                  # 累积 5 条用户消息
    PLAN_B_IDLE = 720                 # 12 分钟空闲窗口
    need_refresh = force_refresh      # 强制刷新优先
    refresh_reason = "用户手动重试" if force_refresh else None
    if not need_refresh:
        try:
            state_data = {}
            if os.path.exists(state_file):
                with open(state_file, "r", encoding="utf-8") as f:
                    state_data = json.load(f)
            last_search_time = state_data.get("last_search_time", 0)
            user_msg_count = state_data.get("user_msg_count", 0)
            idle_secs = (time.time() - last_search_time) if last_search_time else 0
            if not last_search_time:
                need_refresh = True
                refresh_reason = "首次搜索"
            elif idle_secs >= REFRESH_INTERVAL:
                need_refresh = True
                refresh_reason = f"距上次 {int(idle_secs)}s ≥ 60min（硬上限保底）"
            elif user_msg_count >= PLAN_B_COUNT and idle_secs >= PLAN_B_IDLE:
                need_refresh = True
                refresh_reason = f"累积 {user_msg_count} 条且停顿 {int(idle_secs)}s（Plan B: N≥{PLAN_B_COUNT} 且 idle≥12min）"
            else:
                need_refresh = False
                print(f"[{platform}] 保持会话：距上次 {int(idle_secs)}s，累积 {user_msg_count} 条")
        except Exception as e:
            need_refresh = True
            refresh_reason = f"状态文件读取异常（{type(e).__name__}），安全起见刷新"
    if need_refresh and refresh_reason:
        print(f"[{platform}] {refresh_reason}，将刷新页面")

    # 设置环境变量，让 llmchat_final 使用平台专属路径
    env_backup = {}
    for k, v in [("LLMCHAT_STATE_FILE", state_file), ("LLMCHAT_DATA_DIR", data_dir)]:
        env_backup[k] = os.environ.get(k)
        os.environ[k] = v

    try:
        # llmchat_final 依赖全局变量，在并发调用时需要独立进程；
        # 此处简化为子进程调用避免全局状态冲突
        result = await _call_web_platform_subprocess(
            platform, prompt, state_file, data_dir, search_id,
            timeout=timeout,
            extra_args=["--refresh-page"] if need_refresh else None)
        elapsed = round(time.time() - start_ts, 1)
        result["started_at"] = start_ts
        result["finished_at"] = time.time()
        result["elapsed"] = elapsed

        # 检测"复制按钮失败"：页面已响应但无法获取内容，自动重试1次
        # 注意：重试子进程使用独立数据目录（data_dir + "_retry"），
        # 避免两个子进程共享同一 chrome_data 目录导致竞态条件：
        #   原始子进程的 deep cleanup (shutil.rmtree chrome_data) 会删除 Chrome profile，
        #   导致重试子进程的 Chrome 实例崩溃，输入框无法定位。
        #   独立目录 = 隔离清理风险 + 重试成功率提升。
        if (result.get("status") == "error"
                and "COPY_FAILED" in (result.get("error") or "")
                and _auto_retry):
            print(f"[{platform}] 复制按钮定位失败，自动重试（仅1次）...")
            on_result(platform, {"status": "running", "content": None, "error": "复制按钮失败，自动重试中...",
                                 "started_at": start_ts})
            # 重试策略：使用独立数据目录（chrome_data_{platform}_retry），
            # 避免与原始子进程的 chrome_data 目录冲突。
            # 传递 --refresh-page 强制刷新页面，避免复用异常 session 后的页面状态。
            retry_data_dir = data_dir.rstrip("\\/") + "_retry"
            retry_state_file = state_file.replace(".json", "_retry.json")
            os.makedirs(retry_data_dir, exist_ok=True)
            print(f"[{platform}] 重试模式：独立数据目录 {retry_data_dir}，强制刷新页面...")
            result = await _call_web_platform_subprocess(
                platform, prompt, retry_state_file, retry_data_dir, search_id,
                timeout=timeout, extra_args=["--refresh-page"])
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
        # 更新 last_search_time 与 user_msg_count（无论成功/失败都记录，供下次判断）
        # - need_refresh=True：本次开启了新会话，计数重置为 1（本次就是第 1 条）
        # - need_refresh=False：复用会话，计数 +1
        try:
            state_data = {}
            if os.path.exists(state_file):
                with open(state_file, "r", encoding="utf-8") as f:
                    state_data = json.load(f)
            state_data["last_search_time"] = time.time()
            if need_refresh:
                state_data["user_msg_count"] = 1
            else:
                state_data["user_msg_count"] = state_data.get("user_msg_count", 0) + 1
            with open(state_file, "w", encoding="utf-8") as f:
                json.dump(state_data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[{platform}] 更新 state 文件失败: {e}")


class _StderrCollector:
    """实时收集子进程 stderr，同时通过 print() 写入主进程日志（准实时）"""
    def __init__(self, platform):
        self.platform = platform
        self.lines = []

    async def read_stream(self, stream):
        try:
            while True:
                line = await stream.readline()
                if not line:
                    break
                text = line.decode("utf-8", errors="replace").rstrip("\n\r")
                if text:
                    self.lines.append(text)
                    print(f"[{self.platform} stderr] {text}")
        except Exception:
            pass

    def get_output(self):
        return "\n".join(self.lines)


def _kill_process_subtree(pid: int):
    """Kill a process and all its descendants (targeting Chrome orphans left by Playwright).

    On timeout, proc.kill() only kills the Python wrapper subprocess but NOT the
    Chrome subprocesses it spawned via Playwright. This produces zombie Chrome
    processes that accumulate across rounds and exhaust CDP ports 9222-9299.
    """
    try:
        if sys.platform == "win32":
            # /T flag terminates the entire process tree (parent + all children)
            subprocess.run(
                ['taskkill', '/F', '/T', '/PID', str(pid)],
                capture_output=True, timeout=10,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
        else:
            # Linux: kill children first via pkill, then parent
            subprocess.run(['pkill', '-P', str(pid)], capture_output=True, timeout=5)
            time.sleep(0.5)
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    except Exception:
        pass


async def _call_web_platform_subprocess(platform: str, prompt: str,
                                         state_file: str, data_dir: str,
                                         search_id: str = None,
                                         timeout: int = None,
                                         extra_args: list = None) -> dict:
    """通过子进程调用 llmchat_final，避免全局状态冲突

    Args:
        platform: 平台代码
        prompt: 用户输入
        state_file: 状态文件路径
        data_dir: Chrome 数据目录
        search_id: 搜索任务 ID（用于停止功能）
        timeout: 自定义超时（秒），None 时从配置读取
        extra_args: 额外命令行参数列表（如 ["--refresh-page"]）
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

    # 读取平台专属超时：传入参数 > 配置 > 默认 360
    if timeout is not None and timeout > 0:
        plat_timeout = timeout
    else:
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

    # 追加额外参数（如 --refresh-page）
    if extra_args:
        cmd.extend(extra_args)

    print(f"[{platform}] 启动子进程: {' '.join(cmd[:2])} --{platform} --data ... --timeout {plat_timeout}")
    print(f"[{platform}] 状态文件: {state_file}")
    print(f"[{platform}] 数据目录: {data_dir}")

    start_time = asyncio.get_event_loop().time()
    try:
        # Windows: 禁止子进程弹出控制台窗口（避免多个平台同时启动时闪现黑窗）
        proc_kwargs = {}
        if sys.platform == "win32":
            proc_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            stdin=asyncio.subprocess.DEVNULL,  # 关闭 stdin，避免 "按回车退出" 阻塞
            env=env,
            **proc_kwargs
        )

        # 存储进程引用（用于停止功能）
        if search_id:
            key = (search_id, platform)
            with RUNNING_PROCESSES_LOCK:
                RUNNING_PROCESSES[key] = {"proc": proc, "pid": proc.pid}

        # ===== 流式读取：stderr 实时转发到主进程日志，stdout 累积用于提取结果 =====
        stderr_collector = _StderrCollector(platform)
        stdout_task = asyncio.create_task(proc.stdout.read())
        stderr_task = asyncio.create_task(stderr_collector.read_stream(proc.stderr))

        outer_timeout = plat_timeout + 60
        try:
            stdout = await asyncio.wait_for(stdout_task, timeout=outer_timeout)
            # stdout 完成后，给 stderr 一小段时间收尾
            try:
                await asyncio.wait_for(stderr_task, timeout=5)
            except asyncio.TimeoutError:
                stderr_task.cancel()
        except asyncio.TimeoutError:
            elapsed = asyncio.get_event_loop().time() - start_time
            print(f"[{platform}] 子进程超时({outer_timeout}秒)，已运行 {elapsed:.1f}秒，正在终止...")
            stdout_task.cancel()
            stderr_task.cancel()
            try:
                _kill_process_subtree(proc.pid)
                await asyncio.wait_for(proc.wait(), timeout=5)
            except Exception:
                pass
            err_output = stderr_collector.get_output()
            stage_timing = _extract_stage_timing(err_output)
            err_hint = f"\n最后日志: {err_output[-500:]}" if err_output else ""
            return {"status": "error", "error": f"调用超时（{outer_timeout}秒）{err_hint}", "stage_timing": stage_timing}

        # 确认子进程退出码：stdout 关闭不保证 returncode 已设置，显式 wait() 获取
        try:
            await asyncio.wait_for(proc.wait(), timeout=5)
        except asyncio.TimeoutError:
            pass

        elapsed = asyncio.get_event_loop().time() - start_time
        output = stdout.decode("utf-8", errors="replace")
        err_output = stderr_collector.get_output()

        print(f"[{platform}] 子进程完成, exit_code={proc.returncode}, 耗时={elapsed:.1f}s, stdout={len(output)}字符")

        # 清理子进程树：仅在异常退出时回收 Chrome 孤儿进程
        # 正常退出 (returncode=0) 时 llmchat_final 已调用 close(keep_browser=True)
        # 保留了 Chrome 进程供下一轮复用，不应杀进程树
        # None != 0 为 True，所以 returncode 未设置时也会执行清理（安全兜底）
        if proc.returncode != 0:
            try:
                _kill_process_subtree(proc.pid)
            except Exception:
                pass

        # 从输出中提取 ###RESULT### 标记的内容（llmchat_final 的输出格式）
        content = _extract_result_from_output(output)

        # 从 stderr 提取各平台节点耗时（复用 llmchat_final 已有 [性能] 埋点）
        stage_timing = _extract_stage_timing(err_output)
        if stage_timing:
            print(f"[{platform}] 节点耗时: {json.dumps({k: v for k, v in stage_timing.items() if k != '_raw'}, ensure_ascii=False)}")

        if content:
            # 检查是否为错误 JSON（复制按钮失败时 llmchat_final 保存的错误文件）
            if content.strip().startswith('{"error"') and "COPY_FAILED" in content:
                return {"status": "error", "error": "COPY_FAILED: 页面响应已完成但复制按钮定位失败", "stage_timing": stage_timing}
            return {"status": "done", "content": content, "stage_timing": stage_timing}
        else:
            # 没有结果标记，返回最后几行 stdout 作为原始输出
            lines = [l for l in output.strip().splitlines() if l.strip()]
            raw = "\n".join(lines[-50:]) if lines else "(无输出)"  # 增加到 50 行，确保关键日志不被截断
            err_hint = f"\nstderr(末尾): {err_output[-1000:]}" if err_output else ""  # 增加到 1000 字符

            # 增强错误信息：检查常见问题
            error_analysis = ""

            # 优先解析 MONITOR 错误标记（llmchat_final 输出的结构化错误）
            monitor_error = _extract_monitor_error(output, err_output)
            if monitor_error:
                error_analysis = monitor_error
            elif "COPY_FAILED" in output or "COPY_FAILED" in err_output:
                error_analysis = "\nCOPY_FAILED: 页面响应已完成但复制按钮定位失败"
            elif "BrokenPipeError" in err_output or "Broken pipe" in err_output:
                error_analysis = "\n[诊断] 管道断开，可能是父进程异常退出或浏览器启动失败"
            elif "连接失败" in err_output:
                # 仅匹配中文"连接失败"，不扫描英文"connect"关键词。
                # Chrome --enable-logging --v=1 会产生大量含 "connect" 的 verbose 日志
                # （如 "Failed to connect to MCS endpoint"），这些是 Chrome 内部诊断信息，
                # 并非 CDP 端口连接失败。英文关键词匹配无法通过黑名单穷举排除。
                # 真实 CDP 连接失败通过 ###MONITOR### 结构化标记捕获。
                error_analysis = "\n[诊断] 浏览器连接失败，可能是CDP端口问题"
            elif "启动失败" in err_output:
                error_analysis = "\n[诊断] 浏览器启动失败"

            return {"status": "error", "error": f"未找到结果标记{error_analysis}\n原始输出：\n{raw}{err_hint}", "stage_timing": stage_timing}
    except Exception as e:
        print(f"[{platform}] 子进程异常: {type(e).__name__}: {e}")
        return {"status": "error", "error": f"{type(e).__name__}: {e}"}


def _extract_stage_timing(err_output: str) -> dict:
    """从 llmchat_final 的 stderr 中提取 [性能] 各节点耗时

    复用 llmchat_final.py 已有的性能埋点标记（不新增埋点），解析格式：
      [性能] xxx耗时: Nms
      或  [性能] xxx耗时: Nms（后缀）

    Returns:
        {"input_locate_ms": N, "fill_submit_ms": N,
         "wait_response_ms": N, "detection_overhead_ms": N, "copy_find_ms": N,
         "_raw": {"中文节点名": ms, ...}}   # _raw 包含所有原始标记
    """
    if not err_output:
        return {}

    import re
    # 匹配 [性能] xxx耗时: Nms 或 [性能] xxx耗时: Nms（后缀）
    pattern = re.compile(r'\[性能\]\s*(.+?)耗时:\s*(\d+)ms')
    matches = pattern.findall(err_output)

    if not matches:
        return {}

    # 按名称取最后一次出现的值（后续标记覆盖前面的）
    raw = {}
    for name, ms_str in matches:
        try:
            raw[name.strip()] = int(ms_str)
        except ValueError:
            pass

    # 映射到 4 个标准阶段
    stage_map = {
        "输入框定位": "input_locate_ms",
        "填写提交": "fill_submit_ms",
        "等待响应": "wait_response_ms",
	        "检测开销": "detection_overhead_ms",
        "复制按钮查找": "copy_find_ms",
        "复制": "copy_find_ms",       # 部分平台简写
        "复制按钮查找总": "copy_total_ms",
    }

    result = {"_raw": raw}
    for cn_name, en_key in stage_map.items():
        if cn_name in raw:
            result[en_key] = raw[cn_name]

    return result


def _extract_monitor_error(output: str, err_output: str) -> str:
    """从 llmchat_final 的 stdout 中提取 ###MONITOR### 错误标记，返回诊断信息

    MONITOR 错误标记格式:
      ###MONITOR###{"stage":"error","platform":"X","time":N,"error":"error_type"}

    返回格式:
      "\\n[诊断] MONITOR错误: error_type (耗时 Ns)"
    或空字符串（无错误标记时）
    """
    combined = output + "\n" + err_output
    import re
    # 匹配 ###MONITOR###{"stage":"error",...}
    monitor_pattern = re.compile(r'###MONITOR###\s*(\{(?:[^{}]|"(?:\\.|[^"\\])*")*\})')
    for match in monitor_pattern.finditer(combined):
        try:
            data = json.loads(match.group(1))
            if data.get("stage") == "error":
                err_type = data.get("error", "unknown")
                err_time = data.get("time", 0)
                platform = data.get("platform", "?")
                return f"\n[诊断] MONITOR:{platform} {err_type} (耗时 {err_time:.0f}s)"
        except (json.JSONDecodeError, KeyError):
            continue
    return ""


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


async def call_hybrid_platform(platform: str, prompt: str, on_result: Callable,
                                stagger_delay: float = 0, search_id: str = None):
    """Hybrid 平台：优先使用 API 模式，API 失败时 fallback 到 Web 模式

    工作流程：
    1. 先尝试 API 模式（使用原始 prompt，API 不存在模式切换问题）
    2. 如果 API 返回 done，直接结束
    3. 如果 API 返回 error，重置状态为 running 并 fallback 到 Web 模式
    4. Web 模式使用追加约束指令的 prompt，且超时重新计算（避免 API 耗时挤占 Web 时间）

    Args:
        platform: 平台代码（如 "DS", "KM"）
        prompt: 用户原始输入
        on_result: 结果回调
        stagger_delay: Web fallback 时的错开启动延迟
        search_id: 搜索任务 ID（用于停止功能）
    """
    # 总超时：取平台配置或默认 480s
    plat_cfg = config.get_platform_config(platform) or {}
    total_timeout = plat_cfg.get("timeout") or config.config.get("llm_chat", {}).get("timeout", 480)

    # 第1步：尝试 API 模式
    api_start = time.time()
    api_success = False
    api_result = None

    def _api_callback(p, r):
        nonlocal api_success, api_result
        api_result = r
        if r.get("status") == "done":
            api_success = True
        on_result(p, r)

    await call_api_platform(platform, prompt, _api_callback)

    if api_success:
        print(f"[{platform}] API 模式成功，无需 fallback")
        return

    # API 失败，计算 Web 可用时间（重新计时，避免 API 耗时挤占）
    api_elapsed = time.time() - api_start
    web_timeout = max(60, int(total_timeout - api_elapsed))  # 最少给 60s
    print(f"[{platform}] API 模式失败（耗时 {api_elapsed:.1f}s），fallback 到 Web 模式，Web 可用时间: {web_timeout}s")

    # 重置状态为 running，避免 UI 卡在 error 状态
    on_result(platform, {"status": "running", "content": None, "error": None,
                         "message": f"API 失败（{api_elapsed:.0f}s），正在尝试 Web 模式（剩余 {web_timeout}s）..."})

    web_prompt = apply_web_prompt_constraint(prompt)

    # 包装 on_result，在 Web fallback 成功时标记 mode=web
    def _web_on_result(p, r):
        if r.get("status") == "done":
            r = dict(r)
            r["mode"] = "web"
        on_result(p, r)

    await call_web_platform(platform, web_prompt, _web_on_result,
                            stagger_delay=stagger_delay, search_id=search_id,
                            timeout=web_timeout)


async def run_multi_search(prompt: str, platforms: list, on_result: Callable, search_id: str = None, platform_modes: dict = None):
    """
    并发搜索入口（带错开启动，支持用户选择 API/WEB 模式）

    Args:
        prompt: 用户输入的问题
        platforms: 平台列表，如 ["DS", "KM", "DB"]
        on_result: 回调函数 on_result(platform, result_dict)
                   result_dict: {"status": "done"|"error", "content": str, "error": str}
        search_id: 搜索任务 ID（用于停止功能）
        platform_modes: 用户选择的模式映射，如 {"DS": "api", "CD": "web"}
    """
    platform_modes = platform_modes or {}

    # Web 平台 prompt 在开头追加约束指令（防止切换到文档生成等特殊模式）
    web_prompt = apply_web_prompt_constraint(prompt)
    if web_prompt != prompt:
        print(f"[搜索] Web 平台 prompt 已在开头追加约束指令")

    tasks = []
    stagger_idx = 0
    STAGGER_INTERVAL = 0.5

    for p in platforms:
        p_type = get_platform_type(p)
        user_mode = platform_modes.get(p)
        stagger_delay = stagger_idx * STAGGER_INTERVAL

        if p_type == "hybrid":
            if user_mode == "web":
                # 用户选择 Web 模式，直接走 Web（不尝试 API）
                print(f"[搜索] {p} 用户选择 WEB 模式，直接调用 Web")
                tasks.append(call_web_platform(p, web_prompt, on_result,
                                               stagger_delay=stagger_delay, search_id=search_id))
            else:
                # 默认 API 模式（含 fallback Web）
                tasks.append(call_hybrid_platform(p, prompt, on_result,
                                                  stagger_delay=stagger_delay, search_id=search_id))
        elif p_type == "api":
            tasks.append(call_api_platform(p, prompt, on_result))
        else:
            # Web-only 平台
            tasks.append(call_web_platform(p, web_prompt, on_result,
                                           stagger_delay=stagger_delay, search_id=search_id))

        # 只有 Web 类调用需要错开（API 调用很快，不需要错开）
        if p_type != "api" or (p_type == "hybrid" and user_mode == "web"):
            stagger_idx += 1

    await asyncio.gather(*tasks, return_exceptions=True)


async def aggregate_results(platform_results: Dict[str, dict],
                             agg_platform: str = "DS",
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
            async with llmapi_v10.UnifiedAPIClient(agg_platform) as client:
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
                                agg_platform: str = "DS") -> list:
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
            async with llmapi_v10.UnifiedAPIClient(agg_platform) as client:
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
