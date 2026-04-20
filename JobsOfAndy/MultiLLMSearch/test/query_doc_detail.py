#!/usr/bin/env python3
"""查询文档详情，获取附件列表"""
import os, sys, json
os.environ["SANDBOX_USERNAME"] = "buanan"
os.environ["PYTHONIOENCODING"] = "utf-8"
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.path.insert(0, "D:/OpenClaw/JobsOfAndy/libs/browser/ku-doc-manage/scripts")

from ku_api_client import KuApiClient
import requests

client = KuApiClient()
doc_guid = "8L0TRFD48KpGKH"

# 尝试直接调用 API 查询文档详情
print("尝试查询文档详情 API...")

headers = client._get_headers()
base_url = client._get_base_url_for_current_auth()

# 尝试不同的 API 端点
endpoints = [
    f"/ku/openapi/queryDocDetail?docGuid={doc_guid}",
    f"/ku/openapi/queryDocInfo?docGuid={doc_guid}",
    f"/ku/openapi/getDocAttachList?docGuid={doc_guid}",
    f"/ku/openapi/queryAttachmentList?docGuid={doc_guid}",
]

for endpoint in endpoints:
    url = f"{base_url}{endpoint}"
    print(f"\n尝试: {endpoint}")
    try:
        response = requests.get(url, headers=headers, timeout=10)
        result = response.json()
        print(f"  状态: {result.get('returnCode')}")
        if result.get("returnCode") == 200:
            print(f"  结果: {json.dumps(result.get('result', {}), ensure_ascii=False, indent=2)[:500]}")
        else:
            print(f"  消息: {result.get('returnMessage', '')[:50]}")
    except Exception as e:
        print(f"  错误: {str(e)[:50]}")

# 查看知识库文档页面 HTML 中的附件
print("\n" + "=" * 60)
print("检查文档页面...")
print("=" * 60)

# 直接打印文档 URL
print(f"\n请在浏览器中打开以下链接查看附件：")
print(f"https://ku.baidu-int.com/d/{doc_guid}")
print("\n附件应该在页面底部的「附件」区域显示")
