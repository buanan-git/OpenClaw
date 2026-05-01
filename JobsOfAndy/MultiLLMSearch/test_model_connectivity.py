#!/usr/bin/env python3
"""
测试 MultiLLMSearch 中所有后端模型的连通性和参数
"""

import json
import os
import sys
import time
import urllib.request
import urllib.error
import ssl
from typing import Dict, Any, List, Optional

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

def test_api_connectivity(platform_code: str, platform_config: Dict[str, Any]) -> Dict[str, Any]:
    """测试单个 API 平台的连通性"""
    api_config = platform_config.get("api_config", {})
    if not api_config:
        return {
            "platform": platform_code,
            "name": platform_config.get("name", "Unknown"),
            "type": platform_config.get("type", "unknown"),
            "has_api_config": False,
            "api_available": False,
            "error": "无 API 配置"
        }

    base_url = api_config.get("base_url", "").rstrip('/')
    api_key = api_config.get("api_key", "")
    model = api_config.get("model", "")
    timeout = api_config.get("timeout", 360)
    max_tokens = api_config.get("max_tokens", 16000)
    temperature = api_config.get("temperature", 0.7)

    if not base_url or not api_key:
        return {
            "platform": platform_code,
            "name": platform_config.get("name", "Unknown"),
            "type": platform_config.get("type", "unknown"),
            "has_api_config": True,
            "api_available": False,
            "error": "缺少 base_url 或 api_key"
        }

    # 准备测试请求
    url = f"{base_url}/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }

    test_message = [{"role": "user", "content": "请回复'测试成功'三个字，不要添加其他内容"}]
    payload = {
        "model": model,
        "messages": test_message,
        "max_tokens": min(50, max_tokens),
        "temperature": temperature,
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    start_time = time.time()
    try:
        # 忽略 SSL 验证
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

        resp = urllib.request.urlopen(req, timeout=15, context=ctx)
        elapsed = time.time() - start_time
        data = json.loads(resp.read().decode("utf-8"))

        content = ""
        if "choices" in data and len(data["choices"]) > 0:
            content = data["choices"][0].get("message", {}).get("content", "")

        return {
            "platform": platform_code,
            "name": platform_config.get("name", "Unknown"),
            "type": platform_config.get("type", "unknown"),
            "has_api_config": True,
            "api_available": True,
            "status_code": resp.status,
            "response_time": elapsed,
            "model": model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "timeout": timeout,
            "base_url": base_url,
            "test_response_preview": content[:100],
        }

    except urllib.error.HTTPError as e:
        elapsed = time.time() - start_time
        error_body = e.read().decode("utf-8", errors="replace")[:200]
        return {
            "platform": platform_code,
            "name": platform_config.get("name", "Unknown"),
            "type": platform_config.get("type", "unknown"),
            "has_api_config": True,
            "api_available": False,
            "status_code": e.code,
            "response_time": elapsed,
            "model": model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "timeout": timeout,
            "base_url": base_url,
            "error": f"HTTP {e.code}: {error_body}",
        }
    except Exception as e:
        elapsed = time.time() - start_time
        return {
            "platform": platform_code,
            "name": platform_config.get("name", "Unknown"),
            "type": platform_config.get("type", "unknown"),
            "has_api_config": True,
            "api_available": False,
            "response_time": elapsed,
            "model": model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "timeout": timeout,
            "base_url": base_url,
            "error": str(e)[:200],
        }

def main():
    print("=" * 80)
    print("MultiLLMSearch 后端模型连通性测试")
    print(f"配置文件: {CONFIG_FILE}")
    print(f"测试时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80)

    results = []

    # 测试所有平台
    for platform_code, platform_config in platforms_config.items():
        print(f"\n测试平台: {platform_code} ({platform_config.get('name', 'Unknown')})...")
        result = test_api_connectivity(platform_code, platform_config)
        results.append(result)

        if result.get("api_available", False):
            print(f"  [OK] API 可用 | 模型: {result.get('model')} | 状态: {result.get('status_code')} | "
                  f"响应时间: {result.get('response_time', 0):.2f}s")
        elif result.get("has_api_config", False):
            print(f"  [FAIL] API 不可用 | 模型: {result.get('model')} | 错误: {result.get('error', 'Unknown')}")
        else:
            print(f"  [WARN] 无 API 配置 (仅 Web 模式)")

    # 汇总统计
    print("\n" + "=" * 80)
    print("测试结果汇总")
    print("=" * 80)

    api_platforms = [r for r in results if r["has_api_config"]]
    web_only_platforms = [r for r in results if not r["has_api_config"]]
    available_apis = [r for r in api_platforms if r["api_available"]]
    unavailable_apis = [r for r in api_platforms if not r["api_available"]]

    print(f"\n[STAT] 平台统计:")
    print(f"  总平台数: {len(results)}")
    print(f"  API 平台数: {len(api_platforms)}")
    print(f"  Web-only 平台数: {len(web_only_platforms)}")
    print(f"  API 可用: {len(available_apis)}")
    print(f"  API 不可用: {len(unavailable_apis)}")

    # API 平台详情
    if available_apis:
        print(f"\n[OK] 可用的 API 平台 ({len(available_apis)}):")
        for r in sorted(available_apis, key=lambda x: x["platform"]):
            print(f"  {r['platform']:4s} {r['name']:12s} | 模型: {r.get('model', 'N/A'):20s} | "
                  f"max_tokens: {r.get('max_tokens', 0):6d} | "
                  f"超时: {r.get('timeout', 0):3d}s | "
                  f"响应: {r.get('response_time', 0):.2f}s")

    if unavailable_apis:
        print(f"\n[FAIL] 不可用的 API 平台 ({len(unavailable_apis)}):")
        for r in sorted(unavailable_apis, key=lambda x: x["platform"]):
            print(f"  {r['platform']:4s} {r['name']:12s} | 模型: {r.get('model', 'N/A'):20s} | "
                  f"错误: {r.get('error', 'Unknown')[:60]}")

    # Web-only 平台
    if web_only_platforms:
        print(f"\n[WEB] Web-only 平台 ({len(web_only_platforms)}):")
        for r in sorted(web_only_platforms, key=lambda x: x["platform"]):
            print(f"  {r['platform']:4s} {r['name']:12s} | URL: {r.get('url', 'N/A')[:50]}")

    # 参数汇总
    print("\n" + "=" * 80)
    print("模型参数汇总")
    print("=" * 80)

    print("\nAPI 平台配置参数:")
    for r in api_platforms:
        print(f"\n  {r['platform']} ({r['name']}):")
        print(f"    模型: {r.get('model', 'N/A')}")
        print(f"    base_url: {r.get('base_url', 'N/A')}")
        print(f"    max_tokens (输出限制): {r.get('max_tokens', 'N/A')}")
        print(f"    timeout: {r.get('timeout', 'N/A')}s")
        print(f"    temperature: {r.get('temperature', 'N/A')}")

    print("\n⚠️  注意:")
    print("  - max_tokens 是输出 token 的限制，不是上下文窗口大小")
    print("  - 上下文窗口大小取决于各个模型本身，未在配置中显式设置")
    print("  - 实际上下文限制请参考各模型官方文档")

    # 已知模型上下文窗口参考（根据常见信息）
    print("\n[INFO] 已知模型上下文窗口参考（可能不准确，仅供参考）:")
    model_contexts = {
        "deepseek-v3.2": "128K tokens",
        "Kimi-K2.6": "128K tokens",
        "GLM-5.1": "128K tokens",
        "MiniMax-M2.7": "128K tokens",
        "claude-opus-4-6": "200K tokens",
        "claude-sonnet-4-6": "200K tokens",
        "claude-haiku-4-5": "200K tokens",
    }

    for model, context in model_contexts.items():
        print(f"  {model:25s}: {context}")

    print("\n" + "=" * 80)

if __name__ == "__main__":
    main()