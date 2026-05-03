#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Claude Code Token检查Hook

从UserPromptSubmit hook调用，检查用户输入的token数量。
如果超过限制，向用户显示警告消息。

Hook输入JSON格式（推测）：
{
  "session_id": "...",
  "user_input": "用户输入的文本"
}

Hook输出JSON：
{
  "systemMessage": "显示给用户的消息",
  "continue": true/false,
  "stopReason": "如果continue=false时的原因"
}
"""

import sys
import json
import os
import re
from pathlib import Path

# 添加项目路径
project_root = Path(__file__).parent
multi_search_path = project_root / "MultiLLMSearch" / "scripts"
if multi_search_path.exists():
    sys.path.insert(0, str(multi_search_path.parent.parent))
    sys.path.insert(0, str(multi_search_path))

try:
    from scripts.token_segmenter import TokenSegmenter
    TOKEN_SEGMENTER_AVAILABLE = True
except ImportError:
    # 尝试直接导入
    try:
        from token_segmenter import TokenSegmenter
        TOKEN_SEGMENTER_AVAILABLE = True
    except ImportError:
        TOKEN_SEGMENTER_AVAILABLE = False

def estimate_tokens_simple(text: str) -> int:
    """改进的token估算（与token_segmenter.py保持一致）"""
    if not text:
        return 0

    # 使用token_segmenter.py中的算法
    chinese_chars = len(re.findall(r'[一-鿿]', text))
    english_letters = len(re.findall(r'[a-zA-Z]', text))
    digits = len(re.findall(r'\d', text))
    punctuation = len(re.findall(r'[^\w\s一-鿿]', text))
    whitespace = len(re.findall(r'\s', text))

    # 估算token数
    tokens = (
        chinese_chars * 1.3 +          # 中文字符
        (english_letters + digits) * 0.25 +  # 英文/数字
        punctuation * 0.3 +            # 标点符号
        whitespace * 0.5               # 空格/换行
    )

    # 添加10%安全余量以应对估算误差
    tokens_with_margin = tokens * 1.1

    return int(tokens_with_margin) + 10  # 添加基础开销

def main():
    """主函数：从stdin读取hook输入，处理并输出JSON结果"""
    try:
        # 读取stdin中的hook输入JSON
        input_data = sys.stdin.read()
        if not input_data:
            # 无输入，返回空结果
            print(json.dumps({"continue": True}))
            return

        # 解析JSON
        try:
            hook_input = json.loads(input_data)
        except json.JSONDecodeError:
            # 如果无法解析，可能是其他格式，直接返回
            print(json.dumps({"continue": True}))
            return

        # 记录接收到的数据用于调试
        debug_file = "C:\\Users\\buanan\\claude_hook_debug.json"
        try:
            with open(debug_file, 'w', encoding='utf-8', errors='replace') as f:
                json.dump(hook_input, f, ensure_ascii=False, indent=2)
        except Exception as e:
            # 如果JSON序列化失败，记录原始文本
            with open(debug_file, 'w', encoding='utf-8', errors='replace') as f:
                f.write(f"JSON序列化失败: {str(e)}\n原始数据: {input_data[:200]}")

        # 提取用户输入
        # 尝试几种可能的字段名
        user_input = None
        possible_fields = ['user_input', 'input', 'text', 'prompt', 'message']

        for field in possible_fields:
            if field in hook_input:
                user_input = hook_input[field]
                break

        # 如果找不到用户输入，检查是否有嵌套结构
        if user_input is None and 'user_input' not in hook_input:
            # 可能是其他格式，尝试查找任何字符串字段
            for key, value in hook_input.items():
                if isinstance(value, str) and len(value) > 10:
                    user_input = value
                    break

        if user_input is None:
            # 无法找到用户输入，继续正常流程
            print(json.dumps({"continue": True}))
            return

        # 估算token数并检查是否需要分段
        model_name = "claude-opus-4-6"  # 默认模型（claude系列，oneapi-comate网关限制97280）
        estimated_tokens = 0
        safe_limit = 82688  # 保守默认值：97280 * 0.85（仅当 TokenSegmenter 不可用时的后备）
        needs_segment = False

        try:
            # 尝试获取模型名称（如果hook输入中包含）
            if isinstance(hook_input, dict):
                # 检查是否有模型信息
                for key in ['model', 'model_name', 'modelName']:
                    if key in hook_input:
                        model_name = hook_input[key]
                        break
        except:
            pass

        # 使用TokenSegmenter如果可用
        if TOKEN_SEGMENTER_AVAILABLE:
            try:
                needs_segment, estimated_tokens, safe_limit = TokenSegmenter.needs_segmentation(user_input, model_name)
            except Exception as e:
                # TokenSegmenter出错，使用简单估算
                print(f"TokenSegmenter错误: {e}", file=sys.stderr)
                TOKEN_SEGMENTER_AVAILABLE = False

        # 如果TokenSegmenter不可用或出错，使用简单估算
        if not TOKEN_SEGMENTER_AVAILABLE or estimated_tokens == 0:
            estimated_tokens = estimate_tokens_simple(user_input)
            # 计算安全限制
            try:
                if TOKEN_SEGMENTER_AVAILABLE:
                    safe_limit = TokenSegmenter.calculate_safe_limit(model_name)
                else:
                    safe_limit = 82688  # 保守值：97280 * 0.85（后备，用于Claude系列）
            except:
                safe_limit = 82688

            needs_segment = estimated_tokens > safe_limit

        # 检查是否需要分段
        if needs_segment:
            # 计算分段细节
            max_tokens_per_segment = 80000  # 安全边界
            if estimated_tokens > max_tokens_per_segment:
                num_segments = (estimated_tokens + max_tokens_per_segment - 1) // max_tokens_per_segment
            else:
                num_segments = 2  # 至少分成2段

            # 提供详细的分段指导
            message = f"⚠️ **输入文本过长警告**\n\n"
            message += f"**估算token数**: {estimated_tokens:,}\n"
            message += f"**安全限制**: {safe_limit:,} (模型: {model_name})\n"
            message += f"**超出限制**: {estimated_tokens - safe_limit:,} tokens\n\n"
            message += f"**建议分成{num_segments}段发送**，每段不超过80K tokens。\n\n"
            message += "**分段方法**:\n"
            message += "1. **手动分段**: 将文本复制到编辑器中，按逻辑段落分割\n"
            message += "2. **智能分段**: 使用 MultiLLMSearch/scripts/token_segmenter.py 自动分段\n"
            message += "3. **总结压缩**: 提取关键信息，减少冗余内容\n\n"
            message += "**自动化任务处理**:\n"
            message += "如需自动化处理长文本，请修改脚本以集成token_segmenter.py的分段功能。"

            # 对于自动化任务，建议继续但提供警告
            # 对于手动输入，用户可以选择取消
            print(json.dumps({
                "systemMessage": message,
                "continue": True  # 允许继续，但用户会看到警告
            }))
            return

        # 未超过限制，继续正常流程
        print(json.dumps({"continue": True}))

    except Exception as e:
        # 任何异常都不应阻塞用户
        error_file = "C:\\Users\\buanan\\claude_hook_error.txt"
        with open(error_file, 'w', encoding='utf-8') as f:
            f.write(f"Hook错误: {str(e)}")

        print(json.dumps({"continue": True}))

if __name__ == "__main__":
    main()