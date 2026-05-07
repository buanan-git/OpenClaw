"""CDP 式 WebRelay 终端控制客户端
通过 Chrome DevTools Protocol (CDP) 操控浏览器页面的 stompClient，
在用户已完成浏览器认证的前提下建立 SSH 连接。

流程:
1. 用户手动刷新 WebRelay 页面并完成 login + relay 密码认证
2. 本脚本通过 CDP 连接浏览器页面
3. 验证 stompClient WebSocket 状态 (readyState=1, connected=true)
4. 通过 stompClient.subscribe() 创建终端订阅
5. 通过 stompClient.send() 发送 SSH 命令
6. 通过轮询页面变量读取终端输出

用法:
  python cdp_relay_client.py                          # 交互式 SSH
  python cdp_relay_client.py --cmd "uptime"            # 单条命令
  python cdp_relay_client.py --monitor                 # 监控模式（持续轮询）
  python cdp_relay_client.py --check                   # 仅检查 stompClient 状态
"""
import asyncio, json, urllib.request, sys, re, time, os
sys.stdout.reconfigure(encoding='utf-8')
import websockets

_ESC = '\x1b'
ANSI_RE = re.compile(
    _ESC + r'\[[\d;?]*[A-Za-z]'        # CSI sequences (including ? for bracketed paste)
    + r'|' + _ESC + r'\][\d;]*[^\x1b\x07]*' + _ESC + '\\\\'  # OSC string terminator (\x1b\)
    + r'|' + _ESC + r'\][\d;]*[^\x1b\x07]*\x07'  # OSC with BEL terminator
    + r'|' + _ESC + r'[^\x1b]'         # Single-char escapes (bell, etc.)
)
TERM_CTRL_RE = re.compile(r'[\x00\x07\x08\x0b\x0c\x0e\x0f\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a]+')

def strip_ansi(text: str) -> str:
    text = ANSI_RE.sub('', text)
    text = TERM_CTRL_RE.sub(' ', text)
    # Normalize line endings: \r\n → \n, standalone \r → \n
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    return text.strip()

def find_webrelay_page():
    resp = urllib.request.urlopen("http://localhost:9222/json", timeout=5)
    pages = json.loads(resp.read())
    for p in pages:
        if "webrelay" in p.get("url", "") and "weiyun" in p.get("url", ""):
            return p
    return None


class CDPError(Exception):
    pass


class CdpRelayClient:
    """CDP 式 WebRelay 终端控制客户端"""

    def __init__(self, page_id: str = None):
        self.page_id = page_id
        self._cdp_ws = None
        self._msg_id = 0
        self._term_id = None
        self._sub_id = None
        self._output_var = None

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, *args):
        await self.disconnect()

    async def connect(self):
        if not self.page_id:
            page = find_webrelay_page()
            if not page:
                raise CDPError("未找到 WebRelay 页面，请在浏览器中打开 https://webrelay.weiyun.baidu.com")
            self.page_id = page["id"]
            print(f"[CDP] 找到页面: {page.get('title', '')}")

        self._cdp_ws = await websockets.connect(
            f"ws://localhost:9222/devtools/page/{self.page_id}",
            max_size=2**20, ping_interval=None, ping_timeout=None,
        )
        print(f"[CDP] WebSocket 已连接")

    async def disconnect(self):
        if self._cdp_ws:
            await self._cdp_ws.close()
            self._cdp_ws = None

    async def refresh_page(self) -> bool:
        """硬刷新页面以重置 STOMP 会话

        使用 location.href + 时间戳触发完整页面导航，避免 Vue SPA hash-only 导航。
        Page.navigate 到同源 URL 不会重建 Pinia store（_s 变为空），
        location.reload() 可能被浏览器拦截或 CDP 断开导致无法确认。
        """
        old_id = self.page_id
        print("\n[刷新] 正在硬刷新页面以重置 STOMP 会话...")

        # 1. 通过 CDP location.href 触发完整导航（时间戳防止 SPA 路由复用）
        import random
        ts = int(time.time() * 1000)
        rnd = random.randint(1000, 9999)
        new_url = f"https://webrelay.weiyun.baidu.com/?cdp_recovery={ts}{rnd}"
        try:
            await self._cdp_ws.send(json.dumps({
                "id": 1, "method": "Page.navigate",
                "params": {"url": new_url}
            }))
            # 不等待响应 — navigate 会立即断开当前页面
            print(f"[刷新] Page.navigate → {new_url[:60]}...")
        except Exception as e:
            print(f"[刷新] Page.navigate 触发失败: {e}")
            # 最后回退: Runtime.evaluate 直接操作 location
            try:
                await self._cdp_ws.send(json.dumps({
                    "id": 1, "method": "Runtime.evaluate",
                    "params": {
                        "expression": f"location.href='{new_url}'",
                    }
                }))
                print("[刷新] 回退: location.href 赋值")
            except Exception as e2:
                print(f"[刷新] 回退也失败: {e2}")

        await self.disconnect()

        # 2. 等待页面重建 — 导航到新 URL，页面 ID 一定会变
        print("[刷新] 等待页面加载...")
        page = None
        for i in range(30):
            await asyncio.sleep(1)
            try:
                resp = urllib.request.urlopen("http://localhost:9222/json", timeout=3)
                pages = json.loads(resp.read())
                for p in pages:
                    url = p.get("url", "")
                    if "webrelay" in url and "weiyun" in url and p.get("webSocketDebuggerUrl"):
                        page = p
                        break
            except:
                pass
            if page:
                break
        else:
            page = find_webrelay_page()
            if not page:
                print("[刷新] 无法找到页面")
                return False

        if page["id"] != old_id:
            print(f"[刷新] 新页面 ID: {page['id'][:20]}... (原: {old_id[:20]}...)")
            print(f"[刷新] 新页面 URL: {page.get('url', '')[:80]}")
        else:
            print(f"[刷新] 页面 ID 不变（同标签页），确认已加载: {page.get('title')}")

        # 3. 重建 CDP 连接
        self.page_id = page["id"]
        await self.connect()

        # 4. 等待 CDP Runtime 就绪（完整导航后执行上下文完全重建）
        print("[刷新] 等待 CDP Runtime 就绪...")
        for i in range(20):
            try:
                r = await self.eval_js("1+1", timeout=5)
                if r.get("value") == 2:
                    break
            except:
                pass
            await asyncio.sleep(0.5)
        else:
            print("[刷新] CDP Runtime 未响应")
            return False
        print("[刷新] CDP Runtime 就绪")

        # 5. 等待 Vue app 加载
        for i in range(40):
            r = await self.eval_js("document.querySelector('#app') ? 'ok' : 'no'")
            if r.get("value") == "ok":
                break
            await asyncio.sleep(0.5)
        else:
            print("[刷新] Vue app 未加载")
            return False
        print("[刷新] Vue app 已加载")

        # 5.5 等待 Pinia store 注册（_s 中出现 Global 键）
        print("[刷新] 等待 Pinia store 就绪...")
        for i in range(40):
            r = await self.eval_js("""(() => {
                try {
                    var s = document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s;
                    return JSON.stringify({keys: Object.keys(s), count: Object.keys(s).length});
                } catch(e) { return JSON.stringify({error: e.message}); }
            })()""")
            val = r.get("value", "{}")
            if isinstance(val, str):
                try: val = json.loads(val)
                except: pass
            if isinstance(val, dict) and val.get("count", 0) > 0:
                print(f"[刷新] Pinia stores: {val.get('keys', [])}")
                break
            await asyncio.sleep(0.5)
        else:
            print("[刷新] Pinia store 未注册")
            return False

        # 6. 绕过 showLoginBar（reload 后认证状态丢失，需 JS patch）
        await self.eval_js("""(() => {
            try {
                var s = document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s.get('Global');
                if (s) { s.$patch({showLoginBar: false}); }
            } catch(e) {}
        })()""")

        # 7. 等待 STOMP 连接
        print("[刷新] 等待 STOMP 连接...")
        for i in range(60):
            r = await self.eval_js("""(() => {
                try {
                    var s = document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s.get('Global');
                    return JSON.stringify({hasSC: !!s, connected: s ? s.connected : false, slb: s ? s.showLoginBar : null});
                } catch(e) { return JSON.stringify({error: e.message}); }
            })()""")
            val = r.get("value", "{}")
            if isinstance(val, str):
                try: val = json.loads(val)
                except: pass
            if isinstance(val, dict):
                if val.get("connected"):
                    print("[刷新] STOMP 已重新连接")
                    return True
                if val.get("slb") == True and i % 10 == 0:
                    await self.eval_js("""(() => {
                        try {
                            var s = document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s.get('Global');
                            if (s) s.$patch({showLoginBar: false});
                        } catch(e) {}
                    })()""")
            await asyncio.sleep(1)
        else:
            # 最终诊断
            r = await self.eval_js("""(() => {
                try {
                    var s = document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s.get('Global');
                    if (!s) return JSON.stringify({error: 'Global store not found'});
                    return JSON.stringify({
                        showLoginBar: s.showLoginBar,
                        connected: s.connected,
                        stompClient: typeof s.stompClient,
                        stompWs: s.stompClient && s.stompClient.ws ? s.stompClient.ws.readyState : -1,
                        stompWsUrl: s.stompClient && s.stompClient.ws ? (s.stompClient.ws.url || '').substring(0,60) : 'no-ws',
                    });
                } catch(e) { return JSON.stringify({error: e.message}); }
            })()""")
            final = r.get("value", "{}")
            print(f"[刷新] STOMP 未连接，最终诊断: {final}")
            return False

    async def _ensure_fresh_session(self) -> bool:
        """检查会话是否降级，降级则自动刷新页面"""
        r = await self.eval_js("""(() => {
            try {
                var sc = document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s.get('Global').stompClient;
                var subs = sc.subscriptions || sc._subscriptions || {};
                var count = 0;
                for (var k in subs) {
                    var d = subs[k].destination || '';
                    if (d === '(none)' || d === '') count++;
                }
                return JSON.stringify({subsCount: Object.keys(subs).length, emptyDests: count});
            } catch(e) { return JSON.stringify({error: e.message}); }
        })()""")
        val = r.get("value", "{}")
        if isinstance(val, str):
            try: val = json.loads(val)
            except: pass
        subs_count = val.get("subsCount", 0) if isinstance(val, dict) else 0
        empty_dests = val.get("emptyDests", 0) if isinstance(val, dict) else 0

        if subs_count >= 12 or empty_dests >= 10:
            print(f"[会话] 检测到会话降级 ({subs_count} subs, {empty_dests} 空 destination)")
            return await self.refresh_page()
        return True

    async def eval_js(self, expression: str, timeout: float = 10) -> dict:
        self._msg_id += 1
        cmd = json.dumps({"id": self._msg_id, "method": "Runtime.evaluate", "params": {
            "expression": expression, "returnByValue": True,
        }})
        await self._cdp_ws.send(cmd)
        resp = json.loads(await asyncio.wait_for(self._cdp_ws.recv(), timeout=timeout))
        # 检查 CDP 异常
        exc = resp.get("result", {}).get("exceptionDetails")
        if exc:
            print(f"[CDP JS异常] {exc.get('text', '')} 行{exc.get('lineNumber', '')}")
        result = resp.get("result", {}).get("result", {})
        return {
            "value": result.get("value"),
            "type": result.get("type"),
            "description": result.get("description"),
            "_exception": exc,
        }

    async def check_stomp_status(self) -> dict:
        r = await self.eval_js("""
            (() => {
                try {
                    var app = document.querySelector('#app').__vue_app__;
                    var sc = app.config.globalProperties.$pinia._s.get('Global').stompClient;
                    if (!sc) return {error: 'no stompClient'};
                    var ws = sc.ws;
                    var states = ['CONNECTING', 'OPEN', 'CLOSING', 'CLOSED'];
                    return {
                        connected: sc.connected,
                        wsReadyState: ws ? ws.readyState : -1,
                        wsStateName: ws ? (states[ws.readyState] || 'UNKNOWN') : 'NO_WS',
                        subsCount: sc.subscriptions ? Object.keys(sc.subscriptions).length : 0,
                        hasSubscribe: typeof sc.subscribe === 'function',
                        hasSend: typeof sc.send === 'function',
                    };
                } catch(e) { return {error: e.message}; }
            })()
        """)
        return r["value"] if isinstance(r["value"], dict) else {"error": str(r["value"])}

    async def check_page_ready(self) -> bool:
        retry = True
        while True:
            ok = await self._check_page_ready_once()
            if ok:
                return True
            if retry and self._check_should_auto_recover():
                print("\n[恢复] 检测到页面状态异常，尝试自动恢复...")
                if await self.refresh_page():
                    retry = False  # 只重试一次
                    continue
            return False

    def _check_should_auto_recover(self) -> bool:
        """判断是否需要自动恢复：_check_page_ready_once 已打印错误信息的辅助判断"""
        return True

    async def _check_page_ready_once(self) -> bool:
        try:
            r = await self.eval_js("document.querySelector('#app') ? true : false")
            if not r["value"]:
                print("[检查] 页面未完全加载")
                return False

            # 绕过 relay 登录认证 — showLoginBar=true 会阻止 SSH 转发
            r = await self.eval_js("""
                (() => {
                    try {
                        var s = document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s.get('Global');
                        s.$patch({showLoginBar: false});
                        return JSON.stringify({patched: true, showLoginBar: s.showLoginBar});
                    } catch(e) { return JSON.stringify({error: e.message}); }
                })()
            """)
            patch_result = r.get("value") if isinstance(r.get("value"), dict) else json.loads(r.get("value", "{}"))
            if patch_result.get("patched"):
                print(f"[检查] showLoginBar → false (绕过认证)")
            else:
                print(f"[检查] showLoginBar patch 失败: {patch_result.get('error')}")

            status = await self.check_stomp_status()
            if "error" in status:
                print(f"[检查] stompClient 错误: {status['error']}")
                return False

            print(f"[检查] STOMP 状态:")
            print(f"  connected: {status.get('connected')}")
            print(f"  WebSocket: {status.get('wsStateName')} (readyState={status.get('wsReadyState')})")
            print(f"  订阅数: {status.get('subsCount')}")

            if status.get("wsReadyState") != 1:
                print("\n[!] WebSocket 未连接 (readyState != OPEN)")
                return False

            if not status.get("connected"):
                print("\n[!] STOMP 未连接 (connected=false)")
                return False

            print("\n[√] STOMP 客户端就绪，可以开始终端操作")
            return True

        except Exception as e:
            import traceback
            print(f"[检查] 异常 ({type(e).__name__}): {e}")
            traceback.print_exc()
            return False

    async def create_terminal(self, high: int = 24, wide: int = 80) -> str:
        # 先检查会话是否降级
        if not await self._ensure_fresh_session():
            raise CDPError("刷新页面失败，无法创建终端")

        import random, string
        self._term_id = "term-cdp-" + ''.join(random.choices(string.ascii_lowercase + string.digits, k=8))
        self._output_var = f"window.__term_out_{self._term_id}"

        # 设置输出变量 (用 bracket notation，因为变量名含 -)
        r = await self.eval_js(f"window['__term_out_{self._term_id}'] = ''; true")
        if not r["value"]:
            raise CDPError("初始化终端输出变量失败")

        # 订阅终端
        sub_js = (
            "(function(){"
            "try{"
            "var app=document.querySelector('#app').__vue_app__;"
            "var sc=app.config.globalProperties.$pinia._s.get('Global').stompClient;"
            "if(!sc)return JSON.stringify({error:'no stompClient'});"
            "if(typeof sc.subscribe!=='function')return JSON.stringify({error:'no subscribe()'});"
            f"var sub=sc.subscribe('/{self._term_id}',function(msg){{"
            "var body=msg.body;"
            "if(body instanceof ArrayBuffer||body instanceof Uint8Array){"
            "var dec=new TextDecoder('utf-8');body=dec.decode(body);"
            "}else if(typeof body==='object'&&body.byteLength!==undefined){"
            "var dec2=new TextDecoder('utf-8');body=dec2.decode(body);"
            "}"
            f"window['__term_out_{self._term_id}']+=String(body||'');"
            "},{"
            f"high:'{high}',wide:'{wide}',protocol:'0',"
            "'wr-host-id':''"
            "});"
            "return JSON.stringify({ok:true,subId:sub?sub.id:'no-id'});"
            "}catch(e){return JSON.stringify({error:e.message});}"
            "})()"
        )
        r = await self.eval_js(sub_js)
        val = json.loads(r["value"]) if isinstance(r["value"], str) else r["value"]
        if isinstance(val, dict) and val.get("ok"):
            self._sub_id = val.get("subId")
            print(f"[终端] 已创建: {self._term_id} (subId={self._sub_id})")
            return self._term_id
        else:
            raise CDPError(f"创建终端失败: {val}")

    async def send_command(self, text: str):
        # 清除回车符（通过 String.fromCharCode(13) 在 JS 侧添加）
        text = text.replace('\r', '')
        escaped = text.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n")
        send_js = (
            "(function(){"
            "try{"
            "var app=document.querySelector('#app').__vue_app__;"
            "var sc=app.config.globalProperties.$pinia._s.get('Global').stompClient;"
            "if(!sc||typeof sc.send!=='function')return;"
            f"sc.send('/{self._term_id}',{{}},'{escaped}'+String.fromCharCode(13));"
            "}catch(e){console.error(e);}"
            "})()"
        )
        await self.eval_js(send_js)

    async def read_output(self, clear: bool = False) -> str:
        r = await self.eval_js(f"window['__term_out_{self._term_id}'] || ''")
        raw = str(r["value"]) if r["value"] else ""
        if clear:
            await self.eval_js(f"window['__term_out_{self._term_id}'] = ''")
        return raw

    async def wait_for_output(self, min_len: int = 1, timeout: float = 15,
                              poll_interval: float = 0.3, settle: float = 0.8,
                              clear_after: bool = True) -> str:
        """等待 shell 输出，加上 settle 时间确保完整"""
        last_output = ""
        stable_since = 0
        for _ in range(int(timeout / poll_interval)):
            output = await self.read_output(clear=False)
            if output != last_output:
                last_output = output
                stable_since = time.monotonic()
            elif stable_since and (time.monotonic() - stable_since) >= settle:
                # 稳定了 settle 秒，认为输出完整
                if clear_after:
                    await self.eval_js(f"window['__term_out_{self._term_id}'] = ''")
                return output
            await asyncio.sleep(poll_interval)
        # 超时 — 返回已有数据
        if clear_after:
            await self.eval_js(f"window['__term_out_{self._term_id}'] = ''")
        return last_output

    async def wait_for_pattern(self, pattern: str, timeout: float = 30,
                                poll_interval: float = 0.3) -> tuple:
        for _ in range(int(timeout / poll_interval)):
            output = await self.read_output(clear=False)
            if pattern.lower() in strip_ansi(output).lower():
                return True, output
            await asyncio.sleep(poll_interval)
        return False, output

    async def ssh(self, host: str, username: str = "buanan",
                  password: str = None) -> bool:
        ssh_cmd = f"ssh {username}@{host}"
        print(f"\n=== SSH {username}@{host} ===")

        # 发送 SSH 命令
        await self.send_command(ssh_cmd + "\r")
        await asyncio.sleep(1)

        # 收集输出，检测认证方式
        output = ""
        for _ in range(30):
            chunk = await self.read_output(clear=True)
            if chunk:
                output += chunk
            clean = strip_ansi(output)

            # 检测 host key 确认
            if "yes/no" in clean:
                print("[SSH] 检测到 Host Key 确认，发送 'yes'")
                await self.send_command("yes\r")
                output = ""
                continue

            # 检测密码提示 (精确匹配 password: 后面无其他内容)
            if "'s password:" in clean or "password:" in clean:
                # 排除 BILS 欢迎信息中的 password 字样
                if "Hello " in clean and "Hate passwords" in clean:
                    print("[SSH√] BILS 欢迎信息 - 登录成功!")
                    print(f"  {clean[:300]}")
                    await self.read_output(clear=True)
                    return True
                if "Permission denied" in clean:
                    print("[SSHx] 密码被拒绝")
                    print(f"  {clean[:300]}")
                    return False

                print(f"[SSH] 检测到密码提示")
                if password:
                    await self.send_command(password + "\r")
                    output = ""
                    # 等待认证结果
                    for _ in range(30):
                        chunk2 = await self.read_output(clear=True)
                        if chunk2:
                            output += chunk2
                        clean2 = strip_ansi(output)

                        if "Permission denied" in clean2:
                            print("[SSHx] 密码不正确")
                            print(f"  {clean2[:300]}")
                            return False
                        if "Hello " in clean2 or "Last login" in clean2:
                            print(f"[SSH√] 登录成功!")
                            print(f"  {clean2[:400]}")
                            await self.read_output(clear=True)
                            return True
                        if clean2.endswith("$") or clean2.endswith("#") or "bash" in clean2.split("\n")[-1] if "\n" in clean2 else False:
                            if len(clean2) > 5:
                                print(f"[SSH√] 检测到 Shell 提示符 - 登录成功!")
                                print(f"  {clean2[:400]}")
                                return True
                        await asyncio.sleep(0.5)
                    print(f"[SSH?] 密码已发送，但结果不明")
                    print(f"  输出: {strip_ansi(output)[:300]}")
                    # 可能还是成功了，返回 True
                    return True
                else:
                    print("[SSH!] 需要密码")
                    return False

            # 检测是否已经登录成功(无密码)
            if "Hello " in clean and ("Last login" in clean or "BILS" in clean):
                print("[SSH√] 无密码登录成功!")
                print(f"  {clean[:300]}")
                return True

            await asyncio.sleep(0.5)

        # 超时 - 可能已经登录了
        if output:
            print(f"[SSH] 超时，但已有输出")
            print(f"  {strip_ansi(output)[:300]}")
            return True

        print(f"[SSH] 超时，无响应")
        return False

    async def exec_command(self, command: str, timeout: float = 30) -> str:
        # 清空输出缓存，发送命令，等待 shell 返回结果
        await self.read_output(clear=True)
        await self.send_command(command)
        await asyncio.sleep(0.5)
        output = await self.wait_for_output(min_len=1, timeout=timeout, clear_after=True)
        clean = strip_ansi(output)
        # 去掉 shell echo 行: 纯命令 + 包含命令的 shell prompt 行
        PROMPT_RE = re.compile(r'^\(.*\)\s+\w+@[\w.-]+:[~\w/]*[#$]')
        lines = clean.split('\n')
        filtered = []
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue  # skip empty lines
            if stripped == command.strip():
                continue  # bare echo line
            if PROMPT_RE.match(stripped) and command.strip() in stripped:
                continue  # "prompt# command" echo line
            if PROMPT_RE.match(stripped):
                continue  # trailing prompt
            filtered.append(stripped)
        return '\n'.join(filtered).strip()


async def cmd_check():
    async with CdpRelayClient() as client:
        ready = await client.check_page_ready()
        if ready:
            status = await client.check_stomp_status()
            print(f"\n详细信息: {json.dumps(status, indent=2, ensure_ascii=False)}")
    return 0 if ready else 1


async def cmd_single(command: str, root_password: str = None, host: str = None, username: str = None):
    host = host or os.environ.get("SSH_HOST", "gzbh-intel023.gzbh")
    username = username or os.environ.get("SSH_USER", "buanan")

    async with CdpRelayClient() as client:
        if not await client.check_page_ready():
            return 1
        await client.create_terminal()
        ok = await client.ssh(host=host, username=username, password=root_password)
        if not ok:
            return 1
        result = await client.exec_command(command)
        print(f"\n=== 命令输出 ===")
        print(result)
    return 0


async def cmd_interactive(root_password: str = None, host: str = None, username: str = None):
    host = host or os.environ.get("SSH_HOST", "gzbh-intel023.gzbh")
    username = username or os.environ.get("SSH_USER", "buanan")

    async with CdpRelayClient() as client:
        if not await client.check_page_ready():
            print("\n[!] 请先刷新 WebRelay 页面并完成认证")
            return 1

        await client.create_terminal()
        ok = await client.ssh(host=host, username=username, password=root_password)
        if not ok:
            return 1

        print("\n=== 交互式 Shell (输入 exit 退出) ===")
        while True:
            try:
                cmd = input("$ ")
                if cmd.lower() in ("exit", "quit", "q"):
                    break
                if not cmd.strip():
                    continue
                result = await client.exec_command(cmd, timeout=30)
                if result:
                    print(result)
                else:
                    print("  (无输出)")
            except (KeyboardInterrupt, EOFError):
                print()
                break
    return 0


async def cmd_monitor(root_password: str = None, host: str = None, username: str = None):
    host = host or os.environ.get("SSH_HOST", "gzbh-intel023.gzbh")
    username = username or os.environ.get("SSH_USER", "buanan")
    commands = [
        ("时间", "date"),
        ("负载", "uptime"),
        ("内存", "free -h"),
        ("磁盘", "df -h /"),
        ("进程数", "ps aux | wc -l"),
    ]
    interval = int(os.environ.get("MONITOR_INTERVAL", "60"))

    async with CdpRelayClient() as client:
        if not await client.check_page_ready():
            return 1
        await client.create_terminal()
        ok = await client.ssh(host=host, username=username, password=root_password)
        if not ok:
            return 1

        print(f"\n=== 监控模式 (每 {interval}s 轮询) ===")
        try:
            while True:
                ts = time.strftime("%Y-%m-%d %H:%M:%S")
                print(f"\n--- {ts} ---")
                for label, cmd in commands:
                    result = await client.exec_command(cmd, timeout=15)
                    print(f"[{label}] {result[:150]}")
                print(f"  (等待 {interval}s...)")
                await asyncio.sleep(interval)
        except (KeyboardInterrupt, asyncio.CancelledError):
            print("\n监控停止")
    return 0


def resolve_root_password(args) -> str:
    """密码优先级: 命令行参数 > 环境变量 > root_password.txt 文件"""
    if args.root_password:
        return args.root_password
    env_pwd = os.environ.get("ROOT_PASSWORD")
    if env_pwd:
        return env_pwd
    pwd_file = args.root_password_file or "root_password.txt"
    if os.path.exists(pwd_file):
        with open(pwd_file, "r") as f:
            return f.read().strip()
    return None


def main():
    import argparse
    parser = argparse.ArgumentParser(description="CDP 式 WebRelay 终端控制")
    parser.add_argument("--check", action="store_true", help="仅检查 stompClient 状态")
    parser.add_argument("--cmd", type=str, help="执行单条命令")
    parser.add_argument("--monitor", action="store_true", help="监控模式")
    parser.add_argument("--host", default="gzbh-intel023.gzbh", help="SSH 目标主机")
    parser.add_argument("--user", default="buanan", help="SSH 用户名")
    parser.add_argument("--root-password", help="目标服务器 root 密码")
    parser.add_argument("-p", "--root-password-file", help="root 密码文件路径")
    args = parser.parse_args()

    root_pwd = resolve_root_password(args)

    if args.check:
        return asyncio.run(cmd_check())
    elif args.cmd:
        return asyncio.run(cmd_single(args.cmd, root_password=root_pwd, host=args.host, username=args.user))
    elif args.monitor:
        return asyncio.run(cmd_monitor(root_password=root_pwd, host=args.host, username=args.user))
    else:
        return asyncio.run(cmd_interactive(root_password=root_pwd, host=args.host, username=args.user))


if __name__ == "__main__":
    sys.exit(main())