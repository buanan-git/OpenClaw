# Cycle 73 分析报告

- **日期**: 2026-05-08
- **测试模式**: fix（动态超时 60/120/180s）
- **测试结果**: ABANDONED（QA 构建 PyInstaller Step 4 中断 + 用户暂停指令持续有效）
- **聚合**: skipped
- **结论**: C73 代码提交有效 (`8750df4`)，构建可在 dev 环境正常通过（已验证）。QA 环境构建时资源不足中断导致测试放弃（首次 Step4 失败，重交后仅 1/54 完成即停止）。**已重交为 cycle=74**。

## C73 背景

C73 基于 C72 QA 报告分析结果：**C70 最优版本在所有平台全面回归 C59 基线 42-301%**，根因为双因素：
1. **环境因素**：70+ Chrome 进程堆积，内存/CPU 竞争严重
2. **DB copy_find 优化策略反噬**：C68-C70 三层 hover 级联（aria-describedby → JS pointerenter 300ms → force=True hover）每候选增加 ~1.5s 开销

### 本 Cycle 变更

DB copy_find 精简重构（`find_doubao_copy_buttons()`）：

| 变更 | 说明 | 预期效果 |
|------|------|---------|
| 移除冗余 Step 5 | JS 语义查询与 Step 4 JS 直接定位完全重复 | -0ms（消除死代码） |
| 移除 C69 JS pointerenter | 每候选 300ms sleep + pointerleave 清理，与 Radix UI 可能冲突 | 每候选省 ~450ms |
| C70 force=True → 标准 hover | force=True 跳过 actionability 检查，可能误交互；timeout 1000→2000ms | hover 更可靠 |
| 选择器 9→5 | 移除低效选择器（`button.w-fit`/`button.rounded-4`/`button.flex.cursor-pointer`/裸 `button`） | 缩减全量扫描范围 |
| 累计超时守卫 | 前 4 步 >25s 则放弃全量扫描 | 防止极端长尾 |

**目标**：DB copy_find avg 从 ~58,000ms → 改善至 <15,000ms

## 数据源

- 测试报告: `uat_web_mode_report.json`（待 C73 测试完成）
- 运行日志: `releaseLog/win-log/`
- 代码版本: C73（DB copy_find 精简重构）
- Cycle 报告: `cycle72_analysis_report.md`