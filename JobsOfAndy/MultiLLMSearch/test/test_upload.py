#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试脚本"""
import os
import sys
import tempfile

os.environ['SANDBOX_USERNAME'] = 'buanan'
os.environ['PYTHONIOENCODING'] = 'utf-8'
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')
sys.path.insert(0, 'D:/OpenClaw/JobsOfAndy/libs/browser/ku-doc-manage/scripts')

from ku_api_client import KuApiClient

client = KuApiClient()
doc_guid = '8L0TRFD48KpGKH'

# 小文件测试
print('=== 小文件上传测试 ===')
with tempfile.NamedTemporaryFile(suffix='.txt', delete=False, mode='w', encoding='utf-8') as f:
    f.write('test upload ' * 100)
    test_file = f.name

result = client.upload_attachment(doc_guid, test_file)
print(f'结果: {result.get("returnCode")} - {result.get("returnMessage")}')
if result.get('returnCode') == 200:
    print(f'attachId: {result["result"]["attachId"]}')
os.unlink(test_file)

# 分卷上传测试
print('\n=== 分卷上传测试 ===')
release_dir = 'D:/OpenClaw/JobsOfAndy/MultiLLMSearch/release'
import requests

files = [
    'MultiLLMSearch_v1.0.0_linux.p1.zip',
    'MultiLLMSearch_v1.0.0_linux.p2.zip',
    'MultiLLMSearch_v1.0.0_linux.p3.zip',
    'MultiLLMSearch_v1.0.0_linux.p4.zip',
]

for filename in files:
    filepath = os.path.join(release_dir, filename)
    if not os.path.exists(filepath):
        print(f'[跳过] {filename} 不存在')
        continue

    size_mb = os.path.getsize(filepath) / (1024*1024)
    print(f'\n上传 {filename} ({size_mb:.1f} MB)...')

    headers = client._get_headers()
    if 'Content-Type' in headers:
        del headers['Content-Type']

    url = f'{client._get_base_url_for_current_auth()}/ku/openapi/uploadAttachment'

    with open(filepath, 'rb') as f:
        file_content = f.read()

    # 重试 3 次
    for attempt in range(3):
        if attempt > 0:
            print(f'  重试 {attempt + 1}...')
            import time
            time.sleep(10)

        try:
            response = requests.post(
                url,
                headers=headers,
                data={'docGuid': doc_guid},
                files={'file': (filename, file_content)},
                timeout=600
            )
            result = response.json()
            if result.get('returnCode') == 200:
                print(f'  [OK] {result["result"]["attachId"]}')
                break
            else:
                print(f'  [失败] {result.get("returnMessage", "")[:60]}')
        except Exception as e:
            print(f'  [异常] {str(e)[:60]}')
