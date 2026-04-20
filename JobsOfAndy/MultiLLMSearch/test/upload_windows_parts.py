#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""上传 Windows 分卷"""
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

parts = [
    "MultiLLMSearch_v1.0.0_windows.z01",
    "MultiLLMSearch_v1.0.0_windows.z02",
    "MultiLLMSearch_v1.0.0_windows.z03",
    "MultiLLMSearch_v1.0.0_windows.z04",
]

print("=" * 60)
print("上传 Windows 分卷")
print("=" * 60)

for part in parts:
    part_path = os.path.join(release_dir, part)
    size_mb = os.path.getsize(part_path) / (1024*1024)
    print(f"\n上传 {part} ({size_mb:.1f} MB)...")

    headers = client._get_headers()
    if "Content-Type" in headers: del headers["Content-Type"]
    url = f"{client._get_base_url_for_current_auth()}/ku/openapi/uploadAttachment"

    with open(part_path, "rb") as f:
        file_content = f.read()

    for attempt in range(5):
        if attempt > 0:
            print(f"  重试 {attempt + 1}...")
            time.sleep(10)

        try:
            response = requests.post(
                url, headers=headers,
                data={"docGuid": doc_guid},
                files={"file": (part, file_content)},
                timeout=300
            )
            result = response.json()
            if result.get("returnCode") == 200:
                print(f"  ✅ 成功! {result['result']['attachId']}")
                break
            else:
                print(f"  ❌ {result.get('returnMessage', '')[:50]}")
        except Exception as e:
            print(f"  ❌ {str(e)[:50]}")

print("\n" + "=" * 60)
print("完成!")
