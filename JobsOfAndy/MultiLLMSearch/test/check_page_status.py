#!/usr/bin/env python3
"""检查页面状态和附件"""
import os, sys, json
os.environ["SANDBOX_USERNAME"] = "buanan"
os.environ["PYTHONIOENCODING"] = "utf-8"
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.path.insert(0, "D:/OpenClaw/JobsOfAndy/libs/browser/ku-doc-manage/scripts")

from ku_api_client import KuApiClient

client = KuApiClient()
doc_guid = "8L0TRFD48KpGKH"

print("=" * 60)
print("检查页面状态")
print("=" * 60)

result = client.query_content(doc_guid)

print(f"\nreturnCode: {result.get('returnCode')}")
print(f"returnMessage: {result.get('returnMessage')}")

if result.get("returnCode") == 200:
    content = result.get("result", {})
    doc_content = content.get("content", [])

    print(f"\n内容块数量: {len(doc_content)}")

    # 检查标题块
    has_title = False
    for block in doc_content:
        if block.get("type") == "title":
            has_title = True
            print(f"\n标题块:")
            print(json.dumps(block, ensure_ascii=False, indent=2)[:500])

    if not has_title:
        print("\n⚠️ 缺少标题块! 这可能导致页面加载失败")

    # 打印前 10 个块
    print("\n前 10 个内容块:")
    for i, block in enumerate(doc_content[:10]):
        block_type = block.get("type", "unknown")
        children = block.get("children", [])
        text = ""
        if children and isinstance(children, list):
            for c in children:
                if isinstance(c, dict) and "text" in c:
                    text = c["text"][:30]
                    break
        print(f"  {i}. [{block_type}] {text}")
else:
    print("\n❌ 查询失败")
    print(json.dumps(result, ensure_ascii=False, indent=2))
