# Claude实例配置说明

## 概述
本配置创建了两个专用的Claude实例，可通过PowerShell快速启动：

1. **cc4qa** - 测试实例：与当前运行的Claude实例保持相同的环境变量和记忆系统
2. **cc4dev** - 开发实例：与WSL下的cc4feishu实例共享记忆系统

## 文件结构

### 配置文件
- `D:\OpenClaw\JobsOfAndy\.claude\settings.local.json` - 当前实例配置
- `D:\OpenClaw\JobsOfAndy\.claude\settings.current.json` - 当前配置副本（cc4qa使用）
- `D:\OpenClaw\JobsOfAndy\.claude\settings.shared_dev.json` - 共享开发配置（cc4dev使用）
- `D:\OpenClaw\JobsOfAndy\.claude\settings.qa.json` - 测试配置（备用）

### 记忆目录
- `C:\Users\buanan\.claude\projects\D--OpenClaw\memory\dev\` - 当前实例记忆（cc4qa使用）
- `C:\Users\buanan\.claude\projects\D--OpenClaw\memory\qa\` - 测试记忆（备用）
- `D:\OpenClaw\JobsOfAndy\.claude\sync\memory\dev\` - 共享开发记忆（cc4dev使用，与WSL共享）

### 启动脚本
- `D:\OpenClaw\cc4qa.ps1` - PowerShell测试实例脚本
- `D:\OpenClaw\cc4dev.ps1` - PowerShell开发实例脚本  
- `D:\OpenClaw\cc4qa.bat` - 批处理测试实例包装器
- `D:\OpenClaw\cc4dev.bat` - 批处理开发实例包装器
- `D:\OpenClaw\install_claude_aliases.ps1` - 安装命令到PowerShell配置文件
- `D:\OpenClaw\install_claude_commands.bat` - 安装批处理文件

## 安装和使用

### 方法一：使用批处理文件（最简单）
```cmd
cd D:\OpenClaw
cc4qa.bat    # 启动测试实例
cc4dev.bat   # 启动开发实例
```

### 方法二：安装到PowerShell（推荐）
```powershell
cd D:\OpenClaw
.\install_claude_commands.bat
```

安装后重启PowerShell，然后可以直接使用：
```powershell
cc4qa    # 启动测试实例
cc4dev   # 启动开发实例

# 查看帮助
cc4qa -Help
cc4dev -Help
```

### 方法三：直接运行PowerShell脚本
```powershell
cd D:\OpenClaw
.\cc4qa.ps1    # 启动测试实例
.\cc4dev.ps1   # 启动开发实例
```

## 实例特性

### cc4qa（测试实例）
- **环境变量**：与当前运行的Claude实例完全相同
- **记忆系统**：与当前实例使用相同的记忆目录
- **配置文件**：使用当前配置的副本（`settings.current.json`）
- **记忆目录**：`C:\Users\buanan\.claude\projects\D--OpenClaw\memory\dev\`
- **用途**：测试、验证、质量保证

### cc4dev（开发实例）
- **记忆共享**：与WSL cc4feishu实例共享记忆
- **记忆目录**：`.claude/sync/memory/dev/`（项目相对路径）
- **WSL路径**：`/mnt/d/OpenClaw/JobsOfAndy/.claude/sync/memory/dev/`
- **配置文件**：`settings.shared_dev.json`
- **用途**：开发、编码、与WSL协作

## 工作原理

### 配置切换
启动脚本会：
1. 备份当前 `settings.local.json`
2. 应用对应实例的配置
3. 启动Claude
4. 退出时恢复原始配置

### 记忆同步
- **cc4dev**：使用项目内的共享目录，WSL实例可直接访问
- **cc4qa**：使用用户目录中的标准记忆位置

## 验证配置

### 检查记忆目录
```powershell
# 测试实例记忆
ls C:\Users\buanan\.claude\projects\D--OpenClaw\memory\dev\

# 开发实例共享记忆  
ls D:\OpenClaw\JobsOfAndy\.claude\sync\memory\dev\
```

### 检查配置文件
```powershell
# 当前配置
cat D:\OpenClaw\JobsOfAndy\.claude\settings.local.json | jq .

# 测试实例配置
cat D:\OpenClaw\JobsOfAndy\.claude\settings.current.json | jq .

# 开发实例配置
cat D:\OpenClaw\JobsOfAndy\.claude\settings.shared_dev.json | jq .
```

## 故障排除

### 1. 命令未找到
- 运行安装脚本：`.\install_claude_commands.bat`
- 重启PowerShell
- 运行：`. $PROFILE` 重新加载配置文件

### 2. 记忆不共享
- 确认WSL实例使用正确路径：`/mnt/d/OpenClaw/JobsOfAndy/.claude/sync/memory/dev/`
- 检查文件权限：确保WSL可以读写Windows文件

### 3. 配置错误
- 检查JSON语法：`python -m json.tool .claude/settings.local.json`
- 确保备份/恢复机制正常工作

## 扩展配置

### 自定义环境变量
编辑对应的配置文件中的 `env` 部分：
```json
"env": {
  "CLAUDE_ROLE": "dev",
  "OTHER_VAR": "value"
}
```

### 添加Hook
编辑配置文件中的 `hooks` 部分，添加自定义命令。

## 注意事项

1. **并发运行**：可以同时运行cc4qa和cc4dev实例
2. **配置隔离**：每个实例使用独立的配置，互不干扰
3. **记忆持久化**：记忆文件会随着使用不断积累
4. **WSL协作**：确保WSL实例正确配置共享记忆路径
5. **备份机制**：脚本会自动备份和恢复原始配置