# 多Claude实例协同架构文档

> **版本**: 2.1 | **最后更新**: 2026-05-04
> **替代**: README.md, windows-task-guide.md, build_and_test_checklist.md（已全部归档至 backup/）
> **更新内容**: 新增有效基线定义（12.6节）、5阶段耗时拆解、detection_overhead_ms 指标、20%性能目标。更新报告模板（11.3节3b表格）和 Step 3b 节点拆解。

---

## 1. 架构概述

本项目通过 **信号文件（JSON）** 实现 Windows (cc4qa) 和 Windows (cc4dev) 两个 Claude 实例间的异步协同。两实例各自运行 cron 定时任务，监控对方状态文件变化，形成"开发→测试→分析→修复"的闭环迭代。

> **架构变更（2026-05-04）**: 原 WSL cc4feishu 实例已迁移至 Windows 原生环境，由 cc4dev 替代。所有状态文件路径不变（`D:\OpenClaw\JobsOfAndy\.claude\sync\`），WSL `/mnt/d/` 路径不再使用。

### 1.1 核心原则

| 原则 | 说明 |
|------|------|
| **状态文件是唯一通信介质** | 不依赖网络、不依赖 Claude API 互通，只有文件系统共享 |
| **cycle_count 防重入** | 每轮完成时 cycle_count += 1，通过比较"对方 cycle > 本地上次处理值"避免重复处理 |
| **libs/ 唯一源头** | 共享库在 `libs/` 修改，各项目通过 `sys.path.insert` 引用或构建时复制 |
| **失败不影响对方** | 任何一方的故障（测试失败、crash）不会阻塞对方的独立运行 |

### 1.2 共享目录

```
/mnt/d/OpenClaw/JobsOfAndy/.claude/sync/   (WSL 路径，历史遗留，cc4dev 不使用)
D:\OpenClaw\JobsOfAndy\.claude\sync\        (Windows 路径，cc4dev + cc4qa 使用)
```

---

## 2. 实例角色

### 2.1 Windows cc4dev（开发分析方，原 WSL cc4feishu）

- **运行环境**: Windows 原生, Claude Code / Ducc
- **职责**: 分析测试结果 → 修复代码 → 写入 `code_ready` 状态
- **cron 频率**: 每 5 分钟（通过系统定时机制）
- **触发机制**: 检测到 `windows_status.json.task_status == "test_completed"` 且 `cycle_count > cc4dev.last_processed_win_cycle`
- **不可执行**: Playwright UAT（依赖 cc4qa 执行）
- **产出**: cycle分析报告、状态文件 wsl_status.json（兼容旧名称）（详见第11章）

### 2.2 Windows cc4qa（测试验证方）

- **运行环境**: Windows 原生, Claude Code / Ducc
- **职责**: 检测到 `code_ready` → 打包 → 清理残留 → 启动服务 → UAT 测试 → 写结果
- **cron 频率**: 每 5 分钟（通过 Windows 计划任务调用 `cron_uat_check.py`）
- **触发机制**: 检测到 `wsl_status.json.task_status == "code_ready"` 且 `cycle_count > windows.last_processed_wsl_cycle`
- **关键脚本**: `cron_uat_check.py`、`build.py`、`uat_playwright_test.py`
- **不可执行**: 代码分析修复
- **产出**: 测试结果原始数据（详见第11章）

---

## 3. 状态机

### 3.1 完整状态流转

```
cc4dev                    信号文件                  Windows cc4qa
────────────              ──────                   ──────────────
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
| `waiting` | cc4dev | 历史遗留状态，同 `idle` |
| `code_ready` | cc4dev | 代码修复完成，等待 Windows 验证 |
| `testing` | Windows (cc4qa) | 正在执行打包+UAT测试 |
| `test_completed` | Windows (cc4qa) | UAT测试完成，结果已写入 |
| `build_failed` | Windows (cc4qa) | 打包失败（PyInstaller 错误等） |
| `test_failed` | Windows (cc4qa) | UAT 测试执行异常（超时/脚本错误） |
| `analyzing` | cc4dev | 正在分析测试结果/修复代码 |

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
| `wsl_status.json` | cc4dev | cc4qa | cc4dev 状态+代码变更描述（文件名兼容旧 WSL 命名） |
| `windows_status.json` | cc4qa | cc4dev | Windows 状态+测试结果 |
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

## 6. cc4dev 任务清单（检测到 test_completed 后执行）

cc4dev 的 cron 每 5 分钟轮询 `windows_status.json`。检测到 `test_status == "test_completed"` 且 `cycle_count > cc4dev.last_processed_win_cycle` 时触发。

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
- **3b**: 逐节点分阶段拆解（input_locate → fill_submit → detection_overhead → copy_locate → copy_click），计算**有效基线**（排除 LLM 生成时间）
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

cc4dev 端手动启动：
```bash
# 检查当前状态
cat D:/OpenClaw/JobsOfAndy/.claude/sync/wsl_status.json
cat D:/OpenClaw/JobsOfAndy/.claude/sync/windows_status.json

# 确保无运行中的分析任务
# 修改代码 → 更新 wsl_status.json → 设 task_status = code_ready
```

### 9.2 手动触发 Windows 测试

```bash
# 在 cc4dev 端（不会真正执行 UAT，只能通知 cc4qa）
# 更新 wsl_status.json 设 task_status = code_ready，cc4qa cron 会自动拾取

# 手动触发 cc4qa UAT
cd D:\OpenClaw\JobsOfAndy\MultiLLMSearch
python .claude\sync\cron_uat_check.py
```

### 9.3 处理卡死状态

如果一方状态长时间（>30分钟）未更新，判定为僵尸状态：
1. 读取 `windows_status.json` 和 `wsl_status.json` 确认状态
2. 手动重置卡死方的 `task_status = "idle"`，调整 `last_processed_*` 解除死锁
3. 在 `communication.log` 记录恢复操作

### 9.4 路径注意事项

| 环境 | 项目根目录 | sync 目录 | 注意事项 |
|------|-----------|-----------|----------|
| cc4dev (Win) | `D:\OpenClaw\JobsOfAndy` | 同上 + `.claude\sync\` | 同时读写 wsl_status.json（兼容旧名称）和 windows_status.json |
| cc4qa (Win) | `D:\OpenClaw\JobsOfAndy` | 同上 + `.claude\sync\` | cron_uat_check.py 硬编码 `D:/` 路径 |

---

---

## 11. Cycle 报告规范

### 11.1 报告归属

| 产出类型 | 内容 | 生产者 | 消费者 | 存储位置 |
|---------|------|--------|--------|---------|
| **Cycle 分析报告** | 功能验证+性能分析+决策结论 | cc4dev（原 WSL cc4feishu） | 双方参考 | `releaseLog/cycle_reports/cycle{N}_analysis_report.md` |
| **INDEX.md** | 跨轮次索引+趋势总览 | cc4dev（原 WSL cc4feishu） | 双方参考 | `releaseLog/cycle_reports/INDEX.md` |
| **复盘报告** | 多轮综合复盘+教训沉淀 | cc4dev（原 WSL cc4feishu） | 双方参考 | `releaseLog/cycle_reports/retrospective_*.md` |
| **UAT 原始结果** | 测试通过率+阶段耗时+失败详情 | Windows cc4qa | cc4dev 分析输入 | `windows_status.json.shared_data.test_results` |
| **平台日志** | main_*.log 各平台分阶段耗时 | Windows cc4qa | cc4dev 分析输入 | `MultiLLMSearch/` 目录 |
| **uat_web_mode_report.json** | 详细节点时序数据 | Windows cc4qa | cc4dev 分析输入 | `MultiLLMSearch/` 目录 |

**核心原则**：
- cc4dev（原 WSL cc4feishu）是 cycle 分析报告的**唯一生产者**
- Windows cc4qa 是原始测试数据的**唯一生产者**
- 双方都不直接修改对方的产出（通过状态机驱动下一轮更新）

### 11.2 报告目录规范

所有 cycle 分析报告统一存放于 **`releaseLog/cycle_reports/`**（项目根目录级别），不分散到子项目目录。

```
releaseLog/cycle_reports/
├── INDEX.md                          # 跨轮次索引（cc4dev 维护）
├── cycle{N}_analysis_report.md       # 每轮分析报告（cc4dev 产出）
├── retrospective_cycle1to14.md       # 多轮复盘报告（cc4dev 产出）
└── retrospective_cycle1to14_comprehensive.md  # 完整版复盘（cc4dev 产出）
```

> **历史说明**: Cycle 7-11 的报告曾位于 `MultiLLMSearch/releaseLog/cycle_reports/`，这是历史遗留路径。后续所有新 cycle 报告仅写入根目录 `releaseLog/cycle_reports/`。旧路径的报告作为存档保留，不再更新。

### 11.3 报告模板要求

每份 `cycle{N}_analysis_report.md` 必须包含以下章节：

```markdown
# Cycle {N} 分析报告

**日期**: YYYY-MM-DD
**范围**: 改动概述
**决策**: verified / cycle+1 / rollback / excluded

---

## 一、测试结果摘要

- 通过率: X/Y (XX.X%)
- 调整后通过率（排除已知外部问题）: X/Y (XX.X%)
- 聚合测试: X/Y
- 与上轮对比: ↑/↓ XX.X%

## 二、功能验证

### 2.1 失败分析
| 平台 | 失败类型 | 失败原因 | 是否新增 | 处理策略 |
|------|---------|---------|---------|---------|
| ... | ... | ... | 是/否 | 修复/排除/监控 |

### 2.2 代码改动验证
- [ ] 改动逻辑正确，无副作用
- [ ] 共享模块改动已隔离验证
- [ ] 无新增失败模式

## 三、性能分析

### 3a: 整体耗时对比（Cycle N vs Cycle N-1/N-2）

| 平台 | 本轮平均耗时 | 上轮平均耗时 | 变化 | 判定 |
|------|------------|------------|------|------|
| ... | ... | ... | ±X% | 正常/退化/改善 |

### 3b: 分阶段耗时拆解（ms）

| 平台 | input_locate | fill_submit | detection_overhead | copy_find | **有效基线** | wait_response | 总耗时 |
|------|-------------|------------|-------------------|-----------|-------------|--------------|-------|
| ... | ... | ... | ... | ... | **...** | ... | ... |

> **有效基线** = input_locate + fill_submit + detection_overhead + copy_find（排除 LLM 生成时间）

### 3c: 瓶颈分析
- 耗时最长阶段: ...
- 增长最多阶段: ...
- 优化措施效果: ...

## 四、决策

| 条件 | 满足情况 | 说明 |
|------|---------|------|
| A: 功能无回归 | ✅/❌ | ... |
| B: 性能不退化 | ✅/❌ | ... |
| C: 代码改动正确 | ✅/❌ | ... |
| D: 无阻塞性问题 | ✅/❌ | ... |

**结论**: verified / cycle+1 / rollback / excluded

## 五、本轮产出

- [ ] 分析报告已生成
- [ ] INDEX.md 已更新
- [ ] 状态文件已更新
- [ ] （verified 时）git 已提交
```

### 11.4 报告清单现状

| Cycle | 报告文件 | 状态 | 说明 |
|-------|---------|------|------|
| 5 | 无独立报告 | 缺失 | 基线版本，已提交 git，分析见复盘报告 |
| 6 | 无独立报告 | **需补充** | 8项性能优化合并提交的关键 cycle |
| 7 | `cycle7_analysis_report.md` | 存在 | 位于旧路径 `MultiLLMSearch/releaseLog/` |
| 8 | `cycle8_analysis_report.md` | 存在 | 同上 |
| 9 | 无独立报告 | **需补充** | --enable-logging 灾难 cycle，最关键教训 |
| 10 | `cycle10_analysis_report.md` | 存在 | 位于旧路径 |
| 11 | `cycle11_analysis_report.md` | 存在 | 同上 |
| 12 | `cycle12_analysis_report.md` | 存在 | 位于新路径 |
| 13 | `cycle13_analysis_report.md` | 存在 | 位于新路径 |
| 14 | `cycle14_analysis_report.md` | 存在 | 位于新路径 |

### 11.5 报告规范执行检查清单（cc4dev 每次分析前自查）

- [ ] 报告模板章节齐全（摘要/功能验证/性能分析/决策/产出）
- [ ] 性能数据为同 prompt 集比较
- [ ] 所有失败模式已分类（新增 vs 已知外部问题）
- [ ] 排除平台的失败已标注不影响决策
- [ ] 决策分支依据清晰（verified/cycle+1/rollback/excluded）

---

## 12. 14轮复盘核心教训与结构性改进要求

**来源**: `releaseLog/cycle_reports/retrospective_cycle1to14_comprehensive.md`
**生效时间**: 2026-05-04 起所有 cycle 必须遵守

### 12.1 三条致命错误链

```
C6: 8项优化一次提交 ──→ C9: --enable-logging灾难 ──→ 无回退机制
    无法隔离验证           通过率74.1%→18.5%            浪费3轮向前修复
```

### 12.2 结构性改进措施（四管齐下）

| 方案 | 目标 | 具体实施 | 执行人 |
|------|------|---------|--------|
| **① 缩短反馈周期** | 让单次改动验证从小时级降至分钟级 | 创建 `scripts/local_quick_test.py`，修改共享模块前先本地验证 2-3 平台 | cc4dev |
| **② 架构缺陷修复** | 消除关键词匹配类灾难风险 | 错误检测用结构化 JSON 替代关键词扫描；Chrome stderr 独立文件不混入主流程 | cc4dev |
| **③ 结构性保障** | 不依赖人的自律做回退决策 | 危险改动（日志/诊断/启动参数）独立 commit；通过率骤降>20%自动阻断进入 analyzing | cc4dev |
| **④ 重新设定目标** | 先稳定再优化，分层推进 | L1 功能稳定(P0) → L2 测量系统(P1) → L3 性能优化(P2) → L4 体验优化(P3) | 双方 |

### 12.3 cc4qa 泛化原则

| 具体规则 | 泛化原则 | 适用范围 |
|---------|---------|---------|
| 错误解析器不要扫描"connect"关键词 | **白名单优先于黑名单** — 解析不可信输出只匹配已知结构化格式 | 所有日志/输出解析代码 |
| 优化和修复要分离 cycle | **变更单元单一职责** — 一次提交只做一类逻辑变更 | 所有代码修改 |
| cc4qa 要检查 prompt 一致性 | **自动化测试应主动验证输入一致性** — 不自欺欺人，要自检运行条件 | 所有测试脚本 |
| 三个错误串联放大损失 | **错误串联效应评估** — 评估变更时要考虑其与已有流程缺陷的串联风险 | 所有高风险变更 |
| 代码防护优于行为规则 | **系统防护优于行为规范** — 用代码防止错误，不依赖人的判断力 | 所有流程设计 |

### 12.4 改进措施检查清单（每 cycle 前执行）

- [ ] 本轮所有改动的副作用已评估（特别是诊断/日志/启动参数）
- [ ] 共享模块改动已至少在 1 个平台上预验证
- [ ] 根因分析使用了交叉验证（对比成功/失败版本的代码差异）
- [ ] 与基线 prompt 集一致的预期通过率
- [ ] 如果通过率骤降 >20%，优先 git revert 而非向前修复
- [ ] 性能优化和 bug 修复分离在不同提交
- [ ] 危险改动独立 commit（诊断参数/启动标志/共享模块）

### 12.5 性能分析纪律

1. 只比较同 prompt 集的数据
2. 至少 3 个有效数据点才能做性能结论
3. 记录环境信息（Chrome 版本、网络状况、cron 状态）
4. API 平台可优化，WEB 平台只做稳定
5. 功能稳定完成后才启动性能优化

### 12.6 有效基线定义（Effective Baseline）

**核心原则**：LLM 平台响应时间（LLM 实际生成时间）不可控且随 prompt/response 长度变化，不能纳入基线。有效基线只测量自动化框架自身的开销。

#### 5 阶段耗时拆解

`uat_web_mode_report.json` 中每个平台每个 prompt 包含以下 `stage_timing` 字段：

| 字段 | 来源 | 含义 | 是否纳入有效基线 |
|------|------|------|----------------|
| `input_locate_ms` | `[性能] 输入框定位耗时` | 定位输入框元素 | ✅ 是 |
| `fill_submit_ms` | `[性能] 填写提交耗时` | 输入 prompt + 点击提交 | ✅ 是 |
| `wait_response_ms` | `[性能] 等待响应耗时` | **LLM 生成时间 + 检测开销** | ❌ 排除 LLM 时间 |
| `detection_overhead_ms` | `[性能] 检测开销耗时` | 从最后一次内容变化到判定稳定的轮询开销 | ✅ 是（wait_response_ms 的子集） |
| `copy_find_ms` | `[性能] 复制按钮查找耗时` | 定位并点击复制按钮 | ✅ 是 |
| `copy_total_ms` | `[性能] 复制按钮查找总耗时` | 复制按钮完整流程（含重试） | ✅ 是 |

#### 有效基线公式

```
effective_baseline = input_locate_ms + fill_submit_ms + detection_overhead_ms + copy_find_ms
```

其中 `detection_overhead_ms` 从 `wait_response_ms` 中剥离，使基线只反映自动化框架开销，排除 LLM 生成时间的影响。

#### wait_response_ms 分解

```
wait_response_ms = LLM_generation_time + detection_overhead_ms
```

- **LLM_generation_time**: 平台实际的 LLM 推理时间（不可控，因 prompt/response 长度波动）
- **detection_overhead_ms**: 框架轮询检测开销 = 判定稳定前的无变化等待时间 =
  `last_meaningful_change_time → 返回前` 的耗时（约 `stable_required × check_interval`）

#### 3 阶段有效基线

有效基线可简化为 3 个独立阶段：

| 阶段 | 包含字段 | 稳定性 | 优化潜力 |
|------|---------|--------|---------|
| **阶段 1: 输入提交** | `input_locate_ms + fill_submit_ms` | 最稳定 | 低（已~1-3s） |
| **阶段 2: 响应稳定检测** | `detection_overhead_ms` | 中间 | **高** — 降低 check_interval 可缩短 |
| **阶段 3: 复制按钮操作** | `copy_find_ms` | 最不稳定 | 中 — 坐标记忆优化 |

#### 性能目标

- **总目标**: 有效基线（3 阶段总和）降低 **20%**
- **测量方式**: 同 prompt 集、同环境、3+ 轮数据取中位数
- **优先顺序**: L1 功能稳定 → L2 有效基线测量 → L3 20% 缩减 → L4 体验优化

---

## 13. 文档历史

| 版本 | 日期 | 说明 |
|------|------|------|
| 2.2 | 2026-05-04 | **架构迁移完成**: 所有 WSL cc4feishu 引用替换为 cc4dev。状态表、信号文件描述、报告归属、分析输入方全部更新。遗留 `wsl_status.json` 文件名保留向后兼容。coordination_architecture.md 交付物完整移交至 cc4dev。 |
| 2.1 | 2026-05-04 | **架构迁移**: WSL cc4feishu 迁移至 Windows cc4dev。更新第1、2、3、6、9、11、12章节的 WSL→cc4dev 引用。保持 wsl_status.json 文件名兼容 cc4qa cron_uat_check.py。 |
| 2.0 | 2026-05-04 | 新增 cycle 报告规范（第11章）、14轮复盘核心教训与结构性改进要求（第12章）、性能分析纪律（12.5）。新增 2026-05-04 更新说明。 |
| 1.2 | 2026-05-03 | **最终归档清理**。从 coordination_architecture.md 头部、build_and_test_checklist.md、README.md、settings.local.json 中移除所有 polling_daemon.py / optimization_loop.py 残留引用。polling_daemon.py 已确认无调用方，归档至 backup/。optimization_loop.py 确认不存在于文件系统。 |
| 1.1 | 2026-05-03 | 移除 polling_daemon.py（已归档至 backup/）。移除不存在的 optimization_loop.py 引用。清理所有相关文档引用。 |
| 1.0 | 2026-05-03 | 初始统一版。合并 README.md / windows-task-guide.md / build_and_test_checklist.md。明确 cron_uat_check.py 为实际驱动、polling_daemon.py 为辅助工具。新增 verified 规则和 Step 9 git 提交。 |