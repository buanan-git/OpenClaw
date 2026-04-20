#!/usr/bin/env python3
import os, sys, json
os.environ["SANDBOX_USERNAME"] = "buanan"
os.environ["PYTHONIOENCODING"] = "utf-8"
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.path.insert(0, "D:/OpenClaw/JobsOfAndy/libs/browser/ku-doc-manage/scripts")

from ku_api_client import KuApiClient

client = KuApiClient()
doc_guid = "8L0TRFD48KpGKH"

# 查询文档完整内容
print("=" * 60)
print("查询文档内容")
print("=" * 60)

result = client.query_content(doc_guid)
if result.get("returnCode") == 200:
    content = result.get("result", {})

    # 打印完整内容
    print("\n--- 文档结构 ---")
    doc_content = content.get("content", [])

    for i, block in enumerate(doc_content[:30]):  # 前30个块
        block_type = block.get("type", "unknown")
        block_id = block.get("blockId", "")[:20]
        children = block.get("children", [])

        text_preview = ""
        if children and isinstance(children, list):
            for c in children:
                if isinstance(c, dict) and "text" in c:
                    text_preview = c["text"][:50]
                    break

        print(f"{i:2}. [{block_type:12}] {text_preview}")

    if len(doc_content) > 30:
        print(f"... 还有 {len(doc_content) - 30} 个块")

    # 查找附件信息
    print("\n--- 查找附件 ---")
    attachments_found = False

    # 检查是否有附件相关字段
    for key in content.keys():
        if "attach" in key.lower() or "file" in key.lower():
            print(f"发现字段: {key}")
            print(json.dumps(content[key], ensure_ascii=False, indent=2)[:500])
            attachments_found = True

    # 检查 blocks 中是否有附件类型
    for block in doc_content:
        block_type = block.get("type", "")
        if "attach" in block_type.lower() or "file" in block_type.lower():
            print(f"发现附件块: {block_type}")
            print(json.dumps(block, ensure_ascii=False, indent=2)[:500])
            attachments_found = True

    if not attachments_found:
        print("⚠️ 未在文档内容中找到附件信息")
        print("\n可能的原因：")
        print("1. 附件需要通过网页端查看，API 返回的内容不包含附件列表")
        print("2. 需要使用其他 API 查询附件")

else:
    print(f"查询失败: {result.get('returnMessage')}")

# 尝试其他 API 查看附件
print("\n" + "=" * 60)
print("尝试查询文档列表（看是否有附件信息）")
print("=" * 60)

result2 = client.query_repo(repo_id="nAwRVAkmdh", page_num=1, page_size=20)
if result2.get("returnCode") == 200:
    docs = result2.get("result", {}).get("data", [])
    for doc in docs:
        if doc.get("docGuid") == doc_guid:
            print("找到目标文档:")
            print(json.dumps(doc, ensure_ascii=False, indent=2))
