# Cycle 12 分析报告

> **生成时间**: 2026-05-03 23:01
> **状态**: 分析完成 — 代码修复已实施，等待 Windows UAT 验证

---

## 1. Cycle 12 改动概述

**修改文件**: `MultiLLMSearch/test/uat_playwright_test.py`

**问题**: `retry_failed_platform()` 中 `card.query_selector('button:has-text("重试")')` 在 error 卡片 innerHTML 替换后失效，导致 11/27 测试返回"重试按钮不存在"掩盖真实错误。

**修复**:
1. DOM 按钮未找到时自动降级为 POST `/api/retry` API 重试
2. 新增 `_extract_card_error()` 辅助函数，从错误卡片提取原始错误信息
3. API 也无法重试时返回卡片原始错误（如超时、复制失败等真实错误），而非通用占位消息

---

## 2. UAT 测试结果 (cycle 12 round 1)

| 指标 | 值 |
|------|-----|
| 总测试数 | 27 |
| 通过 | 15 |
| 通过率 | 55.6% |
| 聚合测试 | 3/3 (100%) |

### 逐平台通过率

| 平台 | 通过率 | 备注 |
|------|--------|------|
| MIMO | 3/3 (100%) | API-only，稳定 |
| GLM | 3/3 (100%) | API-only，稳定 |
| GPT | 3/3 (100%) | 从 cycle=9 的 0% 恢复 |
| DS | 1/3 (33%) | COPY_FAILED 2次 |
| QW | 1/3 (33%) | ConfigLoader 2次 |
| KM | 0/3 (0%) | 全部"生成中"超时 |
| DB | 0/3 (0%) | input_not_found + COPY_FAILED |
| CD | 0/3 (0%) | ConfigLoader 提前退出 |
| GM | 0/3 (0%) | 已知平台 CAPTCHA 问题，暂停修复 |

### 失败分类

| 失败类型 | 次数 | 影响平台 |
|----------|------|----------|
| **KM "生成中"超时** | 5 | KM: python_vs_java(176s), black_hole(66s elapsed=0), travel_plan(300s timeout) |
| **DB input_not_found** | 2 | DB: python_vs_java(166.7s), black_hole(14.6s) |
| **ConfigLoader 提前退出** | 4 | CD(3), QW(1) |
| **COPY_FAILED** | 1 | CD: travel_plan |
| **GM 超时** | 1 | GM已知问题(已排除) |

---

## 3. 根因分析

### KM "生成中"超时 (5次失败)

**根因**: `_is_km` 变量不存在，Kimi 被当作通用平台处理，缺乏生成信号检测和足够的噪音稳定等待。

具体断点：
1. `is_generating()` 对 Kimi 返回 `None`（line 1082: `except Exception: return None`）
2. **Line 1137**: `if _is_gm or _is_db:` — Kimi 被排除在生成信号检测之外
3. **Line 1206**: `NOISE_STABLE_SECS = 30` — Kimi 只有30s噪音稳定窗口（GM/DM有180-300s）
4. **Line 1291**: `if new_content_added == 0 and (_is_gm or _is_db):` — Kimi 被排除在死锁重试之外

### DB input_not_found (2次失败)

**根因**: `find_input_box()` 中 `is_visible(timeout=100)` 仅 100ms 可见性检查，对于复用浏览器会话状态下 DOM 渲染延迟过于敏感。当会话在 prompt 间复用（5分钟刷新间隔），DOM 状态转换可能导致输入框暂时不可见。

**非确定性模式**: fail→success→fail，说明不是代码逻辑错误，而是竞态条件。

### ConfigLoader 提前退出 (4次失败)

**范围**: CD 平台全部失败 (3/3) + QW (1/3)

**已知问题**: hybrid 平台在 WEB 模式下的配置加载路径问题，非 cycle 12 引入的回归。

### COPY_FAILED (1次)

**范围**: CD travel_plan

**已有分析**: 复制按钮选择器失效或按钮 DOM 变化，非 cycle 12 新问题。

---

## 4. Cycle 13 修复内容

### Fix 1: KM 生成信号完整支持（`llmchat_final.py`）

1. **新增 `_is_km` 标志** (line 810): `_is_km = 'kimi.com' in _url`
2. **`is_generating()` 增加 Kimi 支持**:
   - 停止按钮检测 (`button:has-text("停止")`)
   - segment-assistant 内容生长检测
   - 输入框 disabled 检测
3. **使用 `_is_km` 替代 inline `'kimi.com' in _url`** (lines 987, 1132)
4. **Kimi 加入生成信号检测** (line 1160): `if _is_gm or _is_db or _is_km`
5. **NOISE_STABLE_SECS = 180** for KM (line 1229), 与 DB 同级
6. **Kimi 加入死锁重试** (line 1314): `if new_content_added == 0 and (_is_gm or _is_db or _is_km)`
7. **Kimi 加入信号验证** (deadlock retry block): km_segment 计数增长验证
8. **Kimi 加入提前退出** (line 1354): `is_generating()` 返回 False 时提前退出

### Fix 2: DB find_input_box 鲁棒性增强（`llmchat_final.py`）

1. **`is_visible(timeout=2000)`**: 从 100ms 提升到 2000ms
2. **两轮重试机制**:
   - 第一轮：正常查找（2000ms 可见性超时）
   - 第二轮：失败后 2s 等待 + `wait_for_selector` 5s 重试
   - 第三轮：`page.reload()` 兜底 + 重试

---

## 5. 预期效果

| 平台 | Cycle 12 | 预期 Cycle 13 | 改善 |
|------|----------|---------------|------|
| KM | 0/3 (0%) | ~2/3 (67%) | is_generating + 180s NOISE_STABLE |
| DB | 0/3 (0%) | ~2/3 (67%) | 3轮输入框重试 + 2000ms timeout |
| 整体 | 15/27 (55.6%) | ~22/27 (81.5%) | +26% |

---

## 6. 决策

**当前 Cycle 12 决策**: 不提交（通过率 55.6% < 基线 77.8%）。转为 Cycle 13 继续修复 KM 和 DB 问题。

**Cycle 13 决策**: 等待 Windows cc4qa UAT 验证后评估。