#!/usr/bin/env python3
"""独立测试 kb_publisher - 在知识库创建测试页面"""
import asyncio
import json
import sys
from pathlib import Path

# 添加 libs/browser 到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "libs" / "browser"))

from kb_publisher import KBPublisher

async def test():
    # 读取 MultiLLMSearch 的配置
    config_path = Path(__file__).parent / "config" / "config.json"
    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    # 确认知识库配置
    kb_config = config.get("knowledge_base", {})
    if not kb_config.get("enabled"):
        print("知识库功能未启用")
        return

    parent_url = kb_config.get("parent_url")
    print(f"父页面 URL: {parent_url}")

    # 创建发布器
    project_root = Path(__file__).parent
    publisher = KBPublisher(config=config, project_root=str(project_root))

    # 启动浏览器
    print("\n=== 步骤1: 启动浏览器 ===")
    if not await publisher.ensure_browser():
        print("浏览器启动失败")
        return
    print("浏览器就绪")

    # 创建测试文档
    print("\n=== 步骤2: 创建测试文档 ===")

    result = await publisher.create_page(
        parent_url=parent_url,
        title="测试文档 - kb_publisher 独立测试",
        content="""# 测试文档

这是一个独立测试创建的文档，用于验证 kb_publisher 功能。

## 测试内容

1. 标题填写
2. 内容填写
3. 自动保存

## 时间戳

创建时间：由 kb_publisher 自动生成
"""
    )

    print(f"\n=== 结果 ===")
    print(f"成功: {result['success']}")
    print(f"页面URL: {result.get('page_url')}")
    if result.get('error'):
        print(f"错误: {result['error']}")

    # 关闭连接
    await publisher.close()

if __name__ == "__main__":
    asyncio.run(test())
