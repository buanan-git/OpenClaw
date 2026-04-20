#!/usr/bin/env python3
"""
publish_release_page.py — 发布 MultiLLMSearch 工具的 release 页面到知识库

读取 docs/用户使用手册.md，在 config.json 配置的 release 父目录下创建/更新页面。
"""

import asyncio
import json
import os
import sys
from pathlib import Path

# 路径设置
SCRIPT_DIR = Path(__file__).parent
PROJECT_ROOT = SCRIPT_DIR.parent
LIBS_BROWSER = PROJECT_ROOT.parent / "libs" / "browser"
CONFIG_FILE = PROJECT_ROOT / "config" / "config.json"
MANUAL_FILE = PROJECT_ROOT / "docs" / "用户使用手册.md"

# 加载 libs/browser 到 sys.path
sys.path.insert(0, str(LIBS_BROWSER))

from kb_publisher import KBPublisher


def load_config() -> dict:
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def load_manual() -> str:
    with open(MANUAL_FILE, "r", encoding="utf-8") as f:
        return f.read()


def build_release_config(config: dict) -> dict:
    """将 release 相关配置注入 knowledge_base 节，供 KBPublisher 使用"""
    kb = dict(config.get("knowledge_base", {}))
    kb["repository_guid"] = kb.get("release_repository_guid") or kb.get("repository_guid")
    kb["parent_doc_guid"] = kb.get("release_parent_doc_guid")
    release_config = dict(config)
    release_config["knowledge_base"] = kb
    return release_config


async def main():
    config = load_config()
    manual_content = load_manual()

    kb_cfg = config.get("knowledge_base", {})
    release_parent_doc_guid = kb_cfg.get("release_parent_doc_guid")
    release_repository_guid = kb_cfg.get("release_repository_guid")

    if not release_parent_doc_guid:
        print("[错误] config.json 中未配置 release_parent_doc_guid")
        sys.exit(1)

    parent_url = f"https://ku.baidu-int.com/d/{release_parent_doc_guid}"
    page_title = "Multi-LLM Search 使用手册 v1.0.0"

    print(f"[发布] 目标父页面: {parent_url}")
    print(f"[发布] 页面标题: {page_title}")
    print(f"[发布] 内容长度: {len(manual_content)} 字符")

    release_config = build_release_config(config)
    publisher = KBPublisher(config=release_config, project_root=str(PROJECT_ROOT))

    try:
        result = await publisher.create_page(
            parent_url=parent_url,
            title=page_title,
            content=manual_content,
        )
    finally:
        await publisher.close()

    if result.get("success"):
        page_url = result.get("page_url") or f"https://ku.baidu-int.com/d/{result.get('doc_guid', '')}"
        print(f"[成功] 页面已创建: {page_url}")
    else:
        print(f"[失败] {result.get('error')}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
