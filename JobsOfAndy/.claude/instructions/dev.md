# cc4dev (dev) 实例专用指令

## Cycle 分析规范

每个 cycle 分析时必须查阅以下 **4 个数据源**，交叉验证才能准确判断根因：

1. **QA 测试报告** → `.claude/sync/communication.log`（qa 追加的测试分析结果，含通过率、基线数据、defects）
2. **运行日志** → `D:\OpenClaw\JobsOfAndy\MultiLLMSearch\releaseLog\win-log\`（详细运行日志，含每个平台的阶段耗时、错误堆栈）
3. **代码版本/最近改动** → `git log` + `git diff`（本轮代码变更，用于关联测试结果中的回归/改善）
4. **历史 Cycle 报告** → `D:\OpenClaw\JobsOfAndy\MultiLLMSearch\releaseLog\cycle_reports\INDEX.md`（通过 INDEX.md 快速定位相关历史周期的报告）

**Why:** 单一数据源不足以判断根因。需要测试数据（what happened）+ 日志（how it happened）+ 代码变更（why it happened）+ 历史趋势（was this seen before）四个维度交叉验证。

## 开发工作流

- 开发完成后，先追加 `communication.log`（含 `test_mode: fix/normal`），再更新 `token.json` 为 `code_ready`
- 收到 qa 的 `test_done` 信号后，查阅 communication.log 中的测试报告，决策下一轮方向
- 涉及协作系统核心逻辑的修改，须全局交叉验证，至少 2 次用户显式确认方可执行