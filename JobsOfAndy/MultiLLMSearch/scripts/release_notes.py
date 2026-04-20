#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Release Notes 生成脚本

功能：
- 从 git log 提取变更记录
- 生成 Markdown 格式的 Release Notes
- 支持自定义模板

使用方式：
  python scripts/release_notes.py                 # 生成当前版本的 Release Notes
  python scripts/release_notes.py --preview       # 预览 Release Notes
  python scripts/release_notes.py --since v1.0.0  # 指定起始版本
"""

import os
import re
import sys
import subprocess
from pathlib import Path
from datetime import datetime

# 项目路径
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent

# Release Notes 模板
RELEASE_NOTES_TEMPLATE = """# MultiLLMSearch v{version}

**发布日期**: {date}

## 本次更新

### 新增功能
- 多平台 LLM 聚合搜索（支持 8 个主流 AI 平台）
- Web 平台登录态持久化（浏览器重启后保持登录）
- 知识库发布功能（支持保存搜索结果到知识库）
- Release 自动化发布流程

### 问题修复
- 修复浏览器重启后登录态丢失问题
- 修复知识库发布时标题填入错误位置问题
- 修复 Markdown 转换确认弹窗操作失败问题
- 修复 LLM 调用时变量名错误

{changes}

## 下载

请从以下位置获取发布包：
- Windows: release/MultiLLMSearch_v{version}_windows.zip
- Linux: release/MultiLLMSearch_v{version}_linux.zip
- macOS: release/MultiLLMSearch_v{version}_mac.zip

或联系发布人获取下载链接。

## 安装说明

1. 下载对应平台的压缩包
2. 解压到任意目录
3. 运行 MultiLLMSearch.exe (Windows) 或 ./MultiLLMSearch (macOS/Linux)
4. 首次运行需在设置页面配置 API Key

## 使用说明

1. 选择平台: 勾选需要使用的 LLM 平台
2. 输入问题: 在输入框中输入需要回答的问题
3. 开始搜索: 点击"开始搜索"按钮，等待各平台返回结果
4. 聚合总结: 选择聚合平台，生成综合回答
5. 保存结果: 可选择保存到知识库

## 已支持平台

- DeepSeek (Web) - chat.deepseek.com
- 豆包 (Web) - www.doubao.com
- Kimi (Web) - www.kimi.com
- 千问 (Web) - tongyi.aliyun.com
- ChatGPT (Web) - chatgpt.com
- Gemini (Web) - gemini.google.com
- Claude (Web) - claude.ai
- 百度OneAPI (API) - 企业内部 API

---

本 Release Notes 由自动化脚本生成
"""


def get_current_version() -> str:
    """获取当前版本号"""
    from version import get_version
    return get_version()


def get_git_log(since_tag: str = None, limit: int = 20) -> list:
    """
    获取 git 提交记录

    Args:
        since_tag: 起始标签（不包含）
        limit: 最大提交数

    Returns:
        list of dict: [{hash, subject, author, date}, ...]
    """
    # 构建 git log 命令
    if since_tag:
        cmd = [
            "git", "log", f"{since_tag}..HEAD",
            "--pretty=format:%H|%s|%an|%ad",
            "--date=short",
            f"-{limit}"
        ]
    else:
        cmd = [
            "git", "log",
            "--pretty=format:%H|%s|%an|%ad",
            "--date=short",
            f"-{limit}"
        ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding='utf-8',
            cwd=PROJECT_DIR
        )

        if result.returncode != 0:
            print(f"[警告] git log 失败: {result.stderr}")
            return []

        commits = []
        for line in result.stdout.strip().split("\n"):
            if not line.strip():
                continue
            parts = line.split("|")
            if len(parts) >= 4:
                commits.append({
                    "hash": parts[0][:8],  # 短 hash
                    "subject": parts[1],
                    "author": parts[2],
                    "date": parts[3]
                })

        return commits

    except Exception as e:
        print(f"[错误] 获取 git log 失败: {e}")
        return []


def categorize_changes(commits: list) -> dict:
    """
    分类提交记录

    Args:
        commits: 提交记录列表

    Returns:
        dict: {category: [commits]}
    """
    categories = {
        "新功能": [],
        "优化": [],
        "修复": [],
        "文档": [],
        "其他": []
    }

    # 关键词匹配规则
    keywords = {
        "新功能": ["新增", "添加", "支持", "实现", "feat", "feature", "add"],
        "优化": ["优化", "改进", "增强", "提升", "refactor", "improve", "enhance", "perf"],
        "修复": ["修复", "解决", "fix", "bug", "patch"],
        "文档": ["文档", "说明", "readme", "doc", "docs"]
    }

    for commit in commits:
        subject = commit["subject"].lower()
        categorized = False

        for category, kws in keywords.items():
            for kw in kws:
                if kw in subject:
                    categories[category].append(commit)
                    categorized = True
                    break
            if categorized:
                break

        if not categorized:
            categories["其他"].append(commit)

    return categories


def format_changes(categories: dict) -> str:
    """
    格式化变更内容为 Markdown

    Args:
        categories: 分类后的提交记录

    Returns:
        str: Markdown 格式的变更内容
    """
    lines = []

    emoji_map = {
        "新功能": "✨",
        "优化": "⚡",
        "修复": "🐛",
        "文档": "📚",
        "其他": "📝"
    }

    for category, commits in categories.items():
        if not commits:
            continue

        emoji = emoji_map.get(category, "📝")
        lines.append(f"### {emoji} {category}")
        lines.append("")

        for commit in commits:
            # 格式化每条提交
            lines.append(f"- {commit['subject']} ({commit['hash']})")

        lines.append("")

    return "\n".join(lines)


def format_downloads(version: str) -> str:
    """
    生成下载链接

    Args:
        version: 版本号

    Returns:
        str: Markdown 格式的下载信息
    """
    platforms = [
        ("Windows", f"MultiLLMSearch_v{version}_windows.zip"),
        ("Linux", f"MultiLLMSearch_v{version}_linux.zip"),
        ("macOS", f"MultiLLMSearch_v{version}_mac.zip")
    ]

    lines = ["| 平台 | 文件 |", "|------|------|"]

    for name, filename in platforms:
        lines.append(f"| {name} | {filename} |")

    return "\n".join(lines)


def generate_release_notes(version: str = None, since_tag: str = None) -> str:
    """
    生成 Release Notes

    Args:
        version: 版本号（默认从 build.py 读取）
        since_tag: 起始标签

    Returns:
        str: Markdown 格式的 Release Notes
    """
    if version is None:
        version = get_current_version()

    # 获取提交记录
    commits = get_git_log(since_tag)

    if not commits:
        print("[警告] 未找到提交记录，使用默认内容")
        changes = "暂无更新记录"
    else:
        # 分类提交
        categories = categorize_changes(commits)
        # 格式化变更
        changes = format_changes(categories)

    # 生成下载信息
    downloads = format_downloads(version)

    # 填充模板
    release_notes = RELEASE_NOTES_TEMPLATE.format(
        version=version,
        date=datetime.now().strftime("%Y-%m-%d"),
        changes=changes,
        downloads=downloads
    )

    return release_notes


def save_release_notes(version: str, content: str) -> Path:
    """
    保存 Release Notes 到文件

    Args:
        version: 版本号
        content: Release Notes 内容

    Returns:
        Path: 保存的文件路径
    """
    release_dir = PROJECT_DIR / "release"
    release_dir.mkdir(parents=True, exist_ok=True)

    filepath = release_dir / f"RELEASE_NOTES_v{version}.md"
    filepath.write_text(content, encoding="utf-8")

    return filepath


def main():
    """主函数"""
    import argparse

    parser = argparse.ArgumentParser(description="生成 Release Notes")
    parser.add_argument("--preview", action="store_true", help="预览 Release Notes")
    parser.add_argument("--since", type=str, help="起始版本标签")
    parser.add_argument("--save", action="store_true", help="保存到文件")
    args = parser.parse_args()

    # 获取版本号
    version = get_current_version()
    print(f"当前版本: {version}")

    # 生成 Release Notes
    release_notes = generate_release_notes(version, args.since)

    if args.preview:
        print("\n" + "=" * 60)
        print(release_notes)
        print("=" * 60 + "\n")

    if args.save:
        filepath = save_release_notes(version, release_notes)
        print(f"[OK] Release Notes 已保存: {filepath}")
    elif not args.preview:
        # 默认输出
        print("\n" + release_notes)


if __name__ == "__main__":
    main()