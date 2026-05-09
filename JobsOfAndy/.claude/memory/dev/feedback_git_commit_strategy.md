---
name: Git 提交策略 — UAT 通过即提交
description: 每次通过 UAT 测试的代码无论性能好坏都必须 git commit
type: feedback
---

**UAT 通过 = git commit，无论性能好坏。**

每个 cycle 的代码变更必须在以下时间点提交到 git：

1. **code_ready 前**（主要提交点）：开发完成后立即 git commit，然后再标记 code_ready
2. **test_done 后**（安全网）：如果 code_ready 前有遗漏的未提交变更，QA 测试通过后补提交

**Why:** Cycles 33-51 积累了 324 行未提交变更，最终与 C52 的 5 行 CD 修复捆绑为 482 行 commit（4cb9db7），导致：
- 无法单独 revert CD 修复（会连带回退所有历史参数调整）
- 无法精确定位某个性能优化生效/失效的版本
- 丧失了 git 作为回退锚点的价值

**How to apply:**
- 每次完成代码修改后，在标记 code_ready 前执行 `git status` 确认无未提交变更
- 如果有未提交变更 → git add + git commit
- 提交信息格式：`{type}(cycle{N}): {简短描述}`
- 一个 commit 只做一类变更（准则二）：bug 修复、性能优化、文档/诊断 分开提交
- test_done 后检查工作区：如果有未提交变更（如调参保存），补提交

**例外：** 只有不影响代码逻辑的临时文件（如报告、日志、memory 文件）可以不提交。凡影响 `libs/`、`scripts/`、`test/`、`config/` 下代码文件的变更均须提交。