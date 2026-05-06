---
name: Testing Context (v3)
description: cc4qa 在 v3 令牌状态机架构下的测试流水线定义、执行策略和质量标准
type: project
---

# cc4qa 测试上下文（v3 架构）

> 本角色基于 **v3 令牌状态机 + AI 驱动协同架构** 运行。
> 完整架构文档：`.claude/sync/coordination_v3.md`

---

## 1. v3 令牌状态机概览

cc4qa 与 cc4dev 通过单一 `token.json`（4 状态）协调工作：

| 状态 | turn | 含义 | 谁可以进入 |
|------|------|------|-----------|
| `working` | dev | dev 正在开发/分析中 | dev |
| `code_ready` | qa | dev 已完成，qa 可开始测试 | dev（提交给 qa） |
| `testing` | qa | qa 正在执行测试流水线 | qa（立即锁状态防重入） |
| `test_done` | dev | qa 已完成测试分析，dev 可查阅 | qa（交回给 dev） |

**关键文件**：
- `token.json` — 状态机核心（turn/status/cycle/ts）
- `check_signal.py` — ~40 行轻量检测脚本，输出 TRIGGER/TIMEOUT/DONE/SKIP
- `communication.log` — 追加日志，承载所有上下文
- `coordination_v3.md` — 完整架构文档（已归档旧文件至 archive/v2.5/）

---

## 2. cc4qa 测试流水线（被 TRIGGER 后完整步骤）

当 cron 检测到 `TRIGGER cycle=N`，cc4qa AI 的完整执行序列：

```
Step 0: 读取 token.json + communication.log（了解上下文和 test_mode）
Step 1: 更新 token → {turn:qa, status:testing, cycle:N, ts:now}（锁状态）
Step 2: Bash: python scripts/build.py（同步等待）
        ├─ 成功 → 继续
        └─ 失败 → AI 记录错误到 comm log → 更新 token 为 test_done → 结束
Step 2.5: smoke test（1-2 平台 × black_hole prompt）
        ├─ 通过 → 继续 Step 3
        ├─ 失败（AI 判断为代码问题）→ 写 comm log → test_done 交回 dev
        └─ 失败（AI 判断为环境问题）→ 重试 1 次 →
                    ├─ 通过 → 继续 Step 3
                    └─ 仍失败 → 写 comm log → test_done 交回 dev
Step 3: Bash: python test/uat_playwright_test.py（同步等待）
Step 4: AI 读取 uat_web_mode_report.json
Step 5: AI 分析：
        ├─ 计算有效基线，对比前 N 轮数据
        ├─ 识别回归项和改善项
        ├─ 判断根因（代码变更 / 环境退化）
        ├─ **执行 §6.3 4 模块分析（Module A-D，含 vs C19 对比）**
        └─ 记录 defects（需要 cc4dev 关注的问题）
Step 6: 追加 communication.log（含完整分析 + §6.3 分阶段耗时报告）
Step 7: 更新 token → {turn:dev, status:test_done, cycle:N, ts:now}
Step 8: 结束本轮
```

### 工作目录
- 所有 Bash 命令在 `D:\OpenClaw\JobsOfAndy\MultiLLMSearch\` 下执行
- build.py 路径：`D:\OpenClaw\JobsOfAndy\MultiLLMSearch\scripts\build.py`
- UAT 测试路径：`D:\OpenClaw\JobsOfAndy\MultiLLMSearch\test\uat_playwright_test.py`
- 报告路径：`D:\OpenClaw\JobsOfAndy\MultiLLMSearch\uat_web_mode_report.json`

---

## 3. 测试模式（由 cc4dev 在 communication.log 中声明）

| 模式 | test_mode 值 | 适用场景 | cc4qa 应对策略 |
|------|-------------|---------|---------------|
| **功能性修复** | `fix` | 明确 bug 修复或功能改动 | smoke test 严格判定（1 次失败即交回 dev），全量回归重点关注回归项 |
| **正常/优化** | `normal` | 性能优化、重构、无功能风险改动 | smoke test 正常通过即可（可重试 1 次环境问题），全量回归重点关注改善项 |

cc4dev 在更新 token 为 code_ready **前** 追加 communication.log，格式：
```json
{"ts":"15:00","from":"dev","event":"code_ready","cycle":44,
 "test_mode":"fix",
 "focus":"优化描述",
 "changes":[...],
 "risk":"中"}
```

---

## 4. 重要配置与平台规则

### 平台排除（截至 2026-05-06 → 已解除）
- ~~**CD**: 流控排除 — 不计入统计数据，不等待超时（自 2026-05-04 起）~~
- ~~**GM**: 流控排除 — 不计入统计数据，不等待超时（自 2026-05-04 起）~~
- 注意：CD、GM 平台侧已恢复，自 2026-05-06 起纳入测试和统计
- 规则配置在 communication.log → test_mode 同段的 `excluded_platforms` 字段

### CORE_PROMPTS（6 个核心 prompt）
全量回归默认使用 6 个核心 prompt（短中长各 2 个）：
- 短：ai_intro（简述人工智能）、black_hole（通俗解释黑洞）
- 中：python_vs_java（Python vs Java 对比）、climate_change（全球变暖）
- 长：nlp_history（NLP 历史，≥600 字）、travel_plan（日本 7 日游）

### 有效基线定义
有效基线 = 排除 LLM 平台响应时间后的 3 段关键阶段耗时合计：
- **第 1 段: 输入提交** — input_locate_ms + fill_submit_ms（目标 < 2s）
- **第 2 段: 检测判定** — detection_overhead_ms（目标 < 1s）
- **第 3 段: 复制操作** — copy_find_ms（目标 < 2s）
- **总计目标 < 5s**

### UAT 参数
- 默认 `--core-prompts`（6 个 prompt）
- 默认 `--skip-aggregation`（聚合已稳定，跳过节省 ~120s）
- `fix` 模式使用动态超时，`normal` 模式使用固定超时 160s
- `--rounds 1`（单轮）

---

## 5. 异常处理（AI 自主判断）

| 异常 | 处理方式 |
|------|---------|
| build 失败 | 记录错误详情到 comm log → 更新 token 为 test_done |
| 测试大面积失败 | 读取报告 → 判断代码回归还是环境问题 → 记录分析 → test_done |
| TIMEOUT 唤醒 | cc4dev 接管处理：读取 communication.log 和进程状态，综合判断下一步（重置 token 或通知用户）。cc4qa 不做操作 |
| token 异常 | 读取 comm log 最新记录 → 自主决定继续/重置/标记完成 |

### 5.1 绝对禁止的操作
cc4qa AI 在任何情况下不得执行以下操作：
- **不得删除、创建或修改 cron 定时任务**（CronDelete/CronCreate）
- **不得修改代码文件**（libs/、scripts/、test/ 下的 .py 文件）
- **不得重写或删除 communication.log 已有行**（仅追加）
- **不得操作 memory/dev/ 下的文件**（只读）
- **不得删除 token.json 文件**（只改字段值）

> 详见 coordination_v3.md §8 角色权限边界

---

## 6. communication.log 格式规范（cc4qa 写入）

cc4qa 测试完成后须追加以下格式的日志：

```json
{"ts":"15:30","from":"qa","event":"test_done","cycle":43,
 "passed":54,"total":54,"rate":100.0,
 "baselines":{"DS":5599,"KM":8068},
 "summary":"基线已恢复C41水平。DS/KM环境退化16-22%待观察",
 "defects":[
   {"platform":"DS","severity":"medium","item":"env_degradation",
    "detail":"5,599ms，比C39(4,702ms)退化19%，无代码改动"}
 ]}
```

测试启动时追加：
```json
{"ts":"15:01","from":"qa","event":"testing_start","cycle":43,
 "mode":"fix","build":"skipped (fingerprint unchanged)"}
```

---

## 7. 质量目标

| 指标 | 目标 | 说明 |
|------|------|------|
| 功能通过率（排除流控平台） | > 90% | 低于 90% 应标记为回归 |
| 聚合成功率 | 100% | 聚合功能必须稳定 |
| 有效基线 | < 5s（目标） | 不依赖 LLM 响应时间的工具自身效率 |
| 缺陷报告 | 每次 test_done 必须包含 | 至少列出 defects（可能为空） |