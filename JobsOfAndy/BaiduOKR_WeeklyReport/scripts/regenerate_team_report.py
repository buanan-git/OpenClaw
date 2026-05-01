#!/usr/bin/env python3
"""
重新整合团队周报并准备 API 调用
"""
import json
import os
import sys
from datetime import datetime

sys.path.insert(0, '/mnt/d/OpenClaw/JobsOfAndy/BaiduOKR_WeeklyReport/scripts')
sys.path.insert(0, '/mnt/d/OpenClaw/JobsOfAndy/BaiduOKR_WeeklyReport')

# 读取配置
with open('/mnt/d/OpenClaw/JobsOfAndy/BaiduOKR_WeeklyReport/config/config.json', 'r', encoding='utf-8') as f:
    cfg = json.load(f)

STAFF_IDS = cfg['user']['staff_ids']
MY_ID = cfg['user']['my_id']
WEEKLYREPORT_DIR = '/mnt/d/OpenClaw/JobsOfAndy/BaiduOKR_WeeklyReport/scripts/WeeklyReport'

def deduplicate_lines(lines, threshold=0.85):
    if not lines:
        return []
    result = []
    for line in lines:
        is_dup = False
        for existing in result:
            if line == existing or line in existing or existing in line:
                is_dup = True
                break
        if not is_dup:
            result.append(line)
    return result

def integrate_tables(report):
    """将旧格式的 tables_markdown 整合到 weekly_work"""
    content = report.get('content', {})
    tables_md = content.get('tables_markdown', [])
    if not tables_md:
        return report

    parsed = {'part2_okr_structure': content.get('part2_okr_structure', [])}

    for table_md in tables_md:
        lines = [l for l in table_md.strip().split('\n') if l.strip()]
        content_lines = [l for l in lines if not l.startswith('| ---') and not l.startswith('|-')]
        if len(content_lines) < 2:
            continue
        first_data_line = content_lines[1] if len(content_lines) > 1 else content_lines[0]
        cells = [c.strip() for c in first_data_line.split('|')[1:-1]]
        if not cells:
            continue
        first_cell = cells[0]
        if not first_cell:
            continue

        matched_kr = None
        matched_idx = None
        for o in parsed.get('part2_okr_structure', []):
            for kr in o.get('key_results', []):
                ww = kr.get('weekly_work', [])
                for i, item in enumerate(ww):
                    if first_cell in item:
                        matched_kr = kr
                        matched_idx = i
                        break
                if matched_kr:
                    break
            if matched_kr:
                break

        if not matched_kr or matched_idx is None:
            continue

        ww = matched_kr['weekly_work']
        table_texts = set()
        for line in content_lines:
            for cell in line.split('|')[1:-1]:
                t = cell.strip()
                if len(t) >= 3:
                    table_texts.add(t)
        if not table_texts:
            continue

        def _is_table_row(item):
            item = item.strip()
            if item in table_texts:
                return True
            for t in table_texts:
                if len(item) >= 4 and len(t) >= 4:
                    if item in t or t in item:
                        return True
                elif item == t:
                    return True
            return False

        start = matched_idx
        while start > 0 and _is_table_row(ww[start - 1]):
            start -= 1
        end = matched_idx
        while end < len(ww) - 1 and _is_table_row(ww[end + 1]):
            end += 1

        matched_kr['weekly_work'] = ww[:start] + [table_md] + ww[end + 1:]

    content['part2_okr_structure'] = parsed['part2_okr_structure']
    del content['tables_markdown']

    # 重新计算 stats
    weekly_work_count = sum(
        len(kr.get('weekly_work', []))
        for o in content['part2_okr_structure']
        for kr in o.get('key_results', [])
    )
    report['stats']['weekly_work_count'] = weekly_work_count
    return report


def main():
    # 读取所有 4月20日个人周报
    reports = []
    for fname in os.listdir(WEEKLYREPORT_DIR):
        if '_2026-04-20_周报.json' in fname and not fname.startswith('团队周报'):
            path = os.path.join(WEEKLYREPORT_DIR, fname)
            with open(path, 'r', encoding='utf-8') as f:
                report = json.load(f)
            report = integrate_tables(report)
            reports.append(report)
            print(f"Loaded: {report['id']} {report['name']} (weekly_work_count={report['stats']['weekly_work_count']})")

    print(f"\nTotal reports: {len(reports)}")

    # 按 STAFF_IDS 排序
    reports_dict = {r['id']: r for r in reports}
    ordered_reports = []
    missing_ids = []
    for sid in STAFF_IDS:
        if sid in reports_dict:
            ordered_reports.append(reports_dict[sid])
        else:
            missing_ids.append(sid)

    for r in reports:
        if r['id'] not in STAFF_IDS:
            ordered_reports.append(r)
            print(f"Extra: {r['id']} {r['name']}")

    print(f"Ordered: {len(ordered_reports)}, Missing: {missing_ids}")

    # 保存整合后的个人周报
    for report in reports:
        fname = f"{report['name']}_{report['date']}_周报.json"
        path = os.path.join(WEEKLYREPORT_DIR, fname)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"Saved integrated: {fname}")

    # 构建团队周报
    base_okr_structure = reports_dict.get(MY_ID, {}).get('content', {}).get('part2_okr_structure', [])
    if not base_okr_structure and ordered_reports:
        base_okr_structure = ordered_reports[0]['content']['part2_okr_structure']

    weekly_work_map = {}
    for o in base_okr_structure:
        o_id = o.get('id', '')
        weekly_work_map[o_id] = {}
        for kr in o.get('key_results', []):
            kr_id = kr.get('id', '')
            weekly_work_map[o_id][kr_id] = []

    all_part1 = []
    all_metrics = {'业务核心指标': [], '主要项目': [], '下周重点工作': []}

    for report in ordered_reports:
        if report.get('id') == MY_ID:
            continue
        content = report.get('content', {})
        all_part1.extend(content.get('part1_work_summary', []))
        metrics = content.get('part3_metrics', {})
        for key in all_metrics.keys():
            if key in metrics:
                all_metrics[key].extend(metrics[key])
        for o in content.get('part2_okr_structure', []):
            o_id = o.get('id', '')
            if o_id in weekly_work_map:
                for kr in o.get('key_results', []):
                    kr_id = kr.get('id', '')
                    if kr_id in weekly_work_map[o_id]:
                        weekly_work_map[o_id][kr_id].extend(kr.get('weekly_work', []))

    all_part1 = deduplicate_lines(all_part1)
    for key in all_metrics.keys():
        all_metrics[key] = deduplicate_lines(all_metrics[key])

    optimized_okr_structure = []
    for o in base_okr_structure:
        o_id = o.get('id', '')
        o_title = o.get('title', '')
        optimized_krs = []
        for kr in o.get('key_results', []):
            kr_id = kr.get('id', '')
            kr_title = kr.get('title', '')
            weekly_work = deduplicate_lines(weekly_work_map.get(o_id, {}).get(kr_id, []))
            optimized_krs.append({'id': kr_id, 'title': kr_title, 'weekly_work': weekly_work})
        optimized_okr_structure.append({'id': o_id, 'title': o_title, 'key_results': optimized_krs})

    members = []
    if MY_ID in reports_dict:
        members.append({'id': MY_ID, 'name': reports_dict[MY_ID]['name'], 'status': 'success', 'order': 1, 'is_base': True})
    else:
        members.append({'id': MY_ID, 'name': None, 'status': 'missing', 'order': 1, 'is_base': True})

    order = 2
    for sid in STAFF_IDS:
        if sid == MY_ID:
            continue
        if sid in reports_dict:
            members.append({'id': sid, 'name': reports_dict[sid]['name'], 'status': 'success', 'order': order, 'is_base': False})
        else:
            members.append({'id': sid, 'name': None, 'status': 'missing', 'order': order, 'is_base': False})
        order += 1

    team_report = {
        'report_type': 'team_weekly_v10',
        'generate_time': datetime.now().isoformat(),
        'base_employee': {'id': MY_ID, 'name': reports_dict.get(MY_ID, {}).get('name')},
        'member_count': len(members),
        'members': members,
        'content': {
            'part1_work_summary': all_part1,
            'part2_okr_structure': optimized_okr_structure,
            'part3_metrics': all_metrics
        },
        'stats': {
            'part1_count': len(all_part1),
            'o_count': len(optimized_okr_structure),
            'kr_count': sum(len(o.get('key_results', [])) for o in optimized_okr_structure),
            'weekly_work_count': sum(
                len(kr.get('weekly_work', []))
                for o in optimized_okr_structure
                for kr in o.get('key_results', [])
            ),
            'metrics_count': sum(len(v) for v in all_metrics.values())
        }
    }

    week_suffix = '2026.4.20-4.26'
    json_file = os.path.join(WEEKLYREPORT_DIR, f'团队周报_{week_suffix}.json')
    with open(json_file, 'w', encoding='utf-8') as f:
        json.dump(team_report, f, ensure_ascii=False, indent=2)
    print(f"\nTeam report saved: {json_file}")
    print(f"  part1: {team_report['stats']['part1_count']}")
    print(f"  o_count: {team_report['stats']['o_count']}")
    print(f"  kr_count: {team_report['stats']['kr_count']}")
    print(f"  weekly_work_count: {team_report['stats']['weekly_work_count']}")
    print(f"  metrics_count: {team_report['stats']['metrics_count']}")

    table_count = 0
    for o in optimized_okr_structure:
        for kr in o['key_results']:
            for w in kr['weekly_work']:
                if '\n' in w and w.strip().startswith('|'):
                    table_count += 1
                    break
    print(f"  KRs with markdown tables: {table_count}")

    # 构造 API prompt
    with open('/mnt/d/OpenClaw/JobsOfAndy/BaiduOKR_WeeklyReport/config/prompts/WeeklyReportOptimizePrompt_API.md', 'r', encoding='utf-8') as f:
        prompt_text = f.read()

    # 构造请求体
    team_json_str = json.dumps(team_report, ensure_ascii=False)
    api_request = {
        "model": "glm-5",
        "messages": [
            {"role": "system", "content": prompt_text},
            {"role": "user", "content": team_json_str}
        ],
        "temperature": 0.7,
        "max_tokens": 16000
    }

    api_request_file = os.path.join(WEEKLYREPORT_DIR, f'api_request_{week_suffix}.json')
    with open(api_request_file, 'w', encoding='utf-8') as f:
        json.dump(api_request, f, ensure_ascii=False, indent=2)
    print(f"\nAPI request saved: {api_request_file}")

    # 同时保存纯文本版本便于手动复制
    prompt_with_data = prompt_text + "\n\n===== 原始团队周报 JSON =====\n\n" + team_json_str
    prompt_file = os.path.join(WEEKLYREPORT_DIR, f'api_prompt_{week_suffix}.txt')
    with open(prompt_file, 'w', encoding='utf-8') as f:
        f.write(prompt_with_data)
    print(f"Prompt+data saved: {prompt_file}")


if __name__ == '__main__':
    main()
