#!/usr/bin/env python3
import asyncio
import sys
import os

sys.path.insert(0, 'release/MultiLLMSearch_v1.0.0_windows/_internal/scripts')

async def fetch_doc():
    from playwright.async_api import async_playwright

    print('[浏览器] 连接到端口 9293...')
    pw = await async_playwright().start()

    try:
        browser = await pw.chromium.connect_over_cdp('http://127.0.0.1:9293')
        print('[浏览器] 连接成功!')

        contexts = browser.contexts
        page = None

        # 查找已打开的目标页面
        for ctx in contexts:
            for p in ctx.pages:
                if 'onetool' in p.url and 'skills' in p.url:
                    page = p
                    break
            if page:
                break

        if not page:
            if contexts:
                page = await contexts[0].new_page()
            else:
                ctx = await browser.new_context()
                page = await ctx.new_page()
            await page.goto('https://console.cloud.baidu-int.com/onetool/skills/154', timeout=60000)
            await asyncio.sleep(5)

        print(f'[浏览器] 当前URL: {page.url}')

        # 点击展开"内容大纲"区域
        print('[浏览器] 尝试展开内容大纲...')

        # 滚动到页面底部获取更多内容
        await page.evaluate('() => window.scrollTo(0, document.body.scrollHeight)')
        await asyncio.sleep(2)

        # 点击各个API展开按钮
        expand_selectors = [
            'text=create_doc',
            'text=editor_doc',
            'text=upload_attachment',
            'text=query_content',
            '.ant-collapse-header',
            '[class*="collapse"]',
        ]

        for sel in expand_selectors:
            try:
                elements = await page.locator(sel).all()
                for el in elements:
                    try:
                        await el.click(timeout=1000)
                        print(f'[浏览器] 点击了: {sel}')
                        await asyncio.sleep(0.5)
                    except:
                        pass
            except:
                pass

        await asyncio.sleep(3)

        # 获取页面文本
        text = await page.evaluate('() => document.body.innerText')

        os.makedirs('browser_debug/kb', exist_ok=True)

        with open('browser_debug/kb/api_doc_text.txt', 'w', encoding='utf-8') as f:
            f.write(text)
        print('=== 文本已保存: browser_debug/kb/api_doc_text.txt ===')

        # 截图
        await page.screenshot(path='browser_debug/kb/api_doc_screenshot.png', full_page=True)
        print('=== 截图已保存 ===')

        # 保存完整HTML
        html = await page.content()
        with open('browser_debug/kb/api_doc.html', 'w', encoding='utf-8') as f:
            f.write(html)
        print('=== HTML已保存 ===')

    except Exception as e:
        print(f'[错误] {e}')
        import traceback
        traceback.print_exc()
    finally:
        await pw.stop()

asyncio.run(fetch_doc())