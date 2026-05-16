# 端口/进程类问题：先 netstat + wmic 拿死证据，禁止基于端点返回值推断

**日期**：2026-05-17
**项目**：ABPltf
**症状**：用户反复登录 WebRelay 后，页面点「打开 WebRelay」一直报错；前端提示"⚙ 请启动 Chrome 调试模式"
**真根因（一句话）**：MultiLLMSearch 占了 9223-9229 整段端口，ABPltf 默认用 9223 → 探测 9223 ✓ 就误以为自己 ready，实际操作的是 MultiLLMSearch 的 DeepSeek 调试 Chrome；用户的 SSO 登录态在 chrome-debug-k8s profile 里（PID 30776），但那个 Chrome 没绑任何调试端口，ABPltf 完全摸不到。

## 跑偏的 3 个回合

| 回合 | 我的诊断 | 实际证据 | 错在哪 |
|---|---|---|---|
| 1 | "subprocess.Popen 没带 --remote-debugging-port，被 IPC 单例转发" | 这个现象**真存在**但不是主因 | 没查 9223 上**到底是谁** |
| 2 | "open-webrelay 的方案 1 落到非调试窗口" | 跟 1 同一个误判，换汤不换药 | launch-chrome 返回 ok 就信了 |
| 3 | "Chrome 启动后 6s 没绑端口" | 因为 9223 早被别人绑了，新 Chrome 想绑也绑不上 | 还是没查端口属主 |

每一轮都基于"端点 ok:true / 日志 200"做推断，没有一次去查**端口的真实属主**。

## 5 分钟本可以搞定的死证据链

```bash
# 1) 谁在监听调试端口
netstat -ano | grep ":9223" | grep LISTENING
# → TCP 127.0.0.1:9223 LISTENING 18500

# 2) 那个 PID 的命令行
wmic process where "ProcessId=18500" get CommandLine
# → chrome.exe --remote-debugging-port=9223
#   --user-data-dir=D:\...\MultiLLMSearch\chrome_data_DS  ← 主因瞬间暴露
#   https://chat.deepseek.com

# 3) CDP 端口上的当前标签
curl -s http://127.0.0.1:9223/json | python -c "import sys,json; [print(t.get('url')) for t in json.load(sys.stdin) if t.get('type')=='page']"
# → https://chat.deepseek.com/...  ← 不是 webrelay，主因再次确认

# 4) 真正登录 WebRelay 的进程在哪
wmic process where "name='chrome.exe'" get ProcessId,CommandLine | grep chrome-debug-k8s | grep -v "type="
# → PID 30776: --user-data-dir=...\chrome-debug-k8s    ← 没带 debug-port，被孤立
```

## 规则

**遇到"调试端口/CDP/进程"类问题，第一动作必须是这 4 条命令，禁止跳过、禁止猜测**：

1. `netstat -ano | grep ":<PORT>" | grep LISTENING` — 查端口属主 PID
2. `wmic process where "ProcessId=<PID>" get CommandLine` — 看完整命令行（含 user-data-dir 等关键参数）
3. `curl -s http://127.0.0.1:<PORT>/json` — 看 CDP 当前标签是否真的是目标 URL
4. `wmic process where "name='<exe>'" get ProcessId,CommandLine | grep <profile>` — 找占用同一 profile 的所有进程

**关键判据**：端口监听 ≠ 是你的进程在监听。`launch-chrome` 返回 `ok:true` 只意味着 9223 有 HTTP 200，**不意味着 9223 上是你启的 Chrome**。

## Why（为什么必须这样）

- 端口是全局命名空间，多项目并行（ABPltf / MultiLLMSearch / 浏览器自动化测试）必然冲突
- Chrome 的 IPC 单例 + profile 锁机制让"启动失败"变得隐晦——subprocess.Popen 不会抛异常，新进程默默退出
- HTTP 端点 + 调试 API 都是黑盒，返回 ok 只能证明"有 Chrome 在 9223"，不能证明"是我要的那个"

## 修复（防止再发）

1. **端口分段约定**（应写入元仓 CLAUDE.md）：
   - 9222：Windows svchost 占用（不可用）
   - **9223-9229**：MultiLLMSearch（DS / DB / KM / QW / GPT / GM / CD）
   - **9230+**：其他工具（ABPltf 已切到 9230）
2. **launch-chrome 增强**：探测端口 ready 时，不仅看 HTTP 200，还要校验 `user-data-dir` 字段匹配预期 profile
3. **每个项目 config.json 必带 cdp_port 字段**，避免硬编码

## How to apply

- 任何 Chrome / CDP / 浏览器自动化问题：先跑上面 4 条命令，把 PID + 命令行 + 当前标签贴出来再决定怎么改
- 任何"端点返回 ok 但行为不符"的问题：先怀疑端点的"ok"判定不严格（比如只探了端口监听、没探 profile），再去看代码
- 不要在没看 `wmic CommandLine` 之前提任何"应该是 X 原因"的猜想
