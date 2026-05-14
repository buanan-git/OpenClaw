# 2026-05-13 — KM 复制按钮 AttributeError：修 bug 前先核对真实数据

## Case 回顾

### 表象

- 用户报告：KM 搜索工具页面**前几轮报错"没有找到复制按钮"**，150s 后才正确输出
- Log 关键信号：
  ```
  [KM stderr] [错误] 查找复制按钮失败: 'KimiHandler' object has no attribute '_save_debug_screenshot'
  [KM stderr] [性能] 等待响应耗时: 9707ms
  [KM] 错误: COPY_FAILED: 页面响应已完成但复制按钮定位失败
  ```
- Claude 初判两个 bug：
  - **Bug A**: `_save_debug_screenshot` 方法未定义 → AttributeError
  - **Bug B**: `wait_response` 仅 9.7s 就判定 done，而"KM 实际需 30s"才完成 → 预判过早

### 根因（真相）

- **Bug A 是唯一根因**（代码新增了一行调用不存在的方法，见 `llmchat_final.py:5353`）
- **Bug B 不存在** —— "30s" 是**工具侧总耗时**，KM 平台页面生成实际不需要 30s；而 9.7s 的 `wait_response` 埋点是 AttributeError 崩溃路径下 detection 层 state 错乱产生的**伪数据**

### 修复

删除 `_save_debug_screenshot` 的调用（5353 行）。无需引入任何新逻辑。

### 验证数据

| 指标 | 修复前 | 修复后 |
|---|---|---|
| AttributeError 触发次数 | 每次 copy 失败必出 | 0 |
| 总耗时 | 25.8s × 3 轮 ≈ 150s | 48.4s（一次通过） |
| wait_response_ms | 9707（伪数据） | 36934（真实） |
| 输出字符 | 110（错误占位） | 2991 |
| COPY_FAILED 次数 | 每次都触发 → `chrome_data_KM_retry` 启动 | 0 → 无 retry → 无 dual-browser |

### 连带问题

- **KM dual-browser（Task #13）**：并非 bug，是 `multi_search.py:226` 设计的 COPY_FAILED 重试策略（独立 `chrome_data_{platform}_retry` 数据目录避免冲突）。Bug A 修复后 COPY_FAILED 不再触发 → retry 路径不进入 → 自动消失。

## 提炼教训

### 1. 修 bug 前先核对真实数据，不要被崩溃路径产生的伪埋点误导

Claude 看到 `wait_response: 9707ms` + 用户说"KM 需 30s"，第一反应是"预判过早"。但这个 9.7s 是 AttributeError 崩溃上下文中写入的埋点，不能当作正常路径数据使用。

**Why**: 崩溃路径下，后续步骤的 state 未必一致；任何从崩溃链里读出的性能/状态数据都要标记为"可疑"，先修崩溃再读数据。

**How to apply**:
- 看到 log 里有 Exception / AttributeError 的堆栈，**其后所有数值型埋点**都应当默认存疑
- 先把崩溃消除，回归正常路径，再去测数据
- 不要把"表面症状"拆成多个 bug —— 先假设是一个根因

### 2. "用户说的耗时"需要明确口径（平台 vs 工具 vs 子进程）

用户："KM 自身 30s 完成" ≠ "handler 总耗时 30s" ≠ "wait_response 30s"。三个数字是不同维度。

**How to apply**:
- 收到用户描述的耗时数据，先问清楚：是 UI 肉眼看到的完成时刻？还是工具日志总耗时？还是某个埋点节点？
- Log 里已经拆分了 `launch / nav / input_locate / fill_submit / wait_response / detection_overhead / copy_find`，对齐到具体节点再判断

### 3. KM 历史版本功能没问题 → 优先查 git 新增代码

用户点出："KM 历史版本功能上是没有问题的，要检查是否新代码引入了 bug。"

`_save_debug_screenshot` 这行调用对应方法在整个文件里**搜不到定义**，属于明显的"加了调用但没加实现"式回归。应当优先于任何 DOM 级别的猜测。

**How to apply**:
- 平台历史上工作过 → 先对 handler 相关代码做 `git log -L` / `git blame`，找最近的可疑改动
- 方法调用 AttributeError 类错误，用 grep 确认目标方法是否真的存在

### 4. Probe 仍然有价值 —— 即使没发现 bug

这次 probe 的 240s 窗口开得过早（probe 启动到用户触发之间隔了 192s），导致没抓到完整 done 时间轴。但仍然拿到了关键 DOM 事实：

- 输入框: `div.chat-input-editor` (contenteditable=true)
- 响应容器: `.segment-assistant` / `.chat-content-item.chat-content-item-assistant`
- **done 信号缺失**: copy/thumbs/regen 标准信号均为 0

这帮助确认了 "KM done 检测不能套用通用标准信号" —— 未来如果真有 Bug B，这些证据仍可复用。

**How to apply**:
- Probe 的输出即使当次没用到，也要留存，给未来同平台优化做参考
- 可以为 `probe_*_done_timeline.py` 加一个"等到用户触发"的准备态（比如检测 `.segment-assistant` count 变化才开始计时）
