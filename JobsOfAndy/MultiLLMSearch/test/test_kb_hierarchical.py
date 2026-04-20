#!/usr/bin/env python3
"""测试三级页面创建"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "libs" / "browser"))

from kb_publisher import KBPublisher

async def test():
    config_path = Path(__file__).parent / "config" / "config.json"
    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    kb_config = config.get("knowledge_base", {})
    parent_url = kb_config.get("parent_url")
    print(f"父页面 URL: {parent_url}")

    project_root = Path(__file__).parent
    publisher = KBPublisher(config=config, project_root=str(project_root))

    # 启动浏览器
    print("\n=== 步骤1: 启动浏览器 ===")
    if not await publisher.ensure_browser():
        print("浏览器启动失败")
        return
    print("浏览器就绪")

    # 三级页面发布测试
    print("\n=== 步骤2: 创建三级页面结构 ===")

    result = await publisher.publish_hierarchical(
        parent_url=parent_url,
        topic_title="测试专题 - 三级页面结构验证",
        pages=[
            {
                "title": "话题1: 功能概述",
                "content": """# 功能概述

本文档介绍 kb_publisher 的主要功能。

## 核心功能

1. **单页面创建**: `create_page()` 方法
2. **三级发布**: `publish_hierarchical()` 方法
3. **页面更新**: `update_page()` 方法

## 技术特点

- 基于 Playwright 的浏览器自动化
- 支持富文本编辑器内容填入
- 自动处理 Markdown 转换弹窗
"""
            },
            {
                "title": "话题2: 使用示例",
                "content": """# 使用示例

## 基本用法

```python
from kb_publisher import KBPublisher

publisher = KBPublisher(config=config, project_root=".")
await publisher.ensure_browser()
result = await publisher.create_page(url, "标题", "内容")
```

## 三级发布

```python
result = await publisher.publish_hierarchical(
    parent_url="...",
    topic_title="专题名称",
    pages=[{"title": "话题1", "content": "..."}, ...]
)
```
"""
            },
            {
                "title": "话题3: 注意事项",
                "content": """# 注意事项

## 登录态

首次使用需要在浏览器窗口手动完成 SSO 登录。登录态会保存在 Chrome 用户数据目录中，后续可复用。

## 内容限制

- 内容长度建议不超过 50000 字符
- 支持 Markdown 格式
- 自动保存需要等待几秒

## 错误处理

每个操作都有返回值，包含 success 状态和错误信息，便于调试。
"""
            }
        ],
        topic_content="""# 测试专题 - 三级页面结构验证

本专题用于验证 kb_publisher 的三级页面创建功能。

## 目录

1. 功能概述
2. 使用示例
3. 注意事项

---
创建时间: 自动测试生成
"""
    )

    print("\n=== 测试结果 ===")
    print(f"整体成功: {result['success']}")
    print(f"专题页URL: {result.get('topic_url')}")
    print(f"话题页数量: {len(result.get('page_urls', []))}")
    for i, url in enumerate(result.get('page_urls', []), 1):
        print(f"  话题{i}: {url}")
    if result.get('errors'):
        print(f"错误: {result['errors']}")

    await publisher.close()

if __name__ == "__main__":
    asyncio.run(test())
