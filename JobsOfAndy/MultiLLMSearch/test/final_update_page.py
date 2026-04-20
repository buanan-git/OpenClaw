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

# 先查询当前内容，找到要删除的 blockId
result = client.query_content(doc_guid)
content = result.get("result", {}).get("content", [])

# 找到我们需要删除的块（从 "MultiLLMSearch v1.0.0 发布" 开始的所有内容）
blocks_to_delete = []
found_start = False

for block in content:
    if block.get("type") == "heading" and "v1.0.0 发布" in str(block.get("children", [])):
        found_start = True
    if found_start:
        blocks_to_delete.append(block.get("blockId"))

print(f"找到 {len(blocks_to_delete)} 个需要删除的块")

# 删除这些块
if blocks_to_delete:
    operations = []
    for block_id in reversed(blocks_to_delete):  # 从后往前删除
        operations.append({
            "mode": "delete",
            "blockId": block_id
        })

    result = client.editor_ku_page(
        doc_guid=doc_guid,
        editor_username="buanan",
        operations=operations
    )
    print(f"删除结果: {result.get('returnCode')}")

# 追加正确的内容
elements = []

# 分隔线
elements.append({"type": "divider", "children": [{"text": ""}]})
elements.append({"type": "paragraph", "children": [{"text": ""}]})

# 下载区域
elements.append({
    "type": "heading",
    "level": 2,
    "children": [{"text": "📎 下载"}]
})

# Windows 完整包
elements.append({
    "type": "paragraph",
    "children": [{"text": "Windows 版本 (完整包，50.3 MB)：", "bold": True}]
})

elements.append({
    "type": "paragraph",
    "children": [{"text": "  MultiLLMSearch_v1.0.0_windows.zip — 直接下载使用"}]
})

elements.append({"type": "paragraph", "children": [{"text": ""}]})

# Linux 分卷包
elements.append({
    "type": "paragraph",
    "children": [{"text": "Linux 版本 (99.6 MB，需下载分卷+合并脚本)：", "bold": True}]
})

elements.append({
    "type": "callout",
    "children": [{"text": "Linux 包较大，服务器限制无法直接上传完整文件。请下载所有分卷文件 + 合并脚本后运行脚本即可得到完整 zip。"}],
    "emoji": "info"
})

elements.append({"type": "paragraph", "children": [{"text": ""}]})

linux_files = [
    "MultiLLMSearch_v1.0.0_linux.z01 (15.0 MB)",
    "MultiLLMSearch_v1.0.0_linux.z02 (15.0 MB)",
    "MultiLLMSearch_v1.0.0_linux.z03 (15.0 MB)",
    "MultiLLMSearch_v1.0.0_linux.z04 (15.0 MB)",
    "MultiLLMSearch_v1.0.0_linux.z05 (15.0 MB)",
    "MultiLLMSearch_v1.0.0_linux.z06 (15.0 MB)",
    "MultiLLMSearch_v1.0.0_linux.z07 (9.6 MB)",
    "merge_splits.sh (合并脚本)",
]

for f in linux_files:
    elements.append({
        "type": "paragraph",
        "children": [{"text": f"  • {f}"}]
    })

elements.append({"type": "paragraph", "children": [{"text": ""}]})

# 使用说明
elements.append({
    "type": "heading",
    "level": 3,
    "children": [{"text": "Linux 合并步骤"}]
})

steps = [
    "下载以上所有分卷文件 + merge_splits.sh",
    "chmod +x merge_splits.sh",
    "./merge_splits.sh",
    "解压生成的 MultiLLMSearch_v1.0.0_linux.zip",
]

for i, step in enumerate(steps, 1):
    elements.append({
        "type": "paragraph",
        "children": [{"text": f"{i}. {step}"}]
    })

# 追加内容
print("\n追加下载说明...")
result = client.editor_ku_page(
    doc_guid=doc_guid,
    editor_username="buanan",
    operations=[{
        "mode": "append",
        "withNewCard": True,
        "json": elements
    }]
)

if result.get("returnCode") == 200:
    print("✅ 成功!")
    print(f"查看: https://ku.baidu-int.com/d/{doc_guid}")
else:
    print(f"❌ 失败: {result.get('returnMessage')}")
