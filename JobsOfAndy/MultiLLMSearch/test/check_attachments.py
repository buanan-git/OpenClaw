#!/usr/bin/env python3
import os, sys, json
os.environ["SANDBOX_USERNAME"] = "buanan"
os.environ["PYTHONIOENCODING"] = "utf-8"
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.path.insert(0, "D:/OpenClaw/JobsOfAndy/libs/browser/ku-doc-manage/scripts")

from ku_api_client import KuApiClient

client = KuApiClient()
doc_guid = "8L0TRFD48KpGKH"

# 查询文档附件
result = client.query_content(doc_guid)
if result.get("returnCode") == 200:
    content = result.get("result", {})
    # 查找附件信息
    print("文档内容结构:")
    print(json.dumps(content, ensure_ascii=False, indent=2)[:3000])
else:
    print(f"查询失败: {result.get('returnMessage')}")
