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

治理约束：本脚本是 v3 架构的核心组件，与 token.json 状态机绑定。
修改须全局交叉验证，至少 2 次用户显式确认方可执行。
"""
import json, os
from datetime import datetime

TOKEN_FILE = "D:/OpenClaw/JobsOfAndy/.claude/sync/token.json"
TESTING_TIMEOUT_MINUTES = 30       # 第一阈值：TIMEOUT（cc4qa自主/cc4dev兜底）
TESTING_HARD_TIMEOUT_MINUTES = 45  # 第二阈值：FORCE_DONE（底线防守）

DEFAULT_TOKEN = {
    "turn": "dev",
    "status": "working",
    "cycle": 1,
    "ts": datetime.now().isoformat()
}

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

# ── 状态判定 ──
if turn == "qa" and status == "code_ready":
    print(f"TRIGGER cycle={cycle}")
elif turn == "qa" and status == "testing":
    # 检查是否超时
    ts_str = token.get("ts", "")
    if ts_str:
        try:
            elapsed = (datetime.now() - datetime.fromisoformat(ts_str)).total_seconds()
            if elapsed > TESTING_HARD_TIMEOUT_MINUTES * 60:
                print(f"FORCE_DONE cycle={cycle}")
                exit(0)
            if elapsed > TESTING_TIMEOUT_MINUTES * 60:
                print(f"TIMEOUT cycle={cycle} elapsed={int(elapsed)}")
                exit(0)
        except Exception:
            pass
    print(f"SKIP (testing cycle={cycle})")
elif turn == "dev" and status == "test_done":
    print(f"DONE cycle={cycle}")
else:
    # dev working 或 qa idle — 无任务
    print(f"SKIP ({turn}/{status} cycle={cycle})")