#!/usr/bin/env python3
"""使用数字员工认证方式上传"""
import os, sys, json
import requests

os.environ["SANDBOX_USERNAME"] = "buanan"
os.environ["PYTHONIOENCODING"] = "utf-8"
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.path.insert(0, "D:/OpenClaw/JobsOfAndy/libs/browser/ku-doc-manage/scripts")

import urllib3
import yaml

# 读取数字员工认证配置
config_path = "D:/OpenClaw/JobsOfAndy/libs/browser/ku-doc-manage/scripts/config.yaml"
with open(config_path, 'r', encoding='utf-8') as f:
    config = yaml.safe_load(f)

digital_auth = config.get('digital_auth', {})
ak = digital_auth.get('ak', '')
sk = digital_auth.get('sk', '')

print("=" * 60)
print("使用数字员工认证上传附件")
print("=" * 60)

doc_guid = "qfG3DLoXfC6HGL"
url = "https://ku.baidu-int.com/wiki/so/ku/openapi/uploadAttachment"

print(f"\nURL: {url}")
print(f"docGuid: {doc_guid}")
print(f"AK: {ak}")

# 创建测试文件
import tempfile
with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="utf-8") as f:
    f.write("Test attachment via digital auth")
    test_file = f.name

# 使用数字员工认证的 headers
headers = {
    "ak": ak,
    "sk": sk,
}

with open(test_file, "rb") as f:
    file_content = f.read()

files = {"file": ("test_digital_auth.txt", file_content, "text/plain")}
data = {"docGuid": doc_guid}

print("\n发送请求...")
try:
    response = requests.post(
        url,
        headers=headers,
        data=data,
        files=files,
        timeout=60
    )

    print(f"HTTP 状态码: {response.status_code}")

    result = response.json()
    print(f"\n响应:")
    print(json.dumps(result, ensure_ascii=False, indent=2))

except Exception as e:
    print(f"\n异常: {e}")

import os
os.unlink(test_file)

print(f"\n验证: https://ku.baidu-int.com/d/{doc_guid}")
