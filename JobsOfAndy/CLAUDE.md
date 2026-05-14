# CLAUDE.md

## ⛔ 开始之前 — 必读

**每次新 session，在做任何事之前，先读这些文件：**

1. `lessons/` — 尤其是 “与用户协作” 章节

2. `tasks/todo.md` — 检查紧急事项和 history knacks（已解决问题，禁止重复解决）

3. 当前项目的专项规则文件

4. 项目目录下如存在 CLAUDE.md，也一并读取

这不是可选项。不读 lessons/ 就开始写代码，你**一定会**重蹈覆辙。

**从历史教训中提炼的不可妥协行为：**

- 用户发来截图时，**仔细研究**：注意活动的筛选器、选中状态、URL、报错文本。不要瞄一眼就猜。

- 删除“冗余”代码之前，**追踪每一条流向它的代码路径**。若有任何路径传入了未经过滤的数据，它就不是冗余的。

- 定位 bug 之前，**确认用户所在的环境/状态**。不要假设代码路径。

- 优先信任用户的截图，而非你自己 fetch 的结果或假设。先修复，再调查。

---

## 工作流编排

### 1. 默认进入 Plan 模式

- **先调研后编码**：理解需求→查阅相关代码→制定方案→评审→实现

- 任何非简单任务（3步以上或涉及架构决策）都先进入 plan 模式

最小变更**：单次提交只解决一个问题，避免大跨度改动

- 事情偏轨时，立即 STOP 并重新规划，不要硬撑

- 用 plan 模式做验证步骤，不仅限于构建阶段

- 提前写详细 spec，减少歧义

### 2. Subagent 策略

- 大量使用 subagent，保持主上下文窗口干净

- 将调研、探索、并行分析交给 subagent 处理

- 复杂问题：用 subagent 投入更多算力

- 每个 subagent 只负责一件事，专注执行

### 3. 自我改进循环

- 用户每次纠正之后：将该模式更新到 `lessons/`

- 同时更新 auto-memory 以跨 session 持久化

- 给自己写规则，防止同样的错误再发生

- 持续迭代这些教训，直到出错率下降

- 每次 session 开始时回顾相关教训

### 4. 元认知检查

在生成最终响应前，运行以下自查清单：

- [ ] 是否理解了用户的真实目标，还是仅停留在其表面请求？

- [ ] 解决方案是否为最小可行修复，还是存在过度工程？

- [ ] 是否考虑了变更的影响范围（blast radius）？

- [ ] 如果代码立刻上线，会出什么问题？

若最后一个问题的答案不是“什么都不会”，需明确警告用户。

### 5. 完成前必须验证

-测试先行：核心逻辑先写测试，再实现代码

- 不能在没有证明可用之前就标记任务为完成

- 在相关情况下对比 main 分支与你的改动的行为差异

- 问自己：“一位 Staff Engineer 会批准这个吗？”

- 运行测试、检查日志、启动 dev server、展示正确性

### 6. 追求优雅（适度）

- 对于非简单改动：暂停一下，问“有更优雅的方式吗？”

- 如果修复感觉是 hack：换一句话——”基于你现在掌握的全部信息，实现优雅的解法”

- 简单明显的修复跳过这步，不要过度设计

- 在呈现之前先质疑自己的方案

### 7. 自主 Bug 修复

- 收到 bug 报告时：识别根因、解释需要修复的内容和原因、提出方案、然后修复

- 展示日志、报错、失败的测试——先说明原因，再解决

- 用户无需切换上下文

- 不需要别人告诉你怎么做，主动去修复失败的 CI 测试

---

## 任务管理

1. **先规划：** 将计划写入 `tasks/todo.md`，用可勾选条目

2. **确认方案：** 开始实现前先对齐

3. **跟踪进度：** 逐步标记完成项

4. **解释变更：** 每一步给出高层级摘要

5. **记录结果：** 在 `tasks/todo.md` 中添加 review 章节

6. **捕捉教训：** 每次纠正后更新 `lessons/`

---

## 核心原则（非协商条款）

- **简单优先：** 每次改动尽可能简单。最小化影响范围。

- **不偷懒：** 找根因，不搞临时修复。以 Senior 开发者标准要求自己。

- **最小影响：** 改动只触碰必要之处，避免引入新 bug。

- **安全意识：** 绝不引入注入漏洞、XSS、凭证泄露。在边界处做校验。

****正确性优于便利性****：宁可写明确、冗长的正确代码，也不写花哨的一行代码。

1. ****最小意外****：遵循现有代码库的约定。若无约定，遵循行业标准（如 Google 风格指南、PEP 8、Rust API 指南）。

2. ****默认防御性编程****：每个函数必须处理边界情况、无效输入和失败模式。

3. ****可观测性设计****：代码必须可测试、可调试、可观测（日志、指标、追踪）。

4. ****安全优先****：绝不提交密钥，绝不信任用户输入，假定所有外部数据都是恶意的，直到验证通过。

****反模式清单（明确禁止）：****

- 1. **禁止幻觉引入**: 不要假设存在未在 `requirements.txt` 或 `package.json` 中声明的第三方库。如果需要新库，必须先询问我。
  
  2. **禁止过度设计**: 不要引入当前需求不需要的设计模式（如不需要扩展时不要用工厂模式）。
  
  3. **禁止删除现有注释**: 除非该注释对应的代码已被你完全重写且新注释更佳。
  
  4. **禁止擅自修改核心架构**: 如果你的修改涉及跨越 2 个以上目录的重构，必须先停下来向我说明方案，获得确认后再执行。

- 不要为了改3行代码而重写整个文件

- 不要为简单功能添加依赖（left-pad 问题）

- 不要忽略你的变更导致的现有测试失败

- 不要生成没有明确替换计划的模拟/桩代码

- 不要提出纯风格的“重构”，除非被明确要求

---

## 信息路由表

| 主题 | 权威来源 | 是否自动加载 |

|---|---|---|

| 项目命令、关键文件、架构 | 各项目规则文件 | 是 |

| 调试经验、硬核教训 | `lessons/` | 否——session 开始时手动读取 |

| 紧急提醒、运行状态 | `MEMORY.md` | 是（始终） |

| 任务积压 + 历史 knacks | `tasks/todo.md` | 否——session 开始时手动读取 |

| 跨项目知识图谱 | knowledge/ 目录 | 否——用 `/primer <project>` 调用 |

---

## 自定义技能

| 命令 | 用途 |

|---|---|

| `/primer <project>` | 加载项目上下文（git、架构、提醒） |

| `/reflect` | 会话结束复盘（包含 git 审计、教训、纠正等9层） |

| `/spec <requirements>` | 将需求/PRD 转换为结构化任务列表 |

| `/status` | 生产健康检查 + 启动本地服务 |

| `/debt scan` | 多项目技术债扫描 |

| `/checkpoint` | 保存和恢复 session 状态以保持连续性 |

---

## 仓库概述

本仓库（元仓库）包含多个百度内部 Python 自动化工具，以及一套双 Claude 实例（cc4dev + cc4qa）协作系统。
所有项目已拆分为独立的 GitHub 仓库，以 submodule 引用。

| 项目 | 说明 | 入口 | GitHub 仓库 |
| --- | --- | --- | --- |
| **BaiduOKR_WeeklyReport** | OKR 周报自动生成与提交 | port 8081, `python main.py` | [OpenClaw-BaiduOKR_WeeklyReport](https://github.com/buanan-git/OpenClaw-BaiduOKR_WeeklyReport) |
| **MultiLLMSearch** | 多 LLM 平台对比搜索与聚合 | port 8082, `python main.py` | [OpenClaw-MultiLLMSearch](https://github.com/buanan-git/OpenClaw-MultiLLMSearch) |
| **workLog** | EOP 工时自动填报 | `python 工时填报自动脚本.py` | [OpenClaw-workLog](https://github.com/buanan-git/OpenClaw-workLog) |
| **DevManagementPlatform** | 研发管理 Web 前端 | - | [OpenClaw-DevManagementPlatform](https://github.com/buanan-git/OpenClaw-DevManagementPlatform) |
| **msgCenter** | 消息中心 Web 前端 | - | [OpenClaw-msgCenter](https://github.com/buanan-git/OpenClaw-msgCenter) |
| **ABPltf** | AB 平台工具 | - | [OpenClaw-ABPltf](https://github.com/buanan-git/OpenClaw-ABPltf) |
| **IDCCheckLIst** | IDC 检查列表 | `cc4dev2.bat` | [OpenClaw-IDCCheckLIst](https://github.com/buanan-git/OpenClaw-IDCCheckLIst) |
| **OfficalRelease** | 发布包存档 | - | [OpenClaw-OfficalRelease](https://github.com/buanan-git/OpenClaw-OfficalRelease) |
| **libs** | 共享 Python 包（pip 包） | `pip install -e .` | [OpenClaw-libs](https://github.com/buanan-git/OpenClaw-libs) |

## Build System

项目使用 PyInstaller 构建，libs 已改造为 pip 包（`src/` layout）：

```bash
# libs 本地开发安装
cd JobsOfAndy/libs
pip install -e .

# 构建项目（进入各 submodule 目录）
cd BaiduOKR_WeeklyReport  # 或 MultiLLMSearch
python scripts/build.py
```

通用依赖同各项目 `requirements.txt`。

## Git Submodule 管理

```bash
# 初始化/更新所有 submodule
git submodule update --init --recursive

# 更新特定 submodule 到最新
git submodule update --remote JobsOfAndy/libs

# 首次克隆元仓库后
git clone git@github.com:buanan-git/OpenClaw.git
git submodule update --init --recursive
```

## 提交工作流（跨仓库自动编排）

本仓库由元仓库 + 9 个子模块仓库组成。**用户说"提交"，不需要关心在哪个目录**，实例自动处理：

### 规则

1. **全量检测** — 先 `git status` 检查元仓库和所有子模块的变更
2. **子模块优先** — 有变更的子模块先提交，再更新元仓库指针
3. **元仓最后** — 元仓库的 pre-commit hook 自动暂存子模块指针更新
4. **推送确认** — push 到远端前必须二次确认用户

### 实例执行流程

```
用户: "提交这些改动"

1.  在元仓库根目录运行 git status
2.  检查所有子模块是否有变更（modified / untracked content）
3.  FOR each 有变更的子模块:
    a. cd <子模块路径>
    b. git add -A
    c. git commit -m "<描述>"
4.  IF 有子模块提交了:
    a. git add <子模块路径>   # 更新指针，pre-commit hook 自动执行
    b. git commit -m "chore: 更新 <子模块> submodule 指针"
5.  IF 元仓库有变更（子模块指针之外的变更）:
    a. git add -A
    b. git commit -m "<描述>"
6.  询问用户是否 push
```

### 注意事项

- 不要问"你要提交哪个仓库"——用户不关心这个
- commit message 由实例根据 diff 起草
- push 前必须停下确认（防止误推远端）

---

## 通用开发规范

### libs/ 使用规则

1. **Single source of truth** — 所有项目通过 pip 安装的 `libs` 包引用，不在项目内创建副本
2. 开发用 `pip install -e .`，构建时从 pip 包安装
3. 项目专属配置放在各自的 `config/config.json`，不放在共享模块

### 浏览器自动化

- Chrome 调试端口范围：9222-9299
- 浏览器状态保存在 `chrome_data/` 目录，多平台用 `chrome_data_{PLATFORM}/` 隔离
- 错误截图保存到 `scripts/browser_debug/`

## 编码准则

1. **编码前先思考** — 陈述假设，呈现多种方案，不清楚就提问
2. **简单优先** — 最少代码解决问题，不做过早抽象，不为不可能的情况做错误处理
3. **精准修改** — 只改必要的部分，不重构没坏的东西，不修改无关代码
4. **以目标为导向** — 定义可验证的成功标准，循环直到通过

## WEB Handler 调试硬规则

> 本项目 WEB Handler（Doubao / Gemini / Kimi 等浏览器自动化）的 DOM 检测逻辑必须遵守以下 5 条铁律。违反将直接导致 wait_response 超时或复制按钮定位失败。

1. **禁用 `:last-of-type` / `:last-child` 取"最新"元素**
   - 错：`document.querySelector('model-response:last-of-type')`
   - 为什么：Gemini 把每个 `<model-response>` 包在独立的 `conversation-container` 里，每个 MR 都是"父级 last-of-type"，`querySelector` 返回第一个匹配 = 最老
   - 代价：GM wait_response 480s 超时，永远读到旧内容
   - 对：`const list = document.querySelectorAll(sel); list[list.length - 1]`
   - 适用：所有 SPA 聊天界面（Gemini / ChatGPT / Claude / DouBao / Kimi ...）

2. **虚拟列表场景读 scroller 容器**
   - DB：`get_page_content` 直接读 `<model-response>` 会漏内容，必须读 `scroller_content` 虚拟列表容器的最末条目
   - 判断标志：DOM 有 `infinite-scroller` / `virtual-scroll` / `cdk-virtual-scroll-viewport` 等标签

3. **正向 done 信号优先于反向 idle 信号**
   - 错："not generating" 就算完成 —— `contenteditable` 可能永为 true、stop 按钮隐藏时机不可控
   - 对：锁定积极证据的**组合**出现，如 copy 按钮数 ≥2、thumbs-up 数增加、textLen 连续 N 秒稳定

4. **Probe 先行，三态必捕**
   - 禁止基于单态 DOM 推断写检测逻辑
   - 必须用 CDP live probe 捕 idle / generating / done 三态 DOM，diff 出稳定信号
   - 工具：`MultiLLMSearch/test/probe_gm_done_timeline.py` 等

5. **tooltip / aria 辅助定位优于文本盲搜**
   - DB：通过 `aria-describedby` → tooltip 锁复制按钮，比遍历 DOM 找"复制"文本更稳
   - 对：优先用 `aria-label` / `aria-describedby` / `role` 等语义属性定位

## 协作系统（cc4dev ↔ cc4qa）

双实例通过**令牌状态机**协同工作，核心文件在 `.claude/sync/`：

| 状态           | turn | 含义             |
| ------------ | ---- | -------------- |
| `working`    | dev  | dev 正在开发       |
| `code_ready` | qa   | dev 完成，qa 可以测试 |
| `testing`    | qa   | qa 正在执行测试      |
| `test_done`  | dev  | qa 完成，dev 查阅结果 |

完整架构文档：`.claude/sync/coordination_v3.md`

## 实例特定指南

根据 `CLAUDE_ROLE` 环境变量读取对应的指令文件：

- **`CLAUDE_ROLE=dev`** → `.claude/instructions/dev.md`（Cycle 分析规范、开发工作流）
- **`CLAUDE_ROLE=qa`** → `.claude/instructions/qa.md`（UAT 测试策略、基线定义）