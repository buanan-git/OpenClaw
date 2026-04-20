#!/usr/bin/env python3
"""测试附件上传并详细检查返回"""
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
print("测试附件上传 API")
print("=" * 60)

# 上传一个小测试文件
import tempfile
with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="utf-8") as f:
    f.write("Test attachment for MultiLLMSearch v1.0.0")
    test_file = f.name

print(f"\n上传测试文件...")
print(f"doc_guid: {doc_guid}")

result = client.upload_attachment(doc_guid, test_file)

print(f"\n上传结果:")
print(json.dumps(result, ensure_ascii=False, indent=2))

# 检查关键字段
if result.get("returnCode") == 200:
    r = result.get("result", {})
    print(f"\n关键字段检查:")
    print(f"  docGuid: {r.get('docGuid')}")
    print(f"  attachId: {r.get('attachId')}")
    print(f"  name: {r.get('name')}")
    print(f"  size: {r.get('size')}")
    print(f"  extension: {r.get('extension')}")

    # 检查 docGuid 是否匹配
    if r.get('docGuid') == doc_guid:
        print(f"\n✅ docGuid 匹配")
    else:
        print(f"\n❌ docGuid 不匹配!")
        print(f"  传入: {doc_guid}")
        print(f"  返回: {r.get('docGuid')}")

import os
os.unlink(test_file)

# 尝试上传 Windows zip 并检查
print("\n" + "=" * 60)
print("上传 Windows zip 并检查")
print("=" * 60)

win_file = os.path.join(release_dir, "MultiLLMSearch_v1.0.0_windows.zip")
print(f"\n文件: {os.path.basename(win_file)}")
print(f"大小: {os.path.getsize(win_file) / (1024*1024):.1f} MB")

result = client.upload_attachment(doc_guid, win_file)

print(f"\n上传结果:")
if result.get("returnCode") == 200:
    r = result.get("result", {})
    print(f"  ✅ 成功")
    print(f"  docGuid: {r.get('docGuid')}")
    print(f"  attachId: {r.get('attachId')}")
    print(f"  name: {r.get('name')}")
    print(f"  size: {r.get('size', 0) / (1024*1024):.1f} MB")
else:
    print(f"  ❌ 失败: {result.get('returnMessage')}")
