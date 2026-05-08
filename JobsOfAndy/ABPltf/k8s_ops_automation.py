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

# ──────────────────────────────────────────────
# 配置
# ──────────────────────────────────────────────
SSH_HOST = os.environ.get("SSH_HOST", "gzbh-intel023.gzbh")
SSH_USER = os.environ.get("SSH_USER", "buanan")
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
        try:
            from cdp_relay_client import CdpRelayClient, CDPError
            self._client = CdpRelayClient()
            await self._client.__aenter__()
            if not await self._client.check_page_ready():
                print(f"\n{color('err', '❌ CDP 页面未就绪。请确保:')}")
                print(f"   1. Chrome 已打开远程调试端口 (localhost:9222)")
                print(f"   2. WebRelay 页面已打开 (webrelay.weiyun.baidu.com)")
                print(f"   3. 已完成登录 + relay 密码认证")
                print(f"   4. 在 WebRelay 页面右下方点击「连接」按钮建立隧道\n")
                return False
            await self._client.create_terminal()
            ok = await self._client.ssh(
                host=self.host, username=self.username, password=self._password
            )
            if ok:
                self._connected = True
                return True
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
            print(f"{color('warn', f'[!] 命令执行异常: {e}')}")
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
        self.exec = executor
        self.findings = []

    def _add(self, severity: str, check: str, status: str, detail: str = ""):
        self.findings.append({
            "severity": severity, "check": check,
            "status": status, "detail": detail[:300],
        })

    async def check_node(self):
        print(f"\n{color('bold', '■ 节点状态')}")
        out = await self.exec("kubectl get nodes -o wide")
        if "Ready" in out and "NotReady" not in out:
            self._add("ok", "节点状态", "正常")
            print(f"  {color('ok', '✓')} 节点 Ready")
            for line in out.strip().split('\n'):
                print(f"    {line}")
        else:
            self._add("err", "节点状态", "异常")
            print(f"  {color('err', '✗')} 节点异常")
            print(f"    {out.strip()[:200]}")

        out = await self.exec("uptime")
        m = re.search(r'load average: ([\d.]+)', out)
        if m:
            load = float(m.group(1))
            status = "正常" if load < 64 else "过高"
            sev = "ok" if load < 64 else "warn"
            self._add(sev, "CPU 负载 (15min)", f"{load:.1f}/96", status)
            icon = color("ok", "✓") if sev == "ok" else color("warn", "⚠")
            print(f"  {icon} CPU 负载: {load:.1f}/96 核")

        out = await self.exec("free -h | grep Mem")
        parts = out.strip().split()
        if len(parts) >= 3:
            pct = parts[2] if len(parts) > 2 else "?"
            print(f"  {color('ok', '✓')} 内存已用: {pct}")
            self._add("ok", "内存使用", "正常", pct)

        out = await self.exec("kubectl get pods -A --no-headers | wc -l")
        print(f"  {color('info', 'ℹ')} Pod 总数: {out.strip()}")

    async def check_abnormal_pods(self):
        print(f"\n{color('bold', '■ 异常 Pod 检查')}")
        out = await self.exec(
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

        out = await self.exec(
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
        out = await self.exec(
            "kubectl get pods -A -o go-template="
            "'{{range .items}}{{.metadata.namespace}}/{{.metadata.name}} "
            "{{range .status.containerStatuses}}{{.restartCount}}{{\" \"}}{{- end}}{{\"\\n\"}}{{end}}' "
            "| sort -k2 -rn | head -10"
        )
        lines = [l for l in out.strip().split('\n') if l.strip()]
        if lines:
            any_high = False
            for line in lines:
                parts = line.strip().split()
                if len(parts) >= 2:
                    try:
                        count = int(parts[-1])
                        if count > 100:
                            sev = "err" if count > 1000 else "warn"
                            self._add(sev, f"重启过多: {parts[0]}", f"{count} 次")
                            icon = color("err", "✗") if count > 1000 else color("warn", "⚠")
                            print(f"  {icon} {line}")
                            any_high = True
                            continue
                    except ValueError:
                        pass
                if not any_high:
                    print(f"    {line}")
            if not any_high:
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
            out = await self.exec(f"df -h {mp} 2>/dev/null | tail -1")
            parts = out.strip().split()
            if len(parts) >= 5:
                pct_str = parts[4].rstrip('%')
                try:
                    pct = int(pct_str)
                    if pct >= threshold:
                        self._add("err", f"磁盘 {label} ({mp})", f"{pct}%")
                        print(f"  {color('err', f'✗ {label} ({mp}): {parts[3]} 已用 {parts[4]}')}")
                    elif pct >= threshold * 0.9:
                        self._add("warn", f"磁盘 {label} ({mp})", f"{pct}%")
                        print(f"  {color('warn', f'⚠ {label} ({mp}): {parts[3]} 已用 {parts[4]}')}")
                    else:
                        self._add("ok", f"磁盘 {label} ({mp})", f"{pct}%")
                        print(f"  {color('ok', f'✓ {label} ({mp}): {parts[3]} 已用 {parts[4]}')}")
                except ValueError:
                    print(f"    {mp}: {out.strip()[:80]}")

    async def check_events(self):
        print(f"\n{color('bold', '■ K8s Warning 事件')}")
        out = await self.exec(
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
        out = await self.exec(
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

    async def quick_check(self):
        """日常快速检查"""
        await self.check_node()
        await self.check_abnormal_pods()
        await self.check_restarts()
        await self.check_disk()
        await self.check_gpu()

    async def full_check(self):
        """全量检查（周巡检）"""
        await self.quick_check()
        await self.check_events()

        print(f"\n{color('bold', '■ ES 集群健康')}")
        es_pod = await self.exec(
            "kubectl get pods -n default -l app=elasticsearch-7 "
            "-o jsonpath='{.items[0].metadata.name}' 2>/dev/null"
        )
        es_pod = es_pod.strip()
        if es_pod:
            out = await self.exec(
                f"kubectl exec {es_pod} -n default -- "
                "curl -s 'localhost:9200/_cluster/health?pretty' 2>/dev/null",
                timeout=15,
            )
            if out.strip():
                try:
                    h = json.loads(out)
                    s = h.get("status", "unknown")
                    sev = "ok" if s == "green" else ("warn" if s == "yellow" else "err")
                    icon = color("ok", "✓") if sev == "ok" else color("warn", "⚠")
                    print(f"  {icon} 状态: {s.upper()}")
                    print(f"    节点: {h.get('number_of_nodes')}, "
                          f"分片: {h.get('active_shards')}, "
                          f"未分配: {h.get('unassigned_shards')}")
                    self._add(sev, "ES 集群健康", s.upper())
                except json.JSONDecodeError:
                    print(f"    {out[:200]}")
            else:
                print(f"  {color('warn', '⚠ ES 状态获取失败')}")
        else:
            print(f"  {color('warn', '⚠ ES Pod 未找到')}")

        print(f"\n{color('bold', '■ Redis 状态')}")
        out = await self.exec(
            "kubectl get pods -n default -l app=redis-sentinel --no-headers 2>/dev/null | wc -l"
        )
        print(f"  Sentinel Pod 数: {out.strip()}")
        self._add("ok", "Redis Sentinel", f"{out.strip()} 节点")

        print(f"\n{color('bold', '■ PostgreSQL 状态')}")
        out = await self.exec(
            "kubectl get pods -n default -l app=postgresql-pgpool-ha "
            "--no-headers 2>/dev/null | head -3"
        )
        if out.strip():
            for line in out.strip().split('\n')[:3]:
                print(f"    {line}")
            self._add("ok", "PostgreSQL", "正常")
        else:
            print(f"  {color('warn', '⚠ PostgreSQL Pod 未找到')}")

        print(f"\n{color('bold', '■ 证书过期检查')}")
        out = await self.exec(
            "kubeadm certs check-expiration 2>/dev/null | head -10 "
            "|| echo 'kubeadm not available'",
            timeout=15,
        )
        for line in out.strip().split('\n')[:5]:
            print(f"    {line}")


# ──────────────────────────────────────────────
# 日志分析引擎
# ──────────────────────────────────────────────
class LogAnalyzer:
    """日志采集与已知错误签名匹配"""

    def __init__(self, executor: RemoteExecutor):
        self.exec = executor

    async def analyze_abnormal_pods(self) -> list:
        """深度分析异常 Pod，匹配已知错误签名"""
        print(f"\n{color('bold', '■ 深度日志分析')}")

        out = await self.exec(
            "kubectl get pods -A | grep -E 'CrashLoopBackOff|Error'"
        )
        abnormal = []
        for line in out.strip().split('\n'):
            parts = line.strip().split()
            if len(parts) >= 4:
                abnormal.append({
                    "namespace": parts[0],
                    "name": parts[1],
                    "status": parts[2],
                    "restarts": parts[3],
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
                log_data = await self.exec.kubectl_logs(
                    pod['name'], pod['namespace'], tail=200, previous=True
                )
            if not log_data.strip():
                log_data = await self.exec.kubectl_logs(
                    pod['name'], pod['namespace'], tail=100
                )

            # 匹配已知错误签名
            matched = []
            for sig in KNOWN_ERROR_SIGNATURES:
                if any(p in pod['name'] for p in sig['match_pods']):
                    if re.search(sig['pattern'], log_data, re.IGNORECASE):
                        matched.append(sig)

            # 未匹配到已知签名 → 通用错误提取
            if not matched:
                for kw in ['Error', 'panic', 'traceback', 'Traceback',
                           'FATAL', 'OOMKill', 'Exception', 'CRITICAL']:
                    if kw in log_data:
                        matched.append({
                            "id": "UNKNOWN",
                            "name": f"未分类错误 (含 '{kw}')",
                            "severity": "P2",
                            "fix_action": None,
                            "fix_desc": "需人工分析日志确认根因",
                        })
                        break

            pod_result = {**pod, "matched_issues": matched, "log_excerpt": log_data[:800]}
            results.append(pod_result)

            if matched:
                for m in matched:
                    print(f"    {sev_color(m['severity'])} {color('bold', m['name'])}")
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
# 修复执行器（默认 DRY-RUN 保护）
# ──────────────────────────────────────────────
class FixRunner:
    """执行已知问题的修复操作"""

    def __init__(self, executor: RemoteExecutor):
        self.exec = executor

    async def fix_memory_service(self, dry_run: bool = True) -> bool:
        """修复 memory-service ES 别名冲突"""
        print(f"\n{color('bold', '■ 修复 memory-service (ES 别名冲突)')}")

        # Step 1
        print(f"\n  {color('info', 'Step 1: 检查 ES 索引状态')}")
        es_pod = await self.exec(
            "kubectl get pods -n default -l app=elasticsearch-7 "
            "-o jsonpath='{.items[0].metadata.name}' 2>/dev/null"
        )
        es_pod = es_pod.strip()
        if not es_pod:
            print(f"  {color('err', '✗ ES Pod 未找到')}")
            return False

        count_out = await self.exec(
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
        alias_out = await self.exec(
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

        # Step 2: 删除
        print(f"\n  {color('info', 'Step 2: 删除冲突索引')}")
        if doc_count > 0:
            print(f"  {color('warn', f'⚠ 索引有 {doc_count} 条数据')}")
            confirm = input(f"  确认删除? (yes/no): ").strip().lower()
            if confirm != 'yes':
                print(f"  {color('warn', '已取消')}")
                return False

        del_out = await self.exec(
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
        out = await self.exec(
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

        for w in workers:
            print(f"  Patching {w}...", end="", flush=True)
            # 检查 Deployment 是否存在
            exists = await self.exec(f"kubectl get deployment {w} -n {ns} --no-headers 2>/dev/null")
            if not exists.strip():
                print(f" {color('warn', '⚠ 未找到')}")
                continue
            patch = (
                '{"spec":{"template":{"spec":{"containers":[{"name":"worker","env":'
                '[{"name":"EASYPACK_SKIP_AUTH","value":"true"}]}]}}}}'
            )
            out = await self.exec(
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
        out = await self.exec(f"kubectl get pods -n {ns} | grep agi-dev-platform")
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

        j_out = await self.exec(
            "kubectl get jobs --all-namespaces --field-selector "
            "status.successful=1 --no-headers 2>/dev/null | wc -l"
        )
        p_out = await self.exec(
            "kubectl get pods --all-namespaces --field-selector "
            "status.phase=Failed --no-headers 2>/dev/null | wc -l"
        )
        print(f"  待清理: {j_out.strip()} 个已完成 Job, {p_out.strip()} 个 Error Pod")

        if dry_run:
            print(f"  {color('warn', '⚠ DRY-RUN 模式')}")
            print(f"  使用 --apply 实际执行")
            return True

        r1 = await self.exec(
            "kubectl delete jobs --all-namespaces --field-selector "
            "status.successful=1 --wait=false", timeout=60
        )
        print(f"  Jobs: {r1.strip()[:100]}")
        r2 = await self.exec(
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
        self.exec = executor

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

            choice = input(f"\n  选项 (0-{len(self.SCENARIOS)}): ").strip()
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
        out = await self.exec("kubectl get pods -A | grep CrashLoopBackOff")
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
            log = await self.exec.kubectl_logs(name, ns, tail=100, previous=True)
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

        choice = input(f"\n  选择 (0-{len(KNOWN_ERROR_SIGNATURES)}): ").strip()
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
            out = await self.exec(f"kubectl get pods -A | grep -E '{pat}'")
            if out.strip():
                print(f"\n  {color('info', '相关 Pod:')}")
                for line in out.strip().split('\n')[:3]:
                    print(f"    {line}")
                for line in out.strip().split('\n')[:2]:
                    parts = line.split()
                    if len(parts) >= 4:
                        log = await self.exec.kubectl_logs(parts[1], parts[0], tail=30)
                        print(f"\n  日志 ({parts[0]}/{parts[1]}):")
                        for ll in log.strip().split('\n')[-8:]:
                            if ll.strip():
                                print(f"    {ll.strip()[:200]}")

    async def _pending_pod(self):
        print(f"\n{color('bold', '═ Pod Pending 排查 ═')}")
        out = await self.exec("kubectl get pods -A --field-selector status.phase=Pending")
        if not out.strip():
            print(f"  {color('ok', '无 Pending Pod')}")
            return
        print(f"\n  {out.strip()}")
        for line in out.strip().split('\n'):
            parts = line.split()
            if len(parts) >= 2:
                events = await self.exec(
                    f"kubectl describe pod {parts[1]} -n {parts[0]} "
                    "| grep -A5 Events"
                )
                print(f"  {'─'*40}")
                print(f"  {events.strip()[:500]}")

    async def _error_logs(self):
        print(f"\n{color('bold', '═ 错误日志分析 ═')}")
        svc = input(f"  服务标签 (如 copilot-engine-api): ").strip()
        ns = input(f"  命名空间 (默认 ai-apaas): ").strip() or "ai-apaas"
        if not svc:
            return
        out = await self.exec(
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
        src = input(f"  源 Pod 名前缀: ").strip()
        dst = input(f"  目标服务名: ").strip()
        ns = input(f"  命名空间 (默认 ai-apaas): ").strip() or "ai-apaas"
        if not src or not dst:
            return
        pod_cmd = f"kubectl get pods -n {ns} | grep {src} | head -1 | awk '{{print $1}}'"
        print(f"\n  {color('info', 'DNS 解析:')}")
        dns = await self.exec(
            f"kubectl exec -it $({pod_cmd}) -n {ns} -- "
            f"nslookup {dst}.{ns}.svc.cluster.local 2>&1 | head -10",
            timeout=30,
        )
        print(f"    {dns.strip()[:300]}")
        print(f"\n  {color('info', '连通性:')}")
        curl = await self.exec(
            f"kubectl exec -it $({pod_cmd}) -n {ns} -- "
            f"curl -s -o /dev/null -w '%{{http_code}} %{{time_total}}s' "
            f"http://{dst}.{ns}.svc.cluster.local 2>&1",
            timeout=30,
        )
        print(f"    {curl.strip()[:200]}")
        print(f"\n  {color('info', 'Endpoints:')}")
        ep = await self.exec(f"kubectl get endpoints {dst} -n {ns} 2>/dev/null")
        print(f"    {ep.strip()[:200]}")

    async def _performance(self):
        print(f"\n{color('bold', '═ 性能排查 ═')}")
        print(f"  1. PostgreSQL 慢查询 (>5s)")
        print(f"  2. Redis 慢查询")
        print(f"  3. ES 热点线程")
        choice = input(f"  选择 (1-3): ").strip()
        if choice == '1':
            out = await self.exec(
                'kubectl exec -it postgresql-pgpool-ha-postgresql-ha-pgpool-0 -n default -- '
                'psql -c "SELECT pid, now() - pg_stat_activity.query_start AS duration, '
                'query, state FROM pg_stat_activity WHERE state != \'idle\' '
                'AND now() - pg_stat_activity.query_start > interval \'5 seconds\' '
                'ORDER BY duration DESC;" 2>&1',
                timeout=30,
            )
            print(f"\n  {out.strip()[:1200]}")
        elif choice == '2':
            out = await self.exec(
                "kubectl exec -it redis-sentinel-0 -n default -- "
                "redis-cli -p 6379 SLOWLOG GET 20 2>&1",
                timeout=30,
            )
            print(f"\n  {out.strip()[:1000]}")
        elif choice == '3':
            es_pod = await self.exec(
                "kubectl get pods -n default -l app=elasticsearch-7 "
                "-o jsonpath='{.items[0].metadata.name}' 2>/dev/null"
            )
            if es_pod.strip():
                out = await self.exec(
                    f"kubectl exec {es_pod.strip()} -n default -- "
                    "curl -s 'localhost:9200/_nodes/hot_threads' 2>&1",
                    timeout=30,
                )
                print(f"\n  {out.strip()[:1000]}")

    async def _quick_diagnose(self):
        """一键扫描所有 Pod 匹配已知错误"""
        print(f"\n{color('bold', '═ 一键诊断 ═')}")
        print(f"  正在扫描所有 Pod 匹配已知错误签名...\n")

        all_pods = await self.exec("kubectl get pods -A | tail -200")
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

    args = parser.parse_args()

    executor = RemoteExecutor(host=args.host, username=args.user)

    try:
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

    finally:
        await executor.close()


if __name__ == "__main__":
    asyncio.run(main())