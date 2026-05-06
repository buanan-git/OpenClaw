---
name: Phase D 强制执行 — 战略报告 + INDEX.md 更新
description: code_ready 后必须撰写战略总结报告并更新 INDEX.md，绝不遗漏
type: feedback
---

**Phase D（code_ready 后异步任务）是强制性的，不得遗漏。**

cc4dev 在设置 `code_ready` 后，必须异步完成：

1. 撰写 `releaseLog/cycle_reports/cycle{N}_analysis_report.md` —— 整合 dev 改动意图 + QA 测试数据
2. 更新 `releaseLog/cycle_reports/INDEX.md` —— 追加新行

**Why:** communication.log 中的分析在上下文压缩后会丢失。report + INDEX.md 是唯一长期留存的分析文档和历史趋势记录。遗漏会导致跨周期对比断裂、历史回退无锚点。

**How to apply:** code_ready 后立即启动 Phase D。如果因 context 即将压缩而未能完成，必须写入 memory 提醒下一个 session 优先补齐。Token 移交给 qa 不阻塞，但 Phase D 不完成不算 cycle 终结。

**执行顺序：**
1. code_ready（token 移交 qa，测试不阻塞）
2. 立即撰写战略报告 + 更新 INDEX.md
3. 然后等待 QA test_done 结果

**如果 context 压缩时 Phase D 未完成：**
- 在 memory 中标记："Cycle N — Phase D 未完成（报告/INDEX.md 待补）"
- 下一个 session 启动时读取到此标记 → 优先补齐