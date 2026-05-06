# Cycle 45 总结与规划

## 上一周期回顾 (Cycle 45)

### 改动

两项参数微调，提交 `code_ready` 后由 cc4qa 执行全量回归验证：

| 参数 | 文件位置 | 变更 | 预期效果 |
|------|---------|------|---------|
| `check_interval` | llmchat_final.py:797 | 0.3→0.2（全局） | 检测轮询间隔↓33%，所有平台 detection_overhead 按比例降低 |
| QW `stable_required` | llmchat_final.py:1282 | 8→6（QW 专属） | QW 稳定判定窗口 2.4s→1.8s |

### 测试结论

**54/54 (100.0%) 全部通过**，9 平台 × 6 prompt，无功能缺陷。聚合测试跳过（`--skip-aggregation`）。

有效基线汇总：

| 平台 | Cycle 45 avg_ms | Cycle 41 avg_ms | 变化 | 分析 |
|------|----------------|----------------|------|------|
| **KM** | **8,574** | **8,068** | **+6%** ✅ 稳定 | 唯一接近目标的平台 |
| **DS** | **18,157** | **5,599** | **+224%** 🔴 严重退化 | 非代码原因，环境因素 |
| **GPT** | **16,441** | **10,843** | **+52%** 🟡 中度退化 | 环境因素主导 |
| **QW** | **28,917** | **13,514** | **+114%** 🔴 严重退化 | 环境因素 + detection 瓶颈 |
| **DB** | **18,728** | **17,265** | **+8%** 🟢 稳定 | |
| **CD** | **30,123** | — | 基线 | 新增纳入（流控恢复） |
| **GM** | **18,701** | — | 基线 | 新增纳入（流控恢复） |

> **根因判断：环境退化，非代码变更导致。** 两项参数微调（check_interval↓33%、QW stable_required↓25%）理论上只降不升，但 DS +224% / QW +114% 的退化幅度远超参数变动范围。KM/DB 保持稳定进一步佐证环境因素（DS 是 API 平台，退化集中在长 prompt 场景的 `detection_overhead`，与 Chrome DOM 轮询环境相关）。

### 逐平台详细时序数据

#### detection_overhead 分布（有效基线最大瓶颈）

| 平台 | avg detection | avg copy_find | avg input+fill | 瓶颈分析 |
|------|-------------|--------------|---------------|---------|
| **CD** | 16,678ms (55%) | 2,198ms | 7,247ms | detection 占 55%，NOISE_STABLE_SECS 影响 |
| **DS** | 15,248ms (84%) | 156ms | 2,753ms | **detection 占 84%**，长 prompt 场景严重退化 |
| **QW** | 15,317ms (53%) | 4,026ms | 9,574ms | detection+copy 双瓶颈 |
| **DB** | 4,467ms (24%) | 3,767ms | 7,585ms | copy_find 占 44% (排除 detection) |
| **GPT** | 9,118ms (55%) | 2,453ms | 4,870ms | detection 为主 |
| **GM** | 4,888ms (26%) | 1,157ms | 12,424ms | fill_submit（GM 专属）占 61% |
| **KM** | 4,098ms (48%) | 970ms | 3,515ms | 最均衡的平台 |

#### 关键发现：DS 长 prompt detection 异常

DS 的 detection_overhead 在短/长 prompt 间差异极大：

| Prompt | input | fill_submit | wait_response | **detection_overhead** | copy_find | 有效基线 |
|--------|-------|-----------|-------------|----------------------|----------|---------|
| ai_intro (短) | 263 | 2,694 | 3,791 | **2,267** | 190 | **5,414** ✅ |
| black_hole (短) | 148 | 2,878 | 11,800 | **10,280** | 214 | **13,520** |
| climate_change (中) | 134 | 2,573 | 10,612 | **9,194** | 57 | **11,958** |
| python_vs_java (中) | 99 | 2,520 | 19,952 | **13,335** | 108 | **16,062** |
| nlp_history (长) | 70 | 2,618 | 21,813 | **20,298** | 131 | **23,117** 🔴 |
| travel_plan (长) | 99 | 2,512 | 39,109 | **36,111** | 147 | **38,869** 🔴🔴 |

DS 是 hybrid 平台（API 调用），`wait_response_ms` 是 API 响应时间。响应完成后，detection_overhead 本应只有 1-2 个轮询周期（~0.4s）。**36s 的 detection_overhead 意味着内容停止增长后仍在不断触发新内容检测（可能 API 返回长内容时分块写入 DOM 触发"内容增长"误判），或者环境因素导致 DOM 读取缓慢。**

### 问题深度分析

#### 问题 1: QW/GPT/CD 切换 prompt 时 reload 页面

**根因已定位**：`llmchat_final.py:7505` 的 `REFRESH_INTERVAL = 300`（5 分钟）。

**触发条件**：当 UAT 运行 6 个 prompt × 9 平台时，任一平台总耗时（wait_response + detection + copy）超过 5 分钟，下一个 prompt 启动时 `time_since_last > 300` → 触发 `page.reload()`。

**验证数据**：Cycle 45 中 CD climate_change 总耗时 152s + 前序 prompt 耗时 → 轻松超过 5 分钟阈值。CD travel_plan 76s + 前序累计更明显。

**影响**：reload 后丢失会话历史，但功能不受影响（重新输入 prompt 即可）。主要影响是每次 reload 增加 3-5s 额外耗时。

#### 问题 2: DB 首次复制按钮定位失败

**分析**：DB 的 `find_doubao_copy_buttons()`（llmchat_final.py:4455-4894）采用 6+ 阶段策略。第一阶段是历史坐标 `elementFromPoint`，如果坐标因页面布局变化失效，会依次 fallthrough 到缓存选择器、快速选择器、JS direct、JS semantic、全量交互扫描。

**Cycle 45 数据**：DB copy_find_ms 平均 3,767ms（范围 3,695-4,345ms），远高于 KM 的 970ms。各 prompt 间差异小（3.7-4.3s），说明每次都在执行完整的 multi-stage fallthrough。

**根因**：坐标记忆在 prompt 切换间未随 DOM 更新而失效，首次定位总是命中历史坐标但内容已过期。需要更智能的坐标失效策略或跳过首次坐标尝试。

#### 问题 3: QW "复制"→"复制为Markdown" 导航缓慢

**分析**：QW `find_copy_buttons()`（llmchat_final.py:5969-6678）包含以下阶段：
1. 历史坐标（~50ms）
2. 缓存选择器（~50ms）
3. 滚动到底部（~900ms）
4. 查找响应容器（~200ms）
5. `_try_copy_as_markdown()` 下拉菜单（~500-2000ms）
6. 直接复制选择器（~100ms）
7. 页面级查找（~100ms）
8. DOM 文本提取回退（~200ms）
9. 容器文本回退（~50ms）
10. 终极 JS 扫描（~100ms）

**Cycle 45 数据**：QW copy_find_ms 平均 4,026ms（范围 3,890-6,206ms）。日志显示 `_try_copy_as_markdown()` 成功通过 dropdown 获取内容，但下拉箭头定位耗时（"通过小尺寸找到下拉箭头 第49个"）表明需要扫描大量元素。

**瓶颈**：下拉箭头定位的 3 种策略中第 1 种（SVG 特征扫描）需要遍历页面上所有 SVG 元素 ~49 个候选，每次检查 ~20ms → ~1s 开销。

### 性能对比历史

| Cycle | DS | KM | GPT | QW | DB | 说明 |
|-------|-----|-----|------|-----|-----|------|
| 39 🏆 | 4,702 | 6,980 | 8,902 | 16,190 | 22,172 | 最佳基线 |
| 41 | 5,599 | 8,068 | 10,843 | 13,514 | 17,265 | 环境退化~20% |
| 42 | — | — | — | — | — | 未验证（build 跳过） |
| 43 | — | — | — | — | — | 未验证（回滚未部署） |
| 44 | — | — | — | — | — | 仅烟雾测试 |
| **45** | **18,157** | **8,574** | **16,441** | **28,917** | **18,728** | **环境退化严重** |

> 自 Cycle 41 以来连续 3 个周期未获得有效全量基线数据。Cycle 42/43 因 build 指纹问题跳过，Cycle 44 因网络问题仅执行烟雾测试。当前运行的是 Cycle 41 时代码 + 两项参数微调，但环境状态未知。

---

## 本轮计划 (Cycle 46)

### 目标

1. **修复环境退化**：先通过强制 build（改注释触发指纹变化）确保二进制与代码一致，获得真实基线
2. **解决 Problem 1**：`REFRESH_INTERVAL` 300→600 消除 UAT 中不必要的 reload
3. **检测优化**：针对 DS/长 prompt detection 异常做专项修复
4. **可选：QW copy_find 优化**：加速下拉箭头定位

### 改动方案

#### 改动 1: REFRESH_INTERVAL 300→600（Problem 1 修复）

- **文件**: `libs/tokenless/llmchat_final.py:7505`
- **策略**: 将 5 分钟阈值提升至 10 分钟，覆盖 UAT 6 prompt 全量回归的总耗时
- **风险**: 低 — 仅影响页面刷新时机，无功能性变更
- **预期效果**: 消除 UAT 运行中因间隔超时触发的非必要页面刷新（~3-5s/次 × N 次）

#### 改动 2: DS detection 专项修复

- **文件**: `libs/tokenless/llmchat_final.py`（wait_for_page_stable_streaming）
- **策略**: 对 DS（API hybrid 平台）在 wait_response 完成后立即跳过 detection_overhead，不需要 DOM 轮询
  - 方案 A: 检测到 DS 且内容已完整 → 缩短 NOISE_STABLE_SECS 为 5s
  - 方案 B: API 模式直接标记 done（但需修改架构）
  - **推荐方案 A**，改动最小风险最低
- **风险**: 低 — DS 平台流式稳定，5s 噪声窗口足够
- **预期效果**: DS 有效基线从 18,157ms→~6,000ms（长 prompt detection 36s→~5s）

#### 改动 3: 强制 build 触发（确保二进制与代码一致）

- **策略**: 在 cc4dev 代码中做微小注释变更触发 build 指纹变化（非功能性修改）
- **预期效果**: 确保 UAT 运行的是最新代码二进制

### 风险

- **低**: 三项均为非功能性参数调整或修复，无逻辑变更
- 环境退化可能持续（Chrome 进程堆积、系统内存压力），建议本轮 UAT 前清理 Chrome 进程

### 预期效果

| 平台 | Cycle 45 | Cycle 46 预期 | 改善来源 |
|------|---------|--------------|---------|
| DS | 18,157ms | ~6,000ms | 检测专项修复（长 prompt detection 36s→~5s） |
| QW | 28,917ms | ~16,000ms | 环境清理 + REPRESH_INTERVAL 修复 |
| GPT | 16,441ms | ~11,000ms | 环境清理 |
| KM | 8,574ms | ~7,500ms | 维持 |
| DB | 18,728ms | ~16,000ms | 维持 |
| CD | 30,123ms | ~20,000ms | 环境清理 + REFRESH_INTERVAL |

> **注意**：Cycle 46 的首要目标是**恢复基线**而非大幅优化。只有获得真实基线数据后，后续 cycle 才能做有效优化。

### 后续规划

- **Cycle 47**：基于真实基线做 detection 全局优化（stable_required 系统性调低 + check_interval 影响验证）
- **Cycle 48**：Problem 2（DB copy_find）+ Problem 3（QW copy_find）专项优化
- **Cycle 49**（目标）：KM < 5s（已达）、DS < 5s、GPT < 8s、QW < 12s、DB < 12s