# Memory Index - Development Role (cc4dev)

- [User Role: Development Agent](user_role_dev.md) — cc4dev 角色定义：Windows 原生开发分析代理，与 cc4qa 协同；含完整 Cycle 职责清单（P0-P4）
- [Feedback: Development Focus](feedback_dev_focus.md) — cc4dev 开发侧工作准则（中文：先行验证、单一职责、结构化思维、数据驱动、协同纪律）
- [Feedback: Phase D 强制执行](feedback_phase_d_mandatory.md) — code_ready 后必须撰写战略报告 + 更新 INDEX.md，绝不遗漏
- [Feedback: Git 提交策略](feedback_git_commit_strategy.md) — UAT 通过即提交，无论性能好坏，确保版本可追溯
- [Feedback: B2 先行验证 — 轻量方案](feedback_b2_validation.md) — 语法检查 + 代码审查，测试交 QA smoke test
- [Project: Development Context](project_dev_context.md) — cc4dev 当前项目上下文：cycle=41，QW累积量→增量delta修复+增长率跟踪移除，含性能优化目标与历史最佳基线对比
- [Project: 14轮迭代开发侧复盘](retrospective_cycle1to14.md) — 开发视角反思：改动策略失控、根因误判、实验设计缺陷、共享模块风险 + 结构性修复方案
- [Project: cron_uat_check Chrome 管理策略](cron_chrome_strategy.md) — Chrome 窗口在单次迭代内复用，仅 build 时清理；ensure_detached 已移除
- [Project: 性能优化经验教训](performance_optimization_lessons.md) — Cycles 12-39 关键发现：DB增长率跟踪净负(+184%)、MIN_NEW_CONTENT=100短prompt死循环(+75%)、Cycle 20 17优化捆绑灾难、有效/无效优化模式总结
- [Feedback: 自动推进为默认行为](feedback_auto_advance.md) — 完成一步后必须自动推进到下一步，不得等待用户指示。设置 8 分钟超时后备机制。
- [Project: 每个 Cycle 的 5 个数据分析源](cycle_data_sources.md) — 每个 cycle 分析时必须查阅的 5 个数据来源：§6.3 阶段分析报告、communication.log、win-log、git log/diff、历史 cycle 报告
- [Feedback: QA 角色边界](feedback_role_boundary.md) — QA 报告是数据参考，优化方案以 dev 自身分析为主，QA 建议仅作参考线索
- [Project: C19 回退策略](project_c19_fallback.md) — Cycle 51 不理想时回退 C19 对比测试，排除环境因素干扰，三段数据对比判定根因
- [Feedback: Token 交接规程](feedback_token_handoff_protocol.md) — 每次通过信号拿到 token 控制权时，必须读 V3 方案 + 加载任务清单