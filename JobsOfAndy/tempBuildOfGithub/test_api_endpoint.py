#!/usr/bin/env python3
"""
API 端点稳定性测试脚本
测试两种端点格式的响应时间和稳定性:
1. /v1/messages (Anthropic 原生格式)
2. /v1/chat/completions (OpenAI 兼容格式)
"""

import os
import time
import json
import requests
from datetime import datetime

# 配置
BASE_URL = os.environ.get("ANTHROPIC_BASE_URL", "https://oneapi-comate.baidu-int.com")
API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

# 测试消息
TEST_MESSAGE = [{"role": "user", "content": "请回复'测试成功'三个字"}]

def test_openai_endpoint():
    """测试 OpenAI 兼容端点 /v1/chat/completions"""
    url = f"{BASE_URL}/v1/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {API_KEY}"
    }
    payload = {
        "model": "glm-5",
        "messages": TEST_MESSAGE,
        "max_tokens": 50
    }

    print(f"\n{'='*60}")
    print(f"测试 OpenAI 兼容端点: {url}")
    print(f"{'='*60}")

    start = time.time()
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=60)
        elapsed = time.time() - start

        print(f"HTTP 状态码: {resp.status_code}")
        print(f"响应时间: {elapsed:.2f}秒")

        if resp.status_code == 200:
            data = resp.json()
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            print(f"响应内容: {content[:100]}")
            print(f"✅ 成功")
            return {"success": True, "elapsed": elapsed, "status": resp.status_code}
        else:
            print(f"❌ 失败: {resp.text[:200]}")
            return {"success": False, "elapsed": elapsed, "status": resp.status_code, "error": resp.text[:200]}

    except requests.exceptions.Timeout:
        elapsed = time.time() - start
        print(f"❌ 超时 (>{elapsed:.2f}秒)")
        return {"success": False, "elapsed": elapsed, "error": "timeout"}
    except Exception as e:
        elapsed = time.time() - start
        print(f"❌ 异常: {e}")
        return {"success": False, "elapsed": elapsed, "error": str(e)}


def test_anthropic_endpoint():
    """测试 Anthropic 原生端点 /v1/messages"""
    url = f"{BASE_URL}/v1/messages"
    headers = {
        "Content-Type": "application/json",
        "x-api-key": API_KEY,
        "anthropic-version": "2023-06-01"
    }
    # 使用配置的显示名称格式，而非标准 Anthropic 模型名
    payload = {
        "model": "Claude Sonnet 4.6",  # 使用百度 ONEAPI 支持的显示名称
        "messages": TEST_MESSAGE,
        "max_tokens": 50
    }

    print(f"\n{'='*60}")
    print(f"测试 Anthropic 原生端点: {url}")
    print(f"{'='*60}")

    start = time.time()
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=60)
        elapsed = time.time() - start

        print(f"HTTP 状态码: {resp.status_code}")
        print(f"响应时间: {elapsed:.2f}秒")

        if resp.status_code == 200:
            data = resp.json()
            content = data.get("content", [{}])[0].get("text", "")
            print(f"响应内容: {content[:100]}")
            print(f"✅ 成功")
            return {"success": True, "elapsed": elapsed, "status": resp.status_code}
        else:
            print(f"❌ 失败: {resp.text[:200]}")
            return {"success": False, "elapsed": elapsed, "status": resp.status_code, "error": resp.text[:200]}

    except requests.exceptions.Timeout:
        elapsed = time.time() - start
        print(f"❌ 超时 (>{elapsed:.2f}秒)")
        return {"success": False, "elapsed": elapsed, "error": "timeout"}
    except Exception as e:
        elapsed = time.time() - start
        print(f"❌ 异常: {e}")
        return {"success": False, "elapsed": elapsed, "error": str(e)}


def test_endpoint_variations():
    """测试各种端点变体"""
    variations = [
        "/v1/messages",
        "/v1/messages?beta=true",
        "/v1/chat/completions",
    ]

    print(f"\n{'#'*60}")
    print(f"# 端点变体测试")
    print(f"# BASE_URL: {BASE_URL}")
    print(f"# 时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'#'*60}")

    results = []

    for endpoint in variations:
        url = f"{BASE_URL}{endpoint}"

        # 尝试两种认证方式
        for auth_type in ["bearer", "x-api-key"]:
            headers = {"Content-Type": "application/json"}
            if auth_type == "bearer":
                headers["Authorization"] = f"Bearer {API_KEY}"
            else:
                headers["x-api-key"] = API_KEY
                headers["anthropic-version"] = "2023-06-01"

            # 根据端点选择 payload 格式
            if "chat/completions" in endpoint:
                payload = {"model": "glm-5", "messages": TEST_MESSAGE, "max_tokens": 50}
            else:
                # 使用百度 ONEAPI 支持的显示名称格式
                payload = {"model": "Claude Sonnet 4.6", "messages": TEST_MESSAGE, "max_tokens": 50}

            start = time.time()
            try:
                resp = requests.post(url, headers=headers, json=payload, timeout=30)
                elapsed = time.time() - start
                success = resp.status_code == 200
                results.append({
                    "endpoint": endpoint,
                    "auth": auth_type,
                    "status": resp.status_code,
                    "elapsed": elapsed,
                    "success": success
                })
                status_icon = "✅" if success else "❌"
                print(f"{status_icon} {endpoint} ({auth_type}): {resp.status_code} - {elapsed:.2f}s")
            except Exception as e:
                elapsed = time.time() - start
                results.append({
                    "endpoint": endpoint,
                    "auth": auth_type,
                    "status": 0,
                    "elapsed": elapsed,
                    "success": False,
                    "error": str(e)[:50]
                })
                print(f"❌ {endpoint} ({auth_type}): 错误 - {str(e)[:50]}")

    return results


def main():
    print(f"\n{'#'*60}")
    print(f"# API 端点稳定性诊断")
    print(f"# 时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'#'*60}")

    # 检查配置
    print(f"\n[配置检查]")
    print(f"BASE_URL: {BASE_URL}")
    print(f"API_KEY: {API_KEY[:15]}..." if API_KEY else "API_KEY: 未设置")

    # 检查是否有认证冲突
    auth_token = os.environ.get("ANTHROPIC_AUTH_TOKEN")
    api_key = os.environ.get("ANTHROPIC_API_KEY")

    print(f"\n[认证检查]")
    print(f"ANTHROPIC_API_KEY: {'已设置' if api_key else '未设置'}")
    print(f"ANTHROPIC_AUTH_TOKEN: {'已设置 ⚠️' if auth_token else '未设置'}")

    if auth_token and api_key:
        print(f"⚠️ 警告: 同时设置了 ANTHROPIC_AUTH_TOKEN 和 ANTHROPIC_API_KEY，可能导致冲突!")

    # 测试端点变体
    results = test_endpoint_variations()

    # 多次测试稳定性
    print(f"\n{'='*60}")
    print(f"稳定性测试 (3次)")
    print(f"{'='*60}")

    openai_times = []
    for i in range(3):
        print(f"\n--- 第 {i+1} 次测试 ---")
        result = test_openai_endpoint()
        if result["success"]:
            openai_times.append(result["elapsed"])
        time.sleep(1)

    # 总结
    print(f"\n{'#'*60}")
    print(f"# 诊断总结")
    print(f"{'#'*60}")

    if openai_times:
        avg = sum(openai_times) / len(openai_times)
        print(f"OpenAI 兼容端点平均响应时间: {avg:.2f}秒")
        print(f"响应时间稳定性: {'稳定' if max(openai_times) - min(openai_times) < 5 else '不稳定'}")

    # 找出最佳端点
    successful = [r for r in results if r["success"]]
    if successful:
        best = min(successful, key=lambda x: x["elapsed"])
        print(f"\n推荐端点: {best['endpoint']} ({best['auth']})")
    else:
        print(f"\n⚠️ 所有端点测试失败，请检查网络或认证配置")


if __name__ == "__main__":
    main()
