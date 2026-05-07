# Cycle 56 总结与规划

## 上一周期回顾 (C56)

**Cycle**: 56 | **日期**: 2026-05-06 | **类型**: 修复验证
**Commit**: `0bc0cd0` — detection_overhead 三项修正

### 改动

| # | 变更 | 文件 | 预期效果 |
|---|------|------|---------|
| ① | KM stable_required 6→8 回退 | `llmchat_final.py` | 回归保守策略（C55 确认 8→6 无收益） |
| ② | `elif delta > 0` 更新 `last_meaningful_change_time` | `llmchat_final.py` | DB detection +108%→~C52 水平（~3.8s），DS 部分改善 |
| ③ | `elif delta > 0` + `if new_content_added < 0` 抬起 baseline | `llmchat_final.py` | DB/QW DOM 替换后不走 30-90s 噪音路径 |

### 根因

C53 Phase 2 简化中 `elif delta > 0` 分支使用了 `pass`，导致连续小增量（<100 chars/次）平台 `last_meaningful_change_time` 停在 Phase 2 起始点，detection_overhead 被虚高。同时 DOM 替换（新 answerItem 替代旧元素）后 `new_content_added` 为负，卡在噪音路径 30-90s 无法退出。

### 测试结论

**77.8% (42/54) ⚠️ — CD 6/6 response_not_stable 新增回归**

| 指标 | C56 | C55 | 变化 |
|------|-----|-----|------|
| 通过率 | **77.8%** | 94.4% | **-16.6pp** ❌ |
| CD response_not_stable | **6/6** | 1/6 | **新增回归** ❌ |
| GM submit_failed | **6/6** | 3/6 | **恶化** ❌ |
| DS/DB/QW detection | **大幅改善** | 基线 | **三项修正有效** ✅ |

### 性能基线

| 平台 | C56(ms) | C55(ms) | C19(ms) | vs C55 | vs C19 |
|------|---------|---------|---------|--------|--------|
| **DS** | 7,892 | 22,860 | 2,947 | **-65.5%** ✅ | +167.9% |
| **KM** | 9,318 | 8,897 | 3,862 | +4.7% ⚠️ | +141.3% |
| **GPT** | 10,627 | 17,435 | 13,941 | **-39.0%** ✅ | **-23.8%** ✅ |
| **QW** | 20,292 | 27,697 | 15,747 | **-26.7%** ✅ | +28.9% |
| **DB** | 13,899 | 28,365 | 7,810 | **-51.0%** ✅ | +78.0% |
| **CD** | 8,998* | 28,110 | 9,114 | -68.0% | -1.3% |
| **GM** | 22,812* | 16,209 | 14,991 | +40.7% ❌ | +52.2% |
| **5-core** | **62,028** | **105,254** | **44,307** | **-41.1%** ✅ | +40.0% |

*CD/GM error 基线仅 il+fs，不可比

### 关键发现

1. **验证 ② (elif delta > 0 更新计时) 对 DS/DB 效果远超预期** — DS detection ↓78%, DB detection ↓75% ✅
2. **验证 ③ (baseline lift) 完全消除了 QW content_stops_growing 死循环** — QW detection ↓83% ✅
3. **验证 ② 对 CD 产生严重副作用** — CD DOM 分块刷新模式（连续小增量）导致 `last_meaningful_change_time` 不断前移 → 稳定计数永久无法达到 stable_required → 6/6 response_not_stable ❌
4. **GPT 10,627ms 已超越 C19 13,941ms** (-23.8%) — Phase 2 简化 + `_skip_pre_submit` 的持续效果 🏆

### 根因分析 — CD response_not_stable

CD 的 DOM 更新特征是**连续小增量**（非 DB/QW 的整体 DOM 替换）。`elif delta > 0` 持续更新 `last_meaningful_change_time` 导致：
- 每次小增量 → 计时基点前移 → `no_change_count` 重置（虽然在 `else` 分支计数，但 `last_meaningful_change_time` 不断更新 → `detection_overhead_ms = time.time() - last_meaningful_change_time` 永远 < stable_required × check_interval）
- CD 需要差异化修复：对 CD 豁免 `elif delta > 0` 的 `last_meaningful_change_time` 更新

---

## 本轮计划 (C57)

### 目标

修复 CD response_not_stable 回归，保留 DS/DB/QW 三项修正收益

### 改动方案

| 文件 | 改动 | 策略 |
|------|------|------|
| `llmchat_final.py` | 新增 `_is_cd` 标记 + `elif delta > 0` 对 CD 不更新 `last_meaningful_change_time` | CD 恢复 C55 pass 行为，其他平台继续受益于 C56 修正 |

### 风险

- **中** — CD DOM 分块刷新在 delta=0 分支的稳定计数是否能正常累积需重点观察
- DS/DB/QW 无改动 → 预期无变化

### 预期效果

| 平台 | C56(ms) | C57 预期(ms) | 改善 |
|------|---------|-------------|------|
| CD response_not_stable | 6/6 | 0/6 | **修复回归** |
| DS detection | 4,323 | ~4,300 | 收益保留 |
| DB detection | 2,100 | ~2,100 | 收益保留 |
| QW detection | 5,570 | ~5,500 | 收益保留 |

---

## 4 源交叉验证

| 来源 | 路径 | 结论 |
|------|------|------|
| QA 测试报告 | `communication.log` L969-1192 | 77.8%，三项修正有效，CD 需差异化修复 |
| 运行日志 | `releaseLog/win-log/` (C56) | CD 6/6 response_not_stable 确认，DS/DB/QW detection 改善确认 |
| 代码版本 | `git log 0bc0cd0` | C56 三项修正，`elif delta > 0` 逻辑变更 |
| 历史趋势 | INDEX.md L51 | C56 77.8%, CD 需差异化修复为 cycle+1 方向 |