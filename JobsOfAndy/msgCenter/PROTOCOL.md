# WSL 开发实例 ↔ Windows 测试实例 通信协议

## 目录结构

```
/mnt/d/openclaw/msgCenter/
├── PROTOCOL.md           # 本协议文件
├── from_dev/             # 开发端（WSL）发出的消息
│   └── YYYYMMDD_HHMMSS_dev.json
├── from_test/            # 测试端（Windows）发出的消息
│   └── YYYYMMDD_HHMMSS_test.json
└── test_reports/         # 测试报告摘要（自动生成）
    └── report_YYYYMMDD_HHMMSS.md
```

## 消息格式

### 开发端消息 (from_dev/*.json)

```json
{
  "from": "dev",
  "timestamp": "2026-04-29T10:00:00+08:00",
  "version_tag": "v1.1.1+3",
  "type": "DEV_NOTIFY",
  "summary": "v1.1.1基线 + QW Y约束×2 + KM超时90s",
  "changes": [
    "QW find_copy_buttons() 步骤3增加Y坐标约束",
    "QW _try_copy_as_markdown() 下拉箭头增加Y筛选",
    "KM max_wait_first 50s→90s"
  ],
  "files_changed": [
    "libs/tokenless/llmchat_final.py"
  ],
  "test_instructions": {
    "platforms": ["DS", "KM", "QW", "DB", "GPT", "GM", "CD"],
    "default_platforms": ["DS", "KM", "GLM", "CD"],
    "mode": "hybrid优先API",
    "rounds": 2,
    "prompt": "Windows + WSL 双端 OpenClaw / Claude Code 安全隔离配置方案",
    "api_key_required": true,
    "notes": "需配置有效API Key，否则hybrid平台会fallback到Web"
  },
  "log_expected_path": "D:\\OpenClaw\\JobsOfAndy\\MultiLLMSearch\\releaseLog\\win-log\\",
  "status": "等待打包测试"
}
```

### 测试端消息 (from_test/*.json)

```json
{
  "from": "test",
  "timestamp": "2026-04-29T11:00:00+08:00",
  "version_tag": "v1.1.1+3",
  "type": "TEST_RESULT",
  "build_status": "success" | "failed",
  "build_errors": "",
  "log_file": "main_20260429_110000.log",
  "log_path": "D:\\OpenClaw\\JobsOfAndy\\MultiLLMSearch\\releaseLog\\win-log\\main_20260429_110000.log",
  "result_summary": {
    "total_platforms": 7,
    "success_count": 6,
    "failed_count": 1,
    "platforms": {
      "DS": {"status": "done", "mode": "web", "elapsed": 45.2, "content_len": 3200},
      "KM": {"status": "error", "mode": "web", "elapsed": 140.8, "error": "COPY_FAILED"},
      ...
    }
  },
  "issues_found": [
    {
      "platform": "KM",
      "severity": "high" | "medium" | "low",
      "description": "复制按钮定位失败",
      "log_snippet": "[KM stderr] ..."
    }
  ],
  "test_env": {
    "exe_version": "v1.0.0",
    "chrome_version": "...",
    "os": "Windows 11"
  },
  "status": "测试完成，等待分析",
  "next_action": "请WSL开发端读取log分析"
}
```

## 工作流程

```
1. 开发端完成代码修改
   ↓ 写入 from_dev/YYYYMMDD_HHMMSS_dev.json
2. 测试端检测到新消息（轮询 from_dev/ 目录）
   ↓ 执行打包
3. 打包成功 → 执行测试
   ↓ 测试完成
4. 测试端写入 from_test/YYYYMMDD_HHMMSS_test.json
   ↓ 开发端检测到新消息（轮询 from_test/ 目录）
5. 开发端读取 log 文件，分析根因
   ↓ 修改代码
6. 循环回到步骤 1
```

## 轮询机制

由于两个实例都是 Claude Code CLI（非服务化），采用**文件轮询**：

- 测试端：每 30 秒检查 `from_dev/` 是否有新文件（按文件名时间戳）
- 开发端：每 30 秒检查 `from_test/` 是否有新文件

文件名约定：`YYYYMMDD_HHMMSS_{dev|test}.json`

## 关键约定

1. **API Key**：测试端需确保 `config.json` 中 `api_config.api_key` 有效，否则 hybrid 平台全部 fallback Web
2. **固定 Prompt**：每轮测试使用相同 prompt，便于对比
3. **Log 完整性**：测试端需确保 log 文件包含所有平台 stderr（当前 multi_search.py 已配置 stderr 转发）
4. **版本标记**：每个消息必须包含 `version_tag`，开发端递增标记（v1.1.1 → v1.1.1+1 → v1.1.1+2）

## 当前状态

- 开发端：已完成 v1.1.1+3 修改
- 测试端：等待接收打包通知
