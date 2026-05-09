#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Claude API安全发送器 - Token分段集成

将长文本自动分段，避免97280 token限制错误。
适用于协同测试流程中的自动化API调用。

使用方法:
1. 导入本模块
2. 替换直接API调用为safe_send_to_claude()
3. 配置模型名称和API端点

集成示例:
    from claude_token_safe_sender import safe_send_to_claude

    # 原调用
    # response = requests.post(api_url, json={"prompt": long_text})

    # 新调用
    response = safe_send_to_claude(
        text=long_text,
        model_name="claude-opus-4-6",
        api_endpoint="https://api.anthropic.com/v1/messages",
        api_key="your-api-key"
    )
"""

import json
import requests
from typing import Dict, List, Any, Optional
import sys
import os

# 添加项目路径以导入token_segmenter
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "MultiLLMSearch", "scripts"))
try:
    from token_segmenter import TokenSegmenter
    TOKEN_SEGMENTER_AVAILABLE = True
except ImportError:
    # 尝试直接导入
    try:
        from scripts.token_segmenter import TokenSegmenter
        TOKEN_SEGMENTER_AVAILABLE = True
    except ImportError:
        print("警告: 无法导入token_segmenter，将使用简单分段")
        TOKEN_SEGMENTER_AVAILABLE = False

class ClaudeAPISafeSender:
    """Claude API安全发送器（自动处理token分段）"""

    def __init__(self, api_endpoint: str, api_key: str, default_model: str = "claude-opus-4-6"):
        self.api_endpoint = api_endpoint
        self.api_key = api_key
        self.default_model = default_model
        self.headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "Anthropic-Version": "2023-06-01"
        }

    def estimate_tokens_simple(self, text: str) -> int:
        """简单token估算（后备方案）"""
        if not text:
            return 0

        import re
        chinese_chars = len(re.findall(r'[一-鿿]', text))
        english_letters = len(re.findall(r'[a-zA-Z]', text))
        digits = len(re.findall(r'\d', text))
        punctuation = len(re.findall(r'[^\w\s一-鿿]', text))
        whitespace = len(re.findall(r'\s', text))

        tokens = (
            chinese_chars * 1.3 +
            (english_letters + digits) * 0.25 +
            punctuation * 0.3 +
            whitespace * 0.5
        )

        return int(tokens * 1.1) + 10

    def send_single_request(self, prompt: str, model_name: str = None) -> Dict[str, Any]:
        """发送单个API请求"""
        if model_name is None:
            model_name = self.default_model

        payload = {
            "model": model_name,
            "max_tokens": 4096,
            "messages": [{"role": "user", "content": prompt}]
        }

        try:
            response = requests.post(
                self.api_endpoint,
                headers=self.headers,
                json=payload,
                timeout=60
            )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            return {"error": str(e), "success": False}

    def safe_send(self, text: str, model_name: str = None) -> Dict[str, Any]:
        """
        安全发送文本，自动处理分段

        返回:
            {
                "success": True/False,
                "responses": [分段响应列表],
                "merged_text": 合并后的文本,
                "segment_info": 分段信息
            }
        """
        if model_name is None:
            model_name = self.default_model

        # 检查是否需要分段
        if TOKEN_SEGMENTER_AVAILABLE:
            try:
                needs_segment, estimated, safe_limit = TokenSegmenter.needs_segmentation(text, model_name)

                if not needs_segment:
                    # 直接发送
                    response = self.send_single_request(text, model_name)
                    return {
                        "success": "error" not in response,
                        "responses": [response],
                        "merged_text": response.get("content", "") if "error" not in response else "",
                        "segment_info": {"total_segments": 1, "estimated_tokens": estimated}
                    }

                # 智能分段
                segments = TokenSegmenter.smart_segment(text, model_name)
                segmented_prompts = TokenSegmenter.create_segmented_prompt(
                    "请处理以下文本：{text}",
                    segments,
                    model_name
                )

                # 发送各分段
                responses = []
                for i, prompt_info in enumerate(segmented_prompts):
                    print(f"发送分段 {i+1}/{len(segmented_prompts)} ({prompt_info['segment_info']['estimated_tokens']} tokens)")
                    response = self.send_single_request(prompt_info["prompt"], model_name)
                    responses.append({
                        "segment_index": i,
                        "response": response,
                        "success": "error" not in response,
                        "is_first": prompt_info.get("is_first", False),
                        "is_last": prompt_info.get("is_last", False)
                    })

                # 合并响应
                merged_result = TokenSegmenter.merge_segmented_responses(responses, segments)

                return {
                    "success": merged_result.get("complete", False),
                    "responses": responses,
                    "merged_text": merged_result.get("merged_text", ""),
                    "segment_info": {
                        "total_segments": len(segments),
                        "segments_sent": len(responses),
                        "estimated_tokens": estimated,
                        "safe_limit": safe_limit
                    }
                }

            except Exception as e:
                print(f"TokenSegmenter错误: {e}")
                # 降级到简单逻辑

        # 后备方案：简单估算和分段
        # 注意：不同模型的上下文窗口差异巨大（97K~384K），此处使用保守的 Claude 网关限制
        estimated = self.estimate_tokens_simple(text)
        safe_limit = 82688  # 保守值：97280 * 0.85（Claude 系列在 oneapi-comate 网关的限制）

        if estimated <= safe_limit:
            response = self.send_single_request(text, model_name)
            return {
                "success": "error" not in response,
                "responses": [response],
                "merged_text": response.get("content", "") if "error" not in response else "",
                "segment_info": {"total_segments": 1, "estimated_tokens": estimated}
            }

        # 需要分段但无法使用智能分段
        # 简单按字符分割
        print(f"警告: 文本过长 ({estimated:,} tokens > {safe_limit:,})，使用简单分段")
        max_chars_per_segment = 80000  # 估算

        # 计算分段数
        chars_per_token = 1.5
        chars_per_segment = int(safe_limit * chars_per_token)
        segments = []

        for i in range(0, len(text), chars_per_segment):
            segment_text = text[i:i+chars_per_segment]
            segments.append({
                "text": segment_text,
                "segment_index": len(segments),
                "total_segments": (len(text) + chars_per_segment - 1) // chars_per_segment,
                "estimated_tokens": self.estimate_tokens_simple(segment_text)
            })

        # 发送各分段
        responses = []
        for i, segment in enumerate(segments):
            if i == 0:
                prompt = f"这是长文本的第1部分，共{segment['total_segments']}部分。请先理解这部分内容，稍后我会发送后续部分。\n\n{segment['text']}"
            elif i == len(segments) - 1:
                prompt = f"这是长文本的最后一部分（第{i+1}/{segment['total_segments']}部分）。请结合之前的所有部分，给出完整回答。\n\n{segment['text']}"
            else:
                prompt = f"这是长文本的第{i+1}部分，共{segment['total_segments']}部分（继续）。\n\n{segment['text']}"

            print(f"发送简单分段 {i+1}/{len(segments)}")
            response = self.send_single_request(prompt, model_name)
            responses.append({
                "segment_index": i,
                "response": response,
                "success": "error" not in response
            })

        # 简单合并
        merged_parts = []
        for resp in responses:
            if resp["success"]:
                merged_parts.append(resp["response"].get("content", ""))

        return {
            "success": len([r for r in responses if r["success"]]) > 0,
            "responses": responses,
            "merged_text": "\n\n---\n\n".join(merged_parts),
            "segment_info": {
                "total_segments": len(segments),
                "segments_sent": len(responses),
                "estimated_tokens": estimated,
                "safe_limit": safe_limit,
                "warning": "使用简单分段，可能丢失上下文连贯性"
            }
        }


# 便捷函数
def safe_send_to_claude(text: str, api_endpoint: str, api_key: str,
                        model_name: str = "claude-opus-4-6") -> Dict[str, Any]:
    """便捷函数：安全发送文本到Claude API"""
    sender = ClaudeAPISafeSender(api_endpoint, api_key, model_name)
    return sender.safe_send(text, model_name)


# 测试函数
def test_safe_sender():
    """测试安全发送器"""
    # 使用模拟文本
    test_text = "这是一个测试文本。" * 10000  # 约200K tokens

    print("测试安全发送器...")
    print(f"测试文本长度: {len(test_text)} 字符")

    # 估算token
    sender = ClaudeAPISafeSender("https://api.anthropic.com/v1/messages", "test-key")
    estimated = sender.estimate_tokens_simple(test_text)
    print(f"估算token数: {estimated:,}")

    # 测试分段逻辑（不实际发送API请求）
    if TOKEN_SEGMENTER_AVAILABLE:
        try:
            needs_segment, estimated, safe_limit = TokenSegmenter.needs_segmentation(test_text, "claude-opus-4-6")
            print(f"需要分段: {needs_segment}")
            print(f"安全限制: {safe_limit:,}")

            if needs_segment:
                segments = TokenSegmenter.smart_segment(test_text, "claude-opus-4-6")
                print(f"智能分段数: {len(segments)}")
                for i, seg in enumerate(segments[:3]):
                    print(f"  段{i+1}: {seg['estimated_tokens']:,} tokens")
                if len(segments) > 3:
                    print(f"  ... 还有{len(segments)-3}段")
        except Exception as e:
            print(f"TokenSegmenter测试错误: {e}")

    print("测试完成（无实际API调用）")


if __name__ == "__main__":
    test_safe_sender()