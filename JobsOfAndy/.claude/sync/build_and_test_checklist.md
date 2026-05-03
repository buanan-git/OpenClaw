# cc4qa build-and-test 完整检查清单

## 阶段总览

```
Step 0: 预检
Step 1: 打包 (build.py)
Step 2: 性能测试 x 3 轮
  Step 2a: 服务启动 + Chrome/CDP清理
  Step 2b: 每轮前清理
  Step 2c: 运行 simple_perf_test.py
  Step 2d: 每轮后清理
Step 3: 产物验证 + 写结果
```

---

## Step 0 -- 预检

| 检查项 | 说明 |
|--------|------|
| wsl_status.json 可读 | cycle_count > last_processed_wsl_cycle |
| build.py 存在 | PROJECT_DIR/scripts/build.py |
| simple_perf_test.py 存在 | PROJECT_DIR/test/simple_perf_test.py |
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

## Step 2c -- 运行 simple_perf_test.py

**执行**: `python test/simple_perf_test.py`
**超时**: 1800s（覆盖 3 个测试用例 x 约570s）

### 测试内部流程（单次 /api/search 调用触发的进程树）

```
simple_perf_test.py (1)
  +-- HTTP POST /api/search
       +-- main.py 启动 asyncio.gather(7平台)
            +-- llmchat_final.py --GM --data "..." --timeout 480  (PID=A)
            |    +-- Chrome (PID=A.c1, A.c2, A.c3...) [GM CDP:9222]
            +-- llmchat_final.py --DB --data "..." --timeout 480  (PID=B)
            |    +-- Chrome (PID=B.c1, B.c2...)   [DB CDP:9223]
            +-- llmchat_final.py --DS --data "..." --timeout 360  (PID=C)
            |    +-- Chrome (PID=C.c1, C.c2...)   [DS CDP:9224]
            +-- llmchat_final.py --KM --data "..." --timeout 360  (PID=D)
            |    +-- Chrome (PID=D.c1, D.c2...)   [KM CDP:9225]
            +-- llmchat_final.py --CD --data "..." --timeout 360  (PID=E)
            |    +-- Chrome (PID=E.c1, E.c2...)   [CD CDP:9226]
            +-- llmchat_final.py --QW --data "..." --timeout 360  (PID=F)
            |    +-- Chrome (PID=F.c1, F.c2...)   [QW CDP:9227]
            +-- llmchat_final.py --GPT --data "..." --timeout 360 (PID=G)
                 +-- Chrome (PID=G.c1, G.c2...)   [GPT CDP:9228]
       [各平台错开 0.5s 启动，0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0s]
       [all_done=True 后]
       +-- aggregate via DS API (360s timeout)
  +-- 轮询 /api/result + /api/aggregate 直到完成或 WAIT_TIMEOUT(600s)
```

### 峰值进程数（7平台并发运行期间）

| 进程来源 | 数量 |
|----------|------|
| python simple_perf_test.py | 1 |
| python main.py (server) | 1 |
| python llmchat_final.py x 7 | 7 |
| 每个 Chrome 约3-5 个子进程 x 7 | 约21-35 |
| **峰值总计** | **约30-44 进程** |

### 每个平台子进程退出路径（正常 vs 超时）

| 场景 | 清理动作 |
|------|---------|
| 正常完成 | _kill_process_subtree(proc.pid) -> Windows: taskkill /F /T /PID <pid> |
| 超时(outer_timeout) | 同上 + await proc.wait() |
| 异常/崩溃 | 同上（finally 不保证，但超时/正常路径都有） |

---

## Step 2d -- 每轮测试后清理

| 善后工作 | 命令/方法 | 检查标准 |
|----------|----------|---------|
| 验证 Chrome 子进程全部退出 | netstat -ano | findstr "9222-9229" | 0 个 LISTENING 端口 |
| 验证无残留 Python 子进程 | tasklist | findstr "python" | 仅 main.py + simple_perf_test.py |
| 检查 chrome_data_*/lockfile | 不应存在 lockfile | 无残留锁 |
| 等待 10s | time.sleep(10) | 代码已实现（simple_perf_test.py 测试用例间） |

---

## Step 2 -- 3轮循环总结

```
服务启动 + 首轮清理 (一次性)
  +-- 第1轮: 清理 -> 测试(3x搜索) -> 善后验证
  +-- 第2轮: 清理 -> 测试(3x搜索) -> 善后验证
  +-- 第3轮: 清理 -> 测试(3x搜索) -> 善后验证
服务停止
```

**3轮总计**: 3 x 7平台 x 3测试用例 = 63 个平台测试点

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

## 汇总检查清单（快速翻阅版）

```
[ ] Step 0: wsl.cycle_count > windows.last_processed_wsl_cycle
[ ] Step 0: build.py / simple_perf_test.py / main.py 存在
[ ] Step 1: python scripts/build.py -> rc=0
[ ] Step 1: release/MultiLLMSearch_v*/MultiLLMSearch.exe 存在
[ ] Step 2a: cleanup_chrome_artifacts -> 0 zombie
[ ] Step 2a: main.py 启动 -> http://localhost:8082/ 返回 200
[ ] Step 2b-N: 每轮前 cleanup_chrome_artifacts
[ ] Step 2b-N: 确认峰值进程约 30-44 (1 server + 7 Python + 约21-35 Chrome)
[ ] Step 2c-N: simple_perf_test.py -> simple_perf_results.json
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
| WAIT_TIMEOUT (simple_perf_test.py) | 600s | 覆盖 GM 540s + 聚合 30s + buffer |
| subprocess.run timeout (polling_daemon.py) | 1800s | 覆盖 3 个测试用例 |
| build.py timeout | 600s | PyInstaller 打包 |
| main.py 启动超时 | 60s | 健康检查轮询 |