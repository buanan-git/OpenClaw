#!/usr/bin/env python3
"""
feishu_relay.py — 飞书 IM ↔ Claude Code 双向中继 (ConPTY 持久会话模式)

启动一个持久 ConPTY Claude 会话，飞书消息写入 stdin，
检测 ❯ 提示符判断回复结束，提取回复内容发回飞书。
上下文由 Claude 自身维护，实现真正的多轮对话。

用法:
  python feishu_relay.py
  python feishu_relay.py --daemon --log relay.log
"""

import asyncio
import json
import os
import re
import sys
import time
from datetime import datetime

import httpx
import websockets

from feishu_ws import decode_frame, encode_frame, extract_event_json, make_ack_frame
from win_conpty import ConPtyProcess, strip_ansi

# ════════════════════════ 配置 ════════════════════════
APP_ID = "cli_a97f136512799bc2"
APP_SECRET = "jYM44XE3HSl4HSHscwKmDhNmXuyWYbck"
ALLOWED_USERS = ["ou_6d2d982b5e8117aa46e5b058685a6fb1"]
WORK_DIR = "D:/OpenClaw/JobsOfAndy"
MAX_REPLY_LEN = 15000
RELAY_SETTINGS = os.path.join(WORK_DIR, "feishu_relay_settings.json")

FEISHU_BASE = "https://open.feishu.cn"

# 持久 Claude 会话实例 (在 main() 中初始化)
claude_session = None  # type: ClaudeSession | None


def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", file=sys.stderr, flush=True)


# ════════════════════════ 持久 ConPTY Claude 会话 ════════════════════════

class ClaudeSession:
    """管理一个持久 ConPTY Claude 进程，维持真实对话上下文。"""

    def __init__(self, cwd: str, settings_path: str, max_reply_len: int = 15000):
        self._cwd = cwd
        self._settings_path = settings_path
        self._max_reply_len = max_reply_len
        self._pty = ConPtyProcess(cols=300, rows=40)
        self._lock = asyncio.Lock()
        self._started = False

    def start(self):
        """启动持久 Claude 进程并消耗启动横幅"""
        env = dict(os.environ)
        env["CLAUDE_CODE_SETTINGS_PATH"] = self._settings_path
        env["TERM"] = "xterm-256color"

        log("启动持久 Claude 会话 (ConPTY)...")
        self._pty.spawn(["claude", "--dangerously-skip-permissions"], cwd=self._cwd, env=env)
        self._started = True

        # 消耗启动横幅 — 等待 Claude 稳定在提示符状态
        log("等待 Claude 启动...")
        banner = self._pty.read_until_stable(stable_time=3.0, max_wait=30.0, strip_ansi_codes=False)
        log(f"Claude 已就绪 (启动输出 {len(banner)} chars)")

    async def send_message(self, text: str) -> str | None:
        """发送消息并返回 Claude 回复"""
        async with self._lock:
            # 检查进程健康
            if not self.is_running():
                log("Claude 进程已退出，正在重启...")
                self.close()
                self.start()

            # 排空残留输出
            self._drain_buffer()

            # 写入消息
            if not text.endswith("\n"):
                text += "\n"
            self._pty.write(text)

            # 等待回复
            raw = await asyncio.to_thread(self._read_until_prompt, max_wait=300.0)
            reply = self._extract_reply(raw)

            if not reply:
                log(f"提取回复为空 (raw_len={len(raw)})")
                return None

            if len(reply) > self._max_reply_len:
                reply = reply[:self._max_reply_len] + "\n\n...(回复已截断)"

            return reply

    def _drain_buffer(self):
        """排空 ConPTY 输出缓冲区的残留数据"""
        for _ in range(20):
            chunk = self._pty.read()
            if not chunk:
                break
            time.sleep(0.05)

    def _read_until_prompt(self, max_wait: float) -> str:
        """阻塞读取 ConPTY 输出直到检测到 ❯ 提示符"""
        output = ""
        deadline = time.time() + max_wait

        while time.time() < deadline:
            chunk = self._pty.read()
            if chunk:
                output += chunk
                # 检查最后一行是否以 ❯ 开头 (去掉 ANSI 后)
                lines = output.split("\n")
                last_line = strip_ansi(lines[-1]).strip()
                if last_line.startswith("❯"):
                    break
            else:
                time.sleep(0.05)

        return output

    def _extract_reply(self, raw: str) -> str:
        """从原始 ConPTY 输出中提取干净的回复文本"""
        # 去除 ANSI 转义码
        clean = strip_ansi(raw)

        # 找到最后一个 ● 作为回复开始
        bullet_pos = clean.rfind("●")
        if bullet_pos >= 0:
            after_bullet = clean[bullet_pos + 1:]
        else:
            after_bullet = clean

        # 找到最后一个 ❯ 作为回复结束
        prompt_pos = after_bullet.rfind("❯")
        if prompt_pos >= 0:
            before_prompt = after_bullet[:prompt_pos]
        else:
            before_prompt = after_bullet

        lines = before_prompt.split("\n")

        # 过滤掉 ✻ Crunched 行、纯分隔线和空白行
        filtered = []
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("✻"):
                continue
            # 跳过纯分隔线 (只包含制表符/装饰符)
            if re.search(r'^[─═━⎺⎼⎽⎻\s❮❯❰❱]+$', stripped):
                continue
            filtered.append(stripped)

        return "\n".join(filtered).strip()

    def close(self):
        """关闭持久会话"""
        if self._started:
            log("关闭 Claude 会话...")
            self._pty.close()
            self._started = False

    def is_running(self) -> bool:
        return self._started and self._pty.is_running()


# ════════════════════════ 飞书 API 客户端 ════════════════════════

class FeishuClient:
    """飞书开放平台 API 封装"""

    def __init__(self):
        self._http = httpx.AsyncClient(timeout=30)
        self._token: str | None = None
        self._token_expires: float = 0

    async def _ensure_token(self):
        if time.time() < self._token_expires - 120:
            return
        log("刷新飞书 token...")
        r = await self._http.post(
            f"{FEISHU_BASE}/open-apis/auth/v3/tenant_access_token/internal",
            json={"app_id": APP_ID, "app_secret": APP_SECRET},
        )
        data = r.json()
        if data.get("code", -1) != 0:
            raise RuntimeError(f"获取 token 失败: {data}")
        self._token = data["tenant_access_token"]
        self._token_expires = time.time() + data.get("expire", 7200)

    async def get_ws_url(self) -> str:
        """获取飞书 WebSocket 地址"""
        r = await self._http.post(
            f"{FEISHU_BASE}/callback/ws/endpoint",
            headers={"locale": "zh"},
            json={"AppID": APP_ID, "AppSecret": APP_SECRET},
        )
        data = r.json()
        if data.get("code", -1) != 0:
            raise RuntimeError(f"获取 WS URL 失败: {data}")
        return data["data"]["URL"]

    async def reply_text(self, msg_id: str, text: str):
        """回复飞书消息 (纯文本)"""
        await self._ensure_token()
        content = json.dumps({"text": text})
        r = await self._http.post(
            f"{FEISHU_BASE}/open-apis/im/v1/messages/{msg_id}/reply",
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json; charset=utf-8",
            },
            json={"content": content, "msg_type": "text"},
        )
        data = r.json()
        if data.get("code", -1) != 0:
            raise RuntimeError(f"回复消息失败: {data}")
        return data

    async def close(self):
        await self._http.aclose()


# ════════════════════════ 飞书消息处理 ════════════════════════

async def handle_feishu_events(fc: FeishuClient):
    """飞书 WebSocket 事件接收循环，断线自动重连"""
    while True:
        try:
            url = await fc.get_ws_url()
            log(f"连接飞书 WS: {url[:80]}...")
            async with websockets.connect(
                url,
                ping_interval=30,
                ping_timeout=10,
                close_timeout=5,
            ) as ws:
                log("飞书 WebSocket 已连接")
                async for raw in ws:
                    if not isinstance(raw, (bytes, bytearray)):
                        continue

                    frame = decode_frame(raw)

                    # 发送 ack
                    ack = make_ack_frame(frame)
                    ack_bytes = encode_frame(ack)
                    await ws.send(ack_bytes)

                    event = extract_event_json(frame)
                    if event is None:
                        continue

                    header = event.get("header", {})
                    event_type = header.get("event_type", "")
                    if event_type != "im.message.receive_v1":
                        continue

                    await process_message(fc, event)

        except websockets.ConnectionClosed:
            log("飞书连接断开，等待重连...")
        except Exception as e:
            log(f"飞书错误: {type(e).__name__}: {e}")
        await asyncio.sleep(5)


async def process_message(fc: FeishuClient, event: dict):
    """处理单条飞书事件"""
    sender_id = (
        event.get("event", {})
        .get("sender", {})
        .get("sender_id", {})
        .get("open_id", "")
    )
    if sender_id not in ALLOWED_USERS:
        log(f"忽略非授权用户: {sender_id}")
        return

    message = event.get("event", {}).get("message", {})
    msg_type = message.get("message_type", "")
    if msg_type != "text":
        return

    try:
        content = json.loads(message.get("content", "{}"))
    except json.JSONDecodeError:
        return

    text = content.get("text", "").strip()
    if not text:
        return

    msg_id = message.get("message_id", "")
    log(f"飞书消息: {text[:80]}{'...' if len(text) > 80 else ''}")

    try:
        reply = await claude_session.send_message(text)

        if not reply:
            log("Claude 回复为空")
            return

        await fc.reply_text(msg_id, reply)
        log(f"已回复飞书 ({len(reply)} chars): {reply[:200]}")

    except Exception as e:
        log(f"处理消息失败: {type(e).__name__}: {e}")


# ════════════════════════ 主函数 ════════════════════════

async def main():
    global claude_session

    daemon = "--daemon" in sys.argv
    # 如果 stdin 不是终端（nohup/重定向模式），自动禁用键盘输入
    no_tty = not sys.stdin.isatty()
    if no_tty:
        daemon = True  # 强制 daemon 模式

    if not no_tty:
        sys.stdout = open(sys.stdout.fileno(), mode='w', encoding='utf-8', buffering=1)
        sys.stderr = open(sys.stderr.fileno(), mode='w', encoding='utf-8', buffering=1)

    # 启动持久 Claude 会话
    claude_session = ClaudeSession(cwd=WORK_DIR, settings_path=RELAY_SETTINGS, max_reply_len=MAX_REPLY_LEN)
    try:
        claude_session.start()
    except Exception as e:
        log(f"Claude 启动失败: {e}")
        return 1

    fc = FeishuClient()
    log("启动飞书 ↔ Claude Code 中继 (ConPTY 持久会话模式)")

    keyboard_task = None
    if not daemon:
        async def keyboard_reader():
            """读取键盘输入 (Windows 兼容)"""
            log("键盘输入: 在终端输入消息，/quit 退出")
            loop = asyncio.get_running_loop()
            while True:
                line = await loop.run_in_executor(None, sys.stdin.readline)
                line = line.strip()
                if not line:
                    continue
                if line.lower() in ("/quit", "/exit"):
                    log("收到退出指令")
                    return
                log(f"本地输入: {line[:60]}")
                reply = await claude_session.send_message(line)
                if reply:
                    print(f"\n{reply}\n", flush=True)
                else:
                    print("\n(无回复)\n", flush=True)

        keyboard_task = asyncio.create_task(keyboard_reader())

    feishu_task = asyncio.create_task(handle_feishu_events(fc))

    tasks = [feishu_task]
    if keyboard_task:
        tasks.append(keyboard_task)

    try:
        done, pending = await asyncio.wait(
            tasks,
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
    except (asyncio.CancelledError, KeyboardInterrupt):
        pass
    finally:
        log("正在关闭...")
        claude_session.close()
        await fc.close()
        log("已退出")

    return 0


if __name__ == "__main__":
    if "--daemon" in sys.argv:
        log_path = "relay.log"
        for i, arg in enumerate(sys.argv):
            if arg == "--log" and i + 1 < len(sys.argv):
                log_path = sys.argv[i + 1]
        log_file = open(log_path, "a", buffering=1, encoding="utf-8")
        sys.stderr = log_file
        sys.stdout = log_file

    try:
        exit_code = asyncio.run(main())
        sys.exit(exit_code)
    except KeyboardInterrupt:
        pass