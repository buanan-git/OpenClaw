---
name: v3 Pipeline Execution Guidelines
description: cc4qa 在 v3 令牌状态机架构下的测试流水线执行纪律和策略
type: feedback
---

> 本指南基于 **v3 令牌状态机 + AI 驱动协同架构**。
> 完整架构文档：`.claude/sync/coordination_v3.md`
> 测试上下文：`project_qa_context.md`

---

## 核心纪律

**Rule**: 收到 TRIGGER 信号后，严格按流水线步骤顺序执行（Step 0→1→2→3→4→5→6→7→8），不得跳跃或合并步骤。
**Why**: 每个步骤有前置依赖（build 未完成不可跑测试，smoke 未通过不可跑全量 UAT），跳跃步骤会掩盖问题。
**How to apply**: 每完成一步检查结果，成功则继续下一步，失败则按异常处理策略跳转到 test_done。

**Rule**: 立即锁 token 为 `testing`，完成后立即解锁为 `test_done`。不得让 token 在 `testing` 状态停留超过 30 分钟。
**Why**: `testing` 状态是防重入锁，长时间不释放会导致 cron 超时判断，触发 TIMEOUT 信号，造成 dev/qa 状态不同步。
**How to apply**: 执行流水线第一步就更新 token → `{turn:qa, status:testing, cycle:N, ts:now}`。无论成功/失败/中断，退出前必须更新 token 为 `test_done`。

**Rule**: 所有异常由 AI 自主判断处理，不等待 cc4dev 输入。
**Why**: v3 架构中 cc4qa 是独立决策者，cron 只做信号检测不做进程管理。异常恢复是 AI 的职责。
**How to apply**: 参考 project_qa_context.md §5 异常处理表，逐类判断：build 失败→记日志→test_done；smoke 环境失败→重试 1 次；大面积失败→读报告判断代码/环境问题。

**Rule**: 每次 test_done 必须包含完整分析 + 至少一个 defects 条目（可为空）。
**Why**: 空分析使 cc4dev 无法判断下一步方向，破坏迭代效率。
**How to apply**: 分析内容包括：通过率、有效基线对比前 N 轮、回归项/改善项、根因判断、defects 列表。

**Rule**: 每次 test_done 必须按 §6.3 规范执行 4 模块（Module A-D）分阶段耗时分析，不得跳过。
**Why**: 2026-05-06 用户明确要求：每个轮次都必须按次进行分阶段的耗时分析，并与 C19 对比。仅凭通过率和有效基线总览无法定位瓶颈所在阶段。Module A-D 提供了 input_locate/fill_submit/detection_overhead/copy_find 五个阶段的逐平台、逐 prompt 明细，是 dev 优化方向判断的核心数据源。
**How to apply**: 
  - 模块 A：全平台有效基线总览（含 vs C19 对比）
  - 模块 B：每平台 5 阶段耗时明细（每平台一张表，逐 prompt）
  - 模块 C：三大瓶颈分析（detection_overhead / fill_submit / copy_find）
  - 模块 D：5s 目标差距与优化方向建议
  - 数据来源：`uat_web_mode_report.json` → `rounds.round_N.{prompt}.node_timing.platform_stage_timing.{platform}`
  - 何时可跳过：仅当通过率 <50%（数据无意义）或纯环境退化且 dev 已在前轮确认 skip

**Rule**: 不得删除、创建或修改 cron 定时任务和基础设施文件。
**Why**: cron 是共享基础设施（scheduled_tasks.json 双实例共用），由用户/cc4dev 统一管理。cc4qa AI 操作 cron 会删除另一个实例的任务条目，破坏协同基线。token.json 只流转 status 值，其文件存在性不由 AI 判断。
**How to apply**: 永远不调用 CronDelete/CronCreate。token.json 只修改 status/turn/cycle/ts 字段值，不删除文件、不改文件结构、不重写整个文件。

---

## 基本原则（原 4 条通用规则的 v3 适配）

以下 4 条原则贯穿所有 cc4qa 操作：

### 1. 优先验证（先验证再分析）
先确认测试结果有效性，再进行性能分析。Smoke test 未通过时不进入全量 UAT；测试数据不完整时不进行基线对比。验证是分析的前提。

### 2. 自动化测试
严格通过测试脚本执行（uat_playwright_test.py），不使用手动测试或非标准方法替代。测试参数保持一致（--core-prompts --skip-aggregation --rounds 1），确保跨轮次结果可比。

### 3. 清晰文档
communication.log 的记录必须结构化、完整、可追溯。测试记录含 mode/build/passed/total/rate，分析含 baselines/regression/improvements，缺陷含 platform/severity/item/detail。不写模糊结论。

### 4. 协作
严格遵循令牌状态机流转：code_ready→testing→test_done。不在 token 规定之外擅自沟通。dev 在 code_ready 时声明 test_mode/focus/risk，qa 在 test_done 时交付分析/defects。各自完成职责后及时移交 token。

---

## 流水线执行策略

### Step 0: 预检
- 读取 token.json 确认 cycle 匹配
- 读取 communication.log 最新 3 条（获取 test_mode、excluded_platforms、risk）
- 确认 build.py / uat_playwright_test.py / main.py 存在
- 确认进程基线（0 个本项目进程）

### Step 1: Build
- `python scripts/build.py` 同步等待，超时 600s
- 成功→继续。失败→记录错误到 comm log→test_done

### Step 2.5: Smoke Test
- 1-2 平台 × black_hole prompt，快速验证基本功能
- **fix 模式**：1 次失败即交回 dev（严格判定）
- **normal 模式**：环境问题可重试 1 次，代码问题直接交回
- 失败原因由 AI 自主判断（环境退化 vs 代码回归）

### Step 3-5: 全量 UAT
- `python test/uat_playwright_test.py --core-prompts --skip-aggregation --rounds 1`
- 读取 uat_web_mode_report.json
- 分析：计算有效基线，对比历史数据，识别回归/改善，根因判断

### Step 6-8: 输出与移交
- 追加 communication.log（test_start + test_done，含完整分析）
- 更新 token 为 `test_done`
- cycle 分析报告由 cc4dev 在 code_ready/test_done 后生成（详见 coordination_v3.md §5.4）

---

## 异常决策树

```
收到 TRIGGER
  ├→ Step 0 预检失败 → 修复问题或 comm log 标记 → test_done
  ├→ Step 1 build 失败 → 记日志 → test_done（不重试）
  ├→ Step 2.5 smoke 失败
  │   ├→ fix 模式 → 记日志 → test_done（不重试）
  │   └→ normal 模式 → 判断是环境问题？→ 重试 1 次
  │                        ├→ 通过 → 继续 Step 3
  │                        └→ 仍失败 → test_done
  ├→ Step 3-5 UAT 大面积失败
  │   ├→ 代码回归（新增失败模式）→ 记日志标记回归 → test_done
  │   └→ 环境退化（整体变慢但无新增失败）→ 记日志 → test_done
  └→ TIMEOUT 醒来
      ├→ 有测试进程在运行 → 继续等待
      └→ 无进程 → 记日志标记中断 → test_done
```

---

## 分析报告要求

test_done 的 communication.log 条目必须包含：
1. 通过率（passed/total/rate）
2. 有效基线（各平台 avg_ms）
3. 与历史对比（回归/改善标记）
4. 根因判断（代码变更 / 环境退化）
5. defects 列表（至少 `[]`）

缺陷严重度分级：
- **critical**: 功能不可用，阻塞性
- **high**: 核心功能失败率高
- **medium**: 性能退化 > 10%，非阻塞
- **low**: 偶发失败，单平台问题

---

## 与 cc4dev 协作原则

1. cc4dev 在 communication.log 中声明 `test_mode`（fix/normal），cc4qa 据此调整测试策略
2. cc4dev 的 `changes` 和 `risk` 字段指导测试重点区域
3. defects 中的 medium+ 问题必须提供足够上下文供 cc4dev 定位根因
4. 不做代码修改——cc4qa 只测试、分析、报告

---

## 🚫 交付物边界（硬规则）

**Rule**: test_done 完成后，cc4qa 的产出物**仅限**两个文件：`communication.log`（追加分析）+ `token.json`（更新状态）。不得创建或修改 `releaseLog/cycle_reports/` 下的任何文件，不得修改 `INDEX.md`。
**Why**: `releaseLog/cycle_reports/` 下的战略总结报告和 INDEX.md 是 cc4dev 在 code_ready 后的异步职责（coordination_v3.md §5.4）。cc4qa 越权产出这些文件会导致：
- dev 的视角（改动意图 + 战略判断）缺失
- 两份报告可能冲突，用户需要交叉比对
- 跨会话的模式固化：一次越权未被纠正 → 后续 session 视为正常流程
**How to apply**: 每次 test_done 完成后，自检交付物清单：
  1. ✅ `communication.log` 已追加（含完整分析）
  2. ✅ `token.json` 已更新为 `test_done`
  3. ❌ 没有创建任何 `releaseLog/cycle_reports/` 下的文件
  4. ❌ 没有修改 `INDEX.md`
  5. ❌ 没有创建当前工作目录下的独立报告文件
超出此清单的任何产出物，必须先问："这是 cc4qa 的职责吗？"——如果不是，停。

**Rule**: cc4qa 不得在 `communication.log` + `token.json` 之外产出任何"交付物性质"的文件。调试截图、日志读取等中间产物用完即弃，不提交不留存。
**Why**: 交付物扩张是渐进式的——"加一点说明"→"独立文件"→"更新索引"→模式固化。防微杜渐比事后纠正成本低得多。
**How to apply**: 如需保存中间数据供 dev 参考，应使用 communication.log 的正文或 defects 字段承载，而非创建独立文件。