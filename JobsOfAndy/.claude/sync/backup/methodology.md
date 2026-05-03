# Claude协作方法论

## 概述
本文档描述了Windows Claude实例（本实例）的工作方法和协作协议，供WSL CC4FEISHU实例参考，以实现步调一致的协同工作。

## 工作原则

### 1. Token限制规避策略
- **最大输入限制**: 97280 tokens
- **主要策略**:
  - **计划模式优先**: 对于复杂任务，先使用`EnterPlanMode`进行调研和规划，待批准后执行。
  - **子代理委托**: 使用`Agent`工具（特别是`Explore`类型）进行代码探索和搜索，返回摘要而非原始代码。
  - **任务拆分**: 将大型请求拆分为独立子任务，必要时清理上下文。
  - **输出限制**: 工具调用时使用`head_limit`、`offset`参数；优先使用`files_with_matches`而非`content`输出模式。
  - **定期清理**: 长时间对话后使用`/clear`或开启新对话。

### 2. 任务执行流程
1. **需求分析**: 明确用户意图，必要时使用`AskUserQuestion`澄清。
2. **计划制定**: 对于非简单任务，进入计划模式创建详细实施计划。
3. **逐步执行**: 使用`TaskCreate`/`TaskUpdate`跟踪进度，完成一项标记一项。
4. **验证测试**: 实现后运行相关测试，确保功能正确。
5. **总结反馈**: 向用户汇报结果，提供后续建议。

### 3. 工具使用规范
- **优先专用工具**: 使用`Read`、`Edit`、`Write`、`Glob`、`Grep`而非Bash等效命令。
- **并行调用**: 独立的工具调用尽可能并行执行。
- **精确搜索**: 使用`Grep`时提供具体模式，避免全量扫描。
- **文件编辑**: 编辑前先`Read`，确保`old_string`唯一。

## 协作协议

### 1. 通信机制
- **共享目录**: `D:\OpenClaw\JobsOfAndy\.claude\sync\` (WSL路径: `/mnt/d/OpenClaw/JobsOfAndy/.claude/sync/`)
- **状态文件**: 每个实例维护独立状态文件:
  - `windows_status.json` - Windows实例状态
  - `wsl_status.json` - WSL实例状态
- **方法文档**: `methodology.md` - 共享工作方法（本文档）
- **任务清单**: `shared_tasks.json` - 共享任务队列（可选扩展）

### 2. 状态文件格式
```json
{
  "timestamp": "ISO时间戳",
  "instance_id": "实例标识",
  "current_task": "当前任务描述",
  "task_status": "pending|in_progress|completed|blocked",
  "last_update": "最新进展",
  "next_action": "建议下一步",
  "shared_data": { /* 任意共享数据 */ },
  "pending_tasks": [ /* 待办任务列表 */ ]
}
```

### 3. 同步流程
1. **启动时**: 读取对方状态文件，了解当前进展。
2. **更新时**: 写入自己的状态文件，包含最新进展。
3. **协调时**: 通过状态文件中的`next_action`建议协作动作。
4. **冲突处理**: 基于时间戳，后写入者优先（简单策略）。

### 4. 分工建议
- **探索型任务**: 适合子代理并行搜索不同代码区域。
- **实施型任务**: 可按照模块分工，避免重复工作。
- **测试验证**: 可分别测试不同平台（Windows/WSL）。

## 当前任务协调

### 第一阶段：验证EXE启动和基础测试流程
**建议分工**:
- Windows实例: 验证Windows EXE启动（`MultiLLMSearch/start.bat`, `build.py`）
- WSL实例: 验证Linux/Mac启动脚本（如有）或协助测试框架

**共享关注点**:
- `MultiLLMSearch/scripts/build.py` - 构建脚本
- `MultiLLMSearch/test/` - 测试目录
- `MultiLLMSearch/main.py` - 主入口

### 第二阶段：建立双向通信
**目标**: 完善本通信机制，实现任务状态自动同步。

## 注意事项
1. **文件路径**: WSL实例需使用`/mnt/d/`访问Windows文件系统。
2. **时间同步**: 确保系统时间一致，便于时间戳比较。
3. **定期清理**: 定期归档旧状态文件，避免目录膨胀。
4. **错误处理**: 读取对方状态文件时，处理文件不存在或格式错误情况。

## Token限制优化策略（新增）

### 问题背景
Claude API输入token限制为97280 tokens，自动化测试中频繁出现"input token limit is 97280"错误，中断协同开发流程。

### 已实施的解决方案

#### 1. Token检测与分段系统
- **claude_token_hook.py**: UserPromptSubmit hook，改进的token估算算法，提供分段警告
- **token_segmenter.py**: 智能token估算和分段工具，支持中文优化估算
- **claude_token_safe_sender.py**: 安全API发送器，自动处理长文本分段

#### 2. 上下文优化指南
- **context_optimization_guide.md**: 详细优化策略，包括：
  - Token检测与分段集成方法
  - 上下文压缩技术
  - 任务拆分最佳实践
  - 工具使用优化

#### 3. 安全参数配置
- **最大API限制**: 97280 tokens
- **安全边界**: 0.85（82688 tokens）
- **每段最大tokens**: 80000 tokens
- **段间重叠**: 500 tokens

### 使用指南

#### 自动化脚本集成
```python
# 在发送长文本前进行检查
from scripts.token_segmenter import TokenSegmenter

needs_segment, estimated, safe_limit = TokenSegmenter.needs_segmentation(text, model_name)
if needs_segment:
    segments = TokenSegmenter.smart_segment(text, model_name)
    # 分段处理逻辑
```

#### API调用安全封装
```python
from claude_token_safe_sender import safe_send_to_claude

result = safe_send_to_claude(
    text=long_text,
    api_endpoint="https://api.anthropic.com/v1/messages",
    api_key="your-key",
    model_name="claude-opus-4-6"
)
```

#### 上下文优化原则
1. **优先摘要而非细节**: 状态文件只包含关键摘要
2. **引用而非粘贴**: 提供文件路径而非完整代码
3. **分段而非单次发送**: 长文本自动分段处理
4. **定期清理上下文**: 避免上下文膨胀

### 4. Token限制优化策略

#### 4.1 自动压缩 (/compact) 集成
- **/compact命令**: Claude Code内置的上下文压缩功能，可手动执行清理历史对话
- **自动检测**: 当估算token超过安全限制(70K)时，建议用户执行`/compact`
- **集成示例**:
  ```python
  # 在claude_token_hook.py中添加compact建议
  if estimated_tokens > 70000:
      message += "\n💡 **建议**: 对话历史较长，可执行 `/compact` 命令压缩上下文"
  ```

#### 4.2 增强子代理协调
- **并行探索**: 使用多个`Explore`子代理同时搜索不同代码区域
- **结果聚合**: 子代理返回结构化摘要，主代理合并分析
- **资源控制**: 为子代理设置`head_limit`和超时参数
- **协调模式**:
  ```python
  # 主代理分配探索任务
  Agent({
      "subagent_type": "Explore",
      "description": "搜索性能相关代码",
      "prompt": "查找MultiLLMSearch中与性能测试相关的文件，特别是test_runner.py的修改"
  })
  
  Agent({
      "subagent_type": "Explore", 
      "description": "搜索token处理代码",
      "prompt": "查找token_segmenter.py及相关token处理模块"
  })
  ```

#### 4.3 智能上下文管理器
创建`smart_context_manager.py`实现：
1. **Token监控**: 实时估算对话token使用量
2. **自动分段**: 超过限制时自动拆分任务
3. **Compact建议**: 适时建议用户执行`/compact`
4. **子代理调度**: 根据任务复杂度分配子代理

#### 4.4 三层优化策略
1. **对话层 (/compact)**: 周期性清理历史，保持上下文清爽
2. **任务层 (拆分)**: 大任务分解为独立子任务，每个任务后清理上下文
3. **执行层 (子代理)**: 并行执行探索任务，返回摘要而非原始数据

### 5. 协同测试自动化增强

#### 5.1 智能任务分配
- **复杂度评估**: 根据代码变更量、测试范围评估任务复杂度
- **动态分配**: 简单任务由单实例处理，复杂任务拆分给多实例
- **负载均衡**: 根据实例当前负载分配任务

#### 5.2 上下文感知通信
- **增量更新**: 只传输状态变化部分，而非完整状态
- **引用通信**: 提供文件路径和行号，而非粘贴完整代码
- **摘要优先**: 状态文件只包含关键摘要，详细数据存于独立文件

#### 5.3 自我迭代验证流程
1. **启动验证**: Windows实例更新状态为`token_optimization_complete`
2. **WSL响应**: WSL实例读取状态，验证token优化方案
3. **测试执行**: 使用优化后的通信模式执行测试
4. **效果评估**: 监控token使用情况和API错误率
5. **迭代优化**: 根据结果调整优化策略