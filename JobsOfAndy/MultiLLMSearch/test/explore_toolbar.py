#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
探索编辑状态下的工具栏，找到回形针图标
"""

import os
import sys
import time

os.environ['PYTHONIOENCODING'] = 'utf-8'

from playwright.sync_api import sync_playwright

DOC_URL = 'https://ku.baidu-int.com/d/hgoL4d0no7Y-k-'
CHROME_DATA_DIR = 'D:/OpenClaw/JobsOfAndy/MultiLLMSearch/chrome_data_upload'
RELEASE_DIR = 'D:/OpenClaw/JobsOfAndy/MultiLLMSearch/release'


def log(msg):
    print(msg, flush=True)


def main():
    log('=' * 50)
    log('探索工具栏 - 查找回形针图标')

    log('\n启动浏览器...')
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

        log(f'导航到: {DOC_URL}')
        page.goto(DOC_URL, wait_until='load', timeout=60000)

        # 等待登录
        for i in range(60):
            if 'ku.baidu-int.com' in page.url and 'uuap' not in page.url.lower():
                break
            time.sleep(1)

        time.sleep(3)
        log(f'页面: {page.title()}')

        # 点击编辑按钮
        log('\n点击编辑按钮...')
        edit_btn = page.query_selector('button:has-text("编辑")')
        if edit_btn:
            edit_btn.click()
            log('已进入编辑模式')
            time.sleep(3)

        # 截图
        page.screenshot(path=os.path.join(RELEASE_DIR, 'explore_edit_mode.png'))

        # 查找工具栏
        log('\n=== 查找工具栏 ===')
        toolbar_selectors = [
            '[class*="toolbar"]',
            '[class*="Toolbar"]',
            '[class*="tool-bar"]',
            '[role="toolbar"]',
            '.editor-toolbar',
            '.edit-toolbar',
        ]

        for sel in toolbar_selectors:
            elements = page.query_selector_all(sel)
            if elements:
                log(f'\n找到 {len(elements)} 个: {sel}')
                for el in elements[:3]:
                    try:
                        cls = el.get_attribute('class') or ''
                        log(f'  class: {cls[:60]}')
                    except:
                        pass

        # 查找所有按钮及其 title
        log('\n=== 所有按钮的 title ===')
        buttons = page.query_selector_all('button')
        log(f'共 {len(buttons)} 个按钮')

        for i, btn in enumerate(buttons):
            try:
                title = btn.get_attribute('title') or ''
                text = btn.inner_text().strip()[:20]
                cls = btn.get_attribute('class') or ''
                aria = btn.get_attribute('aria-label') or ''

                # 只显示有 title 或相关关键词的
                if title or 'attach' in cls.lower() or 'clip' in cls.lower() or '附件' in title:
                    log(f'[{i}] title="{title}" text="{text}" class="{cls[:40]}" aria="{aria}"')
            except:
                pass

        # 查找 SVG 图标
        log('\n=== 查找 SVG 图标 ===')
        svgs = page.query_selector_all('svg')
        log(f'共 {len(svgs)} 个 SVG')

        # 查找可能的回形针相关元素
        log('\n=== 查找回形针/附件相关 ===')
        keywords = ['clip', 'attach', 'paperclip', '附件', '插入']

        for kw in keywords:
            # 通过 class 查找
            elements = page.query_selector_all(f'[class*="{kw}"]')
            if elements:
                log(f'\nclass*="{kw}": {len(elements)} 个')
                for el in elements[:5]:
                    try:
                        tag = el.evaluate('el => el.tagName')
                        cls = el.get_attribute('class') or ''
                        title = el.get_attribute('title') or ''
                        log(f'  {tag} class="{cls[:40]}" title="{title}"')
                    except:
                        pass

        # 遍历工具栏内的所有图标按钮
        log('\n=== 工具栏内的图标按钮 ===')
        toolbars = page.query_selector_all('[class*="toolbar"], [class*="Toolbar"]')
        for ti, toolbar in enumerate(toolbars):
            try:
                log(f'\n工具栏 {ti}:')
                # 查找工具栏内的所有可点击元素
                clickables = toolbar.query_selector_all('button, [role="button"], [class*="btn"], [class*="icon"]')
                log(f'  可点击元素: {len(clickables)} 个')
                for ci, el in enumerate(clickables[:20]):
                    try:
                        title = el.get_attribute('title') or ''
                        aria = el.get_attribute('aria-label') or ''
                        cls = el.get_attribute('class') or ''
                        if title or aria:
                            log(f'    [{ci}] title="{title}" aria="{aria}" class="{cls[:30]}"')
                    except:
                        pass
            except:
                pass

        # 截图
        page.screenshot(path=os.path.join(RELEASE_DIR, 'explore_toolbar.png'), full_page=True)
        log('\n截图: explore_toolbar.png')

        log('\n浏览器保持打开 30 秒，可手动检查...')
        time.sleep(30)

        context.close()

    log('完成!')


if __name__ == '__main__':
    main()