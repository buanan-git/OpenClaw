# 2026-05-13 — WEB Handler DOM 检测 5 铁律（根因案例集）

> 核心铁律已上移到 `CLAUDE.md` 的「WEB Handler 调试硬规则」章节（每轮自动加载）。
> 本文件保留完整 case 与代价数据，用于未来事件复盘参考。

## 来源 case

### DB（DouBao）— C115 ~ C122

| Cycle | 问题 | 根因 | 修复 |
|---|---|---|---|
| C115 | 复制按钮无法定位 | doubao.com 无 `<button>` 标签，按钮用 `<div role="button">` | 去 button 标签限定，用 `role="button"` |
| C116 | 复制按钮点击后内容未被抓到 | 剪贴板读取时机早于按钮动画完成 | `_pre_copied_content` 机制（预先复制一次，备份到变量），6/6 100% 有效 |
| C117 | 复制按钮 tooltip 多语言不稳 | 以"复制"文本遍历 DOM，英文页面漏选 | 改用 `aria-describedby` 指向 tooltip id 的稳定关系 |
| C118 | 回归：取消 `_pre_copied_content` 后复制失败 | 误以为该机制冗余 | 恢复并加注释 |
| C122 | `get_page_content` 读到空 AI 回复 | DB 用 `<infinite-scroller>` 虚拟列表，直接遍历 `<model-response>` 拿不到真实文本 | 改读 `scroller_content` 容器最末条目 |

### GM（Gemini）— C128 ~ C131

| Cycle | 问题 | 根因 | 修复 |
|---|---|---|---|
| C128 | `is_generating()` 返回假阳性 | 旧代码用 `contenteditable==false` 判定生成中，Gemini 新 UI 该值永为 true | 删除此死信号分支 |
| C129 | 完成检测无正向信号，只等"not generating" | 反向信号不可靠 | 加正向 done 组合：copy 按钮 ≥2 + textLen ≥50 |
| C130 / C131 | **根因级**：`model-response:last-of-type` 选择器永远返回 MR#0（最老响应） | 每个 `<model-response>` 包在独立的 `conversation-container` 里（`siblingMRsInParent=1`），每个 MR 都是"父级 last-of-type"，`querySelector` 按文档顺序返回**第一个**匹配 | 改用 `querySelectorAll(sel)[length-1]` 或 Playwright `.locator(sel).last`；全仓库清除 8 处 `:last-of-type` |

### 代价数据

- GM wait_response：**480s 超时 → 17.7s 完成**（27× 提速），仅 C130 一处根因修复贡献
- DB 复制成功率：C118 回退前 2/6 → 恢复 `_pre_copied_content` 后 6/6 = 100%

## Probe 工具链

位于 `MultiLLMSearch/test/`：

| 文件 | 用途 |
|---|---|
| `probe_gm_done_timeline.py` | 连续 CDP 轮询 240s，dump 相邻 tick 状态 diff；捕 idle→generating→done 三态转换 |
| `probe_gm_stuck_state.py` | 全量 DOM 快照；捕获卡死现场所有 error/toast/canvas/refusal 信号 |
| `probe_gm_selector_bug.py` | 对比 `:last-of-type` vs `querySelectorAll[-1]` 的返回差异，验证选择器 bug |

## 5 铁律原文（已上移到 CLAUDE.md）

1. 禁用 `:last-of-type` / `:last-child` 取"最新"元素 — 独立父容器陷阱
2. 虚拟列表场景读 scroller 容器 — 不读 `<model-response>` 本身
3. 正向 done 信号 > 反向 idle 信号 — copy≥2 / thumbs / textLen 组合
4. Probe 先行，三态必捕 — 禁止基于单态推断
5. tooltip / aria 辅助定位优于文本盲搜 — 国际化鲁棒

## 代码位置索引

- 选择器修复：`libs/tokenless/llmchat_final.py` 行 812-840, 963-990, 1480-1520, 6780-6815, 9615-9640
- DB scroller：`libs/tokenless/llmchat_final.py` 的 DB 分支 `scroller_content` 逻辑
- 正向 done 检测：`libs/tokenless/llmchat_final.py` 行 1409-1443（`gm_done_copy2` 信号）
