#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
快速同步WSL配置脚本
"""

import json
import os
from pathlib import Path

# 路径
WINDOWS_CONFIG = Path("C:/Users/buanan/.claude/settings.json")
WSL_CONFIG_PATH = "/home/baa/.claude/settings.json"
WSL_HOOK_SCRIPT = "/mnt/d/OpenClaw/JobsOfAndy/claude_token_hook_wsl.py"

def convert_to_wsl_config(windows_config):
    """转换Windows配置为WSL配置"""
    config = windows_config.copy()

    # 转换hook命令中的路径
    if 'hooks' in config:
        for event_name, event_hooks in config['hooks'].items():
            for hook_group in event_hooks:
                if 'hooks' in hook_group:
                    for hook in hook_group['hooks']:
                        if hook.get('type') == 'command' and 'command' in hook:
                            # 转换路径
                            cmd = hook['command']
                            if cmd.startswith('python "D:\\OpenClaw\\JobsOfAndy\\claude_token_hook.py"'):
                                hook['command'] = f'python "{WSL_HOOK_SCRIPT}"'
                                print(f"转换hook命令: {cmd} -> {hook['command']}")

    return config

def main():
    print("正在同步配置到WSL...")

    # 读取Windows配置
    with open(WINDOWS_CONFIG, 'r', encoding='utf-8') as f:
        windows_config = json.load(f)

    # 转换为WSL配置
    wsl_config = convert_to_wsl_config(windows_config)

    # 创建WSL配置JSON
    config_json = json.dumps(wsl_config, ensure_ascii=False, indent=2)

    # 写入临时文件
    temp_file = "temp_wsl_config.json"
    with open(temp_file, 'w', encoding='utf-8') as f:
        f.write(config_json)

    # 复制到WSL
    print(f"复制配置到 {WSL_CONFIG_PATH}")
    os.system(f'wsl mkdir -p /home/baa/.claude')
    os.system(f'wsl cp "{temp_file}" "{WSL_CONFIG_PATH}"')

    # 清理
    os.remove(temp_file)

    # 验证
    print("验证WSL配置...")
    os.system(f'wsl ls -la /home/baa/.claude/')
    os.system(f'wsl head -20 /home/baa/.claude/settings.json')

    print("\n同步完成！请在WSL中重启Claude Code使配置生效。")

if __name__ == "__main__":
    main()