# Cycle 53 分析报告 — Phase 2 简化验证 + KM 参数微调

## 概述

- **日期**: 2026-05-06
- **Cycle 目标**: P0 content_stops_growing 全局审计（Phase 2 稳定检测简化）+ P1 KM 参数微调
- **提交**: `libs/tokenless/llmchat_final.py` Phase 2 重写（~90→60 行三分支平坦逻辑）+ KM `stable_required` 8→6 + `NOISE_STABLE_SECS` 45→30
- **指纹**: 33e1725ac701（communication.log C53 code_ready）
- **测试模式**: normal（固定 160s 超时）
- **测试配置**: 6 core prompts, 9 platforms, --skip-aggregation

---

## 1. 测前基线（C52 回顾）

C52 §6.3 发现全局性 detection_overhead 退化（7 平台全部 >3.8s，QW 22.7s 最差），7p total 143,012ms vs C19 68,412ms（+109%）。根因指向 Phase 2 稳定检测逻辑的累积复杂化（C20-QW 增长率追踪、C28/C25 content_stops_growing 条件、C40-MIN_NEW_CONTENT 调整、C50+-DS 自适应阈值等叠加）。

---

## 2. 代码变更分析

### P0: Phase 2 稳定检测简化

**变更内容**: `libs/tokenless/llmchat_final.py` `wait_for_page_stable_streaming()` Phase 2 逻辑重写：

```
前: ~90 行嵌套条件（GM/DB 死锁检测、QW 增长率追踪、stale 信号验证、动态噪音扩展、last_meaningful_change_time 多处更新）
后: ~60 行平坦三分支逻辑
```

**删除的特性**:
1. GM/DB `_gm_db_deadlock_retries` 死锁检测
2. QW `_qw_growth_rates` 增长率追踪
3. stale 信号验证（is_generating 提前退出已保留）
4. 动态噪音窗口扩展（NOISE_STABLE_SECS 固定值即可）

**保留的特性**:
- 平台差异化 `stable_required`（CD=14, GM=10, DS=6/12, 其他=6-8）
- DS 自适应阈值（≥2000 chars → stable_required 6→12）
- `MIN_NEW_CONTENT=30` delta 检测
- 内容未出现时的噪音窗口
- `is_generating()` 提前退出
- preload 任务等待

**关键修复**: `elif delta > 0` 分支从 `no_change_count = max(0, no_change_count - 1)` 改为 `pass`。原退回策略阻止了流式平台（单次 flush <30 chars）累积稳定计数。

### P1: KM 参数微调

- `stable_required`: 8 → 6（2.4s → 1.8s 窗口）
- `NOISE_STABLE_SECS`: 45 → 30（与非 GM/DB 平台对齐）

---

## 3. C53 测试结果

### 3.1 总体通过率

| 指标 | 值 |
|------|----|
| 通过率 | **53/54 (98.1%)** ✅ |
| 失败项 | 1 CD python_vs_java — MONITOR:Claude response_not_stable（耗时 100s）|
| CD 复制按钮 | **零 copy 错误**（C52 修复持续有效 ✅）|

### 3.2 7 平台有效基线对比

| 平台 | C53(ms) | C52(ms) | C19(ms) | vs C52 | 评估 |
|------|---------|---------|---------|--------|------|
| **CD** | 32,075 | 27,006 | 9,114 | **+18.8%** | 环境 fill_submit 掩盖了 detection 改善 |
| **DB** | 26,305 | 13,387 | 7,810 | **+96.5%** ❌ | detection 恶化 +155% + fill_submit +42% |
| **DS** | 25,788 | 18,513 | 2,947 | **+39.3%** ❌ | detection 恶化 +45% |
| **GM** | 18,588 | 19,254 | 14,991 | **-3.5%** | fill_submit 稳定，整体持平 |
| **GPT** | 17,441 | 21,312 | 13,941 | **-18.2%** ✅ | detection -74% 大幅改善 |
| **KM** | 16,860 | 8,053 | 3,862 | **+109.3%** ❌ | fill_submit +239% 环境退化 |
| **QW** | 36,994 | 31,671 | 15,747 | **+16.8%** | fill_submit +147% 环境退化 |
| **7p total** | **174,051** | **143,012** | **68,412** | **+21.7%** ❌ | 环境退化主导 |

### 3.3 核心发现: 环境 fill_submit 系统性退化

C52→C53 代码变更**不影响输入提交流程**，但 6/7 平台 fill_submit 集体跳升：

| 平台 | C53 fill_submit | C52 fill_submit | 变化 |
|------|----------------|----------------|------|
| KM | 8,825ms | ~2,600ms | **+239%** |
| GPT | 10,163ms | ~3,900ms | **+161%** |
| CD | 14,598ms | ~5,615ms | **+160%** |
| QW | 12,334ms | ~4,995ms | **+147%** |
| DB | 8,546ms | ~6,026ms | **+42%** |
| DS | 2,997ms | ~2,700ms | +11% ✅ 稳定 |
| GM | 11,396ms | ~11,306ms | +1% ✅ 稳定 |

**判断**: 非代码变更引起。DS 和 GM 是 C52 中 fill_submit 最快和最慢的两个极端，两者均稳定；其他平台从 2,600-6,000ms 区间集体跳升至 8,500-14,600ms。可能是页面加载/网络环境/浏览器状态变化导致。

### 3.4 Phase 2 简化效果（扣除环境因素）

| 平台 | C53 detection avg | C52 detection avg | 变化 | 判定 |
|------|------------------|------------------|------|------|
| **GPT** | 3,888ms (6/6) | 14,947ms (6/6) | **-74%** ✅ | **显著改善** |
| **CD** | 13,452ms (6/6) | 17,665ms (6/6) | **-24%** | 部分改善 |
| **DB** | 9,789ms (5/5) | 3,837ms (5/5) | **+155%** ❌ | **严重恶化** |
| **DS** | 22,545ms (6/6) | 15,578ms (6/6) | **+45%** ❌ | 恶化 |

**评估**: Phase 2 简化效果**高度平台相关**。GPT 受益最大（detection -74%），CD 部分改善（-24%），但 DB（+155%）和 DS（+45%）显著恶化。简化移除了 stale 信号验证和动态噪音扩展，这些特性对 DB/DS 的特定 DOM 模式仍有保护作用。

### 3.5 CD error 分析

- **CD python_vs_java**: MONITOR:Claude response_not_stable（耗时 100s）
- 有效基线 41,213ms：input_locate 4,356ms + fill_submit 25,131ms（含错误重试）+ detection 9,554ms + copy_find 2,172ms
- **与 C52 不同根因**: C52 是 copy button ElementHandle 悬空（已修复）；C53 是 response_not_stable
- **可能原因**: Phase 2 简化 + CD stable_required=14 大窗口 + 环境 fill_submit 延迟 → 100s LLM 响应 + 重试路径导致超时
- **CD 零 copy 错误持续有效**: ElementHandle try/except 保护在 6/6 prompt 正常工作

---

## 4. §6.3 分阶段耗时分析

### 模块 A：全平台有效基线总览

| 平台 | C53(ms) | C19(ms) | vs C19 | vs C52 | 评估 |
|------|---------|---------|--------|--------|------|
| DS | 25,788 | 2,947 | +775% | +39.3% | 严重环境退化 |
| KM | 16,860 | 3,862 | +337% | +109.3% | 环境退化 + stable_req 影响 |
| CD | 32,075 | 9,114 | +252% | +18.8% | 检测改善被环境抵消 |
| DB | 26,305 | 7,810 | +237% | +96.5% | detection 恶化 + 环境退化 |
| QW | 36,994 | 15,747 | +135% | +16.8% | 环境退化 |
| GPT | 17,441 | 13,941 | +25% | **-18.2%** | **最接近 C19** |
| GM | 18,588 | 14,991 | +24% | -3.5% | 稳定 |
| **7p total** | **174,051** | **68,412** | **+154%** | **+21.7%** | 环境退化主导 |

### 模块 B：各平台 5 阶段耗时明细

#### B.1 DS — 瓶颈: detection_overhead (avg 22,545ms)

| Prompt | il(ms) | fs(ms) | wr(ms) | do(ms) | cf(ms) | 有效基线(ms) |
|--------|--------|--------|--------|--------|--------|-------------|
| ai_intro | 74 | 2,610 | 8,186 | 6,490 | 109 | 9,283 |
| black_hole | 105 | 2,679 | 15,399 | 13,776 | 126 | 16,686 |
| python_vs_java | 76 | 2,604 | 38,791 | 20,202 | 121 | 23,003 |
| climate_change | 88 | 4,395 | 22,424 | 20,124 | 132 | 24,739 |
| nlp_history | 90 | 2,983 | 35,403 | 17,699 | 156 | 20,928 |
| travel_plan | 281 | 2,713 | 58,849 | 56,981 | 113 | 60,088 |

DS fill_submit 优秀（~2.7s 稳定），copy_find 极佳（~126ms）。但 detection_overhead 随内容递增严重：ai_intro 6.5s → travel_plan 57.0s。C53 Phase 2 简化后较 C52 恶化 +45%。

#### B.2 KM — 瓶颈: fill_submit (avg 8,825ms) + detection_overhead (部分 N/A)

| Prompt | il(ms) | fs(ms) | wr(ms) | do(ms) | cf(ms) | 有效基线(ms) |
|--------|--------|--------|--------|--------|--------|-------------|
| ai_intro | 136 | 8,912 | 100,420 | — | 1,855 | 10,903 |
| black_hole | 125 | 8,608 | 17,612 | 7,400 | 1,536 | 17,669 |
| python_vs_java | 92 | 8,827 | 13,719 | 12,272 | 1,982 | 23,173 |
| climate_change | 129 | 8,867 | 58,003 | 13,092 | 2,118 | 24,206 |
| nlp_history | 79 | 8,859 | 115,553 | — | 4,257 | 13,195 |
| travel_plan | 91 | 8,876 | 102,340 | — | 3,049 | 12,016 |

KM fill_submit 从 C52 ~2.6s 暴增至 ~8.8s（+239%），环境因素。3/6 prompt detection_overhead 缺失（简化后路径跳过计时）。stable_required 8→6 效果被环境噪声掩盖，无法评估。

#### B.3 CD — 瓶颈: fill_submit (avg 14,598ms) + detection_overhead (avg 13,452ms)

| Prompt | il(ms) | fs(ms) | wr(ms) | do(ms) | cf(ms) | 有效基线(ms) |
|--------|--------|--------|--------|--------|--------|-------------|
| ai_intro | 1,030 | 12,506 | 12,806 | 11,350 | 2,208 | 27,094 |
| black_hole | 602 | 12,221 | 20,773 | 7,595 | 2,205 | 22,623 |
| python_vs_java | 4,356 | 25,131 | 17,739 | 9,554 | 2,172 | 41,213 |
| climate_change | 830 | 12,774 | 26,797 | 25,340 | 2,148 | 41,092 |
| nlp_history | 823 | 12,398 | 35,676 | 19,664 | 2,137 | 35,022 |
| travel_plan | 805 | 12,557 | 11,029 | 7,208 | 4,834 | 25,404 |

CD zero copy 错误（C52 修复验证通过 ✅）。detection_overhead 4/6 prompt 较 C52 改善（-24% avg）。fill_submit 从 ~5.6s 增至 ~14.6s（+160% 环境因素）。copy_find ~2.2-4.8s 稳定。

#### B.4 DB — 瓶颈: detection_overhead (avg 9,789ms) + copy_find (avg 7,567ms) + fill_submit (avg 8,546ms)

| Prompt | il(ms) | fs(ms) | wr(ms) | do(ms) | cf(ms) | 有效基线(ms) |
|--------|--------|--------|--------|--------|--------|-------------|
| ai_intro | 268 | 8,466 | 165,518 | 6,121 | 4,667 | 19,522 |
| black_hole | 1,023 | 8,112 | 156,973 | 5,689 | 9,141 | 23,965 |
| python_vs_java | 304 | 8,599 | 181,902 | 16,135 | 12,419 | 37,457 |
| climate_change | 204 | 8,482 | 11,837 | 8,903 | 3,796 | 21,385 |
| nlp_history | 218 | 9,069 | 166,751 | 12,095 | 7,813 | 29,195 |
| travel_plan | — | — | timeout | — | — | — |

DB detection_overhead 从 C52 ~3.8s 增至 ~9.8s（+155%），Phase 2 简化导致严重恶化。copy_find ~7.6s 仍为全平台最差。travel_plan timeout（LLM 响应 >160s）。

#### B.5 QW — 瓶颈: detection_overhead (avg 18,298ms) + fill_submit (avg 12,334ms) + copy_find (avg 8,810ms)

| Prompt | il(ms) | fs(ms) | wr(ms) | do(ms) | cf(ms) | 有效基线(ms) |
|--------|--------|--------|--------|--------|--------|-------------|
| ai_intro | 72 | 12,261 | 28,839 | 18,017 | 6,923 | 37,273 |
| black_hole | 130 | 12,483 | 46,194 | — | 7,872 | 20,485 |
| python_vs_java | 89 | 11,902 | 18,300 | 10,490 | 6,905 | 29,386 |
| climate_change | 84 | 12,523 | 27,040 | 9,287 | 7,105 | 28,999 |
| nlp_history | 67 | 12,303 | 69,040 | 31,000 | 10,379 | 53,749 |
| travel_plan | 72 | 12,532 | 29,183 | 22,694 | 16,775 | 52,073 |

QW 全平台最差。detection_overhead 10.5-31.0s（black_hole missing），content_stops_growing 对 QW 持续无效。copy_find 6.9-16.8s 极高。fill_submit ~12.3s（环境 +147%）。

#### B.6 GPT — 瓶颈: fill_submit (avg 10,163ms) + copy_find (avg 3,240ms)

| Prompt | il(ms) | fs(ms) | wr(ms) | do(ms) | cf(ms) | 有效基线(ms) |
|--------|--------|--------|--------|--------|--------|-------------|
| ai_intro | 117 | 9,555 | 9,227 | 3,909 | 3,107 | 16,688 |
| black_hole | 260 | 10,081 | 10,484 | 4,160 | 3,509 | 18,010 |
| python_vs_java | 176 | 10,108 | 12,556 | 4,081 | 2,950 | 17,315 |
| climate_change | 92 | 10,055 | 12,246 | 3,813 | 2,786 | 16,746 |
| nlp_history | 46 | 11,074 | 18,993 | 3,380 | 3,177 | 17,677 |
| travel_plan | 210 | 10,106 | 16,598 | 3,984 | 3,911 | 18,211 |

**C53 亮点**: detection_overhead 从 C52 ~14.9s 降至 ~3.9s（-74%），Phase 2 简化对 GPT 效果显著。fill_submit ~10.2s（环境 +161%）。copy_find ~3.2s 稳定。若无环境 fill_submit 退化，GPT 有效基线可接近 8s。

#### B.7 GM — 瓶颈: fill_submit (avg 11,396ms) + copy_find (avg 3,364ms)

| Prompt | il(ms) | fs(ms) | wr(ms) | do(ms) | cf(ms) | 有效基线(ms) |
|--------|--------|--------|--------|--------|--------|-------------|
| ai_intro | 1,009 | 11,354 | 192,862 | — | 1,654 | 14,017 |
| black_hole | 3,325 | 10,821 | 223,636 | — | 1,650 | 15,796 |
| python_vs_java | 988 | 11,730 | 226,175 | — | 1,544 | 14,262 |
| climate_change | 977 | 11,229 | 155,936 | 7,348 | 2,833 | 22,387 |
| nlp_history | 1,017 | 12,020 | 213,933 | 7,327 | 2,235 | 22,599 |
| travel_plan | 991 | 11,221 | 157,741 | — | 10,258 | 22,470 |

GM fill_submit 与 C52 持平（~11.4s）。detection_overhead 仅 2/6 prompt 记录。GM 有效基线 -3.5% vs C52，相对稳定。

### 模块 C：三大瓶颈分析

#### 瓶颈 1: fill_submit >5s — C53 新增系统性退化

| 平台 | avg fs(ms) | vs C52 | 评估 |
|------|-----------|--------|------|
| CD | 14,598 | +160% | 环境退化，python_vs_java 25.1s 含 error 重试 |
| QW | 12,334 | +147% | 环境退化 |
| GM | 11,396 | +1% | 稳定（C52 已是最高）|
| GPT | 10,163 | +161% | 环境退化最显著 |
| KM | 8,825 | +239% | 环境退化幅度最大 |
| DB | 8,546 | +42% | 环境退化 |
| DS | 2,997 | +11% | **唯一符合 <5s 目标** |

**判断**: 6/7 平台 fill_submit 系统性大幅增加，DS 和 GM 是例外。非代码变更导致。

#### 瓶颈 2: detection_overhead >5s — 影响 6/7 平台

| 平台 | avg do(ms) | vs C52 | vs C19(0ms) | Phase 2 效果 |
|------|-----------|--------|-------------|-------------|
| QW | ~18,298 | N/A（部分缺失）| 新增 | 不受影响 |
| DS | 22,545 | +45% ❌ | 新增 | **恶化** |
| CD | 13,452 | -24% ✅ | 新增 | **改善** |
| DB | 9,789 | +155% ❌ | 新增 | **严重恶化** |
| GM | ~7,338 (2/6) | +66% | 新增 | 部分恶化 |
| KM | ~10,921 (3/6) | +156% | 新增 | 部分恶化 |
| GPT | 3,888 | **-74%** ✅ | 新增 | **显著改善** |

**判断**: Phase 2 效果高度平台相关。GPT 受益最大（-74%），CD 部分改善（-24%），但 DB（+155%）和 DS（+45%）显著恶化。

#### 瓶颈 3: copy_find >2s — 影响 5/7 平台

| 平台 | avg cf(ms) | 瓶颈分析 |
|------|-----------|---------|
| DB | 7,567 | 全平台最差，选择器缓存未覆盖 |
| QW | 8,810 | 选择器缓存效果有限，travel_plan 16.8s 离群值 |
| CD | 2,617 | 接近边界（零 copy 错误）|
| GPT | 3,240 | 稳定略超 2s 目标 |
| GM | 3,364 | travel_plan 10.3s 拉高平均值 |
| KM | 2,466 | 接近边界 |
| DS | 126 | **远低于 2s 目标** |

### 模块 D：5s 目标差距分析

| 平台 | C53 有效基线 | 5s 目标 | 差距 | 主要瓶颈 | 推荐优化方向 |
|------|------------|---------|------|---------|------------|
| DS | 25,788ms | 5,000ms | +20,788ms | detection ~22.5s | 修复 Phase 2 导致的 DS detection 恶化 |
| KM | 16,860ms | 5,000ms | +11,860ms | fill_submit ~8.8s（环境）+ detection | 排查环境退化 + stable_required 回退评估 |
| CD | 32,075ms | 5,000ms | +27,075ms | fill_submit ~14.6s（环境）+ detection ~13.5s | 排查环境退化 + Phase 2 对 CD 有利 |
| DB | 26,305ms | 5,000ms | +21,305ms | detection ~9.8s + copy_find ~7.6s + fs ~8.5s | **差异化恢复 DB detection 逻辑** |
| QW | 36,994ms | 5,000ms | +31,994ms | detection ~18.3s + fill_submit ~12.3s | content_stops_growing 根本性重审 |
| GPT | 17,441ms | 5,000ms | +12,441ms | fill_submit ~10.2s（环境）+ copy_find ~3.2s | 排查环境退化（detection 已改善 ✅）|
| GM | 18,588ms | 5,000ms | +13,588ms | fill_submit ~11.4s + copy_find ~3.4s | fill_submit 优化（全平台最慢）|

---

## 5. Win-log 交叉验证

从 `main_20260505_213100_62.log` 中提取的 C53 原始节点耗时与 QA 报告基本吻合：

- **DB travel_plan**: input_locate 9,908ms + fill_submit 15,774ms → fill_submit 环境退化确认
- **GM travel_plan**: input_locate 991ms + fill_submit 11,221-47,900ms → fill_submit 大幅波动
- **DB ai_intro**: input_locate 8,592ms + fill_submit 11,844ms + detection 7,875ms + copy_find 12,643ms

检测到 win-log 中的具体退化迹象：
- DB `input_locate_ms: 9908`（C52 通常 <500ms）— 输入框定位显著变慢
- DB `fill_submit_ms: 15774`（C52 通常 ~6,000ms）— 填写提交大幅退化
- GM `fill_submit_ms: 47900`（含重试）— 异常高值

**结论**: win-log 确认了 QA 报告的环境退化判断，且显示出 input_locate 也受到影响（DB 9.9s），暗示可能是浏览器页面加载或 DOM 初始化变慢。

---

## 6. 综合评估

| 维度 | 结果 | 判定 |
|------|------|------|
| 功能通过率 | 53/54 (98.1%) | ✅ 1 CD response_not_stable |
| CD 复制按钮修复 | 零 copy 错误 | ✅ **持续有效** |
| Phase 2 GPT detection | -74% | ✅ **显著改善** |
| Phase 2 CD detection | -24% | ✅ **部分改善** |
| Phase 2 DB detection | +155% | ❌ **严重恶化** |
| Phase 2 DS detection | +45% | ❌ **恶化** |
| fill_submit 环境退化 | 6/7 平台 +42~239% | ❌ **系统性环境问题** |
| 7p total vs C52 | +21.7% | ❌ 环境退化主导 |
| V3 git 提交条件 | 未超历史最佳 | ⏭️ 不触发 |

---

## 7. 偏差分析

### 预期 vs 实际

| 预期 | 实际 | 偏差分析 |
|------|------|---------|
| Phase 2 简化 → detection_overhead 全平台 <1s | GPT -74% ✅, CD -24% ✅, DB +155% ❌, DS +45% ❌ | 简化过于激进，未充分考虑 DB/DS 的 DOM 模式差异 |
| KM stable_required 8→6 → KM 有效基线 <5,000ms | KM 有效基线 16,860ms（fill_submit +239% 环境噪声）| 环境 fill_submit 完全掩盖了参数效果 |
| 7p total 改善 | 7p total +21.7% ❌ | 环境 fill_submit 系统性退化抵消了 Phase 2 收益 |

### 未预见的发现

1. **环境 fill_submit 系统性退化**: 6/7 平台 fill_submit 集体跳升，DS/GM 例外。非代码变更。可能原因：浏览器版本更新、网络延迟波动、页面 DOM 结构变化、Windows 系统更新。
2. **DB/DS 依赖被删除的检测特性**: stale 信号验证和动态噪音扩展对 DB/DS 的 DOM 模式有保护作用。简化后内容停止增长后检测引擎仍认为"不稳定"。
3. **CD 新类型 error**: 与 C52 不同根因。C52 是 copy button ElementHandle 悬空；C53 是 response_not_stable。

---

## 8. 优化建议

### P0 — 排查环境 fill_submit 退化（最高优先级）

6/7 平台 fill_submit 集体跳升，DS/GM 例外。需检查：
- 浏览器版本是否有自动更新
- 网络延迟基准测试
- 页面加载时间 vs 历史数据
- Chrome 用户数据目录是否异常

### P1 — DB detection 差异化恢复

Phase 2 简化导致 DB detection +155%。建议：
- 恢复 DB 的 stale 信号验证或 content_stops_growing 替代方案
- 单独为 DB 配置更短的 check_interval（0.1s vs 0.2s）
- DB stable_required 临时提升补偿

### P2 — DS detection 优化

Phase 2 简化后 DS detection +45%，travel_plan 57.0s 不可接受。建议：
- DS 差异化 content_stops_growing：段间停顿 >3s 即判定完成
- 降低 DS 自适应阈值（≥1500 chars → stable_required 6→10 而非 6→12）

### P3 — GPT 简化路径保留

detection -74% 是 C53 最大收益。保留 GPT 的简化检测路径作为基线。

### P4 — KM stable_required 回退评估

环境恢复后重新测试 stable_required=8，当前数据无法判断 8→6 的效果。

---

## 9. 下 Cycle 方向建议

1. **先排查环境退化**: 在代码优化前确认运行环境是否恢复，否则下一轮优化的效果仍被噪声掩盖
2. **DB/DS 差异化恢复**: 保留 GPT/CD 的简化路径，对 DB/DS 单独优化 detection 逻辑
3. **考虑 C54 焦点**: 环境排查 + DB detection 修复，验证 GPT detection 改善是否稳定

---

## 10. 数据来源

- **communication.log**: 行 386-657（C53 test_done 完整报告）
- **Win-log**: `main_20260505_213100_62.log`（42KB, 2026-05-06 17:42）
- **Git**: `libs/tokenless/llmchat_final.py` Phase 2 简化 + KM 参数微调
- **uat_web_mode_report.json**: C53 节点耗时原始数据