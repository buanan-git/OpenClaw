#!/usr/bin/env python3
"""打印完整页面内容"""
import os, sys, json
os.environ["SANDBOX_USERNAME"] = "buanan"
os.environ["PYTHONIOENCODING"] = "utf-8"
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.path.insert(0, "D:/OpenClaw/JobsOfAndy/libs/browser/ku-doc-manage/scripts")

from ku_api_client import KuApiClient

client = KuApiClient()
doc_guid = "8L0TRFD48KpGKH"

result = client.query_content(doc_guid)

if result.get("returnCode") == 200:
    content = result.get("result", {})
    doc_content = content.get("content", [])

    print("=" * 60)
    print("完整页面内容")
    print("=" * 60)
    print(f"\n文档ID: {doc_guid}")
    print(f"内容块数量: {len(doc_content)}")
    print(f"页面URL: https://ku.baidu-int.com/d/{doc_guid}")
    print()

    for i, block in enumerate(doc_content):
        block_type = block.get("type", "unknown")
        block_id = block.get("blockId", "")[:20]
        children = block.get("children", [])
        level = block.get("level", "")

        text = ""
        if children and isinstance(children, list):
            for c in children:
                if isinstance(c, dict) and "text" in c:
                    text = c["text"]
                    break

        prefix = f"[{block_type}]"
        if level:
            prefix += f" H{level}"

        print(f"{i:2}. {prefix} {text[:60]}")
else:
    print(f"查询失败: {result}")
