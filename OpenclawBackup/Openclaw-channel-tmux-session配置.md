# OpenClaw Agent 快捷命令与 Claude Code tmux 控制手册

## 📋 概述

本手册记录 OpenClaw agents 的快捷命令，以及通过 tmux 远程控制 Claude Code 的方法。

**架构：**
```
飞书/钉钉 App ←→ OpenClaw ←→ tmux ←→ Claude Code
```

---

## 🚀 快捷命令一览

| 命令 | 用途 | 类型 |
|------|------|------|
| `feishu-tui` | OpenClaw TUI → feishu-helper agent | OpenClaw TUI |
| `ding-tui` | OpenClaw TUI → ding-helper agent | OpenClaw TUI |
| `cc4feishu` | tmux attach → Claude Code feishu 会话 | Claude Code |
| `cc4ding` | tmux attach → Claude Code ding 会话 | Claude Code |

---

## 🖥️ OpenClaw TUI 命令

### feishu-tui

连接到 feishu-helper agent 的 OpenClaw TUI。

**文件位置：** `~/.npm-global/bin/feishu-tui`

```bash
#!/bin/bash
# feishu-tui - Quick TUI for feishu-helper agent
exec openclaw tui --session "agent:feishu-helper:main" "$@"
```

**用法：**
```bash
feishu-tui              # 打开 feishu-helper TUI
feishu-tui --deliver    # 启用消息投递
feishu-tui --message "你好"  # 发送初始消息
```

---

### ding-tui

连接到 ding-helper agent 的 OpenClaw TUI。

**文件位置：** `~/.npm-global/bin/ding-tui`

```bash
#!/bin/bash
# ding-tui - Quick TUI for ding-helper agent
exec openclaw tui --session "agent:ding-helper:main" "$@"
```

**用法：**
```bash
ding-tui              # 打开 ding-helper TUI
ding-tui --deliver    # 启用消息投递
ding-tui --message "你好"  # 发送初始消息
```

---

## 🔧 Claude Code tmux 命令

### cc4feishu

连接或创建 Claude Code feishu 会话的 tmux 实例。

**文件位置：** `~/.npm-global/bin/cc4feishu`

```bash
#!/bin/bash
# cc4feishu - Attach to Claude Code session for feishu-helper via tmux
if tmux -L cc4feishu has-session -t cc4feishu 2>/dev/null; then
    exec tmux -L cc4feishu attach -t cc4feishu
else
    exec tmux -L cc4feishu new-session -s cc4feishu claude
fi
```

**用法：**
```bash
cc4feishu    # 连接到 Claude Code feishu 会话
```

---

### cc4ding

连接或创建 Claude Code ding 会话的 tmux 实例。

**文件位置：** `~/.npm-global/bin/cc4ding`

```bash
#!/bin/bash
# cc4ding - Attach to Claude Code session for ding-helper via tmux
if tmux -L cc4ding has-session -t cc4ding 2>/dev/null; then
    exec tmux -L cc4ding attach -t cc4ding
else
    exec tmux -L cc4ding new-session -s cc4ding claude
fi
```

**用法：**
```bash
cc4ding    # 连接到 Claude Code ding 会话
```

---

## 📊 Session 与 Claude 实例绑定

| OpenClaw Session | tmux Socket | tmux Session | 工作目录 |
|------------------|-------------|--------------|----------|
| `agent:feishu-helper:main` | `cc4feishu` | `cc4feishu` | `/home/baa` |
| `agent:ding-helper:main` | `cc4ding` | `cc4ding` | `/mnt/d/openclaw/jobsofandy` |

---

## 📱 指令前缀说明

在飞书/钉钉客户端发送消息时，使用前缀区分目标：

| 前缀 | 目标 | 示例 |
|------|------|------|
| `/cc xxx` | Claude Code | `/cc 修复这个bug` |
| `/cc状态` | 查看 Claude 输出 | `/cc状态` |
| `/cc确认` | 确认提示 (发送 y) | `/cc确认` |
| `/cc选择2` | 选择选项 2 | `/cc选择2` |
| `/cc中断` | 中断任务 (Ctrl+C) | `/cc中断` |
| `/cc退出` | 退出 Claude (Ctrl+D) | `/cc退出` |
| `/cc清屏` | 清屏 | `/cc清屏` |
| 无前缀 | OpenClaw agent | `今天天气怎么样` |

**工作原理：** `cc-router` hook 拦截消息，检测 `/cc` 前缀后路由到对应的 tmux Claude Code 实例。

---

## 📱 tmux 远程控制

### 通过 tmux 发送指令

**feishu-helper 实例：**
```bash
# 发送文本到 Claude
tmux -L cc4feishu send-keys -t cc4feishu -l -- "你的任务内容"
sleep 0.1
tmux -L cc4feishu send-keys -t cc4feishu Enter

# 捕获输出（最近 50 行）
tmux -L cc4feishu capture-pane -t cc4feishu -p -S -50

# 捕获完整 scrollback
tmux -L cc4feishu capture-pane -t cc4feishu -p -S -
```

**ding-helper 实例：**
```bash
# 发送文本到 Claude
tmux -L cc4ding send-keys -t cc4ding -l -- "你的任务内容"
sleep 0.1
tmux -L cc4ding send-keys -t cc4ding Enter

# 捕获输出（最近 100 行）
tmux -L cc4ding capture-pane -t cc4ding -p -S -100
```

### 常用 tmux 控制命令

```bash
# 检查会话是否存在
tmux -L cc4feishu has-session -t cc4feishu 2>/dev/null && echo "exists" || echo "not found"

# 列出所有会话
tmux -L cc4feishu list-sessions

# 发送特殊按键
tmux -L cc4feishu send-keys -t cc4feishu C-c     # Ctrl+C (中断)
tmux -L cc4feishu send-keys -t cc4feishu C-d     # Ctrl+D (EOF/退出)
tmux -L cc4feishu send-keys -t cc4feishu Escape  # Esc

# 确认提示（发送 y）
tmux -L cc4feishu send-keys -t cc4feishu 'y' Enter

# 选择选项 N
tmux -L cc4feishu send-keys -t cc4feishu '2' Enter

# 检查是否等待用户输入
tmux -L cc4feishu capture-pane -t cc4feishu -p | tail -10 | grep -E "❯|Yes.*No|proceed|permission|continue|Enter to confirm"
```

### tmux 会话操作

| 操作 | 按键/命令 |
|------|----------|
| 分离会话（保持运行） | `Ctrl+B` 然后 `D` |
| 创建新窗口 | `Ctrl+B` 然后 `C` |
| 切换窗口 | `Ctrl+B` 然后 `N` |
| 退出 Claude | `/exit` 或 `Ctrl+D` |

---

## 🔄 双端控制场景

除了通过飞书/钉钉远程控制，你也可以直接在 WSL 终端操作同一个 Claude 实例。

| 场景 | 操作方式 |
|------|---------|
| 本地开发，需要快速交互 | `cc4feishu` 或 `cc4ding` 直接进入 |
| 外出/手机，远程查看 | 飞书/钉钉发送状态查询指令 |
| 外出/手机，发送任务 | 飞书/钉钉发送任务指令 |
| 临时离开电脑 | 按 `Ctrl+B` `D` 分离，稍后远程查看 |

**注意：** 远程和本地同时操作可能导致输入冲突，建议错开使用。

---

## 🔍 环境检查

```bash
# 一键检查所有环境
echo "=== 环境检查 ==="
echo "Claude CLI: $(claude --version 2>/dev/null || echo '未安装')"
echo "tmux: $(tmux -V 2>/dev/null || echo '未安装')"
echo "OpenClaw Gateway: $(openclaw gateway status 2>/dev/null | grep 'Runtime' | head -1)"
echo ""
echo "=== tmux 会话状态 ==="
tmux -L cc4feishu list-sessions 2>/dev/null || echo "cc4feishu: 无会话"
tmux -L cc4ding list-sessions 2>/dev/null || echo "cc4ding: 无会话"
```

---

## 🐛 故障排查

### 问题：tmux 会话不存在

**症状：** `error connecting to /tmp/tmux-...`

**解决：**
```bash
# 使用快捷命令自动创建
cc4feishu
# 或手动创建
tmux -L cc4feishu new-session -s cc4feishu claude
```

### 问题：Claude Code 无响应

**检查步骤：**
```bash
# 1. 检查进程
ps aux | grep claude

# 2. 检查 tmux 会话
tmux -L cc4feishu list-sessions

# 3. 捕获当前输出
tmux -L cc4feishu capture-pane -t cc4feishu -p | tail -30
```

### 问题：飞书/钉钉消息无响应

**检查步骤：**
```bash
# 1. 检查 OpenClaw 状态
openclaw gateway status

# 2. 查看日志
openclaw logs --follow
```

### 问题：WSL 网络中断

**解决：**
```bash
# 在 Windows PowerShell 中执行
wsl --shutdown
# 然后重新打开 WSL
```

---

## 📝 命令速查表

### 快捷命令

| 命令 | 功能 |
|------|------|
| `feishu-tui` | 进入 feishu-helper TUI |
| `ding-tui` | 进入 ding-helper TUI |
| `cc4feishu` | 进入 Claude Code feishu 会话 |
| `cc4ding` | 进入 Claude Code ding 会话 |

### 飞书/钉钉指令前缀

| 前缀 | 功能 |
|------|------|
| `/cc xxx` | 发送任务到 Claude Code |
| `/cc状态` | 查看 Claude 输出 |
| `/cc确认` | 确认 (y) |
| `/cc选择N` | 选择选项 N |
| `/cc中断` | 中断 (Ctrl+C) |
| 无前缀 | OpenClaw agent 处理 |

### tmux 控制

| 命令 | 功能 |
|------|------|
| `tmux -L <socket> capture-pane -t <session> -p \| tail -20` | 查看状态 |
| `tmux -L <socket> send-keys -t <session> -l -- "text"` | 发送文本 |
| `tmux -L <socket> send-keys -t <session> Enter` | 发送回车 |
| `tmux -L <socket> send-keys -t <session> C-c` | 中断 (Ctrl+C) |
| `tmux -L <socket> send-keys -t <session> 'y' Enter` | 确认 |

---

## 🔗 相关文件

- 本手册：`~/.openclaw/workspace/memory/shortcuts.md`
- tmux skill：`~/.npm-global/lib/node_modules/openclaw/skills/tmux/SKILL.md`
- feishu-helper TOOLS：`~/.openclaw/workspace-feishu/TOOLS.md`
- ding-helper TOOLS：`~/.openclaw/workspace-ding/TOOLS.md`

---

*创建时间：2026-03-23*
*版本：2.0（整合 feishu-tmux-claude-manual.md）*
