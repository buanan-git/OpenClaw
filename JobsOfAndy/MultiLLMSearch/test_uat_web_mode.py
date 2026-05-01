#!/usr/bin/env python3
"""
UAT 自动化测试脚本 - Web 模式全平台性能测试
模拟用户完整操作流程：
1. 打开 http://localhost:8082
2. 选中 7 个 Web 模式平台并切换到 Web 模式
3. 输入不同长度 prompt
4. 点击搜索
5. 等待所有结果
6. 保存到知识库
7. 读取日志并分析性能
"""

import json
import time
import sys
import socket
from datetime import datetime
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright, expect
except ImportError:
    print("[ERROR] Playwright 未安装，请运行: pip install playwright")
    print("[ERROR] 然后运行: playwright install chromium")
    sys.exit(1)


class CDPPlatformMonitor:
    """
    通过 CDP HTTP API 监测各平台后台 Chrome 实例的标签页状态。
    使用纯 HTTP 请求（urllib），不通过 Playwright 连接 CDP，避免资源竞争导致挂起。
    """

    def __init__(self, platform_code):
        self.platform = platform_code
        self.cdp_port = None
        self.snapshots = []
        self.connected = False

        state_file = Path(f"config/browser_state_{platform_code}.json")
        if not state_file.exists():
            return

        try:
            with open(state_file, "r", encoding="utf-8") as f:
                state = json.load(f)
            self.cdp_port = state.get("cdp_port")
            if not self.cdp_port:
                return

            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(2)
            result = sock.connect_ex(("127.0.0.1", self.cdp_port))
            sock.close()
            if result != 0:
                return

            # 验证 HTTP API 可访问
            import urllib.request
            req = urllib.request.Request(
                f"http://127.0.0.1:{self.cdp_port}/json/list",
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=3) as resp:
                tabs = json.loads(resp.read().decode("utf-8"))
                if isinstance(tabs, list) and len(tabs) > 0:
                    self.connected = True
        except Exception as e:
            print(f"[CDP][{platform_code}] 连接失败: {e}")

    def snapshot(self):
        if not self.connected or not self.cdp_port:
            return None
        try:
            import urllib.request
            req = urllib.request.Request(
                f"http://127.0.0.1:{self.cdp_port}/json/list",
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                tabs = json.loads(resp.read().decode("utf-8"))

            pages_info = []
            for tab in tabs:
                if tab.get("type") == "page":
                    pages_info.append({
                        "url": tab.get("url", "")[:300],
                        "title": tab.get("title", "")[:100],
                    })

            snap = {"time": time.time(), "pages": pages_info}
            self.snapshots.append(snap)
            return snap
        except Exception as e:
            return {"error": str(e)[:200]}

    def get_summary(self):
        return {
            "platform": self.platform,
            "connected": self.connected,
            "cdp_port": self.cdp_port,
            "snapshot_count": len(self.snapshots),
            "snapshots": self.snapshots,
        }

BASE_URL = "http://localhost:8082"
TEST_PROMPTS = [
    {"id": "short", "text": "简述人工智能", "length": "短"},
    {"id": "medium", "text": "请详细说明机器学习的主要算法类型、应用场景和优缺点，不少于300字", "length": "中"},
    {"id": "long", "text": "全面分析自然语言处理技术的发展历程、关键技术（如Transformer、BERT、GPT等）及未来趋势，不少于600字", "length": "长"},
]

WEB_PLATFORMS = ["DS", "DB", "KM", "QW", "GPT", "CD", "GM"]

def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)

def test_web_mode_uat():
    log("=" * 60)
    log("UAT Web 模式全平台性能测试")
    log("=" * 60)

    results = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)   # headless=True 适用于后台自动化
        context = browser.new_context(viewport={"width": 1400, "height": 900})
        page = context.new_page()

        # Step 1: 打开页面
        log("[Step 1] 打开 MultiLLMSearch 页面...")
        page.goto(BASE_URL, wait_until="networkidle", timeout=30000)
        log("[OK] 页面加载完成")

        # 等待配置加载完成
        page.wait_for_timeout(2000)

        for prompt_case in TEST_PROMPTS:
            prompt_id = prompt_case["id"]
            prompt_text = prompt_case["text"]
            prompt_length = prompt_case["length"]

            log(f"\n{'='*60}")
            log(f"测试用例: {prompt_id} ({prompt_length} prompt)")
            log(f"Prompt: {prompt_text[:50]}...")
            log(f"{'='*60}")

            # Step 2: 选中 7 个 Web 模式平台并切换到 Web 模式
            log("[Step 2] 选中 7 个 Web 模式平台...")

            # 等待 chip 渲染完成
            page.wait_for_selector('.chip[data-key]', timeout=10000)

            for plat in WEB_PLATFORMS:
                # 查找平台 chip（label 元素，不是 div）
                chip_selector = f'.chip[data-key="{plat}"]'
                chip = page.locator(chip_selector).first

                if chip.count() == 0:
                    log(f"  [WARN] 未找到平台 {plat} 的 chip，跳过")
                    continue

                # 点击选中（如果未选中）
                if "checked" not in (chip.get_attribute("class") or ""):
                    chip.click()
                    log(f"  [OK] 选中平台: {plat}")
                else:
                    log(f"  [OK] 平台已选中: {plat}")

                # Hybrid 平台（DS, KM, CD）需要切换到 Web 模式
                if plat in ["DS", "KM", "CD"]:
                    mode = chip.get_attribute("data-mode") or ""
                    if mode != "web":
                        # 点击 chip 本身切换模式（根据前端逻辑，点击 chip 会切换模式）
                        chip.click()
                        page.wait_for_timeout(300)
                        new_mode = chip.get_attribute("data-mode") or ""
                        log(f"  [OK] {plat} 切换模式: {mode} -> {new_mode}")
                    else:
                        log(f"  [OK] {plat} 已是 Web 模式")

                page.wait_for_timeout(200)

            # Step 3: 输入 prompt
            log("[Step 3] 输入 prompt...")
            prompt_input = page.locator("#prompt")
            prompt_input.fill("")
            prompt_input.fill(prompt_text)
            log(f"[OK] Prompt 已输入 ({len(prompt_text)} 字符)")

            # Step 4: 点击搜索按钮（确保按钮已启用）
            log("[Step 4] 点击搜索按钮...")
            search_btn = page.locator("#searchBtn")
            # 等待按钮启用（如果上一轮未完全结束）
            try:
                page.wait_for_function('document.getElementById("searchBtn").disabled === false', timeout=60000)
            except Exception:
                log("[WARN] 搜索按钮长时间禁用，刷新页面...")
                page.reload(wait_until="networkidle", timeout=30000)
                page.wait_for_timeout(2000)
                page.wait_for_selector('.chip[data-key]', timeout=10000)
                # 重新选中平台和输入prompt
                for plat in WEB_PLATFORMS:
                    chip = page.locator(f'.chip[data-key="{plat}"]').first
                    if chip.count() > 0 and "checked" not in (chip.get_attribute("class") or ""):
                        chip.click()
                    if plat in ["DS", "KM", "CD"]:
                        mode = chip.get_attribute("data-mode") or ""
                        if mode != "web":
                            chip.click()
                            page.wait_for_timeout(300)
                page.locator("#prompt").fill(prompt_text)
                search_btn = page.locator("#searchBtn")

            search_start_time = time.time()
            search_btn.click()
            log("[OK] 搜索已提交")

            # Step 5: 启动 CDP 平台监测 + 等待所有平台结果
            log("[Step 5] 启动 CDP 平台监测并等待所有平台结果...")
            cdp_monitors = {}
            for plat in WEB_PLATFORMS:
                mon = CDPPlatformMonitor(plat)
                if mon.connected:
                    log(f"  [CDP][{plat}] 已连接端口 {mon.cdp_port}")
                    # 初始快照
                    init_snap = mon.snapshot()
                    if init_snap and init_snap.get("pages"):
                        for pg in init_snap["pages"]:
                            log(f"  [CDP][{plat}] 初始标签页: {pg.get('url','')[:60]}...")
                    cdp_monitors[plat] = mon
                else:
                    log(f"  [CDP][{plat}] 未连接（无状态文件或端口不可用）")

            plat_results = {}
            cdp_results = {}
            max_wait = 300  # 最大等待 300 秒
            check_interval = 3

            for _ in range(max_wait // check_interval):
                page.wait_for_timeout(check_interval * 1000)
                elapsed = time.time() - search_start_time

                # CDP 平台监测：每轮记录标签页 URL 变化（HTTP 方式，轻量不阻塞）
                for plat, mon in cdp_monitors.items():
                    try:
                        snap = mon.snapshot()
                        if snap and "pages" in snap:
                            for pg in snap["pages"]:
                                log(f"  [CDP][{plat}] 标签页: {pg.get('url','')[:60]}...")
                    except Exception as e:
                        log(f"  [CDP][{plat}] 快照异常: {e}")

                # 检查各平台状态（主页面结果卡片）
                all_done = True
                for plat in WEB_PLATFORMS:
                    if plat in plat_results and plat_results[plat]["status"] in ["done", "error"]:
                        continue

                    try:
                        # 查找结果卡片（ID 为 card-{plat}）
                        card = page.locator(f'#card-{plat}').first
                        if card.count() == 0:
                            all_done = False
                            continue

                        # 检查状态
                        card_classes = card.get_attribute("class") or ""
                        if "done" in card_classes:
                            content = card.locator(".r-body").inner_text()
                            plat_results[plat] = {"status": "done", "content_length": len(content), "elapsed": elapsed}
                            log(f"  [{plat}] 完成! 内容长度: {len(content)} 字符, 耗时: {elapsed:.1f}s")
                        elif "error" in card_classes:
                            error_text = card.locator(".r-body").inner_text()
                            plat_results[plat] = {"status": "error", "error": error_text[:100], "elapsed": elapsed}
                            log(f"  [{plat}] 错误! 耗时: {elapsed:.1f}s")
                        else:
                            all_done = False
                    except Exception as e:
                        log(f"  [{plat}] 检查状态时异常: {str(e)[:120]}")
                        all_done = False

                if all_done and len(plat_results) >= len(WEB_PLATFORMS):
                    break

            total_time = time.time() - search_start_time

            # 收集 CDP 监测结果（最终快照）
            for plat, mon in cdp_monitors.items():
                final_snap = mon.snapshot()
                if final_snap and final_snap.get("pages"):
                    for pg in final_snap["pages"]:
                        log(f"  [CDP][{plat}] 最终标签页: {pg.get('url','')[:60]}...")
                summary = mon.get_summary()
                cdp_results[plat] = summary
                log(f"  [CDP][{plat}] 监测结束: {summary['snapshot_count']} 次快照")

            log(f"[OK] 用例 {prompt_id} 初始轮完成，总耗时: {total_time:.1f}s")
            log(f"  成功: {sum(1 for r in plat_results.values() if r['status']=='done')}/{len(WEB_PLATFORMS)}")

            # Step 5b: 对失败/超时平台点击重试按钮（模拟用户行为）
            failed_platforms = [p for p in WEB_PLATFORMS if p not in plat_results or plat_results[p]['status'] != 'done']
            if failed_platforms:
                log(f"[Retry] 以下平台未成功，准备点击重试: {', '.join(failed_platforms)}")
                for plat in failed_platforms:
                    try:
                        card = page.locator(f'#card-{plat}').first
                        if card.count() == 0:
                            log(f"  [Retry][{plat}] 未找到卡片，跳过")
                            continue
                        # 查找重试按钮（在卡片内，包含"重试"文字）
                        retry_btn = card.locator("button:has-text('重试')").first
                        if retry_btn.count() == 0:
                            log(f"  [Retry][{plat}] 未找到重试按钮，跳过")
                            continue
                        retry_btn.click()
                        log(f"  [Retry][{plat}] 已点击重试按钮")
                        # 重置该平台状态为 pending，以便重新检测
                        if plat in plat_results:
                            del plat_results[plat]
                    except Exception as e:
                        log(f"  [Retry][{plat}] 点击重试异常: {str(e)[:120]}")

                # 等待重试平台完成（最大180秒）
                if [p for p in failed_platforms if p not in plat_results]:
                    log("[Retry] 等待重试平台结果...")
                    retry_max_wait = 360
                    retry_check_interval = 3
                    retry_start = time.time()
                    for _ in range(retry_max_wait // retry_check_interval):
                        page.wait_for_timeout(retry_check_interval * 1000)
                        retry_elapsed = time.time() - retry_start
                        retry_all_done = True
                        for plat in failed_platforms:
                            if plat in plat_results and plat_results[plat]["status"] in ["done", "error"]:
                                continue
                            try:
                                card = page.locator(f'#card-{plat}').first
                                if card.count() == 0:
                                    retry_all_done = False
                                    continue
                                card_classes = card.get_attribute("class") or ""
                                if "done" in card_classes:
                                    content = card.locator(".r-body").inner_text()
                                    plat_results[plat] = {"status": "done", "content_length": len(content), "elapsed": retry_elapsed, "retried": True}
                                    log(f"  [Retry][{plat}] 完成! 内容长度: {len(content)} 字符, 耗时: {retry_elapsed:.1f}s")
                                elif "error" in card_classes:
                                    error_text = card.locator(".r-body").inner_text()
                                    plat_results[plat] = {"status": "error", "error": error_text[:100], "elapsed": retry_elapsed, "retried": True}
                                    log(f"  [Retry][{plat}] 错误! 耗时: {retry_elapsed:.1f}s")
                                else:
                                    retry_all_done = False
                            except Exception as e:
                                log(f"  [Retry][{plat}] 检查异常: {str(e)[:120]}")
                                retry_all_done = False
                        if retry_all_done and all(p in plat_results for p in failed_platforms):
                            break
                    log(f"[Retry] 重试结束，成功: {sum(1 for r in plat_results.values() if r['status']=='done')}/{len(WEB_PLATFORMS)}")

            total_time = time.time() - search_start_time
            results[prompt_id] = {
                "prompt": prompt_text,
                "prompt_length_type": prompt_length,
                "total_time": total_time,
                "platform_results": plat_results,
                "cdp_monitoring": cdp_results,
            }

            log(f"[OK] 用例 {prompt_id} 完成（含重试），总耗时: {total_time:.1f}s")
            log(f"  成功: {sum(1 for r in plat_results.values() if r['status']=='done')}/{len(WEB_PLATFORMS)}")

            # 截图记录当前页面状态
            screenshot_path = f"uat_{prompt_id}_{datetime.now().strftime('%H%M%S')}.png"
            page.screenshot(path=screenshot_path, full_page=True)
            log(f"[OK] 截图已保存: {screenshot_path}")

            # 读取 llmRsp 日志
            llm_rsp_dir = Path("llmRsp")
            if llm_rsp_dir.exists():
                log_files = sorted(llm_rsp_dir.glob("*.txt"), key=lambda x: x.stat().st_mtime, reverse=True)[:7]
                log("[日志监控] 最新 llmRsp 文件:")
                for lf in log_files:
                    size = lf.stat().st_size
                    log(f"  {lf.name}: {size} bytes")

            # 等待搜索按钮重新启用（准备下一轮）
            try:
                page.wait_for_function('document.getElementById("searchBtn").disabled === false', timeout=120000)
                log("[OK] 搜索按钮已重新启用")
            except Exception:
                log("[WARN] 搜索按钮未启用，刷新页面...")
                page.reload(wait_until="networkidle", timeout=30000)
                page.wait_for_timeout(2000)

            # 短暂休息，准备下一个用例
            page.wait_for_timeout(3000)

        # Step 6: 保存到知识库（使用最后一个用例的结果）
        log("\n[Step 6] 保存到知识库...")
        kb_btn = page.locator("#kbPublishBtn")
        if kb_btn.is_visible() and kb_btn.is_enabled():
            kb_btn.click()
            page.wait_for_timeout(1000)

            # 填写标题
            title_input = page.locator("#kbTitleInput")
            if title_input.count() > 0:
                title_input.fill(f"UAT测试 {datetime.now().strftime('%Y-%m-%d %H:%M')}")

            # 点击发布
            confirm_btn = page.locator("button:has-text('发布')").first
            if confirm_btn.count() > 0:
                confirm_btn.click()
                log("[OK] 知识库保存已提交")
            else:
                log("[WARN] 未找到发布按钮")
        else:
            log("[WARN] 知识库按钮不可用，可能聚合分析未完成")

        # 截图保存
        screenshot_path = f"uat_test_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        page.screenshot(path=screenshot_path, full_page=True)
        log(f"[OK] 截图已保存: {screenshot_path}")

        browser.close()

    # Step 7: 性能分析 + CDP 对比分析
    log(f"\n{'='*60}")
    log("性能分析总结")
    log(f"{'='*60}")

    for prompt_id, data in results.items():
        log(f"\n用例: {prompt_id} ({data['prompt_length_type']})")
        log(f"  总耗时: {data['total_time']:.1f}s")
        for plat, res in data["platform_results"].items():
            status = "[OK]" if res["status"] == "done" else "[ERR]"
            log(f"  {status} {plat}: {res['elapsed']:.1f}s")

    log(f"\n{'='*60}")
    log("CDP 平台标签页监测总结")
    log(f"{'='*60}")

    for prompt_id, data in results.items():
        cdp_data = data.get("cdp_monitoring", {})
        if not cdp_data:
            continue
        log(f"\n用例: {prompt_id}")
        for plat, cdp in cdp_data.items():
            if not cdp.get("connected"):
                log(f"  [{plat}] CDP 未连接")
                continue
            snapshots = cdp.get("snapshots", [])
            if snapshots:
                first = snapshots[0]
                last = snapshots[-1]
                first_url = first.get("pages", [{}])[0].get("url", "") if first.get("pages") else ""
                last_url = last.get("pages", [{}])[0].get("url", "") if last.get("pages") else ""
                url_changed = "是" if first_url != last_url else "否"
                log(f"  [{plat}] CDP URL变化: {url_changed} | 初始={first_url[:40]}... | 最终={last_url[:40]}... | 快照={len(snapshots)}")
            else:
                log(f"  [{plat}] CDP 已连接但无快照")

    # 保存结果到 JSON
    report = {
        "timestamp": datetime.now().isoformat(),
        "test_type": "UAT_WEB_MODE_WITH_CDP",
        "platforms": WEB_PLATFORMS,
        "results": results,
    }
    report_file = "uat_web_mode_report.json"
    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    log(f"\n[OK] 报告已保存: {report_file}")

    return results

if __name__ == "__main__":
    try:
        test_web_mode_uat()
    except Exception as e:
        log(f"[ERROR] 测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
