#!/usr/bin/env python3
import os, sys, requests
os.environ["SANDBOX_USERNAME"] = "buanan"
os.environ["PYTHONIOENCODING"] = "utf-8"
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.path.insert(0, "D:/OpenClaw/JobsOfAndy/libs/browser/ku-doc-manage/scripts")

from ku_api_client import KuApiClient
client = KuApiClient()
doc_guid = "8L0TRFD48KpGKH"
release_dir = "D:/OpenClaw/JobsOfAndy/MultiLLMSearch/release"

print("=== 精确限制测试 ===\n")

for size in [17, 18]:
    filename = f"test_{size}mb.bin"
    filepath = os.path.join(release_dir, filename)
    print(f"测试 {size}MB...")

    headers = client._get_headers()
    if "Content-Type" in headers: del headers["Content-Type"]
    url = f"{client._get_base_url_for_current_auth()}/ku/openapi/uploadAttachment"

    with open(filepath, "rb") as f:
        file_content = f.read()

    try:
        response = requests.post(url, headers=headers, data={"docGuid": doc_guid},
            files={"file": (filename, file_content)}, timeout=120)
        result = response.json()
        if result.get("returnCode") == 200:
            print(f"  成功!")
        else:
            print(f"  失败: {result.get('returnMessage', '')[:50]}")
    except Exception as e:
        print(f"  失败: {str(e)[:50]}")
    print()
