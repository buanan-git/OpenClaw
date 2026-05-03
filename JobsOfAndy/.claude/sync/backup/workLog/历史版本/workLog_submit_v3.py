#!/usr/bin/env python3
"""
百度工时填报自动脚本 - 增强调试版（完整版）
目标URL: https://eop.baidu-int.com/product/weekly/working
功能：
1. 自动切换到上个月，遍历所有周，提取每个项目每天的工时。
2. 切换回当月，定位到当前显示的周（通常为本周），将提取的工时按项目名和星期几填入对应单元格。
3. 支持预览模式、自动提交，包含详细的调试输出。

使用前请修改下方配置区域：
    DRY_RUN: 预览模式，只读取不填写。
    AUTO_SUBMIT: 是否自动点击保存/提交按钮。
    DEBUG: 输出详细调试信息。
"""

import asyncio
import socket
import sys
from datetime import datetime, timedelta, date
from playwright.async_api import async_playwright

# ==================== 配置区域 ====================

DRY_RUN = True               # 预览模式：只读取不填写
AUTO_SUBMIT = True           # 是否自动保存/提交
DEBUG = True                  # 输出详细调试信息

BASE_URL = "https://eop.baidu-int.com/product/weekly/working"

# ==================== 工具函数 ====================

def dprint(*args, **kwargs):
    """调试输出，自动flush"""
    if DEBUG:
        print(*args, **kwargs, flush=True)
    else:
        pass

def iprint(*args, **kwargs):
    """普通信息输出，强制flush"""
    print(*args, **kwargs, flush=True)

# ==================== 日期工具 ====================

def get_current_month_range():
    """返回当月第一天和最后一天"""
    today = date.today()
    first_day = today.replace(day=1)
    # 下个月第一天减一天
    if first_day.month == 12:
        next_month_first = first_day.replace(year=first_day.year+1, month=1, day=1)
    else:
        next_month_first = first_day.replace(month=first_day.month+1, day=1)
    last_day = next_month_first - timedelta(days=1)
    return first_day, last_day

def get_last_month_range():
    """返回上月第一天和最后一天"""
    today = date.today()
    first_day_this = today.replace(day=1)
    last_day_last = first_day_this - timedelta(days=1)
    first_day_last = last_day_last.replace(day=1)
    return first_day_last, last_day_last

def format_month_param(dt: date) -> str:
    """返回用于URL参数的月份格式，例如 2025-01"""
    return dt.strftime("%Y-%m")

def get_target_url(month_param: str = None) -> str:
    """生成带月份参数的URL（如果页面支持）"""
    if month_param:
        return f"{BASE_URL}?month={month_param}"
    return BASE_URL

# ==================== 网络检测 ====================

def check_network():
    iprint("\n[网络检测] 检查内网连接...")
    try:
        socket.gethostbyname("eop.baidu-int.com")
        iprint("  [OK] 内网域名解析正常")
        return True
    except:
        iprint("  [X] 内网域名解析失败，请检查VPN")
        return False

# ==================== 页面辅助函数 ====================

async def analyze_page(page, context=""):
    if not DEBUG:
        return
    dprint(f"\n[页面分析] {context}")
    try:
        title = await page.title()
        dprint(f"  标题: {title}")
    except:
        pass
    input_cnt = await page.evaluate("document.querySelectorAll('input:not([type=hidden]), textarea').length")
    dprint(f"  可见输入框数量: {input_cnt}")
    # 输出当前URL
    dprint(f"  当前URL: {page.url}")

async def find_scroll_container(page):
    """查找可滚动容器（复用原脚本逻辑）"""
    containers = await page.evaluate("""() => {
        const all = document.querySelectorAll("*");
        const result = [];
        for (let el of all) {
            const style = window.getComputedStyle(el);
            if (el.scrollHeight > el.clientHeight + 100 && 
                el.scrollHeight > 500 &&
                (style.overflowY === 'auto' || style.overflowY === 'scroll')) {
                const rect = el.getBoundingClientRect();
                result.push({
                    class: el.className,
                    id: el.id,
                    tag: el.tagName,
                    scrollHeight: el.scrollHeight,
                    x: rect.left + rect.width / 2,
                    y: rect.top + rect.height / 2
                });
            }
        }
        result.sort((a, b) => b.scrollHeight - a.scrollHeight);
        return result.slice(0, 1);
    }""")
    if containers:
        first = containers[0]
        if first.get("class"):
            selector = f"[class*='{first['class'].split()[0]}']"
        elif first.get("id"):
            selector = f"#{first['id']}"
        else:
            selector = first["tag"].lower()
        return selector, (first.get("x", 960), first.get("y", 600))
    return "body", (960, 600)

async def scroll_page(page):
    """滚动页面以加载动态内容"""
    iprint("  滚动加载...", end=" ", flush=True)
    selector, center = await find_scroll_container(page)
    await page.mouse.move(center[0], center[1])
    await asyncio.sleep(0.5)
    for i in range(20):
        await page.mouse.wheel(0, 300)
        await asyncio.sleep(0.2)
    iprint("OK")
    await asyncio.sleep(2)

# ==================== 月份切换 ====================

async def switch_to_month(page, target_month: str):
    """
    切换到指定月份（格式如 '2025-02'）
    策略：点击月份显示区域 → 选择对应月份；若失败则尝试URL导航
    """
    iprint(f"\n[月份切换] 切换到 {target_month}")
    try:
        # 尝试点击月份显示区域（例如 “2026/02（本月）”）
        # 使用多种选择器定位月份选择器
        month_picker = page.locator('.ant-calendar-picker, .month-picker, [class*="month"]:has-text("/")').first
        if await month_picker.count() > 0 and await month_picker.is_visible():
            await month_picker.click()
            await asyncio.sleep(1)
            # 在弹出的日历或下拉框中点击目标月份（格式可能为 2026-02 或 2026/02）
            target_opt = page.get_by_text(target_month.replace('-', '/'), exact=False).first
            if await target_opt.is_visible():
                await target_opt.click()
                iprint(f"  [OK] 点击月份选择器选择 {target_month}")
                await asyncio.sleep(2)
                return True
            else:
                iprint(f"  [!] 未找到目标月份选项: {target_month}")
        else:
            iprint("  [!] 未找到月份选择器")
    except Exception as e:
        iprint(f"  [!] 月份选择器点击失败: {e}")

    # 备选：直接导航到带月份参数的URL
    try:
        url = get_target_url(target_month)
        iprint(f"  [尝试] 直接导航到 {url}")
        await page.goto(url, wait_until='domcontentloaded', timeout=15000)
        iprint(f"  [OK] 通过URL导航到 {target_month}")
        await asyncio.sleep(2)
        return True
    except Exception as e:
        iprint(f"  [!] URL导航失败: {e}")

    iprint("  [X] 无法切换月份，请手动检查页面")
    return False

# ==================== 周切换 ====================

async def switch_to_week(page, week_label):
    """
    切换到指定的周，week_label 格式如 "02/16-02/22" 或 "02/23-03/01（本周）"
    """
    dprint(f"  [周切换] 尝试切换到: {week_label}")
    try:
        # 精确匹配
        week_locator = page.get_by_text(week_label, exact=False).first
        if await week_locator.is_visible(timeout=3000):
            await week_locator.click()
            dprint(f"    [OK] 点击周标签: {week_label}")
            await asyncio.sleep(2)
            return True
    except Exception as e:
        dprint(f"    [!] 点击失败: {e}")

    # 去除“（本周）”后缀再试
    if "（本周）" in week_label:
        base = week_label.replace("（本周）", "")
        try:
            week_locator = page.get_by_text(base, exact=False).first
            if await week_locator.is_visible():
                await week_locator.click()
                dprint(f"    [OK] 点击周标签(去后缀): {base}")
                await asyncio.sleep(2)
                return True
        except Exception as e:
            dprint(f"    [!] 点击失败: {e}")

    dprint(f"    [X] 无法找到周标签: {week_label}")
    return False

# ==================== 数据提取（单周） ====================

async def extract_current_week_data(page):
    """
    从当前显示的周表格中提取所有项目行的工时数据
    返回列表: [ { "project": "项目名", "hours": {"周一": 2.5, "周二": 0, ...} }, ... ]
    """
    dprint("    [提取] 开始解析当前周表格...")
    try:
        await page.wait_for_selector("table", timeout=10000)
    except Exception as e:
        dprint(f"    [X] 等待表格超时: {e}")
        return []

    # 获取表头（星期几）
    headers = await page.evaluate("""() => {
        const headers = [];
        const headerRow = document.querySelector('thead tr, .ant-table-thead tr');
        if (headerRow) {
            const cells = headerRow.querySelectorAll('th, td');
            for (let cell of cells) {
                let text = cell.textContent.trim();
                // 映射为标准星期简称
                if (text.includes('星期一')) text = '周一';
                else if (text.includes('星期二')) text = '周二';
                else if (text.includes('星期三')) text = '周三';
                else if (text.includes('星期四')) text = '周四';
                else if (text.includes('星期五')) text = '周五';
                else if (text.includes('星期六')) text = '周六';
                else if (text.includes('星期日')) text = '周日';
                headers.push(text);
            }
        }
        return headers;
    }""")
    dprint(f"      表头: {headers}")

    # 提取数据行
    rows_data = await page.evaluate("""(headers) => {
        const result = [];
        const tbody = document.querySelector('tbody');
        if (!tbody) {
            return result;
        }

        const rows = tbody.querySelectorAll('tr');
        for (let row of rows) {
            if (row.style.display === 'none') continue;
            const cells = row.querySelectorAll('td');
            if (cells.length < 2) continue;

            const projectCell = cells[0];
            let projectName = projectCell.textContent.trim();
            if (!projectName) continue;

            const hours = {};
            // 遍历后面的单元格，每个对应一天
            for (let i = 1; i < cells.length; i++) {
                const cell = cells[i];
                const input = cell.querySelector('input[type="number"], input[type="text"]');
                if (input) {
                    const val = parseFloat(input.value) || 0;
                    // 确定星期几，如果表头长度足够
                    let dayKey = `day${i}`;
                    if (headers && headers.length > i) {
                        dayKey = headers[i];
                    }
                    hours[dayKey] = val;
                }
            }
            result.push({ project: projectName, hours });
        }
        return result;
    }""", headers)

    dprint(f"      提取到 {len(rows_data)} 个项目")
    for item in rows_data:
        dprint(f"        {item['project'][:20]}: {item['hours']}")
    return rows_data

# ==================== 遍历上月所有周 ====================

async def extract_last_month_data(page):
    """
    切换至上月后，遍历所有周，提取每周数据。
    返回：最后一周的数据（或合并后的数据），格式同 extract_current_week_data
    """
    iprint("\n[数据提取] 开始遍历上个月的所有周...")

    # 获取所有周标签
    weeks = await page.evaluate("""() => {
        const weekElements = [];
        // 常见的周选项选择器
        const selectors = ['.week-item', '.ant-radio-button-wrapper', 'a', 'span[class*="week"]', 'div[class*="week"]', '.week-tab'];
        for (let sel of selectors) {
            const elements = document.querySelectorAll(sel);
            for (let el of elements) {
                const text = el.textContent.trim();
                // 匹配日期范围如 02/16-02/22 或包含“本周”
                if (text.match(/\\d{2}\\/\\d{2}-\\d{2}\\/\\d{2}/) || text.includes('本周')) {
                    if (!weekElements.includes(text)) weekElements.push(text);
                }
            }
            if (weekElements.length > 0) break;
        }
        return weekElements;
    }""")

    iprint(f"  找到的周选项: {weeks}")

    if not weeks:
        iprint("  [警告] 未找到周选项，尝试使用硬编码默认周（可能不准确）")
        # 根据截图给出可能的周列表（实际应从页面动态获取）
        weeks = ["01/26-02/01", "02/02-02/08", "02/09-02/15", "02/16-02/22", "02/23-03/01"]
        iprint(f"  使用硬编码周: {weeks}")

    all_weeks_data = []
    for week_label in weeks:
        iprint(f"  正在处理周: {week_label}")
        if not await switch_to_week(page, week_label):
            iprint(f"    切换失败，跳过")
            continue
        await scroll_page(page)  # 确保表格完全加载
        week_data = await extract_current_week_data(page)
        if week_data:
            all_weeks_data.append({"week": week_label, "data": week_data})
            iprint(f"    该周提取到 {len(week_data)} 个项目")
        else:
            iprint(f"    该周未提取到数据")

    if all_weeks_data:
        # 使用最后一周的数据（通常最新）
        last_week = all_weeks_data[-1]["data"]
        iprint(f"  使用最后一周数据（共 {len(all_weeks_data)} 周）")
        return last_week
    else:
        iprint("  [X] 未能提取任何周数据")
        return []

# ==================== 填写当月数据 ====================

async def fill_current_week(page, last_month_data):
    """
    在当前显示的周表格中，根据上月数据填写对应项目、对应天的工时。
    last_month_data: [ { "project": "项目名", "hours": {"周一": 2.5, ...} }, ... ]
    """
    iprint("\n[填写] 开始填写当月周表格...")
    success = 0
    fail = 0

    # 获取当前表头（星期几）以确定列顺序
    headers = await page.evaluate("""() => {
        const headers = [];
        const headerRow = document.querySelector('thead tr, .ant-table-thead tr');
        if (headerRow) {
            const cells = headerRow.querySelectorAll('th, td');
            for (let cell of cells) {
                let text = cell.textContent.trim();
                if (text.includes('星期一')) text = '周一';
                else if (text.includes('星期二')) text = '周二';
                else if (text.includes('星期三')) text = '周三';
                else if (text.includes('星期四')) text = '周四';
                else if (text.includes('星期五')) text = '周五';
                else if (text.includes('星期六')) text = '周六';
                else if (text.includes('星期日')) text = '周日';
                headers.push(text);
            }
        }
        return headers;
    }""")
    dprint(f"  当前表头: {headers}")

    # 遍历上月每个项目
    for item in last_month_data:
        proj = item["project"]
        hours_dict = item["hours"]  # 如 {"周一":2.5, "周二":0}

        iprint(f"\n  处理项目: {proj[:30]}")
        # 定位包含该项目名称的行
        try:
            # 使用 :has-text 选择器
            row = page.locator(f'tr:has-text("{proj}")').first
            if await row.count() == 0 or not await row.is_visible():
                # 尝试模糊匹配（项目名可能包含在文本中）
                all_rows = await page.locator('tr').all()
                found = False
                for r in all_rows:
                    text = await r.text_content()
                    if proj in text:
                        row = r
                        found = True
                        break
                if not found:
                    iprint(f"    [X] 未找到项目行")
                    fail += 1
                    continue
            iprint(f"    [OK] 找到项目行")

            # 获取该行的所有单元格
            cells = await row.locator('td').all()
            if len(cells) < 2:
                iprint(f"    [X] 行内单元格不足")
                fail += 1
                continue

            # 遍历需要填写的星期几
            for day_key, hour_val in hours_dict.items():
                if hour_val is None or hour_val == 0:
                    continue
                # 确定列索引：在表头中查找匹配的星期几
                col_index = -1
                for idx, h in enumerate(headers):
                    # 如果表头包含 day_key 或者反过来包含（如“周一”和“星期一”）
                    if (day_key in h) or (h in day_key):
                        col_index = idx
                        break
                if col_index == -1:
                    dprint(f"    [!] 未找到匹配 {day_key} 的列")
                    continue

                # 列索引对应单元格：第一列是项目名，所以工时列索引 = col_index
                if col_index < len(cells):
                    cell = cells[col_index]
                    input_in_cell = cell.locator('input[type="number"], input[type="text"]').first
                    if await input_in_cell.count() > 0:
                        if not DRY_RUN:
                            await input_in_cell.fill(str(hour_val))
                            iprint(f"    [OK] 填写 {day_key} 列: {hour_val}")
                        else:
                            iprint(f"    [预览] 将填写 {day_key} 列: {hour_val}")
                    else:
                        dprint(f"    [!] 单元格内未找到输入框")
                else:
                    dprint(f"    [!] 列索引 {col_index} 超出单元格数量")
            success += 1
        except Exception as e:
            iprint(f"    [X] 处理项目时出错: {e}")
            fail += 1

    iprint(f"\n填写统计: 成功处理 {success} 项, 失败 {fail} 项")
    return success > 0

# ==================== 自动提交 ====================

async def auto_submit(page):
    """查找并点击保存/提交按钮，处理确认弹框"""
    iprint("\n[提交] 自动查找提交按钮...")
    submit_texts = ["保存", "提交", "更新", "确认", "Save", "Submit"]
    clicked = False

    for text in submit_texts:
        try:
            btn = page.get_by_role("button", name=text).first
            if await btn.is_visible(timeout=2000):
                await btn.click()
                iprint(f"  [OK] 点击 '{text}' 按钮")
                clicked = True
                break
        except:
            continue

    if not clicked:
        # 使用JavaScript兜底
        result = await page.evaluate("""(texts) => {
            const btns = document.querySelectorAll('button, input[type="submit"], [role="button"]');
            for (let btn of btns) {
                const txt = (btn.textContent || btn.value || '').trim();
                if (texts.some(t => txt.includes(t)) && btn.offsetParent !== null && !btn.disabled) {
                    btn.click();
                    return true;
                }
            }
            return false;
        }""", submit_texts)
        if result:
            iprint("  [OK] JavaScript点击提交按钮")
            clicked = True

    if not clicked:
        iprint("  [X] 未找到提交按钮")
        return False

    # 处理确认弹框
    await asyncio.sleep(1.5)
    confirm_texts = ["确认", "确定", "是的", "Yes", "OK", "Confirm"]
    confirm_clicked = False
    for text in confirm_texts:
        try:
            # 先查找dialog中的按钮
            dlg = page.get_by_role("dialog")
            btn = dlg.get_by_role("button", name=text).first
            if await btn.is_visible(timeout=2000):
                await btn.click()
                iprint(f"  [OK] 点击确认按钮 '{text}'")
                confirm_clicked = True
                break
        except:
            try:
                btn = page.get_by_role("button", name=text).first
                if await btn.is_visible():
                    await btn.click()
                    iprint(f"  [OK] 点击确认按钮 '{text}'")
                    confirm_clicked = True
                    break
            except:
                continue

    if not confirm_clicked:
        # JavaScript确认
        result = await page.evaluate("""(texts) => {
            const dialogs = document.querySelectorAll('[role="dialog"], .modal, .ant-modal');
            for (let dlg of dialogs) {
                if (dlg.style.display === 'none') continue;
                const btns = dlg.querySelectorAll('button');
                for (let btn of btns) {
                    const txt = btn.textContent || '';
                    if (texts.some(t => txt.includes(t))) {
                        btn.click();
                        return true;
                    }
                }
            }
            return false;
        }""", confirm_texts)
        if result:
            iprint("  [OK] JavaScript自动确认")
            confirm_clicked = True

    if confirm_clicked:
        iprint("  [OK] 提交并确认完成")
        await asyncio.sleep(2)
        return True
    else:
        iprint("  [!] 未找到确认按钮，但已尝试提交")
        return True

# ==================== 主流程 ====================

async def main():
    iprint("="*60)
    iprint("百度工时填报自动脚本 - 增强调试版（完整版）")
    iprint("="*60)

    if not check_network():
        resp = input("\n网络检查失败，是否继续? (y/N): ")
        if resp.lower() != 'y':
            return

    today = date.today()
    current_month = today.strftime("%Y-%m")
    last_month = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    iprint(f"当前月份: {current_month}")
    iprint(f"参考月份: {last_month}")
    iprint(f"预览模式: {'是' if DRY_RUN else '否'}")
    iprint(f"自动提交: {'是' if AUTO_SUBMIT else '否'}")
    iprint("="*60)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        page = await browser.new_page(viewport={"width": 1920, "height": 1080})

        iprint("\n[导航] 打开工时填报首页...")
        await page.goto(BASE_URL, wait_until='domcontentloaded', timeout=30000)
        await analyze_page(page, "首页")

        iprint("\n" + "="*60)
        input("请确认已登录，然后按 Enter 继续...")

        # 等待页面可能的重定向
        iprint("等待页面跳转...")
        await asyncio.sleep(3)

        # 检测是否存在登录表单（如果存在则可能未登录成功）
        login_form_exists = await page.evaluate("""() => {
            // 检查常见的登录表单元素
            const passwordInput = document.querySelector('input[type="password"]');
            const usernameInput = document.querySelector('input[name="username"], input[type="text"][placeholder*="账号"]');
            const loginButton = document.querySelector('button:has-text("登录"), button:has-text("登 录")');
            return !!(passwordInput || usernameInput || loginButton);
        }""")
        
        if login_form_exists:
            iprint("[X] 检测到登录表单，请确保已登录成功")
            await browser.close()
            return

        iprint("[OK] 登录验证通过")

        # 步骤1: 提取上月数据
        if not await switch_to_month(page, last_month):
            iprint("[X] 无法切换到上月，请检查月份选择器")
            await browser.close()
            return
        await scroll_page(page)
        last_month_data = await extract_last_month_data(page)
        if not last_month_data:
            iprint("[X] 未能提取到上月数据，退出")
            await browser.close()
            return

        # 步骤2: 切换回当月
        if not await switch_to_month(page, current_month):
            iprint("[X] 无法切换回当月，退出")
            await browser.close()
            return
        await scroll_page(page)

        # 步骤3: 填写当月（当前显示的周）
        if DRY_RUN:
            iprint("\n[预览模式] 将根据上月数据填写以下内容：")
            for item in last_month_data:
                iprint(f"  {item['project'][:30]}: {item['hours']}")
            iprint("\n预览完成，未实际填写。")
        else:
            filled = await fill_current_week(page, last_month_data)
            if filled and AUTO_SUBMIT:
                await auto_submit(page)

        iprint("\n" + "="*60)
        input("按 Enter 关闭浏览器...")
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())