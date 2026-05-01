#!/usr/bin/env python3
"""
测试本地代理连通性
"""

import json
import os
import socket
import ssl
import time
import urllib.request
import urllib.error

def test_port(host='127.0.0.1', port=18899, timeout=3):
    """测试端口是否开放"""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (socket.timeout, ConnectionRefusedError, OSError) as e:
        return False

def test_proxy_api(base_url='http://127.0.0.1:18899', api_key='dummy_key', timeout=10):
    """测试代理API端点"""
    if not base_url.endswith('/'):
        base_url = base_url + '/'

    url = f"{base_url}chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }

    payload = {
        "model": "claude-3-opus-20240229",
        "messages": [{"role": "user", "content": "Hello"}],
        "max_tokens": 10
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

        resp = urllib.request.urlopen(req, timeout=timeout, context=ctx)
        elapsed = time.time() - start_time
        data = json.loads(resp.read().decode("utf-8"))

        return {
            "success": True,
            "status_code": resp.status,
            "response_time": elapsed,
            "response": data
        }
    except urllib.error.HTTPError as e:
        elapsed = time.time() - start_time
        error_body = e.read().decode("utf-8", errors="replace")[:500]
        return {
            "success": False,
            "status_code": e.code,
            "response_time": elapsed,
            "error": f"HTTP {e.code}: {error_body}"
        }
    except Exception as e:
        elapsed = time.time() - start_time
        return {
            "success": False,
            "response_time": elapsed,
            "error": str(e)[:200]
        }

def main():
    print("=" * 80)
    print("本地代理连通性测试")
    print(f"时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80)

    # 检查环境变量
    env_vars = ['ANTHROPIC_BASE_URL', 'ANTHROPIC_BASE_URL_DIRECT']
    for var in env_vars:
        value = os.environ.get(var)
        print(f"{var}: {value}")

    # 测试端口
    print(f"\n[1] 测试端口 127.0.0.1:18899 连通性...")
    port_open = test_port('127.0.0.1', 18899)
    if port_open:
        print("  [OK] 端口开放")
    else:
        print("  [FAIL] 端口未开放")

    # 测试代理API
    print(f"\n[2] 测试代理API端点...")

    # 尝试多个可能的base_url
    test_urls = [
        'http://127.0.0.1:18899',
        'http://127.0.0.1:18899/v1',
        'http://127.0.0.1:18899/api'
    ]

    for url in test_urls:
        print(f"\n  测试 URL: {url}")
        result = test_proxy_api(base_url=url, api_key='test_key', timeout=5)

        if result.get('success'):
            print(f"    [OK] 成功 | 状态: {result.get('status_code')} | 响应时间: {result.get('response_time', 0):.2f}s")
            if 'response' in result:
                resp = result['response']
                if isinstance(resp, dict):
                    # 尝试提取模型信息
                    model = resp.get('model', '未知')
                    choices = resp.get('choices', [])
                    if choices:
                        content = choices[0].get('message', {}).get('content', '')
                        print(f"    模型: {model} | 响应内容预览: {content[:100]}")
                    else:
                        print(f"    响应: {json.dumps(resp)[:200]}...")
        else:
            print(f"    [FAIL] 失败 | 错误: {result.get('error', '未知')}")

    print("\n" + "=" * 80)
    print("测试完成")
    print("=" * 80)

if __name__ == "__main__":
    main()