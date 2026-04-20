#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
发布脚本 - 维护统一的历史版本发布页面

功能：
- 维护一个固定的发布索引页面
- 每次发布时在表格中追加新版本记录
- 通过浏览器自动化上传分发包作为附件

使用方式：
  python scripts/publish_release.py              # 发布当前版本
  python scripts/publish_release.py --init       # 初始化发布页面
  python scripts/publish_release.py --dry-run    # 预览发布内容
  python scripts/publish_release.py --no-upload  # 不上传附件
"""

import os
import sys
import json
import argparse
from pathlib import Path
from datetime import datetime

# 设置编码（Windows 兼容）
os.environ['PYTHONIOENCODING'] = 'utf-8'
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')

# 项目路径
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent

# 添加 libs 路径
LIBS_DIR = PROJECT_DIR.parent / "libs" / "browser" / "ku-doc-manage" / "scripts"
if LIBS_DIR.exists():
    sys.path.insert(0, str(LIBS_DIR))

# 设置用户名
os.environ['SANDBOX_USERNAME'] = 'buanan'


def get_config() -> dict:
    """读取配置文件"""
    config_file = PROJECT_DIR / "config" / "config.json"
    if config_file.exists():
        with open(config_file, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def get_current_version() -> str:
    """获取当前版本号"""
    from version import get_version
    return get_version()


def get_release_files(version: str) -> list:
    """获取要上传的发布文件"""
    release_dir = PROJECT_DIR / "release"

    # 主文件
    patterns = [
        f"MultiLLMSearch_v{version}_windows.zip",
        f"MultiLLMSearch_v{version}_linux.zip",
    ]

    # 分卷文件（Linux 大文件需要分卷）
    part_patterns = [
        f"MultiLLMSearch_v{version}_linux.part1.zip",
        f"MultiLLMSearch_v{version}_linux.part2.zip",
    ]

    files = []
    for pattern in patterns:
        filepath = release_dir / pattern
        if filepath.exists():
            files.append(filepath)

    # 如果主文件不存在，检查分卷文件
    for pattern in part_patterns:
        filepath = release_dir / pattern
        if filepath.exists():
            files.append(filepath)

    return files


def upload_attachments_via_browser(doc_url: str, files: list, chrome_data_dir: str = None) -> bool:
    """
    通过浏览器自动化上传附件

    Args:
        doc_url: 文档URL
        files: 文件路径列表
        chrome_data_dir: Chrome数据目录

    Returns:
        bool: 是否成功
    """
    try:
        from upload_to_ku import upload_attachments_to_ku

        if chrome_data_dir is None:
            chrome_data_dir = str(PROJECT_DIR / "chrome_data_upload")

        # 转换为字符串列表
        file_paths = [str(f) for f in files]

        return upload_attachments_to_ku(
            doc_url=doc_url,
            files=file_paths,
            chrome_data_dir=chrome_data_dir,
            base_dir=str(PROJECT_DIR / "release"),
            headless=False
        )
    except ImportError as e:
        print(f"[错误] 无法导入上传模块: {e}")
        print("  请确保 upload_to_ku.py 在 libs/browser/ku-doc-manage/scripts/ 目录下")
        return False
    except Exception as e:
        print(f"[错误] 上传异常: {e}")
        import traceback
        traceback.print_exc()
        return False


def build_release_table(releases: list) -> list:
    """构建发布历史表格的 JSON 元素"""
    elements = []

    # 标题
    elements.append({
        "type": "heading",
        "level": 1,
        "children": [{"text": "MultiLLMSearch 发布记录"}]
    })

    elements.append({
        "type": "paragraph",
        "children": [{"text": "本页面记录所有历史版本发布信息，用户可自行选择下载。"}]
    })

    elements.append({"type": "paragraph", "children": [{"text": ""}]})

    # 表格头部
    elements.append({
        "type": "paragraph",
        "children": [{"text": "| 版本 | 发布时间 | 发布原因 | 概要说明 | 下载 |"}]
    })
    elements.append({
        "type": "paragraph",
        "children": [{"text": "|------|----------|----------|----------|------|"}]
    })

    # 表格内容
    for rel in releases:
        version = rel.get("version", "")
        date = rel.get("date", "")
        reason = rel.get("reason", "常规更新")
        summary = rel.get("summary", "")
        downloads = rel.get("downloads", "")

        row = f"| v{version} | {date} | {reason} | {summary} | {downloads} |"
        elements.append({
            "type": "paragraph",
            "children": [{"text": row}]
        })

    elements.append({"type": "paragraph", "children": [{"text": ""}]})

    # 使用说明
    elements.append({
        "type": "heading",
        "level": 2,
        "children": [{"text": "使用说明"}]
    })

    instructions = [
        "1. 在上表中选择需要下载的版本",
        "2. 点击对应版本的下载链接或联系发布人获取",
        "3. 解压后运行 MultiLLMSearch.exe (Windows) 或 ./MultiLLMSearch (Linux/macOS)",
        "4. 首次运行需在设置页面配置 API Key"
    ]

    for inst in instructions:
        elements.append({
            "type": "paragraph",
            "children": [{"text": inst}]
        })

    elements.append({"type": "paragraph", "children": [{"text": ""}]})

    # 支持平台
    elements.append({
        "type": "heading",
        "level": 2,
        "children": [{"text": "已支持平台"}]
    })

    platforms = [
        "DeepSeek (Web) - chat.deepseek.com",
        "豆包 (Web) - www.doubao.com",
        "Kimi (Web) - www.kimi.com",
        "千问 (Web) - tongyi.aliyun.com",
        "ChatGPT (Web) - chatgpt.com",
        "Gemini (Web) - gemini.google.com",
        "Claude (Web) - claude.ai",
        "百度OneAPI (API) - 企业内部 API"
    ]

    for p in platforms:
        elements.append({
            "type": "unordered-list-item",
            "depth": 0,
            "children": [{"text": p}]
        })

    return elements


def get_release_page_content(client, doc_guid: str) -> dict:
    """获取当前发布页面的内容"""
    # 这里简化处理，实际需要调用 query_content API
    # 暂时从本地缓存读取
    cache_file = PROJECT_DIR / "release" / ".release_history.json"
    if cache_file.exists():
        with open(cache_file, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"releases": []}


def save_release_history(releases: list):
    """保存发布历史到本地缓存"""
    cache_file = PROJECT_DIR / "release" / ".release_history.json"
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    with open(cache_file, "w", encoding="utf-8") as f:
        json.dump({"releases": releases}, f, ensure_ascii=False, indent=2)


def publish_release(version: str, config: dict, dry_run: bool = False, upload: bool = True) -> dict:
    """发布新版本"""

    # 获取发布页面配置
    kb_config = config.get("knowledge_base", {})
    doc_guid = kb_config.get("release_page_doc_guid")  # 固定的发布页面ID

    if not doc_guid:
        print("[错误] 未配置发布页面ID (release_page_doc_guid)")
        print("  请在 config.json 中指定固定的发布页面文档ID")
        return {"error": "No release_page_doc_guid"}

    doc_url = f"https://ku.baidu-int.com/d/{doc_guid}"

    # 获取发布文件信息
    release_files = get_release_files(version)
    downloads = "见页面附件" if release_files else "联系发布人"

    # 获取发布原因和说明（可以交互式输入，或从 git log 获取）
    reason = "常规更新"
    summary = "多平台LLM聚合搜索工具"

    # 新版本记录
    new_release = {
        "version": version,
        "date": datetime.now().strftime("%Y-%m-%d"),
        "reason": reason,
        "summary": summary,
        "downloads": downloads
    }

    if dry_run:
        print("\n[预览模式] 将追加以下版本记录:")
        print(f"  版本: v{version}")
        print(f"  日期: {new_release['date']}")
        print(f"  原因: {reason}")
        print(f"  说明: {summary}")
        print(f"  下载: {downloads}")
        print(f"  附件: {[f.name for f in release_files] if release_files else '无'}")
        return {"dry_run": True}

    # 实际发布
    try:
        from ku_api_client import KuApiClient
        client = KuApiClient()

        # 获取现有发布历史
        history = get_release_page_content(client, doc_guid)
        releases = history.get("releases", [])

        # 检查版本是否已存在
        existing_versions = [r.get("version") for r in releases]
        if version in existing_versions:
            print(f"[警告] 版本 v{version} 已存在于发布历史中")
            # 更新现有记录
            for i, r in enumerate(releases):
                if r.get("version") == version:
                    releases[i] = new_release
                    break
        else:
            # 追加新版本（最新的在前面）
            releases.insert(0, new_release)

        # 构建页面内容
        elements = build_release_table(releases)

        # 更新页面
        print(f"\n更新发布页面...")
        result = client.editor_ku_page(
            doc_guid=doc_guid,
            editor_username='buanan',
            operations=[{
                "mode": "cover",
                "withNewCard": True,
                "json": elements
            }]
        )

        if result.get("returnCode") == 200:
            print(f"  [OK] 发布页面已更新")

            # 保存本地缓存
            save_release_history(releases)

            # 上传附件（通过浏览器自动化）
            if release_files and upload:
                print(f"\n上传附件（浏览器自动化）...")
                print(f"  文件: {[f.name for f in release_files]}")

                success = upload_attachments_via_browser(doc_url, release_files)
                if success:
                    print(f"  [OK] 附件上传完成")
                else:
                    print(f"  [警告] 附件上传可能未完成，请检查页面")

            return {"success": True, "doc_guid": doc_guid, "doc_url": doc_url}
        else:
            print(f"  [错误] 更新失败: {result.get('returnMessage')}")
            return {"error": result.get("returnMessage")}

    except ImportError as e:
        print(f"[错误] 无法导入 KuApiClient: {e}")
        return {"error": str(e)}
    except Exception as e:
        print(f"[错误] 发布异常: {e}")
        import traceback
        traceback.print_exc()
        return {"error": str(e)}


def init_release_page(config: dict):
    """初始化发布页面（创建新页面）"""
    try:
        from ku_api_client import KuApiClient
        client = KuApiClient()

        kb_config = config.get("knowledge_base", {})
        repository_guid = kb_config.get("release_repository_guid")
        parent_doc_guid = kb_config.get("release_parent_doc_guid")

        print("创建发布索引页面...")

        # 构建初始内容
        elements = build_release_table([])

        # 创建空文档
        result = client.create_doc(
            repository_guid=repository_guid,
            creator_username='buanan',
            title="MultiLLMSearch 发布记录",
            parent_doc_guid=parent_doc_guid,
            create_mode=1  # 创建空文档
        )

        if result.get("returnCode") == 200:
            doc_guid = result.get("result", {}).get("docGuid")
            doc_url = f"https://ku.baidu-int.com/d/{doc_guid}"
            print(f"\n[OK] 发布页面已创建")
            print(f"  文档ID: {doc_guid}")
            print(f"  URL: {doc_url}")
            print(f"\n请将以下配置添加到 config.json:")
            print(f'  "release_page_doc_guid": "{doc_guid}"')

            # 写入初始内容
            client.editor_ku_page(
                doc_guid=doc_guid,
                editor_username='buanan',
                operations=[{
                    "mode": "cover",
                    "withNewCard": True,
                    "json": elements
                }]
            )

            return {"success": True, "doc_guid": doc_guid}
        else:
            print(f"[错误] 创建失败: {result.get('returnMessage')}")
            return {"error": result.get("returnMessage")}

    except Exception as e:
        print(f"[错误] 初始化异常: {e}")
        import traceback
        traceback.print_exc()
        return {"error": str(e)}


def main():
    parser = argparse.ArgumentParser(description="发布到知识库")
    parser.add_argument("--init", action="store_true", help="初始化发布页面")
    parser.add_argument("--dry-run", action="store_true", help="预览模式")
    parser.add_argument("--no-upload", action="store_true", help="不上传附件")
    parser.add_argument("--reason", type=str, default="常规更新", help="发布原因")
    parser.add_argument("--summary", type=str, default="", help="概要说明")
    args = parser.parse_args()

    print("=" * 60)
    print("MultiLLMSearch 发布工具")
    print("=" * 60)

    config = get_config()

    if args.init:
        init_release_page(config)
        return

    version = get_current_version()
    print(f"\n版本: {version}")

    result = publish_release(version, config, args.dry_run, upload=not args.no_upload)

    if result.get("success"):
        doc_url = result.get("doc_url", f"https://ku.baidu-int.com/d/{config.get('knowledge_base', {}).get('release_page_doc_guid')}")
        print("\n" + "=" * 60)
        print("发布完成!")
        print("=" * 60)
        print(f"发布页面: {doc_url}")
    elif not result.get("dry_run"):
        print(f"\n发布失败: {result.get('error')}")
        sys.exit(1)


if __name__ == "__main__":
    main()
