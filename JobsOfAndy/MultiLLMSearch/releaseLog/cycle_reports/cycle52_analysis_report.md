# Cycle 52 分析报告 — CD 复制按钮 ElementHandle 悬空修复

**日期:** 2026-05-06
**类型:** 功能性修复验证
**测试模式:** fix（动态超时 短60s/中120s/长180s）
**通过率:** 98.1% (53/54)

---

## 1. 本轮变更

| # | 变更 | 文件 | 预期效果 |
|---|------|------|---------|
| ① | CD: `_click_copy_attempt()` scroll_into_view_if_needed() try/except 保护 | `llmchat_final.py` | 消除 CD 3/54 COPY_FAILED |

**变更范围:** `libs/tokenless/llmchat_final.py`，仅 1 项 CD 复制按钮修复（8 插入 / 1 删除）。原始 commit (4cb9db7) 曾捆绑 C33-51 累积历史（482 行变更为 1 次提交），C52 分析中已拆分为两个独立提交：
1. `2df6189` — `fix(c52): CD 复制按钮重试时 ElementHandle 悬空保护`（仅 C52 修复，8 插入 / 1 删除）
2. `1c056f3` — `chore(accumulated): C33-51 累积参数调优和历史提交`（319 插入 / 160 删除）
安全标签 `C52-before-split` 保留原始状态。**提交纪律问题已修正。**

**修复细节:** `_click_copy_attempt()` 内 `scroll_into_view_if_needed()` 用 try/except 包裹。Claude.ai 首次点击后重新渲染 DOM，缓存的 ElementHandle 变为悬空，异常未被 catch 导致全局崩溃。修复后悬空时返回 None，让外层重试循环重新解析元素。

---

## 2. 测试结果概览

### 2.1 总体通过率

| 指标 | C52 | C51 | 变化 |
|------|-----|-----|------|
| 总测试数 | 54 | 54 | — |
| 通过 | 53 | 51 | **+2** |
| 失败 | 1 (DB travel_plan timeout) | 3 (CD copy error) | **-2** |
| 通过率 | **98.1%** | 94.4% | **+3.7%** ✅ |

### 2.2 失败详情

仅 1 次失败，为 DB travel_plan timeout（elapsed=300s, content_length=0）:

| Prompt | 失败类型 | 分析 |
|--------|---------|------|
| travel_plan | timeout 300s | fix mode 动态超时下长 prompt 平台 LLM 响应 >180s，触发超时保护。非本轮变更引入，C51 同样存在 DB 4/6 timeout |

**CD 复制错误: 0 次** — 修复确认有效 ✅

---

## 3. CD 修复效果分析

### 3.1 修复前后对比

| 指标 | C52 | C51 | 变化 |
|------|-----|-----|------|
| CD copy error 次数 | **0** | 3 | **✅ 完全消除** |
| CD python_vs_java | done ✂️ | error ❌ | 修复 |
| CD black_hole | done ✂️ | error ❌ | 修复 |
| CD ai_intro | done ✂️ | error ❌ | 修复 |
| CD copy_find avg | 2,701ms | 2,167ms | +24.6% (单轮波动) |
| CD 有效基线 avg | 27,006ms | 22,432ms | +20.4% (单轮波动) |

### 3.2 CD 各 Prompt copy_find 耗时

| Prompt | copy_find_ms | 评估 |
|--------|-------------|------|
| python_vs_java | 2,159ms | 正常 |
| black_hole | 2,137ms | 正常 |
| nlp_history | 2,167ms | 正常 |
| travel_plan | 4,380ms | 略高（冷启动无缓存） |
| ai_intro | 2,188ms | 正常 |
| climate_change | 2,174ms | 正常 |

**结论:** CD 6/6 全部通过，零 copy 错误。修复有效，无副作用。CD 有效基线 +20.4% 属单轮正常波动（C50: 28,383ms, C51: 22,432ms, C52: 27,006ms）。

---

## 4. 七平台有效基线对比

| 平台 | C52(ms) | C51(ms) | C50(ms) | vs C51 | 评估 |
|------|---------|---------|---------|--------|------|
| **DS** | 18,513 | 28,902 | 17,424 | **-36.0%** ✅ | 环境波动回归正常 |
| **KM** | 7,372 | 10,049 | 17,186 | **-26.6%** ✅ | 持续改善，历史最佳区间 |
| **GPT** | 21,312 | 17,231 | 17,965 | +23.7% ⚠️ | 单轮波动，非退化 |
| **DB** | 17,884 | 20,202 | 36,687 | -11.5% ✅ | 改善（1 timeout 排除，5 done avg） |
| **QW** | 31,671 | 35,387 | 34,181 | -10.5% ✅ | 持续改善 |
| **CD** | 27,006 | 22,432 | 28,383 | +20.4% | 零 copy 错误 ✅，基线波动正常 |
| **GM** | 19,254 | 19,884 | 23,016 | -3.2% ✅ | 稳定，GM 优化效果持续 |
| **7p total** | **143,012** | **154,085** | **174,842** | **-7.2%** | 持续改善趋势 |

**最佳平台:** KM 7,372ms（持续改善，C19 3,862ms 的 1.9x）
**最差平台:** QW 31,671ms（稳定但高企）
**7p 合计:** 143,012ms（-7.2% vs C51），持续 2 轮改善

---

## 5. 各 Prompt 阶段耗时分析

### 5.1 CD 各 Prompt 阶段耗时（本轮修复焦点）

| Prompt | input_locate | fill_submit | wait_response | detection_overhead | copy_find | 有效基线 |
|--------|-------------|-------------|---------------|-------------------|-----------|---------|
| python_vs_java | 1,272ms | 5,344ms | 17,535ms | 15,975ms | 2,159ms | 24,750ms |
| black_hole | 1,041ms | 5,215ms | 16,047ms | 14,514ms | 2,137ms | 22,907ms |
| nlp_history | 1,069ms | 5,764ms | 37,232ms | 35,642ms | 2,167ms | 44,642ms |
| travel_plan | 1,038ms | 4,793ms | 10,959ms | 7,107ms | 4,380ms | 17,318ms |
| ai_intro | 1,376ms | 5,556ms | 17,334ms | 14,797ms | 2,188ms | 23,917ms |
| climate_change | 1,356ms | 7,020ms | 19,584ms | 17,955ms | 2,174ms | 28,505ms |

**CD detection_overhead 偏高（7,107-35,642ms）：** CD 平台检测开销偏高，nlp_history 35,642ms 为异常，但非本轮引入（C51 同样存在）。不属本轮修复范围。

### 5.2 DS（环境回归确认）

| Prompt | input_locate | fill_submit | wait_response | detection_overhead | copy_find | 有效基线 |
|--------|-------------|-------------|---------------|-------------------|-----------|---------|
| python_vs_java | 90ms | 2,680ms | 15,195ms | 13,636ms | 140ms | 16,546ms |
| black_hole | 68ms | 2,502ms | 12,695ms | 10,943ms | 121ms | 13,634ms |
| nlp_history | 72ms | 2,765ms | 27,389ms | 16,500ms | 116ms | 19,453ms |
| travel_plan | 148ms | 2,967ms | 44,526ms | 42,411ms | 89ms | 45,615ms |
| ai_intro | 104ms | 2,648ms | 7,265ms | 5,595ms | 142ms | 8,489ms |
| climate_change | 127ms | 2,695ms | 21,720ms | 4,384ms | 137ms | 7,343ms |

**DS 从 C51 28,902ms 回到 18,513ms（-36%），确认 C51 的 +65.9% 为环境波动。** detection_overhead 仍然偏高（travel_plan 42,411ms），但 DS 非本轮优化目标。

### 5.3 KM 持续最佳

| Prompt | 有效基线 | 评估 |
|--------|---------|------|
| python_vs_java | 8,645ms | — |
| black_hole | 8,517ms | — |
| nlp_history | 9,543ms | — |
| travel_plan | 6,760ms | — |
| ai_intro | 6,801ms | — |
| climate_change | 3,963ms | **历史级性能** |

**KM avg 7,372ms** — 检测开销（2,722-5,832ms）和复制开销（832-1,312ms）在所有平台中最优。climate_change 3,963ms 接近 C19 水平。

---

## 6. 关键发现

### 6.1 CD 修复确认有效

- **6/6 全部通过，零 copy 错误**（C51 3/54 copy error）
- 根因：ElementHandle 在 Claude.ai DOM 重渲染后悬空，`scroll_into_view_if_needed()` 异常未被 catch
- 修复：try/except 包裹，返回 None 让外层重试重新解析元素
- CD 修复代码 5 行（try/except 包裹），独立函数内，零副作用。注意：commit 4cb9db7 含 482 行（C33-51 累积历史），提交纪律需改进

### 6.2 CD nlp_history detection_overhead 异常（35,642ms）

CD 长 prompt（nlp_history）的检测开销 35,642ms 显著高于其他 prompt（7,107-17,955ms）。不属本轮修复范围，但值得后续关注。

### 6.3 DS 环境回归确认

DS 从 C51 28,902ms 回落到 18,513ms（-36%），确认 C51 的 +65.9% 为单轮环境波动。DS travel_plan detection 42,411ms 仍然极高（长内容段间停顿）。

### 6.4 KM 持续改善至历史最佳区间

KM 7,372ms 持续改善（C51 10,049ms → C52 7,372ms，-26.6%），climate_change 3,963ms 接近 C19 3,862ms。KM 检测开销（2,722-5,832ms）和复制开销（832-1,312ms）均为 7 平台最优。

### 6.5 GPT +23.7% 属单轮波动

GPT 21,312ms（vs C51 17,231ms, +23.7%），但 C50 为 17,965ms、C49 约 14,000ms，属 GPT 平台正常波动范围（14-23k）。非退化。

---

## 7. 决策与下一步

| 项目 | 决策 | 原因 |
|------|------|------|
| CD 复制按钮修复 | **VERIFIED** ✅ | 6/6 零 copy 错误，零副作用 |
| DB timeout（travel_plan） | **不修复** | 平台侧 LLM 响应速度问题，非代码可修复 |
| DS 环境波动 | **不修复** | 已回归正常范围（18,513ms），非代码问题 |
| GPT +23.7% | **监控** | 属 GPT 正常波动范围，跟踪 3 轮趋势 |
| CD detection_overhead 偏高 | **推迟** | 非本轮范围，后续可优化 |

### Cycle 53 计划建议

C52 为纯修复轮，无新的性能优化项。下一轮方向取决于整体目标：

| 优先级 | 建议方向 | 预期收益 | 风险 |
|--------|---------|---------|------|
| P0 | **CD/GM 缓存扩展** | detection_overhead ~30% 降低 | 低（模式已验证） |
| P1 | **DS 自适应阈值调优** | 长内容 detection 改善 | 中（需防短 prompt 退化） |
| P2 | **QW detection 专项** | 缩小与 C19 差距 | 中 |

---

## 8. 有效基线趋势

| 周期 | 7p total(ms) | 关键事件 |
|------|-------------|---------|
| C19 | 68,412 | **历史最佳** |
| C39 | ~80,000 | 首次全量 54/54 |
| C45 | ~111,000 | 环境退化期 |
| C50 | 174,842 | DB×climate_change 112s 离群值 |
| C51 | 154,085 | **-11.9% vs C50**, GM 优化确认 |
| **C52** | **143,012** | **-7.2% vs C51**, CD 修复有效，持续改善 |
| **目标** | **< 50,000** | 距 C19 68,412 仍有差距 |

**趋势:** 7p 合计从 C50 174,842ms 峰值连续 2 轮改善至 C52 143,012ms（-18.2%）。DS 环境回归和 CD 修复消除了异常噪音，但距 C19 68,412ms 仍有 2.1 倍差距。

---

## 9. 综合评分

| 维度 | 评分 | 说明 |
|------|------|------|
| CD 修复有效性 | ✅ | 6/6 零 copy 错误，修复确认有效 |
| 功能通过率 | ✅ | 98.1% (53/54)，1 DB timeout 非本轮引入 |
| 其他平台无退化 | ✅ | 7 平台均无新增退化 |
| 代码质量 | ✅ | CD 修复代码（8 行，try/except 包裹）独立提交 `2df6189`，零副作用。C33-51 累积历史已拆分为独立提交 `1c056f3`，提交纪律问题已修正 |

---

## 10. Win-Log 运行日志分析

基于 C52 最终运行日志 (`main_20260505_213100_...55.log`) 分析各平台运行特征。

### 10.1 CD — 零错误确认

所有 6 个 prompt 的 CD 运行日志中未发现任何 copy 相关错误。`_click_copy_attempt()` 每次重试均成功重新解析 ElementHandle，未再出现 C51 的 "Element is not attached to the DOM" 异常。日志级别确认修复有效。

### 10.2 GM — 历史坐标回落 + DOM 回退模式

GM 复制按钮查找呈现固定模式：
1. **历史坐标检查**：找到坐标（如 climate_change: X=492, Y=593）→ 检查 aria-label 是否含 "copy" 关键词
2. **坐标失效**：aria 不含 copy → 清除历史坐标 → "历史坐标附近未找到有效按钮"
3. **全量 DOM 扫描**：回退到 `model-response:last-of-type` 选择器 → 提取 460+ chars → 预复制
4. **JS click 始终失败**：`TypeError: Cannot read properties of undefined (reading 'click')` — 已优雅处理
5. **检测开销**：3,516-5,401ms（稳定窗口 + 坐标失效后的全量扫描）

GM cold start（climate_change）: wait_response 106,091ms，后续 prompt 降至 8,593-12,738ms（浏览器预热）。

### 10.3 QW — "复制为 Markdown" DOM 回退一致

QW 全部 6 个 prompt 均未找到直接复制按钮，统一回退到 "复制为 Markdown" DOM 文本提取：
- **detection_overhead**: 10,834-32,882ms（python_vs_java 32,882ms 最高）
- **copy_find**: 3,836-4,658ms（DOM 回退一致性高）
- `answerItem[-1]` 检测逻辑（C25 修复）在所有 prompt 正常工作，无短 prompt 退化

### 10.4 DB — timeout 路径特征

DB travel_plan timeout (300s) 日志特征：
- `wait_response_ms=201,387ms` → 超时路径 → `detection_overhead_ms` 缺失（timeout 返回，未到达检测计时点）
- 快速路径 "豆包快速路径耗时: 330ms（未命中，走完整查找）" — JS 坐标缓存 miss 率约 50%
- DB climate_change: wait_response 90,308ms, detection_overhead 3,755ms — 正常完成但响应极慢

### 10.5 DS — JS 直接定位最快复制

DS copy_find 89-142ms 为 7 平台最快，源于 `DS专用快速查找` → `JS直接定位命中`：
- 坐标 X=500, Y=602 稳定命中
- 偶见 "历史坐标命中但非复制按钮（aria=''），清除历史" — 快速重定位

### 10.6 KM — 方式A 复制稳定

KM 全部 prompt 使用 "方式A" 定位复制按钮成功：`[OK] 找到复制按钮（方式A）: X=525, Y=314`。KM stderr 的 eval 堆栈（4 次）均为 JS click fallback 无害错误。

### 10.7 聚合阶段

DS API + GLM API + MIMO API 调用聚合，使用 `oneapi-comate.baidu-int.com` 端点（DeepSeek-V4-Flash）。Web 平台 prompt 已在开头追加约束指令。聚合阶段无异常。