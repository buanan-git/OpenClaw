# OpenClaw 仓库架构规范 v1

> **版本**: 1.5 | **生成日期**: 2026-05-14 | **更新**: 阶段 2 仓库拆分全部完成，9 个项目已拆为独立仓库 + submodule
> **位置变更**: 从 `MultiLLMSearch/sync/` → `D:\OpenClaw\`（通用仓库管理文档，2026-05-14 迁移）
> **目的**: 定义仓库目录结构、多实例架构、Git 方案的整体规范，约束所有后续 AI 行为
> **治理**: 本规范的核心设计原则和目录约束修改须经用户显式确认

---

## 1. 归属原则（最重要的规则）

**凡内容与特定工程绑定的，放工程目录内；凡与实例身份/权限/记忆绑定的，放 `.claude/` 下。**

这条原则决定所有文件的归宿。没有例外，不预留泛化空间。

当前判定：
- `sync/`（token.json, communication.log, check_signal.py 等）→ **MultiLLMSearch 专用，放 `MultiLLMSearch/sync/`**
- `settings/`, `permissions/`, `memory/` → **实例级别，放 `.claude/`**
- `instructions/` → **实例级别，按 `CLAUDE_ROLE` 加载，放 `.claude/instructions/`**

---

## 2. Git 方案：元仓库 + Submodule 独立子仓库（方案 C）

```
D:\OpenClaw/  ← 元仓库（OpenClaw-collab）
├── .git/
├── .gitignore
├── .github/
│
├── architecture_standard_v1.md ← ★ 仓库架构规范（本文档）
├── scripts/            ← 启动脚本/安装脚本集中存放
├── OpenclawBackup/     ← 备份（保持原位）
│
├── JobsOfAndy/         ← 元仓库工作目录
│   ├── .claude/        ← 实例级配置（settings/permissions/memory/cron/instructions）
│   ├── MultiLLMSearch/ ← submodule → 独立仓库（含 sync/）
│   ├── BaiduOKR_WeeklyReport/ ← submodule
│   ├── ABPltf/         ← submodule
│   ├── libs/           ← submodule
│   └── ...             ← 其他工程 submodule
│
├── ClaudeCode相关/     ← 笔记（不动）
├── Openclaw相关/       ← 笔记（不动）
└── phase8_backup/      ← 备份（不动）
```

**关键规则**:
- 元仓库管理：框架级配置、启动脚本、实例级 `.claude/` 配置
- 子模块管理：各独立工程，自由分支/回退。**`sync/` 随 MultiLLMSearch 子模块走**
- `git checkout` **只允许在子模块内部执行**

---

## 3. 目录结构规范

### 3.1 `D:\OpenClaw\` 根目录

```
D:\OpenClaw/
├── .git/                            ← 元仓库
├── .gitignore
├── .github/
│
├── .claude/                         ← Claude Code 项目级配置（settings.local.json）
├── .openclaw/                       ← OpenClaw workspace 标记（69B，无影响）
│
├── architecture_standard_v1.md      ★ ★ 仓库架构规范（本文档）
│
├── scripts/                         ★ 启动/安装脚本集中存放
│   ├── cc4dev.bat                   ← 启动 cc4dev（调用 cc4dev.ps1）
│   ├── cc4dev.ps1                   ← dev 实例（--settings .claude/settings/dev.json）
│   ├── cc4qa.bat                    ← 启动 cc4qa
│   ├── cc4qa.ps1                    ← qa 实例
│   ├── install_claude_aliases.ps1   ← 安装 PowerShell 别名
│   └── install_claude_commands.bat  ← 安装 CMD 命令
│
├── ClaudeCode相关/                   ← Claude Code 笔记（不动）
├── Openclaw相关/                     ← OpenClaw 笔记（不动）
├── phase8_backup/                   ← 阶段备份（不动）
│
└── JobsOfAndy/                      ← 实际工作目录（见 §3.2）
```

**变更记录**（v1.1 → v1.2）：
- 删除：AGENTS.md, IDENTITY.md, SOUL.md, TOOLS.md, USER.md, HEARTBEAT.md, CLAUDE_INSTANCES_README.md
- 移动：cc4dev.bat/ps1, cc4qa.bat/ps1, install_claude_*.bat/ps1 → `scripts/`
- 保留：ClaudeCode相关/, Openclaw相关/, phase8_backup/

### 3.2 `JobsOfAndy/` 工作目录

```
JobsOfAndy/
│
├── .claude/                         ★ 实例级配置（不与任何工程绑定）
│   ├── settings/                    ★ 实例身份/环境配置
│   │   ├── dev.json                 ← cc4dev
│   │   ├── dev2.json                ← cc4dev2
│   │   └── qa.json                  ← cc4qa
│   │
│   ├── instructions/                ★ ★ 实例专用指令（新增 v1.2）
│   │   ├── dev.md                   ← dev 实例：Cycle 分析规范、开发工作流
│   │   └── qa.md                    ← qa 实例：UAT 测试策略、基线定义
│   │
│   ├── permissions/                 ★ 权限策略（空目录，保留备用）
│   │                               ← 官方不支持外部 permissions 文件，权限内联在 settings 中
│   │
│   ├── memory/                      ★ 实例记忆（已归档）
│   │   └── _archive_20260513/       ← dev/qa 旧记忆
│   │
│   └── scheduled_tasks.json         ← cron 调度（实例共享）
│
├── CLAUDE.md                        ← 全局指南（含实例特定指南 → 指向 instructions/）
│
├── 工程项目（扁平平铺，均为 submodule → 独立仓库）
│   ├── MultiLLMSearch/              ★ submodule → github.com/buanan-git/OpenClaw-MultiLLMSearch
│   │   ├── sync/                    ★★ 协作系统随工程走
│   │   │   ├── token.json           ← dev/qa 状态机
│   │   │   ├── communication.log    ← 协作日志
│   │   │   ├── coordination_v3.md   ← 协作架构文档
│   │   │   ├── architecture_standard_v1.md  ← 原位置，已迁移至 D:\OpenClaw\
│   │   │   ├── check_signal.py      ← 信号检测
│   │   │   ├── claude_focus.py
│   │   │   ├── claude_launcher.py
│   │   │   ├── claude_ps.py
│   │   │   ├── uat_browser_port.txt
│   │   │   ├── README.md
│   │   │   ├── archive/             ← v2.5 归档（原位）
│   │   │   ├── backup/              ← 旧文件备份（原位）
│   │   │   └── chrome_uat_data/     ← QA 浏览器数据
│   │   │
│   │   ├── releaseLog/              ★ 从根迁入
│   │   ├── release/
│   │   └── ...
│   │
│   ├── BaiduOKR_WeeklyReport/       ★ submodule → OpenClaw-BaiduOKR_WeeklyReport
│   ├── ABPltf/                      ★ submodule → OpenClaw-ABPltf
│   ├── workLog/                     ★ submodule → OpenClaw-workLog
│   ├── IDCCheckLIst/                ★ submodule → OpenClaw-IDCCheckLIst
│   ├── DevManagementPlatform/       ★ submodule → OpenClaw-DevManagementPlatform
│   ├── OfficalRelease/              ★ submodule → OpenClaw-OfficalRelease
│   └── MsgCenter/                   ★ submodule → OpenClaw-msgCenter（从 D:\OpenClaw\msgCenter/ 迁入）
│
├── libs/                            ★ pip 共享包（submodule → github.com/buanan-git/OpenClaw-libs）
│
├── tools/                           ★ 归集散落脚本
│   ├── launch/                      ★ 启动脚本完整版
│   │   ├── cc4dev.bat → --settings ".claude/settings/dev.json"
│   │   ├── cc4dev2.bat → --settings ".claude/settings/dev2.json"
│   │   └── cc4qa.bat → --settings ".claude/settings/qa.json"
│   │
│   ├── claude_token/                ★ token 管理工具
│   │   ├── claude_token_hook.py
│   │   ├── claude_token_hook_wsl.py
│   │   ├── claude_token_preprocessor.py
│   │   └── claude_token_safe_sender.py
│   │
│   ├── feishu/                      ★ 飞书集成
│   │   ├── feishu_relay.py
│   │   ├── feishu_relay.py.bak
│   │   ├── feishu_ws.py
│   │   └── feishu_relay_settings.json
│   │
│   └── sync/                        ★ 配置同步
│       ├── sync_claude_config.py
│       ├── quick_sync_wsl.py
│       └── update_status.py
│
├── [以下由 .gitignore 排除，不进版本控制]
│   ├── logs/                        ★ 运行时日志（新建）
│   ├── temp/                        ★ 临时/实验脚本（新建）
│   └── chrome_data/                 ★ 浏览器数据
│
├── [已归集：tools/ 目录]
│   ├── win_conpty.py                → tools/win_conpty.py ✅
│   ├── extract_det.py               → 已删除
│   ├── test_agent_simple.py         → 已删除
│   ├── test_build_executor.py       → 已删除
│   ├── test_build_final.py          → 已删除
│   ├── check_claude_instance.sh     → 已删除
│   ├── debug_accumulated.txt        → 已删除
│   ├── debug_relay.txt              → 已删除
│   └── null                         → 已删除 ✅
│
├── [已归集：工程目录]
│   ├── releaseLog/                  → MultiLLMSearch/releaseLog/ ✅
│   ├── releaseLog_old/              → MultiLLMSearch/releaseLog_old/ ✅
│   ├── DevManagementPlatform.zip    → 已删除 ✅
│   └── tempBuildOfGithub/           → 已删除 ✅
│
├── [已清理：2026-05-13 删除/归集]
│   ├── inspect_db_cdp.py              → MultiLLMSearch/test/
│   ├── inspect_db_deep.py             → 同上
│   ├── inspect_db_page.py             → 同上
│   ├── inspect_db_run.py              → 同上
│   ├── db_dom_inspect.json            → 同上
│   ├── inspect_signal.txt             → 同上
│   ├── server_output.log              → MultiLLMSearch/logs/
│   ├── relay.log / relay_output.log   → 删除
│   ├── debug_accumulated.txt          → 删除
│   ├── debug_relay.txt                → 删除
│   ├── sync_monitor.log               → 删除（空文件）
│   ├── tempBuildOfGithub/             → 删除
│   └── DevManagementPlatform.zip      → 删除
│
└── [保留备用]
    ├── tools/                         ← 仅 win_conpty.py
    ├── logs/                          ← 空
    └── temp/                          ← 空
```

### 3.3 目录分类约束矩阵

| 分类 | 目录 | 归属层级 | 是否提交 Git | 清理规则 |
|------|------|---------|-------------|---------|
| 工程项目 | `{ProjectName}/` | JobsOfAndy | 是（子模块） | 各工程独立维护 |
| 协作系统 | `MultiLLMSearch/sync/` | 工程内 | 是（子模块） | 随 MultiLLMSearch 移动 |
| 共享库 | `libs/` | JobsOfAndy | 是（子模块） | 不重复拷贝 |
| 实例配置 | `.claude/settings/` | JobsOfAndy | 是（元仓库） | 每个实例一个文件 |
| **实例指令** | **`.claude/instructions/`** | **JobsOfAndy** | **是（元仓库）** | **按角色一个文件，新增 v1.2** |
| 权限策略 | `.claude/permissions/` | JobsOfAndy | 是（元仓库） | 独立于 settings |
| 实例记忆 | `.claude/memory/` | JobsOfAndy | 是（元仓库） | 按角色隔离 |
| 开发工具 | `tools/` | JobsOfAndy | 是（元仓库） | 按功能分类 |
| 启动脚本 | `scripts/` | D:\OpenClaw | 是（元仓库） | 集中存放，v1.2 从根迁入 |
| 运行时日志 | `logs/` | JobsOfAndy | 否（.gitignore） | 定期清理 |
| 临时实验 | `temp/` | JobsOfAndy | 否（.gitignore） | 用完即删 |
| 浏览器数据 | `chrome_data*/` | JobsOfAndy | 否（.gitignore） | 不进入版本控制 |

### 3.5 整体结构总览（OpenClaw × Claude Code 双层视图）

```
C:\Users\buanan\.claude\projects\D--OpenClaw\    ← Claude Code 自动记忆层（用户目录，不随 Git）
│
├── memory/
│   ├── MEMORY.md                     ← 索引（前 200 行自动加载）
│   ├── feedback_evidence_first.md    ← 死证据原则
│   ├── feedback_web_handler_debug_playbook.md  ← WEB 协作流程
│   ├── feedback_multi_platform_test_mode.md    ← 累加回归测试
│   └── _archive_20260513/           ← 旧记忆存档
│
├── <session_id>.jsonl                ← 历史 session 转录
└── <session_id>/                     ← session 工作目录

─────────────────────────────────────────────────────

D:\OpenClaw\                                    ← Git 元仓库（代码 + 配置入 Git）
│
├── architecture_standard_v1.md           ← ★ 仓库架构规范（本文件）
│
├── scripts/                          ← 启动脚本（cc4dev.bat, cc4qa.bat 等）
│
├── JobsOfAndy/                       ← ★ 实际工作目录
│   ├── CLAUDE.md                    ← 【项目级硬规则】自动加载
│   │
│   ├── .claude/                     ← 【实例配置四件套】
│   │   ├── settings/                ←   身份 + 权限（dev.json / qa.json / dev2.json）
│   │   ├── instructions/            ←   角色指令（dev.md / qa.md）
│   │   ├── memory/_archive_20260513 ←   旧记忆（已归档）
│   │   └── permissions/             ←   （空，权限内联在 settings 中）
│   │
│   ├── lessons/                     ← 调试教训库（README.md + case）
│   ├── tasks/todo.md                ← 任务积压
│   ├── tools/                       ← 通用工具（含 win_conpty.py）
│   ├── logs/                        ← 通用日志（.gitignore）
│   ├── temp/                        ← 临时文件（.gitignore）
│   │
│   ├── libs/                        ← submodule → github.com/buanan-git/OpenClaw-libs（pip 共享包）
│   │
│   ├── MultiLLMSearch/              ← submodule → github.com/buanan-git/OpenClaw-MultiLLMSearch
│   │   ├── test/                    ←   测试脚本
│   │   ├── logs/                    ←   项目日志
│   │   └── sync/                    ←   协作系统（token.json 等）
│   │
│   ├── BaiduOKR_WeeklyReport/       ← submodule → OpenClaw-BaiduOKR_WeeklyReport
│   ├── ABPltf/                      ← submodule → OpenClaw-ABPltf
│   ├── workLog/                     ← submodule → OpenClaw-workLog
│   ├── msgCenter/                   ← submodule → OpenClaw-msgCenter
│   ├── DevManagementPlatform/       ← submodule → OpenClaw-DevManagementPlatform
│   ├── IDCCheckLIst/                ← submodule → OpenClaw-IDCCheckLIst
│   └── OfficalRelease/              ← submodule → OpenClaw-OfficalRelease
│
├── ClaudeCode相关/                  ← 笔记（不动）
├── Openclaw相关/                    ← 笔记（不动）
└── phase8_backup/                   ← 备份
```

**设计要点**：
- 上层（C 盘 auto-memory）：Claude 自动学习的跨 session 偏好，不随 Git 同步，本机独占
- 下层（D 盘项目）：代码 + 配置 + 规则入 Git，团队共享
- 两层的边界：项目知识不进 auto-memory，个人偏好不进项目 CLAUDE.md
- 信息路由见下表


### 3.6 信息路由表

| 你问什么 | 去哪里找 | 是否自动加载 |
|---------|---------|------------|
| 项目该怎么开发、编码规范 | `JobsOfAndy/CLAUDE.md` | **是** |
| 之前踩过哪些坑、调试教训 | `lessons/` | 否，session 开始手动读 |
| 任务待办和历史 knacks | `tasks/todo.md` | 否，session 开始手动读 |
| 用户偏好、协作习惯 | `~/.claude/projects/D--OpenClaw/memory/MEMORY.md` | **是**（前 200 行） |
| 紧急提醒、运行状态 | `MEMORY.md` | **是** |
| dev/qa 实例该做什么 | `.claude/instructions/dev.md` / `qa.md` | 按 `CLAUDE_ROLE` 加载 |
| 架构设计决策 | `D:\OpenClaw\architecture_standard_v1.md` | 否 |
| 协作状态（dev->qa->dev） | `MultiLLMSearch/sync/token.json` | 否，check_signal.py 读取 |

### 3.4 当前 vs 规范后对比（文件归宿变化）

| 文件 | 原位置 | 规范后位置 | 理由 |
|------|--------|-----------|------|
| token.json | `.claude/sync/` | `MultiLLMSearch/sync/` | MultiLLMSearch 协作专用 |
| communication.log | `.claude/sync/` | `MultiLLMSearch/sync/` | 同上 |
| coordination_v3.md | `.claude/sync/` | `MultiLLMSearch/sync/` | 同上 |
| check_signal.py | `.claude/sync/` | `MultiLLMSearch/sync/` | 同上 |
| claude_launcher.py | `.claude/sync/` | `MultiLLMSearch/sync/` | 同上 |
| claude_focus.py | `.claude/sync/` | `MultiLLMSearch/sync/` | 同上 |
| claude_ps.py | `.claude/sync/` | `MultiLLMSearch/sync/` | 同上 |
| **cc4dev.bat/ps1** | **D:\OpenClaw\根** | **D:\OpenClaw\scripts/** | **集中启动脚本，v1.2 已迁移** |
| **cc4qa.bat/ps1** | **D:\OpenClaw\根** | **D:\OpenClaw\scripts/** | **同上** |
| **install_claude_\*** | **D:\OpenClaw\根** | **D:\OpenClaw\scripts/** | **同上** |
| **AGENTS.md 等 7 个模板文件** | **D:\OpenClaw\根** | **已删除** | **OpenClaw 安装残留，v1.2 已清理** |
| **dev.md / qa.md** | **（无）** | **`.claude/instructions/`** | **实例专用指令，v1.2 新增** |
| settings.local.json | `.claude/` | `.claude/settings/dev.json` | 实例身份配置 |
| settings.local.qa.json | `.claude/` | `.claude/settings/qa.json` | 实例身份配置 |
| memory/dev/ | `.claude/sync/memory/dev/` | `.claude/memory/dev/` | 实例记忆，非 sync 子集 |
| memory/qa/ | `.claude/sync/memory/qa/` | `.claude/memory/qa/` | 同上 |

---

## 4. 多实例架构规范

### 4.1 实例身份与配置

每个 Claude 实例通过四个要素唯一标识：

```
1. settings 文件      → .claude/settings/{role}.json     （身份/环境）
2. instructions 文件  → .claude/instructions/{role}.md   （实例专用指令，新增 v1.2）
3. permissions 文件   → .claude/permissions/{role}.json  （权限策略）
4. memory 目录        → .claude/memory/{role}/           （持久记忆）
```

CLAUDE.md 中通过 `CLAUDE_ROLE` 环境变量引导 AI 读取对应的 instructions 文件：
```
CLAUDE_ROLE=dev → .claude/instructions/dev.md
CLAUDE_ROLE=qa  → .claude/instructions/qa.md
```

### 4.2 Settings 文件标准格式

```json
{
  "env": {
    "CLAUDE_ROLE": "dev"
  },
  "permissions": {
    "allow": ["Bash(git *)", ...],
    "deny": ["Bash(rm -rf *)"]
  },
  "hooks": {
    "SessionStart": [
      { "matcher": "", "hooks": [{"type": "command", "command": "..."}] }
    ]
  },
  // 注意：autoMemoryDirectory 在项目 settings 中无效（官方限制），使用默认 C 盘路径
}
```

### 4.3 启动方式

```bash
# 快捷启动（推荐）
D:\OpenClaw\scripts\cc4dev.bat
D:\OpenClaw\scripts\cc4qa.bat

# 或直接指定 settings
claude --settings ".claude/settings/dev.json"           # cc4dev
claude --settings ".claude/settings/dev2.json"          # cc4dev2
claude --settings ".claude/settings/qa.json"            # cc4qa
```

`tools/launch/` 下提供完整版 .bat 快捷脚本。

### 4.4 当前实例定义

| 实例 | Role | 职责 | settings | instructions | permissions | memory |
|------|------|------|----------|-------------|------------|--------|
| cc4dev | dev | 开发/分析/报告 | `settings/dev.json` | `instructions/dev.md` | `permissions/dev.json` | `memory/dev/` |
| cc4dev2 | dev | 副开发实例 | `settings/dev2.json` | `instructions/dev.md` | `permissions/dev2.json` | `memory/dev/` |
| cc4qa | qa | 测试/分析 | `settings/qa.json` | `instructions/qa.md` | `permissions/qa.json` | `memory/qa/` |

> **与 coordination_v3.md 的关系**：本文档 §4/§7 定义多实例架构和角色设计规范（高层级），`MultiLLMSearch/sync/coordination_v3.md` 定义 cc4dev↔cc4qa 令牌状态机的具体协作流程（操作级）。两者不矛盾，前者为设计原则，后者为执行细则。

---

## 5. Git 迁移方案

### 5.1 阶段 1：目录整顿（当前对话执行）

**已完成（v1.2，2026-05-13）：**
- [x] 清理 `D:\OpenClaw\` 根目录 Agent 模板文件（AGENTS.md, SOUL.md 等 7 个）
- [x] 创建 `scripts/` 目录，归集启动/安装脚本（cc4dev/cc4qa/install_claude 共 6 个）
- [x] 创建 `.claude/instructions/` 目录，拆分实例专用指令（dev.md, qa.md）
- [x] 精简 CLAUDE.md，剔除实例特定内容
- [x] 清理 `JobsOfAndy/` 根目录散落日志/调试文件（relay.log 等 6 个删除）
- [x] 归集 `MultiLLMSearch/` 根目录 15 个 .log 文件到 `MultiLLMSearch/logs/`
- [x] 迁移 `inspect_db_*` 等测试脚本到 `MultiLLMSearch/test/`
- [x] 迁移 `server_output.log` 到 `MultiLLMSearch/logs/`
- [x] 迁移 `releaseLog_old/` 到 `MultiLLMSearch/`
- [x] 删除 `DevManagementPlatform.zip`
- [x] 保留 `tools/`、`logs/`、`temp/` 通用目录备用

**已完成（v1.4，2026-05-14）：**
- [x] 迁移 `msgCenter/` 从 `D:\OpenClaw\` 根到 `JobsOfAndy/`
- [x] 迁移 `sync/` 从 `.claude/` 到 `MultiLLMSearch/`
- [x] 迁移 `memory/` 从 `.claude/sync/` 到 `.claude/`
- [x] 清理归档 `D:\OpenClaw\.claude/sync/` 废弃 WSL 文件
- [x] 删除 `null` 残留
- [x] 拆分 settings 与 permissions — 不执行（官方不支持外部 permissions 文件，见 §7.5.6）
- [x] 清理 `__pycache__/` — 无需操作（已在 .gitignore 第 12 行全局忽略）

### 5.2 阶段 2：仓库拆分（2026-05-14 完成）

**已完成：**
- [x] libs/ 改造为 pip 包（pyproject.toml + src/ layout）
- [x] 更新所有项目代码引用 libs/ 的 import 路径（`from libs import xxx`）
- [x] `git subtree split` 提取 9 个项目独立历史
- [x] 创建 9 个 GitHub 私有仓库并推送独立分支
- [x] 元仓库 submodule 引用配置（删除原目录 → submodule）
- [x] 清理 `.gitignore` 中已拆分项目的忽略规则
- [x] 更新 CLAUDE.md 反映 submodule 结构 + libs pip 包

**拆分结果：**

| 项目 | GitHub 仓库 | 说明 |
|------|-----------|------|
| libs | `buanan-git/OpenClaw-libs` | pip 共享包（`pip install -e .`） |
| MultiLLMSearch | `buanan-git/OpenClaw-MultiLLMSearch` | 多 LLM 聚合搜索 |
| BaiduOKR_WeeklyReport | `buanan-git/OpenClaw-BaiduOKR_WeeklyReport` | 周报助手 |
| ABPltf | `buanan-git/OpenClaw-ABPltf` | AB 平台工具 |
| workLog | `buanan-git/OpenClaw-workLog` | 工时填报 |
| msgCenter | `buanan-git/OpenClaw-msgCenter` | 消息中心 |
| DevManagementPlatform | `buanan-git/OpenClaw-DevManagementPlatform` | 开发管理平台 |
| IDCCheckLIst | `buanan-git/OpenClaw-IDCCheckLIst` | IDC 检查列表 |
| OfficalRelease | `buanan-git/OpenClaw-OfficalRelease` | 发布包存档 |

所有 submodule 使用 HTTPS URL（`https://github.com/buanan-git/OpenClaw-{name}.git`）。
克隆元仓库后执行 `git submodule update --init --recursive`。

### 5.3 阶段 3：AI 行为固化（与阶段 2 并行）

- [x] 更新 `CLAUDE.md` 加入目录规范约束和 submodule 说明
- [x] 更新 `coordination_v3.md` 中的路径引用（memory 路径更新为 `_archive_20260513/`）
- [x] 更新 `claude_focus.py` / `claude_ps.py` 帮助文本中的旧 `.claude/sync/` 路径
- [x] 更新 `check_signal.py` 中的 `TOKEN_FILE` 路径（已指向 MultiLLMSearch/sync/token.json）
- [x] 从 `dev.json`/`dev2.json`/`qa.json` 移除无效的相对路径 `autoMemoryDirectory`
- [x] 在 memory 中记录安全操作规范（`feedback_backup_before_rm.md`）
- [ ] 更新 cc4dev/cc4qa 启动脚本中的路径引用（低优先级 — 核心路径正确，仅残留 cc4feishu 陈旧引用）

### 5.4 阶段 4：元仓收尾（2026-05-16 完成）

#### 5.4.1 元仓 GitHub 重命名
- 元仓 GitHub 仓库名 `weeklyreport` → **`OpenClaw`**（与本地目录 `D:\OpenClaw` 对齐）
- 当前权威 URL：`https://github.com/buanan-git/OpenClaw.git`
- 旧 URL `https://github.com/buanan-git/weeklyreport.git` 由 GitHub 301 自动转发，但**所有引用应更新为新 URL**
- 9 个 submodule 仓库（`OpenClaw-*`）**未受影响**，URL 保持不变

#### 5.4.2 历史改写
- 用 `git filter-repo` 从历史中彻底清除 73MB 的 macOS pkg 文件（`*.pkg` 误入仓库）
- 新 HEAD：`af4221f`（filter-repo 后）
- 旧 `main` 分支（`d19c726`，含 8 个孤立 commit、与 clean-main 无共同祖先）已备份到远端 `legacy/main-backup`，本地可丢弃
- 默认分支重置为新 `main`（指向 `af4221f`）

#### 5.4.3 .gitignore 铁律
2026-05-16 prompts/ + config 双重隐身事故后确立（写入 `D:\OpenClaw\.gitignore` 头部）：

1. **禁止裸通配**（如 `*.json`、`history/`、`prompts/`）—— 必须路径锚定到具体目录（如 `/prompts/`、`TokenLess/prompts/`）
2. **业务配置永远入仓**；仅密钥单独 ignore，并以 `.template.json` 提供脱敏骨架
3. **新增 ignore 前先跑** `git ls-files --others --ignored --exclude-standard`，审视规则会吞掉哪些文件，确认全部为 runtime / 构建产物再合入

新增二进制 ignore：`*.pkg` / `*.dmg` / `*.msi`（防止安装包再次入仓）

#### 5.4.4 其他实例（cc4dev / cc4qa / 其他机器）同步指引

历史已被改写 + 远端默认分支变更 + 元仓 URL 变更，**其他实例必须执行硬同步**，否则 push 会冲突：

```bash
cd /d/OpenClaw
git remote set-url origin https://github.com/buanan-git/OpenClaw.git
git fetch -p
git checkout main
git reset --hard origin/main   # 必要：历史已改写，merge 会污染
git submodule update --init --recursive
```

> ⚠️ 执行前请先 `git status` 确认无未提交改动；如有，先 `git stash` 或单独 commit 到本地分支保留。

9 个 submodule 子仓库**无需任何同步操作** —— 它们的远端、历史、URL 全部未变。

---

## 6. 约束规则（AI 行为红线）

### 6.1 目录约束

1. **不准在 JobsOfAndy/ 根目录新建文件或目录**。新脚本必须放入 `tools/{category}/`，新工程创建子目录
2. **不准在 D:\OpenClaw\ 根目录新建工程**。新工程必须在 JobsOfAndy/ 下
3. **日志文件必须写在各工程内** 或 `logs/`，不准散落根目录
4. **临时实验脚本用完必须清理** 或移入 `temp/`（.gitignore 不跟踪）
5. **实例指令放在 `.claude/instructions/{role}.md`**，不要在多个地方重复维护

### 6.2 Git 操作约束

1. **元仓库（D:\OpenClaw/）不得执行跨分支 `git checkout`／`git reset`**
2. **分支切换只允许在子模块内部执行**
3. **rollback 操作前必须检查当前所在目录**，确认是子模块而非元仓库
4. **每次 `code_ready` 前必须 `git commit`**，不留未提交变更跨 cycle

### 6.3 实例边界约束

1. **dev 不得修改 qa 的 memory 文件**（只读）— `.claude/memory/qa/`
2. **qa 不得修改代码文件**（只读）— `MultiLLMSearch/scripts/`、`libs/` 等
3. **sync/ 目录两个实例均可读写**（协作核心）— `MultiLLMSearch/sync/`
4. **cron 管理仅 cc4dev 有权操作**（CronCreate/CronDelete）

---

## 7. 多实例角色设计规范

### 7.1 核心理念：角色驱动，项目无关

**多实例协同系统是项目无关的通用框架**。`token.json` + `communication.log` 的协作机制：
- 不关心实例在哪个目录工作
- 不关心操作哪个项目的代码
- 只定义了两个角色之间的协作契约

实例所具备的**技能、约束和记忆由角色定义**，而非由项目定义。项目特有知识通过项目内的 `CLAUDE.md` 传递。

### 7.2 推荐角色体系（5 种）

| 角色 | 职责 | 可写代码 | 可写 memory | 可管理 cron | 典型启动命令 |
|------|------|---------|------------|------------|------------|
| **architect** | 系统设计、架构评审 | 只读（可写 docs） | `.claude/memory/architect/` | 否 | `claude --settings .claude/settings/architect.json` |
| **pm** | 需求分析、PRD 撰写 | 只读（可写 docs） | `.claude/memory/pm/` | 否 | `claude --settings .claude/settings/pm.json` |
| **developer** | 编码、调试、git 管理 | 读写 | `.claude/memory/dev/` | 是 | `claude --settings .claude/settings/dev.json` |
| **tester** | 测试执行、质量分析 | 只读（可运行测试） | `.claude/memory/qa/` | 否 | `claude --settings .claude/settings/qa.json` |
| **devops** | CI/CD、部署监控 | 只读（可写脚本） | `.claude/memory/devops/` | 是 | `claude --settings .claude/settings/devops.json` |

### 7.3 各角色 Settings 模板

#### architect（架构师）

```json
{
  "env": { "CLAUDE_ROLE": "architect" },
  "permissions": {
    "allow": ["Read", "Glob", "Grep", "WebSearch", "WebFetch", "Bash(git log *)", "Bash(git diff *)"],
    "deny": ["Write", "Edit", "Bash(git add *)", "Bash(git commit *)", "Bash(git push *)"]
  },
  "hooks": {
    "PostToolUse": [{ "matcher": "", "hooks": [{"type": "command", "command": "echo [architect] 只读模式 — 不写代码"}] }]
  }
}
```

**设计意图**：
- 可阅读所有代码和技术文档
- 不可修改代码（架构评审保持客观）
- memory 记录架构决策记录（ADR）、技术选型权衡

#### pm（产品经理）

```json
{
  "env": { "CLAUDE_ROLE": "pm" },
  "permissions": {
    "allow": ["Read", "Glob", "Grep", "WebSearch", "WebFetch"],
    "deny": ["Write", "Edit", "Bash(git *)"]
  },
  // 注意：autoMemoryDirectory 须在 user settings 或 --settings 中设置，项目级无效
}
```

**设计意图**：
- 只读代码和文档，理解实现现状
- 不可修改代码或执行 git 操作
- memory 记录需求变更、用户反馈、功能规划

#### developer（开发）

```json
{
  "env": { "CLAUDE_ROLE": "dev" },
  "permissions": {
    "allow": ["Read", "Write", "Edit", "Glob", "Grep", "Bash(git *)", "Bash(python *)", "Bash(ls *)"],
    "deny": ["Bash(rm -rf *)", "Bash(git push --force *)"]
  },
  "hooks": {
    "SessionStart": [{ "matcher": "", "hooks": [{"type": "command", "command": "chcp 65001 > /dev/null"}] }]
  }
}
```

**设计意图**：
- 有完整的代码读写权限
- 可管理 git 版本控制
- 可管理 cron 定时任务
- memory 记录代码架构、实现方案、已知问题

#### tester / qa（测试）

```json
{
  "env": { "CLAUDE_ROLE": "qa" },
  "permissions": {
    "allow": ["Read", "Glob", "Grep", "WebSearch", "Bash(python test/*)", "Bash(taskkill *)"],
    "deny": ["Write", "Edit", "Bash(git add *)", "Bash(git commit *)", "Bash(git push *)"]
  },
  // 注意：autoMemoryDirectory 须在 user settings 或 --settings 中设置
}
```

**设计意图**：
- 只读代码，不可修改
- 可运行测试脚本、管理浏览器进程
- 不可执行 git 写操作
- memory 记录测试用例、平台特性、已知缺陷模式

#### devops

```json
{
  "env": { "CLAUDE_ROLE": "devops" },
  "permissions": {
    "allow": ["Read", "Write", "Edit", "Bash(git checkout *)", "Bash(gh *)", "Bash(docker *)"],
    "deny": ["Bash(rm -rf *)"]
  },
  // 注意：autoMemoryDirectory 须在 user settings 中设置
}
```

**设计意图**：
- 可修改构建脚本和流水线配置
- 可管理 CI/CD、容器部署
- memory 记录基础架构信息、部署流程、环境配置

### 7.4 角色 vs 项目：如何区分和关联

**不按项目建实例，而按角色建实例**。同一个 developer 实例可以切换项目：

```
实例定义 = 角色能力（能做什么）
  → settings（身份）+ instructions（指引）+ permissions（权限）+ memory（经验）

项目上下文 = 当前任务（在做什么）
  → 工作目录 + CLAUDE.md（项目特有知识）
```

```yaml
# 一个 developer 实例应对多项目的模式：
cc4dev（角色：developer）
  ├── 当前在 MultiLLMSearch/ → 读 MultiLLMSearch/CLAUDE.md
  ├── 切换到 ABPltf/        → 读 ABPltf/.claude/... 或 ABPltf/CLAUDE.md
  └── 共享经验：memory/dev/ 记录跨项目的编码心得
```

**何时需要新建实例而非切换目录**：
- 需要新的角色能力（如当前没有 tester，全部由 dev 兼任）
- 需要隔离的记忆空间（如项目 A 的上下文会影响项目 B 的判断）
- 需要同时运行两个实例协作（dev + qa）

### 7.5 约束与注意事项

1. **角色不是项目专属** — settings/permissions/memory 按角色定义，不包含项目路径依赖
2. **权限控制"能做什么"而非"能碰哪些目录"** — 测试角色不管在哪个目录工作都无权写代码
3. **memory 按角色隔离，不按项目隔离** — 同一 developer 在不同项目间切换时共享经验
4. **项目特有知识放在项目内**（`CLAUDE.md`），不是实例的 memory 中
5. **指令文件按角色拆分**（`.claude/instructions/{role}.md`），通过 `CLAUDE_ROLE` 自动索引
6. **permissions 内联在 settings 中（官方限制）** — Claude Code 不支持从外部文件加载权限。如需为同一角色切换权限策略，需准备多份 settings 文件（如 `dev.strict.json`、`dev.relaxed.json`），启动时通过 `--settings` 指定不同文件。
7. **新增角色不需要修改协同框架** — token.json 的 4 状态、communication.log 的格式均与角色无关

---

## 8. 实际开发工作流

> 仓库拆分后，实际工作场景简化为两种，元仓库在日常开发中不再使用。

### 8.1 场景 1：独立开发 libs

```bash
git clone https://github.com/buanan-git/OpenClaw-libs.git
cd OpenClaw-libs
pip install -e .          # 本地安装，自测用

# 改代码 → 提交 → 推送
git add -A && git commit -m "..."
git push
```

发布新版（供各工程 pip install 使用）：
```bash
python -m build            # 构建分发包
twine upload dist/*        # 发布到 PyPI
```

### 8.2 场景 2：开发工程，顺便改 libs

以 MultiLLMSearch 为例：

```bash
# Step 1：克隆工程，安装已发布的 libs
git clone https://github.com/buanan-git/OpenClaw-MultiLLMSearch.git
cd OpenClaw-MultiLLMSearch
pip install openclaw-libs   # 先装已发布版本

# Step 2：发现 libs 要改 → 在工程旁克隆 libs
git clone https://github.com/buanan-git/OpenClaw-libs.git ../OpenClaw-libs
pip install -e ../OpenClaw-libs  # 替换成本地 libs，改代码即时生效

# Step 3：改 libs → 在当前工程验证
# （修改 ../OpenClaw-libs/src/libs/xxx.py 后直接跑工程测试即可）

# Step 4：分别提交两个仓库
cd ../OpenClaw-libs && git commit -m "..." && git push
cd ../OpenClaw-MultiLLMSearch && git commit -m "..." && git push
```

其他工程（BaiduOKR_WeeklyReport、ABPltf 等）流程完全一致。

### 8.3 与旧方式的区别

| 项目 | 旧方式 | 新方式 |
|------|-------|-------|
| libs 位置 | 各工程内的 libs/ 目录（硬拷贝） | 独立 GitHub 仓库 + pip 包 |
| 改 libs | 直接改工程内的 libs/ | pip install -e 链接本地 clone |
| 提交 libs | 随工程一起提交 | 独立提交 + 推送 |
| 发布 libs | 无发布机制，硬拷贝到各工程 | pip 包发布，各工程 pip install |
| 元仓库 | 日常开发入口 | **不再使用**（仅保留拉取协作配置） |

---

## 9. Memory 管理规范（官方对齐版）

> **治理定位**: 本节为"Memory 管理的唯一权威"。所有实例（dev / qa / architect / pm / devops …）更新 memory 必须按此流程执行，禁止各自创建新约定。
> **对齐来源**: Claude Code 官方文档 <https://code.claude.com/docs/en/memory>（v2.1.59+ 能力集）

### 9.1 官方 Memory 二元体系

Claude Code 每轮会话自动注入**两套**持久化内容，互补存在：

| 维度 | CLAUDE.md 家族 | Auto Memory |
|---|---|---|
| **谁写** | 人类 | Claude 自己 |
| **装什么** | 规则、约定、架构 | 观察到的模式、纠偏、偏好 |
| **加载方式** | 全文加载（建议 <200 行） | 仅加载 `MEMORY.md` 前 200 行 / 25KB，其余按需 |
| **典型用途** | "必须做 X"、"禁止 Y" | "用户纠正过 Z"、"此仓库调试惯例" |

### 9.2 CLAUDE.md 家族 — 官方 4 级作用域

由**最宽到最窄**（子作用域可覆盖/追加，不是替换）：

| 级别 | 路径 | 共享对象 | 是否入 Git |
|---|---|---|---|
| Managed Policy | Windows: `C:\Program Files\ClaudeCode\CLAUDE.md` | 本机所有用户 | 由 IT 部署 |
| User | `~/.claude/CLAUDE.md` | 仅当前用户，所有项目 | 否 |
| Project | `<repo>/CLAUDE.md` 或 `<repo>/.claude/CLAUDE.md` | 团队 | **是** |
| Local | `<repo>/CLAUDE.local.md` | 仅当前用户，当前项目 | **必须 .gitignore** |

- **向上递归合并**：从根目录一路读到当前工作目录的所有 CLAUDE.md 都会拼接注入
- **HTML 注释 `<!-- -->` 会被剥离**，可留维护注释不吃 token
- **`@path/to/file` 语法**可 import 其它文件（最多 5 层）

### 9.3 Auto Memory — 官方路径与重定向

**默认路径（本机，非 git 跟踪）**：

```
Windows: C:\Users\<用户名>\.claude\projects\<项目哈希>\memory\
macOS:   ~/.claude/projects/<项目哈希>/memory/
```

- `<项目哈希>` 由 **git repo 根** 推导；同仓所有 worktree 共享同一记忆目录
- 目录只有 1 个入口文件：`MEMORY.md`（索引），其他 `*.md`（主题文件，按需读）
- 只加载 `MEMORY.md` 的前 200 行或 25KB

**重定向机制（官方 `autoMemoryDirectory`）**：

```json
{
  "autoMemoryDirectory": "D:/OpenClaw/JobsOfAndy/.claude/memory/dev"
}
```

⚠️ **三条硬约束**（官方文档明确）：
1. 值**必须是绝对路径或 `~/` 开头** — 相对路径会被静默忽略
2. 只接受 **managed policy / user settings / `--settings` flag** 这三种来源
3. 项目级 `.claude/settings.json` 和 `.claude/settings.local.json` 里写**无效**（防克隆仓库劫持）

### 9.4 OpenClaw 项目的 Memory 单一权威结构

**目标**: 每个主题只有一个权威文件；auto-memory 与项目 CLAUDE.md 不重复内容。

```
=================================================================
【Tier 1: 自动加载 — 规则/硬铁律/协作偏好】
=================================================================

① 用户全局 CLAUDE.md（跨项目偏好）
   C:/Users/<用户>/.claude/CLAUDE.md
   —— 语言偏好、通用协作风格；<30 行

② 项目级 CLAUDE.md（项目规则 + 硬铁律）
   D:/OpenClaw/JobsOfAndy/CLAUDE.md
   —— 必须遵守的硬规则；<200 行
   —— 包含："WEB handler 5 铁律"（原 lessons.md 中已提炼者上移至此）

③ 项目 Rules 目录（按文件路径触发的条件规则，v2.1.59+）
   D:/OpenClaw/JobsOfAndy/.claude/rules/
   ├── browser-automation.md    ← paths: ["libs/tokenless/**", "**/llmchat_final.py"]
   ├── web-handler-debug.md     ← paths: ["libs/tokenless/**", "**/handlers/**"]
   └── ...
   —— 替代散落在 lessons.md、feedback 文件里的"某类代码才适用"内容

④ Auto Memory（当前用户对当前项目的跨 session 观察）
   路径选型：保持 Claude Code 默认路径，不做重定向
     C:/Users/<用户>/.claude/projects/D--OpenClaw/memory/
   ├── MEMORY.md           ← <50 行，索引+一句话摘要
   ├── feedback_*.md       ← 只存跨 session 协作偏好（≤4 个文件）
   └── （不存项目知识，项目知识一律去 CLAUDE.md 或 rules/）

=================================================================
【Tier 2: 手动加载 — 事件化存档】
=================================================================

⑤ 任务积压
   D:/OpenClaw/JobsOfAndy/tasks/todo.md

⑥ 事件复盘（按日期+主题）
   D:/OpenClaw/JobsOfAndy/lessons/
   ├── README.md                         ← 索引表
   ├── 2026-05-13_gm_last_of_type.md     ← GM :last-of-type 根因修复全文
   ├── 2026-05-12_db_copy_button.md
   └── ...
   —— 原 lessons.md 单文件升级为目录；核心铁律已上移至 CLAUDE.md

=================================================================
【Tier 3: 归档（只读）】
=================================================================

⑦ 停用的 dev/qa 双实例记忆
   D:/OpenClaw/JobsOfAndy/.claude/memory/_archive_20260513/
   C:/Users/<用户>/.claude/projects/D--OpenClaw/memory/_archive_20260513/
```

### 9.5 选型决策：为何 auto-memory 留在默认 C 盘路径

**候选方案与权衡**：

| 方案 | 优点 | 缺点 | 结论 |
|---|---|---|---|
| A. 保持默认 C 盘 | 零配置；官方标配；所有实例自动生效 | 不随 git 同步；换机器需重建 | ✅ **选此** |
| B. 重定向到 `.claude/memory/{role}/` | 随 git 同步；dev/qa 可共享 | 需要 user settings 或 --settings 启动；路径必须绝对；Windows 绝对路径跨机不可移植 | ❌ |
| C. 重定向到 `~/my-memory/` 共享目录 | 跨项目共享 | 破坏"按项目隔离记忆"的设计 | ❌ |

**因此项目级 auto-memory 的真相**：它不是"项目资产"，是"**本机本用户对本项目的学习轨迹**"。想团队共享的内容必须写进 CLAUDE.md 或 `.claude/rules/`。

### 9.6 实例更新 Memory 的标准流程（所有角色遵循）

> 本流程替代此前 dev/qa 各自约定的写法，统一为一套。

**步骤 1 — 判断归宿**（不要跳过）：

```
内容类型                           →  归宿
─────────────────────────────────────────────────
团队共享的硬规则                    →  项目 CLAUDE.md
只在某类文件下生效的规则            →  .claude/rules/<topic>.md（用 paths: 缩窄）
用户跨项目偏好（语言、风格）        →  ~/.claude/CLAUDE.md
Claude 自己学到的调试模式/纠偏      →  auto-memory feedback_*.md
具体事件复盘 / 事故根因长文        →  lessons/<日期>_<主题>.md
当前会话的任务清单                  →  tasks/todo.md 或 TaskCreate 工具
```

**步骤 2 — 写入并维护索引**：

- 写入 `feedback_*.md` 后必须在 **同目录 MEMORY.md** 加一行指针（`- [标题](文件.md) — 一句话提示`）
- 写入 `lessons/<日期>_<主题>.md` 后必须在 **lessons/README.md** 加一行索引

**步骤 3 — 去重自查**：

- 新内容是否与已有 CLAUDE.md / rules / feedback 重复？若是 → 更新原文件，不新建
- 正文是否只在一个地方？若跨文件复制 → 保留一个正文，其它改为"详见 X"指针
- MEMORY.md 是否仍 <50 行？超过就归档老条目

### 9.7 约束规则（AI 行为红线，扩充 §6）

1. **不准写相对路径到 `autoMemoryDirectory`** — 官方只认绝对路径或 `~/` 开头
2. **不准在项目 `.claude/settings.json` 里设 `autoMemoryDirectory`** — 被官方拒收（仅 user settings / managed / `--settings` 接受）
3. **不准把项目知识写到 auto-memory** — 项目知识一律进 CLAUDE.md 或 `.claude/rules/`
4. **不准在多处并行维护同一主题** — 正文只能有一个位置，其他必须是指针
5. **MEMORY.md 保持 <50 行** — 超过第 200 行会被截断，与其冒险不如早归档
6. **实例共享记忆不靠 auto-memory** — 要共享就写 CLAUDE.md 或 `.claude/rules/`（入 Git）

### 9.8 现状诊断与修复清单（v1.3 快照）

| 问题 | 证据 | 修复动作 |
|---|---|---|
| `settings/dev.json` 的 `autoMemoryDirectory` 是相对路径 `.claude/sync/memory/dev`，被官方静默忽略 | 官方文档明文"必须绝对路径" | 移除此字段（采用默认 C 盘路径） |
| 项目内 `.claude/memory/{dev,qa}/` 与 auto-memory C 盘目录近乎重复 | 同名三件套 user_role/feedback/project 在两处 | 项目 `.claude/memory/{dev,qa}` 整体归档到 `_archive_YYYYMMDD/` |
| auto-memory C 盘 `/dev/ /qa/` 子目录是双实例残留 | 5 + 16 个文件未再维护 | 一并归档 |
| lessons.md 单文件已积累主题，扩展困难 | 当前只有"WEB handler 5 铁律" | 升级为 `lessons/` 目录；核心铁律上移到项目 CLAUDE.md |
| `feedback_css_last_of_type_trap.md` 仅为指针 | 正文已在 lessons.md | 删除指针；把正文随 lessons 目录化一起迁移 |
| `feedback_web_handler_debug_playbook.md` 与 CLAUDE.md/lessons.md 重叠 | 两侧都有 DOM 调试方法论 | 精简为纯协作流程（CDP 协议、probe 步骤），去除与铁律重复的内容 |

### 9.9 实施步骤（后续对话执行）

**已完成（本对话）：**
- [x] 归档项目 `.claude/memory/{dev,qa}` → `_archive_20260513/`（dev 19 个 + qa 6 个文件）
- [x] 归档 C 盘 `auto-memory/{dev,qa}` → `_archive_20260513/`
- [x] 上移 WEB Handler 5 铁律到 `JobsOfAndy/CLAUDE.md`
- [x] 删除 C 盘指针文件 `feedback_css_last_of_type_trap.md`
- [x] 精简 C 盘 `feedback_web_handler_debug_playbook.md` 为纯协作流程
- [x] 更新 C 盘 `MEMORY.md` 索引（≤50 行，3 条干净指针）
- [x] 从 `dev.json`/`dev2.json`/`qa.json` 移除无效的相对路径 `autoMemoryDirectory`
- [x] `lessons.md` 升级为 `lessons/` 目录（README.md + 事件复盘文件）
- [x] 更新 CLAUDE.md 信息路由表，WEB Handler 规则来源指向自身

**未完成（可选，v1.4）：**
- [ ] 创建 `.claude/rules/` 目录（暂无路径特定规则需求）

---

## 10. 后续待办

### 已完成（v1.5）
- [x] 阶段 1 目录整顿全部完成
- [x] **阶段 2 仓库拆分全部完成** — 9 个项目拆为独立仓库 + submodule
- [x] libs 改造为 pip 包（pyproject.toml + src/ layout）
- [x] 所有项目 import 路径更新（`from libs import xxx`）
- [x] GitHub 仓库创建及推送
- [x] 元仓库 submodule 配置 + .gitignore/CLAUDE.md 更新

### 待完成
- [ ] **低优先级**：cc4dev/cc4qa 启动脚本陈旧引用清理（settings.shared_dev.json / current.json）
- [ ] **可选**：创建 `.claude/rules/` 目录