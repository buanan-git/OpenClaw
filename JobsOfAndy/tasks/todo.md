# Task Board

> **Last refresh**: 2026-05-17 by cc4qa（激进重写，C86-C89 旧条目归档；以 main HEAD `f3e7e27` 为锚）
> **Protocol 状态**: ⚠️ **STALLED** — token.json 卡在 `dev/test_done cycle=88` (2026-05-09)，comm log 末条 `qa/code_ready cycle=89` (2026-05-14)；之后又有 5+ 个 commit 落地未走 cycle 流程。需 dev 决策是否复活协议或正式暂停。

---

## 🔴 紧急 / 当前进行中

- [ ] **Protocol 复活/暂停决策**（cc4dev 责任）
  - **现象**：C89 之后 5+ commit 落地（LOGIN_REQUIRED 兜底 / GPT 诊断打点 / KM itemTextLen / ABPltf 9223→9230 / GPT done 修复 / cc4dev2 启动器…）均未走 code_ready→test_done 流程
  - **决策项**：
    1. 复活：dev 起 C90+ code_ready 覆盖当前 main HEAD `f3e7e27`，把累积改动归并到一个 cycle 让 qa 全量 UAT 一次回归
    2. 暂停：在本文件记录暂停点，token.json 重置为中性占位，cron 关闭
  - **qa 立场**：阻塞中，等 dev 决策；不会单方改 token / 改 todo 历史 / 跑测试

---

## 📋 待办积压（基于 C89→f3e7e27 之间真实 commit 主题）

- [ ] **KM 长 session R3 退化 — itemTextLen 检测验证回归**（commit 4b837bc）
  - **改动**：libs `aedffe1` — KM done 检测改用 itemTextLen 替代旧信号
  - **预期**：KM wait_response R3 由 32s → 4s
  - **需验证**：QA 全量 UAT 跑 KM × 6 prompt × 3 round，确认 R3 不再退化；basline 对照 C88 KM 6,584ms

- [ ] **GPT done 信号修复回归**（commit a391172 + 后续 ec2b5b1 诊断打点）
  - **改动**：libs GPT done 信号识别修复，加诊断打点辅助后续定位
  - **需验证**：GPT 全量回归 raw pass + 基线对照 C88 GPT 9,648ms；如有退化看打点输出

- [ ] **LOGIN_REQUIRED 上游兜底验证**（commit f3e7e27 — main HEAD）
  - **改动**：libs + MultiLLMSearch 联动 — LOGIN_REQUIRED 上游兜底
  - **需验证**：触发 login 失效场景看是否正确回退而非崩溃；正常路径无副作用

- [ ] **ABPltf 9223→9230 端口迁移联动验证**（commit d9b21d6）
  - **改动**：ABPltf 端口迁移 + UI 菜单折叠 + AI 清空
  - **关联**：lessons 已沉淀"端口冲突 evidence-first"教训（2026-05-17 新增 4 条 netstat+wmic 必跑步骤）
  - **需验证**：ABPltf 与 MLS 共存时端口不冲突；UI 折叠状态符合预期

- [ ] **cc4dev2 第三实例并行验证**（commit 7bd420e + 73ae378）
  - **改动**：cc4dev2 启动器三件套 + dev2.json settings；启动器重写改用 `--settings` 而非 backup/restore
  - **需验证**：三实例（dev / qa / dev2）并行不抢 chrome / cdp 端口；claude_launcher.py F/K/S 防冲突逻辑跑通

---

## 📦 已归档（C86-C89 主线，已被后续 commit 覆盖或自然失效）

> 保留摘要供历史溯源；不再作为 actionable 项

- ~~DB COPY_FAILED 高频复发~~ — C88 后未再单独立项；如再复发需基于 main HEAD 重启 probe，旧 `is_generating` 修复方向（scroller_content textLen）仍有参考价值
- ~~QW+CD 截断（done 信号过早）~~ — C88 全量 UAT 中 raw pass 100%，未独立修；同上
- ~~5 平台长 session 退化~~ — GM 累积刷新已合入；KM itemTextLen 是后续扩展；其它平台未观察到稳定退化
- ~~chrome_data_*_retry/ 清理策略~~ — 低优先级，非协议阻塞项

C86-C89 主线（GM rich-textarea fix → pip 包重构 → syntax fix）已落库，相关条目不再作为待办。

---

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

- **问题**：libs/ 改 pip 包后 `llmchat_final.py:227-235` 留下孤儿 else 块致 SyntaxError，所有平台子进程 exit 1（C89）
  **解法**：删除 9 行死代码（commit e81c5ff）；`_BROWSER_AUTOMATION_LOADED = True` 是无条件赋值，原 else 分支永不可达
  **原因**：commit 884d9a7（pip 包重构）漏删 if 改造前的 else 配对块

- **问题**：ABPltf 与 MLS 抢 9223 端口致启动失败（2026-05-17 教训沉淀）
  **解法**：第一动作 `netstat -ano | findstr :9223` + `wmic process where ProcessId=<PID> get CommandLine` 查端口属主，禁止基于 endpoint ok:true 推断
  **原因**：端点 health check 通过不等于自家进程占用，可能是别家进程恰好占用同端口

---

## 📝 Session 记录

### 2026-05-17（cc4qa 激进重写）
- 删除：C86-C89 旧 🔴/📋 条目（已被 commit 覆盖或自然失效）
- 新增：基于 C89→f3e7e27 之间 5+ commit 重组待办；标记 protocol stalled 等 dev 决策
- 保留：全部 History Knacks + 新增 2 条（pip 重构孤儿 else / ABPltf 端口冲突）

### 2026-05-15（旧）
- 已完成：mode_intent 染色 / log wrapper / probe 升级 / GM 累积刷新 / KB 占位符 fallback（均已落库）

---

## ⛔ qa 不动手区（红线）

按 §8.2 权限边界，以下操作 qa 一律不做：
- 改 libs/ scripts/ test/ 下的 .py 代码
- 删除/创建/修改 cron 任务
- 重写或删除 communication.log 已有内容
- 在 dev 持有 token 时翻 turn 字段
