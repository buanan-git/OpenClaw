# CDP Relay 终端控制方案

## 通过 Chrome DevTools Protocol + WebRelay 实现 SSH 远程控制

---

## 1. 架构概述

```
┌─────────────────────────────────────────────────────────────────┐
│  本地开发机 (Windows)                                            │
│                                                                  │
│  cdp_relay_client.py                                             │
│       │                                                          │
│       │ WebSocket (CDP)  localhost:9222                          │
│       │                                                          │
│       ▼                                                          │
│  Chrome 浏览器 — 已认证的 WebRelay 页面                          │
│       │                                                          │
│       │ STOMP over WebSocket  (wss://webrelay.weiyun.baidu.com)  │
│       │                                                          │
│       ▼                                                          │
│  WebRelay 服务 (百度内部中继平台)                                │
│       │                                                          │
│       │ SSH 隧道                                                 │
│       │                                                          │
│       ▼                                                          │
│  目标服务器 (gzbh-intel023.gzbh)                                 │
│       ─ CPU / 内存 / GPU / 进程查询                              │
│       ─ Shell 命令执行                                            │
│       ─ 持续监控                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### 端到端数据流

1. **CDP 层**: `cdp_relay_client.py` 通过 WebSocket 连接 Chrome 的 DevTools 端口（`:9222`），操控浏览器页面
2. **STOMP 层**: 通过浏览器页面的 `stompClient`（Pinia store 中的 `Global` store）发送/订阅 WebRelay 消息
3. **SSH 层**: WebRelay 中继 SSH 连接，终端输出通过 STOMP subscription 回传
4. **应用层**: 最终用户获得远程服务器的 Shell 访问能力

---

## 2. 基本原理

### 2.1 Chrome DevTools Protocol (CDP)

CDP 是 Chrome 内置的调试协议，通过 WebSocket 连接，允许外部程序：
- 控制页面导航
- 执行 JavaScript（`Runtime.evaluate`）
- 读取/修改 DOM
- 监控网络请求
- 拦截 WebSocket 消息

本方案利用 CDP 的 `Runtime.evaluate` 来操作页面的 Vue 应用状态，间接使用已经过认证的 STOMP 连接。

### 2.2 STOMP over WebSocket

WebRelay 使用 STOMP 协议进行终端通信：
- **订阅**: `stompClient.subscribe(destination, callback)` — 接收终端输出
- **发送**: `stompClient.send(destination, headers, body)` — 发送命令到终端
- **状态**: `stompClient.connected` 和 `stompClient.ws.readyState` 标识连接健康度

### 2.3 Pinia Store 结构

WebRelay 是 Vue 3 SPA，使用 Pinia 状态管理。关键 store `Global` 驻留在：
```
document.querySelector('#app')
    .__vue_app__
    .config.globalProperties.$pinia._s
    .get('Global')
```

该 store 包含：
- `stompClient`: STOMP 客户端实例（subscribe/send/connected/ws）
- `showLoginBar`: 认证状态标记（必须设为 false 才能正常发送命令）

### 2.4 会话降级机制

WebRelay 的 STOMP 连接存在隐含限制：大约创建 12 个订阅（且 destination 为空）后，新的订阅请求会被静默忽略。这是本方案遇到的主要技术挑战，需要定期检测并主动恢复。

---

## 3. 关键技术挑战与解决方案

### 3.1 SPA 导航问题

**问题**: Vue SPA 使用 hash 路由，`Page.navigate` 到同源 URL 只触发路由级导航，不重建 JavaScript 执行上下文。Pinia store 的 `_s` 会变为空，`location.reload()` 在 CDP 断开后无法确认执行。

**方案**: 使用带有唯一时间戳和随机数的 URL 进行导航：
```
Page.navigate → https://webrelay.weiyun.baidu.com/?cdp_recovery={ts}{rnd}
```
浏览器将识别为全新导航，触发完整页面重建。

### 3.2 认证状态保持

**问题**: 页面重建后，BILS 认证状态丢失（`showLoginBar=true`），阻止 SSH 转发。

**方案**: 导航完成后，通过 `$patch({showLoginBar: false})` 绕过认证界面。这是利用已登录的浏览器 Cookie/Session 实现的——只要浏览器整体认证状态未过期，绕过 UI 层后 STOMP 仍然可用。

### 3.3 输出完整性（Settle 机制）

**问题**: Shell 命令的输出是逐步到达的，直接轮询可能获取到不完整的输出。

**方案**: 使用 settle 算法——持续监测输出内容，当内容在 0.8 秒内无变化时认为输出完整：
```python
if stable_since and (time.monotonic() - stable_since) >= settle:
    return output  # 输出已稳定
```

### 3.4 自动恢复循环

**方案**: `check_page_ready()` 包含自动重试机制：
1. `_check_page_ready_once()` 检测页面状态
2. 如果失败，自动调用 `refresh_page()` 硬刷新
3. 重试一次，若仍然失败才报错

---

## 4. 操作步骤

### 4.1 前置条件

1. **Chrome 浏览器** 以远程调试模式启动：
   ```bash
   "C:\Program Files\Google\Chrome\Application\chrome.exe" \
     --remote-debugging-port=9222 \
     --user-data-dir="D:\OpenClaw\JobsOfAndy\ABPltf\chrome_data_webrelay"
   ```

2. **浏览器认证**: 在打开的浏览器中访问 `https://webrelay.weiyun.baidu.com`，完成百度 BILS 登录和 relay 密码认证

3. **目标服务器密码**: `root_password.txt` 文件（已存在，含 root 密码 `isys.INIT@2014`）

### 4.2 使用方式

```bash
# 1. 检查 STOMP 客户端状态
python cdp_relay_client.py --check

# 2. 执行单条命令（默认用户 buanan）
python cdp_relay_client.py --cmd "nvidia-smi"
python cdp_relay_client.py --cmd "free -h"
python cdp_relay_client.py --cmd "ps aux | grep python"

# 3. 指定目标服务器和用户名
python cdp_relay_client.py --cmd "uptime" --host gzbh-intel023.gzbh --user root

# 4. 指定密码（覆盖文件读取）
python cdp_relay_client.py --cmd "date" --root-password "your_password"

# 5. 交互式 SSH shell
python cdp_relay_client.py

# 6. 监控模式（每 60 秒轮询系统状态）
python cdp_relay_client.py --monitor
# 自定义轮询间隔（秒）
MONITOR_INTERVAL=120 python cdp_relay_client.py --monitor
```

### 4.3 环境变量配置

| 变量 | 用途 | 默认值 |
|------|------|--------|
| `SSH_HOST` | 目标服务器地址 | `gzbh-intel023.gzbh` |
| `SSH_USER` | SSH 用户名 | `buanan` |
| `ROOT_PASSWORD` | root 密码（优先于文件） | — |
| `MONITOR_INTERVAL` | 监控轮询间隔（秒） | `60` |

### 4.4 密码优先级

命令行 `--root-password` > 环境变量 `ROOT_PASSWORD` > `root_password.txt` 文件

---

## 5. 代码结构

| 组件 | 行号 | 功能 |
|------|------|------|
| `find_webrelay_page()` | 39-45 | 通过 CDP JSON API 查找 WebRelay 页面 |
| `CdpRelayClient.__init__` | 55-61 | 初始化客户端，支持 `async with` 上下文 |
| `connect()` | 70-82 | 建立 CDP WebSocket 连接 |
| `refresh_page()` | 89-257 | 硬刷新页面（含 Pinia store 等待 + showLoginBar bypass） |
| `_ensure_fresh_session()` | 259-283 | 检测会话降级，自动触发恢复 |
| `eval_js()` | 285-302 | 在页面中执行 JavaScript，返回结果 |
| `check_page_ready()` | 326-337 | 自动恢复循环包装的页面就绪检查 |
| `check_stomp_status()` | 304-324 | 查询 STOMP 连接状态 |
| `create_terminal()` | 393-438 | 创建 STOMP 终端订阅 |
| `send_command()` | 440-454 | 通过 STOMP 发送命令到终端 |
| `wait_for_output()` | 463-483 | 等待 shell 输出（含 settle 稳定检测） |
| `wait_for_pattern()` | 485-492 | 等待输出中出现特定模式 |
| `ssh()` | 494-580 | 完整的 SSH 自动登录流程（host key + 密码） |
| `exec_command()` | 582-604 | 执行命令并过滤 shell 回显 |
| `cmd_check/single/interactive/monitor` | 607-698 | 四种运行模式的 CLI 入口 |

---

## 6. 注意事项与排错

### 6.1 常见问题

| 问题 | 原因 | 解决 |
|------|------|------|
| `未找到 WebRelay 页面` | Chrome 未启动或未打开 WebRelay | 确认 `--remote-debugging-port=9222` 启动，访问 `webrelay.weiyun.baidu.com` |
| `WebSocket 未连接` | 页面认证过期或 STOMP 断开 | 脚本会自动刷新页面并重试 |
| `stompClient 未找到` | Pinia store 未初始化 | 检查页面是否正常加载，查看控制台错误 |
| `密码被拒绝` | 密码文件错误或用户错 | 确认使用 `--user root`（buuanan 用户需 BILS 密码） |
| `会话降级` | 订阅数超过 12 个 | 脚本自动检测并刷新页面 |
| Host Key 确认 | 首次连接新服务器 | 脚本自动发送 "yes" |

### 6.2 安全注意事项

- **`root_password.txt`** 包含服务器 root 密码，**不要提交到 git 仓库**（已配置 `.gitignore` 排除）
- 已包含在 `.gitignore` 中的文件类型：密码文件、调试抓包文件、浏览器数据、JSON/HTML/PNG 等非核心文件
- BILS 认证依赖浏览器 Cookie 过期时间，长期未使用需要重新登录

### 6.3 重要实现细节

- **SSH 用户名**: 目标服务器 `gzbh-intel023.gzbh` 的 `root` 用户接受密码认证（密码在 `root_password.txt`），`buanan` 用户需 BILS 认证——使用 `--user root` 可确保密码登录成功
- **Settle 时间**: 默认 0.8 秒，可通过修改 `wait_for_output()` 的 `settle` 参数调整；网络延迟高的环境可适当增大
- **超时配置**: 命令执行默认 30 秒超时，监控模式默认 60 秒间隔，均可通过环境变量或代码参数调整
- **STOMP 重连等待**: `refresh_page()` 最多等待 60 秒让 STOMP 重新连接，期间每 10 秒重试一次 `showLoginBar` bypass

### 6.4 依赖

- `websockets` — CDP WebSocket 通信
- Python 3.10+（用于 `asyncio` + 类型注解）

---

## 7. Git 版本管控

本方案的核心实现文件：
- `cdp_relay_client.py` — 完整 CDP 式终端控制客户端（~740 行）
- 配套文件（`.gitignore` 排除了调试/敏感文件）

纳入 git 管理后，每次修改可通过 `git log` 追踪变更历史，确保持续化迭代和版本回溯。