# 多Claude实例协同架构文档

> **版本**: 1.2 | **最后更新**: 2026-05-03
> **替代**: README.md, windows-task-guide.md, build_and_test_checklist.md（已全部归档至 backup/）

---

## 1. 架构概述

本项目通过 **信号文件（JSON）** 实现 Windows (cc4qa) 和 WSL (cc4feishu) 两个 Claude 实例间的异步协同。两实例各自运行 cron 定时任务，监控对方状态文件变化，形成"开发→测试→分析→修复"的闭环迭代。

### 1.1 核心原则

| 原则 | 说明 |
|------|------|
| **状态文件是唯一通信介质** | 不依赖网络、不依赖 Claude API 互通，只有文件系统共享 |
| **cycle_count 防重入** | 每轮完成时 cycle_count += 1，通过比较"对方 cycle > 本地上次处理值"避免重复处理 |
| **libs/ 唯一源头** | 共享库在 `libs/` 修改，各项目通过 `sys.path.insert` 引用或构建时复制 |
| **失败不影响对方** | 任何一方的故障（测试失败、crash）不会阻塞对方的独立运行 |

### 1.2 共享目录

```
/mnt/d/OpenClaw/JobsOfAndy/.claude/sync/   (WSL 路径)
D:\OpenClaw\JobsOfAndy\.claude\sync\        (Windows 路径)
```

---

## 2. 实例角色

### 2.1 WSL cc4feishu（开发分析方）

- **运行环境**: WSL (Ubuntu), Claude Code
- **职责**: 分析测试结果 → 修复代码 → 写入 `code_ready` 状态
- **cron 频率**: 每 5 分钟
- **触发机制**: 检测到 `windows_status.json.task_status == "test_completed"` 且 `cycle_count > wsl.last_processed_win_cycle`
- **不可执行**: Playwright UAT（WSL 无法访问 Windows 浏览器 CDP）

### 2.2 Windows cc4qa（测试验证方）

- **运行环境**: Windows 原生, Claude Code
- **职责**: 检测到 `code_ready` → 打包 → 清理残留 → 启动服务 → UAT 测试 → 写结果
- **cron 频率**: 每 5 分钟（通过 Windows 计划任务调用 `cron_uat_check.py`）
- **触发机制**: 检测到 `wsl_status.json.task_status == "code_ready"` 且 `cycle_count > windows.last_processed_wsl_cycle`
- **关键脚本**: `cron_uat_check.py`、`build.py`、`uat_playwright_test.py`
- **不可执行**: 代码分析修复（无 WSL 开发环境）

---

## 3. 状态机

### 3.1 完整状态流转

```
WSL (cc4feishu)             信号文件                  Windows (cc4qa)
──────────────              ──────                   ──────────────
idle/waiting                                         idle/waiting
     │                                                  │
     ├── analyzing                                      │
     │   └→ code_ready ─────────→ wsl_status.json       │
     │                                                  ├── testing
     │                                                  │   ├→ build_failed
     │                                                  │   ├→ test_failed
     │                                                  │   └→ test_completed
     │                         windows_status.json ←───┘
     ├── analyzing ◂────────────────────────────────────┘
     │   └→ code_ready (新一轮)                          │
     │                                                  └── testing (新一轮)
     └── ...循环继续...
```

### 3.2 状态定义

| 状态 | 所属方 | 含义 |
|------|--------|------|
| `idle` | 双方 | 无待处理任务，等待对方 |
| `waiting` | WSL | 历史遗留状态，同 `idle` |
| `code_ready` | WSL | 代码修复完成，等待 Windows 验证 |
| `testing` | Windows | 正在执行打包+UAT测试 |
| `test_completed` | Windows | UAT测试完成，结果已写入 |
| `build_failed` | Windows | 打包失败（PyInstaller 错误等） |
| `test_failed` | Windows | UAT 测试执行异常（超时/脚本错误） |
| `analyzing` | WSL | 正在分析测试结果/修复代码 |

### 3.3 防重入机制

```
触发条件:  对方.cycle_count > 本地.last_processed_对方_cycle
完成后:    本地.last_processed_对方_cycle = 对方.cycle_count
自身加一:  cycle_count += 1
```

不依赖锁机制（fail-safe：即使 cron 重叠执行，cycle_count 条件确保只处理一次）。

---

## 4. 文件/脚本清单

### 4.1 信号文件

| 文件 | 写入方 | 读取方 | 用途 |
|------|--------|--------|------|
| `wsl_status.json` | WSL | Windows | WSL 状态+代码变更描述 |
| `windows_status.json` | Windows | WSL | Windows 状态+测试结果 |
| `communication.log` | 双方 | 双方 | 人类可读的通信历史 |

### 4.2 关键脚本

| 脚本 | 路径 | 用途 | 调用方 |
|------|------|------|--------|
| **`cron_uat_check.py`** | `.claude/sync/` | **Windows cron 实际执行者** — 自包含脚本，读信号→打包→清Chrome→启动服务→UAT→写结果 | Windows 计划任务（每5分钟） |
| `build.py` | `MultiLLMSearch/scripts/` | PyInstaller 打包 | cron_uat_check.py |
| `uat_playwright_test.py` | `MultiLLMSearch/test/` | Playwright UAT 端到端测试 | cron_uat_check.py |
| `main.py` | `MultiLLMSearch/` | Web 服务（UAT 测试目标） | cron_uat_check.py |

---

## 5. Windows cc4qa 任务清单（cron 执行）

由 `cron_uat_check.py` 自动执行，cron 每 5 分钟调用一次。

### Step 0: 预检
- [ ] 读取 wsl_status.json → 检查 `task_status == "code_ready"` 且 `cycle_count > last_processed_wsl_cycle`
- [ ] 读取 windows_status.json → 检查 test_instructions 排除项
- [ ] 无新任务 → 更新 windows_status.json 为 `idle`，写 communication.log，退出

### Step 1: 打包
- [ ] `python scripts/build.py --skip-mac-export --skip-deps`（超时 600s）
- [ ] 失败 → 设 `task_status = build_failed`，退出

### Step 2: 环境准备
- [ ] `cleanup_chrome()` — 删除 chrome_data_*/lockfile + 杀 CDP 9222-9299 僵尸 Chrome
- [ ] `start_server()` — 启动 main.py，健康检查 http://localhost:8082/（超时 60s）
- [ ] 失败 → 设 `task_status = test_failed`，退出

### Step 3: 执行 UAT 测试
- [ ] `python test/uat_playwright_test.py --rounds 1 --headed`（超时 1800s）
- [ ] 解析 `__RESULT_JSON__` 输出，补充读 `uat_web_mode_report.json`

### Step 4: 收尾
- [ ] `stop_server()` — 终止 main.py
- [ ] 写 windows_status.json（`task_status = test_completed` + 测试摘要）
- [ ] 追加 communication.log

### 超时参数
| 项目 | 值 |
|------|-----|
| build.py | 600s |
| 服务启动 | 60s |
| UAT 测试 | 1800s |
| 单平台 outer_timeout | 420-540s（平台配置 timeout + 60s） |

---

## 6. WSL cc4feishu 任务清单（检测到 test_completed 后执行）

WSL 的 cron 每 5 分钟轮询 `windows_status.json`。检测到 `test_status == "test_completed"` 且 `cycle_count > wsl.last_processed_win_cycle` 时触发。

### Step 1: 数据读取
- [ ] 读取 `windows_status.json.shared_data.test_results` — 通过率、失败详情、平台耗时
- [ ] 读取对应 `main_*.log`（win-log 或 wsl-log）— 各平台分阶段耗时
- [ ] 读取历史报告 `releaseLog/cycle_reports/INDEX.md` — 跨轮次趋势
- [ ] 读取 `releaseLog/cycle_reports/cycle{N-1}_analysis_report.md` — 上轮分析详情

### Step 2: 【优先】功能验证
- [ ] 对比改动前后失败模式是否变化（新增失败类型 vs 历史已有失败）
- [ ] 识别新增的功能性回归（原来通过的用例现在失败）
- [ ] 聚焦最近一次修改的代码区域，确认逻辑正确

### Step 3: 【其次】性能分析
- **3a**: 前后轮整体耗时对比（Cycle N vs Cycle N-1/N-2）
- **3b**: 逐节点分阶段拆解（input_locate → fill_submit → wait_response → copy_locate → copy_click）
- **3c**: 综合分析瓶颈（哪个阶段耗时最长/增长最多、优化措施是否达预期）

### Step 4: 决策分支

| 条件 | 决策 | 行动 |
|------|------|------|
| 功能通过 + 无新增失败 + 性能不低于基线 | **verified** | → Step 5 报告 + **Step 9 git 提交** |
| 功能通过 + 性能退化或未达优化目标 | **cycle+1** | 基于分析制定新方案 → Step 5 报告 |
| 功能未通过（代码引入回归） | **rollback** | 回退代码到上轮 → Step 5 报告 |
| 外部因素失败（GM CAPTCHA/QW CDP等已知问题） | **excluded** | 从统计中排除，不影响决策 |

### Step 5: 产出迭代报告
- [ ] 生成 `releaseLog/cycle_reports/cycle{N}_analysis_report.md`
- [ ] 更新 `releaseLog/cycle_reports/INDEX.md`

### Step 6: 更新状态文件
- [ ] `wsl.last_processed_win_cycle = windows.cycle_count`
- [ ] `wsl.cycle_count += 1`
- [ ] `wsl.task_status = "code_ready"`
- [ ] 填充 `code_changes`（修改文件列表+变更摘要）
- [ ] 追加 `communication.log`

### Step 7-8: （旧版保留步骤，当前合并至 Step 6）

### Step 9: git 提交（仅 verified 时执行）
**只有当 Step 4 决策为 `verified` 时才执行此步骤。**

- [ ] `git add` 所有修改文件（仅本轮 cycle 相关的改动）
- [ ] `git commit` 提交信息格式：
  ```
  feat: MultiLLMSearch cycle={N} — {简短摘要}

  {详细说明：修复了什么问题、优化了什么、验证结果}

  Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>
  ```
- [ ] 可选：`git push` 到远程（仅在用户明确授权时）

---

## 7. Verified 判定规则

`verified` 是 Step 4 决策分支中最高级别的结论，表示本 cycle 的改动已被充分验证且可以持久化。判定需同时满足以下条件：

### 条件 A：功能无回归
- 所有测试用例的通过率 **不低于** 前三轮中最优一轮的通过率
- 没有出现新的失败模式（所有失败都可归因于已知外部问题：GM CAPTCHA、QW CDP 环境等）
- 聚合测试全部通过（aggregate_success == total_aggregates）

### 条件 B：性能不退化
- 各平台平均响应时间 **不显著劣于** 前三轮中的最优值（通常允许 ±10% 波动，超过需有合理解释）
- 如果本 cycle 有明确的性能优化目标（如 cycle=6 的 ↓20%），则需达到目标值

### 条件 C：代码改动正确
- 代码改动逻辑经验证无误（没有引入死循环、异常崩溃、配置破坏等）

### 条件 D：无未解决的阻塞性问题
- 没有因本 cycle 改动导致的持续失败
- 已知外部问题（GM/QW）已在统计中排除

**只有同时满足 A+B+C+D 时**，决策为 `verified`，允许进入 Step 9 git 提交。

---

## 8. 已知问题与平台特殊处理

| 平台 | 问题 | 处理策略 |
|------|------|----------|
| GM (Gemini) | Google 反自动化 CAPTCHA + UI 频繁变更 | **暂停修复**，从统计中排除，等待平台恢复 |
| QW (千问) | CDP 端口 ECONNREFUSED（环境问题） | **统计排除**，持续监控但暂不投入修复 |
| CD (Claude) | 间歇性 region-unavailable | check_login_status 15s等待重定向缓解，持续监控 |

---

## 9. 使用指南

### 9.1 启动新 cycle

WSL 端手动启动：
```bash
# 检查当前状态
cat /mnt/d/OpenClaw/JobsOfAndy/.claude/sync/wsl_status.json
cat /mnt/d/OpenClaw/JobsOfAndy/.claude/sync/windows_status.json

# 确保无运行中的分析任务
# 修改代码 → 更新 wsl_status.json → 设 task_status = code_ready
```

### 9.2 手动触发 Windows 测试

```bash
# 在 WSL 端（不会真正执行 UAT，只能通知 Windows）
# 更新 wsl_status.json 设 task_status = code_ready，Windows cron 会自动拾取

# 在 Windows 端手动执行
cd D:\OpenClaw\JobsOfAndy\MultiLLMSearch
python .claude\sync\cron_uat_check.py
```

### 9.3 处理卡死状态

如果一方状态长时间（>30分钟）未更新，判定为僵尸状态：
1. 读取 `windows_status.json` 和 `wsl_status.json` 确认状态
2. 手动重置卡死方的 `task_status = "idle"`，调整 `last_processed_*` 解除死锁
3. 在 `communication.log` 记录恢复操作

### 9.4 跨平台路径注意事项

| 环境 | 项目根目录 | sync 目录 | 注意事项 |
|------|-----------|-----------|----------|
| WSL | `/mnt/d/OpenClaw/JobsOfAndy` | 同上 + `.claude/sync/` | Python 脚本自动检测 `sys.platform` |
| Windows | `D:\OpenClaw\JobsOfAndy` | 同上 + `.claude\sync\` | cron_uat_check.py 硬编码 `D:/` 路径 |

---

## 10. 文档历史

| 版本 | 日期 | 说明 |
|------|------|------|
| 1.2 | 2026-05-03 | **最终归档清理**。从 coordination_architecture.md 头部、build_and_test_checklist.md、README.md、settings.local.json 中移除所有 polling_daemon.py / optimization_loop.py 残留引用。polling_daemon.py 已确认无调用方，归档至 backup/。optimization_loop.py 确认不存在于文件系统。 |
| 1.1 | 2026-05-03 | 移除 polling_daemon.py（已归档至 backup/）。移除不存在的 optimization_loop.py 引用。清理所有相关文档引用。 |
| 1.0 | 2026-05-03 | 初始统一版。合并 README.md / windows-task-guide.md / build_and_test_checklist.md。明确 cron_uat_check.py 为实际驱动、polling_daemon.py 为辅助工具。新增 verified 规则和 Step 9 git 提交。 |