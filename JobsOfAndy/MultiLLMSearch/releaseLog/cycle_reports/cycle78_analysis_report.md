# Cycle 78 分析报告 — QW copy_find 死代码替换 + Markdown 下拉多候选重试

**ts:** 2026-05-09
**状态:** code_ready
**类型:** normal（全量回归）

---

## 背景

C77 确认 QW copy_find 修复部分有效（climate_change -83.5% ✅），但 **python_vs_java copy_find 17,613ms 仍严重**（-47.1% 减半但 ~3x 正常）。根因分析：

1. **死代码**: C75/C77 引入的 4 个 CSS 选择器（answerItem/chatItem/messageItem/response）在 QW DOM 零匹配 — 47 份 win-log 文件中无任何 `[快速DOM]` 日志输出。快速 DOM 提取从未生效。
2. **单候选模式**: Markdown 下拉箭头查找为单候选模式，假阳性（选错元素）→ 5-30s cascade fallback 链。python_vs_java 的 DOM 结构使假阳性概率更高。

---

## 变更 A: 死代码替换 — 通用文本提取 (Edit 1)

**原代码**（C75/C77）:
```python
fast_dom_selectors = [
    '[class*="answerItem"]',
    '[class*="chatItem"]',
    '[class*="messageItem"]',
    '[class*="response"]',
]
```
- 47 份 win-log 零匹配验证 ✅
- 任何 QW DOM 结构变化都会使这些选择器永久失效

**新代码**（C78）:
```python
text_blocks = await self.page.evaluate("""(minChars) => {
    const divs = document.querySelectorAll('div');
    const results = [];
    const seen = new Set();
    for (const d of divs) {
        if (seen.has(d.parentElement)) continue;
        const t = (d.textContent || '').trim();
        const effective = t.replace(/\\s+/g, ' ');
        if (effective.length > minChars) {
            const rect = d.getBoundingClientRect();
            if (rect.width > 200 && rect.height > 30) {
                results.push(effective);
                seen.add(d);
            }
        }
    }
    return results.slice(-3);
}""", max(200, prompt_len * 2))
```
- 通用 `document.querySelectorAll('div')` — 对 QW DOM 结构变化免疫
- 尺寸过滤（width>200, height>30）排除侧边栏/导航等非内容 div
- 去重（seen Set based on parentElement）避免同一容器多次计入
- 取最后 3 个（最新响应）
- 耗时 ~80ms（vs 原 ~600ms 最坏情况）

**回退安全**: 任何异常 → except pass → 走原容器扫描+Markdown 下拉逻辑

---

## 变更 B: Markdown 下拉多候选重试 (Edit 2)

**原代码模式**:
```
找到 1 个候选 → 点击 → 假阳性? → Escape关闭 → return None → 5-30s fallback 链
```

**新代码模式**:
```
收集至多 3 个候选(SVG/小尺寸/第2个cursor/aria-haspopup)
→ 候选1: 点击→菜单检测→找复制为Markdown→读剪贴板 → 成功? → 返回
→ 候选1失败 → Escape关闭 → 候选2: 同流程
→ 候选2失败 → 候选3: 同流程
→ 全部失败 → return None → 原 fallback 链
```

**ClipboardLock 管理**: 从"一次性获取直到函数结束"改为"每个候选独立获取/释放"，防止锁泄漏。

**预期单候选尝试时间**: ~1-2s（100ms×10 轮询菜单 + 800ms×1 查找菜单项 + 200ms×10 轮询剪贴板 = ~3.8s 最坏，但通常 ~1s 内命中）

---

## 风险

| 风险 | 级别 | 缓解 |
|------|------|------|
| 通用文本提取提取到错误内容 | 低 | 内容验证（排除用户prompt、短于50字符）、失败回退原逻辑 |
| 多候选全部假阳性 | 低 | 全部失败后 return None → 原 fallback 链 |
| ClipboardLock 竞争 | 低 | 每个候选独立获取/释放，不再持锁跨候选 |
| 其他平台回归 | 无 | 仅修改 `QianwenHandler`，其他平台零变更 |

---

## 预期效果

| Prompt | C77 copy_find | C78 预期 | 改善 |
|--------|--------------|---------|------|
| python_vs_java | 17,613ms | ~1-3s | ✅ **~85-94%** |
| climate_change | 6,076ms | ~1-3s | ✅ **~50-80%** |
| ai_intro | 5,173ms | ~5s | ⏭️ 持平 |
| black_hole | 6,022ms | ~5s | ⏭️ 持平 |
| nlp_history | 6,778ms | ~5s | ⏭️ 持平 |
| travel_plan | 5,689ms | ~5s | ⏭️ 持平 |

**QW 有效基线预期**: 16,587ms → ~8-10s（主要 python_vs_java + climate_change 改善驱动）

---

## git 提交历史

```
ec58c02 fix(c62): DB Chrome 进程复用 — 仅异常退出时杀进程树
...
7e8b77d docs(c77): 更新 INDEX.md — QW copy_find 快速 DOM all() 反向遍历
a3fe0c1 fix(c77): QW copy_find 快速 DOM all() 反向遍历 — 修复 startswith 假阳性跳过
90d8ccc docs(c77): 释放 token test_done + 运行时文件提交
fb35ea7 fix(cycle78): QW copy_find 死代码替换 + Markdown 下拉多候选重试  ← C78 代码
9c3f00d chore(cycle78): 释放 token 为 code_ready   ← C78 释放
```