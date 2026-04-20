#!/usr/bin/env python3
import os, sys, json
os.environ["SANDBOX_USERNAME"] = "buanan"
os.environ["PYTHONIOENCODING"] = "utf-8"
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.path.insert(0, "D:/OpenClaw/JobsOfAndy/libs/browser/ku-doc-manage/scripts")

from ku_api_client import KuApiClient
client = KuApiClient()

# 查询文档内容
result = client.query_content("8L0TRFD48KpGKH")
if result.get("returnCode") == 200:
    content = result.get("result", {})
    # 打印内容
    print("=== 文档内容 ===")
    if "content" in content:
        print(json.dumps(content["content"], ensure_ascii=False, indent=2)[:5000])
    else:
        print(json.dumps(content, ensure_ascii=False, indent=2)[:5000])
else:
    print(f"查询失败: {result.get('returnMessage')}")
