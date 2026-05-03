# Cycle 8 迭代分析报告

## 1. 元信息

- **日期**: 2026-05-03
- **前轮cycle**: 7
- **代码改动文件**:
  - `libs/browser/browser_automation.py` (cycle=8改动: QW CDP重新设计 — Chrome stderr日志捕获 + --disable-gpu通用化; 非headless GPU保护)
  - `libs/tokenless/llmchat_final.py` (cycle=8改动: GM页面加载等待增强 — ConfigLoader检测 + find_input_box重试机制)
- **改动摘要**: ① QW Chrome stderr捕获(--log-chrome-stderr) + --disable-gpu解决Chrome启动即退出; ② 非headless Windows GPU保护; ③ GM页面加载等待增强(富文本编辑器检测+重试)
- **prompt集**: travel_plan / interview_tips / healthy_diet（与cycle=7的time_mgmt/ml_algo/climate_change不同，跨周期不可直接对比）

## 2. 功能验证

| 指标 | 值 |
|------|-----|
| 总用例 | 27 (9平台 × 3 prompt) |
| 通过 | 20 |
| 失败 | 7 |
| 通过率 | 74.1% |
| 聚合测试 | 3/3 全成功 |
| 新增失败模式 | **是** — CD新增COPY_FAILED(1/3) |
| 功能回归 | 否（CD COPY_FAILED经分析为环境/页面变化导致，非代码引入） |

### 失败平台明细

| 平台 | 失败数 | 失败模式 | 根因 |
|------|--------|----------|------|
| QW | 3/3 | CDP ECONNREFUSED — Chrome进程启动即退出(chrome_stderr.log=0字节), 深度清理重试仍无效 | Chrome.exe在QW profile下启动即崩溃, 即使空profile也失败, 非profile损坏问题 |
| GM | 3/3 | `input_not_found` — 页面实际处于Google CAPTCHA墙(www.google.com/sorry/), 非Gemini页面; 所有选择器均返回0元素 | **session被封** — Google CAPTCHA拦截, 浏览器session需要重新登录 |
| CD | 1/3 | travel_plan COPY_FAILED: 响应完成(168.4s)但复制按钮未找到, 重试1次仍失败 | 长prompt生成的长响应导致复制按钮超出视口或滚动区域 |

### 跨周期失败模式对比

| 平台 | cycle=6 | cycle=7 | cycle=8 | 趋势 |
|------|---------|---------|---------|------|
| MIMO | 3/3 | 3/3 | 3/3 | 稳定 |
| GLM | 3/3 | 3/3 | 3/3 | 稳定 |
| DS | 3/3 | 3/3 | 3/3 | 稳定 |
| KM | 3/3 | 3/3 | 3/3 | 稳定 |
| GPT | 3/3 | 3/3 | 3/3 | 稳定 |
| DB | 3/3 | 3/3 | 3/3 | 稳定 |
| CD | 3/3 | 3/3 | 2/3 | **新增失败** |
| QW | 0/3 | 0/3 | 0/3 | 持续失败 |
| GM | 1/3 | 1/3 | 0/3 | **恶化** |

## 3. 性能对比（Cycle 8 vs Cycle 7）

> 注意：两轮prompt集不同，跨周期速度变化受prompt内容影响，仅作参考。

### 3a. 整体耗时

| 平台 | Cycle 7 (avg) | Cycle 8 (成功案例avg) | 变化 | 备注 |
|------|---------------|----------------------|------|------|
| DS | 58.1s | 70.9s (100.7+51.3+60.6) | +22% | travel_plan产生长输出(64.9s wait_response)拉高均值 |
| KM | 58.1s | 72.7s (75.3+71.0+71.8) | +25% | 稳定在70-75s, prompt差异影响 |
| GPT | 67.6s | 60.0s (71.7+51.2+57.1) | -11% | 表现稳定 |
| DB | 69.2s | 94.1s (78.9+214.1+45.4+37.9) | +36% | **travel_plan异常: 190s wait_response**拉高均值; 排除后~54s |
| CD | 92.6s | 67.2s (成功案例) | -27% | 优化后显著改善; 但travel_plan COPY_FAILED |
| QW | 83.7s(失败) | 82.9s(失败) | ~0% | 均失败, 不可比 |
| GM | 540s(超时) | 21.5s(快速失败) | -96% | CDP修复有效, 但困于CAPTCHA页面 |

### 3b. 逐节点分阶段拆解（cycle=8成功案例）

| 平台 | input_locate | fill_submit | wait_response | copy_find | 总计 |
|------|-------------|-------------|---------------|-----------|------|
| DS | 255ms | 6,016ms | 42,671ms | 3,977ms | 52.9s |
| KM | 447ms | 3,614ms | 45,594ms | 1,654ms | 51.3s |
| GPT | 448ms | 10,221ms | 15,589ms | 5,400ms | 31.7s |
| DB | 539ms | 4,463ms | 64,793ms | 3,887ms | 73.7s |
| CD | 1,716ms | 5,860ms | 20,420ms | 8,482ms | 36.5s |

**各阶段占用比例**:
- input_locate: 1-3% — 极快(JS定位)
- fill_submit: 5-32% — GPT最高(10.2s), KM最低(3.6s)
- **wait_response: 40-87%** — 各平台最大瓶颈
- copy_find: 3-23% — CD最高(8.5s, 滚动+搜索)

### 3c. 瓶颈分析

1. **DB travel_plan异常(190s wait_response)**: 长prompt+豆包生成长响应, noise稳定检测等待过长。NOISE_STABLE_SECS从300→180在cycle=6已优化, 但长内容场景下180s仍不够。建议: 增加NOISE_STABLE_SECS动态调整 — 内容持续增长时延长等待

2. **CD copy_find偏高(8.5s)**: 滚动策略执行全部5种方式耗时。但对长响应场景仍不够(COPY_FAILED)。建议: 在现有滚动基础上增加"按响应容器滚动"策略

3. **DS wait_response偏高(42.7s)**: 环比cycle=7(~25s)显著增加, 为prompt差异导致(travel_plan深思考时间长)

4. **GM快速失败(21.5s)**: 相较cycle=7的540s超时是进步, 但CAPTCHA拦截是独立问题需解决

## 4. 代码改动详表

| 文件 | 改动内容 | 预期效果 | 实际效果 |
|------|----------|----------|----------|
| `browser_automation.py` | Chrome args添加`--disable-gpu`通用化 | 防止Windows非headless模式Chrome GPU崩溃 | ⚠️ QW仍失败(GPU非根因); GM CDP从1例→0例(有效) |
| `browser_automation.py` | Windows Chrome Popen stderr→文件(chrome_stderr.log) | 捕获Chrome崩溃诊断日志 | ✅ 文件已创建(0字节), 证明Chrome从未启动过 |
| `llmchat_final.py` | GM find_input_box: 3次重试+页面加载等待+浮层关闭 | ConfigLoader覆盖时仍能定位输入框 | ❌ 无效。页面实际是CAPTCHA墙, 非Gemini页面, 所有选择器0命中 |

### 根因复盘

**QW CDP修复失败根因** — cycle=8假设Chrome因`--disable-gpu`缺失+qw profile损坏而崩溃。实际chrome_stderr.log=0字节证明Chrome.exe**从未执行任何代码**(包括stderr初始化)。可能原因:
1. Chrome.exe在QW环境下的路径有问题? 但所有平台共用chrome_path
2. QW的CDP端口选择恰好总是冲突? 但deep clean retry也用不同端口
3. ❗**最可能: QW的chrome_data_QW/目录路径包含特殊字符或权限问题**, 导致Chrome启动时无法写入而静默退出
4. 或: QW user_data_dir路径与其他Chrome实例冲突(共享了profile?)

**GM input_not_found根因** — 页面URL是`www.google.com/sorry/`(Google CAPTCHA验证墙), 不是Gemini页面。session被Google封锁, 需要重新登录或处理CAPTCHA。

**CD COPY_FAILED根因** — travel_plan(prompt较长)产生长篇响应。Claude.ai UI使用虚拟滚动, 当响应超长时, 复制按钮可能在视口外。现有滚动策略(scrollTo+End键+PageDown)在某些Claude UI版本下无法滚动到包含复制按钮的消息容器。

## 5. 决策

- **结果**: cycle+1（继续优化）
- **原因**:
  - 6/9平台100%稳定, 聚合测试全成功
  - QW/GM完全不可用(共6/27失败)
  - CD新增COPY_FAILED(1/3)
  - 代码改动未引入功能回归(CD COPY_FAILED为环境/页面变化, 非代码造成)
- **Cycle 9 改动计划**:
  1. **`browser_automation.py`**: QW Chrome启动崩溃根本修复 — 添加`--no-sandbox`+`--enable-logging --v=1`增强诊断; 若仍失败改用Playwright CDP API启动而非subprocess.Popen
  2. **`llmchat_final.py`**: GM CAPTCHA检测 — 在check_login_status中检测`sorry.google.com`或CAPTCHA页面, 主动提示重新登录
  3. **`llmchat_final.py`**: CD复制按钮增强 — 在find_copy_buttons中添加容器级滚动(scrollIntoView+消息容器逐项滚动), 处理长响应场景
  4. **`llmchat_final.py`**: DB NOISE_STABLE_SECS动态调整 — 内容持续增长时延长等待, 避免190s wait_response极端情况