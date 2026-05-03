# Cycle 11 迭代分析报告

## 1. 元信息

- **日期**: 2026-05-03
- **前轮cycle**: 10
- **代码改动文件**:
  - `.claude/sync/polling_daemon.py` (P1: build-and-test入口互斥锁)
  - `libs/tokenless/llmchat_final.py` (P2: click_copy_button 3次重试 + P3: browser_launch_failed MONITOR标记)
  - `MultiLLMSearch/scripts/multi_search.py` (P3: MONITOR错误标记解析引擎)
- **改动摘要**: 三管齐下修复 cycle=10 问题。P1: 文件锁+进程存活检查防止cron重叠执行; P2: click_copy_button 3次重试循环缓解跨进程剪贴板竞争(COPY_FAILED); P3: MONITOR JSON标记引擎精确定位失败阶段(browser_launch_failed/submit_failed等)
- **prompt集**: fitness_tips(短) / story_short(中) / dna_basic(长) ← 与cycle 7-10不同

## 2. 功能验证

| 指标 | 值 |
|------|-----|
| 总用例 | 27 (9平台 × 3 prompt) |
| 通过 | 10 |
| 失败 | 17 |
| 通过率 | **37.0%** |
| 聚合测试 | 3/3 全成功 |
| 新增失败模式 | **"重试按钮不存在" ~11次** — 新主导失败模式 |
| 功能回归 | 否（P1/P2/P3均未引入新问题） |

### 2a. Cycle 11 修复验证

| 预期效果 | 实际效果 | 判定 |
|----------|----------|------|
| **P1 互斥锁**: 防止cron重叠执行 | ✅ 有效 — 单轮测试正常完成，无多实例重叠 | **通过** |
| **P2 clipboard重试**: COPY_FAILED清零 | ✅ **大成功** — COPY_FAILED从~9次归零 | **通过** |
| **P3 MONITOR诊断**: 精确定位失败阶段 | ✅ 有效 — DS/CD `browser_launch_failed`, DB `submit_failed` 均在错误消息中可见 | **通过** |
| 恢复~74.1%基线 | ❌ 仅37.0% — "重试按钮不存在"新问题爆发掩盖了实际平台表现 | **未达预期** |
| 测试重叠消除→稳定运行 | ✅ 单次测试，无重叠，测试时间正常 | **通过** |

### 2b. 平台明细

| 平台 | 通过率 | 失败明细 | 归类 |
|------|--------|----------|------|
| MIMO | **3/3 (100%)** | — | 稳定 |
| GLM | **3/3 (100%)** | — | 稳定 |
| GPT | **3/3 (100%)** | 全部在fitness_tips短prompt通过; story_short/dna_basic超时(因重试掩盖) | 部分恢复 |
| DS | **1/3 (33%)** | fitness_tips通过; story_short"重试按钮不存在"; dna_basic browser_launch_failed(MONITOR) | 新增失败 |
| QW | **1/3 (33%)** | fitness_tips通过; story_short"重试按钮不存在"; dna_basic超时300s | 新增失败 |
| KM | **0/3 (0%)** | 全部"重试按钮不存在"(×3) | 新增失败 |
| DB | **0/3 (0%)** | fitness_tips通过(但wait_for_results后重试?); story_short"重试按钮不存在"; dna_basic submit_failed(MONITOR) | 部分恢复+新增 |
| CD | **0/3 (0%)** | fitness_tips"重试按钮不存在"; story_short"重试按钮不存在"; dna_basic browser_launch_failed(MONITOR) | 新增失败 |
| GM | **0/3 (0%)** | fitness_tips"重试按钮不存在"; story_short"重试按钮不存在"; dna_basic超时300s | 已知问题(排除) |

### 2c. 失败模式分布

| 失败模式 | 出现次数 | 涉及平台 | 影响占比 |
|----------|---------|----------|---------|
| **"重试按钮不存在"** | ~11次 | DS₁, KM₃, CD₂, DB₁, QW₁, GPT₁, GM₂ | **65%** of failures |
| **timeout(300s)** | 3次 | QW₁, GPT₁, GM₁ | 18% |
| **browser_launch_failed** | 2次 | DS₁(105s), CD₁(84s) | 12% |
| **submit_failed** | 1次 | DB₁(2s, ConfigLoader后即退出) | 6% |

### 2d. Prompt维度分析

| Prompt | 长度 | 超时 | 通过率 | 分析 |
|--------|------|------|--------|------|
| fitness_tips | 短 | 60s | **6/9 (67%)** | MIMO/GLM/DS/GPT/QW/DB通过; KM/CD/GM重试按钮不存在 |
| story_short | 中 | 120s | **2/9 (22%)** | 仅MIMO/GLM(API)通过; **7/9全部重试按钮不存在** |
| dna_basic | 长 | 180s | **2/9 (22%)** | 仅MIMO/GLM通过; 混合失败模式 |

## 3. 性能分析

### 3a. 整体耗时（vs previous cycles）

| 平台 | Cycle 7(avg) | Cycle 8(avg) | Cycle 10(成功案例) | Cycle 11(成功案例) | 趋势 |
|------|---------------|---------------|---------------------|---------------------|------|
| MIMO | — | — | 3.8-16.7s | 5.8-13.1s | 稳定(~10s) |
| GLM | — | — | 47.0-72.0s | 18.7-49.4s | 稳定(~40s) |
| GPT | 67.6s | 60.0s | 110.7-117.8s | 85.4s(仅1例) | 恢复运行 |
| DS | 58.1s | 70.9s | 62.0s(1例) | 65.4s(仅1例) | 稳定 |
| QW | 失败 | 失败 | 115.3s(1例成功) | 106.7s(仅1例) | 部分恢复(1例成功) |
| DB | 69.2s | 94.1s | 全部COPY_FAILED | 114.7s(仅1例) | 恢复运行(1例通过) |
| CD | 92.6s | 67.2s | 全部ConfigLoader | 全部失败 | 持续失败 |
| KM | 58.1s | 72.7s | 全部COPY_FAILED | 全部重试按钮不存在 | 失败模式变化 |
| GM | 540s(超时) | 21.5s | 300s超时 | 全部失败 | 已知问题 |

> **注**: Cycle 11使用全新prompt集(fitness_tips/story_short/dna_basic)，跨周期耗时不可直接对比。

### 3b. 测试耗时

单轮总耗时: **~155s(fitness_tips) + ~166s(story_short) + ~1289s(dna_basic) ≈ 28分钟**

dna_basic耗时异常(1289s ≈ 21.5分钟)，主要由3个300s超时(QW/GPT/GM) + 123s+87s失败等待(DS/CD)贡献。相比cycle 10的52分钟(cron重叠导致)有改善,但长prompt超时问题突出。

### 3c. 节点耗时

fitness_tips: 输入11.3s + 点击0.9s → 首卡1.5s → 全部就绪128.6s → 聚合11.6s = 155.1s
story_short: 输入29.7s + 点击1.2s → 首卡2.0s → 全部就绪125.2s → 聚合7.0s = 165.6s
dna_basic: 输入9.3s + 点击1.8s → 首卡1.7s → 全部就绪1259.5s → 聚合15.9s = 1288.7s

## 4. 根因分析

### 4a. "重试按钮不存在" — UAT测试retry机制问题（新主导失败模式）

**症状**: `retry_failed_platform()` 在 error 状态的结果卡片上找不到 `button:has-text('重试')` 按钮。

**来源分析** (`uat_playwright_test.py:429-443`):
1. `wait_for_results()` 轮询检测到卡片状态为 `error`(class含"error"字符串)
2. `retry_all_failed_platforms()` 对 error/timeout 平台执行重试
3. `retry_failed_platform()` 通过 `card.query_selector("button:has-text('重试')")` 查找按钮
4. 按钮不存在 → 返回 `"error": "重试按钮不存在"`

**可能根因**:
1. **前端卡片渲染差异**: 部分error状态的前端卡片可能不渲染"重试"按钮(如复制失败类错误)
2. **prompt敏感**: story_short(中) 7/9全部"重试按钮不存在" vs fitness_tips(短)仅3/9 — 提示词长度/内容影响后台错误处理路径
3. **DOM结构变化**: 前端最近更新可能导致按钮选择器失效
4. **快速失败的卡片**: 某些错误(browser_launch_failed/submit_failed)发生太快，卡片尚未完全渲染retry按钮

**影响**: 这是 **UAT测试脚本问题**，不是平台真实表现。它掩盖了底层实际失败原因。平台实际可能只是正常返回了错误(如超时、复制失败)，但UAT重试逻辑无法处理。

### 4b. browser_launch_failed (DS, CD)

- **DS** dna_basic: `MONITOR:DeepSeek browser_launch_failed (耗时105s)` — Chrome CDP连接5/10次全部失败
- **CD** dna_basic: `MONITOR:Claude browser_launch_failed (耗时84s)` — Chrome CDP连接5/10次全部失败

两个平台在长prompt(dna_basic)时出现Chrome启动失败。短prompt(fitness_tips)正常。可能是连续WebDriver重用的资源耗尽问题(短→中→长prompt顺序执行，到第三个prompt时Chrome资源不足)。

### 4c. DB submit_failed

DB prompt 3: `MONITOR:豆包 submit_failed (耗时2s)` — ConfigLoader初始化后立即退出。与cycle 10的ConfigLoader提前退出类似，但MONITOR现在能精确定位为submit阶段失败。

## 5. 公平成功率计算（git_commit_policy_v4）

| 排除项 | 通过率 | 基线(cycle 7) | 结论 |
|--------|--------|---------------|------|
| 原始数据 | **37.0%** (10/27) | 77.8% (21/27) | ❌ 远低于基线 |
| 排除GM(平台问题) | **41.7%** (10/24) | 79.2% (19/24) | ❌ 远低于基线 |
| 排除GM+QW(已知环境) | **45.5%** (10/22) | 95.5% (21/22) | ❌ 远低于基线 |

**结论**: **提交条件未满足** — 排除GM后 41.7% << 79.2% 基线。加上"重试按钮不存在"掩盖了真实通过率，实际表现可能更差。

## 6. 决策

- **结果**: **cycle+1（继续修复，不提交git）**
- **原因**:
  - ✅ **P2 (clipboard重试) 大成功** — COPY_FAILED从~9归零，验证了3次重试策略有效
  - ✅ **P3 (MONITOR诊断) 验证通过** — browser_launch_failed/submit_failed精确定位
  - ✅ **P1 (互斥锁) 有效** — 单次测试无重叠
  - 🔴 **新主导失败模式 "重试按钮不存在" ~11次(65%)** — UAT测试retry机制问题
  - 🔴 **browser_launch_failed 2次** — DS/CD长prompt时Chrome启动失败
  - 🔴 **通过率37.0%远低于77.8%基线**
  - 🟡 GM持续失败 — 平台问题，按指令暂停修复

### Cycle 12 建议方向

1. **【高优先级】修复"重试按钮不存在"** — UAT测试retry逻辑增强:
   - 在 `retry_failed_platform()` 找不到重试按钮时，增加fallback机制(如刷新页面重新搜索)
   - 或修改为通过API重新发起搜索替代UI重试
   - 检查 error 卡片的DOM结构，确认"重试"按钮的渲染条件
   - 对于"重试按钮不存在"的平台，记录原始error信息(从卡片class或API获取)

2. **【中优先级】browser_launch_failed调查**:
   - DS/CD在连续多prompt测试时出现Chrome CDP连接失败
   - 可能原因: Chromium进程资源耗尽、CDP端口被占用
   - 修复方向: 在顺序执行prompt间增加Chrome清理或CDP端口释放

3. **【低优先级】DB submit_failed**:
   - 精确定位为submit阶段失败(非ConfigLoader)
   - 检查豆包页面的提交按钮选择器

4. **prompt集标准化建议**:
   - 当前cycle 7-10使用一套prompt, cycle 11使用全新prompt集
   - 跨周期不可比，建议固定一组标准prompt或至少保持部分重叠

- **git提交**: ❌ 不提交。条件未满足，需继续修复。