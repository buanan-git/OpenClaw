"""Quick probe: check Gemini response state + input current value."""
import asyncio
import sys
from playwright.async_api import async_playwright

PORT = sys.argv[1] if len(sys.argv) > 1 else "9289"
CDP_URL = f"http://127.0.0.1:{PORT}"

JS = r"""
() => {
  const out = {url: location.href};
  const ql = document.querySelector('rich-textarea div.ql-editor[contenteditable="true"]');
  out.inputText = ql ? (ql.textContent || '').slice(0, 150) : '(no ql-editor)';
  out.inputLen = ql ? (ql.textContent || '').length : 0;

  // 回复消息
  const msgs = document.querySelectorAll('message-content, [class*="response-content"], [data-test-id*="response"], model-response');
  out.messageCount = msgs.length;
  out.latestMessage = msgs.length ? (msgs[msgs.length-1].textContent || '').slice(0, 300) : '';

  // generating 状态
  const loaders = document.querySelectorAll('[class*="loading"], [class*="spinner"], mat-spinner, [class*="generating"]');
  out.loaderCount = loaders.length;
  out.loaderVisible = [...loaders].filter(e => {
    const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  }).length;

  // 复制按钮
  const copyBtns = document.querySelectorAll('button[aria-label*="Copy" i], button[mattooltip*="Copy" i], button[mattooltip*="复制"]');
  out.copyBtnCount = copyBtns.length;
  out.copyBtnVisible = [...copyBtns].filter(e => {
    const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  }).length;

  return out;
}
"""

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_URL)
        ctx = browser.contexts[0]
        page = None
        for pg in ctx.pages:
            if 'gemini.google.com' in pg.url:
                page = pg
                break
        if not page:
            print("no gemini page"); return
        data = await page.evaluate(JS)
        import json
        print(json.dumps(data, indent=2, ensure_ascii=False))

asyncio.run(main())
