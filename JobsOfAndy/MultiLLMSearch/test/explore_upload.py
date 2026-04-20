#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
探索知识库附件上传流程
目标：找到自动上传附件的方法
"""

import os
import sys
import time
import json

os.environ['PYTHONIOENCODING'] = 'utf-8'
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

from playwright.sync_api import sync_playwright

DOC_URL = 'https://ku.baidu-int.com/d/hgoL4d0no7Y-k-'
CHROME_DATA_DIR = 'D:/OpenClaw/JobsOfAndy/MultiLLMSearch/chrome_data_upload'
RELEASE_DIR = 'D:/OpenClaw/JobsOfAndy/MultiLLMSearch/release'

def explore_page(page):
    """探索页面结构，找到附件上传入口"""
    print('\n=== 探索页面结构 ===\n')

    # 1. 查找所有可能的按钮
    print('1. 查找按钮:')
    buttons = page.query_selector_all('button')
    for i, btn in enumerate(buttons):
        try:
            text = btn.inner_text().strip()[:30]
            cls = btn.get_attribute('class') or ''
            aria = btn.get_attribute('aria-label') or ''
            title = btn.get_attribute('title') or ''

            # 记录可能相关的按钮
            keywords = ['附件', '上传', '文件', '添加', '插入', 'attach', 'upload', 'file', 'add', 'insert', 'more', '更多']
            for kw in keywords:
                if kw in text.lower() or kw in cls.lower() or kw in aria.lower() or kw in title.lower():
                    print(f'  [{i}] text="{text}" class="{cls[:50]}" aria="{aria}" title="{title}"')
                    break
        except:
            pass

    # 2. 查找特定 data-testid
    print('\n2. 查找 data-testid:')
    testids = page.query_selector_all('[data-testid]')
    for el in testids[:20]:
        try:
            tid = el.get_attribute('data-testid')
            tag = el.evaluate('el => el.tagName')
            print(f'  data-testid="{tid}" tag={tag}')
        except:
            pass

    # 3. 查找工具栏区域
    print('\n3. 查找工具栏:')
    toolbars = page.query_selector_all('[class*="toolbar"], [class*="Toolbar"], [class*="header"], [class*="Header"]')
    for i, tb in enumerate(toolbars[:5]):
        try:
            cls = tb.get_attribute('class') or ''
            print(f'  [{i}] class="{cls[:60]}"')
            # 查找工具栏内的按钮
            btns = tb.query_selector_all('button')
            print(f'      内部按钮数: {len(btns)}')
        except:
            pass

    # 4. 查找侧边栏/面板
    print('\n4. 查找侧边栏/面板:')
    panels = page.query_selector_all('[class*="sidebar"], [class*="Sidebar"], [class*="panel"], [class*="Panel"], [class*="drawer"], [class*="Drawer"]')
    for i, p in enumerate(panels[:5]):
        try:
            cls = p.get_attribute('class') or ''
            print(f'  [{i}] class="{cls[:60]}"')
        except:
            pass

    # 5. 查找文件输入框
    print('\n5. 查找文件输入框:')
    file_inputs = page.query_selector_all('input[type="file"]')
    print(f'  找到 {len(file_inputs)} 个文件输入框')
    for i, inp in enumerate(file_inputs):
        try:
            accept = inp.get_attribute('accept') or ''
            name = inp.get_attribute('name') or ''
            print(f'  [{i}] accept="{accept}" name="{name}"')
        except:
            pass

    # 6. 查找包含特定文本的元素
    print('\n6. 查找"附件"文本:')
    try:
        elements = page.locator(':text("附件")').all()
        print(f'  找到 {len(elements)} 个')
        for el in elements[:5]:
            try:
                tag = el.evaluate('el => el.tagName')
                cls = el.get_attribute('class') or ''
                text = el.inner_text()[:30]
                print(f'    tag={tag} class="{cls[:40]}" text="{text}"')
            except:
                pass
    except:
        pass

    # 7. 查找图标按钮（可能是附件图标）
    print('\n7. 查找图标按钮:')
    icon_btns = page.query_selector_all('button svg, button img, button i')
    print(f'  找到 {len(icon_btns)} 个图标按钮')

    # 8. 获取页面结构快照
    print('\n8. 页面主要结构:')
    structure = page.evaluate('''() => {
        function getStructure(el, depth=0) {
            if (depth > 3) return null;
            let result = {
                tag: el.tagName,
                class: el.className ? el.className.slice(0, 50) : '',
                id: el.id || '',
                children: []
            };
            for (let child of el.children) {
                if (child.tagName === 'SCRIPT' || child.tagName === 'STYLE') continue;
                let childStruct = getStructure(child, depth + 1);
                if (childStruct) result.children.push(childStruct);
            }
            return result;
        }
        return getStructure(document.body);
    }''')

    # 保存结构到文件
    struct_file = os.path.join(RELEASE_DIR, 'page_structure.json')
    with open(struct_file, 'w', encoding='utf-8') as f:
        json.dump(structure, f, ensure_ascii=False, indent=2)
    print(f'  页面结构已保存: {struct_file}')

    return structure


def find_attachment_upload_flow(page):
    """尝试找到附件上传的流程"""
    print('\n=== 尝试找到上传入口 ===\n')

    # 常见的知识库附件上传位置
    upload_selectors = [
        # 工具栏按钮
        'button[data-testid*="attach"]',
        'button[data-testid*="upload"]',
        'button[aria-label*="附件"]',
        'button[aria-label*="上传"]',
        'button[title*="附件"]',
        'button[title*="上传"]',

        # 右侧面板
        '[class*="attachment"] button',
        '[class*="Attachment"] button',

        # 菜单项
        'li:has-text("附件")',
        'li:has-text("上传附件")',
        '[role="menuitem"]:has-text("附件")',

        # 浮动按钮
        '[class*="float"] button:has-text("+")',
        '[class*="fab"] button',
    ]

    for sel in upload_selectors:
        try:
            elements = page.query_selector_all(sel)
            if elements:
                print(f'找到 {len(elements)} 个: {sel}')
                for el in elements[:3]:
                    try:
                        box = el.bounding_box()
                        if box:
                            print(f'  位置: x={box["x"]:.0f}, y={box["y"]:.0f}')
                    except:
                        pass
        except:
            pass


def main():
    print('=' * 60)
    print('知识库附件上传流程探索')
    print('=' * 60)

    print('\n启动浏览器...')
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
        page.goto(DOC_URL, wait_until='load', timeout=60000)

        # 等待登录
        if 'uuap' in page.url.lower():
            print('\n需要登录，等待登录完成...')
            for i in range(120):
                time.sleep(1)
                if 'ku.baidu-int.com' in page.url and 'uuap' not in page.url.lower():
                    print('登录成功!')
                    break

        time.sleep(3)
        print(f'当前页面: {page.title()}')

        # 探索页面
        explore_page(page)

        # 尝试找上传入口
        find_attachment_upload_flow(page)

        # 截图
        page.screenshot(path=os.path.join(RELEASE_DIR, 'page_explore.png'), full_page=True)
        print(f'\n截图已保存: page_explore.png')

        print('\n' + '=' * 60)
        print('探索完成。浏览器将保持打开 30 秒供手动检查。')
        print('你可以手动点击附件上传按钮，我会记录操作。')
        print('=' * 60)

        # 监听点击事件
        page.evaluate('''() => {
            document.addEventListener('click', (e) => {
                console.log('CLICK:', e.target.tagName, e.target.className, e.target.id, e.target.innerText?.slice(0,30));
            }, true);
        }''')

        time.sleep(30)

        context.close()

    print('\n完成!')


if __name__ == '__main__':
    main()