"""CDP probe: dump Gemini page DOM structure to understand real input element."""
import asyncio
from playwright.async_api import async_playwright

CDP_URL = "http://127.0.0.1:9248"

JS = r"""
() => {
  const out = {
    url: location.href,
    title: document.title,
    candidates: [],
    richTextarea: null,
    contentEditables: [],
    textareas: [],
    sendButtons: [],
  };

  // rich-textarea 自定义组件
  const rt = document.querySelector('rich-textarea');
  if (rt) {
    out.richTextarea = {
      outerHTML_head: rt.outerHTML.slice(0, 400),
      childrenTagNames: [...rt.children].map(c => c.tagName),
      innerContentEditable: !!rt.querySelector('[contenteditable="true"]'),
      innerTextarea: !!rt.querySelector('textarea'),
    };
  }

  // 所有 contenteditable
  document.querySelectorAll('[contenteditable="true"]').forEach((el, i) => {
    const r = el.getBoundingClientRect();
    out.contentEditables.push({
      idx: i,
      tag: el.tagName,
      cls: el.className.toString().slice(0, 120),
      id: el.id,
      ariaLabel: el.getAttribute('aria-label'),
      placeholder: el.getAttribute('placeholder') || el.getAttribute('data-placeholder'),
      role: el.getAttribute('role'),
      rect: {x: r.x|0, y: r.y|0, w: r.width|0, h: r.height|0},
      visible: r.width > 0 && r.height > 0,
      parentTag: el.parentElement?.tagName,
      parentCls: (el.parentElement?.className||'').toString().slice(0, 80),
    });
  });

  // 所有 textarea
  document.querySelectorAll('textarea').forEach((el, i) => {
    const r = el.getBoundingClientRect();
    out.textareas.push({
      idx: i,
      cls: el.className.toString().slice(0, 120),
      ariaLabel: el.getAttribute('aria-label'),
      placeholder: el.placeholder,
      rect: {x: r.x|0, y: r.y|0, w: r.width|0, h: r.height|0},
      visible: r.width > 0 && r.height > 0,
      parentTag: el.parentElement?.tagName,
    });
  });

  // 发送按钮候选
  const sbSel = [
    'button[aria-label*="Send"]',
    'button[aria-label*="send"]',
    'button[aria-label*="发送"]',
    'button[aria-label*="Submit"]',
    'button[mattooltip*="Send"]',
    'button[mattooltip*="送"]',
    'button[type="submit"]',
  ];
  sbSel.forEach(sel => {
    document.querySelectorAll(sel).forEach(el => {
      const r = el.getBoundingClientRect();
      out.sendButtons.push({
        selector: sel,
        tag: el.tagName,
        ariaLabel: el.getAttribute('aria-label'),
        matTooltip: el.getAttribute('mattooltip'),
        disabled: el.disabled || el.getAttribute('aria-disabled') === 'true',
        cls: el.className.toString().slice(0, 120),
        rect: {x: r.x|0, y: r.y|0, w: r.width|0, h: r.height|0},
        visible: r.width > 0 && r.height > 0,
      });
    });
  });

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
            print("[ERR] no gemini page")
            return
        print(f"[ok] page: {page.url}")
        data = await page.evaluate(JS)
        import json
        print(json.dumps(data, indent=2, ensure_ascii=False))

if __name__ == '__main__':
    asyncio.run(main())
