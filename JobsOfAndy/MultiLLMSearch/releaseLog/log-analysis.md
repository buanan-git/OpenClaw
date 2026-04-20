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

> 后续报告在此追加，格式保持一致。每次须填写完整的分步耗时表。
