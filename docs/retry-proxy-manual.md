# retry-proxy.js 使用手册

**文件位置**: `/home/baa/.claude/retry-proxy.js` (WSL)

**最后更新**: 2026-04-08

---

## 1. 简介

retry-proxy.js 是一个针对 `oneapi-comate.baidu-int.com` 的自动重试代理服务，专门解决后台 LLM 响应慢、channel ARN 错误、网络抖动等问题。

### 核心功能

| 功能 | 说明 |
|------|------|
| 自动重试 | 最多 20 次重试，解决临时性错误 |
| DNS 缓存 | 10 分钟 TTL，避免 DNS 解析延迟 |
| 错误识别 | 自动识别 channel ARN 错误并重试 |
| 网络容错 | 自动重试 ECONNRESET、ETIMEDOUT、DNS 失败等 |

---

## 2. 快速使用

### 启动代理

```bash
# 默认端口 18899
node /home/baa/.claude/retry-proxy.js

# 指定端口
node /home/baa/.claude/retry-proxy.js 18900

# 后台运行
nohup node /home/baa/.claude/retry-proxy.js > /tmp/retry-proxy.log 2>&1 &
```

### 检查状态

```bash
# 检查端口
lsof -i :18899

# 检查进程
pgrep -f retry-proxy

# 查看日志（如果后台运行）
tail -f /tmp/retry-proxy.log
```

### 停止代理

```bash
# 找到进程并杀掉
pkill -f retry-proxy.js

# 或使用 PID
kill $(pgrep -f retry-proxy.js)
```

---

## 3. 配置 Claude Code

在 `~/.claude/settings.json` 中配置：

```json
{
  "env": {
    "ANTHROPIC_BASE_URL": "http://127.0.0.1:18899",
    "ANTHROPIC_API_KEY": "your-api-key",
    "ANTHROPIC_MODEL": "glm-5"
  }
}
```

---

## 4. 核心参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| PORT | 18899 | 监听端口（可通过命令行参数覆盖） |
| UPSTREAM | https://oneapi-comate.baidu-int.com | 上游 API 地址 |
| MAX_RETRIES | 20 | 最大重试次数 |
| RETRY_DELAY_MS | 100 | 重试间隔（毫秒） |
| DNS_TTL | 600000 | DNS 缓存有效期（10分钟） |

---

## 5. 自动重试的错误类型

### HTTP 错误

- **channel ARN 错误** (500 响应，消息包含 "channel ARN" 或 "not found in channel")

### 网络错误

- ECONNRESET - 连接被重置
- ETIMEDOUT - 连接超时
- EAI_AGAIN - DNS 临时解析失败
- ENOTFOUND - DNS 解析失败
- socket hang up - 连接断开
- upstream timeout - 上游超时

---

## 6. 日志输出

代理会定期输出统计信息（每 5 分钟）：

```
[21:30:00] 📊 total=123 ok=120 retry=15 fail=0 dns_cache_age=245s
```

| 字段 | 说明 |
|------|------|
| total | 总请求数 |
| ok | 成功请求数 |
| retry | 重试次数 |
| fail | 最终失败数 |
| dns_cache_age | DNS 缓存已使用时间 |

---

## 7. 故障排查

### 问题：端口被占用

```bash
# 查看占用进程
lsof -i :18899

# 杀掉进程
kill -9 <PID>
```

### 问题：DNS 解析失败

代理有 DNS 缓存，如果上游域名无法解析：
1. 检查网络连接
2. 检查 DNS 配置 (/etc/resolv.conf)
3. 重启代理（会重新解析 DNS）

### 问题：上游超时

可能是 oneapi-comate.baidu-int.com 服务问题：
1. 检查内网连接（这是百度内网服务）
2. 联系服务负责人

---

## 8. 源码位置

```
WSL 路径:  /home/baa/.claude/retry-proxy.js
Windows:   \\wsl$\Ubuntu\home\baa\.claude\retry-proxy.js
```

---

## 9. 相关项目

| 项目 | 端口 | 说明 |
|------|------|------|
| retry-proxy.js | 18899 | 轻量重试代理（当前使用） |
| openclaw-proxy | 8080 | 完整代理 + 浏览器自动化 |

---

*文档结束*
