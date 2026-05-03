# CronCreate 协同架构

## 架构

```
cc4qa (Windows)                              cc4feishu (WSL)
     │                                             │
     │  CronCreate (每3分钟, durable)               │  CronCreate (每5分钟, durable)
     │  检查 wsl_status.json                       │  检查 windows_status.json
     │                                             │
     │  ┌─ wsl.cycle_count >                       │  ┌─ win.cycle_count >
     │  │  windows.last_processed_wsl_cycle?        │  │  wsl.last_processed_win_cycle?
     │  │  → python polling_daemon.py               │  │  → 分析测试结果
     │  │     build-and-test                        │  │  → 修复代码
     │  │  → win.cycle_count += 1                   │  │  → wsl.cycle_count += 1
     │  │  → win.task_status =                      │  │  → wsl.task_status =
     │  │    "test_completed"                       │  │    "code_ready"
     │  └───────────────────────────────────────    │  └────────────────────────
```

## 防重入：cycle_count 单调递增

不用锁。每轮完成时 cycle_count += 1，触发条件是比较对方 cycle_count 与本地记录的上次已处理值：

| 条件 | Windows 触发 | WSL 触发 |
|------|-------------|---------|
| 触发条件 | `wsl.cycle_count > windows.last_processed_wsl_cycle` | `win.cycle_count > wsl.last_processed_win_cycle` |
| 完成后 | `windows.last_processed_wsl_cycle = wsl.cycle_count` | `wsl.last_processed_win_cycle = win.cycle_count` |
| 自身加一 | `windows.cycle_count += 1` | `wsl.cycle_count += 1` |

## 状态文件

### wsl_status.json（WSL 写，Windows 读）
- `task_status`: waiting / analyzing / code_ready / completed
- `cycle_count`: 当前循环次数
- `last_processed_win_cycle`: 上次已处理的 Windows 循环号
- `code_changes`: 修改的文件列表和变更摘要

### windows_status.json（Windows 写，WSL 读）
- `task_status`: waiting / packaging / testing / test_completed / build_failed / test_failed
- `cycle_count`: 当前循环次数
- `last_processed_wsl_cycle`: 上次已处理的 WSL 循环号
- `shared_data.test_results`: 测试结果摘要

## 配置命令

### Windows 侧（cc4qa）

```python
CronCreate(
  cron="*/3 * * * *",
  durable=true,
  prompt="""
读 D:\\OpenClaw\\JobsOfAndy\\.claude\\sync\\wsl_status.json 和 windows_status.json。
若 wsl.cycle_count > windows.last_processed_wsl_cycle 且 windows.task_status 不为 packaging 和 testing：
  1. 设 windows.task_status = "packaging"
  2. cd D:\\OpenClaw\\JobsOfAndy\\MultiLLMSearch && python .claude\\sync\\polling_daemon.py build-and-test
  3. windows.last_processed_wsl_cycle = wsl.cycle_count
  4. windows.cycle_count += 1
  5. windows.task_status = "test_completed"
  6. 追加 communication.log
否则回复 "skip"
"""
)
```

### WSL 侧（cc4feishu）

```python
CronCreate(
  cron="*/5 * * * *",
  durable=true,
  prompt="""
读 /mnt/d/OpenClaw/JobsOfAndy/.claude/sync/windows_status.json 和 wsl_status.json。
若 windows.cycle_count > wsl.last_processed_win_cycle 且 wsl.task_status 不为 analyzing：
  1. 设 wsl.task_status = "analyzing"
  2. 分析 windows.shared_data.test_results，定位根因
  3. 修改代码
  4. wsl.last_processed_win_cycle = windows.cycle_count
  5. wsl.cycle_count += 1
  6. wsl.task_status = "code_ready"
  7. 填充 code_changes
  8. 追加 communication.log
否则回复 "skip"
"""
)
```

## 工具脚本

`polling_daemon.py` — 单次执行工具，被 CronCreate 调用：

```bash
python polling_daemon.py build-and-test   # 打包 + 性能测试
python polling_daemon.py build-on-mac     # macOS 远程打包（可选）
python polling_daemon.py status           # 查看两侧状态
```

## 状态转换图

```
wsl: waiting
  → [WSL-CronCreate] analyzing → code_ready, cycle_count++
                              ↓
              wsl.cycle_count > windows.last_processed_wsl_cycle
                              ↓
  → [Win-CronCreate] packaging → testing → test_completed, cycle_count++
                                          ↓
                   win.cycle_count > wsl.last_processed_win_cycle
                                          ↓
                          回到顶部（下一轮）
```

## 规则

- **状态文件是唯一通信介质**
- **cycle_count 防重入**：无需锁机制
- **libs/ 唯一源头**：共享库在 `libs/` 修改，不产生重复副本
- **用户可见**：所有操作在 Claude CLI 中执行，可随时干预
- **CronCreate durable:true**：配置一次，重启后自动恢复