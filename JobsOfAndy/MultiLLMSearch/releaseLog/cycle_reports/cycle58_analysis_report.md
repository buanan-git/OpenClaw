# Cycle 58 总结与规划

## 上一周期回顾 (C58)

**Cycle**: 58 | **日期**: 2026-05-06 | **类型**: 修复验证
**Commit**: `3a9e763` — CD detection 计时基点修正（`delta=0` 首次稳定计数时重置计时）

### 改动

| # | 变更 | 文件 | 预期效果 |
|---|------|------|---------|
| ① | CD `no_change_count==0` 时重置 `last_meaningful_change_time` | `llmchat_final.py:1379-1381` | CD detection_overhead 从 ~23,711ms → <5,000ms |

### 🚨 测试结论修正 — CD 假阳性

**原始报告: 100.0% (54/54) ✅ — 实际 CD 结果无效 ❌**

| 指标 | 原始报告 | 实际结论 |
|------|---------|---------|
| 通过率 | **100.0%** (54/54) | **CD 6/6 内容为假** |
| CD content | — | 返回的是用户 prompt 文本，非 LLM 响应 |
| CD content_length | — | 72-125 字符（等于 prompt 长度），正常 LLM 响应应为 257-3505 字符 |
| 其他平台 | 48/48 正常 | ✅ 正常 |

### 根因分析

1. **`get_page_content()` 缺少 Claude.ai DOM 选择器**（`llmchat_final.py:765-774`）
   - 函数遍历 `content_selectors` 列表依次尝试选择器
   - 列表中有 KM 专用选择器 `[class*="segment-assistant"]`、`.markdown-body`、`.ds-markdown` 等
   - **缺少 **``[data-message-author-role="assistant"]``**——Claude.ai 专用的响应元素选择器**
   - 所有选择器匹配失败后，回退到 `document.body.innerText`，**捕获了输入框中的用户 prompt 文本**

2. **`get_page_content()` 与 `get_response_length()` 选择器不一致**
   - `get_response_length()`（`llmchat_final.py:940`）**已正确使用** `[data-message-author-role="assistant"]`
   - `get_page_content()` 使用不同的选择器列表，缺少该选择器
   - 两个函数处理同一平台的同一 DOM 结构，但选择器未同步

3. **测试框架缺少内容质量验证**
   - `_build_summary()`（`uat_playwright_test.py:1158-1198`）仅检查 `status == "done"` 判定通过
   - 无 `content_length` 阈值检查，无 prompt 文本 vs 响应文本对比
   - CD 返回 prompt 文本（72-125 字符）被计为成功

### 当前未提交修复

| # | 变更 | 文件 | 状态 |
|---|------|------|------|
| ② | 添加 `[data-message-author-role="assistant"]` 到 `get_page_content()` 选择器列表 | `llmchat_final.py:767` | **未提交** |
| ③ | 测试框架内容质量验证：`MIN_CONTENT_LENGTH=150` + prompt 相似度检测 `PROMPT_SIMILARITY_MARGIN=30` | `uat_playwright_test.py` | **未提交** |

### 性能基线（仅供参考 — CD 数据无效）

CD 的 effective_baseline 和 detection_overhead 数据**基于假内容**，不能用于性能决策：

| 平台 | C58(ms) | C57(ms) | vs C57 | 备注 |
|------|---------|---------|--------|------|
| **DS** | 9,618 | 7,129 | +34.9% | 正常 |
| **KM** | 12,536 | 8,869 | +41.3% | cf 波动大 |
| **GPT** | 8,879 | 9,234 | **-3.8%** ✅ | 持续最优 |
| **QW** | 13,642 | 14,277 | **-4.4%** ✅ | 正常 |
| **DB** | 14,828 | 15,065 | -1.6% | 正常 |
| **CD** | ~~16,244~~ | 33,521 | ~~-51.6%~~ | **数据无效** ❌ |
| **GM** | 18,349 | 23,304 | **-21.3%** ✅ | 正常 |

### 关键发现

1. **CC4qa 未发现 CD 假阳性** — cc4qa 报告 54/54 100% 通过，但未验证内容质量。这是 CC4qa 的质量验证盲区
2. **CD 功能修复（计时基点修正）效果无法确认** — 由于内容提取缺陷，C58 的 CD detection_overhead 改善（23,711ms→4,394ms）包含假内容导致的偏差，需在 C59 重新验证
3. **代码审查缺口** — `get_page_content()` 和 `get_response_length()` 的同步性问题在之前的代码审查中未被发现

---

## 本轮计划 (C59)

### 目标

1. **提交并验证 CD 内容提取修复**（修复 ② — `get_page_content()` 选择器）
2. **提交并验证内容质量检测**（修复 ③ — 测试框架增强）
3. **重新验证 CD detection 计时基点修正的实际效果**（修复 ① — 因假阳性无法确认）

### 改动方案

| # | 文件 | 改动 | 策略 |
|---|------|------|------|
| ② | `llmchat_final.py:767` | `get_page_content()` 添加 `[data-message-author-role="assistant"]` | Claude.ai 平台的响应 DOM 选择器，与 `get_response_length()` 对齐 |
| ③ | `uat_playwright_test.py` | 新增 `_assess_content_quality()` + 修改 `_build_summary()` | 绝对阈值（<150 字符）+ prompt 相似度检测（差距 <30 字符） |

### 预期效果

| 验证项 | 预期 | 方法 |
|--------|------|------|
| CD content_length | >200 字符（正常 LLM 响应） | 检查 uat_web_mode_report.json → platform_results.CD.content_length |
| CD content 真实性 | 返回 Claude 响应，非 prompt 文本 | 人工抽查 1-2 个 prompt 的 CD 结果 |
| 内容质量标记 | CD 无效内容→`content_matches_prompt` 标记→不计入通过 | 执行 `--rounds 1 --core-prompts --skip-aggregation` |
| CD detection_overhead | 需重新确认 C58 修复效果 | 对比 C59 与 C57 数据 |
| 其他平台 | 无退化 | 功能 + 性能基线 vs C58 |

### 风险

- **低** — ② 仅增加 1 行选择器，与 `get_response_length()` 保持一致，已在其他函数中验证有效
- **低** — ③ 仅修改通过计数逻辑，不影响测试执行流程，不改变搜索/聚合行为

---

## 4 源交叉验证

| 来源 | 路径 | 结论 |
|------|------|------|
| QA 测试报告 | `communication.log` L1467-1547 | C58 54/54 100%，但 **CD 内容假阳性未检出** |
| 运行日志 | `releaseLog/win-log/` (C58) | CD content_length 72-125 字符，其他平台 257-3505 字符 |
| 代码版本 | `git diff 3a9e763..HEAD llmchat_final.py` | 2 个修复：C58 已提交 + C59 待提交的 `get_page_content()` 选择器 |
| 历史趋势 | INDEX.md L52-53 | C57 CD detection 23,711ms，C58 假阳性导致数据不可信 |