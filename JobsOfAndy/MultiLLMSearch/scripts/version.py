#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
版本号管理脚本

功能：
- 读取当前版本号
- 增加版本号（每次 +0.1，十进制进位）
- 同步更新所有版本号文件

使用方式：
  python scripts/version.py              # 显示当前版本
  python scripts/version.py --bump       # 增加版本号
  python scripts/version.py --bump 0.2   # 指定增量
  python scripts/version.py --set 2.0.0  # 设置指定版本
"""

import os
import re
import sys
from pathlib import Path

# 项目路径
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent

# 版本号文件路径
BUILD_PY = PROJECT_DIR / "scripts" / "build.py"
CONFIG_JSON = PROJECT_DIR / "config" / "config.json"


def get_version() -> str:
    """读取当前版本号（从 build.py）"""
    content = BUILD_PY.read_text(encoding="utf-8")
    match = re.search(r'VERSION\s*=\s*["\']([\d.]+)["\']', content)
    if match:
        return match.group(1)
    return "1.0.0"


def parse_version(version: str) -> tuple:
    """解析版本号为 (major, minor, patch)"""
    parts = version.split(".")
    major = int(parts[0]) if len(parts) > 0 else 0
    minor = int(parts[1]) if len(parts) > 1 else 0
    patch = int(parts[2]) if len(parts) > 2 else 0
    return (major, minor, patch)


def format_version(major: int, minor: int, patch: int = 0) -> str:
    """格式化版本号为字符串"""
    return f"{major}.{minor}.{patch}"


def bump_version(increment: float = 0.1) -> str:
    """
    增加版本号

    规则：
    - 每次增加 increment（默认 0.1）
    - 十进制进位：1.9.0 + 0.1 = 2.0.0
    - 版本号格式：major.minor.patch

    Args:
        increment: 增量值，默认 0.1

    Returns:
        新版本号字符串
    """
    current = get_version()
    major, minor, patch = parse_version(current)

    # 将版本号转换为十进制数值计算
    # 例如 1.2.0 -> 1.2, 2.0.0 -> 2.0
    version_decimal = major + minor / 10

    # 增加版本
    new_version_decimal = version_decimal + increment

    # 四舍五入避免浮点精度问题
    new_version_decimal = round(new_version_decimal, 1)

    # 提取新的 major 和 minor
    new_major = int(new_version_decimal)
    new_minor = int(round((new_version_decimal - new_major) * 10))

    return format_version(new_major, new_minor, patch)


def set_version(new_version: str) -> bool:
    """设置指定版本号"""
    # 验证版本号格式
    if not re.match(r'^\d+\.\d+\.\d+$', new_version):
        print(f"[错误] 版本号格式错误: {new_version}，应为 x.y.z 格式")
        return False

    return update_version_files(new_version)


def update_version_files(new_version: str) -> bool:
    """
    同步更新所有版本号文件

    更新的文件：
    1. scripts/build.py - VERSION = "x.y.z"
    2. config/config.json - "version": "x.y.z"
    """
    success = True

    # 1. 更新 build.py
    try:
        content = BUILD_PY.read_text(encoding="utf-8")
        new_content = re.sub(
            r'VERSION\s*=\s*["\'][\d.]+["\']',
            f'VERSION = "{new_version}"',
            content
        )
        BUILD_PY.write_text(new_content, encoding="utf-8")
        print(f"[OK] 已更新 {BUILD_PY.relative_to(PROJECT_DIR)}")
    except Exception as e:
        print(f"[错误] 更新 build.py 失败: {e}")
        success = False

    # 2. 更新 config.json
    try:
        import json
        content = CONFIG_JSON.read_text(encoding="utf-8")
        config = json.loads(content)
        config["version"] = new_version
        CONFIG_JSON.write_text(
            json.dumps(config, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8"
        )
        print(f"[OK] 已更新 {CONFIG_JSON.relative_to(PROJECT_DIR)}")
    except Exception as e:
        print(f"[错误] 更新 config.json 失败: {e}")
        success = False

    return success


def main():
    """主函数"""
    if len(sys.argv) == 1:
        # 显示当前版本
        current = get_version()
        print(f"当前版本: {current}")
        return

    command = sys.argv[1]

    if command == "--bump":
        # 增加版本号
        increment = float(sys.argv[2]) if len(sys.argv) > 2 else 0.1
        current = get_version()
        new_version = bump_version(increment)

        print(f"版本号更新: {current} -> {new_version}")

        if update_version_files(new_version):
            print(f"\n✅ 版本号已更新为 {new_version}")
        else:
            print(f"\n❌ 版本号更新失败")
            sys.exit(1)

    elif command == "--set":
        # 设置指定版本
        if len(sys.argv) < 3:
            print("[错误] 请指定版本号，例如: --set 2.0.0")
            sys.exit(1)

        new_version = sys.argv[2]
        current = get_version()

        print(f"版本号更新: {current} -> {new_version}")

        if set_version(new_version):
            print(f"\n✅ 版本号已设置为 {new_version}")
        else:
            print(f"\n❌ 版本号设置失败")
            sys.exit(1)

    else:
        print(f"[错误] 未知命令: {command}")
        print("用法:")
        print("  python scripts/version.py              # 显示当前版本")
        print("  python scripts/version.py --bump       # 增加版本号 (+0.1)")
        print("  python scripts/version.py --bump 0.2   # 指定增量")
        print("  python scripts/version.py --set 2.0.0  # 设置指定版本")
        sys.exit(1)


if __name__ == "__main__":
    main()