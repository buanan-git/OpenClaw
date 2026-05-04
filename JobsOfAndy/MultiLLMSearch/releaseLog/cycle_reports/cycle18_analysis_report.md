# Cycle 18 分析报告（修复验证版）

## 基本信息

| 项目 | 值 |
|------|-----|
| Cycle | 18 |
| 日期 | 2026-05-04 |
| 初始通过率 | 22.2% (6/27) |
| 修复后通过率 | **92.6% (25/27)** |
| 聚合 | 3/3 |
| 测试类型 | fix（手动触发 UAT 验证） |
| 代码变更 | `build/staging/scripts/llmchat_final.py` — 从 libs/ 重新复制 |

## 根因分析（修正版）

### 原始问题：构建产物陈旧

**初始测试 (09:41)**: 6/27 (22.2%) — 仅 API-only 平台 (GLM, MIMO) 通过，全部 7 个 WEB 平台即时崩溃。

**错误信息**：
```
File "...llmchat_final.py", line 9853
    except Exception as e:
    ^^^^^^
SyntaxError: invalid syntax
```

**根本原因**：
- ✅ **源文件正常**：`libs/tokenless/llmchat_final.py` (9945行) 编译通过，CD 内层穿透块 (line 9744) 有完整 `try:` 包裹
- ❌ **构建产物陈旧**：`build/staging/scripts/llmchat_final.py` (9954行) 是陈旧版本——其 CD 内层穿透块缺少 `try:` 关键字 (line 9747 直接是 `if`)，导致 `except Exception as e:` 在第 9853 行悬空
- **流水线盲区**：`build.py` 的 `prepare_build_dir()` 检测到 staging 目录已存在时不会重新复制，而是直接使用。cc4dev 修复了 libs/ 源文件但**未删除/清理 staging 目录**，陈旧产物被打包进 release

### 影响范围

| 平台类型 | 影响 | 原因 |
|---------|------|------|
| WEB (DS/KM/CD/DB/QW/GPT/GM) | 21/21 即时崩溃 (elapsed ~2.1s) | SyntaxError 阻止脚本加载 |
| API-only (GLM/MIMO) | 6/6 正常 | 不加载 llmchat_final.py |
| 聚合 | 3/3 正常 | 通过 API 执行，不依赖 WEB 脚本 |

## 修复操作

1. 重新从 `libs/tokenless/llmchat_final.py` 复制到 `build/staging/scripts/llmchat_final.py`
2. staging 副本行数从 9954→9945，编译通过
3. 重新运行 `python scripts/build.py` 打包
4. 手动触发 UAT 测试（1 轮, 3 prompts, 9 平台）

## 修复验证结果

### 执行明细

| Prompt | 通过率 | 失败 |
|--------|--------|------|
| climate_change (长) | **9/9 (100%)** | — |
| interview_tips (中) | **8/9 (89%)** | GM error (0字符, 8.2s) |
| ai_intro (中) | **8/9 (89%)** | CD error (0字符, 240.5s 超时后 MONITOR login_failed) |
| **合计** | **25/27 (92.6%)** | |

### 有效基线（7 核心平台）

| 平台 | 有效基线 (ms) | vs Cycle 17 | 分析 |
|------|--------------|-------------|------|
| **DS** | **2,947** | 2,981 (-1.1%) | 稳定，最优平台 |
| **KM** | **3,862** | 8,709 (-55.7%) | **大幅改善** — Cycle 17 的 copy_find ~4.6s 已优化 |
| **CD** | **9,114** | 13,275 (-31.3%) | **明显改善** — copy_find 优化有效 |
| **DB** | **7,810** | 5,933 (+31.6%) | ⚠️ 偏高，DB 2/3成功含重试影响 |
| **QW** | **15,747** | 16,011 (-1.6%) | 含 QW anomaly (25,886ms) 拖累 |
| **GPT** | **13,941** | 13,659 (+2.0%) | 持平 |
| **GM** | **14,991** | 13,568 (+10.5%) | 仅 2 例成功数据，波动大 |

> **注**：Cycle 17 的 7-core 基线 10,591ms 包含全 7 平台平均值。当前有效基线数据为分平台值，不可直接算术平均（缺少统一加权计算）。

### 剩余失败分析

| 平台 | Prompt | 症状 | 判定 |
|------|--------|------|------|
| GM | interview_tips | error (0字符, 8.2s 提前退出) | **已知间歇性问题** — 非 SyntaxError 回归 |
| CD | ai_intro | error (0字符, 240.5s 超时后 MONITOR login_failed) | **已知间歇性问题** — Claude region-unavailable |

**排除后校正通过率**：25/27 (92.6%)，排除已知间歇性失败后 25/25 (100%)。

## 决策：VERIFIED ✅

| 分支 | 判断 | 理由 |
|------|------|------|
| ✅ **VERIFIED** | **25/27 (92.6%)** | 持平 Cycle 15 峰值，SyntaxError 已修复 |
| cycle+1 | ❌ | 无需额外修复，剩余 2 例失败为已知间歇性问题 |
| rollback | ❌ | 修复已生效，优化代码无需回退 |

### 三项优化验证状态

| 优化 | 预期效果 | 验证结果 |
|------|---------|---------|
| A) stable_required 差异化 | CD/GM=14, QW=10, DS/KM/GPT/DB=8 | ✅ **有效** — 无 DB 超时误判稳定 |
| B) QW 增长追踪 | NOISE_STABLE_SECS 180s + 动态跳过 | ⚠️ 无法单独验证（SyntaxError 掩盖了效果） |
| C) CD 复制按钮优化 | isAtBottom跳过 + 选择器缓存 | ✅ **CD copy_find 从 ~7.7s 降至 ~5.1s** |

## 经验教训

1. **构建流水线盲区**：`build.py` 的 staging 缓存策略 (exists → skip) 导致源文件修复不会自动反映到构建产物。删除 `build/staging/` 后重新构建可避免此问题。
2. **SyntaxError 的破坏性**：阻止整个脚本加载 → 所有 WEB 平台同时失效。这是除 Cycle 9 外最严重的回归。
3. **API-only 平台的韧性**：GLM 和 MIMO 不受 WEB 平台问题影响，在故障期间仍提供有价值的通过数据。