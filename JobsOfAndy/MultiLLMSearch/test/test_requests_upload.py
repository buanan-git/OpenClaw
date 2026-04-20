#!/usr/bin/env python3
"""使用 requests 方式上传附件测试"""
import os, sys, json
import requests

os.environ["SANDBOX_USERNAME"] = "buanan"
os.environ["PYTHONIOENCODING"] = "utf-8"
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.path.insert(0, "D:/OpenClaw/JobsOfAndy/libs/browser/ku-doc-manage/scripts")

from ku_api_client import KuApiClient
import tempfile

client = KuApiClient()
doc_guid = "qfG3DLoXfC6HGL"  # 之前创建的测试文档

print("=" * 60)
print("使用 requests 方式上传附件")
print("=" * 60)

# 获取认证信息
headers = client._get_headers()
# 移除 Content-Type，让 requests 自动设置
if "Content-Type" in headers:
    del headers["Content-Type"]

base_url = client._get_base_url_for_current_auth()
url = f"{base_url}/ku/openapi/uploadAttachment"

print(f"\nURL: {url}")
print(f"认证方式: {client.current_auth_method}")
print(f"docGuid: {doc_guid}")

# 创建测试文件
with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="utf-8") as f:
    f.write("Test attachment via requests library")
    test_file = f.name

print(f"\n测试文件: {test_file}")

# 使用 requests 上传
with open(test_file, "rb") as f:
    file_content = f.read()

files = {"file": ("test_requests.txt", file_content, "text/plain")}
data = {"docGuid": doc_guid}

print("\n发送请求...")
try:
    response = requests.post(
        url,
        headers=headers,
        data=data,
        files=files,
        timeout=60
    )

    print(f"HTTP 状态码: {response.status_code}")
    print(f"响应头 Content-Type: {response.headers.get('Content-Type')}")

    result = response.json()
    print(f"\n响应内容:")
    print(json.dumps(result, ensure_ascii=False, indent=2))

    if result.get("returnCode") == 200:
        print(f"\n✅ 上传成功")
        print(f"attachId: {result.get('result', {}).get('attachId')}")
    else:
        print(f"\n❌ 上传失败: {result.get('returnMessage')}")

except Exception as e:
    print(f"\n❌ 异常: {e}")

import os
os.unlink(test_file)

print(f"\n请在浏览器中验证: https://ku.baidu-int.com/d/{doc_guid}")
