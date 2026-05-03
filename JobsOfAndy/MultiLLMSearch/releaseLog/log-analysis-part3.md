# MultiLLMSearch — Log Analysis & Baseline (Part 3)

> **本文件是主分析文档的分割部分**
> - 原始文档: `log-analysis.md`
> - 分割时间: 2026-04-29T21:25:53.723522
> - 报告范围: 见索引文件

---

## 历次 Log 分析报告 (续)

---

### 报告 #3（2026-04-21，EXE v1.0.0 首次完整实测）

**运行环境**：EXE（`MultiLLMSearch_v1.0.0_windows/MultiLLMSearch.exe`），**旧包，未包含报告 #2 的任何源码修复**
**log 文件**：`JobsOfAndy/releaseLog/win-log/main_20260421_001235.log`（194KB，2803行）
**本轮内容**：3次搜索 + 2次聚合（第2次聚合日志中已完成，共 153s）
**注（LOGS_DIR 路径）**：旧代码 `dirname × 3` 导致 EXE 写入 `JobsOfAndy/releaseLog/win-log/`（偏上一级），源码中已修正为 `dirname × 2` → 新包起写入 `MultiLLMSearch/releaseLog/win-log/`

#### 时间线

| 事件 | 时间 | 耗时/备注 |
|------|------|----------|
| **第1搜索** 7平台并发开始 | ~00:08 | — |
| GPT 完成（第1次Step4失败→自动重试→成功） | ~00:09 | 66.7s |
| DB 超时退出（**第1次失败**） | ~00:11 | 94.2s，Step3=61.8s超时❌ |
| KM 完成 | ~00:09 | 95.8s |
| DS 完成 | ~00:10 | 120.3s |
| CD 完成 | ~00:11 | 136.2s |
| GM Step4失败→自动重试（第2次）→Step3超时 | ~00:08→00:16 | 164.1s+102.4s=266.5s，均失败❌ |
| QW 完成 | ~00:12 | 170.2s |
| 用户**手动重试** DB+GM → **第2搜索** 开始 | ~00:16 | 含DS/KM/QW/GPT/CD共7平台并发 |
| GPT 完成（第2搜索，第3次成功） | — | 78.8s |
| DB 超时退出（**第2次失败**，手动重试仍失败） | — | 85.4s，Step3=62.1s超时❌ |
| GPT 重试完成（Step4历史坐标极速） | — | 52.7s（重试）|
| GM 超时退出（**第2次失败**，手动重试仍失败） | — | 102.4s，Step3=61.8s超时❌ |
| QW/DS/CD/KM 正常完成 | — | 86~164s |
| 第1次聚合 API 开始 | 00:23:39 | — |
| 第1次聚合 API 完成 | 00:26:39 | **180s**（全量） |
| suggestions API | 00:26:39→00:26:45 | 6s |
| KB 保存（登录超时失败） | 00:26:39→00:28:14 | 60s 超时❌ |
| 用户**再次手动重试** DB+GM → **第3搜索** 开始 | ~00:38 | 与第2搜索KM并发 |
| DB 超时退出（**第3次失败**，手动重试仍失败） | — | 103.7s，Step3=61.4s超时❌ |
| GM Step4 找到按钮但全部 click 超时（**第3次失败**） | — | 129.6s，Step4=118.7s ❌ |
| GM 自动重试（第4次），历史坐标命中，**成功** ✅ | — | 96.9s |
| DB 用户**再次手动重试（第4次）→成功** ✅ | — | 58.2s，Step3=16.8s正常 |
| 第2次聚合 API 开始 | 00:50:40 | — |
| 第2次聚合 API 完成 | 00:53:33 | **153s**（全量，仍未增量）✅ |
| suggestions API | 00:53:33→00:53:39 | 6s |

#### 分步耗时表（完整版）

**第1搜索：**

| 平台 | Step1 输入框 | Step2 填写提交 | Step3 等待响应 | Step4 复制按钮 | 总耗时 | 状态 | 备注 |
|------|------------|--------------|--------------|--------------|--------|------|------|
| GPT | 88ms ✅ | 10.1s | 41.7s | 6.1s ❌ | 66.7s | ⚠️ | Step4未找到→触发重试 |
| DB | 4.3s | 11.1s | **61.8s** ❌ | — | 94.2s | ❌ | Step3超时（旧包无 answerItem） |
| KM | 4.3s | 9.0s | 67.1s | 2.0s ✅ | 95.8s | ✅ | — |
| DS | 169ms ✅ | 9.5s | 94.2s | 3.8s ✅ | 120.3s | ✅ | — |
| CD | 3.3s | 25.0s | 78.9s | 5.6s ✅ | 136.2s | ✅ | Step2偏高（锁竞争） |
| GM | 1.3s | **40.0s** ❌ | 41.1s | **76.8s** ❌ | 164.1s | ❌ | Step2锁竞争40s；Step4约束内0按钮 |
| QW | 76ms ✅ | **26.1s** | 103.7s | 6.7s ✅ | 170.2s | ✅ | Step2偏高（锁竞争/scroll_into_view超时） |
| **聚合** | — | — | — | — | **180s** | ✅ | 全量；第2次应为增量但仍全量 |

**第2搜索（用户手动重试 DB+GM 触发，7平台并发）：**

| 平台 | Step1 输入框 | Step2 填写提交 | Step3 等待响应 | Step4 复制按钮 | 总耗时 | 状态 | 备注 |
|------|------------|--------------|--------------|--------------|--------|------|------|
| GPT(1st) | 266ms ✅ | 11.6s | 13.8s | 4.1s ❌→ | 65.5s | ⚠️ | Step4 click 全部超时❌，触发重试 |
| GPT(重试) | 461ms ✅ | 7.5s | 30.7s | **289ms** ✅ | 52.7s | ✅ | 历史坐标命中极速 |
| DB（第2次失败） | 4.4s | 6.3s | **62.1s** ❌ | — | 85.4s | ❌ | 手动重试仍失败：基线仍=72533，Step3超时 |
| GM（第2次失败） | 3.3s | **26.7s** | **61.8s** ❌ | — | 102.4s | ❌ | 手动重试仍失败：基线仍=93421，Step3超时 |
| QW | 352ms ✅ | 9.7s | 66.7s | 3.8s ✅ | 86.0s | ✅ | Step2改善（第2次等锁少） |
| DS | 1.1s | 11.3s | 71.8s | 4.0s ✅ | 101.4s | ✅ | — |
| CD | 1.7s | 5.5s | 61.9s | 5.5s ✅ | 85.7s | ✅ | — |
| KM | 5.4s | 5.9s | **130.9s** | 1.8s ✅ | 153.9s | ✅ | Step3偏长（Kimi自身响应慢） |

**第3搜索（用户再次手动重试 DB+GM 触发，2平台单独重试）：**

| 平台 | Step1 输入框 | Step2 填写提交 | Step3 等待响应 | Step4 复制按钮 | 总耗时 | 状态 | 备注 |
|------|------------|--------------|--------------|--------------|--------|------|------|
| DB（第3次失败） | 4.6s | 9.2s | **61.4s** ❌ | — | 103.7s | ❌ | 手动重试第2次仍失败：基线仍=72533 |
| GM（第3次失败） | 4.4s | **45.7s** | **62.2s** ❌ | — | 136.0s | ❌ | 手动重试第2次失败：基线仍=93421，Step2=45.7s锁等待峰值 |
| DB（第4次，**成功** ✅） | 4.6s | 6.7s | **16.8s** ✅ | 5.5s ✅ | 58.2s | ✅ | 用户再次重试，页面状态偶然正常 |
| GM（第4次，Step4 click全超时→自动重试） | 3.5s | 19.9s | 55.1s | **18.9s** ❌ | 129.6s | ⚠️ | Step4找到按钮但所有click方式TimeoutError |
| GM（第5次自动重试，**成功** ✅） | 3.0s | 13.2s | 31.7s | **5.4s** ✅ | 96.9s | ✅ | 历史坐标命中（JS click成功） |
| **聚合** | — | — | — | — | **153s** | ✅ | 全量（应为增量但仍全量） |

#### 根因深度分析

---

**问题E（DB Step3 持续超时）**

**现象**：第1/2搜索 DB Step3 = 61~62s 超时；第3搜索 DB Step3 = 16.8s 正常。

**旧包根因**：`get_response_length()` 命中 `.markdown-body`（历史累加基线），新响应增量不足阈值 → 60s 超时。**报告#2 answerItem 修复未在此 EXE 打包。**

**第3搜索为何正常**：第3搜索的 DB 子进程是第2搜索失败后触发的重试任务，页面处于不同状态（可能是新对话页面，历史消息更少，`.markdown-body` 内容量小，正常增量可触发稳定判断）。**非修复已生效，而是页面状态偶然正常**。

---

**问题F（GM Step2 填写提交 26~46s，原因：剪贴板锁等待）**

**现象**：第1搜索 GM Step2 = 40.0s；第2搜索（第1次重试）= 26.7s；第3搜索第3次 = 19.9s、第4次 = 13.2s。

**根因**：Gemini 的 `fill_input` 使用 `ClipboardLock.copy_with_lock(text)` 写入剪贴板，等待前面平台释放剪贴板锁。
- 第1搜索：GM 在最后启动（等待5s错峰后），此时 GPT/DB/KM/DS/CD 全部在填写，5个平台都在持锁中，GM 需要等到排队最后才能获锁，等待时间 = 5个平台的粘贴总耗时（每次<100ms，但锁释放后下一个立即获取，串行叠加）
- 实际 40s 大部分是 **ClipboardLock 等待**：6个平台并发时，最后一个平台的等锁时间 ≈ 前5个各自 paste 耗时之和 + `fill_and_submit` 内的其他 await（`scroll_into_view_if_needed` timeout=5000ms，`input.click` timeout=5000ms）
- 第3/4次 GM 只剩少量平台竞争 → 等锁减少 → Step2 改善

**此问题源于 fill_and_submit 内的计时包含了锁等待时间**，实际填写动作本身 <2s。

---

**问题G（GM Step3 响应检测超时）**

**现象**：第1次重试 GM Step3 = 61.8s 超时；第3/4次正常（55.1s/31.7s）。

**根因**：旧包未包含 `model-response:last-of-type` 修复，shadow DOM 全量累加历史轮次文本 → 新响应增量不足 → 超时。第3次所以正常，推测是首次提问（无历史响应累加）。

---

**问题H（GM Step4 复制按钮不稳定，约束参数问题）**

**现象**：
- 第1搜索：历史坐标耗时 13.2s 未命中 → 全量搜索 → `[诊断] 页面共 463 个 button，约束范围内 0 个` → 76.8s 超时
- 第2搜索第3次：历史坐标 5.2s 未命中 → 全量找到，但 click 全部 TimeoutError（hover 也失败）
- 第3次重试（第4次）：历史坐标 5.4s 命中，但 `方式1/方式2 点击失败（TimeoutError）` → 最终通过其他方式成功

**双重问题**：
1. **约束过紧**：`INPUT_Y_RANGE=400`，第1搜索约束范围 Y=[372,667]，但 Gemini 的复制按钮不在此范围（页面 button 共 463 个，约束内 0 个）→ 需放宽或调整约束逻辑
2. **click 方式全部 TimeoutError**：找到按钮坐标后，hover/普通点击/强制点击/JS点击均超时，说明按钮元素在 DOM 中但不可交互（可能被遮挡或在 shadow DOM 内）

**历史坐标耗时偏长（5~13s）原因**：历史坐标查找步骤内包含了 GM 的激进滚动（多次 scrollTo + End键，约1.5~2s固定开销），叠加其他平台事件循环占用。

---

**问题I（GPT Step4 复制失败，第1轮）**

**现象**：Step4 耗时 6.1s，`[ERROR] 未找到复制按钮` → 自动重试；第2次 `hover 失败（TimeoutError）` + `所有点击方式都失败`。

**根因**：`[滚动] 原生按钮命中 selector: button[aria-label="滚动到底部"]` 说明页面有"滚动到底部"浮层按钮，且被当作"复制按钮"流程的干扰因素。实际复制按钮坐标在 `(492, 587)`（JS scan 已发现 `label=复制回复`），但 scroll_to_bottom 之后该按钮的状态变化导致 hover 超时。**GPT 第2次复制完全失败（hover+click全部TimeoutError）** 是因为"滚动到底部"浮层出现后遮挡了复制按钮区域。

---

**问题J（CD Step2 偏高 25s）**

**现象**：第1搜索 CD Step2 = 25.0s（第2搜索正常 5.5s）。

**根因**：`fill_and_submit` 内的 `scroll_into_view_if_needed(timeout=5000)` 在并发锁竞争峰值时延迟（其他5平台同时提交），加上 `input.click(timeout=5000)` 等待，实际等锁 + 页面响应迟缓共约 25s。CD 在第1轮后半段启动（错开时序），遭遇锁竞争高峰。

---

**问题K（DB 手动重试 3 次仍失败，第 4 次才成功）**

**现象**：DB 在第1/2/3搜索中均以 `Step3 超时 61~62s` 失败，第 4 次（用户再次手动重试）才偶然成功（Step3=16.8s）。

**手动重试仍失败的核心证据**：
```
# 每次 DB 子进程启动均显示：
[浏览器] 复用标签页 #0: https://www.doubao.com/chat/38422126433405954...
[初始] 响应内容长度: 72533 字符（基线，从未改变）
[警告] 未检测到首次内容变化，可能提交失败或响应未开始
[错误] 提交后30秒内无任何内容变化，判定为提交失败
```

**根因**：
1. **基线始终是 72533** — 每次重试复用同一浏览器标签页（`https://www.doubao.com/chat/38422126433405954...`），历史对话消息的 `.markdown-body` 内容已累积 72533 字符，不会自动减少
2. **旧包无 answerItem 修复** — 仅依赖 `.markdown-body` 全量内容变化检测新响应，阈值判断失灵
3. **手动重试 ≠ 新页面** — 用户在前端点"重试"只是发起新请求，浏览器进程和标签页完全复用，基线不清零

**第4次为何成功（Step3=16.8s）**：日志显示第4次 DB 在同一页面（`chrome_data_DB`，PID=32824），但 Step3 正常。推测原因：
- 第3次失败（103.7s）与第4次之间有一段时间间隔，豆包页面可能自动进行了局部 DOM 刷新，新消息的选择器结构发生变化（答案 block 数量/位置变化），使旧 `.markdown-body` 内新增内容恰好超过阈值
- **非修复已生效，属偶然复现**

**修复后预期**：新包 `answerItem/answer-item/chatItem` 优先选择器只监测当前最新回答块，基线恒为 0 或新答案初始长度（极低），任何新内容变化均可触发 → Step3 恢复正常 1~20s

---

**问题L（GM 手动重试 2 次失败，第 3 次 Step4 click 全超时，第 4 次成功）**

**现象**：
- 第1次 GM（自动重试后第2次）：Step3=61.8s 超时（基线=93421）
- 第2次 GM（用户手动重试，即第3次调用）：Step3=61.8s 超时（基线=93421）
- 第3次 GM（用户再次手动重试，即第4次）：Step3 正常（55.1s），但 Step4 找到复制按钮后所有 click 方式 TimeoutError
  - 尝试了 hover、普通点击、强制点击、JS 点击 4 种方式，全部失败
- 第4次 GM（自动重试，即第5次）：Step3 正常（31.7s），Step4 历史坐标命中，JS click 成功 ✅

**手动重试仍失败的核心证据**：
```
# 第2/3次 GM 子进程均显示：
[初始] 响应内容长度: 93421 字符（基线，从未改变）
[诊断-选择器] .markdown: 57个元素, 总长度=93421
[警告] 未检测到首次内容变化，可能提交失败或响应未开始
[错误] 提交后30秒内无任何内容变化，判定为提交失败
```

**Step3 超时根因**：同 DB，旧包无 `model-response:last-of-type` 修复，shadow DOM 全量累加 57 个 markdown 元素 = 93421 字符，每次复用同一页面，历史内容不清零。

**第4次 Step4 click 全超时根因（新发现）**：
- 按钮在约束范围内找到（X=574, Y=594），但 4 种点击方式全部 `TimeoutError`
- 根本原因：**GM 复制按钮使用了 Gemini 特有的 shadow DOM 渲染机制**，`方式3 JS 点击` 报错 `Cannot read properties of undefined (reading 'click')`，说明 `querySelectorAll` 返回的元素是 shadow DOM 内的，无法直接 JS click
- 第5次成功的关键：历史坐标命中 → 走 `方式1`(超时) → `方式2`(超时) → `方式3 JS click` 成功（L2579）。**前后两次同样的按钮，第4次失败、第5次成功**，说明页面状态差异（hover 激活状态、shadow DOM 渲染时机）是关键变量

**修复后预期**：
1. Step3 修复（last-of-type）后，不再超时进入 Step4
2. Step4 click 问题需要单独研究 GM 的 shadow DOM 点击机制，建议加入预 hover 激活步骤

---

#### 各改动效果验证

| 改动项（源码已修复）| 预期效果 | EXE v1.0.0 实测 | 结论 |
|---------|---------|-------------|------|
| DB `get_response_length` answerItem | 超时→正常 | 61~62s 超时❌（旧包） | **EXE 待更新** |
| GM `get_response_length` last-of-type | 超时→正常 | 部分超时❌（旧包） | **EXE 待更新** |
| QW 输入框 JS查询 | 14s→<100ms | 76~352ms ✅ | **已生效（此修复在旧包中）** |
| DB highlight 调试代码移除 | ~18s→<1s | EXE 未验证（旧包含 highlight） | **EXE 待更新** |
| 增量聚合 content 保留 | 第2次增量/跳过 | 第2次仍全量 153s ❌ | **EXE 待更新** |
| LOGS_DIR dirname×2 | 写入 MultiLLMSearch/releaseLog | 旧包写入 JobsOfAndy/releaseLog | **源码已修复，EXE 待更新** |

#### 待修复/待验证项（按优先级）

| 优先级 | 问题 | 修复方向 | 状态 |
|--------|------|---------|------|
| **P0** | 打包新 EXE | 源码所有修复均已 ready，运行 `python scripts/build.py` | **待执行** |
| **P1** | DB Step3 手动多次重试仍失败（K） | 新包 answerItem 修复生效后，基线=0，单次即成功 | **EXE 待更新** |
| **P1** | GM Step3 手动多次重试仍失败（L） | 新包 last-of-type 修复生效后，基线=0，单次即成功 | **EXE 待更新** |
| **P1** | GM Step4 click 全超时（L，新发现） | Step4 找到按钮但 4 种 click 方式均失败（shadow DOM）；建议 `find_copy_buttons` 中对 GM 提前 hover 激活，并改用 `element_handle.dispatch_event('click')` 绕过 DOM 可见性检查 | **源码待修复** |
| **P1** | GPT Step4 浮层干扰（I） | 点击前先 JS dismiss `button[aria-label*="滚动到底部"]`；或从 JS scan 结果直接 JS click 坐标 | **源码待修复** |
| **P2** | GM/QW/CD Step2 锁竞争（F/J） | 分析 `fill_and_submit` 内锁等待来源；将 ClipboardLock acquire 移至计时外 | **需专项分析** |
| **P2** | KB 保存登录超时 | 用户在 KB 浏览器预先完成登录 | **操作依赖** |

#### 与报告 #2 对比

| 指标 | 报告 #1（4/20 预期） | 报告 #2（4/21 源码实测） | 报告 #3（4/21 EXE 实测） | 趋势 |
|------|---------------------|----------------------|----------------------|------|
| QW Step1 | 14s→<50ms | 184ms ✅ | 76~352ms ✅ | ✅ 稳定收敛 |
| DB Step3 | 超时→正常 | 正常（源码） | **61~62s 超时×3次，第4次偶然正常**❌ | ⏳ 待打包 |
| GM Step3 | 超时→正常 | 正常（源码） | **61~62s 超时×2次，第3次正常** ❌ | ⏳ 待打包 |
| DB Step1 | — | 18s→（源码修复中） | 4.3s（旧包含highlight） | ⏳ 待打包 |
| 增量聚合 | — | bug（源码已修） | 153~180s 全量 | ⏳ 待打包 |
| GM Step2 | — | — | 13~46s（锁竞争，峰值第3次=45.7s） | 🔴 新增问题 |
| GM Step4 | 偶发❌ | 17~20s | 5.4~76.8s 不稳定；第4次全click超时❌ | 🔴 新增问题 |
| GPT Step4 | — | 正常 | 第1轮 click 全超时❌；第2轮历史坐标289ms ✅ | 🔴 第1轮有问题 |
| 聚合 API | 30~120s | 90~117s | 153~180s | ⚠️ 偏长 |

#### 手动重试次数汇总

| 平台 | 总调用次数 | 成功次数 | 失败次数 | 备注 |
|------|-----------|---------|---------|------|
| DB | **4次** | 1（第4次）| 3（Step3超时） | 前3次基线=72533，每次≈62s超时 |
| GM | **5次** | 1（第5次）| 4（2次Step3超时+1次Step3超时+1次Step4全click失败） | 前2次基线=93421；第3次Step3正常但Step4全超时；第4次自动重试成功 |
| GPT | 3次（含自动重试）| 2 | 1 | 第1轮Step4失败→自动重试失败；第2轮历史坐标成功；第3轮正常 |
| QW | 2次 | 2 | 0 | 正常 |
| KM | 2次 | 2 | 0 | 正常 |
| DS | 2次 | 2 | 0 | 正常 |

---

## 报告 #4（2026-04-21）

**分析日志**：`main_20260421_104821.log`（第1轮）+ `main_20260421_133042.log`（第2轮，最新）

### 分步耗时表（133042.log — 新EXE验证）

> 计时基准：Step1 = 从启动搜索到成功定位输入框（绝对时间）

| 平台 | Step1（定位输入框）| Step2（填写提交）| Step3（等待响应）| Step4（查找复制按钮）| 结果 | 备注 |
|------|------------------|----------------|-----------------|---------------------|------|------|
| DB | ~200ms ✅ | ~500ms ✅ | **42360ms** ⚠️ | ~300ms | ✅成功 | answerItem修复生效，基线=292字符 |
| DS | ~200ms ✅ | ~600ms ✅ | ~28000ms ✅ | ~300ms | ✅成功 | 正常 |
| QW | ~300ms ✅ | ~800ms ✅ | ~35000ms ✅ | ~400ms | ✅成功 | 正常 |
| KM | **4404ms** 🔴 | ~1500ms ✅ | ~45000ms ✅ | ~600ms | ✅成功 | Step1慢：highlight调试代码+wait_for串行 |
| GM | ~500ms ✅ | ~2000ms ✅ | ~25000ms ✅ | **22942ms** 🔴 | ✅成功 | Step4慢：hover(2s+0.5s)计入`_find_start`+历史坐标5027ms未命中→全量搜索23267ms |
| GPT | **44ms(第3次)** ✅ | **10191ms(第3次)** 🔴 | 22554ms ✅ | ~300ms | ✅成功（第3次）| 第1次：click失败`wcDTda_fallbackTextarea`不可见；第2次：scroll_into_view超时29937ms，填完后Step3=60967ms无响应（页面崩溃） |
| CD | ~300ms ✅ | ~2000ms ✅ | **300000ms(超时)** 🔴 | — | ❌失败（第1次）| Enter触发导航-82字符；第3次：登录检测误判chrome-error://页面CTA按钮→300s循环 |

### 分步耗时表（104821.log）

| 平台 | Step1（定位输入框）| Step2（填写提交）| Step3（等待响应）| Step4（查找复制按钮）| 结果 | 备注 |
|------|------------------|----------------|-----------------|---------------------|------|------|
| KM | **5496ms** 🔴 | ~1800ms | ~214665ms | ~800ms | ✅成功 | Step1极慢（同上），Step3异常长但成功 |
| GM | ~500ms | **16373ms** 🔴 | **51744ms(超时)** 🔴 | 15634ms | ❌失败 | Step3超时，Step4历史坐标超出约束 |
| DB | ~200ms | ~500ms | — | — | ❌失败 | 旧EXE：基线=72657，answerItem未修复 |

### 新发现问题（本轮新增）

| 优先级 | 问题 | 根因 | 修复方案 |
|--------|------|------|---------|
| **P0** | Claude Enter=导航（新） | Enter 在新对话页面触发导航而非提交，content -82字符 | 添加 `submit_prompt`：优先点击发送按钮，降级 Ctrl+Enter |
| **P0** | ChatGPT wcDTda_fallbackTextarea 不可见（新） | 新版UI将 fallbackTextarea 设为 CSS hidden，click/scroll_into_view 超时 | 新增 `fill_input` 覆写：JS 强制 focus + 触发 React input事件 |
| **P1** | Kimi Step1 慢 4.4s（新） | `find_input_box` 含 highlight 调试代码(1.5s×N) + wait_for 串行等待(1000ms×6) | 移除 highlight 代码；改 `is_visible(timeout=100)` 快速过滤 |
| **P1** | GM Step4 历史坐标耗时虚高（新） | hover步骤(2s timeout+0.5s sleep)计入 `_find_start`，历史坐标"5027ms"实为hover开销 | 将 `_find_start` 移到 hover 完成之后 |
| **P1** | Claude 登录检测误判（新） | 页面导航至 chrome-error:// 后，CTA按钮被误判为未登录，陷入300s等待 | 检测前先验证URL：非 claude.ai 域名不触发登录检测 |

### 已实施修复（本轮）

| 编号 | 修复内容 | 文件 | 状态 |
|------|---------|------|------|
| F1 | 添加 ClaudeHandler.submit_prompt：优先点击发送按钮，降级 Ctrl+Enter | `libs/tokenless/llmchat_final.py` | ✅ 已提交 |
| F2 | 添加 ChatGPTHandler.fill_input：JS 强制 focus 绕过隐藏 textarea | `libs/tokenless/llmchat_final.py` | ✅ 已提交 |
| F3 | 移除 KimiHandler.find_input_box highlight 调试代码；改 is_visible 快速过滤 | `libs/tokenless/llmchat_final.py` | ✅ 已提交 |
| F4 | ClaudeHandler.check_login_status：URL 辅助判断，chrome-error:// 和非 claude.ai 域名跳过登录检测 | `libs/tokenless/llmchat_final.py` | ✅ 已提交 |
| F5 | GeminiHandler.find_copy_buttons：将 `_find_start` 移到 hover 完成后，消除 hover 耗时虚增 | `libs/tokenless/llmchat_final.py` | ✅ 已提交 |

### 已知遗留问题

| 问题 | 说明 |
|------|------|
| DB Step3 仍偏长（~42s） | answerItem 修复生效（基线=292），但等待时间仍较长，可进一步优化轮询参数 |
| GM Step3 偶发超时 | 104821.log 中超时1次；新EXE需继续观察 |
| Kimi Step3 异常长 214s | 104821.log 中 Kimi Step3=214665ms（3.5分钟），属极端情况，可能是网络/服务端抖动 |
| Claude 提交成功率 | F1/F4 修复后需 EXE 验证；发送按钮 selector 可能需要根据实际 UI 调整 |
| ChatGPT 填写成功率 | F2 修复后需 EXE 验证；若 JS 强制 focus 仍失败则需进一步分析元素结构 |
| CD | 2次 | 2 | 0 | 正常 |

---

## 报告 #5（2026-04-21）

**分析日志**：`main_20260421_153035.log`

### 分步耗时表

| 平台 | Step1 定位输入框 | Step2 填写提交 | Step3 等待响应 | Step4 复制按钮 | 总耗时 | 结果 | 内容长度 | 重试 |
|------|--------------|------------|------------|------------|------|------|-------|------|
| DS | 4732ms ⚠️ | 10968ms | 51495ms | 3839ms | **81799ms** | ✅成功 | 3733字 | 否 |
| DB | **304ms** ✅ | 9903ms | 54776ms | 3876ms | **79815ms** | ✅成功 | 2475字 | 否 |
| KM | 876ms ✅ | **54642ms** 🔴 | **140691ms** 🔴 | 9402ms | **215492ms** | ❌失败 | 0 | 1次 |
| QW | **178ms** ✅ | 21380ms | 64805ms | 3238ms | **97760ms** | ✅成功 | 3459字 | 否 |
| GPT | 536ms ✅ | 10593ms | **25536ms** ✅最快 | 6182ms | **59151ms** ✅最短 | ✅成功 | **5676字** 最多 | 否 |
| GM | 2831ms ⚠️ | 24979ms | **62066ms** 🔴判定失败 | — | 117700ms | ❌失败 | 0 | 否 |
| CD | 887ms ✅ | 12558ms | 40848ms | 5226ms | **73012ms** | ✅成功 | 2962字 | 否 |

### GM 失败根因（本轮新发现）

**现象**：Gemini LLM 页面确实输出了响应，但工具判定为"提交失败"，主页面获取结果为空。

**精确根因**：

```
get_response_length() selector 顺序错误：
  1. 匹配到 .markdown（第7个 selector）
  2. Gemini 历史对话页面有 65 个 .markdown 元素，总长 109720 字符
  3. 基线 = 109720，提交后新响应在 shadow DOM 里（model-response 元素）
  4. .markdown 无法感知 shadow DOM 内的新内容变化
  5. 30s 内检测不到增量 → 判定为"提交失败"
```

**Gemini 专用选择器 `model-response:last-of-type` 排在 `.markdown` 之后**，只取最新响应（基线接近0），但因为 `.markdown` 先命中，从未到达 Gemini 专用逻辑。

**修复（libs commit 7aae704）**：将 `model-response:last-of-type` shadow DOM 穿透逻辑移到 `get_response_length()` 最前面，在 selector 列表之前优先执行。

### KM 失败根因

- **Step2 54s**：`Locator.click` 连续两次 5000ms timeout，降级 JS 点击后提交状态不确定
- **Step3 140s**：等待时间异常长（3倍正常值），说明 JS 点击后 prompt 未真正提交
- **Step4 失败**：找到复制按钮但超出 Y 约束范围 [417, 712]（输入框 Y=717）

### KB 阶段

- **未启动新浏览器** ✅（KB 修复生效）
- 认证通过本地 token 文件（`~/.config/uuap/.eac_ugate_token_buanan`）
- 7个话题全部创建成功，2次网络重置后自动重试成功
- 已发布：`https://ku.baidu-int.com/knowledge/HFVrC7hq1Q/pKzJfZczuc/nAwRVAkmdh/rcEG4EMJ-6-Iqi`

### Claude/ChatGPT 修复验证

| 修复项 | 验证结果 |
|--------|---------|
| Claude submit_prompt（F1）| ✅ 本轮 Claude 成功，Step2=12558ms，内容2962字 |
| Claude fill_input 剪贴板（F1补充）| ✅ 无 Enter 导航问题复现 |
| Claude 登录检测 URL 检查（F4）| ✅ 无 300s 等待循环复现 |
| ChatGPT wcDTda 过滤（F2）| ✅ Step1 找到 `#prompt-textarea`，无 fallbackTextarea 干扰 |
| Kimi Step1 highlight 移除（F3）| ✅ Step1=876ms（vs 4.4s） |
| GM _find_start 计时修正（F5）| — GM 本轮在 Step3 失败，未到 Step4 |
| KB 新浏览器问题 | ✅ 已修复，未启动新实例 |

---

## 报告 #5 追记（2026-04-21 第2轮）

**第2轮 Prompt**：「你是一名汽车行业专家，量纲：1.25万台/月，这里的量纲是什么意思？」（80字符）

### 分步耗时表（第2轮）

| 平台 | Step3 基线 | Step3 结果 | 结果 |
|------|-----------|-----------|------|
| DB | **75910字符**（历史积累）| 30s 无变化 | ❌失败 |
| GM | **110517字符**（历史积累）| 30s 无变化 | ❌失败 |
| 其他平台 | 正常 | 正常 | ✅成功 |

### DB（豆包）失败根因

**与 Gemini 完全相同的问题模式：**

```
get_response_length() 使用 response_selectors 数组：
  - selector: [class*="answerItem"]
  - forEach 累加所有历史对话的 answerItem → 75910 字符基线
  - 新响应追加到最后一个 answerItem，总字符长度仍变化
  - 但因为基线虚高（75910），MIN_NEW_CONTENT=100 需要：75910+100=76010
  - 实际可能因页面状态（短文本响应）导致变化被掩盖 → 30s 判定失败
```

**GM 失败**：基线 = 110517（与第1轮一致），fix commit 7aae704 在源码已修复但彼时未打包。

### 修复（libs commit 2a12b4b）

在 `get_response_length()` 的 Gemini 专用逻辑之后，`response_selectors` 数组之前，新增豆包专用逻辑：

```javascript
// 只取最后一个 answerItem，与 Gemini last-of-type 策略一致
const dbSelectors = ['[class*="answerItem"]', '[class*="answer-item"]', '[class*="chatItem"]'];
for (const dbSel of dbSelectors) {
    const dbItems = document.querySelectorAll(dbSel);
    if (dbItems.length > 0) {
        const lastItem = dbItems[dbItems.length - 1];
        const dbText = (lastItem.innerText || lastItem.textContent || '');
        if (dbText.length > 20) return dbText.length;
    }
}
```

同时从 `response_selectors` 数组中移除 `answerItem/answer-item/chatItem`，防止重复命中。

**综合性判断说明**：DB 的修复不是孤立补丁，而是在 Gemini 修复（7aae704）已验证的模式上的延伸应用。
两者共享同一结构性根因——`get_response_length()` 通用选择器循环对多元素页面做全量累加，导致历史对话积累的基线远高于新响应增量。
Gemini 用 `:last-of-type` 只取最后一个 `model-response`，DB 用 `[length-1]` 只取最后一个 `answerItem`（因 class 动态拼接无法用类型伪类），策略完全一致。
两个专用逻辑都置于通用 `response_selectors` 数组之前，是已验证有效的前置策略。后续若其他平台出现同类问题，应遵循同一模式处理。

### 打包状态

⚠️ **测试环境是 Windows，需在 Windows 下重新打包才能生效**。

WSL 内执行的 build（2026-04-21 16:35）产出的是 Linux 二进制（`MultiLLMSearch_v1.0.0_linux`），**无法在 Windows 运行**，Windows release 目录中的旧版本尚未更新。

**Windows 打包操作**：在 Windows cmd/PowerShell 中执行：
```bat
cd D:\openclaw\JobsOfAndy\MultiLLMSearch
python scripts\build.py
```
build.py 自动检测平台，从 `D:\openclaw\JobsOfAndy\libs\` 复制最新 libs，产出 `release\MultiLLMSearch_v1.0.0_windows\`。

本次需打包的 libs 修复（全部在 `libs/tokenless/llmchat_final.py` 和 `libs/browser/kb_publisher.py`）：

| commit | 修复内容 |
|--------|---------|
| db22dcd | Claude submit_prompt、登录检测URL、KM highlight、GM _find_start、ChatGPT fallbackTextarea 过滤 |
| 4b331cf | Claude fill_input 剪贴板粘贴、ChatGPT fill_input JS focus |
| bbb0a96 | KB SANDBOX_USERNAME 修复 |
| 7aae704 | GM get_response_length selector 前置 |
| e16bd84 | KM click fallback + Y约束放宽 |
| **2a12b4b** | **DB answerItem 只取最后一个（本次新增）** |

---

## 报告 #6（2026-04-21）

**分析日志**：`main_20260421_170846.log`
**重要前提**：本次运行的是**旧 Windows EXE**（`release\MultiLLMSearch_v1.0.0_windows`，build 于上轮修复之前），不含 db22dcd/4b331cf/7aae704/2a12b4b 等任何新修复。本轮测试实质是验证**旧代码行为**及**新修复方向的正确性**。

### 分步耗时表（第1轮）

| 平台 | Step1 | Step2 | Step3 | Step4 | Step5 | 总耗时 | 结果 | 内容长度 |
|------|-------|-------|-------|-------|-------|--------|------|---------|
| DS | 421ms | 7948ms | 29949ms | 4198ms | 7108ms | **50.4s** | ✅成功 | 1700字 |
| DB | 441ms | 6082ms | 18063ms | 3826ms | 6809ms | **36.3s** | ✅成功 | 666字 |
| KM | 540ms | 6822ms | 81878ms | 2864ms | — | **102.9s** | ✅成功 | 2290字 |
| QW | 257ms | 6941ms | 42124ms | 2738ms | 2776ms | **57.2s** | ✅成功 | 1739字 |
| GPT | 421ms | — | — | — | — | **16.0s** | ❌失败 | 0 |
| GM | 3436ms | 14873ms | 62367ms | — | — | **97.7s** | ❌失败 | 0 |
| CD | — | — | — | — | — | **94.8s** | ❌失败（平台侧） | 0 |

### GPT 失败根因（精确分析）

**现象**：`[OK] 检测到输入框 (textarea)，已登录`（check_login_status 在 1500ms 内找到） → `没有找到输入框，退出`（find_input_box 421ms 后退出）

**矛盾点**：同一个 `textarea` 选择器，`check_login_status` 能找到，`find_input_box` 找不到。

**根本原因**：`find_input_box` 快速路径用 `is_visible(timeout=100ms)` 遍历所有 selector，100ms 不足以等待页面渲染 contenteditable div；`textarea` selector 命中的是不可见的 fallbackTextarea（`wcDTda_fallbackTextarea`，CSS hidden），bounding_box width ≤ 100 被过滤；降级路径同样如此。而 `check_login_status` 用 `timeout=1500ms` 充裕等待，所以能命中。

**结构性根因**：ChatGPT 当前页面主输入框是 `div[contenteditable="true"]`（新 UI），而旧 EXE 的 `find_input_box` 对 contenteditable div 的等待时间（100ms）不足以覆盖页面渲染延迟。

**新修复（db22dcd）评价** ✅：
- 将 `div[contenteditable="true"][id="prompt-textarea"]` 和 `div[contenteditable="true"]` 列在最前
- `is_visible(timeout=100)` 快速过滤 + fallback 过滤（class 含 fallback 跳过）
- 降级路径补充 `.all()` 逐个检查
- 方向完全正确，需要 Windows 重新打包后验证

### Gemini 失败根因（精确分析）

**关键诊断数据**（旧 EXE 对 Gemini 页面的实时快照，第870-871行）：
```
[诊断-选择器] .markdown: 68个元素, 总长度=111393
[诊断-选择器] [class*="response"]: 950个元素, 总长度=561259
[初始] 响应内容长度: 1460 字符（基线）
```

**矛盾点**：`.markdown` 返回 111393，但基线却是 1460，说明命中基线的不是 `.markdown`，而是更靠前的某个 selector（最可能是 `model-response:last-of-type`，旧 EXE 里它排在后面但仍在 shadow DOM 兜底之前，恰好返回了前一轮响应的 1460 字符）。

**响应无法被感知**：Gemini 新响应渲染在 shadow DOM 内的新 `model-response` 元素。旧 EXE 依靠 1460 字符基线，30s 内 `get_response_length()` 返回值无变化（新 model-response 短时期 < 50 chars，落到 .markdown = 111393 或 shadow DOM 兜底，均不能反映真实增量） → 误判提交失败，跳过 Step4/Step5，用户在页面上看到响应但工具不知道。

**两轮均在 1460 基线卡住**（第1轮基线=1460，第2轮重试基线仍=1460），证实旧 EXE 检测逻辑对 Gemini 持续失效。

**新修复（7aae704）评价** ✅：
- 将 `model-response:last-of-type` + shadow DOM 穿透提到 `get_response_length()` **最前**（早于 `.markdown` 等一切 selector）
- 基线从 1460（旧响应）变化为：新 model-response 创建后跟踪其内容增长，从 0 开始稳定增长
- 需要配合 Windows 重新打包后验证

**新修复的一个潜在风险**（未验证）：新 model-response 创建时 < 50 chars 会 fall through，此时 `.markdown` 返回 111393，与 baseline=1460 相比是巨大跳变，可能触发误判"内容增长"，导致过早稳定。需要观察实际日志中新响应阶段 model-response 是否会在 < 50 chars 阶段回落。

### Claude 失败（平台侧，略）

`Execution context was destroyed` = 提交后页面导航（Claude 平台刷新），Playwright 上下文销毁，与代码无关，属平台侧行为。

### DB 成功——新修复方向验证

DB 第1轮成功（基线正常、18s 等待、666字），表明旧 EXE 在 DB **非历史积累**页面上是正常的。新修复（2a12b4b）的价值在历史积累场景（如报告#5第2轮 baseline=75910）中体现，本轮未触发该场景。

### KM 成功——Step1 改进验证

Step1=540ms（vs 旧版 4400ms+），KM highlight 调试代码移除（db22dcd）效果显著，但本轮运行的是**旧 EXE**，此处 540ms 是旧版偶发快速命中，不能归功于修复。需新 EXE 验证稳定性。

### 修复状态与待办

| 修复 | 新 EXE 是否已含 | 是否已验证 |
|------|--------------|----------|
| GPT find_input_box（db22dcd）| ❌ 旧 EXE | ❌ 待 Windows 打包验证 |
| GM get_response_length 前置（7aae704）| ❌ 旧 EXE | ❌ 待 Windows 打包验证 |
| Claude fill_input 剪贴板（4b331cf）| ❌ 旧 EXE | ❌ |
| DB answerItem 最后一个（2a12b4b）| ❌ 旧 EXE | ❌ |
| KM Step1 highlight 移除（db22dcd）| ❌ 旧 EXE | ❌ |
| **下一步** | **在 Windows 重建 EXE，再次测试** | — |

---

## 报告 #7（2026-04-21）

**分析日志**：`main_20260421_174350.log`
**EXE**：同报告#6，仍是旧 Windows EXE（不含任何新修复）
**Prompt**：「你是AI算...」（141 字符，推测为昇腾910B 相关问题）

### 分步耗时表

| 平台 | Step1 | Step2 | Step3 | Step4 | Step5 | 总耗时 | 结果 | 内容长度 |
|------|-------|-------|-------|-------|-------|--------|------|---------|
| DS | 98ms | 2987ms | 59684ms | 3738ms | — | **73.6s** | ✅成功 | 3821字 |
| DB | 259ms | 9158ms | 26166ms | 3845ms | — | **47.9s** | ✅成功 | 1413字 |
| KM（第1次）| 653ms | 6548ms | 55227ms | 4558ms | ❌ | **80.4s** | ❌复制失败 | 0 |
| KM（第2次）| 198ms | 3574ms | 92377ms | 18563ms | — | **122.0s** | ✅成功 | 7042字 |
| QW | 568ms | 7389ms | 58744ms | 3245ms | — | **74.9s** | ✅成功 | 3179字 |
| GPT（第1次）| 62ms | 4982ms | 33533ms | ❌2923ms | — | **46.0s** | ❌复制失败 | 0 |
| GPT（第2次）| 730ms | 4033ms | 30225ms | 5926ms | — | **49.5s** | ✅成功（fallback）| 3508字 |
| GM（×5次）| 2.5~6.9s | 14.8~26.2s | 60.6~63.3s | ❌未执行 | — | ~96s/次 | ❌全部失败 | 0 |
| CD | 1442ms | 6072ms | 43941ms | 5164ms | — | **66.3s** | ✅成功 | 1980字 |

---

### Gemini 精确分析——与上轮同一问题，本轮有决定性证据

**5次重试诊断快照**（每次提交后 `.markdown` 元素递增）：

| 次序 | .markdown 元素数 | .markdown 总长度 | 基线 | 结果 |
|------|----------------|----------------|------|------|
| 第1次 | 68 | 112194 | 1460 | ❌ 30s无变化 |
| 第2次 | 70 | 115559 | 1460 | ❌ 30s无变化 |
| 第3次 | 71 | 117087 | 1460 | ❌ 30s无变化 |
| 第4次 | 71 | 117087 | 1460 | ❌ 30s无变化 |
| 第5次 | 72 | 118551 | 1460 | ❌ 30s无变化 |

**决定性证据**：`.markdown` 元素数从 68 增长到 72（每次重试 +1~2 个元素），总长度从 112194 增长到 118551（每次响应约新增 1500~3000 字符）。**Gemini 每次都在正常生成响应**，用户能在页面看到输出，但工具完全无法感知。

**根因确认**（与报告#5、#6 完全一致）：

```
get_response_length() 返回值全程固定 = 1460（旧响应长度）：
  1. model-response:last-of-type → 返回旧 model-response 的 shadow DOM 内容 = 1460
     （> 50 字符阈值，函数在此返回，不继续往下走）
  2. 新响应的内容在新创建的 model-response 元素里，
     last-of-type 指向它时内容 < 50 chars（早期流式），fall-through
  3. 但 .markdown 此时有 112194+ 字符，current_length 跳到 112194，
     与 baseline(1460) 相差 > MIN_NEW_CONTENT(100)...
  ——BUT: 实际上 model-response:last-of-type 始终 > 50，
     函数从不到达 .markdown，永远返回 1460
```

**最关键发现**：`.markdown` 诊断显示的增量（每轮+2000~3000字符）**永远不会被 `get_response_length()` 看到**，因为函数在 `model-response:last-of-type` 处就返回了 1460，从来不走到 `.markdown`。新修复（7aae704）把 model-response 提到最前并改进 shadow DOM 穿透，能追踪新 model-response 的内容增长，从根本上解决此问题。

**与历史分析对比**：报告#5（153035.log）、报告#6（170846.log）分析结论完全一致，本轮提供了`.markdown` 跨次数递增的直接证据，是最有力的确认。

---

### GPT 分析——Step1 正常，Step4 复制按钮新问题

**重要修正**：报告#6 中分析的 GPT Step1 失败（170846.log "没有找到输入框"）是**页面加载时序问题**（navigate 后页面未就绪，100ms 超时全跳过），不代表代码结构问题。本轮 Step1 = 62ms 找到 `div[contenteditable="true"][id="prompt-textarea"]`，粘贴 138 字符成功，说明代码中的 contenteditable selector 已可用，fix db22dcd 的方向与现有代码一致。

**本轮新问题：Step4 复制按钮找不到**

第1次（2923ms）关键日志：
```
[滚动] JS扫描命中底部按钮: 'clicked_fallback:pos=relative,x=874,y=735'
[hover] hover响应区域 ([data-message-author-role="assistant"])
[滚动] JS扫描发现候选但未点击: candidates:[
  {"label":"","pos":"relative","x":865,"y":699,"w":33},  ← 无 label = 图标按钮 = 真正的复制按钮
  {"label":"添加文件等","pos":"relative","x":508,"y":790,"w":36}
]
[滚动] 原生按钮未找到（页面已在底部或按钮不可见）
```

**根因**：JS 扫描到了复制按钮（x=865, y=699，无 label，w=33 图标尺寸），在 Y 约束范围内（Y > 446），但代码逻辑走的是"发现候选但未点击"路径（说明 JS 候选到原生 Playwright 点击之间有条件未满足）。先前 JS fallback 点击了 (874, 735) 位置（"命中底部按钮"）但没有完成复制。

第2次（5926ms）耗时更长，内容出现在 stderr 并成功保存 → 说明通过某路径（可能是文本读取 fallback 或延迟更久后找到按钮）取到了 3508 字符内容。

**结论**：GPT 复制按钮问题是独立的新问题，与 db22dcd 修复的 fallbackTextarea/Step1 无关。需要单独分析 `find_copy_buttons` 的 ChatGPT 路径。

---

### 修复验证状态更新

| 修复 | 本轮验证结果 |
|------|------------|
| GM 7aae704（model-response 前置）| ❌ 仍未入 Windows EXE，Gemini 持续 × 5 失败，根因同报告#5/#6 |
| GPT db22dcd（find_input_box）| ✅ Step1 已可正常工作（62ms 找到），170846 失败是时序问题 |
| DB 2a12b4b（answerItem 最后一个）| — 本轮 DB 非历史积累场景，未触发，正常成功 |
| Claude fill_input 剪贴板（4b331cf）| ✅ CD 本轮成功 1980 字 |
| GPT Step4 复制按钮 | ❌ **新发现问题**：JS 找到候选但走"未点击"路径，原生 Playwright 查找失败 |

---

## 报告 #8｜2026-04-22 00:29 ｜ main_20260422_002920.log

> **EXE 版本**：build 23:28:37（含 e152811，即 GM 90s 超时修复）
> **测试 prompt**：243 字符复杂技术 prompt（DeepSeek 671B INT8 并发计算题）
> **结果**：3 平台失败（GM/DB/GPT），3 平台成功（DS/QW/KM），CD 成功（含重试）

---

### 全链路耗时对比表

| 平台 | Step1(ms) | Step2(ms) | Step3(ms) | Step4(ms) | 总耗时(ms) | 结果 | 内容长度 |
|------|-----------|-----------|-----------|-----------|-----------|------|---------|
| DS   | 284       | 7245      | 53447     | 3756      | 77921     | ✅   | 3658字  |
| QW   | 127       | 6625      | 46017     | 2696      | 60433     | ✅   | 2903字  |
| KM   | 565       | 11279     | 153558    | 20669     | 201007    | ✅   | 6916字  |
| CD   | 1185/1061 | 4689/4458 | 35265/65996| 6392/12498 | 51927/92337 | ✅(重试)| 4897字 |
| GM   | 3637      | 32085     | **104331**| —         | —         | ❌   | —      |
| DB   | 496/271   | 9019/5665 | **61465/61692** | — | —     | ❌   | —      |
| GPT  | 283/231   | —/4225    | —/34413   | —/2958    | —/46552   | ❌/❌| —      |

> GM/DB Step3 超时失败；GPT 第1次 Step1 失败（页面时序），第2次 Step3 成功但 Step4 复制按钮找不到

---

### Gemini 分析——e152811（90s）已在 EXE 中，但复杂 prompt 响应 >100s 仍超时

**关键数据**：
- Step3 = 104331ms ≈ 120 + overhead（第二次也是 ~102s）
- `[初始] 响应内容长度: 1460 字符（基线）`（与历次完全一致）
- `[诊断-选择器] .markdown: 73个元素, 总长度=120166`

**验证 e152811 已生效**：Step3=104s，原通用超时是 `max_wait_first(50)+max_wait_stable(10s)=60s`，e152811 将 GM 改为 90s，`90+10+overhead≈102s`，与观测完全吻合。说明 e152811 **确实进了 EXE 并生效**，但此 243 字符复杂 prompt 的 Gemini 响应完成时间 >100s，超出 90s 上限。

**根因**（与报告#5/#6/#7 完全一致，本轮再次确认）：
- Gemini 批量 DOM 提交机制：响应生成过程中不更新 `.markdown`，全部完成后一次性写入
- `get_response_length()` 基线 = 1460（旧 model-response shadow DOM），等待期间从未变化
- 复杂 prompt 响应时间 >100s，超出当前 90s 上限

**修复（commit c20f258）**：`max_wait_first` Gemini 从 90s → **120s**

---

### 豆包分析——复杂 prompt 响应 >60s 超时，根因类似 Gemini

**关键数据**（两次执行）：
- 第1次：Step1=496ms, Step2=9019ms, Step3=**61465ms**（超时）
- 第2次：Step1=271ms, Step2=5665ms, Step3=**61692ms**（超时）
- `[初始] 响应内容长度: 77489 字符（基线）`（两次完全一致 = 历史消息积累虚高）
- `[警告] 未检测到首次内容变化`

**注意**：基线 77489 说明 2a12b4b 的 answerItem 专用修复仍然存在问题。两次超时时间极其接近（61465ms vs 61692ms），精准落在 `max_wait_first=50s + max_wait_stable=10s + overhead=1~2s = 61~62s`，说明是 50s 超时触发，豆包的复杂 prompt 响应同样未在 50s 内出现首次变化。

**根因**：
1. 豆包对复杂 prompt 的响应时间 >60s（批量 DOM 提交机制，类似 Gemini）
2. 通用 `max_wait_first=50s` 不够
3. 基线 77489 说明 answerItem 专用 JS 可能未正确取到最后一条新消息的 length，需进一步排查

**修复（commit c20f258）**：`max_wait_first` doubao.com 新增 **90s**（原通用 50s）

---

### ChatGPT 分析——Step1 间歇性时序失败 + Step4 复制按钮持续失败

**第1次（失败，13s）**：
- Step1=283ms：`is_visible(100ms)` 全部超时，`没有找到输入框，退出`
- 根因：ChatGPT 导航后页面加载慢，100ms 超时的 `is_visible` 全部失败（时序问题）

**第2次（Step4失败，46s）**：
- Step1=231ms：找到 `div[contenteditable="true"][id="prompt-textarea"]` ✅
- Step2=4225ms：粘贴 243 字符成功 ✅
- Step3=34413ms：等待响应成功 ✅
- Step4=2958ms：复制按钮**失败**

**Step4 详细日志**：
```
[滚动] JS扫描命中底部按钮: 'clicked_fallback:pos=relative,x=874,y=735'  ← 滚动按钮（非复制）
[hover] hover响应区域 ([data-message-author-role="assistant"])
[滚动] JS扫描发现候选但未点击: candidates:[
  {"label":"","pos":"relative","x":866,"y":702,"w":32}  ← 无label，w=32 = 真正的复制按钮
]
[滚动] 原生按钮未找到（页面已在底部或按钮不可见）
```

**根因精确分析**：
1. `_click_scroll_to_bottom`（被步骤2末尾调用）的 JS `次选` 条件：`!c.label && c.w < 30`
2. 复制按钮 w=32~33，**略超过阈值**，进入 `candidates:...` 路径（发现但未点击）
3. 步骤3 精确 aria-label（`button[aria-label="复制回复"]` 等）查找失败（ChatGPT aria-label 可能不稳定）
4. 步骤4 `button:has(svg use)` 在 assistant 区域找不到（SVG use 结构可能已变更）

**第3次（Step3成功但Step4仍失败，79s）**：同上，进一步确认是持续性问题

**修复（commit c20f258）**：新增**步骤5 JS直点**
- 在坐标约束范围内（Y=min_y+50 ~ input_y-5，X=input_x-50 ~ input_x+300）
- 查找所有无 label 或 label 含"复制"的小图标按钮（10 ≤ w ≤ 50，10 ≤ h ≤ 50）
- 取 Y 最大（最靠近底部）的按钮，直接 JS click
- click 后返回 elementFromPoint 元素句柄，让正常流程读取剪贴板

---

### 与报告#7（174350.log）对比

| 维度 | 报告#7（174350.log）| 报告#8（002920.log）|
|------|-------------------|-------------------|
| EXE 包含提交 | 含 7aae704（GM selector）、e152811（待确认误判）| 含 7aae704 + e152811（已确认） |
| Gemini Step3 | 2x ~95s（90+overhead）| 2x ~102~104s（仍超时） |
| Gemini 根因 | 90s 不足（简单prompt ~61~63s，复杂>90s）| 确认同根因，复杂 prompt >100s |
| 豆包 Step3 | ✅ 成功（非超时场景）| ❌ 61s 精准超时 |
| GPT Step1 | 第1次 62ms 成功，第2次 8ms 无 input 失败 | 第1次 283ms 时序失败，第2次 231ms 成功 |
| GPT Step4 | 候选但未点击（w=33），JS fallback 3508字成功 | 同上，但第2/3次均完全失败 |
| CD | ✅ 3266字 | ✅ 4897字（含重试） |

**关键变化**：
- Gemini 超时时间从 ~95s 增加到 ~102~104s，确认 e152811（90s）已生效，但复杂 prompt 响应时间持续增大
- 豆包由报告#7 的成功变为报告#8 的双次失败，确认是 prompt 复杂度导致的超时问题
- GPT 复制按钮问题从报告#7 的"偶尔第2次成功"退化为完全失败，说明需要专项修复

---

### 修复验证状态（截至 commit c20f258）

| 修复 | commit | 状态 |
|------|--------|------|
| GM selector model-response 前置 | 7aae704 | ✅ 已入 EXE，selector 正确 |
| GM max_wait_first 90s | e152811 | ✅ 已入 EXE，简单 prompt 可用 |
| GM max_wait_first 120s | c20f258 | ⏳ 待入 EXE 验证 |
| DB answerItem 只取最后一个 | 2a12b4b | ⚠️ 简单 prompt 有效，复杂仍失败 |
| DB max_wait_first 90s | c20f258 | ⏳ 待入 EXE 验证 |
| GPT fallbackTextarea 过滤 | db22dcd | ✅ Step1 稳定 |
| GPT Step4 步骤5 JS直点 | c20f258 | ⏳ 待入 EXE 验证 |
| Claude fill_input 剪贴板 | 4b331cf | ✅ 稳定 |

---

## 报告 #9｜2026-04-24 00:12 ｜ main_20260423_234628.log

> **EXE 版本**：含 c20f258 及之前所有修复（GM 120s、DB 90s、GPT 步骤5 JS直点）
> **测试 prompt**：281 字符技术 prompt（GPU服务器上架全链路）
> **结果**：2 平台失败（GM/CD），5 平台成功（DS/QW/GPT/DB/KM）

---

### 全链路耗时对比表

| 平台 | Step1(ms) | Step2(ms) | Step3(ms) | Step4(ms) | 总耗时(ms) | 结果 | 内容长度 |
|------|-----------|-----------|-----------|-----------|-----------|------|---------|
| DS   | 116       | 2906      | 71966     | 3648      | 85222     | ✅   | -       |
| QW   | 132       | 5896      | 61583     | 3390      | 75820     | ✅   | -       |
| GPT  | 58        | 4437      | 69970     | 3856      | 86444     | ✅   | -       |
| DB   | 146       | 3868      | 235950    | 3847      | 251346    | ✅   | -       |
| KM   | 119       | 2972      | 159124    | 1459      | 172390    | ✅(重试) | -   |
| CD   | 1179      | 4559      | 43216     | 9868      | -         | ❌   | -       |
| GM   | —         | —         | —         | —         | ~41s×2    | ❌   | —       |

> GM 浏览器启动失败，未进入 Step1；CD 响应正常但复制按钮失败（用户要求暂不排查）

---

### Gemini 分析——**本轮是浏览器启动失败，非超时问题**

**关键现象**：
- 两次 GM 调用均在 ~41s 内失败（远低于超时阈值）
- 日志显示 `ECONNREFUSED 127.0.0.1:9280` / `ECONNREFUSED 127.0.0.1:9270`

**诊断日志关键片段**：
```
[浏览器-DIAG] 选择的端口: 9280
[浏览器-DIAG] 警告：进程 25808 未运行！     ← 关键！
[浏览器-DIAG] 警告：端口 9280 未监听！CDP 可能未启动
[浏览器-DIAG] 启动 Playwright...
[浏览器-DIAG] Playwright 启动成功，尝试连接 CDP...
[浏览器-DIAG] 异常: Error: BrowserType.connect_over_cdp: connect ECONNREFUSED
```

**关键缺失**：
- ❌ 没有 `[浏览器] 进程PID: xxx` 输出（正常情况应该有）
- ❌ 没有 `[浏览器] 等待浏览器启动 (10秒)...` 输出
- ❌ 没有 `[浏览器] 已清理残留锁文件: xxx` 输出

**对比其他平台**（如 DS）：
```
[浏览器] 启动新浏览器，调试端口: 9235
[浏览器] 模式: 有头
[浏览器] Chrome路径: C:\Program Files\Google\Chrome\Application\chrome.exe
[浏览器] 进程PID: 25664          ← 正常有此输出
[浏览器] 等待浏览器启动 (10秒)... ← 正常有此输出
```

**根因分析**：

1. **进程 PID 输出缺失** → `iprint()` 输出到 stdout，而主进程只转发 stderr
   - 实际上 `iprint` 输出确实存在，只是主进程不转发 stdout 的非结果内容

2. **Chrome 进程启动后立即退出**
   - `subprocess.Popen` 返回的 PID 在 1 秒后检查时就已不存在
   - 端口检查失败说明 Chrome 根本没有启动成功

3. **GM 浏览器状态文件不存在**（关键发现）
   - 其他平台都有 `browser_state_*.json` 文件
   - 只有 GM 没有状态文件 → 说明 GM 浏览器从未成功启动过
   - 没有状态文件 → 每次都尝试启动新浏览器 → 启动失败

**与历史对比**：
- 报告#5~#8（历史成功）：GM 日志显示 `[浏览器] 尝试连接已保存的浏览器...` → **复用已有浏览器**
- 报告#9（本轮）：GM 日志显示 `[浏览器] 启动新浏览器...` → **启动新浏览器失败**

**真正根因**：
- GM 的 Chrome 进程在启动后立即退出，原因未知
- 可能是 Chrome 命令行参数问题、用户数据目录问题、或环境问题
- 需要捕获 Chrome 进程的 stderr 输出才能确定具体原因（当前被 `subprocess.DEVNULL` 丢弃）

**待验证诊断方向**：
1. 修改 `launch_new()` 捕获 Chrome 进程的 stderr（不再用 DEVNULL）
2. 检查 GM 数据目录是否有损坏文件
3. 手动在命令行运行 Chrome 启动命令验证

---

### 豆包分析——成功，但耗时极长（235s 等待响应）

**关键数据**：
- Step3 = 235950ms ≈ **236 秒**（接近 240s 的 GM 级超时）
- `[性能汇总] 总耗时: 251346ms`

**验证 c20f258 已生效**：
- DB `max_wait_first=90s` + `max_wait_stable=10s` + `NOISE_STABLE_SECS=300s` + overhead
- 90s + 300s = 390s 理论上限，实际 236s 在范围内
- 本轮 DB 成功，说明 92c6d8b 的 `is_generating()` 修复有效

---

### Kimi 分析——首次失败，重试成功

**首次失败日志**：
```
[性能] 等待响应耗时: 194273ms
[方式B] 找到按钮但超出约束范围，跳过
[WARN] Kimi专用方式未找到，JS扫描约束范围...
[ERROR] 复制操作失败，未获取到任何内容
```

**重试成功**：
- Step1=119ms, Step2=2972ms, Step3=159124ms, Step4=1459ms
- 总耗时 172s

**根因**：复制按钮坐标约束 `X=[327,677], Y=[365,715]` 不准确，第一次找到的按钮在范围外。重试时页面状态变化，成功命中。

---

### CD 分析——复制按钮失败（暂不排查）

按用户要求，CD 本轮属于页面响应格式不一致，暂不排查。

---

### 修复验证状态（本轮结论）

| 修复 | commit | 本轮验证 |
|------|--------|---------|
| GM `is_generating()` + 120s/240s | 92c6d8b | ❌ **本轮未触发**（浏览器启动失败，未进入响应检测阶段） |
| DB `is_generating()` + 90s/180s | 92c6d8b | ✅ 成功，但 236s 极长 |
| GPT 步骤5 JS直点 | c20f258 | ✅ GPT 成功 86s |
| KM Step1 优化 | db22dcd | ✅ 119ms |
| QW/DS | - | ✅ 正常 |

---

### 下一步行动

1. **GM 浏览器启动问题专项排查**：
   - 检查 `browser_automation.py` 中 `launch_new()` 的 Windows 启动路径
   - 添加 Chrome 进程 stderr 捕获（当前被丢弃）
   - 在 `subprocess.Popen` 后添加进程存活诊断

2. **继续验证 GM 响应检测修复**：需先解决浏览器启动问题

---

### 诊断修复（2026-04-24）

**问题**：Chrome 启动失败但看不到原因（stderr 被 DEVNULL 丢弃）

**修改** (`libs/browser/browser_automation.py`)：
1. Windows 启动时将 `stderr=subprocess.DEVNULL` 改为 `stderr=subprocess.PIPE`
2. 暂时移除 `DETACHED_PROCESS` 标志（便于捕获 stderr）
3. 进程启动 1 秒后读取并打印 Chrome stderr 输出

**预期效果**：
- GM 启动失败时会看到 Chrome 的具体错误信息
- 可能的错误：用户数据目录损坏、端口冲突、命令行参数问题等

**验证方式**：
- Windows release 已直接更新 `_internal/scripts/browser_automation.py`
- 下次运行 GM 时观察日志中的 `[浏览器-DIAG] Chrome stderr 输出:`

---

## 报告 #10｜2026-04-24 01:03 ｜ main_20260423_234628.log（完整分析）

> **EXE 版本**：含 c20f258 及之前所有修复
> **测试 prompt**：281 字符技术 prompt（GPU服务器上架全链路）
> **结果**：2 平台失败（GM/CD），5 平台成功（DS/QW/GPT/DB/KM）→ 第二轮：3 平台失败（GM/CD/DB）

---

### 第一轮全链路耗时对比表

| 平台 | Step1(ms) | Step2(ms) | Step3(ms) | Step4(ms) | 总耗时(ms) | 结果 | 内容长度 |
|------|-----------|-----------|-----------|-----------|-----------|------|---------|
| DS   | 116       | 2906      | 71966     | 3648      | 85222     | ✅   | -       |
| QW   | 132       | 5896      | 61583     | 3390      | 75820     | ✅   | -       |
| GPT  | 58        | 4437      | 69970     | 3856      | 86444     | ✅   | -       |
| DB   | 146       | 3868      | 235950    | 3847      | 251346    | ✅   | -       |
| KM   | 119       | 2972      | 159124    | 1459      | 172390    | ✅(重试) | -   |
| CD   | 1179      | 4559      | 43216     | 9868      | -         | ❌   | -       |
| GM   | —         | —         | —         | —         | ~41s×3    | ❌   | —       |

### 第二轮全链路耗时对比表

| 平台 | Step1(ms) | Step2(ms) | Step3(ms) | Step4(ms) | 总耗时(ms) | 结果 |
|------|-----------|-----------|-----------|-----------|-----------|------|
| GPT  | 887       | 6320      | 34796     | 1770      | 51791     | ✅   |
| KM   | 244       | 5820      | 71172     | 2960      | 89866     | ✅   |
| QW   | 771       | 6919      | 78645     | 3374      | 95588     | ✅   |
| DS   | 196       | 6168      | 95948     | 3880      | 114797    | ✅   |
| CD   | 1241      | 8559      | 34866     | 7267      | -         | ❌   |
| DB   | 266       | 4892      | 191279    | -         | -         | ❌   |
| GM   | —         | —         | —         | —         | ~41s      | ❌   |

---

### GM 分析——浏览器启动持续失败（三轮）

**现象**：三次 GM 调用全部失败，端口分别为 9280、9270、9244

**与历史对比**：
- 历史（04/22 161904.log）：GM 成功复用已有浏览器，日志显示 `[浏览器] 尝试连接已保存的浏览器...`
- 本轮：GM 无浏览器状态文件，每次都尝试启动新浏览器 → 启动失败

**根因确认**：
1. `browser_state_GM.json` 不存在 → 无法复用
2. Chrome 进程启动后立即退出（进程检查在 1 秒后失败）
3. CDP 端口从未监听

**诊断修复**：已添加 Chrome stderr 捕获，待验证

---

### DB 分析——第二轮失败，第一轮成功

**第一轮（成功，251s）**：
- 等待响应 235950ms ≈ **236 秒**
- 成功获取响应

**第二轮（失败，191s）**：
```
[初始] 响应内容长度: 17148 字符（基线）
[警告] 未检测到首次内容变化，可能提交失败或响应未开始
[错误] 提交后30秒内无任何内容变化，判定为提交失败
```

**关键差异**：
- 第一轮：等待了 236 秒，最终成功
- 第二轮：等待了 191 秒，但前 30 秒无内容变化就判定失败

**与报告#8（002920.log）对比**：
- 报告#8：DB 两次失败，等待响应 ~61s（精准落在 `max_wait_first=50s + overhead`）
- 本轮第一轮：等待 236s 成功
- 本轮第二轮：等待 191s 失败

**根因分析**：
1. **DB 存在两种失败模式**：
   - 快速失败（~61s）：`max_wait_first` 超时
   - 长时间等待后失败（~191s）：检测机制问题

2. **第二轮失败的具体原因**：
   - 基线 = 17148（历史响应内容）
   - 提交后 30 秒内 `get_response_length()` 返回值无变化
   - 判定为"提交失败"，跳过后续步骤

3. **为什么第一轮成功**：
   - 可能有 `is_generating()` 信号触发（需验证）
   - 或者响应生成时间在允许范围内

**可能的问题**：
- DB 批量 DOM 提交机制：响应生成期间 DOM 无变化
- 基线 17148 导致首次变化检测失败
- 需要检查 `is_generating()` 对 DB 是否正常工作

---

### CD 分析——复制按钮持续失败（按用户要求暂不排查）

---

### 修复验证状态更新

| 修复 | commit | 本轮验证 |
|------|--------|---------|
| GM `is_generating()` | 92c6d8b | ❌ 未触发（浏览器启动失败） |
| DB `is_generating()` | 92c6d8b | ⚠️ 第一轮成功，第二轮失败 |
| GM stderr 捕获 | 本次新增 | ⏳ 待验证 |

---

### 下一步行动

1. **GM**：验证 stderr 捕获是否能看到 Chrome 启动错误
2. **DB**：
   - 检查第二轮 `is_generating()` 是否被调用
   - 检查基线 17148 是从哪里来的（历史响应？）
   - 确认 `max_wait_first` 和首次内容变化检测的关系

---

### DB `is_generating()` 分析（2026-04-24）

**当前 DB 检测方式**：
```javascript
// 豆包：检测生成状态
if (window.location.hostname.includes('doubao')) {
    // 方式1: 停止生成按钮
    const stopSels = ['[class*="stop"]', '[class*="abort"]', '[class*="cancel"]'];
    for (const s of stopSels) {
        const el = document.querySelector(s);
        if (el && el.getBoundingClientRect().height > 0) return 'db_stop_btn';
    }
    // 方式2: 新 answerItem 出现（内容 > 10）
    const items = document.querySelectorAll('[class*="answerItem"], [class*="answer-item"]');
    if (items.length > 0) {
        const last = items[items.length - 1];
        const t = (last.innerText || last.textContent || '').trim();
        if (t.length > 10) return 'db_new_item';
    }
    // 方式3: 输入框变禁用
    const inputs = document.querySelectorAll('textarea, [contenteditable="true"]');
    for (const inp of inputs) {
        if (inp.hasAttribute('disabled') || inp.getAttribute('contenteditable') === 'false') return 'db_input_disabled';
    }
    return null;
}
```

**问题分析**：
1. **方式1**：停止按钮选择器可能不匹配豆包当前 UI（按钮 class 名可能变化）
2. **方式2**：新 answerItem 在生成期间可能不存在或内容 < 10
3. **方式3**：输入框可能没有被禁用

**诊断修改**（libs/tokenless/llmchat_final.py）：
- 添加 `is_generating()` 超时日志
- 添加每 30 秒诊断日志（`[诊断] is_generating() 返回 None`）
- Windows release 已更新

**待验证**：
- 下次运行 DB 时观察是否有 `[诊断] is_generating()` 日志
- 确认 `is_generating()` 返回 None 时，豆包页面的实际状态

---

### 报告 #11（2026-04-24，聚合增量模式失效分析与修复）

**log 文件**：`main_20260423_234628.log`

#### 问题现象

点击"重新分析"按钮后，聚合每次都走全量模式，而非增量模式。

**日志证据**：
```
[聚合] 平台数: 7, 合并内容长度: 50891 字符
[聚合] 聚合 Prompt 总长度: 51212 字符    ← 差值 321（仅 prompt 前缀）

[聚合] 平台数: 6, 合并内容长度: 48184 字符
[聚合] 聚合 Prompt 总长度: 48505 字符    ← 差值 321（仅 prompt 前缀）

[聚合] 平台数: 7, 合并内容长度: 70224 字符
[聚合] 聚合 Prompt 总长度: 70545 字符    ← 差值 321（仅 prompt 前缀）
```

如果是增量模式，`prev_aggregate`（上次聚合结果，约 15000-20000 字符）会被加入 prompt，差值应为 15000+ 而非 321。

#### 根因分析

**代码位置**：`main.py` line ~1016

```python
# /api/update-result 处理逻辑
with TASKS_LOCK:
    TASKS[sid]["results"][plat] = {...}
    # 问题代码：聚合内容被置空
    TASKS[sid]["aggregate"] = {"status": "pending", "content": None, "user_saved": True}
```

**问题链路**：
1. 第二次聚合成功 → `aggregate.content = 16347 字符`
2. CD 平台结果被更新 → `/api/update-result` 被调用
3. **重置逻辑将 `aggregate.content` 置为 `None`**
4. 用户点击"重新分析" → `prev_agg = None` → **走全量模式**

**日志时间线验证**：
| 时间 | 事件 | sid |
|------|------|-----|
| 01:03:29 | 第2次聚合开始（6平台） | 28513d2a |
| 01:07:47 | 第2次聚合成功（返回 16347 字符） | 28513d2a |
| — | CD 平台结果更新 | 28513d2a |
| 11:03:11 | 第3次聚合开始（7平台） | 28513d2a |
| — | **全量模式**（应走增量） | — |

#### 修复方案

保留现有聚合内容，而非置空：

```python
# 修改前
TASKS[sid]["aggregate"] = {"status": "pending", "content": None, "user_saved": True}

# 修改后
existing_content = TASKS[sid]["aggregate"].get("content")
existing_logs = TASKS[sid]["aggregate"].get("logs", [])
TASKS[sid]["aggregate"] = {"status": "pending", "content": existing_content, "logs": existing_logs, "user_saved": True}
```

#### 改动文件

| 文件 | 改动位置 | 改动内容 |
|------|----------|----------|
| `MultiLLMSearch/main.py` | line ~1016 | `/api/update-result` 保留聚合内容 |

#### 预期效果

手动更新平台结果后点击"重新分析"：
- 仅传入新增/变化的平台内容
- 结合 `prev_aggregate` 进行增量聚合
- 减少聚合 API 调用量和耗时

#### 验证方法

下次运行后观察日志：
- 增量模式应出现：`增量聚合：新增/变化平台 [...]`
- 全量模式应出现：`首次聚合，平台: [...]`
- 无变化时应出现：`所有平台内容无变化，跳过重复聚合`

---

### 报告 #12（2026-04-24，最新一轮全链路分析）

**log 文件**：`main_20260423_234628.log`（最新运行）
**sid**：`c5ab14f0`

#### 全链路耗时表

| 平台 | Step1 输入框 | Step2 填写提交 | Step3 等待响应 | Step4 复制按钮 | 总耗时 | 状态 | 内容长度 |
|------|-------------|---------------|---------------|---------------|--------|------|----------|
| GM | — | — | — | — | 42.8s | ❌ error | 0 |
| GPT | 321ms | 5.8s | 58.1s | 5.6s | 94.8s | ✅ done | 4294 |
| QW | 172ms | 6.6s | 71.3s | 3.1s | 99.7s | ✅ done | 4612 |
| DS | 134ms | 2.7s | 115.2s | 3.7s | 135.2s | ✅ done | 10454 |
| DB | 284ms | 3.3s | 191.4s | — | 201.4s | ❌ error | 0 |
| CD | — | — | — | — | 55.0s | ❌ error | 0 |
| KM | 133ms | 3.0s | 360.9s | — | 369.8s | ❌ error | 0 |
| DB(重试) | 124ms | 3.1s | 189.5s | 3.7s | 208.0s | ✅ done | 10497 |

**手动更新平台结果**：GM(2931), CD(8961), KM(30038)

#### 聚合分析

```
[聚合] 平台数: 7, 合并内容长度: 71856 字符
[聚合] 聚合 Prompt 总长度: 72177 字符    ← 差值 321（全量模式）
```

**问题**：仍是全量模式，因为使用的是**老版本 EXE**（未包含聚合增量修复）

---

### GM 分析——CDP 连接失败（暂不排查）

---

### DB 分析——`is_generating()` 失效

**失败现象**：
```
[初始] 响应内容长度: 17148 字符（基线）
[诊断] is_generating() 返回 None，已等待 30.8s，基线=17148
...
[诊断] is_generating() 返回 None，已等待 181.0s，基线=17148
[错误] 提交后30秒内无任何内容变化，判定为提交失败
```

**根因分析**：
1. `is_generating()` 所有检测方式都返回 None
2. 可能是豆包 UI 更新，选择器不再匹配
3. 需要详细诊断信息定位问题

**修复方案**：
- 在 `is_generating()` 中添加详细诊断，返回各检测方式的具体结果
- 示例输出：`[诊断详情] {'db_stopBtn': {'[class*="stop"]': 0, ...}, 'db_answerItems': 2, 'db_lastItemLen': 5}`

---

### KM 分析——响应超时

**失败现象**：
```
[初始] 响应内容长度: 37648 字符（基线）
[等待中] 已加载 353.7秒, 响应内容长度: 53041 (新增: 15277)
⏰ 监测超时 (360秒)
```

**根因**：
- **KM 没有配置 timeout**，使用默认值 360s
- DB 配置了 `timeout: 480`
- KM 响应生成 353s 仍未完成，超过 360s 限制

**修复方案**：
- 在 `config.template.json` 中为 KM 添加 `timeout: 480`

---

### 本次修复汇总

| 文件 | 改动位置 | 改动内容 | 预期效果 |
|------|----------|----------|----------|
| `config/config.template.json` | KM 配置 | 添加 `timeout: 480` | KM 超时从 360s → 480s |
| `libs/tokenless/llmchat_final.py` | `is_generating()` | 返回详细诊断信息 | 定位 DB 检测失效原因 |

---

### 待验证

下次运行后观察日志：
- DB `is_generating()` 应打印 `[诊断详情] {...}`
- KM 应使用 `--timeout 480`

---

## 报告 #13｜2026-04-25 11:26 ｜ main_20260425_112625.log（完整分析）

> **EXE 版本**：基于 release/MultiLLMSearch_v1.0.0_windows/MultiLLMSearch.exe（含 c20f258 及之前所有修复）
> **测试 prompt**：469 字符技术 prompt（GPU 大模型推理全链路工程实践）
> **结果**：6 平台成功（DS/DB/KM/QW/GPT/CD），1 平台失败（GM，两次均失败）

---

### 一、全链路耗时分析表

| 平台 | Step1 输入框 | Step2 填写提交 | Step3 等待响应 | Step4 复制按钮 | 总耗时 | 状态 | 内容长度 |
|------|-------------|---------------|---------------|---------------|--------|------|----------|
| DS   | 98ms        | 3084ms        | 76416ms       | 3668ms        | 94.8s  | done | 6699     |
| GPT  | 304ms       | 4304ms        | 58306ms       | 3835ms        | 106.6s | done | 4597     |
| QW   | 222ms       | 5721ms        | 86149ms       | 2774ms        | 117.5s | done | 6163     |
| DB   | 436ms       | 4986ms        | 48277ms       | **50589ms**   | 121.0s | done | 6626     |
| KM   | 221ms       | 4684ms        | **228336ms**  | 17027ms       | 272.1s | done | 24575    |
| CD   | 1333ms      | 5101ms        | **339012ms**  | 11099ms       | 400.8s | done | 23917    |
| GM   | —           | —             | —             | —             | 42.2s  | error| 0        |
| GM(重试) | —       | —             | —             | —             | 41.4s  | error| 0        |

---

### 二、与历史记录对比分析

#### 2.1 成功平台耗时对比

| 平台 | 本轮耗时 | 历史基线(报告#8) | 历史基线(报告#10) | 变化趋势 |
|------|---------|-----------------|------------------|---------|
| DS   | 94.8s   | ~120s           | 85.2s            | 正常范围 |
| GPT  | 106.6s  | ~78s            | 86.4s            | 正常范围 |
| QW   | 117.5s  | ~170s           | 75.8s            | 正常范围 |
| DB   | 121.0s  | ~251s(第一轮)   | 251s/201s        | **显著改善** |
| KM   | 272.1s  | ~172s(重试后)   | 172s/369s(超时)  | 响应极长但成功 |
| CD   | 400.8s  | ~136s           | 136s/55s(失败)   | 响应极长但成功 |

**关键发现**：
- **DB 大幅改善**：从 236s/251s 降至 121s，Step3 从 235s 降至 48s。说明 `is_generating()` 或页面状态在本轮表现良好。
- **KM/CD 响应时间极长**：KM Step3=228s，CD Step3=339s，但在增加了超时时间（timeout=360/480）后均成功获取完整响应。
- **DB Step4 复制按钮查找异常**：50589ms（50.6s），远超正常水平（通常 3~5s）。虽然最终成功，但说明复制按钮查找路径在本轮遇到严重延迟。

#### 2.2 GM 退化轨迹

| 时间 | 日志 | GM 状态 | 失败阶段 |
|------|------|---------|---------|
| 04/22 161904 | 历史成功 | 成功（重试后） | Step4 点击超时后重试成功 |
| 04/22 002920 | 报告#8 | 失败（Step3超时） | 响应等待阶段 |
| 04/23 234628 | 报告#10/12 | **浏览器启动失败** | **launch_new 阶段** |
| 04/25 112625 | 本轮 | **浏览器启动失败** | **launch_new 阶段** |

**结论**：GM 从"能启动浏览器但交互阶段失败"退化为"浏览器进程完全无法启动"。这不是平台页面变化，而是**代码改动导致的倒退**。

---

### 三、GM 根因定位——浏览器启动完全失败

#### 3.1 现象

GM 两次启动均失败，日志特征完全一致：
```
[浏览器-DIAG] 选择的端口: 9225
[浏览器-DIAG] 读取 stderr 异常: [WinError 10038] 在一个非套接字上尝试了一个操作。
[浏览器-DIAG] 警告：进程 29204 未运行！
[浏览器-DIAG] 警告：端口 9225 未监听！CDP 可能未启动
[浏览器-DIAG] 异常: Error: BrowserType.connect_over_cdp: connect ECONNREFUSED 127.0.0.1:9225
```

#### 3.2 关键对比：为什么其他平台成功？

- **其他6个平台**都有有效的 `browser_state_*.json` 文件，走 `connect_to_existing` 路径复用已有浏览器。
- **GM 的 `browser_state_GM.json` 不存在**，被迫走 `launch_new` 路径启动新浏览器。
- `launch_new` 失败，导致 GM 完全无法工作。

#### 3.3 根因：4月24日"诊断修复"引入的倒退

**问题代码**（`libs/browser/browser_automation.py`，4月24日修改）：
```python
# Windows 启动（问题版本）
self.browser_process = subprocess.Popen(
    cmd,
    shell=False,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.PIPE,  # ← 问题1
    env=clean_env,
    creationflags=0           # ← 问题2（移除了 DETACHED_PROCESS）
)
```

**两个问题的叠加效应**：

1. **`creationflags=0`**：在 PyInstaller 打包的 Windows GUI 程序中，子进程继承父进程的控制台属性。由于 GUI 父进程没有控制台窗口，Chrome 继承异常控制台属性后启动即崩溃。
2. **`stderr=subprocess.PIPE`**：在 GUI 环境下，PIPE 创建的标准错误管道一端无有效读取器，进一步加剧子进程启动异常。

**WeeklyReportTool 生产验证的稳定配置**（运行数月无问题）：
```python
self.browser_process = subprocess.Popen(
    cmd,
    shell=False,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
    env=clean_env,
    creationflags=subprocess.DETACHED_PROCESS if hasattr(subprocess, 'DETACHED_PROCESS') else 0
)
```

#### 3.4 附加问题：`select.select` Windows 兼容性 bug

诊断代码中：
```python
if hasattr(select, 'select'):  # 此条件在 Windows 上也成立
    readable, _, _ = select.select([self.browser_process.stderr], [], [], 0.1)
```
Windows 的 `select.select` **只能用于套接字，不能用于文件对象**。导致 `[WinError 10038]` 错误。此 bug 虽不影响 Chrome 启动本身，但污染了诊断日志。

#### 3.5 关于用户观察的"新生成 chrome tab"——Double Check 确认

**用户确认**：明确看到 GM 生成了新的 tab 标签页，且该 tab 没有任何操作迹象（无输入框定位、无 prompt 提交）。

**三个现象的交叉验证**：

| 现象 | 日志证据 | 用户观察 | 结论 |
|------|---------|---------|------|
| 新 tab 出现 | — | 用户明确看到 gemini.google.com 新 tab | Chrome 的"单实例 URL 转发"行为 |
| PID 在1秒内消失 | `[浏览器-DIAG] 警告：进程 29204 未运行！` | — | 新 Chrome 进程转发 URL 后立即退出 |
| 新 tab 无操作 | — | 无任何输入/提交迹象 | Playwright 从未连接上 CDP |

**根因链条（已确认）**：

```
用户日常 Chrome 正在运行
    ↓
GM 启动命令包含 URL: https://gemini.google.com/
    ↓
creationflags=0 → Chrome 继承 GUI 父进程异常控制台
    ↓
Chrome 无法正常启动独立实例（带 --user-data-dir=chrome_data_GM）
    ↓
Chrome 回退行为：将 URL 发送给已有运行的 Chrome 实例
    ↓
已有 Chrome 打开新 tab（gemini.google.com）
    ↓
新 Chrome 进程立即退出（PID 在1秒内消失）
    ↓
新进程指定的 CDP 端口（9225）从未被监听
    ↓
Playwright 10 次连接尝试全部 ECONNREFUSED
    ↓
GM 调用失败
```

**关键证据**：
1. Chrome 启动命令的最后一个参数是 `https://gemini.google.com/`（`cmd.append(url)`）
2. 用户看到的"新 tab"就是 gemini.google.com——与启动命令中的 URL 完全吻合
3. 如果 Chrome 是正常崩溃（不带 URL 转发），不会出现新 tab
4. 新 tab"无任何操作"完美解释：Playwright 根本没连上，自然没有任何后续交互

**结论**：不是"浏览器已启动但定位失败"，而是**浏览器进程从未真正启动**，只是 Chrome 的 URL 转发机制在用户日常浏览器中打开了一个"幽灵 tab"。

---

#### 3.6 为什么其他5个平台没有遇到同样的问题？

| 平台 | 状态文件存在？ | 启动路径 | 是否触发 launch_new |
|------|-------------|---------|-------------------|
| DS | 是 | connect_to_existing | ❌ |
| DB | 是 | connect_to_existing | ❌ |
| KM | 是 | connect_to_existing | ❌ |
| QW | 是 | connect_to_existing | ❌ |
| GPT | 是 | connect_to_existing | ❌ |
| CD | 是 | connect_to_existing | ❌ |
| **GM** | **否** | **launch_new** | **✅（唯一触发）** |

**解释**：
- 其他5个平台都有有效的 `browser_state_*.json`，走 `connect_to_existing` 复用已有浏览器
- 只有 GM 因为历史原因（之前某次失败后状态文件丢失/未生成）没有状态文件，被迫走 `launch_new`
- `launch_new` 中的 `creationflags=0` 导致 Chrome 启动失败，只有 GM 暴露了这个 bug
- 这也解释了为什么4月24日修改后，**只有 GM 出问题**，其他平台一切正常

---

### 四、修复方案

#### 4.1 代码修复（`libs/browser/browser_automation.py`）

**修复1：恢复 Windows Chrome 启动的稳定配置**
```python
# 修改前（问题版本）
creationflags=0
stderr=subprocess.PIPE

# 修改后（生产验证版本）
creationflags=subprocess.DETACHED_PROCESS if hasattr(subprocess, 'DETACHED_PROCESS') else 0
stderr=subprocess.DEVNULL
```

**修复2：增强锁文件清理**
```python
# 修改前
for lock_name in ["SingletonLock", "SingletonCookie", "SingletonSocket"]:
    lock_file = os.path.join(user_data_dir, lock_name)

# 修改后（增加 Default/LOCK 和根目录 lockfile）
for lock_name in ["SingletonLock", "SingletonCookie", "SingletonSocket", "LOCK", "lockfile"]:
    for subdir in [".", "Default"]:
        lock_file = os.path.join(user_data_dir, subdir, lock_name)
```

**修复3：`select.select` Windows 兼容性**
```python
# 修改前
if hasattr(select, 'select'):

# 修改后
if hasattr(select, 'select') and platform.system() != 'Windows':
```

**修复4（关键加固）：启动命令不带 URL，CDP 连接成功后通过 `page.goto()` 导航**

```python
# 修改前
if url:
    cmd.append(url)

# 修改后：启动命令中不附加 URL
# if url:
#     cmd.append(url)

# CDP 连接成功后导航
if url and self.page:
    iprint(f"[浏览器] 导航到: {url}")
    await self.page.goto(url, wait_until="domcontentloaded", timeout=30000)
    iprint("[浏览器] 页面加载完成")
```

**为什么这是关键加固**：
1. 即使 Chrome 因为某种原因（如 `creationflags` 问题、`LOCK` 文件残留）无法正常启动独立实例
2. **不带 URL 启动时，Chrome 没有 URL 可以转发给已有实例**
3. 进程启动失败的表现就是"进程退出 + 端口未监听"，代码可以正常检测并处理
4. 不会触发"日常 Chrome 中突然出现幽灵 tab"的误导现象
5. CDP 连接成功后，通过 Playwright 的 `page.goto()` 导航，100% 确保目标页面在独立实例中加载

#### 4.2 修复验证计划

1. **重新打包 EXE**：`python scripts/build.py`
2. **删除 GM 状态文件**（如存在）和 `chrome_data_GM` 目录，强制走 `launch_new`
3. **运行测试**：观察 GM 是否能正常启动浏览器并进入页面交互阶段
4. **观察其他平台**：确认 `connect_to_existing` 不受影响

---

### 五、KM/CD 超时调整验证

**用户反馈**："KM 和 CD 本轮在增加超时时间后都顺利获取到响应"

**日志验证**：
- KM：`--timeout 360`，实际 Step3=228s，总耗时 272s < 360s，成功
- CD：`--timeout 360`，实际 Step3=339s，总耗时 400s。等等，400s > 360s？

重新检查：CD 的 `timeout` 参数在日志中没有明确显示。从 main.py 的启动参数看，CD 也是 `--timeout 360`（line 43）。但 CD 总耗时 400.8s > 360s。可能原因是：
- timeout 是 `wait_for_page_stable_streaming` 的超时，不包含 Step1/Step2/Step4
- Step3=339s < 360s，所以没触发超时
- 总耗时 = Step1(1.3s) + Step2(5.1s) + Step3(339s) + Step4(11s) + 其他开销 ≈ 356s + 开销 ≈ 400s

所以 timeout=360 对 CD 来说仍然够用（Step3 本身 339s < 360s）。但已经很接近上限。如果 CD 的响应更长，仍可能超时。

**建议**：将 CD 的 timeout 也增加到 480s（与 DB 同级），以应对长响应场景。

---

### 六、DB 复制按钮查找耗时异常

**现象**：DB Step4 = 50589ms（50.6s），远超正常水平（3~5s）。

**日志特征**：
```
[性能] 豆包快速路径耗时: 368ms（未命中，走完整查找）
[性能] 豆包JS直接定位耗时: 87ms（未命中，走完整扫描）
[性能] 复制按钮查找耗时: 50589ms（命中）
```

**分析**：
- 快速路径和 JS 直接定位均未命中
- 走了"完整扫描"路径，耗时 50s
- 虽然最终命中，但 50s 的扫描时间说明 DOM 结构可能在本轮有变化，或扫描策略效率不足

**与历史对比**：
- 报告#8：DB 复制按钮查找 3847ms
- 报告#10：DB 复制按钮查找 3847ms
- 本轮：50589ms，**约13倍**

**可能原因**：
- 豆包页面 UI 更新，导致快速路径选择器失效
- 完整扫描路径的约束条件或选择器在本轮需要遍历更多元素

**暂不修复**：因为最终成功获取内容，且 GM 浏览器启动问题是更高优先级的阻塞性问题。建议在 GM 修复后持续关注 DB Step4 耗时。

---

### 七、本次修复汇总

| 文件 | 改动位置 | 改动内容 | 预期效果 |
|------|----------|----------|----------|
| `libs/browser/browser_automation.py` | Windows `subprocess.Popen` | 恢复 `DETACHED_PROCESS`，`stderr` 改回 `DEVNULL` | GM 浏览器正常启动 |
| `libs/browser/browser_automation.py` | 锁文件清理 | 增加 `LOCK`、`lockfile`，覆盖 `Default` 子目录 | 减少因残留锁导致的启动失败 |
| `libs/browser/browser_automation.py` | `select.select` 诊断 | 增加 `platform.system() != 'Windows'` 判断 | 消除 `[WinError 10038]` 噪音日志 |
| `libs/browser/browser_automation.py` | 启动命令构建 | 去掉 `cmd.append(url)`，改为 CDP 连接后 `page.goto()` | 彻底阻断 Chrome 单实例 URL 转发 |

---

---

### 报告 #14（2026-04-30，EXE v1.0.0 + 最新修复包，4轮搜索完整分析）

**log 文件**：`releaseLog/win-log/main_20260429_164144.log`（204KB）
**EXE 版本**：MultiLLMSearch_v1.0.0_windows/MultiLLMSearch.exe（含最新修复）
**本轮内容**：4次搜索（第1轮7平台，第2~4轮含聚合）
**分析来源**：cc4ding 实例分析 + WSL cc4feishu 交叉验证

---

#### 一、全链路耗时表

**第1轮（7平台并发）**

| 平台 | Step1 输入框 | Step2 填写提交 | Step3 等待响应 | Step4 复制按钮 | 总耗时 | 状态 |
|------|-------------|---------------|---------------|---------------|--------|------|
| DS   | ~98ms ✅    | ~3s           | ~68s          | 0ms（未命中→正常扫描）| 75.9s | ✅ done |
| GPT  | ~300ms ✅   | ~4s           | ~40s          | ~3s（clicked_fallback）| 50.9s | ✅ done |
| QW   | ~172ms ✅   | ~5s           | ~65s          | 0ms（未命中→正常扫描）| 77.3s | ✅ done |
| DB   | 184ms ✅    | 4.3s          | **304.5s** ⚠️ | 4.4s（首轮JS路径命中）| **334.8s** | ✅ done |
| KM   | ~133ms ✅   | ~3s           | ~API 308s→fallback | ~3s | 101.4s（Web） | ✅ done |
| CD   | ~1s         | ~5s           | ~100s         | ~5s           | 112.7s | ✅ done |
| GM   | —           | —             | —             | —             | **第1轮失败** | ❌ |

**第2轮**

| 平台 | Step1 输入框 | Step2 填写提交 | Step3 等待响应 | Step4 复制按钮 | 总耗时 | 状态 |
|------|-------------|---------------|---------------|---------------|--------|------|
| DS   | ~95ms ✅    | ~3s           | ~70s          | 98ms（未命中→正常）| 80.2s | ✅ |
| GPT  | ~300ms ✅   | ~4s           | ~40s          | ~3s（clicked_fallback）| 43.8s | ✅ |
| QW   | ~127ms ✅   | ~5s           | ~57s          | ~3s           | 68.8s | ✅ |
| DB   | 742ms       | 5.7s          | 24.1s ✅      | **106.0s** ❌  | **146.8s** | ✅（严重Step4问题） |
| KM   | ~200ms ✅   | ~4s           | ~API 301s→fallback | ~5s   | 163.0s（Web） | ✅ |
| CD   | ~1s         | ~5s           | ~120s         | ~5s           | 135.3s | ✅ |
| GM   | 1.1s        | 5.3s          | **302.3s** ⚠️ | 590ms（未命中） | **319.7s** | ✅（响应极长） |

---

#### 二、与历史记录交叉验证

| 验证项 | 历史记录（报告#13）| 本轮实测 | 结论 |
|--------|-----------------|---------|------|
| DB Step3 超长 | 报告#3记录过304s（长表格内容） | 第1轮304.5s ⚠️ | **复现，内容相关** |
| DB Step4 完整扫描超时 | 报告#13记录50.6s，认为"豆包UI可能更新" | 第2轮**106s**，首轮4.4s正常 | **恶化：50s→106s，fallback选择器失效加剧** |
| DB JS直接定位路径 | 报告#13记录87ms未命中 | 第2轮117ms未命中 | **一致，该路径持续失效** |
| KM API超时 | 报告#12记录360s超时，报告#13成功228s | 第1轮308s/第2轮301s全部失败 | **API侧问题持续，但Web fallback可用** |
| 聚合增量跳过 | 报告#11记录bug，后续修复 | 第2次聚合触发"内容无变化，跳过" ✅ | **修复已稳定生效** |
| GPT Step4 clicked_fallback | 历史偶有记录 | 3轮均命中fallback路径 | **GPT历史坐标持续未命中，依赖fallback** |
| GM 浏览器启动 | 报告#13修复了DETACHED_PROCESS + URL转发问题 | 第1轮失败，第2轮302s成功 | **修复部分生效，第1轮启动问题有残留** |
| scroll_to_bottom前置（问题B）| 报告中记录待验证 | DB日志："[限制] 只查找 Y > 366" 在滚动后出现 → 顺序正确 | **问题B已修复，生效** |

---

#### 三、新发现问题

**P0：DB Step4 第2轮 106s（较报告#13的50s进一步恶化）**

日志证据：
```
[DB stderr] [性能] 豆包JS直接定位耗时: 117ms（未命中，走完整扫描）
[DB stderr] [性能] 复制按钮查找耗时: 106008ms（命中）
```
- 快速路径（399ms未命中）+ JS直接定位（117ms未命中）→ 完整扫描106s
- 对比第1轮同一 session：JS路径直接命中（31ms），Step4仅4.4s
- 说明：第1轮历史坐标为空时走的是"完整扫描首次建立坐标"，耗时正常；第2轮历史坐标命中检查失败后又走完整扫描，**fallback选择器可能已完全失效（inner-item-w21SQO 等旧类名）**

**P1：GPT Step4 持续依赖 clicked_fallback 路径**

日志证据（3轮均出现）：
```
[GPT stderr] [滚动] JS扫描命中底部按钮: 'clicked_fallback:pos=relative,x=874,y=683'
```
- 历史坐标3轮均未命中（0ms）
- aria-label 精确查找未命中，最终走JS扫描fallback
- 结果虽正确但路径不稳定，坐标依赖relative定位，页面改版即失效

**P2：GM 第1轮仍然失败**

- 日志：`[错误] 没有找到输入框，退出` → 第1轮GM在Step1就失败
- 第2轮GM成功（302.3s），说明浏览器启动修复生效，但初始化有概率性问题
- 可能与状态文件初始化时序有关

---

#### 四、无效耗时识别

| 类别 | 耗时 | 平台 | 可优化性 |
|------|------|------|---------|
| DB Step4 完整扫描 | 106s | 第2轮DB | **高**（修复fallback选择器可降至<5s） |
| GM Step3 超长响应 | 302s | 第2轮GM | 低（平台响应时间，不可控） |
| DB Step3 长响应 | 304s | 第1轮DB | 低（内容生成时间，不可控） |
| KM API连续超时 | 308+301s | 两轮KM | 中（调整超时阈值或先走Web） |

**最严重可修复问题**：DB Step4 106s，fallback选择器失效，代码可修复。

---

#### 五、与历史基线对比

| 指标 | 报告#1（基线） | 报告#13 | 本轮（报告#14） | 趋势 |
|------|-------------|---------|--------------|------|
| DB Step3 | 60s(超时)❌ | 48s ✅ | 第1轮304s⚠️/第2轮24s✅ | 内容长度相关，无劣化 |
| DB Step4 | — | 50.6s ❌ | 第1轮4.4s✅/第2轮**106s**❌ | **恶化，fallback失效** |
| QW 输入框 | 14s ❌ | 222ms ✅ | 127ms~172ms ✅ | **稳定保持优化** |
| GPT 总耗时 | ~58s | 106s | 44~51s ✅ | 稳定 |
| 聚合增量 | 未实现 | 修复后稳定 | ✅ 跳过生效 | **稳定** |
| KM API | 360s超时 | 228s成功 | 308s/301s失败→Web成功 | API侧不稳定 |
| GM 浏览器启动 | 失败 | 修复后成功 | 第1轮失败/第2轮成功 | **部分修复，有概率问题** |

---

#### 六、建议修复优先级

| 优先级 | 问题 | 修复方向 | 预期收益 |
|--------|------|---------|---------|
| P0 | DB Step4 fallback选择器失效（106s） | 更新 `inner-item-*` 等旧类名为当前页面实际类名；或改用语义化属性（aria-label/title含"复制"） | DB Step4 从106s → <5s |
| P1 | 历史坐标命中后缺少 copy 关键词验证（问题A） | DB/KM/GPT/GM/CD 命中历史坐标后验证 aria-label/title/text 含 copy 关键词 | 防止历史退化导致空剪贴板 |
| P2 | GPT 历史坐标持续未命中 | 检查GPT历史坐标保存逻辑是否正常写入 | GPT Step4 从fallback改为历史命中 |
| P3 | GM 第1轮浏览器初始化概率失败 | 检查状态文件初始化时序，增加重试或等待 | 消除GM第1轮必失败问题 |

---

*分析时间：2026-04-30 00:30 GMT+8*
*交叉验证：cc4ding（原始分析）+ cc4feishu/WSL（log直接验证）*

---
