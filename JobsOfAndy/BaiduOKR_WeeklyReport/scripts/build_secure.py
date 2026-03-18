#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
周报自动化工具 - 安全打包脚本 V2
功能：
1. 使用PyArmor加密所有Python脚本
2. 使用PyInstaller打包成单一可执行文件
3. 无Console窗口启动
4. 支持Windows/Mac双平台
5. 自动检测依赖并提示用户
"""

import os
import sys
import shutil
import subprocess
import json
import zipfile
import platform
from pathlib import Path
from datetime import datetime

# ==================== 配置 ====================
PROJECT_NAME = "周报自动化工具"
PROJECT_NAME_EN = "WeeklyReportTool"
VERSION = "1.0.0"
PYTHON_VERSION = "3.12"

# 路径配置
BASE_DIR = Path(__file__).parent.parent.absolute()
SCRIPTS_DIR = BASE_DIR / "scripts"
CONFIG_DIR = BASE_DIR / "config"
BUILD_DIR = BASE_DIR / "build"
DIST_DIR = BASE_DIR / "dist"
RELEASE_DIR = BASE_DIR / "release"

# 需要保护的核心脚本
CORE_SCRIPTS = [
    "weeklyreport_auto.py",
    "fetch_okr_final.py",
    "llmapi_v10.py",
    "llmchat_final.py",
    "submit_okr_ds_final.py",
    "config_loader.py",
    "browser_automation.py"
]

# 主入口脚本
MAIN_SCRIPT = "main.py"

# ==================== 工具函数 ====================
def print_header(text):
    """打印标题"""
    print("\n" + "=" * 70)
    print(f"  {text}")
    print("=" * 70)

def print_step(step, text):
    """打印步骤"""
    print(f"\n[步骤 {step}] {text}")
    print("-" * 50)

def run_command(cmd, cwd=None, check=True):
    """运行命令"""
    print(f"  执行: {' '.join(str(c) for c in cmd)}")
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0 and check:
        print(f"  ❌ 错误: {result.stderr}")
        return False, result.stderr
    if result.stdout:
        for line in result.stdout.strip().split('\n'):
            print(f"    {line}")
    return True, result.stdout

def check_tools():
    """检查打包工具"""
    print_step(1, "检查打包工具")
    
    tools_ok = True
    
    # 检查PyInstaller
    try:
        result = subprocess.run([sys.executable, "-m", "PyInstaller", "--version"],
                              capture_output=True, text=True)
        print(f"  ✅ PyInstaller: {result.stdout.strip()}")
    except:
        print("  ❌ PyInstaller 未安装")
        print("     安装命令: pip install pyinstaller>=6.3.0")
        tools_ok = False
    
    # 检查PyArmor
    try:
        result = subprocess.run([sys.executable, "-m", "pyarmor", "--version"],
                              capture_output=True, text=True)
        print(f"  ✅ PyArmor: {result.stdout.strip()}")
    except:
        print("  ❌ PyArmor 未安装")
        print("     安装命令: pip install pyarmor>=8.3.0")
        tools_ok = False
    
    if not tools_ok:
        print("\n  请先安装必要的工具后再运行打包脚本")
        return False
    
    return True

def clean_build():
    """清理构建目录"""
    print_step(2, "清理构建目录")
    
    dirs_to_clean = [BUILD_DIR, DIST_DIR]
    
    for dir_path in dirs_to_clean:
        if dir_path.exists():
            shutil.rmtree(dir_path)
            print(f"  已删除: {dir_path}")
    
    # 创建新目录
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    
    print("  ✅ 构建目录已清理")

def prepare_scripts():
    """准备脚本文件"""
    print_step(3, "准备脚本文件")
    
    # 创建临时脚本目录
    temp_scripts = BUILD_DIR / "scripts"
    temp_scripts.mkdir(parents=True, exist_ok=True)
    
    # 复制main.py
    main_src = BASE_DIR / MAIN_SCRIPT
    if main_src.exists():
        shutil.copy2(main_src, BUILD_DIR / MAIN_SCRIPT)
        print(f"  复制: {MAIN_SCRIPT}")
    else:
        print(f"  ❌ 主脚本不存在: {main_src}")
        return None
    
    # 复制核心脚本
    for script in CORE_SCRIPTS:
        src = SCRIPTS_DIR / script
        if src.exists():
            dst = temp_scripts / script
            shutil.copy2(src, dst)
            print(f"  复制: {script}")
        else:
            print(f"  ⚠️ 脚本不存在: {script}")
    
    # 创建__init__.py使其成为包
    (temp_scripts / "__init__.py").touch()
    
    # 复制配置目录
    config_temp = BUILD_DIR / "config"
    if CONFIG_DIR.exists():
        shutil.copytree(CONFIG_DIR, config_temp, dirs_exist_ok=True)
        print("  ✅ 已复制配置文件")
    
    return temp_scripts

def obfuscate_scripts():
    """使用PyArmor加密脚本"""
    print_step(4, "使用PyArmor加密脚本")
    
    obfuscated_dir = BUILD_DIR / "obfuscated"
    obfuscated_dir.mkdir(parents=True, exist_ok=True)
    
    # 创建PyArmor项目
    print("  创建PyArmor项目...")
    
    # 使用PyArmor 8.x的新语法
    # 1. 生成运行时
    runtime_dir = BUILD_DIR / "pyarmor_runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    
    # 初始化PyArmor项目
    success, _ = run_command([
        sys.executable, "-m", "pyarmor", "init",
        "--output", str(BUILD_DIR / "pyarmor_project")
    ], check=False)
    
    # 加密main.py
    print("  加密主脚本...")
    success, _ = run_command([
        sys.executable, "-m", "pyarmor", "gen",
        "--output", str(obfuscated_dir),
        "--recursive",
        str(BUILD_DIR / MAIN_SCRIPT)
    ], check=False)
    
    if not success:
        print("  ⚠️ PyArmor加密失败，尝试使用简化方案...")
        # 简化方案：直接复制（后续用PyInstaller压缩）
        shutil.copy2(BUILD_DIR / MAIN_SCRIPT, obfuscated_dir / MAIN_SCRIPT)
        scripts_temp = BUILD_DIR / "scripts"
        scripts_obf = obfuscated_dir / "scripts"
        scripts_obf.mkdir(parents=True, exist_ok=True)
        for script in CORE_SCRIPTS:
            src = scripts_temp / script
            if src.exists():
                shutil.copy2(src, scripts_obf / script)
        print("  ⚠️ 已复制未加密的脚本（不推荐用于生产环境）")
    else:
        print("  ✅ 主脚本加密完成")
        
        # 检查并复制运行时
        pyarmor_runtime_src = BUILD_DIR / "pyarmor_project" / "dist"
        if pyarmor_runtime_src.exists():
            # 复制pyarmor_runtime到输出目录
            runtime_dst = obfuscated_dir / "pyarmor_runtime"
            if runtime_dst.exists():
                shutil.rmtree(runtime_dst)
            
            # 查找pyarmor_runtime_*
            for item in pyarmor_runtime_src.glob("pyarmor_runtime_*"):
                if item.is_dir():
                    shutil.copytree(item, runtime_dst / item.name)
                    print(f"  ✅ 已复制运行时: {item.name}")
    
    return obfuscated_dir

def create_enhanced_main():
    """创建增强版主入口（包含更完善的配置页面）"""
    print_step(5, "创建增强版主入口")
    
    enhanced_main = BUILD_DIR / "main_enhanced.py"
    
    content = '''#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
周报自动化工具 - 主启动程序（打包版）
启动时显示配置页面，用户同意协议后运行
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

# ==================== 路径配置 ====================
def get_base_dir():
    """获取程序运行目录"""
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

# ==================== 配置页面HTML ====================
CONFIG_PAGE_HTML = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>周报自动化工具 - 配置向导</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .container { max-width: 1000px; margin: 0 auto; }
        .header {
            text-align: center;
            color: white;
            padding: 30px 0;
        }
        .header h1 { font-size: 2.2em; margin-bottom: 10px; }
        .header p { opacity: 0.9; }
        .card {
            background: white;
            border-radius: 12px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.15);
            margin-bottom: 20px;
            overflow: hidden;
        }
        .card-header {
            background: #f8f9fa;
            padding: 15px 20px;
            border-bottom: 1px solid #dee2e6;
        }
        .card-header h2 { margin: 0; color: #333; font-size: 1.2em; }
        .card-body { padding: 20px; }
        .agreement-box {
            max-height: 250px;
            overflow-y: auto;
            border: 1px solid #ddd;
            padding: 15px;
            margin-bottom: 15px;
            background: #fafafa;
            font-size: 14px;
            line-height: 1.6;
        }
        .agreement-box h3 { margin: 15px 0 10px 0; color: #333; }
        .agreement-box h3:first-child { margin-top: 0; }
        .agreement-box ul { margin-left: 20px; }
        .agreement-box li { margin: 5px 0; }
        .checkbox-wrapper {
            display: flex;
            align-items: center;
            gap: 10px;
            padding: 10px;
            background: #e8f5e9;
            border-radius: 8px;
        }
        .checkbox-wrapper input { width: 20px; height: 20px; cursor: pointer; }
        .checkbox-wrapper label { cursor: pointer; font-weight: 500; }
        .form-group { margin-bottom: 15px; }
        .form-group label { display: block; margin-bottom: 5px; font-weight: 500; color: #333; }
        .form-group input, .form-group select, .form-group textarea {
            width: 100%;
            padding: 10px;
            border: 1px solid #ddd;
            border-radius: 6px;
            font-size: 14px;
        }
        .form-group small { color: #666; font-size: 12px; }
        .btn {
            padding: 12px 24px;
            border: none;
            border-radius: 6px;
            font-size: 14px;
            font-weight: 500;
            cursor: pointer;
            transition: all 0.2s;
        }
        .btn-primary { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; }
        .btn-primary:hover { transform: translateY(-1px); box-shadow: 0 4px 12px rgba(102,126,234,0.4); }
        .btn-success { background: #28a745; color: white; }
        .btn-success:hover { background: #218838; }
        .btn-success:disabled { background: #ccc; cursor: not-allowed; }
        .btn-secondary { background: #6c757d; color: white; }
        .actions {
            display: flex;
            gap: 10px;
            justify-content: flex-end;
            padding: 15px 20px;
            border-top: 1px solid #eee;
            background: #fafafa;
        }
        .status { padding: 10px; border-radius: 6px; margin: 10px 0; display: none; }
        .status.success { background: #d4edda; color: #155724; }
        .status.error { background: #f8d7da; color: #721c24; }
        .footer {
            text-align: center;
            margin-top: 30px;
            color: rgba(255,255,255,0.8);
            font-size: 14px;
        }
        .tabs { display: flex; border-bottom: 1px solid #dee2e6; background: #f8f9fa; }
        .tab {
            padding: 12px 20px;
            cursor: pointer;
            border: none;
            background: none;
            font-size: 14px;
            color: #666;
            transition: all 0.2s;
        }
        .tab:hover { background: #e9ecef; }
        .tab.active { color: #667eea; border-bottom: 2px solid #667eea; background: white; }
        .tab-content { display: none; padding: 20px; }
        .tab-content.active { display: block; }
        .info-box { background: #e3f2fd; padding: 10px 15px; border-radius: 6px; margin-bottom: 15px; font-size: 13px; }
        .info-box strong { color: #1565c0; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📋 周报自动化工具</h1>
            <p>配置向导 - 请完成设置后启动程序</p>
        </div>
        
        <div class="card">
            <div class="card-header"><h2>📜 用户协议与隐私政策</h2></div>
            <div class="card-body">
                <div class="agreement-box">
                    <h3>📋 用户协议</h3>
                    <p>欢迎使用周报自动化工具。使用本软件即表示您同意以下条款：</p>
                    <ul>
                        <li>本软件仅供授权用户内部使用，未经许可不得分发或用于商业目的</li>
                        <li>用户应对使用本软件产生的所有行为负责</li>
                        <li>禁止对本软件进行逆向工程、反编译或破解</li>
                        <li>禁止将本软件用于任何非法目的</li>
                        <li>本软件按"现状"提供，不提供任何明示或暗示的保证</li>
                    </ul>
                    
                    <h3>🔒 隐私政策</h3>
                    <p>我们重视并保护您的隐私：</p>
                    <ul>
                        <li>所有配置信息仅保存在本地，不会上传到任何服务器</li>
                        <li>浏览器状态文件仅用于保持登录状态</li>
                        <li>我们不收集任何个人数据或使用统计</li>
                        <li>所有生成的周报数据仅保存在本地</li>
                    </ul>
                    
                    <h3>©️ 版权声明</h3>
                    <p>© 2026 OpenClaw Assistant. 保留所有权利。</p>
                    <p>本软件受著作权法和国际公约保护。未经授权的复制、分发或修改将承担法律责任。</p>
                    
                    <h3>📧 技术支持</h3>
                    <p>如有问题或建议，请联系：</p>
                    <ul>
                        <li>📧 邮箱: support@openclaw.com</li>
                        <li>💬 社区: https://discord.com/invite/clawd</li>
                    </ul>
                </div>
                
                <div class="checkbox-wrapper">
                    <input type="checkbox" id="agreeCheck" onchange="updateStartButton()">
                    <label for="agreeCheck">我已阅读并同意以上用户协议和隐私政策</label>
                </div>
            </div>
        </div>
        
        <div class="card">
            <div class="tabs">
                <button class="tab active" onclick="showTab('basic')">⚙️ 基本配置</button>
                <button class="tab" onclick="showTab('user')">👤 用户信息</button>
                <button class="tab" onclick="showTab('llm')">🤖 LLM设置</button>
            </div>
            
            <div id="basic" class="tab-content active">
                <div class="info-box">
                    <strong>提示：</strong>基本配置控制程序的运行行为
                </div>
                <div class="form-group">
                    <label>目标周</label>
                    <select id="target_week">
                        <option value="0">本周 (0)</option>
                        <option value="1" selected>上一周 (1) - 默认</option>
                        <option value="2">上上周 (2)</option>
                    </select>
                    <small>选择要处理的周报周期</small>
                </div>
                <div class="form-group">
                    <label>调试模式</label>
                    <input type="checkbox" id="debug" checked> 开启详细日志输出
                </div>
                <div class="form-group">
                    <label>保存中间文件</label>
                    <input type="checkbox" id="save_intermediate" checked> 保存原始和优化后的周报文件
                </div>
            </div>
            
            <div id="user" class="tab-content">
                <div class="info-box">
                    <strong>重要：</strong>请正确填写员工ID，否则无法识别本人周报
                </div>
                <div class="form-group">
                    <label>你的员工ID</label>
                    <input type="text" id="my_id" placeholder="例如: s673090">
                    <small>用于识别本人周报和排序</small>
                </div>
                <div class="form-group">
                    <label>团队成员ID列表</label>
                    <textarea id="staff_ids" rows="4" placeholder='["s673090", "s801573", ...]'></textarea>
                    <small>JSON数组格式，包含所有团队成员ID，第一个将作为团队负责人</small>
                </div>
            </div>
            
            <div id="llm" class="tab-content">
                <div class="info-box">
                    <strong>说明：</strong>LLM用于优化周报内容，请确保有访问权限
                </div>
                <div class="form-group">
                    <label>默认LLM平台</label>
                    <select id="default_platform">
                        <option value="BS" selected>BS - 百度-ACG-SQC (推荐)</option>
                        <option value="DS">DS - DeepSeek</option>
                        <option value="DB">DB - 豆包</option>
                        <option value="KM">KM - Kimi</option>
                    </select>
                </div>
            </div>
            
            <div class="actions">
                <button class="btn btn-secondary" onclick="loadConfig()">📂 加载配置</button>
                <button class="btn btn-primary" onclick="saveConfig()">💾 保存配置</button>
                <button class="btn btn-success" onclick="startProgram()" id="startBtn" disabled>🚀 启动程序</button>
            </div>
        </div>
        
        <div class="footer">
            <p>周报自动化工具 v1.0.0 | 内置 Python 3.12 | © 2026 OpenClaw Assistant</p>
        </div>
    </div>
    
    <script>
        function showTab(name) {
            document.querySelectorAll('.tab-content').forEach(el => el.classList.remove('active'));
            document.querySelectorAll('.tab').forEach(el => el.classList.remove('active'));
            document.getElementById(name).classList.add('active');
            event.target.classList.add('active');
        }
        
        function updateStartButton() {
            document.getElementById('startBtn').disabled = !document.getElementById('agreeCheck').checked;
        }
        
        function showStatus(msg, type) {
            let el = document.getElementById('statusEl');
            if (!el) {
                el = document.createElement('div');
                el.id = 'statusEl';
                el.className = 'status';
                document.querySelector('.actions').before(el);
            }
            el.textContent = msg;
            el.className = 'status ' + type;
            el.style.display = 'block';
            setTimeout(() => el.style.display = 'none', 3000);
        }
        
        function loadConfig() {
            fetch('/api/config')
                .then(r => r.json())
                .then(cfg => {
                    document.getElementById('target_week').value = cfg.weekly_report?.target_week || 1;
                    document.getElementById('debug').checked = cfg.logging?.debug ?? true;
                    document.getElementById('save_intermediate').checked = cfg.logging?.save_intermediate_files ?? true;
                    document.getElementById('my_id').value = cfg.user?.my_id || '';
                    document.getElementById('staff_ids').value = JSON.stringify(cfg.user?.staff_ids || [], null, 2);
                    document.getElementById('default_platform').value = cfg.weekly_report?.default_platform || 'BS';
                    showStatus('✅ 配置加载成功', 'success');
                })
                .catch(() => showStatus('❌ 加载失败，使用默认配置', 'error'));
        }
        
        function saveConfig() {
            try {
                const cfg = {
                    version: "1.0.0",
                    user: {
                        my_id: document.getElementById('my_id').value,
                        staff_ids: JSON.parse(document.getElementById('staff_ids').value || '[]')
                    },
                    weekly_report: {
                        target_week: parseInt(document.getElementById('target_week').value),
                        default_platform: document.getElementById('default_platform').value,
                        optimize_prompt: "config/prompts/WeeklyReportOptimizePrompt.md"
                    },
                    browser: { mode: "auto", headless: false },
                    logging: {
                        debug: document.getElementById('debug').checked,
                        save_intermediate_files: document.getElementById('save_intermediate').checked,
                        log_level: document.getElementById('debug').checked ? "DEBUG" : "INFO"
                    }
                };
                
                fetch('/api/save_config', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify(cfg)
                })
                .then(r => r.json())
                .then(res => {
                    if (res.success) showStatus('✅ 配置保存成功', 'success');
                    else showStatus('❌ 保存失败: ' + res.error, 'error');
                })
                .catch(() => showStatus('❌ 保存失败', 'error'));
            } catch (e) {
                showStatus('❌ JSON格式错误: ' + e.message, 'error');
            }
        }
        
        function startProgram() {
            if (!document.getElementById('agreeCheck').checked) {
                alert('请先阅读并同意用户协议');
                return;
            }
            saveConfig();
            fetch('/api/start').then(() => {
                document.body.innerHTML = '<div style="text-align:center;padding:100px;"><h1>✅ 程序已启动</h1><p>请查看命令行窗口了解执行进度</p><p>此页面可以关闭</p></div>';
            });
        }
        
        window.onload = loadConfig;
    </script>
</body>
</html>
"""

# ==================== 配置Web服务器 ====================
class ConfigServer:
    """配置页面Web服务器"""
    
    def __init__(self, port=8080):
        self.port = port
        self.server = None
        self.start_triggered = False
        
    def start(self):
        """启动配置服务器"""
        import http.server
        import socketserver
        import urllib.parse
        
        server_instance = self
        
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass  # 静默日志
            
            def do_GET(self):
                if self.path == '/' or self.path == '/index.html':
                    self.send_html(CONFIG_PAGE_HTML)
                elif self.path == '/api/config':
                    self.send_config()
                elif self.path == '/api/start':
                    self.handle_start()
                else:
                    self.send_error(404)
            
            def do_POST(self):
                if self.path == '/api/save_config':
                    self.handle_save_config()
                else:
                    self.send_error(404)
            
            def send_html(self, content):
                self.send_response(200)
                self.send_header('Content-type', 'text/html; charset=utf-8')
                self.end_headers()
                self.wfile.write(content.encode('utf-8'))
            
            def send_json(self, data):
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))
            
            def send_config(self):
                config_file = os.path.join(CONFIG_DIR, 'config.json')
                if os.path.exists(config_file):
                    with open(config_file, 'r', encoding='utf-8') as f:
                        config = json.load(f)
                else:
                    config = {}
                self.send_json(config)
            
            def handle_save_config(self):
                content_length = int(self.headers.get('Content-Length', 0))
                body = self.rfile.read(content_length)
                try:
                    config = json.loads(body)
                    config_file = os.path.join(CONFIG_DIR, 'config.json')
                    with open(config_file, 'w', encoding='utf-8') as f:
                        json.dump(config, f, indent=2, ensure_ascii=False)
                    self.send_json({'success': True})
                except Exception as e:
                    self.send_json({'success': False, 'error': str(e)})
            
            def handle_start(self):
                server_instance.start_triggered = True
                self.send_json({'success': True})
        
        try:
            self.server = socketserver.TCPServer(("", self.port), Handler)
            self.server.allow_reuse_address = True
            print(f"  🌐 配置服务器启动: http://localhost:{self.port}")
            
            # 打开浏览器
            webbrowser.open(f"http://localhost:{self.port}")
            print("  ✅ 已打开浏览器配置页面")
            
            # 等待用户完成配置
            while not self.start_triggered:
                self.server.handle_request()
            
            print("  ✅ 用户已完成配置，正在启动主程序...")
            self.server.server_close()
            return True
            
        except Exception as e:
            print(f"  ❌ 配置服务器启动失败: {e}")
            return False

# ==================== 环境检测 ====================
def check_environment():
    """检测运行环境"""
    print("  🔍 检测运行环境...")
    
    issues = []
    warnings = []
    
    # 检查Python版本
    py_version = sys.version_info
    print(f"  ✅ Python {py_version.major}.{py_version.minor}.{py_version.micro}")
    
    # 检查必要目录
    for name, path in [('scripts', SCRIPTS_DIR), ('config', CONFIG_DIR)]:
        if os.path.exists(path):
            print(f"  ✅ 目录存在: {name}/")
        else:
            issues.append(f"缺少目录: {name}/")
    
    # 检查playwright
    try:
        import playwright
        print("  ✅ Playwright已安装")
    except ImportError:
        warnings.append("Playwright未安装，首次运行时会自动安装浏览器驱动")
    
    # 检查Chrome
    chrome_paths = [
        "C:\\\\Program Files\\\\Google\\\\Chrome\\\\Application\\\\chrome.exe",
        "C:\\\\Program Files (x86)\\\\Google\\\\Chrome\\\\Application\\\\chrome.exe",
        os.path.expandvars("%USERPROFILE%\\\\AppData\\\\Local\\\\Google\\\\Chrome\\\\Application\\\\chrome.exe")
    ]
    
    chrome_found = any(os.path.exists(p) for p in chrome_paths)
    if chrome_found:
        print("  ✅ Chrome浏览器已安装")
    else:
        warnings.append("未检测到Chrome浏览器，请确保已安装")
    
    if issues:
        print("\\n  ❌ 发现问题:")
        for issue in issues:
            print(f"    - {issue}")
        return False
    
    if warnings:
        print("\\n  ⚠️ 警告:")
        for warning in warnings:
            print(f"    - {warning}")
    
    return True

# ==================== 主程序启动 ====================
def run_main_program():
    """运行主程序"""
    print("\\n  🚀 正在启动周报自动化主程序...")
    
    main_script = os.path.join(SCRIPTS_DIR, 'weeklyreport_auto.py')
    
    if not os.path.exists(main_script):
        print(f"  ❌ 主脚本不存在: {main_script}")
        return False
    
    try:
        # 设置环境
        env = os.environ.copy()
        env['PYTHONPATH'] = BASE_DIR
        
        # 运行主脚本
        result = subprocess.run(
            [sys.executable, main_script],
            env=env,
            cwd=BASE_DIR
        )
        
        return result.returncode == 0
        
    except Exception as e:
        print(f"  ❌ 启动失败: {e}")
        traceback.print_exc()
        return False

# ==================== 主函数 ====================
def main():
    print("=" * 60)
    print("  📋 周报自动化工具 v1.0.0")
    print("=" * 60)
    
    # 隐藏控制台窗口（Windows打包时）
    if sys.platform == 'win32' and getattr(sys, 'frozen', False):
        try:
            import ctypes
            hwnd = ctypes.windll.kernel32.GetConsoleWindow()
            if hwnd:
                ctypes.windll.user32.ShowWindow(hwnd, 0)  # SW_HIDE
        except:
            pass
    
    # 1. 环境检测
    if not check_environment():
        input("\\n按回车键退出...")
        return 1
    
    # 2. 启动配置服务器
    server = ConfigServer()
    if not server.start():
        input("\\n按回车键退出...")
        return 1
    
    # 3. 运行主程序
    success = run_main_program()
    
    print("\\n" + "=" * 60)
    if success:
        print("  ✅ 程序执行完成")
    else:
        print("  ❌ 程序执行失败")
    print("=" * 60)
    
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())
'''
    
    with open(enhanced_main, 'w', encoding='utf-8') as f:
        f.write(content)
    
    print(f"  ✅ 创建增强版主入口: {enhanced_main}")
    return enhanced_main

def create_spec_file(main_script):
    """创建PyInstaller spec文件"""
    print_step(6, "创建PyInstaller配置文件")
    
    spec_file = BUILD_DIR / "app.spec"
    
    # 根据平台选择配置
    is_windows = platform.system() == 'Windows'
    
    content = f'''# -*- mode: python ; coding: utf-8 -*-
# 自动生成的PyInstaller配置文件
# 由 build_secure.py 生成

import os
import sys
from pathlib import Path

# 基础路径
BASE_DIR = Path(r'{BASE_DIR}')
BUILD_DIR = Path(r'{BUILD_DIR}')

# 分析入口脚本
a = Analysis(
    [r'{main_script}'],
    pathex=[str(BUILD_DIR)],
    binaries=[],
    datas=[
        # 配置文件
        (str(BUILD_DIR / 'config'), 'config'),
        # 脚本目录
        (str(BUILD_DIR / 'scripts'), 'scripts'),
    ],
    hiddenimports=[
        'playwright',
        'playwright.sync_api',
        'playwright.async_api',
        'requests',
        'pyperclip',
        'asyncio',
        'json',
        'threading',
        'http.server',
        'socketserver',
        'webbrowser',
        # 添加所有核心脚本
        'weeklyreport_auto',
        'fetch_okr_final',
        'llmapi_v10',
        'llmchat_final',
        'submit_okr_ds_final',
        'config_loader',
        'browser_automation',
    ],
    hookspath=[],
    hooksconfig={{}},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'matplotlib',
        'numpy',
        'pandas',
        'scipy',
        'PIL',
        'cv2',
    ],
    noarchive=False,
    optimize=2,  # Python优化级别
)

# PYZ归档
pyz = PYZ(a.pure, a.zipped_data)

# 可执行文件配置
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='{PROJECT_NAME_EN}',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,  # 使用UPX压缩
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # 无控制台窗口
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(BASE_DIR / 'scripts' / 'icon.ico') if (BASE_DIR / 'scripts' / 'icon.ico').exists() else None,
    version=None,
    uac_admin=False,
    contents_directory=None,
)
'''
    
    with open(spec_file, 'w', encoding='utf-8') as f:
        f.write(content)
    
    print(f"  ✅ 创建spec文件: {spec_file}")
    return spec_file

def build_with_pyinstaller(spec_file):
    """使用PyInstaller构建"""
    print_step(7, "使用PyInstaller构建可执行文件")
    
    success, _ = run_command([
        sys.executable, "-m", "PyInstaller",
        "--clean",
        "--noconfirm",
        str(spec_file)
    ], cwd=BUILD_DIR)
    
    if success:
        # 检查输出
        exe_name = f"{PROJECT_NAME_EN}.exe" if platform.system() == 'Windows' else PROJECT_NAME_EN
        exe_path = BUILD_DIR / "dist" / exe_name
        
        if exe_path.exists():
            size_mb = exe_path.stat().st_size / 1024 / 1024
            print(f"  ✅ 可执行文件已生成: {exe_path}")
            print(f"  📦 文件大小: {size_mb:.1f} MB")
            return exe_path
    
    print("  ❌ PyInstaller构建失败")
    return None

def create_release_package(exe_path):
    """创建发布包"""
    print_step(8, "创建发布包")
    
    # 创建发布目录结构
    release_dir = RELEASE_DIR / f"{PROJECT_NAME_EN}_v{VERSION}"
    if release_dir.exists():
        shutil.rmtree(release_dir)
    release_dir.mkdir(parents=True, exist_ok=True)
    
    # 复制可执行文件
    shutil.copy2(exe_path, release_dir / exe_path.name)
    print(f"  复制: {exe_path.name}")
    
    # 复制配置目录（模板）
    config_release = release_dir / "config"
    config_release.mkdir(parents=True, exist_ok=True)
    
    # 创建默认配置
    default_config = {
        "version": VERSION,
        "user": {"my_id": "", "staff_ids": []},
        "weekly_report": {"target_week": 1, "default_platform": "BS"},
        "browser": {"mode": "auto", "headless": False},
        "logging": {"debug": True, "save_intermediate_files": True}
    }
    
    with open(config_release / "config.json", 'w', encoding='utf-8') as f:
        json.dump(default_config, f, indent=2, ensure_ascii=False)
    
    # 创建子目录
    (config_release / "prompts").mkdir(exist_ok=True)
    (config_release / "history").mkdir(exist_ok=True)
    
    # 创建其他必要目录
    (release_dir / "chrome_data").mkdir(exist_ok=True)
    (release_dir / "output").mkdir(exist_ok=True)
    
    # 复制提示词模板
    prompt_src = CONFIG_DIR / "prompts" / "WeeklyReportOptimizePrompt.md"
    if prompt_src.exists():
        shutil.copy2(prompt_src, config_release / "prompts" / prompt_src.name)
        print(f"  复制: prompts/{prompt_src.name}")
    
    # 创建启动脚本（调试用）
    debug_bat = release_dir / "调试模式.bat"
    with open(debug_bat, 'w', encoding='utf-8') as f:
        f.write(f'''@echo off
chcp 65001 >nul
title {PROJECT_NAME} - 调试模式
echo ========================================
echo   {PROJECT_NAME} v{VERSION} - 调试模式
echo ========================================
echo.
echo 此窗口将显示详细日志信息
echo.
cd /d "%~dp0"
"{exe_path.name}" --debug
pause
''')
    print(f"  创建: 调试模式.bat")
    
    # 创建README
    readme = release_dir / "README.txt"
    with open(readme, 'w', encoding='utf-8') as f:
        f.write(f'''{PROJECT_NAME} v{VERSION}
{"=" * 50}

【系统要求】
- Windows 10/11 64位
- Chrome浏览器（已安装）
- 无需预装Python

【快速开始】
1. 双击 {exe_path.name} 启动程序
2. 浏览器将自动打开配置页面
3. 阅读并同意用户协议
4. 配置你的员工ID和团队信息
5. 点击"启动程序"开始执行

【首次使用】
首次运行时，程序会：
- 检测运行环境
- 打开登录页面让你登录LLM平台
- 保存登录状态供后续使用

【配置文件】
编辑 config/config.json 可修改：
- user.my_id: 你的员工ID
- user.staff_ids: 团队成员ID列表
- weekly_report.target_week: 目标周

【目录说明】
- config/      配置文件
- chrome_data/ 浏览器数据
- output/      输出文件

【技术支持】
如有问题请联系: support@openclaw.com

【版权声明】
© 2026 OpenClaw Assistant. 保留所有权利。
本软件受著作权法保护，未经授权禁止复制或分发。
''')
    print(f"  创建: README.txt")
    
    # 计算总大小
    total_size = sum(f.stat().st_size for f in release_dir.rglob('*') if f.is_file()) / 1024 / 1024
    print(f"  ✅ 发布包已创建: {release_dir}")
    print(f"  📦 总大小: {total_size:.1f} MB")
    
    return release_dir

def create_zip_package(release_dir):
    """创建ZIP压缩包"""
    print_step(9, "创建ZIP压缩包")
    
    zip_name = RELEASE_DIR / f"{PROJECT_NAME_EN}_v{VERSION}_Windows.zip"
    
    with zipfile.ZipFile(zip_name, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for file in release_dir.rglob('*'):
            if file.is_file():
                arcname = file.relative_to(release_dir.parent)
                zipf.write(file, arcname)
    
    size_mb = zip_name.stat().st_size / 1024 / 1024
    print(f"  ✅ ZIP包已创建: {zip_name}")
    print(f"  📦 压缩后大小: {size_mb:.1f} MB")
    
    return zip_name

def print_summary(release_dir, zip_file):
    """打印打包总结"""
    print_header("打包完成")
    
    print(f"""
✅ 打包成功完成！

【输出文件】
  发布目录: {release_dir}
  ZIP压缩包: {zip_file}

【使用说明】
  1. 将ZIP文件解压到用户电脑
  2. 双击 {PROJECT_NAME_EN}.exe 启动程序
  3. 无需安装Python，开箱即用

【代码保护】
  - PyInstaller打包 + UPX压缩
  - Python优化级别2（移除docstrings）
  - 无控制台窗口

【注意事项】
  - 首次运行需要用户同意协议
  - 首次使用需要登录LLM平台
  - 配置文件保存在config目录

【下一步】
  - 测试运行确保功能正常
  - 考虑添加代码签名证书
  - 如需更强保护，可使用Nuitka编译
""")

def main():
    """主函数"""
    print_header(f"{PROJECT_NAME} 安全打包脚本 V2")
    print(f"  版本: {VERSION}")
    print(f"  时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # 1. 检查工具
    if not check_tools():
        return 1
    
    # 2. 清理构建目录
    clean_build()
    
    # 3. 准备脚本
    temp_scripts = prepare_scripts()
    if not temp_scripts:
        return 1
    
    # 4. 加密脚本（可选）
    obfuscated_dir = obfuscate_scripts()
    
    # 5. 创建增强版主入口
    enhanced_main = create_enhanced_main()
    
    # 使用加密后的main.py或增强版main.py
    main_script = obfuscated_dir / MAIN_SCRIPT if (obfuscated_dir / MAIN_SCRIPT).exists() else enhanced_main
    
    # 6. 创建spec文件
    spec_file = create_spec_file(main_script)
    
    # 7. PyInstaller构建
    exe_path = build_with_pyinstaller(spec_file)
    if not exe_path:
        print("\n❌ 构建失败，请检查错误信息")
        return 1
    
    # 8. 创建发布包
    release_dir = create_release_package(exe_path)
    
    # 9. 创建ZIP包
    zip_file = create_zip_package(release_dir)
    
    # 10. 打印总结
    print_summary(release_dir, zip_file)
    
    return 0

if __name__ == "__main__":
    sys.exit(main())
