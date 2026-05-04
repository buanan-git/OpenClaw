#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
知识库附件自动上传模块

使用方法：
    from upload_to_ku import upload_attachments_to_ku

    upload_attachments_to_ku(
        doc_url='https://ku.baidu-int.com/d/xxx',
        files=['file1.zip', 'file2.zip'],
        chrome_data_dir='./chrome_data'
    )

流程：
1. 点击编辑按钮进入编辑状态
2. 定位光标到目标位置
3. 点击工具栏回形针图标（插入附件）
4. 选择文件并上传
5. 点击更新按钮完成
"""

import os
import sys
import time

os.environ['PYTHONIOENCODING'] = 'utf-8'

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout


def log(msg):
    """日志输出"""
    print(msg, flush=True)


def click_edit_button(page):
    """点击编辑按钮"""
    log('点击编辑按钮...')

    edit_selectors = [
        'button:has-text("编辑")',
        'button[title="编辑"]',
    ]

    for sel in edit_selectors:
        try:
            btn = page.query_selector(sel)
            if btn:
                btn.click()
                time.sleep(2)
                log('已进入编辑模式')
                return True
        except:
            pass

    log('未找到编辑按钮')
    return False


def position_cursor(page):
    """定位光标到编辑区域"""
    log('定位光标...')

    editable_selectors = [
        '[contenteditable="true"]',
        '.ProseMirror',
        '.ql-editor',
    ]

    for sel in editable_selectors:
        try:
            editor = page.query_selector(sel)
            if editor:
                editor.click()
                page.keyboard.press('End')
                page.keyboard.press('Enter')
                time.sleep(1)
                log('光标已定位')
                return True
        except:
            pass

    return False


def click_attachment_button(page):
    """点击工具栏附件按钮"""
    log('点击附件按钮...')

    # 附件按钮的选择器
    attach_selectors = [
        'button.mp-toolbar-att',
        '.mp-toolbar-att',
        'button[class*="toolbar-att"]',
        'button.mp-toolbar-icon-v2.mp-toolbar-att',
    ]

    for sel in attach_selectors:
        try:
            btn = page.query_selector(sel)
            if btn:
                btn.click()
                time.sleep(2)
                log('已点击附件按钮')
                return True
        except:
            pass

    log('未找到附件按钮')
    return False


def upload_files(page, files, base_dir=None):
    """上传文件"""
    log(f'上传 {len(files)} 个文件...')

    if base_dir is None:
        base_dir = os.getcwd()

    # 查找文件输入框
    file_inputs = page.query_selector_all('input[type="file"]')
    log(f'找到 {len(file_inputs)} 个文件输入框')

    # 优先选择 accept="" 的通用输入框
    target_input = None
    for inp in file_inputs:
        try:
            accept = inp.get_attribute('accept') or ''
            if not accept or accept == '*/*':
                target_input = inp
                break
        except:
            pass

    if not target_input and file_inputs:
        target_input = file_inputs[-1]

    if not target_input:
        log('没有可用的文件输入框')
        return False

    # 上传每个文件
    for filename in files:
        filepath = filename if os.path.isabs(filename) else os.path.join(base_dir, filename)
        if not os.path.exists(filepath):
            log(f'文件不存在: {filepath}')
            continue

        log(f'上传: {os.path.basename(filename)}')
        try:
            target_input.set_input_files(filepath)
            log('文件已选择，等待上传...')
            time.sleep(5)

            # 检查确认按钮
            for sel in ['button:has-text("确定")', 'button:has-text("确认")']:
                try:
                    btn = page.query_selector(sel)
                    if btn and btn.is_visible():
                        btn.click()
                        time.sleep(2)
                        break
                except:
                    pass

            # 刷新文件输入框引用
            file_inputs = page.query_selector_all('input[type="file"]')
            for inp in file_inputs:
                try:
                    accept = inp.get_attribute('accept') or ''
                    if not accept:
                        target_input = inp
                        break
                except:
                    pass

        except Exception as e:
            log(f'上传失败: {e}')

    return True


def click_update_button(page):
    """点击更新按钮"""
    log('点击更新按钮...')

    update_selectors = [
        'button:has-text("更新")',
        'button:has-text("发布")',
        'button:has-text("保存")',
    ]

    for sel in update_selectors:
        try:
            btn = page.query_selector(sel)
            if btn:
                btn.click()
                time.sleep(3)
                log('已更新文档')
                return True
        except:
            pass

    return False


def upload_attachments_to_ku(doc_url, files, chrome_data_dir=None, base_dir=None, headless=False):
    """
    上传附件到知识库文档

    Args:
        doc_url: 文档URL
        files: 文件列表（文件名或完整路径）
        chrome_data_dir: Chrome数据目录（用于保持登录态）
        base_dir: 文件基础目录（如果files是相对路径）
        headless: 是否使用无头模式

    Returns:
        bool: 是否成功
    """
    if chrome_data_dir is None:
        chrome_data_dir = os.path.join(os.getcwd(), 'chrome_data_upload')

    if base_dir is None:
        base_dir = os.getcwd()

    log('=' * 50)
    log('知识库附件上传')
    log(f'文档: {doc_url}')
    log(f'文件数: {len(files)}')

    os.makedirs(chrome_data_dir, exist_ok=True)

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=chrome_data_dir,
            headless=headless,
            channel='chrome',
            args=['--disable-blink-features=AutomationControlled'],
            ignore_default_args=['--enable-automation'],
            viewport={'width': 1400, 'height': 900}
        )

        page = context.pages[0] if context.pages else context.new_page()

        log(f'导航到文档...')
        page.goto(doc_url, wait_until='load', timeout=60000)

        # 等待登录
        for i in range(60):
            if 'ku.baidu-int.com' in page.url and 'uuap' not in page.url.lower():
                break
            time.sleep(1)

        time.sleep(3)
        log(f'页面: {page.title()}')

        # 执行上传流程
        success = True

        if not click_edit_button(page):
            log('警告: 未找到编辑按钮')

        position_cursor(page)

        if not click_attachment_button(page):
            log('错误: 未找到附件按钮')
            success = False

        if success:
            upload_files(page, files, base_dir)
            click_update_button(page)

        context.close()

    log('=' * 50)
    log('完成!')
    return success


# 命令行入口
if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='上传附件到知识库')
    parser.add_argument('doc_url', help='文档URL')
    parser.add_argument('files', nargs='+', help='要上传的文件')
    parser.add_argument('--chrome-data', help='Chrome数据目录')
    parser.add_argument('--base-dir', help='文件基础目录')
    parser.add_argument('--headless', action='store_true', help='无头模式')

    args = parser.parse_args()

    upload_attachments_to_ku(
        doc_url=args.doc_url,
        files=args.files,
        chrome_data_dir=args.chrome_data,
        base_dir=args.base_dir,
        headless=args.headless
    )