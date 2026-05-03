# Performance Analysis Report — Cycle 5 → Cycle 6

## 概述

基于24个 windows releaseLog (main_*.log) 的全链路性能分析，产出对 `llmchat_final.py` 的8项性能优化措施。目标：各平台搜索耗时降低20%。

---

## 数据流

```
llmchat_final.py 子进程
  → _StderrCollector (multi_search.py)
  → print() 控制台日志
  → main_*.log 文件 (releaseLog/win-log/)
```

MONITOR 标记散布在 llmchat_final.py 中约20处，格式：
`###MONITOR###{"stage":"...","platform":"...","time":...}`

---

## 各平台 Stage Timing 基线 (Cycle 5)

### CD (Claude, Hybrid)
| Stage | 平均耗时 | 说明 |
|-------|---------|------|
| total | **64.3s** | 全链路 |
| browser_init | ~3s | CDP复用，快 |
| input_locate | ~1.5s | |
| input_fill_submit | ~8.5s | 含剪贴板操作 |
| wait_response | ~40s | 含流式稳定检测 |
| copy_locate | ~6s | 复制按钮定位 |
| copy_click | ~5s | 含剪贴板锁 |

### KM (Kimi, Hybrid)
| Stage | 平均耗时 | 说明 |
|-------|---------|------|
| total | **70.2s** | 全链路 |
| browser_init | ~3s | |
| input_locate | ~2s | |
| input_fill_submit | ~7s | |
| wait_response | ~46s | |
| copy_locate | ~3s | 历史坐标命中快 |
| copy_click | ~3.4s | 含剪贴板锁+JS click |

### QW (千问, WEB-only)
| Stage | 平均耗时 | 说明 |
|-------|---------|------|
| total | **97.5s** | 全链路 |
| browser_init | ~3s | |
| input_locate | ~10s | 慢！容器选择器遍历 |
| input_fill_submit | ~7s | |
| wait_response | ~38s | |
| copy_locate | **~21s** | 慢！大量选择器失败后fallback到页面级 |
| copy_click | ~2s | Markdown复制 |

### GM (Gemini, WEB-only)
| Stage | 平均耗时 | 说明 |
|-------|---------|------|
| total | **~495s (timeout)** | 85%超时率！ |
| input_locate | ~1s | rich-textarea定位快 |
| input_fill_submit | ~12.6s | 剪贴板粘贴 |
| wait_response | **~480s** | 超时！ |
| copy | N/A | 未到达 |

**GM超时根因**: Phase 1 `is_generating()` 返回 false positive（上一轮残留的 `<model-response>` 或 `disabled` 发送按钮），导致代码误以为生成已开始，进入 Phase 2 等300s空内容。DOM从未出现新内容（673字符旧内容一直不变）。

### DB (豆包, WEB-only)
从历史数据推算，DB 主要瓶颈在 NOISE_STABLE_SECS=300s 过长。

---

## 瓶颈识别

| 平台 | 瓶颈环节 | 严重程度 | 优化措施 |
|------|---------|---------|---------|
| GM | wait_response 85%超时 | **严重** | stale信号验证+发送按钮检测 |
| DB | NOISE_STABLE_SECS 300s | **高** | 降为180s |
| QW | copy_locate ~21s | **中** | 后续优化选择器策略 |
| QW | input_locate ~10s | **中** | 后续优化 |
| CD | scroll_wait 2.0s | **低** | 降为1.0s |
| 全部 | deadlock_retries 3轮 | **低** | 降为2轮 |

---

## 8项优化措施 (Cycle 6)

| # | 修改 | 文件位置 | 预期效果 |
|---|------|---------|---------|
| 1 | DB NOISE_STABLE_SECS 300→180 | L1180 | DB每次~120s |
| 2 | _MAX_DEADLOCK_RETRIES 3→2 | L1182 | 最差情况少等30-60s |
| 3 | is_generating() GM发送按钮disabled检测 | L1037 | GM生成信号捕获更可靠 |
| 4 | GM/DB Phase1 stale信号验证 | L1128-1155 | 消除GM false positive |
| 5 | GM model-response初始计数 | L969-982 | 配合验证机制 |
| 6 | GM/DB Phase2 deadlock信号验证 | L1268-1286 | 消除二次false positive |
| 7 | copy_locate_start/done MONITOR | L7317-7326, L7689-7697 | 精确测量复制定位耗时 |
| 8 | CD scroll wait 2.0s→1.0s | L9434 | CD每次复制~1s |

---

## 期望效果

| 平台 | Cycle 5基线 | Cycle 6目标 | 改善幅度 |
|------|------------|------------|---------|
| CD | 64s | ~50s | ~22% |
| KM | 70s | ~55s | ~21% |
| QW | 97s | ~80s | ~18% |
| GM | 495s(timeout) | ~60s(正常) | ~88% |
| DB | ~360s(估算) | ~240s(估算) | ~33% |

---

## 后续优化方向

1. QW 选择器优化：`find_copy_buttons()` 大量选择器失败后 fallback 到页面级复制，耗费 ~21s
2. QW input_locate 优化：容器遍历慢，可添加千问专属 CSS 选择器
3. CD 纯文本模式 fallback 路径优化（当前 ~28s 复制）
4. GM 提交后主动验证：检测是否真正触发生成，而非仅依赖 DOM 变化

---

*报告生成时间: 2026-05-04*
*基于: releaseLog/win-log/main_20260503_*.log (24 files)*