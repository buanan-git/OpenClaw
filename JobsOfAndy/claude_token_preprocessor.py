#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Claude Code Token 预处理器

功能：
1. 检查输入文本的token数量
2. 如果超过限制，自动分段并生成分段提示
3. 输出处理后的文本或分段信息

使用方式：
作为Claude Code hook调用，或直接命令行调用
"""

import sys
import os
import json
import tempfile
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
        print("警告: 无法导入TokenSegmenter，请确保MultiLLMSearch/scripts在Python路径中", file=sys.stderr)

def estimate_tokens_simple(text: str) -> int:
    """简单估算token数（后备方案）"""
    # 中文字符 ≈ 1.3 tokens，英文字符 ≈ 0.25 tokens
    chinese_chars = sum(1 for c in text if '一' <= c <= '鿿')
    other_chars = len(text) - chinese_chars
    return int(chinese_chars * 1.3 + other_chars * 0.25) + 10

def preprocess_input(input_text: str, model_name: str = "claude-opus-4-6", max_tokens: int = 72960):
    """
    预处理输入文本

    参数:
        input_text: 输入文本
        model_name: 模型名称
        max_tokens: 最大token限制（默认安全限制72960）

    返回:
        dict: 处理结果
    """
    if not TOKEN_SEGMENTER_AVAILABLE:
        # 使用简单估算
        estimated = estimate_tokens_simple(input_text)
        needs_segment = estimated > max_tokens
        return {
            "needs_segmentation": needs_segment,
            "estimated_tokens": estimated,
            "max_tokens": max_tokens,
            "segments": [],
            "error": "TokenSegmenter不可用，使用简单估算"
        }

    try:
        # 检查是否需要分段
        needs_segment, estimated_tokens, safe_limit = TokenSegmenter.needs_segmentation(input_text, model_name)

        if not needs_segment:
            return {
                "needs_segmentation": False,
                "estimated_tokens": estimated_tokens,
                "max_tokens": safe_limit,
                "segments": [{"text": input_text, "estimated_tokens": estimated_tokens}],
                "original_text": input_text
            }

        # 智能分段
        segments = TokenSegmenter.smart_segment(input_text, model_name)

        # 为每段添加上下文提示
        processed_segments = []
        for i, segment in enumerate(segments):
            segment_info = {
                "segment_index": i,
                "total_segments": len(segments),
                "text": segment["text"],
                "estimated_tokens": segment["estimated_tokens"],
                "context_hint": segment["context_hint"]
            }
            processed_segments.append(segment_info)

        return {
            "needs_segmentation": True,
            "estimated_tokens": estimated_tokens,
            "max_tokens": safe_limit,
            "segments": processed_segments,
            "original_text": input_text,
            "segment_count": len(segments)
        }

    except Exception as e:
        return {
            "error": str(e),
            "needs_segmentation": False,
            "estimated_tokens": estimate_tokens_simple(input_text),
            "max_tokens": max_tokens,
            "segments": []
        }

def create_segmented_prompts(segments, base_prompt_template="{text}"):
    """创建分段提示词"""
    prompts = []
    for i, segment in enumerate(segments):
        if segment["total_segments"] == 1:
            prompt = base_prompt_template.replace("{text}", segment["text"])
        elif i == 0:
            # 第一段
            context = f"[这是长文本的第1部分，共{segment['total_segments']}部分。请先理解这部分内容，稍后我会发送后续部分。]\n\n{segment['text']}"
            prompt = base_prompt_template.replace("{text}", context)
        elif i == segment["total_segments"] - 1:
            # 最后一段
            context = f"[这是长文本的最后一部分（第{i+1}/{segment['total_segments']}部分）。请结合之前的所有部分，给出完整回答。]\n\n{segment['text']}"
            prompt = base_prompt_template.replace("{text}", context)
        else:
            # 中间段
            context = f"[这是长文本的第{i+1}部分，共{segment['total_segments']}部分（继续）。]\n\n{segment['text']}"
            prompt = base_prompt_template.replace("{text}", context)

        prompts.append({
            "segment_index": i,
            "prompt": prompt,
            "estimated_tokens": segment["estimated_tokens"]
        })

    return prompts

def main():
    """主函数：命令行接口"""
    if len(sys.argv) < 2:
        # 从标准输入读取
        input_text = sys.stdin.read()
    else:
        # 第一个参数是文本或文件路径
        arg = sys.argv[1]
        if os.path.exists(arg):
            with open(arg, 'r', encoding='utf-8') as f:
                input_text = f.read()
        else:
            input_text = arg

    # 获取模型名称（如果提供）
    model_name = "claude-opus-4-6"
    if len(sys.argv) >= 3:
        model_name = sys.argv[2]

    # 预处理
    result = preprocess_input(input_text, model_name)

    # 输出JSON结果
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()