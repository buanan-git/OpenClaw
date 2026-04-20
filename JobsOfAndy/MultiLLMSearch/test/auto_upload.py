#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
自动上传附件到知识库
基于探索结果：找到了"上传附件"文本和文件输入框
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
RELEASE_DIR = 'D:/OpenClaw/JobsOfAndy/MultiLLMSearch/release'

FILES_TO_UPLOAD = [
    'MultiLLMSearch_v1.0.0_windows.zip',
    'MultiLLMSearch_v1.0.0_linux.part1.zip',
    'MultiLLMSearch_v1.0.0_linux.part2.zip',
]


def find_upload_button(page):
    """查找上传附件按钮"""
    print('\n查找上传附件按钮...')

    # 方法1: 通过文本查找
    try:
        upload_text = page.locator('text=上传附件').first
        if upload_text:
            print('找到"上传附件"文本')
            # 获取其父元素（可能是按钮）
            parent = upload_text.evaluate('el => el.parentElement')
            print(f'父元素: {parent}')

            # 尝试点击
            upload_text.click()
            print('点击"上传附件"文本')
            return True
    except Exception as e:
        print(f'方法1失败: {e}')

    # 方法2: 查找包含"附件"的可点击元素
    try:
        elements = page.query_selector_all('span:has-text("附件"), button:has-text("附件"), div:has-text("附件")')
        print(f'找到 {len(elements)} 个包含"附件"的元素')
        for el in elements:
            try:
                text = el.inner_text()
                cls = el.get_attribute('class') or ''
                print(f'  - text="{text}" class="{cls[:50]}"')

                if '上传附件' in text or '附件上传' in text:
                    el.click()
                    print(f'点击: {text}')
                    return True
            except:
                pass
    except Exception as e:
        print(f'方法2失败: {e}')

    # 方法3: 查找附件区域
    try:
        # 查找 class 包含 attach 的元素
        attach_elements = page.query_selector_all('[class*="ttach"], [class*="Attach"]')
        print(f'找到 {len(attach_elements)} 个 class 包含 attach 的元素')
        for el in attach_elements[:5]:
            try:
                cls = el.get_attribute('class') or ''
                tag = el.evaluate('el => el.tagName')
                print(f'  - tag={tag} class="{cls[:50]}"')
            except:
                pass
    except Exception as e:
        print(f'方法3失败: {e}')

    return False


def find_file_input(page):
    """查找文件输入框"""
    print('\n查找文件输入框...')

    # 查找所有文件输入
    file_inputs = page.query_selector_all('input[type="file"]')
    print(f'找到 {len(file_inputs)} 个文件输入框')

    for i, inp in enumerate(file_inputs):
        try:
            accept = inp.get_attribute('accept') or ''
            name = inp.get_attribute('name') or ''
            print(f'  [{i}] accept="{accept}" name="{name}"')

            # 如果 accept 为空或包含 zip，优先使用
            if not accept or 'zip' in accept.lower() or '*' in accept:
                return inp
        except:
            pass

    # 返回第一个
    return file_inputs[0] if file_inputs else None


def upload_file(page, file_path, file_input=None):
    """上传单个文件"""
    print(f'\n上传文件: {os.path.basename(file_path)}')

    if not os.path.exists(file_path):
        print(f'文件不存在: {file_path}')
        return False

    # 如果没有提供 file_input，尝试查找
    if not file_input:
        file_input = find_file_input(page)

    if not file_input:
        print('找不到文件输入框')
        return False

    try:
        # 方式1: 直接设置文件
        file_input.set_input_files(file_path)
        print('文件已设置到输入框')

        # 等待上传完成
        time.sleep(3)

        # 检查是否有确认按钮
        confirm_btns = page.query_selector_all('button:has-text("确定"), button:has-text("确认"), button:has-text("上传")')
        for btn in confirm_btns:
            try:
                if btn.is_visible():
                    btn.click()
                    print('点击确认按钮')
                    time.sleep(2)
                    break
            except:
                pass

        return True

    except Exception as e:
        print(f'上传失败: {e}')
        return False


def main():
    print('=' * 60)
    print('知识库附件自动上传')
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

        # 截图
        page.screenshot(path=os.path.join(RELEASE_DIR, 'before_upload.png'))
        print('截图: before_upload.png')

        # 步骤1: 找到上传入口并点击
        print('\n=== 步骤1: 找到上传入口 ===')

        # 先尝试直接找文件输入框
        file_input = find_file_input(page)

        if not file_input:
            # 如果找不到，尝试点击上传按钮
            find_upload_button(page)
            time.sleep(2)
            file_input = find_file_input(page)

        # 步骤2: 上传文件
        print('\n=== 步骤2: 上传文件 ===')

        if file_input:
            for filename in FILES_TO_UPLOAD:
                filepath = os.path.join(RELEASE_DIR, filename)
                if os.path.exists(filepath):
                    upload_file(page, filepath, file_input)
                    time.sleep(2)
                    # 重新获取文件输入框（可能已刷新）
                    file_input = find_file_input(page)
        else:
            print('找不到文件输入框，尝试其他方法...')

            # 监听文件选择对话框
            print('\n请手动点击上传按钮，选择文件...')

        # 截图
        page.screenshot(path=os.path.join(RELEASE_DIR, 'after_upload.png'))
        print('截图: after_upload.png')

        print('\n浏览器将保持打开 30 秒...')
        time.sleep(30)

        context.close()

    print('\n完成!')


if __name__ == '__main__':
    main()