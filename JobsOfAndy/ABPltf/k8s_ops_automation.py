#!/usr/bin/env python3
"""K8s 单节点集群运维自动化工具

基于 运维方案与Debug手册_20260508.md 实现:
  - 自动监控检查（日常/全量）
  - 日志采集与分析（匹配已知错误签名）
  - 问题定位与诊断引导
  - 一键修复（DRY-RUN 保护）

依赖: cdp_relay_client.py (CDP Relay SSH 远程执行)
目标服务器: gzbh-intel023.gzbh.baidu.com (10.36.250.28)

用法:
  python k8s_ops_automation.py --check              # 快速健康检查（日常巡检）
  python k8s_ops_automation.py --full-check         # 全量检查（周巡检）
  python k8s_ops_automation.py --analyze            # 深度分析异常 Pod
  python k8s_ops_automation.py --debug              # 交互式 Debug 引导
  python k8s_ops_automation.py --fix memory         # 修复 memory-service (DRY RUN)
  python k8s_ops_automation.py --fix memory --apply # 实际执行修复
  python k8s_ops_automation.py --fix agi            # 绕过 AGI Worker 授权检查
  python k8s_ops_automation.py --fix cleanup        # 清理旧 Job/Error Pod
  python k8s_ops_automation.py --report             # 生成完整运维报告
"""

import asyncio, json, sys, os, time, re, textwrap, traceback
from datetime import datetime
from typing import Optional

# ── AI 诊断模块（可选，未配置时降级为规则匹配）─────────────────────────────
_AI_AVAILABLE = False
_ai = None
try:
    import ai_client as _ai
    _AI_AVAILABLE = _ai.get_client().available
except ImportError:
    pass  # ai_client.py 不在同目录，AI 功能禁用

# Windows 控制台默认 GBK，强制切换 stdout/stderr 为 UTF-8（Python 3.7+）
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# ──────────────────────────────────────────────
# 配置
# ──────────────────────────────────────────────
SSH_HOST = os.environ.get("SSH_HOST", "gzbh-intel023.gzbh")
SSH_USER = os.environ.get("SSH_USER", "root")
ROOT_PASSWORD_FILE = os.environ.get("ROOT_PASSWORD_FILE", "root_password.txt")

# 已知错误签名数据库（来自实际分析报告）
KNOWN_ERROR_SIGNATURES = [
    {
        "id": "EASYPACK_AUTH_FAIL",
        "name": "Easypack 授权检查失败",
        "severity": "P0",
        "pattern": r"easypack|授权.*失|503\s*Expired|ep授权检查失败",
        "match_pods": ["agi-dev-platform-"],
        "description": "Worker 启动时 Easypack 授权检查返回 503 Expired，进程退出",
        "fix_action": "agi",
        "fix_desc": "注入 EASYPACK_SKIP_AUTH=true 环境变量绕过授权检查",
    },
    {
        "id": "ES_ALIAS_CONFLICT",
        "name": "ES 别名冲突 (ab_messages)",
        "severity": "P0",
        "pattern": r"Invalid alias name.*ab_messages|an index exists with the same name as the alias|nil pointer dereference.*elasticsearch",
        "match_pods": ["memory-service"],
        "description": "ES 中已存在同名索引 ab_messages，别名创建失败 → nil pointer panic",
        "fix_action": "memory",
        "fix_desc": "删除 ES 中冲突的 ab_messages 索引 + 重启 memory-service",
    },
    {
        "id": "REDIS_SENTINEL_TIMEOUT",
        "name": "Redis Sentinel 超时",
        "severity": "P2",
        "pattern": r"No nodes replied within time constraint|Liveness probe failed",
        "match_pods": ["workflow-worker"],
        "description": "Liveness probe 探测 Redis 超时，容器被 K8s 重启",
        "fix_action": None,
        "fix_desc": "调整 liveness probe 参数（timeoutSeconds=10, failureThreshold=5）",
    },
    {
        "id": "CRONJOB_CLOCK_SKEW",
        "name": "CronJob 时钟偏移",
        "severity": "P3",
        "pattern": r"too many missed start time|Cannot determine if job needs to be started",
        "match_pods": ["easydata-mariana-ct-scheduler"],
        "description": "CronJob 错过了 100+ 次预定执行时间，可能因节点负载或 NTP 异常",
        "fix_action": None,
        "fix_desc": "检查 NTP 同步状态，调整 startingDeadlineSeconds=300",
    },
    {
        "id": "GPU_DEVICE_PLUGIN_RESTART",
        "name": "nvidia-device-plugin 频繁重启",
        "severity": "P1",
        "pattern": r"NVML|nvidia\.com/gpu",
        "match_pods": ["nvidia-device-plugin"],
        "description": "GPU 插件已重启 15,000+ 次，启动日志正常，崩溃在运行时",
        "fix_action": None,
        "fix_desc": "排查 GPU 硬件（温度/ECC/电源），检查 dmesg 驱动错误",
    },
    {
        "id": "HPA_METRICS_MISSING",
        "name": "HPA metrics-server 缺失",
        "severity": "P3",
        "pattern": r"unable to get metrics for resource cpu|metrics\.k8s\.io.*not found",
        "match_pods": [],
        "description": "metrics-server 未部署，HPA 无法获取 CPU/内存指标",
        "fix_action": None,
        "fix_desc": "部署 metrics-server 并添加 --kubelet-insecure-tls 参数",
    },
]

# 颜色常量
class C:
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    CYAN = '\033[96m'
    BOLD = '\033[1m'
    DIM = '\033[2m'
    END = '\033[0m'

def color(level: str, text: str) -> str:
    m = {"ok": C.GREEN, "warn": C.YELLOW, "err": C.RED, "info": C.CYAN, "bold": C.BOLD, "dim": C.DIM}
    return f"{m.get(level, '')}{text}{C.END}"

def _safe_input(prompt: str, default: str = "0") -> str:
    """安全读取用户输入。
    非交互模式（Web UI 子进程、stdin 非 tty）时自动返回默认值，避免 EOFError。"""
    if not sys.stdin.isatty():
        print(f"{prompt}{color('dim', f'[非交互模式，自动选择: {default}]')}")
        return default
    try:
        return input(prompt).strip()
    except EOFError:
        print(color('dim', f'[EOF，自动选择: {default}]'))
        return default

def sev_color(severity: str) -> str:
    if severity == "P0": return color("err", "🔴 P0")
    if severity == "P1": return color("err", "🔴 P1")
    if severity == "P2": return color("warn", "🟡 P2")
    if severity == "P3": return color("warn", "🟠 P3")
    return severity


# ──────────────────────────────────────────────
# 远程执行器 — 通过 CDP Relay 执行命令
# ──────────────────────────────────────────────
class RemoteExecutor:
    """通过 CDP Relay 在目标服务器上执行命令"""

    def __init__(self, host: str = SSH_HOST, username: str = SSH_USER):
        self.host = host
        self.username = username
        self._password = self._resolve_password()
        self._client = None
        self._connected = False

    def _resolve_password(self) -> Optional[str]:
        pwd = os.environ.get("ROOT_PASSWORD")
        if pwd:
            return pwd
        if os.path.exists(ROOT_PASSWORD_FILE):
            with open(ROOT_PASSWORD_FILE) as f:
                return f.read().strip()
        return None

    async def _ensure_connected(self) -> bool:
        if self._connected:
            return True
        import io, contextlib
        try:
            from cdp_relay_client import CdpRelayClient, CDPError
            self._client = CdpRelayClient()
            # 抑制 cdp_relay_client 内部的 verbose print（连接过程信息），
            # 仅在失败时才将捕获的日志回显给用户。
            _buf = io.StringIO()
            with contextlib.redirect_stdout(_buf):
                await self._client.__aenter__()
                page_ready = await self._client.check_page_ready()
            if not page_ready:
                sys.stdout.write(_buf.getvalue())  # 回显调试日志
                print(f"\n{color('err', '❌ CDP 页面未就绪。请确保:')}")
                print(f"   1. Chrome 已打开远程调试端口 (localhost:9222)")
                print(f"   2. WebRelay 页面已打开 (webrelay.weiyun.baidu.com)")
                print(f"   3. 已完成登录 + relay 密码认证")
                print(f"   4. 在 WebRelay 页面右下方点击「连接」按钮建立隧道\n")
                return False
            _buf2 = io.StringIO()
            with contextlib.redirect_stdout(_buf2):
                await self._client.create_terminal()
                ok = await self._client.ssh(
                    host=self.host, username=self.username, password=self._password
                )
            if ok:
                self._connected = True
                return True
            sys.stdout.write(_buf2.getvalue())  # 回显调试日志
            print(f"{color('err', '❌ SSH 登录失败')}")
            return False
        except ImportError:
            print(f"{color('err', '❌ cdp_relay_client.py 未找到，请确保该文件在同目录下')}")
            return False
        except Exception as e:
            print(f"{color('err', f'❌ 连接失败: {e}')}")
            return False

    async def exec(self, command: str, timeout: float = 30) -> str:
        """执行远程命令，返回输出"""
        if not await self._ensure_connected():
            return ""
        try:
            result = await self._client.exec_command(command, timeout=timeout)
            return result
        except Exception as e:
            err_msg = str(e)
            print(f"{color('err', f'❌ 连接失败: {err_msg}')}")
            # 连接级错误：重置状态，下次命令会自动重连
            _conn_keywords = ("closed connection", "connection reset", "broken pipe",
                              "eof", "timeout", "not connected", "remote end")
            if any(kw in err_msg.lower() for kw in _conn_keywords):
                self._connected = False
                self._client = None
            return ""

    async def close(self):
        if self._client:
            try:
                await self._client.__aexit__(None, None, None)
            except Exception:
                pass
            self._client = None
            self._connected = False

    async def multi_exec(self, commands: list) -> dict:
        """批量执行多个命令，返回 {label: output}"""
        results = {}
        for item in commands:
            label = item[0]
            cmd = item[1]
            timeout = item[2] if len(item) > 2 else 30
            print(f"  {color('info', '⏳')} {label}...", end="", flush=True)
            out = await self.exec(cmd, timeout=timeout)
            results[label] = out
            sz = len(out)
            print(f" {color('dim', f'({sz} bytes)')}")
        return results


# ──────────────────────────────────────────────
# 健康检查引擎
# ──────────────────────────────────────────────
class HealthChecker:
    """执行监控检查项，输出健康状态"""

    def __init__(self, executor: RemoteExecutor):
        self._executor = executor
        self.findings = []

    def _add(self, severity: str, check: str, status: str, detail: str = ""):
        self.findings.append({
            "severity": severity, "check": check,
            "status": status, "detail": detail[:300],
        })

    async def _find_es_pod(self, namespace: str = "default") -> str:
        """尝试多种 label selector 定位 ES Pod，返回 pod name 或空字符串"""
        selectors = [
            "app=elasticsearch-7",
            "app=elasticsearch",
            "app.kubernetes.io/name=elasticsearch",
            "component=elasticsearch",
        ]
        for sel in selectors:
            pod = await self._executor.exec(
                f"kubectl get pods -n {namespace} -l {sel} "
                "-o jsonpath='{.items[0].metadata.name}' 2>/dev/null"
            )
            pod = pod.strip()
            if pod:
                return pod
        # 最后兜底：按 pod 名称模糊匹配
        out = await self._executor.exec(
            f"kubectl get pods -n {namespace} --no-headers 2>/dev/null "
            "| awk '{print $1}' | grep -i elastic | head -1"
        )
        return out.strip()

    async def check_node(self):
        print(f"\n{color('bold', '■ 节点状态')}")
        out = await self._executor.exec("kubectl get nodes -o wide")
        if "Ready" in out and "NotReady" not in out:
            self._add("ok", "节点状态", "正常")
            print(f"  {color('ok', '✓')} 节点 Ready")
            for line in out.strip().split('\n'):
                print(f"    {line}")
        else:
            self._add("err", "节点状态", "异常")
            print(f"  {color('err', '✗')} 节点异常")
            print(f"    {out.strip()[:200]}")

        out = await self._executor.exec("uptime")
        m = re.search(r'load average: ([\d.]+)', out)
        if m:
            load = float(m.group(1))
            status = "正常" if load < 64 else "过高"
            sev = "ok" if load < 64 else "warn"
            self._add(sev, "CPU 负载 (15min)", f"{load:.1f}/96", status)
            icon = color("ok", "✓") if sev == "ok" else color("warn", "⚠")
            print(f"  {icon} CPU 负载: {load:.1f}/96 核")

        out = await self._executor.exec("free -h | grep Mem")
        parts = out.strip().split()
        if len(parts) >= 3:
            pct = parts[2] if len(parts) > 2 else "?"
            print(f"  {color('ok', '✓')} 内存已用: {pct}")
            self._add("ok", "内存使用", "正常", pct)

        out = await self._executor.exec("kubectl get pods -A --no-headers | wc -l")
        print(f"  {color('info', 'ℹ')} Pod 总数: {out.strip()}")

    async def check_abnormal_pods(self):
        print(f"\n{color('bold', '■ 异常 Pod 检查')}")
        out = await self._executor.exec(
            "kubectl get pods -A | grep -E 'CrashLoopBackOff|Error|ImagePullBackOff|Init:Error'"
        )
        lines = [l for l in out.strip().split('\n') if l.strip()]
        if lines:
            self._add("err", "异常 Pod (CrashLoop/Error)", f"{len(lines)} 个")
            print(f"  {color('err', f'✗ {len(lines)} 个异常')}")
            for line in lines[:10]:
                print(f"    {line}")
        else:
            self._add("ok", "异常 Pod", "无")
            print(f"  {color('ok', '✓')} 无异常 Pod")

        out = await self._executor.exec(
            "kubectl get pods -A --field-selector status.phase=Pending --no-headers"
        )
        pending = [l for l in out.strip().split('\n') if l.strip()]
        if pending:
            self._add("warn", "Pending Pod", f"{len(pending)} 个")
            print(f"  {color('warn', f'⚠ {len(pending)} 个 Pending')}")
            for line in pending[:5]:
                print(f"    {line}")
        else:
            print(f"  {color('ok', '✓')} 无 Pending Pod")

    async def check_restarts(self):
        print(f"\n{color('bold', '■ 容器重启次数 TOP')}")
        out = await self._executor.exec(
            "kubectl get pods -A -o go-template="
            "'{{range .items}}{{.metadata.namespace}}/{{.metadata.name}} "
            "{{range .status.containerStatuses}}{{.restartCount}}{{\" \"}}{{- end}}{{\"\\n\"}}{{end}}' "
            "| sort -k2 -rn | head -10"
        )
        lines = [l for l in out.strip().split('\n') if l.strip()]
        if lines:
            high_lines = []
            for line in lines:
                parts = line.strip().split()
                if len(parts) >= 2:
                    try:
                        # parts[1:] 为各容器重启次数，取最大值
                        count = max(int(x) for x in parts[1:] if x.isdigit())
                        if count > 100:
                            sev = "err" if count > 1000 else "warn"
                            self._add(sev, f"重启过多: {parts[0]}", f"{count} 次")
                            icon = color("err", "✗") if count > 1000 else color("warn", "⚠")
                            high_lines.append(f"  {icon} {parts[0]}: {count} 次")
                    except ValueError:
                        pass
            if high_lines:
                for hl in high_lines:
                    print(hl)
            else:
                print(f"  {color('ok', '✓')} 无异常重启")
        else:
            print(f"  {color('ok', '✓')} 无异常重启")

    async def check_disk(self):
        print(f"\n{color('bold', '■ 磁盘使用率')}")
        mounts = [
            ("/", 80, "根分区"),
            ("/data", 85, "数据分区"),
            ("/glusterfs-sys-data", 85, "GlusterFS 存储"),
            ("/mount-bml-sys-data", 85, "BML 存储"),
        ]
        for mp, threshold, label in mounts:
            out = await self._executor.exec(f"df -h {mp} 2>/dev/null | tail -1")
            parts = out.strip().split()
            if len(parts) >= 5:
                pct_str = parts[4].rstrip('%')
                try:
                    pct = int(pct_str)
                    if pct >= threshold:
                        self._add("err", f"磁盘 {label} ({mp})", f"{pct}%")
                        print(f"  {color('err', f'✗ {label} ({mp}): {parts[2]} 已用 {parts[4]}')}")
                    elif pct >= threshold * 0.9:
                        self._add("warn", f"磁盘 {label} ({mp})", f"{pct}%")
                        print(f"  {color('warn', f'⚠ {label} ({mp}): {parts[2]} 已用 {parts[4]}')}")
                    else:
                        self._add("ok", f"磁盘 {label} ({mp})", f"{pct}%")
                        print(f"  {color('ok', f'✓ {label} ({mp}): {parts[2]} 已用 {parts[4]}')}")
                except ValueError:
                    print(f"    {mp}: {out.strip()[:80]}")

    async def check_swap(self):
        """Swap 使用检查：Swap 使用非零即告警（说明内存有压力）"""
        print(f"\n{color('bold', '■ Swap 使用情况')}")
        out = await self._executor.exec("free -h | grep -i swap")
        parts = out.strip().split()
        if len(parts) >= 3:
            used = parts[2]
            if used in ("0", "0B", "0Ki", "0Mi"):
                print(f"  {color('ok', '✓')} Swap 使用: 0 (正常)")
                self._add("ok", "Swap", "未使用")
            else:
                total = parts[1]
                print(f"  {color('warn', '⚠')} Swap 已使用 {used} / {total}（内存存在压力）")
                self._add("warn", "Swap", f"已用 {used}/{total}")
        else:
            print(f"  {color('dim', '—')} 无法获取 Swap 信息")

    async def check_inode(self):
        """Inode 使用检查：防止 Inode 耗尽导致无法创建文件"""
        print(f"\n{color('bold', '■ Inode 使用率')}")
        out = await self._executor.exec(
            "df -i --output=target,ipcent 2>/dev/null | grep -vE 'tmpfs|devtmpfs|overlay|shm|udev|IUse%' | head -8"
        )
        any_high = False
        for line in out.strip().split('\n'):
            if not line.strip():
                continue
            parts = line.strip().split()
            if len(parts) < 2:
                continue
            mp, pct_str = parts[0], parts[1].rstrip('%')
            try:
                pct = int(pct_str)
                if pct >= 85:
                    print(f"  {color('err', '✗')} {mp}: {pct}% (P0: Inode 严重不足)")
                    self._add("err", f"Inode {mp}", f"{pct}%")
                    any_high = True
                elif pct >= 70:
                    print(f"  {color('warn', '⚠')} {mp}: {pct}% (警告: Inode 偏高)")
                    self._add("warn", f"Inode {mp}", f"{pct}%")
                    any_high = True
                else:
                    print(f"  {color('ok', '✓')} {mp}: {pct}%")
            except ValueError:
                print(f"  {mp}: {pct_str}")
        if not any_high and out.strip():
            self._add("ok", "Inode", "全部正常")

    async def check_oom_killed(self):
        """OOMKilled 检查：任何容器被 OOM 杀死均为 P1 事件"""
        print(f"\n{color('bold', '■ OOMKilled 事件')}")
        out = await self._executor.exec(
            r"kubectl get pods -A -o go-template="
            r"'{{range .items}}{{range .status.containerStatuses}}"
            r"{{if eq .lastState.terminated.reason \"OOMKilled\"}}"
            r"{{.name}} {{$.metadata.namespace}}/{{$.metadata.name}}\n"
            r"{{end}}{{end}}{{end}}' 2>/dev/null"
        )
        oom_lines = [l for l in out.strip().split('\n') if l.strip()]
        if oom_lines:
            print(f"  {color('err', '✗')} 发现 {len(oom_lines)} 个 OOMKilled 容器（P1）:")
            for line in oom_lines[:10]:
                print(f"    {color('err', '●')} {line}")
                self._add("err", "OOMKilled", line)
        else:
            print(f"  {color('ok', '✓')} 无 OOMKilled 事件")
            self._add("ok", "OOMKilled", "无")

    async def check_events(self):
        print(f"\n{color('bold', '■ K8s Warning 事件')}")
        out = await self._executor.exec(
            "kubectl get events -A --sort-by='.lastTimestamp' 2>/dev/null "
            "| grep -i 'warning' | tail -10"
        )
        lines = [l for l in out.strip().split('\n') if l.strip()]
        if lines:
            print(f"  {color('warn', f'⚠ 近期 Warning 事件:')}")
            for line in lines:
                print(f"    {line[:200]}")
                self._add("warn", "K8s Warning 事件", "", line[:150])
        else:
            print(f"  {color('ok', '✓')} 无 Warning 事件（或 events 不可用）")

    async def check_gpu(self):
        print(f"\n{color('bold', '■ GPU 状态')}")
        out = await self._executor.exec(
            "nvidia-smi --query-gpu=index,name,temperature.gpu,memory.used,memory.total "
            "--format=csv 2>/dev/null",
            timeout=15,
        )
        if not out.strip() or "not found" in out or "No devices" in out:
            self._add("warn", "GPU 状态", "不可用/未安装")
            print(f"  {color('warn', '⚠ GPU 不可用或 nvidia-smi 未安装')}")
        else:
            self._add("ok", "GPU 状态", "正常")
            print(f"  {color('ok', '✓')} GPU 可用")
            for line in out.strip().split('\n'):
                print(f"    {line}")

    async def check_es_health(self):
        """ES 集群健康：green/yellow/red + 未分配分片（提升为日常巡检项）"""
        print(f"\n{color('bold', '■ ES 集群健康')}")
        es_pod = await self._find_es_pod()
        if not es_pod:
            print(f"  {color('warn', '⚠ ES Pod 未找到')}")
            self._add("warn", "ES 集群健康", "Pod 未找到")
            return
        out = await self._executor.exec(
            f"kubectl exec {es_pod} -n default -- "
            "curl -s 'localhost:9200/_cluster/health?pretty' 2>/dev/null",
            timeout=15,
        )
        if not out.strip():
            print(f"  {color('warn', '⚠ ES 状态获取失败')}")
            self._add("warn", "ES 集群健康", "状态获取失败")
            return
        try:
            h = json.loads(out)
            s = h.get("status", "unknown")
            sev = "ok" if s == "green" else ("warn" if s == "yellow" else "err")
            unassigned = h.get('unassigned_shards', 0)
            icon = color(sev, '✓' if sev == 'ok' else ('⚠' if sev == 'warn' else '✗'))
            print(f"  {icon} 状态: {s.upper()}")
            print(f"    节点: {h.get('number_of_nodes')}  "
                  f"活跃分片: {h.get('active_shards')}  "
                  f"未分配分片: {color('err', str(unassigned)) if unassigned else '0'}")
            if unassigned > 0:
                sev = "err"
                print(f"  {color('err', f'✗ 存在 {unassigned} 个未分配分片，集群可能数据不完整！')}")
            self._add(sev, "ES 集群健康", f"{s.upper()} 未分配:{unassigned}")
        except json.JSONDecodeError:
            print(f"    {out[:200]}")
            self._add("warn", "ES 集群健康", "响应解析失败")

    async def check_certs(self):
        """K8s 证书有效期检查：< 30 天预警，< 7 天 P0 告警"""
        print(f"\n{color('bold', '■ 证书过期检查')}")
        out = await self._executor.exec(
            "kubeadm certs check-expiration 2>/dev/null "
            "|| echo 'kubeadm not available'",
            timeout=15,
        )
        if "not available" in out:
            print(f"  {color('dim', '— kubeadm 不可用，跳过证书检查')}")
            return
        import re as _re
        any_alert = False
        for line in out.strip().split('\n'):
            # 匹配含 "May" / "Jun" 等月份的行（证书有效期行）
            m = _re.search(r'(\d+)d', line)  # kubeadm 新版输出剩余天数
            if m:
                days = int(m.group(1))
                if days < 7:
                    print(f"  {color('err', f'✗ 证书即将过期（{days} 天）P0:')} {line.strip()}")
                    self._add("err", "证书有效期", f"仅剩 {days} 天")
                    any_alert = True
                elif days < 30:
                    print(f"  {color('warn', f'⚠ 证书预警（{days} 天）:')} {line.strip()}")
                    self._add("warn", "证书有效期", f"剩余 {days} 天")
                    any_alert = True
                else:
                    print(f"  {color('ok', '✓')} {line.strip()}")
            else:
                print(f"    {line}")
        if not any_alert:
            self._add("ok", "证书有效期", "全部正常")

    async def quick_check(self):
        """日常快速检查（新增 Swap/Inode/OOMKilled/ES 健康）"""
        await self.check_node()
        await self.check_abnormal_pods()
        await self.check_restarts()
        await self.check_disk()
        await self.check_swap()
        await self.check_inode()
        await self.check_oom_killed()
        await self.check_es_health()
        await self.check_gpu()

    async def full_check(self):
        """全量检查（周巡检）"""
        await self.quick_check()
        await self.check_events()
        await self.check_certs()
        # 中间件深度检查（Redis/PG/HTTP探活/告警收敛）
        mw = MiddlewareChecker(self._executor, self)
        await mw.check_redis()
        await mw.check_postgres()
        await mw.check_http_probes()
        mw.suppress_dependent_alerts()


# ──────────────────────────────────────────────
# 中间件深度检查引擎（P1 最佳实践）
# ──────────────────────────────────────────────
class MiddlewareChecker:
    """中间件深度检查：Redis / PostgreSQL / HTTP 探活 / 告警收敛"""

    def __init__(self, executor: RemoteExecutor, health_checker: "HealthChecker"):
        self._executor = executor
        self._hc = health_checker  # 共享 findings 列表

    # ── 工具：获取 Pod 名 ─────────────────────────
    async def _get_pod(self, label_selector: str, namespace: str) -> str:
        out = await self._executor.exec(
            f"kubectl get pods -n {namespace} -l {label_selector} "
            "--no-headers 2>/dev/null | awk 'NR==1{print $1}'"
        )
        return out.strip()

    # ── Redis 深度检查 ────────────────────────────
    async def check_redis(self):
        """Redis：内存使用、命中率、慢查询、持久化状态"""
        print(f"\n{color('bold', '■ Redis 深度检查')}")
        pod = await self._get_pod("app=redis-sentinel-redis-amd64", "default")
        if not pod:
            # 尝试 redis-cluster 命名空间
            pod = await self._get_pod("app=redis-cluster", "redis-cluster")
            ns = "redis-cluster"
        else:
            ns = "default"
        if not pod:
            print(f"  {color('warn', '⚠ 未找到 Redis Pod')}")
            self._hc._add("warn", "Redis", "Pod 未找到")
            return

        info_raw = await self._executor.exec(
            f"kubectl exec -n {ns} {pod} -- redis-cli info 2>/dev/null"
        )
        if not info_raw.strip():
            print(f"  {color('warn', '⚠ Redis 信息获取失败')}")
            return

        def _parse(key):
            for line in info_raw.split('\n'):
                if line.startswith(key + ':'):
                    return line.split(':', 1)[1].strip()
            return None

        # 内存
        used_mem = _parse("used_memory_human") or "?"
        max_mem = _parse("maxmemory_human") or "?"
        frag = _parse("mem_fragmentation_ratio")
        frag_val = float(frag) if frag else 0
        frag_sev = "ok" if frag_val < 1.5 else ("warn" if frag_val < 2.0 else "err")
        print(f"  内存使用: {used_mem} / {max_mem}  "
              f"碎片率: {color(frag_sev, frag or '?')}")

        # 命中率
        hits = int(_parse("keyspace_hits") or 0)
        misses = int(_parse("keyspace_misses") or 0)
        total_ops = hits + misses
        hit_rate = hits / total_ops * 100 if total_ops > 0 else 100
        hr_sev = "ok" if hit_rate >= 90 else ("warn" if hit_rate >= 70 else "err")
        print(f"  命中率: {color(hr_sev, f'{hit_rate:.1f}%')}  "
              f"(命中:{hits} 未命中:{misses})")
        if hit_rate < 90:
            self._hc._add(hr_sev, "Redis 命中率", f"{hit_rate:.1f}%")

        # 连接数
        connected = _parse("connected_clients") or "?"
        print(f"  连接客户端数: {connected}")

        # 慢查询
        slowlog_raw = await self._executor.exec(
            f"kubectl exec -n {ns} {pod} -- redis-cli slowlog len 2>/dev/null"
        )
        try:
            slowlog_cnt = int(slowlog_raw.strip())
            sl_sev = "ok" if slowlog_cnt == 0 else ("warn" if slowlog_cnt < 10 else "err")
            print(f"  慢查询数: {color(sl_sev, str(slowlog_cnt))}")
            if slowlog_cnt > 0:
                self._hc._add(sl_sev, "Redis 慢查询", f"{slowlog_cnt} 条")
        except ValueError:
            pass

        # 持久化
        rdb_status = _parse("rdb_last_bgsave_status") or "?"
        aof_enabled = _parse("aof_enabled") or "0"
        rdb_sev = "ok" if rdb_status == "ok" else "err"
        print(f"  RDB 持久化: {color(rdb_sev, rdb_status)}  AOF: {'开启' if aof_enabled=='1' else '关闭'}")
        if rdb_sev == "err":
            self._hc._add("err", "Redis RDB 持久化", rdb_status)

        if hit_rate >= 90 and slowlog_cnt == 0 and rdb_sev == "ok":
            self._hc._add("ok", "Redis", "正常")

    # ── PostgreSQL 深度检查 ───────────────────────
    async def check_postgres(self):
        """PostgreSQL：连接数、慢查询、复制延迟、死锁"""
        print(f"\n{color('bold', '■ PostgreSQL 深度检查')}")
        pod = await self._get_pod("app=postgresql-pgpool-ha-postgresql-ha-pgpool", "default")
        if not pod:
            pod = await self._get_pod("app=pgpool", "default")
        if not pod:
            print(f"  {color('warn', '⚠ 未找到 PostgreSQL pgpool Pod')}")
            self._hc._add("warn", "PostgreSQL", "pgpool Pod 未找到")
            return

        psql = f"kubectl exec -n default {pod} -- psql -U postgres -tAc"

        # 连接数
        conn_out = await self._executor.exec(
            f"{psql} 'SELECT count(*) FROM pg_stat_activity' 2>/dev/null"
        )
        max_conn_out = await self._executor.exec(
            f"{psql} 'SHOW max_connections' 2>/dev/null"
        )
        try:
            curr = int(conn_out.strip())
            maxc = int(max_conn_out.strip())
            pct = curr / maxc * 100
            conn_sev = "ok" if pct < 70 else ("warn" if pct < 90 else "err")
            print(f"  连接数: {color(conn_sev, f'{curr}/{maxc} ({pct:.0f}%)')}")
            if pct >= 70:
                self._hc._add(conn_sev, "PG 连接数", f"{curr}/{maxc}")
        except (ValueError, ZeroDivisionError):
            print(f"  连接数: {conn_out.strip()}")

        # 长事务
        long_txn = await self._executor.exec(
            f"{psql} \"SELECT count(*) FROM pg_stat_activity "
            "WHERE state='active' AND now()-query_start > interval '5 minutes'\" 2>/dev/null"
        )
        try:
            long_cnt = int(long_txn.strip())
            lt_sev = "ok" if long_cnt == 0 else "warn"
            print(f"  长事务(>5min): {color(lt_sev, str(long_cnt))}")
            if long_cnt > 0:
                self._hc._add("warn", "PG 长事务", f"{long_cnt} 个")
        except ValueError:
            pass

        # 死锁（pg_stat_activity 中的 lock 等待）
        lock_out = await self._executor.exec(
            f"{psql} \"SELECT count(*) FROM pg_stat_activity "
            "WHERE wait_event_type='Lock'\" 2>/dev/null"
        )
        try:
            lock_cnt = int(lock_out.strip())
            lock_sev = "ok" if lock_cnt == 0 else "err"
            print(f"  锁等待: {color(lock_sev, str(lock_cnt))}")
            if lock_cnt > 0:
                self._hc._add("err", "PG 锁等待", f"{lock_cnt} 个")
        except ValueError:
            pass

        # 复制延迟（pgpool HA）
        repl_out = await self._executor.exec(
            f"{psql} \"SELECT extract(epoch from now()-pg_last_xact_replay_timestamp())::int\" 2>/dev/null"
        )
        try:
            lag_s = int(repl_out.strip())
            repl_sev = "ok" if lag_s < 5 else ("warn" if lag_s < 30 else "err")
            print(f"  复制延迟: {color(repl_sev, f'{lag_s}s')}")
            if lag_s >= 5:
                self._hc._add(repl_sev, "PG 复制延迟", f"{lag_s}s")
        except ValueError:
            print(f"  复制延迟: 主库或不可用")

        self._hc._add("ok", "PostgreSQL", "检查完成")

    # ── HTTP 端到端探活 ───────────────────────────
    async def check_http_probes(self):
        """HTTP 探活：核心服务 ClusterIP 连通性（用户视角验证）"""
        print(f"\n{color('bold', '■ HTTP 端到端探活')}")
        probes = [
            # (描述, namespace, service_name, path)
            ("ingress-nginx",         "ingress-nginx", "ingress-nginx-controller",   "/healthz"),
            ("copilot-engine-web",    "ai-apaas",      "copilot-engine-web",         "/"),
            ("memory-service",        "ai-apaas",      "memory-service",             "/actuator/health"),
            ("aibase-backend",        "default",       "aibase-backend",             "/actuator/health"),
            ("elasticsearch",         "default",       "elasticsearch-7-master",     "/"),
        ]
        all_ok = True
        for desc, ns, svc, path in probes:
            svc_ip = await self._executor.exec(
                f"kubectl get svc -n {ns} {svc} -o jsonpath='{{.spec.clusterIP}}' 2>/dev/null"
            )
            ip = svc_ip.strip()
            if not ip or ip == "None":
                print(f"  {color('warn', '⚠')} {desc:<35} 服务未找到")
                continue
            port_out = await self._executor.exec(
                f"kubectl get svc -n {ns} {svc} -o jsonpath='{{.spec.ports[0].port}}' 2>/dev/null"
            )
            port = port_out.strip() or "80"
            resp = await self._executor.exec(
                f"curl -s -o /dev/null -w '%{{http_code}}' "
                f"--connect-timeout 3 --max-time 5 "
                f"http://{ip}:{port}{path} 2>/dev/null"
            )
            code = resp.strip()
            ok = code.startswith("2") or code.startswith("3")
            sev = "ok" if ok else "err"
            icon = "✓" if ok else "✗"
            print(f"  {color(sev, icon)} {desc:<35} {ip}:{port}{path}  HTTP {code}")
            if not ok:
                all_ok = False
                self._hc._add("err", f"HTTP 探活 {desc}", f"HTTP {code}")
        if all_ok:
            self._hc._add("ok", "HTTP 探活", "全部可达")

    # ── 告警收敛（依赖拓扑抑制）────────────────────
    def suppress_dependent_alerts(self):
        """依赖拓扑告警抑制：避免因 ES 宕机导致 memory-service 产生次生告警风暴"""
        findings = self._hc.findings

        # 1. ES 宕机 → 抑制 memory-service 相关 err 告警（已有根因）
        es_down = any(
            "ES" in f.get("check", "") and f.get("severity") == "err"
            for f in findings
        )
        if es_down:
            for f in findings:
                if "memory" in f.get("check", "").lower() and f.get("severity") == "err":
                    f["severity"] = "suppressed"
                    f["detail"] = f"[已抑制: ES 宕机根因] " + f.get("detail", "")

        # 2. 节点 NotReady → 抑制该节点 Pod 相关告警
        node_down = any(
            "节点" in f.get("check", "") and f.get("severity") == "err"
            for f in findings
        )
        if node_down:
            for f in findings:
                if "Pod" in f.get("check", "") and f.get("severity") in ("err", "warn"):
                    f["severity"] = "suppressed"
                    f["detail"] = f"[已抑制: 节点异常根因] " + f.get("detail", "")

        suppressed = sum(1 for f in findings if f.get("severity") == "suppressed")
        if suppressed:
            print(f"\n  {color('dim', f'ℹ 告警收敛：{suppressed} 条次生告警已被抑制（依赖拓扑）')}")


# ──────────────────────────────────────────────
# 日志分析引擎
# ──────────────────────────────────────────────
class LogAnalyzer:
    """日志采集与已知错误签名匹配"""

    def __init__(self, executor: RemoteExecutor):
        self._executor = executor

    async def analyze_abnormal_pods(self) -> list:
        """深度分析异常 Pod，匹配已知错误签名"""
        print(f"\n{color('bold', '■ 深度日志分析')}")

        out = await self._executor.exec(
            "kubectl get pods -A | grep -E 'CrashLoopBackOff|Error'"
        )
        abnormal = []
        for line in out.strip().split('\n'):
            parts = line.strip().split()
            # kubectl get pods -A 列顺序: NAMESPACE NAME READY STATUS RESTARTS AGE
            if len(parts) >= 6:
                abnormal.append({
                    "namespace": parts[0],
                    "name": parts[1],
                    "status": parts[3],
                    "restarts": parts[4],
                })

        if not abnormal:
            print(f"  {color('ok', '✓')} 无异常 Pod")
            return []

        print(f"  {color('warn', f'发现 {len(abnormal)} 个异常 Pod，正在提取日志...')}")
        results = []

        for pod in abnormal:
            print(f"\n  {'─'*50}")
            print(f"  {color('bold', pod['namespace']+'/'+pod['name'])} "
                  f"({color('err', pod['status'])}, 重启 {pod['restarts']} 次)")

            # CrashLoopBackOff → 取 --previous 日志
            log_data = ""
            if pod['status'] == 'CrashLoopBackOff':
                log_data = await self._executor.kubectl_logs(
                    pod['name'], pod['namespace'], tail=200, previous=True
                )
            if not log_data.strip():
                log_data = await self._executor.kubectl_logs(
                    pod['name'], pod['namespace'], tail=100
                )

            # 匹配已知错误签名
            matched = []
            for sig in KNOWN_ERROR_SIGNATURES:
                if any(p in pod['name'] for p in sig['match_pods']):
                    if re.search(sig['pattern'], log_data, re.IGNORECASE):
                        matched.append(sig)

            # 未匹配到已知签名 → 优先 AI 诊断，降级时用关键词兜底
            if not matched:
                ai_diagnosed = False
                if _AI_AVAILABLE and log_data.strip():
                    try:
                        print(f"    {color('cyan', '🤖 AI 正在分析日志...')}", end="", flush=True)
                        ctx = f"Pod: {pod['namespace']}/{pod['name']}  状态: {pod['status']}  重启次数: {pod['restarts']}"
                        ai_result = _ai.diagnose_error(log_data[:2500], context=ctx)
                        if ai_result and not ai_result.startswith("[AI"):
                            print(f" {color('ok', '完成')}")
                            matched.append({
                                "id": "AI_DIAGNOSIS",
                                "name": "AI 智能诊断",
                                "severity": "P2",
                                "description": ai_result[:600],
                                "fix_action": None,
                                "fix_desc": "详见 AI 诊断结果（已在上方输出）",
                                "_ai_full": ai_result,
                            })
                            ai_diagnosed = True
                        else:
                            print(f" {color('warn', '(AI 无结果，降级为关键词匹配)')}")
                    except Exception:
                        print(f" {color('warn', '(AI 异常，降级为关键词匹配)')}")

                if not ai_diagnosed:
                    for kw in ['Error', 'panic', 'traceback', 'Traceback',
                               'FATAL', 'OOMKill', 'Exception', 'CRITICAL']:
                        if kw in log_data:
                            matched.append({
                                "id": "UNKNOWN",
                                "name": f"未分类错误 (含 '{kw}')",
                                "severity": "P2",
                                "description": f"日志中检测到关键词 '{kw}'，需人工确认根因",
                                "fix_action": None,
                                "fix_desc": "需人工分析日志确认根因",
                            })
                            break

            pod_result = {**pod, "matched_issues": matched, "log_excerpt": log_data[:800]}
            results.append(pod_result)

            if matched:
                for m in matched:
                    print(f"    {sev_color(m['severity'])} {color('bold', m['name'])}")
                    if m.get("id") == "AI_DIAGNOSIS" and m.get("_ai_full"):
                        # AI 诊断：输出完整结果（截断显示）
                        print(f"\n{color('cyan', '  ── AI 诊断报告 ──────────────────────────────')}")
                        for line in m["_ai_full"].split('\n')[:40]:
                            print(f"    {line}")
                        if len(m["_ai_full"].split('\n')) > 40:
                            print(f"    {color('dim', '... (完整报告见 Web UI AI 面板)')}")
                        print(f"{color('cyan', '  ─────────────────────────────────────────────')}\n")
                    else:
                        print(f"      └ {m['description']}")
                        if m.get('fix_desc'):
                            print(f"      └ {color('info', '修复')}: {m['fix_desc']}")
            else:
                print(f"    {color('ok', '✓ 未匹配已知错误')}")
                tail_lines = [l for l in log_data.strip().split('\n') if l.strip()][-5:]
                for tl in tail_lines:
                    if len(tl) > 150:
                        tl = tl[:150] + "..."
                    print(f"      {tl}")

        return results


# ──────────────────────────────────────────────
# 环境侦测引擎
# ──────────────────────────────────────────────
class EnvInspector:
    """环境、系统、K8s 拓扑与端到端数据链路侦测"""

    def __init__(self, executor: RemoteExecutor):
        self._executor = executor

    # ── 1. 环境信息 ──────────────────────────────
    async def env_info(self):
        """物理网络、虚拟网络架构、服务器清单"""
        print(f"\n{color('bold', '🌐 环境信息侦测')}")
        print(f"  {'='*56}")

        print(f"\n{color('bold', '■ 服务器基本信息')}")
        for cmd, label in [
            ("hostname", "主机名"),
            ("hostname -I 2>/dev/null | awk '{print $1}'", "主IP"),
            ("cat /etc/os-release 2>/dev/null | grep -E '^(PRETTY_NAME)=' | cut -d= -f2 | tr -d '\"'", "OS"),
            ("uname -r", "内核"),
            ("uptime -p 2>/dev/null || uptime | awk -F',' '{print $1}'", "运行时长"),
        ]:
            out = await self._executor.exec(cmd)
            print(f"  {label:<10}: {out.strip()}")

        print(f"\n{color('bold', '■ 物理网络接口')}")
        out = await self._executor.exec("ip -br addr 2>/dev/null | head -12")
        for line in out.strip().split('\n'):
            if line.strip():
                parts = line.split()
                iface, state = parts[0], parts[1] if len(parts) > 1 else ''
                addr = parts[2] if len(parts) > 2 else '—'
                sc = 'ok' if state == 'UP' else ('warn' if state == 'UNKNOWN' else 'dim')
                print(f"  {iface:<18} {color(sc, state):<24} {addr}")

        print(f"\n{color('bold', '■ 路由表')}")
        out = await self._executor.exec("ip route 2>/dev/null | head -8")
        for line in out.strip().split('\n'):
            if line.strip():
                print(f"  {line}")

        print(f"\n{color('bold', '■ ARP 邻居表（同子网节点）')}")
        out = await self._executor.exec("arp -n 2>/dev/null | tail -n +2 | head -10")
        if out.strip():
            for line in out.strip().split('\n'):
                print(f"  {line}")
        else:
            print(f"  {color('dim', '（无邻居记录）')}")

        print(f"\n{color('bold', '■ K8s 节点清单')}")
        out = await self._executor.exec("kubectl get nodes -o wide 2>/dev/null")
        for line in out.strip().split('\n'):
            print(f"  {line}")

        print(f"\n{color('bold', '■ 虚拟网络（Pod / Service 网段）')}")
        for label, cmd in [
            ("Pod 网络 (flannel)", "ip -br addr show flannel.1 2>/dev/null | awk '{print $3}'"),
            ("cni0 桥接", "ip -br addr show cni0 2>/dev/null | awk '{print $3}'"),
            ("Service 网段", "kubectl cluster-info dump 2>/dev/null | grep -m1 service-cluster-ip-range | grep -oP '\\d+\\.\\d+\\.\\d+\\.\\d+/\\d+'"),
            ("DNS ClusterIP", "kubectl get svc kube-dns -n kube-system -o jsonpath='{.spec.clusterIP}' 2>/dev/null"),
        ]:
            out = await self._executor.exec(cmd)
            val = out.strip() or '—'
            print(f"  {label:<24}: {val}")

    # ── 2. 系统平台信息 ───────────────────────────
    async def sys_info(self):
        """OS、软件系统、运维监控平台"""
        print(f"\n{color('bold', '🖥️  系统平台信息')}")
        print(f"  {'='*56}")

        print(f"\n{color('bold', '■ 操作系统 & 运行时')}")
        for label, cmd in [
            ("OS 版本", "cat /etc/os-release 2>/dev/null | grep PRETTY_NAME | cut -d= -f2 | tr -d '\"'"),
            ("内核", "uname -r"),
            ("架构", "uname -m"),
            ("Docker", "docker --version 2>/dev/null || echo '未安装'"),
            ("containerd", "containerd --version 2>/dev/null | head -1 || echo '未安装'"),
            ("crictl", "crictl --version 2>/dev/null | head -1 || echo '未安装'"),
        ]:
            out = await self._executor.exec(cmd)
            print(f"  {label:<14}: {out.strip()}")

        print(f"\n{color('bold', '■ Kubernetes 组件版本')}")
        out = await self._executor.exec("kubectl version 2>/dev/null | head -4")
        for line in out.strip().split('\n'):
            if line.strip():
                print(f"  {line.strip()}")

        print(f"\n{color('bold', '■ etcd 状态')}")
        out = await self._executor.exec(
            "kubectl get pods -n kube-system -l component=etcd --no-headers 2>/dev/null | awk '{print $1, $3, $4, $5}'"
        )
        for line in out.strip().split('\n'):
            if line.strip():
                print(f"  {line}")

        print(f"\n{color('bold', '■ 磁盘存储')}")
        out = await self._executor.exec("df -h --output=target,size,used,avail,pcent 2>/dev/null | grep -E '(Filesystem|/dev|/data|gluster|overlay)' | head -10")
        for line in out.strip().split('\n'):
            if line.strip():
                print(f"  {line}")

        print(f"\n{color('bold', '■ GlusterFS 状态')}")
        out = await self._executor.exec(
            "ps aux 2>/dev/null | grep -E 'gluster[dfs]' | grep -v grep | awk '{print $11, $12}' | sort -u | head -8"
        )
        if out.strip():
            for line in out.strip().split('\n'):
                print(f"  {color('ok', '●')} {line}")
        else:
            print(f"  {color('warn', '未检测到 GlusterFS 进程')}")

        print(f"\n{color('bold', '■ 监控 & 日志平台')}")
        out = await self._executor.exec(
            "kubectl get pods -A --no-headers 2>/dev/null | grep -iE 'prometheus|loki|grafana|exporter|filebeat|alertmanager' | awk '{printf \"%-15s %-35s %-12s\\n\", $1, $2, $4}'"
        )
        if out.strip():
            for line in out.strip().split('\n'):
                parts = line.split()
                status = parts[2] if len(parts) >= 3 else '?'
                sc = 'ok' if status == 'Running' else 'warn'
                print(f"  {color(sc, '●')} {line}")
        else:
            print(f"  {color('dim', '无独立监控 Pod')}")

        print(f"\n{color('bold', '■ 关键系统端口')}")
        out = await self._executor.exec(
            "ss -tlnp 2>/dev/null | grep -E ':(22|80|443|2379|2380|6443|10250|10251|10252|24007)\\b' | awk '{print $1, $4, $6}' | head -15"
        )
        for line in out.strip().split('\n'):
            if line.strip():
                print(f"  {line}")

    # ── 3. K8s 服务拓扑 ──────────────────────────
    async def k8s_topology(self):
        """K8s 整体架构：节点/命名空间/Pod/Service/Ingress 及服务交互关系"""
        print(f"\n{color('bold', '⎈  K8s 服务拓扑')}")
        print(f"  {'='*56}")

        print(f"\n{color('bold', '■ 节点')}")
        out = await self._executor.exec("kubectl get nodes -o wide 2>/dev/null")
        for line in out.strip().split('\n'):
            print(f"  {line}")

        print(f"\n{color('bold', '■ 命名空间 × Pod 数量')}")
        out = await self._executor.exec(
            "kubectl get pods -A --no-headers 2>/dev/null | awk '{print $1}' | sort | uniq -c | sort -rn | awk '{printf \"  %-6s %s\\n\", $1, $2}'"
        )
        for line in out.strip().split('\n'):
            if line.strip():
                print(line)

        print(f"\n{color('bold', '■ 异常 Pod 清单')}")
        out = await self._executor.exec(
            "kubectl get pods -A --no-headers 2>/dev/null | awk '$4!~/Running|Completed/{printf \"%-15s %-45s %-20s %s\\n\", $1, $2, $4, $5}'"
        )
        if out.strip():
            print(f"  {'命名空间':<15} {'Pod':<45} {'状态':<20} {'重启'}")
            print(f"  {'-'*90}")
            for line in out.strip().split('\n'):
                if line.strip():
                    print(f"  {color('err', line)}")
        else:
            print(f"  {color('ok', '✓ 无异常 Pod')}")

        print(f"\n{color('bold', '■ Service 清单（按类型）')}")
        out = await self._executor.exec(
            "kubectl get svc -A --no-headers 2>/dev/null | awk '{printf \"%-15s %-40s %-12s %-18s %s\\n\", $1, $2, $3, $4, $6}' | head -40"
        )
        print(f"  {'命名空间':<15} {'Service':<40} {'类型':<12} {'ClusterIP':<18} {'端口'}")
        print(f"  {'-'*100}")
        for line in out.strip().split('\n'):
            if line.strip():
                parts = line.split()
                stype = parts[2] if len(parts) > 2 else ''
                sc = 'blue' if stype == 'NodePort' else ('cyan' if stype == 'ClusterIP' else 'dim')
                print(f"  {color(sc, line)}")

        print(f"\n{color('bold', '■ Ingress 路由规则')}")
        out = await self._executor.exec(
            "kubectl get ingress -A --no-headers 2>/dev/null | awk '{printf \"%-15s %-35s %-45s\\n\", $1, $2, $4}'"
        )
        print(f"  {'命名空间':<15} {'Ingress':<35} {'Host/Rule'}")
        print(f"  {'-'*90}")
        for line in out.strip().split('\n'):
            if line.strip():
                print(f"  {line}")

        print(f"\n{color('bold', '■ 核心服务调用关系（ClusterIP）')}")
        key_svcs = [
            ("ingress-nginx", "ingress-nginx-controller", "流量入口"),
            ("ai-apaas",     "copilot-engine-web",       "Copilot 前端"),
            ("ai-apaas",     "copilot-engine-api",       "Copilot API"),
            ("ai-apaas",     "memory-service",           "会话记忆"),
            ("ai-apaas",     "xma-embedding-reranker",   "语义检索"),
            ("ai-apaas",     "xma-proxy",                "LLM 代理"),
            ("ai-apaas",     "mcp-service",              "MCP 插件"),
            ("default",      "aibase-backend",           "AI Base 后端"),
            ("default",      "aibase-authorization-server", "认证服务"),
            ("default",      "bml-scheduler",            "BML 调度"),
            ("default",      "elasticsearch-7-master",   "ES 搜索"),
            ("default",      "redis-sentinel-redis-amd64", "Redis 缓存"),
            ("default",      "postgresql-pgpool-ha-postgresql-ha-pgpool", "PostgreSQL"),
            ("default",      "mongodb-sharding",         "MongoDB"),
            ("tianniu",      "minio",                    "MinIO 对象存储"),
        ]
        print(f"  {'命名空间':<12} {'Service':<45} {'描述':<20} {'ClusterIP':<18} Pod状态")
        print(f"  {'-'*110}")
        for ns, svc, desc in key_svcs:
            svc_out = await self._executor.exec(
                f"kubectl get svc -n {ns} {svc} --no-headers 2>/dev/null | awk '{{print $3}}'"
            )
            pod_out = await self._executor.exec(
                f"kubectl get pods -n {ns} --no-headers 2>/dev/null | grep '{svc[:20]}' | awk '{{print $4}}' | sort | uniq -c | head -1"
            )
            cip = svc_out.strip() or '—'
            pod_info = pod_out.strip() or '—'
            parts = pod_info.split()
            status = parts[1] if len(parts) >= 2 else (parts[0] if parts else '—')
            sc = 'ok' if status == 'Running' else ('warn' if status in ('Pending', '—') else 'err')
            print(f"  {ns:<12} {svc:<45} {desc:<20} {cip:<18} {color(sc, status)}")

    # ── 4. 端到端数据全链路 ───────────────────────
    async def dataflow(self):
        """端到端 Copilot 请求全链路实时状态"""
        print(f"\n{color('bold', '🔗 端到端数据全链路 — Copilot 对话请求')}")
        print(f"  {'='*56}")

        print(f"""
  {color('bold', '链路拓扑图')}

  外部用户（浏览器）
    │  HTTPS *.gzbh-intel023.gzbh.deepy.cn
    ▼
  nginx:443  (宿主机 10.36.250.28)
    │  反向代理
    ▼
  ingress-nginx-controller  (ClusterIP 10.233.14.68)
    │  27 条 Ingress 规则 × Host + Path 路由
    ▼
  copilot-engine-web  (:3300 → NodePort 8186)  [ai-apaas]
    │  HTTP
    ▼
  copilot-engine-api  (:8080)  [ai-apaas]
    ├─→ xma-embedding-reranker (:8080)   [语义检索 / 知识库召回]
    │     └─→ Elasticsearch :9200        [知识库索引]
    ├─→ xma-proxy (:8080)                [LLM 代理 → 外部大模型]
    ├─→ memory-service (:8081)           [会话记忆管理]
    │     └─→ Elasticsearch :9200        [记忆存储]
    ├─→ rag-task-llm-queue-worker        [RAG LLM 队列]
    ├─→ PostgreSQL pgpool :5432          [持久化查询历史]
    └─→ Redis Sentinel :6379             [响应缓存]
""")

        chain = [
            # (ns, grep_pattern, label)
            ("ingress-nginx", "ingress-nginx-controller", "ingress-nginx-controller"),
            ("ai-apaas",      "copilot-engine-web",       "copilot-engine-web"),
            ("ai-apaas",      "copilot-engine-api",       "copilot-engine-api"),
            ("ai-apaas",      "copilot-engine-worker",    "copilot-engine-worker"),
            ("ai-apaas",      "xma-embedding-reranker",   "xma-embedding-reranker"),
            ("ai-apaas",      "xma-proxy",                "xma-proxy"),
            ("ai-apaas",      "memory-service",           "memory-service"),
            ("ai-apaas",      "rag-task-llm-queue",       "rag-task-llm-queue-worker"),
            ("ai-apaas",      "rag-task-non-llm",         "rag-task-non-llm-queue-worker"),
            ("default",       "elasticsearch-7-master",   "elasticsearch-7-master"),
            ("default",       "redis-sentinel-redis-amd64","redis-sentinel"),
            ("default",       "postgresql-pgpool",        "postgresql-pgpool"),
        ]

        print(f"\n{color('bold', '■ 链路节点实时状态')}")
        print(f"  {'链路节点':<45} {'状态':<22} {'重启次数'}")
        print(f"  {'-'*80}")

        for ns, pattern, label in chain:
            out = await self._executor.exec(
                f"kubectl get pods -n {ns} --no-headers 2>/dev/null "
                f"| grep '{pattern}' | awk '{{print $4, $5}}' | head -1"
            )
            info = out.strip()
            if info:
                parts = info.split()
                status   = parts[0] if parts else '?'
                restarts = parts[1] if len(parts) > 1 else '?'
                sc = 'ok' if status == 'Running' else ('warn' if status == 'Pending' else 'err')
                icon = '✓' if sc == 'ok' else ('⚠' if sc == 'warn' else '✗')
                print(f"  {label:<45} {color(sc, icon + ' ' + status):<30} {restarts}")
            else:
                print(f"  {label:<45} {color('dim', '— 未找到 Pod'):<30} —")

        print(f"\n{color('bold', '■ AI Base 管理请求链路')}")
        print(f"""
  外部用户 → nginx → Ingress → aibase-fe → aibase-backend
    ├─→ aibase-authorization-server   [认证鉴权]
    ├─→ aibase-user-center            [用户管理]
    │     └─→ aibase-idaas            [统一身份 IDaaS]
    ├─→ aibase-console-hub            [控制台]
    ├─→ PostgreSQL pgpool             [数据持久化]
    ├─→ Redis Sentinel                [会话缓存]
    └─→ XDB MySQL                     [业务数据]""")

        ab_chain = [
            ("default", "aibase-fe",                     "aibase-fe"),
            ("default", "aibase-backend",                "aibase-backend"),
            ("default", "aibase-authorization-server",   "aibase-authorization-server"),
            ("default", "aibase-user-center",            "aibase-user-center"),
            ("default", "aibase-idaas",                  "aibase-idaas"),
            ("default", "aibase-console-hub",            "aibase-console-hub"),
            ("default", "xdb-mysql",                     "xdb-mysql-leader"),
        ]

        print(f"\n  {'链路节点':<45} {'状态':<22} {'重启次数'}")
        print(f"  {'-'*80}")
        for ns, pattern, label in ab_chain:
            out = await self._executor.exec(
                f"kubectl get pods -n {ns} --no-headers 2>/dev/null "
                f"| grep '{pattern}' | awk '{{print $4, $5}}' | head -1"
            )
            info = out.strip()
            if info:
                parts = info.split()
                status   = parts[0] if parts else '?'
                restarts = parts[1] if len(parts) > 1 else '?'
                sc = 'ok' if status == 'Running' else ('warn' if status == 'Pending' else 'err')
                icon = '✓' if sc == 'ok' else ('⚠' if sc == 'warn' else '✗')
                print(f"  {label:<45} {color(sc, icon + ' ' + status):<30} {restarts}")
            else:
                print(f"  {label:<45} {color('dim', '— 未找到 Pod'):<30} —")

        print(f"\n{color('bold', '■ 存储层健康')}")
        storage_chain = [
            ("default",      "elasticsearch-7",  "Elasticsearch 7 (知识库/日志)"),
            ("default",      "redis-sentinel-redis-amd64", "Redis Sentinel (缓存)"),
            ("redis-cluster","redis-cluster",     "Redis Cluster (高吞吐缓存)"),
            ("default",      "postgresql-pgpool", "PostgreSQL HA (关系型DB)"),
            ("default",      "mongodb-sharding",  "MongoDB Sharding (文档DB)"),
            ("default",      "xdb-mysql",         "XDB MySQL (业务DB)"),
            ("tianniu",      "minio",             "MinIO (对象存储)"),
        ]
        print(f"  {'存储组件':<35} {'Pod 状态':<22} {'重启次数'}")
        print(f"  {'-'*70}")
        for ns, pattern, label in storage_chain:
            out = await self._executor.exec(
                f"kubectl get pods -n {ns} --no-headers 2>/dev/null "
                f"| grep '{pattern}' | grep -v Completed "
                f"| awk '{{print $4, $5}}' | head -1"
            )
            info = out.strip()
            if info:
                parts = info.split()
                status   = parts[0] if parts else '?'
                restarts = parts[1] if len(parts) > 1 else '?'
                sc = 'ok' if status == 'Running' else 'err'
                icon = '✓' if sc == 'ok' else '✗'
                print(f"  {label:<35} {color(sc, icon + ' ' + status):<30} {restarts}")
            else:
                print(f"  {label:<35} {color('dim', '— 未找到 Pod'):<30} —")


# ──────────────────────────────────────────────
# 修复执行器（默认 DRY-RUN 保护）
# ──────────────────────────────────────────────
class FixRunner:
    """执行已知问题的修复操作"""

    def __init__(self, executor: RemoteExecutor):
        self._executor = executor

    async def _ai_risk_assess(self, fix_name: str, commands: list):
        """调用 AI 对修复操作做风险评估（--apply 前自动触发）"""
        if not _AI_AVAILABLE:
            return
        print(f"\n  {color('cyan', '🤖 AI 风险评估中...')}", end="", flush=True)
        try:
            result = _ai.assess_fix_risk(fix_name, commands)
            if result and not result.startswith("[AI"):
                print(f"\n{color('cyan', '  ── AI 风险评估报告 ─────────────────────────')}")
                for line in result.split('\n')[:30]:
                    print(f"    {line}")
                print(f"{color('cyan', '  ─────────────────────────────────────────────')}\n")
            else:
                print(f" {color('dim', '(AI 暂不可用)')}")
        except Exception:
            print(f" {color('dim', '(AI 评估失败，跳过)')}")

    async def fix_memory_service(self, dry_run: bool = True) -> bool:
        """修复 memory-service ES 别名冲突"""
        print(f"\n{color('bold', '■ 修复 memory-service (ES 别名冲突)')}")

        # Step 1
        print(f"\n  {color('info', 'Step 1: 检查 ES 索引状态')}")
        es_pod = await self._find_es_pod()
        if not es_pod:
            print(f"  {color('err', '✗ ES Pod 未找到（已尝试多种 label selector，请检查集群中 ES Pod 的 label）')}")
            return False

        count_out = await self._executor.exec(
            f"kubectl exec {es_pod} -n default -- "
            "curl -s 'localhost:9200/ab_messages/_count' 2>/dev/null",
            timeout=15,
        )
        try:
            cd = json.loads(count_out)
            doc_count = cd.get('count', -1)
            print(f"    ab_messages 文档数: {doc_count}")
            self._index_doc_count = doc_count
        except json.JSONDecodeError:
            print(f"    {color('warn', f'⚠ 无法解析: {count_out[:80]}')}")
            doc_count = -1

        # 判断是索引还是别名
        alias_out = await self._executor.exec(
            f"kubectl exec {es_pod} -n default -- "
            "curl -s 'localhost:9200/_cat/aliases/ab_messages' 2>/dev/null",
            timeout=15,
        )
        is_index = not alias_out.strip()
        if not is_index:
            print(f"  {color('ok', '✓ ab_messages 已经是别名，无需修复')}")
            return True

        if dry_run:
            print(f"\n  {color('warn', '⚠ DRY-RUN 模式 — 不会执行实际修改')}")
            print(f"  {color('info', '将执行:')}")
            print(f"    kubectl exec {es_pod} -n default -- "
                  "curl -s -XDELETE 'localhost:9200/ab_messages'")
            if doc_count > 0:
                print(f"    {color('warn', f'⚠ 注意: 索引有 {doc_count} 条数据，删除会丢失!')}")
            print(f"    kubectl rollout restart deployment memory-service -n ai-apaas")
            print(f"\n  使用 --apply 参数实际执行")
            return True

        # --apply 前调用 AI 风险评估
        await self._ai_risk_assess("修复 memory-service (ES 别名冲突)", [
            f"kubectl exec {es_pod} -n default -- curl -s -XDELETE 'localhost:9200/ab_messages'",
            "kubectl rollout restart deployment memory-service -n ai-apaas",
        ])

        # Step 2: 删除
        print(f"\n  {color('info', 'Step 2: 删除冲突索引')}")
        if doc_count > 0:
            print(f"  {color('warn', f'⚠ 索引有 {doc_count} 条数据')}")
            # 使用 asyncio executor 避免阻塞事件循环（Web UI 场景兼容）
            loop = asyncio.get_event_loop()
            confirm = await loop.run_in_executor(
                None, lambda: input("  确认删除? (yes/no): ").strip().lower()
            )
            if confirm != 'yes':
                print(f"  {color('warn', '已取消')}")
                return False

        del_out = await self._executor.exec(
            f"kubectl exec {es_pod} -n default -- "
            "curl -s -XDELETE 'localhost:9200/ab_messages' 2>/dev/null",
            timeout=15,
        )
        if "acknowledged" in del_out or "deleted" in del_out:
            print(f"  {color('ok', '✓ 索引删除成功')}")
        else:
            print(f"  {color('warn', f'⚠ 删除结果: {del_out[:100]}')}")

        # Step 3: 重启
        print(f"\n  {color('info', 'Step 3: 重启 memory-service')}")
        out = await self._executor.exec(
            "kubectl rollout restart deployment memory-service -n ai-apaas && "
            "kubectl rollout status deployment memory-service -n ai-apaas --timeout=120s",
            timeout=180,
        )
        if "successfully" in out.lower() or "rolled out" in out.lower():
            print(f"  {color('ok', '✓ memory-service 已恢复')}")
            return True
        else:
            print(f"  {color('warn', f'⚠ 状态: {out.strip()[:200]}')}")
            return True

    async def fix_agi_workers(self, dry_run: bool = True) -> bool:
        """绕过 AGI Worker 的 Easypack 授权检查"""
        print(f"\n{color('bold', '■ 修复 AGI Dev Platform Worker')}")
        workers = [
            "agi-dev-platform-default-worker",
            "agi-dev-platform-import-worker",
            "agi-dev-platform-draft-export-worker",
            "agi-dev-platform-template-analyze-worker",
            "agi-dev-platform-high-latency-worker",
        ]
        ns = "ai-apaas"

        if dry_run:
            print(f"\n  {color('warn', '⚠ DRY-RUN 模式 — 不会执行实际修改')}")
            for w in workers:
                print(f"    Patch: {w} → EASYPACK_SKIP_AUTH=true")
            print(f"\n  使用 --apply 参数实际执行")
            return True

        # --apply 前调用 AI 风险评估
        await self._ai_risk_assess("修复 AGI Worker (绕过 Easypack 授权)", [
            f"kubectl patch deployment <worker> -n {ns} -p '{{...EASYPACK_SKIP_AUTH=true...}}'",
            f"# 影响 {len(workers)} 个 AGI Worker Deployment",
        ])

        for w in workers:
            print(f"  Patching {w}...", end="", flush=True)
            # 检查 Deployment 是否存在
            exists = await self._executor.exec(f"kubectl get deployment {w} -n {ns} --no-headers 2>/dev/null")
            if not exists.strip():
                print(f" {color('warn', '⚠ 未找到')}")
                continue
            patch = (
                '{"spec":{"template":{"spec":{"containers":[{"name":"worker","env":'
                '[{"name":"EASYPACK_SKIP_AUTH","value":"true"}]}]}}}}'
            )
            out = await self._executor.exec(
                f"kubectl patch deployment {w} -n {ns} -p '{patch}'",
                timeout=30,
            )
            if "patched" in out.lower():
                print(f" {color('ok', '✓')}")
            elif "configured" in out.lower():
                print(f" {color('ok', '✓ (已配置)')}")
            else:
                print(f" {color('warn', f'⚠ {out[:80]}')}")

        print(f"\n  {color('info', '等待 Pod 重启...')}")
        await asyncio.sleep(8)
        out = await self._executor.exec(f"kubectl get pods -n {ns} | grep agi-dev-platform")
        for line in out.strip().split('\n'):
            parts = line.split()
            if len(parts) >= 3:
                s = parts[2]
                icon = color("ok", "✓") if s == "Running" else color("err", "✗")
                print(f"    {icon} {parts[1][:50]}: {s}")
        return True

    async def fix_cleanup_jobs(self, dry_run: bool = True) -> bool:
        """清理旧 Job 和 Error Pod"""
        print(f"\n{color('bold', '■ 清理旧 Job / Error Pod')}")

        j_out = await self._executor.exec(
            "kubectl get jobs --all-namespaces --field-selector "
            "status.successful=1 --no-headers 2>/dev/null | wc -l"
        )
        p_out = await self._executor.exec(
            "kubectl get pods --all-namespaces --field-selector "
            "status.phase=Failed --no-headers 2>/dev/null | wc -l"
        )
        print(f"  待清理: {j_out.strip()} 个已完成 Job, {p_out.strip()} 个 Error Pod")

        if dry_run:
            print(f"  {color('warn', '⚠ DRY-RUN 模式')}")
            print(f"  使用 --apply 实际执行")
            return True

        r1 = await self._executor.exec(
            "kubectl delete jobs --all-namespaces --field-selector "
            "status.successful=1 --wait=false", timeout=60
        )
        print(f"  Jobs: {r1.strip()[:100]}")
        r2 = await self._executor.exec(
            "kubectl delete pods --all-namespaces --field-selector "
            "status.phase=Failed --wait=false", timeout=60
        )
        print(f"  Pods: {r2.strip()[:100]}")
        print(f"  {color('ok', '✓ 清理完成')}")
        return True


# ──────────────────────────────────────────────
# Debug 引导向导
# ──────────────────────────────────────────────
class DebugWizard:
    """交互式 Debug 引导"""

    SCENARIOS = [
        ("CrashLoopBackOff — 15 分钟排查流程", "crashloop"),
        ("CrashLoopBackOff — 已知问题匹配", "known_issues"),
        ("Pod 卡在 Pending — 调度问题排查", "pending_pod"),
        ("容器日志持续报错 — 错误模式分析", "error_logs"),
        ("服务通信故障 — 网络排查", "network"),
        ("性能问题 — 慢查询定位", "performance"),
        ("一键诊断 — 扫描全部已知问题", "quick_diagnose"),
    ]

    def __init__(self, executor: RemoteExecutor):
        self._executor = executor

    async def run(self):
        print(f"\n{color('bold', '🧰 K8s Debug 引导工具')}")
        print(f"  {'='*55}")
        print(f"  目标: {SSH_HOST}")
        print(f"  {'='*55}")

        while True:
            print(f"\n{color('bold', '请选择排查场景:')}")
            for i, (name, _) in enumerate(self.SCENARIOS, 1):
                print(f"  {i}. {name}")
            print(f"  0. 退出")

            choice = _safe_input(f"\n  选项 (0-{len(self.SCENARIOS)}): ")
            if choice == '0':
                print(f"\n  {color('ok', '调试结束')}")
                break

            try:
                idx = int(choice) - 1
                if 0 <= idx < len(self.SCENARIOS):
                    handler = getattr(self, f"_{self.SCENARIOS[idx][1]}")
                    await handler()
                else:
                    print(f"  {color('warn', '无效选项')}")
            except (ValueError, IndexError):
                print(f"  {color('warn', '无效选项')}")

    async def _crashloop(self):
        print(f"\n{color('bold', '═ CrashLoopBackOff 排查 ═')}")

        print(f"\n{color('info', 'Step 1: 确认影响范围')}")
        out = await self._executor.exec("kubectl get pods -A | grep CrashLoopBackOff")
        pods = [l for l in out.strip().split('\n') if l.strip()]
        if not pods:
            print(f"  {color('ok', '当前无 CrashLoopBackOff')}")
            return
        for p in pods:
            print(f"  {p}")

        print(f"\n{color('info', 'Step 2: 获取崩溃日志')}")
        for line in pods[:3]:
            parts = line.split()
            ns, name = parts[0], parts[1]
            print(f"\n  {parts[0]}/{parts[1]}:")
            log = await self._executor.kubectl_logs(name, ns, tail=100, previous=True)
            errs = []
            for ll in log.split('\n'):
                if re.search(r'Error|panic|traceback|FATAL|Exception', ll, re.IGNORECASE):
                    errs.append(ll.strip()[:200])
            if errs:
                for el in errs[:8]:
                    print(f"    {color('err', el)}")
            else:
                for ll in log.strip().split('\n')[-3:]:
                    if ll.strip():
                        print(f"    {ll.strip()[:200]}")

        print(f"\n{color('info', 'Step 3: 根因分类')}")
        causes = ['OOMKill', 'ImagePullBackOff', 'Init 容器失败',
                  'Liveness 失败', 'ConfigMap 挂载', 'DNS 解析', '代码 panic']
        for c in causes:
            print(f"    • {c}")

        print(f"\n{color('info', 'Step 4: 匹配已知问题')}")
        for line in pods[:3]:
            name = line.split()[1]
            for sig in KNOWN_ERROR_SIGNATURES:
                if any(p in name for p in sig['match_pods']):
                    print(f"    {sev_color(sig['severity'])} → {sig['name']}")
                    print(f"      修复: {sig['fix_desc']}")

    async def _known_issues(self):
        print(f"\n{color('bold', '═ 已知问题匹配 ═')}")
        print(f"\n  {len(KNOWN_ERROR_SIGNATURES)} 个已知问题签名:")
        for i, sig in enumerate(KNOWN_ERROR_SIGNATURES, 1):
            print(f"  {i}. {sev_color(sig['severity'])} {sig['name']}")
        print(f"  0. 返回")

        choice = _safe_input(f"\n  选择 (0-{len(KNOWN_ERROR_SIGNATURES)}): ")
        if choice == '0':
            return
        try:
            sig = KNOWN_ERROR_SIGNATURES[int(choice) - 1]
        except (ValueError, IndexError):
            print(f"  {color('warn', '无效选项')}")
            return

        print(f"\n  {color('bold', 'Debug: ' + sig['name'])}")
        print(f"  严重: {sig['severity']}")
        print(f"  描述: {sig['description']}")
        print(f"  修复: {sig['fix_desc']}")

        if sig['match_pods']:
            pat = '|'.join(sig['match_pods'])
            out = await self._executor.exec(f"kubectl get pods -A | grep -E '{pat}'")
            if out.strip():
                print(f"\n  {color('info', '相关 Pod:')}")
                for line in out.strip().split('\n')[:3]:
                    print(f"    {line}")
                for line in out.strip().split('\n')[:2]:
                    parts = line.split()
                    if len(parts) >= 4:
                        log = await self._executor.kubectl_logs(parts[1], parts[0], tail=30)
                        print(f"\n  日志 ({parts[0]}/{parts[1]}):")
                        for ll in log.strip().split('\n')[-8:]:
                            if ll.strip():
                                print(f"    {ll.strip()[:200]}")

    async def _pending_pod(self):
        print(f"\n{color('bold', '═ Pod Pending 排查 ═')}")
        out = await self._executor.exec("kubectl get pods -A --field-selector status.phase=Pending")
        if not out.strip():
            print(f"  {color('ok', '无 Pending Pod')}")
            return
        print(f"\n  {out.strip()}")
        for line in out.strip().split('\n'):
            parts = line.split()
            if len(parts) >= 2:
                events = await self._executor.exec(
                    f"kubectl describe pod {parts[1]} -n {parts[0]} "
                    "| grep -A5 Events"
                )
                print(f"  {'─'*40}")
                print(f"  {events.strip()[:500]}")

    async def _error_logs(self):
        print(f"\n{color('bold', '═ 错误日志分析 ═')}")
        svc = _safe_input(f"  服务标签 (如 copilot-engine-api): ", default="")
        ns = _safe_input(f"  命名空间 (默认 ai-apaas): ", default="") or "ai-apaas"
        if not svc:
            return
        out = await self._executor.exec(
            f"kubectl logs -l app={svc} -n {ns} --tail=500 2>/dev/null "
            "| grep -iE 'error|warn|fail|timeout|exception|panic' "
            "| sort | uniq -c | sort -rn | head -20",
            timeout=60,
        )
        if out.strip():
            print(f"\n  错误模式统计:")
            for line in out.strip().split('\n')[:15]:
                print(f"    {line[:150]}")
        else:
            print(f"  {color('ok', '未发现错误模式')}")

    async def _network(self):
        print(f"\n{color('bold', '═ 服务通信排查 ═')}")
        src = _safe_input(f"  源 Pod 名前缀: ", default="")
        dst = _safe_input(f"  目标服务名: ", default="")
        ns = _safe_input(f"  命名空间 (默认 ai-apaas): ", default="") or "ai-apaas"
        if not src or not dst:
            return
        pod_cmd = f"kubectl get pods -n {ns} | grep {src} | head -1 | awk '{{print $1}}'"
        print(f"\n  {color('info', 'DNS 解析:')}")
        dns = await self._executor.exec(
            f"kubectl exec -it $({pod_cmd}) -n {ns} -- "
            f"nslookup {dst}.{ns}.svc.cluster.local 2>&1 | head -10",
            timeout=30,
        )
        print(f"    {dns.strip()[:300]}")
        print(f"\n  {color('info', '连通性:')}")
        curl = await self._executor.exec(
            f"kubectl exec -it $({pod_cmd}) -n {ns} -- "
            f"curl -s -o /dev/null -w '%{{http_code}} %{{time_total}}s' "
            f"http://{dst}.{ns}.svc.cluster.local 2>&1",
            timeout=30,
        )
        print(f"    {curl.strip()[:200]}")
        print(f"\n  {color('info', 'Endpoints:')}")
        ep = await self._executor.exec(f"kubectl get endpoints {dst} -n {ns} 2>/dev/null")
        print(f"    {ep.strip()[:200]}")

    async def _performance(self):
        print(f"\n{color('bold', '═ 性能排查 ═')}")
        print(f"  1. PostgreSQL 慢查询 (>5s)")
        print(f"  2. Redis 慢查询")
        print(f"  3. ES 热点线程")
        choice = _safe_input(f"  选择 (1-3): ", default="1")
        if choice == '1':
            out = await self._executor.exec(
                'kubectl exec -it postgresql-pgpool-ha-postgresql-ha-pgpool-0 -n default -- '
                'psql -c "SELECT pid, now() - pg_stat_activity.query_start AS duration, '
                'query, state FROM pg_stat_activity WHERE state != \'idle\' '
                'AND now() - pg_stat_activity.query_start > interval \'5 seconds\' '
                'ORDER BY duration DESC;" 2>&1',
                timeout=30,
            )
            print(f"\n  {out.strip()[:1200]}")
        elif choice == '2':
            out = await self._executor.exec(
                "kubectl exec -it redis-sentinel-0 -n default -- "
                "redis-cli -p 6379 SLOWLOG GET 20 2>&1",
                timeout=30,
            )
            print(f"\n  {out.strip()[:1000]}")
        elif choice == '3':
            es_pod = await self._find_es_pod()
            if es_pod.strip():
                out = await self._executor.exec(
                    f"kubectl exec {es_pod.strip()} -n default -- "
                    "curl -s 'localhost:9200/_nodes/hot_threads' 2>&1",
                    timeout=30,
                )
                print(f"\n  {out.strip()[:1000]}")

    async def _quick_diagnose(self):
        """一键扫描所有 Pod 匹配已知错误"""
        print(f"\n{color('bold', '═ 一键诊断 ═')}")
        print(f"  正在扫描所有 Pod 匹配已知错误签名...\n")

        all_pods = await self._executor.exec("kubectl get pods -A | tail -200")
        found = False
        for sig in KNOWN_ERROR_SIGNATURES:
            for mp in sig['match_pods']:
                for line in all_pods.split('\n'):
                    if mp in line:
                        parts = line.strip().split()
                        if len(parts) >= 4:
                            print(f"  {sev_color(sig['severity'])} {parts[0]}/{parts[1]}")
                            print(f"    → {sig['name']}")
                            print(f"    → {sig['fix_desc']}")
                            found = True
        if not found:
            print(f"  {color('ok', '✓ 未匹配到已知问题')}")


# ──────────────────────────────────────────────
# 工具函数 — 给 RemoteExecutor 加 kubectl 快捷方法
# ──────────────────────────────────────────────
async def _kubectl_get(self, resource, namespace="", extra=""):
    ns_flag = f"-n {namespace}" if namespace else "-A"
    return await self.exec(f"kubectl get {resource} {ns_flag} {extra}")

async def _kubectl_logs(self, pod, namespace, tail=100, previous=False):
    prev = "--previous" if previous else ""
    return await self.exec(
        f"kubectl logs {pod} -n {namespace} --tail={tail} {prev}", timeout=60
    )

RemoteExecutor.kubectl_get = _kubectl_get
RemoteExecutor.kubectl_logs = _kubectl_logs


# ──────────────────────────────────────────────
# 报告生成器
# ──────────────────────────────────────────────
class ReportGenerator:
    """生成结构化运维报告 (Markdown)"""

    @staticmethod
    def generate(findings: list, analysis: list = None, check_type: str = "检查") -> str:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            f"# K8s 集群运维报告",
            f"",
            f"**生成时间**: {ts}",
            f"**检查类型**: {check_type}",
            f"**目标服务器**: {SSH_HOST} (10.36.250.28)",
            f"",
            f"---",
            f"",
            f"## 检查结果汇总",
            f"",
        ]
        cnt = {"err": 0, "warn": 0, "ok": 0}
        for f in findings:
            if f["severity"] in cnt:
                cnt[f["severity"]] += 1

        lines.append(f"| 级别 | 数量 |")
        lines.append(f"|------|------|")
        lines.append(f"| ❌ 异常 | {cnt['err']} |")
        lines.append(f"| ⚠️ 警告 | {cnt['warn']} |")
        lines.append(f"| ✅ 正常 | {cnt['ok']} |")
        lines.append(f"")

        if analysis:
            lines.append(f"## 异常 Pod 分析")
            lines.append(f"")
            lines.append(f"| Pod | 状态 | 重启 | 匹配问题 |")
            lines.append(f"|-----|------|------|---------|")
            for p in analysis:
                issues = "; ".join(m['name'] for m in p.get('matched_issues', [])) or "未匹配"
                lines.append(f"| {p['namespace']}/{p['name']} | {p['status']} | {p['restarts']} | {issues} |")
            lines.append(f"")

        lines.append(f"## 详细发现")
        lines.append(f"")
        for f in findings:
            icon = {"err": "❌", "warn": "⚠️", "ok": "✅"}.get(f["severity"], "📋")
            check_name = f['check']
            status = f['status']
            detail = f['detail']
            lines.append(f"### {icon} {check_name}")
            lines.append(f"")
            lines.append(f"- **状态**: {status}")
            if detail:
                lines.append(f"- **详情**: {detail}")
            lines.append(f"")

        lines.append(f"---")
        lines.append(f"*报告由 K8s 运维自动化工具 (k8s_ops_automation.py) 自动生成*")
        return '\n'.join(lines)


# ──────────────────────────────────────────────
# 主入口
# ──────────────────────────────────────────────
async def main():
    import argparse
    parser = argparse.ArgumentParser(
        description="K8s 单节点集群运维自动化工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            使用示例:
              %(prog)s --check                      快速健康检查（日常巡检）
              %(prog)s --full-check                 全量检查（周巡检）
              %(prog)s --analyze                    深度分析异常 Pod
              %(prog)s --report                     生成完整运维报告
              %(prog)s --debug                      交互式 Debug 引导
              %(prog)s --fix memory                 修复 memory-service (DRY RUN)
              %(prog)s --fix memory --apply          实际执行修复
              %(prog)s --fix agi                    绕过 AGI Worker 授权检查
              %(prog)s --fix cleanup                清理旧 Job/Error Pod
        """),
    )
    parser.add_argument("--check", action="store_true", help="快速健康检查（日常巡检）")
    parser.add_argument("--full-check", action="store_true", help="全量检查（周巡检）")
    parser.add_argument("--analyze", action="store_true", help="深度分析异常 Pod 日志")
    parser.add_argument("--debug", action="store_true", help="交互式 Debug 引导")
    parser.add_argument("--report", action="store_true", help="生成完整运维报告")
    parser.add_argument("--fix", type=str, choices=["memory", "agi", "cleanup"],
                        help="执行修复操作")
    parser.add_argument("--apply", action="store_true",
                        help="实际执行修复（默认 dry-run）")
    parser.add_argument("--output", type=str, default="",
                        help="报告输出文件路径")
    parser.add_argument("--host", default=SSH_HOST,
                        help=f"SSH 目标主机 (默认 {SSH_HOST})")
    parser.add_argument("--user", default=SSH_USER,
                        help=f"SSH 用户名 (默认 {SSH_USER})")
    # ── 环境侦测 ──
    parser.add_argument("--env-info",         action="store_true", help="环境信息：网络架构与服务器清单")
    parser.add_argument("--sys-info",         action="store_true", help="系统平台信息：OS、软件、监控")
    parser.add_argument("--k8s-topology",     action="store_true", help="K8s 服务拓扑：节点/Pod/Service/Ingress")
    parser.add_argument("--dataflow",         action="store_true", help="端到端 Copilot 请求全链路实时状态")
    # ── 中间件深度检查 ──
    parser.add_argument("--middleware-check", action="store_true", help="中间件深度检查：Redis/PG/HTTP探活")
    # ── AI 增强 ──
    parser.add_argument("--ai-diagnose", action="store_true",
                        help="AI 智能诊断：从 stdin 读取报错文本，输出诊断报告+修复命令")
    parser.add_argument("--ai-summarize", type=str, metavar="POD",
                        help="AI 日志摘要：采集指定 Pod 的最新日志并生成 AI 摘要（格式: namespace/podname）")
    parser.add_argument("--ai-status", action="store_true",
                        help="检查 AI 模块配置状态")
    parser.add_argument("--exec-cmd", type=str, metavar="CMD",
                        help="通过 RemoteExecutor 在目标服务器执行单条命令（用于 AI 建议命令执行）")
    parser.add_argument("--check-json", action="store_true",
                        help="快速巡检并将 findings 以 JSON 格式输出到 stdout（供 Web UI 动态修复面板使用）")

    args = parser.parse_args()

    executor = RemoteExecutor(host=args.host, username=args.user)

    try:
        # ── AI 状态检查（无需连接服务器）──
        if args.ai_status:
            if _AI_AVAILABLE:
                c = _ai.get_client()
                print(f"{color('ok', '✅ AI 模块已就绪')}")
                print(f"   模型: {c.model}")
                print(f"   端点: {c.base_url}")
            elif _ai is not None:
                print(f"{color('warn', '⚠ AI 模块已加载，但 API Key 未配置')}")
                print(f"   请设置环境变量: BAIDU_LLM_API_KEY=<your-key>")
                print(f"   或创建 .ai_config.json: {{\"api_key\": \"...\"}}")
            else:
                print(f"{color('err', '❌ AI 模块不可用（ai_client.py 未找到）')}")
                print(f"   请将 ai_client.py 放在与本脚本相同目录下")
            return

        # ── 远程命令执行（AI 建议命令直接执行）──
        if args.exec_cmd:
            cmd = args.exec_cmd.strip()
            print(f"{color('bold', f'[EXEC] $ {cmd}')}")
            try:
                await executor.connect()
                result = await executor.exec(cmd)
                print(result)
            except Exception as e:
                print(f"{color('err', f'[EXEC ERROR] {e}')}")
                sys.exit(1)
            return

        # ── JSON 格式巡检（Web UI 动态修复面板）──
        if args.check_json:
            checker = HealthChecker(executor)
            try:
                await checker.quick_check()
            except Exception as e:
                print(json.dumps({"error": str(e), "findings": []}, ensure_ascii=False))
                return
            # 仅输出 err/warn，按优先级排序：err 先于 warn
            priority = {"err": 0, "warn": 1, "ok": 2}
            findings = sorted(
                [f for f in checker.findings if f["severity"] in ("err", "warn")],
                key=lambda x: priority.get(x["severity"], 9)
            )
            print(json.dumps({"findings": findings}, ensure_ascii=False))
            return

        # ── AI 智能诊断（无需连接服务器）──
        if args.ai_diagnose:
            print(f"\n{color('bold', '🤖 AI 智能诊断')}")
            print(f"  {'='*50}")
            if not _AI_AVAILABLE:
                print(f"  {color('err', '❌ AI 未配置，请先运行 --ai-status 查看配置说明')}")
                return
            if sys.stdin.isatty():
                print(f"  {color('info', '请粘贴报错内容，完成后输入空行 + Ctrl+D (Linux/Mac) 或 Ctrl+Z+Enter (Windows):')}\n")
            lines = []
            try:
                for line in sys.stdin:
                    lines.append(line)
            except EOFError:
                pass
            error_text = "".join(lines).strip()
            if not error_text:
                print(f"  {color('warn', '⚠ 未读到输入内容，请从 stdin 输入报错文本')}")
                return
            print(f"\n  {color('cyan', '📋 已接收 ' + str(len(error_text)) + ' 字符，AI 分析中...')}\n")
            print(f"{color('cyan', '── AI 诊断报告 ──────────────────────────────────')}")
            for chunk in _ai.diagnose_error_stream(error_text):
                print(chunk, end="", flush=True)
            print(f"\n{color('cyan', '─────────────────────────────────────────────────')}\n")
            return

        # ── AI 日志摘要（需要连接服务器）──
        if args.ai_summarize:
            print(f"\n{color('bold', '🤖 AI 日志摘要')}")
            print(f"  {'='*50}")
            if not _AI_AVAILABLE:
                print(f"  {color('err', '❌ AI 未配置')}")
                return
            parts = args.ai_summarize.split("/", 1)
            if len(parts) != 2:
                print(f"  {color('err', '❌ 格式错误，应为: namespace/pod-name-prefix')}")
                return
            ns, pod_prefix = parts
            print(f"  {color('info', f'采集 {ns}/{pod_prefix} 的日志...')}")
            pod_name_out = await executor.exec(
                f"kubectl get pods -n {ns} --no-headers 2>/dev/null | grep '{pod_prefix}' | awk '{{print $1}}' | head -1"
            )
            pod_name = pod_name_out.strip()
            if not pod_name:
                print(f"  {color('err', f'❌ 未找到匹配 {pod_prefix} 的 Pod')}")
                return
            log_data = await executor.kubectl_logs(pod_name, ns, tail=300)
            print(f"  {color('info', f'日志采集完成 ({len(log_data)} 字节)，AI 分析中...')}\n")
            print(f"{color('cyan', '── AI 日志摘要 ──────────────────────────────────')}")
            result = _ai.summarize_logs(pod_name, log_data, namespace=ns)
            print(result)
            print(f"{color('cyan', '─────────────────────────────────────────────────')}\n")
            return

        # ── 快速检查 ──
        if args.check:
            print(f"\n{color('bold', '🔍 K8s 日常健康检查')}")
            print(f"  {'='*50}")
            checker = HealthChecker(executor)
            await checker.quick_check()

            errs = [f for f in checker.findings if f['severity'] == 'err']
            warns = [f for f in checker.findings if f['severity'] == 'warn']
            print(f"\n{color('bold', '═ 汇总 ═')}")
            if errs:
                print(f"  {color('err', f'✗ {len(errs)} 个异常')}")
            if warns:
                print(f"  {color('warn', f'⚠ {len(warns)} 个警告')}")
            if not errs and not warns:
                print(f"  {color('ok', '✓ 全部正常')}")

            if args.output:
                r = ReportGenerator.generate(checker.findings, check_type="日常检查")
                with open(args.output, 'w', encoding='utf-8') as f:
                    f.write(r)
                print(f"\n  {color('ok', f'报告已保存: {args.output}')}")

        # ── 全量检查 ──
        elif args.full_check:
            print(f"\n{color('bold', '📊 K8s 全量周巡检')}")
            print(f"  {'='*50}")
            checker = HealthChecker(executor)
            await checker.full_check()
            analyzer = LogAnalyzer(executor)
            analysis = await analyzer.analyze_abnormal_pods()
            if args.output:
                r = ReportGenerator.generate(checker.findings, analysis, "全量周巡检")
                with open(args.output, 'w', encoding='utf-8') as f:
                    f.write(r)
                print(f"\n  {color('ok', f'报告已保存: {args.output}')}")

        # ── 深度分析 ──
        elif args.analyze:
            print(f"\n{color('bold', '🔬 K8s 深度日志分析')}")
            print(f"  {'='*50}")
            analyzer = LogAnalyzer(executor)
            await analyzer.analyze_abnormal_pods()

        # ── Debug 引导 ──
        elif args.debug:
            wizard = DebugWizard(executor)
            await wizard.run()

        # ── 修复操作 ──
        elif args.fix:
            fixer = FixRunner(executor)
            dry_run = not args.apply
            if args.fix == "memory":
                await fixer.fix_memory_service(dry_run=dry_run)
            elif args.fix == "agi":
                await fixer.fix_agi_workers(dry_run=dry_run)
            elif args.fix == "cleanup":
                await fixer.fix_cleanup_jobs(dry_run=dry_run)

        # ── 报告 ──
        elif args.report:
            print(f"\n{color('bold', '📋 生成完整运维报告')}")
            print(f"  {'='*50}")
            checker = HealthChecker(executor)
            await checker.full_check()
            analyzer = LogAnalyzer(executor)
            analysis = await analyzer.analyze_abnormal_pods()
            fname = args.output or f"ops_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
            r = ReportGenerator.generate(checker.findings, analysis, "全量运维报告")
            with open(fname, 'w', encoding='utf-8') as f:
                f.write(r)
            print(f"\n  {color('ok', f'✅ 报告已保存: {fname}')}")

        else:
            parser.print_help()

        # ── 环境侦测 ──
        if args.env_info:
            print(f"\n{color('bold', '🌐 K8s 环境信息侦测')}")
            print(f"  {'='*50}")
            inspector = EnvInspector(executor)
            await inspector.env_info()

        elif args.sys_info:
            print(f"\n{color('bold', '🖥️  系统平台信息侦测')}")
            print(f"  {'='*50}")
            inspector = EnvInspector(executor)
            await inspector.sys_info()

        elif args.k8s_topology:
            print(f"\n{color('bold', '⎈  K8s 服务拓扑全景')}")
            print(f"  {'='*50}")
            inspector = EnvInspector(executor)
            await inspector.k8s_topology()

        elif args.dataflow:
            print(f"\n{color('bold', '🔗 端到端数据全链路')}")
            print(f"  {'='*50}")
            inspector = EnvInspector(executor)
            await inspector.dataflow()

        elif args.middleware_check:
            print(f"\n{color('bold', '🔧 中间件深度检查')}")
            print(f"  {'='*50}")
            checker = HealthChecker(executor)
            mw = MiddlewareChecker(executor, checker)
            await mw.check_redis()
            await mw.check_postgres()
            await mw.check_http_probes()
            mw.suppress_dependent_alerts()
            errs = [f for f in checker.findings if f['severity'] == 'err']
            warns = [f for f in checker.findings if f['severity'] == 'warn']
            print(f"\n{color('bold', '═ 汇总 ═')}")
            if errs:
                print(f"  {color('err', f'✗ {len(errs)} 个异常')}")
            if warns:
                print(f"  {color('warn', f'⚠ {len(warns)} 个警告')}")
            if not errs and not warns:
                print(f"  {color('ok', '✓ 中间件全部正常')}")

    finally:
        await executor.close()


if __name__ == "__main__":
    asyncio.run(main())