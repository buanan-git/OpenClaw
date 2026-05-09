---
name: C60 WEB_160s_timeout_bug
description: C60 发现正常模式(normal)下 WEB 平台系统性 160s 超时 bug，C61 已修复
type: reference
---

WEB 平台系统性 160s 超时 bug（C60 致命问题）

- **根因**: `uat_playwright_test.py:1059` — `PROMPT_LENGTH_TIMEOUT`（60/120/180s）只在 fix_mode 使用，正常模式使用固定的 `PLATFORM_TIMEOUT=160s`
- **影响**: C60 仅 1/6 prompt 完成（ai_intro），其余 5 个全部 160s 超时
- **修复**: C61 — 移除 `if fix_mode else PLATFORM_TIMEOUT` 条件，始终使用 `PROMPT_LENGTH_TIMEOUT`
- **文件**: `MultiLLMSearch/test/uat_playwright_test.py:1059`
- **C59 未触发原因**: C59 使用 fix_mode 回避了此问题

**Why:** 正常模式(normal)是所有性能优化周期的默认模式，fix_mode 只用于功能性修复。此 bug 导致正常模式下全量回归不可用。

**How to apply:** 当正常模式出现大面积超时失败时，首先检查超时策略配置。