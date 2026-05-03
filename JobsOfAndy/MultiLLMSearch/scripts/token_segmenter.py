#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Token处理工具 - 智能分段与限制管理

功能：
1. Token数量估算（中文优化版）
2. 长文本智能分段
3. 模型限制检查
4. 安全边界管理
"""

import re
import math
from typing import List, Dict, Any, Optional, Tuple
import json

class TokenSegmenter:
    """智能Token分段处理器"""

    # 模型token限制配置（基于 2026-05-02 实测数据）
    # 注意：这些限制来自 oneapi-comate 网关的 per-model 配置，非统一限制。
    # 各模型上下文窗口上限差异巨大（97K~384K），必须按模型分别配置。
    # 实测方法：逐级增加输入长度，观察 API 返回的 finish_reason / error 确定精确上限。
    MODEL_LIMITS = {
        # === Claude系列 - oneapi-comate网关限制 97280 tokens ===
        # Claude 原生支持 200K，但网关配置了较低的 97280 限制
        "claude-opus-4-6": {"max_tokens": 97280, "safety_margin": 0.85},
        "claude-sonnet-4-6": {"max_tokens": 97280, "safety_margin": 0.85},
        "claude-haiku-4-5": {"max_tokens": 97280, "safety_margin": 0.85},
        "claude": {"max_tokens": 97280, "safety_margin": 0.85},  # Claude系列通用catch-all

        # === DeepSeek系列 ===
        # V3.2: 网关字符级限制 393216 characters，约折合 262K tokens（显式拒绝，含错误提示）
        "deepseek-v3.2": {"max_tokens": 262000, "safety_margin": 0.85},
        # V4-Pro: 实测 prompt_tokens cap ~202,746（静默截断，response content=None）
        "DeepSeek-V4-Pro": {"max_tokens": 203000, "safety_margin": 0.85},
        # V4-Flash: 实测 prompt_tokens cap 383,994 ≈ 384K（静默截断，completion 为 0）
        "DeepSeek-V4-Flash": {"max_tokens": 384000, "safety_margin": 0.85},
        "deepseek": {"max_tokens": 262000, "safety_margin": 0.85},  # DeepSeek系列通用catch-all

        # === Kimi系列 ===
        # K2.6: 实测上限 262144 tokens（显式拒绝，超过返回 400 错误）
        "Kimi-K2.6": {"max_tokens": 262144, "safety_margin": 0.85},
        "kimi": {"max_tokens": 262144, "safety_margin": 0.85},  # Kimi系列通用catch-all

        # === GLM系列 ===
        # GLM-5.1: 实测上限 ~160K tokens（显式拒绝，error code 1210）
        "GLM-5.1": {"max_tokens": 160000, "safety_margin": 0.85},
        "glm": {"max_tokens": 160000, "safety_margin": 0.85},  # GLM系列通用catch-all

        # === MiniMax系列 ===
        # M2.7: 实测上限 ~260K tokens（显式拒绝，error code 2013）
        "MiniMax-M2.7": {"max_tokens": 260000, "safety_margin": 0.85},
        "minimax": {"max_tokens": 260000, "safety_margin": 0.85},  # MiniMax系列通用catch-all

        # === MiMo系列 ===
        # V2.5: 推测 128K tokens（未实测，保守值）
        "MiMo-V2.5": {"max_tokens": 128000, "safety_margin": 0.85},

        # === 默认保守值（对标 Claude 的网关限制） ===
        "default": {"max_tokens": 97280, "safety_margin": 0.85}
    }

    # 分段配置
    SEGMENT_CONFIG = {
        "max_tokens_per_segment": 120000,  # 每段最大token数（受模型safe_limit限制，Claude约82K，DS4F约326K）
        "overlap_tokens": 500,           # 段间重叠token数
        "min_segment_tokens": 1000,      # 最小段token数
        "prefer_boundary_chars": [". ", "。", "! ", "！", "? ", "？", "\n\n", "\n", " "]
    }

    @staticmethod
    def estimate_tokens_chinese(text: str) -> int:
        """
        估算中文文本的token数量（优化版）

        估算规则：
        - 中文字符：每个 ≈ 1.3 tokens
        - 英文字母/数字：每4个字符 ≈ 1 token
        - 标点符号：每个 ≈ 0.3 tokens
        - 空格/换行：每2个 ≈ 1 token

        注意：实际token数可能因tokenizer不同而有差异，添加10%安全余量
        """
        if not text:
            return 0

        # 统计各类字符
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

    @staticmethod
    def get_model_limit(model_name: str) -> Dict[str, Any]:
        """获取模型token限制配置"""
        # 规范化模型名称：转换为小写，替换空格为连字符
        normalized = model_name.lower().replace(" ", "-").replace("_", "-")

        # 尝试精确匹配
        for key, limit in TokenSegmenter.MODEL_LIMITS.items():
            if key.lower() == normalized:
                return limit.copy()

        # 尝试部分匹配
        for key, limit in TokenSegmenter.MODEL_LIMITS.items():
            if key.lower() in normalized or normalized in key.lower():
                return limit.copy()

        # 尝试按关键字匹配
        keywords = ["deepseek", "kimi", "glm", "minimax", "claude"]
        for keyword in keywords:
            if keyword in normalized:
                for key, limit in TokenSegmenter.MODEL_LIMITS.items():
                    if keyword in key.lower():
                        return limit.copy()

        return TokenSegmenter.MODEL_LIMITS["default"].copy()

    @staticmethod
    def calculate_safe_limit(model_name: str) -> int:
        """计算模型的安全token限制（考虑安全边界）"""
        limit_config = TokenSegmenter.get_model_limit(model_name)
        max_tokens = limit_config["max_tokens"]
        safety_margin = limit_config["safety_margin"]

        return int(max_tokens * safety_margin)

    @staticmethod
    def needs_segmentation(text: str, model_name: str) -> Tuple[bool, int, int]:
        """
        检查文本是否需要分段

        返回: (是否需要分段, 估算token数, 安全限制)
        """
        estimated_tokens = TokenSegmenter.estimate_tokens_chinese(text)
        safe_limit = TokenSegmenter.calculate_safe_limit(model_name)

        needs_segment = estimated_tokens > safe_limit

        return needs_segment, estimated_tokens, safe_limit

    @staticmethod
    def smart_segment(text: str, model_name: str,
                     max_tokens_per_segment: Optional[int] = None,
                     overlap_tokens: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        智能文本分段

        参数:
            text: 原始文本
            model_name: 模型名称
            max_tokens_per_segment: 每段最大token数（默认使用配置）
            overlap_tokens: 重叠token数（默认使用配置）

        返回:
            分段列表，每个元素包含:
            {
                "text": 分段文本,
                "segment_index": 分段索引,
                "total_segments": 总段数,
                "estimated_tokens": 估算token数,
                "context_hint": 上下文提示
            }
        """
        if not text:
            return []

        # 使用配置或参数
        config = TokenSegmenter.SEGMENT_CONFIG.copy()
        if max_tokens_per_segment is not None:
            config["max_tokens_per_segment"] = max_tokens_per_segment
        if overlap_tokens is not None:
            config["overlap_tokens"] = overlap_tokens

        # 估算总token数
        total_tokens = TokenSegmenter.estimate_tokens_chinese(text)
        safe_limit = TokenSegmenter.calculate_safe_limit(model_name)

        # 如果未超过安全限制，直接返回
        if total_tokens <= safe_limit:
            return [{
                "text": text,
                "segment_index": 0,
                "total_segments": 1,
                "estimated_tokens": total_tokens,
                "context_hint": "完整文本"
            }]

        # 计算需要分段数（考虑重叠）
        max_per_segment = min(config["max_tokens_per_segment"], safe_limit)
        effective_segment_size = max_per_segment - config["overlap_tokens"]

        if effective_segment_size <= 0:
            raise ValueError("分段大小必须大于重叠token数")

        num_segments = math.ceil(total_tokens / effective_segment_size)

        # 如果分段数过多，调整分段大小
        if num_segments > 10:  # 最多10段
            num_segments = 10
            effective_segment_size = math.ceil(total_tokens / num_segments)
            max_per_segment = effective_segment_size + config["overlap_tokens"]

        # 按单词/字符分割（优先保持完整性）
        segments = []

        # 方法1：尝试按句子分割
        sentences = re.split(r'(?<=[。！？\.\!\?])\s*', text)

        current_segment = ""
        current_tokens = 0
        segment_index = 0

        for i, sentence in enumerate(sentences):
            if not sentence.strip():
                continue

            sentence_tokens = TokenSegmenter.estimate_tokens_chinese(sentence)

            # 如果单句就超过限制，需要进一步分割
            if sentence_tokens > max_per_segment:
                # 按逗号分割
                clauses = re.split(r'(?<=[，,；;])\s*', sentence)
                for clause in clauses:
                    clause_tokens = TokenSegmenter.estimate_tokens_chinese(clause)

                    if current_tokens + clause_tokens > max_per_segment and current_segment:
                        # 保存当前段
                        segments.append({
                            "text": current_segment.strip(),
                            "segment_index": segment_index,
                            "total_segments": 0,  # 稍后更新
                            "estimated_tokens": current_tokens,
                            "context_hint": f"第{segment_index + 1}段/共{len(sentences)}句"
                        })
                        segment_index += 1
                        current_segment = clause
                        current_tokens = clause_tokens
                    else:
                        current_segment += clause
                        current_tokens += clause_tokens
            else:
                # 正常句子处理
                if current_tokens + sentence_tokens > max_per_segment and current_segment:
                    # 保存当前段
                    segments.append({
                        "text": current_segment.strip(),
                        "segment_index": segment_index,
                        "total_segments": 0,  # 稍后更新
                        "estimated_tokens": current_tokens,
                        "context_hint": f"第{segment_index + 1}段/共{len(sentences)}句"
                    })
                    segment_index += 1
                    current_segment = sentence
                    current_tokens = sentence_tokens
                else:
                    current_segment += sentence
                    current_tokens += sentence_tokens

        # 添加最后一段
        if current_segment:
            segments.append({
                "text": current_segment.strip(),
                "segment_index": segment_index,
                "total_segments": 0,  # 稍后更新
                "estimated_tokens": current_tokens,
                "context_hint": f"第{segment_index + 1}段/共{len(sentences)}句"
            })

        # 更新总段数
        total_segments = len(segments)
        for segment in segments:
            segment["total_segments"] = total_segments

        # 如果分段还是太多，使用简单分割作为后备
        if total_segments > 20:
            segments = TokenSegmenter.simple_segment(text, max_per_segment)

        return segments

    @staticmethod
    def simple_segment(text: str, max_tokens_per_segment: int) -> List[Dict[str, Any]]:
        """简单文本分段（后备方案）"""
        if not text:
            return []

        # 按字符分割（确保每段不超过限制）
        chars_per_token = 1.5  # 估算：1.5个字符 ≈ 1个token
        chars_per_segment = int(max_tokens_per_segment * chars_per_token)

        segments = []
        total_chars = len(text)
        num_segments = math.ceil(total_chars / chars_per_segment)

        for i in range(num_segments):
            start = i * chars_per_segment
            end = min(start + chars_per_segment, total_chars)

            segment_text = text[start:end]

            # 尝试在边界处调整
            if i < num_segments - 1 and end < total_chars:
                # 查找最近的边界字符
                for boundary in ["\n", "。", ".", " ", "，", ","]:
                    boundary_pos = segment_text.rfind(boundary)
                    if boundary_pos > len(segment_text) * 0.7:  # 在后30%找到
                        segment_text = segment_text[:boundary_pos + len(boundary)]
                        break

            segments.append({
                "text": segment_text.strip(),
                "segment_index": i,
                "total_segments": num_segments,
                "estimated_tokens": TokenSegmenter.estimate_tokens_chinese(segment_text),
                "context_hint": f"第{i + 1}段/共{num_segments}段（简单分割）"
            })

        return segments

    @staticmethod
    def create_segmented_prompt(base_prompt: str, segments: List[Dict[str, Any]],
                               model_name: str) -> List[Dict[str, Any]]:
        """
        创建分段后的提示词

        参数:
            base_prompt: 基础提示词模板
            segments: 分段列表
            model_name: 模型名称

        返回:
            分段提示词列表
        """
        if len(segments) <= 1:
            # 无需分段
            return [{
                "prompt": base_prompt.replace("{text}", segments[0]["text"]),
                "segment_info": segments[0]
            }]

        # 为多段创建连贯的提示词
        segmented_prompts = []

        for i, segment in enumerate(segments):
            if i == 0:
                # 第一段：完整上下文
                context = f"这是长文本的第{i + 1}部分，共{segment['total_segments']}部分。请先理解这部分内容，稍后我会发送后续部分。\n\n{segment['text']}"
            elif i == len(segments) - 1:
                # 最后一段：总结指示
                context = f"这是长文本的最后一部分（第{i + 1}/{segment['total_segments']}部分）。请结合之前的所有部分，给出完整回答。\n\n{segment['text']}"
            else:
                # 中间段：连接上下文
                context = f"这是长文本的第{i + 1}部分，共{segment['total_segments']}部分（继续）。\n\n{segment['text']}"

            prompt = base_prompt.replace("{text}", context)

            segmented_prompts.append({
                "prompt": prompt,
                "segment_info": segment,
                "is_first": i == 0,
                "is_last": i == len(segments) - 1
            })

        return segmented_prompts

    @staticmethod
    def merge_segmented_responses(responses: List[Dict[str, Any]],
                                 original_segments: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        合并分段响应

        参数:
            responses: 分段响应列表，每个元素包含:
                {
                    "segment_index": 分段索引,
                    "response": 模型响应,
                    "success": 是否成功
                }
            original_segments: 原始分段信息

        返回:
            合并结果
        """
        if not responses:
            return {"error": "无响应数据"}

        # 按分段索引排序
        sorted_responses = sorted(responses, key=lambda x: x.get("segment_index", 0))

        # 检查是否所有分段都成功
        all_success = all(r.get("success", False) for r in sorted_responses)

        if not all_success:
            # 部分失败，尝试恢复
            successful_responses = [r for r in sorted_responses if r.get("success", False)]

            if len(successful_responses) == 0:
                return {"error": "所有分段处理失败", "details": responses}

            # 使用成功的分段
            merged_text = "\n\n---\n\n".join(
                f"[第{r.get('segment_index', 0) + 1}段] {r.get('response', '')}"
                for r in successful_responses
            )

            return {
                "merged_text": merged_text,
                "partial_success": True,
                "successful_segments": len(successful_responses),
                "total_segments": len(responses),
                "warning": "部分分段处理失败，结果不完整"
            }

        # 所有分段成功，尝试智能合并
        if len(sorted_responses) == 1:
            # 单段直接返回
            return {
                "merged_text": sorted_responses[0].get("response", ""),
                "complete": True,
                "segments_used": 1
            }

        # 多段合并策略
        merged_parts = []

        for response in sorted_responses:
            resp_text = response.get("response", "")

            # 移除可能的重复开头/结尾
            if response.get("is_first", False):
                # 第一段：保留完整
                merged_parts.append(resp_text)
            elif response.get("is_last", False):
                # 最后一段：检查是否包含总结
                merged_parts.append(resp_text)
            else:
                # 中间段：简化处理
                merged_parts.append(resp_text)

        merged_text = "\n\n".join(merged_parts)

        return {
            "merged_text": merged_text,
            "complete": True,
            "segments_used": len(sorted_responses),
            "original_segments": len(original_segments)
        }


# ==================== 测试函数 ====================

def test_token_segmenter():
    """测试Token分段处理器"""
    segmenter = TokenSegmenter()

    # 测试文本
    test_text = "自然语言处理是人工智能领域的重要分支。" * 1000

    # 估算token
    tokens = segmenter.estimate_tokens_chinese(test_text)
    print(f"测试文本估算token数: {tokens:,}")

    # 检查是否需要分段
    needs_segment, estimated, safe_limit = segmenter.needs_segmentation(test_text, "deepseek-v3.2")
    print(f"是否需要分段: {needs_segment}")
    print(f"估算token: {estimated:,}, 安全限制: {safe_limit:,}")

    if needs_segment:
        # 智能分段
        segments = segmenter.smart_segment(test_text, "deepseek-v3.2")
        print(f"\n分段结果 ({len(segments)}段):")
        for i, seg in enumerate(segments[:3]):  # 显示前3段
            print(f"  段{i+1}: {seg['estimated_tokens']:,} tokens - {seg['text'][:50]}...")

        if len(segments) > 3:
            print(f"  ... 还有{len(segments)-3}段")

        # 创建分段提示词
        base_prompt = "请分析以下文本：{text}"
        prompts = segmenter.create_segmented_prompt(base_prompt, segments, "deepseek-v3.2")
        print(f"\n生成提示词: {len(prompts)}个")


if __name__ == "__main__":
    test_token_segmenter()