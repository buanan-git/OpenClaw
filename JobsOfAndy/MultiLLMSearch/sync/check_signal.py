"""
check_signal.py — 令牌状态检测脚本 (v3)

职责：读取 token.json 并输出单行结果，供 AI 判断下一步操作。
纯检测，不执行任何测试、清理、进程管理操作。

输出信号：
  TRIGGER cycle=N            → qa 有新任务，cc4qa AI 启动测试流水线
  TIMEOUT cycle=N elapsed=M  → testing 超时 >30min，含已过秒数
                                cc4qa: 自主判断续期(重置ts)或放弃(test_done)
                                cc4dev: elapsed<2100(35min)不做，>=2100强制test_done
  FORCE_DONE cycle=N         → testing 严重超时 >45min，底线防守强制 test_done
  DONE cycle=N               → dev 有测试结果待查阅，cc4dev AI 通知用户
  SKIP (...)                 → 无待处理事项

自愈模式：python check_signal.py --install-cron
  根据 CLAUDE_ROLE 环境变量，将规范的 cron 定时任务写入 scheduled_tasks.json。
  role=dev→写 dev 任务；role=qa→写 qa 任务；未设置→写两者（手动恢复）。
  已有且 prompt+时效均有效则跳过。

治理约束：本脚本是 v3 架构的核心组件，与 token.json 状态机绑定。
修改须全局交叉验证，至少 2 次用户显式确认方可执行。
"""
import json, os, sys, time
from datetime import datetime

TOKEN_FILE = "D:/OpenClaw/JobsOfAndy/MultiLLMSearch/sync/token.json"
SCHEDULED_TASKS_FILE = "D:/OpenClaw/JobsOfAndy/.claude/scheduled_tasks.json"
TESTING_TIMEOUT_MINUTES = 30       # 第一阈值：TIMEOUT（cc4qa自主/cc4dev兜底）
TESTING_HARD_TIMEOUT_MINUTES = 45  # 第二阈值：FORCE_DONE（底线防守）

# ═══════════════════════════════════════════════
# 规范 cron prompt（版本控制，唯一权威来源）
# ═══════════════════════════════════════════════

CANONICAL_DEV_PROMPT = """运行 python D:/OpenClaw/JobsOfAndy/MultiLLMSearch/sync/check_signal.py 并根据输出信号处理。

【强制前置】每次拿到 token 控制权时，必须先：
  1. 读 coordination_v3.md 确认状态机规则和角色职责
  2. 加载任务清单（TaskCreate/TaskList）
未完成上述两步不得执行任何操作。

【强制读盘】token.json 信息只能从 check_signal.py 输出中的 TOKEN= 行获取，
不得额外使用 Read 工具读取 token.json（Read 工具有文件缓存，读到的是过期内容）。
核对 token 时使用本输出中的 TOKEN 数据即可。

【角色验证】读取环境变量 CLAUDE_ROLE。如果不是 "dev"，立即跳过本轮不做任何操作。
你必须是 cc4dev（开发实例）才处理以下逻辑：

- DONE cycle=N → 执行 §13.2 令牌交接规程：
  [拿到 Token] 读 V3 方案 → 加载任务清单 → 核对 token 状态 → 查阅 communication.log
  [核心工作] 分析 QA 报告 → 决策下一轮方向 → 实施开发（含 code_ready 前 git commit）
  [释放 Token] 检查任务清单 → 重读 V3 查遗漏 → 更新 token 为 code_ready → 追加交接事件到 communication.log

- TIMEOUT cycle=N elapsed=M → 检查 elapsed 秒数：<35min 不做；>=35min 强制 test_done
- FORCE_DONE cycle=N → 强制 test_done
- SKIP → 不做操作
- TRIGGER → 不做操作（qa 会处理）

【cron 管理职责】你是唯一有权创建/删除/修改 cron 的角色。qa 不得操作 cron。"""

CANONICAL_QA_PROMPT = """运行 python D:/OpenClaw/JobsOfAndy/MultiLLMSearch/sync/check_signal.py 并根据输出信号处理。

【强制前置】每次拿到 token 控制权时，必须先：
  1. 读 coordination_v3.md 确认状态机规则和角色职责
  2. 加载任务清单（TaskCreate/TaskList）
未完成上述两步不得执行任何操作。

【强制读盘】token.json 信息只能从 check_signal.py 输出中的 TOKEN= 行获取，
不得额外使用 Read 工具读取 token.json（Read 工具有文件缓存，读到的是过期内容）。
核对 token 时使用本输出中的 TOKEN 数据即可。

【角色验证】读取环境变量 CLAUDE_ROLE。如果不是 "qa"，立即跳过本轮不做任何操作。
你必须是 cc4qa（测试分析实例）才处理以下逻辑：

- TRIGGER cycle=N → 启动完整测试流水线：
  1. 立即锁 token 为 {turn:qa, status:testing}
  2. 读 coordination_v3.md §5.1 按步骤执行：build → smoke test → 全量 UAT → AI 分析
  3. 追加 communication.log（含 §6.3 四模块分析）
  4. 更新 token 为 test_done

- TIMEOUT cycle=N elapsed=M → 自主判断（你最清楚当前测试状态）：
  ├─ 测试正常跑 → 更新 token.ts 为当前时间（续期，计时重新开始）
  └─ 完成无望（即使进程存活）→ 直接设 test_done 并记录放弃原因

- FORCE_DONE cycle=N → 强制 test_done（底线防守）
- DONE cycle=N → 不做操作（dev 会处理）
- SKIP → 不做操作

【禁止】不得删除、创建或修改 cron 定时任务（CronDelete/CronCreate）。cron 由 dev 统一管理。"""

CANONICAL_TASKS = {
    "dev": {"id": "f87c23cc", "cron": "*/5 * * * *", "prompt": CANONICAL_DEV_PROMPT, "recurring": True},
    "qa":  {"id": "9fdb49b3", "cron": "*/5 * * * *", "prompt": CANONICAL_QA_PROMPT,  "recurring": True},
}

DEFAULT_TOKEN = {
    "turn": "dev",
    "status": "working",
    "cycle": 1,
    "ts": datetime.now().isoformat()
}


# ── 自愈核心 ──

def _is_valid_task(task, canonical):
    """校验任务：prompt 匹配 且 创建时间在 7 天内"""
    if task.get("prompt") != canonical["prompt"]:
        return False
    created_ms = task.get("createdAt", 0)
    if (time.time() * 1000 - created_ms) >= 7 * 86400_000:
        return False
    return True


def _make_task_entry(canonical):
    """用规范定义生成完整 task entry"""
    now_ms = int(time.time() * 1000)
    return {
        "id": canonical["id"],
        "cron": canonical["cron"],
        "prompt": canonical["prompt"],
        "createdAt": now_ms,
        "recurring": canonical["recurring"],
        "createdBySessionId": "install_cron_self_healing",
        "createdByPid": os.getpid(),
        "createdByProcStart": str(time.time()),
        "lastFiredAt": now_ms,
    }


def install_cron():
    """自愈入口：根据 CLAUDE_ROLE 安装对应的规范 cron 任务"""
    role = os.environ.get("CLAUDE_ROLE", "").strip().lower()
    roles = ["dev", "qa"] if role not in ("dev", "qa") else [role]

    existing_tasks = []
    if os.path.exists(SCHEDULED_TASKS_FILE):
        try:
            with open(SCHEDULED_TASKS_FILE, 'r', encoding='utf-8') as f:
                existing_tasks = json.load(f).get("tasks", [])
        except (json.JSONDecodeError, UnicodeDecodeError):
            existing_tasks = []

    changed = False
    for r in roles:
        canon = CANONICAL_TASKS[r]
        cur = next((t for t in existing_tasks if t.get("id") == canon["id"]), None)
        if cur and _is_valid_task(cur, canon):
            print(f"CRON_INSTALL {r}: SKIP (valid)")
            continue
        # 移除旧条目、写入新条目
        existing_tasks = [t for t in existing_tasks if t.get("id") != canon["id"]]
        existing_tasks.append(_make_task_entry(canon))
        changed = True
        print(f"CRON_INSTALL {r}: INSTALLED")

    if changed:
        with open(SCHEDULED_TASKS_FILE, 'w', encoding='utf-8') as f:
            json.dump({"tasks": existing_tasks}, f, indent=2, ensure_ascii=False)


# ── 主逻辑 ──

if __name__ == "__main__":
    # 自愈模式
    if len(sys.argv) > 1 and sys.argv[1] == "--install-cron":
        install_cron()
        sys.exit(0)

    # 正常检测模式
    if not os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE, 'w') as f:
            json.dump(DEFAULT_TOKEN, f, indent=2)
        print("SKIP (initialized)")
        exit(0)

    with open(TOKEN_FILE, 'r') as f:
        token = json.load(f)

    turn = token.get("turn", "dev")
    status = token.get("status", "working")
    cycle = token.get("cycle", 1)

    # 输出 token 原文（AI 直接读此输出，无需再 Read token.json 避免缓存）
    token_raw = json.dumps(token, ensure_ascii=False)

    # ── 状态判定 ──
    if turn == "qa" and status == "code_ready":
        print(f"TRIGGER cycle={cycle}")
        print(f"TOKEN={token_raw}")
    elif turn == "qa" and status == "testing":
        ts_str = token.get("ts", "")
        if ts_str:
            try:
                elapsed = (datetime.now() - datetime.fromisoformat(ts_str)).total_seconds()
                if elapsed > TESTING_HARD_TIMEOUT_MINUTES * 60:
                    print(f"FORCE_DONE cycle={cycle}")
                    print(f"TOKEN={token_raw}")
                    exit(0)
                if elapsed > TESTING_TIMEOUT_MINUTES * 60:
                    print(f"TIMEOUT cycle={cycle} elapsed={int(elapsed)}")
                    print(f"TOKEN={token_raw}")
                    exit(0)
            except Exception:
                pass
        print(f"SKIP (testing cycle={cycle})")
        print(f"TOKEN={token_raw}")
    elif turn == "dev" and status == "test_done":
        print(f"DONE cycle={cycle}")
        print(f"TOKEN={token_raw}")
    else:
        print(f"SKIP ({turn}/{status} cycle={cycle})")
        print(f"TOKEN={token_raw}")