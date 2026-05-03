> **已归档** — 本文档已被统一架构文档替代。请参阅 [coordination_architecture.md](./coordination_architecture.md)。
>
> 原内容保留在 [backup/build_and_test_checklist.md.archived](./backup/build_and_test_checklist.md.archived)。

# cc4qa build-and-test 完整检查清单（已归档）

## 阶段总览

```
Step 0: 预检
Step 1: 打包 (build.py)
Step 2: UAT 测试
  Step 2a: 服务启动 + Chrome/CDP清理
  Step 2b: 每轮前清理
  Step 2c: 运行 uat_playwright_test.py
  Step 2d: 每轮后清理
Step 3: 产物验证 + 写结果
```

---

## Step 0 -- 预检

| 检查项 | 说明 |
|--------|------|
| wsl_status.json 可读 | cycle_count > last_processed_wsl_cycle |
| build.py 存在 | PROJECT_DIR/scripts/build.py |
| uat_playwright_test.py 存在 | PROJECT_DIR/test/uat_playwright_test.py |
| main.py 存在 | PROJECT_DIR/main.py |
| 磁盘空间充足 | release/ 目录需要约 200MB |

**进程基线**: 0 个本项目进程

---

## Step 1 -- 打包 (build.py)

**执行**: `python scripts/build.py --skip-mac-export --skip-deps`
**超时**: 600s

| 前置条件 | 说明 |
|----------|------|
| 无 Chrome 进程占用 chrome_data_*/ | 打包不需要，但为 Step 2 做准备 |
| 端口 8082 未被占用 | 打包不需要，但确认无残留服务 |

**期间进程**:
- 1 个 python scripts/build.py (PyInstaller)
- PyInstaller 内部分析+打包，不启动 Chrome

**完成后产物**: `release/MultiLLMSearch_v*/MultiLLMSearch.exe`

---

## Step 2a -- 服务启动（仅首次，3轮复用）

**执行**: `cleanup_chrome_artifacts()` -> `start_server()`

| 前置检查 | 说明 |
|----------|------|
| cleanup_chrome_artifacts() | 删除所有 chrome_data_*/lockfile + 杀 9222-9299 端口 Chrome 僵尸 |
| 端口 8082 检查 | kill_process_on_port(8082) 先杀残留 |
| 健康检查 | 访问 http://localhost:8082/，60s内返回 200 |

**期间进程**:
- 1 个 python main.py（Web 服务）

---

## Step 2b -- 每轮测试前清理

**执行**: `cleanup_chrome_artifacts(PROJECT_DIR)`

| 检查项 | 说明 |
|--------|------|
| lockfile | 删除所有 chrome_data_*/lockfile |
| CDP端口 | 9222-9299 范围 LISTENING 的所有 Chrome 进程 -> taskkill /F |
| 服务存活 | is_server_running() -- 确认 main.py 还在 |
| 等待 2s | 端口释放缓冲 |

**此时期望进程**: 1 个 python main.py

---

## Step 2c -- 运行 uat_playwright_test.py

**执行**: `python test/uat_playwright_test.py [--rounds N] [--headless]`
**超时**: 1800s（覆盖多轮 UAT 测试）

### 测试概述

uat_playwright_test.py 是端到端 UAT 测试脚本，对 11 个平台进行实际浏览器搜索测试：

1. **WEB模式平台**（浏览器自动化）: DS, KM, CD, QW, GPT, GM, DB, MIMO
2. **API模式平台**: GLM, DS4P, DS4F
3. **测试内容**：短/中/长 3种提示词，验证搜索完成 + 内容有效性
4. **聚合验证**：选取一个 prompt 进行聚合，验证聚合结果正常

### 测试流程

```
uat_playwright_test.py (1)
  +-- 依次切换各平台为WEB模式（芯片点击）
  +-- 对每个平台进行搜索测试
  |    +-- search_by_ui(platform, prompt)
  |         +-- Step 0: DOM清理（移除旧的result-card）
  |         +-- Step 1: 输入prompt
  |         +-- Step 2: 提交搜索
  |         +-- Step 3: 等待响应完成 + 结果验证
  |         +-- Step 4: 聚合验证（如适用）
  +-- 聚合测试
  +-- 生成报告 uat_web_mode_report.json
```

### 峰值进程数

| 进程来源 | 数量 |
|----------|------|
| python uat_playwright_test.py | 1 |
| python main.py (server) | 1 |
| Playwright Chrome 实例 x 按平台顺序执行 | 1-2 |
| **峰值总计** | **约 3-5 进程** |

---

## Step 2d -- 每轮测试后清理

| 善后工作 | 命令/方法 | 检查标准 |
|----------|----------|---------|
| 验证 Chrome 子进程全部退出 | netstat -ano | findstr "9222-9229" | 0 个 LISTENING 端口 |
| 验证无残留 Python 子进程 | tasklist | findstr "python" | 仅 main.py + uat_playwright_test.py |
| 检查 chrome_data_*/lockfile | 不应存在 lockfile | 无残留锁 |
| 等待 5s | time.sleep(5) | 端口释放缓冲 |

---

## Step 2 -- 多轮循环总结

```
服务启动 + 首轮清理 (一次性)
  +-- 第1轮: 清理 -> UAT测试所有平台 -> 善后验证
  +-- 第2轮: 清理 -> UAT测试所有平台 -> 善后验证
  +-- 第N轮: 清理 -> UAT测试所有平台 -> 善后验证
服务停止
```

**每轮总计**: 约 11 平台 x 3 提示词 = 33 个测试点

---

## Step 3 -- 收尾

| 善后工作 | 说明 |
|----------|------|
| stop_server(proc) | 终止 main.py |
| cleanup_chrome_artifacts() | 最终清理，确保零残留 |
| 聚合 runs_results | aggregate_runs(valid_runs) |
| 写 windows_status.json | task_status = test_completed + 完整 test_summary |
| 写 communication.log | 一行摘要 |
| 输出 __RESULT_JSON__ | 供 Cron prompt 使用 |

**期望最终进程**: **0** 个本项目相关进程

---

## cc4feishu 收到 test_completed 后的分析流程

当 WSL 侧检测到 `windows_status.json.task_status == "test_completed"` 且 `cycle_count > wsl.last_processed_win_cycle` 时，按以下顺序执行：

### 第一步：数据读取
- **读取本轮测试数据**:
  - `windows_status.json` — 测试通过率、失败项详情、平台耗时
  - `win-log` 目录下对应的 `main_*.log` 文件 — 各平台详细耗时日志
- **读取历史对比数据**:
  - `releaseLog/cycle_reports/INDEX.md` — 跨轮次趋势总览（快速定位性能拐点和回归引入轮次）
  - `releaseLog/cycle_reports/cycle{N-1}_analysis_report.md` — 上一轮完整分析详情（逐平台瓶颈、代码改动预期效果）

### 第二步：【优先】功能验证（回归检测）
- **目标**：检查最近一次代码改动是否引入新bug
- **方法**：
  - 对比改动前后失败模式是否变化（新增的失败类型 vs 历史已有失败）
  - 识别新增的功能性回归（原来通过的用例现在失败）
  - 聚焦最近一次修改的代码区域，确认修改逻辑正确
- **决策**：
  - 如引入功能回归 → **回退代码，保持基线稳定**。在 `shared_data` 中记录回退原因，设置新 cycle 让 cc4qa 重新验证基线
  - 如功能正常 → 进入第三步性能分析

### 第三步：【其次】性能分析（逐节点 + 前后对比）

**3a. 前后轮整体对比**
```
Cycle N vs Cycle N-1 各平台 total_time 变化：
  平台A: XXs → YYs (↑/↓ Z%)
  平台B: XXs → YYs (↑/↓ Z%)
  ...
```

**3b. 逐节点分阶段拆解（每个平台独立分析）**
| 阶段 | 说明 | MONITOR标记 |
|------|------|-------------|
| input_locate | 定位输入框 | input_locate_start/done |
| input_fill_submit | 完成prompt输入和提交 | input_fill_submit_start/done |
| wait_response | 等待响应并检测到响应结束 | wait_response_start/done |
| copy_locate | 定位"复制"按钮 | copy_locate_start/done |
| copy_click | 点击复制获取内容 | copy_click_start/done |

**3c. 综合分析**
- 识别各平台瓶颈环节（哪个阶段耗时最长/增长最多）
- 评估优化措施实际效果（cycle N 的改动是否达到预期）
- 调查耗时异常的根本原因

### 第四步：决策分支
| 条件 | 行动 |
|------|------|
| 功能通过 + 性能达标（各平台↓≥20%） | → `verified` |
| 功能通过 + 性能不达标 | → `cycle+1`，基于性能分析结果制定新优化方案 |
| 功能未通过（代码引入回归） | → 回退代码到上一 cycle 版本，`cycle+1` 重新验证基线 |

### 第五步（新增）：产出迭代报告

无论第四步决策结果如何，均需生成一份结构化报告存档。

**文件路径**:
```
MultiLLMSearch/releaseLog/cycle_reports/cycle{N}_analysis_report.md
```

**内容模板**:
```markdown
# Cycle {N} 迭代分析报告

## 1. 元信息
- **日期**: YYYY-MM-DD
- **前轮cycle**: N-1
- **代码改动文件**: [file1.py, file2.py, ...]
- **改动目的**: [一句话摘要]

## 2. 功能验证
- **总用例/通过/失败**: X/Y/Z
- **通过率**: XX%
- **聚合成功率**: X/X
- **新增失败模式**（对比 cycle N-1）: [有/无]
- **功能回归**: [是/否]（如是，记录回退动作）

## 3. 性能对比（Cycle N vs Cycle N-1）
| 平台 | Cycle N-1 | Cycle N | 变化 | 瓶颈阶段 |
|------|-----------|---------|------|----------|
| DS | Xs | Ys | ±Z% | input_locate / ... |
| ... |   |   |   |   |

## 4. 代码改动详表
| 文件 | 改动内容 | 预期效果 | 实际效果 |
|------|----------|----------|----------|
| ... | ... | ... | [待下轮验证/已验证] |

## 5. 决策
- **结果**: verified / cycle+1 / rollback
- **原因**: ...
- **下一步**: ...
```

**索引文件**（自动追加）:
```
MultiLLMSearch/releaseLog/cycle_reports/INDEX.md
```
格式为汇总表格，每轮一行，字段：cycle | 日期 | 通过率 | 聚合成功率 | 性能摘要 | 决策

### 原则
1. **功能优先于性能** — 先确保正确性，再优化速度。基线稳定比快更重要
2. **可回退** — 代码改动如不能有效解决问题，及时回退，不累积技术债
3. **粒度优先** — 整体耗时对比只有参考价值，分阶段逐节点分析才能定位真瓶颈
4. **根因导向** — 不只看表象（某平台慢了），要追问为什么（哪个阶段慢、为什么慢）

---

## 汇总检查清单（快速翻阅版）

```
[ ] Step 0: wsl.cycle_count > windows.last_processed_wsl_cycle
[ ] Step 0: build.py / uat_playwright_test.py / main.py 存在
[ ] Step 1: python scripts/build.py -> rc=0
[ ] Step 1: release/MultiLLMSearch_v*/MultiLLMSearch.exe 存在
[ ] Step 2a: cleanup_chrome_artifacts -> 0 zombie
[ ] Step 2a: main.py 启动 -> http://localhost:8082/ 返回 200
[ ] Step 2b-N: 每轮前 cleanup_chrome_artifacts
[ ] Step 2b-N: 确认峰值进程约 3-5 (1 server + Playwright Chrome)
[ ] Step 2c-N: uat_playwright_test.py -> uat_web_mode_report.json
[ ] Step 2d-N: 每轮后 netstat 确认 9222-9299 无 LISTENING
[ ] Step 3: stop_server -> main.py 终止
[ ] Step 3: 最终 cleanup_chrome_artifacts -> 0 进程残留
[ ] Step 3: write windows_status.json (task_status=test_completed)
[ ] Step 3: append communication.log
```

---

## 超时参数速查

| 平台 | config.timeout | outer_timeout (=plat+60) | 说明 |
|------|---------------|--------------------------|------|
| GM | 480 | 540s | 最长 |
| DB, KM | 480 | 540s | |
| DS, CD, QW, GPT | (默认) 360 | 420s | |

| 测试层超时 | 值 | 说明 |
|-----------|-----|------|
| uat_playwright_test.py 默认超时 | 300s | 单次搜索等待 |
| subprocess.run timeout (build-and-test) | 1800s | 覆盖 UAT 测试 |
| build.py timeout | 600s | PyInstaller 打包 |
| main.py 启动超时 | 60s | 健康检查轮询 |