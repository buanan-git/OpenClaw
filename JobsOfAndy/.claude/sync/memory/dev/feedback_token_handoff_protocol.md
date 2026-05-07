---
name: Token 交接规程 — 读 V3 方案 + 加载任务清单
description: 每次通过 cron 信号拿到 token 控制权时，必须阅读 coordination_v3.md 确认规则，并加载任务清单确保不遗漏职责
type: feedback
---

每次通过信号（TRIGGER/DONE）拿到 token 控制权时，必须执行以下前置步骤：
Step 0a: 读取 coordination_v3.md（重新确认状态机规则、角色职责和权限边界）
Step 0b: 加载任务清单（检查 TaskList，为空或过时则创建新的任务清单并设置依赖关系）
Step 0c: 读取 token.json 确认当前状态
Step 0d: 读取 communication.log 了解上下文

Why: 多轮迭代后 AI 容易丢失上下文、遗忘未完成任务或混淆角色边界。强制规程确保每次交接都是"冷启动"——不依赖前序会话的记忆，完全基于当前文件状态决策。

How to apply: 每次被 cron prompt 唤醒后，先按 Step 0a→0b→0c→0d 顺序执行，再处理具体信号逻辑。如果 TaskList 不存在或过时，必须先创建再执行任何操作。