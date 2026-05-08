# K8s 运维自动化工具 — 用户手册

**文件**: `k8s_ops_automation.py`  
**版本**: 1.0  
**依赖**: `cdp_relay_client.py`（CDP Relay SSH 远程执行通道）  
**目标服务器**: `gzbh-intel023.gzbh.baidu.com` (10.36.250.28)

---

## 目录

1. [工具概述](#1-工具概述)
2. [前置条件与安装](#2-前置条件与安装)
3. [快速上手](#3-快速上手)
4. [命令参考](#4-命令参考)
   - [日常巡检 `--check`](#41-日常巡检---check)
   - [全量周巡检 `--full-check`](#42-全量周巡检---full-check)
   - [深度日志分析 `--analyze`](#43-深度日志分析---analyze)
   - [交互式 Debug 引导 `--debug`](#44-交互式-debug-引导---debug)
   - [一键修复 `--fix`](#45-一键修复---fix)
   - [生成运维报告 `--report`](#46-生成运维报告---report)
   - [通用选项](#47-通用选项)
5. [场景化使用指南](#5-场景化使用指南)
   - [场景 A：每天上班跑一次日常巡检](#场景-a每天上班跑一次日常巡检)
   - [场景 B：每周一做全量周巡检](#场景-b每周一做全量周巡检)
   - [场景 C：发现异常 Pod 后进行深度分析](#场景-c发现异常-pod-后进行深度分析)
   - [场景 D：执行一键修复](#场景-d执行一键修复)
   - [场景 E：按步骤引导排查复杂问题](#场景-e按步骤引导排查复杂问题)
   - [场景 F：向上汇报时生成报告](#场景-f向上汇报时生成报告)
6. [架构说明](#6-架构说明)
7. [已知错误签名数据库](#7-已知错误签名数据库)
8. [DRY-RUN 安全保护机制](#8-dry-run-安全保护机制)
9. [常见问题与故障排除](#9-常见问题与故障排除)
10. [扩展与自定义](#10-扩展与自定义)

---

## 1. 工具概述

### 它能做什么

K8s 运维自动化工具是一个**一键式集群健康管理 CLI**，基于之前对目标服务器的全量异常分析和《运维方案与 Debug 手册》实现，涵盖：

| 能力 | 具体功能 |
|------|---------|
| **监控检查** | 节点状态、CPU 负载、磁盘使用率、GPU 状态、异常 Pod、容器重启次数、K8s Warning 事件 |
| **日志分析** | 自动采集 CrashLoopBackOff Pod 日志，匹配 6 类已知错误签名，提取报错信息 |
| **问题定位** | 交互式 Debug 引导，覆盖 7 种排查场景（CrashLoopBackOff、Pending Pod、网络排查、性能等） |
| **一键修复** | memory-service ES 别名冲突修复、AGI Worker 授权绕过、旧 Job/Error Pod 清理（全部默认 DRY-RUN） |
| **报告生成** | 结构化的 Markdown 运维报告，可直接用于存档或向上汇报 |

### 它不做什么

- **不直接连接 SSH** — 通过 CDP Relay（Chrome DevTools Protocol + WebRelay 隧道）间接访问目标服务器
- **不修改 K8s 资源** — 除非显式传入 `--apply` 参数，所有修复操作默认只打印计划（dry-run）
- **不安装或部署** — 不负责部署 metrics-server 或更新 License，只提供操作指引

---

## 2. 前置条件与安装

### 2.1 环境要求

| 项目 | 要求 |
|------|------|
| Python | >= 3.10（使用 `async/await` 语法） |
| 操作系统 | Windows / macOS / Linux（依赖 `cdp_relay_client.py` 兼容性） |
| 依赖文件 | `cdp_relay_client.py`（必须在同目录下） |
| 网络 | 能访问 `webrelay.weiyun.baidu.com`（CDP Relay 页面） |

### 2.2 文件清单

```
ABPltf/
├── k8s_ops_automation.py    # 主工具（本文件）
├── cdp_relay_client.py      # CDP Relay SSH 远程执行通道（必需依赖）
└── root_password.txt         # SSH root 密码文件（可选，见 2.4）
```

### 2.3 CDP Relay 连接准备

工具通过 Chrome 远程调试端口 + WebRelay 页面建立 SSH 隧道。使用前需完成：

1. 打开 Chrome，确保远程调试端口已开启（默认 `localhost:9222`）
2. 在浏览器中打开 `webrelay.weiyun.baidu.com`
3. 完成百度账号登录
4. 输入 Relay 密码完成认证
5. 点击页面右下角的 **「连接」** 按钮建立隧道
6. **保持该浏览器标签页打开**，不要关闭

### 2.4 密码配置（三选一）

工具按以下优先级查找 root 密码：

| 优先级 | 方式 | 示例 |
|--------|------|------|
| 1（最高） | 命令行 `--password` 参数 | `--password mypwd` |
| 2 | 环境变量 `ROOT_PASSWORD` | `export ROOT_PASSWORD=isys.INIT@2014` |
| 3（默认） | `root_password.txt` 文件 | 文件内容第一行为密码 |

推荐使用 `root_password.txt` 文件方式，避免密码暴露在命令行历史或环境变量中。

```bash
# 创建密码文件（注意：不要提交到 git）
echo "isys.INIT@2014" > root_password.txt
```

### 2.5 验证安装

```bash
# 检查 Python 语法
python -m py_compile k8s_ops_automation.py

# 查看帮助
python k8s_ops_automation.py --help
```

如果语法检查通过且帮助信息正常显示，即安装完成。

---

## 3. 快速上手

### 3.1 最简用法

```bash
# 一键快速检查（日常巡检）
python k8s_ops_automation.py --check
```

这是最常用的命令。连接 CDP Relay → SSH 登录目标服务器 → 执行 5 项核心检查 → 打印彩色结果。全程约 30-60 秒。

### 3.2 典型输出示例

```
🔍 K8s 日常健康检查
  ==================================================

■ 节点状态
  ✓ 节点 Ready
    NAME    STATUS   ROLES    AGE   VERSION
    node01  Ready    master   41d   v1.20.15
  ✓ CPU 负载: 8.37/96 核
  ✓ 内存已用: 92G
  ℹ Pod 总数: 170

■ 异常 Pod 检查
  ✗ 3 个异常
    ai-apaas   agi-dev-platform-default-worker   CrashLoopBackOff   26714
    ai-apaas   memory-service                    CrashLoopBackOff   11527
    ...

■ 容器重启次数 TOP
  ✗ ai-apaas/agi-dev-platform-default-worker  26714 次
  ✗ ai-apaas/memory-service                   11527 次

■ 磁盘使用率
  ✓ 根分区 (/): 40%
  ✓ 数据分区 (/data): 42%

■ GPU 状态
  ✓ GPU 可用
    index, name, temperature.gpu, memory.used, memory.total
    0, Tesla T4, 62, 5120 MiB, 16160 MiB
```

### 3.3 完整功能一览

```bash
# 日常巡检
python k8s_ops_automation.py --check

# 全量周巡检（含 ES/Redis/PG/事件/证书）
python k8s_ops_automation.py --full-check

# 深度分析异常 Pod 日志
python k8s_ops_automation.py --analyze

# 交互式 Debug 引导
python k8s_ops_automation.py --debug

# 一键修复（DRY-RUN，安全）
python k8s_ops_automation.py --fix memory
python k8s_ops_automation.py --fix agi
python k8s_ops_automation.py --fix cleanup

# 实际执行修复（加 --apply）
python k8s_ops_automation.py --fix memory --apply

# 生成 Markdown 报告
python k8s_ops_automation.py --report
python k8s_ops_automation.py --report --output report.md
```

---

## 4. 命令参考

### 4.1 日常巡检 `--check`

**用途**：日常值班检查，覆盖 5 个核心维度。

```bash
python k8s_ops_automation.py --check
python k8s_ops_automation.py --check --output daily_$(date +%Y%m%d).md
```

**检查项明细**：

| 检查项 | 实现方法 | 告警阈值 |
|--------|---------|---------|
| 节点状态 | `kubectl get nodes` | 非 Ready 即告警 |
| CPU 负载 | `uptime` → 15min load | > 64（96 核的 2/3） |
| 内存使用 | `free -h` | 仅记录，不设阈值 |
| 异常 Pod | `kubectl get pods -A` 过滤 CrashLoopBackOff/Error | > 0 即告警 |
| Pending Pod | `kubectl get pods -A --field-selector status.phase=Pending` | > 0 即警告 |
| 容器重启 TOP10 | `kubectl get pods -o go-template` 统计 restartCount | > 100 警告，> 1000 异常 |
| 磁盘使用率 | `df -h` 检查 4 个挂载点 | `/` > 80%, `/data` > 85%, GlusterFS/BML > 85% |
| GPU 状态 | `nvidia-smi` 查询温度/显存 | 命令不可用即警告 |

可选的 `--output` 参数将结果保存为 Markdown 文件。

---

### 4.2 全量周巡检 `--full-check`

**用途**：每周一次的全量检查，在 `--check` 基础上增加中间件和证书检查。

```bash
python k8s_ops_automation.py --full-check
python k8s_ops_automation.py --full-check --output weekly_$(date +%Y%m%d).md
```

**额外检查项**（相对于 `--check`）：

| 检查项 | 实现方法 | 说明 |
|--------|---------|------|
| K8s Warning 事件 | `kubectl get events -A \| grep warning` | 列出近期 Warning |
| ES 集群健康 | `kubectl exec es-pod -- curl localhost:9200/_cluster/health` | green/yellow/red |
| Redis Sentinel | `kubectl get pods -l app=redis-sentinel` | 确认节点数 |
| PostgreSQL | `kubectl get pods -l app=postgresql-pgpool-ha` | 确认运行状态 |
| 证书过期 | `kubeadm certs check-expiration` | 检查 K8s 证书有效期 |

此外 `--full-check` 会自动调用日志分析引擎分析异常 Pod。

---

### 4.3 深度日志分析 `--analyze`

**用途**：当有异常 Pod 时，自动采集日志并匹配已知错误签名。

```bash
python k8s_ops_automation.py --analyze
```

**工作流程**：

```
Step 1: 扫描所有 CrashLoopBackOff / Error Pod
Step 2: 对每个异常 Pod:
          ├─ 如果是 CrashLoopBackOff → 取 --previous 日志（崩溃前输出）
          └─ 否则 → 取当前日志（--tail=100）
Step 3: 逐条匹配 6 类已知错误签名（详见第 7 章）
Step 4: 未匹配已知签名 → 提取通用错误关键词（Error/panic/traceback 等）
Step 5: 输出结构化诊断结果
```

**输出示例**：

```
  ──────────────────────────────────────────────────
  ai-apaas/memory-service (CrashLoopBackOff, 重启 11527 次)
    🔴 P0 ES 别名冲突 (ab_messages)
      └ ES 中已存在同名索引 ab_messages，别名创建失败 → nil pointer panic
      └ 修复: 删除 ES 中冲突的 ab_messages 索引 + 重启 memory-service
```

---

### 4.4 交互式 Debug 引导 `--debug`

**用途**：当你不确定问题从何入手时，按引导步骤排查。

```bash
python k8s_ops_automation.py --debug
```

**7 种排查场景**：

| # | 场景 | 用途 |
|---|------|------|
| 1 | **CrashLoopBackOff — 15 分钟排查流程** | 标准化排查步骤：影响范围 → 崩溃日志 → 根因分类 → 匹配已知问题 |
| 2 | **CrashLoopBackOff — 已知问题匹配** | 浏览 6 类已知错误签名，选择后自动查询相关 Pod 和日志 |
| 3 | **Pod 卡在 Pending — 调度问题排查** | 列出所有 Pending Pod 并显示 `kubectl describe` 事件 |
| 4 | **容器日志持续报错 — 错误模式分析** | 输入服务名，按频率统计错误模式（`sort \| uniq -c \| sort -rn`） |
| 5 | **服务通信故障 — 网络排查** | DNS 解析验证 + HTTP 连通性测试 + Endpoints 检查 |
| 6 | **性能问题 — 慢查询定位** | 选择 PG 慢查询 / Redis SLOWLOG / ES hot_threads |
| 7 | **一键诊断 — 扫描全部已知问题** | 快速扫描所有 Pod 名称匹配已知错误签名 |

**使用建议**：

- 不确定问题类型 → 选 **场景 7** 一键诊断
- 有 Pod 在 CrashLoopBackOff → 选 **场景 1**
- 怀疑是已知问题 → 选 **场景 2**
- 需要排查性能 → 选 **场景 6**

---

### 4.5 一键修复 `--fix`

**用途**：对已知问题执行修复操作。**所有修复默认 DRY-RUN**，仅打印将要执行的命令，不实际修改。

```bash
# DRY-RUN 模式（安全）
python k8s_ops_automation.py --fix memory
python k8s_ops_automation.py --fix agi
python k8s_ops_automation.py --fix cleanup

# 实际执行（确认后使用）
python k8s_ops_automation.py --fix memory --apply
python k8s_ops_automation.py --fix agi --apply
python k8s_ops_automation.py --fix cleanup --apply
```

#### `--fix memory` — 修复 memory-service ES 别名冲突

**步骤**：
1. 查询 ES 中 `ab_messages` 索引的文档数
2. 检查 `ab_messages` 是索引还是别名（如果是别名则无需修复）
3. 删除冲突的索引 `DELETE /ab_messages`
4. 重启 memory-service Deployment

**注意**：如果索引中有数据（`doc_count > 0`），`--apply` 模式会二次确认是否删除。

#### `--fix agi` — 绕过 AGI Worker 授权检查

**步骤**：
1. 对 5 个 Worker Deployment 注入 `EASYPACK_SKIP_AUTH=true` 环境变量
2. 等待 8 秒后检查 Pod 重启状态

**影响的 Deployment**：
- `agi-dev-platform-default-worker`
- `agi-dev-platform-import-worker`
- `agi-dev-platform-draft-export-worker`
- `agi-dev-platform-template-analyze-worker`
- `agi-dev-platform-high-latency-worker`

#### `--fix cleanup` — 清理旧 Job 和 Error Pod

**步骤**：
1. 统计已完成的 Job 数和 Failed Pod 数
2. 执行 `kubectl delete jobs --field-selector status.successful=1`
3. 执行 `kubectl delete pods --field-selector status.phase=Failed`

---

### 4.6 生成运维报告 `--report`

**用途**：生成结构化 Markdown 运维报告，适合存档或向上汇报。

```bash
# 生成到当前目录，文件名自动包含时间戳
python k8s_ops_automation.py --report

# 指定输出路径
python k8s_ops_automation.py --report --output /path/to/report.md
```

**报告结构**：

```markdown
# K8s 集群运维报告

**生成时间**: 2026-05-08 14:30:00
**检查类型**: 全量运维报告
**目标服务器**: gzbh-intel023.gzbh.baidu.com (10.36.250.28)

## 检查结果汇总
| 级别 | 数量 |
|------|------|
| ❌ 异常 | 3 |
| ⚠️ 警告 | 2 |
| ✅ 正常 | 12 |

## 异常 Pod 分析
| Pod | 状态 | 重启 | 匹配问题 |
|-----|------|------|---------|
| ai-apaas/memory-service | CrashLoopBackOff | 11527 | ES 别名冲突 |

## 详细发现
### ❌ 异常 Pod
- **状态**: 3 个
- **详情**: ...

---
*报告由 K8s 运维自动化工具自动生成*
```

---

### 4.7 通用选项

| 选项 | 作用 | 默认值 |
|------|------|--------|
| `--host HOST` | 指定 SSH 目标主机 | `gzbh-intel023.gzbh`（或 `SSH_HOST` 环境变量） |
| `--user USER` | SSH 用户名 | `buanan`（或 `SSH_USER` 环境变量） |
| `--output FILE` | 报告输出路径 | 自动生成（`--check`/`--full-check` 可选；`--report` 默认 `ops_report_{timestamp}.md`） |
| `--apply` | 实际执行修复（与 `--fix` 搭配） | 不传则 dry-run |

---

## 5. 场景化使用指南

### 场景 A：每天上班跑一次日常巡检

```bash
# 最简单的方式
python k8s_ops_automation.py --check

# 想保存结果留档
python k8s_ops_automation.py --check --output daily_$(date +%Y%m%d).md
```

**预期耗时**：30-60 秒  
**关注点**：
- 是否有新的 CrashLoopBackOff Pod
- 磁盘使用率是否接近阈值
- GPU 是否正常

---

### 场景 B：每周一做全量周巡检

```bash
python k8s_ops_automation.py --full-check --output weekly_$(date +%Y%m%d).md
```

**预期耗时**：2-3 分钟  
**关注点**：
- ES 集群状态是否为 green
- K8s 证书是否在 90 天内过期
- 本周是否有新增的 Warning 事件

---

### 场景 C：发现异常 Pod 后进行深度分析

某天巡检发现 `doc-search-worker` 异常：

```bash
# Step 1: 快速确认情况
python k8s_ops_automation.py --check

# Step 2: 深度分析
python k8s_ops_automation.py --analyze
```

工具会自动：
1. 找到所有异常 Pod
2. 拉取崩溃日志
3. 匹配 6 类已知错误签名
4. 如果未匹配，提取通用错误关键词供人工判断

---

### 场景 D：执行一键修复

假设周报显示 memory-service 崩溃 11,527 次，需要修复：

```bash
# Step 1: 先看分析结果
python k8s_ops_automation.py --analyze

# Step 2: DRY-RUN 看看要执行什么
python k8s_ops_automation.py --fix memory

# Step 3: 确认无误后实际执行
python k8s_ops_automation.py --fix memory --apply
```

同样流程适用于 `--fix agi` 和 `--fix cleanup`。

---

### 场景 E：按步骤引导排查复杂问题

遇到一个没见过的问题：

```bash
python k8s_ops_automation.py --debug
```

然后按菜单选择：
1. 先选 **场景 7（一键诊断）** — 快速扫一遍已知问题
2. 没匹配到 → 选 **场景 1（CrashLoopBackOff 排查）** — 按标准流程走
3. 如果是网络问题 → 选 **场景 5（服务通信排查）**
4. 如果是性能问题 → 选 **场景 6（慢查询定位）**

---

### 场景 F：向上汇报时生成报告

```bash
# 生成完整报告
python k8s_ops_automation.py --report --output /share/ops_report_20260508.md
```

报告是标准 Markdown，可直接粘贴到：
- 周报文档
- 故障复盘报告
- 团队知识库

---

## 6. 架构说明

### 6.1 模块关系

```
k8s_ops_automation.py
│
├── RemoteExecutor          ← 通信层：封装 CDP Relay SSH
│   ├── exec(command)       ← 执行单条命令
│   ├── multi_exec(list)    ← 批量执行
│   ├── kubectl_get()       ← kubectl get 快捷方法
│   ├── kubectl_logs()      ← kubectl logs 快捷方法
│   └── close()             ← 清理连接
│
├── HealthChecker           ← 监控层：执行检查项
│   ├── quick_check()       ← 5 项日常检查
│   └── full_check()        ← 10+ 项全量检查
│
├── LogAnalyzer             ← 分析层：日志采集 + 签名匹配
│   └── analyze_abnormal_pods()
│
├── FixRunner               ← 修复层：DRY-RUN 保护
│   ├── fix_memory_service()
│   ├── fix_agi_workers()
│   └── fix_cleanup_jobs()
│
├── DebugWizard             ← 引导层：交互式排查
│   └── 7 种场景 handler
│
└── ReportGenerator         ← 输出层：Markdown 报告
    └── generate()
```

### 6.2 数据流

```
用户 CLI
  │
  ▼
主入口 main() → argparse 解析参数
  │
  ├── --check     → HealthChecker.quick_check()
  ├── --full-check → HealthChecker.full_check() + LogAnalyzer
  ├── --analyze   → LogAnalyzer.analyze_abnormal_pods()
  ├── --debug     → DebugWizard.run()
  ├── --fix       → FixRunner 对应方法
  └── --report    → HealthChecker + LogAnalyzer + ReportGenerator
                        │
                        ▼
                  RemoteExecutor.exec()
                        │
                        ▼
                  cdp_relay_client.py (CDP Relay SSH)
                        │
                        ▼
                  目标服务器 kubectl / bash
```

### 6.3 关键设计决策

| 决策 | 理由 |
|------|------|
| **所有修复默认 DRY-RUN** | 避免误操作导致生产服务中断 |
| **通过 CDP Relay 而非直连 SSH** | 目标服务器无公网 SSH 端口，Relay 是唯一通道 |
| **已知错误签名硬编码在代码中** | 无外部数据库依赖，单文件即开即用 |
| **异步 (async/await)** | CDP Relay 的 WebSocket 通信天然异步，避免阻塞 |
| **不依赖第三方 Python 包** | 仅需标准库 + cdp_relay_client.py |

---

## 7. 已知错误签名数据库

工具内置 6 类已知错误签名，用于自动化日志匹配：

| ID | 名称 | 严重程度 | 匹配 Pod | 修复操作 | 来源 |
|----|------|---------|---------|---------|------|
| `EASYPACK_AUTH_FAIL` | Easypack 授权检查失败 | **P0** 🔴 | `agi-dev-platform-*` | `--fix agi` | 实际分析报告 |
| `ES_ALIAS_CONFLICT` | ES 别名冲突 (ab_messages) | **P0** 🔴 | `memory-service` | `--fix memory` | 实际分析报告 |
| `REDIS_SENTINEL_TIMEOUT` | Redis Sentinel 超时 | P2 🟡 | `workflow-worker` | 需手动调整 | 实际分析报告 |
| `CRONJOB_CLOCK_SKEW` | CronJob 时钟偏移 | P3 🟠 | `easydata-mariana-ct-scheduler` | 需手动调整 | 实际分析报告 |
| `GPU_DEVICE_PLUGIN_RESTART` | nvidia-device-plugin 频繁重启 | P1 🔴 | `nvidia-device-plugin` | 需手动排查 | 实际分析报告 |
| `HPA_METRICS_MISSING` | HPA metrics-server 缺失 | P3 🟠 | 无（全局问题） | 需手动部署 | 实际分析报告 |

### 签名匹配机制

```
Pod 崩溃日志
    │
    ▼
遍历 6 个 KNOWN_ERROR_SIGNATURES
    │
    ├─ match_pods 过滤：Pod 名是否包含关键词
    │     └─ 是 → 用 pattern 正则匹配日志内容
    │           ├─ 匹配 → 输出已知错误诊断
    │           └─ 不匹配 → 跳过
    │
    └─ 全部未匹配 → 通用关键词扫描 (Error/panic/FATAL/OOMKill...)
```

### 如何添加新签名

编辑 `k8s_ops_automation.py` 中的 `KNOWN_ERROR_SIGNATURES` 列表，按以下格式添加：

```python
{
    "id": "MY_NEW_ERROR",           # 唯一 ID，大写字母 + 下划线
    "name": "描述性名称",            # 显示给用户看的名称
    "severity": "P2",               # P0/P1/P2/P3
    "pattern": r"error.*keyword",   # 日志匹配正则（re.IGNORECASE）
    "match_pods": ["pod-name"],     # Pod 名称关键词过滤
    "description": "问题描述",       # 诊断说明
    "fix_action": None,             # 关联的 --fix 操作（或 None）
    "fix_desc": "修复建议",          # 修复指引
}
```

---

## 8. DRY-RUN 安全保护机制

### 8.1 设计原则

所有修复操作（`--fix memory` / `--fix agi` / `--fix cleanup`）**默认不执行实际修改**，只打印将要执行的命令。

### 8.2 工作方式

```bash
# DRY-RUN 模式：只打印计划，不执行
$ python k8s_ops_automation.py --fix memory
■ 修复 memory-service (ES 别名冲突)

  Step 1: 检查 ES 索引状态
    ab_messages 文档数: 0

  ⚠ DRY-RUN 模式 — 不会执行实际修改
  将执行:
    kubectl exec elasticsearch-7-0 -n default -- curl -s -XDELETE 'localhost:9200/ab_messages'
    kubectl rollout restart deployment memory-service -n ai-apaas

  使用 --apply 参数实际执行
```

### 8.3 二次确认机制

`--fix memory --apply` 模式下，如果索引中**有数据**（`doc_count > 0`），工具会提示确认：

```
⚠ 索引有 1500 条数据
确认删除? (yes/no):
```

输入 `yes` 才会继续执行。

### 8.4 安全建议

- **不要在 `--apply` 前加 `&` 或放入脚本循环**
- 修复前建议先跑 `--analyze` 确认问题根因
- `--fix cleanup` 虽然安全（只删已完成的 Job），但也建议先 dry-run 看看影响范围

---

## 9. 常见问题与故障排除

### Q1: `cdp_relay_client.py` 找不到

```
❌ cdp_relay_client.py 未找到
```

**解决**：确保 `cdp_relay_client.py` 文件与 `k8s_ops_automation.py` 在同一目录。如果缺失，从 git 恢复：

```bash
cd D:\OpenClaw
git show e9764be8:JobsOfAndy/ABPltf/cdp_relay_client.py > JobsOfAndy/ABPltf/cdp_relay_client.py
```

### Q2: CDP 页面未就绪

```
❌ CDP 页面未就绪。请确保:
   1. Chrome 已打开远程调试端口 (localhost:9222)
   2. WebRelay 页面已打开 (webrelay.weiyun.baidu.com)
   3. 已完成登录 + relay 密码认证
   4. 在 WebRelay 页面右下方点击「连接」按钮建立隧道
```

**解决**：按提示逐个检查，最常见的原因是 WebRelay 页面被关闭或连接按钮未点击。

### Q3: SSH 登录失败

```
❌ SSH 登录失败
```

**解决**：
- 检查 `root_password.txt` 密码是否正确
- 检查目标服务器是否可达
- 确认 `--host` 参数是否正确（默认 `gzbh-intel023.gzbh`）

### Q4: 命令执行超时

```
[!] 命令执行异常: timeout
```

**解决**：
- 某些命令（如 `nvidia-smi` 或 `kubeadm certs check-expiration`）本身耗时较长
- 工具已设置 30s 默认超时，网络慢时可以重试
- 如果某个检查项持续超时，跳过后单独排查

### Q5: 工具输出乱码

终端显示中文乱码（如 `鏃ュ父`）：

**解决**：这是 Windows 终端编码问题。工具内部使用 UTF-8，请在终端中执行：

```bash
# Windows PowerShell
chcp 65001
```

### Q6: 没有异常但报告显示有错

某些情况下 `kubectl get pods` 会输出表头行（如 `NAMESPACE NAME READY ...`），导致工具误判为有异常 Pod。这是已知的 cosmetic 问题——请以工具输出的具体 Pod 名为准，如果表头行被误计，忽略即可。

---

## 10. 扩展与自定义

### 10.1 添加新的检查项

在 `HealthChecker` 类中添加方法，然后在 `quick_check()` 或 `full_check()` 中调用：

```python
async def check_custom(self):
    print(f"\n{color('bold', '■ 自定义检查')}")
    out = await self.exec("your_command_here")
    if "success" in out:
        self._add("ok", "自定义检查", "正常")
    else:
        self._add("err", "自定义检查", "异常", out[:200])
```

### 10.2 添加新的修复操作

在 `FixRunner` 类中添加方法，然后在 `main()` 的 `--fix` 分支中注册：

```python
async def fix_custom(self, dry_run: bool = True) -> bool:
    print(f"\n{color('bold', '■ 自定义修复')}")
    if dry_run:
        print(f"  {color('warn', '⚠ DRY-RUN')}")
        print(f"  kubectl ...")
        return True
    # 实际执行...
    return True
```

### 10.3 配置环境变量

| 变量 | 作用 | 默认值 |
|------|------|--------|
| `SSH_HOST` | SSH 目标主机 | `gzbh-intel023.gzbh` |
| `SSH_USER` | SSH 用户名 | `buanan` |
| `ROOT_PASSWORD` | root 密码（替代密码文件） | 无 |
| `ROOT_PASSWORD_FILE` | 密码文件路径 | `root_password.txt` |

---

> **版本记录**
> - v1.0 (2026-05-08): 初始版本，基于服务日志全量异常分析报告和运维方案与 Debug 手册实现