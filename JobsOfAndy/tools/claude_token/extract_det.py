import re, glob, os

log_dir = 'MultiLLMSearch/releaseLog/win-log/'
# Find the 28th subprocess log (the final one for C62)
# The main log is the 28th one
main_log = 'MultiLLMSearch/releaseLog/win-log/main_20260507_005905_1_2_3_4_5_6_7_8_9_10_11_12_13_14_15_16_17_18_19_20_21_22_23_24_25_26_27_28.log'

with open(main_log, 'r', encoding='utf-8', errors='replace') as f:
    for line in f:
        # Find all detection_overhead_ms in node_timing JSON
        if 'detection_overhead_ms' in line and '节点耗时' in line:
            print(line.strip())
        # Find stderr detection overhead
        if '检测开销耗时' in line:
            print(line.strip())

print('=== Subprocess logs ===')
# Check all logs for child process node_timing
log_dir = 'MultiLLMSearch/releaseLog/win-log/'
for fn in sorted(glob.glob(os.path.join(log_dir, 'main_20260507_005905*.log'))):
    with open(fn, 'r', encoding='utf-8', errors='replace') as f:
        content = f.read()
    # Look for child process node_timing lines
    child_timings = re.findall(r'(\[.*?\])\s+节点耗时:.*?detection_overhead_ms["\: ]+(\d+)', content)
    for match in child_timings:
        print(f'{os.path.basename(fn)}: {match[0]} detection={match[1]}ms')
    # Also find stderr output
    stderr_det = re.findall(r'检测开销耗时: (\d+)ms', content)
    for det in stderr_det:
        print(f'{os.path.basename(fn)}: stderr detection_overhead={det}ms')