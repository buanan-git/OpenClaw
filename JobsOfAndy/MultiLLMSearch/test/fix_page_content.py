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

# 查询当前内容
result = client.query_content(doc_guid)
content = result.get("result", {}).get("content", [])

# 删除所有当前内容
blocks_to_delete = [block.get("blockId") for block in content]
print(f"删除 {len(blocks_to_delete)} 个现有块...")

if blocks_to_delete:
    operations = []
    for block_id in reversed(blocks_to_delete):
        operations.append({"mode": "delete", "blockId": block_id})

    result = client.editor_ku_page(
        doc_guid=doc_guid,
        editor_username="buanan",
        operations=operations
    )
    print(f"删除结果: {result.get('returnCode')}")

# 构建标准化的 Release Notes 内容
elements = []

# 标题
elements.append({
    "type": "title",
    "children": [{"text": "MultiLLMSearch v1.0.0 发布说明"}],
    "cover": {
        "coverId": "classic",
        "themeColor": "blue"
    }
})

elements.append({"type": "paragraph", "children": [{"text": ""}]})

# 版本信息
elements.append({
    "type": "paragraph",
    "children": [{"text": "发布日期：2026-04-10", "bold": True}]
})

elements.append({"type": "paragraph", "children": [{"text": ""}]})

# 简介
elements.append({
    "type": "heading",
    "level": 2,
    "children": [{"text": "简介"}]
})

elements.append({
    "type": "paragraph",
    "children": [{"text": "MultiLLMSearch 是一款多平台 LLM 聚合搜索工具，支持同时向多个 AI 平台发送查询，并将结果聚合汇总。"}]
})

elements.append({"type": "paragraph", "children": [{"text": ""}]})

# 功能特性
elements.append({
    "type": "heading",
    "level": 2,
    "children": [{"text": "功能特性"}]
})

features = [
    "多平台并发搜索：支持 DeepSeek、豆包、Kimi、千问、ChatGPT、Gemini、Claude 等",
    "结果聚合：可选择平台对多源结果进行智能聚合",
    "Web 平台登录态持久化：浏览器重启后保持登录",
    "知识库发布：支持将搜索结果保存到知识库",
]

for f in features:
    elements.append({
        "type": "unordered-list-item",
        "depth": 0,
        "children": [{"text": f}]
    })

elements.append({"type": "paragraph", "children": [{"text": ""}]})

# 支持平台
elements.append({
    "type": "heading",
    "level": 2,
    "children": [{"text": "支持平台"}]
})

# 表格 - 支持平台
table_rows = [
    ["平台", "类型", "地址"],
    ["DeepSeek", "Web", "chat.deepseek.com"],
    ["豆包", "Web", "www.doubao.com"],
    ["Kimi", "Web", "www.kimi.com"],
    ["千问", "Web", "tongyi.aliyun.com"],
    ["ChatGPT", "Web", "chatgpt.com"],
    ["Gemini", "Web", "gemini.google.com"],
    ["Claude", "Web", "claude.ai"],
    ["百度OneAPI", "API", "oneapi-comate.baidu-int.com"],
]

for row in table_rows:
    elements.append({
        "type": "paragraph",
        "children": [{"text": " | ".join(row)}]
    })

elements.append({"type": "paragraph", "children": [{"text": ""}]})

# 下载
elements.append({
    "type": "heading",
    "level": 2,
    "children": [{"text": "下载"}]
})

elements.append({
    "type": "callout",
    "children": [{"text": "请从页面下方的附件区域下载对应平台的发布包。Windows 用户直接下载 zip 即可；Linux 用户需下载所有分卷文件 + 合并脚本后运行脚本合并。"}],
    "emoji": "info"
})

elements.append({"type": "paragraph", "children": [{"text": ""}]})

# 安装说明
elements.append({
    "type": "heading",
    "level": 2,
    "children": [{"text": "安装说明"}]
})

install_steps = [
    "下载对应平台的压缩包",
    "解压到任意目录",
    "Windows: 运行 MultiLLMSearch.exe",
    "Linux/macOS: chmod +x MultiLLMSearch && ./MultiLLMSearch",
    "首次运行需在设置页面配置 API Key",
]

for i, step in enumerate(install_steps, 1):
    elements.append({
        "type": "paragraph",
        "children": [{"text": f"{i}. {step}"}]
    })

elements.append({"type": "paragraph", "children": [{"text": ""}]})

# 分隔线
elements.append({"type": "divider", "children": [{"text": ""}]})

# 使用 cover 模式覆盖整个文档
print("\n写入新内容...")
result = client.editor_ku_page(
    doc_guid=doc_guid,
    editor_username="buanan",
    operations=[{
        "mode": "cover",
        "withNewCard": True,
        "json": elements
    }]
)

if result.get("returnCode") == 200:
    print("✅ 成功!")
    print(f"查看: https://ku.baidu-int.com/d/{doc_guid}")
else:
    print(f"❌ 失败: {result.get('returnMessage')}")
    print(json.dumps(result, ensure_ascii=False, indent=2))
