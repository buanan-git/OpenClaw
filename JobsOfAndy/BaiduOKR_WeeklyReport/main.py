#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
周报自动化工具 - 主入口
支持：直接运行、PyInstaller打包、Nuitka编译
"""

import os
import sys
import webbrowser
import json
import time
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

# 隐藏控制台窗口（Windows打包后）
if sys.platform == 'win32' and getattr(sys, 'frozen', False):
    try:
        import ctypes
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 0)
    except:
        pass

# ==================== 配置Web服务器 ====================
import http.server
import socketserver
import threading

class ConfigHandler(http.server.BaseHTTPRequestHandler):
    """配置页面请求处理器"""
    start_triggered = False
    
    def log_message(self, *args):
        pass  # 静默日志
    
    def do_GET(self):
        if self.path == '/':
            self.send_response(200)
            self.send_header('Content-type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(CONFIG_HTML.encode('utf-8'))
        
        elif self.path == '/api/config':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            cfg_file = os.path.join(CONFIG_DIR, 'config.json')
            if os.path.exists(cfg_file):
                with open(cfg_file, 'r', encoding='utf-8') as f:
                    self.wfile.write(f.read().encode('utf-8'))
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

# 配置页面HTML
CONFIG_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>周报自动化工具 - 配置</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:linear-gradient(135deg,#667eea,#764ba2);min-height:100vh;padding:20px}
.container{max-width:800px;margin:0 auto}
.header{text-align:center;color:white;padding:30px 0}
.header h1{font-size:2em;margin-bottom:10px}
.card{background:white;border-radius:12px;box-shadow:0 10px 40px rgba(0,0,0,.15);margin-bottom:20px;overflow:hidden}
.card-header{background:#f8f9fa;padding:15px 20px;border-bottom:1px solid #dee2e6;font-weight:600}
.card-body{padding:20px}
.agreement-box{max-height:200px;overflow-y:auto;border:1px solid #ddd;padding:15px;margin-bottom:15px;background:#fafafa;font-size:14px;line-height:1.6}
.agreement-box h3{margin:10px 0 5px;color:#333}
.agreement-box ul{margin-left:20px}
.form-group{margin-bottom:15px}
.form-group label{display:block;margin-bottom:5px;font-weight:500;color:#333}
.form-group input,.form-group select,.form-group textarea{width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;font-size:14px}
.form-group textarea{min-height:80px;font-family:monospace}
.form-group .hint{font-size:12px;color:#666;margin-top:4px}
.form-group .hint code{background:#f0f0f0;padding:2px 4px;border-radius:3px}
.btn{padding:12px 24px;border:none;border-radius:6px;font-size:14px;font-weight:500;cursor:pointer;transition:all .2s}
.btn-primary{background:linear-gradient(135deg,#667eea,#764ba2);color:white}
.btn-primary:hover{transform:translateY(-2px);box-shadow:0 5px 15px rgba(102,126,234,.4)}
.btn-success{background:#28a745;color:white}
.btn-success:disabled{background:#ccc;cursor:not-allowed}
.actions{display:flex;gap:10px;justify-content:flex-end;padding:15px 20px;border-top:1px solid #eee;background:#fafafa}
.footer{text-align:center;margin-top:20px;color:rgba(255,255,255,.8);font-size:14px}
.section-title{font-size:16px;font-weight:600;color:#333;margin-bottom:10px;padding-bottom:8px;border-bottom:2px solid #667eea}
</style>
</head>
<body>
<div class="container">
<div class="header"><h1>📋 周报自动化工具</h1><p>配置向导</p></div>

<div class="card">
<div class="card-header">📜 用户协议与隐私政策</div>
<div class="card-body">
<div class="agreement-box">
<h3>用户协议</h3>
<p>欢迎使用周报自动化工具。使用本软件即表示您同意：</p>
<ul><li>本软件仅供授权用户内部测试使用</li><li>本软件仅为开发测试Demo，请勿用于任何实际可能影响生产工作的场景</li><li>请注意绿色围墙，注意信息保密！请勿使用任何敏感信息作测试！</li><li>因未经全面测试，可能会有兼容性等各种异常问题出现，有任何问题欢迎联系buanan@baidu.com</li></ul>
<h3>隐私政策</h3>
<p>我们不收集任何个人数据，所有配置和数据仅保存在本地。</p>
</div>
<label><input type="checkbox" id="agree" onchange="document.getElementById('startBtn').disabled=!this.checked"> 我已阅读并同意以上条款</label>
</div>
</div>

<div class="card">
<div class="card-header">⚙️ 基本配置</div>
<div class="card-body">
<div class="section-title">👤 用户信息</div>
<div class="form-group">
<label>我的员工ID：</label>
<input type="text" id="my_id" placeholder="例如: s673090，可以通过查看同学周报的地址栏URL获取">
<div class="hint">请输入你的员工ID（单个ID）</div>
</div>

<div class="form-group">
<label>团队成员ID列表：</label>
<textarea id="staff_ids" placeholder="s673090
s801573
s123456"></textarea>
<div class="hint">每行一个员工ID，或用<strong>英文逗号</strong>分隔。包含你自己和所有下属。</div>
</div>

<div class="section-title" style="margin-top:20px">📅 周报设置</div>
<div class="form-group">
<label>目标周：</label>
<select id="target_week">
<option value="0">本周</option>
<option value="1" selected>上周</option>
<option value="2">上上周</option>
</select>
<div class="hint">选择要抓取哪一周的周报作为周报整合的数据来源</div>
</div>

<div class="form-group">
<label>默认LLM平台：</label>
<select id="default_platform">
<option value="BO">BO - 百度ONEAPI（推荐）</option>
<option value="DS">DS - DeepSeek</option>
</select>
<div class="hint">用于优化周报的大模型平台</div>
</div>

<div class="form-group">
<label>API Key（可选）：</label>
<input type="password" id="api_key" placeholder="留空则使用Web模式">
<div class="hint">填写后优先使用API模式，失败时自动回退到Web模式</div>
</div>
</div>
<div class="actions">
<button class="btn btn-primary" onclick="save()">💾 保存配置</button>
<button class="btn btn-success" id="startBtn" onclick="start()" disabled>🚀 启动程序</button>
</div>
</div>

<div class="footer"><p>周报自动化工具 v1.0.0 © 2026</p></div>
</div>

<script>
function load(){
  fetch('/api/config').then(r=>r.json()).then(c=>{
    document.getElementById('my_id').value=c.user?.my_id||'';
    // 处理staff_ids显示
    if(c.user?.staff_ids && c.user.staff_ids.length>0){
      document.getElementById('staff_ids').value=c.user.staff_ids.join('\\n');
    }
    document.getElementById('target_week').value=c.weekly_report?.target_week||1;
    document.getElementById('default_platform').value=c.weekly_report?.default_platform||'BS';
    document.getElementById('api_key').value=c.llm_chat?.api_key||'';
  });
}

function save(){
  // 解析staff_ids（支持换行或逗号分隔）
  let staffIdsText=document.getElementById('staff_ids').value.trim();
  let staffIds=[];
  if(staffIdsText){
    // 先按换行分割，再按逗号分割
    staffIds=staffIdsText.split(/[\\n,]+/).map(s=>s.trim()).filter(s=>s.length>0);
  }
  
  let myId=document.getElementById('my_id').value.trim();
  
  // 验证
  if(!myId){
    alert('请输入你的员工ID');
    return false;
  }
  
  if(staffIds.length===0){
    alert('请输入至少一个团队成员ID（包含你自己）');
    return false;
  }
  
  // 确保my_id在staff_ids中
  if(!staffIds.includes(myId)){
    staffIds.unshift(myId);
  }
  
  fetch('/api/save',{
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({
      version:'1.0.0',
      user:{
        my_id:myId,
        staff_ids:staffIds
      },
      weekly_report:{
        target_week:parseInt(document.getElementById('target_week').value),
        default_platform:document.getElementById('default_platform').value
      },
      llm_chat:{
        api_key:document.getElementById('api_key').value.trim()
      },
      logging:{debug:true}
    })
  }).then(r=>r.json()).then(d=>{
    if(d.success){
      alert('✅ 配置已保存！\\n团队成员: '+staffIds.length+' 人');
    }
  });
  return true;
}

function start(){
  if(!document.getElementById('agree').checked){
    alert('请先阅读并同意用户协议');
    return;
  }
  if(!save()) return;
  
  fetch('/api/start');
  document.body.innerHTML='<div style="text-align:center;padding:100px"><h1>✅ 已启动</h1><p>程序正在后台运行...</p><p style="margin-top:20px;color:#666">请查看控制台窗口了解执行进度</p></div>';
}

window.onload=load;
</script>
</body>
</html>
"""

def run_config_server():
    """运行配置Web服务器"""
    import socket
    
    # 查找可用端口
    def find_free_port(start_port=8080, max_attempts=10):
        for port in range(start_port, start_port + max_attempts):
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.bind(('', port))
                    return port
            except OSError:
                continue
        return start_port + max_attempts
    
    port = find_free_port()
    server = socketserver.TCPServer(("", port), ConfigHandler)
    server.allow_reuse_address = True
    print(f"  🌐 配置页面: http://localhost:{port}")
    webbrowser.open(f"http://localhost:{port}")
    
    # 等待用户点击启动
    while not ConfigHandler.start_triggered:
        server.handle_request()
    server.server_close()

def run_main_script():
    """运行主脚本 - 直接执行Python代码"""
    print("  🚀 启动主程序...")
    
    # 设置环境
    os.environ['PYTHONPATH'] = BASE_DIR
    if SCRIPTS_DIR not in sys.path:
        sys.path.insert(0, SCRIPTS_DIR)
    
    main_script = os.path.join(SCRIPTS_DIR, 'weeklyreport_auto.py')
    
    if not os.path.exists(main_script):
        print(f"  ❌ 主脚本不存在: {main_script}")
        return
    
    try:
        # 读取并执行脚本
        with open(main_script, 'r', encoding='utf-8') as f:
            code = f.read()
        
        # 创建执行上下文
        script_globals = {
            '__name__': '__main__',
            '__file__': main_script,
            '__builtins__': __builtins__,
        }
        
        exec(code, script_globals)
        
    except Exception as e:
        print(f"  ❌ 运行错误: {e}")
        import traceback
        traceback.print_exc()

def main():
    """主入口"""
    print("=" * 60)
    print("  📋 周报自动化工具 v1.0.0")
    print("=" * 60)
    
    # 运行配置服务器
    run_config_server()
    
    # 运行主程序
    run_main_script()
    
    print("\n" + "=" * 60)
    print("  ✅ 执行完成")
    print("=" * 60)

if __name__ == "__main__":
    main()
