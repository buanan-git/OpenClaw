#!/usr/bin/env python3
"""交互式测试 kb_publisher - 等待用户登录"""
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
    print("\n=== 启动浏览器 ===")
    if not await publisher.ensure_browser():
        print("浏览器启动失败")
        return

    # 检查是否需要登录
    current_url = publisher.page.url.lower()
    if "uuap" in current_url or "login" in current_url:
        print("\n!!! 需要登录 !!!")
        print("请在浏览器窗口中完成登录，登录成功后按回车继续...")
        input()

        # 等待登录完成
        for i in range(60):
            await asyncio.sleep(1)
            new_url = publisher.page.url.lower()
            if "uuap" not in new_url and "login" not in new_url:
                print(f"登录成功！当前 URL: {publisher.page.url}")
                break
        else:
            print("等待登录超时")
            return

    # 导航到父页面
    print(f"\n导航到父页面: {parent_url}")
    await publisher.page.goto(parent_url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    # 创建测试文档
    print("\n=== 创建测试文档 ===")
    result = await publisher.create_page(
        parent_url=parent_url,
        title="测试文档 - kb_publisher 最终测试",
        content="""# 测试文档

这是一个测试文档，用于验证 kb_publisher 的完整功能。

## 测试内容

1. 标题填写测试
2. 正文内容填写测试
3. 自动保存测试

## 详细说明

本文档通过 kb_publisher 自动创建，包含以下内容：
- 标题：测试文档 - kb_publisher 最终测试
- 正文：Markdown 格式的测试内容

测试时间：自动生成
"""
    )

    print(f"\n=== 结果 ===")
    print(f"成功: {result['success']}")
    print(f"页面URL: {result.get('page_url')}")
    if result.get('error'):
        print(f"错误: {result['error']}")

    # 等待用户确认
    print("\n请在浏览器中检查文档内容是否正确填写。")
    print("按回车关闭浏览器连接...")
    input()

    await publisher.close()

if __name__ == "__main__":
    asyncio.run(test())
