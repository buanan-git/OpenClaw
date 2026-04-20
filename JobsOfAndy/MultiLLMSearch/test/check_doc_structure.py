#!/usr/bin/env python3
"""检查文档完整数据结构"""
import os, sys, json
os.environ["SANDBOX_USERNAME"] = "buanan"
os.environ["PYTHONIOENCODING"] = "utf-8"
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.path.insert(0, "D:/OpenClaw/JobsOfAndy/libs/browser/ku-doc-manage/scripts")

from ku_api_client import KuApiClient

client = KuApiClient()
doc_guid = "8L0TRFD48KpGKH"

result = client.query_content(doc_guid)

if result.get("returnCode") == 200:
    content = result.get("result", {})

    print("=" * 60)
    print("文档完整数据结构")
    print("=" * 60)

    # 打印所有顶层字段
    print("\n顶层字段:")
    for key in content.keys():
        value = content[key]
        if isinstance(value, list):
            print(f"  {key}: list[{len(value)}]")
        elif isinstance(value, dict):
            print(f"  {key}: dict[{len(value)} keys]")
        elif isinstance(value, str):
            print(f"  {key}: '{value[:50]}...'" if len(str(value)) > 50 else f"  {key}: '{value}'")
        else:
            print(f"  {key}: {type(value).__name__}")

    # 查找附件相关字段
    print("\n查找附件相关字段:")
    def find_attachments(obj, path=""):
        if isinstance(obj, dict):
            for key, value in obj.items():
                new_path = f"{path}.{key}" if path else key
                if "attach" in key.lower() or "file" in key.lower():
                    print(f"  发现: {new_path}")
                    print(f"    类型: {type(value).__name__}")
                    if isinstance(value, (list, dict)):
                        print(f"    内容: {json.dumps(value, ensure_ascii=False)[:200]}")
                    else:
                        print(f"    值: {value}")
                find_attachments(value, new_path)
        elif isinstance(obj, list):
            for i, item in enumerate(obj):
                find_attachments(item, f"{path}[{i}]")

    find_attachments(content)

    # 打印完整 JSON（截断）
    print("\n完整 JSON (前 3000 字符):")
    print(json.dumps(content, ensure_ascii=False, indent=2)[:3000])
