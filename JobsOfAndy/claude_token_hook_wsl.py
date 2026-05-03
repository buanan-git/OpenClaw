#!/usr/bin/env python3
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
        try:
            with open(debug_file, 'w', encoding='utf-8', errors='replace') as f:
                json.dump(hook_input, f, ensure_ascii=False, indent=2)
        except Exception as e:
            # 如果JSON序列化失败，记录原始文本
            with open(debug_file, 'w', encoding='utf-8', errors='replace') as f:
                f.write(f"JSON序列化失败: {str(e)}\n原始数据: {input_data[:200]}")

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
                message = f"⚠️ 输入文本过长：约{estimated_tokens:,} tokens，超过安全限制{safe_limit:,}。\n"
                message += f"建议分成{num_segments}段发送，每段不超过70K tokens。\n"
                message += "**解决方法**：使用分段功能或缩短文本。"

                print(json.dumps({
                    "systemMessage": message,
                    "continue": True
                }))
                return

        # 简单检查（仅后备：TokenSegmenter不可用时使用保守的Claude网关限制）
        estimated = estimate_tokens_simple(user_input)
        if estimated > 82688:  # 保守值：97280 * 0.85
            num_segments = (estimated + 70000 - 1) // 70000
            message = f"⚠️ 输入文本可能过长：约{estimated:,} tokens。\n"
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
