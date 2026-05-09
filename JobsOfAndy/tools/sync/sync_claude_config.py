#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Claude Code配置同步工具 - Windows到WSL

功能：
1. 将Windows Claude Code配置同步到WSL
2. 调整路径格式（Windows → WSL）
3. 保持双向同步能力
"""

import os
import sys
import json
import shutil
from pathlib import Path, PureWindowsPath, PurePosixPath

# 路径配置
WINDOWS_SETTINGS = Path("C:/Users/buanan/.claude/settings.json")
WSL_HOME = "/home/baa"  # 需要根据实际WSL用户名调整
WSL_SETTINGS = PurePosixPath(WSL_HOME) / ".claude" / "settings.json"

# 项目路径映射
WINDOWS_PROJECT = "D:/OpenClaw/JobsOfAndy"
WSL_PROJECT = "/mnt/d/OpenClaw/JobsOfAndy"

def convert_windows_to_wsl_path(windows_path):
    """将Windows路径转换为WSL路径"""
    path = Path(windows_path)

    # 检查是否是D盘路径
    if path.drive == 'D:' or path.drive == 'D':
        # D:/OpenClaw/JobsOfAndy → /mnt/d/OpenClaw/JobsOfAndy
        rel_path = path.relative_to(path.drive + '/')
        return PurePosixPath("/mnt/d") / rel_path
    elif path.drive == 'C:' or path.drive == 'C':
        # C:/Users/... → /mnt/c/Users/...
        rel_path = path.relative_to(path.drive + '/')
        return PurePosixPath("/mnt/c") / rel_path
    else:
        # 其他驱动器
        drive_letter = path.drive[0].lower()
        rel_path = path.relative_to(path.drive + '/')
        return PurePosixPath(f"/mnt/{drive_letter}") / rel_path

def convert_command_for_wsl(windows_command):
    """将Windows命令转换为WSL命令"""
    if windows_command.startswith('python "'):
        # 提取Python脚本路径
        script_path = windows_command[8:-1]  # 移除'python "'和结尾的'"'
        wsl_script_path = convert_windows_to_wsl_path(script_path)

        # 返回WSL命令
        return f'python "{wsl_script_path}"'
    else:
        # 其他命令保持不变
        return windows_command

def sync_to_wsl():
    """同步配置到WSL"""
    if not WINDOWS_SETTINGS.exists():
        print(f"错误: Windows配置文件不存在: {WINDOWS_SETTINGS}")
        return False

    try:
        # 读取Windows配置
        with open(WINDOWS_SETTINGS, 'r', encoding='utf-8') as f:
            config = json.load(f)

        # 转换hook命令中的路径
        if 'hooks' in config:
            for event_name, event_hooks in config['hooks'].items():
                for hook_group in event_hooks:
                    if 'hooks' in hook_group:
                        for hook in hook_group['hooks']:
                            if hook.get('type') == 'command' and 'command' in hook:
                                windows_cmd = hook['command']
                                wsl_cmd = convert_command_for_wsl(windows_cmd)
                                hook['command'] = wsl_cmd
                                print(f"转换命令: {windows_cmd[:50]}... → {wsl_cmd[:50]}...")

        # 创建WSL配置目录
        wsl_settings_path = WSL_SETTINGS
        wsl_dir = PurePosixPath(wsl_settings_path).parent

        # 使用wsl命令创建目录和文件
        os.system(f'wsl mkdir -p "{wsl_dir}"')

        # 写入WSL配置
        temp_file = "temp_wsl_settings.json"
        with open(temp_file, 'w', encoding='utf-8') as f:
            json.dump(config, f, ensure_ascii=False, indent=2)

        # 复制到WSL
        os.system(f'wsl cp "{temp_file}" "{wsl_settings_path}"')
        os.remove(temp_file)

        print(f"[OK] 配置已同步到WSL: {wsl_settings_path}")
        return True

    except Exception as e:
        print(f"[ERROR] 同步失败: {e}")
        return False

def create_wsl_hook_script():
    """创建WSL专用的hook脚本（处理WSL路径）"""
    wsl_script_content = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WSL Claude Code Token检查Hook

适配WSL环境的token检查脚本
"""
import sys
import json
import os

# WSL项目路径
PROJECT_ROOT = "/mnt/d/OpenClaw/JobsOfAndy"
sys.path.insert(0, f"{PROJECT_ROOT}/MultiLLMSearch/scripts")

try:
    from token_segmenter import TokenSegmenter
    TOKEN_SEGMENTER_AVAILABLE = True
except ImportError:
    TOKEN_SEGMENTER_AVAILABLE = False

def estimate_tokens_simple(text):
    """简单估算token数"""
    if not text:
        return 0
    chinese_chars = sum(1 for c in text if '一' <= c <= '鿿')
    other_chars = len(text) - chinese_chars
    return int(chinese_chars * 1.3 + other_chars * 0.25) + 10

def main():
    try:
        input_data = sys.stdin.read()
        if not input_data:
            print(json.dumps({"continue": True}))
            return

        hook_input = json.loads(input_data) if input_data.strip() else {}

        # 调试输出
        debug_file = "/tmp/claude_hook_debug.json"
        with open(debug_file, 'w', encoding='utf-8') as f:
            json.dump(hook_input, f, ensure_ascii=False, indent=2)

        # 提取用户输入
        user_input = None
        for field in ['user_input', 'input', 'text', 'prompt', 'message']:
            if field in hook_input:
                user_input = hook_input[field]
                break

        if user_input is None:
            print(json.dumps({"continue": True}))
            return

        # Token检查
        if TOKEN_SEGMENTER_AVAILABLE:
            model_name = "claude-opus-4-6"
            needs_segment, estimated_tokens, safe_limit = TokenSegmenter.needs_segmentation(user_input, model_name)

            if needs_segment:
                num_segments = (estimated_tokens + 70000 - 1) // 70000
                message = f"⚠️ 输入文本过长：约{estimated_tokens:,} tokens，超过安全限制{safe_limit:,}。\\n"
                message += f"建议分成{num_segments}段发送，每段不超过70K tokens。\\n"
                message += "**解决方法**：使用分段功能或缩短文本。"

                print(json.dumps({
                    "systemMessage": message,
                    "continue": True
                }))
                return

        # 简单检查
        estimated = estimate_tokens_simple(user_input)
        if estimated > 72960:
            num_segments = (estimated + 70000 - 1) // 70000
            message = f"⚠️ 输入文本可能过长：约{estimated:,} tokens。\\n"
            message += f"建议分成{num_segments}段发送。"

            print(json.dumps({
                "systemMessage": message,
                "continue": True
            }))
            return

        print(json.dumps({"continue": True}))

    except Exception as e:
        print(json.dumps({"continue": True}))

if __name__ == "__main__":
    main()
'''

    wsl_script_path = "D:/OpenClaw/JobsOfAndy/claude_token_hook_wsl.py"
    with open(wsl_script_path, 'w', encoding='utf-8') as f:
        f.write(wsl_script_content)

    print(f"[OK] 创建WSL hook脚本: {wsl_script_path}")
    return wsl_script_path

def main():
    """主函数"""
    print("=" * 60)
    print("Claude Code配置同步工具 - Windows → WSL")
    print("=" * 60)

    # 1. 创建WSL专用hook脚本
    print("\n1. 创建WSL专用hook脚本...")
    wsl_script = create_wsl_hook_script()

    # 2. 同步配置到WSL
    print("\n2. 同步配置到WSL...")
    if sync_to_wsl():
        print("\n[OK] 同步完成！")
        print("\n下一步操作：")
        print("1. 在WSL中重启Claude Code使配置生效")
        print("2. 测试WSL端的token检查功能")
        print("3. 如需调整WSL用户名，请修改脚本中的WSL_HOME变量")
    else:
        print("\n[ERROR] 同步失败，请手动操作")
        print("\n手动同步步骤：")
        print(f"1. 复制 {WINDOWS_SETTINGS} 到WSL的 ~/.claude/settings.json")
        print("2. 修改hook命令中的路径为WSL格式")
        print("3. 确保WSL可以访问项目目录 /mnt/d/OpenClaw/JobsOfAndy")

if __name__ == "__main__":
    main()