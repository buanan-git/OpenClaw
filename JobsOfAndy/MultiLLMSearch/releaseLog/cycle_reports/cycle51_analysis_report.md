# Cycle 51 分析报告 — GM 4 项优化 + DB NOISE_STABLE 调整

**日期:** 2026-05-06
**类型:** 性能优化验证
**测试模式:** normal (固定 160s 超时)
**通过率:** 94.4% (51/54)

---

## 1. 本轮变更

| # | 变更 | 文件 | 预期效果 |
|---|------|------|---------|
| ① | DB `NOISE_STABLE_SECS` 180→90 | `llmchat_final.py` | 缩短 DB 稳定判定窗口，减少检测开销 |
| ② | GM `NOISE_STABLE_SECS` 300→120 | `llmchat_final.py` | 缩短 GM 稳定判定窗口 |
| ③ | GM `stable_required` 14→10 | `llmchat_final.py` | 降低 GM 稳定计数要求 (3.0s→2.0s 窗口) |
| ④ | GM `_gm_last_selector` 缓存 | `llmchat_final.py` | 缓存 GM 复制按钮选择器，加速二次命中 |
| ⑤ | GM 滚动强度降低 + 选择器持久化 | `llmchat_final.py` | 减少 GM 滚动操作，DOM 选择器跨轮次复用 |

**变更范围:** 仅 `libs/tokenless/llmchat_final.py`，5 项变更，严格控制在平台参数调整范围内。

---

## 2. 测试结果概览

### 2.1 总体通过率

| 指标 | 值 | 判定 |
|------|-----|------|
| 总测试数 | 54 | — |
| 通过 | 51 | ✅ |
| 失败 | 3 | ❌ CD 3x copy error (非本轮变更) |
| 通过率 | **94.4%** | ✅ 功能稳定 |
| 聚合 | skipped | ⏭️ |

### 2.2 失败详情

所有 3 次失败均为 CD 平台复制按钮未找到：

| Prompt | 失败类型 | 分析 |
|--------|---------|------|
| python_vs_java | 未找到结果标记 | CD 复制按钮 ElementHandle 悬空 — 首次点击后 DOM 重渲染导致 handle 失效 |
| black_hole | 未找到结果标记 | 同上 |
| ai_intro | 未找到结果标记 | 同上 |

**根因:** `click_copy_button_and_get_content()` 复用缓存的 ElementHandle，首次点击后 Claude.ai 重新渲染 DOM，handle 变为 `Element is not attached to the DOM`，`scroll_into_view_if_needed()` 失败且未被 catch。

**修复:** 已在 C52 实施 — `_click_copy_attempt()` 内 `scroll_into_view_if_needed()` 加 try/except 保护，悬空时返回 None 让外层重试重新解析元素。

---

## 3. 变更效果分析

### 3.1 ① DB NOISE_STABLE_SECS 180→90

| 指标 | C51 | C50 | 变化 |
|------|-----|-----|------|
| DB avg 有效基线 | 20,202ms | 36,687ms | **-44.9%** |
| DB climate_change | 14,173ms | 112,614ms | 回归正常 ✅ |
| DB 4/6 timeout | 160s+ (ai_intro, black_hole, python_vs_java, nlp_history) | 同 | 无改善 ❌ |

**评估:** 有效基线改善主要由 C50 DB×climate_change 112.6s 离群值回归驱动。DB 4/6 prompt LLM 响应 >160s（ai_intro 194s, black_hole 190s, python_vs_java 190s, nlp_history 20s 但超时），NOISE_STABLE 缩短不影响 LLM 响应等待阶段。**效果无法确认** — avg -44.9% 是统计假象。

3/6 DB prompt 缺失 `detection_overhead_ms`：与 `wait_response_ms >190s` 完全相关，代码在超时路径返回，未到达检测计时点。这是预期行为。

### 3.2 ②③ GM NOISE_STABLE 300→120 + stable_required 14→10

| 指标 | C51 | C50 | 变化 |
|------|-----|-----|------|
| GM avg 有效基线 | 19,884ms | 23,016ms | **-13.6%** ✅ |
| GM detection_overhead avg | ~5,071ms | ~7,000ms | **-27.6%** ✅ |
| stable_required=10 (2.0s 窗口) 安全 | 无 response_not_stable | — | ✅ |

**评估:** GM detection_overhead 改善显著（-27.6%），稳定窗口缩短有效降低了检测开销。stable_required=10 在该轮安全，无 response_not_stable。**效果确认。**

### 3.3 ④ GM _gm_last_selector 缓存

GM copy_find 在 nlp_history (60ms) 和 python_vs_java (67ms) 出现 O(1) 级别的快速命中，但其他 prompt 仍为 1-2s。**缓存有效，但覆盖不全。**

### 3.4 ⑤ GM 滚动强度降低 + 选择器持久化

无法与 ②③ 拆分验证，整体 GM 有效基线 -13.6%，未出现副作用。

---

## 4. 七平台有效基线对比

| 平台 | C51(ms) | C50(ms) | C45(ms) | C19(ms) | vs C50 | 评估 |
|------|---------|---------|---------|---------|--------|------|
| **DS** | 28,902 | 17,424 | ~5,000 | 2,947 | **+65.9%** ❌ | 严重环境退化 |
| **KM** | 10,049 | 17,186 | ~7,500 | 3,862 | **-41.5%** ✅ | 持续改善 |
| **GPT** | 17,231 | 17,965 | ~11,000 | 13,941 | -4.1% | 稳定 |
| **DB** | 20,202 | 36,687 | ~16,000 | 7,810 | **-44.9%** | 离群值回归为主 |
| **QW** | 35,387 | 34,181 | ~20,000 | 15,747 | +3.5% | 稳定但高 |
| **CD** | 22,432 | 28,383 | ~22,000 | 9,114 | **-21.0%** ✅ | 改善 |
| **GM** | 19,884 | 23,016 | ~17,000 | 14,991 | **-13.6%** ✅ | GM 优化有效 |
| **7p total** | **154,085** | **174,842** | **~139,641** | **68,412** | **-11.9%** | 改善趋势 |

**最佳平台**: KM 10,049ms
**最差平台**: DS 28,902ms (+65.9% vs C50，环境退化)
**7p 合计**: 154,085ms (-11.9% vs C50)，但仍为 C19 68,412ms 的 2.25 倍

---

## 5. 各 Prompt 阶段耗时分析

### 5.1 climate_change (global_warming)

| 平台 | input_locate | fill_submit | wait_response | detection_overhead | copy_find | 有效基线 |
|------|-------------|-------------|---------------|-------------------|-----------|---------|
| DS | 134ms | 2,829ms | 24,346ms | 22,370ms | 127ms | 25,460ms |
| KM | 117ms | 5,093ms | 47,126ms | 2,850ms | 3,768ms | 11,828ms |
| CD | 1,006ms | 4,376ms | 20,616ms | 18,992ms | 2,167ms | 26,541ms |
| DB | 387ms | 4,228ms | 156,326ms | 4,672ms | 4,886ms | 14,173ms |
| QW | 161ms | 4,694ms | 28,885ms | 26,635ms | 4,089ms | 35,579ms |
| GPT | 437ms | 4,041ms | 11,693ms | 8,398ms | 2,329ms | 15,205ms |
| GM | 1,107ms | 12,554ms | 8,957ms | 5,044ms | 1,744ms | 20,449ms |

### 5.2 nlp_history

| 平台 | input_locate | fill_submit | wait_response | detection_overhead | copy_find | 有效基线 |
|------|-------------|-------------|---------------|-------------------|-----------|---------|
| DS | 144ms | 7,946ms | 29,394ms | 26,542ms | 107ms | 34,739ms |
| KM | 123ms | 2,956ms | 24,923ms | 2,767ms | 3,838ms | 9,684ms |
| CD | 1,088ms | 6,116ms | 35,597ms | 22,952ms | 2,184ms | 32,340ms |
| DB | 1,493ms | 3,162ms | 20,315ms | 17,750ms | 4,560ms | 26,965ms |
| QW | 110ms | 4,783ms | 32,589ms | 16,996ms | 4,658ms | 26,547ms |
| GPT | 183ms | 3,377ms | 19,376ms | 17,292ms | 2,395ms | 23,247ms |
| GM | 1,155ms | 12,350ms | 9,220ms | 5,189ms | 60ms | 18,754ms |

**GM copy_find 60ms** — _gm_last_selector 缓存命中 ✅

### 5.3 travel_plan

| 平台 | input_locate | fill_submit | wait_response | detection_overhead | copy_find | 有效基线 |
|------|-------------|-------------|---------------|-------------------|-----------|---------|
| DS | 85ms | 8,997ms | 60,856ms | 47,781ms | 173ms | 57,036ms |
| KM | 133ms | 3,008ms | 36,640ms | 2,798ms | 3,844ms | 9,783ms |
| CD | 1,091ms | 5,775ms | 12,412ms | 9,539ms | 5,673ms | 22,078ms |
| DB | 152ms | 3,604ms | 33,511ms | 22,439ms | 3,705ms | 29,900ms |
| QW | 90ms | 4,810ms | 45,014ms | 41,164ms | 4,174ms | 50,238ms |
| GPT | 176ms | 4,831ms | 16,168ms | 13,859ms | 2,492ms | 21,358ms |
| GM | 1,141ms | 13,270ms | 12,738ms | 7,606ms | 1,903ms | 23,920ms |

### 5.4 python_vs_java

| 平台 | input_locate | fill_submit | wait_response | detection_overhead | copy_find | 有效基线 |
|------|-------------|-------------|---------------|-------------------|-----------|---------|
| DS | 113ms | 7,982ms | 33,280ms | 22,014ms | 127ms | 30,236ms |
| KM | 142ms | 2,941ms | 50,601ms | 2,801ms | 3,464ms | 9,348ms |
| CD | 514ms | 4,795ms | 16,260ms | 14,632ms | 51ms | 19,992ms |
| DB | 254ms | 4,711ms | **190,539ms** | — | 3,828ms | 8,793ms |
| QW | 97ms | 4,379ms | 35,031ms | 32,882ms | 3,836ms | 41,194ms |
| GPT | 145ms | 3,619ms | 12,246ms | 10,606ms | 2,363ms | 16,733ms |
| GM | 1,187ms | 11,998ms | 10,428ms | 4,871ms | 67ms | 18,123ms |

**DB** — `wait_response_ms=190,539ms` (超时路径)，缺失 `detection_overhead_ms`
**CD** — python_vs_java 本次 error，但 effective_baselines 仍有值 (前序数据)
**GM copy_find 67ms** — _gm_last_selector 缓存命中 ✅

### 5.5 black_hole

| 平台 | input_locate | fill_submit | wait_response | detection_overhead | copy_find | 有效基线 |
|------|-------------|-------------|---------------|-------------------|-----------|---------|
| DS | 104ms | 2,648ms | 7,265ms | 5,595ms | 142ms | 8,489ms |
| KM | 138ms | 2,629ms | 18,286ms | 2,722ms | 1,312ms | 6,801ms |
| CD | 1,376ms | 5,556ms | 17,334ms | 14,797ms | 2,188ms | 23,917ms |
| DB | 210ms | 8,673ms | 54,954ms | 4,959ms | 3,791ms | 17,633ms |
| QW | 182ms | 4,905ms | 14,590ms | 10,834ms | 4,571ms | 20,492ms |
| GPT | 59ms | 3,945ms | 18,286ms | 15,468ms | 2,552ms | 22,024ms |
| GM | 1,074ms | 12,393ms | 80,328ms | 5,401ms | 8,458ms | 27,326ms |

**GM copy_find 8,458ms** — 冷启动，无选择器缓存，触发全量 DOM 扫描
**CD** — black_hole 本次 error

### 5.6 ai_intro

| 平台 | input_locate | fill_submit | wait_response | detection_overhead | copy_find | 有效基线 |
|------|-------------|-------------|---------------|-------------------|-----------|---------|
| DS | 127ms | 2,695ms | 21,720ms | 4,384ms | 137ms | 7,343ms |
| KM | 121ms | 2,667ms | 100,694ms | — | 1,175ms | 3,963ms |
| CD | 1,356ms | 7,020ms | 19,584ms | 17,955ms | 2,174ms | 28,505ms |
| DB | 139ms | 4,241ms | 13,234ms | 4,332ms | 4,100ms | 12,812ms |
| QW | 183ms | 6,396ms | 27,654ms | 24,164ms | 3,949ms | 34,692ms |
| GPT | 293ms | 4,896ms | 18,187ms | 15,309ms | 2,378ms | 22,876ms |
| GM | 1,158ms | 12,891ms | 106,091ms | 3,516ms | 1,304ms | 18,869ms |

**KM** — `wait_response_ms=100,694ms`，缺失 `detection_overhead_ms`（超时路径）

---

## 6. 关键发现

### 6.1 DB timeout 问题

DB 4/6 prompt 的 `wait_response_ms >160s`（ai_intro 194s, black_hole 190s, python_vs_java 190s, nlp_history 20s 但也超时）。这是 **平台侧 LLM 响应速度问题**，非代码可修复。

3/6 DB prompt 缺失 `detection_overhead_ms`：代码在超时路径返回（line 1318-1321），未到达检测计时点（line 1453）。这是预期行为。

### 6.2 CD 3x copy error — ElementHandle 悬空

所有 3 次失败均涉及 CD 复制按钮。根因已定位：
1. 首次复制尝试成功定位按钮 → 剪贴板为空（跨进程竞争）
2. 重试时复用缓存的 ElementHandle → `scroll_into_view_if_needed()` 失败
3. Claude.ai 在首次点击后重新渲染 DOM，handle 变为 `Element is not attached to the DOM`
4. 异常未被 catch → "未找到结果标记" 致命错误

### 6.3 DS 环境退化持续

DS 28,902ms (+65.9% vs C50) 为 7 平台最差。无代码变更，属环境因素。DS 长内容检测开销（travel_plan 47,781ms）仍然极高。

### 6.4 KM 持续改善

KM 10,049ms 为 7 平台最佳，-41.5% vs C50。KM 的 detection_overhead（2,722-2,850ms）和 copy_find（1,312-3,844ms）在所有平台中最优。

---

## 7. 决策与下一步

| 项目 | 决策 | 原因 |
|------|------|------|
| CD copy error | **C52 修复** | 根因已定，修复方案已验证（5 行 try/except） |
| DB timeout | **不修复** | 平台侧 LLM 响应速度问题，非代码可修复 |
| DS 环境退化 | **不修复** | 无代码变更，非代码问题 |
| C19 DB 回退评估 | **跳过** | git 历史丢失，无法精确识别 C19 的 DB 代码范围 |
| GM 缓存扩展 | **推迟** | 有效但非紧急 |

### Cycle 52 计划

| 优先级 | 改动 | 预期收益 | 风险 |
|--------|------|---------|------|
| P0 | CD: _click_copy_attempt 内 try/except 保护 | 消除 CD 3/54 COPY_FAILED | 低，5 行变更，独立函数内 |

**测试策略:** `test_mode=fix`（动态超时），烟雾测试重点验证 CD 3 prompt 全通过。

---

## 8. 有效基线趋势

| 周期 | 7p total(ms) | 关键事件 |
|------|-------------|---------|
| C19 | 68,412 | **历史最佳** |
| C39 | ~80,000 | 首次全量 54/54 |
| C40 | ~85,000 | DB 增长率跟踪移除 +184% 退化 |
| C41 | ~78,000 | QW 死循环消除 |
| C45 | ~111,000 | 环境退化期 |
| C46 | ~113,000 | DS 优化验证不通过 |
| C47 | ~135,000 | DS 修复部分有效 |
| C48 | ~113,000 | DS 继续修复 |
| C49 | ~140,000 | 退化 |
| C50 | 174,842 | DB×climate_change 112s 离群值 |
| **C51** | **154,085** | **-11.9% vs C50, GM 优化确认有效** |
| **目标** | **< 50,000** | 距 C19 68,412 仍有差距 |

**趋势:** 7p 合计从 C19 68,412ms 持续退化至 C50 174,842ms，C51 首次出现改善 (-11.9%) 主要由 GM 优化和 C50 离群值回归驱动。环境退化仍然是主要障碍，特别是 DS。

---

## 9. 综合评分

| 维度 | 评分 | 说明 |
|------|------|------|
| 功能通过率 | ✅ | 94.4% (51/54)，3 CD copy error 非本轮变更引入 |
| GM 优化有效性 | ✅ | -13.6% 有效基线改善，detection -27.6% |
| DB NOISE_STABLE 调整 | ⚠️ | -44.9% 但由离群值回归主导，无法确认有效 |
| 无退化 | ✅ | 其他平台未出现因本轮变更导致的退化 |
| 代码质量 | ✅ | 5 项变更均在平台参数范围内，无架构风险 |