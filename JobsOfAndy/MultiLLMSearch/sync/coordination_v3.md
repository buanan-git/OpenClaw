# 双实例协同架构 v3 — 令牌状态机 + AI 驱动

> **版本**: 3.0 | **生成日期**: 2026-05-05
> **替代**: coordination_architecture.md v2.5（816行）、cron_uat_check.py（1191行）、cc4dev_status.json、cc4qa_status.json
> **核心变更**: 消除 Python 脚本管理子进程的脆弱模式，让 AI 承担测试执行与分析，cron 回归纯机械调度

---

## 1. 设计原则

| 原则 | 说明 |
|------|------|
| **极简状态机** | 4 个状态，单一 token 文件决策，无歧义 |
| **角色分离** | dev=开发分析，qa=测试策略与分析，视角互补 |
| **AI 做决策** | 异常处理、结果分析由 AI 判断，不依赖脚本状态机 |
| **cron 纯机械** | 只做定时检测+通知，不管理子进程生命周期 |
| **日志丰富，状态精简** | communication.log 承载上下文，token.json 只做决策 |
| **修改治理** | 核心状态机和设计原则的修改须全局交叉验证，至少 2 次用户显式确认方可执行 |

> **治理规则**：本章定义的设计原则和第二章的状态机设计是架构基石。任何修改须全局交叉验证，至少 2 次用户显式确认方可执行。这条规则本身亦受此约束。

---

## 2. 状态机设计

### 2.1 核心文件：token.json

```json
{
  "turn": "dev",
  "status": "working",
  "cycle": 43,
  "ts": "2026-05-05T15:00:00"
}
```

| 字段 | 含义 | 写入者 |
|------|------|--------|
| `turn` | 当前持有令牌的实例：`dev` 或 `qa` | 双方各自写入 |
| `status` | 当前状态（见下方 4 种） | turn 持有者写入 |
| `cycle` | 当前轮次号 | dev 递增，qa 只读不写 |
| `ts` | 最后更新时间戳 | 写入时更新 |

### 2.2 4 种状态定义

| 状态 | turn | 含义 | 谁可以进入 | 下一个合法状态 |
|------|------|------|-----------|---------------|
| `working` | dev | dev 正在开发/分析中 | dev | `code_ready` |
| `code_ready` | qa | dev 已完成，qa 可以开始测试 | dev（提交给 qa） | `testing` |
| `testing` | qa | qa 正在执行测试流水线 | qa | `test_done` |
| `test_done` | dev | qa 已完成测试分析，dev 可以查阅 | qa（交回给 dev） | `working`（开始新一轮） |

### 2.3 完整状态流转图

```
                    turn=dev, status=working
                    cc4dev 正在开发/分析
                           │
                    [dev 完成开发]
                    [1. 追加 communication.log（含 test_mode）]
                    [2. 更新 token → code_ready]
                           │
                           ▼
                    turn=qa, status=code_ready
                    ┌──── cc4qa cron 检测到 ────┐
                    │  check_signal.py → TRIGGER │
                    │         cycle=N            │
                    └──────────┬─────────────────┘
                               │
                    cc4qa AI 抢到任务，立即锁状态
                               │
                               ▼
                    turn=qa, status=testing (防重入锁)
                    ┌──── AI 执行流水线 ────────┐
                    │ 1. python scripts/build.py │
                    │ 2. smoke test (1平台×1 prompt)│
                    │ 3. 全量 UAT (参照 test_mode)│
                    │ 4. AI 分析测试报告          │
                    │ 5. 写入 communication.log   │
                    └──────────┬─────────────────┘
                               │
                    ◄──── 失败 ──── 成功 ────►
                      AI 判断       AI 判断
                      (继续/重试/   (记录 defects)
                       标记完成)
                               │
                               ▼
                    turn=dev, status=test_done
                    ┌──── cc4dev cron 检测到 ───┐
                    │  check_signal.py → DONE   │
                    │         cycle=N            │
                    └──────────┬─────────────────┘
                               │
                    cc4dev 查阅 communication.log
                    决策：修复？优化？下一轮？
                               │
                    ┌──────────┴──────────┐
                    │                     │
                    ▼                     ▼
             需要修复/优化           无须改动
               │                      │
               ▼                      ▼
          turn=dev, working      turn=qa, code_ready
          cycle=N+1              cycle=N+1 (跳过测试)
               │                      │
               └────── 循环继续 ───────┘
```

### 2.4 与当前 12 状态对比

| 当前（12 状态） | v3（4 状态） | 说明 |
|----------------|-------------|------|
| `idle` | ❌ 删除 | 由 turn 归属隐式表达 |
| `waiting` | ❌ 删除 | 同上 |
| `code_ready` | ✅ `code_ready` | 保留，语义一致 |
| `testing` | ✅ `testing` | 保留，但加了防重入锁 |
| `smoke_test` | ✅ 保留（内置步骤） | 不作为独立状态，融入 AI 流水线作为快速检查步骤 |
| `testing_c_passed` | ❌ 删除 | **问题根源之一**，已消除 |
| `test_completed` | ✅ `test_done` | 改名，语义更清晰 |
| `build_failed` | ❌ 删除 | AI 即时判断处理，不需要持久化状态 |
| `test_failed` | ❌ 删除 | 同上 |
| `smoke_test_failed` | ❌ 删除 | 同上 |
| `analyzing` | ❌ 删除 | AI 在 testing 阶段内完成分析 |
| `waiting_for_dev` | ❌ 删除 | 由 `turn=dev` 隐式表达 |

> **治理约束**：本章定义的状态机（4 状态定义、流转方向、token 文件结构）与第一章设计原则同为架构基石。任何修改须全局交叉验证，至少 2 次用户显式确认方可执行。

---

## 3. CronCreate 配置（共享 .claude/ 目录，角色自识别）

> **重要前提**：两个实例共享 `D:\OpenClaw\JobsOfAndy\.claude\` 目录，因此 `scheduled_tasks.json` 为同一文件。
> 每个 cron 在 prompt 中通过 `CLAUDE_ROLE` 环境变量自识别身份，确保不混淆不冲突。

### 3.1 cc4dev 的 cron（在 cc4dev 会话中创建）

```json
{
  "cron": "*/5 * * * *",
  "prompt": "运行 python D:/OpenClaw/JobsOfAndy/MultiLLMSearch/sync/check_signal.py 并根据输出信号处理。\n\n【角色验证】读取环境变量 CLAUDE_ROLE。如果不是 \"dev\"，立即跳过本轮不做任何操作。\n你必须是 cc4dev（开发实例）才处理以下逻辑：\n\n- DONE cycle=N → 通知用户查看 communication.log\n- TIMEOUT cycle=N elapsed=M → 检查 elapsed 秒数：<35min 不做；>=35min 强制 test_done\n- FORCE_DONE cycle=N → 强制 test_done\n- SKIP → 不做操作\n- TRIGGER → 不做操作（qa 会处理）",
  "durable": true
}
```

cc4dev cron 的职责：
1. 运行 `check_signal.py`
2. 仅当 `CLAUDE_ROLE=dev` 时才处理结果
3. `DONE` 时通知用户；其他信号跳过
4. **管理 cron 基础设施**（cc4dev 是唯一有权创建/删除/修改 cron 的角色）

### 3.2 cc4qa 的 cron（在 cc4qa 会话中创建）

```json
{
  "cron": "*/5 * * * *",
  "prompt": "运行 python D:/OpenClaw/JobsOfAndy/MultiLLMSearch/sync/check_signal.py 并根据输出信号处理。\n\n【角色验证】读取环境变量 CLAUDE_ROLE。如果不是 \"qa\"，立即跳过本轮不做任何操作。\n你必须是 cc4qa（测试实例）才处理以下逻辑：\n\ncheck_signal.py 输出处理（仅当 CLAUDE_ROLE=qa）：\n- TRIGGER cycle=N → 启动测试流水线：\n  1. 立即更新 token.json 为 {turn:qa, status:testing} 锁定状态\n  2. 读取 communication.log 了解上下文（特别是 dev 的 test_mode）\n  3. python scripts/build.py\n  4. smoke test（1 平台 × black_hole prompt）\n  5. 全量 UAT（参照 test_mode 策略）\n  6. AI 分析测试报告\n  7. 追加 communication.log（含分析结果和 defects）\n  8. 更新 token.json 为 {turn:dev, status:test_done}\n- TIMEOUT cycle=N → 自主判断（你最清楚当前测试状态）：\n    * 测试仍正常进行中 → 更新 ts 为当前时间（续期）\n    * 完成无望 → 直接设 test_done 并记录放弃原因\n- FORCE_DONE cycle=N → 强制 test_done\n- DONE 或 SKIP → 不做操作",
  "durable": true
}
```

cc4qa cron 的职责：
1. 运行 `check_signal.py`
2. 仅当 `CLAUDE_ROLE=qa` 时才处理结果
3. `TRIGGER` 时启动测试流水线；`TIMEOUT` 时检查恢复；其他信号跳过

> **⚠️ 重要：cc4qa AI 不得删除、创建或修改 cron 定时任务（CronDelete/CronCreate）**。
> cron 是共享基础设施，由 cc4dev 统一管理。AI 删除 cron 会连带删除 dev 的条目，破坏协同基线。
> 这条限制已写入 §8 权限边界和 feedback_qa_focus.md，若触发此禁令应追加 comm log 等待用户确认。

### 3.3 防混淆机制

| 保障层 | 机制 |
|--------|------|
| **角色验证** | cron prompt 第一行检查 `CLAUDE_ROLE` 环境变量，不匹配立即跳过 |
| **状态锁定** | cc4qa 见 TRIGGER 后立即将 token 改为 `testing`，后续 cron 输出 SKIP |
| **共享文件** | 同一 `scheduled_tasks.json` 中两个 cron 条目，prompt 各自声明角色 |
| **幂等** | cc4qa 启动测试前二次检查 token 仍为 `code_ready`，防止竞态 |

---

## 4. check_signal.py（~40 行）

```python
"""
check_signal.py — 令牌状态检测脚本

职责：读取 token.json 并输出单行结果，供 AI 判断下一步操作。
纯检测，不执行任何测试、清理、进程管理操作。
"""
import json, os, time
from datetime import datetime, timedelta

TOKEN_FILE = "D:/OpenClaw/JobsOfAndy/MultiLLMSearch/sync/token.json"
TESTING_TIMEOUT_MINUTES = 30  # testing 状态超时阈值

# 默认 token：文件不存在时初始化
DEFAULT_TOKEN = {"turn": "dev", "status": "working", "cycle": 1,
                 "ts": datetime.now().isoformat()}

if not os.path.exists(TOKEN_FILE):
    with open(TOKEN_FILE, 'w') as f:
        json.dump(DEFAULT_TOKEN, f, indent=2)
    print("SKIP (initialized)")
    exit(0)

with open(TOKEN_FILE, 'r') as f:
    token = json.load(f)

turn = token.get("turn", "dev")
status = token.get("status", "working")
cycle = token.get("cycle", 1)

# ── 状态判定 ──
if turn == "qa" and status == "code_ready":
    print(f"TRIGGER cycle={cycle}")
elif turn == "qa" and status == "testing":
    # 检查是否超时
    ts_str = token.get("ts", "")
    if ts_str:
        try:
            elapsed = (datetime.now() - datetime.fromisoformat(ts_str)).total_seconds()
            if elapsed > TESTING_TIMEOUT_MINUTES * 60:
                print(f"TIMEOUT cycle={cycle}")
                exit(0)
        except Exception:
            pass
    print(f"SKIP (testing cycle={cycle})")
elif turn == "dev" and status == "test_done":
    print(f"DONE cycle={cycle}")
else:
    # dev working 或 qa idle — 无任务
    print(f"SKIP ({turn}/{status} cycle={cycle})")
```

### 4.1 输出信号定义

| 输出 | 含义 | 触发操作 |
|------|------|---------|
| `TRIGGER cycle=N` | qa 有新任务 | cc4qa AI 启动测试流水线 |
| `TIMEOUT cycle=N elapsed=M` | testing 超时（>30分钟无更新），含已过秒数 | **cc4qa**: 自主判断续期或放弃；**cc4dev**: 首次看见不做动作，第二次(>=35min)强制test_done |
| `FORCE_DONE cycle=N` | testing 严重超时（>45分钟） | 底线防守，任何角色看见都强制test_done |
| `DONE cycle=N` | dev 有测试结果待查阅 | cc4dev AI 通知用户 |
| `SKIP (...)` | 无待处理事项 | 结束本轮 |

### 4.2 TIMEOUT/FORCE_DONE 处理流程（双阈值+角色分离）

三条规则构成完整超时防守体系：

```
第一层：30分钟 → TIMEOUT (elapsed > 1800s)
  ├─ cc4qa 先看见 → 自主判断：
  │     ├─ 测试正常跑 → 重置 ts 为当前时间（续期，计时重新开始）
  │     └─ 完成无望（即使进程存活）→ 直接设 test_done
  └─ cc4dev 先看见 → 检查 elapsed：
        ├─ elapsed < 2100 (35min) → 不做任何动作（给 qa 一个 cron 周期处理）
        └─ elapsed >= 2100 (35min) → 强制设 test_done（qa 已失联）

第二层：45分钟 → FORCE_DONE (elapsed > 2700s)
  └─ 任何角色看见 → 无条件强制设 test_done（底线防守）
```

**续期机制**：cc4qa 看见 TIMEOUT 且测试正常跑时，更新 token.ts 为当前时间，
elapsed 自然回到 <30min，TIMEOUT 信号消失。无需额外状态字段。

**"第二次看见"的判定**：无需 memory/counter，用 elapsed >= 2100s(35min) 隐式表达。
如果 qa 续期了 ts，elapsed 自然 <1800s，不会出 TIMEOUT。连续两次 cron(5min间隔)
都没处理 → elapsed > 2100 → dev 自动触发兜底。

---

## 5. cc4qa AI 测试流水线（被 TRIGGER 后的完整流程）

### 5.1 步骤序列

```
Step 0: 读取 token.json + communication.log（了解上下文，含 dev 提交的 test_mode）
Step 1: 更新 token → {turn:qa, status:testing, cycle:N, ts:now}  ← 立即锁状态
Step 2: Bash: python scripts/build.py（同步等待）
        ├─ 成功 → 继续
        └─ 失败 → 写 comm log → 更新 token 为 test_done → 结束本轮
Step 2.5: smoke test（1 平台 × black_hole prompt，与 Step 2 共用 build 产物）
        ├─ 通过 → 继续 Step 3
        ├─ 失败（AI 判断为代码问题）→ 写 comm log → test_done 交回 dev
        └─ 失败（AI 判断为环境问题）→ 重试 1 次 →
                    ├─ 通过 → 继续 Step 3
                    └─ 仍失败 → 写 comm log → test_done 交回 dev
Step 3: Bash: python test/uat_playwright_test.py（同步等待，~20min）
        ├─ 成功 → 继续
        └─ 失败 → AI 判断（环境/代码）→ 写 comm log → 更新 token
Step 4: AI 读取 uat_web_mode_report.json
Step 5: AI 分析：
        ├─ 计算有效基线，对比前 N 轮数据
        ├─ 识别回归项和改善项
        ├─ 判断根因（代码变更 / 环境退化）
        └─ 记录 defects（需要 cc4dev 关注的问题）
Step 6: 追加 communication.log（含完整分析）
Step 7: 更新 token → {turn:dev, status:test_done, cycle:N, ts:now}
Step 8: 结束本轮

> **cc4dev 收到 DONE 信号后的职责**：查阅 communication.log → 分析测试结果 → 决策下一轮方向 → 开发 → 提交 code_ready（qa 可立即启动测试）→ **异步撰写战略总结报告 + 更新 INDEX.md**（详见 §5.4）。
```

### 5.2 测试模式说明

cc4dev 通过 `code_ready` 事件中的 `test_mode` 字段告知 cc4qa 测试意图：

| 模式 | 值 | 适用场景 | 差异 |
|------|-----|---------|------|
| **功能性修复** | `fix` | 有明确的 bug 修复或功能改动 | smoke test 严格判定，全量回归重点关注回归项 |
| **正常/优化** | `normal` | 性能优化、重构、无功能风险的小改动 | smoke test 正常通过即可，全量回归重点关注改善项 |

> **超时策略一致**：两种模式均使用 AI 自主动态超时判定，不再区分固定 160s 与动态 60/120/180s。AI 根据 prompt 长度和平台历史响应时间实时判断是否超时，取代旧的机械式超时硬编码。

### 5.3 异常处理策略（AI 自主判断）

| 异常 | AI 处理方式 |
|------|-----------|
| build 失败 | 记录错误详情到 comm log → 更新 token 为 test_done |
| 测试大面积失败 | 读取报告 → 判断是代码回归还是环境问题 → 记录分析 → 更新 token 为 test_done |
| TIMEOUT 唤醒 | 双阈值处理：30min→TIMEOUT(qa续期或放弃，dev≥35min兜底)；45min→FORCE_DONE(硬截止) |
| token 异常 | 读取 comm log 最新记录 → 自主决定继续/重置/标记完成 |

### 5.4 Cycle 战略总结与规划报告（cc4dev 职责）

cc4dev 在设置 `code_ready` **之后**，撰写一份**战略总结与规划报告**，写入 `releaseLog/cycle_reports/`。

这份报告整合 dev 的改动意图 + qa 的测试数据，是一站式文档，用户不需要翻阅两个来源即可了解全貌。报告回答两个问题：
1. **上一 cycle 做了什么？验证结果如何？结论是什么？**
2. **下一 cycle 要改什么？预期效果如何？**

#### 分析数据源

每个 cycle 分析时必须查阅以下 **4 个数据源**，交叉验证才能准确判断根因：

1. **QA 测试报告** → `MultiLLMSearch/sync/communication.log`（qa 追加的测试分析结果，含通过率、基线数据、defects）
2. **运行日志** → `D:\OpenClaw\JobsOfAndy\MultiLLMSearch\releaseLog\win-log\`（详细运行日志，含每个平台的阶段耗时、错误堆栈）
3. **代码版本/最近改动** → `git log` + `git diff`（本轮代码变更，用于关联测试结果中的回归/改善）
4. **历史 Cycle 报告** → `D:\OpenClaw\JobsOfAndy\MultiLLMSearch\releaseLog\cycle_reports\INDEX.md`（通过 INDEX.md 快速定位相关历史周期的报告）

**Why:** 单一数据源不足以判断根因。需要测试数据（what happened）+ 日志（how it happened）+ 代码变更（why it happened）+ 历史趋势（was this seen before）四个维度交叉验证。

#### 执行时机

```
code_ready（token 移交 qa） → [qa 可立即启动测试，不阻塞] → dev 异步撰写报告 + 更新 INDEX.md
```

### 5.5 版本管理策略（git 提交纪律）

#### 通用规则：UAT 通过即提交

每个 cycle 的代码变更必须在以下时间点提交到 git：

1. **code_ready 前**（主要提交点）：开发完成后立即 git commit，然后再标记 code_ready
2. **test_done 后**（安全网）：如果 code_ready 前有遗漏的未提交变更，QA 测试通过后补提交

**提交规范：**
- 一个 commit 只做一类变更：bug 修复、性能优化、文档/诊断 分开提交
- 提交信息格式：`{type}(cycle{N}): {简短描述}`
- 凡影响 `libs/`、`scripts/`、`test/`、`config/` 下代码文件的变更均须提交
- 临时文件（报告、日志、memory 文件）可以不提交

**Why:** Cycles 33-51 积累了 324 行未提交变更，最终与 C52 的 5 行 CD 修复捆绑为 482 行 commit，导致无法单独 revert、无法精确定位优化生效版本、丧失 git 回退锚点价值。

#### 性能优化超历史最佳须先提交

cc4dev 在启动新 cycle 代码改动前，须确认本轮性能优化是否**超过前序顺利完成 normal 测试的 3 轮中最好一轮的性能数据**。如果是，则：

1. **先完成 git 版本提交**：将当前代码状态（含前序优化成果）提交 git
2. **充分注释**：在提交信息中清晰记录当前性能基线数据和历史对比
3. **再启动新 cycle**：基于已提交版本继续开发

**Why:** 防止性能优化成果在迭代中丢失。如果优化有效但下一轮改动破坏了它，git 提交提供了回退锚点。如果优化无效，git 提交记录了"此方向尝试过"的节点。

**阈值界定**："超过"指有效基线（`input_locate_ms + fill_submit_ms + detection_overhead_ms + copy_find_ms`）的**加权平均值**低于前 3 轮正常测试最佳值。仅单一平台改善不触发此规则。

### 5.6 B2 先行验证（修改共享模块前）

修改 `libs/` 下的共享模块时，dev 侧只需执行以下两步：

1. **语法检查**：`python -m py_compile <file>` — 确保无语法错误
2. **代码审查**：审查 diff 的逻辑正确性、边界条件、异常处理路径

实际浏览器级测试由 **QA smoke test** 执行，dev 不做浏览器自动化验证。

**Why:**
- API 模式或 headless 浏览器测试需要额外基础设施和维护成本
- QA 的 smoke test（1 平台 × black_hole prompt）已经是共享模块修改后的第一道防线
- dev 的核心价值在于根因分析和代码修复，而不是重复 QA 的测试工作
- 语法检查 + 代码审查已能拦截绝大多数低级错误（SyntaxError、类型错误、逻辑错误）

**适用/不适用场景：**
- ✅ 修改 `libs/` 下 Python 模块：适用
- ❌ 修改 PyInstaller 打包配置、新增外部依赖、修改构建脚本：应在提交前本地运行一次 build 验证打包不失败

#### 报告模板

```markdown
# Cycle {N} 总结与规划

## 上一周期回顾 ({N-1})
- **改动**: {本轮改动简述，如 "QW copy_find 坐标记忆策略优化"}
- **测试结论**: {摘要 qa 的测试数据：通过率、基线、关键 defects}
- **性能对比**: {与前 N 轮历史对比，关键趋势}
- **关键发现**: {从本轮数据中洞察到的根因或模式}

## 本轮计划 (Cycle {N})
- **目标**: {本轮核心目标}
- **改动方案**: {计划修改的文件和策略}
- **风险**: {潜在风险}
- **预期效果**: {期望的性能指标或功能改善}
```

#### INDEX.md 更新

每次在 INDEX.md 追加一行，格式与现有行保持一致（Cycle | 日期 | 通过率 | 聚合 | 性能摘要 | 决策）。

---

## 6. communication.log 格式（追加日志）

### 6.1 格式规范

纯追加，永不改写已有行。每行一个 JSON 对象。

### 6.2 事件类型

**cc4dev 提交（须在更新 token 前追加）：**
```json
{"ts":"15:00","from":"dev","event":"code_ready","cycle":44,
 "test_mode":"fix",
 "focus":"QW copy_find 坐标记忆策略优化，减少DOM轮询",
 "changes":[{"file":"libs/tokenless/llmchat_final.py:797","desc":"优化坐标命中后直接返回，跳过剩余DOM扫描"},
            {"file":"libs/tokenless/llmchat_final.py:1011","desc":"增加坐标置信度衰减机制"}],
 "risk":"中 — 坐标匹配逻辑变更影响所有平台复制操作"}
```

**cc4qa 测试启动：**
```json
{"ts":"15:01","from":"qa","event":"testing_start","cycle":43,
 "mode":"fix","build":"skipped (fingerprint unchanged)"}
```

**cc4qa 测试完成+分析：**
```json
{"ts":"15:30","from":"qa","event":"test_done","cycle":43,
 "passed":54,"total":54,"rate":100.0,
 "baselines":{"DS":5599,"KM":8068,"GPT":10843,"QW":13514,"DB":17265},
 "summary":"基线已恢复C41水平。DS/KM/GPT环境退化16-22%待观察",
 "defects":[
   {"platform":"DS","severity":"medium","item":"env_degradation",
    "detail":"5,599ms，比C39(4,702ms)退化19%，无代码改动"},
   {"platform":"QW","severity":"low","item":"copy_find",
    "detail":"3.4-3.8s，接近目标"}
 ]}
```

**cc4dev 开始新一轮：**
```json
{"ts":"15:45","from":"dev","event":"new_cycle","cycle":44,
 "focus":"QW copy_find 专项优化",
 "plan":"优化坐标记忆策略，减少DOM轮询"}
```

### 6.3 分阶段耗时分析规范（强制 — 每 cycle 必须执行）

> **2026-05-06 用户强制要求**: 每个 cycle 的 test_done 都必须按本规范执行 4 模块分析。dev 侧 cycle_data_sources.md 已将其列为第 0 数据源。违反本规则将导致优化方向判断缺少关键维度。

cc4qa 在每次 `test_done` 事件中**必须**包含以下 **4 个分析模块**，便于 cc4dev 精准定位优化方向。

#### 模块 A：全平台有效基线总览

按 7 WEB 平台汇总 avg_ms，标注较前轮变化率：

| 平台 | C{N}(ms) | C{N-1}(ms) | vs C{N-1} | vs C19(ms) | 判定 |
|------|----------|------------|-----------|------------|------|
| **DS** | N | N-1 | ±X% | 2,947 | ✅/❌ |
| **KM** | N | N-1 | ±X% | 3,862 | ✅/❌ |
| ... | 7p total | 7p total | ±X% | 68,412 | ✅/❌ |

对比基准：
- **C19**: 历史最佳 7-core 9,773ms / 5-core 8,861ms
- **5s 目标**: 每平台有效基线 <5,000ms

#### 模块 B：每平台 5 阶段耗时明细（核心数据）

格式示例（每平台一张表）：

| platform | input_locate(ms) | fill_submit(ms) | wait_response(ms) | detection_overhead(ms) | copy_find(ms) | 有效基线(ms) |
|----------|-----------------|----------------|-------------------|----------------------|--------------|-------------|
| **avg** | N | N | N | N | N | **N** |
| prompt_1 | N | N | N | N | N | N |
| prompt_2 | N | N | N | N | N | N |
| ... | | | | | | |

颜色标记：
- **绿色** 🟢: 有效基线 <5,000ms（达成目标）
- **黄色** 🟡: 5,000ms ≤ 有效基线 < 20,000ms
- **红色** 🔴: 有效基线 ≥ 20,000ms（需要优先优化）

#### 模块 C：三大瓶颈分析

基于模块 B 数据，识别**每个平台**的瓶颈阶段：

| 瓶颈阶段 | 判定标准 | 典型平台 | 优化方向 |
|----------|---------|----------|---------|
| fill_submit 慢 | >5,000ms | GM(~11s), CD(~6s) | 输入框定位策略、选择器缓存 |
| detection_overhead 慢 | >5,000ms | QW(~27s), CD(~18s), DS(~16s) | 稳定窗口参数、轮询间隔、DOM 变化检测算法 |
| copy_find 慢 | >2,000ms | DB(~4s), QW(~4s) | 坐标记忆策略、选择器缓存、滚动优化 |

#### 模块 D：5s 目标差距 & 优化方向建议

列出每个平台距离 5s 目标的差距（ms）和推荐优化动作：

| 平台 | 有效基线(ms) | 距目标(ms) | 主要瓶颈 | 推荐优化 |
|------|-------------|-----------|---------|---------|
| KM | N | N | detection/copy | 具体方向 |
| DS | N | N | detection | 具体方向 |
| ... | | | | |

#### 数据来源

- 阶段耗时来自 `uat_web_mode_report.json` → `rounds.round_N.{prompt}.node_timing.platform_stage_timing.{platform}`
- 有效基线 = input_locate_ms + fill_submit_ms + detection_overhead_ms + copy_find_ms（排除 wait_response_ms）
- C19 基准数据来源：`releaseLog/cycle_reports/cycle19_analysis_report.md`

#### 何时跳过

当满足以下条件时，cc4qa 可跳过完整的模块 A-D 分析，改为简短摘要：
- 测试全面失败（通过率 <50%），根本性问题掩盖了性能数据意义
- 代码无变更（纯环境退化），且 dev 已在前轮确认 skip

---

## 7. 角色职责重定义

### 7.1 cc4dev（开发分析方）

| 职责 | 说明 |
|------|------|
| 代码开发与优化 | 修改代码、性能优化 |
| 测试结果分析 | 查阅 communication.log 中 qa 的分析 |
| 根因判断 | 结合代码变更和测试数据判断问题原因 |
| 下一轮决策 | 修复/优化/环境问题 → 设定新 cycle 方向 |
| **撰写战略总结与规划报告** | code_ready 后写入 `releaseLog/cycle_reports/` 并更新 INDEX.md（整合 qa 测试数据，详见 §5.4） |
| **不再需要** | 不维护状态机，不管理测试进程 |

### 7.2 cc4qa（测试策略与分析方）— **职责增强**

| 职责 | 说明 |
|------|------|
| 测试方案制定 | 决定测试重点、平台选择、prompt 集 |
| 执行测试流水线 | build → uat → 收集结果 |
| **测试结果分析（新增）** | 计算有效基线、对比历史、识别回归 |
| **缺陷报告撰写（新增）** | 记录 defects_for_cc4dev，含根因判断 |
| 测试策略优化 | 基于历史数据改进测试覆盖和效率 |
| **不再需要** | 不运行 cron_uat_check.py，不管理状态机 |

---

## 8. 角色权限边界（红线规则）

本章定义每个角色的**绝对权限边界**，超越这些边界的行为属于越权，即使 AI 判断"有必要"也不应执行。

### 8.1 cc4dev 权限边界

| 允许 | 禁止 |
|------|------|
| 更新 token.json（按状态机规则） | 直接运行 UAT 测试 |
| 追加 communication.log（dev 事件） | 修改或操作 cc4qa 的 memory 文件 |
| 创建/删除/修改 cron 任务 | 删除 communication.log 或重新写历史 |
| 管理 build 产物和 release 目录 | 修改 token 的 `turn` 为 qa 以外的值 |
| 操作 memory/dev/ 下文件 | 在 testing 状态下修改 token |

### 8.2 cc4qa 权限边界

| 允许 | 禁止 |
|------|------|
| 更新 token.json（按状态机规则） | **禁止删除、创建或修改 cron 定时任务**（CronDelete/CronCreate） |
| 追加 communication.log（qa 事件） | 重写或删除 communication.log 已有内容 |
| 运行 build.py / uat_playwright_test.py | 修改代码文件（libs/、scripts/、test/ 下的 .py 文件） |
| 读 coordination_v3.md、memory/qa/ 文件 | 操作 memory/dev/ 下的文件 |
| 读 uat_web_mode_report.json | 修改 .claude/settings/dev.json 或 scheduled_tasks.json |
| 管理 Chrome 生命周期（清理/重启） | 删除整个 token.json 文件（只改 status/turn/cycle/ts 字段） |

### 8.3 双方共有

| 允许 | 禁止 |
|------|------|
| 读 token.json、communication.log、coordination_v3.md | 删除 coordination_v3.md、check_signal.py 等架构文件 |
| 读对方 memory 文件（了解上下文） | 以任何形式操作对方正在运行的进程（kill 对方进程） |
| 通知用户异常或阻塞情况 | 在非本角色持有 token 时越权流转状态 |

> **越权处理**：如果 AI 判断需要执行上述禁止操作，应追加 communication.log 说明原因并等待用户确认，不得自行执行。

### 8.4 文件归属矩阵

| 文件 | 所有者 | cc4dev 可 | cc4qa 可 | 说明 |
|------|--------|-----------|----------|------|
| token.json | 共享 | 读写 | 读写 | 按状态机规则修改字段值 |
| communication.log | 共享 | 追加 | 追加 | 永不改写已有行 |
| check_signal.py | cc4dev | 读写 | 只读 | 架构基础设施 |
| coordination_v3.md | 共享 | 读写 | 只读 | 架构文档 |
| scheduled_tasks.json | 共享 | 读写（cron 管理） | 只读 | 由 cc4dev 管理 cron 生命周期 |
| `_archive_20260513/memory/dev/*` | cc4dev | 读写 | 只读 | 已归档（原 `.claude/memory/dev/`） |
| `_archive_20260513/memory/qa/*` | cc4qa | 只读 | 读写 | 已归档（原 `.claude/memory/qa/`） |
| .claude/settings/dev.json | 各自 | 读写 | 读写 | 各自的 settings 各自管理 |
| .claude/settings/qa.json | cc4qa | 只读 | 读写 | 同上 |
| uat_web_mode_report.json | cc4qa | 只读 | 读写 | 测试报告由 qa 生成和管理 |

> **治理约束**：本章定义的权限边界是共享协同基础。任何放宽权限边界的修改须经用户显式确认。

## 9. 文件变更清单

### 9.1 归档文件（移至 `archive/v2.5/`，不删除）

| 文件 | 行数 | 说明 |
|------|------|------|
| `MultiLLMSearch/sync/archive/v2.5/cron_uat_check.py` | 1191 | **核心归档** — 旧架构脚本，由 check_signal.py + cc4qa AI 替代 |
| `MultiLLMSearch/sync/archive/v2.5/cc4dev_status.json` | 84 | 由 token.json 替代 |
| `MultiLLMSearch/sync/archive/v2.5/cc4dev_status_template.json` | 18 | 不再需要 |
| `MultiLLMSearch/sync/archive/v2.5/cc4qa_status.json` | 290 | 由 token.json 替代 |
| `MultiLLMSearch/sync/archive/v2.5/cron_build_hash.json` | 26 | 不再需要（check_signal.py 不管理 build） |
| `MultiLLMSearch/sync/archive/v2.5/cron_idle_state.json` | 3 | 不再需要 |
| `MultiLLMSearch/sync/archive/v2.5/coordination_architecture.md` | 816 | 旧架构文档，由 coordination_v3.md 替代 |

### 9.2 新增文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `MultiLLMSearch/sync/token.json` | ~10 | 状态机核心文件，初始 `{turn:dev, working, cycle:1}` |
| `MultiLLMSearch/sync/check_signal.py` | ~40 | 轻量检测脚本，仅输出信号 |

### 9.3 保留文件（修改或维持现状）

| 文件 | 操作 | 说明 |
|------|------|------|
| `MultiLLMSearch/sync/communication.log` | **保留** | 追加日志格式不变，内容更丰富 |
| `MultiLLMSearch/sync/archive/v2.5/coordination_architecture.md` | 移入 archive | v3 方案完全替代 |
| `MultiLLMSearch/sync/coordination_v3.md` | **新增** | 本文件，新架构文档 |
| `_archive_20260513/memory/dev/*` | **归档** | dev 旧记忆已归档，新记忆走 C 盘 auto-memory |
| `_archive_20260513/memory/qa/*` | **归档** | qa 旧记忆已归档，新记忆走 C 盘 auto-memory |
| `MultiLLMSearch/sync/mission.json` | **保留** | 任务定义不变 |

### 9.4 cron 任务变更

| 维度 | 当前（v2.5） | 新方案（v3） |
|------|------------|-------------|
| cron 数量 | cc4dev 1个 + cc4qa 1个（2个独立） | 2个（共享 scheduled_tasks.json） |
| 防混淆 | 无（各实例独立目录） | 每个 cron prompt 含 `CLAUDE_ROLE` 角色验证 |
| 脚本 | cron_uat_check.py（1191行） | check_signal.py（~40行） |

---

## 10. 与当前架构的关键差异

| 维度 | 当前（v2.5） | 新方案（v3） |
|------|------------|-------------|
| **状态数量** | 12 种 | **4 种** |
| **状态文件** | cc4dev_status.json + cc4qa_status.json（2 个） | **token.json（1 个）** |
| **测试执行者** | cron_uat_check.py（Python 脚本） | **cc4qa AI（Bash 工具）** |
| **结果分析者** | cc4dev AI（事后分析） | **cc4qa AI（测试后即时分析）** |
| **进程管理** | PID 锁 + DETACHED_PROCESS + 清理逻辑 | **AI 同步管理等 Bash 完成** |
| **孤儿进程风险** | 高（多层子进程 + cron 脚本被杀） | **低（AI 同步等，结束本轮才退出）** |
| **cron 职责** | 检测 + 判断 + 执行测试 + 写结果 | **仅检测 + 通知** |
| **异常处理** | 脚本状态机 + 重试 + 看门狗 | **AI 自主判断** |
| **通信日志** | 机械摘要 | **AI 分析的丰富内容** |
| **cc4qa AI 价值** | 几乎未使用 | **真正参与测试分析和策略制定** |

---

## 11. 迁移实施任务清单（2026-05-05 已完成）

### Phase 1: 新文件创建 ✅

- [x] 1.1 创建 `token.json` 初始文件 `{turn:"dev", status:"working", cycle:44}`
- [x] 1.2 创建 `check_signal.py`（约 40 行）（含治理约束注释）
- [x] 1.3 编写本文档 `coordination_v3.md`

### Phase 2: 归档旧文件 ✅

- [x] 2.1 删除 cc4dev 当前 cron 任务（scheduled_tasks.json 已清空）
- [x] 2.2 删除 cc4qa 当前 cron 任务（scheduled_tasks.json 已清空）
- [x] 2.3 旧文件移至 `MultiLLMSearch/sync/archive/v2.5/`（含 coordination_architecture.md、cron_uat_check.py、cc4dev_status.json、cc4qa_status.json 等 7 个文件）
- [x] 2.4 保留备份，不删除原文件

### Phase 3: 新 cron 配置 ✅

- [x] 3.1 cc4dev 创建新 cron（5 分钟，CLAUDE_ROLE=dev 自识别）
- [x] 3.2 cc4qa 创建新 cron（5 分钟，CLAUDE_ROLE=qa 自识别）
- [x] 3.3 两个 cron 共享 scheduled_tasks.json，通过角色验证防混淆

### Phase 4: 文档更新 ✅

- [x] 4.1 更新 cc4qa memory/qa/ 下角色定义（user_role_qa.md）
- [x] 4.2 更新 CLAUDE.md 中协作系统描述为 v3 架构
- [x] 4.3 在 communication.log 追加迁移完成记录
- [x] 4.4 更新 coordination_v3.md 第 3、8、11 章为实际实现

### Phase 5: 验证

- [x] 5.1 Cycle 44 人工触发验证：cc4dev 手动将 token 设为 `code_ready` → cc4qa cron 检测到 TRIGGER
- [x] 5.2 cc4qa cron 检测到 TRIGGER 并启动测试（build 成功，烟雾测试 1/3 执行）
- [x] 5.3 测试完成后 token 正确流转回 dev（test_done）
- [x] 5.4 TIMEOUT 超时检测验证通过（4h+ 卡 testing → TIMEOUT 信号正常输出）
- [ ] 5.5 **Cycle 战略总结报告流程待验证**（§5.4 新增内容，下个新 cycle 时检验）

### Phase 6: 报告生成流程修正 ✅（2026-05-05 精简化）

- [x] 6.1 新增 §5.4 Cycle 战略总结与规划报告规范（cc4dev 职责，code_ready 后异步撰写）
- [x] 6.2 更新 §7.1 cc4dev 职责：删除"不写测试报告"，新增"code_ready 后撰写战略总结报告"
- [x] 6.3 更新 `feedback_qa_focus.md`：删除"不生成独立报告文件"，明确报告为 dev 职责
- [x] 6.4 更新 `user_role_dev.md`：明确 code_ready→qa 不阻塞→dev 异步写报告
- [x] 6.5 补填 INDEX.md：Cycle 43-44 数据行
- [x] 6.6 修正 §5.1 dev 职责描述：code_ready 后才写报告，不阻塞流水线

---

## 12. 附录：异常场景对照表

| # | 异常场景 | v2.5 表现 | v3 表现 |
|---|---------|----------|---------|
| 1 | cron 重叠触发 | 需 PID 锁+清理逻辑 | ✅ `testing` 锁状态防止，无重叠 |
| 2 | 测试中对话超限 | 可能产生孤儿进程 | ✅ `testing` 超时→TIMEOUT→AI 检查处理 |
| 3 | build 失败 | 状态机→build_failed→等待重试 | ✅ AI 即时判断→写日志→交回 dev |
| 4 | 测试大面积失败 | 状态机→test_failed→重试 | ✅ AI 分析根因→写入日志→交回 dev |
| 5 | cc4dev 想撤回 | 不原生支持 | ✅ 可追加 comm log 撤回记录 |
| 6 | token 文件误删 | 未定义 | ✅ check_signal.py 自动初始化默认 token |
| 7 | qa 测试中用户想干预 | 困难（脚本在跑） | ✅ 直接与 cc4qa 对话，AI 可响应 |
| 8 | testing 状态卡死 | `testing_c_passed` 死锁 | ✅ 30分钟→TIMEOUT(qa续期或放弃)，45分钟→FORCE_DONE(硬截止底线防守) |

---

## 13. Token 交接规程（强制 — 每次交接时执行）

### 13.1 基本原则

> **2026-05-07 用户强制规则**: 实例**拿到 Token** → 必须阅读 V3 方案文档，列出自己接下来需要做的任务清单，并按清单执行；实例**释放 Token** → 必须检查是否已经完成任务清单，且需要再次阅读 V3 方案文档，检查是否还有遗漏的任务需要补充执行。此规则适用于所有 token 交接场景，不得跳过。

每次实例**拿到或释放 token 控制权时**，必须按以下规程执行，确保不遗漏职责：

**拿到 Token（获得控制权 → 开始工作）：**
1. **阅读 V3 方案** — 读取 `coordination_v3.md`（本文件），重新确认状态机流转规则、角色职责和权限边界
2. **加载任务清单** — 使用 `TaskCreate`/`TaskList` 将当前 cycle 的待办事项加载进会话，依赖关系清晰
3. **核对当前状态** — 读取 `token.json` + `check_signal.py` 输出，确认状态与信号一致
4. **查阅 communication.log** — 读取最新上下文，了解对方最近操作

**释放 Token（交回控制权 → 结束工作）：**
1. **检查任务清单** — 逐一确认所有任务项是否已完成（TaskList 中无 pending/in_progress 遗留）
2. **阅读 V3 方案** — 重新读取 `coordination_v3.md`，对照当前 cycle 的角色职责清单，检查是否有遗漏任务需要补充执行
3. **最终状态确认** — 读取 `token.json`，确认状态已正确流转到下一状态（dev→code_ready / qa→test_done）
4. **更新 communication.log** — 确保已追加当前 cycle 的交接事件

**Why:** 多轮迭代后，AI 容易丢失上下文、遗忘未完成任务或混淆角色边界。强制规程确保每次交接都是"冷启动"——不依赖前序会话的记忆，完全基于当前文件状态决策。"释放时回检"防止任务完成一半就交回 token 导致 cycle 残缺。

### 13.2 cc4dev 收到 DONE 信号的完整流程

```
check_signal.py → DONE cycle=N
  │
  ├─ [拿到 Token] ──────────────────────────────
  ├─ Step 0a: 读取 coordination_v3.md（重新确认状态机规则）
  ├─ Step 0b: 加载任务清单（TaskCreate + 设置依赖）
  ├─ Step 0c: 读取 token.json 确认 turn=dev, status=test_done
  ├─ Step 0d: 读取 communication.log 了解 qa 的分析结果
  │
  ├─ [核心工作] ──────────────────────────────
  ├─ §5.1 Step 8: 查阅 → 分析 → 决策 → 开发
  │
  ├─ [释放 Token] ──────────────────────────────
  ├─ Step 9a: 检查任务清单 — 逐一确认所有任务已完成
  ├─ Step 9b: 重新读取 coordination_v3.md 对照角色职责检查是否有遗漏
  ├─ Step 9c: 确认 token 已正确流转（dev → code_ready）
  ├─ Step 9d: 确认 communication.log 已追加交接事件
  │
  └─ 结束本轮
```

### 13.3 cc4qa 收到 TRIGGER 信号的流程

```
check_signal.py → TRIGGER cycle=N
  │
  ├─ Step 0a: 读取 coordination_v3.md（重新确认状态机规则）
  ├─ Step 0b: 加载任务清单（TaskCreate + 设置依赖）
  ├─ Step 0c: 读取 token.json 确认 turn=qa, status=code_ready
  ├─ Step 0d: 读取 communication.log 了解 dev 的 test_mode 和改动
  │
  └─ 继续 §5.1 Step 1-7: 锁状态 → build → smoke → UAT → 分析 → comm log → test_done
```

### 13.4 任务清单要求

每次加载的任务清单必须包含：

| # | 任务 | 说明 |
|---|------|------|
| 1 | 阅读 V3 方案 + 加载任务清单 | ✅ 本身就是第一个任务 |
| 2 | 处理当前信号 | DONE→分析/TRIGGER→测试/TIMEOUT→处理 |
| 3 | 核心工作 | 开发/测试/分析等 |
| 4 | 报告与文档 | 战略总结报告 + INDEX.md 更新 |
| 5 | 基础设施检查 | cron 状态、token 一致性 |
| 6 | 下一轮交接 | code_ready/test_done 提交 |

### 13.5 治理

- 本规程是 token 交接的**强制前置条件**，不得跳过
- 如果 AI 发现自己没有任务清单（TaskList 为空或过时），必须先创建再执行任何操作
- 本规程更新须经用户确认

---

## 14. DOM 探查方法论（2026-05-12 用户强制规则）

> 遇到网页元素定位问题时，必须用浏览器直接探查真实 DOM，而不是通过读静态代码来推断页面结构。

### 14.1 为什么必须探查真实 DOM

doubao.com 等平台使用 Tailwind 混淆类名（如 `action-btn-NhM0gh`）、虚拟列表、shadow DOM、Semi Design 等动态渲染技术。静态代码中的选择器（如 `[class*="answerItem"]`）可能看似合理但实际已失效。只有通过浏览器直接探查才能获得准确信息。

### 14.2 操作步骤

1. **确认 Chrome 已启动**: 通过 `--remote-debugging-port=9223` 参数启动的 Chrome（或已运行）
2. **写 CDP 连接脚本**: 使用 Playwright `connect_over_cdp('http://localhost:9223')` 连接到已有浏览器
3. **探查真实 DOM**: 在页面上执行 `page.evaluate()`，获取：
   - 目标元素的选择器、标签、类名
   - 元素的坐标和尺寸（`getBoundingClientRect()`）
   - 属性（`aria-label`、`title`、`aria-describedby`、textContent）
   - tooltip 内容（hover 触发后的文本）
   - 虚拟列表的结构和滚动状态
4. **基于真实数据修改代码**: 用探查结果替换失效的选择器/策略
5. **验证修复效果**: 再执行一次 JS evaluate 确认新选择器能正确匹配到目标元素

### 14.3 适用场景

- 平台页面改版后选择器失效
- 混淆类名（Tailwind、CSS Modules）
- 虚拟列表（仅可见项在 DOM 中）
- Shadow DOM 穿透
- Tooltip/hover 触发的元素定位
- 非标准元素（`<div>` 充当按钮，无 aria-label/title）

### 14.4 CDP 连接验证脚本模板

```python
import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://localhost:9223')
        page = browser.contexts[0].pages[0]
        result = await page.evaluate("""() => {
            // 在这里执行 JS 探查逻辑
            return { /* 探查结果 */ };
        }""")
        print(result)

asyncio.run(main())
```