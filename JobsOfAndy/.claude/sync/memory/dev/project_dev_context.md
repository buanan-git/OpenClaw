---
name: 项目上下文 — cc4dev
description: cc4dev 开发分析实例的当前项目状态与上下文，含性能优化目标
type: project
---

**核心定位**: cc4dev 是开发分析实例，运行于 Windows 原生环境，替代原 WSL cc4feishu
**生效时间**: 2026-05-04

**当前状态**:
- cycle=22 (2026-05-04): QW DOM fallback 修复 + 聚合跳过
- cycle=25 (2026-05-04): E 阶段静默回退 bug + answerItem[-1] 修复
- cycle=26 (2026-05-05): QW detection_overhead 三项优化(stable_required 10→8, _QW_MAX_SKIP 15→8, content-stops-growing)，预期 5,790ms→~2,400ms，实际 10,444ms ❌，优化未生效
- **cycle=27 (2026-05-05)**: 修复两项根因 — 1) content-stops-growing 清除条件从 >=100 chars 放宽为 >0 chars（短 prompt 总新增量可能 <100）；2) 移除 last_meaningful_change_time 在 else 分支的 0.3s 重置（测量失真），修复后 QW detection_overhead 预期 <1,000ms
- **A/B/C→E 验证流水线已启用**: [A] pre_validate.py 静态验证 → [B] git diff 定向分析 → [C] smoke_test(目标平台×1 prompt) → [E] full UAT(全平台×6核心prompt)
- **D 定向测试已取消**（自 Cycle 23 起）
- pre_validate.py truthiness guard 检测已修复
- cron_uat_check.py 实现 C→E 直通流水线，含 pipeline_stage 追踪
- uat_playwright_test.py 新增 --platforms 参数，支持目标平台过滤；默认使用 CORE_PROMPTS（6 核心 prompt）
- coordination_architecture.md v2.4 已包含第15章 A/B/C/E 完整文档

**性能优化目标（当前活跃）**:
- **核心原则**: 以下目标**不依赖 LLM 平台响应速度**，仅通过自动化框架代码优化达成
- **总目标**: 有效基线（3 阶段总和）**< 5 秒**
- **分阶段目标**:
  | 阶段 | 包含字段 | 目标 | 优化空间 |
  |------|---------|------|---------|
  | 第1段: 输入提交 | `input_locate_ms + fill_submit_ms` | **< 2s** | 低 |
  | 第2段: 检测判定 | `detection_overhead_ms` | **< 1s** | 中 |
  | 第3段: 复制操作 | `copy_find_ms` | **< 2s** | 大 |
  | **总计** | 3 段之和 | **< 5s** | — |
- **测量方式**: 同 prompt 集、同环境、3+ 轮数据取中位数或平均值
- **优先顺序**: L1 功能稳定 → L2 有效基线测量 → L3 <5s 目标 → L4 体验优化
- **当前进度**: Cycle 26 — QW detection_overhead 10,444ms（目标 <1s），三项优化未生效，需排查代码部署和优化逻辑

**下一步**:
1. ~~分析 QW detection_overhead 三项优化未生效原因~~ ✅ 已完成（Cycle 27）
2. ~~修复优化逻辑后提交 code_ready~~ ✅ 已提交（Cycle 27）
3. cc4qa 自动执行 C 烟雾测试验证 QW detection_overhead < 2,000ms
4. 通过后进入 E 全量回归
5. 验证有效基线 < 5s 的总体目标