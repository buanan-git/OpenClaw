---
name: 每个 Cycle 的 4 个数据分析源
description: cc4dev 在每个 cycle 分析时必须查阅的 4 个数据来源
type: project
---

每个 cycle 完成 QA 测试后，cc4dev 必须从以下 **5 个数据源** 进行全面分析：

0. **§6.3 分阶段耗时分析报告** → `.claude/sync/communication.log` 末尾（qa 按 coordination_v3.md §6.3 规范的 4 模块分析，含 Module A-D 数据。**每个 cycle 都有，必须阅读**）
1. **QA 测试报告** → `.claude/sync/communication.log`（qa 追加的测试分析结果，含通过率、基线数据、defects）
2. **运行日志** → `D:\OpenClaw\JobsOfAndy\MultiLLMSearch\releaseLog\win-log\`（详细运行日志，含每个平台的阶段耗时、错误堆栈）
3. **代码版本/最近改动** → `git log` + `git diff`（本轮代码变更，用于关联测试结果中的回归/改善）
4. **历史 Cycle 报告** → `D:\OpenClaw\JobsOfAndy\MultiLLMSearch\releaseLog\cycle_reports\INDEX.md`（通过 INDEX.md 快速定位相关历史周期的报告）

**Why:** 单一数据源不足以判断根因。需要测试数据（what happened）+ 日志（how it happened）+ 代码变更（why it happened）+ 历史趋势（was this seen before）+ 阶段耗时明细（where exactly）五个维度交叉验证。

**How to apply:** 每个 cycle 的 test_done 信号到达后，依序读取这 5 个数据源，再进行根因分析和下一 cycle 规划。§6.3 阶段分析是优化方向判断的首要数据来源。