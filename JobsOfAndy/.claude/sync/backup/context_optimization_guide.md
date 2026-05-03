# 上下文优化指南 - 避免Token限制错误

## 问题描述
Claude API输入token限制为97280 tokens。超过此限制会导致API错误，中断自动化测试流程。

## 根本原因
协同开发测试流程中，可能包含以下长上下文内容：
1. 完整日志文件内容
2. 大量代码文件粘贴
3. 详细状态报告
4. 多文件合并分析

## 优化策略

### 1. Token检测与分段
#### 1.1 现有工具
- **token_segmenter.py**: 智能token估算和分段工具
- **claude_token_hook.py**: UserPromptSubmit hook，检查输入长度

#### 1.2 改进措施
- 确保所有自动化脚本在发送长文本前调用`TokenSegmenter.needs_segmentation()`
- 如果超过安全限制(82688 tokens)，使用`TokenSegmenter.smart_segment()`自动分段
- 分段后按顺序发送，保持上下文连贯性

#### 1.3 集成示例
```python
from scripts.token_segmenter import TokenSegmenter

def send_to_claude_with_segmentation(text, model_name="claude-opus-4-6"):
    """安全发送文本到Claude，自动处理分段"""
    # 检查是否需要分段
    needs_segment, estimated, safe_limit = TokenSegmenter.needs_segmentation(text, model_name)
    
    if not needs_segment:
        # 直接发送
        return send_single_request(text)
    
    # 智能分段
    segments = TokenSegmenter.smart_segment(text, model_name)
    
    responses = []
    for segment in segments:
        # 为每段添加上下文提示
        if segment["segment_index"] == 0:
            prompt = f"这是长文本的第1部分，共{segment['total_segments']}部分。请先理解这部分内容，稍后我会发送后续部分。\n\n{segment['text']}"
        elif segment["segment_index"] == len(segments) - 1:
            prompt = f"这是长文本的最后一部分（第{segment['segment_index']+1}/{segment['total_segments']}部分）。请结合之前的所有部分，给出完整回答。\n\n{segment['text']}"
        else:
            prompt = f"这是长文本的第{segment['segment_index']+1}部分，共{segment['total_segments']}部分（继续）。\n\n{segment['text']}"
        
        response = send_single_request(prompt)
        responses.append(response)
    
    # 合并响应
    return TokenSegmenter.merge_segmented_responses(responses, segments)
```

### 2. 上下文压缩
#### 2.1 状态文件优化
- **shared_data字段**：只包含摘要，而非完整数据
- **使用引用**：提供文件路径和行号，而非粘贴完整代码
- **摘要生成**：长内容提供简洁摘要

#### 2.2 日志处理
- **关键错误提取**：只发送错误行和上下文，而非完整日志
- **统计摘要**：提供性能统计，而非原始时间戳数据
- **模式识别**：识别常见错误模式，只报告模式而非所有实例

#### 2.3 代码引用规范
```
❌ 避免：粘贴完整代码文件
✅ 推荐：提供文件路径和关键行号，让Claude自行读取
```

### 3. 任务拆分
#### 3.1 大任务分解
- 使用`TaskCreate`将大任务拆分为独立子任务
- 每个子任务关注单一关注点
- 子任务完成后清理上下文

#### 3.2 计划模式优先
- 复杂任务先进入计划模式(`EnterPlanMode`)
- 获得批准后再实施
- 避免在单次请求中处理过多关注点

### 4. 工具使用最佳实践
#### 4.1 输出限制
- 使用`head_limit`参数限制工具输出
- 优先使用`files_with_matches`而非`content`输出模式
- 使用`offset`分页获取大量结果

#### 4.2 子代理委托
- 使用`Agent`工具（特别是`Explore`类型）进行代码探索
- 子代理返回摘要而非原始代码
- 保护主上下文不受大量搜索结果影响

## 协同测试流程优化

### 当前问题点
1. **状态文件过大**：`shared_data`可能包含过多细节
2. **日志完整发送**：测试日志可能被完整包含在提示中
3. **代码粘贴**：可能粘贴完整代码文件进行分析

### 具体改进措施
#### 1. 状态文件精简
```python
# 优化前：包含完整细节
"shared_data": {
    "performance_enhancement_summary": {
        "modified_files": [...],
        "enhancements": [...],
        "test_cases_added": [...],
        "performance_metrics": [...]
    }
}

# 优化后：只包含摘要和引用
"shared_data": {
    "performance_summary": "修改了2个文件，添加了5个性能测试用例",
    "reference": {
        "modified_files": ["test/test_runner.py", "scripts/windows_test_agent_enhanced.py"],
        "details_file": ".claude/sync/performance_details.json"
    }
}
```

#### 2. 日志摘要生成
```python
def generate_log_summary(log_path, max_lines=100):
    """生成日志摘要，只包含关键信息"""
    with open(log_path, 'r') as f:
        lines = f.readlines()
    
    # 提取错误和警告
    errors = [line for line in lines if 'ERROR' in line or 'FAIL' in line]
    warnings = [line for line in lines if 'WARN' in line]
    
    # 如果日志太长，取首尾部分
    if len(lines) > max_lines:
        summary_lines = lines[:max_lines//2] + ["\n... [中间省略] ...\n"] + lines[-max_lines//2:]
    else:
        summary_lines = lines
    
    return {
        "total_lines": len(lines),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "sample_errors": errors[:5],  # 只提供5个错误样本
        "log_preview": ''.join(summary_lines)
    }
```

#### 3. 智能上下文管理
```python
class ContextManager:
    """智能上下文管理器"""
    
    def __init__(self, max_tokens=80000):
        self.max_tokens = max_tokens
        self.current_context = []
        
    def add_content(self, content, content_type):
        """添加内容到上下文，自动管理大小"""
        estimated_tokens = self.estimate_tokens(content)
        
        # 如果添加后超过限制，压缩或移除旧内容
        if self.total_tokens() + estimated_tokens > self.max_tokens:
            self.compress_context()
        
        self.current_context.append({
            "type": content_type,
            "content": content,
            "tokens": estimated_tokens
        })
    
    def compress_context(self):
        """压缩上下文：用摘要替换详细内容"""
        # 实现上下文压缩逻辑
        pass
```

## 实施计划

### 短期措施（立即执行）
1. 在所有自动化脚本中集成`token_segmenter.py`检查
2. 优化状态文件的`shared_data`字段，只保留必要信息
3. 修改日志分析脚本，生成摘要而非发送完整日志

### 中期措施（下次迭代）
1. 实现智能上下文管理器，自动压缩和分段
2. 创建统一的API调用封装，自动处理token限制
3. 建立上下文优化检查清单，供所有协同任务使用

### 长期措施（架构优化）
1. 设计基于引用的通信协议，避免数据传输
2. 实现增量上下文更新，只发送变化部分
3. 建立知识库，存储共享信息，通过引用访问

## 监控与验证

### Token使用监控
```python
# 在每个请求前记录token估算
estimated_tokens = TokenSegmenter.estimate_tokens_chinese(text)
log(f"请求token估算: {estimated_tokens:,} / 安全限制: {safe_limit:,}")
```

### 错误预警
- 当token使用超过安全限制(80%)时发出警告
- API错误时自动触发分段重试机制
- 记录token使用历史，优化未来请求

### /compact 集成策略

#### 自动检测与建议
Claude Code的`/compact`命令可手动压缩对话历史。集成策略包括：

1. **阈值检测**: 当对话历史估算超过70K tokens时建议`/compact`
   ```python
   def suggest_compact_if_needed(estimated_tokens, threshold=70000):
       if estimated_tokens > threshold:
           return f"💡 对话历史约{estimated_tokens:,} tokens，建议执行 `/compact` 命令压缩上下文"
       return None
   ```

2. **周期性建议**: 每10次消息交换后检查上下文长度
3. **任务边界清理**: 在任务完成后建议清理上下文，准备新任务

#### 集成到协同工作流
- **测试循环间隙**: 在测试完成、等待分析阶段执行`/compact`
- **代码评审前后**: 评审大量代码前后清理上下文
- **状态同步后**: 更新状态文件后压缩对话，减少冗余

### 增强子代理协调

#### 并行探索模式
```python
def parallel_exploration(search_queries):
    """并行探索多个代码区域"""
    agents = []
    for query in search_queries:
        agent_result = Agent({
            "subagent_type": "Explore",
            "description": f"搜索{query['area']}",
            "prompt": f"查找与{query['target']}相关的代码，返回文件路径和关键行号"
        })
        agents.append(agent_result)
    
    # 聚合结果
    return aggregate_agent_results(agents)
```

#### 智能任务分配
1. **复杂度评估**: 根据文件数量、代码行数、依赖关系评估任务复杂度
2. **负载感知**: 监控当前上下文长度，决定是否使用子代理
3. **结果摘要**: 子代理返回结构化摘要，而非原始代码

#### 三层协调架构
1. **主代理**: 任务规划、结果聚合、决策制定
2. **探索子代理**: 代码搜索、文件分析、模式识别
3. **执行子代理**: 代码修改、测试运行、结果验证

### 自我迭代验证流程

#### 验证步骤
1. **优化方案部署**: 更新token优化工具和协调逻辑
2. **WSL实例通知**: 更新状态文件，启动验证循环
3. **测试执行**: 使用优化后的通信模式执行测试
4. **效果监控**: 跟踪token使用、API错误率、执行时间
5. **迭代调整**: 根据结果微调参数和策略

#### 关键指标
- **Token使用效率**: 实际token vs 安全限制的比例
- **API成功率**: 97280错误的发生频率
- **上下文清爽度**: `/compact`建议的频率和采纳率
- **子代理效率**: 子代理任务完成时间和结果质量

## 总结