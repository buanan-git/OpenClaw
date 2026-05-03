#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Multi-LLM-Search — 多平台并发对比搜索工具
同一问题并发发给多个 LLM，分栏展示响应，再聚合总结+差异分析

运行方式：python main.py
访问地址：http://localhost:8082
"""

import os
import sys
import json
import time
import uuid
import re
import threading
import asyncio
import webbrowser
import subprocess
import platform
import shutil
from datetime import datetime
from pathlib import Path
from http.server import BaseHTTPRequestHandler
from socketserver import ThreadingTCPServer

# ==================== 路径配置（简化版：单一配置来源） ====================
# 设计原则：
#   1. 配置文件只在 EXE 同级 config/config.json（唯一可写来源）
#   2. 首次运行时，如果不存在，从 _internal/config/ 复制模板
#   3. 所有组件读写同一文件，无同步问题

_IS_FROZEN = getattr(sys, 'frozen', False)

if _IS_FROZEN:
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
    _RESOURCE_DIR = getattr(sys, '_MEIPASS', BASE_DIR)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    _RESOURCE_DIR = BASE_DIR

SCRIPTS_DIR = os.path.join(BASE_DIR, "scripts")
CONFIG_DIR = os.path.join(BASE_DIR, "config")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")

# 确保 config/ 存在于可写位置
# 如果 EXE 同级没有 config/，从 _internal/config/ 复制模板
if not os.path.exists(CONFIG_FILE):
    _template_config = os.path.join(_RESOURCE_DIR, "config", "config.json")
    if os.path.exists(_template_config):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        import shutil as _shutil
        _shutil.copy2(_template_config, CONFIG_FILE)
        print(f"[启动] 已从模板创建配置文件: {CONFIG_FILE}")

# 设置 PROJECT_ROOT 环境变量（ConfigLoader 依赖此变量）
os.environ["PROJECT_ROOT"] = BASE_DIR

# 模块搜索路径
# Frozen 环境: scripts/ 在 _internal/scripts/ 下（PyInstaller --add-data）
# 开发环境: libs/tokenless/ 和 libs/browser/ 是共享库源目录
if _IS_FROZEN:
    # PyInstaller: 资源在 _MEIPASS/scripts/ 下
    _frozen_scripts = os.path.join(_RESOURCE_DIR, "scripts")
    if _frozen_scripts not in sys.path:
        sys.path.insert(0, _frozen_scripts)
    if SCRIPTS_DIR not in sys.path:
        sys.path.insert(0, SCRIPTS_DIR)
else:
    # 开发环境: 共享库直接从 libs/ 加载
    _libs_tokenless = str(Path(BASE_DIR).parent / "libs" / "tokenless")
    if os.path.isdir(_libs_tokenless) and _libs_tokenless not in sys.path:
        sys.path.insert(0, _libs_tokenless)
    _libs_browser = str(Path(BASE_DIR).parent / "libs" / "browser")
    if os.path.isdir(_libs_browser) and _libs_browser not in sys.path:
        sys.path.insert(0, _libs_browser)
    if SCRIPTS_DIR not in sys.path:
        sys.path.insert(0, SCRIPTS_DIR)

# ==================== 读取配置 ====================
def load_config():
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

PORT = 8082

# ==================== 默认聚合 Prompt（唯一来源） ====================
DEFAULT_AGG_PROMPT = (
    "以下是多个大模型对同一问题的回答，请完成阅读理解之后，严格遵守如下要求形成一份信息聚合报告。\n"
    "结构上分为：标题、引言、正文、差异分析三部分；\n"
    "开头不要有废话，就是以总结性标题为开头。\n"
    "引言：首先原文展示用户Prompt，然后说明以下聚合报告的信息来源、聚合策略、根据结构完整、时效强、信息详细、逻辑清晰以及优中选优最符合用户请求的原则选定的基准版本；\n"
    "正文：请严格保持基准版本基本不变，在此基准版本上博采众长，追加补充其他各个平台答复中的增量信息，摒弃其中互相矛盾、错误、重复的信息；\n"
    "差异化分析：简要指出各平台回答的主要思路和优缺点，以及聚合内容的优势之处，关键性的聚合、变化和优化，并提供给用户阅读建议；\n"
    "请严格按照上述要求进行答复。"
)

# ==================== 日志自动保存 ====================
# 日志写入 releaseLog/win-log (mac-log)，不随 build 产物清理（面向开发阶段）
_log_subdir = "mac-log" if sys.platform == "darwin" else "win-log"
if _IS_FROZEN:
    # EXE 在 release/MultiLLMSearch_vX_platform/ 下，上两级为项目根（MultiLLMSearch/）
    _PROJECT_DIR = os.path.dirname(os.path.dirname(BASE_DIR))
else:
    _PROJECT_DIR = BASE_DIR
LOGS_DIR = os.path.join(_PROJECT_DIR, "releaseLog", _log_subdir)
LOG_FILE = None  # 在 main() 中初始化


class _LogManager:
    """单例日志文件管理器，统一处理文件句柄、轮转和同步。

    解决 TeeOutput 多实例共享文件但各自为政的问题：
    stdout 和 stderr 两个 TeeOutput 都通过此单例写入同一文件，
    轮转状态全局一致，避免一个实例轮转后另一个仍写旧句柄。
    """
    _instance = None
    _lock = threading.Lock()
    MAX_LOG_SIZE = 100 * 1024          # 100KB
    FSYNC_INTERVAL = 1.0               # 秒，降低 fsync 频率

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._log_file = None
            cls._instance._log_path = None
            cls._instance._seq = 0
            cls._instance._last_fsync = 0
        return cls._instance

    def open(self, path):
        with self._lock:
            if self._log_file:
                try:
                    self._log_file.close()
                except Exception:
                    pass
            self._log_path = path
            self._seq = 0
            self._last_fsync = 0
            self._log_file = open(path, "a", encoding="utf-8")
            return self._log_file

    def write(self, text):
        with self._lock:
            if not self._log_file:
                return
            try:
                # 检查轮转
                if os.path.exists(self._log_path):
                    size = os.path.getsize(self._log_path)
                    if size >= self.MAX_LOG_SIZE:
                        self._log_file.close()
                        self._seq += 1
                        base, ext = os.path.splitext(self._log_path)
                        new_path = f"{base}_{self._seq}{ext}"
                        self._log_path = new_path
                        self._log_file = open(new_path, "a", encoding="utf-8")

                self._log_file.write(text)
                self._log_file.flush()

                # 定时 fsync，避免每次 write 都磁盘 I/O
                now = time.time()
                if now - self._last_fsync >= self.FSYNC_INTERVAL:
                    os.fsync(self._log_file.fileno())
                    self._last_fsync = now
            except Exception:
                pass

    def flush_and_fsync(self):
        with self._lock:
            if self._log_file:
                try:
                    self._log_file.flush()
                    os.fsync(self._log_file.fileno())
                    self._last_fsync = time.time()
                except Exception:
                    pass

    def close(self):
        with self._lock:
            if self._log_file:
                try:
                    self._log_file.close()
                except Exception:
                    pass
                self._log_file = None
                self._log_path = None


class TeeOutput:
    """将输出同时写入控制台和日志文件（通过 _LogManager 单例）"""

    def __init__(self, original_stream):
        self.original = original_stream  # noconsole 模式下为 None
        self._mgr = _LogManager()

    def write(self, text):
        # 写入控制台（noconsole 时 original 为 None，跳过）
        if self.original is not None:
            try:
                self.original.write(text)
                self.original.flush()
            except Exception:
                pass
        # 写入日志文件（由单例统一处理轮转和 fsync）
        self._mgr.write(text)

    def flush(self):
        if self.original is not None:
            try:
                self.original.flush()
            except Exception:
                pass
        self._mgr.flush_and_fsync()


def _init_logging():
    """初始化日志系统：创建日志目录，打开日志文件，重定向 stdout/stderr"""
    global LOG_FILE
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        # 清理历史日志（保留最近 20 个，因启用轮转后文件数会增多）
        _cleanup_old_logs(LOGS_DIR, keep=20)
        # 日志文件名包含启动时间
        log_filename = f"main_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
        log_path = os.path.join(LOGS_DIR, log_filename)

        mgr = _LogManager()
        LOG_FILE = mgr.open(log_path)

        # 重定向 stdout 和 stderr（两者通过同一 _LogManager 单例写入）
        sys.stdout = TeeOutput(sys.stdout)
        sys.stderr = TeeOutput(sys.stderr)

        print(f"[日志] 日志文件: {log_path}")
        return log_path
    except Exception as e:
        print(f"[日志] 初始化失败: {e}")
        return None


def _cleanup_old_logs(log_dir, keep=20):
    """清理历史日志文件，只保留最近的 keep 个"""
    try:
        log_files = [
            os.path.join(log_dir, f)
            for f in os.listdir(log_dir)
            if f.startswith("main_") and f.endswith(".log")
        ]
        log_files.sort(key=os.path.getmtime, reverse=True)
        for old_file in log_files[keep:]:
            try:
                os.remove(old_file)
            except Exception:
                pass
    except Exception:
        pass


def _close_logging():
    """关闭日志文件"""
    global LOG_FILE
    mgr = _LogManager()
    mgr.close()
    LOG_FILE = None


# ==================== 持久化存储 ====================
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
SESSION_DIR = os.path.join(OUTPUT_DIR, f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
SEARCH_COUNTER = 0
SEARCH_COUNTER_LOCK = threading.Lock()


def _prompt_summary(prompt_text):
    """从 prompt 中提取关键词作为目录名摘要（本地处理，不调用 LLM）"""
    text = prompt_text.strip()
    # 去掉常见角色设定前缀（"你是...，请..."  "作为...，请..."）
    text = re.sub(r'^(你是|作为|假设你是|请以).{0,50}?[，,。.；;]\s*', '', text)
    # 去掉"请"开头的动词短语（"请分析" → "分析"）
    text = re.sub(r'^请\s*', '', text)
    # 取第一个问句或第一句话
    first_sentence = re.split(r'[？?！!。.\n]', text)[0].strip()
    # 限制长度，取前30字
    summary = first_sentence[:30] if first_sentence else text[:30]
    return summary or "query"


def _extract_title_from_content(content):
    """从响应内容中提取标题（第一个 Markdown 标题或首行有意义文本）

    优先级：
    1. 第一个 # 标题行
    2. 第一个 ## 标题行
    3. 第一行非空有意义文本（去掉装饰符号）
    """
    if not content:
        return None
    lines = content.strip().splitlines()
    # 优先：找 Markdown 标题行
    for line in lines[:30]:  # 只看前30行
        line = line.strip()
        m = re.match(r'^#{1,3}\s+(.+)', line)
        if m:
            title = m.group(1).strip()
            # 去掉 Markdown 加粗/链接等格式
            title = re.sub(r'[*_`\[\]()#]', '', title).strip()
            if len(title) >= 2:
                return title[:50]
    # 备选：第一行非空、非纯符号的文本
    for line in lines[:10]:
        line = line.strip()
        # 跳过纯空行、纯分隔线、纯符号行
        if not line or re.match(r'^[-=*_~>#|+\s]+$', line):
            continue
        # 去掉编号前缀和格式符号
        clean = re.sub(r'^[\d.、)）\-*·]+\s*', '', line)
        clean = re.sub(r'[*_`\[\]()#]', '', clean).strip()
        if len(clean) >= 2:
            return clean[:50]
    return None


def _next_search_dir(prompt_text):
    """为每次搜索创建编号目录，返回目录路径"""
    global SEARCH_COUNTER
    with SEARCH_COUNTER_LOCK:
        SEARCH_COUNTER += 1
        idx = SEARCH_COUNTER
    summary = _prompt_summary(prompt_text)
    safe = re.sub(r'[\\/:*?"<>|\r\n]', '_', summary).strip('_') or "query"
    dirname = f"q{idx}_{safe}"
    dirpath = os.path.join(SESSION_DIR, dirname)
    os.makedirs(dirpath, exist_ok=True)
    return dirpath


def _rename_search_dir_by_content(sid, content):
    """根据响应内容中的标题重命名搜索目录（只在第一个平台返回时调用一次）"""
    with TASKS_LOCK:
        task = TASKS.get(sid)
        if not task:
            return
        # 已经重命名过则跳过
        if task.get("_dir_renamed"):
            return
        output_dir = task.get("output_dir")
        if not output_dir:
            return

    title = _extract_title_from_content(content)
    if not title:
        return

    safe_title = re.sub(r'[\\/:*?"<>|\r\n]', '_', title).strip('_')
    if not safe_title:
        return

    # 取原目录名的 "q{idx}_" 前缀
    old_dirname = os.path.basename(output_dir)
    m = re.match(r'^(q\d+_)', old_dirname)
    prefix = m.group(1) if m else ""
    new_dirname = f"{prefix}{safe_title}"

    # 新旧路径相同则跳过
    if new_dirname == old_dirname:
        with TASKS_LOCK:
            TASKS[sid]["_dir_renamed"] = True
        return

    new_dirpath = os.path.join(os.path.dirname(output_dir), new_dirname)

    # 避免目标目录已存在（极端情况）
    if os.path.exists(new_dirpath):
        new_dirpath = new_dirpath + f"_{int(time.time()) % 10000}"

    try:
        os.rename(output_dir, new_dirpath)
        with TASKS_LOCK:
            TASKS[sid]["output_dir"] = new_dirpath
            TASKS[sid]["_dir_renamed"] = True
        print(f"[持久化] 目录已重命名: {old_dirname} → {os.path.basename(new_dirpath)}")
    except Exception as e:
        print(f"[持久化] 目录重命名失败: {e}")
        with TASKS_LOCK:
            TASKS[sid]["_dir_renamed"] = True  # 失败也标记，避免反复重试


def _save_to_file(output_dir, filename, content):
    """保存文本到指定目录"""
    if not output_dir or not content:
        return
    try:
        os.makedirs(output_dir, exist_ok=True)
        filepath = os.path.join(output_dir, filename)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
    except Exception as e:
        print(f"[持久化] 保存失败 {filename}: {e}")

# ==================== 任务状态 ====================
# {search_id: {prompt, platforms, results: {p: {status, content, error, logs}}, aggregate: {status, content, error, logs}}}
TASKS = {}
TASKS_LOCK = threading.Lock()


def _add_log(sid, target, message):
    """添加日志到指定目标（results[platform] 或 aggregate）

    Args:
        sid: search_id
        target: "aggregate" 或平台代码如 "DS", "DB" 等
        message: 日志消息
    """
    timestamp = datetime.now().strftime("%H:%M:%S")
    log_entry = f"[{timestamp}] {message}"
    with TASKS_LOCK:
        if sid in TASKS:
            if target == "aggregate":
                if "logs" not in TASKS[sid]["aggregate"]:
                    TASKS[sid]["aggregate"]["logs"] = []
                TASKS[sid]["aggregate"]["logs"].append(log_entry)
                # 保留最近 50 条日志
                TASKS[sid]["aggregate"]["logs"] = TASKS[sid]["aggregate"]["logs"][-50:]
            elif target in TASKS[sid]["results"]:
                if "logs" not in TASKS[sid]["results"][target]:
                    TASKS[sid]["results"][target]["logs"] = []
                TASKS[sid]["results"][target]["logs"].append(log_entry)
                TASKS[sid]["results"][target]["logs"] = TASKS[sid]["results"][target]["logs"][-50:]


def _new_task(prompt, platforms, agg_platform, platform_modes=None):
    sid = str(uuid.uuid4())[:8]
    output_dir = _next_search_dir(prompt)
    with TASKS_LOCK:
        TASKS[sid] = {
            "prompt": prompt,
            "platforms": platforms,
            "platform_modes": platform_modes or {},
            "agg_platform": agg_platform,
            "results": {p: {"status": "pending", "content": None, "error": None, "logs": []} for p in platforms},
            "aggregate": {"status": "pending", "content": None, "error": None, "logs": []},
            "suggestions": [],
            "output_dir": output_dir,
            "created_at": time.time(),
            # 增量聚合：记录上次聚合时纳入的平台内容 hash，用于变化检测
            "agg_snapshot": {}  # {platform: hash_of_content}
        }
    # 保存元数据
    _save_to_file(output_dir, "meta.json", json.dumps({
        "search_id": sid,
        "prompt": prompt,
        "platforms": platforms,
        "agg_platform": agg_platform,
        "timestamp": datetime.now().isoformat()
    }, ensure_ascii=False, indent=2))
    return sid


def _update_result(sid, platform, result):
    with TASKS_LOCK:
        if sid in TASKS:
            TASKS[sid]["results"][platform] = result
            output_dir = TASKS[sid].get("output_dir")
    # 持久化：平台完成时保存到文件
    if result.get("status") == "done" and result.get("content"):
        # 第一个成功返回的平台：用响应标题重命名目录
        _rename_search_dir_by_content(sid, result["content"])
        # 重命名后重新获取 output_dir（可能已变更）
        with TASKS_LOCK:
            if sid in TASKS:
                output_dir = TASKS[sid].get("output_dir")
        cfg = load_config()
        p_name = cfg.get("llm_platforms", {}).get(platform, {}).get("name", platform)
        _save_to_file(output_dir, f"{p_name}({platform}).md", result["content"])



def _update_aggregate(sid, content):
    with TASKS_LOCK:
        if sid in TASKS:
            # 保留现有日志
            existing_logs = TASKS[sid]["aggregate"].get("logs", [])
            TASKS[sid]["aggregate"] = {"status": "done", "content": content, "error": None, "logs": existing_logs}
            output_dir = TASKS[sid].get("output_dir")
    # 持久化
    _save_to_file(output_dir, "aggregate.md", content)


def _get_task(sid):
    with TASKS_LOCK:
        return TASKS.get(sid)


def _all_done(task):
    return all(r["status"] in ("done", "error")
               for r in task["results"].values())


# ==================== 后台搜索线程 ====================
def _run_search_thread(sid, prompt, platforms, agg_platform, platform_modes=None):
    """在独立线程中运行异步搜索（聚合由前端触发）"""
    from multi_search import run_multi_search

    def on_result(p, result):
        _update_result(sid, p, result)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        _add_log(sid, "aggregate", "搜索开始，平台: {0}".format(', '.join(platforms)))
        loop.run_until_complete(run_multi_search(prompt, platforms, on_result, search_id=sid, platform_modes=platform_modes))
        _add_log(sid, "aggregate", "所有平台搜索完成，等待前端触发聚合")
        # 聚合由前端检测 all_done 后自动调用 startAggregate()，
        # 这样能带上用户可能编辑过的 prompt
    except Exception as e:
        _add_log(sid, "aggregate", f"异常: {type(e).__name__}: {e}")
        with TASKS_LOCK:
            if sid in TASKS:
                TASKS[sid]["aggregate"] = {"status": "error", "content": None, "error": str(e), "logs": TASKS[sid]["aggregate"].get("logs", [])}
        print(f"[搜索线程] 异常: {e}")
    finally:
        loop.close()
def _run_retry_thread(sid, platform, prompt, agg_platform):
    """重试单个平台的搜索"""
    from multi_search import call_api_platform, call_web_platform, call_hybrid_platform, get_platform_type, apply_web_prompt_constraint

    def on_result(p, result):
        _update_result(sid, p, result)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        # 读取用户最初选择的模式
        task = _get_task(sid)
        platform_modes = task.get("platform_modes", {}) if task else {}
        user_mode = platform_modes.get(platform)

        p_type = get_platform_type(platform)
        if p_type == "hybrid":
            if user_mode == "web":
                # 用户选择 Web 模式，直接走 Web（不尝试 API）
                web_prompt = apply_web_prompt_constraint(prompt)
                loop.run_until_complete(call_web_platform(platform, web_prompt, on_result, search_id=sid, force_refresh=True))
            else:
                # 默认 API 模式（含 fallback）
                loop.run_until_complete(call_hybrid_platform(platform, prompt, on_result, search_id=sid))
        elif p_type == "api":
            loop.run_until_complete(call_api_platform(platform, prompt, on_result))
        else:
            # Web 平台：同样需要追加约束指令
            web_prompt = apply_web_prompt_constraint(prompt)
            loop.run_until_complete(call_web_platform(platform, web_prompt, on_result, search_id=sid, force_refresh=True))

        # 重试完成后不自动触发聚合（用户可手动点"重新分析"）
    except Exception as e:
        print(f"[重试线程] {platform} 异常: {e}")
    finally:
        loop.close()


def _content_hash(content: str) -> str:
    """计算内容的简单 hash，用于变化检测"""
    import hashlib
    return hashlib.md5((content or "").encode("utf-8")).hexdigest()[:8]


def _run_aggregate_thread(sid, agg_platform, agg_prompt_prefix=""):
    """手动触发聚合分析（支持增量聚合）"""
    from multi_search import aggregate_results, generate_suggestions

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        task = _get_task(sid)
        if not task:
            return

        _add_log(sid, "aggregate", f"开始聚合分析，使用平台: {agg_platform}")

        # 只聚合有结果的平台
        done_results = {p: r for p, r in task["results"].items() if r["status"] == "done"}
        if not done_results:
            _add_log(sid, "aggregate", "错误: 没有成功返回的平台结果")
            with TASKS_LOCK:
                if sid in TASKS:
                    TASKS[sid]["aggregate"] = {"status": "error", "content": None, "error": "没有成功返回的平台结果，无法聚合", "logs": TASKS[sid]["aggregate"].get("logs", [])}
            return

        # ---- 增量检测：找出本次相比上次有变化的平台 ----
        with TASKS_LOCK:
            prev_snapshot = TASKS[sid].get("agg_snapshot", {}) if sid in TASKS else {}
            prev_agg = TASKS[sid]["aggregate"].get("content") if sid in TASKS else None

        current_snapshot = {p: _content_hash(r.get("content", "")) for p, r in done_results.items()}
        new_platforms = {p: r for p, r in done_results.items()
                         if current_snapshot.get(p) != prev_snapshot.get(p)}

        if not new_platforms and prev_agg:
            # 平台内容完全没有变化，且已有聚合结果 → 跳过 API 调用
            _add_log(sid, "aggregate", f"所有平台内容无变化（共{len(done_results)}个），跳过重复聚合")
            print(f"[聚合] 内容无变化，跳过聚合 API 调用", flush=True)
            # 仍然刷新 suggestions（可能是用户重新点击触发）
            agg = prev_agg
        elif prev_agg and new_platforms:
            # 增量模式：只把新增/变化的平台内容传入，结合上次聚合结果
            _add_log(sid, "aggregate", f"增量聚合：新增/变化平台 {list(new_platforms.keys())}（共{len(done_results)}个平台，{len(prev_snapshot)}个已聚合）")
            new_chars = sum(len(r.get("content", "") or "") for r in new_platforms.values())
            _add_log(sid, "aggregate", f"新增内容: {new_chars} 字符，正在调用 API...")
            agg = loop.run_until_complete(
                aggregate_results(
                    new_platforms, agg_platform,
                    agg_prompt_prefix=agg_prompt_prefix or DEFAULT_AGG_PROMPT,
                    prev_aggregate=prev_agg
                )
            )
        else:
            # 首次聚合：全量
            _add_log(sid, "aggregate", f"首次聚合，平台: {', '.join(done_results.keys())}")
            total_chars = sum(len(r.get("content", "") or "") for r in done_results.values())
            _add_log(sid, "aggregate", f"内容总量: {total_chars} 字符，正在调用 API（大内容可能需要1-3分钟）...")
            agg = loop.run_until_complete(
                aggregate_results(done_results, agg_platform, agg_prompt_prefix=agg_prompt_prefix or DEFAULT_AGG_PROMPT)
            )

        # 检查用户是否已停止聚合，或用户已手动保存平台结果（不覆盖）
        with TASKS_LOCK:
            agg_state = TASKS[sid]["aggregate"] if sid in TASKS else {}
            if agg_state.get("status") == "stopped":
                _add_log(sid, "aggregate", "聚合已被用户停止")
                return
            if agg_state.get("user_saved"):
                _add_log(sid, "aggregate", "用户已手动保存结果，聚合结果不覆盖")
                return

        if agg:
            _add_log(sid, "aggregate", f"聚合完成，结果长度: {len(agg)} 字符")
            _update_aggregate(sid, agg)
            # 更新 snapshot，记录本次聚合纳入了哪些平台
            with TASKS_LOCK:
                if sid in TASKS:
                    TASKS[sid]["agg_snapshot"] = current_snapshot

            # 再次检查停止状态
            with TASKS_LOCK:
                if sid in TASKS and TASKS[sid]["aggregate"].get("status") == "stopped":
                    return

            # 生成建议（限时60秒，超时跳过不阻塞主流程）
            _add_log(sid, "aggregate", "正在生成建议问题...")
            try:
                suggestions = loop.run_until_complete(
                    asyncio.wait_for(
                        generate_suggestions(agg, task["prompt"], agg_platform),
                        timeout=60
                    )
                )
                _add_log(sid, "aggregate", f"生成 {len(suggestions)} 个建议问题")
            except asyncio.TimeoutError:
                suggestions = []
                _add_log(sid, "aggregate", "建议生成超时（60秒），已跳过")
                print("[聚合线程] generate_suggestions 超时，已跳过", flush=True)
            except Exception as sug_e:
                suggestions = []
                _add_log(sid, "aggregate", f"建议生成失败（不影响聚合结果）: {type(sug_e).__name__}: {sug_e}")
                print(f"[聚合线程] generate_suggestions 异常: {sug_e}", flush=True)
            with TASKS_LOCK:
                if sid in TASKS:
                    TASKS[sid]["suggestions"] = suggestions
        else:
            _add_log(sid, "aggregate", "错误: 聚合 API 返回空结果")
            with TASKS_LOCK:
                if sid in TASKS:
                    TASKS[sid]["aggregate"] = {"status": "error", "content": None, "error": "聚合API多次重试均失败，请点击重新分析", "logs": TASKS[sid]["aggregate"].get("logs", [])}
    except Exception as e:
        _add_log(sid, "aggregate", f"异常: {type(e).__name__}: {e}")
        with TASKS_LOCK:
            if sid in TASKS:
                # 如果聚合已完成（status == "done"），不覆盖结果
                if TASKS[sid]["aggregate"].get("status") == "done":
                    _add_log(sid, "aggregate", "聚合结果已就绪，忽略后续异常")
                else:
                    TASKS[sid]["aggregate"] = {"status": "error", "content": None, "error": str(e), "logs": TASKS[sid]["aggregate"].get("logs", [])}
        print(f"[聚合线程] 异常: {e}")
    finally:
        loop.close()


# ==================== 知识库发布 ====================
KB_TASKS = {}  # {publish_id: {status, error, result}}
KB_TASKS_LOCK = threading.Lock()


def _run_kb_publish_thread(publish_id, search_id, topic_title="", update_url=""):
    """后台线程：发布/更新搜索结果到百度知识库
    新建模式（update_url 为空）：三级结构 父页面 > 聚合页面 > 各平台响应页面
    更新模式（update_url 非空）：仅更新聚合页面内容
    """
    from kb_publisher import KBPublisher

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        task = _get_task(search_id)
        if not task:
            with KB_TASKS_LOCK:
                KB_TASKS[publish_id] = {"status": "error", "error": "搜索任务不存在", "result": None}
            return

        cfg = load_config()
        kb_cfg = cfg.get("knowledge_base", {})
        if not kb_cfg.get("enabled", False):
            with KB_TASKS_LOCK:
                KB_TASKS[publish_id] = {"status": "error", "error": "知识库功能未启用", "result": None}
            return

        prompt = task.get("prompt", "")
        prompt_sum = _prompt_summary(prompt)
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        agg = task.get("aggregate", {})

        # 聚合页面内容 = 元信息 + 聚合分析
        topic_lines = []
        platform_names = []
        for p in task.get("platforms", []):
            p_name = cfg.get("llm_platforms", {}).get(p, {}).get("name", p)
            platform_names.append(p_name)
        topic_lines.append(f"**搜索时间**: {timestamp}")
        topic_lines.append(f"**搜索平台**: {', '.join(platform_names)}")
        topic_lines.append(f"**原始问题**: {prompt}\n")
        if agg.get("status") == "done" and agg.get("content"):
            topic_lines.append("---\n## 聚合分析\n")
            topic_lines.append(agg["content"])
        suggestions = task.get("suggestions", [])
        print(f"[KB] suggestions 数量: {len(suggestions)}, 内容: {suggestions}", flush=True)
        if suggestions:
            topic_lines.append("\n---\n## 建议的后续问题\n")
            for i, q in enumerate(suggestions, 1):
                topic_lines.append(f"{i}. {q}")
        topic_content = "\n".join(topic_lines)
        print(f"[KB] topic_content 总长度: {len(topic_content)}, 末尾100字符: {topic_content[-100:]!r}", flush=True)

        publisher = KBPublisher(config=cfg, project_root=BASE_DIR)
        try:
            parent_url = kb_cfg.get("parent_url", "")
            if not parent_url:
                with KB_TASKS_LOCK:
                    KB_TASKS[publish_id] = {"status": "error", "error": "未配置知识库父页面URL", "result": None}
                return

            if topic_title.strip():
                doc_title = topic_title.strip()
            else:
                agg_title = _extract_title_from_content(agg.get("content", "")) if agg.get("status") == "done" else None
                doc_title = agg_title or prompt_sum

            pages = []
            for p in task.get("platforms", []):
                r = task["results"].get(p, {})
                p_name = cfg.get("llm_platforms", {}).get(p, {}).get("name", p)
                if r.get("status") == "done" and r.get("content"):
                    pages.append({"title": p_name, "content": r["content"]})

            if not pages:
                with KB_TASKS_LOCK:
                    KB_TASKS[publish_id] = {"status": "error", "error": "没有成功返回的平台结果，无法发布", "result": None}
                return

            # ===== 服务端 upsert：不依赖前端 update_url，主动查找同名专题页 =====
            # 优先使用前端传入的 update_url（同一会话内更新），否则在父页面下查找同名专题页
            existing_topic_url = update_url or None
            if not existing_topic_url:
                print(f"[KB] 查找父页面下是否已有同名专题: {doc_title}")
                parent_children = loop.run_until_complete(publisher.get_child_pages(parent_url))
                for cp in parent_children:
                    if cp.get("title", "").strip() == doc_title:
                        existing_topic_url = cp.get("url")
                        print(f"[KB] 找到已有专题页: {existing_topic_url}")
                        break

            if existing_topic_url:
                # 更新模式：覆盖聚合页面内容 + 补充缺失的平台页面（不动已有的）
                print(f"[KB更新] 更新已有专题页...")
                result = loop.run_until_complete(
                    publisher.update_page(existing_topic_url, topic_content)
                )
                result["page_url"] = existing_topic_url

                if result["success"]:
                    print("[KB更新] 检查现有子页面...")
                    child_pages = loop.run_until_complete(
                        publisher.get_child_pages(existing_topic_url)
                    )

                    # 构建已有页面的标题集合
                    existing_titles = set()
                    for cp in child_pages:
                        title_lower = cp.get("title", "").lower().strip()
                        existing_titles.add(title_lower)
                        for word in title_lower.split():
                            if len(word) > 2:
                                existing_titles.add(word)

                    # 只创建缺失的平台页面
                    pages_to_create = []
                    for page_data in pages:
                        p_name_lower = page_data["title"].lower().strip()
                        found = any(
                            p_name_lower in et or et in p_name_lower
                            for et in existing_titles
                        )
                        if not found:
                            pages_to_create.append(page_data)

                    if pages_to_create:
                        print(f"[KB更新] 需要补充创建 {len(pages_to_create)} 个平台页面")
                        for page_data in pages_to_create:
                            print(f"[KB更新] 创建平台页面: {page_data['title']}")
                            create_result = loop.run_until_complete(
                                publisher.create_page(existing_topic_url, page_data["title"], page_data["content"])
                            )
                            if create_result.get("success"):
                                print(f"[KB更新] 平台页面创建成功: {page_data['title']}")
                            else:
                                print(f"[KB更新] 平台页面创建失败: {create_result.get('error')}")
                    else:
                        print("[KB更新] 所有平台页面已存在，无需补充")

                    with KB_TASKS_LOCK:
                        KB_TASKS[publish_id] = {"status": "done", "error": None, "result": result}
                else:
                    with KB_TASKS_LOCK:
                        KB_TASKS[publish_id] = {"status": "error", "error": result.get("error", "更新失败"), "result": None}
            else:
                # 新建模式：父页面下无同名专题，创建三级结构
                result = loop.run_until_complete(
                    publisher.publish_hierarchical(parent_url, doc_title, pages, topic_content=topic_content)
                )
                result["page_url"] = result.get("topic_url")
                if result["success"] or result.get("topic_url"):
                    with KB_TASKS_LOCK:
                        KB_TASKS[publish_id] = {"status": "done", "error": None, "result": result}
                else:
                    with KB_TASKS_LOCK:
                        errors_str = "; ".join(result.get("errors", ["未知错误"]))
                        KB_TASKS[publish_id] = {"status": "error", "error": errors_str, "result": None}
        finally:
            loop.run_until_complete(publisher.close())

    except Exception as e:
        print(f"[KB发布] 异常: {e}")
        with KB_TASKS_LOCK:
            KB_TASKS[publish_id] = {"status": "error", "error": str(e), "result": None}
    finally:
        loop.close()


# ==================== HTTP 处理器 ====================
class SearchHandler(BaseHTTPRequestHandler):

    def log_message(self, *args):
        pass

    def _send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, html):
        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            self._send_html(SEARCH_HTML)

        elif self.path == "/api/config":
            cfg = load_config()
            platforms = cfg.get("llm_platforms", {})
            result = {}
            hybrid_platforms = []
            api_only_platforms = []
            web_only_platforms = []
            # 隐藏列表：前端不显示但后端仍支持的平台
            HIDDEN_PLATFORMS = {"MM", "DS4P", "DS4F"}
            for key, val in platforms.items():
                if key in HIDDEN_PLATFORMS:
                    continue
                ptype = val.get("type", "web")
                result[key] = {
                    "name": val.get("name", key),
                    "type": ptype
                }
                if ptype == "hybrid":
                    hybrid_platforms.append(key)
                elif ptype == "api":
                    api_only_platforms.append(key)
                elif ptype == "web":
                    web_only_platforms.append(key)
            defaults = [d for d in cfg.get("search", {}).get("default_platforms", ["DS", "KM", "GLM", "CD"]) if d not in HIDDEN_PLATFORMS]
            # 默认模式：hybrid 默认 api，其他按自身类型
            default_modes = {}
            for d in defaults:
                if d in result:
                    default_modes[d] = "api" if result[d]["type"] == "hybrid" else result[d]["type"]
            agg = cfg.get("search", {}).get("agg_platform", "DS")
            agg_model = cfg.get("llm_platforms", {}).get(agg, {}).get("api_config", {}).get("model", "")
            agg_name = cfg.get("llm_platforms", {}).get(agg, {}).get("name", agg)
            # API key: 从第一个 hybrid 平台读取（所有 hybrid 平台共享同一个 key）
            first_hybrid = hybrid_platforms[0] if hybrid_platforms else ""
            raw_key = cfg.get("llm_platforms", {}).get(first_hybrid, {}).get("api_config", {}).get("api_key", "")
            masked_key = raw_key[:6] + "****" + raw_key[-4:] if len(raw_key) > 10 else ("****" if raw_key else "")
            kb_parent_url = cfg.get("knowledge_base", {}).get("parent_url", "")
            self._send_json({"platforms": result,
                             "hybrid_platforms": hybrid_platforms,
                             "api_only_platforms": api_only_platforms,
                             "web_only_platforms": web_only_platforms,
                             "defaults": defaults,
                             "default_modes": default_modes,
                             "agg_platform": agg,
                             "agg_model": agg_model, "agg_name": agg_name,
                             "default_agg_prompt": DEFAULT_AGG_PROMPT,
                             "api_key_masked": masked_key,
                             "api_key_configured": bool(raw_key),
                             "web_prompt_suffix": cfg.get("search", {}).get("web_prompt_suffix", ""),
                             "kb_parent_url": kb_parent_url})

        elif self.path.startswith("/api/result"):
            sid = self._get_param("id")
            if not sid:
                self._send_json({"error": "missing id"}, 400)
                return
            task = _get_task(sid)
            if not task:
                self._send_json({"error": "not found"}, 404)
                return
            self._send_json({"results": task["results"], "all_done": _all_done(task)})

        elif self.path.startswith("/api/aggregate"):
            sid = self._get_param("id")
            if not sid:
                self._send_json({"error": "missing id"}, 400)
                return
            task = _get_task(sid)
            if not task:
                self._send_json({"error": "not found"}, 404)
                return
            self._send_json(task["aggregate"])

        elif self.path.startswith("/api/suggestions"):
            sid = self._get_param("id")
            if not sid:
                self._send_json({"error": "missing id"}, 400)
                return
            task = _get_task(sid)
            if not task:
                self._send_json({"error": "not found"}, 404)
                return
            self._send_json({"suggestions": task.get("suggestions", [])})

        elif self.path.startswith("/api/publish-kb/status"):
            publish_id = self._get_param("id")
            if not publish_id:
                self._send_json({"error": "missing id"}, 400)
                return
            with KB_TASKS_LOCK:
                kb_task = KB_TASKS.get(publish_id)
            if not kb_task:
                self._send_json({"error": "not found"}, 404)
            else:
                self._send_json(kb_task)

        elif self.path == "/docs/user-manual":
            self._send_html(_render_user_manual())

        else:
            self.send_response(404)
            self.send_header("Connection", "close")
            self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        try:
            data = json.loads(body)
        except Exception:
            self._send_json({"error": "invalid json"}, 400)
            return

        if self.path == "/api/search":
            prompt = data.get("prompt", "").strip()
            platforms = data.get("platforms", [])
            platform_modes = data.get("platform_modes", {})
            cfg = load_config()
            agg_platform = data.get("agg_platform") or cfg.get("search", {}).get("agg_platform", "DS")

            if not prompt:
                self._send_json({"error": "prompt is empty"}, 400)
                return
            if not platforms:
                self._send_json({"error": "no platform selected"}, 400)
                return

            sid = _new_task(prompt, platforms, agg_platform, platform_modes)
            t = threading.Thread(
                target=_run_search_thread,
                args=(sid, prompt, platforms, agg_platform, platform_modes),
                daemon=True
            )
            t.start()
            self._send_json({"search_id": sid})

        elif self.path == "/api/retry":
            sid = data.get("search_id", "")
            plat = data.get("platform", "")
            task = _get_task(sid)
            if not task:
                self._send_json({"error": "task not found"}, 404)
                return
            if plat not in task["results"]:
                self._send_json({"error": "platform not in task"}, 400)
                return
            # 重置该平台状态和聚合状态
            with TASKS_LOCK:
                TASKS[sid]["results"][plat] = {"status": "running", "content": None, "error": None, "started_at": time.time()}
                TASKS[sid]["aggregate"] = {"status": "pending", "content": None}
            t = threading.Thread(
                target=_run_retry_thread,
                args=(sid, plat, task["prompt"], task["agg_platform"]),
                daemon=True
            )
            t.start()
            self._send_json({"ok": True})

        elif self.path == "/api/stop-platform":
            sid = data.get("search_id", "")
            plat = data.get("platform", "")
            if not sid or not plat:
                self._send_json({"error": "missing search_id or platform"}, 400)
                return
            from multi_search import stop_platform_process
            stopped = stop_platform_process(sid, plat)
            if stopped:
                # 更新状态为已停止
                with TASKS_LOCK:
                    if sid in TASKS and plat in TASKS[sid]["results"]:
                        TASKS[sid]["results"][plat] = {"status": "error", "content": None, "error": "用户已停止"}
                self._send_json({"ok": True, "message": "已停止"})
            else:
                self._send_json({"ok": False, "message": "进程不存在或已结束"})

        elif self.path == "/api/aggregate/start":
            sid = data.get("search_id", "")
            agg_prompt_prefix = data.get("custom_prompt", "") or DEFAULT_AGG_PROMPT
            task = _get_task(sid)
            if not task:
                self._send_json({"error": "task not found"}, 404)
                return
            with TASKS_LOCK:
                existing_agg = TASKS[sid]["aggregate"]
                if existing_agg.get("status") == "running":
                    # 已有聚合线程在运行，拒绝重复启动
                    print(f"[聚合] 拒绝重复启动：sid={sid} 已有聚合任务在运行", flush=True)
                    self._send_json({"ok": False, "message": "聚合任务已在运行中，请稍候"})
                    return
                existing_logs = existing_agg.get("logs", [])
                existing_content = existing_agg.get("content")  # 保留上次聚合内容，供增量检测使用
                TASKS[sid]["aggregate"] = {"status": "running", "content": existing_content, "logs": existing_logs}
            t = threading.Thread(
                target=_run_aggregate_thread,
                args=(sid, task["agg_platform"], agg_prompt_prefix),
                daemon=True
            )
            t.start()
            self._send_json({"ok": True})

        elif self.path == "/api/aggregate/stop":
            sid = data.get("search_id", "")
            task = _get_task(sid)
            if not task:
                self._send_json({"error": "task not found"}, 404)
                return
            with TASKS_LOCK:
                if sid in TASKS:
                    existing_logs = TASKS[sid]["aggregate"].get("logs", [])
                    existing_logs.append("用户停止了聚合")
                    TASKS[sid]["aggregate"] = {"status": "stopped", "content": None, "error": "用户已停止聚合", "logs": existing_logs}
            self._send_json({"ok": True})

        elif self.path == "/api/publish-kb":
            search_id = data.get("search_id", "")
            topic_title = data.get("topic_title", "")
            update_url = data.get("update_url", "")
            task = _get_task(search_id)
            if not task:
                self._send_json({"error": "搜索任务不存在"}, 404)
                return
            cfg = load_config()
            if not cfg.get("knowledge_base", {}).get("enabled", False):
                self._send_json({"error": "知识库功能未启用，请在 config.json 中设置 knowledge_base.enabled=true"}, 400)
                return
            publish_id = str(uuid.uuid4())[:8]
            with KB_TASKS_LOCK:
                KB_TASKS[publish_id] = {"status": "running", "error": None, "result": None}
            t = threading.Thread(
                target=_run_kb_publish_thread,
                args=(publish_id, search_id, topic_title, update_url),
                daemon=True
            )
            t.start()
            self._send_json({"publish_id": publish_id})

        elif self.path == "/api/update-result":
            # 手动更新某平台的结果内容（用户粘贴 LLM 响应兜底）
            sid = data.get("search_id", "")
            plat = data.get("platform", "")
            content = data.get("content", "")
            print(f"[update-result] 收到请求: sid={sid}, plat={plat}, content_len={len(content)}", flush=True)
            task = _get_task(sid)
            if not task:
                self._send_json({"error": "task not found"}, 404)
                return
            if plat not in task["results"]:
                self._send_json({"error": "platform not in task"}, 400)
                return
            if not content.strip():
                self._send_json({"error": "content is empty"}, 400)
                return
            with TASKS_LOCK:
                TASKS[sid]["results"][plat] = {
                    "status": "done",
                    "content": content.strip(),
                    "error": None,
                    "manual": True
                }
                # 重置聚合状态，允许重新聚合
                # 保留现有聚合内容，供增量检测使用；user_saved=True 防止运行中的聚合线程覆盖
                existing_content = TASKS[sid]["aggregate"].get("content")
                existing_logs = TASKS[sid]["aggregate"].get("logs", [])
                TASKS[sid]["aggregate"] = {"status": "pending", "content": existing_content, "logs": existing_logs, "user_saved": True}
            self._send_json({"ok": True})

        elif self.path == "/api/save-apikey":
            new_key = data.get("api_key", "").strip()
            if not new_key:
                self._send_json({"error": "API Key 不能为空"}, 400)
                return
            try:
                print(f"[save-apikey] 收到新 API Key: {new_key[:8]}...{new_key[-4:]}", flush=True)
                print(f"[save-apikey] CONFIG_FILE: {CONFIG_FILE}", flush=True)
                cfg = load_config()
                platforms = cfg.get("llm_platforms", {})
                # 同步保存到所有 hybrid 平台的 api_config（所有 API 平台共享同一个 key）
                saved_count = 0
                for code, pcfg in platforms.items():
                    if pcfg.get("type") in ("hybrid", "api"):
                        if "api_config" not in pcfg:
                            pcfg["api_config"] = {}
                        pcfg["api_config"]["api_key"] = new_key
                        saved_count += 1
                with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                    json.dump(cfg, f, ensure_ascii=False, indent=2)
                    f.write("\n")
                print(f"[save-apikey] 已同步保存到 {saved_count} 个 hybrid 平台", flush=True)
                # 清除 ConfigLoader 单例缓存，确保子模块重新加载配置
                try:
                    import config_loader as _cl
                    _cl.ConfigLoader.clear_cache()
                except Exception as e:
                    print(f"[save-apikey] clear_cache 失败: {e}", flush=True)
                self._send_json({"ok": True})
            except Exception as e:
                self._send_json({"error": f"保存失败: {e}"}, 500)

        elif self.path == "/api/save-web-suffix":
            new_suffix = data.get("suffix", "")  # 允许为空（清空后缀）
            try:
                cfg = load_config()
                cfg.setdefault("search", {})["web_prompt_suffix"] = new_suffix
                with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                    json.dump(cfg, f, ensure_ascii=False, indent=2)
                    f.write("\n")
                self._send_json({"ok": True})
            except Exception as e:
                self._send_json({"error": f"保存失败: {e}"}, 500)

        elif self.path == "/api/save-kb-url":
            new_url = data.get("kb_url", "").strip()
            try:
                cfg = load_config()
                cfg.setdefault("knowledge_base", {})["parent_url"] = new_url
                with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                    json.dump(cfg, f, ensure_ascii=False, indent=2)
                    f.write("\n")
                self._send_json({"ok": True})
            except Exception as e:
                self._send_json({"error": f"保存失败: {e}"}, 500)

        else:
            self.send_response(404)
            self.send_header("Connection", "close")
            self.end_headers()

    def _get_param(self, name):
        from urllib.parse import urlparse, parse_qs
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        vals = params.get(name, [])
        return vals[0] if vals else None


# ==================== 浏览器启动 ====================
def get_chrome_path():
    """获取Chromium内核浏览器路径（Chrome > Edge，跨平台）— 复用 BaiduOKR 已验证逻辑"""
    system = platform.system()
    if system == "Windows":
        chrome_paths = [
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(os.environ.get("PROGRAMFILES", ""), "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(os.environ.get("PROGRAMFILES(X86)", ""), "Google", "Chrome", "Application", "chrome.exe"),
        ]
        for p in chrome_paths:
            if os.path.exists(p):
                return p
        if shutil.which("chrome"):
            return shutil.which("chrome")
        edge_paths = [
            os.path.join(os.environ.get("PROGRAMFILES(X86)", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
            os.path.join(os.environ.get("PROGRAMFILES", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
        ]
        for p in edge_paths:
            if os.path.exists(p):
                return p
        return shutil.which("msedge")
    elif system == "Darwin":
        chrome_paths = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            os.path.expanduser("~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
        ]
        for p in chrome_paths:
            if os.path.exists(p):
                return p
        if shutil.which("google-chrome"):
            return shutil.which("google-chrome")
        return None
    else:
        # Linux/WSL: 先查 Windows Chrome（WSL 可通过 /mnt/c/ 访问），再查 Linux 原生
        if "microsoft" in platform.release().lower():
            wsl_chrome_paths = [
                "/mnt/c/Program Files/Google/Chrome/Application/chrome.exe",
                "/mnt/c/Program Files (x86)/Google/Chrome/Application/chrome.exe",
            ]
            for p in wsl_chrome_paths:
                if os.path.exists(p):
                    return p
        return (shutil.which("google-chrome") or shutil.which("google-chrome-stable")
                or shutil.which("chromium") or shutil.which("chromium-browser"))


def open_browser(url):
    """使用Chrome打开页面（跨平台，WSL/Windows/macOS）"""
    system = platform.system()

    # macOS: open -n -a 强制新 Chrome 实例
    if system == "Darwin":
        chrome_path = get_chrome_path()
        if chrome_path and ".app/" in chrome_path:
            app_path = chrome_path.split(".app/")[0] + ".app"
            app_name = os.path.basename(app_path).replace(".app", "")
            try:
                subprocess.Popen(
                    ['open', '-n', '-a', app_name, '--args',
                     '--no-first-run', '--no-default-browser-check', url],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                print(f"  [浏览器] 已启动Chrome")
                return
            except Exception:
                pass
        try:
            subprocess.Popen(['open', url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except Exception:
            pass
        return

    # Windows / WSL: 直接启动 Chrome 可执行文件
    chrome_path = get_chrome_path()
    if chrome_path:
        try:
            creation_flags = 0
            if system == "Windows":
                creation_flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)
            subprocess.Popen(
                [chrome_path, url],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL, creationflags=creation_flags)
            print(f"  [浏览器] 已启动Chrome: {chrome_path}")
            return
        except Exception as e:
            print(f"  [浏览器] Chrome启动失败: {e}")

    # 兜底：系统默认浏览器
    try:
        webbrowser.open(url)
        print(f"  [浏览器] 使用默认浏览器打开")
    except Exception:
        pass


# ==================== 用户手册渲染 ====================

def _render_user_manual():
    """读取 docs/用户使用手册.md 并渲染为独立 HTML 页面"""
    import re as _re
    # 定位手册文件：frozen 时在 _internal/docs/，dev 时在 docs/
    if getattr(sys, 'frozen', False):
        base = Path(sys.executable).parent / "_internal"
    else:
        base = Path(__file__).parent
    md_path = base / "docs" / "用户使用手册.md"
    try:
        md_text = md_path.read_text(encoding="utf-8")
    except Exception:
        md_text = "# 手册文件未找到\n\n请确认 `docs/用户使用手册.md` 文件存在。"

    # 转义 HTML
    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    # 简单 Markdown → HTML 转换（够用即可）
    lines = md_text.split("\n")
    html_lines = []
    in_code = False
    in_table = False
    in_ul = False

    for raw in lines:
        line = raw

        # 代码块
        if line.startswith("```"):
            if not in_code:
                lang = line[3:].strip()
                html_lines.append(f'<pre><code class="lang-{esc(lang)}">')
                in_code = True
            else:
                html_lines.append("</code></pre>")
                in_code = False
            continue
        if in_code:
            html_lines.append(esc(line))
            continue

        # 表格
        if line.startswith("|"):
            if not in_table:
                html_lines.append('<table>')
                in_table = True
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            # 分隔行
            if all(_re.match(r'^[-: ]+$', c) for c in cells):
                continue
            tag = "th" if not any("<td" in l or "<th" in l for l in html_lines[-3:]) else "td"
            # 判断是否是首行（th）
            prev_non_empty = next((l for l in reversed(html_lines) if l.strip()), "")
            tag = "th" if prev_non_empty == "<table>" else "td"
            html_lines.append("<tr>" + "".join(f"<{tag}>{esc(c)}</{tag}>" for c in cells) + "</tr>")
            continue
        else:
            if in_table:
                html_lines.append("</table>")
                in_table = False

        # 无序列表
        if _re.match(r'^- ', line):
            if not in_ul:
                html_lines.append("<ul>")
                in_ul = True
            content = line[2:]
            content = _re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', esc(content))
            content = _re.sub(r'`(.+?)`', r'<code>\1</code>', content)
            content = _re.sub(r'\[(.+?)\]\((.+?)\)', r'<a href="\2" target="_blank">\1</a>', content)
            html_lines.append(f"<li>{content}</li>")
            continue
        else:
            if in_ul:
                html_lines.append("</ul>")
                in_ul = False

        # 标题
        m = _re.match(r'^(#{1,4})\s+(.*)', line)
        if m:
            level = len(m.group(1))
            text = esc(m.group(2))
            anchor = _re.sub(r'[^\w\u4e00-\u9fff]', '-', m.group(2)).strip('-')
            html_lines.append(f'<h{level} id="{anchor}">{text}</h{level}>')
            continue

        # 分隔线
        if _re.match(r'^---+$', line.strip()):
            html_lines.append("<hr>")
            continue

        # 引用
        if line.startswith("> "):
            content = line[2:]
            content = _re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', esc(content))
            content = _re.sub(r'`(.+?)`', r'<code>\1</code>', content)
            content = _re.sub(r'\[(.+?)\]\((.+?)\)', r'<a href="\2" target="_blank">\1</a>', content)
            html_lines.append(f"<blockquote>{content}</blockquote>")
            continue

        # 空行
        if not line.strip():
            html_lines.append("")
            continue

        # 普通段落
        content = esc(line)
        content = _re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', content)
        content = _re.sub(r'`(.+?)`', r'<code>\1</code>', content)
        content = _re.sub(r'\[(.+?)\]\((.+?)\)', r'<a href="\2" target="_blank">\1</a>', content)
        html_lines.append(f"<p>{content}</p>")

    if in_table:
        html_lines.append("</table>")
    if in_ul:
        html_lines.append("</ul>")

    body = "\n".join(html_lines)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Multi-LLM Search — 用户使用手册</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#1a1f2e;color:#c8d8e8;line-height:1.7;font-size:15px}}
.top-bar{{background:rgba(102,126,234,.15);border-bottom:1px solid rgba(102,126,234,.3);padding:12px 24px;display:flex;align-items:center;gap:16px}}
.top-bar a{{color:#667eea;text-decoration:none;font-size:13px}}
.top-bar a:hover{{text-decoration:underline}}
.top-bar .title{{color:#e0ecff;font-weight:600;font-size:15px}}
.container{{max-width:860px;margin:0 auto;padding:32px 24px 64px}}
h1{{font-size:1.8em;color:#e0ecff;margin:0 0 8px;letter-spacing:.5px}}
h2{{font-size:1.3em;color:#b0ccff;margin:32px 0 10px;padding-bottom:6px;border-bottom:1px solid rgba(255,255,255,.1)}}
h3{{font-size:1.1em;color:#a0b8e0;margin:20px 0 8px}}
h4{{font-size:1em;color:#8aaed0;margin:16px 0 6px}}
p{{margin:8px 0;color:#b8cce0}}
ul{{margin:8px 0 8px 20px;color:#b8cce0}}
li{{margin:4px 0}}
strong{{color:#e0ecff}}
code{{background:rgba(255,255,255,.1);padding:2px 6px;border-radius:4px;font-size:13px;font-family:'Consolas','Monaco',monospace;color:#c8e0ff}}
pre{{background:rgba(0,0,0,.35);border:1px solid rgba(255,255,255,.1);border-radius:8px;padding:14px;overflow-x:auto;margin:12px 0}}
pre code{{background:none;padding:0;font-size:13px;color:#c8e8c8}}
table{{border-collapse:collapse;margin:12px 0;width:100%}}
th,td{{border:1px solid rgba(255,255,255,.15);padding:8px 12px;text-align:left;font-size:13px}}
th{{background:rgba(255,255,255,.08);color:#b0c4ff}}
td{{color:#b8cce0}}
blockquote{{border-left:3px solid rgba(102,126,234,.6);padding:6px 14px;margin:10px 0;color:#90a8c0;background:rgba(255,255,255,.03);border-radius:0 6px 6px 0}}
hr{{border:none;border-top:1px solid rgba(255,255,255,.1);margin:24px 0}}
a{{color:#667eea}}
a:hover{{color:#8898f0}}
.version-tag{{color:#6a7a8a;font-size:13px;margin-top:4px}}
</style>
</head>
<body>
<div class="top-bar">
  <a href="/">&larr; 返回主页</a>
  <span class="title">Multi-LLM Search &nbsp;·&nbsp; 用户使用手册</span>
</div>
<div class="container">
{body}
</div>
</body>
</html>"""


# ==================== 内嵌 HTML ====================
SEARCH_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Multi-LLM Search</title>
<script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:linear-gradient(135deg,#1a1a2e,#16213e,#0f3460);min-height:100vh;color:#e0e0e0;padding:10px 20px}
.container{max-width:1400px;margin:0 auto}
.header{text-align:center;padding:10px 0 15px;color:#fff}
.header h1{font-size:2em;margin-bottom:6px;letter-spacing:1px}
.header p{opacity:.7;font-size:14px}
.card{background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.12);border-radius:12px;margin-bottom:16px;overflow:hidden;backdrop-filter:blur(10px)}
.card-header{padding:12px 18px;background:rgba(255,255,255,.05);border-bottom:1px solid rgba(255,255,255,.08);font-size:13px;font-weight:600;color:#a0b4cc}
.card-body{padding:18px}
.platform-row{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:14px;align-items:center}
.platform-label{font-size:13px;color:#a0b4cc;margin-right:4px}
.apikey-toggle-link{font-size:12px;color:#e55;cursor:pointer;text-decoration:underline;margin-left:auto;font-weight:500}
.apikey-toggle-link:hover{color:#f88}
.apikey-area{display:none;margin:0 0 10px 0;padding:10px;background:rgba(0,0,0,.15);border-radius:8px}
.apikey-area.visible{display:block}
.chip{display:inline-flex;align-items:center;gap:6px;padding:6px 14px;border-radius:20px;cursor:pointer;font-size:13px;border:1px solid rgba(255,255,255,.2);background:rgba(255,255,255,.05);color:#cdd;transition:all .2s;user-select:none}
.chip input{display:none}
.chip.checked{background:rgba(102,126,234,.35);border-color:#667eea;color:#fff}
.chip .dot{width:7px;height:7px;border-radius:50%;background:currentColor;opacity:.6}
.chip.checked .dot{opacity:1;background:#667eea}
.chip.mode-api{background:rgba(76,175,80,.12);border-color:rgba(76,175,80,.4);color:#a5d6a7}
.chip.mode-api.checked{background:rgba(76,175,80,.3);color:#c8e6c9}
.chip.mode-api .dot{background:#4caf50;opacity:1}
.chip.mode-web{background:rgba(66,133,244,.12);border-color:rgba(66,133,244,.4);color:#90caf9}
.chip.mode-web.checked{background:rgba(66,133,244,.3);color:#bbdefb}
.chip.mode-web .dot{background:#4285f4;opacity:1}
.apikey-row{display:flex;align-items:center;gap:8px;margin-bottom:4px}
.apikey-input{flex:1;padding:7px 12px;background:rgba(0,0,0,.3);border:1px solid rgba(255,255,255,.15);border-radius:6px;color:#e0e0e0;font-size:13px;outline:none;font-family:monospace;transition:border .2s}
.apikey-input:focus{border-color:#667eea}
.apikey-toggle{font-size:13px;padding:5px 8px}
.apikey-save{font-size:12px;padding:5px 12px;background:rgba(102,126,234,.25);border-color:#667eea;color:#b0c4ff}
.apikey-status{font-size:12px;color:#8a9cc5;white-space:nowrap}
.apikey-hint{font-size:11px;color:#7a8a9c;line-height:1.5}
.apikey-hint a{color:#667eea;text-decoration:underline}
.prompt-editor-wrap{position:relative;margin:0}
.prompt-tab-bar{display:flex;border-bottom:1px solid rgba(255,255,255,.12);margin-bottom:-1px}
.prompt-tab{padding:5px 14px;font-size:12px;color:#8a9cc5;cursor:pointer;border:1px solid transparent;border-bottom:none;border-radius:4px 4px 0 0;transition:color .15s,background .15s;user-select:none}
.prompt-tab:hover{color:#cce}
.prompt-tab.active{color:#c8d8ff;background:rgba(0,0,0,.3);border-color:rgba(255,255,255,.12)}
.prompt-area{width:100%;padding:12px 14px;background:rgba(0,0,0,.3);border:1px solid rgba(255,255,255,.15);border-top-left-radius:0;border-top-right-radius:4px;border-bottom-left-radius:8px;border-bottom-right-radius:8px;color:#e0e0e0;font-size:16px;resize:vertical;min-height:90px;outline:none;transition:border .2s;box-sizing:border-box}
.prompt-area:focus{border-color:#667eea}
.prompt-preview{cursor:text;overflow-y:auto}
.btn-search{display:block;width:100%;padding:13px;background:linear-gradient(135deg,#667eea,#764ba2);color:#fff;border:none;border-radius:8px;font-size:15px;font-weight:600;cursor:pointer;margin-top:12px;transition:all .2s;letter-spacing:.5px}
.btn-search:hover{transform:translateY(-1px);box-shadow:0 6px 20px rgba(102,126,234,.4)}
.btn-search:disabled{background:#444;cursor:not-allowed;transform:none;box-shadow:none}
.results-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:14px;margin-bottom:16px}
.result-card{background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.1);border-radius:10px;overflow:hidden;transition:all .3s}
.result-card.done{border-color:rgba(40,167,69,.4)}
.result-card.error{border-color:rgba(220,53,69,.4)}
.result-card.expanded{grid-column:1/-1;z-index:10}
.result-card.expanded .r-body{max-height:70vh}
.result-card .r-header{padding:10px 14px;display:flex;align-items:center;gap:8px;background:rgba(0,0,0,.2);font-size:13px;font-weight:600}
.result-card .r-badge{padding:2px 8px;border-radius:10px;font-size:11px;background:rgba(255,255,255,.1)}
.result-card.done .r-badge{background:rgba(40,167,69,.3);color:#5cb85c}
.result-card.error .r-badge{background:rgba(220,53,69,.3);color:#e55}
.result-card .r-body{padding:12px 14px;font-size:15px;line-height:1.7;max-height:320px;overflow-y:auto;color:#cdd;word-break:break-word}
.result-card .r-body .placeholder{color:#555;font-style:italic;white-space:pre-wrap}
.r-actions{display:flex;gap:6px;margin-left:auto}
.btn-sm{padding:3px 10px;border-radius:6px;border:1px solid rgba(255,255,255,.2);background:rgba(255,255,255,.08);color:#bcc;font-size:11px;cursor:pointer;transition:all .2s;white-space:nowrap}
.btn-sm:hover{background:rgba(255,255,255,.18);color:#fff}
.edit-textarea{width:100%;min-height:200px;max-height:50vh;background:rgba(0,0,0,.3);color:#cdd;border:1px solid rgba(100,200,255,.3);border-radius:6px;padding:10px;font-size:14px;line-height:1.6;font-family:inherit;resize:vertical}
.btn-sm:disabled{opacity:.4;cursor:not-allowed}
.btn-sm.copied{background:rgba(40,167,69,.3);border-color:rgba(40,167,69,.5);color:#5cb85c}
.btn-sm.btn-stop{background:rgba(220,53,69,.15);border-color:rgba(220,53,69,.4);color:#e88}
.btn-sm.btn-stop:hover{background:rgba(220,53,69,.3);color:#f99}
.agg-header-row{display:flex;align-items:center;gap:10px}
.agg-header-row .card-header-text{flex:1}
.agg-section{display:none}
.agg-section.visible{display:block}
.agg-content{font-size:16px;line-height:1.8;word-break:break-word;color:#d0e0f0;padding:6px 0}
.suggestions-area{display:none;margin-bottom:12px;padding:12px 16px;background:rgba(102,126,234,.08);border:1px solid rgba(102,126,234,.2);border-radius:10px}
.suggestions-area.visible{display:block}
.suggestions-label{font-size:12px;color:#8a9cc5;margin-bottom:8px}
.suggestions-list{display:flex;flex-wrap:wrap;gap:8px}
.suggestion-chip{padding:6px 14px;border-radius:16px;background:rgba(102,126,234,.15);border:1px solid rgba(102,126,234,.3);color:#b0c4ff;font-size:13px;cursor:pointer;transition:all .2s;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.suggestion-chip:hover{background:rgba(102,126,234,.3);border-color:#667eea;color:#fff}
.kb-status{font-size:12px;color:#8a9cc5;margin-left:6px}
.kb-status a{color:#667eea;text-decoration:underline}
#kbToast{position:fixed;bottom:24px;right:24px;background:#1e293b;border:1px solid #334155;border-radius:10px;padding:12px 20px;color:#e2e8f0;font-size:13px;box-shadow:0 4px 20px rgba(0,0,0,0.4);z-index:9999;display:none;max-width:400px}
#kbToast .spinner{display:inline-block;width:14px;height:14px;border:2px solid #667eea;border-top-color:transparent;border-radius:50%;animation:spin 0.8s linear infinite;vertical-align:middle;margin-right:6px}
#kbToast a{color:#667eea;text-decoration:underline}
#kbToast .kb-toast-close{cursor:pointer;float:right;margin-left:12px;color:#94a3b8;font-size:16px}
.md-rendered h1,.md-rendered h2,.md-rendered h3,.md-rendered h4{color:#e0ecff;margin:12px 0 6px;font-weight:600}
.md-rendered h1{font-size:1.3em;border-bottom:1px solid rgba(255,255,255,.1);padding-bottom:4px}
.md-rendered h2{font-size:1.15em}
.md-rendered h3{font-size:1.05em}
.md-rendered p{margin:6px 0}
.md-rendered ul,.md-rendered ol{margin:6px 0 6px 20px;padding:0}
.md-rendered li{margin:3px 0}
.md-rendered code{background:rgba(255,255,255,.1);padding:1px 5px;border-radius:3px;font-size:12px;font-family:'Consolas','Monaco',monospace}
.md-rendered pre{background:rgba(0,0,0,.3);border:1px solid rgba(255,255,255,.1);border-radius:6px;padding:10px;overflow-x:auto;margin:8px 0}
.md-rendered pre code{background:none;padding:0}
.md-rendered blockquote{border-left:3px solid rgba(102,126,234,.5);padding:4px 12px;margin:8px 0;color:#a0b4cc;background:rgba(255,255,255,.03)}
.md-rendered table{border-collapse:collapse;margin:8px 0;width:100%}
.md-rendered th,.md-rendered td{border:1px solid rgba(255,255,255,.15);padding:6px 10px;text-align:left;font-size:12px}
.md-rendered th{background:rgba(255,255,255,.08);color:#b0c4ff}
.md-rendered hr{border:none;border-top:1px solid rgba(255,255,255,.12);margin:10px 0}
.md-rendered strong{color:#e8f0ff}
.md-rendered a{color:#667eea}
.agg-prompt-toggle{font-size:12px;color:#8a9cc5;cursor:pointer;text-decoration:underline}
.agg-prompt-toggle:hover{color:#b0c4ff}
.agg-prompt-area{display:none;margin:4px 0 8px;padding:0}
.agg-prompt-area.visible{display:block}
.agg-prompt-area textarea{width:100%;padding:10px 12px;background:rgba(0,0,0,.3);border:1px solid rgba(255,255,255,.15);border-radius:8px;color:#e0e0e0;font-size:12px;resize:vertical;min-height:80px;outline:none;transition:border .2s;font-family:inherit;line-height:1.6;box-sizing:border-box}
.agg-prompt-area textarea:focus{border-color:#667eea}
.agg-model-tag{font-size:12px;color:#8a9cc5;font-weight:normal;padding:2px 8px;background:rgba(102,126,234,.15);border-radius:8px;display:inline-block}
.agg-prompt-row{display:flex;align-items:center;justify-content:space-between;margin:8px 0 4px}
.agg-prompt-label{font-size:12px;color:#999}
.web-suffix-row{display:flex;align-items:center;gap:10px;margin:8px 0 4px}
.web-suffix-label{font-size:12px;color:#999}
.web-suffix-toggle{font-size:12px;color:#8a9cc5;cursor:pointer;text-decoration:underline}
.web-suffix-toggle:hover{color:#b0c4ff}
.web-suffix-actions{display:flex;align-items:center;gap:8px;margin-top:6px}
.web-suffix-hint{font-size:11px;color:#6a7a8a;line-height:1.5}
.spinner{display:inline-block;width:14px;height:14px;border:2px solid rgba(255,255,255,.2);border-top-color:#667eea;border-radius:50%;animation:spin .6s linear infinite;vertical-align:middle;margin-right:6px}
@keyframes spin{to{transform:rotate(360deg)}}
.status-row{font-size:12px;color:#6a8;margin-bottom:10px;min-height:18px}
.kb-modal{display:none;position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,.6);z-index:1000;justify-content:center;align-items:center}
.kb-modal.visible{display:flex}
.kb-modal-content{background:#1e2a3a;border:1px solid rgba(255,255,255,.15);border-radius:12px;width:420px;max-width:90%;box-shadow:0 10px 40px rgba(0,0,0,.5)}
.kb-modal-header{padding:16px 20px;border-bottom:1px solid rgba(255,255,255,.1);font-size:15px;font-weight:600;color:#e0e8f0}
.kb-modal-body{padding:20px}
.kb-modal-field{margin-bottom:16px}
.kb-modal-field:last-child{margin-bottom:0}
.kb-modal-field label{display:block;font-size:12px;color:#8a9cc5;margin-bottom:6px}
.kb-modal-field input{width:100%;padding:10px 12px;background:rgba(0,0,0,.3);border:1px solid rgba(255,255,255,.15);border-radius:6px;color:#e0e0e0;font-size:13px;outline:none;transition:border .2s;box-sizing:border-box}
.kb-modal-field input:focus{border-color:#667eea}
.kb-url-hint{font-size:11px;color:#6a7a8a;font-weight:normal}
.kb-modal-footer{padding:16px 20px;border-top:1px solid rgba(255,255,255,.1);display:flex;justify-content:flex-end;gap:10px}
.btn-primary{background:rgba(102,126,234,.35);border-color:#667eea;color:#b0c4ff}
.btn-primary:hover{background:rgba(102,126,234,.5)}
.site-footer{text-align:center;padding:24px 16px 16px;margin-top:32px;border-top:1px solid rgba(255,255,255,.08);color:#5a6a7a;font-size:11px;line-height:1.8}
.site-footer p:first-child{color:#7a8a9c}
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <h1>Multi-LLM Search</h1>
    <p>多平台并发对比 · 聚合总结 · 差异分析 · <a href="/docs/user-manual" target="_blank" style="color:rgba(255,255,255,.55);text-decoration:none;border-bottom:1px solid rgba(255,255,255,.25)">使用手册</a></p>
  </div>

  <!-- 搜索卡片 -->
  <div class="card">
    <div class="card-body">
      <div class="platform-row" style="align-items:center;flex-wrap:wrap;gap:4px 0;">
        <span class="platform-label">选择平台：</span>
        <span style="font-size:12px;color:#a0b4cc;white-space:nowrap;margin-right:4px;">点击切换API/WEB:</span>
        <div id="hybridPlatformChips" style="display:inline-flex;gap:6px;flex-wrap:wrap;"></div>
        <span style="font-size:12px;color:#a0b4cc;white-space:nowrap;margin-left:10px;margin-right:4px;">仅API:</span>
        <div id="apiOnlyPlatformChips" style="display:inline-flex;gap:6px;flex-wrap:wrap;"></div>
        <span style="font-size:12px;color:#a0b4cc;white-space:nowrap;margin-left:10px;margin-right:4px;">仅WEB:</span>
        <div id="webOnlyPlatformChips" style="display:inline-flex;gap:6px;flex-wrap:wrap;"></div>
        <span style="font-size:11px;color:#7a8a9c;margin-left:8px;white-space:nowrap;">(WEB模式可能会因平台页面变化而失效)</span>
        <span class="apikey-toggle-link" onclick="toggleApiKeyArea()" style="margin-left:auto;">点我输入可用的API KEY</span>
      </div>
      <div id="apiKeyArea" class="apikey-area">
        <div class="apikey-row">
          <input type="password" id="apiKeyInput" class="apikey-input" placeholder="请输入 API Key" autocomplete="off" />
          <button class="btn-sm apikey-toggle" onclick="toggleApiKeyVisibility()" title="显示/隐藏">👁</button>
          <button class="btn-sm apikey-save" id="apiKeySaveBtn" onclick="saveApiKey()" style="display:none">保存</button>
          <span id="apiKeyStatus" class="apikey-status"></span>
        </div>
        <div class="apikey-hint">请输入 <a href="https://oneapi-comate.baidu-int.com/token" target="_blank">oneapi-comate.baidu-int.com/token</a> 页面提供的 API Key，用于调用 DeepSeek、Kimi、GLM、MiniMax、Claude 等 API 平台及聚合分析功能。</div>
      </div>
      <div class="prompt-editor-wrap">
        <div class="prompt-tab-bar">
          <span class="prompt-tab active" id="promptTabEdit" onclick="switchPromptTab('edit')">编辑</span>
          <span class="prompt-tab" id="promptTabPreview" onclick="switchPromptTab('preview')">预览</span>
        </div>
        <textarea id="prompt" class="prompt-area" placeholder="输入你的问题..."></textarea>
        <div id="promptPreview" class="prompt-area prompt-preview md-rendered" style="display:none"></div>
      </div>
      <div id="suggestionsArea" class="suggestions-area">
        <div class="suggestions-label">建议的下一轮问题：</div>
        <div id="suggestionsList" class="suggestions-list"></div>
      </div>
      <div class="agg-prompt-row">
        <span class="agg-prompt-label">聚合分析模型：<span id="aggModelTag" class="agg-model-tag"></span></span>
        <span class="agg-prompt-toggle" onclick="toggleAggPrompt()">编辑聚合Prompt</span>
      </div>
      <div id="aggPromptArea" class="agg-prompt-area">
        <textarea id="aggPromptText"></textarea>
      </div>
      <div class="web-suffix-row">
        <span class="web-suffix-label">Web平台约束指令</span>
        <span class="web-suffix-toggle" onclick="toggleWebSuffix()">编辑</span>
        <span id="webSuffixStatus" class="apikey-status"></span>
      </div>
      <div id="webSuffixArea" class="agg-prompt-area">
        <textarea id="webSuffixText" placeholder="追加到 Web 平台 prompt 末尾的约束指令（防止平台切换到文档生成等特殊模式）"></textarea>
        <div class="web-suffix-actions">
          <button class="btn-sm" onclick="saveWebSuffix()">保存</button>
          <span class="web-suffix-hint">此指令会自动追加到发送给 DeepSeek、Kimi、豆包、千问等 Web 平台的每条 prompt 末尾，对 API 平台无效。</span>
        </div>
      </div>
      <button id="searchBtn" class="btn-search" onclick="startSearch()">搜索</button>
    </div>
  </div>

  <!-- 状态行 -->
  <div id="statusRow" class="status-row"></div>

  <!-- 各平台结果 -->
  <div id="resultsGrid" class="results-grid"></div>

  <!-- 聚合总结 -->
  <div id="aggSection" class="card agg-section">
    <div class="card-header agg-header-row">
      <span class="card-header-text">聚合总结 &amp; 差异分析</span>
      <span id="aggTimer" style="font-size:12px;color:#8cf;margin-left:8px;"></span>
      <button id="aggStartBtn" class="btn-sm" onclick="startAggregate()" disabled>开始分析</button>
      <button id="aggStopBtn" class="btn-sm" onclick="stopAggregate()" style="display:none;background:rgba(220,53,69,.4)">停止分析</button>
      <button id="aggCopyBtn" class="btn-sm" onclick="copyAggregateResult()" style="display:none">复制结果</button>
      <button id="kbPublishBtn" class="btn-sm" onclick="publishToKB()" style="display:none">保存到知识库</button>
      <button id="kbOpenBtn" class="btn-sm" onclick="openKBPage()" style="display:none">打开知识库</button>
    </div>
    <div class="card-body">
      <div id="aggContent" class="agg-content"></div>
    </div>
  </div>
</div>

<!-- KB 发布浮动通知（独立于搜索/聚合状态） -->
<div id="kbToast"></div>

<!-- KB 发布弹框 -->
<div id="kbModal" class="kb-modal">
  <div class="kb-modal-content">
    <div class="kb-modal-header">保存到知识库</div>
    <div class="kb-modal-body">
      <div class="kb-modal-field">
        <label>文档标题</label>
        <input type="text" id="kbTitleInput" placeholder="请输入知识库文档标题" />
      </div>
      <div class="kb-modal-field">
        <label>知识库URL <span class="kb-url-hint">(配置后自动保存)</span></label>
        <input type="text" id="kbUrlInput" placeholder="请输入知识库父页面URL" />
      </div>
    </div>
    <div class="kb-modal-footer">
      <button class="btn-sm" onclick="closeKBModal()">取消</button>
      <button class="btn-sm btn-primary" onclick="confirmKBPublish()">发布</button>
    </div>
  </div>
</div>

<!-- 版权声明 -->
<footer class="site-footer">
  <p>Copyright &copy; 2026 buanan@baidu.com | Multi-LLM Search Tool</p>
  <p>本工具仅供百度内部研发调试使用，不得对外传播或用于任何商业用途。使用即视为同意上述条款。</p>
</footer>

<script>
var platforms = {};
var currentSearchId = null;
var pollTimer = null;
var aggPlatform = "DS";
var aggModelName = "";
var searchStartTime = 0;
var POLL_TIMEOUT_MS = 1200000;  // 20分钟前端轮询超时（搜索+聚合可能较长）
var resultCache = {};  // {platform: content} 缓存各平台最新结果，供复制使用
var aggRawContent = "";  // 聚合原始文本缓存，用于复制
var kbPublishedTopicUrl = "";  // 已发布的知识库聚合页面 URL，用于更新模式
var aggStartTime = 0;    // 聚合开始时间戳（ms），用于标题栏计时
var searchPhaseDone = false;  // 搜索阶段是否完成
var lastResultStatus = {};    // 各平台上次状态缓存，避免重复渲染
var DEFAULT_AGG_PROMPT = "";  // 从后端 /api/config 获取，唯一来源
var kbParentUrl = "";  // 知识库父页面URL，从配置获取
var platformRetryStartedAt = {};  // {platform: timestamp(ms)} 记录各平台重试开始时间
var qianwenCountdownTimers = {};  // {platform: intervalId} qianwen读秒计时器

// 加载平台配置
function loadConfig() {
  var xhr = new XMLHttpRequest();
  xhr.open("GET", "/api/config", true);
  xhr.onload = function() {
    if (xhr.status !== 200) {
      console.error("[配置] 请求失败:", xhr.status, xhr.responseText);
      return;
    }
    if (xhr.status === 200) {
      try {
        var data = JSON.parse(xhr.responseText);
        platforms = data.platforms || {};
        aggPlatform = data.agg_platform || "DS";
        aggModelName = data.agg_model || "";
        DEFAULT_AGG_PROMPT = data.default_agg_prompt || "";
        var aggName = data.agg_name || aggPlatform;
        var defaults = data.defaults || [];
        var hybridPlats = data.hybrid_platforms || [];
        var apiOnlyPlats = data.api_only_platforms || [];
        var webOnlyPlats = data.web_only_platforms || [];
        var defaultModes = data.default_modes || {};
        renderChips(hybridPlats, apiOnlyPlats, webOnlyPlats, defaults, defaultModes);
        // 显示聚合模型名称
        var tag = document.getElementById("aggModelTag");
        if (tag && aggModelName) tag.textContent = aggName + " / " + aggModelName;
        else if (tag) tag.textContent = aggName;
        // 初始化聚合 prompt 编辑框
        var pt = document.getElementById("aggPromptText");
        if (pt && !pt.value) pt.value = DEFAULT_AGG_PROMPT;
        // 初始化 API Key 输入框
        var akInput = document.getElementById("apiKeyInput");
        if (akInput) {
          akInput.placeholder = data.api_key_configured ? data.api_key_masked : "未配置，请输入 API Key";
          akInput._origMasked = data.api_key_masked || "";
          akInput.value = "";
          akInput.addEventListener("input", function() {
            document.getElementById("apiKeySaveBtn").style.display = this.value ? "" : "none";
            document.getElementById("apiKeyStatus").textContent = "";
          });
        }
        // 初始化 Web 平台约束指令
        var ws = document.getElementById("webSuffixText");
        if (ws && !ws.value) ws.value = data.web_prompt_suffix || "";
        // 保存知识库URL
        kbParentUrl = data.kb_parent_url || "";
      } catch(e) {}
    }
  };
  xhr.send();
}

function toggleWebSuffix() {
  var area = document.getElementById("webSuffixArea");
  area.classList.toggle("visible");
}

function saveWebSuffix() {
  var text = document.getElementById("webSuffixText").value;
  var status = document.getElementById("webSuffixStatus");
  status.textContent = "保存中...";
  status.style.color = "#8a9cc5";
  var xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/save-web-suffix", true);
  xhr.setRequestHeader("Content-Type", "application/json");
  xhr.onload = function() {
    if (xhr.status !== 200) {
      console.error("[重试] 请求失败:", xhr.status, xhr.responseText);
      alert("重试失败: " + (xhr.status === 404 ? "任务已过期，请重新搜索" : xhr.responseText));
      return;
    }
    if (xhr.status === 200) {
      status.textContent = "已保存";
      status.style.color = "#5cb85c";
      setTimeout(function(){ status.textContent = ""; }, 3000);
    } else {
      status.textContent = "保存失败";
      status.style.color = "#e55";
    }
  };
  xhr.onerror = function() { status.textContent = "网络错误"; status.style.color = "#e55"; };
  xhr.send(JSON.stringify({suffix: text}));
}

function toggleApiKeyArea() {
  var area = document.getElementById("apiKeyArea");
  if (area.className.indexOf("visible") >= 0) {
    area.className = "apikey-area";
  } else {
    area.className = "apikey-area visible";
  }
}

function toggleApiKeyVisibility() {
  var inp = document.getElementById("apiKeyInput");
  inp.type = inp.type === "password" ? "text" : "password";
}

function saveApiKey() {
  var inp = document.getElementById("apiKeyInput");
  var key = inp.value.trim();
  if (!key) return;
  var status = document.getElementById("apiKeyStatus");
  var btn = document.getElementById("apiKeySaveBtn");
  status.textContent = "保存中...";
  status.style.color = "#8a9cc5";
  btn.disabled = true;
  var xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/save-apikey", true);
  xhr.setRequestHeader("Content-Type", "application/json");
  xhr.onload = function() {
    if (xhr.status !== 200) {
      console.error("[重试] 请求失败:", xhr.status, xhr.responseText);
      alert("重试失败: " + (xhr.status === 404 ? "任务已过期，请重新搜索" : xhr.responseText));
      return;
    }
    btn.disabled = false;
    if (xhr.status === 200) {
      status.textContent = "已保存";
      status.style.color = "#5cb85c";
      btn.style.display = "none";
      inp.value = "";
      inp.placeholder = key.substring(0,6) + "****" + key.substring(key.length - 4);
      setTimeout(function(){ status.textContent = ""; }, 3000);
    } else {
      try { var d = JSON.parse(xhr.responseText); status.textContent = d.error || "保存失败"; }
      catch(e) { status.textContent = "保存失败"; }
      status.style.color = "#e55";
    }
  };
  xhr.onerror = function() { btn.disabled = false; status.textContent = "网络错误"; status.style.color = "#e55"; };
  xhr.send(JSON.stringify({api_key: key}));
}

function renderHybridChip(key, info, checked, mode) {
  var chip = document.createElement("label");
  var cls = "chip";
  if (checked) {
    cls += " checked mode-" + mode;
  }
  chip.className = cls;
  chip.setAttribute("data-key", key);
  chip.setAttribute("data-mode", checked ? mode : "");
  var dot = document.createElement("span");
  dot.className = "dot";
  var txt = document.createTextNode((info.name || key) + (checked ? (mode === "api" ? " [API]" : " [WEB]") : ""));
  chip.appendChild(dot);
  chip.appendChild(txt);
  chip.onclick = function(e) {
    if (e.target.tagName === "INPUT") return;
    var currentMode = chip.getAttribute("data-mode") || "";
    var isChecked = chip.classList.contains("checked");
    if (!isChecked) {
      chip.className = "chip checked mode-api";
      chip.setAttribute("data-mode", "api");
      txt.textContent = (info.name || key) + " [API]";
    } else if (currentMode === "api") {
      chip.className = "chip checked mode-web";
      chip.setAttribute("data-mode", "web");
      txt.textContent = (info.name || key) + " [WEB]";
    } else {
      chip.className = "chip";
      chip.setAttribute("data-mode", "");
      txt.textContent = info.name || key;
    }
  };
  return chip;
}

function renderFixedChip(key, info, checked, mode) {
  var chip = document.createElement("label");
  var cls = "chip";
  if (checked) {
    cls += " checked mode-" + mode;
  }
  chip.className = cls;
  chip.setAttribute("data-key", key);
  chip.setAttribute("data-mode", checked ? mode : "");
  var dot = document.createElement("span");
  dot.className = "dot";
  var txt = document.createTextNode(info.name || key);
  chip.appendChild(dot);
  chip.appendChild(txt);
  chip.onclick = function(e) {
    if (e.target.tagName === "INPUT") return;
    var isChecked = chip.classList.contains("checked");
    if (!isChecked) {
      chip.className = "chip checked mode-" + mode;
      chip.setAttribute("data-mode", mode);
    } else {
      chip.className = "chip";
      chip.setAttribute("data-mode", "");
    }
  };
  return chip;
}

function renderChips(hybridPlats, apiOnlyPlats, webOnlyPlats, defaults, defaultModes) {
  var hybridContainer = document.getElementById("hybridPlatformChips");
  var apiOnlyContainer = document.getElementById("apiOnlyPlatformChips");
  var webOnlyContainer = document.getElementById("webOnlyPlatformChips");
  hybridContainer.innerHTML = "";
  apiOnlyContainer.innerHTML = "";
  webOnlyContainer.innerHTML = "";
  for (var i = 0; i < hybridPlats.length; i++) {
    var key = hybridPlats[i];
    var info = platforms[key];
    if (!info) continue;
    var checked = defaults.indexOf(key) >= 0;
    var mode = defaultModes[key] || "api";
    hybridContainer.appendChild(renderHybridChip(key, info, checked, mode));
  }
  for (var i = 0; i < apiOnlyPlats.length; i++) {
    var key = apiOnlyPlats[i];
    var info = platforms[key];
    if (!info) continue;
    var checked = defaults.indexOf(key) >= 0;
    apiOnlyContainer.appendChild(renderFixedChip(key, info, checked, "api"));
  }
  for (var i = 0; i < webOnlyPlats.length; i++) {
    var key = webOnlyPlats[i];
    var info = platforms[key];
    if (!info) continue;
    var checked = defaults.indexOf(key) >= 0;
    webOnlyContainer.appendChild(renderFixedChip(key, info, checked, "web"));
  }
}

function getSelectedPlatforms() {
  var selected = [];
  var modes = {};
  var allContainers = ["hybridPlatformChips", "apiOnlyPlatformChips", "webOnlyPlatformChips"];
  for (var c = 0; c < allContainers.length; c++) {
    var container = document.getElementById(allContainers[c]);
    if (!container) continue;
    var chips = container.querySelectorAll(".chip");
    for (var i = 0; i < chips.length; i++) {
      if (chips[i].classList.contains("checked")) {
        var key = chips[i].getAttribute("data-key");
        var mode = chips[i].getAttribute("data-mode") || "";
        selected.push(key);
        modes[key] = mode;
      }
    }
  }
  return { platforms: selected, modes: modes };
}

function switchPromptTab(tab) {
  var editEl = document.getElementById("prompt");
  var previewEl = document.getElementById("promptPreview");
  var tabEdit = document.getElementById("promptTabEdit");
  var tabPreview = document.getElementById("promptTabPreview");
  if (tab === 'preview') {
    var md = editEl.value;
    previewEl.innerHTML = md ? marked.parse(md) : '<span style="color:#666;font-style:italic">（无内容）</span>';
    editEl.style.display = 'none';
    previewEl.style.display = 'block';
    tabEdit.classList.remove('active');
    tabPreview.classList.add('active');
  } else {
    editEl.style.display = 'block';
    previewEl.style.display = 'none';
    tabEdit.classList.add('active');
    tabPreview.classList.remove('active');
    editEl.focus();
  }
}

function startSearch() {
  var prompt = document.getElementById("prompt").value.trim();
  if (!prompt) { alert("请输入问题"); return; }
  var selData = getSelectedPlatforms();
  var selected = selData.platforms;
  var platformModes = selData.modes;
  if (selected.length === 0) { alert("请选择至少一个平台"); return; }

  // 清空旧结果
  stopPoll();
  hideSuggestions();
  currentSearchId = null;
  resultCache = {};
  aggRawContent = "";
  kbPublishedTopicUrl = "";
  document.getElementById("resultsGrid").innerHTML = "";
  document.getElementById("aggSection").className = "card agg-section";
  document.getElementById("aggContent").innerHTML = "";
  document.getElementById("aggStartBtn").disabled = true;
  document.getElementById("aggStartBtn").textContent = "开始分析";
  document.getElementById("aggStopBtn").style.display = "none";
  document.getElementById("aggCopyBtn").style.display = "none";
  document.getElementById("kbPublishBtn").style.display = "none";
  document.getElementById("kbOpenBtn").style.display = "none";
  document.getElementById("aggTimer").textContent = "";
  aggStartTime = 0;
  searchPhaseDone = false;
  lastResultStatus = {};
  document.getElementById("statusRow").innerHTML = '<span class="spinner"></span>搜索中...';

  // 预渲染平台卡片（pending 状态）
  renderResultCards(selected);

  document.getElementById("searchBtn").disabled = true;
  searchStartTime = Date.now();

  var xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/search", true);
  xhr.setRequestHeader("Content-Type", "application/json");
  xhr.onload = function() {
    if (xhr.status !== 200) {
      console.error("[搜索] 请求失败:", xhr.status, xhr.responseText);
      document.getElementById("searchBtn").disabled = false;
      setStatus("搜索请求失败: " + (xhr.status === 404 ? "服务端错误" : ("HTTP " + xhr.status)));
      return;
    }
    try {
      var data = JSON.parse(xhr.responseText);
      currentSearchId = data.search_id;
      startPoll();
    } catch(e) {
      setStatus("解析响应失败");
      document.getElementById("searchBtn").disabled = false;
    }
  };
  xhr.onerror = function() {
    setStatus("网络错误");
    document.getElementById("searchBtn").disabled = false;
  };
  xhr.send(JSON.stringify({
    prompt: prompt,
    platforms: selected,
    platform_modes: platformModes,
    agg_platform: aggPlatform
  }));
}

function renderResultCards(platformList) {
  var grid = document.getElementById("resultsGrid");
  grid.innerHTML = "";
  for (var i = 0; i < platformList.length; i++) {
    var key = platformList[i];
    var info = platforms[key] || {};
    var card = document.createElement("div");
    card.className = "result-card";
    card.id = "card-" + key;
    card.innerHTML = (
      '<div class="r-header">' + (info.name || key) +
      '<span class="r-badge">等待中</span>' +
      '<span class="r-actions" id="actions-' + key + '">' +
      '<button class="btn-sm" onclick="toggleExpandCard(\\x27' + key + '\\x27, this)" title="放大/还原">&#x26F6;</button>' +
      '<button class="btn-sm" onclick="retryPlatform(\\x27' + key + '\\x27)">重试</button>' +
      '</span>' +
      '</div>' +
      '<div class="r-body" id="body-' + key + '">' +
      '<span class="placeholder"><span class="spinner"></span>等待响应...</span></div>'
    );
    grid.appendChild(card);
  }
}

function updateResultCard(key, result) {
  var card = document.getElementById("card-" + key);
  var body = document.getElementById("body-" + key);
  var actions = document.getElementById("actions-" + key);
  if (!card || !body) return;
  var info = platforms[key] || {};
  var status = result.status;

  // 跳过重复渲染：done/error 状态一旦渲染过就不再更新（避免每秒重建 DOM）
  var prevStatus = lastResultStatus[key];
  if (prevStatus === status && (status === "done" || status === "error")) return;
  // 如果正在编辑中，不要覆盖 textarea
  if (document.getElementById("edit-" + key)) return;
  lastResultStatus[key] = status;

  // 保留 expanded 状态
  var isExpanded = card.classList.contains("expanded");
  card.className = "result-card " + status + (isExpanded ? " expanded" : "");
  var badge = card.querySelector(".r-badge");
  var expandBtn = '<button class="btn-sm" onclick="toggleExpandCard(\\x27' + key + '\\x27, this)" title="放大/还原">&#x26F6;</button>';
  if (status === "done") {
    var elapsedTag = result.elapsed ? ' <span style="font-size:11px;color:#8f8;opacity:0.8">(' + result.elapsed + '秒)</span>' : '';
    var manualTag = result.manual ? ' <span style="font-size:10px;color:#ff8;opacity:0.7">[手动]</span>' : '';
    var actualMode = result.mode || (info.type === "web" ? "web" : "api");
    var badgeStyle = actualMode === "web"
        ? 'style="background:rgba(66,133,244,.3);color:#8af"'
        : 'style="background:rgba(40,167,69,.3);color:#5cb85c"';
    badge.textContent = "完成";
    card.querySelector(".r-header").innerHTML = (info.name || key) + elapsedTag + manualTag +
      '<span class="r-badge" ' + badgeStyle + '>完成</span>' +
      '<span class="r-actions" id="actions-' + key + '">' +
      expandBtn +
      '<button class="btn-sm" onclick="copyPlatformResult(\\x27' + key + '\\x27, this)">复制</button>' +
      '<button class="btn-sm" onclick="editPlatformResult(\\x27' + key + '\\x27)">编辑</button>' +
      '<button class="btn-sm" onclick="retryPlatform(\\x27' + key + '\\x27)">重试</button>' +
      '</span>';
    body.innerHTML = renderMarkdown(result.content || "");
    resultCache[key] = result.content || "";
  } else if (status === "error") {
    var elapsedTag = result.elapsed ? ' <span style="font-size:11px;color:#f88;opacity:0.8">(' + result.elapsed + '秒)</span>' : '';
    badge.textContent = "失败";
    card.querySelector(".r-header").innerHTML = (info.name || key) + elapsedTag +
      '<span class="r-badge">失败</span>' +
      '<span class="r-actions" id="actions-' + key + '">' +
      expandBtn +
      '<button class="btn-sm" onclick="editPlatformResult(\\x27' + key + '\\x27)">粘贴结果</button>' +
      '<button class="btn-sm" onclick="retryPlatform(\\x27' + key + '\\x27)">重试</button>' +
      '</span>';
    body.innerHTML = '<span style="color:#e55">' + escapeHtml(result.error || "未知错误") + '</span>';
    resultCache[key] = result.error || "未知错误";
  } else if (status === "running") {
    badge.textContent = "生成中";
    var runElapsed = result.started_at ? Math.round((Date.now()/1000 - result.started_at)) : 0;
    var runElapsedStr = runElapsed > 0 ? '（' + runElapsed + '秒）' : '';
    body.innerHTML = '<span class="placeholder"><span class="spinner"></span>生成中...' + runElapsedStr + '</span>';
    if (actions) actions.innerHTML = (
      expandBtn +
      '<button class="btn-sm btn-stop" onclick="stopPlatform(\\x27' + key + '\\x27)">停止</button>'
    );
  }
}

function startPoll() {
  pollTimer = setInterval(function() {
    if (!currentSearchId) return;
    // 前端超时保护：防止按钮永久禁用
    if (Date.now() - searchStartTime > POLL_TIMEOUT_MS) {
      setStatus("搜索超时，请重试");
      stopPoll();
      document.getElementById("searchBtn").disabled = false;
      return;
    }
    pollResults();
    // 聚合阶段才轮询聚合状态（aggStartTime>0 表示聚合已启动）
    if (aggStartTime > 0) {
      pollAggregate();
    }
  }, 1000);
}

function stopPoll() {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
}

function pollResults() {
  var xhr = new XMLHttpRequest();
  xhr.open("GET", "/api/result?id=" + currentSearchId, true);
  xhr.onload = function() {
    if (xhr.status === 404) {
      // 任务已过期（重启服务器等情况）：停止轮询，恢复按钮
      console.error("[轮询] 任务不存在(404)，停止轮询");
      stopPoll();
      aggStartTime = 0;
      document.getElementById("searchBtn").disabled = false;
      setStatus("任务已过期，请重新搜索");
      return;
    }
    if (xhr.status === 200) {
      try {
        var data = JSON.parse(xhr.responseText);
        var results = data.results || {};
        var keys = Object.keys(results);
        var doneCount = 0;
        for (var i = 0; i < keys.length; i++) {
          var k = keys[i];
          updateResultCard(k, results[k]);
          if (results[k].status === "done" || results[k].status === "error") doneCount++;
        }
        // 有至少1个平台完成时，启用"开始分析"按钮
        var hasDone = false;
        for (var j = 0; j < keys.length; j++) {
          if (results[keys[j]].status === "done") { hasDone = true; break; }
        }
        var aggBtn = document.getElementById("aggStartBtn");
        if (aggBtn && hasDone) aggBtn.disabled = false;
        // 显示聚合区域（让用户能看到按钮）
        if (hasDone) {
          document.getElementById("aggSection").className = "card agg-section visible";
        }

        // 搜索阶段状态
        if (!searchPhaseDone) {
          if (data.all_done) {
            searchPhaseDone = true;
            // 检测是否有平台报错或仍在生成中（running）
            var hasError = false;
            var hasRunning = false;
            for (var e = 0; e < keys.length; e++) {
              var s = results[keys[e]].status;
              if (s === "error") { hasError = true; }
              if (s === "running") { hasRunning = true; }
            }
            if (hasRunning) {
              // 仍有平台生成中，不自动触发（理论上 all_done 时不会出现，但保险起见）
              setStatus("搜索中...（" + doneCount + "/" + keys.length + " 完成）");
              searchPhaseDone = false;
            } else if (hasError) {
              // 有平台失败，不自动触发聚合，提示用户手动操作
              setStatus("部分平台未能获取响应，可手动启动聚合分析");
              // 搜索阶段已完成（无论成功/失败），恢复搜索按钮，允许用户开始新一轮搜索
              document.getElementById("searchBtn").disabled = false;
            } else {
              setStatus("所有平台已完成，自动启动聚合...");
              // 搜索阶段已完成，恢复搜索按钮
              document.getElementById("searchBtn").disabled = false;
              // 自动触发聚合（若已启动则不重复）
              if (aggStartTime === 0) startAggregate();
            }
          } else {
            setStatus("搜索中...（" + doneCount + "/" + keys.length + " 完成）");
          }
        }
      } catch(e) {}
    }
  };
  xhr.send();
}

function pollAggregate() {
  var xhr = new XMLHttpRequest();
  xhr.open("GET", "/api/aggregate?id=" + currentSearchId, true);
  xhr.onload = function() {
    if (xhr.status !== 200) {
      // 轮询失败：不弹 alert（避免僵死），只打日志，仅停止聚合轮询（不影响平台卡片轮询）
      console.error("[聚合轮询] 请求失败:", xhr.status, xhr.responseText);
      aggStartTime = 0;  // 停止 startPoll 里的 pollAggregate 调用，但保留 pollResults
      var aggEl = document.getElementById("aggContent");
      if (aggEl) aggEl.innerHTML = '<span style="color:#e55">聚合状态查询失败（' + xhr.status + '），请刷新页面或重新搜索</span>';
      var aggBtn = document.getElementById("aggStartBtn");
      if (aggBtn) { aggBtn.disabled = false; aggBtn.textContent = "重新分析"; }
      var stopBtn = document.getElementById("aggStopBtn");
      if (stopBtn) stopBtn.style.display = "none";
      return;
    }
    if (xhr.status === 200) {
      try {
        var data = JSON.parse(xhr.responseText);
        if (data.status === "done") {
          // 立即停止聚合轮询（防止 setInterval 再次触发时覆盖 aggContent）
          var aggElapsedFinal = aggStartTime > 0 ? Math.round((Date.now() - aggStartTime) / 1000) : 0;
          aggStartTime = 0;
          document.getElementById("aggSection").className = "card agg-section visible";
          document.getElementById("aggContent").innerHTML = renderMarkdown(data.content || "");
          aggRawContent = data.content || "";
          document.getElementById("aggCopyBtn").style.display = "";
          document.getElementById("aggStopBtn").style.display = "none";
          var kbBtn = document.getElementById("kbPublishBtn");
          kbBtn.style.display = "";
          kbBtn.textContent = kbPublishedTopicUrl ? "更新到知识库" : "保存到知识库";
          var openBtn = document.getElementById("kbOpenBtn");
          if (openBtn && kbPublishedTopicUrl) { openBtn.style.display = ""; }
          kbBtn.disabled = false;
          document.getElementById("aggStartBtn").textContent = "重新分析";
          document.getElementById("aggStartBtn").disabled = false;
          // 标题栏显示聚合最终耗时
          if (aggElapsedFinal > 0) {
            document.getElementById("aggTimer").innerHTML = '<span style="color:#8f8">(聚合 ' + aggElapsedFinal + '秒)</span>';
          }
          setStatus("完成");
          // 只有所有平台都已结束，才停止轮询。
          // 若仍有平台 running（用户提前手动触发聚合），继续轮询以更新卡片状态。
          var allPlatformsDone = true;
          if (typeof lastResultStatus !== "undefined") {
            var lkeys = Object.keys(lastResultStatus);
            for (var li = 0; li < lkeys.length; li++) {
              if (lastResultStatus[lkeys[li]] === "running") { allPlatformsDone = false; break; }
            }
          }
          if (allPlatformsDone) {
            stopPoll();
          } else {
            // 聚合完成但有平台还在 running：继续轮询平台卡片，聚合轮询已不需要
            aggStartTime = 0;  // 让 startPoll 里不再调 pollAggregate
          }
          document.getElementById("searchBtn").disabled = false;
          startSuggestionsPoll();
        } else if (data.status === "error") {
          document.getElementById("aggSection").className = "card agg-section visible";
          document.getElementById("aggStopBtn").style.display = "none";
          var errMsg = data.error || "聚合失败";
          var logsHtml = "";
          if (data.logs && data.logs.length > 0) {
            logsHtml = '<div class="agg-logs"><small>' + data.logs.map(function(l) { return escapeHtml(l); }).join('<br>') + '</small></div>';
          }
          document.getElementById("aggContent").innerHTML = '<span style="color:#e55">' + errMsg + '</span>' + logsHtml;
          document.getElementById("aggStartBtn").textContent = "重新分析";
          document.getElementById("aggStartBtn").disabled = false;
          if (aggStartTime > 0) {
            var aggElapsed = Math.round((Date.now() - aggStartTime) / 1000);
            document.getElementById("aggTimer").innerHTML = '<span style="color:#f88">(聚合 ' + aggElapsed + '秒，失败)</span>';
          }
          setStatus("完成（聚合失败）");
          // 聚合失败但有平台还在 running，继续轮询
          var allDone2 = true;
          if (typeof lastResultStatus !== "undefined") {
            var lk2 = Object.keys(lastResultStatus);
            for (var li2 = 0; li2 < lk2.length; li2++) {
              if (lastResultStatus[lk2[li2]] === "running") { allDone2 = false; break; }
            }
          }
          if (allDone2) { stopPoll(); } else { aggStartTime = 0; }
          document.getElementById("searchBtn").disabled = false;
        } else if (data.status === "stopped") {
          document.getElementById("aggStopBtn").style.display = "none";
          document.getElementById("aggStartBtn").textContent = "重新分析";
          document.getElementById("aggStartBtn").disabled = false;
          document.getElementById("aggContent").innerHTML = '<span style="color:#fa0">聚合已停止</span>';
          if (aggStartTime > 0) {
            var aggElapsed = Math.round((Date.now() - aggStartTime) / 1000);
            document.getElementById("aggTimer").innerHTML = '<span style="color:#fa0">(已停止 ' + aggElapsed + '秒)</span>';
          }
          setStatus("聚合已停止");
          // 聚合停止但有平台还在 running，继续轮询
          var allDone3 = true;
          if (typeof lastResultStatus !== "undefined") {
            var lk3 = Object.keys(lastResultStatus);
            for (var li3 = 0; li3 < lk3.length; li3++) {
              if (lastResultStatus[lk3[li3]] === "running") { allDone3 = false; break; }
            }
          }
          if (allDone3) { stopPoll(); } else { aggStartTime = 0; }
          document.getElementById("searchBtn").disabled = false;
        } else if (data.status === "running" || data.status === "pending") {
          // 更新标题栏计时（确保 aggStartTime 已初始化，避免显示极大值）
          var aggElapsed = aggStartTime > 0 ? Math.round((Date.now() - aggStartTime) / 1000) : 0;
          var elapsedStr = aggElapsed >= 60 ? Math.floor(aggElapsed/60) + "分" + (aggElapsed%60) + "秒" : aggElapsed + "秒";
          if (aggStartTime > 0) {
            document.getElementById("aggTimer").textContent = "(聚合 " + elapsedStr + ")";
          }
          // 每30秒更新一次 aggContent 心跳提示，让用户知道仍在运行
          var aggEl = document.getElementById("aggContent");
          if (aggElapsed > 0 && aggElapsed % 30 < 2) {
            var tips = [
              "正在分析各平台回答的异同点...",
              "正在综合各平台观点，生成摘要...",
              "AI 正在深度对比各平台回答...",
              "即将完成聚合分析，请稍候..."
            ];
            var tipIdx = Math.min(Math.floor(aggElapsed / 30), tips.length - 1);
            aggEl.innerHTML = '<span class="placeholder"><span class="spinner"></span>' + tips[tipIdx] + '（已等待' + elapsedStr + '）</span>';
          }
        }
      } catch(e) {}
    }
  };
  xhr.send();
}

function setStatus(msg) {
  document.getElementById("statusRow").textContent = msg;
}

function escapeHtml(s) {
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderMarkdown(text) {
  // 使用 marked.js 渲染 Markdown，如果加载失败则回退到 escapeHtml
  if (typeof marked !== "undefined" && marked.parse) {
    try {
      return '<div class="md-rendered">' + marked.parse(text || "") + '</div>';
    } catch(e) {}
  }
  return '<pre style="white-space:pre-wrap">' + escapeHtml(text || "") + '</pre>';
}

function toggleExpandCard(key, btn) {
  var card = document.getElementById("card-" + key);
  if (!card) return;
  card.classList.toggle("expanded");
  // 展开时滚动到该卡片
  if (card.classList.contains("expanded")) {
    card.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

function copyPlatformResult(platform, btn) {
  var text = resultCache[platform] || "";
  if (!text) { alert("暂无内容可复制"); return; }
  navigator.clipboard.writeText(text).then(function() {
    if (btn) {
      var orig = btn.textContent;
      btn.textContent = "已复制";
      btn.className = "btn-sm copied";
      setTimeout(function() { btn.textContent = orig; btn.className = "btn-sm"; }, 1500);
    }
  }).catch(function() {
    // fallback: textarea copy
    var ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    document.body.removeChild(ta);
    if (btn) {
      var orig2 = btn.textContent;
      btn.textContent = "已复制";
      btn.className = "btn-sm copied";
      setTimeout(function() { btn.textContent = orig2; btn.className = "btn-sm"; }, 1500);
    }
  });
}

function editPlatformResult(platform) {
  var body = document.getElementById("body-" + platform);
  if (!body) return;
  var card = document.getElementById("card-" + platform);
  // 自动展开卡片以获得更大编辑空间
  if (card && !card.classList.contains("expanded")) {
    card.classList.add("expanded");
  }
  var existing = resultCache[platform] || "";
  body.innerHTML = '<textarea id="edit-' + platform + '" class="edit-textarea" placeholder="请将 LLM 平台的响应内容粘贴到此处...">' +
    escapeHtml(existing) + '</textarea>' +
    '<div style="margin-top:8px;display:flex;gap:8px">' +
    '<button class="btn-sm" style="background:rgba(40,167,69,.5)" onclick="savePlatformResult(\\x27' + platform + '\\x27)">确认保存</button>' +
    '<button class="btn-sm" onclick="cancelEditPlatform(\\x27' + platform + '\\x27)">取消</button>' +
    '</div>';
  // 聚焦 textarea
  var ta = document.getElementById("edit-" + platform);
  if (ta) { ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length); }
}

function savePlatformResult(platform) {
  var ta = document.getElementById("edit-" + platform);
  if (!ta) return;
  var content = ta.value.trim();
  if (!content) { alert("内容不能为空"); return; }
  // 禁用按钮防止重复提交
  var btnContainer = ta.nextElementSibling;
  var btns = btnContainer ? btnContainer.querySelectorAll("button") : [];
  for (var i = 0; i < btns.length; i++) btns[i].disabled = true;
  // 找保存按钮，显示"保存中..."
  var saveBtn = null;
  for (var i = 0; i < btns.length; i++) {
    if (btns[i].textContent.indexOf("确认") >= 0 || btns[i].textContent.indexOf("保存") >= 0) {
      saveBtn = btns[i]; break;
    }
  }
  var origSaveBtnText = saveBtn ? saveBtn.textContent : null;
  if (saveBtn) saveBtn.textContent = "保存中...";

  function reEnableBtns() {
    for (var j = 0; j < btns.length; j++) btns[j].disabled = false;
    if (saveBtn && origSaveBtnText) saveBtn.textContent = origSaveBtnText;
  }

  // 发送到后端
  var xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/update-result", true);
  xhr.setRequestHeader("Content-Type", "application/json");
  xhr.onload = function() {
    if (xhr.status === 200) {
      // 更新前端缓存
      resultCache[platform] = content;
      // 立即在编辑区域下方显示"已保存"反馈
      var body = document.getElementById("body-" + platform);
      if (body) {
        body.innerHTML = '<div style="color:#8f8;padding:8px 0;font-size:13px">已保存，正在渲染...</div>';
      }
      // 短暂延时后刷新为 markdown 渲染
      setTimeout(function() {
        delete lastResultStatus[platform];
        pollResults();
      }, 300);
      // 重新启用聚合按钮（后端已重置聚合状态），并停止当前聚合轮询
      aggStartTime = 0;  // 停止 pollAggregate 的轮询，用户保存后需重新点"重新分析"
      document.getElementById("aggStopBtn").style.display = "none";
      var aggBtn = document.getElementById("aggStartBtn");
      if (aggBtn) { aggBtn.disabled = false; aggBtn.textContent = "重新分析"; }
      var aggSection = document.getElementById("aggSection");
      if (aggSection) aggSection.className = "card agg-section visible";
    } else {
      console.error("[保存] 请求失败:", xhr.status, xhr.responseText);
      reEnableBtns();
      var msg = xhr.status === 404 ? "任务已过期，请重新搜索" : xhr.responseText;
      try { msg = JSON.parse(xhr.responseText).error || msg; } catch(e) {}
      alert("保存失败: " + msg);
    }
  };
  xhr.onerror = function() {
    console.error("[保存] 网络错误");
    reEnableBtns();
    alert("保存失败: 网络错误");
  };
  xhr.ontimeout = function() {
    console.error("[保存] 请求超时");
    reEnableBtns();
    alert("保存失败: 请求超时");
  };
  xhr.timeout = 30000;
  xhr.send(JSON.stringify({ search_id: currentSearchId, platform: platform, content: content }));
}

function cancelEditPlatform(platform) {
  // 取消编辑，恢复原始渲染
  delete lastResultStatus[platform];
  pollResults();
}

function retryPlatform(platform) {
  if (!currentSearchId) return;
  // 重置卡片UI为loading状态
  var card = document.getElementById("card-" + platform);
  var body = document.getElementById("body-" + platform);
  var actions = document.getElementById("actions-" + platform);
  if (card) card.className = "result-card";
  var badge = card ? card.querySelector(".r-badge") : null;
  if (badge) badge.textContent = "重试中";
  // 清除该平台的状态缓存，允许重新渲染
  // 重置搜索阶段标志，让 pollResults 在重试完成后重新检测 all_done → 触发聚合
  // 不重置 aggStartTime，避免打断正在进行的聚合轮询（pollResults 里有 aggStartTime>0 守卫防止重复启动）
  searchPhaseDone = false;
  delete lastResultStatus[platform];

  // 记录重试开始时间
  platformRetryStartedAt[platform] = Date.now();

  // 清除旧的 qianwen 计时器
  if (qianwenCountdownTimers[platform]) {
    clearInterval(qianwenCountdownTimers[platform]);
    delete qianwenCountdownTimers[platform];
  }

  // 立即显示停止按钮
  var expandBtn = '<button class="btn-sm" onclick="toggleExpandCard(\\x27' + platform + '\\x27, this)" title="放大/还原">&#x26F6;</button>';
  if (actions) actions.innerHTML = expandBtn + '<button class="btn-sm btn-stop" onclick="stopPlatform(\\x27' + platform + '\\x27)">停止</button>';

  // qianwen 平台：body 显示读秒计时
  if (platform === "qianwen") {
    var startTs = platformRetryStartedAt[platform];
    if (body) body.innerHTML = '<span class="placeholder"><span class="spinner"></span>重试中... <span id="qianwen-countdown">0</span>秒</span>';
    qianwenCountdownTimers[platform] = setInterval(function() {
      var el = document.getElementById("qianwen-countdown");
      if (el) {
        el.textContent = Math.round((Date.now() - startTs) / 1000);
      } else {
        // 元素消失（卡片已更新），清除计时器
        clearInterval(qianwenCountdownTimers[platform]);
        delete qianwenCountdownTimers[platform];
      }
    }, 1000);
  } else {
    if (body) body.innerHTML = '<span class="placeholder"><span class="spinner"></span>重试中...</span>';
  }

  // 发起重试请求
  var xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/retry", true);
  xhr.setRequestHeader("Content-Type", "application/json");
  xhr.onload = function() {
    if (xhr.status !== 200) {
      console.error("[重试] 请求失败:", xhr.status, xhr.responseText);
      // 恢复卡片到 error 状态（不让它永久停留在重试中状态）
      delete lastResultStatus[platform];
      pollResults();
      setStatus("重试失败: " + (xhr.status === 404 ? "任务已过期，请重新搜索" : "HTTP " + xhr.status));
      return;
    }
    if (!pollTimer) {
      searchStartTime = Date.now();
      startPoll();
    }
  };
  xhr.send(JSON.stringify({ search_id: currentSearchId, platform: platform }));
}

function stopPlatform(platform) {
  if (!currentSearchId) return;
  // 清除 qianwen 计时器
  if (qianwenCountdownTimers[platform]) {
    clearInterval(qianwenCountdownTimers[platform]);
    delete qianwenCountdownTimers[platform];
  }
  // 立即给 UI 反馈：显示"停止中..."
  var body = document.getElementById("body-" + platform);
  if (body) body.innerHTML = '<span class="placeholder">停止中...</span>';
  // 禁用该卡片所有 btn-stop 按钮，防止重复点击
  var actions = document.getElementById("actions-" + platform);
  if (actions) {
    var stopBtns = actions.querySelectorAll(".btn-stop");
    for (var i = 0; i < stopBtns.length; i++) { stopBtns[i].disabled = true; stopBtns[i].textContent = "停止中..."; }
  }

  var xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/stop-platform", true);
  xhr.setRequestHeader("Content-Type", "application/json");
  xhr.onload = function() {
    // 无论成功失败，强制刷新该平台卡片状态
    delete lastResultStatus[platform];
    pollResults();
  };
  xhr.onerror = function() {
    console.error("[停止] 网络错误，platform=" + platform);
    delete lastResultStatus[platform];
    pollResults();
  };
  xhr.ontimeout = function() {
    console.error("[停止] 请求超时，platform=" + platform);
    delete lastResultStatus[platform];
    pollResults();
  };
  xhr.timeout = 10000;
  xhr.send(JSON.stringify({ search_id: currentSearchId, platform: platform }));
}

function toggleAggPrompt() {
  var area = document.getElementById("aggPromptArea");
  if (area.className.indexOf("visible") >= 0) {
    area.className = "agg-prompt-area";
  } else {
    area.className = "agg-prompt-area visible";
  }
}

function startAggregate() {
  if (!currentSearchId) return;
  var btn = document.getElementById("aggStartBtn");
  if (btn) btn.disabled = true;
  document.getElementById("aggStopBtn").style.display = "";
  document.getElementById("aggCopyBtn").style.display = "none";
  document.getElementById("kbPublishBtn").style.display = "none";
  document.getElementById("kbOpenBtn").style.display = "none";
  document.getElementById("aggContent").innerHTML = '<span class="placeholder"><span class="spinner"></span>聚合中...</span>';
  aggStartTime = Date.now();
  // 标记搜索阶段已结束（用户主动启动聚合），防止 pollResults 在所有平台完成时再次自动触发聚合
  searchPhaseDone = true;
  document.getElementById("aggTimer").textContent = "(聚合 0秒)";

  // 始终发送当前 prompt（无论用户是否编辑过）
  var customPrompt = "";
  var pt = document.getElementById("aggPromptText");
  if (pt && pt.value.trim()) {
    customPrompt = pt.value.trim();
  }

  var xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/aggregate/start", true);
  xhr.setRequestHeader("Content-Type", "application/json");
  xhr.onload = function() {
    if (xhr.status !== 200) {
      console.error("[聚合] 启动失败:", xhr.status, xhr.responseText);
      // 恢复按钮，避免永久 disabled
      if (btn) { btn.disabled = false; btn.textContent = "重新分析"; }
      document.getElementById("aggStopBtn").style.display = "none";
      document.getElementById("aggContent").innerHTML = '<span style="color:#e55">聚合启动失败，请重试</span>';
      return;
    }
    // 确保轮询正在运行（停止后重启时 pollTimer 可能已被清空）
    if (!pollTimer) {
      searchStartTime = Date.now();
      startPoll();
    }
    // 立即触发一次聚合轮询，确保计时器立即更新
    pollAggregate();
  };
  xhr.onerror = function() {
    console.error("[聚合] 网络错误");
    if (btn) { btn.disabled = false; btn.textContent = "重新分析"; }
    document.getElementById("aggStopBtn").style.display = "none";
    document.getElementById("aggContent").innerHTML = '<span style="color:#e55">聚合启动失败（网络错误），请重试</span>';
  };
  xhr.ontimeout = function() {
    console.error("[聚合] 启动请求超时");
    if (btn) { btn.disabled = false; btn.textContent = "重新分析"; }
    document.getElementById("aggStopBtn").style.display = "none";
    document.getElementById("aggContent").innerHTML = '<span style="color:#e55">聚合启动超时，请重试</span>';
  };
  xhr.timeout = 15000;
  xhr.send(JSON.stringify({ search_id: currentSearchId, custom_prompt: customPrompt }));
}

function stopAggregate() {
  if (!currentSearchId) return;
  var xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/aggregate/stop", true);
  xhr.setRequestHeader("Content-Type", "application/json");
  xhr.onload = function() {
    if (xhr.status !== 200) {
      // 停止失败：仅打日志，不弹 alert。恢复按钮状态让用户可以重试
      console.error("[聚合] 停止失败:", xhr.status, xhr.responseText);
      document.getElementById("aggStopBtn").style.display = "none";
      document.getElementById("aggStartBtn").disabled = false;
      document.getElementById("aggStartBtn").textContent = "重新分析";
      return;
    }
    document.getElementById("aggStopBtn").style.display = "none";
    document.getElementById("aggStartBtn").disabled = false;
    document.getElementById("aggStartBtn").textContent = "重新分析";
    document.getElementById("aggContent").innerHTML = '<span style="color:#fa0">聚合已停止，可点击"重新分析"重新启动</span>';
    if (aggStartTime > 0) {
      var elapsed = Math.round((Date.now() - aggStartTime) / 1000);
      document.getElementById("aggTimer").innerHTML = '<span style="color:#fa0">(已停止 ' + elapsed + '秒)</span>';
    }
    aggStartTime = 0;  // 停止 startPoll 里的 pollAggregate 调用
  };
  xhr.onerror = function() {
    console.error("[聚合] 停止请求网络错误");
    document.getElementById("aggStopBtn").style.display = "none";
    document.getElementById("aggStartBtn").disabled = false;
    document.getElementById("aggStartBtn").textContent = "重新分析";
  };
  xhr.ontimeout = function() {
    console.error("[聚合] 停止请求超时");
    document.getElementById("aggStopBtn").style.display = "none";
    document.getElementById("aggStartBtn").disabled = false;
    document.getElementById("aggStartBtn").textContent = "重新分析";
  };
  xhr.timeout = 10000;
  xhr.send(JSON.stringify({ search_id: currentSearchId }));
}

function copyAggregateResult(btn) {
  var text = aggRawContent || (document.getElementById("aggContent") ? document.getElementById("aggContent").textContent : "");
  if (!text) { alert("暂无内容可复制"); return; }
  var copyBtn = document.getElementById("aggCopyBtn");
  navigator.clipboard.writeText(text).then(function() {
    if (copyBtn) {
      copyBtn.textContent = "已复制";
      copyBtn.className = "btn-sm copied";
      setTimeout(function() { copyBtn.textContent = "复制结果"; copyBtn.className = "btn-sm"; }, 1500);
    }
  }).catch(function() {
    var ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    document.body.removeChild(ta);
    if (copyBtn) {
      copyBtn.textContent = "已复制";
      copyBtn.className = "btn-sm copied";
      setTimeout(function() { copyBtn.textContent = "复制结果"; copyBtn.className = "btn-sm"; }, 1500);
    }
  });
}

var suggestionsPollTimer = null;
function startSuggestionsPoll() {
  if (suggestionsPollTimer) clearInterval(suggestionsPollTimer);
  suggestionsPollTimer = setInterval(function() {
    if (!currentSearchId) return;
    var xhr = new XMLHttpRequest();
    xhr.open("GET", "/api/suggestions?id=" + currentSearchId, true);
    xhr.onload = function() {
    if (xhr.status !== 200) {
      // 轮询失败：停止轮询，不弹 alert（建议功能非核心，不阻断用户操作）
      console.error("[建议] 请求失败:", xhr.status, "，停止建议轮询");
      clearInterval(suggestionsPollTimer);
      suggestionsPollTimer = null;
      return;
    }
      if (xhr.status === 200) {
        try {
          var data = JSON.parse(xhr.responseText);
          var list = data.suggestions || [];
          if (list.length > 0) {
            renderSuggestions(list);
            clearInterval(suggestionsPollTimer);
            suggestionsPollTimer = null;
          }
        } catch(e) {}
      }
    };
    xhr.send();
  }, 2000);
}

function renderSuggestions(list) {
  var area = document.getElementById("suggestionsArea");
  var container = document.getElementById("suggestionsList");
  container.innerHTML = "";
  for (var i = 0; i < list.length; i++) {
    var chip = document.createElement("span");
    chip.className = "suggestion-chip";
    chip.textContent = list[i];
    chip.title = list[i];
    chip.onclick = (function(text) {
      return function() {
        document.getElementById("prompt").value = text;
        switchPromptTab('edit');
      };
    })(list[i]);
    container.appendChild(chip);
  }
  area.className = "suggestions-area visible";
}

function hideSuggestions() {
  document.getElementById("suggestionsArea").className = "suggestions-area";
  document.getElementById("suggestionsList").innerHTML = "";
  if (suggestionsPollTimer) { clearInterval(suggestionsPollTimer); suggestionsPollTimer = null; }
}

// ==================== 知识库发布 ====================
function extractTitleFromContent(text) {
  // 从 Markdown 内容中提取第一个标题
  if (!text) return "";
  var lines = text.split(/\\r?\\n/);
  for (var i = 0; i < Math.min(lines.length, 30); i++) {
    var line = lines[i].trim();
    var m = line.match(/^#{1,3}\\s+(.+)/);
    if (m) {
      var t = m[1].replace(/[*_`\\[\\]()#]/g, "").trim();
      if (t.length >= 2) return t.substring(0, 50);
    }
  }
  // 备选：第一行有意义文本
  for (var j = 0; j < Math.min(lines.length, 10); j++) {
    var line2 = lines[j].trim();
    if (!line2 || /^[-=*_~>#|\\s+]+$/.test(line2)) continue;
    var clean = line2.replace(/^[\\d.、)\\-*·]+\\s*/, "").replace(/[*_`\\[\\]()#]/g, "").trim();
    if (clean.length >= 2) return clean.substring(0, 50);
  }
  return "";
}

function publishToKB() {
  if (!currentSearchId) return;
  var btn = document.getElementById("kbPublishBtn");
  var isUpdate = !!kbPublishedTopicUrl;

  if (isUpdate) {
    // 更新模式：直接发布
    doKBPublish("", isUpdate);
  } else {
    // 新建模式：显示弹框
    var defaultTitle = extractTitleFromContent(aggRawContent);
    document.getElementById("kbTitleInput").value = defaultTitle || "";
    document.getElementById("kbUrlInput").value = kbParentUrl || "";
    document.getElementById("kbModal").classList.add("visible");
  }
}

function closeKBModal() {
  document.getElementById("kbModal").classList.remove("visible");
}

function confirmKBPublish() {
  var topicTitle = document.getElementById("kbTitleInput").value.trim();
  var kbUrl = document.getElementById("kbUrlInput").value.trim();

  // 保存知识库URL到配置
  if (kbUrl !== kbParentUrl) {
    saveKBUrl(kbUrl);
  }

  closeKBModal();
  doKBPublish(topicTitle, false);
}

function saveKBUrl(url) {
  var xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/save-kb-url", true);
  xhr.setRequestHeader("Content-Type", "application/json");
  xhr.onload = function() {
    if (xhr.status !== 200) {
      console.error("[重试] 请求失败:", xhr.status, xhr.responseText);
      alert("重试失败: " + (xhr.status === 404 ? "任务已过期，请重新搜索" : xhr.responseText));
      return;
    }
    if (xhr.status === 200) {
      kbParentUrl = url;
    }
  };
  xhr.send(JSON.stringify({ kb_url: url }));
}

function doKBPublish(topicTitle, isUpdate) {
  var btn = document.getElementById("kbPublishBtn");
  btn.disabled = true;
  btn.textContent = isUpdate ? "更新中..." : "发布中...";
  showKBToast('<span class="spinner"></span>' + (isUpdate ? "正在更新知识库..." : "正在保存到知识库..."));

  var payload = { search_id: currentSearchId };
  if (isUpdate) {
    payload.update_url = kbPublishedTopicUrl;
  } else {
    payload.topic_title = topicTitle || "";
  }

  var xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/publish-kb", true);
  xhr.setRequestHeader("Content-Type", "application/json");
  xhr.onload = function() {
    if (xhr.status !== 200) {
      console.error("[重试] 请求失败:", xhr.status, xhr.responseText);
      alert("重试失败: " + (xhr.status === 404 ? "任务已过期，请重新搜索" : xhr.responseText));
      return;
    }
    try {
      var data = JSON.parse(xhr.responseText);
      if (data.error) {
        showKBToast(data.error, true);
        btn.disabled = false;
        btn.textContent = isUpdate ? "更新到知识库" : "保存到知识库";
        return;
      }
      pollKBPublishStatus(data.publish_id);
    } catch(e) {
      btn.disabled = false;
      btn.textContent = isUpdate ? "更新到知识库" : "保存到知识库";
      showKBToast("请求失败", true);
    }
  };
  xhr.onerror = function() {
    btn.disabled = false;
    btn.textContent = isUpdate ? "更新到知识库" : "保存到知识库";
    showKBToast("网络错误", true);
  };
  xhr.send(JSON.stringify(payload));
}

function pollKBPublishStatus(publishId) {
  var timer = setInterval(function() {
    var xhr = new XMLHttpRequest();
    xhr.open("GET", "/api/publish-kb/status?id=" + publishId, true);
    xhr.onload = function() {
    if (xhr.status !== 200) {
      console.error("[重试] 请求失败:", xhr.status, xhr.responseText);
      alert("重试失败: " + (xhr.status === 404 ? "任务已过期，请重新搜索" : xhr.responseText));
      return;
    }
      try {
        var data = JSON.parse(xhr.responseText);
        if (data.status === "done") {
          clearInterval(timer);
          var pageUrl = (data.result && data.result.page_url) ? data.result.page_url : "";
          if (pageUrl) kbPublishedTopicUrl = pageUrl;
          if (pageUrl) {
            showKBToast('保存成功 <a href="' + pageUrl + '" target="_blank">查看知识库页面</a>', true);
          } else {
            showKBToast("保存成功", true);
          }
          var btn = document.getElementById("kbPublishBtn");
          if (btn) { btn.textContent = "更新到知识库"; btn.disabled = false; }
          var openBtn = document.getElementById("kbOpenBtn");
          if (openBtn && kbPublishedTopicUrl) { openBtn.style.display = ""; }
        } else if (data.status === "error") {
          clearInterval(timer);
          showKBToast(data.error || "发布失败", true);
          var btn = document.getElementById("kbPublishBtn");
          if (btn) { btn.textContent = kbPublishedTopicUrl ? "更新到知识库" : "保存到知识库"; btn.disabled = false; }
        }
        // status === "running": 继续轮询
      } catch(e) {}
    };
    xhr.send();
  }, 2000);
}

function showKBToast(html, closeable) {
  var toast = document.getElementById("kbToast");
  var closeBtn = closeable ? ' <span class="kb-toast-close" onclick="hideKBToast()">&times;</span>' : '';
  toast.innerHTML = html + closeBtn;
  toast.style.display = "block";
  if (closeable) {
    // 30秒后自动关闭
    setTimeout(function() { toast.style.display = "none"; }, 30000);
  }
}

function openKBPage() {
  if (kbPublishedTopicUrl) {
    window.open(kbPublishedTopicUrl, "_blank");
  }
}

function hideKBToast() {
  document.getElementById("kbToast").style.display = "none";
}

loadConfig();
</script>
</body>
</html>"""


# ==================== 启动服务 ====================
def main():
    # 命令行参数解析
    _no_browser = "--no-browser" in sys.argv or "-n" in sys.argv

    # 初始化日志系统
    _init_logging()

    url = f"http://localhost:{PORT}"
    print(f"[Multi-LLM-Search] 启动服务: {url}")

    os.makedirs(CONFIG_DIR, exist_ok=True)
    os.makedirs(SESSION_DIR, exist_ok=True)
    print(f"[Multi-LLM-Search] 本次会话存储目录: {SESSION_DIR}")

    # Windows 上 SO_REUSEADDR 允许多进程绑定同一端口，需要先检测
    import socket
    _sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        _sock.bind(("127.0.0.1", PORT))
    except OSError:
        print(f"[Multi-LLM-Search] 端口 {PORT} 已被占用，请先关闭旧进程再启动")
        print(f"  排查命令: netstat -ano | findstr {PORT}")
        _sock.close()
        sys.exit(1)
    _sock.close()

    ThreadingTCPServer.allow_reuse_address = True
    ThreadingTCPServer.daemon_threads = True  # 确保 Ctrl+C 时请求处理线程不阻塞退出
    server = ThreadingTCPServer(("", PORT), SearchHandler)

    if not _no_browser:
        t = threading.Thread(target=lambda: time.sleep(1.5) or open_browser(url), daemon=True)
        t.start()

    print("[Multi-LLM-Search] 按 Ctrl+C 停止")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[Multi-LLM-Search] 已停止")
    finally:
        _close_logging()


if __name__ == "__main__":
    # PyInstaller frozen 环境下子进程入口支持
    # 当命令行参数以 --DS/--DB/--KM/--QW 开头时，调用 llmchat_final
    if _IS_FROZEN and len(sys.argv) > 1 and sys.argv[1].startswith("--"):
        platform_flags = {"--DS", "--DB", "--KM", "--QW", "--GPT", "--GM", "--CD", "--GLM", "--MM"}
        if sys.argv[1] in platform_flags:
            # 设置 llmchat_final 需要的环境
            os.environ["PROJECT_ROOT"] = BASE_DIR
            # 导入并运行 llmchat_final 的 main 函数
            import runpy
            llmchat_path = os.path.join(_RESOURCE_DIR, "scripts", "llmchat_final.py")
            if os.path.exists(llmchat_path):
                # 使用 runpy 运行脚本（会设置 __name__ = "__main__"）
                runpy.run_path(llmchat_path, run_name="__main__")
                sys.exit(0)
            else:
                print(f"错误: llmchat_final.py 未找到: {llmchat_path}", file=sys.stderr)
                sys.exit(1)
    main()
