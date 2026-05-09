---
name: V3 Git Commit Rule for Performance Wins
description: 如果性能优化超过前序3轮正常测试中最好的一轮，须在启动新cycle代码改动前完成git版本提交
type: project
---

# V3 补充规则：性能优化超过历史最佳的 git 提交要求

**规则**：如果性能优化（有效基线）超过前序顺利完成 normal 测试的 3 轮中最好的一轮的性能数据，须在启动新 cycle 代码改动前完成 git 版本提交，并充分注释清楚相关信息。

**Why**: 性能优化是有形资产。如果某个 cycle 产生了可验证的改进，应在修改代码前将当前状态提交归档，确保：
1. 优化成果不会被后续未完成的改动污染或丢失
2. 后续可以随时 revert 回优化后的基线
3. commit message 中记录优化前后的对比数据，供历史追溯

**How to apply**:
- cc4qa 在 test_done 分析报告中明确标注 "本轮是否超过历史最佳 3 轮基线"
- cc4dev 在启动新 cycle 前，如果上轮有性能改善，先执行 git commit 再改代码
- "前序 3 轮"指最近 3 次顺利完成 normal 测试的 cycle（排除 fix 模式或有失败的 cycle）
- "最好的一轮"以有效基线（effective_baselines）的加权平均值或关键平台基线为准