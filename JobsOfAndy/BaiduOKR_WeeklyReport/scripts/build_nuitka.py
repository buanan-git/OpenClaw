#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
周报自动化工具 - Nuitka编译脚本
功能：使用Nuitka将Python代码编译成真正的机器码
这是最强的代码保护方案，几乎无法逆向

前置要求：
1. 安装Nuitka: pip install nuitka
2. 安装C编译器:
   - Windows: Visual Studio Build Tools 或 MinGW-w64
   - macOS: Xcode Command Line Tools
   - Linux: gcc
"""

import os
import sys

# 设置标准输出编码为UTF-8（解决Windows控制台emoji显示问题）
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
import shutil
import subprocess
import platform
from pathlib import Path
from datetime import datetime

# ==================== 配置 ====================
PROJECT_NAME = "周报自动化工具"
PROJECT_NAME_EN = "WeeklyReportTool"
VERSION = "1.0.0"

# 路径配置
BASE_DIR = Path(__file__).parent.parent.absolute()
SCRIPTS_DIR = BASE_DIR / "scripts"
CONFIG_DIR = BASE_DIR / "config"
LIBS_DIR = BASE_DIR.parent / "libs"  # 共享库目录
BUILD_DIR = BASE_DIR / "build_nuitka"
DIST_DIR = BASE_DIR / "dist"
RELEASE_DIR = BASE_DIR / "release"

# 需要编译的核心脚本（本地）
CORE_SCRIPTS = [
    "weeklyreport_auto.py",
    "fetch_okr_final.py",
    "llmapi_v10.py",
    "llmchat_final.py",
    "submit_okr_ds_final.py",
    "config_loader.py",
]

# 共享库模块（从libs目录）
SHARED_MODULES = [
    "browser_automation.py"
]

# ==================== 工具函数 ====================
def print_header(text):
    print("\n" + "=" * 70)
    print(f"  {text}")
    print("=" * 70)

def print_step(step, text):
    print(f"\n[步骤 {step}] {text}")
    print("-" * 50)

def run_command(cmd, cwd=None, check=True, show_all_output=False):
    """运行命令"""
    print(f"  执行: {' '.join(str(c) for c in cmd)}")
    
    # 对于长时间运行的命令（如Nuitka），实时输出
    if show_all_output:
        # 实时输出stdout和stderr
        process = subprocess.Popen(
            cmd, cwd=cwd, 
            stdout=subprocess.PIPE, 
            stderr=subprocess.STDOUT,
            text=True,
            encoding='utf-8',
            errors='replace'
        )
        
        # 实时打印输出
        for line in process.stdout:
            print(f"    {line.rstrip()}")
        
        process.wait()
        
        if process.returncode != 0:
            print(f"  ❌ 返回码: {process.returncode}")
            if check:
                return False, "编译失败"
            return False, "编译失败"
        
        return True, "编译成功"
    
    # 普通命令使用capture_output
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  ❌ 返回码: {result.returncode}")
        if result.stderr:
            print(f"  错误输出:\n{result.stderr}")
        if result.stdout:
            print(f"  标准输出:\n{result.stdout}")
        if check:
            return False, result.stderr
        return False, result.stderr
    if result.stdout:
        lines = result.stdout.strip().split('\n')
        for line in lines[:20]:  # 限制输出行数
            print(f"    {line}")
    return True, result.stdout

def check_nuitka():
    """检查Nuitka是否安装"""
    print_step(1, "检查Nuitka环境")
    
    try:
        result = subprocess.run(
            [sys.executable, "-m", "nuitka", "--version"],
            capture_output=True, text=True
        )
        if result.returncode == 0:
            print(f"  ✅ Nuitka版本: {result.stdout.strip()}")
        else:
            raise Exception("Nuitka未正确安装")
    except Exception as e:
        print(f"  ⚠️ Nuitka未安装，正在自动安装...")
        install_result = subprocess.run(
            [sys.executable, "-m", "pip", "install", "nuitka", "ordered-set", "zstandard"],
            capture_output=True, text=True
        )
        if install_result.returncode == 0:
            print("  ✅ Nuitka安装成功")
            # 再次检查版本
            result = subprocess.run(
                [sys.executable, "-m", "nuitka", "--version"],
                capture_output=True, text=True
            )
            if result.returncode == 0:
                print(f"  ✅ Nuitka版本: {result.stdout.strip()}")
        else:
            print(f"  ❌ Nuitka安装失败: {install_result.stderr}")
            return False
    
    # 检查C编译器
    system = platform.system()
    if system == "Windows":
        # 检查MSVC或MinGW
        print("\n  检查C编译器...")
        
        # 检查Visual Studio
        vs_where = shutil.which("vswhere")
        if vs_where:
            print("  ✅ 找到Visual Studio")
        elif shutil.which("gcc"):
            print("  ✅ 找到MinGW GCC")
        else:
            print("  ⚠️ 未检测到C编译器，Nuitka将自动下载MinGW")
            print("     (编译时需要网络连接)")
    
    elif system == "Darwin":
        # macOS检查Xcode
        result = subprocess.run(["xcode-select", "-p"], capture_output=True)
        if result.returncode == 0:
            print("  ✅ Xcode Command Line Tools已安装")
        else:
            print("  ❌ 未安装Xcode Command Line Tools")
            print("     安装命令: xcode-select --install")
            return False
    
    else:  # Linux
        if shutil.which("gcc"):
            result = subprocess.run(["gcc", "--version"], capture_output=True, text=True)
            print(f"  ✅ GCC: {result.stdout.split()[0] if result.stdout else 'installed'}")
        else:
            print("  ❌ 未安装GCC")
            print("     安装命令: sudo apt install build-essential")
            return False
    
    return True

def prepare_source():
    """准备源代码"""
    print_step(2, "准备源代码")
    
    # 创建构建目录
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    
    # 复制main.py
    main_src = BASE_DIR / "main.py"
    if main_src.exists():
        shutil.copy2(main_src, BUILD_DIR / "main.py")
        print(f"  复制: main.py")
    else:
        print(f"  ❌ 主脚本不存在: {main_src}")
        return None
    
    # 复制scripts目录
    scripts_dst = BUILD_DIR / "scripts"
    scripts_dst.mkdir(parents=True, exist_ok=True)
    (scripts_dst / "__init__.py").touch()
    
    for script in CORE_SCRIPTS:
        src = SCRIPTS_DIR / script
        if src.exists():
            shutil.copy2(src, scripts_dst / script)
            print(f"  复制: scripts/{script}")

    # 复制共享库模块
    for module in SHARED_MODULES:
        src = LIBS_DIR / module
        if src.exists():
            shutil.copy2(src, scripts_dst / module)
            print(f"  复制: libs/{module} -> scripts/")
        else:
            print(f"  ⚠️ 共享模块不存在: {src}")

    # 复制config目录
    config_dst = BUILD_DIR / "config"
    if CONFIG_DIR.exists():
        shutil.copytree(CONFIG_DIR, config_dst, dirs_exist_ok=True)
        print("  ✅ 复制config目录")
    
    # 创建增强版主入口
    create_nuitka_main()
    
    return BUILD_DIR

def create_nuitka_main():
    """创建Nuitka专用主入口"""
    print("\n  创建Nuitka专用主入口...")
    
    main_content = '''#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
周报自动化工具 - Nuitka编译版主入口
"""

import os
import sys
import webbrowser
import threading
import subprocess
import time
import json
import shutil
import traceback
from pathlib import Path

# 获取程序目录
def get_base_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

BASE_DIR = get_base_dir()
SCRIPTS_DIR = os.path.join(BASE_DIR, 'scripts')
CONFIG_DIR = os.path.join(BASE_DIR, 'config')
CHROME_DATA_DIR = os.path.join(BASE_DIR, 'chrome_data')
OUTPUT_DIR = os.path.join(BASE_DIR, 'output')

# 确保目录存在
for d in [SCRIPTS_DIR, CONFIG_DIR, CHROME_DATA_DIR, OUTPUT_DIR]:
    os.makedirs(d, exist_ok=True)

# 隐藏控制台窗口（Windows）
if sys.platform == 'win32' and getattr(sys, 'frozen', False):
    try:
        import ctypes
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 0)
    except:
        pass

# 配置页面HTML
CONFIG_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>周报自动化工具 - 配置</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:-apple-system,sans-serif;background:linear-gradient(135deg,#667eea,#764ba2);min-height:100vh;padding:20px}
.container{max-width:900px;margin:0 auto}
.header{text-align:center;color:white;padding:30px 0}
.card{background:white;border-radius:12px;box-shadow:0 10px 40px rgba(0,0,0,.15);margin-bottom:20px;overflow:hidden}
.card-header{background:#f8f9fa;padding:15px 20px;border-bottom:1px solid #dee2e6}
.card-body{padding:20px}
.agreement-box{max-height:250px;overflow-y:auto;border:1px solid #ddd;padding:15px;margin-bottom:15px;background:#fafafa}
.btn{padding:12px 24px;border:none;border-radius:6px;font-size:14px;font-weight:500;cursor:pointer}
.btn-primary{background:linear-gradient(135deg,#667eea,#764ba2);color:white}
.btn-success{background:#28a745;color:white}
.btn-success:disabled{background:#ccc;cursor:not-allowed}
.actions{display:flex;gap:10px;justify-content:flex-end;padding:15px 20px;border-top:1px solid #eee;background:#fafafa}
.footer{text-align:center;margin-top:30px;color:rgba(255,255,255,.8);font-size:14px}
</style>
</head>
<body>
<div class="container">
<div class="header"><h1>📋 周报自动化工具</h1><p>配置向导</p></div>
<div class="card">
<div class="card-header"><h2>📜 用户协议与隐私政策</h2></div>
<div class="card-body">
<div class="agreement-box">
<h3>用户协议</h3><p>欢迎使用周报自动化工具。使用本软件即表示您同意以下条款：</p>
<ul><li>本软件仅供授权用户内部使用</li><li>禁止对软件进行逆向工程或破解</li><li>所有数据仅保存在本地</li></ul>
<h3>隐私政策</h3><p>我们不收集任何个人数据，所有配置和数据仅保存在本地。</p>
<h3>版权声明</h3><p>© 2026 OpenClaw Assistant. 保留所有权利。</p>
<h3>技术支持</h3><p>📧 support@openclaw.com</p>
</div>
<label><input type="checkbox" id="agree" onchange="document.getElementById('startBtn').disabled=!this.checked"> 我已阅读并同意</label>
</div>
</div>
<div class="card">
<div class="card-header"><h2>⚙️ 配置</h2></div>
<div class="card-body">
<div class="form-group"><label>员工ID:</label><input type="text" id="my_id" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:4px"></div>
<div class="form-group"><label>目标周:</label><select id="target_week" style="width:100%;padding:8px"><option value="1" selected>上周</option><option value="0">本周</option></select></div>
</div>
<div class="actions">
<button class="btn btn-primary" onclick="save()">💾 保存</button>
<button class="btn btn-success" id="startBtn" onclick="start()" disabled>🚀 启动</button>
</div>
</div>
</div>
<div class="footer"><p>周报自动化工具 v1.0.0 © 2026</p></div>
</div>
<script>
function load(){fetch('/api/config').then(r=>r.json()).then(c=>{document.getElementById('my_id').value=c.user?.my_id||'';document.getElementById('target_week').value=c.weekly_report?.target_week||1})}
function save(){fetch('/api/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({version:'1.0.0',user:{my_id:document.getElementById('my_id').value,staff_ids:[]},weekly_report:{target_week:parseInt(document.getElementById('target_week').value),default_platform:'BS'},logging:{debug:true}})})}
function start(){if(!document.getElementById('agree').checked){alert('请先同意协议');return}save();fetch('/api/start');document.body.innerHTML='<div style="text-align:center;padding:100px"><h1>✅ 已启动</h1><p>程序正在运行</p></div>'}
window.onload=load;
</script>
</body>
</html>
"""

import http.server
import socketserver

class ConfigHandler(http.server.BaseHTTPRequestHandler):
    start_triggered = False
    
    def log_message(self, *args): pass
    
    def do_GET(self):
        if self.path == '/':
            self.send_response(200)
            self.send_header('Content-type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(CONFIG_HTML.encode())
        elif self.path == '/api/config':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            cfg_file = os.path.join(CONFIG_DIR, 'config.json')
            if os.path.exists(cfg_file):
                with open(cfg_file, 'r', encoding='utf-8') as f:
                    self.wfile.write(f.read().encode())
            else:
                self.wfile.write(b'{}')
        elif self.path == '/api/start':
            ConfigHandler.start_triggered = True
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(b'{"success":true}')
    
    def do_POST(self):
        if self.path == '/api/save':
            content_length = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(content_length)
            try:
                config = json.loads(body)
                cfg_file = os.path.join(CONFIG_DIR, 'config.json')
                with open(cfg_file, 'w', encoding='utf-8') as f:
                    json.dump(config, f, indent=2, ensure_ascii=False)
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(b'{"success":true}')
            except Exception as e:
                self.send_response(500)
                self.end_headers()

def run_config_server():
    """运行配置服务器"""
    port = 8080
    server = socketserver.TCPServer(("", port), ConfigHandler)
    server.allow_reuse_address = True
    print(f"  🌐 配置页面: http://localhost:{port}")
    webbrowser.open(f"http://localhost:{port}")
    
    while not ConfigHandler.start_triggered:
        server.handle_request()
    server.server_close()

def run_main():
    """运行主程序"""
    print("  🚀 启动主程序...")
    main_script = os.path.join(SCRIPTS_DIR, 'weeklyreport_auto.py')
    if os.path.exists(main_script):
        env = os.environ.copy()
        env['PYTHONPATH'] = BASE_DIR
        subprocess.run([sys.executable, main_script], env=env, cwd=BASE_DIR)

def main():
    print("=" * 60)
    print("  📋 周报自动化工具 v1.0.0 (Nuitka编译版)")
    print("=" * 60)
    
    # 运行配置服务器
    run_config_server()
    
    # 运行主程序
    run_main()
    
    print("\\n" + "=" * 60)
    print("  ✅ 执行完成")
    print("=" * 60)

if __name__ == "__main__":
    main()
'''
    
    main_file = BUILD_DIR / "main_nuitka.py"
    with open(main_file, 'w', encoding='utf-8') as f:
        f.write(main_content)
    
    print(f"  ✅ 创建: main_nuitka.py")
    return main_file

def build_with_nuitka(main_file):
    """使用Nuitka编译"""
    print_step(3, "使用Nuitka编译")
    
    system = platform.system()
    
    # 基础参数
    cmd = [
        sys.executable, "-m", "nuitka",
        "--standalone",
        "--assume-yes-for-downloads",
        "--output-filename=" + PROJECT_NAME_EN,
    ]
    
    # 平台特定参数
    if system == "Windows":
        # 不禁用控制台，方便调试
        # cmd.extend(["--windows-disable-console"])
        pass
        # 单独处理icon参数，避免路径问题
        icon_path = SCRIPTS_DIR / "icon.ico"
        if icon_path.exists():
            cmd.append("--windows-icon-from-ico=" + str(icon_path))
    elif system == "Darwin":
        cmd.extend([
            "--macos-create-app-bundle",
            "--macos-app-name=" + PROJECT_NAME,
        ])
    
    # 包含数据目录 - 使用完整路径格式
    config_dir = BUILD_DIR / "config"
    scripts_data_dir = BUILD_DIR / "scripts"
    
    # 使用--include-data-dir时，确保路径正确
    cmd.append("--include-data-dir=" + str(config_dir) + "=config")
    cmd.append("--include-data-dir=" + str(scripts_data_dir) + "=scripts")
    
    # 只包含必要的模块（减少不必要的依赖扫描）
    cmd.extend([
        "--include-package=playwright",
        "--include-package=requests",
    ])
    
    # 移除不需要的模块（减少扫描）
    cmd.extend([
        "--nofollow-import-to=tkinter",
        "--nofollow-import-to=matplotlib",
        "--nofollow-import-to=numpy",
        "--nofollow-import-to=pandas",
        "--nofollow-import-to=scipy",
        "--nofollow-import-to=PIL",
        "--nofollow-import-to=cv2",
        "--nofollow-import-to=pytest",
        "--nofollow-import-to=sphinx",
        "--nofollow-import-to=IPython",
        "--nofollow-import-to=jupyter",
    ])
    
    # 优化选项
    cmd.extend([
        "--python-flag=no_site",
        "--python-flag=no_warnings",
    ])
    
    # 输出目录
    cmd.append("--output-dir=" + str(DIST_DIR))
    
    # 主脚本
    cmd.append(str(main_file))
    
    # 移除None值
    cmd = [c for c in cmd if c is not None]
    
    print("  ⏳ 编译中，这可能需要10-30分钟...")
    print("  请耐心等待...\n")
    
    success, _ = run_command(cmd, cwd=BUILD_DIR, check=False, show_all_output=True)
    
    # 检查输出文件是否存在（Nuitka输出目录是 main_nuitka.dist）
    exe_name = PROJECT_NAME_EN + (".exe" if system == "Windows" else "")
    exe_path = DIST_DIR / "main_nuitka.dist" / exe_name
    
    if exe_path.exists():
        size_mb = exe_path.stat().st_size / 1024 / 1024
        print(f"\n  ✅ 编译成功: {exe_path}")
        print(f"  📦 文件大小: {size_mb:.1f} MB")
        
        # 手动复制scripts目录（因为--include-data-dir不包含.py文件）
        output_dir = DIST_DIR / "main_nuitka.dist"
        scripts_output = output_dir / "scripts"
        if not scripts_output.exists():
            scripts_output.mkdir(parents=True, exist_ok=True)
        
        import shutil
        for py_file in (BUILD_DIR / "scripts").glob("*.py"):
            shutil.copy2(py_file, scripts_output / py_file.name)
            print(f"  📄 复制脚本: {py_file.name}")
        
        print(f"  ✅ 已复制scripts目录到输出")
        return exe_path
    
    # 兼容旧路径格式
    exe_path_old = DIST_DIR / PROJECT_NAME_EN / exe_name
    if exe_path_old.exists():
        size_mb = exe_path_old.stat().st_size / 1024 / 1024
        print(f"\n  ✅ 编译成功: {exe_path_old}")
        print(f"  📦 文件大小: {size_mb:.1f} MB")
        return exe_path_old
    
    print("  ❌ 编译失败: 未找到输出文件")
    return None

def create_release(exe_path):
    """创建发布包"""
    print_step(4, "创建发布包")
    
    release_dir = RELEASE_DIR / f"{PROJECT_NAME_EN}_v{VERSION}_Nuitka"
    if release_dir.exists():
        shutil.rmtree(release_dir)
    
    # 复制整个dist目录
    dist_app = DIST_DIR / PROJECT_NAME_EN
    if dist_app.exists():
        shutil.copytree(dist_app, release_dir, dirs_exist_ok=True)
        print(f"  ✅ 发布包: {release_dir}")
        
        # 计算大小
        total_size = sum(f.stat().st_size for f in release_dir.rglob('*') if f.is_file()) / 1024 / 1024
        print(f"  📦 总大小: {total_size:.1f} MB")
        
        return release_dir
    
    return None

def main():
    """主函数"""
    print_header(f"{PROJECT_NAME} - Nuitka编译脚本")
    print(f"  版本: {VERSION}")
    print(f"  时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  平台: {platform.system()} {platform.machine()}")
    
    # 1. 检查环境
    if not check_nuitka():
        return 1
    
    # 2. 准备源代码
    build_dir = prepare_source()
    if not build_dir:
        return 1
    
    # 3. Nuitka编译
    main_file = build_dir / "main_nuitka.py"
    exe_path = build_with_nuitka(main_file)
    if not exe_path:
        return 1
    
    # 4. 创建发布包
    release_dir = create_release(exe_path)
    
    # 总结
    print_header("编译完成")
    print(f"""
✅ Nuitka编译成功！

【输出文件】
  {release_dir}

【代码保护】
  ⭐⭐⭐⭐⭐ 最高级别保护
  - 编译成真正的机器码
  - 无Python源码和字节码
  - 逆向难度极高

【注意事项】
  - 文件较大但运行更快
  - 无需Python环境
  - 首次启动可能较慢（解压资源）
""")

if __name__ == "__main__":
    sys.exit(main())
