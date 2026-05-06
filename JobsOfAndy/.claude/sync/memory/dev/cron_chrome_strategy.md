---
name: Chrome 管理策略（v3 AI 驱动）
description: cc4qa AI 在测试流水线中管理 Chrome 生命周期，cc4dev 不再关心 Chrome 管理
type: project
---

**变更时间**: 2026-05-05（v3 架构迁移）
**涉及架构**: coordination_v3.md — AI 驱动测试流水线

**背景**: v3 架构下，cc4qa AI 通过 Bash 工具同步执行测试流水线。Chrome 管理由 cc4qa AI 在每个 testing 阶段自主处理，不再依赖 cron_uat_check.py 的进程管理逻辑。

**cc4qa AI 的 Chrome 管理策略**:
1. 启动测试前：清理 Chrome 残留（杀 9222-9299 端口进程 + 删 chrome_data_*/lockfile）
2. 测试期间：Playwright 自动管理 Chrome 实例生命周期
3. 测试完成后：AI 判断是否需要额外清理

**cc4dev 无需关心**:
- 不管理 Chrome 进程（cc4qa AI 负责）
- 不执行 cleanup 命令
- 不监控 Chrome 状态

**恢复条件**（cc4qa AI 自主处理）:
- TIMEOUT 事件 → AI 检查是否有测试进程在运行 → 有则继续等 → 无则标记中断并更新 token 为 test_done
- 异常中断 → AI 在下次 TRIGGER 时先清理残留再启动新测试