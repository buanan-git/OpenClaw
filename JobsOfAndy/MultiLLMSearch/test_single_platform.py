#!/usr/bin/env python3
"""单平台隔离测试脚本"""
import urllib.request, json, time, sys

BASE = 'http://localhost:8082'
PLATFORM = sys.argv[1] if len(sys.argv) > 1 else 'DS'
PROMPT = sys.argv[2] if len(sys.argv) > 2 else '简述人工智能'
TIMEOUT = int(sys.argv[3]) if len(sys.argv) > 3 else 120

def test_platform(platform, prompt, timeout):
    print(f'\n========== 测试平台: {platform} ==========')
    print(f'提示词: {prompt}')
    print(f'超时: {timeout}s')

    # Step 1: 发送搜索请求
    data = json.dumps({
        'prompt': prompt,
        'platforms': [platform],
        'agg_platform': 'BO'
    }).encode()
    req = urllib.request.Request(
        f'{BASE}/api/search',
        data=data,
        headers={'Content-Type': 'application/json'},
        method='POST'
    )
    resp = urllib.request.urlopen(req, timeout=10)
    result = json.loads(resp.read().decode())
    search_id = result.get('search_id')
    print(f'[OK] search_id: {search_id}')

    # Step 2: 轮询结果
    start = time.time()
    last_status = None
    while time.time() - start < timeout:
        req2 = urllib.request.Request(f'{BASE}/api/result?id={search_id}')
        resp2 = urllib.request.urlopen(req2, timeout=10)
        result2 = json.loads(resp2.read().decode())

        platform_res = result2.get('results', {}).get(platform, {})
        status = platform_res.get('status')
        elapsed = platform_res.get('elapsed', 0)
        content = platform_res.get('content', '')
        error = platform_res.get('error', '')
        mode = platform_res.get('mode', 'unknown')

        if status != last_status:
            print(f'  状态变化: {last_status} -> {status} (elapsed={elapsed}s, mode={mode})')
            last_status = status

        if status == 'done':
            print(f'[SUCCESS] 完成! 耗时={elapsed}s, 内容长度={len(content)} 字符, mode={mode}')
            print(f'  内容预览: {content[:80]}...')
            return True, elapsed, len(content)
        elif status == 'error':
            print(f'[ERROR] 失败: {error[:150]}')
            return False, elapsed, 0

        time.sleep(2)

    print(f'[TIMEOUT] 超时 ({timeout}s)')
    return False, timeout, 0

if __name__ == '__main__':
    success, elapsed, content_len = test_platform(PLATFORM, PROMPT, TIMEOUT)
    sys.exit(0 if success else 1)
