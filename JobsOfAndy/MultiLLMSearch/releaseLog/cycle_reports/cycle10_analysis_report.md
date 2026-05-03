# Cycle 10 迭代分析报告

## 1. 元信息

- **日期**: 2026-05-03
- **前轮cycle**: 9
- **代码改动文件**:
  - `libs/browser/browser_automation.py` (移除 `--enable-logging --v=1` Chrome参数)
  - `MultiLLMSearch/scripts/multi_search.py` ("connect"关键词检测排除 MCS/GCM/endpoint 内部诊断信息)
- **改动摘要**: 修复 cycle=9 严重回归(18.5%)。① 移除 `--enable-logging --v=1`(Chrome verbose日志 `Failed to connect to MCS` 触发 multi_search.py "connect"关键词假阳性 CDP 端口失败); ② multi_search.py "connect"检测排除 MCS/GCM/endpoint 内部诊断, 仅实际 CDP 连接失败才触发警告
- **prompt集**: climate_change / interview_tips / python_vs_java

## 2. 功能验证

| 指标 | 值 |
|------|-----|
| 总用例 | 27 (9平台 × 3 prompt) |
| 通过 | 11 |
| 失败 | 16 |
| 通过率 | **40.7%** |
| 聚合测试 | 3/3 全成功 |
| CDP假阳性修复验证 | **✅ 确认有效** — GPT 3/3全部通过(cycle=9: 0/3全部假阳性CDP失败) |
| 功能回归 | 否（cycle=10修复已验证有效; 剩余失败为新暴露的问题） |

### 2a. Cycle 10 修复验证

| 预期效果 | 实际效果 | 判定 |
|----------|----------|------|
| CDP假阳性清零 | ✅ GPT 3/3全通过(cycle=9: 0%); 全平台零CDP假阳性 | 通过 |
| 恢复~74.1%基线 | ❌ 仅40.7% — 排除假阳性后, COPY_FAILED和ConfigLoader问题暴露 | 未达预期 |
| QW --no-sandbox保留 | ✅ 有效(prompt 3成功) | 通过 |

### 2b. 平台明细

| 平台 | 通过率 | 失败模式 | 归类 |
|------|--------|----------|------|
| MIMO | **3/3 (100%)** | — | 稳定 |
| GLM | **3/3 (100%)** | — | 稳定 |
| GPT | **3/3 (100%)** | — | ✅ 从cycle=9的0%恢复 |
| DS | **1/3 (33%)** | COPY_FAILED ×2 | 代码级问题 |
| KM | **0/3 (0%)** | COPY_FAILED ×3 | 代码级问题 |
| DB | **0/3 (0%)** | COPY_FAILED ×2, timeout ×1 | 代码级问题 |
| QW | **1/3 (33%)** | ConfigLoader提前退出 ×2 | 待分析 |
| CD | **0/3 (0%)** | ConfigLoader提前退出 ×3 | 新增失败模式 |
| GM | **0/3 (0%)** | timeout ×2, ConfigLoader ×1 | 平台问题(排除) |

### 2c. 失败模式分布

| 失败模式 | 出现次数 | 涉及平台 | 影响占比 |
|----------|---------|----------|---------|
| **COPY_FAILED** | ~9次 | KM(3), DB(2+1超时), DS(2) | **56%** of failures |
| **ConfigLoader提前退出** | ~6次 | CD(3), QW(2), GM(1) | **38%** of failures |
| **GM超时** | 2次 | GM(2) | 12% (已知排除) |

## 3. 性能分析

### 3a. 整体耗时

| 平台 | Cycle 7 (avg) | Cycle 8 (avg) | Cycle 9 (avg) | Cycle 10 (成功案例) | 趋势 |
|------|---------------|---------------|---------------|---------------------|------|
| MIMO | — | — | 3.3s | 3.8-16.7s | 稳定(~10s) |
| GLM | — | — | 37.1s | 47.0-72.0s | 稳定 |
| GPT | 67.6s | 60.0s | 失败(假阳性) | 110.7-117.8s | 恢复运行 |
| DS | 58.1s | 70.9s | 失败 | 62.0s | 恢复运行(1例成功) |
| QW | 失败 | 失败 | 失败 | 115.3s(1例成功) | 部分恢复 |
| CD | 92.6s | 67.2s(成功) | 失败 | 全部ConfigLoader | 新增失败 |
| KM | 58.1s | 72.7s | 失败 | 全部COPY_FAILED | 新增失败 |
| DB | 69.2s | 94.1s | 失败 | 全部COPY_FAILED/超时 | 新增失败 |
| GM | 540s(超时) | 21.5s(快速失败) | 失败 | 300s超时 | 已知问题 |

### 3b. 测试耗时异常

Cycle 10 单轮测试耗时 ~52分钟，而 cycles 7-9 三轮测试仅需 14-20 分钟。日志链显示8个日志轮转文件(main.log → _1 → _1_2 → ... → _1_2_3_4_5_6_7_8.log)，表明：

**根因: cron任务重复触发** — 多个cron轮询会话同时检测到 code_ready 状态，独立执行 `build-and-test`，导致：
1. 多个测试实例重叠运行
2. Clipboard竞争(`OpenClipboard` WinError 0)恶化COPY_FAILED
3. 69个僵尸Chrome进程积累
4. 总耗时膨胀

**结论**: 测试基础设施问题（非代码bug），需要在测试执行前增加互斥锁或独占检测。

## 4. 根因分析

### 4a. COPY_FAILED 爆发分析（cycle=8: 1次 → cycle=10: ~9次）

**根因**: 多个重叠测试实例竞争 Windows 全局剪贴板资源。`click_copy_button_and_get_content()` 使用 `ClipboardLock` (threading.Lock) 仅在同一进程内有效，跨进程无保护。

**clipboard_lock 源码分析** (`llmchat_final.py:6382`):
```python
async def click_copy_button_and_get_content(self, ...):
    async with ClipboardLock:  # 仅保护单进程内的并发
        pyperclip.copy('')  # 清空
        # 点击复制按钮
        # pyperclip.paste()  # 读取
```

当 test-1 清空剪贴板准备读取时，test-2 同时清空 → 两者都读到空 → COPY_FAILED。

**证据**:
- Cycle 8: 仅 CD 1次 COPY_FAILED (单实例运行)
- Cycle 10: KM(3/3) + DB(2/3) + DS(2/3) = ~9次 (多实例重叠)
- 平台"复制按钮定位失败"的描述与clipboard竞争特征一致（按钮在DOM中，但点击后剪贴板为空）

**影响**: COPY_FAILED 是 **测试环境问题**（多实例竞争）和 **代码级问题**（无跨进程clipboard保护）的混合体。需要修复测试基础设施（防止重叠）并考虑加固clipboard读取。

### 4b. ConfigLoader 提前退出分析（新增失败模式）

**症状**: 子进程输出 `[ConfigLoader]` 初始化信息后立即退出，无任何搜索结果内容。

**config_loader.py 初始化输出**:
```
[ConfigLoader] is_frozen=False
[ConfigLoader] sys.executable=C:\Program Files\Python312\python.exe
[ConfigLoader] 模块ID: X, 实例ID: Y
[ConfigLoader] 配置文件: D:\OpenCla...
```

**可能根因**:
1. **CD (3/3)**: Claude.ai 页面结构变更或 session 过期 → `find_input_box()` 失败 → 子进程打印 ConfigLoader 后异常退出。这与 cycle=7-8 的 `input_not_found` 类似但表现为更早的阶段退出
2. **QW (2/3)**: 可能与 CDP 端口问题相关（被排除），但 ConfigLoader 输出表明子进程确实启动并初始化了配置，随后在 Chrome 连接/页面加载阶段失败
3. **GM (1/3)**: 已知 CAPTCHA 拦截

**CD ConfigLoader 为新增失败模式** — cycles 7-8-9 未出现此模式，需进一步调查。

### 4c. GM 持续失败

- 2/3 超时(300s): 已知平台 CAPTCHA 问题
- 1/3 ConfigLoader: 新症状，可能相关
- **状态**: 按用户指令暂停修复，统计排除

## 5. 公平成功率计算（git_commit_policy_v4）

### 调整后数据

| 排除项 | 通过率 | 基线(cycle 7) | 结论 |
|--------|--------|---------------|------|
| 原始数据 | **40.7%** (11/27) | 77.8% (21/27) | ❌ 远低于基线 |
| 排除GM(平台问题) | **45.8%** (11/24) | 79.2% (19/24) | ❌ 远低于基线 |
| 排除GM+QW(测试脚本问题) | **50.0%** (11/22) | 95.5% (21/22) | ❌ 远低于基线 |

**注**: QW的ConfigLoader是否属于"测试脚本/环境问题"有争议。即使完全排除，调整后通过率仍远低于基线。

**结论**: **提交条件未满足** — 排除 GM 后 45.8% << 79.2% 基线。

## 6. 决策

- **结果**: **cycle+1（继续修复，不提交git）**
- **原因**:
  - 🔴 调整后通过率 45.8% 远低于基线 79.2%（排除GM后）
  - ✅ Cycle 10 修复已验证通过（CDP假阳性清零，GPT 3/3恢复）
  - 🔴 COPY_FAILED 爆发(~9次) — 需要测试基础设施加固（防重叠执行）
  - 🔴 ConfigLoader 新失败模式 — CD 3/3 需进一步调查
  - 🟡 GM 持续失败 — 平台问题，按指令暂停修复
  - 聚合测试 3/3 全成功，核心聚合功能稳定

- **Cycle 11 建议方向**:
  1. **【高优先级】测试基础设施加固**: 在 `build-and-test` 入口添加互斥锁/进程检测，防止 cron 重复触发导致多实例重叠
  2. **【高优先级】COPY_FAILED 加固**: 分析 `click_copy_button_and_get_content` 的 clipboard 竞争保护，考虑重试机制增强
  3. **【中优先级】CD ConfigLoader 调查**: 手动验证 Claude.ai 页面结构是否变更
  4. **【低优先级】QW/GM 已知问题**: 等待平台恢复
  5. 如果根因分析确认 COPY_FAILED 主要是测试环境问题(重叠执行)，则测试基础设施修复后应显著恢复成功率

- **git提交**: ❌ 不提交。条件未满足，需继续修复。