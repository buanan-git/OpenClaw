#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
自动上传附件到知识库 - 简化版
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

log('=' * 50)
log('知识库附件自动上传')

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

    # 查找文件输入框
    log('\n查找文件输入框...')
    file_inputs = page.query_selector_all('input[type="file"]')
    log(f'找到 {len(file_inputs)} 个文件输入框')

    for i, inp in enumerate(file_inputs):
        try:
            accept = inp.get_attribute('accept') or ''
            log(f'  [{i}] accept="{accept}"')
        except:
            pass

    # 查找"上传附件"按钮
    log('\n查找上传按钮...')
    upload_btns = page.locator('text=上传附件').all()
    log(f'找到 {len(upload_btns)} 个"上传附件"文本')

    # 查找附件区域
    log('\n查找附件区域...')
    attach_sections = page.locator('text=附件').all()
    log(f'找到 {len(attach_sections)} 个包含"附件"的元素')

    # 尝试点击附件区域
    for section in attach_sections:
        try:
            text = section.inner_text()
            if '上传附件' in text:
                log(f'点击: {text}')
                section.click()
                time.sleep(2)
                break
        except:
            pass

    # 检查是否有新的文件输入框
    file_inputs = page.query_selector_all('input[type="file"]')
    log(f'点击后找到 {len(file_inputs)} 个文件输入框')

    # 尝试上传第一个文件
    if file_inputs:
        first_file = os.path.join(RELEASE_DIR, FILES[0])
        if os.path.exists(first_file):
            log(f'\n尝试上传: {FILES[0]}')
            try:
                file_inputs[0].set_input_files(first_file)
                log('文件已设置!')
                time.sleep(5)
            except Exception as e:
                log(f'上传失败: {e}')

    # 截图
    page.screenshot(path=os.path.join(RELEASE_DIR, 'auto_upload_result.png'))
    log('截图: auto_upload_result.png')

    log('\n保持浏览器打开 20 秒...')
    time.sleep(20)

    context.close()

log('完成!')