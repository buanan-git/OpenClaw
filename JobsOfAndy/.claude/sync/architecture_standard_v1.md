# OpenClaw 仓库架构规范 v1

> **版本**: 1.1 | **生成日期**: 2026-05-09 | **更新**: 新增 §7 角色设计规范（5 种角色模板 + 角色 vs 项目划分）
> **目的**: 定义仓库目录结构、多实例架构、Git 方案的整体规范，约束所有后续 AI 行为
> **治理**: 本规范的核心设计原则和目录约束修改须经用户显式确认

---

## 1. 归属原则（最重要的规则）

**凡内容与特定工程绑定的，放工程目录内；凡与实例身份/权限/记忆绑定的，放 `.claude/` 下。**

这条原则决定所有文件的归宿。没有例外，不预留泛化空间。

当前判定：
- `sync/`（token.json, communication.log, check_signal.py 等）→ **MultiLLMSearch 专用，放 `MultiLLMSearch/sync/`**
- `settings/`, `permissions/`, `memory/` → **实例级别，放 `.claude/`**

---

## 2. Git 方案：元仓库 + Submodule 独立子仓库（方案 C）

```
D:\OpenClaw/  ← 元仓库（OpenClaw-collab）
├── .git/
├── .gitignore
├── .github/
│
├── 框架文件（OpenClaw 身份定义）
├── 启动脚本（bat/ps1/sh）
├── OpenclawBackup/         ← 备份（保持原位）
│
├── JobsOfAndy/             ← 元仓库工作目录
│   ├── .claude/            ← 实例级配置（仅 settings/permissions/memory/cron）
│   ├── MultiLLMSearch/     ← submodule → 独立仓库（含 sync/）
│   ├── BaiduOKR_WeeklyReport/ ← submodule
│   ├── ABPltf/             ← submodule
│   ├── libs/               ← submodule
│   └── ...                 ← 其他工程 submodule
│
└── 其他目录（ClaudeCode相关/ 暂不处理）
```

**关键规则**:
- 元仓库管理：框架文件、启动脚本、实例级 `.claude/` 配置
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
├── AGENTS.md                        ← OpenClaw 框架（不动）
├── IDENTITY.md
├── SOUL.md
├── TOOLS.md
├── USER.md
├── HEARTBEAT.md
├── CLAUDE_INSTANCES_README.md
├── .openclaw
│
├── install_claude_commands.bat      ← 安装脚本（不动）
├── install_claude_aliases.ps1
│
├── cc4dev.bat                       ← 启动快捷方式（根保留）
├── cc4dev.ps1
├── cc4qa.bat
├── cc4qa.ps1
├── start_cc4dev.bat
├── start_cc4dev.sh
├── start_cc4qa.bat
├── start_cc4qa.sh
│
├── OpenclawBackup/                  ← 备份（原位不动）
├── ClaudeCode相关/                   ← 暂不处理
│
└── JobsOfAndy/                      ← 实际工作目录（见 §3.2）
```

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
│   ├── permissions/                 ★ 权限策略（与 settings 解耦）
│   │   ├── base.json                ← 所有实例共享基础权限
│   │   ├── dev.permissions.json
│   │   ├── dev2.permissions.json
│   │   └── qa.permissions.json
│   │
│   ├── memory/                      ★ 实例记忆，按角色隔离
│   │   ├── dev/
│   │   ├── qa/
│   │   └── [新实例]/
│   │
│   └── scheduled_tasks.json         ← cron 调度（实例共享）
│
├── CLAUDE.md                        ← 全局指南
│
├── 工程项目（扁平平铺）
│   ├── MultiLLMSearch/              ★ submodule → 独立仓库
│   │   ├── sync/                    ★★ 协作系统随工程走（非 .claude/ 下）
│   │   │   ├── token.json           ← dev/qa 状态机
│   │   │   ├── communication.log    ← 协作日志
│   │   │   ├── coordination_v3.md   ← 协作架构文档
│   │   │   ├── check_signal.py      ← 信号检测
│   │   │   ├── claude_focus.py
│   │   │   ├── claude_launcher.py
│   │   │   ├── claude_ps.py
│   │   │   ├── uat_browser_port.txt
│   │   │   ├── README.md
│   │   │   ├── backup_libs_git/     ← libs 独立仓库备份（原位）
│   │   │   ├── archive/             ← v2.5 归档（原位）
│   │   │   ├── backup/              ← 旧文件备份（原位）
│   │   │   └── chrome_uat_data/     ← QA 浏览器数据
│   │   │
│   │   ├── releaseLog/              ★ 从根迁入
│   │   ├── release/
│   │   └── ...
│   │
│   ├── BaiduOKR_WeeklyReport/
│   ├── ABPltf/
│   ├── workLog/
│   ├── IDCCheckLIst/
│   ├── DevManagementPlatform/
│   ├── OfficalRelease/
│   └── MsgCenter/                   ★ 从 D:\OpenClaw\msgCenter/ 迁入
│
├── libs/                            ← 共享库（submodule → 独立仓库）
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
├── [待归集：移入 tools/ 保留]
│   ├── extract_det.py               → tools/claude_token/
│   ├── test_agent_simple.py         → tools/
│   ├── test_build_executor.py       → tools/
│   ├── test_build_final.py          → tools/
│   ├── win_conpty.py                → tools/
│   ├── check_claude_instance.sh     → tools/launch/
│   ├── debug_accumulated.txt        → 分析后决定
│   ├── debug_relay.txt              → 分析后决定
│   ├── null                         → 删除
│
├── [待归集：移入工程目录]
│   ├── releaseLog/                  → MultiLLMSearch/releaseLog/
│   ├── releaseLog_old/              → MultiLLMSearch/releaseLog_old/
│   ├── DevManagementPlatform.zip    → DevManagementPlatform/ 或删除
│   └── tempBuildOfGithub/           → 分析后决定
│
├── [待清理：移入 logs/]
│   ├── relay.log
│   ├── relay_output.log
│   ├── server_output.log
│   └── sync_monitor.log
│
└── [待清理]
    ├── cc4dev.bat（根目录已保留，JobsOfAndy/ 副本删除）
    ├── cc4qa.bat（同上）
    └── __pycache__/（删除）
```

### 3.3 目录分类约束矩阵

| 分类 | 目录 | 归属层级 | 是否提交 Git | 清理规则 |
|------|------|---------|-------------|---------|
| 工程项目 | `{ProjectName}/` | JobsOfAndy | 是（子模块） | 各工程独立维护 |
| 协作系统 | `MultiLLMSearch/sync/` | 工程内 | 是（子模块） | 随 MultiLLMSearch 移动 |
| 共享库 | `libs/` | JobsOfAndy | 是（子模块） | 不重复拷贝 |
| 实例配置 | `.claude/settings/` | JobsOfAndy | 是（元仓库） | 每个实例一个文件 |
| 权限策略 | `.claude/permissions/` | JobsOfAndy | 是（元仓库） | 独立于 settings |
| 实例记忆 | `.claude/memory/` | JobsOfAndy | 是（元仓库） | 按角色隔离 |
| 开发工具 | `tools/` | JobsOfAndy | 是（元仓库） | 按功能分类 |
| 运行时日志 | `logs/` | JobsOfAndy | 否（.gitignore） | 定期清理 |
| 临时实验 | `temp/` | JobsOfAndy | 否（.gitignore） | 用完即删 |
| 浏览器数据 | `chrome_data*/` | JobsOfAndy | 否（.gitignore） | 不进入版本控制 |

### 3.4 当前 vs 规范后对比（文件归宿变化）

| 文件 | 当前位置 | 规范后位置 | 理由 |
|------|---------|-----------|------|
| token.json | `.claude/sync/` | `MultiLLMSearch/sync/` | MultiLLMSearch 协作专用 |
| communication.log | `.claude/sync/` | `MultiLLMSearch/sync/` | 同上 |
| coordination_v3.md | `.claude/sync/` | `MultiLLMSearch/sync/` | 同上 |
| check_signal.py | `.claude/sync/` | `MultiLLMSearch/sync/` | 同上 |
| claude_launcher.py | `.claude/sync/` | `MultiLLMSearch/sync/` | 同上（MultiLLMSearch 构建用） |
| claude_focus.py | `.claude/sync/` | `MultiLLMSearch/sync/` | 同上 |
| claude_ps.py | `.claude/sync/` | `MultiLLMSearch/sync/` | 同上 |
| settings.local.json | `.claude/` | `.claude/settings/dev.json` | 实例身份配置 |
| settings.local.qa.json | `.claude/` | `.claude/settings/qa.json` | 实例身份配置 |
| memory/dev/ | `.claude/sync/memory/dev/` | `.claude/memory/dev/` | 实例记忆，非 sync 子集 |
| memory/qa/ | `.claude/sync/memory/qa/` | `.claude/memory/qa/` | 同上 |

---

## 4. 多实例架构规范

### 4.1 实例身份与配置

每个 Claude 实例通过三个要素唯一标识：

```
1. settings 文件     → .claude/settings/{role}.json     （身份/环境）
2. permissions 文件  → .claude/permissions/{role}.json  （权限策略）
3. memory 目录       → .claude/memory/{role}/           （持久记忆）
```

settings 与 permissions 分离的原因：
- settings 决定"我是谁"（身份、环境变量、hooks）
- permissions 决定"我能做什么"（允许/禁止的 tool 操作）
- 同一身份可搭配不同权限（如 dev 实例可在调试时加载更宽松的权限文件）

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
  "autoMemoryDirectory": ".claude/memory/dev"
}
```

### 4.3 启动方式

```bash
claude --settings ".claude/settings/dev.json"           # cc4dev
claude --settings ".claude/settings/dev2.json"          # cc4dev2
claude --settings ".claude/settings/qa.json"            # cc4qa
```

`tools/launch/` 下提供 .bat 快捷脚本，`D:\OpenClaw\` 根目录保留同名快捷方式指向它们。

### 4.4 当前实例定义

| 实例 | Role | 职责 | settings | permissions | memory |
|------|------|------|----------|------------|--------|
| cc4dev | dev | 开发/分析/报告 | `settings/dev.json` | `permissions/dev.json` | `memory/dev/` |
| cc4dev2 | dev | 副开发实例 | `settings/dev2.json` | `permissions/dev2.json` | `memory/dev/` |
| cc4qa | qa | 测试/分析 | `settings/qa.json` | `permissions/qa.json` | `memory/qa/` |

---

## 5. Git 迁移方案

### 5.1 阶段 1：目录整顿（当前对话执行）

- [ ] 创建 `tools/` 分类目录，归集散落脚本
- [ ] 创建 `logs/`、`temp/` 目录，配置 `.gitignore`
- [ ] 迁移 `releaseLog/` 到 `MultiLLMSearch/`
- [ ] 迁移 `msgCenter/` 从 `D:\OpenClaw\` 根到 `JobsOfAndy/`
- [ ] 迁移 `sync/` 从 `.claude/` 到 `MultiLLMSearch/`
- [ ] 迁移 `memory/` 从 `.claude/sync/` 到 `.claude/`
- [ ] 拆分 settings 与 permissions 文件
- [ ] 清理归档 `D:\OpenClaw\.claude/sync/` 废弃 WSL 文件
- [ ] 删除 `null`、`__pycache__/` 等残留

### 5.2 阶段 2：仓库拆分（后续独立对话执行）

- 创建独立仓库（各工程独立 repo）
- 用 `git subtree split` 提取各工程独立历史（保留 commit 历史）
- 配置元仓库 submodule 引用
- 更新所有路径引用（代码中的 `sys.path`、launcher 路径等）

### 5.3 阶段 3：AI 行为固化（与阶段 2 并行）

- 更新 `CLAUDE.md` 加入目录规范约束
- 更新 `coordination_v3.md` 中的路径引用（`.claude/sync/` → `MultiLLMSearch/sync/`）
- 更新 `check_signal.py` 中的 `TOKEN_FILE` 路径
- 更新 cc4dev/cc4qa 启动脚本中的路径引用
- 在 memory 中记录安全操作规范

---

## 6. 约束规则（AI 行为红线）

### 6.1 目录约束

1. **不准在 JobsOfAndy/ 根目录新建文件或目录**。新脚本必须放入 `tools/{category}/`，新工程创建子目录
2. **不准在 D:\OpenClaw\ 根目录新建工程**。新工程必须在 JobsOfAndy/ 下
3. **日志文件必须写在各工程内** 或 `logs/`，不准散落根目录
4. **临时实验脚本用完必须清理** 或移入 `temp/`（.gitignore 不跟踪）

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
  "autoMemoryDirectory": ".claude/memory/architect",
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
  "autoMemoryDirectory": ".claude/memory/pm"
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
  "autoMemoryDirectory": ".claude/memory/dev",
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
  "autoMemoryDirectory": ".claude/memory/qa"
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
  "autoMemoryDirectory": ".claude/memory/devops"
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
  → settings（身份）+ permissions（权限）+ memory（经验）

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
5. **settings 与 permissions 分离** — 同一角色可加载不同权限策略（dev 平时严格，调试时宽松）
6. **新增角色不需要修改协同框架** — token.json 的 4 状态、communication.log 的格式均与角色无关

---

## 8. 后续待办

- [ ] 阶段 1：目录整顿（当前对话执行）
- [ ] 阶段 2：仓库拆分（独立对话执行）
- [ ] 阶段 3：AI 行为固化
- [ ] 更新 CLAUDE.md 加入本规范核心内容
- [ ] 更新 coordination_v3.md 路径引用的 `.claude/sync/` → `MultiLLMSearch/sync/`
- [ ] 更新 check_signal.py、claude_launcher.py 等文件中的硬编码路径