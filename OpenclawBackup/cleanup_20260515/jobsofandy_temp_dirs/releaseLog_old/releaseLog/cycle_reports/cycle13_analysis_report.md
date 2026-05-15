# Cycle 13 分析报告 — KM/DB 修复失效根因分析

**日期**: 2026-05-04
**分析者**: WSL cc4feishu
**状态**: `NOT_VERIFIED → cycle+1`

## UAT 测试结果

| 指标 | 值 |
|------|-----|
| 总用例 | 27 |
| 通过 | 16 (59.3%) |
| 聚合 | 3/3 (100%) |
| 决策 | cycle+1: KM get_response_length() 累计基线修复 |

### 分平台通过率

| 平台 | 结果 | 变化 |
|------|------|------|
| MIMO | 3/3 (100%) | ✅ 稳定 |
| GLM | 3/3 (100%) | ✅ 稳定 |
| GPT | 3/3 (100%) | ✅ 稳定 |
| DS | 1/3 (33%) | ⚠️ COPY_FAILED 2/3 |
| QW | 1/3 (33%) | ⚠️ ConfigLoader 2/3 |
| KM | 0/3 (0%) | ❌ elapsed=0, "生成中...（N秒）" |
| DB | 0/3 (0%) | ❌ elapsed=0, "生成中...（N秒）" |
| CD | 0/3 (0%) | ❌ ConfigLoader |
| GM | 0/3 (0%) | ❌ 已知平台问题（暂停） |

## 根因分析

### KM 失效根因：get_response_length() 累计基线虚高

**问题代码位置**: `libs/tokenless/llmchat_final.py:911` (cycle=13 版本)

KM 的 `get_response_length()` 使用选择器 `[class*="segment-assistant"]` 通过 `querySelectorAll` 计数所有元素并累加文本长度：

```javascript
const elements = document.querySelectorAll('[class*="segment-assistant"]');
// ...
elements.forEach(el => { total += (el.innerText || '').length; });
```

这与 DB 的策略形成**关键对比**：

| 平台 | 策略 | 效果 |
|------|------|------|
| **DB** | 只取最后一个 `answerItem` | 基线 = 最新响应长度，新内容能检测到 |
| **KM** | 累加全部 `segment-assistant` | 基线 = 全对话历史长度，新内容增量被淹没 |

**触发条件**: UAT 多轮 prompt 场景下，浏览器会话复用（`time_since_last < 300s` 不刷新页面）。前序 prompt 的 segment 残留导致：

1. **基线虚高**: `baseline_length` 包含所有历史 segment 的总长度（如第一次 prompt 返回了 5000 字符，第二次 prompt 开始时基线 = 5000）
2. **Phase 1 首次变化检测可能失败**: 新 segment 刚出现时内容极少（<100 字符），相对于 5000 的基线变化极小
3. **Phase 2 new_content_added 永远为 0**: `new_content_added = current_length - baseline_length`，基线 = 含新旧内容的总长度 → 差值为 0
4. **等完 NOISE_STABLE_SECS=180s** 后返回空内容
5. **main.js** 收到空内容设为 `error` 状态

> **DB 在 cycle=6 (2026-04-26) 已修复同类问题**，但 KM 被遗漏，因为当时 KM 的 `segment-assistant` 选择器归类在通用 `response_selectors` 中未被独立处理。

### elapsed=0 确认

**elapsed=0 并非真实耗时，而是 sentinel 占位值**。

代码路径追踪（`uat_playwright_test.py:retry_failed_platform()`）:

1. 首次 subprocess 超时（KM 卡在 Phase 2）
2. `wait_for_results()` 返回 timeout
3. `retry_all_failed_platforms()` 调用 `retry_failed_platform()`
4. `retry_failed_platform()` 检测卡片仍在 "running" 状态（前端显示 "生成中...（67秒）"）
5. `get_search_id_from_page()` 返回默认值 "playwright_ui_test"
6. 走 API retry 的 else 分支（line 463-464）:
   ```python
   else:
       actual_error = _extract_card_error(card) or "重试按钮不存在"
       return {"status": "error", "content_length": 0, "elapsed": 0, "error": actual_error}
   ```
7. `_extract_card_error()` 读取前端 running 状态的 DOM → "生成中: 生成中...（N秒）"

**elapsed=0 是硬编码 sentinel，不代表后端耗时数据。**

### DB 失效分析

DB 的 `get_response_length()` 在 cycle=6 已正确修复（只取最后一个 answerItem），因此 DB 在 cycle=13 的 0/3 失败原因**与 KM 不同**。

DB 的 fail 日志显示 "生成中...（68~129秒）" — 说明 subprocess 确实在等待生成。可能原因：
- `find_input_box()` 的 3 轮重试中，第 1 轮（2000ms）失败，走第 2 轮（wait_for_selector 5s）或第 3 轮（reload），耗时增加
- 或 DB 平台的真实生成延迟超过预期

DB 问题需结合更详细的 subprocess stdout 日志进一步分析。

## 修复方案

### Fix: KM get_response_length() 只取最后一个 segment-assistant

**修改文件**: `libs/tokenless/llmchat_final.py`

**改动 1**: 在 `get_response_length()` 中新增 KM 专用高优先级 section（与 DB 完全相同策略）：

```javascript
// Kimi 专用（只取最后一个 segment-assistant）
const kmSegments = document.querySelectorAll('[class*="segment-assistant"]');
if (kmSegments.length > 0) {
    const lastKm = kmSegments[kmSegments.length - 1];
    const kmText = (lastKm.innerText || lastKm.textContent || '');
    if (kmText.length > 20) return kmText.length;
}
```

**改动 2**: 从通用 `response_selectors` 中移除 `[class*="segment-assistant"]`，避免双重计数。

### 预期效果

- KM 基线不再包含历史对话内容
- Phase 2 `new_content_added` 能正确反映新响应增长
- UAT 多轮 prompt 场景下 KM 恢复正常

## 协同状态推进

| 项目 | 值 |
|------|-----|
| 新 cycle | **14** |
| WSL status | `code_ready` |
| last_processed_win_cycle | 13 |
| Windows `last_processed_wsl_cycle` | 13（由 cc4qa 检测到 14 > 13 后启动测试） |

## 遗留问题

| 问题 | 优先级 | 状态 |
|------|--------|------|
| COPY_FAILED (KM/DB/DS) | 高 | 待分析 |
| ConfigLoader 提前退出 (CD/QW) | 中 | 待分析 |
| GM 平台 CAPTCHA | 低 | 已暂停 |
| QW CDP 端口问题 | 中 | 持续监控 |
| Chrome 僵尸进程 (69个) | 低 | 建议测试前清理 |