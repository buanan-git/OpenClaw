{
  "version": "1.0",
  "created_at": "2026-04-29T21:25:53.627603",
  "last_updated": "2026-05-03T18:15:00+08:00",
  "documents": [
    {
      "file": "log-analysis.md",
      "title": "主分析文档",
      "size": 24319,
      "report_range": "1-2",
      "created_at": "2026-04-29T21:25:53.627752",
      "is_active": false
    },
    {
      "file": "log-analysis-part3.md",
      "title": "分析文档 Part 1",
      "size": 81427,
      "report_range": "3-?",
      "created_at": "2026-04-29T21:25:53.751846",
      "is_active": true
    },
    {
      "file": "cycle9_analysis_report.md",
      "title": "Cycle 9 回归分析报告",
      "size": 0,
      "report_range": "9",
      "created_at": "2026-05-03T18:15:00+08:00",
      "is_active": true
    }
  ],
  "reports": [
    {
      "number": 1,
      "title": "报告 #1",
      "file": "log-analysis.md",
      "content_preview": "**本报告的改动状态**：修复已应用到源码，**尚未打包成 EXE，未经 EXE 验证**\n\n**本次分析的 log**：`win-log/main_20260420_183402.log`（开发版运行）\n\n#### 分步耗时（从 log 提取的实测数据）\n\n| 平台 | Step1 输入框 | Step2 填写提交 | Step3 等待响应 | Step4 复制按钮 | Step5 复制读取 | 总耗时 | 状态 |\n|------|-------------|--------------|--------------|--------------|--------------|--------|------|\n| DS | ~500ms | ~2s | ~45s | ~200ms | ~500ms | ~48s | ✅ |\n| DB | ~300ms | ~2s | **60s(超时)** | — | — | >60s | ❌ |\n| KM | ~200ms | ~3s | ~60s | ~1s | ~1s | ~65s | ✅ |\n| QW | **~14s** | ~3s | ...",
      "size": 1996,
      "hash": "3b7344a89c22d2ea",
      "log_file": "`win-log/main_20260420_183402.log"
    },
    {
      "number": 2,
      "title": "报告 #2",
      "file": "log-analysis.md",
      "content_preview": "**运行环境**：开发版（`python.exe` 直接运行 `libs/tokenless/llmchat_final.py`），代码改动已全部生效\n**log 文件**：`MultiLLMSearch/logs/main_20260416_103012.log`（位置：开发版 logs/，非 releaseLog）\n**本轮内容**：2次搜索请求 + 3次聚合触发\n\n#### 时间线\n\n| 事件 | 时间 | 耗时 |\n|------|------|------|\n| 第1轮 7平台并发开始 | 10:50 | — |\n| 第1轮各平台完成 | ~10:51 | ~50~85s |\n| 第1次聚合 API | 10:51:48 → 10:53:45 | **117s（全量）** |\n| 第1次 suggestions API | 10:53:45 → 10:53:49 | 4s |\n| 第2轮 7平台并发开始 | ~11:01 | — |\n| 第2轮各平台完成 | ~11:12 | ~60~104s |\n| 第2次聚合 API | 11:12:13 → 11:13:43 | **9...",
      "size": 5437,
      "hash": "42b7601639dafcc0",
      "log_file": "`MultiLLMSearch/logs/main_20260416_103012.log"
    },
    {
      "number": 3,
      "title": "报告 #3",
      "file": "log-analysis-part3.md",
      "content_preview": "**运行环境**：EXE（`MultiLLMSearch_v1.0.0_windows/MultiLLMSearch.exe`），**旧包，未包含报告 #2 的任何源码修复**\n**log 文件**：`JobsOfAndy/releaseLog/win-log/main_20260421_001235.log`（194KB，2803行）\n**本轮内容**：3次搜索 + 2次聚合（第2次聚合日志中已完成，共 153s）\n**注（LOGS_DIR 路径）**：旧代码 `dirname × 3` 导致 EXE 写入 `JobsOfAndy/releaseLog/win-log/`（偏上一级），源码中已修正为 `dirname × 2` → 新包起写入 `MultiLLMSearch/releaseLog/win-log/`\n\n#### 时间线\n\n| 事件 | 时间 | 耗时/备注 |\n|------|------|----------|\n| **第1搜索** 7平台并发开始 | ~00:08 | — |\n| GPT 完成（第1次Step4失败→自动重试→成功） | ~00:09 | 66.7...",
      "size": 39949,
      "hash": "cc28ff24797b519b",
      "log_file": "`JobsOfAndy/releaseLog/win-log/main_20260421_001235.log"
    },
    {
      "number": 11,
      "title": "报告 #11",
      "file": "log-analysis-part3.md",
      "content_preview": "**log 文件**：`main_20260423_234628.log`\n\n#### 问题现象\n\n点击\"重新分析\"按钮后，聚合每次都走全量模式，而非增量模式。\n\n**日志证据**：\n```\n[聚合] 平台数: 7, 合并内容长度: 50891 字符\n[聚合] 聚合 Prompt 总长度: 51212 字符    ← 差值 321（仅 prompt 前缀）\n\n[聚合] 平台数: 6, 合并内容长度: 48184 字符\n[聚合] 聚合 Prompt 总长度: 48505 字符    ← 差值 321（仅 prompt 前缀）\n\n[聚合] 平台数: 7, 合并内容长度: 70224 字符\n[聚合] 聚合 Prompt 总长度: 70545 字符    ← 差值 321（仅 prompt 前缀）\n```\n\n如果是增量模式，`prev_aggregate`（上次聚合结果，约 15000-20000 字符）会被加入 prompt，差值应为 15000+ 而非 321。\n\n#### 根因分析\n\n**代码位置**：`main.py` line ~1016\n\n```python\n# /api/upda...",
      "size": 1822,
      "hash": "31418ba164f4e5c9",
      "log_file": "`main_20260423_234628.log"
    },
    {
      "number": 12,
      "title": "报告 #12",
      "file": "log-analysis-part3.md",
      "content_preview": "**log 文件**：`main_20260423_234628.log`（最新运行）\n**sid**：`c5ab14f0`\n\n#### 全链路耗时表\n\n| 平台 | Step1 输入框 | Step2 填写提交 | Step3 等待响应 | Step4 复制按钮 | 总耗时 | 状态 | 内容长度 |\n|------|-------------|---------------|---------------|---------------|--------|------|----------|\n| GM | — | — | — | — | 42.8s | ❌ error | 0 |\n| GPT | 321ms | 5.8s | 58.1s | 5.6s | 94.8s | ✅ done | 4294 |\n| QW | 172ms | 6.6s | 71.3s | 3.1s | 99.7s | ✅ done | 4612 |\n| DS | 134ms | 2.7s | 115.2s | 3.7s | 135.2s | ✅ done | 10454 |\n| DB | 284ms | 3....",
      "size": 11224,
      "hash": "003437df2d641d22",
      "log_file": "`main_20260423_234628.log"
    }
  ],
  "settings": {
    "max_file_size": 102400,
    "split_strategy": "size_based",
    "maintain_history": true
  }
}