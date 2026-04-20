#!/usr/bin/env python3
"""检查附件是否真实存在"""
import os, sys, requests
os.environ["SANDBOX_USERNAME"] = "buanan"
os.environ["PYTHONIOENCODING"] = "utf-8"
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.path.insert(0, "D:/OpenClaw/JobsOfAndy/libs/browser/ku-doc-manage/scripts")

from ku_api_client import KuApiClient

client = KuApiClient()
doc_guid = "8L0TRFD48KpGKH"

# 已知上传成功的附件
attachments = [
    ("MultiLLMSearch_v1.0.0_windows.zip", "4d5b4e479a43433eb6e526aabc91fb5a"),
    ("merge_splits.bat", "638a96fab5d245939719d6a2ff62b788"),
    ("merge_splits.sh", "616ac0cc78984316bcbacf44a13b954d"),
    # Linux 分卷
    ("linux.z01", "396bf0f8efdc44c98aae58c9e01959af"),
    ("linux.z02", "e959b71f0d374febbeac3a17d8f54640"),
    ("linux.z03", "8e4f9384cd494868b8fd3a6dcfc0ef5b"),
    ("linux.z04", "8205f1878cd6421ba3ef44cc157c30bf"),
    ("linux.z05", "cc9beae71d14456b84d082074c1e02f4"),
    ("linux.z06", "d1a0e5f824f844adabbe4bfaf2277292"),
    ("linux.z07", "01c9a3682e014d6f9e971c170cdfa2c5"),
    # Windows 分卷
    ("windows.z01", "beeb066b53ce4950af8df719896b814c"),
    ("windows.z02", "223b7c03ba744dc3ad19e56abf021285"),
    ("windows.z03", "3e81322871154d7083c06557e4a59ae6"),
    ("windows.z04", "2b64a3c521fc4a13b486203bdf2ca96b"),
]

print("=" * 60)
print("验证附件是否存在")
print("=" * 60)

headers = client._get_headers()

for name, attach_id in attachments:
    # 构建附件下载 URL
    url = f"https://rte.weiyun.baidu.com/wiki/attach/api/downloadAddress?attachId={attach_id}&docGuid={doc_guid}"

    try:
        response = requests.head(url, headers=headers, timeout=10, allow_redirects=True)
        status = "✅" if response.status_code == 200 else f"❌ ({response.status_code})"
        print(f"{status} {name}: {attach_id[:20]}...")
    except Exception as e:
        print(f"❌ {name}: {str(e)[:30]}")
