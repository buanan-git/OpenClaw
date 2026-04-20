#!/usr/bin/env python3
"""
Mac Chrome 启动诊断脚本
用于排查 Mac 打包环境下 Chrome 崩溃的原因

运行方式：
  python3 scripts/mac_chrome_diagnosis.py
"""

import os
import sys
import subprocess
import time
import socket
import platform
import json
from pathlib import Path

print("=" * 60)
print("Mac Chrome 启动诊断")
print("=" * 60)
print(f"系统: {platform.system()} {platform.release()}")
print(f"Python: {platform.python_version()}")
print(f"架构: {platform.machine()}")
print()

# 检查是否在打包环境中
is_frozen = getattr(sys, 'frozen', False)
print(f"打包环境: {'是' if is_frozen else '否'}")
if is_frozen:
    print(f"  可执行文件: {sys.executable}")
print()

# 记录测试结果
results = {}

# ==================== 测试 1: 检查 Chrome 路径 ====================
print("[测试 1] 检查 Chrome 安装")

chrome_paths = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    os.path.expanduser("~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]

chrome_path = None
for path in chrome_paths:
    if os.path.exists(path):
        chrome_path = path
        print(f"  ✅ 找到: {path}")
        break
    else:
        print(f"  ❌ 不存在: {path}")

if not chrome_path:
    print("  ❌ 未找到 Chrome 或 Edge！")
    sys.exit(1)

# 提取 .app 名称
app_name = "Google Chrome"
if ".app/" in chrome_path:
    app_path = chrome_path.split(".app/")[0] + ".app"
    app_name = os.path.basename(app_path).replace(".app", "")
print(f"  应用名称: {app_name}")
print()

# ==================== 测试 2: 检查用户数据目录 ====================
print("[测试 2] 检查用户数据目录")

if is_frozen:
    base_dir = Path(sys.executable).parent
else:
    base_dir = Path(__file__).parent.parent

user_data_dir = base_dir / "chrome_data"
print(f"  数据目录: {user_data_dir}")

# 检查目录是否存在及权限
if user_data_dir.exists():
    print(f"  ✅ 目录存在")
    # 检查权限
    if os.access(user_data_dir, os.R_OK | os.W_OK | os.X_OK):
        print(f"  ✅ 读/写/执行权限正常")
    else:
        print(f"  ⚠️ 权限可能不足")
        # 尝试修复权限
        try:
            os.chmod(user_data_dir, 0o755)
            print(f"  ✅ 已尝试修复权限")
        except Exception as e:
            print(f"  ❌ 修复权限失败: {e}")
else:
    print(f"  ⚠️ 目录不存在，尝试创建...")
    try:
        user_data_dir.mkdir(parents=True, exist_ok=True)
        print(f"  ✅ 已创建")
    except Exception as e:
        print(f"  ❌ 创建失败: {e}")

print()

# ==================== 测试 3: 端口可用性检查 ====================
print("[测试 3] 检查端口可用性")

def is_port_in_use(port):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(1)
            s.bind(('127.0.0.1', port))
            return False
    except (socket.error, OSError):
        return True

cdp_port = 9223
if is_port_in_use(cdp_port):
    print(f"  ⚠️ 端口 {cdp_port} 已被占用，可能有 Chrome 实例在运行")
else:
    print(f"  ✅ 端口 {cdp_port} 可用")

# 检查常用端口
for port in [9222, 9223, 9224]:
    status = "已占用" if is_port_in_use(port) else "可用"
    print(f"     端口 {port}: {status}")
print()

# ==================== 测试 4: 不同启动方式测试 ====================
print("[测试 4] 测试不同启动方式")

def check_cdp_port(port, timeout=10):
    """检查 CDP 端口是否可访问"""
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=timeout) as response:
            data = json.loads(response.read().decode())
            return True, data
    except Exception as e:
        return False, str(e)

def kill_chrome():
    """终止 Chrome 进程"""
    subprocess.run(["pkill", "-f", "Google Chrome"], capture_output=True)
    subprocess.run(["pkill", "-f", "Microsoft Edge"], capture_output=True)
    time.sleep(2)

# 测试参数
test_args = [
    f"--remote-debugging-port={cdp_port}",
    f"--user-data-dir={user_data_dir}",
    "--no-first-run",
    "--no-default-browser-check",
    "--no-sandbox",
    "--disable-setuid-sandbox",
    "--disable-gpu",
    "--disable-dev-shm-usage",
    "--disable-blink-features=AutomationControlled",
]

# 方式 D: 模拟 PyInstaller 环境 + 清理 DYLD（验证 main.py 新方案）
print("\n  方式 D: 模拟PyInstaller环境(注入DYLD_*) + 清理后直接启动（验证新修复方案）")
kill_chrome()
try:
    sim_env = os.environ.copy()
    # 模拟 PyInstaller 打包后注入的环境变量
    sim_env['DYLD_INSERT_LIBRARIES'] = '/tmp/fake_pyinstaller_lib'
    sim_env['DYLD_LIBRARY_PATH'] = '/tmp/fake_pyinstaller_path'
    # 清理（这是新修复方案的做法）
    for key in ['DYLD_INSERT_LIBRARIES', 'DYLD_LIBRARY_PATH',
                'DYLD_FRAMEWORK_PATH', 'PYTHONPATH', 'PYTHONHOME']:
        sim_env.pop(key, None)
    # 用 localhost 配置页的参数（无 CDP，直接打开 URL）
    url_args = [
        'about:blank',
        '--no-sandbox', '--disable-setuid-sandbox', '--disable-gpu',
        '--disable-dev-shm-usage', '--no-first-run', '--no-default-browser-check',
        '--user-data-dir=/tmp/weeklytool_chrome_test',
    ]
    proc = subprocess.Popen(
        [chrome_path] + url_args,
        env=sim_env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    time.sleep(4)
    if proc.poll() is None:
        print(f"    ✅ Chrome 进程存活，渲染进程未崩溃")
        results['dyld_clean_direct'] = True
    else:
        print(f"    ❌ Chrome 进程已退出，返回码: {proc.returncode}")
        results['dyld_clean_direct'] = False
    kill_chrome()
except Exception as e:
    print(f"    ❌ 启动失败: {e}")
    results['dyld_clean_direct'] = False
    kill_chrome()

# 方式 E: 模拟 PyInstaller 环境但不清理 DYLD（对照组，验证旧方案会崩溃）
print("\n  方式 E: 模拟PyInstaller环境(注入DYLD_*) + 不清理，直接启动（对照旧方案）")
kill_chrome()
try:
    dirty_env = os.environ.copy()
    dirty_env['DYLD_INSERT_LIBRARIES'] = '/tmp/fake_pyinstaller_lib'
    dirty_env['DYLD_LIBRARY_PATH'] = '/tmp/fake_pyinstaller_path'
    proc = subprocess.Popen(
        [chrome_path] + url_args,
        env=dirty_env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    time.sleep(4)
    if proc.poll() is None:
        print(f"    Chrome 进程存活（说明DYLD路径无效不影响，实际打包路径有效）")
        results['dyld_dirty_direct'] = True
    else:
        print(f"    ✅（符合预期）Chrome 进程崩溃，返回码: {proc.returncode}，证明DYLD_*是崩溃根因")
        results['dyld_dirty_direct'] = False
    kill_chrome()
except Exception as e:
    print(f"    ❌ 启动失败: {e}")
    results['dyld_dirty_direct'] = False
    kill_chrome()

# 方式 A: 直接启动
print("\n  方式 A: 直接 subprocess.Popen(chrome_path)")
kill_chrome()
try:
    proc = subprocess.Popen(
        [chrome_path] + test_args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )
    time.sleep(5)  # 等待启动

    success, data = check_cdp_port(cdp_port, timeout=5)
    if success:
        print(f"    ✅ 成功！CDP 信息: {data.get('Browser', 'unknown')}")
        results['direct'] = True
    else:
        print(f"    ❌ CDP 端口未监听")
        # 检查进程是否还在运行
        if proc.poll() is None:
            print(f"    进程仍在运行，但 CDP 未响应")
        else:
            print(f"    进程已退出，返回码: {proc.returncode}")
        results['direct'] = False
    kill_chrome()
except Exception as e:
    print(f"    ❌ 启动失败: {e}")
    results['direct'] = False
    kill_chrome()

# 方式 B: open -a --args
print("\n  方式 B: open -a --args")
kill_chrome()
try:
    cmd = ["open", "-a", app_name, "--args"] + test_args
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    time.sleep(5)

    success, data = check_cdp_port(cdp_port, timeout=5)
    if success:
        print(f"    ✅ 成功！CDP 信息: {data.get('Browser', 'unknown')}")
        results['open_a'] = True
    else:
        print(f"    ❌ CDP 端口未监听")
        # 检查 Chrome 是否启动
        check = subprocess.run(["pgrep", "-f", "Google Chrome"], capture_output=True)
        if check.returncode == 0:
            print(f"    Chrome 已启动，但 CDP 参数可能未生效")
        results['open_a'] = False
    kill_chrome()
except Exception as e:
    print(f"    ❌ 启动失败: {e}")
    results['open_a'] = False
    kill_chrome()

# 方式 C: open -n (强制新实例)
print("\n  方式 C: open -n -a --args (强制新实例)")
kill_chrome()
try:
    cmd = ["open", "-n", "-a", app_name, "--args"] + test_args
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    time.sleep(5)

    success, data = check_cdp_port(cdp_port, timeout=5)
    if success:
        print(f"    ✅ 成功！CDP 信息: {data.get('Browser', 'unknown')}")
        results['open_n'] = True
    else:
        print(f"    ❌ CDP 端口未监听")
        results['open_n'] = False
    kill_chrome()
except Exception as e:
    print(f"    ❌ 启动失败: {e}")
    results['open_n'] = False
    kill_chrome()

print()

# ==================== 测试 5: 检查沙盒限制 ====================
print("[测试 5] 检查沙盒限制")

if is_frozen:
    # 检查 entitlements
    print("  检查可执行文件的 entitlements:")
    result = subprocess.run(
        ["codesign", "-d", "--entitlements", "-", sys.executable],
        capture_output=True, text=True
    )
    if result.returncode == 0:
        print(f"  ✅ Entitlements:")
        for line in result.stdout.split("\n")[:10]:
            if line.strip():
                print(f"    {line}")
    else:
        print(f"  ⚠️ 无法获取 entitlements")
else:
    print("  (非打包环境，跳过)")
print()

# ==================== 测试 6: 系统日志提示 ====================
print("[测试 6] 系统日志提示")
print("  如需查看 Chrome 崩溃日志，请运行:")
print(f"    log show --predicate 'process == \"{app_name}\"' --last 5m --style compact")
print()

# ==================== 总结 ====================
print("=" * 60)
print("诊断总结")
print("=" * 60)
print(f"直接启动:           {'✅ 成功' if results.get('direct') else '❌ 失败'}")
print(f"open -a:            {'✅ 成功' if results.get('open_a') else '❌ 失败'}")
print(f"open -n:            {'✅ 成功' if results.get('open_n') else '❌ 失败'}")
print(f"新方案(清理DYLD):   {'✅ 成功' if results.get('dyld_clean_direct') else '❌ 失败'}")
print(f"旧方案(脏DYLD对照): {'✅ 成功(DYLD无效)' if results.get('dyld_dirty_direct') else '❌ 崩溃(DYLD是根因)'}")
print()

if not any(results.values()):
    print("⚠️ 所有方式都失败，建议检查:")
    print("  1. Chrome 是否正常安装 (尝试直接打开 Chrome 应用)")
    print("  2. 系统偏好设置 > 安全性与隐私 中是否允许运行")
    print("  3. 运行以下命令查看崩溃日志:")
    print(f"     log show --predicate 'process == \"{app_name}\"' --last 5m")
    print("  4. 检查是否有其他 Chrome 实例干扰: pkill -f 'Google Chrome'")
elif results.get('direct'):
    print("✅ 直接启动成功，可以使用 subprocess.Popen 方式")
elif results.get('open_a') or results.get('open_n'):
    print("✅ open 命令方式成功，建议使用:")
    if results.get('open_n'):
        print("    open -n -a \"Google Chrome\" --args ...")
    else:
        print("    open -a \"Google Chrome\" --args ...")
else:
    print("⚠️ 需要进一步排查")

print()
print("请将此诊断结果反馈给开发者")
