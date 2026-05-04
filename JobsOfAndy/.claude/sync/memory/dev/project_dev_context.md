---
name: 项目上下文 — cc4dev
description: cc4dev 开发分析实例的当前项目状态与上下文，含性能优化目标
type: project
---

**核心定位**: cc4dev 是开发分析实例，运行于 Windows 原生环境，替代原 WSL cc4feishu
**生效时间**: 2026-05-04

**当前状态**:
- cycle=32 (2026-05-05): 三项C阶段烟雾测试失败修复 — ClipboardLock超时30s→3s防止150s剪贴板死锁 + QW find_copy_buttons 新增容器文本DOM回退 + retry 5→2
- cycle=31 (2026-05-05): QW fill_input 剪贴板竞争回退 — 专用键盘输入 _qw_keyboard_fill()（\n→空格 sanitize + keyboard.type + JS 注入双回退）
- cycle=30 (2026-05-05): QW fill_input 回退尝试 — super().fill_input() 因 QW 单行 contenteditable 触发 \n 提交失败
- cycle=29 (2026-05-05): 剪贴板竞争三项修复（stale锁清理+指数退避+DOM回退）+ KM input_not_found 重试 + GPT scroll timeout 缩减
- cycle=28 (2026-05-05): GPT fill_submit 跳过预等待 (~9.2s→~2.5s) + QW content trickle 衰减
- cycle=27 (2026-05-05): QW detection_overhead 根因修复（content-stops-growing 清除条件放宽 + last_meaningful_change_time 重置移除）
- cycle=26 (2026-05-05): QW detection_overhead 三项优化（未生效）
- cycle=25 (2026-05-04): E 阶段静默回退 bug + answerItem[-1] 修复
- cycle=22 (2026-05-04): QW DOM fallback 修复 + 聚合跳过
- **A/B/C→E 验证流水线已启用**: [A] pre_validate.py 静态验证 → [B] git diff 定向分析 → [C] smoke_test(目标平台×1 prompt) → [E] full UAT(全平台×6核心prompt)
- **D 定向测试已取消**（自 Cycle 23 起）
- cron_uat_check.py 实现 C→E 直通流水线，含 pipeline_stage 追踪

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
- **当前进度**: Cycle 31 — code_ready 已提交，等待 cc4qa 执行 C→E 验证

**下一步**:
1. cc4qa 检测 code_ready → C 烟雾测试 → E 全量回归
2. 分析 Cycle 31 E 阶段结果 — 重点验证 QW 非剪贴板输入路径成功率