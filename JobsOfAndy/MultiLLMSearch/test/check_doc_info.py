#!/usr/bin/env python3
"""检查 docInfo 字段"""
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

    print("=" * 60)
    print("docInfo 字段内容")
    print("=" * 60)

    doc_info = content.get("docInfo", {})
    print(json.dumps(doc_info, ensure_ascii=False, indent=2))
