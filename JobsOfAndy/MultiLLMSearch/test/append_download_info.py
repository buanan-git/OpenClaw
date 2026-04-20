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

# 构建更好的文档内容 - 追加模式，不覆盖原有内容
elements = []

# 下载说明（追加到现有内容后）
elements.append({
    "type": "heading",
    "level": 2,
    "children": [{"text": "📎 附件下载"}]
})

elements.append({
    "type": "callout",
    "children": [{"text": "⚠️ 注意：由于知识库服务器限制（约17MB），发布包已拆分为多个分卷文件。请下载所有分卷 + 合并脚本，运行脚本后即可得到完整压缩包。"}],
    "emoji": "warning"
})

elements.append({"type": "paragraph", "children": [{"text": ""}]})

elements.append({
    "type": "heading",
    "level": 3,
    "children": [{"text": "下载步骤"}]
})

steps = [
    "下载对应平台的所有分卷文件（.z01, .z02, ...）",
    "下载合并脚本：merge_splits.bat（Windows）或 merge_splits.sh（Linux/Mac）",
    "将所有文件放在同一目录",
    "运行合并脚本，得到完整 zip 文件",
    "解压后运行 MultiLLMSearch.exe 或 ./MultiLLMSearch",
]

for i, step in enumerate(steps, 1):
    elements.append({
        "type": "paragraph",
        "children": [{"text": f"{i}. {step}"}]
    })

elements.append({"type": "paragraph", "children": [{"text": ""}]})

elements.append({
    "type": "heading",
    "level": 3,
    "children": [{"text": "文件清单"}]
})

elements.append({
    "type": "paragraph",
    "children": [{"text": "Windows 版本 (50.3 MB)：", "bold": True}]
})

win_files = [
    "MultiLLMSearch_v1.0.0_windows.z01 (15.0 MB)",
    "MultiLLMSearch_v1.0.0_windows.z02 (15.0 MB)",
    "MultiLLMSearch_v1.0.0_windows.z03 (15.0 MB)",
    "MultiLLMSearch_v1.0.0_windows.z04 (5.3 MB)",
]

for f in win_files:
    elements.append({
        "type": "paragraph",
        "children": [{"text": f"  • {f}"}]
    })

elements.append({"type": "paragraph", "children": [{"text": ""}]})

elements.append({
    "type": "paragraph",
    "children": [{"text": "Linux 版本 (99.6 MB)：", "bold": True}]
})

linux_files = [
    "MultiLLMSearch_v1.0.0_linux.z01 ~ z07 (7个文件)",
]

for f in linux_files:
    elements.append({
        "type": "paragraph",
        "children": [{"text": f"  • {f}"}]
    })

elements.append({"type": "paragraph", "children": [{"text": ""}]})

# 使用 sibling 模式追加到文档末尾
print("追加下载说明到页面末尾...")
result = client.editor_ku_page(
    doc_guid=doc_guid,
    editor_username="buanan",
    operations=[{
        "mode": "append",  # 追加模式，不覆盖
        "withNewCard": True,
        "json": elements
    }]
)

if result.get("returnCode") == 200:
    print("成功!")
    print(f"查看: https://ku.baidu-int.com/d/{doc_guid}")
else:
    print(f"失败: {result.get('returnMessage')}")
    # 打印完整错误
    print(json.dumps(result, ensure_ascii=False, indent=2))
