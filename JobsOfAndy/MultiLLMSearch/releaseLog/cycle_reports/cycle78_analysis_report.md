# Cycle 78 分析报告 — QW copy_find 死代码替换 + Markdown 下拉多候选重试

**ts:** 2026-05-09
**状态:** test_done
**类型:** normal（全量回归）
**qa:** ts=2026-05-09T03:15 test_done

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

## UAT 结果

### 质量
- **54/54 raw pass (100%)** — 0 crash, 0 timeout
- **50/54 quality pass (92.6%)**
- CD 3x content_too_short (travel_plan 95ch, python_vs_java 96ch — 差4-5字符, 已知选择器问题 C58起)
- MIMO 1x content_too_short (travel_plan 11ch — API平台问题)
- GM 1x error (nlp_history response_not_stable 287s — 已知GM平台问题)

### QW copy_find 验证结果 🏆

| Prompt | C77 copy_find | C78 copy_find | 改善 | C78 QW有效基线 |
|--------|--------------|--------------|------|---------------|
| python_vs_java | 17,613ms | **884ms** | **-95.0%** 🏆 | 9,907ms |
| climate_change | 6,076ms | 830ms | -86.3% ✅ | 10,567ms |
| ai_intro | 4,359ms | 582ms | -86.6% ✅ | 7,978ms |
| black_hole | 5,179ms | 612ms | -88.2% ✅ | 9,363ms |
| nlp_history | 5,280ms | 849ms | -83.9% ✅ | 14,034ms |
| travel_plan | 36,834ms | 1,346ms | -96.3% ✅ | 10,269ms |
| **综合** | **~16,587ms** | **~850ms avg** | **-94.9%** 🏆 | **10,353ms** |

### 7平台有效基线

| 平台 | C78 | C77 | vs C77 | 5s差距 |
|------|-----|-----|--------|--------|
| **QW** | **10,353ms** | 16,587ms | **-37.6% 🏆** | ~5.4s 🟡 |
| DS | 6,730ms | 6,726ms | 持平 | ~1.7s 🟢 |
| GPT | 9,475ms | 11,086ms | -14.5% ✅ | ~4.5s 🟡 |
| KM | 11,872ms | 11,281ms | +5.2% | ~6.9s 🟠 |
| CD | 14,272ms | 10,963ms | +30.2%⚠️(3x content_too_short) | ~9.3s 🔴 |
| GM | 26,544ms | 17,457ms | +52.1%⚠️(仅5/6有效) | ~21.5s 🔴 |
| DB | 37,084ms | 31,890ms | +16.3%⚠️(环境) | ~32.1s 🔴 |

### 回归检查
- **非QW平台无代码引入回归**: DS/GPT/KM 稳定; CD/GM/DB 变化均由已知问题或环境噪声解释
- **CD 3x content_too_short**: 不涉及本轮代码, 长期已知问题

### QW剩余瓶颈
- **detection_overhead**: nlp_history 8,089ms (其他prompt 2,418-5,045ms)
- **copy_find已不再是瓶颈**: 全prompt 582-1,346ms ✅

### 建议 Cycle 79 方向
- **DB copy_find 专项优化** — 唯一未优化平台, nlp_history 62,302ms极端
- CD content_too_short — 选择器对齐修复
- QW detection_overhead — copy_find修复后已成为QW新瓶颈

### 预期效果（原始估算 vs 实际）

| Prompt | C77 copy_find | 原始预期 | 实际 | 超预期 |
|--------|--------------|---------|------|--------|
| python_vs_java | 17,613ms | ~1-3s | **884ms** | ✅ 超预期 |
| climate_change | 6,076ms | ~6s | **830ms** | ✅ 超预期 |
| ai_intro | 4,359ms | ~5-7s | **582ms** | ✅ 超预期 |
| black_hole | 5,179ms | ~5-7s | **612ms** | ✅ 超预期 |
| nlp_history | 5,280ms | ~5s | **849ms** | ✅ 超预期 |
| travel_plan | 36,834ms | ~5s | **1,346ms** | ✅ 超预期 |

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