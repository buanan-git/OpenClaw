#!/usr/bin/env python3
"""重新上传所有发布文件"""
import os, sys, json, time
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
print("重新上传发布文件")
print("=" * 60)

files_to_upload = [
    ("MultiLLMSearch_v1.0.0_windows.zip", "Windows 完整包"),
    ("MultiLLMSearch_v1.0.0_linux.zip", "Linux 完整包"),
    ("merge_splits.bat", "Windows 合并脚本"),
    ("merge_splits.sh", "Linux 合并脚本"),
]

results = []

for filename, desc in files_to_upload:
    filepath = os.path.join(release_dir, filename)
    if not os.path.exists(filepath):
        print(f"\n[跳过] {desc}: 文件不存在")
        continue

    size_mb = os.path.getsize(filepath) / (1024*1024)
    print(f"\n上传 {desc} ({size_mb:.1f} MB)...")

    # 重试 3 次
    for attempt in range(3):
        if attempt > 0:
            print(f"  重试 {attempt + 1}...")
            time.sleep(5)

        result = client.upload_attachment(doc_guid, filepath)

        if result.get("returnCode") == 200:
            attach_id = result.get("result", {}).get("attachId", "")
            print(f"  ✅ 成功! attachId: {attach_id}")
            results.append((desc, attach_id, "成功"))
            break
        else:
            msg = result.get("returnMessage", "")[:50]
            print(f"  ❌ 失败: {msg}")
            if attempt == 2:
                results.append((desc, None, f"失败: {msg}"))

# 汇总
print("\n" + "=" * 60)
print("上传结果:")
for desc, attach_id, status in results:
    if attach_id:
        print(f"  ✅ {desc}: {attach_id[:20]}...")
    else:
        print(f"  ❌ {desc}: {status}")
print("=" * 60)

print(f"\n请在浏览器中查看附件: https://ku.baidu-int.com/d/{doc_guid}")
