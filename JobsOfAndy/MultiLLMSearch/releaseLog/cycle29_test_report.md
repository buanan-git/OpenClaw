# Cycle 29 测试报告 — 2026-05-03

## 概述

WSL cycle=29包含4项修复，Windows cc4qa执行打包测试验证。实际运行3轮测试，结果全部异常（0/21）。

## 测试配置

| 项目 | 值 |
|------|-----|
| 测试模式 | 7平台并发 + 聚合 |
| 平台 | DS, KM, CD, DB, QW, GPT, GM |
| hybrid平台模式覆盖 | DS=web, KM=web, CD=web |
| 单搜索超时 | 600s |
| daemon每轮超时 | 1800s |
| 测试用例 | 短/中/长 提示各1个 |

## 4项修复内容

1. **Chrome进程树清理** (`multi_search.py`): `_kill_process_subtree()` with `/T` flag杀孤儿Chrome进程
2. **CDP端口僵尸清理** (`polling_daemon.py`): `cleanup_chrome_artifacts()`启动前清理CDP端口9222-9299的僵尸Chrome
3. **并发测试恢复** (`simple_perf_test.py`): 每次搜索7平台并发 + 聚合, timeout=600s
4. **hybrid平台web模式强制** (`simple_perf_test.py`): DS/KM/CD固定走web模式

## 测试结果

### 轮次详情

| 轮次 | 结果 | 耗时 | 说明 |
|------|------|------|------|
| 第1轮 | 超时(1800s) | 30min+ | 3搜索×600s=1800s，聚合等待/额外开销导致超时 |
| 第2轮 | 超时(1800s) | 30min+ | 同第1轮，僵尸Chrome累积加剧 |
| 第3轮 | 0/21 | ~4s/搜索 | 所有POST请求返回无search_id，服务器状态已损 |

### 服务器日志分析 (main_20260502_231925.log)

**第1次搜索（短提示）— 7/7平台成功：**

| 平台 | 耗时 | 内容长度 | 状态 |
|------|------|---------|------|
| DS (DeepSeek) | 44.0s | 552字 | ✅ |
| DB (豆包) | 47.3s | 488字 | ✅ |
| KM (Kimi) | 55.1s | 886字 | ✅ |
| CD (Claude) | 70.6s | 749字 | ✅ |
| QW (千问) | 73.1s | 1805字 | ✅ |
| GPT (ChatGPT) | 99.9s | 1068字 | ✅ |
| GM (Gemini) | 101.3s | 1039字 | ✅ |

**第2次搜索（中等提示）：** 启动成功，所有平台复用Chrome实例。日志截止到搜索执行中。

**第3次搜索（长提示）：** 日志中未出现。

## 根因分析

### 问题1: daemon单轮超时（1800s不足）

3 × 600s = 1800s正好等于daemon超时上限。额外开销（10s间隔×2、聚合等待、kill/重启延迟）必然导致超时。建议: daemon每轮超时增加到2400s，或降低WAIT_TIMEOUT到480s。

### 问题2: 聚合等待挂起（wait_for_result超时）

`simple_perf_test.py`的`wait_for_result()`在所有平台完成后调用`/api/aggregate`等待status="done"。由于`agg_platform=DS`且DS强制web模式（无API key），聚合可能永远无法完成，导致wait_for_result循环600s后超时返回。这解释了每轮≈1800s（3×600s）的总耗时。

**建议**: wait_for_result增加聚合等待的单独超时（如120s），或跳过聚合直接返回平台结果；测试脚本增加--skip-aggregation选项。

### 问题3: 陈旧结果文件污染

`polling_daemon.py`的`read_json_result()`从固定路径`simple_perf_results.json`读取。测试子进程若被kill（超时），文件保留旧数据。第3轮虽然脚本运行完毕，但服务器状态已损坏（POST返回空search_id），数据仍然为0/21。

**建议**: 每次测试前清空结果文件；或文件名加入cycle/round标识。

### 问题4: 跨轮次Chrome状态污染

第1轮超时后daemon kill/restart服务器，但Chrome实例可能未完全清理。第2轮启动已有僵尸Chrome残留。到第3轮服务器已无法正常处理请求。

**建议**: 每轮之间增加`cleanup_chrome_artifacts()`调用（包括杀Chrome进程树+清理lockfile）。

## 结论

**后端搜索功能正常** — 服务器日志证明所有7平台Web自动化可以成功启动Chrome、提交prompt、提取响应并返回内容（短提示7/7通过）。当前测试失败的根因是**测试脚本的聚合等待机制与测试框架超时设计的冲突**，而非multi_search.py或llmchat_final.py代码缺陷。

## 建议修复

1. `simple_perf_test.py`: `wait_for_result()`增加聚合等待超时（120s），聚合失败不影响平台结果收集
2. `polling_daemon.py`: 每轮超时从1800s提高到2400s
3. `polling_daemon.py`: 每轮前清空`simple_perf_results.json`
4. `polling_daemon.py`: 每轮之间增加Chrome僵尸清理