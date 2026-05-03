# Cycle 9 回归分析报告

**日期**: 2026-05-03
**状态**: 回归已确认，修复代码已就绪
**分析者**: cc4feishu (WSL)

## 概述

| 指标 | Cycle 8 | Cycle 9 | 变化 |
|------|---------|---------|------|
| 成功率 | 74.1% (20/27) | 18.5% (5/27) | **-55.6%** |
| 聚合成功率 | 3/3 | 2/3 | -1 |
| 测试平台 | 9 | 9 | = |
| Prompt | 3 | 3 | = |

## 错误分布

| 错误类型 | 出现次数 | 影响平台 |
|----------|----------|---------|
| 浏览器连接失败（CDP误判） | 14 | DB/QW/GLM/GM/CD/DS/KM (prompts 2+3) |
| 重试按钮不存在 | 6 | CD/DB/QW/GPT/GM (prompt 1), GPT (prompts 2+3) |
| HTTP 客户端错误 | 2 | GLM/MIMO (prompt 3 DNS失败) |
| 聚合超时 | 1 | dna_basic aggregate |

## Step 2: 功能验证 — 根因分析

### 根因A: "浏览器连接失败" — 假阳性（影响7/9平台, prompts 2+3）

**根本原因: `--enable-logging --v=1` 触发 `multi_search.py` 关键词误判**

证据链:
1. `browser_automation.py:928-929` (cycle=9): 添加 `--enable-logging --v=1`
2. Chrome verbose 日志产生: `"Failed to connect to MCS endpoint with error -105"`
3. `multi_search.py:502`: `elif "连接失败" in err_output or "connect" in err_output.lower():`
4. "connect" 关键词匹配 MCS 错误消息 → 输出 `[诊断] 浏览器连接失败，可能是CDP端口问题`

**Chrome实际状态: 正常运行**
- 所有平台的 DevTools WebSocket 已绑定（stderr 中确认 `DevTools listening on ws://...`）
- Chrome 进程没有崩溃
- 这些错误发生在多轮共享 Chrome 进程中，stderr 从 prompt 1 累积到 prompts 2+3

### 根因B: "重试按钮不存在" — UAT测试逻辑问题（影响prompt 1 WEB平台）

**根本原因: `retry_failed_platform()` 假设所有 error 状态的卡片都有重试按钮**

- `uat_playwright_test.py:439`: `card.query_selector("button:has-text('重试')")`
- 当 llmchat_final.py 子进程返回空结果（无 `===RESULT===` 标记），卡片显示 error 状态
- 但并非所有错误状态的搜索结果卡片都有"重试"按钮
- GPT 在所有 3 个 prompt 中都出现此错误，其他 WEB 平台仅 prompt 1

### 为何 API-only 平台不受影响

- MIMO 3/3 done — API-only，不走子进程/browser_automation 路径
- GLM prompt 1 done (WEB模式), prompts 2+3 HTTP DNS 失败（独立网络问题）
- API-only 平台不触发 `multi_search.py` 的 stderr 错误检测

## Step 3: 性能分析

由于严重回归，可用的性能数据点有限（仅5/27通过）：

| 平台 | Prompt 1 | Prompt 2 | Prompt 3 | 状态 |
|------|----------|----------|----------|------|
| MIMO | 11.9s done | 13.6s done | 2.3s HTTP err | API-only, 不受影响 |
| GLM | 42.4s done | 1.1s HTTP err | 2.4s HTTP err | WEB模式受回归影响 |
| KM | 134.3s done | 25.6s 假阳性 | 23.4s 假阳性 | hybrid, prompt 1通过 |
| DS | 142.4s done | 23.6s 假阳性 | 24.0s 假阳性 | hybrid, prompt 1通过 |

跨轮性能对比无意义 — 回归阻止了有效的性能数据采集。

**4项cycle=9优化全部未验证**:
1. QW --no-sandbox通用化 → 未验证（QW全部假阳性）
2. GM CAPTCHA检测 → 未验证（GM全部假阳性）
3. CD scrollIntoView → 未验证（CD全部假阳性）
4. DB NOISE_STABLE_SECS动态调整 → 未验证（DB全部假阳性）

## Step 4: 决策 — cycle=10 修复方案

### 修复1: 移除 `--enable-logging --v=1` (browser_automation.py)
- **文件**: `libs/browser/browser_automation.py:926-929`
- **操作**: 仅保留 `--no-sandbox`，移除 `--enable-logging --v=1`
- **理由**: 两个参数是假阳性的唯一起源；移除后所有平台的stderr恢复干净，不再触发"connect"误判

### 修复2: 加固 multi_search.py 错误解析器
- **文件**: `MultiLLMSearch/scripts/multi_search.py:502-503`
- **操作**: "connect"检测排除 MCS/GCM/endpoint 关键词
- **理由**: 即使未来再次添加 diagnostic logging，也不会产生假阳性
- **仅当匹配行存在时**才判定为CDP连接失败，排除Chrome内部诊断信息

### 保留项
- `--no-sandbox` 通用化保留 — QW Chrome 崩溃修复仍需此参数
- llmchat_final.py cycle=9 改动（GM CAPTCHA、CD scrollIntoView、DB NOISE_STABLE_SECS）全部保留 — 这些是纯功能优化，不会影响子进程通信

## 期望修复后效果

- **假阳性 "浏览器连接失败"**: 消除（14/27 → 0）
- **恢复基准**: ~74.1%（仅剩 "重试按钮不存在" 和已知外部问题）
- **实际验证 cycle=9 的 4 项优化**: 在恢复后的 baseline 上可正常验证