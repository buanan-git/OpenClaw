#!/usr/bin/env python3
"""上传附件后调用编辑 API 刷新"""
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
doc_guid = "qfG3DLoXfC6HGL"

print("=" * 60)
print("上传附件 + 刷新文档")
print("=" * 60)

# 先上传附件
with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="utf-8") as f:
    f.write("Test with refresh")
    test_file = f.name

print("\n1. 上传附件...")
result = client.upload_attachment(doc_guid, test_file)

if result.get("returnCode") == 200:
    attach_id = result.get("result", {}).get("attachId", "")
    print(f"   ✅ 上传成功: {attach_id}")
else:
    print(f"   ❌ 上传失败: {result.get('returnMessage')}")

import os
os.unlink(test_file)

# 尝试调用编辑 API 刷新文档（空操作，只是触发发布）
print("\n2. 刷新文档...")

# 查询当前内容
content_result = client.query_content(doc_guid)
if content_result.get("returnCode") == 200:
    content = content_result.get("result", {}).get("content", [])

    # 添加一个空段落（触发更新）
    elements = [{"type": "paragraph", "children": [{"text": ""}]}]

    result = client.editor_ku_page(
        doc_guid=doc_guid,
        editor_username="buanan",
        operations=[{
            "mode": "append",
            "withNewCard": True,
            "json": elements
        }],
        publish=True
    )

    if result.get("returnCode") == 200:
        print(f"   ✅ 刷新成功")
    else:
        print(f"   ❌ 刷新失败: {result.get('returnMessage')}")

print(f"\n验证: https://ku.baidu-int.com/d/{doc_guid}")
