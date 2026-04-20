#!/usr/bin/env python3
import os
os.environ['SANDBOX_USERNAME'] = 'buanan'
import sys
sys.path.insert(0, 'D:/OpenClaw/JobsOfAndy/libs/browser/ku-doc-manage/scripts')
from ku_api_client import KuApiClient

client = KuApiClient()
doc_guid = '8L0TRFD48KpGKH'

print('上传 Windows zip...')
result = client.upload_attachment(doc_guid, 'D:/OpenClaw/JobsOfAndy/MultiLLMSearch/release/MultiLLMSearch_v1.0.0_windows.zip')
print(f'完整返回: {result}')
