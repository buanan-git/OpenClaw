#!/usr/bin/env python3
"""
测试 OneAPI 后端所有 Claude 系列模型的可用性
使用 /v1/chat/completions 端点（OpenAI 兼容格式，与 MultiLLMSearch 一致）

运行方式:
    cd D:\OpenClaw\JobsOfAndy\MultiLLMSearch
    python test/test_claude_models.py

或直接在 release 目录下运行（使用打包后的 config.json 中的 key）：
    cd D:\OpenClaw\JobsOfAndy\MultiLLMSearch\release\MultiLLMSearch_v1.0.0_windows
    python ..\..\test\test_claude_models.py
"""

import json
import time
import urllib.request
import urllib.error
import ssl

# 从 config.json 读取配置（如果存在）
import os
import sys

CONFIG_PATHS = [
    os.path.join(os.path.dirname(__file__), "..", "config", "config.json"),
    os.path.join(os.path.dirname(__file__), "..", "release", "MultiLLMSearch_v1.0.0_windows", "config", "config.json"),
]

BASE_URL = "https://oneapi-comate.baidu-int.com/v1"
API_KEY = ""

for cfg_path in CONFIG_PATHS:
    if os.path.exists(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            cd_cfg = cfg.get("llm_platforms", {}).get("CD", {}).get("api_config", {})
            BASE_URL = cd_cfg.get("base_url", BASE_URL)
            API_KEY = cd_cfg.get("api_key", "")
            print(f"[配置] 已从 {cfg_path} 读取 CD API 配置")
            break
        except Exception:
            pass

if not API_KEY:
    print("[警告] 未从 config.json 读取到 API Key，请手动设置 API_KEY 变量")
    sys.exit(1)

# 要测试的所有 Claude 模型名称（显示名格式 + 标准名格式）
CLAUDE_MODELS = [
    # 显示名格式（OneAPI 常用）
    "Claude Opus 4.6",
    "Claude Sonnet 4.6",
    "Claude Opus 4.5",
    "Claude Sonnet 4.5",
    "Claude Haiku 4.5",
    # 标准 API 名格式
    "claude-opus-4-6",
    "claude-sonnet-4-6",
    "claude-opus-4-5",
    "claude-sonnet-4-5",
    "claude-haiku-4-5",
]

TEST_MESSAGE = [{"role": "user", "content": "请回复'测试成功'三个字，不要添加其他内容"}]


def test_model(model_name: str) -> dict:
    """测试单个模型"""
    url = f"{BASE_URL}/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {API_KEY}",
    }
    payload = {
        "model": model_name,
        "messages": TEST_MESSAGE,
        "max_tokens": 50,
        "temperature": 0.7,
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    start = time.time()
    try:
        # 忽略 SSL 验证（内网证书可能有问题）
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

        resp = urllib.request.urlopen(req, timeout=15, context=ctx)
        elapsed = time.time() - start
        data = json.loads(resp.read().decode("utf-8"))

        content = ""
        if "choices" in data and len(data["choices"]) > 0:
            content = data["choices"][0].get("message", {}).get("content", "")

        return {
            "model": model_name,
            "status": resp.status,
            "elapsed": elapsed,
            "success": True,
            "content": content[:80],
        }
    except urllib.error.HTTPError as e:
        elapsed = time.time() - start
        error_body = e.read().decode("utf-8", errors="replace")[:200]
        return {
            "model": model_name,
            "status": e.code,
            "elapsed": elapsed,
            "success": False,
            "error": error_body,
        }
    except Exception as e:
        elapsed = time.time() - start
        return {
            "model": model_name,
            "status": 0,
            "elapsed": elapsed,
            "success": False,
            "error": str(e)[:200],
        }


def main():
    print("=" * 70)
    print("OneAPI Claude 系列模型可用性测试")
    print(f"端点: {BASE_URL}/chat/completions")
    print(f"时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    results = []
    for model in CLAUDE_MODELS:
        print(f"\n[测试] {model} ...", end=" ", flush=True)
        result = test_model(model)
        results.append(result)

        if result["success"]:
            print(f"✅ HTTP {result['status']} | {result['elapsed']:.2f}s | {result['content'][:40]}")
        else:
            print(f"❌ HTTP {result['status']} | {result['elapsed']:.2f}s | {result.get('error', '')[:60]}")

    # 汇总
    print("\n" + "=" * 70)
    print("测试结果汇总")
    print("=" * 70)

    successful = [r for r in results if r["success"]]
    failed = [r for r in results if not r["success"]]

    print(f"\n✅ 可用模型 ({len(successful)}/{len(results)}):")
    for r in successful:
        print(f"   {r['model']:25s}  {r['elapsed']:.2f}s  {r['content'][:40]}")

    if failed:
        print(f"\n❌ 不可用模型 ({len(failed)}):")
        for r in failed:
            err = r.get("error", "Unknown")
            print(f"   {r['model']:25s}  HTTP {r['status']}  {err[:60]}")

    # 推荐
    print("\n" + "=" * 70)
    print("推荐配置")
    print("=" * 70)

    # 优先推荐显示名格式的 Sonnet 4.6（速度快、性价比高）
    preferred = [r for r in successful if "Sonnet" in r["model"] and "4.6" in r["model"]]
    if preferred:
        best = min(preferred, key=lambda x: x["elapsed"])
        print(f"\n⭐ 推荐: '{best['model']}'")
        print(f"   响应时间: {best['elapsed']:.2f}s")
        print(f"   理由: Sonnet 4.6 平衡了速度和能力，且显示名格式已验证可用")
    elif successful:
        best = min(successful, key=lambda x: x["elapsed"])
        print(f"\n⭐ 推荐: '{best['model']}'")
        print(f"   响应时间: {best['elapsed']:.2f}s")
    else:
        print("\n⚠️ 所有 Claude 模型均不可用，请检查：")
        print("   1. API Key 是否正确")
        print("   2. 网络是否能访问 oneapi-comate.baidu-int.com")
        print("   3. OneAPI 后端是否配置了 Claude 渠道")

    print("\n" + "=" * 70)


if __name__ == "__main__":
    main()
