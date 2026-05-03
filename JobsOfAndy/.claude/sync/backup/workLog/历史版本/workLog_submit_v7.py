#!/usr/bin/env python3
"""
百度工时填报自动脚本 - 完整数据提取版（修复选择器错误）
目标URL: https://eop.baidu-int.com/product/weekly/working
功能：
1. 自动切换到上个月，遍历所有周，提取每个项目每天的工时、工时code、日期、备注。
2. 将备注解析为三个部分：工时(H)、工作内容、备注。
3. 所有数据以JSON格式保存在变量中，可供当月填写使用。
4. 支持预览模式、自动提交，包含详细的调试输出。

使用前请修改下方配置区域：
    DRY_RUN: 预览模式，只读取不填写。
    AUTO_SUBMIT: 是否自动点击保存/提交按钮。
    DEBUG: 输出详细调试信息。
"""

import asyncio
import socket
import json
import re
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

# ==================== 备注解析函数 ====================

def parse_remark(remark_text: str) -> dict:
    """
    解析备注文本，提取三个部分：
    - hours: 工时(H) 数值
    - work_content: 工作内容
    - remarks: 备注
    返回字典，未找到的字段为None
    """
    result = {
        "hours": None,
        "work_content": None,
        "remarks": None
    }
    
    if not remark_text or not remark_text.strip():
        return result
    
    # 尝试按换行分割
    lines = [line.strip() for line in remark_text.split('\n') if line.strip()]
    
    # 模式1：标准三段式（常见于工时编辑区域）
    # 第一行可能包含"工时(H): X.X"
    # 第二行可能包含"工作内容：XXX"
    # 第三行可能包含"备注：XXX"
    hours_pattern = r'工时\(?H\)?[：:]\s*([\d.]+)'
    work_pattern = r'工作内容[：:]\s*(.+)'
    remark_pattern = r'备注[：:]\s*(.+)'
    
    for line in lines:
        # 匹配工时
        if result["hours"] is None:
            match = re.search(hours_pattern, line)
            if match:
                try:
                    result["hours"] = float(match.group(1))
                except:
                    pass
                continue
        
        # 匹配工作内容
        if result["work_content"] is None:
            match = re.search(work_pattern, line)
            if match:
                result["work_content"] = match.group(1).strip()
                continue
        
        # 匹配备注
        if result["remarks"] is None:
            match = re.search(remark_pattern, line)
            if match:
                result["remarks"] = match.group(1).strip()
                continue
    
    # 如果三段式解析失败，尝试按顺序假设
    if result["hours"] is None and len(lines) >= 1:
        # 第一行可能是工时数值
        first_line = lines[0].strip()
        # 尝试提取数字
        num_match = re.search(r'([\d.]+)', first_line)
        if num_match:
            try:
                result["hours"] = float(num_match.group(1))
            except:
                pass
    
    if result["work_content"] is None and len(lines) >= 2:
        # 第二行可能是工作内容（去掉可能的标签）
        second_line = lines[1].strip()
        # 如果包含"工作内容"，去掉前缀
        if "工作内容" in second_line:
            second_line = re.sub(r'^.*?工作内容[：:]', '', second_line).strip()
        result["work_content"] = second_line
    
    if result["remarks"] is None and len(lines) >= 3:
        # 第三行可能是备注
        third_line = lines[2].strip()
        if "备注" in third_line:
            third_line = re.sub(r'^.*?备注[：:]', '', third_line).strip()
        result["remarks"] = third_line
    
    return result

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
    iprint("  滚动加载...", end=" ")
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
        week_locator = page.get_by_text(week_label, exact=False).first
        if await week_locator.is_visible(timeout=3000):
            await week_locator.click()
            dprint(f"    [OK] 点击周标签: {week_label}")
            await asyncio.sleep(2)
            return True
    except Exception as e:
        dprint(f"    [!] 点击失败: {e}")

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

# ==================== 获取右侧详情信息 ====================

async def get_right_panel_info(page):
    """
    获取右侧“工时编辑”区域的信息
    返回: {
        "work_code": 工时code,
        "date": 日期,
        "remark": 备注文本
    }
    """
    # 使用Playwright的locator方法，避免原生querySelector的选择器限制
    result = {
        "work_code": None,
        "date": None,
        "remark": None
    }
    
    # 尝试查找工时code
    try:
        # 常见的工时code显示区域，可能包含 "工时code：" 或类似文本
        code_locator = page.locator('text=/工时code/i').first
        if await code_locator.count() > 0:
            # 获取附近的文本
            parent = code_locator.locator('xpath=..')
            code_text = await parent.text_content()
            if code_text:
                # 提取code值
                match = re.search(r'工时code[：:]\s*([^\s]+)', code_text)
                if match:
                    result["work_code"] = match.group(1).strip()
    except:
        pass
    
    # 如果没找到，尝试其他可能的选择器
    if not result["work_code"]:
        try:
            # 查找包含 "code" 的可见元素
            code_el = page.locator('[class*="code"]:visible, [class*="Code"]:visible').first
            if await code_el.count() > 0:
                result["work_code"] = await code_el.text_content()
        except:
            pass
    
    # 查找日期
    try:
        date_locator = page.locator('text=/\\d{4}-\\d{2}-\\d{2}/').first
        if await date_locator.count() > 0:
            result["date"] = await date_locator.text_content()
    except:
        pass
    
    # 查找备注（通常是textarea或输入框）
    try:
        remark_locator = page.locator('textarea, [contenteditable="true"], [class*="remark"] input, [class*="remark"] textarea').first
        if await remark_locator.count() > 0:
            # 获取值或文本内容
            if await remark_locator.evaluate('el => el.tagName === "TEXTAREA" || el.tagName === "INPUT"'):
                result["remark"] = await remark_locator.input_value()
            else:
                result["remark"] = await remark_locator.text_content()
    except:
        pass
    
    dprint(f"      右侧信息提取结果: {result}")
    return result

# ==================== 数据提取（单周）- 增强版 ====================

async def extract_current_week_data(page):
    """
    从当前显示的周表格中提取所有项目行的详细数据
    返回列表: [ 
        { 
            "project": "项目名",
            "work_code": "工时code",
            "date": "日期",
            "parsed_remark": {
                "hours": 2.5,
                "work_content": "工作内容",
                "remarks": "备注"
            },
            "raw_remark": "原始备注文本",
            "daily_hours": [2.5, 0, 1.5, ...]  # 每天工时列表
        }, 
        ...
    ]
    """
    dprint("    [提取] 开始解析当前周表格及右侧详细信息...")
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

    # 获取右侧信息
    right_info = await get_right_panel_info(page)

    # 提取表格中的项目行和工时数值
    rows_data = await page.evaluate("""() => {
        const result = [];
        const tbody = document.querySelector('tbody');
        if (!tbody) return result;

        const rows = tbody.querySelectorAll('tr');
        for (let row of rows) {
            if (row.style.display === 'none') continue;
            const cells = row.querySelectorAll('td');
            if (cells.length < 2) continue;

            const projectCell = cells[0];
            let projectName = projectCell.textContent.trim();
            if (!projectName) continue;

            const dailyHours = [];
            for (let i = 1; i < cells.length; i++) {
                const cell = cells[i];
                const input = cell.querySelector('input[type="number"], input[type="text"]');
                if (input) {
                    const val = parseFloat(input.value) || 0;
                    dailyHours.push(val);
                } else {
                    dailyHours.push(null);
                }
            }
            result.push({
                project: projectName,
                daily_hours: dailyHours
            });
        }
        return result;
    }""")

    # 合并右侧信息到每个项目
    combined_data = []
    for row in rows_data:
        item = {
            "project": row["project"],
            "work_code": right_info["work_code"],
            "date": right_info["date"],
            "raw_remark": right_info["remark"],
            "daily_hours": row["daily_hours"]
        }
        # 解析备注
        if item["raw_remark"]:
            item["parsed_remark"] = parse_remark(item["raw_remark"])
        else:
            item["parsed_remark"] = {"hours": None, "work_content": None, "remarks": None}
        combined_data.append(item)

    dprint(f"      提取到 {len(combined_data)} 个项目")
    for item in combined_data:
        dprint(f"        {item['project'][:20]}: code={item['work_code']}, date={item['date']}, parsed={item['parsed_remark']}")
    
    return combined_data

# ==================== 遍历上月所有周 ====================

async def extract_last_month_data(page):
    """
    切换至上月后，遍历所有周，提取每周数据。
    返回：最后一周的数据（或合并后的数据），格式同 extract_current_week_data
    """
    iprint("\n[数据提取] 开始遍历上个月的所有周...")

    weeks = await page.evaluate("""() => {
        const weekElements = [];
        const selectors = ['.week-item', '.ant-radio-button-wrapper', 'a', 'span[class*="week"]', 'div[class*="week"]', '.week-tab'];
        for (let sel of selectors) {
            const elements = document.querySelectorAll(sel);
            for (let el of elements) {
                const text = el.textContent.trim();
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
        weeks = ["01/26-02/01", "02/02-02/08", "02/09-02/15", "02/16-02/22", "02/23-03/01"]
        iprint(f"  使用硬编码周: {weeks}")

    all_weeks_data = []
    for week_label in weeks:
        iprint(f"  正在处理周: {week_label}")
        if not await switch_to_week(page, week_label):
            iprint(f"    切换失败，跳过")
            continue
        await scroll_page(page)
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
        
        # 以JSON格式保存（可选，实际已存储在变量中）
        json_output = json.dumps(last_week, ensure_ascii=False, indent=2)
        iprint("\n  提取的JSON数据预览：")
        iprint(json_output[:500] + "..." if len(json_output) > 500 else json_output)
        
        return last_week
    else:
        iprint("  [X] 未能提取任何周数据")
        return []

# ==================== 填写当月数据 ====================

async def fill_current_week(page, last_month_data):
    """
    在当前显示的周表格中，根据上月数据填写对应项目、对应天的工时。
    last_month_data: 格式同 extract_current_week_data 返回的列表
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

    for item in last_month_data:
        proj = item["project"]
        daily_hours = item["daily_hours"]  # 列表，每个元素对应一天的工时

        iprint(f"\n  处理项目: {proj[:30]}")
        try:
            row = page.locator(f'tr:has-text("{proj}")').first
            if await row.count() == 0 or not await row.is_visible():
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

            cells = await row.locator('td').all()
            if len(cells) < 2:
                iprint(f"    [X] 行内单元格不足")
                fail += 1
                continue

            # 填写工时
            for idx, hour_val in enumerate(daily_hours):
                if hour_val is None or hour_val == 0:
                    continue
                # 工时列从第1列开始（索引1），对应表头中的每一天
                col_index = idx + 1  # 假设表格顺序与表头一致
                if col_index < len(cells):
                    cell = cells[col_index]
                    input_in_cell = cell.locator('input[type="number"], input[type="text"]').first
                    if await input_in_cell.count() > 0:
                        if not DRY_RUN:
                            await input_in_cell.fill(str(hour_val))
                            iprint(f"    [OK] 填写第 {idx+1} 天工时: {hour_val}")
                        else:
                            iprint(f"    [预览] 将填写第 {idx+1} 天工时: {hour_val}")
                    else:
                        dprint(f"    [!] 单元格内未找到输入框")
            success += 1
            
            # 可选：填写右侧详情区域（工时code、备注等）
            # 如果需要填写右侧，可以点击对应的项目行，然后找到右侧输入框填写
            # 这里可以根据 item["parsed_remark"] 的内容填写右侧的备注等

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

    await asyncio.sleep(1.5)
    confirm_texts = ["确认", "确定", "是的", "Yes", "OK", "Confirm"]
    confirm_clicked = False
    for text in confirm_texts:
        try:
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
    iprint("百度工时填报自动脚本 - 完整数据提取版（修复选择器错误）")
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

        # 等待页面完全加载（网络空闲）
        iprint("等待页面加载完成...")
        await page.wait_for_load_state("networkidle", timeout=30000)

        # 额外等待关键元素出现（如“工时填报”标题或表格）
        try:
            await page.wait_for_selector("text=工时填报", timeout=10000)
            iprint("  [OK] 检测到‘工时填报’标题")
        except:
            iprint("  [!] 未找到‘工时填报’标题，继续...")

        # 滚动页面以确保动态内容加载
        await scroll_page(page)

        # 检测是否存在登录表单（通过可见的密码输入框）
        password_input = page.locator('input[type="password"]').first
        if await password_input.is_visible(timeout=5000):
            iprint("[X] 检测到密码输入框，请确保已登录成功")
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
                iprint(f"  {item['project'][:30]}: daily_hours={item['daily_hours']}, work_code={item['work_code']}, parsed_remark={item['parsed_remark']}")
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