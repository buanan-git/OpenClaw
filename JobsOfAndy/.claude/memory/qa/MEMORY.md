# Memory Index - Testing Role (cc4qa)

- [User Role: Testing Agent](user_role_qa.md) — Primary testing agent focused on quality assurance, test automation, and validation
- [Feedback: v3 Pipeline Execution](feedback_qa_focus.md) — v3 令牌状态机下的测试流水线执行纪律和策略（含 §6.3 分阶段耗时分析强制规则）
- [Project: Testing Context (v3)](project_qa_context.md) — v3 测试流水线定义、执行策略和质量标准
- [Architecture: v3 Coordination](/.claude/sync/coordination_v3.md) — 完整 v3 架构文档（4 状态令牌状态机 + AI 驱动流水线）
- [Project: V3 Perf Git Commit Rule](project_v3_performance_commit_rule.md) — 性能优化超历史最佳时须先 git 提交再改代码
- [Feedback: 🚫 交付物边界硬规则](feedback_qa_focus.md) — cc4qa 产出物仅限 communication.log + token.json，禁写 releaseLog/cycle_reports/ 和 INDEX.md
- [Feedback: Token 交接规程](feedback_token_handoff_protocol.md) — 每次通过信号拿到 token 控制权时，必须读 V3 方案 + 加载任务清单