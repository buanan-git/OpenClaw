#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一键发布脚本

用法：
  python release.py           # 构建并发布当前版本
  python release.py --bump    # 增加版本号后构建发布
  python release.py --dry-run # 预览发布内容，不实际发布
"""

import os
import sys
import subprocess
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR  # release.py 在项目根目录


def run(cmd, desc=""):
    """运行命令"""
    if desc:
        print(f"\n{'='*50}")
        print(f"[{desc}]")
        print('='*50)
    print(f"$ {' '.join(cmd) if isinstance(cmd, list) else cmd}")
    result = subprocess.run(cmd, shell=isinstance(cmd, str), cwd=PROJECT_DIR)
    return result.returncode == 0


def main():
    import argparse
    parser = argparse.ArgumentParser(description="一键发布")
    parser.add_argument("--bump", action="store_true", help="先增加版本号")
    parser.add_argument("--dry-run", action="store_true", help="预览模式")
    args = parser.parse_args()

    print("=" * 50)
    print("MultiLLMSearch 一键发布")
    print("=" * 50)

    # 1. 增加版本号（可选）
    if args.bump:
        if not run([sys.executable, "scripts/version.py", "--bump"], "增加版本号"):
            print("[错误] 版本号更新失败")
            return 1

    # 2. 构建
    if not run([sys.executable, "scripts/build.py"], "构建"):
        print("[错误] 构建失败")
        return 1

    # 3. 发布
    publish_cmd = [sys.executable, "scripts/publish_release.py"]
    if args.dry_run:
        publish_cmd.append("--dry-run")

    if not run(publish_cmd, "发布到知识库"):
        print("[错误] 发布失败")
        return 1

    print("\n" + "=" * 50)
    print("发布完成!")
    print("=" * 50)
    return 0


if __name__ == "__main__":
    sys.exit(main())