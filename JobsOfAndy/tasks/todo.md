# Task Board

## 🔴 紧急 / 当前进行中

- [ ] **DB COPY_FAILED 高频复发 + 双 chrome 派生**（2026-05-15）
  - **死证据 v2（2026-05-15 20:51 自动 driver+probe，3 轮全 success 758/769/711B 未复现失败，但 probe 揭示根因）**：
    - handler `is_generating()` line 1148-1170 给 DB 用的 7 个候选信号（`[class*="stop/abort/cancel"]`、aria-busy、data-is-streaming、stop-button aria/text、send_btn_disabled）**全程 0 命中** → DB 的"生成中"判定全程返回 False
    - 真正可用 done 信号 = `[class*="v_list_scroller"] .scroller_content` 末项 `innerText` 长度增长（实测 1280→3614 单调增长，末段连续 7 帧稳定 = done）
    - `copy_candidates=0` 跨容器扫"复制"/"copy" 字面 aria 也找不到 → 复制按钮可能用 SVG/语义化属性
  - **下一步（修复但需复现态验证）**：
    1. 改 `is_generating()` DB 分支为基于 `scroller_content` 末项 text len 增长检测
    2. 改 `[COPY_FAILED]` 复制按钮定位逻辑（line 8326）—— 用 aria-describedby tooltip 或 SVG 路径而非"复制"字面文本
    3. 必须在能复现 COPY_FAILED 的环境下验证（本轮 3/3 成功未复现）
  - **关联**：双 chrome 是派生现象，DB 自身解决后自动消失

## 📋 待办积压

- [ ] **QW 截断 + CD 截断**（2026-05-15 死证据）
  - **现象**：QW 落盘 2012B 停在 "Ma" 中段；CD 落盘 296B 只有"一句话总结"段，正文未来
  - **根因推断**：done 信号过早判稳 → 剪贴板抓到生成中快照（命中 lessons "正向 done 信号优先于反向 idle 信号"铁律）
  - **方案**：probe 抓 QW/CD 完整生成时间线，重新定义 done 锚点（copy 按钮数 ≥2 / textLen 连续 N 秒稳定 / thumbs-up 出现 等组合）
  - **依赖**：复用 DB probe + driver 模板（已有 `db_repro_driver.py`），改 platforms=["QW"] / ["CD"]

- [x] **GM 长会话 session 累积导致 wait_response 超时**（2026-05-15 修复并验证）
  - 已在 `libs/src/libs/llmchat_final.py` + `libs/tokenless/llmchat_final.py` 7372 行附近加 `gemini.google.com` 分支：累积 `model-response.length >= 8` 强制 reload；写入 `###MONITOR### action=refresh_gm_accum` 监控埋点便于跟踪命中率
  - **回归 10 轮已验证**（2026-05-15 22:43-23:01）：GM 10/10 成功，P95=32s（修复前 250s 走满超时）；日志确认 Round 8/9 命中"GM 累积 ≥8 条强制刷新"分支

- [ ] **5 平台长 session 退化**（前 session 10 轮回归发现，本次回归未复现）
  - **现象（前次）**：DB / QW / GPT / GM / CD 在 round 8-10 集体掉成功率（OpenClipboard WinError、submit_failed、response_not_stable）
  - **本次 10 轮回归（2026-05-15 22:43-23:01）**：5 平台 web round 8-10 全部 ≥9/10 成功；GPT 1 次 response_not_stable 但与 round 关联弱；其它 4 平台 10/10
  - **结论**：可能仅 GM 累积刷新已捎带缓解（同 chrome session 复用模式触发同源退化）；推广方案暂不必要，留作压测发现新退化时复用
  - **保留**：clipboard 重试退避仍可独立加，作为基础设施改进

- [x] **KB 知识库 `{your_repository_guid}` 占位符报错**（2026-05-15 修复，方案 A）
  - 已在 `libs/src/libs/browser/kb_publisher.py` + `libs/browser/kb_publisher.py` 两处占位符判断（line 169/871）前加 `if isinstance(v,str) and v.startswith("{"): v=None`
  - 占位符现在视同未配置 → 走 query_user_info fallback 拉个人知识库 GUID
  - 注意：`release_repository_guid` 无 fallback 路径（todo 注：必须用户填真实 GUID），暂未触及

- [ ] **chrome_data_*_retry/ 无清理策略**（低优先级）
  - **现象**：长跑堆垃圾目录
  - **方案**：长 idle 后或启动时清理；不紧急

## ✅ 已完成

- [x] **CDP 端口父侧预分配**（前 session）— `scripts/multi_search.py` 加 `_acquire_cdp_port()`，解决 DS/CD 同抢 9286 的 TOCTOU 竞态
- [x] **launch_new 失败清理 process tree kill**（前 session）— `libs/*/browser/browser_automation.py` 用 taskkill /F /T + 清 SingletonLock
- [x] **main.py 日志落盘 wrapper**（2026-05-15）— `scripts/run_with_log.py` + `start_with_log.bat`
- [x] **mode_intent 染色（API/Web/fallback 视觉区分）**（2026-05-15，待肉眼验证）
  - 字段约定：`mode` ∈ {api, web} 实际协议；`mode_intent` ∈ {api, web, None} 用户意图
  - 染色：mode=api → 绿；mode=web && intent=web → 绿（主动）；mode=web && (intent=api / None web-only) → 蓝
  - 改动：`scripts/multi_search.py` + `main.py` 前端 computeBadgeStyle()
- [x] **probe_db_copy_timeline.py 选择器同步 + 候选 generating 信号扩展**（2026-05-15）
  - 增加 7 个候选 generating 信号（aria/cls stop、btn 文字、aria-busy、data-is-streaming、typing/streaming class、send_btn_disabled）
  - 新增 `db_scroller_text_len` / `db_last_item_text_len` 字段对齐 handler 实际文本提取路径
  - `analyze_db_timeline.py` 配套抽取 done 翻转点 + post-done watch 序列
- [x] **GM 长会话累积刷新策略**（2026-05-15）
- [x] **KB 占位符 fallback**（2026-05-15）

## 🧠 History Knacks（已解决问题，禁止重复解决）

<!-- 格式：问题描述 → 解法 → 原因 -->

- **问题**：Hybrid 静默 fallback 用户感知不到（选了 API 但实际开了 chrome）
  **解法**：mode + mode_intent 双字段；前端按 (mode, mode_intent) 染色 done/error badge
  **原因**：原代码只在 fallback 路径加 `mode=web`，前端兜底把 hybrid 当 api 染色

- **问题**：DS/CD 并发 spawn 偶发同抢 9286 端口
  **解法**：父侧 asyncio.Lock 串行分配 + `_ASSIGNED_PORTS` 登记 + 子进程 `LLMCHAT_CDP_PORT` 接收
  **原因**：原 `get_available_port` 子进程独立调用存在 TOCTOU 竞态

- **问题**：launch_new 失败时 chrome 子进程残留 → SingletonLock 残留 → 下次启动 exit 21
  **解法**：用 `taskkill /F /T /PID` 清整个进程树 + 显式删 SingletonLock/Cookie/Socket/lockfile
  **原因**：`Popen.terminate()` 不连带子进程

- **问题**：DB 用基于 stop 按钮 / aria-busy / data-is-streaming 的 generating 检测全部失效（2026-05-15 probe 死证据 1294+123 帧零命中）
  **解法**：DB done 检测必须用 `[class*="v_list_scroller"] .scroller_content` 末项 innerText 长度连续 N 秒稳定（积极证据，命中"正向 done 信号"铁律）
  **原因**：豆包前端用虚拟列表 + Tailwind 混淆类名，不出现传统 SPA 的 stop button 等反向 idle 信号

- **问题**：config.json 中 `{your_repository_guid}` 占位符触发 KB 创建失败
  **解法**：`if isinstance(v,str) and v.startswith("{"): v=None` 视同未配置，走 query_user_info fallback
  **原因**：原 `if not v` 对非空字符串占位符返回 truthy，直接拿占位符调 query_repo 报 NEED_MANUAL_TOKEN

---

## 📝 Session 记录

### 2026-05-15
- 完成了：mode_intent 染色 / log wrapper / 待办盘点 / probe 升级 / GM 累积刷新 / KB 占位符 fallback
- 遗留问题：DB COPY_FAILED 修复需复现态 / QW+CD probe 待跑 / 5 平台长 session 推广待 GM 回归绿 / release_repository_guid 必填决策
- 新增教训：见 lessons/（如有更新） + History Knacks 新增 2 条