#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
UAT 端到端测试 — Playwright 浏览器操控主页面，模拟真实用户操作流程

测试流程：
  1. 启动 Chromium 浏览器，打开 http://localhost:8082
  2. 等待页面完全加载（平台 chips 渲染完毕）
  3. 在 textarea#prompt 输入测试 prompt
  4. 点击 button#searchBtn 触发搜索
  5. 观察 div#resultsGrid 中的 .result-card 从 pending → done/error
  6. 观察 div#aggContent 聚合内容是否渲染
  7. 通过 API 捕获后端 ###MONITOR### 日志
  8. 关键步骤截图保存
  9. 输出结构化 JSON 报告

用法:
  python test/uat_playwright_test.py                  # 单轮随机 prompt 子集
  python test/uat_playwright_test.py --rounds 3        # 3 轮（每轮随机选子集）
  python test/uat_playwright_test.py --prompt-id ai_intro poem # 指定 prompt
  python test/uat_playwright_test.py --headless        # 无头模式

输出:
  - stdout: 实时日志 + 最终 __RESULT_JSON__ 供上层脚本解析
  - uat_web_mode_report.json: 完整 JSON 报告
  - uat_screenshots/: 关键步骤截图
"""
import json
import time
import sys
import os
import re
import random
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright, Page, expect

BASE_URL = "http://localhost:8082"

# 全局统一超时：有结果（成功或失败）即完成，不等满 timeout
# 按 prompt 长度动态超时：短=60s, 中=120s, 长=180s
PLATFORM_TIMEOUT = 160  # 默认超时（兼容旧调用）
PROMPT_LENGTH_TIMEOUT = {"短": 60, "中": 120, "长": 180}
AGGREGATE_TIMEOUT = 120
PAGE_LOAD_TIMEOUT = 30  # 首页加载超时
RESULT_POLL_INTERVAL = 2  # 结果轮询间隔（秒）

class NodeTiming:
    """节点耗时计时器，记录UI操作各步骤耗时"""
    def __init__(self):
        self._marks = {}
        self._order = []

    def mark(self, name: str):
        """记录当前时间戳"""
        self._marks[name] = time.time()
        self._order.append(name)

    def elapsed(self, name: str) -> float:
        """获取某个标记的绝对时间（相对纪元）"""
        return self._marks.get(name, 0)

    def delta(self, from_name: str, to_name: str) -> float:
        """计算两个标记之间的耗时差"""
        t1 = self._marks.get(from_name)
        t2 = self._marks.get(to_name)
        if t1 is not None and t2 is not None:
            return round(t2 - t1, 3)
        return 0

    def since_start(self, name: str) -> float:
        """获取某个标记相对于start的耗时"""
        return self.delta('start', name)

    def to_dict(self) -> dict:
        """输出结构化节点耗时报告"""
        result = {}
        for name in self._order:
            if name == 'start':
                result[name] = 0
            else:
                result[name] = self.delta('start', name)
        return result

    def get_timing_report(self, search_start: float) -> dict:
        """生成完整时序报告（含delta）"""
        report = {}
        prev = 'start'
        for name in self._order:
            if name == 'start':
                report[name] = 0.0
            else:
                d = self.delta(prev, name)
                since_s = self.delta('start', name)
                report[name] = {'delta_s': round(d, 3), 'since_start_s': round(since_s, 3)}
            prev = name
        return report

# 浏览器复用 — 固定远程调试端口，跨进程共享浏览器实例
BROWSER_DEBUG_PORT = 9333
BROWSER_PORT_FILE = Path(__file__).parent.parent / "sync" / "uat_browser_port.txt"

# Web 模式测试的7个平台
WEB_MODE_PLATFORMS = ["DS", "KM", "CD", "DB", "QW", "GPT", "GM"]
# 混合平台（可切换 API/WEB 模式）
HYBRID_PLATFORMS = ["DS", "KM", "CD"]
# 必须选中的平台（全部7个WEB平台必选）
ALWAYS_SELECTED_PLATFORMS = {"DS", "KM", "CD", "DB", "QW", "GPT", "GM"}

# 重试配置
MAX_RETRIES = 1
RETRY_TIMEOUT = 300  # 单个平台重试超时

# 已知永久失败平台（跳过重试，避免 CD API 重试 358s 积累 Chrome 进程导致 TargetClosedError）
SKIP_RETRY_PLATFORMS = {"CD", "GLM", "MIMO"}

TEST_PROMPTS = [
    # 技术类
    {"id": "ai_intro", "text": "简述人工智能", "length": "短"},
    {"id": "ml_algo", "text": "请详细说明机器学习的主要算法类型、应用场景和优缺点，不少于300字", "length": "中"},
    {"id": "nlp_history", "text": "全面分析自然语言处理技术的发展历程、关键技术（如Transformer、BERT、GPT等）及未来趋势，不少于600字", "length": "长"},
    {"id": "python_vs_java", "text": "对比Python和Java的编程语言特性、适用场景和性能差异", "length": "中"},
    {"id": "cloud_arch", "text": "什么是微服务架构？它与单体架构相比有哪些优缺点？请举例说明", "length": "中"},
    # 生活常识类
    {"id": "healthy_diet", "text": "如何科学搭配一日三餐？请给出营养建议", "length": "短"},
    {"id": "travel_plan", "text": "规划一个为期7天的日本东京旅游行程，包括景点推荐和美食指南", "length": "长"},
    {"id": "fitness_tips", "text": "初学者如何开始跑步锻炼？请给出训练计划和注意事项", "length": "中"},
    # 工作职场类
    {"id": "interview_tips", "text": "软件工程师面试如何准备？请列出常见面试题类型和准备方法", "length": "中"},
    {"id": "time_mgmt", "text": "介绍几种高效的时间管理方法，如番茄工作法、GTD等", "length": "短"},
    # 创意写作类
    {"id": "story_short", "text": "写一个关于未来世界的短篇科幻故事，不少于200字", "length": "中"},
    {"id": "poem", "text": "以春天为主题写一首现代诗", "length": "短"},
    # 科学科普类
    {"id": "black_hole", "text": "用通俗的语言解释黑洞是什么，它是如何形成的", "length": "短"},
    {"id": "climate_change", "text": "全球变暖的主要原因是什么？我们每个人可以做什么来减少碳排放？", "length": "中"},
    {"id": "dna_basic", "text": "DNA复制的过程是怎样的？请用通俗易懂的方式解释", "length": "中"},
]

# 核心回归 prompt 集：短中长各 2 个，覆盖技术与生活常识领域
CORE_PROMPTS = [
    {"id": "ai_intro", "text": "简述人工智能", "length": "短"},
    {"id": "black_hole", "text": "用通俗的语言解释黑洞是什么，它是如何形成的", "length": "短"},
    {"id": "python_vs_java", "text": "对比Python和Java的编程语言特性、适用场景和性能差异", "length": "中"},
    {"id": "climate_change", "text": "全球变暖的主要原因是什么？我们每个人可以做什么来减少碳排放？", "length": "中"},
    {"id": "nlp_history", "text": "全面分析自然语言处理技术的发展历程、关键技术（如Transformer、BERT、GPT等）及未来趋势，不少于600字", "length": "长"},
    {"id": "travel_plan", "text": "规划一个为期7天的日本东京旅游行程，包括景点推荐和美食指南", "length": "长"},
]

# 随机延迟范围（秒）- 模拟人类操作间隔
HUMAN_DELAY_MIN = 0.3
HUMAN_DELAY_MAX = 1.2
# 类人打字延迟（秒/字符）
TYPE_DELAY_BASE = 0.02
TYPE_DELAY_JITTER = 0.03

# 截图目录
SCREENSHOT_DIR = Path(__file__).parent / "uat_screenshots"


def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def timestamp_tag():
    """生成时间戳标签用于截图文件名"""
    return datetime.now().strftime("%H%M%S")


def human_delay():
    """随机等待，模拟人类操作间隔"""
    time.sleep(random.uniform(HUMAN_DELAY_MIN, HUMAN_DELAY_MAX))


def human_type(page: Page, selector: str, text: str):
    """
    模拟人类逐字输入，带随机节奏。
    偶尔"打错"（随机停顿或小幅抖动），避免固定间隔被识别为机器人。
    """
    page.click(selector)
    page.fill(selector, "")  # 先清空
    human_delay()
    for i, char in enumerate(text):
        page.type(selector, char, delay=int(random.uniform(10, 80)))
        # 偶尔停一下，像在思考
        if i > 0 and i % random.randint(10, 30) == 0:
            time.sleep(random.uniform(0.1, 0.5))
    # 输入完成后随机等一会儿再继续
    human_delay()


def shuffle_prompts(prompts: list) -> list:
    """随机打乱 prompt 列表"""
    shuffled = list(prompts)
    random.shuffle(shuffled)
    return shuffled


# ==================== API 辅助（用于获取后端日志） ====================

def api_call(endpoint, data=None, method="GET", timeout=15):
    """调用 HTTP API，返回解析后的 JSON（仅用于补充日志获取）"""
    url = f"{BASE_URL}{endpoint}"
    body = None
    headers = {}
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
        return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body_text = e.read().decode("utf-8", errors="replace")[:200]
        return {"error": f"HTTP {e.code}: {body_text}"}
    except Exception as e:
        return {"error": str(e)}


def parse_monitor_logs(log_text):
    """从后端日志文本中解析 ###MONITOR### 标记"""
    monitors = []
    for line in log_text.splitlines():
        if "###MONITOR###" in line:
            try:
                start = line.index("###MONITOR###") + len("###MONITOR###")
                segment = line[start:].strip()
                if segment:
                    mon = json.loads(segment)
                    monitors.append(mon)
            except (json.JSONDecodeError, ValueError):
                pass
    return monitors


# ==================== 浏览器复用（CDP 远程调试） ====================

def launch_or_connect_browser(pw, keep_browser=False, headless=False):
    """
    启动新浏览器或连接已有 CDP 调试实例。

    策略：
    - 如果 keep_browser=True 且记录了调试端口 → 尝试 CDP 连接复用
    - 如果 connection refused → 以调试模式启动新浏览器
    - 记录调试端口到文件，供下次复用
    """
    if keep_browser:
        # 尝试连接已有浏览器
        existing_ws = None
        if BROWSER_PORT_FILE.exists():
            try:
                existing_ws = BROWSER_PORT_FILE.read_text().strip()
                log(f"  发现已有浏览器端点，尝试连接...")
                browser = pw.chromium.connect(ws_endpoint=existing_ws)
                log("  成功连接到已有浏览器")
                return browser, True
            except Exception as e:
                log(f"  连接已有浏览器失败: {e}，启动新浏览器")

        # 启动带调试端口的浏览器
        log(f"  以调试模式启动浏览器 (端口 {BROWSER_DEBUG_PORT})...")
        browser = pw.chromium.launch(
            headless=False,  # 调试模式必须可见
            channel="chrome",  # 使用系统 Chrome，避免测试浏览器标记
            args=[f"--remote-debugging-port={BROWSER_DEBUG_PORT}"]
        )
        # 获取 WebSocket URL 并记录
        try:
            import urllib.request
            import json as _json
            resp = urllib.request.urlopen(
                f"http://127.0.0.1:{BROWSER_DEBUG_PORT}/json/version",
                timeout=5
            )
            info = _json.loads(resp.read().decode())
            ws_url = info.get("webSocketDebuggerUrl", "")
            if ws_url:
                BROWSER_PORT_FILE.parent.mkdir(parents=True, exist_ok=True)
                BROWSER_PORT_FILE.write_text(ws_url)
                log(f"  浏览器端点已记录: {BROWSER_PORT_FILE}")
        except Exception as e:
            log(f"  [WARN] 无法获取调试端点: {e}")
        return browser, False

    # 普通模式 — 正常启动/关闭
    return pw.chromium.launch(
        headless=headless,
        channel="chrome",  # 使用系统安装的 Chrome，避免 Playwright 内置测试 Chromium 的任务栏"test"标记
    ), False


def find_or_create_page(browser, reuse_tab=False):
    """
    复用已有标签页或创建新标签页。

    Args:
        reuse_tab: 如果 True，复用浏览器第一个标签页（不关闭）
    """
    if reuse_tab:
        # 尝试在已有上下文中找标签页
        for ctx in browser.contexts:
            pages = ctx.pages
            if pages:
                page = pages[0]
                # 关闭其余标签页
                for p in pages[1:]:
                    try:
                        p.close()
                    except Exception:
                        pass
                log("  复用已有标签页")
                return page

    # 创建新上下文 + 标签页
    context = browser.new_context(
        viewport={"width": 1280, "height": 900},
        locale="zh-CN",
    )
    return context.new_page()

def wait_for_page_ready(page: Page, timeout=PAGE_LOAD_TIMEOUT):
    """等待主页面完全加载：platform chips 渲染完毕，搜索按钮可用"""
    log("  等待页面加载...")
    page.wait_for_selector("#hybridPlatformChips .chip", timeout=timeout * 1000)
    page.wait_for_selector("#searchBtn:not([disabled])", timeout=timeout * 1000)
    log("  页面加载完成，platform chips 已渲染")


def get_platform_status(page: Page) -> dict:
    """从页面 DOM 读取各平台结果卡片状态"""
    results = {}
    cards = page.query_selector_all(".result-card")
    for card in cards:
        # 从 card.id 提取 config key（如 "card-DS" → "DS"），
        # 因为 header 显示的是 display name（如 "DeepSeek"），
        # 但 retry 等操作需要用 config key 查找 #card-{key}
        card_id = card.get_attribute("id") or ""
        plat_code = card_id.replace("card-", "") if card_id.startswith("card-") else "unknown"
        if plat_code == "unknown":
            # fallback: try header text
            header = card.query_selector(".r-header")
            if header:
                header_text = header.inner_text().strip()
                plat_code = header_text.split()[0] if header_text else "unknown"
            else:
                continue

        header = card.query_selector(".r-header")

        body_el = card.query_selector(".r-body")
        body_text = body_el.inner_text().strip() if body_el else ""

        badge = card.query_selector(".r-badge")
        badge_text = badge.inner_text().strip() if badge else ""

        # 通过 card class 判断状态
        class_name = card.get_attribute("class") or ""
        if "done" in class_name:
            status = "done"
        elif "error" in class_name:
            status = "error"
        else:
            status = "pending"

        results[plat_code] = {
            "status": status,
            "badge": badge_text,
            "content_length": len(body_text),
            "body_preview": body_text[:100],
        }
    return results


def _uncheck_untargeted_platforms(page, target_platforms):
    """取消选中不在 target_platforms 列表中的所有已选平台 chip。

    对 hybrid chip 使用 JS 直接操作 class，避免 API→WEB→uncheck 需两次点击的复杂逻辑。
    """
    for container_id in ["hybridPlatformChips", "apiOnlyPlatformChips", "webOnlyPlatformChips"]:
        container = page.query_selector(f"#{container_id}")
        if not container:
            continue
        chips = container.query_selector_all(".chip.checked")
        for chip in chips:
            key = chip.get_attribute("data-key") or ""
            if key and key not in target_platforms:
                # 使用 JS 强制取消选中，绕开 hybrid chip 的 3 态点击循环
                page.evaluate("""(key) => {
                    const chip = document.querySelector('.chip[data-key="' + key + '"]');
                    if (chip && chip.classList.contains('checked')) {
                        chip.className = 'chip';
                        chip.setAttribute('data-mode', '');
                        // 移除 [API]/[WEB] 后缀
                        const txt = chip.childNodes[1];
                        if (txt && txt.nodeType === 3) {
                            txt.textContent = (txt.textContent || '').replace(/\\s*\\[API\\]|\\s*\\[WEB\\]/g, '');
                        }
                    }
                }""", key)
                log(f"    [{key}] 取消选中（不在目标列表）")
                time.sleep(random.uniform(0.2, 0.4))


def ensure_web_mode_platforms(page: Page, target_platforms: list = None) -> list:
    """
    确保WEB平台芯片被选中且处于 WEB 模式。

    Args:
        target_platforms: 指定要选中的平台列表（如 ["CD","DB"]），None=全部7个

    返回最终选中的平台列表。
    """
    log("  配置平台为 WEB 模式...")
    selected = []

    # 确定要处理的平台列表
    process_platforms = sorted(target_platforms or WEB_MODE_PLATFORMS)
    # 交叉检查：target_platforms 必须在 WEB_MODE_PLATFORMS 范围内
    invalid = [p for p in process_platforms if p not in WEB_MODE_PLATFORMS]
    if invalid:
        log(f"  [WARN] 未知平台被过滤: {invalid}")
        process_platforms = [p for p in process_platforms if p in WEB_MODE_PLATFORMS]
    log(f"  处理 {len(process_platforms)} 个平台: {process_platforms}")

    # 当指定 target_platforms 时（非 None），先取消选中所有不在目标列表中的已选平台
    if target_platforms is not None:
        _uncheck_untargeted_platforms(page, process_platforms)

    for plat in process_platforms:
        # 在所有三个容器中查找该平台的 chip
        chip = None
        for container_id in ["hybridPlatformChips", "apiOnlyPlatformChips", "webOnlyPlatformChips"]:
            container = page.query_selector(f"#{container_id}")
            if not container:
                continue
            chip = container.query_selector(f".chip[data-key=\"{plat}\"]")
            if chip:
                break

        if not chip:
            log(f"    [{plat}] 未找到芯片，跳过")
            continue

        is_checked = "checked" in (chip.get_attribute("class") or "")
        current_mode = chip.get_attribute("data-mode") or ""

        # 目标：checked + mode=web
        if not is_checked:
            chip.click()
            time.sleep(random.uniform(0.2, 0.6))
            is_checked = True
            current_mode = chip.get_attribute("data-mode") or "api"

        if is_checked and current_mode == "api" and plat in HYBRID_PLATFORMS:
            # 使用 JS evaluate 直接设置 mode=web + 保持 checked，
            # 避免 onclick toggle 副作用（checked+api→click可能变为unchecked+web）
            # 同时更新显示文本为 [WEB] 保持 UI 一致
            page.evaluate("""(key) => {
                const chip = document.querySelector('.chip[data-key="' + key + '"]');
                if (chip && chip.classList.contains('checked')) {
                    chip.className = 'chip checked mode-web';
                    chip.setAttribute('data-mode', 'web');
                    // 更新显示文本 [API] → [WEB]
                    const txt = chip.childNodes[1];
                    if (txt && txt.nodeType === 3) {
                        txt.textContent = txt.textContent.replace('[API]', '[WEB]');
                    }
                }
            }""", plat)
            time.sleep(random.uniform(0.2, 0.6))
            current_mode = "web"

        final_mode = current_mode if current_mode else "web"
        selected.append(plat)
        log(f"    [{plat}] {final_mode.upper()} 模式")
        # 类人间隔
        time.sleep(random.uniform(0.3, 0.8))

    return selected


def retry_failed_platform(page: Page, platform_code: str, timeout=RETRY_TIMEOUT) -> dict:
    """
    点击失败平台的"重试"按钮并等待其结果。
    返回重试结果 {"status", "content_length", "elapsed"}。
    优先尝试 DOM 按钮点击，失败时通过 API 重试。
    """
    start_time = time.time()

    # 找到重试按钮
    card = page.query_selector(f"#card-{platform_code}")
    if not card:
        return {"status": "error", "content_length": 0, "elapsed": 0, "error": "卡片不存在"}

    retry_btn = card.query_selector("button:has-text('重试')")
    if retry_btn:
        log(f"    [{platform_code}] 点击重试按钮...")
        retry_btn.click()
    else:
        # DOM 按钮未找到（常见于 innerHTML 替换后引用失效）
        # 尝试通过 API 重试，绕过前端 DOM 状态问题
        log(f"    [{platform_code}] DOM重试按钮未找到，尝试API重试...")
        search_id = get_search_id_from_page(page)
        if search_id and search_id != "playwright_ui_test":
            api_result = api_call("/api/retry",
                                  data={"search_id": search_id, "platform": platform_code},
                                  method="POST", timeout=10)
            if "error" in api_result:
                err = api_result["error"]
                log(f"    [{platform_code}] API重试失败: {err}")
                actual_error = _extract_card_error(card) or f"API重试失败: {err}"
                return {"status": "error", "content_length": 0, "elapsed": 0, "error": actual_error}
            log(f"    [{platform_code}] API重试请求已发送")
        else:
            # 无法获取 search_id，返回卡片原始错误（而非 "重试按钮不存在"）
            actual_error = _extract_card_error(card) or "重试按钮不存在"
            return {"status": "error", "content_length": 0, "elapsed": 0, "error": actual_error}

    # 等待该平台卡片状态变更
    while time.time() - start_time < timeout:
        elapsed = time.time() - start_time

        # 重新查询卡片（DOM 可能被替换）
        card = page.query_selector(f"#card-{platform_code}")
        if not card:
            time.sleep(2)
            continue

        class_name = card.get_attribute("class") or ""
        body_el = card.query_selector(".r-body")
        body_text = body_el.inner_text().strip() if body_el else ""

        if "done" in class_name:
            return {
                "status": "done",
                "content_length": len(body_text),
                "elapsed": round(elapsed, 1),
            }
        elif "error" in class_name:
            return {
                "status": "error",
                "content_length": 0,
                "elapsed": round(elapsed, 1),
                "error": body_text[:200],
            }

        time.sleep(RESULT_POLL_INTERVAL)

    return {"status": "timeout", "content_length": 0, "elapsed": round(timeout, 1)}


def _extract_card_error(card) -> str:
    """从错误卡片中提取原始错误信息，替代通用占位消息。"""
    try:
        badge = card.query_selector(".r-badge")
        badge_text = badge.inner_text().strip() if badge else ""
        body_el = card.query_selector(".r-body")
        body_text = body_el.inner_text().strip()[:200] if body_el else ""
        if badge_text and body_text:
            return f"{badge_text}: {body_text}"
        return body_text or badge_text or ""
    except Exception:
        return ""


def retry_all_failed_platforms(page: Page, platform_results: dict, round_num=1, prompt_idx=0, retry_timeout=None) -> dict:
    """
    对所有状态为 error/timeout 的平台执行重试。
    跳过 SKIP_RETRY_PLATFORMS 中已知永久失败的平台。
    返回更新后的 platform_results。
    """
    failed = {p: r for p, r in platform_results.items() if r.get("status") in ("error", "timeout")}
    if not failed:
        return platform_results

    # 过滤掉已知永久失败平台，避免 CD API 重试 358s 积累 Chrome 进程
    skipped = {p: r for p, r in failed.items() if p in SKIP_RETRY_PLATFORMS}
    failed = {p: r for p, r in failed.items() if p not in SKIP_RETRY_PLATFORMS}
    if skipped:
        log(f"  [重试] 跳过 {len(skipped)} 个已知永久失败平台: {list(skipped.keys())}")

    if not failed:
        return platform_results

    # retry_timeout=0 表示不重试（smoke mode）
    if retry_timeout is not None and retry_timeout <= 0:
        log(f"  [重试] 跳过 {len(failed)} 个失败平台 (smoke mode 首次失败即最终判定)")
        return platform_results

    log(f"  [重试] 对 {len(failed)} 个失败平台执行重试: {list(failed.keys())}")
    page.screenshot(path=str(SCREENSHOT_DIR / f"round{round_num}_{prompt_idx}_before_retry_{timestamp_tag()}.png"))

    for plat in list(failed.keys()):
        t_out = retry_timeout if retry_timeout is not None else RETRY_TIMEOUT
        retry_result = retry_failed_platform(page, plat, timeout=t_out)
        log(f"  [{plat}] 重试结果: {retry_result['status']}" +
            (f" ({retry_result['content_length']}字符, {retry_result['elapsed']}s)"
             if retry_result['status'] == 'done' else f" — {retry_result.get('error', '')[:60]}"))
        platform_results[plat] = retry_result

    page.screenshot(path=str(SCREENSHOT_DIR / f"round{round_num}_{prompt_idx}_after_retry_{timestamp_tag()}.png"))
    return platform_results


def wait_for_results(page: Page, timeout=PLATFORM_TIMEOUT) -> dict:
    """
    轮询页面 DOM，等待所有结果卡片完成（done/error）。
    每 2 秒检查一次 .result-card 的状态。
    """
    start_time = time.time()
    platform_results = {}
    has_result = {}
    last_log_time = 0

    while time.time() - start_time < timeout:
        elapsed = time.time() - start_time
        statuses = get_platform_status(page)

        for plat, info in statuses.items():
            if plat in has_result:
                continue
            if info["status"] in ("done", "error"):
                has_result[plat] = True
                platform_results[plat] = {
                    "status": info["status"],
                    "content_length": info["content_length"],
                    "elapsed": round(elapsed, 1),
                }
                log(f"  [{plat}] {info['status']} ({elapsed:.1f}s, {info['content_length']}字符)")

        # 每 15 秒输出等待状态
        if elapsed - last_log_time > 15:
            pending = [p for p in statuses if p not in has_result and statuses[p]["status"] == "pending"]
            log(f"  [等待] {elapsed:.0f}s, 剩余: {len(pending)} 平台")
            last_log_time = elapsed

        # 所有已有结果即完成
        all_statuses = get_platform_status(page)
        if all(p in has_result for p in all_statuses):
            log(f"  所有 {len(has_result)} 个平台已有结果，耗时 {elapsed:.1f}s")
            break

        # 如果页面上还没有任何结果卡片，可能是搜索未触发
        if not all_statuses:
            time.sleep(2)
            continue

        time.sleep(RESULT_POLL_INTERVAL)

    # 超时补录：检查还在 pending 的平台
    final_statuses = get_platform_status(page)
    for plat, info in final_statuses.items():
        if plat not in has_result:
            platform_results[plat] = {
                "status": "timeout",
                "content_length": 0,
                "elapsed": round(timeout, 1),
            }
            log(f"  [{plat}] 超时 ({timeout}s)")

    return platform_results


def wait_for_aggregation(page: Page, timeout=AGGREGATE_TIMEOUT) -> dict:
    """
    等待聚合内容渲染到 div#aggContent。
    搜索完成后，后端自动聚合或用户点击"开始分析"。
    """
    start_time = time.time()

    # 检查是否有"开始分析"按钮需要点击
    agg_btn = page.query_selector("#aggStartBtn:not([disabled])")
    if agg_btn:
        log("  点击聚合分析按钮...")
        agg_btn.click()

    # 等待聚合内容出现
    while time.time() - start_time < timeout:
        elapsed = time.time() - start_time
        agg_content = page.query_selector("#aggContent")
        if agg_content:
            text = agg_content.inner_text().strip()
            # 非空白、非占位符 => 有内容
            if text and "聚合中" not in text and "聚合已停止" not in text:
                html = agg_content.inner_html()
                result = {
                    "status": "done",
                    "content_length": len(text),
                    "elapsed": round(elapsed, 1),
                }
                log(f"  [聚合] 完成 ({len(text)}字符, {elapsed:.1f}s)")
                return result
            elif "聚合中" in text:
                # 仍在聚合中，继续等待
                pass

        # 检查是否显示错误
        error_el = page.query_selector("#aggContent span[style*='color:#e55']")
        if error_el:
            err_text = error_el.inner_text().strip()
            return {
                "status": "error",
                "error": err_text[:200],
                "content_length": 0,
                "elapsed": round(elapsed, 1),
            }

        time.sleep(3)

    return {
        "status": "timeout",
        "error": "聚合超时",
        "content_length": 0,
        "elapsed": round(AGGREGATE_TIMEOUT, 1),
    }


def get_search_id_from_page(page: Page) -> str:
    """
    从页面获取 search_id。
    优先从 JS 变量 window.currentSearchId 提取（最可靠）。
    其次从页面元素提取。
    """
    # 优先从 JS 变量获取（前端 POST /api/search 后设置 currentSearchId）
    try:
        sid = page.evaluate('window.currentSearchId')
        if sid and isinstance(sid, str) and len(sid) >= 8:
            return sid
    except Exception:
        pass

    # 从状态行获取
    status_row = page.query_selector("#statusRow")
    if status_row:
        text = status_row.inner_text()
        m = re.search(r'search[_-]?id[:\s]+([a-f0-9\-]{8,})', text, re.IGNORECASE)
        if m:
            return m.group(1)

    # 尝试从结果卡片获取 data 属性
    cards = page.query_selector_all(".result-card")
    for card in cards:
        sid = card.get_attribute("data-search-id")
        if sid:
            return sid

    # 最后手段：调用 API
    resp = api_call("/api/result", timeout=5)
    if "search_id" in resp:
        return resp["search_id"]
    if "id" in resp:
        return resp["id"]

    return ""


def wait_for_search_btn_ready(page: Page, timeout=15):
    """
    等待搜索按钮可用（enabled）。
    如果按钮 disabled（前次搜索残留导致），直接刷新页面重建干净状态。
    注：JS清理DOM无效，因为按钮disabled状态由前端框架内部数据绑定控制。
    """
    try:
        page.wait_for_selector("#searchBtn:not([disabled])", timeout=timeout * 1000)
        return True
    except Exception:
        log("  [WARN] searchBtn disabled，刷新页面重置状态...")
        page.reload(wait_until="networkidle")
        wait_for_page_ready(page)
        return False




def _fetch_per_platform_timing(search_id: str) -> dict:
    """从 /api/result 获取各平台的 stage_timing（节点耗时）

    Returns:
        {"DS": {"input_locate_ms": N, "fill_submit_ms": N, ...}, ...}
    """
    if not search_id:
        return {}
    try:
        resp = api_call(f"/api/result?id={search_id}", timeout=5)
        results = resp.get("results", {})
        timing = {}
        for plat, info in results.items():
            st = info.get("stage_timing") or {}
            if st:
                # 移除 _raw 冗余字段，只保留结构化数据
                timing[plat] = {k: v for k, v in st.items() if k != "_raw"}
        return timing
    except Exception as e:
        log(f"  [WARN] 获取平台节点耗时失败: {e}")
        return {}


def search_by_ui(page: Page, prompt: str, round_num=1, prompt_idx=0, prompt_timeout=PLATFORM_TIMEOUT, platforms=None, skip_aggregation=False, retry_timeout=None):
    """
    通过 Playwright 操作 UI 执行一次完整搜索验证流程（带节点耗时记录）：

    节点时序（主页面）:
      start -> typing_done -> search_clicked ->
      first_card_appeared -> all_platforms_done ->
      aggregation_done

    各平台节点耗时（从后端 /api/result 获取，复用 llmchat_final [性能] 埋点）:
      input_locate_ms, fill_submit_ms, wait_response_ms, copy_find_ms
    """
    nt = NodeTiming()
    nt.mark('start')
    tag = timestamp_tag()
    search_start = time.time()

    # Step 0: 确保搜索按钮可用
    wait_for_search_btn_ready(page, timeout=30)

    # Step 1: 确保平台芯片正确选中（WEB 模式）
    log(f"[Round {round_num}.{prompt_idx}] 配置平台...")
    ensure_web_mode_platforms(page, target_platforms=platforms)

    # Step 2: 模拟人类输入 prompt
    log(f"[Round {round_num}.{prompt_idx}] 输入 prompt: {prompt[:40]}...")
    human_type(page, "#prompt", prompt)
    nt.mark('typing_done')

    # Step 3: 确认搜索按钮可用并点击
    try:
        page.wait_for_selector("#searchBtn:not([disabled])", timeout=10000)
    except Exception:
        log(f"  [WARN] searchBtn disabled at Step 3, 跳过本轮")
        return {
            "search_id": "",
            "prompt": prompt,
            "platform_results": {},
            "aggregate": {"status": "error", "content_length": 0, "elapsed": 0},
            "monitors": [],
            "node_timing": {},
        }
    human_delay()
    search_btn = page.locator("#searchBtn")
    expect(search_btn).not_to_be_disabled()
    log(f"[Round {round_num}.{prompt_idx}] 点击搜索按钮...")

    # 拦截 /api/search 响应，从源头捕获真实 search_id
    captured_search_id = None
    with page.expect_response(lambda r: "/api/search" in r.url and r.status == 200) as resp_info:
        search_btn.click()
    try:
        resp = resp_info.value
        resp_json = resp.json()
        captured_search_id = resp_json.get("search_id", "")
        log(f"  [search_id] 从 API 响应捕获: {captured_search_id}")
    except Exception as e:
        log(f"  [WARN] 解析 /api/search 响应失败: {e}")

    nt.mark('search_clicked')

    # 短暂等待让 XHR 发送出去
    time.sleep(1)

    # 搜索后截图
    page.screenshot(path=str(SCREENSHOT_DIR / f"round{round_num}_{prompt_idx}_after_click_{tag}.png"))
    log(f"[Round {round_num}.{prompt_idx}] 搜索已触发")

    # Step 4: 等待结果卡片出现
    log(f"[Round {round_num}.{prompt_idx}] 等待结果卡片...")
    try:
        page.wait_for_selector(".result-card", timeout=15000)
        log(f"[Round {round_num}.{prompt_idx}] 结果卡片已出现")
    except Exception:
        log(f"[Round {round_num}.{prompt_idx}] 等待结果卡片超时")
    nt.mark('first_card_appeared')

    page.screenshot(path=str(SCREENSHOT_DIR / f"round{round_num}_{prompt_idx}_cards_start_{tag}.png"))

    # Step 5: 轮询等待所有平台结果完成（按 prompt 长度动态超时）
    platform_results = wait_for_results(page, timeout=prompt_timeout)

    # Step 6: 对失败平台重试
    platform_results = retry_all_failed_platforms(page, platform_results, round_num, prompt_idx, retry_timeout=retry_timeout)
    nt.mark('all_platforms_done')

    page.screenshot(path=str(SCREENSHOT_DIR / f"round{round_num}_{prompt_idx}_cards_done_{tag}.png"))

    # Step 7: 获取 search_id
    search_id = captured_search_id or get_search_id_from_page(page)

    # Step 7.5: 从 /api/result 获取各平台节点耗时
    platform_stage_timing = _fetch_per_platform_timing(search_id)
    if platform_stage_timing:
        log(f"  [各平台节点耗时]")
        for plat, stages in sorted(platform_stage_timing.items()):
            parts = [f"{k}={v}ms" for k, v in stages.items()]
            log(f"    {plat}: {', '.join(parts)}")

    # Step 8: 获取后端日志 + 解析 MONITOR
    log(f"[Round {round_num}.{prompt_idx}] 获取后端日志...")
    logs_resp = api_call(f"/api/logs?id={search_id}", timeout=10)
    all_log_text = ""
    if "error" not in logs_resp:
        logs_data = logs_resp.get("logs", {})
        if isinstance(logs_data, dict):
            all_log_text = json.dumps(logs_data, ensure_ascii=False)
        elif isinstance(logs_data, str):
            all_log_text = logs_data
    monitors = parse_monitor_logs(all_log_text)

    # Step 9: 等待聚合（聚合功能已稳定，可通过 --skip-aggregation 跳过）
    if skip_aggregation:
        agg_result = {"status": "skipped", "content_length": 0, "elapsed": 0}
        log(f"[Round {round_num}.{prompt_idx}] 跳过聚合分析（--skip-aggregation）")
    else:
        log(f"[Round {round_num}.{prompt_idx}] 等待聚合...")
        agg_result = wait_for_aggregation(page)
    nt.mark('aggregation_done')

    page.screenshot(path=str(SCREENSHOT_DIR / f"round{round_num}_{prompt_idx}_agg_{tag}.png"))

    # 总耗时
    total_time = round(time.time() - search_start, 1)

    # 生成节点耗时报告
    timing_report = nt.get_timing_report(search_start)
    timing_report['total_s'] = total_time
    timing_report['platforms'] = {
        plat: info.get('elapsed', 0)
        for plat, info in platform_results.items()
    }
    timing_report['platform_stage_timing'] = platform_stage_timing

    # 输出节点耗时汇总（仅主页面流程节点）
    type_d = timing_report.get('typing_done', {}).get('delta_s', '?')
    card_d = timing_report.get('first_card_appeared', {}).get('delta_s', '?')
    done_d = timing_report.get('all_platforms_done', {}).get('delta_s', '?')
    log(f"  [节点耗时] 输入:{type_d}s | "
        f"点击->首卡:{card_d}s | 首卡->全部就绪:{done_d}s")

    # 输出各平台节点耗时
    if platform_stage_timing:
        log(f"  [各平台节点耗时（从后端获取）]")
        for plat, stages in sorted(platform_stage_timing.items()):
            parts = [f"{k}={v}ms" for k, v in stages.items()]
            log(f"    {plat}: {', '.join(parts)}")

        # 计算各平台有效基线（排除 LLM 生成时间）
        # effective_baseline = input_locate_ms + fill_submit_ms + detection_overhead_ms + copy_find_ms
        log(f"  [有效基线（排除 LLM 生成时间）]")
        effective_baselines = {}
        for plat, stages in sorted(platform_stage_timing.items()):
            eb = (stages.get("input_locate_ms", 0) + stages.get("fill_submit_ms", 0) +
                  stages.get("detection_overhead_ms", 0) + stages.get("copy_find_ms", 0))
            effective_baselines[plat] = eb
            wr = stages.get("wait_response_ms", 0)
            do = stages.get("detection_overhead_ms", 0)
            llm_time = wr - do if wr > do else 0
            log(f"    {plat}: 有效基线={eb}ms (LLM生成≈{llm_time}ms, 检测开销={do}ms)")

    return {
        "search_id": search_id,
        "prompt": prompt,
        "platform_results": platform_results,
        "aggregate": agg_result,
        "monitors": monitors,
        "node_timing": timing_report,
        "effective_baselines": effective_baselines if platform_stage_timing else {},
    }


# ==================== 主测试流程 ====================

def run_uat_test(rounds=1, prompt_ids=None, headless=False, keep_browser=False, fix_mode=False, platforms=None, skip_aggregation=False, core_prompts=True, smoke_mode=False):
    """
    主测试入口 — 使用 Playwright 打开浏览器操作 UI

    Args:
        rounds: 测试轮数
        prompt_ids: 指定 prompt ID 列表，None 表示全部
        headless: 是否无头模式
        keep_browser: 是否保留浏览器（复用模式）
        fix_mode: 功能性修复模式（动态超时短60s/中120s/长180s），否则用固定超时160s
        platforms: 指定平台列表（如 ["CD","DB"]），None=全部
        core_prompts: 使用核心6 prompt集（短中长各2个），默认开启
    """
    # 创建截图目录
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    # 清理上一轮残留的 Chrome 进程（避免积累导致 TargetClosedError）
    # C89: 仅清理测试专用 Chrome 实例（chrome_data_* 目录），不伤及用户个人 Chrome 窗口
    import subprocess
    try:
        subprocess.run(
            ["wmic", "process", "where",
             "name='chrome.exe' and CommandLine like '%chrome_data%'",
             "delete"],
            capture_output=True, timeout=10
        )
        log("已清理残留测试 Chrome 进程（chrome_data 实例）")
    except Exception:
        # fallback: wmic 不可用时尝试按端口范围清理（测试端口 9222-9299）
        try:
            subprocess.run(
                ["wmic", "process", "where",
                 "name='chrome.exe' and CommandLine like '%remote-debugging-port=%'",
                 "delete"],
                capture_output=True, timeout=10
            )
        except Exception:
            pass

    # 确定 prompt 池
    if prompt_ids:
        # 指定 ID 优先
        prompts = [p for p in TEST_PROMPTS if p["id"] in prompt_ids]
    elif core_prompts:
        # 默认核心6 prompt集
        prompts = list(CORE_PROMPTS)
        log(f"  使用核心 prompt 集 ({len(prompts)} 个: {[p['id'] for p in prompts]})")
    else:
        # 完整 TEST_PROMPTS 集
        prompts = list(TEST_PROMPTS)

    log("=" * 60)
    log(f"UAT 端到端测试 (Playwright UI模式) — {rounds}轮 × prompt池 {len(prompts)} 个")
    log(f"截图保存至: {SCREENSHOT_DIR}")
    log("=" * 60)

    log(f"Prompt 池: {len(prompts)} 个问题 (随机排序 + 随机子集)")

    all_results = {}

    with sync_playwright() as pw:
        # 启动或连接浏览器
        browser, is_reused = launch_or_connect_browser(pw, keep_browser=keep_browser, headless=headless)

        # 复用已有标签页或创建新页
        page = find_or_create_page(browser, reuse_tab=keep_browser)

        # 打开主页面（如果页面已经是首页，重新加载确保干净状态）
        current_url = page.url
        if not current_url.startswith(BASE_URL):
            log("打开主页面 http://localhost:8082 ...")
            try:
                page.goto(BASE_URL, wait_until="networkidle", timeout=30000)
            except Exception as e:
                log(f"[ERROR] 页面加载失败: {e}")
                if not keep_browser:
                    browser.close()
                return _build_empty_result("页面加载失败")
        else:
            log("页面已在首页，复用当前标签页")
            # 刷新页面确保状态干净
            page.reload(wait_until="networkidle")
            time.sleep(1)

        # 等待页面就绪
        try:
            wait_for_page_ready(page)
        except Exception as e:
            log(f"[ERROR] 页面就绪等待超时: {e}")
            page.screenshot(path=str(SCREENSHOT_DIR / f"page_load_failed_{timestamp_tag()}.png"))
            if not keep_browser:
                browser.close()
            return _build_empty_result(f"页面就绪超时: {e}")

        # 初始页面截图
        page.screenshot(path=str(SCREENSHOT_DIR / f"page_ready_{timestamp_tag()}.png"))
        log("页面已就绪")

        for round_num in range(1, rounds + 1):
            log(f"\n{'#'*60}")
            log(f"# 第 {round_num}/{rounds} 轮")
            log(f"{'#'*60}")

            round_results = {}

            # 每轮随机打乱 prompt
            round_prompts = shuffle_prompts(prompts)
            # smoke mode: 只测 black_hole（短 prompt，快速验证）
            if smoke_mode:
                round_prompts = [p for p in round_prompts if p["id"] == "black_hole"]
                log(f"  烟雾测试模式: 仅用 black_hole prompt, platforms={platforms or '默认'}")
            else:
                # 核心 prompt 集：使用全部 6 个；完整 TEST_PROMPTS 集：随机选 3 个
                if not core_prompts and len(prompts) > 6:
                    round_count = min(3, len(round_prompts))
                    round_prompts = round_prompts[:round_count]
                else:
                    round_count = len(round_prompts)
                    round_prompts = round_prompts[:round_count]
            log(f"  本轮随机选用 {len(round_prompts)}/{len(prompts)} 个 prompt: {[p['id'] for p in round_prompts]}")

            for idx, prompt_case in enumerate(round_prompts, 1):
                prompt_id = prompt_case["id"]
                prompt_text = prompt_case["text"]

                log(f"\n{'='*60}")
                log(f"Prompt: {prompt_id} ({prompt_case['length']}) — 第 {idx}/{len(round_prompts)} 个")
                log(f"{'='*60}")

                try:
                    # smoke mode: 不重试，首次结果即最终判定
                    if smoke_mode:
                        _fix_mode = True
                        retry_timeout = 0  # 0 = 不重试
                    else:
                        _fix_mode = fix_mode
                        retry_timeout = prompt_timeout
                    # 超时策略：fix_mode 用动态超时(短60s/中120s/长180s)，normal 模式用固定 160s
                    if _fix_mode:
                        prompt_timeout = PROMPT_LENGTH_TIMEOUT.get(prompt_case["length"], PLATFORM_TIMEOUT)
                    else:
                        prompt_timeout = PLATFORM_TIMEOUT
                    log(f"  => 超时: {prompt_timeout}s ({'动态' if _fix_mode else '固定'}, prompt长度: {prompt_case['length']})")
                    result = search_by_ui(
                        page=page,
                        prompt=prompt_text,
                        round_num=round_num,
                        prompt_idx=idx,
                        prompt_timeout=prompt_timeout,
                        platforms=platforms,
                        skip_aggregation=skip_aggregation,
                        retry_timeout=retry_timeout,
                    )
                except Exception as e:
                    log(f"[ERROR] search_by_ui 异常: {e}")
                    import traceback
                    traceback.print_exc()
                    try:
                        page.screenshot(path=str(SCREENSHOT_DIR / f"error_round{round_num}_{idx}_{timestamp_tag()}.png"))
                    except Exception:
                        log("[ERROR] 截图失败（浏览器已关闭），尝试重建浏览器...")
                        try:
                            browser.close()
                        except Exception:
                            pass
                        # 清理测试 Chrome 进程（仅 chrome_data 实例，不伤用户个人 Chrome）
                        import subprocess
                        subprocess.run(
                            ["wmic", "process", "where",
                             "name='chrome.exe' and CommandLine like '%chrome_data%'",
                             "delete"],
                            capture_output=True, timeout=10
                        )
                        log("  已清理残留测试 Chrome 进程")
                        browser, _ = launch_or_connect_browser(pw, keep_browser=False, headless=headless)
                        page = find_or_create_page(browser, reuse_tab=False)
                        page.goto(BASE_URL, wait_until="networkidle", timeout=30000)
                        wait_for_page_ready(page)
                        log("浏览器已重建")
                    result = {
                        "search_id": "",
                        "prompt": prompt_text,
                        "platform_results": {},
                        "aggregate": {"status": "error", "error": str(e)[:200]},
                        "monitors": [],
                    }

                round_results[prompt_id] = result

                # 每轮简短汇总
                done = sum(1 for r in result.get("platform_results", {}).values() if r.get("status") == "done")
                total = len(result.get("platform_results", {}))
                agg_status = result.get("aggregate", {}).get("status", "N/A")
                log(f"  => 平台: {done}/{total} 成功 | 聚合: {agg_status}")

                # smoke mode 快速失败：首个 prompt 全平台失败则立即中止
                if smoke_mode and done == 0 and total > 0:
                    log(f"  [SMOKE] 首个 prompt 全平台失败 ({done}/{total})，中止本轮后续测试")
                    break

            # 轮次汇总
            log(f"\n{'='*60}")
            log(f"第 {round_num} 轮汇总:")
            for pid, res in round_results.items():
                done = sum(1 for r in res.get("platform_results", {}).values() if r.get("status") == "done")
                total = len(res.get("platform_results", {}))
                agg_status = res.get("aggregate", {}).get("status", "N/A")
                log(f"  {pid}: {done}/{total} 平台成功, 聚合={agg_status}")
                # 输出各平台详情
                for plat, pinfo in res.get("platform_results", {}).items():
                    log(f"    {plat}: {pinfo['status']} ({pinfo.get('content_length', 0)}字符, {pinfo.get('elapsed', 0)}s)")

            all_results[f"round_{round_num}"] = round_results

        # keep_browser 模式下不关闭浏览器
        if not keep_browser:
            browser.close()
            log("浏览器已关闭")
        else:
            log("浏览器已保留（keep_browser 模式），下次测试会复用此标签页")

    # 统计汇总
    summary = _build_summary(all_results, prompts, rounds, smoke_mode=smoke_mode)

    if smoke_mode:
        verdict = summary["smoke_test"]
        log(f"\n{'='*60}")
        log(f"[SMOKE] {verdict} — {summary['successful_tests']}/{summary['total_tests']} 通过")
        log(f"{'='*60}")

    return summary


def _build_empty_result(error_msg):
    """构建空结果（页面加载失败等场景）"""
    summary = {
        "total_tests": 0,
        "successful_tests": 0,
        "success_rate": 0,
        "aggregate_success": 0,
        "total_aggregates": 0,
        "rounds": 0,
        "prompts": 0,
        "platforms": [],
        "error": error_msg,
    }
    _output_report(summary, {})
    return summary


def _aggregate_effective_baselines(all_results):
    """汇总所有轮次有效基线，按平台计算平均值"""
    per_platform = {}
    for round_data in all_results.values():
        for res in round_data.values():
            ebs = res.get("effective_baselines", {})
            if not ebs:
                continue
            for plat, eb in ebs.items():
                if plat not in per_platform:
                    per_platform[plat] = []
                per_platform[plat].append(eb)
    if not per_platform:
        return {}
    aggregated = {}
    for plat, values in sorted(per_platform.items()):
        avg = round(sum(values) / len(values))
        aggregated[plat] = {
            "avg_ms": avg,
            "all_ms": values,
            "count": len(values),
        }
    return aggregated


# 内容质量阈值
MIN_CONTENT_LENGTH = 150  # 任何平台响应的最少字符数
PROMPT_SIMILARITY_MARGIN = 30  # 内容长度比 prompt 长度多出的最小字符数（防复制 prompt 文本）


def _assess_content_quality(status, content_length, prompt_text):
    """
    评估平台结果的内容质量。
    返回 (is_valid, quality_tag) 元组。
    quality_tag: "valid" | "error" | "timeout" | "empty_content" | "content_too_short" | "content_matches_prompt"
    """
    if status != "done":
        return False, status  # error/timeout 直接视为无效

    if not content_length or content_length == 0:
        return False, "empty_content"

    if content_length < MIN_CONTENT_LENGTH:
        return False, "content_too_short"

    # 检查内容是否与 prompt 文本相似（工具误复制 prompt 而非 LLM 响应）
    if prompt_text and content_length <= len(prompt_text) + PROMPT_SIMILARITY_MARGIN:
        return False, "content_matches_prompt"

    return True, "valid"


def _build_summary(all_results, prompts, rounds, smoke_mode=False):
    """汇总所有轮次结果并输出报告，含内容质量验证"""
    # 构建 prompt_id -> prompt_text 映射
    prompt_dict = {p["id"]: p["text"] for p in prompts}

    total_platform_tests = sum(
        len(res.get("platform_results", {}))
        for round_data in all_results.values()
        for res in round_data.values()
    )

    # 按内容质量统计通过数
    quality_issues = {}  # (prompt_id, platform) -> quality_tag
    total_passed_raw = 0
    total_passed_valid = 0
    for round_key, round_data in all_results.items():
        for prompt_id, res in round_data.items():
            for plat, r in res.get("platform_results", {}).items():
                if r.get("status") == "done":
                    total_passed_raw += 1
                    prompt_text = prompt_dict.get(prompt_id, "")
                    is_valid, tag = _assess_content_quality(
                        r.get("status"), r.get("content_length"), prompt_text
                    )
                    if is_valid:
                        total_passed_valid += 1
                    else:
                        quality_issues.setdefault(prompt_id, {})[plat] = tag

    # 记录内容质量警告
    if quality_issues:
        log(f"\n{'='*60}")
        log(f"[内容质量警告] 以下结果内容无效（可能误复制 prompt 文本或内容过短）:")
        for pid, plats in sorted(quality_issues.items()):
            for plat, tag in sorted(plats.items()):
                log(f"  {pid}/{plat}: {tag}")
        log(f"{'='*60}")

    total_agg_attempts = sum(
        1 for round_data in all_results.values()
        for res in round_data.values()
        if res.get("aggregate", {}).get("status", "") in ("done", "error", "timeout")
    )
    total_agg_success = sum(
        1 for round_data in all_results.values()
        for res in round_data.values()
        if res.get("aggregate", {}).get("status") == "done"
    )

    summary = {
        "total_tests": total_platform_tests,
        "successful_tests": total_passed_valid,
        "successful_tests_raw": total_passed_raw,
        "success_rate": round(total_passed_valid / total_platform_tests * 100, 1) if total_platform_tests else 0,
        "quality_issues": quality_issues if quality_issues else None,
        "aggregate_success": total_agg_success,
        "total_aggregates": total_agg_attempts,
        "rounds": rounds,
        "prompts": len(prompts),
        "platforms": list(set(
            plat for round_data in all_results.values()
            for res in round_data.values()
            for plat in res.get("platform_results", {}).keys()
        )),
        "effective_baselines": _aggregate_effective_baselines(all_results),
        "smoke_test": None,
    }

    # smoke mode 判定：全部平台成功=PASS，任一失败=FAILED
    if smoke_mode:
        all_ok = all(
            r.get("status") == "done"
            for round_data in all_results.values()
            for res in round_data.values()
            for r in res.get("platform_results", {}).values()
        )
        summary["smoke_test"] = "PASS" if all_ok else "FAILED"

    _output_report(summary, all_results)
    return summary


def _output_report(summary, all_results):
    """输出 JSON 报告和 __RESULT_JSON__"""
    report = {
        "timestamp": datetime.now().isoformat(),
        "test_type": "UAT_WEB_MODE_PLAYWRIGHT",
        "summary": summary,
        "rounds": all_results,
    }

    report_file = "uat_web_mode_report.json"
    try:
        with open(report_file, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        log(f"\n[OK] 报告已保存: {report_file}")
    except Exception as e:
        log(f"[WARN] 保存报告失败: {e}")

    # 输出 JSON 供上层脚本解析
    print(f"\n__RESULT_JSON__{json.dumps(summary, ensure_ascii=False)}")

    log(f"\n{'='*60}")
    agg_msg = f"聚合 {summary['aggregate_success']}/{summary['total_aggregates']} 成功"
    if all(res.get("aggregate", {}).get("status") == "skipped"
           for round_data in all_results.values()
           for res in round_data.values()):
        agg_msg = "聚合: 已跳过 (--skip-aggregation)"
    raw = summary.get('successful_tests_raw', summary['successful_tests'])
    if raw != summary['successful_tests']:
        log(f"测试完成: {summary['successful_tests']}/{summary['total_tests']} 通过 (内容质量验证, 原{raw}通过)")
    else:
        log(f"测试完成: {summary['successful_tests']}/{summary['total_tests']} 通过 ({summary['success_rate']}%), "
            f"{agg_msg}")
    log(f"截图已保存至: {SCREENSHOT_DIR}")
    log(f"{'='*60}")


# ==================== CLI 入口 ====================

def main():
    import argparse
    parser = argparse.ArgumentParser(description="UAT 端到端测试 (Playwright UI模式)")
    parser.add_argument("--rounds", type=int, default=1, help="测试轮数")
    parser.add_argument("--prompt-id", nargs="*", help="指定 prompt ID")
    parser.add_argument("--headed", action="store_true", default=False, help="显示浏览器窗口（UAT标准模式）")
    parser.add_argument("--headless", action="store_true", default=False, help="无头模式（与--headed互斥）")
    parser.add_argument("--keep-browser", action="store_true", default=False,
                        help="保留浏览器窗口和标签页供后续复用（新打包后需手动关闭 main.py）")
    parser.add_argument("--fix-mode", action="store_true", default=False,
                        help="功能性修复模式（动态超时短60s/中120s/长180s），默认=固定超时160s")
    parser.add_argument("--platforms", nargs="*",
                        help="指定测试平台列表（如 CD DB），默认=全部WEB平台")
    parser.add_argument("--skip-aggregation", action="store_true", default=False,
                        help="跳过聚合分析等待（聚合功能已稳定，无需重复验证）")
    parser.add_argument("--smoke-mode", action="store_true", default=False,
                        help="Smoke test模式: 1个短prompt×受改动平台，快速验证失败即中止")
    parser.add_argument("--no-core-prompts", action="store_true", default=False,
                        help="禁用核心6 prompt集，使用完整 TEST_PROMPTS 集")
    args = parser.parse_args()

    # --headed 优先于 --headless
    headless = not args.headed if args.headed else args.headless

    run_uat_test(rounds=args.rounds, prompt_ids=args.prompt_id, headless=headless, keep_browser=args.keep_browser, fix_mode=args.fix_mode, platforms=args.platforms, skip_aggregation=args.skip_aggregation, core_prompts=not args.no_core_prompts, smoke_mode=args.smoke_mode)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log(f"[ERROR] 测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)