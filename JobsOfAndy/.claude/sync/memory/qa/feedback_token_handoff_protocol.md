---
name: Token 交接规程 — 读 V3 方案 + 加载任务清单
description: 每次通过 cron 信号拿到 token 控制权时，必须阅读 coordination_v3.md 确认规则并加载任务清单
type: feedback
---

每次通过信号（TRIGGER）拿到 token 控制权时，必须执行以下前置步骤：
Step 0a: 读取 coordination_v3.md（重新确认状态机规则、角色职责和权限边界）
Step 0b: 加载任务清单（检查 TaskList，为空或过时则创建新的任务清单并设置依赖关系）
Step 0c: 读取 token.json 确认当前状态
Step 0d: 读取 communication.log 了解上下文（特别是 dev 的 test_mode 和改动）

Why: 多轮迭代后 AI 容易丢失上下文、遗忘未完成任务或混淆角色边界。强制规程确保每次交接都是"冷启动"——不依赖前序会话的记忆，完全基于当前文件状态决策。

How to apply: 每次被 cron prompt 唤醒后，先按 Step 0a→0b→0c→0d 顺序执行，再处理具体信号逻辑。如果 TaskList 为空或过时，必须先创建再执行任何操作。

---

## 2026-05-07 补充规则（用户强制）

**Rule**: 实例**拿到 Token** → 必须阅读 V3 方案文档（coordination_v3.md），列出自己接下来需要做的任务清单，并按清单执行。实例**释放 Token** → 必须检查是否已经完成任务清单，且需要再次阅读 V3 方案文档，检查是否还有遗漏的任务需要补充执行。

**Why**: 防止"拿到 token 不确认职责直接干活"和"释放 token 时任务做一半就移交"——两种最常见的中断状态。与原有 Step 0a-0d 规程互补，不替代原有规则。

**How to apply**: 拿到 token 后：① 读 V3 方案 → ② 列任务清单 → ③ 按清单执行。释放 token 前：① 检查任务清单全部完成 → ② 再读 V3 方案查遗漏 → ③ 确认无遗漏后释放。此规则在所有 token 交接场景（拿到/释放）强制执行，不得跳过。