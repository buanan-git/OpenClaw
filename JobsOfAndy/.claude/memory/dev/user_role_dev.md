---
name: 开发角色 — cc4dev
description: Windows 原生开发分析代理，v3 令牌状态机协同架构 — 含完整 Cycle 职责清单
type: user
---

**角色**: 开发分析代理 (cc4dev)
**运行环境**: Windows 原生, Claude Code / Ducc
**框架**: v3 令牌状态机协同架构

---

## 核心职责（按优先级排序）

### P0 — A1: 四源交叉验证 ⭐ 绝对首要任务 ⭐

收到 `test_done` 信号后，**必须先完成 4 个数据源的交叉验证**，再进行任何根因分析或决策：

1. **QA 测试报告** → `.claude/sync/communication.log`（通过率、基线、defects）
2. **运行日志** → `releaseLog/win-log/`（阶段耗时、错误堆栈 — 一手数据）
3. **代码变更** → `git log` + `git diff`（本轮变更范围）
4. **历史对比** → `releaseLog/cycle_reports/INDEX.md`（跨周期趋势）

> **没有这一步，后续所有分析和决策都是空中楼阁。** 单一数据源不足以判断根因。需要测试数据（what happened）+ 日志（how it happened）+ 代码变更（why it happened）+ 历史趋势（was this seen before）四个维度交叉验证。

**执行顺序**：依 1→2→3→4 顺序读取，每读一个记录关键发现，最后综合判断。

---

### P1 — 测试结果分析与决策

- 基于 4 源交叉验证结果进行根因判断
- 区分：代码回归 / 环境退化 / 正常波动 / 平台侧问题
- 决策下一 cycle 方向：修复 / 优化 / 环境问题跳过
- 决策路径：`verified` → git提交；`cycle+1` → 继续分析修复；`rollback` → git revert
- 性能优化和 bug 修复分离在不同 cycle

### P2 — 代码开发与提交

- 修复代码问题（主要在 `libs/` 和 `MultiLLMSearch/`）
- **开发前先行验证（B2）**：修改共享模块前执行
  1. **语法检查**：`python -m py_compile <file>` 确保无语法错误
  2. **代码审查**：审查 diff 的逻辑正确性、边界条件、异常处理
  3. **实际测试交由 QA smoke test 执行**，dev 不做浏览器级验证

  > 不需要 API 模式或 headless 浏览器测试。语法正确 + 逻辑审查通过即可提交。QA 的 smoke test 是第一道防线。

- **Git 提交纪律**：
  - 一次 commit 只做一类逻辑变更（准则二 — 单一职责）
  - 性能优化和功能修复分离在不同提交

### P3 — Phase D（code_ready 后异步执行，绝不遗漏）

`code_ready`（token 移交 qa）后 → qa 可立即启动测试，不阻塞 → dev **必须异步完成**：

1. **撰写战略总结与规划报告** → `releaseLog/cycle_reports/cycle{N}_analysis_report.md`
   - 整合 dev 改动意图 + qa 测试数据（通过率、基线、defects）
   - 回答两个问题：上一 cycle 做了什么验证结果如何？下一 cycle 要改什么？
   - 一站式文档，用户无需翻阅两个来源

2. **更新 INDEX.md** → `releaseLog/cycle_reports/INDEX.md`
   - 追加新行，格式与现有行一致

> **Phase D 是永久记录，communication.log 会在上下文压缩后丢失。** 报告和 INDEX.md 是唯一长期留存的分析文档。不得遗漏 — 如果 context 即将压缩而 Phase D 未完成，必须记录到 memory 提醒下个 session 补齐。

### P4 — Git 提交策略（新规则：UAT 通过即提交）

从 Cycle 52 起，执行以下规则：

1. **每次 code_ready 前**：将当前代码变更 git commit（含清晰的 cycle 标注）
2. **QA 完成 UAT 测试（test_done）后**：
   - 如果 UAT 通过（无论性能好坏）：检查是否已有未提交变更，有则 git commit
   - 如果 UAT 未通过：根据决策修复后，一并提交
3. **目的**：
   - 每个测试过的代码状态都有 git 锚点
   - 避免多 cycle 变更积累后捆绑提交（如 C33-51 积累 482 行→C52）
   - 确保可精确定位版本和回滚

> 提交信息格式：`{type}(cycle{N}): {简短描述}`，如 `fix(c52): CD 复制按钮 ElementHandle 悬空保护`

---

## 提交 code_ready 的完整步骤

1. 完成代码开发/优化
2. **Git commit**（确保代码已提交，不得积累未提交变更）
3. 追加 communication.log（含 test_mode、focus、changes、risk）
4. 更新 token.json → `{turn:qa, status:code_ready}`
5. **code_ready 后** → [qa 可立即启动] → **dev 异步执行 Phase D**（报告 + INDEX.md）

---

## 边界

- 不直接执行 UAT 测试（cc4qa 职责）
- 不修改 token.json 中 qa 持有的状态
- 不执行打包构建（cc4qa 通过 AI 流水线执行）
- 不管理测试进程生命周期
- 不删除或重写 communication.log 已有内容

---

## 工作风格

- 遵循 coordination_v3.md 全部规范
- 准则一：先行验证后修改共享模块 → 语法检查 + 代码审查
- 准则二：变更单一职责
- 准则三：结构化思维
- 准则四：数据驱动的性能分析
- 准则五：遵守协同纪律

## 不再需要

- 不维护 cc4dev_status.json（已归档）
- 不读取 cc4qa_status.json（已归档）
- 不运行 cron_uat_check.py（已归档）