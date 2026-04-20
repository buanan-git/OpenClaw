#!/usr/bin/env python3
"""创建新文档测试附件上传"""
import os, sys, json
os.environ["SANDBOX_USERNAME"] = "buanan"
os.environ["PYTHONIOENCODING"] = "utf-8"
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.path.insert(0, "D:/OpenClaw/JobsOfAndy/libs/browser/ku-doc-manage/scripts")

from ku_api_client import KuApiClient
import tempfile

client = KuApiClient()

# 创建测试文档
print("=" * 60)
print("创建测试文档")
print("=" * 60)

result = client.create_doc(
    repository_guid="OozD3966YF",
    creator_username="buanan",
    title="附件上传测试",
    content="这是一个测试文档，用于验证附件上传功能。"
)

if result.get("returnCode") == 200:
    doc_guid = result.get("result", {}).get("docGuid", "")
    print(f"\n✅ 文档创建成功")
    print(f"docGuid: {doc_guid}")
    print(f"URL: https://ku.baidu-int.com/d/{doc_guid}")

    # 上传测试附件
    print("\n" + "=" * 60)
    print("上传测试附件")
    print("=" * 60)

    # 创建测试文件
    with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="utf-8") as f:
        f.write("Test attachment content")
        test_file = f.name

    result = client.upload_attachment(doc_guid, test_file)

    if result.get("returnCode") == 200:
        print(f"\n✅ 附件上传成功")
        print(f"attachId: {result.get('result', {}).get('attachId')}")

        print(f"\n请在浏览器中打开以下链接验证：")
        print(f"https://ku.baidu-int.com/d/{doc_guid}")
    else:
        print(f"\n❌ 附件上传失败: {result.get('returnMessage')}")

    import os
    os.unlink(test_file)
else:
    print(f"\n❌ 文档创建失败: {result.get('returnMessage')}")
    print(json.dumps(result, ensure_ascii=False, indent=2))
