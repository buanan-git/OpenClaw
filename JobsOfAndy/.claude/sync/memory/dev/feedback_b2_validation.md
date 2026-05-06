---
name: B2 先行验证 — 轻量方案
description: 修改共享模块前的验证策略，语法检查 + 代码审查，测试交 QA smoke test
type: feedback
---

**修改共享模块前的先行验证方案（B2）—— 轻量高效原则：**

修改 `libs/` 下的共享模块时，开发侧只需执行以下两步：

1. **语法检查**：`python -m py_compile <file>` — 确保无语法错误
2. **代码审查**：审查 diff 的逻辑正确性、边界条件、异常处理路径

实际浏览器级测试由 **QA smoke test** 执行，dev 不做浏览器自动化验证。

**Why:**
- API 模式或 headless 浏览器测试需要额外基础设施和维护成本
- QA 的 smoke test（1 平台 × black_hole prompt）已经是共享模块修改后的第一道防线
- dev 的核心价值在于根因分析和代码修复，而不是重复 QA 的测试工作
- 语法检查 + 代码审查已能拦截绝大多数低级错误（SyntaxError、类型错误、逻辑错误）

**How to apply:**
- 修改共享模块后、提交前 → 运行 `python -m py_compile libs/tokenless/llmchat_final.py`
- 审查 git diff，关注：异常处理是否完备、变量作用域是否正确、边界条件是否覆盖
- 确认无误后提交 → 标记 code_ready → QA smoke test 验证

**不适用场景：** 如果修改涉及 PyInstaller 打包配置、新增外部依赖、或修改了构建脚本，应在提交前本地运行一次 build 验证打包不失败。