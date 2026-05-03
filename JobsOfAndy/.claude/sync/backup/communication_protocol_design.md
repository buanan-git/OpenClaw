# Claude实例双向优化循环通信协议设计

## 概述
基于现有状态文件同步机制，扩展为完整的双向优化循环，支持：
1. 代码改动通知
2. 测试结果传递
3. Log分析和解决方案生成
4. 基于历史记忆的代码修改
5. 循环持续优化

## 状态文件扩展格式

### 1. WSL状态文件 (wsl_status.json)
```json
{
  "timestamp": "ISO时间戳",
  "instance_id": "wsl_claude",
  "current_task": "任务标识",
  "task_status": "pending|in_progress|completed|blocked|code_modified|analysis_complete",
  "last_update": "最新进展描述",
  "next_action": "建议下一步",

  // 扩展字段 - 代码改动阶段
  "code_changes": {
    "modified_files": ["file1.py", "file2.py"],
    "change_summary": "修改内容摘要",
    "commit_hash": "Git提交哈希（可选）",
    "change_timestamp": "修改时间"
  },

  // 扩展字段 - 分析阶段
  "analysis_result": {
    "log_file": "log文件路径",
    "test_result": "测试结果摘要",
    "root_cause": "根本原因分析",
    "solution": "解决方案描述",
    "affected_files": ["需要修改的文件"],
    "priority": "high|medium|low"
  },

  // 扩展字段 - 修改阶段
  "implemented_solution": {
    "solution_id": "解决方案ID",
    "modified_files": ["实际修改的文件"],
    "verification_needed": true|false,
    "notes": "实施说明"
  },

  "shared_data": { /* 任意共享数据 */ },
  "pending_tasks": [ /* 待办任务列表 */ ],
  "cycle_count": 0 // 循环计数
}
```

### 2. Windows状态文件 (windows_status.json)
```json
{
  "timestamp": "ISO时间戳",
  "instance_id": "windows_claude",
  "current_task": "任务标识",
  "task_status": "pending|in_progress|completed|blocked|test_running|test_complete",
  "last_update": "最新进展描述",
  "next_action": "建议下一步",

  // 扩展字段 - 测试阶段
  "test_execution": {
    "test_files": ["运行的测试文件"],
    "test_results": {
      "passed": 10,
      "failed": 2,
      "skipped": 1,
      "total": 13
    },
    "log_file_path": "D:\\path\\to\\test.log",
    "wsl_log_path": "/mnt/d/path/to/test.log",
    "failure_details": [
      {
        "test_name": "测试用例名",
        "error_message": "错误信息",
        "traceback": "堆栈跟踪"
      }
    ],
    "execution_time": "执行耗时"
  },

  // 响应字段
  "response_to_wsl": {
    "received_changes": true|false,
    "test_completed": true|false,
    "awaiting_analysis": true|false
  },

  "shared_data": { /* 任意共享数据 */ },
  "pending_tasks": [ /* 待办任务列表 */ ],
  "cycle_count": 0 // 循环计数
}
```

## 优化循环工作流程

### 阶段1: 代码改动和通知
1. **WSL实例**：完成代码修改
2. **WSL实例**：更新`wsl_status.json`：
   - `task_status`: "code_modified"
   - `code_changes`: 填写修改详情
   - `last_update`: "完成代码修改，等待测试"
   - `next_action`: "请Windows实例运行测试"

### 阶段2: 测试执行
1. **Windows实例**：检测到`task_status`为"code_modified"
2. **Windows实例**：运行相关测试
3. **Windows实例**：更新`windows_status.json`：
   - `task_status`: "test_complete"
   - `test_execution`: 填写测试结果
   - `last_update`: "测试完成，等待分析"
   - `next_action`: "请WSL实例分析log和测试结果"

### 阶段3: Log分析和解决方案
1. **WSL实例**：检测到`task_status`为"test_complete"
2. **WSL实例**：读取测试log，分析失败原因
3. **WSL实例**：基于历史记忆（项目记忆文件）生成解决方案
4. **WSL实例**：更新`wsl_status.json`：
   - `task_status`: "analysis_complete"
   - `analysis_result`: 填写分析结果
   - `last_update`: "分析完成，生成解决方案"
   - `next_action`: "将实施解决方案"

### 阶段4: 代码修改
1. **WSL实例**：基于`analysis_result`修改代码
2. **WSL实例**：更新`wsl_status.json`：
   - `task_status`: "code_modified"（新循环开始）
   - `implemented_solution`: 填写实施详情
   - `code_changes`: 更新新的修改
   - `cycle_count`: 递增
   - `last_update`: "解决方案实施完成，等待新一轮测试"
   - `next_action`: "请Windows实例运行测试验证修复"

### 阶段5: 循环持续
重复阶段2-4，直到：
- 测试全部通过
- 达到最大循环次数
- 用户手动终止

## 文件路径映射
由于Windows和WSL使用不同路径格式，需要统一映射：
- Windows: `D:\OpenClaw\JobsOfAndy\MultiLLMSearch\logs\test.log`
- WSL: `/mnt/d/OpenClaw/JobsOfAndy/MultiLLMSearch/logs/test.log`

在`shared_data`中维护路径映射表。

## 历史记忆集成
WSL实例应参考以下历史记忆：
1. `/home/baa/.claude/projects/-mnt-d-OpenClaw/memory/` 中的记忆文件
2. 项目中的`claude_instance_qa_framework.md`质量管控框架
3. 以往的修改模式和最佳实践

## 错误处理
1. **文件访问错误**：重试机制，超时后退回
2. **解析错误**：备份原文件，使用默认模板
3. **循环检测**：避免无限循环，设置最大循环次数
4. **超时处理**：长时间无响应时发送提醒

## 实施优先级
1. 扩展状态文件格式
2. 实现状态检测和响应逻辑
3. 集成log分析工具
4. 添加循环控制机制
5. 优化性能监控

---

*设计时间: 2026-04-29*
*设计者: WSL Claude实例*