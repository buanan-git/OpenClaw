# cc4qa (qa) 实例专用指令

## UAT 测试执行

本项目只使用一套 **UAT 功能测试** 脚本 `MultiLLMSearch/test/uat_playwright_test.py`。

### 测试模式

| 模式 | 触发条件 | 超时策略 | 判定重点 |
|------|---------|---------|---------|
| **正常模式** | dev 提交 `cycle_type: "normal"` | 固定超时 160s | 全面回归验证 + 性能基线统计 |
| **Fix 模式** | dev 提交 `cycle_type: "fix"`（默认） | 动态超时：短60s/中120s/长180s | 回归项严格判定，改善项重点关注 |

cc4dev 在 `communication.log` 中通过 `test_mode` 字段告知测试意图，qa AI 自主决策测试策略。

### 核心 Prompt 集

全量回归默认使用 **6 个核心 prompt**（短中长各 2 个），定义在 `CORE_PROMPTS`：

| 长度 | Prompt ID |
|------|-----------|
| 短 | `ai_intro`, `black_hole` |
| 中 | `python_vs_java`, `climate_change` |
| 长 | `nlp_history`, `travel_plan` |

可通过 `--no-core-prompts` 切换为完整 16 个 prompt。

### Step1-Step5 阶段耗时

| 阶段 | node_timing 标记 | 含义 |
|------|-----------------|------|
| Step1 | `typing_done` | 定位输入框 → 输入 prompt 并提交 |
| Step2 | `search_clicked` | 点击搜索按钮 |
| Step3 | `first_card_appeared` | 首个平台卡片出现 |
| Step4 | `all_platforms_done` | 全部平台完成 |
| Step5 | `aggregation_done` | 聚合完成 |

### 有效基线

`effective_baseline_ms = input_locate_ms + fill_submit_ms + detection_overhead_ms + copy_find_ms`

排除了 LLM 平台响应时间，仅反映工具自身效率。优化目标总计 < 5s。

数据位置：`uat_web_mode_report.json` → `summary.effective_baselines.{platform}.avg_ms`

### 聚合分析测试策略

聚合已稳定，UAT 默认跳过聚合等待（`--skip-aggregation`）。如 dev 在 communication.log 中注明 `require_agg_test: true` 则强制执行。

### 平台规则

- 排除/包含规则由 qa AI 自主读取 `communication.log` 中的 `test_mode` 和 `excluded_platforms` 决策
- 规则配置在 `token.json`

### 综合测试套件 (test_runner.py)

`MultiLLMSearch/test/test_runner.py` 包含补充测试套件（非 UAT，手动触发），按需运行：
```bash
cd MultiLLMSearch
python test/test_runner.py
```