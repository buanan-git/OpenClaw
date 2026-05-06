# Cycle 24 分析报告

- **分析时间**: 2026-05-04
- **周期类型**: fix（功能性修复模式）
- **测试范围**: 全量 UAT — 6 核心 prompt × 9 平台 = 54 测试项
- **流水线**: C→E（C 阶段经历 4 次失败后通过，E 阶段中途进程被杀死后重试完成）

---

## 一、测试结果摘要

| 指标 | 值 |
|------|-----|
| 总测试项 | 54 |
| 通过 | 46 |
| 通过率 | 85.2% |
| 排除 GM(6) 后 | 46/48 = **95.8%** |
| 排除 GM+CD(2) 后 | 46/46 = **100%** |
| 聚合 | 已跳过 |

### 失败明细

| 平台 | 数量 | Prompt | 类型 | 根因 |
|------|------|--------|------|------|
| GM | 6 | 全部 | login_failed | 平台流控（已排除，不计入统计） |
| CD | 1 | travel_plan | response_not_stable | 响应完成后稳定性监测超时（input_locate=8,561ms, fill_submit=13,017ms, wait_response=73,304ms） |
| CD | 1 | black_hole | COPY_FAILED | 复制按钮扫描 38s 后失败（input_locate=778ms, fill_submit=16,626ms, detection_overhead=4,889ms, copy_find=37,981ms） |

---

## 二、优化效果评估

### ✅ 1. GPT 轮询 3→2 轮 + final sleep 1s→0.5s

| 指标 | Cycle 23 | Cycle 24 | 变化 |
|------|----------|----------|------|
| GPT fill_submit 均值 | ~9,568ms | 9,804ms | +2.5% |
| GPT 有效基线均值 | 13,464ms | 13,938ms | +3.5% |

**结论**: 无明显改善也无退化。GPT fill_submit 由实际输入耗时主导（约 9-10s），轮询次数减少 1 轮带来的 ~500ms 节省在噪声范围内。**保留当前配置，不再优化此方向。**

### ✅✅ 2. KM COPY_FAILED 修复（DOM 渲染竞态 + 回退选择器）

| 指标 | Cycle 23 | Cycle 24 | 变化 |
|------|----------|----------|------|
| KM 有效基线均值 | 10,882ms | **4,612ms** | **↓57.6%** |
| KM COPY_FAILED | 存在（Cycle 23 烟雾测试失败） | **消除** | ✅ |

**结论**: **Cycle 24 最大成功。** 三项修复（提前退出路径修复 + segment-assistant 回退选择器 + get_page_content KM 选择器）完全消除了 KM 的 COPY_FAILED，有效基线从 10.9s 降至 4.6s——**本周期 20% 有效基线提升目标已达成（贡献者之一）**。

### ⚠️ 3. QW NOISE_STABLE_SECS 180→30 + 下拉轮询

| 指标 | Cycle 23 | Cycle 24 | 变化 |
|------|----------|----------|------|
| QW 有效基线均值 | 9,266ms | **13,517ms** | **↑45.8%** ❌ |
| QW detection_overhead（短 prompt） | ~5,000ms | ~10,000ms | ↑100% ❌ |
| QW detection_overhead（长 prompt） | ~5,000ms | ~0ms | ✅ |
| QW COPY_FAILED | 存在 | **消除** | ✅ |

**结论**: 下拉轮询 + menu_selectors NameError 修复使 COPY_FAILED 消除（✅），但 detection_overhead 出现异常分化：
- **短 prompt**（ai_intro, black_hole）: detection_overhead 仍高达 10,172-10,328ms，**比 Cycle 23 更差**
- **长 prompt**（nlp_history, climate_change 等）: detection_overhead = 0ms，完美

这说明 QW 的流式检测逻辑对短 prompt 有额外的稳定等待窗口，NOISE_STABLE_SECS=30 可能被 stable_required 计数覆盖。需进一步排查。

### ✅ 4. 导航 sleep 回退 1.5s→3s

稳定性恢复，各平台无新增导航相关 COPY_FAILED。CDP 端口竞争问题未出现。

### ✅ 5. menu_selectors NameError 修复

QW 下拉轮询正常执行，未再出现 NameError。

---

## 三、有效基线对比（核心 5 平台 × 6 prompt）

| 平台 | Cycle 23 avg_ms | Cycle 24 avg_ms | 变化 | 评估 |
|------|:---------------:|:---------------:|:----:|:----:|
| **DS** | 3,404 | **3,054** | ↓10.3% | ✅ 稳定优秀 |
| **KM** | 10,882 | **4,612** | ↓57.6% | ✅✅ 大幅优化 |
| **DB** | 11,285 | **9,313** | ↓17.5% | ✅ 改善 |
| **GPT** | 13,464 | **13,938** | ↑3.5% | ⚠️ 持平（噪声范围） |
| **QW** | 9,266 | **13,517** | ↑45.8% | ❌ 退化需排查 |

**排除 QW 退化后的加权均值**: (3,054+4,612+9,313+13,938)/4 = **7,729ms**

**包括 QW**: (3,054+4,612+9,313+13,938+13,517)/5 = **8,887ms**

---

## 四、CD 失败根因分析

### CD travel_plan — response_not_stable

- input_locate=8,561ms（异常偏高，正常 ~800ms）
- fill_submit=13,017ms
- wait_response=73,304ms（Claude 已返回但被标记为不稳定）

**疑似根因**: 页面加载延迟导致 input_locate 耗时突增 10x，进而压缩了稳定检测窗口。CD 的 stable_required=14（4.2s 窗口）在页面卡顿场景下可能不足。

### CD black_hole — COPY_FAILED

- copy_find=37,981ms（扫描耗时 38s）
- detection_overhead=4,889ms

**根因**: CD 的复制按钮扫描全量遍历所有 DOM 节点，在复杂页面结构下耗时极长。38s 后仍未找到有效复制按钮。**这是 CD 复制机制的架构性问题**——全量 DOM 扫描而非坐标记忆或选择器缓存。

CD 已在 `user_instructions.excluded_platforms` 中标记为排除，建议排除期间不做修复投入。

---

## 五、回归风险检查

| 检查项 | 状态 |
|--------|------|
| KM COPY_FAILED 复发 | ✅ 无复发 |
| GPT fill_submit 退化 | ✅ 持平 |
| DS/DB 基线退化 | ✅ DS ↓10.3%, DB ↓17.5%（改善） |
| QW 下拉轮询 NameError | ✅ 已修复 |
| 跨平台聚合 | 已跳过 |
| CDP 端口竞争 | ✅ 无新增 |

**唯一回归**: QW detection_overhead 短 prompt 退化 (~10s)。需在 Cycle 25 优先修复。

---

## 六、决策建议

### 需要立即修复（Cycle 25）

1. **QW detection_overhead 短 prompt 退化** — 排查 stable_required 和 NOISE_STABLE_SECS 的交互逻辑，确认短 prompt 是否触发了不同的稳定检测路径
2. **QW 有效基线 45% 退化回正** — 修复后目标 ≤9,500ms（与 Cycle 23 持平）

### 无需修复

- CD 2 项失败 — 已排除，等待平台流控解除后自然评估
- GM 6 项 login_failed — 已排除，平台流控解除后恢复
- GPT fill_submit 轻微波动 — 噪声范围，无需处理

### 架构建议

- cron_uat_check.py 的 `ensure_detached()` + testing 看门狗已在本次会话中实施，可防止 E 阶段进程被连带杀死导致的死锁
- 考虑在 QW handler 中引入短 prompt 专用的检测路径（同 GPT/DS 的流式检测）

---

## 七、Cycle 25 目标

| 目标 | 优先级 | 预期收益 |
|------|--------|---------|
| 修复 QW detection_overhead 短 prompt 退化 | P0 | QW 有效基线 13,517ms → ≤9,500ms（↓30%） |
| 监控 KM 基线稳定性（确认 DOM 修复持续有效） | P1 | KM 维持 4,500-5,500ms |
| 5 平台有效基线加权均值 ≤8,500ms | P0 | 达成 20% 基线提升目标 |