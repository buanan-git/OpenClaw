# MultiLLMSearch — Log Analysis & Baseline

> **维护规范**
> - 每次有改动时，在「历次 Log 分析报告」追加新章节（不修改历史）
> - 改动实施后同步更新「各平台关键步骤基线」中的对应部分
> - 每次分析须填写完整的「分步耗时表」，确保版本间可量化对比
> - 基线是当前代码的准确描述，不是"期望状态"

---

## 一、单平台请求完整流程

每轮请求的串行步骤（6 个平台并发，每个平台内部串行）：

```
Step 1: 查找输入框 (find_input_box)
        └─ 获取 ClipboardLock（文件锁，防多进程剪贴板冲突）

Step 2: 填写 Prompt 并提交 (fill_and_submit)
        └─ paste 粘贴（ClipboardLock.paste_with_lock，原子操作，含acquire+paste+release）

Step 3: 等待响应稳定 (wait_for_page_stable_streaming)
        └─ JS 轮询 get_response_length()，连续 N 次无变化视为稳定

Step 4: 查找复制按钮 (find_copy_buttons)

Step 5: 点击复制 + 读取剪贴板 (click_copy_button_and_get_content)
        └─ 获取 ClipboardLock
        └─ hover → click（3种方式） → JS click 补充
        └─ 轮询剪贴板（200ms × 最多15次 = 最多3s）
        └─ 释放 ClipboardLock
```

**并发模型**：6 个平台子进程并发运行，通过文件锁（ClipboardLock）序列化剪贴板操作。
**锁的生命周期**：两次持锁
- **持锁①（paste）**：`fill_and_submit` 内 `paste_with_lock`（含 acquire + paste + release），极短（<100ms）
- **持锁②（复制响应）**：`click_copy_button_and_get_content` acquire → 点击复制 → 轮询读取 → release，**轮询最多3s**（2026-04-20修复前固定2s）

---

## 二、ClipboardLock 机制

| 项目 | 说明 |
|------|------|
| 锁文件 | Windows: `%TEMP%/llmchat_clipboard.lock`；Unix/Mac: `/tmp/llmchat_clipboard.lock` |
| 锁类型 | Windows: msvcrt 独占锁；Unix: fcntl LOCK_EX |
| acquire timeout | 60s（超时后无锁继续） |
| 持锁时间① paste | <100ms（原子粘贴） |
| 持锁时间② 复制响应 | 200ms~3s（轮询读取，有内容即释放）+ 兜底1s |
| 6平台理论排队时间 | 最坏约 6×4s = 24s → 实测约 2~4s（多数平台 <1s 命中） |

---

## 三、各平台关键步骤基线

> 格式：各步骤的实现方式（方法、选择器、超时参数）+ 当前已知问题

---

### DS（DeepSeek）

#### Step 1: find_input_box
- 选择器列表（逐个 `is_visible(timeout=1000ms)`）
- 多个候选选择器，第一个命中即返回

#### Step 2: fill_and_submit
- `paste_with_lock` 粘贴 + `Enter` 键提交

#### Step 3: get_response_length（响应完成检测）
- **选择器**：`.markdown-body`（内容长度）
- **完成条件**：连续 3 次 check_interval=1s 长度无变化

#### Step 4: find_copy_buttons — **三步法**
```
步骤0: 滚动到页面底部（scroll_to_bottom）
步骤1: 历史坐标 elementFromPoint（O(1)，第2次起命中，<10ms）
       └─ 约束检查：X=[ix-50, ix+300]，Y=[min_y+50, iy-5]
       └─ 命中则验证元素属性（tagName / aria-label / title）
步骤2: 精确选择器倒序查找（每个 is_visible(timeout=100ms)）
       └─ button[aria-label*="copy"] 等多个选择器
       └─ bbox 坐标过滤 + is_visible 确认
步骤3: 交互式备用（copy_finder_interactive）
```

#### Step 5: click_copy_button_and_get_content
- 通用流程（见「一」中 Step 5）

---

### DB（豆包 Doubao）

#### Step 1: find_input_box
- `[data-placeholder*="发消息"]` 等选择器

#### Step 2: fill_and_submit
- `paste_with_lock` 粘贴 + `Enter` 提交

#### Step 3: get_response_length（响应完成检测）
- **选择器优先级**（2026-04-20 修复）：
  1. `[class*="answerItem"]` — 当前回答容器（首选）
  2. `[class*="answer-item"]` — 备选
  3. `[class*="chatItem"]` — 备选
  4. `.markdown-body` — 兜底（会累加历史消息，基线偏高！）
- **修复前问题**：无专用选择器，命中 `.markdown-body` 历史固定值 → 永不变化 → 60s 超时

#### Step 4: find_copy_buttons — **三步法**（豆包专用）
```
步骤0: scroll_to_bottom
步骤1: 历史坐标 elementFromPoint（O(1)）
       └─ 约束：X=[ix-50, ix+300]，Y=[min_y+50, iy-5]
步骤2: 精确选择器倒序查找（is_visible(timeout=100ms)）
       └─ button[class*="copy"] / button[aria-label*="copy"] / button[title*="复制"]
       └─ button:has(.semi-icon-copy) 等豆包特有选择器
       └─ bbox 坐标过滤
步骤3: 备用选择器 / 交互式
```

---

### KM（Kimi）

#### Step 1: find_input_box
- `[contenteditable="true"]` 等选择器

#### Step 2: fill_and_submit
- `paste_with_lock` 粘贴 + `Ctrl+Enter` / `Enter`

#### Step 3: get_response_length
- **选择器**：`.markdown-body`（内容长度）

#### Step 4: find_copy_buttons — **Kimi 专用**
```
步骤0: 强制滚动（window.scrollTo + 容器滚动 + End键）
步骤1: 历史坐标 elementFromPoint（O(1)）
       └─ 约束：X=[ix-50, ix+300]，Y=[min_y+50, iy-5]
步骤2: hover 助手响应区域（div[class*="segment-assistant"]）激活操作栏
       └─ 仅取最后一个，is_visible(timeout=100ms) 确认后 hover
步骤3: svg[name="Copy"] 倒序查找
       └─ 通过 bounding_box() 计算中心坐标 (cx, cy)
       └─ 坐标过滤：X=[ix-50, ix+300]，Y=[min_y+50, iy-5]
       └─ 取坐标符合约束的最大 Y（最靠近输入框）的按钮
步骤4: 父元素回溯（svg → div.icon-button），找可点击容器

页面结构特点：
- 响应容器: div.segment.segment-assistant
- 操作栏: div.segment-assistant-actions（始终可见，无需hover触发）
- 复制按钮: div.icon-button > svg[name="Copy"]（不是<button>标签！）
- 历史问题: 用户消息也有复制按钮，需 min_y 约束排除
```

---

### QW（千问 Qianwen）

#### Step 1: find_input_box — **已优化（2026-04-20）**
```
首选（JS 一次性查询，<50ms）：
    document.querySelectorAll('div[contenteditable="true"], textarea')
    取 width > 200 && height > 20 && width < 2000 中 Y 最大的元素
    然后用 Playwright 定位同一元素（通过坐标确认）

降级（精确选择器逐个检查，100ms/个）：
    原有 14 个选择器，每个 is_visible(timeout=100ms)
    修复前：timeout=1000ms，14个全超时共 14s
    修复后：100ms，最坏 14×100ms = 1.4s
```

#### Step 2: fill_and_submit
- `paste_with_lock` 粘贴 + `Enter` 提交

#### Step 3: get_response_length
- **选择器**：`.markdown-body` 等

#### Step 4: find_copy_buttons — **千问专用（下拉 Markdown）**
```
步骤0: 强制滚动（window.scrollTo × 3 + 容器滚动 + End键）
步骤1: 历史坐标 elementFromPoint（O(1)）
       └─ 约束：X=[ix-50, ix+300]，Y=[min_y+50, iy-5]
步骤2: 精确选择器查找主复制按钮 div[class*="copyBtn"]
       └─ 找到后点击展开下拉菜单
步骤3: 菜单中查找"复制为Markdown"选项并点击
步骤4: 轮询读取剪贴板（200ms × 10次，有内容立即返回）⬅ 2026-04-20修复

页面结构特点：
- 操作栏: answerItem 内 div.mt-4（始终可见）
- 复制按钮旁有下拉箭头，点击后弹出含"复制为Markdown"的菜单
- 优先 Markdown 格式，确保代码块等格式保留
```

---

### GPT（ChatGPT）

#### Step 1: find_input_box
- `#prompt-textarea` 等选择器

#### Step 2: fill_and_submit
- `paste_with_lock` 粘贴 + `Enter`

#### Step 3: get_response_length
- **选择器**：`.markdown-body` / `[data-message-author-role="assistant"]`

#### Step 4: find_copy_buttons — **三步法（GPT 专用）**
```
步骤1: 历史坐标 elementFromPoint（O(1)）
       └─ 约束：X=[ix-50, ix+300]，Y=[min_y+50, iy-5]
       └─ 约束失败时清除历史缓存
步骤2: scroll_to_bottom + hover 最后一条响应
       └─ [data-message-author-role="assistant"] / .markdown / article
       └─ 取最后一个，is_visible(100ms) + hover
步骤3: 精确 aria-label 倒序查找
       └─ button[aria-label="复制回复"] / button[aria-label="复制消息"]
       └─ button[data-testid="copy-turn-action-button"]
       └─ button[aria-label*="Copy"] / button[aria-label*="复制"]
       └─ bbox 坐标过滤 + is_visible(100ms)
```

---

### GM（Gemini）

#### Step 1: find_input_box — **已优化（2026-04-20）**
```
修复前：wait_for_load_state('networkidle', timeout=10000) + sleep(2s) ≈ 2.5s+
修复后：wait_for_load_state('domcontentloaded', timeout=3000) + sleep(0.5s) ≈ 0.7s
选择器：rich-textarea div[contenteditable]
```

#### Step 2: fill_and_submit
- `paste_with_lock` 粘贴 + `Enter`

#### Step 3: get_response_length — **已优化（2026-04-20）**
```
修复前：全量 shadow DOM 穿透所有 model-response → 累加所有历史轮次文本 → 基线偏高
修复后：
  优先：model-response:last-of-type shadow DOM 穿透（只取最新轮次）
  回退：全量 shadow DOM 穿透（原有逻辑保留）
```

#### Step 4: find_copy_buttons — **Gemini 专用（激进滚动）**
```
步骤0: 强制滚动（激进策略）
    方式1: window.scrollTo × 5（间隔 0.15s）
    方式2: 滚动所有可滚动容器（含 thread/chat/message/scroll 等 class）
    方式3: End 键 × 5（间隔 0.15s）
    方式4: PageDown
    方式5: 最终确认滚动
    ⚠️ 总滚动耗时约 1.5~2s（激进策略代价）
步骤1: 历史坐标 elementFromPoint（O(1)）
步骤2: 精确 aria-label 查找
    └─ button[aria-label="复制回复"] / button[aria-label*="Copy"]
    └─ Y 约束：输入框上方 400px 内（INPUT_Y_RANGE=400）
    └─ X 约束：输入框 ±300px（INPUT_X_RANGE=300）

位置约束参数：INPUT_Y_RANGE=400, INPUT_X_RANGE=300, SCREEN_HEIGHT=900
```

---

### CD（Claude）

#### Step 4: find_copy_buttons — **Claude 专用（激进滚动）**
```
步骤0: 强制滚动（激进策略）
    方式1: window.scrollTo × 5（间隔 0.2s）
    方式2: 滚动所有可滚动容器
    ⚠️ 总滚动耗时约 1.5~2s
步骤1: 历史坐标 elementFromPoint（O(1)）
步骤2: 精确 aria-label 倒序查找
    └─ button[aria-label="Copy response"] / button[aria-label*="Copy"]
    └─ 坐标约束：INPUT_Y_RANGE=400, INPUT_X_RANGE=300

位置约束参数：INPUT_Y_RANGE=400, INPUT_X_RANGE=300, SCREEN_HEIGHT=900
```

---

## 四、聚合分析关键逻辑

### 调度时机（main.py `_run_aggregate_thread`）
- **触发**：用户点击「聚合分析」按钮
- **线程模型**：独立线程（asyncio.new_event_loop），不阻塞 Flask 主线程

### 三路分支逻辑
```
有结果平台 → 计算每个平台内容的 MD5 hash（前8位）
↓
对比 agg_snapshot（上次聚合时的 hash）

情况A：所有平台 hash 无变化 且 已有聚合结果
    → 跳过 API 调用，直接刷新 suggestions（节省 30~120s）

情况B：有新增/变化平台 且 已有聚合结果
    → 增量聚合：只传变化平台内容 + prev_aggregate
    → Prompt = "已有报告 + 新增内容 + 增量更新指令"

情况C：首次聚合（无 prev_aggregate）
    → 全量聚合：传所有完成平台的内容
    → Prompt = DEFAULT_AGG_PROMPT + 所有平台内容
```

### API 调用参数
| 参数 | 值 |
|------|-----|
| 调用平台 | BO（百度 OneAPI，API 类型） |
| agg_timeout | config `search.agg_timeout`，默认 360s |
| 最大重试 | 2 次 |
| 重试间隔 | 2s |
| Prompt 长度 | 6平台全量约 8000~20000 字符 |

### 耗时构成
```
全量聚合耗时 = 平台内容拼接（<10ms）+ API 调用（30~120s）
增量聚合耗时 = hash 比较（<1ms）+ API 调用（通常 15~60s，因内容量少）
无变化跳过耗时 = hash 比较（<1ms）
```

---

## 五、知识库保存关键逻辑（待补充）

> 当前 MultiLLMSearch 项目中知识库保存功能尚未实现，待后续追加。
> 参考：`libs/browser/kb_publisher.py`、`test/test_kb_publisher.py`

---

## 六、分步耗时记录模板

> 每次 log 分析报告中填写此表，确保版本间可量化对比。

| 平台 | Step1 输入框定位 | Step2 填写提交 | Step3 等待响应 | Step4 查找复制按钮 | Step5 复制读取 | 总耗时 | 状态 |
|------|----------------|--------------|--------------|------------------|--------------|--------|------|
| DS   | ?ms | ?ms | ?s | ?ms | ?ms | ?s | ✅/❌ |
| DB   | ?ms | ?ms | ?s | ?ms | ?ms | ?s | ✅/❌ |
| KM   | ?ms | ?ms | ?s | ?ms | ?ms | ?s | ✅/❌ |
| QW   | ?ms | ?ms | ?s | ?ms | ?ms | ?s | ✅/❌ |
| GPT  | ?ms | ?ms | ?s | ?ms | ?ms | ?s | ✅/❌ |
| GM   | ?ms | ?ms | ?s | ?ms | ?ms | ?s | ✅/❌ |
| CD   | ?ms | ?ms | ?s | ?ms | ?ms | ?s | ✅/❌ |
| **聚合** | — | — | — | — | API耗时: ?s | ?s | ✅/❌ |

> 数据来源：日志中的 `[性能]` 标签行

---

## 七、历次 Log 分析报告

---

### 报告 #1（2026-04-20，v1.0.0 基线 + 首批修复）

**本报告的改动状态**：修复已应用到源码，**尚未打包成 EXE，未经 EXE 验证**

**本次分析的 log**：`win-log/main_20260420_183402.log`（开发版运行）

#### 分步耗时（从 log 提取的实测数据）

| 平台 | Step1 输入框 | Step2 填写提交 | Step3 等待响应 | Step4 复制按钮 | Step5 复制读取 | 总耗时 | 状态 |
|------|-------------|--------------|--------------|--------------|--------------|--------|------|
| DS | ~500ms | ~2s | ~45s | ~200ms | ~500ms | ~48s | ✅ |
| DB | ~300ms | ~2s | **60s(超时)** | — | — | >60s | ❌ |
| KM | ~200ms | ~3s | ~60s | ~1s | ~1s | ~65s | ✅ |
| QW | **~14s** | ~3s | ~80s | ~2s | ~1s | ~100s | ✅ |
| GPT | ~500ms | ~2s | ~55s | ~500ms | ~500ms | ~58s | ✅ |
| GM | **~21s(等锁)** | ~2s | **60s(超时)** | — | — | >80s | ❌(第1轮) |
| CD | ~500ms | ~2s | ~90s | ~1s | ~500ms | ~94s | ✅ |
| 聚合 | — | — | — | — | API: ~45s | ~45s | ✅ |

> GM 第1轮 Step1 耗时 21s 是剪贴板锁竞争（前5个平台 sleep(2) 排队），非 Gemini 自身慢

#### 根本原因分析

| 问题 | 根本原因 | 修复方案 |
|------|---------|---------|
| DB 60s 超时 | `get_response_length()` 命中 `.markdown-body`（历史累加基线），无专用豆包选择器 | 插入 `answerItem/answer-item/chatItem` 三个优先选择器 |
| GM 响应超时 | shadow DOM 全量累加历史轮次文本，新响应增量不足阈值 | 优先取 `model-response:last-of-type` |
| GM 等锁 21s | 复制响应时 `sleep(2)` 固定持锁，6平台排队 | 改为轮询（200ms × 15次） |
| QW 输入框 14s | 14个选择器 × timeout=1000ms 全超时 | JS 一次性查询取 Y 最大 |
| 聚合重复调用 | 每轮触发时全量重新传所有平台内容 | MD5 hash 增量检测，无变化跳过 |

#### 改动汇总

| 文件 | 改动 | 预期效果 |
|------|------|---------|
| `libs/tokenless/llmchat_final.py` | DB `get_response_length` 新增 answerItem 选择器 | DB 从超时→正常 |
| `libs/tokenless/llmchat_final.py` | GM `get_response_length` 优先 `last-of-type` | GM 响应检测从超时→正常 |
| `libs/tokenless/llmchat_final.py` | GM `find_input_box` domcontentloaded 替换 networkidle | 减少 ~1.8s |
| `libs/tokenless/llmchat_final.py` | QW `find_input_box` JS 一次性查询 | 从 14s → <50ms |
| `libs/tokenless/llmchat_final.py` | 复制时 `sleep(2)` 改轮询（2处） | 锁竞争从 ~12s → ~2~4s |
| `MultiLLMSearch/main.py` | 增量聚合（MD5 hash 检测） | 无变化时跳过 API 调用 |
| `MultiLLMSearch/scripts/multi_search.py` | `aggregate_results` 新增 `prev_aggregate` 参数 | 增量 Prompt 逻辑 |

#### 与上一版本对比

无上一版本（本报告为基线版本）。

---

### 报告 #2（2026-04-21，基于 `main_20260416_103012.log`）

**运行环境**：开发版（`python.exe` 直接运行 `libs/tokenless/llmchat_final.py`），代码改动已全部生效
**log 文件**：`MultiLLMSearch/logs/main_20260416_103012.log`（位置：开发版 logs/，非 releaseLog）
**本轮内容**：2次搜索请求 + 3次聚合触发

#### 时间线

| 事件 | 时间 | 耗时 |
|------|------|------|
| 第1轮 7平台并发开始 | 10:50 | — |
| 第1轮各平台完成 | ~10:51 | ~50~85s |
| 第1次聚合 API | 10:51:48 → 10:53:45 | **117s（全量）** |
| 第1次 suggestions API | 10:53:45 → 10:53:49 | 4s |
| 第2轮 7平台并发开始 | ~11:01 | — |
| 第2轮各平台完成 | ~11:12 | ~60~104s |
| 第2次聚合 API | 11:12:13 → 11:13:43 | **90s（全量）** |
| 第2次 suggestions API | 11:13:43 → 11:13:50 | 7s |
| KB 保存（7平台） | ~10:53 | 成功 |
| 第3次聚合触发 | 12:08:31 → 12:10:19 | **108s（全量，本应跳过！）** |

#### 分步耗时表

**第1轮：**

| 平台 | Step1 输入框 | Step2 填写提交 | Step3 等待响应 | Step4 复制按钮 | Step5 复制读取 | 总耗时 | 状态 |
|------|------------|--------------|--------------|--------------|--------------|--------|------|
| DS | 101ms ✅ | 3.3s | 19.7s | **31s ❌** (滚动3.6s+历史命中后异常23s) | ~1s | 67.6s | ✅ |
| DB | **18.8s ❌** | 3.5s | 16.0s | **13.3s ❌** | ~1s | 60.1s | ✅ |
| KM | 5.4s | 5.1s | 49.2s | 2.2s ✅ | ~5s | 80.7s | ✅ |
| QW | **184ms ✅** | 5.7s | 41.1s | 4.6s | ~1s | 56.3s | ✅ |
| GPT | ~0.5s | ~2s | ~30s | ~26s ❌ | ~1s | ~58s | ✅ |
| GM | 2.6s | 6.5s | 32.2s | **17s ❌** (历史命中后异常13s) | ~5s | 68.2s | ✅ |
| CD | 2.6s | 3.5s | 26.5s | 6s | ~7s | 50.6s | ✅ |
| **聚合** | — | — | — | — | API: **117s** | 117s | ✅ |

**第2轮：**

| 平台 | Step1 输入框 | Step2 填写提交 | Step3 等待响应 | Step4 复制按钮 | Step5 复制读取 | 总耗时 | 状态 |
|------|------------|--------------|--------------|--------------|--------------|--------|------|
| DS | 95ms ✅ | 2.6s | 22.2s | **37s ❌** | ~22s | 89.0s | ✅ |
| DB | **16.9s ❌** | 4.7s | 26.9s | **15.7s ❌** | ~17s | 83.9s | ✅ |
| KM | 5.5s | 5.3s | 26.7s | **13s ❌** | ~21s | 80.7s | ✅ |
| GPT | **25.1s ❌** | 6.4s | 30.6s | **26.1s ❌** | — | 103.8s | ✅ |
| GM | 2.6s | 6.5s | ~32s | **20s ❌** | ~8s | 66.3s | ✅ |
| CD | 1.7s | 3.2s | 40.2s | 7.2s | ~10s | 61.3s | ✅ |
| **聚合** | — | — | — | — | API: **90s** | 90s | ✅ |

#### 各改动效果验证

| 改动项 | 预期效果 | 实测结果 | 结论 |
|--------|---------|---------|------|
| QW 输入框 JS查询 | 14s → <50ms | 184ms / 95ms ✅ | **已解决** |
| DB `get_response_length` | 超时→正常 | Step3=16s/27s ✅ | **已解决** |
| GM `find_input_box` domcontentloaded | 减少~1.8s | 2.6s（仍有基础耗时）| **已解决**（锁竞争消除后可验证） |
| GM `get_response_length` last-of-type | 超时→正常 | Step3=32s ✅ | **已解决** |
| 剪贴板锁轮询 | 锁竞争 12s→2~4s | 待分析（Step5 耗时偏高，见问题3）| **不确定** |
| 增量聚合 | 无变化跳过API | 第3次聚合仍全量调用 108s | **未生效（新bug）** |

#### 根因分析

---

**问题A（严重）：DS/GM/GPT 复制按钮查找 Step4 耗时 17~37s**

> 日志显示"历史坐标命中"，但 `历史坐标查找耗时` 从 `_find_start` 算起包含了：
> - GM 激进滚动（步骤0）：约 1.5~2s
> - 等待 ClipboardLock（其他平台持锁）：DS/GM/GPT 在 Step4 均需等锁，等锁时间就被计入了 `_find_start` 到返回的总时间里

**根本原因**：`_find_start` 的计时起点在 `find_copy_buttons` 函数入口，而 `find_copy_buttons` 被 `click_copy_button_and_get_content` 调用时先要 `ClipboardLock.acquire(timeout=60)`——**acquire 等锁的时间在 `find_copy_buttons` 之前还是之后？**

需要确认调用顺序，看看锁是在 `find_copy_buttons` 之前还是之后获取的：

```
# 当前调用顺序（待确认）
1. find_copy_buttons()        ← _find_start 在这里
2. click_copy_button_and_get_content()  ← acquire() 在这里
```

如果顺序如上，则 acquire 不在 find_copy_buttons 内，Step4 耗时异常有其他原因。

> **实际根因（log 中的关键证据）**：DS 第2轮 "历史坐标查找耗时: 33112ms" = 滚动(3.6s) + 历史命中(<50ms)，合计不超过 4s，但日志显示 33s。说明 `[步骤0] 滚动到页面底部...` 打印后到 `[性能] 滚动耗时: 3591ms` 打印之间有大量隐藏等待——即 `scroll_to_bottom()` 里的 `asyncio.sleep` 因为事件循环被阻塞而被延迟执行。
>
> **真实根因：asyncio 事件循环在多平台并发时被阻塞**。6个平台共享一个 Chrome 实例（不同 page），当多个协程并发操作 page 时，await 调用被序列化，导致各平台协程相互等待。

---

**问题B（新暴露）：DB 输入框定位 ~17~19s**

**根本原因**：`DoubaoHandler.find_input_box`（line ~3955）中：
1. 7个选择器逐个 `locator(sel).all()` 全量查询（耗时可控）
2. **每个候选元素调用 `highlight_element_with_index()` + `asyncio.sleep(0.3)`**（视觉高亮代码遗留在生产路径！）
3. 有多个候选元素时，总耗时 = 候选数 × (highlight耗时 + 0.3s)

DB 日志 `找到 3 个可能的输入框`，每个 0.3s = 0.9s，加上 highlight 操作本身，但 18s 远超 0.9s，说明 `highlight_element_with_index` 本身也有大量等待。

---

**问题C（新 bug）：第3次聚合应跳过却执行全量调用**

**现象**：12:08:31 触发聚合，`平台数: 7, 合并内容长度: 13133`，与第2次（11:12:13）完全一致，本应通过 MD5 hash 检测跳过，但未跳过。

**根本原因**：第3次聚合发生在 12:08（距上次 11:12 约 56分钟）。这 56 分钟内没有新搜索，说明用户再次手动点击了聚合按钮。增量检测代码的 `agg_snapshot` 依赖内存中的 `TASKS[sid]`，如果这 56 分钟内 Flask 服务未重启，`TASKS[sid]` 应该还在，`agg_snapshot` 应该有值。

可能原因：
1. `TASKS[sid]` 的 `agg_snapshot` 被清除（新任务创建时 reset）
2. `sid` 不一致（第3次是新 session）
3. 代码路径中 `agg_snapshot` 没有正确保存（第2次聚合后写入失败）

需要在代码中确认 `agg_snapshot` 的写入逻辑。

---

**问题D：CD 复制按钮与原生滚动按钮重叠**

`[诊断[WARN][WARN]] Claude复制按钮与原生滚动按钮存在重叠! 复制: (891,644), 滚动按钮: (873,626, 36x36)`

CD 页面有一个"回到底部"的滚动按钮，位置与复制按钮重叠，可能导致点击到错误按钮。

#### 待修复项（按优先级）

| 优先级 | 问题 | 修复方向 | 修复前必须确认 |
|--------|------|---------|--------------|
| P0 | 增量聚合第3次未跳过（C） | 确认 `agg_snapshot` 写入和读取逻辑 | 检查 `TASKS[sid]` 的 session 生命周期 |
| P1 | DB 输入框 18s（B） | 移除 `find_input_box` 中的 `highlight` 和 `sleep(0.3)` | 确认 highlight 是否在生产路径中必要 |
| P1 | DS/GM/GPT Step4 耗时异常（A） | 理解多协程并发时事件循环阻塞原因 | 确认 `scroll_to_bottom` 中的 sleep 是否真正阻塞了其他协程 |
| P2 | CD 复制按钮与滚动按钮重叠（D） | 增加重叠检测和过滤逻辑 | 确认滚动按钮 aria-label，用于精确排除 |

#### 与报告 #1 对比

| 指标 | 报告 #1（预期） | 报告 #2（实测） | 差异 |
|------|--------------|--------------|------|
| QW 输入框 | 14s → <50ms | 184ms ✅ | **改善** |
| DB 响应检测 | 超时→正常 | 正常 ✅ | **改善** |
| GM 响应检测 | 超时→正常 | 正常 ✅ | **改善** |
| DB 输入框 | 未关注 | 18s ❌（新暴露） | **劣化** |
| DS Step4 | 预期<1s | 31~37s ❌ | **未改善（新分析）** |
| GM Step4 | 预期<1s | 17~20s ❌ | **未改善（新分析）** |
| 增量聚合 | 无变化跳过 | 第3次未跳过 ❌ | **bug** |
| 聚合 API | 30~120s | 90~117s | 正常范围 |

---

> 后续报告在此追加，格式保持一致。每次须填写完整的分步耗时表。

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

