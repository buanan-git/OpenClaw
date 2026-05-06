# Stream 输出稳定检测逻辑 — 逐平台分析

> 本文档对 `wait_for_page_stable_streaming()`（`libs/tokenless/llmchat_final.py:798`）的稳定检测逻辑按平台逐一拆解，分析各平台的特殊性、性能瓶颈及优化空间。
>
> 生成日期: 2026-05-06 | 对应 Cycle 50

---

## 全局架构速览

所有平台共享同一套两阶段检测框架：

```
Phase 1: 等首次变化
   ├─ 内容长度变化 (current_length != prev_length)
   ├─ 新DOM元素出现 (元素计数增加)
   ├─ is_generating() 信号 (GM/DB/KM 专用)
   └─ 超时 (GM 240s / DB 180s / KM 90s / 其他 50s)
       ↓
Phase 2: 等 N 次稳定
   ├─ 计算 delta = current_length - prev_length
   ├─ delta >= MIN_NEW_CONTENT(100) → no_change=0, 否则退1步
   ├─ DS 内容 >=2000? → stable_req 6→12 自适应
   ├─ new_content_added <=0? → 噪音窗口 (NOISE_STABLE_SECS)
   └─ no_change >= stable_required → ✅ 稳定返回
```

**核心参数速查：**

| 参数 | 值 | 作用 |
|------|-----|------|
| `check_interval` | 0.3s | 轮询间隔 |
| `MIN_NEW_CONTENT` | 100 chars | 增量阈值，<100 视为噪音 |
| `NOISE_STABLE_SECS` | GM 300 / DB 180 / KM 45 / 其他 30 | 内容未出现时的噪音等待上限 |
| `stable_required` | CD/GM=14, DS/QW=6, DB/KM/GPT=8, 其他=14 | 平台稳定判定次数 |

---

## 1. GM (Gemini) — 批量 DOM 提交 + Shadow DOM

### 渲染特性

Gemini 是**最特殊的平台**：响应完全生成后才一次性写入 DOM，且内容在 **Shadow DOM** 内部，常规 `document.body.innerText` 读取不到。

### 检测策略

| 环节 | 实现 | 位置 (line) |
|------|------|------------|
| 内容读取 | `getShadowText(lastModelResponse)` — 递归穿透 shadowRoot | 864-888 |
| Phase 1 超时 | 240s（影子 DOM 写入延迟可达 130s+） | 1060-1061 |
| is_generating() | 5 种信号：progress-bar / input disabled / stop btn / new content / send disabled | 1075-1095 |
| 元素计数 | `model-response:last-of-type` 数量 | 1018-1023 |
| 信号验证 | 确认 model-response 数量或内容长度已增长（防 stale 残留） | 1225-1228 |
| stable_required | 14 次 (4.2s 窗口) | _domain_stable |
| NOISE_STABLE_SECS | 300s（内容未出现时的最长等待） | 1302 |

### 当前瓶颈

1. **Phase 1 最长 240s** — 冷启动时 Gemini 首次响应极慢，但大部分情况下 30-60s 内会出现信号，240s 上限过于保守
2. **NOISE_STABLE_SECS=300s** — 如果生成信号在内容写入前触发，Phase 2 会等 300s 噪音窗口，这是**致命延迟源**
3. **Shadow DOM 读取成本高** — `getShadowText()` 递归遍历所有 shadowRoot，每次 evaluate 都要序列化全量文本
4. **stable_required=14 (4.2s)** — 是所有平台中最高的，因为 GM 批量提交后 DOM 可能仍有微调

### 优化方向

- NOISE_STABLE_SECS 300s → 可降至 120s（GM 生成完成后 2 分钟内必然写入 DOM）
- stable_required 14→10（3s 窗口对批量提交足够）
- Phase 1 超时 240s→120s（给 qa 动态超时配合）

---

## 2. DB (Doubao/豆包) — 批量 DOM 提交 + 历史累加

### 渲染特性

豆包也是**批量提交**模式，但使用了 Semi Design 组件库。关键问题是：页面上所有历史 `answerItem` 都会被 `querySelectorAll` 累加，导致基线虚高（曾达 75,910 字符）。

### 检测策略

| 环节 | 实现 | 位置 |
|------|------|------|
| 内容读取 | **只取最后一个 answerItem**（dbItems[last]），避免历史累加 | 895-903 |
| Phase 1 超时 | 180s | 1062-1063 |
| is_generating() | 4 种信号：stop btn / new item / input disabled / item count increased | 1097-1124 |
| 元素计数 | `answerItem` 数量变化 | 1024-1033 |
| 信号验证 | 确认 answerItem 数量或内容长度已增长 | 1229-1232 |
| stable_required | 8 次 (2.4s 窗口) | _domain_stable |
| NOISE_STABLE_SECS | 180s | 1302 |
| 导航异常保护 | `get_response_length()` 捕获 `ExecutionContext was destroyed` | 998-1005 |

### 当前瓶颈

1. **NOISE_STABLE_SECS=180s** — 同 GM 问题，内容未出现时的噪音窗口过长
2. **批量 DOM 提交时机不可预测** — 从生成信号→DOM 写入的时间波动大（20-60s 常见）
3. **导航异常频繁** — DB 页面在生成过程中会触发页面导航，导致 evaluate 抛出 ExecutionContext was destroyed
4. **Semi Design 组件兜底不稳定** — `.semi-typography:last-child` 可能命中非响应元素

### 优化方向

- NOISE_STABLE_SECS 180s→90s（DB 生成完成后 90s 内必然写入）
- 导航保护增强：导航发生时自动重试，而非静默返回 None
- is_generating() 信号优先级可调高，减少 Phase 1 等超时

---

## 3. KM (Kimi) — 批量 DOM 提交 + 流式混合

### 渲染特性

Kimi 介于**纯流式和批量提交之间**：内容分段写入 `.segment-assistant`，但有时整段一次性出现。历史对话页面的所有 segments 会被累加。

### 检测策略

| 环节 | 实现 | 位置 |
|------|------|------|
| 内容读取 | 只取最后一个 `segment-assistant`，内容为空时 fallback 到 `.markdown-body` | 905-919 |
| Phase 1 超时 | 90s | 1064-1065 |
| is_generating() | 3 种信号：stop btn / short content(<100) / input disabled | 1126-1146 |
| 元素计数 | `segment-assistant` 数量 | 1034-1039 |
| stable_required | 8 次 (2.4s 窗口) | _domain_stable |
| NOISE_STABLE_SECS | 45s | 1302 |

### 当前瓶颈

1. **内容为空的 segment-assistant** — 新 segment 出现时内容空，get_response_length() 返回 0，需要 fallback 到 `.markdown-body`
2. **KM 性能波动极大** — Cycle 49 环境退化导致 KM 基线 +270%，说明 KM 对浏览器状态敏感
3. **stable_required=8 对短内容过长** — Kimi 短 prompt 响应很快（<3s），但稳定窗口 2.4s 占据大量比例

### 优化方向

- 短 prompt (<500 chars) 启用 stable_required=4（0.8s 窗口），类似 DS 自适应策略
- NOISE_STABLE_SECS 45s 可接受（已是最低之一）
- KM 响应完成后 DOM 更新较少，噪音窗口本身不是主要瓶颈

---

## 4. QW (Tongyi Qianwen/千问) — 纯流式 + Content Trickle

### 渲染特性

千问是**纯流式平台**，逐字输出到最后一个 `answerItem`。最突出的问题是 **Content Trickle**：生成完成后仍持续做微小 DOM 更新（~30 chars / 2-3s），导致稳定计数被持续重置。

### 检测策略

| 环节 | 实现 | 位置 |
|------|------|------|
| 内容读取 | 只取最后一个 answerItem，避免历史累加 | 921-932 |
| Phase 1 | 50s 标准超时（无 is_generating 信号） | 1066-1067 |
| 元素计数 | answerItem 数量变化 | 1040-1045 |
| stable_required | 6 次 (1.8s 窗口，全平台最低之一) | _domain_stable |
| MIN_NEW_CONTENT | 100 chars（Cycle 42 回退到此值） | 1013 |
| 增长追踪 | **已移除**（Cycle 41，净负收益 +75% 退化） | — |

### Content Trickle 解决方案演化

```
原始: delta != 0 → no_change = 0  (trickle 导致永不稳定, 8s+)
  ↓
Cycle 28: delta < 30 → no_change = max(0, -1)  (30chars 阈值过滤)
  ↓
Cycle 40: MIN_NEW_CONTENT=30  (30→100 失败, 短prompt死循环)
  ↓
Cycle 41: 移除增长率跟踪  (净负收益)
  ↓
Cycle 42: MIN_NEW_CONTENT=100  (当前方案)
  ↓
当前: delta>=100→完全重置, delta<100→只退1步
```

### 当前瓶颈

1. **MIN_NEW_CONTENT=100 对短 prompt 仍偏高** — `ai_intro` 响应 ~49 chars，所有增量都 <100，稳定计数持续衰减 → 死循环风险
2. **无 is_generating() 信号** — 只能靠内容长度变化判断首次变化，Phase 1 效率低
3. **stable_required=6 (1.8s)** — 对于流式平台其实足够，但如果 trickle 持续，永远达不到 6 次连续不变

### 优化方向

- 添加 QW 的 is_generating() 信号（检测停止按钮或 send button 状态），减少 Phase 1 等待
- MIN_NEW_CONTENT 考虑按 prompt 长度动态调整（短 prompt 用更低阈值）
- stable_required 尝试 4→3（0.9s），配合更好的噪音过滤

---

## 5. DS (DeepSeek) — 分段流式输出

### 渲染特性

DS 是 **Hybrid 平台**（API + WEB），WEB 模式下采用**分段输出**：生成过程中有 >1.2s 的段间停顿。短 prompt（ai_intro/black_hole）连续输出不停顿，长内容（travel_plan/nlp_history）分段明显。

### 检测策略

| 环节 | 实现 | 位置 |
|------|------|------|
| 内容读取 | `.ds-markdown` 选择器 | 937 |
| Phase 1 | 50s 标准超时 | 1066-1067 |
| stable_required | base=6 (1.2s)，内容>=2000 chars 时 up=12 (2.4s) | 1295-1329 |
| 自适应逻辑 | `current_length >= 2000 → stable_required = 12` | 1325-1329 |
| NOISE_STABLE_SECS | 30s | 1302 |

### 自适应策略演化

```
Cycle 45: stable_required=9 (1.8s)  — 统一窗口，长内容不够长内容不够
Cycle 46: stable_required=4 (0.8s)  — 过短，分段停顿导致虚假稳定
Cycle 47: stable_required=6 (1.2s)  — 短prompt OK，长prompt仍不够
Cycle 48: stable_required=9 (1.8s)  — 短prompt多等 50%
Cycle 49: 自适应 6↔12 (1.2s↔2.4s)  — 阈值 3000，travel_plan 差47触发失败
Cycle 50: 阈值 2000  — 当前版本
```

### 当前瓶颈

1. **自适应阈值 2000 仍需验证** — Cycle 50 刚下调，travel_plan (2,953) 预期触发，nlp_history (2,591) 应也能触发
2. **Phase 1 无 is_generating() 信号** — DS 提交后无明确的"生成中"UI 信号，只能等内容出现
3. **分段停顿的本质** — DS 可能是在内部做"思考"（类似 Chain of Thought），停顿时间不可预测
4. **NOISE_STABLE_SECS=30s 对 DB/GM 过低？** — 对 DS 没问题，但全局共用变量需注意平台隔离

### 优化方向

- 自适应改为三段式：<1500→base6, 1500-3000→base9 (1.8s), >3000→up12 (2.4s)（C49 QA 建议方案 2）
- 添加 DS 的 is_generating() 信号（检测停止按钮）
- 长 prompt 自适应触发后记录 performance marker，便于后续分析

---

## 6. GPT (ChatGPT) — 标准流式

### 渲染特性

GPT 是最标准的流式平台：逐字写入 `.markdown` 元素，没有批量提交，没有 shadow DOM，没有 trickle。检测逻辑相对简单。

### 检测策略

| 环节 | 实现 | 位置 |
|------|------|------|
| 内容读取 | `[data-message-author-role="assistant"]` + `.markdown` 回退 | 938-939 |
| Phase 1 | 50s 标准超时 | 1066-1067 |
| stable_required | 8 次 (2.4s 窗口) | _domain_stable |
| NOISE_STABLE_SECS | 30s | 1302 |

### 当前瓶颈

1. **无平台专用优化** — GPT 是唯一没有 is_generating() 信号、没有元素计数、没有自适应策略的主流平台
2. **_skip_pre_submit 是唯一有效优化** — Cycle 28 通过检测复制按钮跳过 DOM 轮询，直接进入复制阶段
3. **stable_required=8 (2.4s) 偏高** — GPT 流式输出结束后 DOM 几乎无噪音，4-6 次足够

### 优化方向

- stable_required 8→5（1.5s），GPT 流式结束后 DOM 极少变化
- 评估能否在 GPT 响应完成后直接跳转到复制阶段（类似 _skip_pre_submit 但更激进）

---

## 7. CD (Claude Desktop / claude.ai) — 标准流式

### 渲染特性

CD 也是标准流式平台，内容写入 `[data-message-author-role="assistant"]` 元素。与 GPT 类似，无特殊渲染问题。

### 检测策略

| 环节 | 实现 | 位置 |
|------|------|------|
| 内容读取 | `[data-message-author-role="assistant"]` 通用选择器 | 938-939 |
| Phase 1 | 50s 标准超时 | 1066-1067 |
| 元素计数 | `assistant` 消息数量 | 1046-1051 |
| stable_required | 14 次 (4.2s 窗口，全平台最高) | _domain_stable |
| NOISE_STABLE_SECS | 30s | 1302 |
| dismiss sleep | 0.5s（历史优化，C21 从 0.3 回退到 0.5） | — |

### 当前瓶颈

1. **stable_required=14 异常偏高** — CD 流式结束后 DOM 稳定，14 次 (4.2s) 远超过实际需求
2. **CD 平台侧响应慢** — Cycle 49 基线 36,139ms，其中 `wait_response_ms` 占大头，检测开销本身不大

### 优化方向

- stable_required 14→8（2.4s），CD 不需要 4.2s 窗口
- 这是**全平台最高性价比优化点**：改一个常数即可，无副作用风险

---

## 跨平台对比总结

### 稳定窗口大小（stable_required × 0.3s）

| 平台 | stable_required | 窗口大小 | 合理性 |
|------|:---:|:--------:|:------:|
| CD | **14** | **4.2s** | ❌ 严重偏高，应降至 8 |
| GM | **14** | **4.2s** | ⚠️ 偏高，Shadow DOM 微调多，可接受但可降 |
| DB | 8 | 2.4s | ⚠️ 批量提交，2.4s 基本合理 |
| KM | 8 | 2.4s | ⚠️ 短内容可降 |
| GPT | 8 | 2.4s | ⚠️ 可降至 5 (1.5s) |
| DS | 6↔12 | 1.2s↔2.4s | ✅ 自适应策略合理 |
| QW | 6 | 1.8s | ✅ 已是最低，但 Content Trickle 抵消了优势 |

### 噪音窗口大小（NOISE_STABLE_SECS）

| 平台 | 当前值 | 建议值 | 预期节省 |
|:----:|:------:|:------:|:--------:|
| GM | **300s** | **120s** | 最多 -180s（最坏情况） |
| DB | **180s** | **90s** | 最多 -90s |
| KM | 45s | 45s | 不变（已合理） |
| 其他 | 30s | 30s | 不变（已合理） |

### 优化优先级排序

| 优先级 | 平台 | 改动 | 预期收益 | 风险 |
|:------:|:----:|------|:--------:|:----:|
| **P0** | CD | stable_required 14→8 | detection -1.8s | 极低（常数修改） |
| **P0** | GM | NOISE_STABLE_SECS 300→120 | 最坏情况 -180s | 低 |
| **P0** | DB | NOISE_STABLE_SECS 180→90 | 最坏情况 -90s | 低 |
| **P1** | GPT | stable_required 8→5 | detection -0.9s | 低 |
| **P1** | DS | 三段式自适应（当前为二段） | travel_plan detection →<10s | 中（已验证自适应有效） |
| **P2** | QW | 添加 is_generating() 信号 | Phase 1 加速 | 中（需调研 QW UI 信号） |
| **P2** | GM | Phase 1 240→120s | 最坏情况 -120s | 低 |
| **P2** | KM | 短 prompt 自适应 stable_required 8→4 | 短 prompt detection -1.2s | 中 |

### 总优化空间估算

如果所有 P0 优化落地：

| 平台 | 当前检测开销 (avg) | 优化后预期 | 节省 |
|:----:|:------------------:|:----------:|:----:|
| CD | ~36,000ms → 但主要为 wait_response | detection -1.8s | ~5% |
| GM | ~30,000ms → 但主要为 wait_response | 最坏情况 -180s | 极高（尾延迟） |
| DB | ~23,000ms | 最坏情况 -90s | 高（尾延迟） |
| GPT | ~19,000ms | detection -0.9s | ~5% |

**核心洞察**：NOISE_STABLE_SECS 是"地雷"而非"常态"。正常流程不会触发 300s 噪音窗口，但一旦触发（GM/DB 信号验证失败），直接导致 UAT 超时。优化噪音窗口主要降低**尾延迟风险和 UAT 超时概率**，而非平均检测开销。

---

## 代码位置索引

| 函数/变量 | 文件 | 行号 |
|-----------|------|:----:|
| `wait_for_page_stable_streaming()` | llmchat_final.py | 798 |
| `get_response_length()` 内联函数 | llmchat_final.py | 852-1005 |
| `MIN_NEW_CONTENT = 100` | llmchat_final.py | 1013 |
| `initial_item_counts` 采集 | llmchat_final.py | 1017-1051 |
| Phase 1 超时定义 | llmchat_final.py | 1053-1067 |
| `is_generating()` | llmchat_final.py | 1069-1152 |
| Phase 1 while 循环 | llmchat_final.py | 1154-1241 |
| `_domain_stable` 映射 | llmchat_final.py | 1281-1289 |
| DS 自适应升级 | llmchat_final.py | 1295-1329 |
| `NOISE_STABLE_SECS` | llmchat_final.py | 1302 |
| 稳定检测主循环 | llmchat_final.py | 1309-1456 |
| `PROMPT_LENGTH_TIMEOUT` | uat_playwright_test.py | 45 |
| `PLATFORM_TIMEOUT = 160` | uat_playwright_test.py | 44 |