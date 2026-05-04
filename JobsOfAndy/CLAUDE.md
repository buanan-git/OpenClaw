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

- **CD**: **流控排除** — 平台流控中，不计入统计数据，不等待超时（自 2026-05-04 起）
- **GM**: **流控排除** — 平台流控中，不计入统计数据，不等待超时（自 2026-05-04 起）
- **QW**: CDP端口问题修复后纳入（持续监控）
- 规则配置在 `windows_status.json` 的 `user_instructions.excluded_platforms` 中

---

### 自动模式切换机制

`cron_uat_check.py` 在检测到新 cycle 时，读取 `wsl_status.json` 的 `cycle_type` 字段自动决策：

```json
// wsl_status.json
{
  "cycle_type": "fix",     // "fix"=功能性修复模式, "normal"=正常模式
  "task_status": "code_ready",
  "cycle_count": 15,
  ...
}
```

- cc4dev 在提交 `code_ready` 时设置 `cycle_type` 字段
- cc4qa 读取后自动选对应的超时策略，无需手动干预
- 当 `cycle_type` 缺失时默认使用 fix 模式（向后兼容）

### 有效基线定义（性能测量核心指标）

有效基线 = 排除 LLM 平台响应时间后的 3 段关键阶段耗时合计，每个平台独立计算：

| 阶段 | 来源 | 含义 | 优化空间 |
|------|------|------|---------|
| **第1段: 输入提交** | `input_locate_ms` + `fill_submit_ms` | 定位输入框、输入prompt、提交 | 小（页面DOM稳定后基本固定） |
| **第2段: 检测判定** | `detection_overhead_ms` | LLM响应完成后，程序监测并判定响应结束的耗时 | 中（轮询间隔、稳定窗口可调） |
| **第3段: 复制操作** | `copy_find_ms` | 定位并点击"复制"按钮的耗时 | **大**（坐标记忆、DOM查找策略） |

**有效基线公式**：`effective_baseline_ms = input_locate_ms + fill_submit_ms + detection_overhead_ms + copy_find_ms`

**排除项**：`wait_response_ms`（LLM 平台实际响应时间）— 受 prompt 长短和平台性能影响，不能反映工具自身效率。

**性能优化目标**：在功能稳定基础上，有效基线提升 20%。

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

- **自动跳过**：`cron_uat_check.py` 默认传递 `--skip-aggregation`
- **强制验证**：cc4dev 在 `wsl_status.json` 的 `shared_data` 中设 `require_agg_test: true` 可强制执行聚合验证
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
- **Status synchronization**: Use `.claude/sync/windows_status.json` and `wsl_status.json` for state tracking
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

## Claude实例协作系统

### 概述
本项目实现了两个Windows Claude实例（cc4dev + cc4qa）间的协同开发测试流程，通过文件系统进行状态同步和任务协调。cc4dev 替代了原 WSL cc4feishu 的职责。

### 通信协议
- **共享目录**: `D:\OpenClaw\JobsOfAndy\.claude\sync\`
- **状态文件**: 
  - `windows_status.json` - Windows测试代理(cc4qa)状态
  - `wsl_status.json` - 开发代理(cc4dev)状态（保留旧文件名兼容 cron_uat_check.py）
- **工作流程**: 
  1. cc4dev开发完成 → 更新`wsl_status.json`为`code_ready`
  2. cc4qa检测到状态 → 执行打包测试
  3. cc4qa测试完成 → 更新`windows_status.json`为`test_completed`
  4. cc4dev分析结果 → 修复代码 → 循环迭代

### Token限制管理
由于Claude API输入限制为97280 tokens，实现了完整的检测和分段系统：

#### 核心工具
- **token_segmenter.py** (`MultiLLMSearch/scripts/`): 智能token估算和分段，支持中文优化估算
- **claude_token_hook.py**: UserPromptSubmit hook，提供实时token检查和分段警告
- **claude_token_safe_sender.py**: 安全API发送器，自动处理长文本分段
- **context_optimization_guide.md**: 上下文优化完整策略

#### 安全参数
- **最大API限制**: 97280 tokens
- **安全边界**: 0.85 (82688 tokens)
- **每段最大tokens**: 80000 tokens
- **段间重叠**: 500 tokens (保持连贯性)

#### 使用示例
```python
# 检查是否需要分段
from scripts.token_segmenter import TokenSegmenter
needs_segment, estimated, safe_limit = TokenSegmenter.needs_segmentation(text, "claude-opus-4-6")

# 安全发送API请求
from claude_token_safe_sender import safe_send_to_claude
result = safe_send_to_claude(text, api_endpoint, api_key, model_name)
```

#### 优化原则
1. **优先摘要而非细节**: 状态文件只包含关键摘要
2. **引用而非粘贴**: 提供文件路径而非完整代码
3. **分段而非单次发送**: 长文本自动分段处理
4. **定期清理上下文**: 避免上下文膨胀

### 自动化测试代理
- **windows_test_agent_enhanced.py**: 增强版Windows测试代理，监控信号目录执行打包测试流程
- **信号机制**: 监控`test_signals/`目录的`trigger_*.json`文件，生成`result_*.json`结果
- **测试编排**: 集成Token限制测试、性能基准测试和质量报告生成

### 协作方法论
参考`.claude/sync/methodology.md`获取完整的工作原则和工具使用规范，包括：
- 计划模式优先策略
- 子代理委托模式
- 任务拆分和执行流程
- 工具使用最佳实践

### A/B/C→E 验证流水线 (自 Cycle 21 起)
cc4dev 提交 code_ready 前须依次执行 A→B 预验证，cc4qa 检测到 code_ready 后自动执行 C→E 流水线：
- **[A]** `python scripts/pre_validate.py` — 静态验证（语法/import/None guard）
- **[B]** `python scripts/pre_validate.py --diff-only` — git diff 定向分析（仅改动函数）
- **[C]** smoke_test — 目标平台×1 prompt，~2min，全部通过才继续
- **[E]** full UAT — 全平台×核心6 prompt（短中长各2个），~20min

> **注**：原 D 定向测试（目标平台×全 prompt）自 Cycle 23 起取消。原因是 D 的耗时与 E 几乎相同，且全量回归已精简为 6 个核心 prompt，不再需要中间阶段。

详细定义见 `.claude/sync/coordination_architecture.md` 第15章。
cc4dev 提交 code_ready 时须在 `wsl_status.json.shared_data.smoke_test` 中写入目标平台等信号。