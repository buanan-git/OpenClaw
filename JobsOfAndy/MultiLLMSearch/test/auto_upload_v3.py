#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
知识库附件自动上传 - 完整版
模拟手动操作流程
"""

import os
import sys
import time

os.environ['PYTHONIOENCODING'] = 'utf-8'

from playwright.sync_api import sync_playwright

DOC_URL = 'https://ku.baidu-int.com/d/hgoL4d0no7Y-k-'
CHROME_DATA_DIR = 'D:/OpenClaw/JobsOfAndy/MultiLLMSearch/chrome_data_upload'
RELEASE_DIR = 'D:/OpenClaw/JobsOfAndy/MultiLLMSearch/release'

FILES = [
    'MultiLLMSearch_v1.0.0_windows.zip',
    'MultiLLMSearch_v1.0.0_linux.part1.zip',
    'MultiLLMSearch_v1.0.0_linux.part2.zip',
]

def log(msg):
    print(msg, flush=True)

def find_and_click_upload_entry(page):
    """找到并点击上传附件入口"""
    log('\n--- 查找上传入口 ---')

    # 方法1: 查找"上传附件"文本
    try:
        elements = page.query_selector_all('span, button, div, a')
        for el in elements:
            try:
                text = el.inner_text().strip()
                if '上传附件' in text:
                    log(f'找到"上传附件": {text}')
                    # 获取可点击的父元素
                    clickable = el.evaluate('''el => {
                        let current = el;
                        while (current) {
                            if (current.onclick || current.tagName === 'BUTTON' || current.tagName === 'A') {
                                return current;
                            }
                            current = current.parentElement;
                        }
                        return el;
                    }''')
                    page.evaluate('el => el.click()', clickable)
                    log('已点击!')
                    return True
            except:
                pass
    except Exception as e:
        log(f'方法1失败: {e}')

    # 方法2: 查找附件图标按钮
    try:
        # 常见的附件图标 class
        icon_selectors = [
            '[class*="attach"]',
            '[class*="Attach"]',
            '[class*="upload"]',
            '[class*="Upload"]',
            'button[title*="附件"]',
            'button[title*="上传"]',
        ]
        for sel in icon_selectors:
            elements = page.query_selector_all(sel)
            for el in elements:
                try:
                    box = el.bounding_box()
                    if box and box['width'] > 0:
                        log(f'找到元素: {sel}')
                        el.click()
                        log('已点击!')
                        return True
                except:
                    pass
    except Exception as e:
        log(f'方法2失败: {e}')

    # 方法3: 查找右侧面板的附件区域
    try:
        panels = page.query_selector_all('[class*="panel"], [class*="Panel"], [class*="sidebar"], [class*="Sidebar"]')
        for panel in panels:
            try:
                # 检查面板内是否有"附件"文本
                text = panel.inner_text()
                if '附件' in text and ('上传' in text or '添加' in text):
                    log(f'找到附件面板')
                    # 查找面板内的上传按钮
                    btn = panel.query_selector('button, [role="button"], [class*="btn"]')
                    if btn:
                        btn.click()
                        log('点击面板内按钮')
                        return True
            except:
                pass
    except Exception as e:
        log(f'方法3失败: {e}')

    return False


def upload_files_via_dialog(page, files):
    """通过文件对话框上传文件"""
    log('\n--- 上传文件 ---')

    # 等待文件输入框出现
    time.sleep(2)

    # 查找所有文件输入框
    file_inputs = page.query_selector_all('input[type="file"]')
    log(f'找到 {len(file_inputs)} 个文件输入框')

    for i, inp in enumerate(file_inputs):
        try:
            accept = inp.get_attribute('accept') or ''
            log(f'  [{i}] accept="{accept}"')
        except:
            pass

    # 尝试找到接受任意文件的输入框
    target_input = None
    for inp in file_inputs:
        try:
            accept = inp.get_attribute('accept') or ''
            # 空 accept 或 *.* 通常接受所有文件
            if not accept or '*' in accept or '.zip' in accept.lower():
                target_input = inp
                log(f'选择输入框 [{file_inputs.index(inp)}]')
                break
        except:
            pass

    # 如果没找到，用第一个可见的
    if not target_input and file_inputs:
        target_input = file_inputs[0]
        log('使用第一个文件输入框')

    if target_input:
        for filename in files:
            filepath = os.path.join(RELEASE_DIR, filename)
            if not os.path.exists(filepath):
                log(f'文件不存在: {filepath}')
                continue

            log(f'上传: {filename}')
            try:
                target_input.set_input_files(filepath)
                log('文件已设置，等待上传...')
                time.sleep(5)

                # 检查是否有确认按钮
                confirm_selectors = [
                    'button:has-text("确定")',
                    'button:has-text("确认")',
                    'button:has-text("上传")',
                    'button:has-text("完成")',
                    '[class*="confirm"]',
                    '[class*="submit"]',
                ]
                for sel in confirm_selectors:
                    try:
                        btn = page.query_selector(sel)
                        if btn and btn.is_visible():
                            btn.click()
                            log(f'点击确认按钮')
                            time.sleep(2)
                            break
                    except:
                        pass

                # 刷新文件输入框引用
                file_inputs = page.query_selector_all('input[type="file"]')
                if file_inputs:
                    target_input = file_inputs[0]

            except Exception as e:
                log(f'上传失败: {e}')
                # 可能需要重新点击上传按钮
                find_and_click_upload_entry(page)
                time.sleep(2)
                file_inputs = page.query_selector_all('input[type="file"]')
                if file_inputs:
                    target_input = file_inputs[0]

        return True

    return False


def main():
    log('=' * 50)
    log('知识库附件自动上传 - 完整版')

    log('启动浏览器...')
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

        # 步骤1: 找到上传入口并点击
        if find_and_click_upload_entry(page):
            time.sleep(2)

            # 步骤2: 上传文件
            upload_files_via_dialog(page, FILES)
        else:
            log('未找到上传入口，尝试直接上传...')
            upload_files_via_dialog(page, FILES)

        # 截图
        page.screenshot(path=os.path.join(RELEASE_DIR, 'final_upload_result.png'), full_page=True)
        log('截图: final_upload_result.png')

        log('\n浏览器保持打开 30 秒...')
        time.sleep(30)

        context.close()

    log('完成!')


if __name__ == '__main__':
    main()