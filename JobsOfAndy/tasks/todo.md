# Task Board

## 🔴 紧急 / 当前进行中

- [ ] （当前任务描述）

## 📋 待办积压

- [ ] **GM 长会话 session 累积导致 wait_response 超时**（2026-05-13 首次观察）
  - **现象**：同一 Gemini chat 会话累积 ≥13 条 model-response 后，新提交 30s 内 baseline 完全不变，wait_response 走满 250s 超时失败（main_20260513_140255_1_2_3_4_5.log line 780-822）。手动在工具页面重试一次立即成功。
  - **根因**：handler refresh policy 是「60min 不刷新」，长 session 下 Gemini 服务端疑似静默限流/排队，页面 DOM 无内容变化
  - **方案 A（采纳）**：在 GM handler 层增加基于 model-response 累积数量的刷新策略 —— 当 `document.querySelectorAll('model-response').length >= N`（建议 N=8–10）时，强制刷新页面/新建 chat 后再提交
  - **实施位置**：`libs/tokenless/llmchat_final.py` GM handler 的页面导航分支（现有 `[页面] 距上次请求 XX秒` 判断处）
  - **验证**：修复后再跑一次全平台回归，确认 GM 在累积场景下不再超时

## ✅ 已完成

- [x] 

---

## 🧠 History Knacks（已解决问题，禁止重复解决）

<!-- 格式：问题描述 → 解法 → 原因 -->

### 示例格式
- **问题：** Cloudflare Pages 部署后样式丢失
  **解法：** 检查 `_headers` 文件的 Content-Type 设置
  **原因：** CDN 缓存了错误的 MIME type

---

## 📝 Session 记录

### YYYY-MM-DD
- 完成了：
- 遗留问题：
- 新增教训：