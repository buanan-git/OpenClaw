#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试服务器文件大小限制"""
import os
import sys
import requests

os.environ['SANDBOX_USERNAME'] = 'buanan'
os.environ['PYTHONIOENCODING'] = 'utf-8'
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')
sys.path.insert(0, 'D:/OpenClaw/JobsOfAndy/libs/browser/ku-doc-manage/scripts')

from ku_api_client import KuApiClient

client = KuApiClient()
doc_guid = '8L0TRFD48KpGKH'
release_dir = 'D:/OpenClaw/JobsOfAndy/MultiLLMSearch/release'

test_files = [
    'test_10mb.bin',
    'test_15mb.bin',
    'test_20mb.bin',
]

print('=== 服务器文件大小限制测试 ===\n')

for filename in test_files:
    filepath = os.path.join(release_dir, filename)
    size_mb = os.path.getsize(filepath) / (1024*1024)
    print(f'测试 {filename} ({size_mb:.0f} MB)...')

    headers = client._get_headers()
    if 'Content-Type' in headers:
        del headers['Content-Type']

    url = f'{client._get_base_url_for_current_auth()}/ku/openapi/uploadAttachment'

    with open(filepath, 'rb') as f:
        file_content = f.read()

    try:
        response = requests.post(
            url,
            headers=headers,
            data={'docGuid': doc_guid},
            files={'file': (filename, file_content)},
            timeout=120
        )
        result = response.json()
        if result.get('returnCode') == 200:
            print(f'  ✅ 成功! attachId: {result["result"]["attachId"]}')
        else:
            print(f'  ❌ 失败: {result.get("returnMessage", "")[:60]}')
    except Exception as e:
        print(f'  ❌ 异常: {str(e)[:60]}')

    print()
