#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""重新测试大文件上传"""
import os, sys, requests, time

os.environ["SANDBOX_USERNAME"] = "buanan"
os.environ["PYTHONIOENCODING"] = "utf-8"
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.path.insert(0, "D:/OpenClaw/JobsOfAndy/libs/browser/ku-doc-manage/scripts")

from ku_api_client import KuApiClient

client = KuApiClient()
doc_guid = "8L0TRFD48KpGKH"
release_dir = "D:/OpenClaw/JobsOfAndy/MultiLLMSearch/release"

print("=" * 60)
print("重新测试大文件上传")
print("=" * 60)

# 测试完整 Windows zip (50MB)
win_file = os.path.join(release_dir, "MultiLLMSearch_v1.0.0_windows.zip")
size_mb = os.path.getsize(win_file) / (1024*1024)
print(f"\n文件: MultiLLMSearch_v1.0.0_windows.zip ({size_mb:.1f} MB)")

# 准备请求
headers = client._get_headers()
if "Content-Type" in headers:
    del headers["Content-Type"]

url = f"{client._get_base_url_for_current_auth()}/ku/openapi/uploadAttachment"

# 读取文件
print("读取文件...")
with open(win_file, "rb") as f:
    file_content = f.read()

filename = "MultiLLMSearch_v1.0.0_windows.zip"
files_param = {"file": (filename, file_content)}
form_data = {"docGuid": doc_guid}

print(f"文件大小: {len(file_content) / (1024*1024):.1f} MB")
print(f"URL: {url}")
print(f"\n开始上传...")

# 尝试多种方式
print("\n--- 方式1: 直接上传 (timeout=600) ---")
try:
    start = time.time()
    response = requests.post(
        url,
        headers=headers,
        data=form_data,
        files=files_param,
        timeout=600
    )
    elapsed = time.time() - start
    print(f"耗时: {elapsed:.1f} 秒")
    print(f"HTTP 状态码: {response.status_code}")

    result = response.json()
    print(f"returnCode: {result.get('returnCode')}")
    print(f"returnMessage: {result.get('returnMessage')}")

    if result.get("returnCode") == 200:
        print(f"\n✅ 成功! attachId: {result['result']['attachId']}")
    else:
        print(f"\n❌ 失败")
except requests.exceptions.Timeout as e:
    print(f"❌ 超时: {e}")
except requests.exceptions.ConnectionError as e:
    print(f"❌ 连接错误: {e}")
except Exception as e:
    print(f"❌ 异常: {e}")
