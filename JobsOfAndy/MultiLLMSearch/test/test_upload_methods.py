#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试多种上传方式"""
import os, sys, requests, time
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

os.environ["SANDBOX_USERNAME"] = "buanan"
os.environ["PYTHONIOENCODING"] = "utf-8"
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.path.insert(0, "D:/OpenClaw/JobsOfAndy/libs/browser/ku-doc-manage/scripts")

from ku_api_client import KuApiClient

client = KuApiClient()
doc_guid = "8L0TRFD48KpGKH"
release_dir = "D:/OpenClaw/JobsOfAndy/MultiLLMSearch/release"

win_file = os.path.join(release_dir, "MultiLLMSearch_v1.0.0_windows.zip")
size_mb = os.path.getsize(win_file) / (1024*1024)

print("=" * 60)
print(f"文件: {size_mb:.1f} MB")
print("=" * 60)

headers = client._get_headers()
if "Content-Type" in headers:
    del headers["Content-Type"]

url = f"{client._get_base_url_for_current_auth()}/ku/openapi/uploadAttachment"

# 方式1: 使用 Session + 重试适配器
print("\n--- 方式1: Session + Retry Adapter ---")
session = requests.Session()
retry = Retry(
    total=5,
    backoff_factor=1,
    status_forcelist=[500, 502, 503, 504]
)
adapter = HTTPAdapter(max_retries=retry)
session.mount("https://", adapter)

try:
    with open(win_file, "rb") as f:
        start = time.time()
        response = session.post(
            url,
            headers=headers,
            data={"docGuid": doc_guid},
            files={"file": ("MultiLLMSearch_v1.0.0_windows.zip", f)},
            timeout=(30, 600)  # connect timeout, read timeout
        )
        elapsed = time.time() - start

    print(f"耗时: {elapsed:.1f} 秒, HTTP: {response.status_code}")
    result = response.json()
    if result.get("returnCode") == 200:
        print(f"✅ 成功! {result['result']['attachId']}")
    else:
        print(f"❌ {result.get('returnMessage')}")
except Exception as e:
    print(f"❌ {e}")

# 方式2: 流式上传
print("\n--- 方式2: 流式上传 (files=file object) ---")
try:
    with open(win_file, "rb") as f:
        start = time.time()
        response = requests.post(
            url,
            headers=headers,
            data={"docGuid": doc_guid},
            files={"file": ("MultiLLMSearch_v1.0.0_windows.zip", f, "application/zip")},
            timeout=(30, 600)
        )
        elapsed = time.time() - start

    print(f"耗时: {elapsed:.1f} 秒, HTTP: {response.status_code}")
    result = response.json()
    if result.get("returnCode") == 200:
        print(f"✅ 成功! {result['result']['attachId']}")
    else:
        print(f"❌ {result.get('returnMessage')}")
except Exception as e:
    print(f"❌ {e}")

# 方式3: 使用 urllib3 直接
print("\n--- 方式3: urllib3 ---")
import urllib3
http = urllib3.PoolManager(timeout=urllib3.Timeout(connect=30, read=600))

try:
    with open(win_file, "rb") as f:
        file_content = f.read()

    # 构建 multipart form data
    boundary = "----WebKitFormBoundary7MA4YWxkTrZu0gW"
    body = f"--{boundary}\r\n"
    body += f'Content-Disposition: form-data; name="docGuid"\r\n\r\n{doc_guid}\r\n'
    body += f"--{boundary}\r\n"
    body += f'Content-Disposition: form-data; name="file"; filename="MultiLLMSearch_v1.0.0_windows.zip"\r\n'
    body += f"Content-Type: application/zip\r\n\r\n"

    body_bytes = body.encode() + file_content + f"\r\n--{boundary}--\r\n".encode()

    headers_multipart = headers.copy()
    headers_multipart["Content-Type"] = f"multipart/form-data; boundary={boundary}"

    start = time.time()
    response = http.request(
        "POST",
        url,
        body=body_bytes,
        headers=headers_multipart
    )
    elapsed = time.time() - start

    print(f"耗时: {elapsed:.1f} 秒, HTTP: {response.status}")
    import json
    result = json.loads(response.data.decode())
    if result.get("returnCode") == 200:
        print(f"✅ 成功! {result['result']['attachId']}")
    else:
        print(f"❌ {result.get('returnMessage')}")
except Exception as e:
    print(f"❌ {e}")
