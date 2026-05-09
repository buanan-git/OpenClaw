---
name: 项目上下文 — cc4dev
description: cc4dev 开发分析实例的当前项目状态与上下文，含性能优化目标与Cycle 40策略
type: project
---

**核心定位**: cc4dev 是开发分析实例，运行于 Windows 原生环境
**生效时间**: 2026-05-05

**当前状态**:
- **cycle=43 (2026-05-05)**: Cycle 42 E阶段完成(54/54 100.0%)但有效基线全线退化+20-88%。C42两项改动均回滚：check_interval 0.2→0.3、MIN_NEW_CONTENT 30→100。恢复C41已知基线水平后聚焦copy_find专项优化

**性能优化目标（当前活跃）**:
- **核心原则**: 以下目标**不依赖 LLM 平台响应速度**，仅通过自动化框架代码优化达成
- **总目标**: 有效基线（3 阶段总和）**< 5 秒**
- **分阶段目标**:
  | 阶段 | 包含字段 | 目标 | 优化空间 |
  |------|---------|------|---------|
  | 第1段: 输入提交 | `input_locate_ms + fill_submit_ms` | **< 2s** | 低 |
  | 第2段: 检测判定 | `detection_overhead_ms` | **< 1s** | 中 |
  | 第3段: 复制操作 | `copy_find_ms` | **< 2s** | **大** |
  | **总计** | 3 段之和 | **< 5s** | — |
- **测量方式**: 同 prompt 集、同环境、3+ 轮数据取中位数或平均值
- **优先顺序**: L1 功能稳定 → L2 有效基线测量 → L3 <5s 目标 → L4 体验优化

**Cycle 42 实际结果（退化确认）**:
Cycle 42 E阶段 54/54(100%) 但有效基线全线恶化，对比C41：

| 平台 | C41(ms) | C42(ms) | Δ | 根因 |
|------|---------|---------|---|------|
| DS | 5,599 | 10,542 | **+88%** | fill_submit 7.9k(短prompt)+MIN_NEW_CONTENT=30 |
| KM | 8,068 | 9,722 | +20% | fill_submit 8.6k(短prompt) |
| GPT | 10,843 | 13,950 | +29% | fill_submit 9.9k(短prompt) |
| QW | 13,514 | 18,083 | +34% | fill_submit 10.4k+copy_find 5.9k(失去C41↓17%) |
| DB | 17,265 | 20,979 | +22% | fill_submit 10.5k+copy_find 6.6k(失去C41↓22%) |

**Cycle 43 修正 — 回滚C42两项改动**:
1. **check_interval 0.2→0.3**: 预期detection_overhead↓33%但实际无改善。0.2轮询加剧Chrome IPC争用，fill_submit全面升高2-3x
2. **MIN_NEW_CONTENT 30→100**: Lesson#2已知短prompt死循环+75%退化。Cycle 40已验证风险

**Cycle 43 后剩余瓶颈**:
1. QW copy_find 3.4-5.9s（最大优化空间，目标<2s）
2. DB copy_find 3.7-6.6s（含nlp_history outlier）
3. GPT copy_find 2.3-2.9s（接近目标）
4. 环境退化（Chrome状态累积）

**已排除平台**: 无 — CD、GM 平台侧已恢复，自 2026-05-06 起解除排除

**下一步**:
1. cc4qa验证Cycle 43回滚后基线是否恢复C41水平
2. 基线确认后启动copy_find专项优化（坐标记忆策略改进）
3. copy_find达标后检测detection_overhead优化

**关键经验教训（追加Cycle 42）**:
- **Lesson#8: check_interval 0.3→0.2 负面净收益** — Cycle 42将10,475行文件中的轮询间隔从0.3缩至0.2，预期detection_overhead↓33%，实际fill_submit升高2-3x、全平台基线+20-88%。根本原因：0.2间隔加剧Playwright→Chrome IPC竞争，fill_submit阶段DOM操作被拖延。轮询间隔不可无上限缩小，存在IPC吞吐瓶颈点(~3-4次/秒)
- Lesson#2(确认): MIN_NEW_CONTENT=30短prompt死循环再次验证，阈值设定必须考虑最小prompt边界
- Lesson#7(修正): check_interval 1.0→0.3(C15)安全不代表0.3→0.2安全，IPC争用随频率非线性增长