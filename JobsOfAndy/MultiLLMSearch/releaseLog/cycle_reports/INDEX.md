# 迭代报告索引

跨轮次性能与功能趋势汇总。每轮完成分析后自动追加一行。

| Cycle | 日期 | 通过率 | 聚合 | 性能摘要 | 决策 |
|-------|------|--------|------|----------|------|
| 7 | 2026-05-03 | 77.8% (21/27) | 3/3 | QW/GM失效拖累整体; DS 58.1s/KM 58.1s/GPT 67.6s/DB 69.2s/CD 92.6s | cycle+1 (QW/GM根因修正) |
| 8 | 2026-05-03 | 74.1% (20/27) | 3/3 | 6平台稳定; CD新增COPY_FAILED; QW/GM 6/27失败; DS 70.9s/KM 72.7s/GPT 60.0s/CD 36.5s(成功) | cycle+1 (QW Chrome崩溃+GM CAPTCHA+CD复制增强+DB动态NOISE_STABLE) |
| 9 | 2026-05-03 | **18.5% (5/27)** | 2/3 | 严重回归: --enable-logging --v=1触发multi_search.py 'connect'关键词假阳性CDP端口失败(14/27次) + '重试按钮不存在'(6次). API-only MIMO 3/3正常. | 回退诊断日志+加固错误解析 → cycle=10 |
| 10 | 2026-05-03 | 40.7% (11/27) | 3/3 | CDP假阳性修复✅验证通过(GPT 3/3全恢复); 新暴露: COPY_FAILED ~9次(KM/DB/DS) + ConfigLoader提前退出~6次(CD/QW/GM). 排除GM后45.8%远低于基线79.2%. 测试重叠执行恶化clipboard竞争. | **不提交git** → cycle+1 (修复COPY_FAILED+测试基础设施加固) |
| 11 | 2026-05-03 | **37.0% (10/27)** | 3/3 | P2(clipboard重试)✅COPY_FAILED归零; P3(MONITOR诊断)✅有效—browser_launch_failed/submit_failed精确定位; P1(互斥锁)✅单次无重叠. 但新增"重试按钮不存在"主导失败(~11次,65%), 掩盖实际平台表现. 排除GM后41.7% << 79.2%基线. | **不提交git** → cycle+1 (修复UAT重试按钮机制) |