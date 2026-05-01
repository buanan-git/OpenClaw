#!/usr/bin/env python3
"""
智能测试 MultiLLMSearch 中各 LLM 模型的输入 token 限制
采用渐进式测试策略，优先测试关键边界点
"""

import json
import os
import sys
import time
import urllib.request
import urllib.error
import ssl
from typing import Dict, Any, List, Optional, Tuple
import math

# 设置 UTF-8 编码
import io
if sys.stdout.encoding != 'utf-8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

# 加载配置文件
CONFIG_FILE = os.path.join(os.path.dirname(__file__), "config", "config.json")
if not os.path.exists(CONFIG_FILE):
    print(f"错误: 配置文件不存在: {CONFIG_FILE}")
    sys.exit(1)

with open(CONFIG_FILE, "r", encoding="utf-8") as f:
    config = json.load(f)

# 获取所有平台配置
platforms_config = config.get("llm_platforms", {})

def estimate_tokens_optimistic(text: str) -> int:
    """乐观估算 token 数（实际可能更多）
    中文为主的文本：1个中文字符 ≈ 1.3 tokens
    英文/数字：1个字符 ≈ 0.25 tokens
    """
    chinese_chars = sum(1 for c in text if '一' <= c <= '鿿')
    other_chars = len(text) - chinese_chars

    # 使用更接近实际 tokenizer 的估算
    return int(chinese_chars * 1.3 + other_chars * 0.25) + 10

def generate_test_text(target_tokens: int) -> str:
    """生成测试文本，尽量接近目标 token 数"""
    # 使用多样化的句子避免重复模式
    sentences = [
        "自然语言处理是人工智能领域的重要分支。",
        "深度学习模型在文本理解和生成任务上表现卓越。",
        "Transformer架构已成为现代大语言模型的基础。",
        "上下文窗口大小决定了模型能处理的信息量。",
        "分词器将文本转换为模型可理解的token序列。",
        "预训练和微调是构建专用模型的关键步骤。",
        "多模态学习结合了文本、图像和语音信息。",
        "强化学习从人类反馈中优化模型输出质量。",
        "模型量化可以减少计算资源消耗。",
        "注意力机制使模型能够关注输入的相关部分。"
    ]

    # 计算每个句子的 token 数
    sentence_tokens = [estimate_tokens_optimistic(s) for s in sentences]
    avg_tokens_per_sentence = sum(sentence_tokens) / len(sentence_tokens)

    # 计算需要多少句子
    num_sentences = max(1, int(target_tokens / avg_tokens_per_sentence))

    # 循环使用句子
    text = ""
    for i in range(num_sentences):
        text += sentences[i % len(sentences)]
        if i % 5 == 4:  # 每5句加一个换行
            text += "\n"

    # 验证并调整
    actual_tokens = estimate_tokens_optimistic(text)

    # 如果不够，添加更多文本
    if actual_tokens < target_tokens * 0.9:
        extra_needed = target_tokens - actual_tokens
        chars_needed = int(extra_needed * 0.8)  # 中文字符为主的估算
        text += "。" * chars_needed

    return text

def test_single_request(platform_code: str, model: str, base_url: str, api_key: str,
                        token_count: int, timeout: int = 30) -> Tuple[bool, Optional[str], float, Optional[int]]:
    """测试单个请求"""
    text = generate_test_text(token_count)

    url = f"{base_url}/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }

    payload = {
        "model": model,
        "messages": [{
            "role": "user",
            "content": f"请用一句话概括以下文本的核心主题（文本约{token_count:,} tokens）：\n\n{text}"
        }],
        "max_tokens": 50,
        "temperature": 0.1,
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    start_time = time.time()
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

        resp = urllib.request.urlopen(req, timeout=timeout, context=ctx)
        elapsed = time.time() - start_time

        if resp.status == 200:
            # 读取响应但不解析完整内容，节省时间
            resp.read(100)  # 只读前100字节验证
            return True, None, elapsed, resp.status
        else:
            return False, f"HTTP {resp.status}", elapsed, resp.status

    except urllib.error.HTTPError as e:
        elapsed = time.time() - start_time
        try:
            error_body = e.read().decode("utf-8", errors="replace")[:200]
        except:
            error_body = "无法读取错误响应"
        return False, f"HTTP {e.code}: {error_body}", elapsed, e.code
    except Exception as e:
        elapsed = time.time() - start_time
        return False, str(e)[:100], elapsed, None

def find_input_limit(platform_code: str, platform_config: Dict[str, Any]) -> Dict[str, Any]:
    """查找输入 token 限制"""
    api_config = platform_config.get("api_config", {})
    if not api_config:
        return {
            "platform": platform_code,
            "name": platform_config.get("name", "Unknown"),
            "has_api_config": False,
            "error": "无 API 配置"
        }

    base_url = api_config.get("base_url", "").rstrip('/')
    api_key = api_config.get("api_key", "")
    model = api_config.get("model", "")

    if not base_url or not api_key:
        return {
            "platform": platform_code,
            "name": platform_config.get("name", "Unknown"),
            "has_api_config": True,
            "error": "缺少 base_url 或 api_key"
        }

    print(f"\n{'='*60}")
    print(f"测试 {platform_code}: {model}")
    print(f"{'='*60}")

    # 首先测试非常小的请求，确保基本连通性
    print("1. 基本连通性测试 (100 tokens)...")
    success, error, elapsed, status = test_single_request(platform_code, model, base_url, api_key, 100, 10)

    if not success:
        print(f"   失败: {error}")
        return {
            "platform": platform_code,
            "name": platform_config.get("name", "Unknown"),
            "model": model,
            "has_api_config": True,
            "error": f"基本测试失败: {error}",
            "max_tested": 0,
        }

    print(f"   成功: {elapsed:.2f}s")

    # 定义测试点（根据常见模型上下文窗口）
    test_points = []

    # 常见上下文窗口边界
    common_limits = [1000, 2000, 4000, 8000, 16000, 32000, 64000, 128000, 200000]

    # 根据模型类型调整测试点
    if "claude" in model.lower():
        # Claude 通常支持 200K
        test_points = [1000, 8000, 32000, 64000, 128000, 180000, 200000]
    elif "deepseek" in model.lower() or "kimi" in model.lower() or "glm" in model.lower():
        # 通常支持 128K
        test_points = [1000, 8000, 32000, 64000, 96000, 128000, 150000]
    elif "minimax" in model.lower():
        # MiniMax 通常支持 128K
        test_points = [1000, 8000, 32000, 64000, 96000, 128000]
    else:
        # 默认测试点
        test_points = [1000, 4000, 16000, 32000, 64000, 96000, 128000]

    # 移除过大的测试点（逐步测试）
    max_safe_test = 200000  # 安全上限

    results = []
    max_successful = 100

    print(f"2. 渐进式测试 ({len(test_points)} 个点)")

    for i, token_count in enumerate(test_points):
        if token_count > max_safe_test:
            continue

        print(f"   {i+1}/{len(test_points)}: {token_count:,} tokens...", end=" ", flush=True)

        # 根据 token 数量调整超时
        timeout = max(10, min(60, token_count // 1000))

        success, error, elapsed, status = test_single_request(
            platform_code, model, base_url, api_key, token_count, timeout
        )

        if success:
            print(f"✓ {elapsed:.2f}s")
            max_successful = token_count
            results.append({
                "tokens": token_count,
                "success": True,
                "time": elapsed,
                "status": status
            })
        else:
            print(f"✗ {elapsed:.2f}s ({error[:40]})")
            results.append({
                "tokens": token_count,
                "success": False,
                "error": error,
                "time": elapsed,
                "status": status
            })

            # 如果失败，尝试一个较小的值（中点）
            if i > 0:
                prev_success = test_points[i-1]
                if prev_success < token_count:
                    midpoint = (prev_success + token_count) // 2
                    print(f"    -> 尝试中间点: {midpoint:,} tokens...", end=" ", flush=True)

                    success2, error2, elapsed2, status2 = test_single_request(
                        platform_code, model, base_url, api_key, midpoint, timeout
                    )

                    if success2:
                        print(f"✓ {elapsed2:.2f}s")
                        max_successful = midpoint
                        results.append({
                            "tokens": midpoint,
                            "success": True,
                            "time": elapsed2,
                            "status": status2
                        })
                    else:
                        print(f"✗ {elapsed2:.2f}s")
                        results.append({
                            "tokens": midpoint,
                            "success": False,
                            "error": error2,
                            "time": elapsed2,
                            "status": status2
                        })
            break

    # 分析结果
    successful_tests = [r for r in results if r.get("success")]
    failed_tests = [r for r in results if not r.get("success")]

    if successful_tests:
        max_success = max(r["tokens"] for r in successful_tests)
        successful_counts = [r["tokens"] for r in successful_tests]

        # 估算实际限制
        if failed_tests:
            min_fail = min(r["tokens"] for r in failed_tests)
            if max_success < min_fail:
                estimated_limit = max_success + (min_fail - max_success) // 2
            else:
                estimated_limit = max_success
        else:
            # 所有测试都成功，使用最大测试值
            estimated_limit = max_success

        # 计算平均响应时间
        avg_time = sum(r.get("time", 0) for r in successful_tests) / len(successful_tests)

        return {
            "platform": platform_code,
            "name": platform_config.get("name", "Unknown"),
            "model": model,
            "has_api_config": True,
            "success": True,
            "max_successful_tokens": max_success,
            "estimated_limit": estimated_limit,
            "test_points": results,
            "total_tests": len(results),
            "successful_tests": len(successful_tests),
            "failed_tests": len(failed_tests),
            "avg_response_time": avg_time,
            "successful_counts": successful_counts,
        }
    else:
        return {
            "platform": platform_code,
            "name": platform_config.get("name", "Unknown"),
            "model": model,
            "has_api_config": True,
            "success": False,
            "error": "所有测试均失败",
            "max_tested": 0,
            "test_points": results,
        }

def main():
    print("=" * 80)
    print("LLM 模型输入 token 限制实测（智能版）")
    print(f"配置文件: {CONFIG_FILE}")
    print(f"测试时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80)

    print("\n[测试策略]")
    print("1. 先测试基本连通性（100 tokens）")
    print("2. 根据模型类型选择关键测试点")
    print("3. 失败时尝试中间点以精确定位")
    print("4. 动态调整超时时间")

    # 只测试有 API 配置的平台
    api_platforms = []
    for code, cfg in platforms_config.items():
        if cfg.get("api_config"):
            api_platforms.append((code, cfg))

    if not api_platforms:
        print("\n[错误] 未找到任何 API 平台配置")
        return

    print(f"\n[测试计划] 将测试 {len(api_platforms)} 个 API 平台")

    results = []

    # 测试每个平台
    for platform_code, platform_config in api_platforms:
        try:
            result = find_input_limit(platform_code, platform_config)
            results.append(result)
        except Exception as e:
            print(f"\n[异常] 测试 {platform_code} 时出错: {e}")
            import traceback
            traceback.print_exc()

    # 汇总报告
    print("\n" + "=" * 80)
    print("输入 token 限制测试汇总报告")
    print("=" * 80)

    successful_results = [r for r in results if r.get("success")]

    if successful_results:
        print("\n各模型输入 token 限制实测结果:")
        print("-" * 75)
        print(f"{'平台':<6} {'模型':<20} {'最大成功输入':<12} {'估计限制':<12} {'成功测试点'}")
        print("-" * 75)

        for r in sorted(successful_results, key=lambda x: x.get("estimated_limit", 0), reverse=True):
            platform = r["platform"]
            model = r.get("model", "")[:20]
            max_success = f"{r.get('max_successful_tokens', 0):,}"
            est_limit = f"{r.get('estimated_limit', 0):,}"
            counts = ", ".join(f"{c:,}" for c in r.get("successful_counts", [])[:3])
            if len(r.get("successful_counts", [])) > 3:
                counts += f", ... (+{len(r.get('successful_counts', []))-3})"

            print(f"{platform:<6} {model:<20} {max_success:<12} {est_limit:<12} {counts}")

    # 失败结果
    failed_results = [r for r in results if not r.get("success") and r.get("has_api_config")]
    if failed_results:
        print(f"\n[失败] 以下平台测试失败:")
        for r in failed_results:
            error = r.get("error", "未知错误")
            print(f"  {r['platform']} ({r.get('model', 'N/A')}): {error}")

    # Web-only 平台
    web_platforms = [(code, cfg) for code, cfg in platforms_config.items() if not cfg.get("api_config")]
    if web_platforms:
        print(f"\n[Web-only] 以下平台仅支持浏览器模式（无API测试）:")
        for code, cfg in web_platforms:
            print(f"  {code}: {cfg.get('name')}")

    # 实际应用建议
    print("\n" + "=" * 80)
    print("实际应用建议")
    print("=" * 80)

    print("\n1. 安全边界建议（使用实测值的80%作为安全上限）:")
    for r in successful_results:
        safe_limit = int(r.get("estimated_limit", 0) * 0.8)
        safe_k = safe_limit // 1000
        if safe_k > 0:
            print(f"   {r['platform']}: 安全上限 ≈ {safe_k:,}K tokens ({safe_limit:,} tokens)")

    print("\n2. 响应时间参考:")
    for r in successful_results:
        avg_time = r.get("avg_response_time", 0)
        max_success = r.get("max_successful_tokens", 0)
        if max_success > 0:
            time_per_1k = avg_time / (max_success / 1000) if max_success > 0 else 0
            print(f"   {r['platform']}: 平均 {avg_time:.1f}s @ {max_success//1000}K tokens ({time_per_1k:.2f}s/1K tokens)")

    print("\n3. 注意事项:")
    print("   - 不同内容类型（代码、表格、公式）的 token 消耗不同")
    print("   - 系统提示词和对话历史也会占用上下文窗口")
    print("   - 输出 token 限制（max_tokens）需独立设置")
    print("   - 模型服务方可能随时调整限制，建议定期测试")

    print("\n" + "=" * 80)

if __name__ == "__main__":
    main()