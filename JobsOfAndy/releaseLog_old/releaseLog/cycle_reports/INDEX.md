# Cycle Reports Index

| Cycle | 日期 | 通过率 | 聚合 | 决策 | 报告 |
|-------|------|--------|------|------|------|
| **17** | **2026-05-04** | **22/27 (81.5%)** | **3/3** | **VERIFIED** — search_id 修复生效（全部真实 UUID），数据流水线恢复，有效基线 9,459ms（+17.2% vs 基准 11,428ms），接近 20% 目标 | **[cycle17_analysis_report.md](./cycle17_analysis_report.md)** |
| **16** | **2026-05-04** | **23/27 (85.2%)** | **3/3** | rollback — stable_required 17→12 误操作致回归 + search_id 硬编码回退，Cycle 17 修复 | **[cycle16_analysis_report.md](./cycle16_analysis_report.md)** |
| **15** | **2026-05-04** | **25/27 (92.6%)** | **3/3** | **VERIFIED** — check_interval 1.0→0.3 + KM NOISE_STABLE 180→120，无功能回归 | **[cycle15_analysis_report.md](./cycle15_analysis_report.md)** |
| 14 | 2026-05-04 | 22/27 (81.5%) | 3/3 | **VERIFIED** — KM累计基线修复，超越基线82.6% | [cycle14_analysis_report.md](./cycle14_analysis_report.md) |
| 13 | 2026-05-04 | 16/27 (59.3%) | 3/3 | cycle+1: KM get_response_length()累计基线修复 | [cycle13_analysis_report.md](./cycle13_analysis_report.md) |
| 12 | 2026-05-03 | 15/27 (55.6%) | 3/3 | cycle+1: 修复KM生成中超时 + DB input_not_found | [cycle12_analysis_report.md](./cycle12_analysis_report.md) |