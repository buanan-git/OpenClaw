# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

This repository contains multiple Python automation tools for Baidu internal use, primarily:

- **BaiduOKR_WeeklyReport**: Automated team weekly report generation and submission
- **MultiLLMSearch**: Multi-LLM platform comparison search tool with aggregation
- **libs/**: Shared modules used across projects
- **workLog/**: Timesheet automation scripts
- **DevManagementPlatform/**: Web frontend for development management
- **msgCenter/**: Simple web frontend for messaging

The repository also includes a **multi-Claude instance collaboration system** for coordinated development/testing between two Windows Claude instances (cc4dev + cc4qa), with integrated **token limit management** tools to handle Claude API's 97280 token input restriction.

## Shared Modules (`libs/`)

Shared Python modules are centralized in `libs/` and referenced by projects via `sys.path.insert()` or copied during build.

### Key Modules

- `libs/tokenless/config_loader.py`: Configuration loader with logging
- `libs/tokenless/llmapi_v10.py`: Multi-platform LLM API client
- `libs/tokenless/llmchat_final.py`: LLM web automation for form filling
- `libs/browser/browser_automation.py`: Browser automation base library

### Usage Rules

1. **Single source of truth** - Do not create duplicate copies in project `scripts/` directories
2. Build scripts copy files from `libs/` to release packages
3. During development, reference via `sys.path.insert(0, str(LIBS_DIR))`
4. Project-specific configuration belongs in each project's `config/config.json`, not in shared modules

## BaiduOKR_WeeklyReport

Automated tool for fetching, optimizing, and submitting team weekly reports to Baidu's OKR system.

### Architecture

- `main.py`: Entry point with web UI server (port 8081)
- `scripts/fetch_okr_final.py`: OKR system data fetching
- `scripts/submit_okr_ds_final.py`: Report submission automation
- `config/config.json`: User and platform configuration
- `config/prompts/`: LLM prompt templates for report optimization

### Development Commands

```bash
# Run in development mode
cd BaiduOKR_WeeklyReport
python main.py

# Build for current platform
python scripts/build.py

# Build with options
python scripts/build.py --skip-mac-export      # Skip Mac source export
python scripts/build.py --export-mac           # Export Mac source only
python scripts/build.py --skip-deps            # Skip dependency installation

# Run tests
python -m pytest test/  # if pytest is configured
```

### Packaging

Output: `release/WeeklyReportTool_v{VERSION}_{platform}/`

Key packaging considerations:
- PyInstaller frozen environment: `__file__` points to `_MEIPASS` (read-only), write files using parent of `sys.executable`
- `config.json` must exist at both EXE-level `config/` (writable) and `_internal/config/` (resource fallback)
- Shared libraries go in `scripts/` subdirectories, added via `--add-data` to `_internal/scripts/`
- macOS: Clean `DYLD_LIBRARY_PATH` before Chrome subprocess to avoid crashes
- macOS: Chrome `user-data-dir` must be explicitly created
- Windows: `signal.SIGTERM`无效, use `os.kill(pid, 15)`

## MultiLLMSearch

Multi-platform LLM comparison tool that sends queries to multiple platforms simultaneously and provides aggregated analysis.

### Architecture

- `main.py`: Entry point with web UI server (port 8082)
- `scripts/multi_search.py`: Core search and aggregation logic
- `config/config.template.json`: Configuration template (copy to `config.json`)
- `test/test_runner.py`: Comprehensive test suite with performance benchmarking

### Development Commands

```bash
# Run in development mode
cd MultiLLMSearch
python main.py                    # 正常启动（自动打开浏览器）
python main.py --no-browser       # 仅启动服务，不打开浏览器（用于自动化测试）

# Build for current platform
python scripts/build.py

# Run automated tests
python test/test_runner.py

# Run specific test modules
python test/test_claude_models.py
python test/test_doubao.py
```

### Platform Types

- **Hybrid** (DS, KM, CD): Support both API and WEB modes, click chip to toggle
- **API-only** (GLM, MM): API calls only
- **WEB-only** (DB, QW, GPT, GM): Browser automation only

### Key Features

- Concurrent queries to multiple LLM platforms
- Automatic aggregation with incremental updates
- Knowledge base integration (publish results to ku.baidu-int.com)
- Copy button coordinate memory for faster web platform interactions
- API/WEB mode fallback (API fails → automatic switch to web automation)

## Build System

Both major projects use similar build systems based on PyInstaller.

### Common Build Patterns

```bash
# From project root
python scripts/build.py

# Build output structure
release/
├── {ProjectName}_v{VERSION}_windows/
│   ├── {ProjectName}.exe
│   ├── config/
│   └── _internal/
├── {ProjectName}_v{VERSION}_mac/
└── {ProjectName}_v{VERSION}_linux/
```

### Build Script Options

- `--skip-mac-export`: Skip Mac source export (faster rebuilds)
- `--export-mac`: Export Mac source only, no packaging
- `--skip-deps`: Skip dependency installation (faster repeated builds)

### Dependencies

Both projects require:
- `playwright` for browser automation
- `pyperclip` for clipboard operations
- `aiohttp-socks` for SOCKS proxy support (must be in hidden imports)

Install via pip with Tsinghua mirror:
```bash
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple --trusted-host pypi.tuna.tsinghua.edu.cn
```

## Testing

### 测试类型

本项目只使用一套**UAT功能测试**脚本 `test/uat_playwright_test.py`，包含两种运行模式：

| 模式 | 触发条件 | 轮数 | 超时策略 | 用途 |
|------|---------|------|---------|------|
| **正常模式（综合回归测试）** | cc4dev提交 `cycle_type: "normal"` | 1轮（`--rounds 1`） | 固定超时 160s（`PLATFORM_TIMEOUT`） | 全面回归验证、性能基线统计 |
| **功能性修复模式（Fix Mode）** | cc4dev提交 `cycle_type: "fix"`（默认） | 1轮（`--rounds 1`） | 动态超时：短60s/中120s/长180s（`PROMPT_LENGTH_TIMEOUT`） | 有明确功能性bug要修复的迭代周期 |

#### 核心 Prompt 集 (CORE_PROMPTS)

全量回归默认使用 **6 个核心 prompt**（短中长各 2 个），定义在 `test/uat_playwright_test.py` 的 `CORE_PROMPTS`：

| 长度 | Prompt ID | 内容 |
|------|-----------|------|
| 短 | `ai_intro` | 简述人工智能 |
| 短 | `black_hole` | 用通俗的语言解释黑洞是什么，它是如何形成的 |
| 中 | `python_vs_java` | 对比Python和Java的编程语言特性、适用场景和性能差异 |
| 中 | `climate_change` | 全球变暖的主要原因是什么？我们每个人可以做什么来减少碳排放？ |
| 长 | `nlp_history` | 全面分析自然语言处理技术的发展历程…不少于600字 |
| 长 | `travel_plan` | 规划一个为期7天的日本东京旅游行程… |

可通过 `--no-core-prompts` 参数切换为完整 `TEST_PROMPTS` 集（16 个 prompt）。

两种模式均自动采集 **Step1-Step5 粒度阶段耗时数据**，输出到 `uat_web_mode_report.json` 的 `node_timing` 节点，数据直接用于性能基线统计和回归检测，无需独立性能测试脚本。

#### Step1-Step5 阶段耗时定义

| 阶段 | 对应 `node_timing` 标记 | 含义 |
|------|------------------------|------|
| Step1 | `typing_done` | 定位输入框 → 完成 prompt 输入并提交 |
| Step2 | `search_clicked` | 点击搜索按钮 |
| Step3 | `first_card_appeared` | 首个平台卡片出现（LLM开始返回） |
| Step4 | `all_platforms_done` | 全部平台完成（done/error） |
| Step5 | `aggregation_done` | 聚合完成 |

#### 平台排除/包含规则

- **QW**: CDP端口问题修复后纳入（持续监控）
- 规则配置在 `token.json` → `status == "testing"` 时 cc4qa AI 自主读取 `communication.log` 中的 `test_mode` 和 `excluded_platforms` 信息

注意：CD、GM 平台侧已恢复，自 2026-05-06 起解除流控排除，纳入测试和统计。

---

### 自动模式切换机制（v3 AI 驱动）

cc4dev 在 communication.log 中通过 `test_mode` 字段告知 cc4qa 测试意图：

```json
{"ts":"15:00","from":"dev","event":"code_ready","cycle":44,
 "test_mode":"fix",   // "fix"=功能性修复模式, "normal"=正常模式
 "focus":"优化描述",
 "changes":[...],
 "risk":"中"}
```

- cc4dev 在更新 token.json 为 code_ready **前**追加 communication.log（含 test_mode）
- cc4qa AI 读取 communication.log 后自主决策测试策略
- `fix` 模式：smoke test 严格判定，全量回归重点关注回归项
- `normal` 模式：smoke test 正常通过即可，全量回归重点关注改善项
- 两种模式使用统一的 AI 自主动态超时判定

### 有效基线定义（性能测量核心指标）

有效基线 = 排除 LLM 平台响应时间后的 3 段关键阶段耗时合计，每个平台独立计算：

| 阶段 | 来源 | 含义 | 优化空间 |
|------|------|------|---------|
| **第1段: 输入提交** | `input_locate_ms` + `fill_submit_ms` | 定位输入框、输入prompt、提交 | 小（页面DOM稳定后基本固定） |
| **第2段: 检测判定** | `detection_overhead_ms` | LLM响应完成后，程序监测并判定响应结束的耗时 | 中（轮询间隔、稳定窗口可调） |
| **第3段: 复制操作** | `copy_find_ms` | 定位并点击"复制"按钮的耗时 | **大**（坐标记忆、DOM查找策略） |

**有效基线公式**：`effective_baseline_ms = input_locate_ms + fill_submit_ms + detection_overhead_ms + copy_find_ms`

**排除项**：`wait_response_ms`（LLM 平台实际响应时间）— 受 prompt 长短和平台性能影响，不能反映工具自身效率。

**性能优化目标**：在功能稳定基础上，有效基线总计 < 5s（不依赖平台，依赖代码优化达成）：

| 阶段 | 包含字段 | 耗时目标 |
|------|---------|---------|
| **第1段: 输入提交** | `input_locate_ms` + `fill_submit_ms` | **< 2s** |
| **第2段: 检测判定** | `detection_overhead_ms` | **< 1s** |
| **第3段: 复制操作** | `copy_find_ms` | **< 2s** |
| **总计（有效基线）** | 3 段之和 | **< 5s** |

**数据位置**：`uat_web_mode_report.json` → `summary.effective_baselines.{platform}.avg_ms`（跨轮次平均值），每轮原始值在 `rounds.{round}.{prompt}.effective_baselines.{platform}`。

用法示例：
```bash
# 手动指定模式（覆盖自动检测）
python test/uat_playwright_test.py --fix-mode
python test/uat_playwright_test.py                # 正常模式（默认固定超时160s）

# 全量回归默认使用核心6 prompt集（短中长各2个）
python test/uat_playwright_test.py                # 默认 --core-prompts
python test/uat_playwright_test.py --no-core-prompts  # 切换到完整16个prompt

# 跳过聚合分析（聚合功能已稳定，后续 UAT 默认跳过以节省每轮 ~120s）
python test/uat_playwright_test.py --skip-aggregation
```

### 聚合分析测试策略

**聚合分析（Step 9: aggregation_done）** 经过多周期验证已稳定（最近周期 3/3 全部成功），后续 UAT 测试默认跳过聚合等待：

- **自动跳过**：cc4qa AI 默认传递 `--skip-aggregation`
- **强制验证**：cc4dev 在 communication.log 中注明 `require_agg_test: true` 可强制执行聚合验证
- **手动测试**：加 `--skip-aggregation` 参数跳过聚合等待；不加则正常执行聚合
- **状态标记**：跳过后报告中聚合状态为 `"skipped"`，不计入通过/失败统计

### 综合测试套件（test_runner.py）

`test/test_runner.py` 包含补充测试套件（非UAT，手动触发）：

- **Functional tests (F-series)**: Basic search, aggregation, knowledge base saving
- **Boundary tests (B-series)**: Long/special inputs, empty prompts
- **Browser scenarios (C-series)**: Chrome reuse, multiple instances
- **Page scenarios (P-series)**: Short/long/special responses
- **User operations (U-series)**: Continuous requests, retries
- **Exception tests (E-series)**: Timeouts, failure retries

```bash
cd MultiLLMSearch
python test/test_runner.py
```

## Configuration

### BaiduOKR_WeeklyReport Configuration

`config/config.json` structure:
- `user.my_id`: Your employee ID
- `user.staff_ids`: Team member IDs (including yourself)
- `weekly_report.target_week`: 0=current week, 1=last week, 2=week before last
- `llm_platforms`: Platform-specific API/web settings

### MultiLLMSearch Configuration

Copy `config/config.template.json` to `config/config.json` and customize:

- `search.agg_platform`: Platform used for aggregation (must be API type)
- `search.default_platforms`: Platforms selected by default on startup
- `llm_platforms.{CODE}.api_config.api_key`: API keys for each platform
- `knowledge_base.parent_url`: Knowledge base parent page URL

### Environment Variables

For knowledge库 operations:
- `SANDBOX_USERNAME` or `BAIDU_CC_USERNAME`: Username for authentication
- Used by `libs/browser/ku-doc-manage/` for知识库 API calls

## Development Workflow

### Starting a New Feature

1. Check for existing shared modules in `libs/` before creating new utilities
2. Follow project-specific configuration patterns
3. Update `config.template.json` if adding new configuration options
4. Add tests to the appropriate test suite

### Browser Automation Notes

- Chrome debugging ports: 9222-9299 range
- Browser state preserved in `chrome_data/` directories
- Screenshots on error saved to `scripts/browser_debug/`
- Multiple Chrome instances use separate `chrome_data_{PLATFORM}/` directories

### Collaborative Development and Token Management

#### Multi-Claude Instance Coordination
- **cc4dev-cc4qa collaboration**: Two Windows Claude instances (cc4dev for development/analysis, cc4qa for testing) work in tandem
- **Status synchronization**: Use `token.json` (4-state machine) for turn-based coordination, `communication.log` for context sharing
- **Iterative workflow**: Code → Test → Analyze → Fix cycle with clear handoffs

#### Token Limit Management
- **Prevention**: All automation scripts should check token counts using `token_segmenter.py` before sending long text
- **Segmentation**: Use `claude_token_safe_sender.py` for automatic segmentation of long API requests
- **Context optimization**: Follow principles in `context_optimization_guide.md` (summary over details, references over pasting)

#### Automation Agent Integration
- **Test signal monitoring**: `windows_test_agent_enhanced.py` monitors `test_signals/` directory for triggers
- **Automated packaging**: Build scripts triggered by status file changes
- **Performance regression detection**: Enhanced test runner tracks performance deviations

Automated timesheet filling for Baidu's EOP system.

### Key Features

- **Historical data extraction**: Extract and parse recent weeks' timesheet data
- **Intelligent filling**: Align data by day of week, skip holidays and already-filled days
- **Browser reuse**: Preserve login state across runs
- **Automatic submission**: Check all days and submit after filling

### Usage

```bash
cd workLog
python 工时填报自动脚本.py
```

### Architecture

- Browser automation via Playwright
- Day-by-day filling with holiday detection
- Project existence checking before filling
- Support for both management (acguanli/acpeixun/acxiujia) and project (AC/SQ + 5 digits) hours

## Common Issues and Solutions

### Build Issues

- **"Module not found" in PyInstaller**: Add to hidden imports in build script
- **macOS Chrome crashes**: Ensure `DYLD_LIBRARY_PATH` is cleaned before Chrome subprocess
- **Windows EXE large size**: Use UPX compression (`--upx` flag in PyInstaller)

### Runtime Issues

- **Browser doesn't auto-open**: Check Chrome installation, port 8081/8082 availability
- **API calls fail**: Check API keys, network connectivity to `oneapi-comate.baidu-int.com`
- **Claude API token limit errors (97280 tokens)**: Use token segmentation tools (`token_segmenter.py`, `claude_token_safe_sender.py`) to split long inputs
- **Web平台复制按钮慢**: First click scans page; coordinates saved for future faster clicks

### Knowledge库 Integration

- **Authentication failures**: Set `SANDBOX_USERNAME` or `BAIDU_CC_USERNAME` environment variable
- **Permission errors**: Ensure user has appropriate access to target知识库

## Release Process

1. Update version in `version.py` (both projects have their own)
2. Run build script: `python scripts/build.py`
3. Test generated executable locally
4. Zip release directory: `release/{ProjectName}_v{VERSION}_{platform}/`
5. Update documentation if needed

## Claude实例协作系统（v3 — 令牌状态机 + AI 驱动）

### 概述
本项目通过**令牌状态机**协调两个 Windows Claude 实例（cc4dev 开发分析 + cc4qa 测试分析）的协同工作。v3 架构核心变更：AI 承担测试执行与分析，cron 回归纯机械调度。

### 架构文件
- `token.json` — 唯一状态文件，4 种状态，单一决策源
- `check_signal.py` — ~40 行轻量检测脚本，仅输出信号（TRIGGER/TIMEOUT/DONE/SKIP）
- `communication.log` — 追加日志，承载所有上下文（dev 提交说明+qa 分析报告）
- `.claude/sync/coordination_v3.md` — 完整架构文档

### 状态机：4 种状态

| 状态 | turn | 含义 | 谁可以进入 |
|------|------|------|-----------|
| `working` | dev | dev 正在开发/分析中 | dev |
| `code_ready` | qa | dev 已完成，qa 可以开始测试 | dev（提交给 qa） |
| `testing` | qa | qa 正在执行测试流水线 | qa（立即锁状态，防重入） |
| `test_done` | dev | qa 已完成测试分析，dev 可以查阅 | qa（交回给 dev） |

### 工作流程
1. **cc4dev** 完成开发 → 追加 communication.log（含 `test_mode: fix/normal`）→ 更新 token 为 `code_ready`
2. **cc4qa** cron 检测到 TRIGGER → 锁 token 为 `testing` → build → smoke test → 全量 UAT → AI 分析报告 → 追加 communication.log → 更新 token 为 `test_done`
3. **cc4dev** cron 检测到 DONE → 查阅 communication.log → 决策下一轮方向

### 关键设计原则
1. **极简状态机** — 4 个状态，单一 token 文件，无歧义
2. **角色分离** — dev=开发分析，qa=测试策略与分析，视角互补
3. **AI 做决策** — 异常处理、结果分析由 AI 判断，不依赖脚本状态机
4. **cron 纯机械** — 只做定时检测+通知，不管理子进程生命周期
5. **日志丰富，状态精简** — communication.log 承载上下文，token.json 只做决策
6. **修改治理** — 核心状态机和设计原则的修改须全局交叉验证，至少 2 次用户显式确认方可执行

### 共享目录
- `.claude/sync/` — 状态文件和通信日志
- `.claude/scheduled_tasks.json` — 两个实例共享，各自 cron 通过 `CLAUDE_ROLE` 环境变量自识别
- `.claude/sync/archive/v2.5/` — 旧架构备份文件

### 角色定义
参见 `.claude/sync/memory/dev/`（cc4dev）和 `.claude/sync/memory/qa/`（cc4qa）

---

## 编码准则

### 1. 编码前先思考

不要假设，不要掩盖困惑，要明确权衡。在实现前：
- 明确陈述你的假设。如果不确定，要提出问题。
- 如果存在多种解释方案，要呈现出来——不要默默选择。
- 如果有更简单的方法，要说明。必要时提出异议。
- 如果有不清楚的地方，暂停。指出困惑点并提问。

### 2. 简单优先

写最少的代码解决问题。不要做推测。
- 不做超出要求的功能。
- 不为单次使用的代码做抽象。
- 不做未被要求的"灵活性"或"可配置性"。
- 不为不可能发生的情况做错误处理。
- 如果写了 200 行代码，而 50 行就够，重写它。

问自己："一位资深工程师会觉得这太复杂了吗？"如果答案是肯定的，简化它。

### 3. 精准修改

只改必要的部分，只清理自己造成的混乱。

编辑现有代码时：
- 不要"优化"邻近的代码、注释或格式。
- 不要重构没坏掉的东西。
- 保持现有风格，即使你会选择不同风格。
- 如果发现无关的死代码，要提出说明——不要删除。

当你的修改产生孤立代码时：
- 删除因你修改而未使用的 import/变量/函数。
- 不要删除已有的死代码，除非被要求。

检验方法：每一行修改都应直接对应用户请求。

### 4. 以目标为导向执行

定义成功标准，循环直到验证通过。

将任务转化为可验证的目标：
- "添加验证" → "为无效输入写测试，然后让测试通过"
- "修复 bug" → "写一个可复现 bug 的测试，然后修复它"
- "重构 X" → "重构前后确保测试通过"

对于多步骤任务，说明简要计划：
1. [步骤] → 验证: [检查内容]
2. [步骤] → 验证: [检查内容]
3. [步骤] → 验证: [检查内容]

明确的成功标准可以让你独立循环。模糊标准（"让它工作"）则需要不断澄清。

这些指南有效的表现：
- diff 中不必要的修改更少
- 因过度复杂而重写的情况更少
- 澄清问题发生在实现前，而不是在犯错后

---

## Cycle 分析规范

### 分析数据源

每个 cycle 分析时必须查阅以下 **4 个数据源**，交叉验证才能准确判断根因：

1. **QA 测试报告** → `.claude/sync/communication.log`（qa 追加的测试分析结果，含通过率、基线数据、defects）
2. **运行日志** → `D:\OpenClaw\JobsOfAndy\MultiLLMSearch\releaseLog\win-log\`（详细运行日志，含每个平台的阶段耗时、错误堆栈）
3. **代码版本/最近改动** → `git log` + `git diff`（本轮代码变更，用于关联测试结果中的回归/改善）
4. **历史 Cycle 报告** → `D:\OpenClaw\JobsOfAndy\MultiLLMSearch\releaseLog\cycle_reports\INDEX.md`（通过 INDEX.md 快速定位相关历史周期的报告）

**Why:** 单一数据源不足以判断根因。需要测试数据（what happened）+ 日志（how it happened）+ 代码变更（why it happened）+ 历史趋势（was this seen before）四个维度交叉验证。