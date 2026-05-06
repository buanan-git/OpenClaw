# Cycle 25 分析报告

- **分析时间**: 2026-05-05
- **周期类型**: fix（QW detection_overhead 短 prompt 退化修复）
- **测试范围**: C 阶段烟雾测试（GPT+QW+KM × ai_intro）= 3 项
- **流水线**: C→E（C 通过，E 阶段未产生有效结果 — 仅 3min 即返回，实为 C 阶段数据回退）

---

## 一、测试结果摘要

| 指标 | 值 |
|------|-----|
| 总测试项 | 3（仅 C 阶段烟雾测试，E 阶段未执行） |
| 通过 | 3 |
| 通过率 | 100.0% |
| 聚合 | 已跳过 |

### 重要警告 ⚠️

**E 阶段（全量回归）未产生有效数据。** 从时间线分析：
- 23:49:22 C 阶段烟雾测试启动（GPT+QW+KM × ai_intro）
- 23:50:41 C 阶段通过，进入 E 阶段
- 23:53:59 报告 "UAT done" — 仅 3min 18s，不可完成 5 平台 × 6 prompt = 30 项测试

**根因**: `run_uat_test()` 在 E 阶段子进程未输出 `__RESULT_JSON__` 时，回退读取 `uat_web_mode_report.json`，该文件仍为 C 阶段数据。E 阶段子进程可能被杀死或超时，但回退逻辑掩盖了失败。

**影响**: 本周期无全量回归数据，DS、DB 平台未测试，QW 仅 ai_intro 1 个 prompt 有数据。

---

## 二、QW detection_overhead 修复效果评估

### 修复内容

`libs/tokenless/llmchat_final.py:913-924` — QW 专用 `answerItem[-1]` 处理（同 DB 模式），只取最后一个 answerItem 文本长度，消除历史对话累加导致的基线虚高。

### 效果对比

| 指标 | Cycle 24 | Cycle 25 | 变化 |
|------|:--------:|:--------:|:----:|
| QW detection_overhead（ai_intro 短 prompt） | ~10,172ms | **5,790ms** | ↓43.1% ✅ |
| QW detection_overhead（长 prompt） | ~0ms | 无数据 | — |
| QW effective_baseline（ai_intro） | ~18,995ms* | 14,613ms | ↓23.1% |
| QW COPY_FAILED | 已消除 | ✅ 无复发 | ✅ |

*Cycle 24 ai_intro 估算值（88+4508+10172+4227）

### 评估

**部分有效，未达预期。** 预期目标 detection_overhead ~0ms，实际 5,790ms：

- **✅ 改善了 43%**: 从 ~10,000ms 降至 ~5,800ms，说明 answerItem[-1] 修复确实消除了历史累加
- **❌ 仍有 ~5.8s 残留开销**: 可能来自：
  1. `NOISE_STABLE_SECS=30` 的剩余影响（30s 窗口在 content_added 不足时仍生效）
  2. `stable_required=10`（3.0s 稳定窗口）的正常等待
  3. 其他 `get_response_length()` 路径未完全优化
  4. 仅 1 个 prompt 数据点，可能不具代表性

### 根因再分析

Cycle 24 短 prompt detection_overhead 从 ~5,000ms → ~10,000ms（↑100%），长 prompt ~5,000ms → ~0ms。Cycle 25 修复后短 prompt → 5,790ms（↓43%），但仍高于 Cycle 23 的 ~5,000ms 基线。

这表明 QW 的检测逻辑存在 **两条独立路径**：
1. **内容增长路径**（长 prompt 生效）: detection_overhead ~0ms ✅
2. **稳定窗口路径**（短 prompt 主导）: 即使修复了基线累加，稳定等待窗口仍贡献 ~5.8s

---

## 三、有效基线分析（有限数据）

仅有 GPT+QW+KM × ai_intro 各 1 次数据，**不作为有效基线统计**：

| 平台 | ai_intro 单次 | input_locate | fill_submit | detection_overhead | copy_find |
|------|:------------:|:------------:|:-----------:|:------------------:|:---------:|
| **GPT** | 13,424ms | 49ms | 9,696ms | 0ms | 3,679ms |
| **KM** | 3,525ms | 109ms | 2,647ms | 0ms | 769ms |
| **QW** | 14,613ms | 88ms | 4,508ms | 5,790ms | 4,227ms |

- GPT: 13,424ms — 与 Cycle 24 均值 13,938ms 持平 ✅
- KM: 3,525ms — 优于 Cycle 24 均值 4,612ms（进一步改善）✅✅
- QW: 14,613ms — 但 detection_overhead 改善 43%，有待全量回归验证

---

## 四、失败分析

无测试失败项（仅 C 阶段烟雾测试数据，100% 通过）

---

## 五、回归风险检查

| 检查项 | 状态 |
|--------|------|
| QW detection_overhead 短 prompt 退化 | ⚠️ 部分修复（10,000→5,790ms, -43%），未达 ~0ms 目标 |
| KM 基线稳定性 | ✅ 维持优秀（3,525ms） |
| GPT fill_submit | ✅ 持平（9,696ms） |
| DS/DB 基线 | ⚠️ 无数据（E 阶段未执行） |
| QW COPY_FAILED 复发 | ✅ 无复发 |
| E 阶段执行 | ❌ 未产生有效数据 |

---

## 六、根因发现：E 阶段回退缺陷

**问题**: `cron_uat_check.py` 的 `run_uat_test()` 在 E 阶段子进程失败时静默回退到 C 阶段的 `uat_web_mode_report.json`，导致 3 项测试被误报为 E 阶段全量回归结果。

**代码路径**:
1. C 阶段写入 `uat_web_mode_report.json`（3 项）
2. E 阶段 `run_uat_test()` 子进程未输出 `__RESULT_JSON__`
3. 回退逻辑（line 441-454）读取报告文件 → 获取 C 阶段数据
4. `summary` 不为 None, `ok=True` → 写入 `test_completed`

**影响**: E 阶段静默失败，报告假阳性（3 项视为 E 阶段完成）。多轮 UAT 或进程竞争可能导致此问题。

**修复建议**: 在回退时区分流水线阶段：
```python
if pipeline_stage == 'E' and not summary_from_subprocess:
    # E 阶段应产生 > 3 项测试结果，否则可能是回退
    if s.get("total_tests", 0) <= 3:
        log("[E] 结果可疑（仅 ≤3 项），E 阶段可能未执行", "WARNING")
```

---

## 七、Cycle 26 建议

| 优先级 | 建议 | 原因 |
|--------|------|------|
| **P0** | 修复 E 阶段回退缺陷 | 阻止假阳性报告，确保全量回归数据可靠 |
| **P0** | 重新验证 QW detection_overhead | 需完整的 5 平台 × 6 prompt 数据 |
| **P1** | 排查 QW 残留 5.8s 检测开销 | stable_required + NOISE_STABLE_SECS 交互逻辑 |
| **P1** | 监控 KM 基线 | 当前 3,525ms 优秀但需确认是否稳定 |

### 针对 QW 残留开销的排查方向

1. 确认 `get_response_length()` 修复后的 QW baseline_length 是否仍偏高（打印日志）
2. 检查 `NOISE_STABLE_SECS=30` 是否在 content_added 不足时仍触发
3. 确认 `stable_required=10` 在短 prompt 场景的实际等待次数
4. 考虑为 QW 短 prompt 引入专用检测路径（同 GPT/DS 流式检测模式）