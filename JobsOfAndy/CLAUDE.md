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

The repository also includes a **multi-Claude instance collaboration system** for coordinated development/testing between Windows and WSL environments, with integrated **token limit management** tools to handle Claude API's 97280 token input restriction.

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

### MultiLLMSearch Test Suite

The comprehensive test runner (`test/test_runner.py`) includes:

- **Functional tests (F-series)**: Basic search, aggregation, knowledge base saving
- **Boundary tests (B-series)**: Long/special inputs, empty prompts
- **Browser scenarios (C-series)**: Chrome reuse, multiple instances
- **Page scenarios (P-series)**: Short/long/special responses
- **User operations (U-series)**: Continuous requests, retries
- **Exception tests (E-series)**: Timeouts, failure retries
- **Performance tests (P-series)**: Response time benchmarking

Run all tests:
```bash
cd MultiLLMSearch
python test/test_runner.py
```

### Performance Benchmarking

The test runner includes performance baselines for each platform:

| Platform | Total Time Baseline | Notes |
|----------|-------------------|-------|
| DS (DeepSeek) | 45s | API/WEB hybrid |
| DB (豆包) | 60s | WEB-only |
| KM (Kimi) | 55s | API/WEB hybrid |
| QW (千问) | 40s | WEB-only |
| GPT | 50s | WEB-only |
| GM (Gemini) | 52s | WEB-only |

#### Enhanced Performance Testing
The `test_runner.py` has been enhanced with a `PerformanceTestRunner` subclass that provides:

1. **Granular stage timing** (step1-step5 definitions):
   - step1: Request submission and initial processing
   - step2: Platform-specific request/response segmentation
   - step3: LLM processing time
   - step4: Result extraction and copy operations
   - step5: Aggregation and final output

2. **Performance test cases (P-series)**:
   - P01: Web mode performance test (all platforms)
   - P02: API mode performance comparison
   - P03: Browser initialization and reuse efficiency
   - P04: Copy button coordinate memory speed
   - P05: Multi-platform concurrent response analysis

3. **Benchmark comparison and deviation analysis**:
   - Compares actual performance against baselines
   - Identifies performance bottlenecks
   - Generates optimization recommendations

4. **Detailed reporting**:
   - `performance_report.json` with stage-by-stage timings
   - Platform comparison charts
   - Bottleneck identification and suggestions

#### Performance Targets
- **Web mode optimization goal**: Reduce average response time by 15%
- **Critical path**: DB platform Step4 (copy operations) target <5s (currently ~106s)
- **Token optimization**: All automated tests integrate token segmentation checks

#### Usage
```bash
# Run comprehensive performance tests
cd MultiLLMSearch
python test/test_runner.py

# Run specific performance tests
python test/performance_test.py
python test/quick_perf_test.py
python test/web_mode_perf_test.py
```

### Test Strategy: Functional Fix Mode

在功能性bug修复周期中，UAT测试采用精简模式，修复完成后恢复正常测试：

- **轮数**: 只跑1轮（`RUNS_PER_CYCLE = 1`，配置在 `cron_uat_check.py`）
- **动态超时**: 按prompt长度自动适配
  - 短prompt → 60s 超时
  - 中prompt → 120s 超时
  - 长prompt → 180s 超时
  - 定义在 `uat_playwright_test.py` 的 `PROMPT_LENGTH_TIMEOUT` 字典
- **适用范围**: 有明确功能性bug要修复的迭代周期（由WSL cc4feishu在`wsl_status.json`中标记）
- **退出条件**: 修复完成后，恢复正常测试模式（多轮次 + 完整超时）
- **切换机制**: 手动修改 `cron_uat_check.py` 的 `RUNS_PER_CYCLE` 和 `uat_playwright_test.py` 的超时配置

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
- **Windows-WSL collaboration**: Two Claude instances (Windows cc4qa for testing, WSL cc4feishu for development) work in tandem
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
本项目实现了Windows和WSL Claude实例间的协同开发测试流程，通过文件系统进行状态同步和任务协调。

### 通信协议
- **共享目录**: `D:\OpenClaw\JobsOfAndy\.claude\sync\` (WSL路径: `/mnt/d/OpenClaw/JobsOfAndy/.claude/sync/`)
- **状态文件**: 
  - `windows_status.json` - Windows测试代理(cc4qa)状态
  - `wsl_status.json` - WSL开发代理(cc4feishu)状态
- **工作流程**: 
  1. WSL开发完成 → 更新`wsl_status.json`为`code_ready`
  2. Windows检测到状态 → 执行打包测试
  3. Windows测试完成 → 更新`windows_status.json`为`test_completed`
  4. WSL分析结果 → 修复代码 → 循环迭代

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