#!/usr/bin/env python3
"""重新上传附件并检查返回结果"""
import os, sys, json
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
print("重新上传附件")
print("=" * 60)

# 测试上传一个小文件，打印完整返回结果
test_file = os.path.join(release_dir, "merge_splits.bat")

print(f"\n上传 {os.path.basename(test_file)}...")
print(f"doc_guid: {doc_guid}")

result = client.upload_attachment(doc_guid, test_file)

print("\n完整返回结果:")
print(json.dumps(result, ensure_ascii=False, indent=2))

# 检查返回的 docGuid 是否正确
if result.get("returnCode") == 200:
    returned_doc_guid = result.get("result", {}).get("docGuid", "")
    print(f"\n返回的 docGuid: {returned_doc_guid}")
    print(f"传入的 docGuid: {doc_guid}")
    print(f"匹配: {returned_doc_guid == doc_guid}")
