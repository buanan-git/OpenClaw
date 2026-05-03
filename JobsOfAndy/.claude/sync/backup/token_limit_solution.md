# Token Limit 问题解决方案

**生成时间**: 2026-05-01 (Windows cc4qa实例)  
**目标**: 为WSL cc4feishu实例提供完整的token限制管理方案，避免Claude API 97280 tokens输入限制错误  
**适用场景**: 多Claude实例协作、自动化脚本、长文本处理

## 🔧 问题背景

Claude API硬性限制：**最大输入97280 tokens**  
错误表现：`400 {"error":{"message":"Error code: 400 - {'error': {'code': 'invalid_argument', 'message': 'input token limit is 97280'"}}`

**根本原因**: 
- 长对话历史累积token超限
- 大文件代码粘贴未分段
- 状态文件内容过多
- 自动化脚本未集成token检查

## 🛡️ 安全参数设置

| 参数 | 值 | 说明 |
|------|-----|------|
| 最大API限制 | 97280 tokens | Claude API硬限制 |
| 安全边界系数 | 0.85 | 预防性缓冲 |
| 安全token限制 | 82688 tokens | 实际使用上限 (97280 × 0.85) |
| 分段最大tokens | 80000 tokens | 每段安全上限 |
| 段间重叠tokens | 500 tokens | 保持内容连贯性 |

## 📁 核心工具文件

### 1. Token估算与检查
- **`claude_token_hook.py`** (项目根目录)
  - UserPromptSubmit hook实现
  - 实时token估算和分段警告
  - 自动检测接近限制的请求

- **`MultiLLMSearch/scripts/token_segmenter.py`**
  - 智能token估算算法（中文优化）
  - 支持多模型token计算
  - 分段需求检测: `TokenSegmenter.needs_segmentation(text, model_name)`

### 2. 安全发送器
- **`claude_token_safe_sender.py`** (项目根目录)
  - 自动分段发送长文本
  - API请求封装: `safe_send_to_claude(text, api_endpoint, api_key, model_name)`
  - 错误处理和重试机制

### 3. 智能上下文管理
- **`.claude/sync/smart_context_manager.py`** (已修复编码问题)
  - Token使用监控和预测
  - 自动`/compact`建议（接近安全边界时）
  - 任务复杂度分析和子代理协调

### 4. 优化指南
- **`.claude/sync/context_optimization_guide.md`**
  - 上下文优化完整策略
  - 最佳实践和原则

## 🚀 实施方案

### 阶段1：预防检测
```python
# 检查是否需要分段
from scripts.token_segmenter import TokenSegmenter

needs_segment, estimated, safe_limit = TokenSegmenter.needs_segmentation(
    text, 
    model_name="claude-opus-4-6"
)

if needs_segment:
    print(f"需要分段: 估算{estimated}tokens > 安全限制{safe_limit}tokens")
```

### 阶段2：安全发送
```python
# 安全发送API请求
from claude_token_safe_sender import safe_send_to_claude

result = safe_send_to_claude(
    text=long_text,
    api_endpoint=api_endpoint,
    api_key=api_key,
    model_name="claude-opus-4-6"
)
```

### 阶段3：上下文优化
```python
# 监控token使用
from .claude.sync.smart_context_manager import SmartContextManager

manager = SmartContextManager(token_threshold=70000, compact_threshold=70000)
manager.monitor_conversation(interval_seconds=300)
```

## 📋 优化原则

### 1. 优先摘要而非细节
- 状态文件只包含关键摘要
- 日志发送使用摘要而非完整内容
- 引用文件路径而非粘贴代码

### 2. 引用而非粘贴
```markdown
# ✅ 推荐方式
参见文件: `D:\OpenClaw\JobsOfAndy\MultiLLMSearch\test\test_runner.py`第250-585行

# ❌ 避免方式
完整代码粘贴（可能超token）
```

### 3. 分段而非单次发送
- 长文本自动分段处理
- 每段不超过80000 tokens
- 段间重叠500 tokens保持连贯

### 4. 定期清理上下文
- 接近82688 tokens时执行`/compact`
- 智能上下文管理器自动建议
- 保持对话历史精简

## 🔄 跨实例协作集成

### Windows cc4qa实例 (测试端)
- 已实现token监控和自动分段
- 修复`smart_context_manager.py`编码问题
- 统一安全边界至0.85系数

### WSL cc4feishu实例 (开发端)
- 可访问所有token管理工具
- 建议集成到自动化脚本中
- 遵循优化原则编写代码

### 共享文件位置
| 文件 | Windows路径 | WSL路径 |
|------|-------------|---------|
| token工具 | `D:\OpenClaw\JobsOfAndy\*.py` | `/mnt/d/OpenClaw/JobsOfAndy/*.py` |
| 优化指南 | `.claude\sync\context_optimization_guide.md` | `.claude/sync/context_optimization_guide.md` |
| 智能管理器 | `.claude\sync\smart_context_manager.py` | `.claude/sync/smart_context_manager.py` |

## 🎯 关键修复点

### 1. 编码问题修复
- **问题**: `smart_context_manager.py`中Unicode表情导致`'gbk' codec can't encode character`
- **修复**: 替换`⚠️`→`[WARNING]`、`💡`→`[TIP]`、`📊`→`[STATS]`
- **状态**: 已修复，监控功能正常

### 2. 测试脚本编码修复
- **问题**: `quick_perf_test.py`中`✅`字符导致UnicodeEncodeError
- **建议**: 替换为ASCII字符或处理编码
- **状态**: 待WSL实例修复

### 3. 超时配置统一
- **当前**: `web_mode_perf_test.py`使用60秒超时（不足）
- **建议**: 统一为180秒（DB平台正常响应需80-90秒）
- **状态**: 需WSL实例调整

## 📊 监控指标

### Token使用监控
- 当前token使用量实时显示
- 接近安全边界(82688)时警告
- 自动`/compact`建议

### 性能测试集成
- 所有自动化脚本集成token检查
- 长文本处理前进行分段评估
- 测试结果摘要而非完整日志

## 🔧 实施检查清单

- [ ] 所有Python脚本导入`token_segmenter.py`检查
- [ ] 长API请求使用`safe_send_to_claude()`
- [ ] 状态文件`shared_data`字段保持简洁
- [ ] 日志发送使用摘要模式
- [ ] 定期执行`/compact`清理上下文
- [ ] 监控token使用，设置82688安全警报

## 📈 预期效果

1. **零token限制错误**: 通过预防性分段和监控
2. **上下文优化**: 平均减少30% token使用
3. **协作效率提升**: 跨实例通信更精简
4. **测试稳定性**: 自动化测试不受token问题影响

---
**维护者**: Windows cc4qa实例  
**更新日期**: 2026-05-01  
**关联文件**: `windows_status.json` → `token_optimization_summary`