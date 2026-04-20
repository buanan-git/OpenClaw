#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
通过浏览器自动化查找附件上传入口
"""

import os
import sys
import time

os.environ['PYTHONIOENCODING'] = 'utf-8'
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

from playwright.sync_api import sync_playwright

DOC_URL = 'https://ku.baidu-int.com/d/hgoL4d0no7Y-k-'
CHROME_DATA_DIR = 'D:/OpenClaw/JobsOfAndy/MultiLLMSearch/chrome_data_upload'

print('启动浏览器...')
with sync_playwright() as p:
    context = p.chromium.launch_persistent_context(
        user_data_dir=CHROME_DATA_DIR,
        headless=False,
        channel='chrome',
        args=['--disable-blink-features=AutomationControlled'],
        ignore_default_args=['--enable-automation'],
        viewport={'width': 1400, 'height': 900}
    )

    page = context.pages[0] if context.pages else context.new_page()

    print(f'导航到: {DOC_URL}')
    try:
        page.goto(DOC_URL, wait_until='load', timeout=90000)
    except Exception as e:
        print(f'加载警告: {e}')

    print('等待页面稳定...')
    time.sleep(5)

    print(f'\n页面标题: {page.title()}')
    print(f'URL: {page.url}')

    # 查找所有可能的附件相关元素
    print('\n=== 查找按钮 ===')
    buttons = page.query_selector_all('button')
    for i, btn in enumerate(buttons[:30]):  # 只显示前30个
        try:
            text = btn.inner_text()[:50]
            title = btn.get_attribute('title') or ''
            if text or title:
                print(f'{i}: text="{text}" title="{title}"')
        except:
            pass

    # 查找文件输入
    print('\n=== 查找文件输入 ===')
    file_inputs = page.query_selector_all('input[type="file"]')
    print(f'找到 {len(file_inputs)} 个文件输入框')

    # 查找特定关键词的元素
    print('\n=== 查找"附件"相关元素 ===')
    keywords = ['附件', '上传', '文件', 'attachment', 'upload']
    for kw in keywords:
        try:
            elements = page.query_selector_all(f'text=/{kw}/i')
            if elements:
                print(f'关键词 "{kw}": 找到 {len(elements)} 个元素')
        except:
            pass

    # 查找工具栏
    print('\n=== 查找工具栏 ===')
    toolbar = page.query_selector_all('[class*="toolbar"], [class*="Toolbar"]')
    print(f'找到 {len(toolbar)} 个工具栏')

    # 查找侧边栏
    print('\n=== 查找侧边栏 ===')
    sidebars = page.query_selector_all('[class*="sidebar"], [class*="Sidebar"], [class*="panel"], [class*="Panel"]')
    print(f'找到 {len(sidebars)} 个侧边栏/面板')

    # 查找特定 class
    print('\n=== 查找特定 class ===')
    class_patterns = ['attach', 'upload', 'file', 'add', 'insert']
    for pattern in class_patterns:
        elements = page.query_selector_all(f'[class*="{pattern}"]')
        if elements:
            print(f'class*="{pattern}": {len(elements)} 个')

    print('\n浏览器将保持打开 60 秒，请手动查看...')
    time.sleep(60)

    context.close()
print('完成')