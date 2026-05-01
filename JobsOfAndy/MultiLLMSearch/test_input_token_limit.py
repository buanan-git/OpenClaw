#!/usr/bin/env python3
"""
测试 MultiLLMSearch 中各 LLM 模型的输入 token 限制
通过逐步增加输入长度，实测各模型能接受的最大输入 token 数
"""

import json
import os
import sys
import time
import urllib.request
import urllib.error
import ssl
import math
from typing import Dict, Any, List, Optional, Tuple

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

def estimate_chinese_tokens(text: str) -> int:
    """估算中文文本的 token 数量
    简化估算：1个中文字符 ≈ 0.5-1个 token（不同模型不同）
    这里采用保守估计：1个中文字符 ≈ 1个 token
    英文字母和标点：大约 1个 token 对应 4个字符
    """
    # 统计中文字符（CJK统一表意文字范围）
    chinese_chars = sum(1 for c in text if '一' <= c <= '鿿')
    # 统计其他字符（英文、数字、标点等）
    other_chars = len(text) - chinese_chars

    # 估算：中文字符每个约1个token，其他字符每4个约1个token
    return chinese_chars + (other_chars // 4) + 1

def generate_test_text(target_tokens: int) -> str:
    """生成指定 token 数量的测试文本
    使用中文重复句子来达到目标 token 数
    """
    base_sentence = "这是一个用于测试模型输入token限制的基准句子。"
    base_tokens = estimate_chinese_tokens(base_sentence)

    # 计算需要重复的次数
    repeats = max(1, target_tokens // base_tokens)

    # 生成文本
    text = base_sentence * repeats

    # 如果还不够，添加一些额外字符
    current_tokens = estimate_chinese_tokens(text)
    if current_tokens < target_tokens:
        extra_chars = "。" * (target_tokens - current_tokens) * 2  # 每个句号约0.5个token
        text += extra_chars

    # 验证实际 token 数
    actual_tokens = estimate_chinese_tokens(text)
    if abs(actual_tokens - target_tokens) > target_tokens * 0.1:  # 允许10%误差
        print(f"警告: 目标 {target_tokens} tokens, 实际估算 {actual_tokens} tokens")

    return text

def test_input_limit(platform_code: str, platform_config: Dict[str, Any],
                     min_tokens: int = 1000, max_tokens: int = 200000) -> Dict[str, Any]:
    """测试单个模型的输入 token 限制
    使用二分查找法找到最大可接受的输入 token 数
    """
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

    print(f"\n[开始测试] {platform_code} ({model})")
    print(f"  搜索范围: {min_tokens:,} - {max_tokens:,} tokens")

    # 测试函数：尝试发送指定 token 数的请求
    def try_send_request(token_count: int) -> Tuple[bool, Optional[str], float]:
        """尝试发送请求，返回 (是否成功, 错误信息, 响应时间)"""
        text = generate_test_text(token_count)

        url = f"{base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }

        # 使用较小的 max_tokens 值，避免输出过长
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": f"请总结以下文本的主要内容（文本长度约为{token_count:,} tokens）：\n\n{text}"}],
            "max_tokens": 100,  # 仅要求简短回复
            "temperature": 0.1,
        }

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )

        start_time = time.time()
        try:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE

            resp = urllib.request.urlopen(req, timeout=30, context=ctx)
            elapsed = time.time() - start_time
            data = json.loads(resp.read().decode("utf-8"))

            if resp.status == 200:
                return True, None, elapsed
            else:
                return False, f"HTTP {resp.status}", elapsed

        except urllib.error.HTTPError as e:
            elapsed = time.time() - start_time
            error_body = e.read().decode("utf-8", errors="replace")[:200]
            return False, f"HTTP {e.code}: {error_body}", elapsed
        except Exception as e:
            elapsed = time.time() - start_time
            return False, str(e)[:200], elapsed

    # 二分查找最大可接受 token 数
    low, high = min_tokens, max_tokens
    max_successful = min_tokens
    test_points = []

    # 先测试几个关键点，快速定位范围
    test_steps = [min_tokens, 2000, 5000, 10000, 20000, 50000, 100000, 150000, max_tokens]
    test_steps = sorted(set(test_steps))

    print(f"  快速测试点: {', '.join(f'{x:,}' for x in test_steps)} tokens")

    for token_count in test_steps:
        if token_count > high:
            continue

        print(f"    测试 {token_count:,} tokens...", end=" ", flush=True)
        success, error, elapsed = try_send_request(token_count)

        test_points.append({
            "tokens": token_count,
            "success": success,
            "error": error,
            "time": elapsed
        })

        if success:
            print(f"[OK] {elapsed:.2f}s")
            max_successful = token_count
            low = token_count + 1
        else:
            print(f"[FAIL] {elapsed:.2f}s | {error[:40]}")
            high = token_count - 1
            break

    # 如果在快速测试中找到了失败点，进行二分查找精确边界
    if max_successful < high:
        print(f"  二分查找边界: {max_successful:,} - {high:,} tokens")

        while low <= high:
            mid = (low + high) // 2
            print(f"    测试 {mid:,} tokens...", end=" ", flush=True)

            success, error, elapsed = try_send_request(mid)

            test_points.append({
                "tokens": mid,
                "success": success,
                "error": error,
                "time": elapsed
            })

            if success:
                print(f"[OK] {elapsed:.2f}s")
                max_successful = mid
                low = mid + 1
            else:
                print(f"[FAIL] {elapsed:.2f}s | {error[:40]}")
                high = mid - 1

    # 分析结果
    successful_tests = [p for p in test_points if p["success"]]
    failed_tests = [p for p in test_points if not p["success"]]

    if successful_tests:
        max_success = max(p["tokens"] for p in successful_tests)
        avg_time = sum(p["time"] for p in successful_tests) / len(successful_tests)
    else:
        max_success = 0
        avg_time = 0

    # 估算实际限制（考虑误差）
    estimated_limit = max_success

    if failed_tests:
        min_fail = min(p["tokens"] for p in failed_tests)
        # 如果找到了失败的测试点，实际限制应该在成功和失败之间
        if max_success < min_fail:
            estimated_limit = max_success + (min_fail - max_success) // 2

    return {
        "platform": platform_code,
        "name": platform_config.get("name", "Unknown"),
        "model": model,
        "has_api_config": True,
        "max_successful_tokens": max_success,
        "estimated_limit": estimated_limit,
        "test_points": test_points,
        "total_tests": len(test_points),
        "successful_tests": len(successful_tests),
        "failed_tests": len(failed_tests),
        "avg_response_time": avg_time,
    }

def main():
    print("=" * 80)
    print("LLM 模型输入 token 限制实测")
    print(f"配置文件: {CONFIG_FILE}")
    print(f"测试时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80)

    print("\n[说明]")
    print("1. 本测试将逐步增加输入文本长度，测量各模型能接受的最大输入 token 数")
    print("2. 使用二分查找法，在 1,000 - 200,000 tokens 范围内搜索")
    print("3. 由于 tokenizer 差异，实际 token 数可能与估算有误差（约±10%）")
    print("4. 测试可能需要几分钟时间，请耐心等待")

    # 只测试有 API 配置的平台
    api_platforms = []
    for code, cfg in platforms_config.items():
        if cfg.get("api_config"):
            api_platforms.append((code, cfg))

    if not api_platforms:
        print("\n[错误] 未找到任何 API 平台配置")
        return

    print(f"\n[测试计划] 将测试 {len(api_platforms)} 个 API 平台:")
    for code, cfg in api_platforms:
        model = cfg.get("api_config", {}).get("model", "Unknown")
        print(f"  {code}: {cfg.get('name')} ({model})")

    print("\n" + "=" * 80)

    results = []

    # 测试每个平台（可以逐个测试，避免并发请求过多）
    for platform_code, platform_config in api_platforms:
        try:
            result = test_input_limit(platform_code, platform_config)
            results.append(result)

            # 打印该平台的结果摘要
            print(f"\n[结果] {platform_code} ({result['model']}):")
            if result.get("max_successful_tokens", 0) > 0:
                print(f"  最大成功输入: {result['max_successful_tokens']:,} tokens")
                print(f"  估计限制: {result['estimated_limit']:,} tokens")
                print(f"  测试次数: {result['total_tests']} (成功: {result['successful_tests']}, 失败: {result['failed_tests']})")
                print(f"  平均响应时间: {result['avg_response_time']:.2f}s")
            else:
                print(f"  测试失败: {result.get('error', '未知错误')}")

        except Exception as e:
            print(f"\n[错误] 测试 {platform_code} 时出错: {e}")
            import traceback
            traceback.print_exc()

    # 汇总报告
    print("\n" + "=" * 80)
    print("输入 token 限制测试汇总报告")
    print("=" * 80)

    successful_results = [r for r in results if r.get("max_successful_tokens", 0) > 0]

    if successful_results:
        print("\n各模型输入 token 限制实测结果:")
        print("-" * 70)
        print(f"{'平台':<6} {'模型':<25} {'最大成功输入':<15} {'估计限制':<15} {'测试次数':<10}")
        print("-" * 70)

        for r in sorted(successful_results, key=lambda x: x["estimated_limit"], reverse=True):
            platform = r["platform"]
            name = r["name"]
            model = r.get("model", "")[:25]
            max_success = f"{r.get('max_successful_tokens', 0):,}"
            est_limit = f"{r.get('estimated_limit', 0):,}"
            tests = r.get("total_tests", 0)

            print(f"{platform:<6} {model:<25} {max_success:<15} {est_limit:<15} {tests:<10}")

        print("\n详细测试点:")
        for r in successful_results:
            print(f"\n  {r['platform']} ({r['model']}):")
            points = sorted(r.get("test_points", []), key=lambda x: x["tokens"])
            for p in points:
                status = "✓" if p["success"] else "✗"
                error = f" | {p['error'][:40]}" if p.get("error") else ""
                print(f"    {p['tokens']:8,} tokens: {status} ({p['time']:.2f}s){error}")

    # 为 config.json 提供更新建议
    print("\n" + "=" * 80)
    print("配置优化建议")
    print("=" * 80)

    print("\n根据实测结果，建议在 config.json 中添加或更新以下参数:")

    for r in successful_results:
        estimated_k = r.get("estimated_limit", 0) // 1000
        if estimated_k > 0:
            print(f"\n  {r['platform']} ({r['model']}):")
            print(f"    // 实测输入限制约 {estimated_k:,}K tokens")
            print(f"    // 建议设置 max_tokens（输出限制）不超过 {min(estimated_k * 2 // 3, 32):,}K")

    print("\n⚠️ 注意事项:")
    print("1. 实际应用时应留有余量（建议使用实测值的80%）")
    print("2. 输入 token 数包括系统提示、用户消息和模型回复")
    print("3. 不同内容类型（代码、公式、表格）的实际 token 消耗可能不同")
    print("4. 定期重新测试，模型服务方可能调整限制")

    print("\n" + "=" * 80)

if __name__ == "__main__":
    main()