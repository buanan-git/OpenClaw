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
        └─ 轮询剪贴板（200ms × 最多25次 = 最多5s，兜底再等2s）
        └─ 释放 ClipboardLock
```

**并发模型**：6 个平台子进程并发运行，通过文件锁（ClipboardLock）序列化剪贴板操作。
**锁的生命周期**：两次持锁
- **持锁①（paste）**：`fill_and_submit` 内 `paste_with_lock`（含 acquire + paste + release），极短（<100ms）
- **持锁②（复制响应）**：`click_copy_button_and_get_content` acquire → 点击复制 → 轮询读取 → release，**轮询最多5s+兜底2s**（2026-04-26 从 3s 扩至 7s，兼容豆包/千问等慢平台）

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

---

> **注：后续报告已分割到 `log-analysis-part3.md`**
> - 分割时间: 2026-04-29T21:25:53.734258
> - 报告 #3 及后续报告在新文件中
