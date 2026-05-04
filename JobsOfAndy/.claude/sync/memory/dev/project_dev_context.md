---
name: 项目上下文 — cc4dev
description: cc4dev 开发分析实例的当前项目状态与上下文
type: project
---

**核心定位**: cc4dev 是开发分析实例，运行于 Windows 原生环境，替代原 WSL cc4feishu
**生效时间**: 2026-05-04

**当前状态**:
- cycle=22 (2026-05-04): QW DOM fallback 修复 + 聚合跳过
- **A/B/C→E 验证流水线已启用**: [A] pre_validate.py 静态验证 → [B] git diff 定向分析 → [C] smoke_test(目标平台×1 prompt) → [E] full UAT(全平台×6核心prompt)
- **D 定向测试已取消**（自 Cycle 23 起）：原因 D 耗时与 E 几乎相同，且全量回归已精简为 6 核心 prompt
- pre_validate.py truthiness guard 检测已修复（支持 `if X:` 模式）
- cron_uat_check.py 实现 C→E 直通流水线，含 pipeline_stage 追踪
- uat_playwright_test.py 新增 --platforms 参数，支持目标平台过滤；默认使用 CORE_PROMPTS（6 核心 prompt）
- coordination_architecture.md v2.4 已包含第15章 A/B/C/E 完整文档
- 待 cc4dev 提交 code_ready 触发流水线

**下一步**:
1. 等待 cc4dev 提交 code_ready
2. cc4qa 自动执行 C→E 流水线: [C] smoke_test → [E] full UAT
3. 根据测试结果分析修复
4. 稳定后恢复 stable_required 优化节奏