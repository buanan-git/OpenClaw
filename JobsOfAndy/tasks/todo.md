# Task Board

> **Last refresh**: 2026-05-17 by cc4qa（激进重写，C86-C89 旧条目归档；以 main HEAD `f3e7e27` 为锚）
> **Protocol 状态**: ⚠️ **STALLED** — token.json 卡在 `dev/test_done cycle=88` (2026-05-09)，comm log 末条 `qa/code_ready cycle=89` (2026-05-14)；之后又有 5+ 个 commit 落地未走 cycle 流程。需 dev 决策是否复活协议或正式暂停。

---

## 🔴 紧急 / 当前进行中

- [ ] **ABPltf 监控告警自动化运维体系**（2026-05-17 起，v0.2 决策已锁定 2026-05-18）
  - **设计稿**：`ABPltf/docs/monitoring-design.md`（v0.2 + 2026-05-18 方案 A 落地补丁）
  - **来源**：基于 `docs/软件平台运维监控最佳实践 - 完整维度与指标体系.md` + `docs/面向99.999% SLA的软件平台运维监控最佳实践.md` + 业界最佳实践（Google SRE / Prometheus / Datadog / PagerDuty）
  - **范围**：MVP — daemon + scheduler + SLO(99.9%) + 告警分级路由 + 收敛
  - **3 通道**：Web 面板 + 如流 webhook + KM 日报（邮件本期忽略，oncall 暂无）
  - **部署形态（A 方案）**：嵌入 `k8s_ops_web.py` Flask 进程；CLI daemon 保留作为无人值守备用；详见 design doc §2
  - **进度**：
    - ✅ M1（基础设施）— `storage.py / scheduler.py / daemon.py` + 4 yaml 模板，daemon 30min 稳定
    - ✅ M2（采集器）— `collector.py` 11 类 extractor + `self_monitor.py` 4 心跳 + `query.py` + 解析单测全过
    - 🔄 **A 方案进行中**：
      - ✅ A.1 `monitoring/runtime.py`（嵌入式 runtime，AsyncIOScheduler 跑独立线程，is_busy 让位 CLI）
      - ✅ A.2 Flask 路由 4 个：`/api/monitoring/{start,stop,status,metrics}`
      - ✅ A.3 `/monitoring` 独立监控页（控制卡 + 严重度 pill + Top metrics + 5s 自刷）
      - ✅ A.4 端到端联调 + 假数据规避（_connected 判定 + 整轮丢弃）+ 日志落盘
    - ✅ M3 — SLO + Evaluator（2026-05-18）
      - `slo.py` loader + dataclass（threshold 主，ratio/probe 占位）
      - `slo.yaml` 7 条真实 SLO（cpu/disk/inode/pod_abnormal/oomkilled/es/cert）
      - `evaluator.py` 周期 30s 任务（游标增量写 sli_events）+ multi-window burn rate
      - `tests/test_evaluator.py` 11 个测试全通过
      - runtime 已挂入 evaluator job
    - ✅ M4 — 告警收敛 + 通知（2026-05-18）
      - `alerting/{types,raise_,inhibitor,grouper,deduper,router,engine}.py` 全链路
      - 通知器：`web_panel`（写表）+ `ruliu_webhook`（dry-run+token bucket）+ `km_daily`（buffer+flush）
      - 流水线：raise → inhibit → group → dedup(5min/1h/24h) → route → notify
      - `tests/test_alerting.py` 14 个测试全通过
      - runtime 已挂入 alert job（60s）+ km_daily 早 9 点 flush cron
    - ✅ M5 — 自愈 + 自监控（2026-05-18）
      - `self_heal/{audit,triggers}.py` + 重写 `self_heal.yaml`（action 名对齐 FixRunner）
      - 安全：cooldown / max_attempts_per_hour / require_human_ack / dry_run（4 层闸门）
      - 双写审计：self_heal_audit 表 + jsonl
      - deadman switch：`self_monitor.evaluate_deadman` + `raise_.alerts_from_self_monitor`(P0)
      - engine 集成 self_heal hook；runtime 注入 RemoteExecutor + FixRunner
      - `tests/test_self_heal.py` 13 个测试全过
    - ✅ M6 — Web 面板 + 卫生指标 + KM 周报（2026-05-18）
      - `hygiene.py` collect_window/render_weekly/publish_weekly + alert_lifecycle 维护（deduper 钩子）
      - `alerting/silences.py` CRUD + match + apply（labels/rule_id/severity 等值匹配）
      - engine 流水线插入 silences.apply（inhibit→silence→group→dedup）
      - Web 路由：`/api/alerts` `/api/alerts/<fp>/false_positive` `/api/slo` `/api/silences[/<id>]` `/api/hygiene` `/api/hygiene/publish`
      - `/monitoring` 页面：活跃告警表（静默/标误报按钮）+ SLO 表（target/good_ratio/burn rate）+ 静默列表 + 卫生概要 + 周报预览
      - runtime 接入 `hygiene.weekly` cron（周一 9:05，dry_run）
      - `tests/test_hygiene.py` 16 个测试全过；累计 57 测试全过
  - **断点恢复**：读 `ABPltf/docs/monitoring-design.md` §10 + 本条目；已写代码 `monitoring/{storage,scheduler,daemon,collector,self_monitor,query,runtime,slo,evaluator,hygiene}.py` + `monitoring/alerting/{*,silences}.py` + `monitoring/self_heal/*.py` + `monitoring/config/{slo,routes,inhibit,self_heal}.yaml` + `monitoring/tests/test_{collector_parser,evaluator,alerting,self_heal,hygiene}.py`（57 测试全过）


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
