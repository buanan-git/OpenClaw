---
name: 数据源分析规范
description: 每个Cycle必须分析4个数据源交叉验证，方能制定方案
type: feedback
---

每个 cycle 分析时必须查阅以下 4 个数据源，交叉验证才能准确判断根因：

1. **QA 测试报告** → `.claude/sync/communication.log`（qa 追加的测试分析结果）
2. **运行日志** → `D:\OpenClaw\JobsOfAndy\MultiLLMSearch\releaseLog\win-log\`（详细运行日志）
3. **代码版本/最近改动** → `git log` + `git diff`（本轮代码变更）
4. **历史 Cycle 报告** → `D:\OpenClaw\JobsOfAndy\MultiLLMSearch\releaseLog\cycle_reports\INDEX.md`

**Why:** 单一数据源不足以判断根因。需要测试数据（what happened）+ 日志（how it happened）+ 代码变更（why it happened）+ 历史趋势（was this seen before）四个维度交叉验证。

**How to apply:** 在收到 DONE 信号后，禁止跳过分析直接编码。必须先完整遍历 4 个数据源，输出分析结论后再制定方案。