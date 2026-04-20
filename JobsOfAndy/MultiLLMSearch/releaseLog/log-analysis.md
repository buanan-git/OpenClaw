# MultiLLMSearch Log Analysis

## 维护规范

- **每次分析后追加**一个新的「Log 分析报告」章节，不修改历史记录
- **对比上一版本**说明改动内容、耗时变化和稳定性变化
- **基线方案**记录各平台关键步骤的当前实现逻辑，改动后同步更新

---

## 各平台关键步骤基线实现（v1.0.0，2026-04-20）

### 通用流程（BaseHandler）

每个平台的单次请求流程：

```
1. 查找输入框 (find_input_box)
   → 获取 ClipboardLock（文件锁，防多进程剪贴板冲突）
2. 填写 Prompt 并提交 (fill_and_submit)
   → paste 粘贴（ClipboardLock.paste_with_lock，原子操作）
   → 释放 ClipboardLock
3. 等待响应稳定 (wait_for_page_stable_streaming)
   → JS 轮询 get_response_length()，连续 N 次无变化视为稳定
4. 查找复制按钮 (find_copy_buttons)
5. 点击复制按钮，获取剪贴板内容 (click_copy_button_and_get_content)
   → 获取 ClipboardLock
   → hover → click（3种方式） → JS click 补充
   → 轮询等待剪贴板有内容（200ms × 最多15次 = 最多3s）
   → 释放 ClipboardLock
```

**ClipboardLock 文件锁**：
- Windows: `%TEMP%/llmchat_clipboard.lock`（msvcrt 锁）
- Unix/Mac: `/tmp/llmchat_clipboard.lock`（fcntl 锁）
- `acquire()` timeout = 60s；`release()` 解锁
- 锁的持有范围：① paste 粘贴（极短）；② 点击复制→读取剪贴板（200ms~4s）

---

### DS（DeepSeek）

| 步骤 | 实现方式 |
|------|---------|
| find_input_box | `textarea#chat-input` 等精确选择器，逐个 `is_visible(timeout=1000)` |
| fill_and_submit | 粘贴 + Enter 提交 |
| get_response_length | `.markdown-body` 内容长度 |
| find_copy_buttons | `button[class*="copy"]` 等 SVG 按钮，取最后一个 |
| 响应完成判断 | 连续 3 次 check_interval=1s 长度无变化 |

---

### DB（豆包 Doubao）

| 步骤 | 实现方式 |
|------|---------|
| find_input_box | `[data-placeholder*="发消息"]` 等选择器 |
| fill_and_submit | 粘贴 + Enter 提交 |
| get_response_length | `[class*="answerItem"]`/`[class*="answer-item"]`/`[class*="chatItem"]` 优先（**2026-04-20 修复**）；回退 `.markdown-body` |
| find_copy_buttons | `button[aria-label*="复制"]` 等 |
| 历史问题 | 无专用选择器时命中 `.markdown-body` 历史固定值导致 60s 超时 |

---

### KM（Kimi）

| 步骤 | 实现方式 |
|------|---------|
| find_input_box | `[contenteditable="true"]` 等选择器 |
| fill_and_submit | 粘贴 + Ctrl+Enter / Enter |
| get_response_length | `.markdown-body` 内容长度 |
| find_copy_buttons | `svg[name=Copy]`，过滤 `in_assistant` + min_y 约束，取最后一个 |
| 注意 | 查找前先 hover 助手响应区域激活按钮 |

---

### QW（千问 Qianwen）

| 步骤 | 实现方式 |
|------|---------|
| find_input_box | **首选**：JS 一次性查所有 `contenteditable/textarea`，取 Y 最大（<50ms）（**2026-04-20 修复**）；**降级**：14 个精确选择器逐个检查（`is_visible(timeout=100ms)`） |
| fill_and_submit | 粘贴 + Enter 提交 |
| get_response_length | `.markdown-body` 内容长度 |
| find_copy_buttons | 下拉菜单触发 Markdown 复制，轮询等待（200ms × 10次）（**2026-04-20 修复**） |
| 历史问题 | 原 14 选择器每个 timeout=1s，全部超时共 14s |

---

### GPT（ChatGPT）

| 步骤 | 实现方式 |
|------|---------|
| find_input_box | `#prompt-textarea` 等选择器 |
| fill_and_submit | 粘贴 + Enter 提交 |
| get_response_length | `.markdown-body` / `[data-message-author-role="assistant"]` |
| find_copy_buttons | `button[data-testid*="copy"]` 等 |

---

### GM（Gemini）

| 步骤 | 实现方式 |
|------|---------|
| find_input_box | **domcontentloaded + sleep(0.5s)**（**2026-04-20 修复**，原 networkidle + sleep(2s)）；`rich-textarea div[contenteditable]` |
| fill_and_submit | 粘贴 + Enter 提交 |
| get_response_length | **优先**：`model-response:last-of-type` shadow DOM 穿透取最新轮（**2026-04-20 修复**）；**回退**：全量 shadow DOM 穿透 |
| find_copy_buttons | `button[aria-label*="Copy"]` 等 |
| 历史问题 | shadow DOM 累加历史基线偏高，新响应增量不足阈值 → 超时 |

---

### CD（Claude）

| 步骤 | 实现方式 |
|------|---------|
| find_input_box | `[contenteditable="true"]` 等 |
| fill_and_submit | 粘贴 + Enter 提交 |
| get_response_length | `.markdown-body` 内容长度 |
| find_copy_buttons | `button[aria-label*="Copy"]` 等 |

---

## Log 分析报告

---

### 报告 #1（2026-04-20，基线版本 v1.0.0 修复后）

**版本标识**：本次修复含 DB/GM/QW/剪贴板锁/增量聚合，尚未打包验证

**本次主要改动**：
1. **DB 响应检测**：`get_response_length()` 新增 `answerItem` 等豆包专用选择器，修复 60s 超时
2. **GM find_input_box**：去掉 `networkidle` 等待，改为 `domcontentloaded + 0.5s`，减少 ~1.5s
3. **GM get_response_length**：优先取 `model-response:last-of-type`，避免历史文本累加基线偏高
4. **QW find_input_box**：JS 一次性查询代替 14 个选择器遍历，从 14s 降至 <50ms
5. **剪贴板锁竞争**：复制时 `sleep(2)` 改为轮询（200ms × 15次），锁持有时间从 2s 降至 ~200~600ms
6. **增量聚合**：MD5 hash 检测内容变化，无变化跳过 API 调用，有变化只传新增 + 前次摘要

**对比上一版本**（单轮预期耗时）：

| 平台 | 修复前 | 修复后（预期） | 变化 |
|------|--------|--------------|------|
| QW 输入框定位 | ~14s | <0.1s | -13.9s |
| GM 页面加载等待 | ~2.5s | ~0.7s | -1.8s |
| GM 响应检测 | 超时(60s) | 正常 | 修复 |
| DB 响应检测 | 超时(60s) | 正常 | 修复 |
| 6平台剪贴板排队 | ~12s | ~2-4s | -8~10s |
| 聚合（无变化轮） | ~30-60s API | 跳过 | 大幅减少 |

**待打包验证**：以上改动均在源码，EXE 尚未重新打包。

**日志目录**：`releaseLog/win-log/`（Windows EXE），`releaseLog/mac-log/`（Mac EXE）

---

> 后续每次分析在此追加新报告章节，格式保持一致。
