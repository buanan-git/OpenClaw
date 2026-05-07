#!/usr/bin/env python3
"""
通用表单自动填写工具 - 最终交互版
支持：DeepSeek、豆包、Kimi
功能：
1. 浏览器复用
2. 定位输入框时显示序号和高亮
3. 自动完成输入和提交（无需用户确认）
4. 智能检测页面加载完成（优化版）
5. 检测并关闭新增侧边栏
6. 逐个查找复制按钮，悬浮验证提示，用户交互确认
7. 保存剪贴板内容到文件
8. 支持文件上传（DeepSeek平台）- 增强版：精确定位输入框内回形针图标
"""
import traceback
import sys
import os
import io
import builtins
# ==================== 1. 先设置编码 ====================
os.environ["PYTHONUTF8"] = "1"
# v1.0.0 原始代码：仅在编码非 UTF-8 时重包装（在 PYTHONUTF8=1 环境下通常不执行）
if sys.stdout.encoding != 'utf-8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

# ==================== 2. 打印启动信息 ====================
try:
    print("=== 脚本启动调试 ===", file=sys.stderr, flush=True)
    print(f"Python版本: {sys.version}", file=sys.stderr, flush=True)
    print(f"当前工作目录: {os.getcwd()}", file=sys.stderr, flush=True)
    print(f"命令行参数: {sys.argv}", file=sys.stderr, flush=True)
    print(f"环境变量 PYTHONUTF8: {os.environ.get('PYTHONUTF8', '未设置')}", file=sys.stderr, flush=True)
except Exception:
    pass

# ==================== 3. 导入所有必要模块 ====================
try:
    import asyncio
    import json
    import argparse
    import time
    import platform
    import subprocess
    import socket
    import random
    import re
    import pyperclip
    from datetime import datetime  # ⭐ 提前导入datetime
    from urllib.parse import urlparse
    from playwright.async_api import async_playwright
    import warnings
    from pathlib import Path  # ⭐ 添加这行！
    from typing import Dict, Any, Optional, List  # ⭐ 添加这行（可选，但推荐）
    warnings.filterwarnings("ignore", category=ResourceWarning)
except Exception as e:
    print(f"导入失败: {e}", file=sys.stderr)
    traceback.print_exc(file=sys.stderr)
    sys.exit(1)

# ==================== 4. 导入统一日志模块 ====================
print("正在导入 config_loader（含 Logger）...", file=sys.stderr)
try:
    from config_loader import ConfigLoader, Logger, create_print_functions
    print("config_loader 导入成功", file=sys.stderr)
except Exception as e:
    print(f"导入 config_loader 失败: {e}", file=sys.stderr)
    traceback.print_exc(file=sys.stderr)
    sys.exit(1)

# ==================== 5. 初始化配置 ====================
print("正在初始化 ConfigLoader...", file=sys.stderr)
try:
    config = ConfigLoader("llmchat")

    # 验证关键配置
    print(f"[调试] 项目根目录: {config.project_root}")
    print(f"[调试] 配置文件: {config.config_file}")
    print(f"[调试] llm_response_dir: {config.get_path('llm_response_dir')}")

except Exception as e:
    print(f"ConfigLoader 初始化失败: {e}", file=sys.stderr)
    traceback.print_exc(file=sys.stderr)
    sys.exit(1)

# ==================== 6. 初始化统一日志器 ====================
print("正在初始化统一日志器...", file=sys.stderr)
try:
    logger = Logger(config)
    # 创建打印函数
    dprint, iprint, safe_output = create_print_functions(debug_mode=config.debug)
    print("统一日志器初始化成功", file=sys.stderr)
except Exception as e:
    print(f"日志器初始化失败: {e}", file=sys.stderr)
    # 使用备用方案
    def dprint(*args, force=False, **kwargs):
        if force or config.debug:
            print(*args, **kwargs)
    def iprint(*args, **kwargs):
        print(*args, **kwargs)
    def safe_output(msg):
        print(msg)

# 兼容旧接口的日志函数（指向统一日志器）
def debug_log(message):
    """调试日志 - 兼容旧接口"""
    logger.debug(message)

def emergency_log(msg):
    """紧急日志 - 兼容旧接口"""
    logger.emergency(msg)

def fatal_debug(msg):
    """致命错误日志 - 兼容旧接口"""
    logger.fatal(msg)

def global_excepthook(exc_type, exc_value, exc_traceback):
    """全局异常钩子"""
    err_info = "".join(traceback.format_exception(exc_type, exc_value, exc_traceback))
    fatal_debug("检测到未捕获异常:\n" + err_info)

sys.excepthook = global_excepthook

# 辅助函数：输出调试信息到 stderr（子进程中的日志会被父进程捕获）
def eprint(*args, **kwargs):
    """输出到 stderr，确保子进程日志被父进程捕获"""
    msg = ' '.join(str(arg) for arg in args)
    kwargs.setdefault('file', sys.stderr)
    kwargs.setdefault('flush', True)
    print(msg, **kwargs)

# ==================== 7. 配置加载调试 ====================
if config.debug:
    print("\n" + "="*60)
    print("🔍 配置加载信息")
    print("="*60)

    try:
        print(f"📁 当前工作目录: {os.getcwd()}")
        print(f"📁 脚本目录: {Path(__file__).parent}")
        print(f"📁 项目根目录: {config.project_root}")
        print()

        print("📄 配置文件:")
        print(f"   ├─ 路径: {config.config_file}")
        print(f"   └─ 状态: {'✅ 存在' if config.config_file.exists() else '❌ 不存在'}")
        print()

        print("📂 关键目录:")
        print(f"   ├─ 浏览器调试目录: {config.get_path('browser_debug_dir')}")
        print(f"   ├─ 历史记录目录: {config.get_path('history_dir')}")
        print(f"   ├─ 提示词目录: {config.get_path('prompts_dir')}")
        print(f"   └─ 响应保存目录: {config.get_path('llm_response_dir')}")
        print()

        print("📝 提示词文件:")
        prompt_file = config.get_prompt_file("WeeklyReportOptimizePrompt.md")
        print(f"   ├─ 路径: {prompt_file}")
        print(f"   └─ 状态: {'✅ 存在' if prompt_file.exists() else '❌ 不存在'}")
        print()

        print("📊 周报文件:")
        # 智能查找周报文件
        report_candidates = [
            Path("团队周报_2026.3.9-3.15.json"),
            config.project_root / "团队周报_2026.3.9-3.15.json",
            Path.cwd() / "团队周报_2026.3.9-3.15.json",
        ]

        found_report = None
        for candidate in report_candidates:
            if candidate.exists():
                found_report = candidate
                break

        if found_report:
            print(f"   ├─ 路径: {found_report}")
            print(f"   └─ 状态: ✅ 存在")
        else:
            print(f"   ├─ 尝试路径: {report_candidates[0]}")
            print(f"   └─ 状态: ❌ 未找到（将在运行时智能查找）")

        print("="*60 + "\n")

    except Exception as e:
        print(f"⚠️ 无法获取完整配置信息: {e}")
        print("="*60 + "\n")

# ==================== 8. 导出配置变量 ====================
DEBUG = config.debug
BASE_DIR = config.script_dir
BROWSER_STATE_FILE = os.environ.get("LLMCHAT_STATE_FILE") or config.get_browser_state_file()
BROWSER_DEBUG_DIR = os.environ.get("LLMCHAT_DATA_DIR") or config.get_path("browser_debug_dir")
LLMRSP_DIR = config.get_path("llm_response_dir")
SCREENSHOT_DIR = config.script_dir / "debug_screenshots"

if DEBUG:
    print(f"[调试] DEBUG = {DEBUG}", file=sys.stderr)
    print(f"[调试] BASE_DIR = {BASE_DIR}", file=sys.stderr)
    print(f"[调试] BROWSER_STATE_FILE = {BROWSER_STATE_FILE}", file=sys.stderr)
    print(f"[调试] BROWSER_DEBUG_DIR = {BROWSER_DEBUG_DIR}", file=sys.stderr)
    print(f"[调试] LLMRSP_DIR = {LLMRSP_DIR}", file=sys.stderr)

os.makedirs(BROWSER_DEBUG_DIR, exist_ok=True)
os.makedirs(LLMRSP_DIR, exist_ok=True)
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

# ==================== 导入外部浏览器自动化模块 ====================
# 尝试从 BaiduOKR_WeeklyReport 项目导入浏览器自动化模块
_BROWSER_AUTOMATION_LOADED = False
_BROWSER_AUTOMATION_PATH = None

# 查找外部模块路径
_external_module_paths = [
    # 同目录（Mac打包/单目录部署场景）
    Path(__file__).parent / "browser_automation.py",
    Path(__file__).parent / "browser_automation.pyc",  # 支持 .pyc 文件
    # 共享库目录（libs/browser/）— llmchat_final.py 在 libs/tokenless/ 下
    Path(__file__).parent.parent / "browser" / "browser_automation.py",
    Path(__file__).parent.parent / "browser" / "browser_automation.pyc",
    # 共享库目录（从 project_root 出发）
    config.project_root.parent / "browser" / "browser_automation.py",
    config.project_root.parent / "browser" / "browser_automation.pyc",
    # 从 project_root 向上多一级再找 libs/browser/（适配 PROJECT_ROOT=MultiLLMSearch 等场景）
    config.project_root.parent / "libs" / "browser" / "browser_automation.py",
    config.project_root.parent / "libs" / "browser" / "browser_automation.pyc",
    # 兼容旧结构（libs/ 根目录）
    config.project_root.parent / "browser_automation.py",
    config.project_root.parent / "browser_automation.pyc",
    # Windows 绝对路径（备用）
    Path(r"D:\OpenClaw\JobsOfAndy\libs\browser\browser_automation.py"),
]

# PyInstaller 打包环境：__file__ 可能指向 _MEIPASS 根目录而非 scripts/ 子目录
# 需要额外搜索 _MEIPASS/scripts/ 和 EXE 所在目录/scripts/
# 同时支持 .py 和 .pyc 文件（混淆可能输出 .pyc）
if getattr(sys, 'frozen', False):
    _meipass = Path(getattr(sys, '_MEIPASS', ''))
    _exe_dir = Path(sys.executable).parent
    _extra_paths = [
        _meipass / "scripts" / "browser_automation.py",
        _meipass / "scripts" / "browser_automation.pyc",  # 支持 .pyc 文件
        _meipass / "browser_automation.py",
        _meipass / "browser_automation.pyc",
        _exe_dir / "scripts" / "browser_automation.py",
        _exe_dir / "scripts" / "browser_automation.pyc",  # 支持 .pyc 文件
        _exe_dir / "browser_automation.py",
        _exe_dir / "browser_automation.pyc",
        # 目录模式下 _internal/ 子目录
        _exe_dir / "_internal" / "scripts" / "browser_automation.py",
        _exe_dir / "_internal" / "scripts" / "browser_automation.pyc",  # 支持 .pyc 文件
    ]
    for _p in _extra_paths:
        if _p not in _external_module_paths:
            _external_module_paths.append(_p)

for _path in _external_module_paths:
    if _path.exists():
        _BROWSER_AUTOMATION_PATH = _path
        break

if _BROWSER_AUTOMATION_PATH:
    try:
        if DEBUG:
            print(f"[浏览器模块] 发现外部模块: {_BROWSER_AUTOMATION_PATH}")
        import importlib.util
        _spec = importlib.util.spec_from_file_location("browser_automation", _BROWSER_AUTOMATION_PATH)
        _ba_module = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(_ba_module)

        # 导入类和函数
        _ExternalBrowserManager = _ba_module.BrowserManager
        _ExternalHistoryManager = _ba_module.HistoryManager
        _ExternalBaseElementFinder = _ba_module.BaseElementFinder
        _highlight_element_with_index = _ba_module.highlight_element_with_index
        _clear_all_highlights = _ba_module.clear_all_highlights
        _print_element_info = _ba_module.print_element_info
        _get_element_info = _ba_module.get_element_info
        _get_selector_for_element = _ba_module.get_selector_for_element
        _analyze_page = _ba_module.analyze_page
        # 优化4、5、6: 新增工具
        _find_first_available = _ba_module.find_first_available
        _find_all_parallel = _ba_module.find_all_parallel
        _SelectorPriorityManager = _ba_module.SelectorPriorityManager
        _PreloadManager = _ba_module.PreloadManager

        _BROWSER_AUTOMATION_LOADED = True
        if DEBUG:
            print(f"[浏览器模块] ✅ 外部模块加载成功")
    except Exception as e:
        print(f"[浏览器模块] ❌ 外部模块加载失败: {e}")
        import traceback
        traceback.print_exc()
        # 外部模块加载失败，记录详细信息后退出
        print(f"\n[FATAL] 浏览器自动化模块加载失败！")
        print(f"[FATAL] 搜索路径:")
        for i, p in enumerate(_external_module_paths):
            exists = "✓ 存在" if p.exists() else "✗ 不存在"
            print(f"[FATAL]   {i+1}. {p} ({exists})")
        print(f"[FATAL] 请确保 libs/browser/browser_automation.py 文件存在且可访问")
        sys.exit(1)
else:
    # 未找到外部模块，报错退出
    print(f"\n[FATAL] 未找到浏览器自动化模块！")
    print(f"[FATAL] 搜索路径:")
    for i, p in enumerate(_external_module_paths):
        exists = "✓ 存在" if p.exists() else "✗ 不存在"
        print(f"[FATAL]   {i+1}. {p} ({exists})")
    print(f"[FATAL] 请确保 libs/browser/browser_automation.py 文件存在且可访问")
    sys.exit(1)

# ==================== Python 3.14+ 兼容性修复 ====================
PY_VERSION = sys.version_info
IS_PY314_OR_HIGHER = PY_VERSION.major == 3 and PY_VERSION.minor >= 14

if IS_PY314_OR_HIGHER:
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    except:
        pass
    
    print(f"[警告] 您正在使用 Python {PY_VERSION.major}.{PY_VERSION.minor}，这是测试版本")
    print("[警告] Playwright 可能不完全兼容，建议使用 Python 3.11 或 3.12")

# ==================== 8. 平台配置 ====================
platform_bo = config.get_platform_config("BO")
platform_ds = config.get_platform_config("DS")
platform_db = config.get_platform_config("DB")
platform_km = config.get_platform_config("KM")
platform_qw = config.get_platform_config("QW")
platform_gpt = config.get_platform_config("GPT")
platform_gm = config.get_platform_config("GM")
platform_cd = config.get_platform_config("CD")

BO = platform_bo.get("url", "https://chat.deepseek.com") if platform_bo else "https://chat.deepseek.com"
DS = platform_ds.get("url", "https://chat.deepseek.com") if platform_ds else "https://chat.deepseek.com"
DB = platform_db.get("url", "https://www.doubao.com/chat") if platform_db else "https://www.doubao.com/chat"
KM = platform_km.get("url", "https://www.kimi.com") if platform_km else "https://www.kimi.com"
QW = (platform_qw.get("url") or "https://tongyi.aliyun.com/qianwen/") if platform_qw else "https://tongyi.aliyun.com/qianwen/"
GPT = platform_gpt.get("url", "https://chatgpt.com/") if platform_gpt else "https://chatgpt.com/"
GM = platform_gm.get("url", "https://gemini.google.com/") if platform_gm else "https://gemini.google.com/"
CD = platform_cd.get("url", "https://claude.ai/") if platform_cd else "https://claude.ai/"

# 打印调试信息
if DEBUG:
    print(f"[配置] baidu oneapi URL: {BO}")
    print(f"[配置] DeepSeek URL: {DS}")
    print(f"[配置] 豆包 URL: {DB}")
    print(f"[配置] Kimi URL: {KM}")
    print(f"[配置] 千问 URL: {QW}")
    print(f"[配置] ChatGPT URL: {GPT}")
    print(f"[配置] Gemini URL: {GM}")
    print(f"[配置] Claude URL: {CD}")

PLATFORM_NAMES = {
    'baidu-int.com':'百度 OneAPI',
    'deepseek.com': 'DeepSeek',
    'doubao.com': '豆包',
    'kimi.com': 'Kimi',
    'moonshot.cn': 'Kimi',
    'tongyi.aliyun.com': '千问',
    'qianwen.aliyun.com': '千问',
    'chatgpt.com': 'ChatGPT',
    'gemini.google.com': 'Gemini',
    'claude.ai': 'Claude',
}

# 文本大小阈值
TEXT_SIZE_THRESHOLD = 500
FILE_UPLOAD_THRESHOLD = 2048

# OpenClaw提示词常量
CLAW2DS_PROMPT_FILE = '''附件文件是openclaw的请求报文，请不要回显内容，而是根据你和openclaw之间的通信协议解析处理这个请求报文，并且按照协议规范回复完整报文并回显在页面。页面显示的内容应该按照如下完整json格式显示
{
  "content": "这是自然语言回复...",
  "tool_calls": [
    {
      "id": "call_12345",
      "type": "function",
      "function": {
        "name": "exec",
        "arguments": "{\\"command\\": \\"python3 --version\\"}"
      }
    }
  ]
}'''

CLAW2DS_PROMPT_DATA = '''以下是openclaw的请求报文，请不要回显内容，而是根据你和openclaw之间的通信协议解析处理这个请求报文，并且按照协议规范回复完整报文并回显在页面。页面显示的内容应该按照如下完整json格式显示
{
  "content": "这是自然语言回复...",
  "tool_calls": [
    {
      "id": "call_12345",
      "type": "function",
      "function": {
        "name": "exec",
        "arguments": "{\\"command\\": \\"python3 --version\\"}"
      }
    }
  ]
}'''

# ==================== 9. 打印函数（已从 config_loader 导入）====================
# 注意: dprint, iprint, safe_output 已在初始化时从 config_loader.create_print_functions() 创建
# 这里保留原始 print 的覆盖逻辑以确保兼容性
if not hasattr(builtins, '_original_print'):
    builtins._original_print = builtins.print

# ==================== 10. 安全输出函数 ====================
# safe_output 已从 config_loader 导入

# ==================== 11. 事件循环清理 ====================
def cleanup_asyncio():
    """清理 asyncio 资源"""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            return
        if hasattr(loop, '_proactor'):
            try:
                loop._proactor.close()
            except:
                pass
        if not loop.is_closed():
            loop.close()
    except:
        pass

# ==================== 工具函数 ====================
 
def get_url_domain(url):
    """从URL中提取域名"""
    if not url:
        return ""
    
    parsed = urlparse(url)
    domain = parsed.netloc.lower()
    
    # 确保 domain 是字符串
    if isinstance(domain, bytes):
        domain = domain.decode('utf-8')
    
    if domain.startswith('www.'):
        domain = domain[4:]
    return domain

def get_platform_name(url):
    """根据URL获取平台中文名称"""
    domain = get_url_domain(url)
    
    # 优先匹配常量
    if url == DS or 'deepseek.com' in domain:
        return 'DeepSeek'
    elif url == DB or 'doubao.com' in domain:
        return '豆包'
    elif url == KM or 'kimi.com' in domain or 'moonshot.cn' in domain:
        return 'Kimi'
    elif url == QW or 'tongyi.aliyun.com' in domain or 'qianwen.aliyun.com' in domain:
        return '千问'
    elif url == GPT or 'chatgpt.com' in domain:
        return 'ChatGPT'
    elif url == GM or 'gemini.google.com' in domain:
        return 'Gemini'
    elif url == CD or 'claude.ai' in domain:
        return 'Claude'
    
    # 原有的映射检查
    for key, name in PLATFORM_NAMES.items():
        if key in domain:
            return name
    return "未知平台"

def get_platform_handler(page, url):
    """根据URL返回对应的平台处理器 - 增强调试版"""
    domain = get_url_domain(url)
    
    # 打印调试信息
    print(f"\n[平台识别调试] URL: {url}")
    print(f"[平台识别调试] 域名: {domain}")
    print(f"[平台识别调试] DS常量: {DS}")
    print(f"[平台识别调试] DB常量: {DB}")
    print(f"[平台识别调试] KM常量: {KM}")
    print(f"[平台识别调试] QW常量: {QW}")

    if url == DS or 'deepseek.com' in domain:
        iprint(f"\n[平台识别] DeepSeek - {url}")
        return DeepSeekHandler(page)
    elif url == DB or 'doubao.com' in domain:
        iprint(f"\n[平台识别] 豆包 - {url}")
        return DoubaoHandler(page)
    elif url == KM or 'kimi.com' in domain or 'moonshot.cn' in domain:
        iprint(f"\n[平台识别] Kimi - {url}")
        return KimiHandler(page)
    elif url == QW or 'tongyi.aliyun.com' in domain or 'qianwen.aliyun.com' in domain:
        iprint(f"\n[平台识别] 千问 - {url}")
        return QianwenHandler(page)
    elif url == GPT or 'chatgpt.com' in domain:
        iprint(f"\n[平台识别] ChatGPT - {url}")
        return ChatGPTHandler(page)
    elif url == GM or 'gemini.google.com' in domain:
        iprint(f"\n[平台识别] Gemini - {url}")
        return GeminiHandler(page)
    elif url == CD or 'claude.ai' in domain:
        iprint(f"\n[平台识别] Claude - {url}")
        return ClaudeHandler(page)
    else:
        iprint(f"\n[平台识别] 未知平台，使用通用模式 - {url}")
        return DeepSeekHandler(page)

def sanitize_filename(text, max_bytes=50):
    """
    清理文件名，移除非法字符，并确保字节长度不超过限制
    
    Args:
        text: 原始文本
        max_bytes: 最大字节长度（默认50字节，留有余地）
    
    Returns:
        str: 安全的文件名
    """
    # 1. 移除非法字符
    text = re.sub(r'[<>:"/\\|?*]', '_', text)
    
    # 2. 如果为空，返回默认值
    if not text:
        return "unnamed"
    
    # 3. 按字节长度截断
    encoded = text.encode('utf-8')
    if len(encoded) > max_bytes:
        # 从开头逐字符截取，直到不超过字节限制
        result = ""
        for char in text:
            test = (result + char).encode('utf-8')
            if len(test) <= max_bytes:
                result += char
            else:
                break
        text = result
    
    return text

async def analyze_page(page, context=""):
    if not DEBUG:
        return
    dprint(f"\n[页面分析] {context}")
    try:
        title = await page.title()
        dprint(f"  标题: {title}")
        url = page.url
        dprint(f"  URL: {url}")
    except:
        pass

# ==================== 高亮显示工具 ====================

async def highlight_element_with_index(page, element, index, color='blue', duration=2):
    """高亮显示元素并显示序号"""
    if not element:
        return
    
    try:
        box = await element.bounding_box()
        if box:
            dprint(f"    元素 [{index}] 位置: ({box['x']:.0f}, {box['y']:.0f}) 大小: {box['width']:.0f}x{box['height']:.0f}")
        
        # 添加高亮和序号
        await element.evaluate(f"""
            (el, idx) => {{
                // 保存原始样式
                if (!el._originalStyles) {{
                    el._originalStyles = {{
                        outline: el.style.outline,
                        boxShadow: el.style.boxShadow,
                        position: el.style.position,
                        zIndex: el.style.zIndex
                    }};
                }}
                
                // 添加高亮
                el.style.outline = '3px solid {color}';
                el.style.boxShadow = '0 0 15px {color}';
                el.style.position = 'relative';
                el.style.zIndex = '9999';
                
                // 移除旧的序号标签
                const oldLabel = document.getElementById('highlight-label-' + idx);
                if (oldLabel) oldLabel.remove();
                
                // 添加新的序号标签
                const label = document.createElement('div');
                label.id = 'highlight-label-' + idx;
                label.textContent = '[' + idx + ']';
                label.style.position = 'absolute';
                label.style.top = '-25px';
                label.style.left = '0';
                label.style.backgroundColor = '{color}';
                label.style.color = 'white';
                label.style.padding = '2px 8px';
                label.style.borderRadius = '4px';
                label.style.fontSize = '14px';
                label.style.fontWeight = 'bold';
                label.style.zIndex = '10000';
                label.style.boxShadow = '0 2px 5px rgba(0,0,0,0.3)';
                el.appendChild(label);
                
                el.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
            }}
        """, index)
        
        await asyncio.sleep(duration)
        
        # 移除高亮但保留序号（让用户能看到序号）
        await element.evaluate("""
            el => {
                if (el._originalStyles) {
                    el.style.outline = el._originalStyles.outline;
                    el.style.boxShadow = el._originalStyles.boxShadow;
                } else {
                    el.style.outline = '';
                    el.style.boxShadow = '';
                }
            }
        """)
        
    except Exception as e:
        dprint(f"    高亮失败: {e}")

async def clear_all_highlights(page):
    """清除所有高亮标签"""
    try:
        await page.evaluate("""
            () => {
                const labels = document.querySelectorAll('[id^="highlight-label-"]');
                labels.forEach(label => label.remove());
            }
        """)
    except:
        pass

async def print_element_info(element, name="元素"):
    if not DEBUG:
        return
    
    try:
        info = await element.evaluate("""el => {
            const rect = el.getBoundingClientRect();
            return {
                tag: el.tagName,
                id: el.id,
                class: el.className,
                type: el.getAttribute('type'),
                name: el.getAttribute('name'),
                value: el.value,
                text: el.textContent?.trim().substring(0, 100),
                title: el.getAttribute('title'),
                aria_label: el.getAttribute('aria-label'),
                placeholder: el.getAttribute('placeholder'),
                isContentEditable: el.isContentEditable,
                rect: {
                    top: rect.top,
                    left: rect.left,
                    width: rect.width,
                    height: rect.height
                }
            };
        }""")
        
        dprint(f"\n  === {name} 详细信息 ===")
        for key, value in info.items():
            if key != 'rect' and value:
                dprint(f"    {key}: {value}")
        dprint(f"    位置: ({info['rect']['left']:.0f}, {info['rect']['top']:.0f})")
    except Exception as e:
        dprint(f"    获取元素信息失败: {e}")

# ==================== 侧边栏检测和关闭 ====================

async def check_and_close_sidebar(page):
    """检测并关闭新打开的侧边栏 - 优化版，针对豆包右上角"""
    if DEBUG:
        print("\n[侧边栏检测] 检查是否有新增侧边栏...")
    else:
        # 非调试模式只打印简单信息
        pass
    
    # 等待一下让侧边栏可能出现的元素加载
    await asyncio.sleep(1)
    
    # 获取视口大小
    viewport = page.viewport_size
    if not viewport:
        viewport = {'width': 1280, 'height': 720}
    
    # 豆包侧边栏关闭按钮的精确选择器
    close_selectors = [
        'button[aria-label="关闭"]',
        'button[aria-label="Close"]',
        'button[class*="close"]',
        'button[title*="关闭"]',
        '.semi-button.semi-button-tertiary.semi-button-with-icon',
        'button.semi-button:has(svg)',
        '.semi-icon-close',
        'svg[class*="close"]',
        'div[class*="sidebar"] button:last-child',
        'div[class*="drawer"] button:last-child',
        'button:has(svg[viewBox="0 0 14 14"])',
        'button > svg[width="14"][height="14"]'
    ]
    
    # 查找并点击关闭按钮
    for selector in close_selectors:
        try:
            buttons = await page.locator(selector).all()
            for btn in buttons:
                if not await btn.is_visible(timeout=1000):
                    continue
                    
                box = await btn.bounding_box()
                if not box:
                    continue
                
                # 检查是否在右上角区域
                if (box['x'] + box['width'] > viewport['width'] - 150 and 
                    box['y'] < 150):
                    
                    if DEBUG:
                        print(f"  [侧边栏] 发现右上角关闭按钮 ({box['x']:.0f}, {box['y']:.0f})")
                    
                    await btn.click()
                    if DEBUG:
                        print(f"  [OK] 侧边栏已关闭")
                    
                    await asyncio.sleep(0.5)
                    return True
        except Exception as e:
            continue
    
    # 如果找不到按钮，尝试直接点击右上角
    try:
        click_x = viewport['width'] - 50
        click_y = 50
        
        if DEBUG:
            print(f"  [尝试] 直接点击右上角坐标 ({click_x}, {click_y})")
        
        await page.mouse.click(click_x, click_y)
        await asyncio.sleep(0.5)
        
        if DEBUG:
            print(f"  [OK] 侧边栏可能已关闭")
        return True
    except Exception as e:
        if DEBUG:
            print(f"  [调试] 坐标点击异常: {e}")
    
    if DEBUG:
        print(f"  [OK] 未检测到需要关闭的侧边栏")
    return False

async def get_page_content(page):
    """获取页面主要内容"""
    try:
        # 尝试多个选择器获取响应内容
        content_selectors = [
            '[class*="segment-assistant"]',  # KM专用（最新响应段）
            '[data-message-author-role="assistant"]',  # Claude.ai 专用
            '.markdown-body',
            '.ds-markdown',
            '[class*="message"]:last-child',
            '[class*="response"]:last-child',
            '.semi-typography:last-child',
            'main',
            'body'
        ]
        
        for selector in content_selectors:
            try:
                elements = await page.locator(selector).all()
                if elements:
                    # 取最后一个元素
                    element = elements[-1]
                    if await element.is_visible(timeout=500):
                        text = await element.text_content() or ""
                        if text.strip():
                            return text
            except:
                continue
        
        # 如果找不到特定元素，获取整个页面的文本
        return await page.evaluate("document.body.innerText") or ""
        
    except Exception as e:
        print(f"  [错误] 获取页面内容失败: {e}")
        return ""

# ==================== 流式响应检测（优化版 - 轮询检测 + 预加载）====================
# Cycle 47: 4→6（C46退化，DS分段输出模式下0.8s窗口过短触发虚假稳定判定）
async def wait_for_page_stable_streaming(page, timeout=300, check_interval=0.3, preload_manager=None, preload_selectors=None):
    """
    针对流式输出的智能加载检测

    逻辑：每0.3秒检测一次，内容长度连续N次不变（N=平台特定stable_required）则判定为稳定
    优化6：在等待期间并行预加载常用元素
    """
    print("\n[加载检测] 开始监测流式响应...")
    start_time = time.time()

    # 提前定义平台标识变量，避免后续 UnboundLocalError
    _url = page.url
    _is_gm = 'gemini.google.com' in _url
    _is_db = 'doubao.com' in _url
    _is_km = 'kimi.com' in _url
    _is_qw = 'tongyi.aliyun.com' in _url
    _is_ds = 'deepseek.com' in _url  # Cycle 46: DS detection 专项修复（API hybrid 平台缩短噪声窗口）
    _is_cd = 'claude.ai' in _url  # C57: CD 连续增量 DOM 更新豁免标记

    # ===== 关键修复：开始检测前先滚动到页面底部 =====
    # 后台窗口不会自动滚动，必须强制滚动确保能看到最新响应
    print("  [滚动] 开始前滚动到页面底部...")
    try:
        for i in range(3):
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await asyncio.sleep(0.15)
        # 滚动所有可滚动容器
        await page.evaluate("""
            () => {
                const selectors = ['[class*="scroll"]', '[class*="chat"]', '[class*="message"]',
                    '[class*="conversation"]', '[class*="thread"]', '[class*="content"]'];
                selectors.forEach(sel => {
                    try {
                        document.querySelectorAll(sel).forEach(el => {
                            if (el.scrollHeight > el.clientHeight) {
                                el.scrollTop = el.scrollHeight;
                            }
                        });
                    } catch(e) {}
                });
            }
        """)
        await page.keyboard.press('End')
        await asyncio.sleep(0.5)
        print("  [滚动] 滚动完成")
    except Exception as e:
        print(f"  [滚动] 滚动失败（忽略）: {e}")

    # ===== 优化6: 启动预加载任务 =====
    preload_task = None
    if preload_manager and preload_selectors:
        print("  [预加载] 启动元素预加载...")
        preload_task = asyncio.create_task(preload_manager.preload_selectors(preload_selectors))

    # ===== 关键修复：检测特定响应容器的内容变化（不仅是body）=====
    async def get_response_length():
        """获取响应区域的文本长度（各平台专用选择器优先，回退到body）"""
        # 导航异常保护：DB/其他平台在页面导航时 evaluate 会抛出
        # Execution context was destroyed，捕获后返回 None 表示无法获取
        try:
            result = await page.evaluate("""
                () => {
                    // ===== 最高优先级：Gemini 专用（必须在 .markdown 之前）=====
                    // Gemini 历史对话页面有大量 .markdown 元素（65个，109720字符），
                // 如果不先处理 Gemini，.markdown 会命中历史对话导致基线虚高，
                // 新响应在 shadow DOM 里，无法被 .markdown 检测到，判定为"提交失败"
                // Gemini 2026 UI 兼容：尝试多种选择器定位最新响应
                const gmSelectors = ['model-response:last-of-type', 'chat-turn-container:last-of-type', 'div[data-turn-id]:last-of-type', 'message-content:last-of-type'];
                let lastModelResponse = null;
                for (const sel of gmSelectors) {
                    lastModelResponse = document.querySelector(sel);
                    if (lastModelResponse) break;
                }
                if (lastModelResponse) {
                    function getShadowText(el) {
                        let t = el.innerText || el.textContent || '';
                        if (el.shadowRoot) {
                            // 收集所有文本节点（包括嵌套 shadow DOM）
                            const walker = document.createTreeWalker(el.shadowRoot, NodeFilter.SHOW_TEXT, null, false);
                            let node;
                            while (node = walker.nextNode()) {
                                t += node.textContent || '';
                            }
                            // 递归处理嵌套 shadowRoot
                            el.shadowRoot.querySelectorAll('*').forEach(c => {
                                if (c.shadowRoot) t += getShadowText(c);
                            });
                        }
                        return t;
                    }
                    const gmText = getShadowText(lastModelResponse);
                    if (gmText.length > 30) return gmText.length;
                }

                // ===== 次高优先级：豆包专用（只取最后一个 answerItem）=====
                // 豆包历史对话页面所有 answerItem 会被 forEach 累加（75910字符基线），
                // 新响应无法被检测到变化，导致误判为"提交失败"。
                // 只取最后一个 answerItem，与 Gemini 的 last-of-type 策略一致。
                const dbSelectors = ['[class*="answerItem"]', '[class*="answer-item"]', '[class*="chatItem"]'];
                for (const dbSel of dbSelectors) {
                    const dbItems = document.querySelectorAll(dbSel);
                    if (dbItems.length > 0) {
                        const lastItem = dbItems[dbItems.length - 1];
                        const dbText = (lastItem.innerText || lastItem.textContent || '');
                        if (dbText.length > 20) return dbText.length;
                    }
                }

                // ===== 次高优先级：Kimi 专用（只取最后一个 segment-assistant）=====
                // 与豆包相同的问题：历史对话页面的所有 segment-assistant 会被累加，
                // 新响应无法被检测到变化。只取最后一个，避免基线虚高。
                const kmSegments = document.querySelectorAll('[class*="segment-assistant"]');
                if (kmSegments.length > 0) {
                    const lastKm = kmSegments[kmSegments.length - 1];
                    const kmText = (lastKm.innerText || lastKm.textContent || '');
                    if (kmText.length > 20) return kmText.length;
                    // Cycle 35: 如果 segment-assistant 内容为空但内部有 .markdown-body，从那里读
                    const kmMarkdown = lastKm.querySelector('.markdown-body, .markdown, [class*="markdown"]');
                    if (kmMarkdown) {
                        const mdText = (kmMarkdown.innerText || kmMarkdown.textContent || '');
                        if (mdText.length > 20) return mdText.length;
                    }
                }

                // ===== 千问专用：同豆包，只取最后一个 answerItem =====
                // 千问页面所有 answerItem 会被 forEach 累加造成基线虚高，
                // 新响应无法被检测到变化。只取最后一个，避免历史累加。
                const qwSelectors = ['[class*="answerItem"]', '[class*="answer-item"]', '[class*="chatItem"]'];
                for (const qwSel of qwSelectors) {
                    const qwItems = document.querySelectorAll(qwSel);
                    if (qwItems.length > 0) {
                        const lastItem = qwItems[qwItems.length - 1];
                        const qwText = (lastItem.innerText || lastItem.textContent || '');
                        if (qwText.length > 20) return qwText.length;
                    }
                }

                // 各平台响应容器选择器（精确优先）
                const response_selectors = [
                    // DeepSeek
                    '.ds-markdown',
                    // ChatGPT / Claude
                    '[data-message-author-role="assistant"]',
                    // 豆包（已在上方专用逻辑处理，此处仅作兜底）
                    // '[class*="answerItem"]' -- 已移除，避免历史累加
                    // '[class*="answer-item"]' -- 已移除
                    // '[class*="chatItem"]' -- 已移除
                    // 豆包 Semi Design 组件兜底
                    '.semi-typography:last-child',
                    // Kimi（已在上方专用逻辑处理，此处仅作兜底）
                    // '[class*="segment-assistant"]' -- 已移除，避免历史累加
                    // Kimi（流式完成后）
                    '.markdown-body',
                    // 通用 markdown 渲染容器
                    '.markdown',
                    'article',
                    '[class*="response"]',
                    '[class*="message-content"]'
                ];

                for (const sel of response_selectors) {
                    const elements = document.querySelectorAll(sel);
                    if (elements.length > 0) {
                        let total = 0;
                        elements.forEach(el => {
                            total += (el.innerText || '').length;
                        });
                        if (total > 0) return total;
                    }
                }

                // Gemini 兜底：全量 shadow DOM 穿透（model-response 未出现时）
                function collectShadowText(root, depth) {
                    if (depth > 8) return '';
                    let text = '';
                    try {
                        const candidates = root.querySelectorAll(
                            'model-response, response-container, message-content, ' +
                            '[class*="model-response"], [class*="response-content"], ' +
                            '[data-turn-response], p, li, pre, code'
                        );
                        candidates.forEach(el => {
                            text += (el.innerText || el.textContent || '');
                        });
                        // 递归进入所有 shadow root
                        root.querySelectorAll('*').forEach(el => {
                            if (el.shadowRoot) {
                                text += collectShadowText(el.shadowRoot, depth + 1);
                            }
                        });
                    } catch(e) {}
                    return text;
                }
                const shadowText = collectShadowText(document, 0);
                if (shadowText.length > 100) return shadowText.length;

                // 回退到body
                return document.body.innerText.length;
            }
        """)
            return result
        except Exception as e:
            es = str(e)
            # Execution context was destroyed = 页面导航中，静默返回 None
            if 'Execution context was destroyed' in es or 'Target closed' in es:
                dprint(f"  [导航异常] get_response_length: page navigated, returning None")
            else:
                dprint(f"  [异常] get_response_length: {e}")
            return None

    # 获取初始内容长度（提交前的基线，用于判断新内容是否真的增长足够）
    prev_length = await get_response_length()
    if prev_length is None:
        print("  [警告] 初始获取响应长度失败（页面导航中），使用兜底 0")
        prev_length = 0
    baseline_length = prev_length  # 保存基线，稳定计数前要求新增内容超过阈值
    MIN_NEW_CONTENT = 100  # 新内容最少需要增加 100 字符，才允许开始稳定计数（Lesson#2: 低于100→短prompt死循环+75%）
    print(f"  [初始] 响应内容长度: {prev_length} 字符（基线）")

    # ===== 关键修复：记录平台专用元素初始数量（用于检测新响应出现，即使内容长度未变）=====
    initial_item_counts = {}
    if _is_gm:
        try:
            initial_item_counts['gm_response'] = await page.evaluate("""() => document.querySelectorAll('model-response').length""")
            print(f"  [诊断] Gemini初始 model-response 数量: {initial_item_counts['gm_response']}")
        except Exception as e:
            dprint(f"  [诊断] 获取Gemini初始数量失败: {e}")
    if _is_db:
        try:
            initial_item_counts['db_answer'] = await page.evaluate("""() => {
                const n = document.querySelectorAll('[class*="answerItem"], [class*="answer-item"], [class*="chatItem"]').length;
                window.__db_last_item_count = n;
                return n;
            }""")
            print(f"  [诊断] 豆包初始 answerItem 数量: {initial_item_counts['db_answer']}")
        except Exception as e:
            dprint(f"  [诊断] 获取豆包初始数量失败: {e}")
    elif _is_km:
        try:
            initial_item_counts['km_segment'] = await page.evaluate("""() => document.querySelectorAll('[class*="segment-assistant"]').length""")
            print(f"  [诊断] Kimi初始 segment-assistant 数量: {initial_item_counts['km_segment']}")
        except Exception as e:
            dprint(f"  [诊断] 获取Kimi初始数量失败: {e}")
    elif 'tongyi.aliyun.com' in _url:
        try:
            initial_item_counts['qw_answer'] = await page.evaluate("""() => document.querySelectorAll('[class*="answerItem"], [class*="answer-item"], [class*="chatItem"]').length""")
            print(f"  [诊断] 千问初始 answerItem 数量: {initial_item_counts['qw_answer']}")
        except Exception as e:
            dprint(f"  [诊断] 获取千问初始数量失败: {e}")
    elif 'claude.ai' in _url:
        try:
            initial_item_counts['cd_message'] = await page.evaluate("""() => document.querySelectorAll('[data-message-author-role="assistant"]').length""")
            print(f"  [诊断] Claude初始 assistant 消息数量: {initial_item_counts['cd_message']}")
        except Exception as e:
            dprint(f"  [诊断] 获取Claude初始数量失败: {e}")

    # ===== 第一阶段：等待首次内容变化（最多50秒，特殊平台延长）=====
    # 历史：10s → 20s → 50s，冷启动（首次打开浏览器）时 Kimi 等首次内容变化超过 30s
    # Gemini/豆包 特殊行为：批量 DOM 提交，响应全部完成后才写入 DOM
    # 解法：不依赖内容长度变化，改为检测"正在生成"状态信号（比内容变化更早出现）
    # 生成信号出现即视为 first_change，之后进入第二阶段等待内容稳定
    first_change = False
    # _url / _is_gm / _is_db 已在函数开头定义
    if _is_gm:
        max_wait_first = 240  # GM 批量提交，生成状态信号→内容变化间隔可达130s+
    elif _is_db:
        max_wait_first = 180  # DB 同上，留出足够余量
    elif _is_km:
        max_wait_first = 90
    else:
        max_wait_first = 50

    async def is_generating():
        """检测 GM/DB/KM 平台是否正在生成响应（比内容变化更早的信号）"""
        try:
            result = await page.evaluate("""
                () => {
                    // Gemini：检测生成动画/加载指示器/新model-response出现
                    if (window.location.hostname.includes('gemini')) {
                        // 方式1: 正在加载的 mat-progress-bar 或 thinking 动画
                        if (document.querySelector('mat-progress-bar, [class*="thinking"], [class*="generating"]')) return 'gm_progress';
                        // 方式2: 输入框变成只读（提交后 Gemini 禁用输入）
                        const ta = document.querySelector('rich-textarea [contenteditable]');
                        if (ta && ta.getAttribute('contenteditable') === 'false') return 'gm_input_disabled';
                        // 方式3: 停止生成按钮出现（限制只查找可见的小按钮，避免遍历全量DOM）
                        const stopBtn = document.querySelector('button[aria-label*="Stop"], button[aria-label*="stop"], button[aria-label*="停止"]');
                        if (stopBtn && stopBtn.getBoundingClientRect().height > 0) return 'gm_stop_btn';
                        // 方式4: 新 model-response 的 shadow DOM 开始有内容（哪怕很少）
                        const allMR = document.querySelectorAll('model-response');
                        if (allMR.length > 0) {
                            const last = allMR[allMR.length - 1];
                            const t = (last.shadowRoot ? last.shadowRoot.textContent : '') || last.textContent || '';
                            if (t.trim().length > 10) return 'gm_new_content';
                        }
                        // 方式5: 发送按钮 disabled（GM 生成期间发送按钮为灰色不可点击）
                        const sendBtn = document.querySelector('button[aria-label*="Send"], button[aria-label*="发送"], button[aria-label*="send"]');
                        if (sendBtn && (sendBtn.hasAttribute('disabled') || sendBtn.getAttribute('aria-disabled') === 'true' || sendBtn.classList.contains('disabled'))) return 'gm_send_disabled';
                        return null;
                    }
                    // 豆包：检测生成状态
                    if (window.location.hostname.includes('doubao')) {
                        // 方式1: 停止生成按钮（豆包生成中显示停止按钮）
                        const stopSels = ['[class*="stop"]', '[class*="abort"]', '[class*="cancel"]'];
                        for (const s of stopSels) {
                            const el = document.querySelector(s);
                            if (el && el.getBoundingClientRect().height > 0) return 'db_stop_btn';
                        }
                        // 方式2: 新 answerItem 出现（哪怕内容很少）
                        const items = document.querySelectorAll('[class*="answerItem"], [class*="answer-item"]');
                        if (items.length > 0) {
                            const last = items[items.length - 1];
                            const t = (last.innerText || last.textContent || '').trim();
                            if (t.length > 10) return 'db_new_item';
                        }
                        // 方式3: 输入框变禁用
                        const inputs = document.querySelectorAll('textarea, [contenteditable="true"]');
                        for (const inp of inputs) {
                            if (inp.hasAttribute('disabled') || inp.getAttribute('contenteditable') === 'false') return 'db_input_disabled';
                        }
                        // 方式4: answerItem 数量增加（即使内容为空也能检测到新响应）
                        const dbItemsNow = document.querySelectorAll('[class*="answerItem"], [class*="answer-item"], [class*="chatItem"]');
                        const lastCount = window.__db_last_item_count || 0;
                        if (dbItemsNow.length > lastCount) {
                            window.__db_last_item_count = dbItemsNow.length;
                            return 'db_item_count_increased';
                        }
                        return null;
                    }
                    // Kimi：检测生成状态
                    if (window.location.hostname.includes('kimi') || window.location.hostname.includes('moonshot')) {
                        // 方式1: 停止生成按钮（Kimi生成中显示停止按钮）
                        const stopSels2 = ['button:has-text("停止")', '[class*="stop"]', '[class*="abort"]'];
                        for (const s of stopSels2) {
                            const el = document.querySelector(s);
                            if (el && el.getBoundingClientRect().height > 0) return 'km_stop_btn';
                        }
                        // 方式2: segment-assistant 正在生长（内容很短说明正在生成）
                        const segments = document.querySelectorAll('[class*="segment-assistant"]');
                        if (segments.length > 0) {
                            const last = segments[segments.length - 1];
                            const t = (last.innerText || last.textContent || '').trim();
                            if (t.length > 0 && t.length < 100) return 'km_generating';
                        }
                        // 方式3: 输入框变禁用
                        const kmInputs = document.querySelectorAll('textarea, [contenteditable="true"]');
                        for (const inp of kmInputs) {
                            if (inp.hasAttribute('disabled') || inp.getAttribute('contenteditable') === 'false') return 'km_input_disabled';
                        }
                        return null;
                    }
                    return null;
                }
            """)
            return result
        except Exception:
            return None

    while not first_change and (time.time() - start_time) < max_wait_first:
        await asyncio.sleep(check_interval)
        current_length = await get_response_length()
        if current_length is None:
            continue

        if current_length != prev_length:
            first_change = True
            print(f"  [首次变化] {prev_length} -> {current_length}")
            prev_length = current_length
            # 重置基线到提交后的实际状态（大 prompt 提交前 input 内容计入了基线，提交后 input 清空导致 new_content_added 永远为负）
            baseline_length = current_length
            break

        # ===== 关键修复：检测新响应元素出现（即使内容长度未变）=====
        # 豆包/千问/Claude/Kimi：新 answerItem/segment/message 出现时，内容可能 initially 为空或极少，
        # get_response_length() 检测不到变化，但元素数量已增加，说明新响应已开始。
        if not first_change and initial_item_counts:
            try:
                if _is_db and 'db_answer' in initial_item_counts:
                    current_items = await page.evaluate("""() => document.querySelectorAll('[class*="answerItem"], [class*="answer-item"], [class*="chatItem"]').length""")
                    if current_items > initial_item_counts['db_answer']:
                        first_change = True
                        print(f"  [首次变化] 检测到新 answerItem 出现 ({initial_item_counts['db_answer']} -> {current_items})")
                        prev_length = current_length
                        baseline_length = current_length
                        break
                elif _is_km and 'km_segment' in initial_item_counts:
                    current_items = await page.evaluate("""() => document.querySelectorAll('[class*="segment-assistant"]').length""")
                    if current_items > initial_item_counts['km_segment']:
                        first_change = True
                        print(f"  [首次变化] 检测到新 segment-assistant 出现 ({initial_item_counts['km_segment']} -> {current_items})")
                        prev_length = current_length
                        baseline_length = current_length
                        break
                elif 'tongyi.aliyun.com' in _url and 'qw_answer' in initial_item_counts:
                    current_items = await page.evaluate("""() => document.querySelectorAll('[class*="answerItem"], [class*="answer-item"], [class*="chatItem"]').length""")
                    if current_items > initial_item_counts['qw_answer']:
                        first_change = True
                        print(f"  [首次变化] 检测到新 answerItem 出现 ({initial_item_counts['qw_answer']} -> {current_items})")
                        prev_length = current_length
                        baseline_length = current_length
                        break
                elif 'claude.ai' in _url and 'cd_message' in initial_item_counts:
                    current_items = await page.evaluate("""() => document.querySelectorAll('[data-message-author-role="assistant"]').length""")
                    if current_items > initial_item_counts['cd_message']:
                        first_change = True
                        print(f"  [首次变化] 检测到新 assistant 消息出现 ({initial_item_counts['cd_message']} -> {current_items})")
                        prev_length = current_length
                        baseline_length = current_length
                        break
            except Exception as e:
                dprint(f"  [诊断] 检测元素数量变化失败: {e}")

        # GM/DB 专用：检测"正在生成"信号，比内容变化更早触发
        if _is_gm or _is_db or _is_km:
            try:
                gen_signal = await asyncio.wait_for(is_generating(), timeout=3.0)
            except asyncio.TimeoutError:
                gen_signal = None
            if gen_signal:
                # ===== 关键修复：验证生成信号是否真实（排除stale残留）=====
                # 问题：GM 上一轮对话残留的 model-response/disabled send button
                # 导致 is_generating() 返回 false positive，进入 Phase 2 后等300s空响应。
                # 验证方法：确认元素数量/内容长度已从提交基线增长
                signal_verified = False
                current_length = await get_response_length()
                if current_length is None:
                    continue
                if current_length != prev_length:
                    signal_verified = True  # 内容长度已变化，信号真实
                if _is_gm and 'gm_response' in initial_item_counts:
                    current_gm_items = await page.evaluate("() => document.querySelectorAll('model-response').length")
                    if current_gm_items > initial_item_counts['gm_response']:
                        signal_verified = True
                if _is_db and 'db_answer' in initial_item_counts:
                    current_db_items = await page.evaluate("() => document.querySelectorAll('[class*=\"answerItem\"], [class*=\"answer-item\"], [class*=\"chatItem\"]').length")
                    if current_db_items > initial_item_counts['db_answer']:
                        signal_verified = True

                if signal_verified:
                    first_change = True
                    elapsed = time.time() - start_time
                    print(f"  [生成信号] 检测到正在生成 ({gen_signal})，已验证元素/内容增长，已等待 {elapsed:.1f}s，进入第二阶段")
                    # 基线保持不变（内容尚未变化），第二阶段会检测内容从基线增长
                    break
                else:
                    print(f"  [生成信号] 信号({gen_signal})但元素/内容未增长（stale残留），忽略并继续等待")

    if not first_change:
        print("  [警告] 未检测到首次内容变化，可能提交失败或响应未开始")
        # 检查是否真的有新响应：额外等待10秒（从5秒增加）
        extra_wait = 10
        extra_start = time.time()
        while (time.time() - extra_start) < extra_wait:
            await asyncio.sleep(check_interval)
            current_length = await get_response_length()
            if current_length is None:
                continue
            if current_length != prev_length:
                first_change = True
                print(f"  [延迟检测] 内容变化: {prev_length} -> {current_length}")
                prev_length = current_length
                baseline_length = current_length  # 同步重置基线
                break

        if not first_change:
            # ===== 兜底修复：get_response_length() 可能因选择器失效未检测到变化，
            # 但页面实际已有新响应。直接获取页面内容检查是否有实质增长。 =====
            try:
                fallback_content = await get_page_content(page)
                fallback_length = len(fallback_content) if fallback_content else 0
                if fallback_length > prev_length + 50:  # 内容有明显增长
                    print(f"  [兜底修复] get_response_length 未检测到变化，但页面内容已从 {prev_length} 增长到 {fallback_length}，视为成功")
                    return True, fallback_content, fallback_length
            except Exception as e:
                dprint(f"  [诊断] 兜底检查失败: {e}")
            print("  [错误] 提交后30秒内无任何内容变化，判定为提交失败")
            current_content = await get_page_content(page)
            return False, current_content, current_length

    # ===== 第二阶段：持续监测直到连续5次稳定 =====
    no_change_count = 0
    # Cycle 18+: 平台级 stable_required 差异化
    # CD:8（C65: 14→8, C57豁免修复后DOM微调不再触发false reset, 2.4s窗口足够）
    # DS/KM/GPT/DB:8（流式稳定），QW:8（answerItem[-1]修复后基线干净）
    # Cycle 37: DS 8→6（DS 流式稳定，0.3s×6=1.8s窗口足够，减少~0.9s detection_overhead）
    _domain_stable = {
        'claude.ai': 8,  # C65: 14→8（C57 豁免后 DOM 微调不再 reset，2.4s 窗口足够）
        'gemini.google.com': 10,  # Cycle 51: 14→10 (3.0s, shadow DOM 微调 3s 窗口足够)
        'tongyi.aliyun.com': 6,
        'doubao.com': 8,
        'kimi.com': 8,  # C56: 6→8 回退（C55 确认 8→6 无收益 -0.3%）
        'chatgpt.com': 8,
        'deepseek.com': 6,  # Cycle 49: 9→6 基础值（1.2s窗口，短prompt快速退出），长内容在循环内动态升至12
    }
    stable_required = 14  # 默认 fallback
    for _domain, _req in _domain_stable.items():
        if _domain in _url:
            stable_required = _req
            break
    # Cycle 50: DS 内容长度自适应阈值 3000→2000（travel_plan 2,953 差47字符未触发→51s）
    _ds_stable_upgraded = False
    last_log_time = time.time()
    last_meaningful_change_time = time.time()  # 最近一次实质增长（>=MIN_NEW_CONTENT）的时间
    # GM/DB 批量 DOM 提交：生成信号进入 Phase 2 时内容尚未写入 DOM，使用长噪音窗口等待内容出现
    NOISE_STABLE_SECS = 120 if _is_gm else 90 if _is_db else 30

    while True:
        await asyncio.sleep(check_interval)

        current_length = await get_response_length()
        if current_length is None:
            continue
        elapsed = time.time() - start_time

        # 超时检查
        if elapsed > timeout:
            print(f"  ⏰ 监测超时 ({timeout}秒)")
            current_content = await get_page_content(page)
            return False, current_content, current_length

        # Cycle 49: DS 内容长度自适应 — 短prompt(ai_intro/black_hole)用1.2s窗口快速退出，
        # 长内容>=2000chars自动升级2.4s窗口，桥接分段输出间隙
        # Cycle 50: 阈值 3000→2000（C49 QA: travel_plan 2,953 chars 差47字符未触发→51s）
        if _is_ds and not _ds_stable_upgraded and current_length >= 2000:
            print(f"  [DS自适应] 内容长度 {current_length}>=2000，stable_required 6→12 (1.2s→2.4s窗口)")
            stable_required = 12
            _ds_stable_upgraded = True
            no_change_count = 0  # 新窗口需重新积累稳定计数

        # 每10秒输出一次状态，并滚动到底部（应对 Gemini 等懒加载平台）
        if time.time() - last_log_time >= 10:
            new_content_len = current_length - baseline_length
            print(f"  [等待中] 已加载 {elapsed:.1f}秒, 响应内容长度: {current_length} (新增: {new_content_len}), 稳定次数: {no_change_count}/{stable_required}")
            last_log_time = time.time()
            # 定期滚动到底，确保懒加载平台（Gemini等）内容全部加载到 DOM
            try:
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            except Exception:
                pass

        # 检查是否有"继续生成"按钮
        try:
            continue_button = await page.query_selector('button:has-text("继续生成")')
            if continue_button and await continue_button.is_visible(timeout=100):
                print(f"  [检测] 发现'继续生成'按钮，点击继续...")
                await continue_button.click()
                await asyncio.sleep(2)
                no_change_count = 0
                prev_length = await get_response_length()
                if prev_length is None:
                    continue
        except:
            pass

        # 稳定性检测 — C53 简化：三路分支（实质增长/微小变化/无变化）
        new_content_added = current_length - baseline_length
        delta = current_length - prev_length
        prev_length = current_length

        if delta >= MIN_NEW_CONTENT:
            # 实质增长 ≥100 chars → 完全重置稳定计数
            no_change_count = 0
            last_meaningful_change_time = time.time()
            # C56: DOM替换（DB/QW新answerItem替代旧元素）→ 新元素内容可能低于旧基线
            if new_content_added < 0:
                baseline_length = current_length
        elif delta > 0:
            # 微小 DOM 更新 (<100 chars) → 更新检测时间但不过早判定稳定
            # C56: 必须更新 last_meaningful_change_time，否则 detection_overhead
            # 停留在 Phase 2 起始点→DB+108%/DS+29% 虚高
            # C57: CD 分块刷新产生连续小增量 → 豁免 last_meaningful_change_time 更新
            if not _is_cd:
                last_meaningful_change_time = time.time()
            # C56: DOM替换场景（DB/QW）— 新元素内容 < 旧基线时
            # new_content_added 为负值→卡在噪音路径。抬起基线至当前内容
            if new_content_added < 0:
                baseline_length = current_length
                no_change_count = 0
        else:
            # 内容长度无变化
            if new_content_added > 0:
                # 内容已写入 DOM → 正常稳定计数 + 判定
                # C58: CD 首次稳定计数时更新计时基点（此前 last_meaningful_change_time 停在首个大 delta 时刻）
                if _is_cd and no_change_count == 0:
                    last_meaningful_change_time = time.time()
                no_change_count += 1
                if no_change_count % 2 == 0:
                    print(f"  [稳定检测] 第{no_change_count}/{stable_required}次稳定 (响应长度: {current_length}, 新增: {new_content_added})")
                if no_change_count >= stable_required:
                    if preload_task and not preload_task.done():
                        await preload_task
                        print(f"  [预加载] 完成，已加载 {len(preload_manager.preloaded_elements)} 个元素")
                    detection_overhead_ms = (time.time() - last_meaningful_change_time) * 1000
                    eprint(f"[性能] 检测开销耗时: {detection_overhead_ms:.0f}ms")
                    current_content = await get_page_content(page)
                    print(f"  [OK] 流式响应完成 (耗时: {elapsed:.1f}秒, 连续{stable_required}次稳定)")
                    return True, current_content, current_length
            else:
                # 内容尚未写入 DOM → 噪音窗口等待
                noise_secs = time.time() - last_meaningful_change_time
                effective_noise_stable = 30 if new_content_added < 0 else NOISE_STABLE_SECS

                if noise_secs >= effective_noise_stable:
                    # GM/DB/KM 内容未出现但仍在生成时，延长等待（最多额外 2 个噪音窗口）
                    if new_content_added == 0 and (_is_gm or _is_db or _is_km) and noise_secs < NOISE_STABLE_SECS * 3:
                        still_gen = await is_generating()
                        if still_gen:
                            print(f"  [噪音稳定] ⚠️ {_url} 仍在生成({still_gen})但内容未出现，延长等待...")
                            last_meaningful_change_time = time.time() - (NOISE_STABLE_SECS - 30)
                            continue
                    print(f"  [噪音稳定] 新增内容 {new_content_added} 字符，已 {noise_secs:.0f}s 无实质增长，视为响应完成")
                    current_content = await get_page_content(page)
                    return True, current_content, current_length

                # GM/DB/KM 提前退出：生成已完成但内容尚未写入 DOM
                if new_content_added == 0 and (_is_gm or _is_db or _is_km) and noise_secs >= 30:
                    _still_gen = await is_generating()
                    if not _still_gen:
                        current_content = await get_page_content(page)
                        if current_content and len(current_content.strip()) > 50:
                            print(f"  [等待新内容] ⚠️ is_generating() 已返回 False，生成已完成，提前退出")
                            return True, current_content, current_length
                        print(f"  [等待新内容] is_generating()=False 但内容为空，继续等待 DOM 渲染...")
                        last_meaningful_change_time = time.time() - (NOISE_STABLE_SECS - 60)

                if no_change_count == 0:
                    print(f"  [等待新内容] 新增内容 {new_content_added} 字符，继续等待新内容写入 DOM...")
                continue  # 不计入稳定计数

    # 等待预加载任务完成
    if preload_task and not preload_task.done():
        await preload_task

    # 不应该到达这里，但以防万一
    current_content = await get_page_content(page)
    return False, current_content, current_length


# ==================== 优化8: 网络请求拦截 ====================

class NetworkInterceptor:
    """
    网络请求拦截器 - 监听API响应直接获取内容
    使用事件监听而非路由拦截，避免干扰页面正常操作
    """

    def __init__(self, page):
        self.page = page
        self.captured_responses = []
        self._active = False
        self._handler = None

    async def start_intercept(self):
        """启动网络监听（不干扰正常请求）"""
        self.captured_responses = []
        self._active = True

        async def handle_response(response):
            """处理响应事件"""
            url = response.url
            # 只关注聊天API响应（排除静态资源）
            if any(api in url for api in ['/chat/completion', '/completions', '/generate', '/stream']):
                # 排除静态资源和blob URL
                if 'static' in url or url.startswith('blob:'):
                    return
                try:
                    # 检查是否是成功的响应
                    if response.ok or response.status == 200:
                        # 使用body()读取，避免编码问题
                        try:
                            raw_body = await response.body()
                            # 尝试UTF-8解码
                            try:
                                body = raw_body.decode('utf-8')
                            except UnicodeDecodeError:
                                # 尝试其他编码或跳过
                                try:
                                    body = raw_body.decode('utf-8', errors='ignore')
                                except:
                                    return

                            if body and len(body) > 10:  # 忽略空响应
                                self.captured_responses.append({
                                    'url': url,
                                    'body': body,
                                    'status': response.status
                                })
                                dprint(f"  [网络监听] 捕获响应: {url[:60]}... 长度: {len(body)}")
                        except Exception as e:
                            dprint(f"  [网络监听] 读取响应失败: {e}")
                except Exception as e:
                    dprint(f"  [网络监听] 处理响应异常: {e}")

        self._handler = handle_response
        self.page.on('response', lambda r: asyncio.create_task(handle_response(r)))
        print("  [网络监听] 已启动（事件监听模式）")

    async def stop_intercept(self):
        """停止网络监听"""
        try:
            if self._handler:
                # Playwright的on事件不需要手动移除，只需标记停止
                pass
            self._active = False
            print(f"  [网络监听] 已停止，共捕获 {len(self.captured_responses)} 个响应")
        except:
            pass

    def get_captured_content(self):
        """获取捕获的内容"""
        if not self.captured_responses:
            return None

        # 合并所有响应内容
        all_content = []
        for i, resp in enumerate(self.captured_responses):
            body = resp.get('body', '')
            url = resp.get('url', '')

            if not body:
                continue

            # 只处理聊天API响应
            if '/chat/' not in url and '/completion' not in url and '/stream' not in url:
                continue

            dprint(f"  [解析] 响应#{i}: {url[:50]}... 长度: {len(body)}")

            # 尝试多种格式解析
            content_found = False

            # 格式1: SSE格式 (data: {...}\n\n)
            if 'data:' in body:
                data_count = 0
                for line in body.split('\n'):
                    line = line.strip()
                    if line.startswith('data:'):
                        data_count += 1
                        data = line[5:].strip()
                        if data and data != '[DONE]':
                            try:
                                parsed = json.loads(data)

                                # DeepSeek格式: v.response.fragments[].content
                                if 'v' in parsed and isinstance(parsed['v'], dict):
                                    v = parsed.get('v', {})
                                    if isinstance(v, dict):
                                        response = v.get('response', {})
                                        if isinstance(response, dict):
                                            fragments = response.get('fragments', [])
                                            if isinstance(fragments, list):
                                                for frag in fragments:
                                                    if isinstance(frag, dict):
                                                        content = frag.get('content', '')
                                                        if content:
                                                            all_content.append(content)
                                                            content_found = True
                                    continue

                                # OpenAI格式: choices[].delta.content
                                if 'choices' in parsed and isinstance(parsed['choices'], list):
                                    for choice in parsed['choices']:
                                        if isinstance(choice, dict):
                                            delta = choice.get('delta', {})
                                            if isinstance(delta, dict):
                                                content = delta.get('content', '')
                                                if content:
                                                    all_content.append(content)
                                                    content_found = True
                                    continue

                                # message.content格式
                                if 'message' in parsed:
                                    msg = parsed.get('message', {})
                                    if isinstance(msg, dict):
                                        content = msg.get('content', '')
                                        if content:
                                            all_content.append(content)
                                            content_found = True
                                    continue

                                # 直接content字段
                                if 'content' in parsed and isinstance(parsed['content'], str):
                                    all_content.append(parsed['content'])
                                    content_found = True

                            except json.JSONDecodeError as e:
                                dprint(f"    [解析] JSON解析失败: {e}")
                dprint(f"    [解析] SSE格式: 找到 {data_count} 个data块, 提取内容 {len(''.join(all_content))} 字符")

            # 格式2: 直接JSON
            if not content_found:
                try:
                    parsed = json.loads(body)
                    # 遍历查找内容
                    def extract_content(obj, depth=0):
                        if depth > 5:
                            return
                        if isinstance(obj, dict):
                            # 常见的内容字段
                            for key in ['content', 'text', 'answer', 'response', 'message']:
                                if key in obj and isinstance(obj[key], str) and len(obj[key]) > 50:
                                    all_content.append(obj[key])
                                    return
                            for v in obj.values():
                                extract_content(v, depth + 1)
                        elif isinstance(obj, list):
                            for item in obj:
                                extract_content(item, depth + 1)

                    extract_content(parsed)
                except json.JSONDecodeError:
                    pass

        result = ''.join(all_content)
        dprint(f"  [解析] 最终提取内容: {len(result)} 字符")
        return result if result else None


async def setup_network_interceptor(page):
    """
    设置网络拦截器（简化版）
    返回拦截器实例供后续使用
    """
    interceptor = NetworkInterceptor(page)
    await interceptor.start_intercept()
    return interceptor


# ==================== 剪贴板进程锁 ====================
class ClipboardLock:
    """
    文件锁机制，防止多个并发进程同时操作剪贴板

    问题背景：6个平台进程并发运行时，都使用 pyperclip 操作同一个系统剪贴板，
    导致进程A复制的内容被进程B覆盖，造成粘贴错误内容。

    解决方案：使用文件锁序列化剪贴板操作，确保同一时间只有一个进程能操作剪贴板。
    """
    _lock_file = None
    _lock_path = None  # 延迟初始化，兼容不同操作系统
    _use_fcntl = None  # 是否使用 fcntl（Unix）

    @classmethod
    def _get_lock_path(cls):
        """获取锁文件路径（兼容不同操作系统）"""
        if cls._lock_path is None:
            if platform.system() == 'Windows':
                # Windows 使用 TEMP 目录
                cls._lock_path = Path(os.environ.get('TEMP', '.')) / 'llmchat_clipboard.lock'
            else:
                # Unix/WSL 使用 /tmp
                cls._lock_path = Path("/tmp/llmchat_clipboard.lock")
        return cls._lock_path

    @classmethod
    def _acquire(cls, timeout=30):
        """获取剪贴板锁，最多等待timeout秒"""
        # 检测是否使用 fcntl（仅 Unix/WSL 支持）
        if cls._use_fcntl is None:
            try:
                import fcntl
                cls._use_fcntl = True
            except ImportError:
                cls._use_fcntl = False

        start_time = time.time()
        lock_path = cls._get_lock_path()

        while time.time() - start_time < timeout:
            try:
                if cls._use_fcntl:
                    # Unix/WSL: 使用 fcntl 文件锁
                    import fcntl
                    cls._lock_file = open(lock_path, 'w')
                    fcntl.flock(cls._lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    cls._lock_file.write(f"{os.getpid()}\n")
                    cls._lock_file.flush()
                    return True
                else:
                    # Windows: 使用 O_CREAT | O_EXCL 原子创建锁文件
                    # O_EXCL 保证如果文件已存在则 open 失败，消除 TOCTOU 竞争
                    fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                    cls._lock_file = open(fd, 'w')
                    cls._lock_file.write(f"{os.getpid()}\n")
                    cls._lock_file.flush()
                    return True
            except (IOError, OSError):
                # 锁被其他进程持有，等待重试
                if cls._lock_file:
                    cls._lock_file.close()
                    cls._lock_file = None
                # Cycle 29: stale 锁检测 — 如果锁文件存在且 >5 分钟，进程可能已崩溃
                try:
                    if lock_path.exists() and time.time() - lock_path.stat().st_mtime > 300:
                        iprint(f"[剪贴板锁] 锁文件 {lock_path} 已存在 >5min，判定为 stale，自动删除")
                        lock_path.unlink(missing_ok=True)
                        continue  # 不 sleep，立即重试
                except Exception:
                    pass
                time.sleep(0.1)
                continue

        # 超时，强制获取锁
        iprint(f"[剪贴板锁] 获取锁超时({timeout}s)，强制获取")
        try:
            cls._lock_file = open(lock_path, 'w')
            if cls._use_fcntl:
                import fcntl
                fcntl.flock(cls._lock_file.fileno(), fcntl.LOCK_EX)
            return True
        except Exception as e:
            iprint(f"[剪贴板锁] 强制获取失败: {e}")
            return False

    @classmethod
    def _release(cls):
        """释放剪贴板锁"""
        if cls._lock_file:
            try:
                if cls._use_fcntl:
                    import fcntl
                    fcntl.flock(cls._lock_file.fileno(), fcntl.LOCK_UN)
                cls._lock_file.close()
                # Windows: 删除锁文件
                if not cls._use_fcntl and cls._lock_path:
                    try:
                        cls._lock_path.unlink(missing_ok=True)
                    except:
                        pass
            except Exception:
                pass
            finally:
                cls._lock_file = None

    @classmethod
    def copy_with_lock(cls, text, timeout=30):
        """线程安全的剪贴板复制操作（含重试，缓解Windows跨进程OpenClipboard竞争）

        Cycle 32: 减少 _acquire 超时从30s→3s，max_retries从5→2。
        fill_input 场景下剪贴板竞争导致最坏等待150s，实际键盘回退更快。
        复制操作最多等 ~6s 即回退到键盘/dom方式。
        """
        max_retries = 2
        ACQUIRE_TIMEOUT = 3  # Cycle 32: 从30减至3秒
        for attempt in range(1, max_retries + 1):
            if cls._acquire(ACQUIRE_TIMEOUT):
                try:
                    pyperclip.copy(text)
                    return True
                except Exception as e:
                    iprint(f"[剪贴板锁] 复制失败 (attempt {attempt}/{max_retries}): {e}")
                finally:
                    cls._release()
            else:
                iprint(f"[剪贴板锁] 获取锁失败 (attempt {attempt}/{max_retries})")
            if attempt < max_retries:
                sleep_sec = 0.3 * attempt
                iprint(f"[剪贴板锁] 等待 {sleep_sec:.1f}s 后重试...")
                time.sleep(sleep_sec)
        return False

    @classmethod
    def paste_with_lock(cls, timeout=30):
        """线程安全的剪贴板读取操作"""
        if cls._acquire(timeout):
            try:
                return pyperclip.paste()
            except Exception as e:
                iprint(f"[剪贴板锁] 粘贴失败: {e}")
                return None
            finally:
                cls._release()
        return None

    @classmethod
    def atomic_copy_paste(cls, text, timeout=30):
        """
        原子化的复制-粘贴操作（复制后立即返回内容用于验证）

        用于确保复制和验证之间不会被其他进程打断
        """
        if cls._acquire(timeout):
            try:
                pyperclip.copy(text)
                # 立即读回验证
                content = pyperclip.paste()
                return True, content
            except Exception as e:
                iprint(f"[剪贴板锁] 原子操作失败: {e}")
                return False, None
            finally:
                cls._release()
        return False, None

    @classmethod
    def acquire(cls, timeout=60) -> bool:
        """显式获取剪贴板锁（用于跨 await 持续持锁）

        配合 release() 使用，锁定整个"清空→点击→等待→读取"流程，
        防止多个并发进程的复制操作交错写入剪贴板。

        Returns:
            True 如果成功获取锁
        """
        return cls._acquire(timeout)

    @classmethod
    def release(cls):
        """显式释放剪贴板锁"""
        cls._release()


def get_clipboard_content():
    """使用锁机制读取剪贴板"""
    return ClipboardLock.paste_with_lock()

def format_clipboard_content(content):
    """格式化剪贴板内容：删除多余空行，清理格式符"""
    
    if not content:
        iprint("[剪贴板] 无内容可保存")
        sys.stderr.write("[DEBUG] content为空，返回None\n")
        sys.stderr.flush()
        sys.stdout.write('\n')
        sys.stdout.flush()
        return None
    
    # 按行分割
    lines = content.splitlines()
    
    # 处理每一行：去除首尾空白，但保留行内空格
    processed_lines = []
    for line in lines:
        # 去除行首行尾的空白字符
        stripped = line.strip()
        # 如果去除后还有内容，保留原格式（只去除首尾空白）
        if stripped:
            # 移除行内的多余空格（可选，根据需求）
            # cleaned_line = re.sub(r'\s+', ' ', stripped)
            processed_lines.append(line.rstrip('\r'))  # 只去除行尾的回车
        # 空行跳过
    
    # 用单个换行符连接非空行
    formatted = '\n'.join(processed_lines)
    
    return formatted

# 修改 save_clipboard_to_file 函数，添加格式化处理
def save_clipboard_to_file(content, platform_name, input_preview):
    """
    保存剪贴板内容到文件（自动格式化）
    兼容 WSL 跨系统调用和本地函数调用
    """
    if not content:
        iprint("[剪贴板] 无内容可保存")
        sys.stdout.write('\n')
        sys.stdout.flush()
        return None
    
    iprint(f"[剪贴板] 准备保存内容，长度: {len(content)} 字符")
    
    # ===== 清理 Markdown 代码块标记 =====
    original_content = content
    # 移除开头的 ```json 或 ```
    content = re.sub(r'^```json\s*\n', '', content, flags=re.MULTILINE)
    content = re.sub(r'^```\s*\n', '', content, flags=re.MULTILINE)
    # 移除结尾的 ```
    content = re.sub(r'\n```\s*$', '', content, flags=re.MULTILINE)
    # 移除可能存在的多余空白行
    content = content.strip()
    
    if original_content != content:
        iprint(f"[剪贴板] 已移除 Markdown 标记")
    
    # 格式化内容（删除多余空行）
    formatted_content = format_clipboard_content(content)
    
    if formatted_content != content:
        iprint(f"[剪贴板] 格式化内容：\n"
            f"字符长度: {len(content)} => {len(formatted_content)} \n"
            f"内容:{formatted_content}")
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    
    # 生成文件名
    filename = f"{platform_name}_rsp__{timestamp}.txt"
    
    print(f"[DEBUG] 生成的文件名: {repr(filename)}", file=sys.stderr)
    filepath = os.path.join(LLMRSP_DIR, filename)
    
    try:
        # 确保目录存在
        os.makedirs(LLMRSP_DIR, exist_ok=True)        
        # ===== 使用二进制模式写入，确保精确 =====
        iprint(f"[剪贴板] 正在写入文件: {filepath}")
        # 将内容编码为字节
        content_bytes = formatted_content.encode('utf-8')
        # 使用二进制模式写入
        with open(filepath, 'wb') as f:
            f.write(content_bytes)
            f.flush()  # 强制刷新缓冲区
            os.fsync(f.fileno())  # 确保写入磁盘
        # 验证文件大小
        file_size = os.path.getsize(filepath)
        iprint(f"[剪贴板] 文件写入完成: 预期 {len(content_bytes)} 字节, 实际 {file_size} 字节")
        
        if file_size != len(content_bytes):
            iprint(f"[警告] 文件大小不匹配！可能写入不完整")
        
        # ===== 输出标记（兼容两种场景）=====
        result_token = f"\n###RESULT_PATH###:{filepath}\n"
        path_token = f"\n@@@PATH_START@@@{filepath}@@@PATH_END@@@\n"
        
        safe_output(result_token)
        safe_output(path_token)
        sys.stderr.flush()
        
        return filepath
        
    except Exception as e:
        iprint(f"[错误] 保存文件失败: {e}")
        return None
# ==================== 浏览器管理器（适配器）====================
# 使用外部模块 browser_automation.py 的适配器类

class BrowserManager(_ExternalBrowserManager):
    """浏览器管理器适配器"""
    def __init__(self):
        super().__init__(
            config=config,
            chrome_path=config.get_chrome_path() if hasattr(config, 'get_chrome_path') else None,
            debug_dir=str(BROWSER_DEBUG_DIR),
            headless=config.should_use_headless if hasattr(config, 'should_use_headless') else False,
            screenshot_on_error=config.screenshot_on_error if hasattr(config, 'screenshot_on_error') else True,
            state_file=str(BROWSER_STATE_FILE)
        )
        # _load_from_config 会用 config 默认值覆盖传入的 state_file/debug_dir，
        # 这里强制恢复为环境变量指定的值（LLMCHAT_STATE_FILE / LLMCHAT_DATA_DIR）
        self.state_file = str(BROWSER_STATE_FILE)
        self.debug_dir = str(BROWSER_DEBUG_DIR)

    # 方法别名 - 兼容旧接口
    async def connect_to_existing_browser(self):
        """兼容旧接口"""
        return await self.connect_to_existing()

    async def launch_new_browser(self, url=None):
        """兼容旧接口"""
        return await self.launch_new(url)

class HistoryManager(_ExternalHistoryManager):
    """历史记录管理器适配器"""
    def __init__(self, name, platform=None):
        super().__init__(name=name, platform=platform, config=config, base_dir=str(config.project_root) if hasattr(config, 'project_root') else None)

class BaseElementFinder(_ExternalBaseElementFinder):
    """元素查找器适配器"""
    def __init__(self, page, platform_name, element_name, history_manager):
        super().__init__(page, platform_name, element_name, history_manager)

highlight_element_with_index = _highlight_element_with_index
clear_all_highlights = _clear_all_highlights
print_element_info = _print_element_info
get_element_info = _get_element_info
get_selector_for_element = _get_selector_for_element
analyze_page = _analyze_page

# ==================== 基础Handler类 ====================

class BaseHandler:
    """基础处理器，包含通用方法"""
    
    def __init__(self, page, platform_name):
        self.page = page
        self.platform_name = platform_name

    async def check_login_status(self):
        """通用登录状态检查 - 仅通过登录按钮是否存在判断"""
        iprint(f"\n[{self.platform_name}] 检查登录状态...")
            
        # 获取视口大小，用于定位侧边栏区域
        viewport = self.page.viewport_size
        if not viewport:
            viewport = {'width': 1280, 'height': 720}
        
        # 通用登录按钮选择器
        login_selectors = [
            # 通用按钮选择器
            'button:has-text("登录")',
            'button:has-text("注册")',
            'button:has-text("Log in")',
            'button:has-text("Sign in")',
            'button:has-text("Register")',
            '.login-btn',
            '[class*="login"] button',
            '[class*="Login"] button',
            'a:has-text("登录")',
            'a:has-text("Log in")',
            'a:has-text("Sign in")',
            '[class*="login"] a',
            
            # 针对Kimi的侧边栏登录按钮
            '[class*="sidebar"] button:has-text("登录")',
            '[class*="Sidebar"] button:has-text("登录")',
            '[class*="menu"] button:has-text("登录")',
            '[class*="Menu"] button:has-text("登录")',
            'aside button:has-text("登录")',
            'nav button:has-text("登录")',
            
            # 针对Kimi的特定类名（根据实际情况可能需要调整）
            '.sidebar-footer button',
            '.menu-footer button',
            '[class*="user"] button:has-text("登录")',
            '[class*="User"] button:has-text("登录")',
            
            # 通用的侧边栏底部查找
            'aside:last-child button:last-child:has-text("登录")',
            'nav:last-child button:last-child:has-text("登录")',
            '[class*="sidebar"]:last-child button:last-child:has-text("登录")',
            '[class*="Sidebar"]:last-child button:last-child:has-text("登录")'
        ]
        
        # 如果是Kimi平台，增加特定的搜索区域
        if self.platform_name == "Kimi":
            # 专门针对Kimi左侧边栏的查找策略
            kimi_specific_selectors = [
                # 左侧边栏区域
                '[class*="sidebar"]',
                '[class*="Sidebar"]',
                'aside',
                'nav',
                '[class*="menu"]',
                '[class*="Menu"]'
            ]
            
            # 在左侧边栏区域查找登录按钮
            for area_selector in kimi_specific_selectors:
                try:
                    # 查找侧边栏元素
                    sidebars = await self.page.locator(area_selector).all()
                    for sidebar in sidebars:
                        if not await sidebar.is_visible(timeout=100):
                            continue
                        
                        # 在侧边栏内查找登录按钮
                        for btn_selector in ['button:has-text("登录")', 'a:has-text("登录")', '[class*="login"]']:
                            buttons = await sidebar.locator(btn_selector).all()
                            for btn in buttons:
                                if await btn.is_visible(timeout=500):
                                    iprint(f"  [发现] 在左侧边栏找到登录按钮: {area_selector} -> {btn_selector}")
                                    return False
                except:
                    continue
        
        # 检查是否存在登录按钮
        for selector in login_selectors:
            try:
                elements = await self.page.locator(selector).all()
                for elem in elements:
                    if await elem.is_visible(timeout=500):
                        # 获取元素位置信息，用于调试
                        if DEBUG:
                            box = await elem.bounding_box()
                            if box:
                                dprint(f"    [调试] 检测到登录按钮: {selector} 位置: ({box['x']:.0f}, {box['y']:.0f})")
                        return False  # 有登录按钮，说明未登录
            except Exception as e:
                if DEBUG:
                    dprint(f"    [调试] 选择器 {selector} 检查失败: {e}")
                continue
        
        # 最后的尝试：查找任何包含"登录"文字的可见元素
        try:
            # 使用更通用的方式查找包含"登录"文字的可见元素
            login_text_elements = await self.page.locator('text="登录"').all()
            for elem in login_text_elements:
                if await elem.is_visible(timeout=100):
                    # 检查是否是按钮或可点击元素
                    tag_name = await elem.evaluate('el => el.tagName.toLowerCase()')
                    role = await elem.get_attribute('role') or ''
                    
                    if tag_name in ['button', 'a'] or 'button' in role:
                        if DEBUG:
                            box = await elem.bounding_box()
                            if box:
                                dprint(f"    [调试] 检测到包含登录文字的按钮: {tag_name} 位置: ({box['x']:.0f}, {box['y']:.0f})")
                        return False
        except:
            pass
        
        # 没有找到登录按钮，认为已登录
        iprint("  [OK] 未检测到登录按钮，认为已登录")
        return True

    async def wait_for_login(self, timeout=300):
        """通用等待用户手动登录"""

        # 尝试点击登录按钮，打开登录弹窗/页面
        await self._click_login_button_if_present()

        # 根据平台定制提示信息
        login_prompts = {
            "DeepSeek": "   1. 微信扫码登录\n   2. 或使用账号密码登录",
            "豆包": "   1. 手机号登录\n   2. 或使用账号密码登录",
            "Kimi": "   1. 微信扫码登录\n   2. 或使用手机号登录",
            "千问": "   1. 阿里账号登录\n   2. 或使用手机号登录"
        }
        
        prompt = login_prompts.get(self.platform_name, "   请完成登录")
        
        iprint("\n" + "="*60)
        iprint(f"[WARN]  请在浏览器中完成{self.platform_name}登录")
        iprint(prompt)
        iprint("="*60)
        
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            await asyncio.sleep(2)
            
            # 检查登录按钮是否消失（说明登录成功）
            if await self.check_login_status():
                elapsed = time.time() - start_time
                iprint(f"  [OK] 登录成功！ (耗时: {elapsed:.1f}秒)")
                return True
            
            # 每10秒输出一次等待信息
            elapsed = time.time() - start_time
            if int(elapsed) % 10 == 0:
                iprint(f"  [等待登录] 已等待 {elapsed:.1f}秒...")
        
        iprint(f"  [WARN] 登录超时 ({timeout}秒)")
        return False
    
    async def get_input_value(self, input_element):
        """获取输入框的值"""
        try:
            tag_name = await input_element.evaluate('el => el.tagName.toLowerCase()')
            is_content_editable = await input_element.evaluate('el => el.isContentEditable')
            
            if tag_name in ['input', 'textarea']:
                return await input_element.input_value()
            elif is_content_editable or tag_name == 'div':
                return await input_element.evaluate('el => el.textContent')
            return None
        except Exception as e:
            dprint(f"    获取输入值失败: {e}")
            return None
    
    async def fill_input(self, input_element, text):
        """填写输入框 - 优化版：使用JavaScript快速填充

        同时保存当前 prompt 用于后续排除用户消息容器（防止并发剪贴板冲突）
        """
        # 保存当前 prompt，用于后续排除用户消息容器
        self._current_prompt = text

        try:
            tag_name = await input_element.evaluate('el => el.tagName.toLowerCase()')
            is_content_editable = await input_element.evaluate('el => el.isContentEditable')

            if tag_name in ['input', 'textarea']:
                # 标准输入框：直接fill
                # Cycle 34: 添加timeout→5s，避免Playwright默认30s冻结。
                # 当 input_element 引用 stale 时，fill() 默认等30s才抛异常，
                # 超时后回退到 type() 逐字符（不依赖 Playwright 的 actionability check）
                try:
                    await input_element.fill(text, timeout=5000)
                except Exception:
                    dprint("  [fill_input] fill超时(5s)，回退到逐字输入")
                    try:
                        await input_element.click(timeout=2000)
                    except Exception:
                        pass
                    # Cycle 36: 添加 timeout=10000 — Playwright type() 默认等 30s actionability，
                    # 当 input_element detached 时长时间阻塞；10s 后回退到页面级 keyboard.type
                    try:
                        await input_element.type(text, delay=0, timeout=10000)
                    except Exception:
                        dprint("  [fill_input] 元素级 type 超时，使用页面级键盘输入")
                        await self.page.keyboard.type(text, delay=0)
            elif is_content_editable or tag_name == 'div':
                # ContentEditable DIV
                # 注意：fill() 不触发 React 合成事件，Mac 上会导致发送按钮不激活
                # 方法1（O(1)最快）：execCommand('selectAll') + execCommand('insertText')
                # insertText 会触发正确的 DOM input 事件，React 合成事件系统能捕获
                try:
                    await input_element.click()
                    await input_element.evaluate(
                        '(el, t) => { el.focus(); document.execCommand("selectAll", false, null); document.execCommand("insertText", false, t); }',
                        text
                    )
                    current = await input_element.evaluate('el => el.textContent')
                    if current and len(current.strip()) > 0:
                        return True
                except Exception:
                    pass

                # 方法2：fill() + 派发 InputEvent（比 Event 更接近真实输入，React 更可能响应）
                # Cycle 35: 添加 timeout=5000，与 textarea 分支的 Cycle 34 修复一致
                try:
                    await input_element.fill(text, timeout=5000)
                    await input_element.evaluate("""(el, t) => {
                        el.dispatchEvent(new InputEvent('input', {bubbles: true, cancelable: true, inputType: 'insertText', data: t}));
                        el.dispatchEvent(new Event('change', {bubbles: true}));
                    }""", text)
                    current = await input_element.evaluate('el => el.textContent')
                    if current and len(current.strip()) > 0:
                        return True
                except Exception:
                    pass

                # 方法3 fallback：type() 逐字符（最慢但最兼容，仅作保底）
                # Cycle 36: 添加 timeout=10000 — Playwright type() 默认等 30s actionability，
                # 当 input_element 在 React 重渲染中 detached 时长时间阻塞；10s 后抛异常回退到
                # 页面级 keyboard.type，不依赖特定元素引用
                dprint("  [fill_input] 前两种方法失败，使用逐字输入")
                await input_element.click(timeout=3000)
                await input_element.evaluate('el => el.textContent = ""')
                try:
                    await input_element.type(text, delay=0, timeout=10000)
                except Exception:
                    dprint("  [fill_input] 元素级 type 超时，使用页面级键盘输入")
                    await self.page.keyboard.type(text, delay=0)
            else:
                # 其他类型：直接type，无延迟
                await input_element.type(text, delay=0)

            return True
        except Exception as e:
            dprint(f"    填写失败: {e}")
            return False
    
    async def _click_login_button_if_present(self):
        """如果页面有登录按钮，点击它以打开登录弹窗/页面"""
        login_selectors = [
            'button:has-text("登录")',
            'a:has-text("登录")',
            '[class*="login"] button',
            '[class*="Login"] button',
        ]
        for selector in login_selectors:
            try:
                btn = self.page.locator(selector).first
                if await btn.is_visible(timeout=1000):
                    iprint(f"  [点击] 发现登录按钮，自动点击: {selector}")
                    await btn.click()
                    await asyncio.sleep(1)
                    return
            except Exception:
                continue

    async def focus_input_box(self, input_element):
        """让输入框聚焦"""
        if not input_element:
            return
        
        iprint(f"\n[{self.platform_name}] 聚焦输入框...")
        try:
            await input_element.scroll_into_view_if_needed()
            await input_element.click()
            await input_element.focus()
            iprint("  [OK] 输入框已聚焦")
        except Exception as e:
            iprint(f"  [ERR] 聚焦失败: {e}")

# ==================== 复制按钮查找器（通用）====================

class CopyButtonFinder:
    """复制按钮查找器，支持逐个验证和用户交互"""
    
    def __init__(self, page, platform_name):
        self.page = page
        self.platform_name = platform_name
        self.history = HistoryManager("copy_button", platform_name)
        self.finder = BaseElementFinder(page, platform_name, "复制按钮", self.history)
        self._tasks = []  # 添加任务跟踪列表
        self._closed = False  # 关闭标志
        
    async def cleanup(self):
        """清理所有任务"""
        self._closed = True
        for task in self._tasks:
            if not task.done():
                task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
    
    async def find_all_buttons(self):
        """查找页面上所有可能的按钮元素"""
        buttons = []

        # 查找所有可见的按钮元素
        button_selectors = [
            # 标准按钮
            'button',
            'input[type="button"]',
            'input[type="submit"]',
            '[role="button"]',
            '[class*="btn"]',
            '[class*="button"]',
            # DeepSeek 复制按钮（根据配置）
            'div.d8ed1726',
            # 通用可点击元素
            '[onclick]',
            'div[role="button"]',
            'span[role="button"]',
            'a[role="button"]',
            # 带有复制相关类名的元素
            '[class*="copy"]',
            '[class*="clipboard"]',
        ]

        for selector in button_selectors:
            try:
                elements = await self.page.locator(selector).all()
                for elem in elements:
                    try:
                        if await elem.is_visible(timeout=100):
                            # 避免重复添加
                            if elem not in buttons:
                                buttons.append(elem)
                    except:
                        continue
            except:
                continue

        print(f"  [find_all_buttons] 找到 {len(buttons)} 个按钮元素")
        return buttons

    async def get_button_info(self, button):
        """获取按钮的详细信息（确保返回的字典不包含None）"""
        try:
            if not button:
                return {'tag': '', 'id': '', 'class': '', 'type': '', 'title': '', 'aria_label': '', 'text': '', 'value': '', 
                       'rect': {'top': 0, 'left': 0, 'width': 0, 'height': 0}}
            
            try:
                info = await button.evaluate("""el => {
                    const rect = el.getBoundingClientRect();
                    return {
                        tag: el.tagName || '',
                        id: el.id || '',
                        class: el.className || '',
                        type: el.getAttribute('type') || '',
                        title: el.getAttribute('title') || '',
                        aria_label: el.getAttribute('aria-label') || '',
                        text: (el.textContent || '').trim() || '',
                        value: el.value || '',
                        rect: {
                            top: rect.top || 0,
                            left: rect.left || 0,
                            width: rect.width || 0,
                            height: rect.height || 0
                        }
                    };
                }""")
                return info
            except:
                return {'tag': '', 'id': '', 'class': '', 'type': '', 'title': '', 'aria_label': '', 'text': '', 'value': '', 
                       'rect': {'top': 0, 'left': 0, 'width': 0, 'height': 0}}
        except:
            return {'tag': '', 'id': '', 'class': '', 'type': '', 'title': '', 'aria_label': '', 'text': '', 'value': '',
                   'rect': {'top': 0, 'left': 0, 'width': 0, 'height': 0}}

    async def quick_check_copy_button(self, button_info):
        """
        快速检查按钮是否可能是复制按钮（无需悬浮）
        通过属性直接判断，节省悬浮等待时间
        """
        if not button_info:
            return False

        # 检查按钮属性中的复制关键词
        check_attrs = [
            button_info.get('title', ''),
            button_info.get('aria_label', ''),
            button_info.get('text', ''),
            button_info.get('class', '')
        ]

        all_text = ' '.join([str(a) for a in check_attrs if a]).lower()
        copy_keywords = ['复制', 'copy', '拷贝', '📋', '📄', '⎘']

        for keyword in copy_keywords:
            if keyword in all_text:
                return True
        return False

    async def hover_and_check_tooltip(self, button, duration=1):
        """鼠标悬浮并检查提示（确保返回的字典不包含None）"""
        try:
            # 新增：检查按钮是否有效
            if not button:
                return {'before': {'title': '', 'aria': ''}, 'after': {'title': '', 'aria': ''}, 'tooltip': ''}
            
            # 获取悬浮前的提示属性
            try:
                before_title = await button.get_attribute('title') or ''
                before_aria = await button.get_attribute('aria-label') or ''
            except:
                before_title, before_aria = '', ''
            
            # 执行鼠标悬浮
            try:
                await button.hover()
                await asyncio.sleep(duration)
            except Exception as e:
                dprint(f"    悬浮操作失败: {e}")
                return {'before': {'title': before_title, 'aria': before_aria}, 
                       'after': {'title': '', 'aria': ''}, 
                       'tooltip': ''}
            
            # 获取悬浮后的提示属性
            try:
                after_title = await button.get_attribute('title') or ''
                after_aria = await button.get_attribute('aria-label') or ''
            except:
                after_title, after_aria = '', ''
            
            # 尝试获取可能出现的悬浮层元素
            try:
                tooltip = await self.page.evaluate("""() => {
                    const tooltips = document.querySelectorAll('[role="tooltip"], .tooltip, [class*="tooltip"]');
                    for (const t of tooltips) {
                        if (t.offsetParent !== null) {
                            return t.textContent || '';
                        }
                    }
                    return '';
                }""") or ''
            except:
                tooltip = ''
            
            return {
                'before': {'title': before_title, 'aria': before_aria},
                'after': {'title': after_title, 'aria': after_aria},
                'tooltip': tooltip
            }
        except Exception as e:
            dprint(f"    悬浮检查失败: {e}")
            return {'before': {'title': '', 'aria': ''}, 'after': {'title': '', 'aria': ''}, 'tooltip': ''}
 
    async def is_copy_button(self, button_info, hover_info):
        """判断是否为复制按钮（彻底修复NoneType错误）"""
        try:
            # 检查所有可能的提示文本
            check_texts = []
            
            if button_info and isinstance(button_info, dict):
                title = button_info.get('title')
                check_texts.append(str(title) if title is not None else '')
                
                aria = button_info.get('aria_label')
                check_texts.append(str(aria) if aria is not None else '')
                
                text = button_info.get('text')
                check_texts.append(str(text) if text is not None else '')
            
            if hover_info and isinstance(hover_info, dict):
                after = hover_info.get('after', {})
                if isinstance(after, dict):
                    after_title = after.get('title')
                    check_texts.append(str(after_title) if after_title is not None else '')
                    after_aria = after.get('aria')
                    check_texts.append(str(after_aria) if after_aria is not None else '')
                
                tooltip = hover_info.get('tooltip')
                check_texts.append(str(tooltip) if tooltip is not None else '')
            
            valid_texts = [text for text in check_texts if text and isinstance(text, str) and text.strip()]
            
            if not valid_texts:
                return False
            
            all_text = ' '.join(valid_texts).lower()
            copy_keywords = ['复制', 'copy', '拷贝', '📋', '📄', '⎘']
            
            for keyword in copy_keywords:
                if keyword in all_text:
                    return True
            
            return False
        except:
            return False
 
    async def scroll_to_bottom(self):
        """滚动页面到底部，确保最新内容可见（激进版本）"""
        iprint("  执行滚动操作，将页面滚动到底部...")
        try:
            # 方法1: 多次滚动主窗口
            for i in range(3):
                await self.page.evaluate("""
                    () => {
                        window.scrollTo(0, document.body.scrollHeight);
                    }
                """)
                await asyncio.sleep(0.3)

            # 方法2: 查找并滚动可能的聊天容器（多次）
            for i in range(3):
                await self.page.evaluate("""
                    () => {
                        const chatContainers = document.querySelectorAll(
                            '[class*="chat"], [class*="message"], [class*="conversation"], ' +
                            '[class*="scroll"], [class*="content"], [class*="thread"], ' +
                            '.rc-scroll, .ant-scroll, .semi-scroll, main, article'
                        );
                        chatContainers.forEach(container => {
                            if (container.scrollHeight > container.clientHeight) {
                                container.scrollTop = container.scrollHeight;
                            }
                        });
                    }
                """)
                await asyncio.sleep(0.3)

            # 方法3: 模拟键盘操作（End键多次）
            for i in range(3):
                await self.page.keyboard.press('End')
                await asyncio.sleep(0.2)

            # 方法4: 最后确认滚动
            await self.page.evaluate("window.scrollTo(0, Number.MAX_SAFE_INTEGER)")

            # 等待页面稳定
            await asyncio.sleep(1.0)
            iprint("  [OK] 滚动完成")
            return True
        except Exception as e:
            dprint(f"  滚动失败: {e}")
            return False

           
    #验证函数 - 注意不要捕获外部变量
    async def validate_copy_button(self, elem):
        """验证函数，添加关闭检查"""
        if self._closed:
            raise asyncio.CancelledError()
        
        try:
            # 检查页面是否还在
            try:
                await self.page.evaluate('1')
            except:
                raise asyncio.CancelledError()
            
            button_info = await self.get_button_info(elem)
            hover_info = await self.hover_and_check_tooltip(elem, duration=1)
            is_copy = await self.is_copy_button(button_info, hover_info)
            return (is_copy, {})
        except Exception as e:
            if self._closed or isinstance(e, asyncio.CancelledError):
                raise asyncio.CancelledError()
            return (False, {})

    # 修改 CopyButtonFinder 类的 find_copy_buttons_interactive 方法
    async def find_copy_buttons_interactive(self, input_element=None, min_y: float = None):
        """
        交互式查找复制按钮

        Args:
            input_element: 输入框元素
            min_y: 用户消息回显的Y坐标，复制按钮必须在此之下（防止匹配历史响应）

        位置逻辑：
        - 目标按钮在流式响应区域的底部（左下角）
        - 在prompt输入框的上方（左上角）
        - 所以应该找：在输入框上方、且Y坐标最大的按钮
        """
        iprint(f"\n[{self.platform_name}] 开始查找复制按钮...")
        if min_y:
            iprint(f"  [限制] 只查找 Y > {min_y:.0f} 的按钮（防止匹配历史响应）")

        # 先滚动页面到底部，确保最新的回复和复制按钮可见
        await self.scroll_to_bottom()

        # 获取输入框位置（作为参考基准）
        input_box_y = None
        if input_element:
            try:
                input_box = await input_element.bounding_box()
                if input_box:
                    input_box_y = input_box['y']
                    iprint(f"  输入框位置: Y={input_box_y:.0f}")
            except:
                pass

        # 获取所有按钮
        all_buttons = await self.find_all_buttons()

        if not all_buttons:
            iprint("  [信息] 页面上没有找到任何按钮")
            return None

        iprint(f"  找到 {len(all_buttons)} 个按钮")

        # 收集所有按钮的位置信息
        buttons_with_position = []
        for btn in all_buttons:
            btn_box = await btn.bounding_box()
            if btn_box:
                buttons_with_position.append({
                    'button': btn,
                    'y': btn_box['y'] + btn_box['height'] / 2,
                    'x': btn_box['x'] + btn_box['width'] / 2
                })

        # 核心逻辑：筛选输入框上方的按钮
        if input_box_y is not None:
            # 只保留在输入框上方的按钮（y < input_box_y）
            buttons_above_input = [b for b in buttons_with_position if b['y'] < input_box_y]
            # 关键：如果有 min_y，进一步过滤（防止匹配历史响应）
            if min_y is not None:
                buttons_above_input = [b for b in buttons_above_input if b['y'] > min_y]
                iprint(f"  过滤后（Y > {min_y:.0f}）: {len(buttons_above_input)} 个按钮")
            if buttons_above_input:
                # 按 Y 降序（最靠下=最新消息），同 Y 按 X 升序（从左到右，第一个是复制按钮）
                buttons_above_input.sort(key=lambda x: (-x['y'], x['x']))
                target_buttons = [item['button'] for item in buttons_above_input]
                iprint(f"  找到 {len(target_buttons)} 个在输入框上方的按钮")
                # 显示候选按钮位置
                for i, item in enumerate(buttons_above_input[:3]):
                    iprint(f"    候选按钮 {i+1}: Y={item['y']:.0f}, X={item['x']:.0f}")
            else:
                iprint("  [警告] 未找到输入框上方的按钮，检查所有按钮")
                buttons_with_position.sort(key=lambda x: (-x['y'], x['x']))
                target_buttons = [item['button'] for item in buttons_with_position]
        else:
            # 没有输入框参考，使用原来的逻辑
            buttons_with_position.sort(key=lambda x: (-x['y'], x['x']))
            target_buttons = [item['button'] for item in buttons_with_position]
            iprint(f"  无输入框参考，按Y坐标排序（从下到上），共 {len(target_buttons)} 个按钮")

        # 最多只遍历5个按钮
        max_buttons = min(5, len(target_buttons))
        iprint(f"  将检查 {max_buttons} 个候选按钮...")

        # 逐个验证按钮
        copy_buttons = []
        for i in range(max_buttons):
            button = target_buttons[i]
            dprint(f"\n  [按钮 {i+1}/{max_buttons}]")

            if DEBUG:
                await highlight_element_with_index(self.page, button, i+1, 'orange', duration=1)

            # 获取按钮信息
            button_info = await self.get_button_info(button)
            if button_info:
                dprint(f"    位置: ({button_info['rect']['left']:.0f}, {button_info['rect']['top']:.0f})")
                if button_info['text']:
                    dprint(f"    文本: {button_info['text'][:50]}")
                if button_info['title']:
                    dprint(f"    title: {button_info['title']}")
                if button_info['aria_label']:
                    dprint(f"    aria-label: {button_info['aria_label']}")

            # ===== 优化: 快速检查（无需悬浮）=====
            is_copy_quick = await self.quick_check_copy_button(button_info)
            if is_copy_quick:
                iprint(f"    [⚡快速检测] 属性匹配复制按钮!")
                return button

            # 确保按钮可见
            try:
                await button.scroll_into_view_if_needed()
                await asyncio.sleep(0.3)  # 减少等待时间
            except:
                pass

            # 鼠标悬浮查看提示（优化: duration=1秒）
            dprint("    执行鼠标悬浮查看提示...")
            hover_info = await self.hover_and_check_tooltip(button, duration=1)

            if hover_info and hover_info.get('tooltip'):
                dprint(f"    悬浮提示: {hover_info['tooltip']}")

            # 判断是否为复制按钮
            is_copy = await self.is_copy_button(button_info, hover_info)

            if is_copy:
                iprint(f"    [OK] 检测到复制按钮!")
                copy_buttons.append(button)
                return button
            else:
                iprint(f"    [X] 不是复制按钮")

        if copy_buttons:
            iprint(f"\n  共找到 {len(copy_buttons)} 个复制按钮")
            return copy_buttons[0]
        else:
            iprint(f"\n  [警告] 在 {max_buttons} 个候选按钮中未找到复制按钮")
            iprint("  [提示] 请手动检查页面，目标复制按钮应在响应区域左下角")
            return None

# ==================== DeepSeek Handler（最终优化版：快速定位 + 简化上传检测）====================

class DeepSeekHandler(BaseHandler):
    """DeepSeek聊天平台处理器 - 最终优化版：快速定位 + 简化上传检测"""

    def __init__(self, page):
        super().__init__(page, "DeepSeek")
        self.copy_finder = CopyButtonFinder(page, "DeepSeek")
        self.uploaded_file_path = None
        # 添加上传图标历史管理器
        self.upload_history = HistoryManager("upload_icon", "DeepSeek")
        self.upload_finder = BaseElementFinder(page, "DeepSeek", "上传图标", self.upload_history)
        self.history_file = self.upload_history.history_file if self.upload_history else None

        # ===== 新增：缓存 =====
        self.upload_features = self.upload_history.extract_stable_features()
        self.last_success_coord = None
        self._cached_upload_element = None  # 缓存元素句柄
        self._pending_file_chooser = None   # 待处理的文件选择器

        # ===== 防弹窗：设置全局文件选择器监听器 =====
        self._global_file_chooser = None
        self.page.on("filechooser", self._on_filechooser)
        iprint("[防弹窗] 已设置全局文件选择器监听器")

    async def check_login_status(self):
        """DeepSeek专用登录状态检查 - 检测聊天输入框而非登录按钮"""
        iprint(f"\n[{self.platform_name}] 检查登录状态...")

        # DeepSeek 已登录的标志：存在聊天输入框
        # 输入框选择器（多种可能）
        input_selectors = [
            'textarea[placeholder*="消息"]',
            'textarea[placeholder*="问"]',
            'textarea[placeholder*="输入"]',
            'div[contenteditable="true"]',
            'textarea.ds-textarea',
            '.ds-chat-input textarea',
            '#chat-input',
        ]

        for selector in input_selectors:
            try:
                elem = self.page.locator(selector).first
                if await elem.is_visible(timeout=1000):
                    iprint("  [OK] 检测到聊天输入框，已登录")
                    return True
            except:
                continue

        # 备用：检查是否有侧边栏对话列表（已登录用户才有）
        sidebar_selectors = [
            '.ds-sidebar',
            '[class*="sidebar"]',
            'aside',
        ]
        for selector in sidebar_selectors:
            try:
                elems = await self.page.locator(selector).all()
                for elem in elems:
                    if await elem.is_visible(timeout=500):
                        # 检查是否包含对话列表项
                        has_chat_item = await elem.locator('[class*="chat"], [class*="conversation"], [class*="session"]').count() > 0
                        if has_chat_item:
                            iprint("  [OK] 检测到对话列表，已登录")
                            return True
            except:
                continue

        # 最后检查是否有明确的"登录"按钮（排除"退出登录"等干扰）
        try:
            # 精确匹配登录按钮，排除"退出登录"
            login_btn = self.page.locator('button:has-text("登录"):not(:has-text("退出"))').first
            if await login_btn.is_visible(timeout=500):
                iprint("  [发现] 检测到登录按钮，未登录")
                return False
        except:
            pass

        # 默认认为已登录
        iprint("  [OK] 未检测到登录按钮，认为已登录")
        return True

    def _on_filechooser(self, file_chooser):
        """全局文件选择器回调 - 防止 Windows 原生弹窗"""
        self._global_file_chooser = file_chooser
        iprint(f"[防弹窗] 捕获到文件选择器！")

    # 在 DeepSeekHandler 类中添加历史坐标加载方法
    def _load_history_coords(self):
        """加载历史成功坐标记录"""
        try:
            if os.path.exists(self.history_file):
                with open(self.history_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    # 只保留最近5次记录
                    if len(data) > 5:
                        data = data[-5:]
                    iprint(f"[历史] 加载 {len(data)} 条上传图标坐标记录")
                    return data
        except Exception as e:
            iprint(f"[历史] 加载失败: {e}")
        return []

    # 在 DeepSeekHandler 类中添加历史坐标保存方法
    def _save_history_coords(self, x, y):
        """保存成功坐标到历史记录"""
        try:
            # 加载现有记录
            history = self._load_history_coords()
            
            # 添加新记录（包含时间戳）
            history.append({
                'x': x,
                'y': y,
                'timestamp': time.time(),
                'date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            })
            
            # 只保留最近5条
            if len(history) > 5:
                history = history[-5:]
            
            # 保存到文件
            with open(self.history_file, 'w', encoding='utf-8') as f:
                json.dump(history, f, indent=2, ensure_ascii=False)
            
            iprint(f"[历史] 已记录成功坐标 ({x:.0f}, {y:.0f})")
        except Exception as e:
            iprint(f"[历史] 保存失败: {e}")

    # ===== 将验证函数定义为类的方法 =====    

    async def validate_upload(self, elem):
        """增强版上传图标验证函数 - 返回完整metadata"""
        try:
            box = await elem.bounding_box()
            if not box or box['width'] < 10 or box['height'] < 10:
                return (False, {})
            
            # 获取元素完整信息
            classes = await elem.get_attribute('class') or ''
            aria = await elem.get_attribute('aria-label') or ''
            title = await elem.get_attribute('title') or ''
            
            # 获取内部HTML
            inner_html = await elem.evaluate('el => el.innerHTML') or ''
            outer_html = await elem.evaluate('el => el.outerHTML') or ''
            
            # 检查tag和role
            tag_name = await elem.evaluate('el => el.tagName.toLowerCase()') or ''
            role = await elem.get_attribute('role') or ''
            
            # 检查是否有SVG
            has_svg = 'svg' in inner_html or 'svg' in outer_html
            
            # 鼠标悬浮获取tooltip
            tooltip = ''
            try:
                await elem.hover()
                await asyncio.sleep(0.3)
                tooltip = await self.page.evaluate("""() => {
                    const tips = document.querySelectorAll('[role="tooltip"], .tooltip');
                    for (const t of tips) {
                        if (t.offsetParent !== null) return t.textContent || '';
                    }
                    return '';
                }""")
            except:
                pass
            
            # 检查是否是上传图标
            all_text = (classes + ' ' + aria + ' ' + title + ' ' + inner_html + ' ' + outer_html).lower()
            upload_keywords = ['upload', '上传', 'attachment', '附件', '回形针', 'paperclip']

            is_upload = any(keyword in all_text for keyword in upload_keywords)

            # DeepSeek 特征：ds-icon-button class + SVG + 小尺寸按钮（与 validate_upload_fast 一致）
            if not is_upload and 'ds-icon-button' in classes and has_svg:
                if box and 20 <= box['width'] <= 50 and 20 <= box['height'] <= 50:
                    is_upload = True
            
            # 构建完整的metadata
            metadata = {
                'tooltip': tooltip,
                'classes': classes,
                'aria': aria,
                'title': title,
                'box': {
                    'x': box['x'],
                    'y': box['y'],
                    'width': box['width'],
                    'height': box['height']
                },
                'tag': tag_name,
                'role': role,
                'has_svg': has_svg,
                'match_type': 'keyword' if is_upload else 'unknown'
            }
            
            # 调试输出
            if DEBUG:
                dprint(f"    验证详情:")
                dprint(f"      tag: {tag_name}")
                dprint(f"      class: {classes[:50]}")
                dprint(f"      has_svg: {has_svg}")
                dprint(f"      tooltip: {tooltip[:50] if tooltip else '无'}")
                dprint(f"      is_upload: {is_upload}")
            
            return (is_upload, metadata)
            
        except Exception as e:
            dprint(f"    验证异常: {e}")
            return (False, {})

    async def validate_upload_fast(self, elem):
        """超快速验证函数 - 只检查最核心的特征"""
        try:
            # 1. 快速检查：是否可见
            is_visible = await elem.is_visible(timeout=100)
            if not is_visible:
                return (False, {})
            
            # 2. 快速检查：类名是否包含 ds-icon-button
            classes = await elem.get_attribute('class') or ''
            if 'ds-icon-button' not in classes:
                return (False, {})
            
            # 3. 快速检查：尺寸大约34x34
            box = await elem.bounding_box()
            if not box:
                return (False, {})
            
            if abs(box['width'] - 34) > 10 or abs(box['height'] - 34) > 10:
                return (False, {})
            
            return (True, {'method': 'ultra_fast'})
            
        except Exception as e:
            return (False, {})

    async def find_upload_icon_optimized(self):
        """极速版上传图标查找 - 最终优化版"""
        iprint(f"\n[{self.platform_name}] 快速定位上传图标...")
        
        start_time = time.time()
        
        # ===== 阶段0：使用缓存的元素（最快）=====
        if hasattr(self, '_cached_upload_element') and self._cached_upload_element:
            try:
                # 检查元素是否还在
                is_visible = await self._cached_upload_element.is_visible(timeout=100)
                if is_visible:
                    iprint(f"  [⚡阶段0] 使用缓存的元素")
                    await self._cached_upload_element.hover()
                    await asyncio.sleep(0.1)
                    
                    async with self.page.expect_file_chooser(timeout=2000) as fc_info:
                        await self._cached_upload_element.click()
                    
                    self._pending_file_chooser = await fc_info.value
                    elapsed = (time.time() - start_time) * 1000
                    iprint(f"  [✅成功] 缓存元素点击生效！耗时: {elapsed:.0f}ms")
                    return self._pending_file_chooser
            except:
                self._cached_upload_element = None
        
        # ===== 阶段1：历史坐标查找 =====
        best = self.upload_history.get_best_coord_with_metadata()
        metadata = {}  # 初始化metadata，避免变量未定义错误
        
        if best:
            x, y = best['x'], best['y']
            metadata = best.get('metadata', {})
            iprint(f"  [⚡阶段1] 尝试历史坐标 ({x:.0f}, {y:.0f})")
            
            # ===== 方法1：直接获取该位置的元素并验证 =====
            try:
                # 获取该位置的元素
                element = await self.page.evaluate_handle(f"document.elementFromPoint({x}, {y})")
                
                if element:
                    # 快速验证
                    is_valid, _ = await self.validate_upload_fast(element)
                    if is_valid:
                        # 元素有效，直接点击
                        await element.hover()
                        await asyncio.sleep(0.1)
                        
                        async with self.page.expect_file_chooser(timeout=2000) as fc_info:
                            await element.click()
                        
                        self._pending_file_chooser = await fc_info.value
                        elapsed = (time.time() - start_time) * 1000
                        iprint(f"  [✅成功] 历史坐标元素直接生效！耗时: {elapsed:.0f}ms")
                        
                        # 缓存元素
                        self._cached_upload_element = element
                        self.last_success_coord = (x, y)
                        
                        # 保存精确的历史记录（更新坐标）
                        box = await element.bounding_box()
                        if box:
                            classes = await element.get_attribute('class') or ''
                            save_metadata = {
                                'classes': classes,
                                'box': {
                                    'x': box['x'],
                                    'y': box['y'],
                                    'width': box['width'],
                                    'height': box['height']
                                },
                                'success_method': 'direct_hit'
                            }
                            self.upload_history.save(x, y, save_metadata)
                        
                        return self._pending_file_chooser
            except Exception as e:
                iprint(f"  [方法1] 直接元素获取失败: {e}")
            
            # ===== 方法2：在坐标附近查找元素 =====
            iprint(f"  [方法2] 在坐标附近查找元素")
            try:
                # 缩小搜索半径到30px
                search_radius = 30
                nearby_elements = await self.page.evaluate(f"""
                    () => {{
                        const results = [];
                        const allElements = document.querySelectorAll(
                            'button, [role="button"], .ds-icon-button, div[class*="icon"]'
                        );
                        const targetX = {x};
                        const targetY = {y};
                        
                        for (const el of allElements) {{
                            if (el.offsetParent === null) continue; // 只检查可见元素
                            
                            const rect = el.getBoundingClientRect();
                            const centerX = rect.left + rect.width/2;
                            const centerY = rect.top + rect.height/2;
                            
                            // 计算曼哈顿距离
                            const distance = Math.abs(centerX - targetX) + Math.abs(centerY - targetY);
                            
                            if (distance < {search_radius}) {{
                                results.push({{
                                    x: centerX,
                                    y: centerY,
                                    distance: distance
                                }});
                            }}
                        }}
                        
                        // 按距离排序
                        results.sort((a, b) => a.distance - b.distance);
                        return results.slice(0, 3);
                    }}
                """)
                
                if nearby_elements and len(nearby_elements) > 0:
                    iprint(f"    找到 {len(nearby_elements)} 个附近元素")
                    for elem_info in nearby_elements:
                        iprint(f"      候选: ({elem_info['x']:.0f}, {elem_info['y']:.0f}) 距离:{elem_info['distance']:.0f}px")
                        
                        # 获取该位置的元素
                        element = await self.page.evaluate_handle(
                            f"document.elementFromPoint({elem_info['x']}, {elem_info['y']})"
                        )
                        
                        if element:
                            is_valid, _ = await self.validate_upload_fast(element)
                            if is_valid:
                                await element.hover()
                                await asyncio.sleep(0.1)
                                
                                async with self.page.expect_file_chooser(timeout=2000) as fc_info:
                                    await element.click()
                                
                                self._pending_file_chooser = await fc_info.value
                                elapsed = (time.time() - start_time) * 1000
                                iprint(f"  [✅成功] 附近元素查找生效！耗时: {elapsed:.0f}ms")
                                
                                # 缓存元素
                                self._cached_upload_element = element
                                
                                # 保存精确坐标（更新历史记录）
                                box = await element.bounding_box()
                                if box:
                                    exact_x = box['x'] + box['width']/2
                                    exact_y = box['y'] + box['height']/2
                                    self.last_success_coord = (exact_x, exact_y)
                                    
                                    # 保存精确的历史记录
                                    classes = await element.get_attribute('class') or ''
                                    save_metadata = {
                                        'classes': classes,
                                        'box': {
                                            'x': box['x'],
                                            'y': box['y'],
                                            'width': box['width'],
                                            'height': box['height']
                                        },
                                        'success_method': 'nearby_hit',
                                        'original_coord': {'x': x, 'y': y}
                                    }
                                    self.upload_history.save(exact_x, exact_y, save_metadata)
                                    iprint(f"  [历史] 更新精确坐标: ({exact_x:.0f}, {exact_y:.0f})")
                                
                                return self._pending_file_chooser
            except Exception as e:
                iprint(f"  [方法2] 附近元素查找失败: {e}")
            
            # ===== 方法3：使用历史类名查找 =====
            if metadata.get('classes'):
                stable_class = None
                for cls in metadata['classes'].split():
                    if 'ds-icon-button' in cls:
                        stable_class = cls
                        break
                
                if stable_class:
                    iprint(f"  [方法3] 使用历史类名查找: {stable_class}")
                    try:
                        elements = await self.page.locator(f'.{stable_class}').all()
                        for elem in elements[:2]:
                            if await elem.is_visible(timeout=100):
                                box = await elem.bounding_box()
                                if box:
                                    iprint(f"    找到候选元素: ({box['x']:.0f}, {box['y']:.0f})")
                                    
                                    is_valid, _ = await self.validate_upload_fast(elem)
                                    if is_valid:
                                        await elem.hover()
                                        await asyncio.sleep(0.1)
                                        
                                        async with self.page.expect_file_chooser(timeout=2000) as fc_info:
                                            await elem.click()
                                        
                                        self._pending_file_chooser = await fc_info.value
                                        elapsed = (time.time() - start_time) * 1000
                                        iprint(f"  [✅成功] 历史类名查找生效！耗时: {elapsed:.0f}ms")
                                        
                                        self._cached_upload_element = elem
                                        self.last_success_coord = (box['x'] + box['width']/2, 
                                                                  box['y'] + box['height']/2)
                                        
                                        # 保存详细的历史记录
                                        classes = await elem.get_attribute('class') or ''
                                        save_metadata = {
                                            'classes': classes,
                                            'box': {
                                                'x': box['x'],
                                                'y': box['y'],
                                                'width': box['width'],
                                                'height': box['height']
                                            },
                                            'success_method': 'class_based'
                                        }
                                        self.upload_history.save(
                                            box['x'] + box['width']/2, 
                                            box['y'] + box['height']/2, 
                                            save_metadata
                                        )
                                        
                                        return self._pending_file_chooser
                    except Exception as e:
                        iprint(f"  [方法3] 类名查找失败: {e}")
            
            # ===== 方法4：直接坐标点击（最后手段）=====
            try:
                iprint(f"  [方法4] 尝试直接坐标点击")
                await self.page.mouse.move(x, y)
                await asyncio.sleep(0.1)
                
                async with self.page.expect_file_chooser(timeout=1500) as fc_info:
                    await self.page.mouse.click(x, y)
                
                self._pending_file_chooser = await fc_info.value
                elapsed = (time.time() - start_time) * 1000
                iprint(f"  [✅成功] 坐标点击生效！耗时: {elapsed:.0f}ms")
                self.last_success_coord = (x, y)
                return self._pending_file_chooser
            except Exception as e:
                iprint(f"  [方法4] 坐标点击未触发上传: {e}")
        
        # ===== 阶段1.5：基于输入框位置的快速点击 =====
        iprint(f"  [⚡阶段1.5] 尝试输入框右下角快速点击")
        input_element = await self.find_input_box()
        if input_element:
            input_box = await input_element.bounding_box()
            if input_box:
                # 根据经验，上传图标在输入框右下角
                candidate_x = input_box['x'] + input_box['width'] - 80
                candidate_y = input_box['y'] + input_box['height'] + 30
                
                try:
                    # 先移动鼠标
                    await self.page.mouse.move(candidate_x, candidate_y)
                    await asyncio.sleep(0.1)
                    
                    # 触发文件选择器
                    async with self.page.expect_file_chooser(timeout=2000) as fc_info:
                        await self.page.mouse.click(candidate_x, candidate_y)
                    
                    self._pending_file_chooser = await fc_info.value
                    elapsed = (time.time() - start_time) * 1000
                    iprint(f"  [✅成功] 右下角快速点击生效！耗时: {elapsed:.0f}ms")
                    
                    # 保存坐标到缓存
                    self.last_success_coord = (candidate_x, candidate_y)
                    
                    # 尝试获取该位置的元素信息用于历史记录
                    try:
                        element = await self.page.evaluate_handle(f"document.elementFromPoint({candidate_x}, {candidate_y})")
                        if element:
                            self._cached_upload_element = element
                            
                            # 保存历史记录
                            box = await element.bounding_box()
                            if box:
                                classes = await element.get_attribute('class') or ''
                                save_metadata = {
                                    'classes': classes,
                                    'box': {
                                        'x': box['x'],
                                        'y': box['y'],
                                        'width': box['width'],
                                        'height': box['height']
                                    },
                                    'success_method': 'stage1.5'
                                }
                                self.upload_history.save(candidate_x, candidate_y, save_metadata)
                    except:
                        # 保底：只保存坐标
                        self.upload_history.save(candidate_x, candidate_y, {'source': 'stage1.5'})
                    
                    return self._pending_file_chooser
                    
                except Exception as e:
                    iprint(f"  [❌失败] 右下角快速点击未触发上传: {e}")
        
        # ===== 阶段2：快速选择器 =====
        iprint(f"  [⚡阶段2] 尝试快速选择器")
        
        # 精简选择器
        quick_selectors = [
            'div.ds-icon-button',
            '.ds-icon-button',
            'button:has(svg)',
            'div[role="button"]:has(svg)'
        ]
        
        for selector in quick_selectors:
            try:
                elements = await self.page.locator(selector).all()
                for elem in elements[:3]:
                    if not await elem.is_visible(timeout=100):
                        continue
                    
                    is_valid, _ = await self.validate_upload_fast(elem)
                    if is_valid:
                        await elem.hover()
                        await asyncio.sleep(0.1)
                        
                        try:
                            async with self.page.expect_file_chooser(timeout=1500) as fc_info:
                                await elem.click()
                            
                            self._pending_file_chooser = await fc_info.value
                            elapsed = (time.time() - start_time) * 1000
                            iprint(f"  [✅成功] 快速选择器找到元素！耗时: {elapsed:.0f}ms")
                            
                            self._cached_upload_element = elem
                            box = await elem.bounding_box()
                            if box:
                                self.last_success_coord = (box['x'] + box['width']/2, 
                                                          box['y'] + box['height']/2)
                            return self._pending_file_chooser
                        except:
                            continue
            except Exception as e:
                continue
        
        # ===== 阶段3：精确区域扫描 =====
        iprint(f"  [⚡阶段3] 尝试精确区域扫描")
        
        if best:
            x, y = best['x'], best['y']
            
            element = await self.upload_finder.find_by_area(
                x, y,
                quick_selectors,
                self.validate_upload,
                radius=100
            )
            
            if element:
                await element.hover()
                await asyncio.sleep(0.1)
                
                try:
                    async with self.page.expect_file_chooser(timeout=2000) as fc_info:
                        await element.click()
                    
                    self._pending_file_chooser = await fc_info.value
                    elapsed = (time.time() - start_time) * 1000
                    iprint(f"  [✅成功] 精确区域扫描找到元素！耗时: {elapsed:.0f}ms")
                    
                    self._cached_upload_element = element
                    box = await element.bounding_box()
                    if box:
                        center_x = box['x'] + box['width']/2
                        center_y = box['y'] + box['height']/2
                        self.last_success_coord = (center_x, center_y)
                        
                        # 保存到历史记录
                        classes = await element.get_attribute('class') or ''
                        save_metadata = {
                            'classes': classes,
                            'box': {
                                'x': box['x'],
                                'y': box['y'],
                                'width': box['width'],
                                'height': box['height']
                            },
                            'source': 'area_scan'
                        }
                        self.upload_history.save(center_x, center_y, save_metadata)
                    
                    return self._pending_file_chooser
                except:
                    pass
        
        # ===== 阶段4：兜底 - 使用原始完整搜索 =====
        iprint(f"  [🐢阶段4] 使用完整搜索")
        element = await self.find_upload_icon_slow()
        
        if element:
            elapsed = (time.time() - start_time) * 1000
            iprint(f"  [✅成功] 完整搜索找到元素！耗时: {elapsed:.0f}ms")
            
            self._cached_upload_element = element
            box = await element.bounding_box()
            if box:
                self.last_success_coord = (box['x'] + box['width']/2, 
                                          box['y'] + box['height']/2)
            return element
        else:
            iprint(f"  [❌失败] 所有方法都失败")
        
        return None
    
    async def find_upload_icon_slow(self):
        """原始的完整搜索逻辑"""
        iprint(f"  [完整搜索] 开始...")
        iprint(f"\n[{self.platform_name}] 快速定位上传图标...")

        # 等待页面 DOM 稳定，避免搜索时元素尚未加载
        try:
            await self.page.wait_for_load_state('domcontentloaded', timeout=5000)
            await asyncio.sleep(1)
        except Exception:
            pass

        # 调试：检查历史记录
        iprint(f"  [调试] 历史记录文件: {self.upload_history.history_file}")
        iprint(f"  [调试] 历史记录数量: {len(self.upload_history.history)}")
        
        # 调试：检查验证函数
        iprint(f"  [调试] validate_upload 类型: {type(self.validate_upload)}")
        
        # 1. 检查缓存
        try:
            cached = await self.upload_history.get_cached(self.page)
            if cached:
                iprint(f"  [缓存] 使用缓存的上传图标")
                return cached
        except Exception as e:
            iprint(f"  [缓存] 检查失败: {e}")
        
        # 2. 上传图标选择器（扩大范围）
        upload_selectors = [
            'div.ds-icon-button',
            'div[class*="ds-icon-button"]',
            'div[class*="icon-button"]',
            'button[class*="icon"]',
            'button:has(svg)',
            'div[role="button"]:has(svg)',
            '[class*="upload"]',
            '[aria-label*="上传"]',
        ]
        
        iprint(f"  [选择器] 将尝试 {len(upload_selectors)} 个选择器")
 
        # 3. 按历史查找
        iprint("  [尝试] 按历史坐标查找...")
        element = await self.upload_finder.find_by_history(
            upload_selectors, 
            self.validate_upload,  
            search_radius=80
        )
        if element:
            iprint(f"  [OK] 历史查找成功")
            return element
        
        # 4. 获取参考点
        iprint("  [尝试] 按区域查找...")
        input_element = await self.find_input_box()
        if input_element:
            input_box = await input_element.bounding_box()
            if input_box:
                # 根据之前成功经验，上传图标在输入框右下角
                center_x = input_box['x'] + input_box['width'] - 80  # 右侧向内80px
                center_y = input_box['y'] + input_box['height'] + 70  # 底部向下70px
                iprint(f"  [参考] 基于输入框: ({center_x:.0f}, {center_y:.0f})")
            else:
                viewport = self.page.viewport_size
                center_x = viewport['width'] - 150 if viewport else 1000
                center_y = viewport['height'] - 100 if viewport else 700
        else:
            viewport = self.page.viewport_size
            center_x = viewport['width'] - 150 if viewport else 1000
            center_y = viewport['height'] - 100 if viewport else 700
            iprint(f"  [参考] 基于视口: ({center_x:.0f}, {center_y:.0f})")
        
        # 5. 区域查找（扩大范围）
        element = await self.upload_finder.find_by_area(center_x, center_y, upload_selectors, self.validate_upload, radius=300)
        if element:
            iprint(f"  [OK] 区域查找成功")
            return element
        
        # 6. 最后尝试：基于视口的相对坐标（兼容不同分辨率）
        iprint("  [尝试] 直接查找已知坐标...")
        viewport = self.page.viewport_size
        if viewport:
            # 上传按钮通常在视口右下角：距右约 150px，距底约 80px
            known_x = viewport['width'] - 150
            known_y = viewport['height'] - 80
        else:
            known_x, known_y = 1388, 870  # Windows 默认值
        element = await self.upload_finder.find_by_area(known_x, known_y, upload_selectors, self.validate_upload, radius=150)
        if element:
            iprint(f"  [OK] 已知坐标查找成功")
            # 保存到历史
            box = await element.bounding_box()
            if box:
                self.upload_history.save(box['x'], box['y'], {'source': 'known_coord'})
            return element
        
        iprint("  [错误] 所有查找方法都失败")
        
        return None  # 临时返回，需要迁移原来的完整逻辑
               
    async def wait_for_upload_complete(self, file_path):
        """
        基于文件大小估算上传等待时间
        千兆网络理论速度：125MB/s，实际按50MB/s估算
        """
        # 获取文件大小（字节）
        file_size = os.path.getsize(file_path)
        file_size_mb = file_size / (1024 * 1024)
        
        # 基础等待时间1秒
        base_wait = 1.0
        
        # 按50MB/s估算传输时间
        transfer_speed = 50  # MB/s
        transfer_time = file_size_mb / transfer_speed
        
        # 加上基础完成时间1秒
        total_wait = base_wait + transfer_time + 1.0
        
        # 设置最小等待2秒，最大等待30秒
        total_wait = max(2.0, min(30.0, total_wait))
        
        iprint(f"\n  [上传估算] 文件大小: {file_size_mb:.2f}MB")
        iprint(f"  [上传估算] 预估传输时间: {transfer_time:.2f}秒")
        iprint(f"  [上传等待] 总计等待: {total_wait:.1f}秒")
        
        # 分阶段等待，便于显示进度
        elapsed = 0
        interval = 0.5
        steps = int(total_wait / interval)
        
        for i in range(steps):
            await asyncio.sleep(interval)
            elapsed += interval
            if i % 10 == 0:  # 每5秒显示一次进度
                iprint(f"  [上传中] 已等待 {elapsed:.1f}/{total_wait:.1f}秒")
        
        # 简单检查是否有明显的错误提示
        try:
            error_selectors = [
                'div[class*="error"]:has-text("上传失败")',
                'div[class*="error"]:has-text("upload failed")',
                'div[role="alert"]:has-text("失败")',
            ]
            
            for selector in error_selectors:
                elements = await self.page.locator(selector).all()
                for elem in elements:
                    if await elem.is_visible(timeout=500):
                        text = await elem.text_content() or ''
                        iprint(f"  [警告] 检测到错误提示: {text[:50]}")
                        break
        except:
            pass
        
        iprint(f"  [OK] 上传等待完成")
        return True

    async def upload_file_with_filechooser(self, file_path):
        """使用Playwright的file_chooser上传文件 - 最终优化版"""
        iprint(f"\n[{self.platform_name}] 开始上传文件: {file_path}")

        # 清除之前可能遗留的pending file_chooser
        self._pending_file_chooser = None
        self._global_file_chooser = None  # 清除全局捕获

        # 查找上传图标
        result = await self.find_upload_icon_optimized()

        # 处理返回值
        file_chooser = None

        # ===== 优先检查全局捕获的文件选择器 =====
        if self._global_file_chooser:
            file_chooser = self._global_file_chooser
            self._global_file_chooser = None  # 清除
            iprint(f"  [OK] 使用全局捕获的文件选择器")

        elif hasattr(result, 'set_files'):  # 检查是否是file_chooser对象
            # 直接使用返回的file_chooser
            file_chooser = result
            iprint(f"  [OK] 已从 find_upload_icon_optimized 获取文件选择器")
            
            # 如果有缓存的坐标，保存精确的历史记录
            if self.last_success_coord:
                x, y = self.last_success_coord
                
                # 尝试获取精确的元素信息
                try:
                    # 获取该位置的元素
                    element = await self.page.evaluate_handle(f"document.elementFromPoint({x}, {y})")
                    if element:
                        box = await element.bounding_box()
                        if box:
                            # 计算精确的中心点
                            exact_x = box['x'] + box['width']/2
                            exact_y = box['y'] + box['height']/2
                            
                            # 如果坐标偏差较大，更新为精确坐标
                            if abs(exact_x - x) > 5 or abs(exact_y - y) > 5:
                                iprint(f"  [历史] 修正坐标: ({x:.0f}, {y:.0f}) -> ({exact_x:.0f}, {exact_y:.0f})")
                                self.last_success_coord = (exact_x, exact_y)
                                x, y = exact_x, exact_y
                            
                            # 获取元素完整信息
                            classes = await element.get_attribute('class') or ''
                            aria = await element.get_attribute('aria-label') or ''
                            title = await element.get_attribute('title') or ''
                            
                            # 获取tooltip
                            tooltip = ''
                            try:
                                await element.hover()
                                await asyncio.sleep(0.3)
                                tooltip = await self.page.evaluate("""() => {
                                    const tips = document.querySelectorAll('[role="tooltip"], .tooltip');
                                    for (const t of tips) {
                                        if (t.offsetParent !== null) return t.textContent || '';
                                    }
                                    return '';
                                }""")
                            except:
                                pass
                            
                            # 构建完整的metadata
                            metadata = {
                                'tooltip': tooltip,
                                'classes': classes,
                                'aria': aria,
                                'title': title,
                                'box': {
                                    'x': box['x'],
                                    'y': box['y'],
                                    'width': box['width'],
                                    'height': box['height']
                                },
                                'action': 'upload_success',
                                'source': 'final_save'
                            }
                            
                            # 保存到历史记录
                            self.upload_history.save(x, y, metadata)
                            iprint(f"[历史] 已保存上传图标精确坐标 ({x:.0f}, {y:.0f})")
                            
                except Exception as e:
                    iprint(f"  [历史] 保存详细信息失败: {e}")
                    # 保底：只保存坐标
                    self.upload_history.save(x, y, {'source': 'coord_fallback'})
                    iprint(f"[历史] 已保存上传图标坐标 ({x:.0f}, {y:.0f})")
        
        elif result:
            # 返回了元素对象，需要点击触发
            iprint(f"  [OK] 找到上传图标元素，准备点击...")
            
            try:
                # 点击前先hover
                await result.hover()
                await asyncio.sleep(0.1)
                
                # 触发文件选择器
                async with self.page.expect_file_chooser(timeout=5000) as fc_info:
                    await result.click()
                file_chooser = await fc_info.value
                iprint(f"  [OK] 成功捕获文件选择器")
                
                # 高亮显示
                await highlight_element_with_index(self.page, result, "上传", 'green', duration=1)
                
            except Exception as e:
                iprint(f"  [错误] 点击元素后等待文件选择器超时: {e}")
                return False
            
            # 获取元素完整信息后保存到历史记录
            box = await result.bounding_box()
            if box:
                # 计算中心点
                center_x = box['x'] + box['width']/2
                center_y = box['y'] + box['height']/2
                
                # 获取元素完整信息
                classes = await result.get_attribute('class') or ''
                aria = await result.get_attribute('aria-label') or ''
                title = await result.get_attribute('title') or ''
                
                # 获取tooltip
                tooltip = ''
                try:
                    await result.hover()
                    await asyncio.sleep(0.3)
                    tooltip = await self.page.evaluate("""() => {
                        const tips = document.querySelectorAll('[role="tooltip"], .tooltip');
                        for (const t of tips) {
                            if (t.offsetParent !== null) return t.textContent || '';
                        }
                        return '';
                    }""")
                except:
                    pass
                
                # 构建完整metadata
                metadata = {
                    'tooltip': tooltip,
                    'classes': classes,
                    'aria': aria,
                    'title': title,
                    'box': {
                        'x': box['x'],
                        'y': box['y'],
                        'width': box['width'],
                        'height': box['height']
                    },
                    'action': 'upload_click',
                    'source': 'element_click'
                }
                
                # 保存到历史记录
                self.upload_history.save(center_x, center_y, metadata)
                iprint(f"[历史] 已保存上传图标完整信息 ({center_x:.0f}, {center_y:.0f})")
                
                # 更新缓存
                self.last_success_coord = (center_x, center_y)
                self._cached_upload_element = result
            
        else:
            iprint(f"  [错误] 未找到上传图标")
            return False

        # ===== 再次检查全局捕获的文件选择器 =====
        if not file_chooser and self._global_file_chooser:
            file_chooser = self._global_file_chooser
            self._global_file_chooser = None
            iprint(f"  [OK] 使用全局捕获的文件选择器（后备）")

        # 确保有file_chooser
        if not file_chooser:
            iprint(f"  [错误] 未能获取文件选择器")
            return False
        
        try:
            # 设置文件
            iprint("\n[阶段3] 设置文件")
            iprint("-"*40)
            iprint(f"  文件: {os.path.basename(file_path)}")
            
            await file_chooser.set_files(file_path)
            iprint("  [OK] 文件已添加到上传队列")
            
            # 等待上传完成
            iprint("\n[阶段4] 等待上传完成")
            iprint("-"*40)
            
            upload_success = await self.wait_for_upload_complete(file_path) 
            
            # 保存文件路径
            self.uploaded_file_path = file_path
            iprint("  [OK] 文件上传流程完成")
            
            await clear_all_highlights(self.page)
            return True
            
        except Exception as e:
            iprint(f"  [错误] 上传过程异常: {e}")
            await clear_all_highlights(self.page)
            return False

    async def find_input_box(self):
        """查找输入框，自动选择第一个 - 选择器与check_login_status保持一致"""
        # 与check_login_status使用相同的选择器，确保一致性
        quick_selectors = [
            'textarea[placeholder*="消息"]',
            'textarea[placeholder*="问"]',
            'textarea[placeholder*="输入"]',
            'textarea[placeholder*="提问"]',
            'textarea[placeholder*="发送"]',
            'div[contenteditable="true"]',
            'textarea.ds-textarea',
            '.ds-chat-input textarea',
            '#chat-input',
            'textarea:visible'
        ]

        # 优先：wait_for 等待元素出现（登录后页面渲染中时更可靠）
        for selector in quick_selectors:
            try:
                elem = self.page.locator(selector).first
                await elem.wait_for(state="visible", timeout=1000)  # 原5000ms
                box = await elem.bounding_box()
                if box and box['width'] > 200:
                    return elem
            except:
                continue

        # 降级：.all() 逐个检查（兼容旧逻辑）
        for selector in quick_selectors:
            try:
                elements = await self.page.locator(selector).all()
                for elem in elements:
                    if await elem.is_visible(timeout=100):
                        box = await elem.bounding_box()
                        if box and box['width'] > 200:
                            return elem
            except:
                continue

        return None

    async def find_copy_buttons(self, input_element=None, min_y: float = None):
            """
            查找复制按钮 - 智能版本（三步法 + min_y约束）

            Args:
                input_element: 输入框元素
                min_y: 用户消息回显的Y坐标，复制按钮必须在此之下（防止匹配历史响应）

            三步法：
            1. 先滚动到底部确保最新响应可见
            2. 优先使用历史记录（高效）
            3. 无历史记录时调用交互式方法（可靠）
            4. 找到后自动保存到历史记录
            """
            eprint("\n[DeepSeek] 进入find_copy_buttons（三步法）...")
            _find_start = time.time()

            # 获取输入框位置，定义统一约束
            input_box = None
            if input_element:
                try:
                    input_box = await input_element.bounding_box()
                except Exception:
                    pass
            ds_x_min = input_box['x'] - 50      if input_box else None
            ds_x_max = input_box['x'] + 300     if input_box else None
            ds_y_min = (min_y + 50)             if min_y is not None else 0
            ds_y_max = input_box['y'] - 5       if input_box else None
            if input_box:
                eprint(f"  [约束] X=[{ds_x_min:.0f},{ds_x_max:.0f}], Y=[{ds_y_min:.0f},{ds_y_max:.0f}]")

            # ===== 第一步（最优先）：历史坐标 elementFromPoint（O(1)）=====
            # 放在滚动之前——页面上一步已完成强制滚动到底部，历史命中时可省去 scroll_to_bottom 的 ~2.5s
            _t = time.time()
            result = None
            try:
                best_coord = self.copy_finder.history.get_best_coord()
                if best_coord:
                    target_x, target_y = best_coord
                    eprint(f"  [历史] 尝试历史坐标 ({target_x:.0f}, {target_y:.0f})...")
                    coord_ok = (input_box and
                                ds_x_min <= target_x <= ds_x_max and
                                ds_y_min <= target_y <= ds_y_max)
                    if not coord_ok:
                        eprint(f"  [历史] 超出约束范围，跳过")
                    else:
                        elem = await self.page.evaluate_handle(
                            f'() => document.elementFromPoint({target_x}, {target_y})')
                        if elem:
                            box = await elem.bounding_box()
                            if box:
                                # 验证元素确实是复制按钮（防止历史坐标指向了不同按钮）
                                try:
                                    tag = await elem.evaluate('el => el.tagName')
                                    aria = await elem.get_attribute('aria-label') or ''
                                    title = await elem.get_attribute('title') or ''
                                    text = await elem.text_content() or ''
                                    all_text = (aria + title + text).lower()
                                    copy_kw = ['复制', 'copy', '拷贝']
                                    is_copy = any(k in all_text for k in copy_kw)
                                except Exception:
                                    is_copy = True  # 无法验证时默认信任
                                if not is_copy:
                                    eprint(f"  [历史] 坐标命中但非复制按钮（aria='{aria}'），清除历史")
                                    self.copy_finder.history.history.clear()
                                else:
                                    eprint(f"  [历史] ✅ 命中 ({box['x']:.0f},{box['y']:.0f})")
                                    eprint(f"  [性能] 历史坐标耗时: {(time.time()-_t)*1000:.0f}ms")
                                    eprint(f"  [性能] 复制按钮查找耗时: {(time.time()-_find_start)*1000:.0f}ms（历史命中）")
                                    self.copy_finder.history.update_cache(elem.as_element(), box)
                                    return elem.as_element()
            except Exception as e:
                eprint(f"  [历史] 历史坐标查找失败: {e}")
            eprint(f"  [性能] 历史坐标耗时: {(time.time()-_t)*1000:.0f}ms（未命中）")

            # ===== 第二步：DS专用快速查找（直接选择器，不走find_all_buttons）=====
            eprint("  [步骤1] DS专用快速查找...")
            _t = time.time()
            try:
                # 优先：JS直接找最后一个AI响应块里的操作栏按钮（多策略，不依赖混淆类名）
                js_elem = await self.page.evaluate_handle("""() => {
                    // DS响应块特征：包含 ds-markdown 或 assistant 关键词的块
                    const candidates = [
                        ...document.querySelectorAll('[class*="assistant"]'),
                        ...document.querySelectorAll('[class*="ds-markdown"]'),
                        ...document.querySelectorAll('[data-role="assistant"]'),
                    ];
                    if (!candidates.length) return null;
                    // 取最后一个响应块（最新）
                    const lastBlock = candidates[candidates.length - 1];
                    // 策略1: 找 lastBlock 所在的消息容器（向上找，取最近的消息行）
                    const msgContainer = lastBlock.closest('[class*="message"], [class*="turn"], [class*="item"], [class*="row"]') || lastBlock.parentElement;
                    if (msgContainer) {
                        // 操作栏通常是消息容器最后的兄弟元素或子元素
                        // 先找 msgContainer 之后的 nextSibling
                        let sibling = msgContainer.nextElementSibling;
                        while (sibling) {
                            const btns = sibling.querySelectorAll('button, [role="button"]');
                            for (const btn of btns) {
                                const rect = btn.getBoundingClientRect();
                                if (rect.width > 0 && rect.height > 0 && rect.top > 0) return btn;
                            }
                            sibling = sibling.nextElementSibling;
                        }
                        // 再找 msgContainer 内部的按钮（操作栏在响应块内）
                        const innerBtns = msgContainer.querySelectorAll('button, [role="button"]');
                        for (const btn of innerBtns) {
                            const rect = btn.getBoundingClientRect();
                            if (rect.width > 0 && rect.height > 0 && rect.top > 0) return btn;
                        }
                    }
                    // 策略2: 直接从 lastBlock 向上找父级，查找同级操作栏
                    let el = lastBlock;
                    for (let i = 0; i < 6; i++) {
                        if (!el.parentElement) break;
                        el = el.parentElement;
                        const btns = el.querySelectorAll('button, [role="button"]');
                        for (const btn of btns) {
                            const rect = btn.getBoundingClientRect();
                            if (rect.width > 0 && rect.height > 0 && rect.top > 0) return btn;
                        }
                    }
                    return null;
                }""")
                if js_elem:
                    btn = js_elem.as_element()
                    if btn:
                        box = await btn.bounding_box()
                        if box:
                            cx = box['x'] + box['width'] / 2
                            cy = box['y'] + box['height'] / 2
                            in_area = (not input_box or (ds_x_min <= cx <= ds_x_max and ds_y_min <= cy <= ds_y_max))
                            if in_area:
                                eprint(f"  [步骤1] ✅ JS直接定位命中: X={box['x']:.0f}, Y={box['y']:.0f}")
                                eprint(f"  [性能] DS专用查找耗时: {(time.time()-_t)*1000:.0f}ms（JS命中）")
                                result = btn
                            else:
                                eprint(f"  [步骤1] JS命中但超出约束范围，跳过")
            except Exception as e:
                eprint(f"  [步骤1] JS定位失败: {e}")

            # JS未命中，用选择器倒序遍历
            if not result:
                try:
                    # DS复制按钮专用选择器（优先级从高到低）
                    # 注：混淆类名(d8ed1726)已失效，改用稳定属性
                    ds_selectors = [
                        # DS 2025+: 操作栏 div 内的 SVG 图标按钮（最后一个响应块）
                        '[class*="action"][class*="bar"] button',
                        '[class*="operate"] button',
                        '[class*="actions"] button',
                        # 通用：aria-label 含 copy/复制
                        'button[aria-label*="Copy"]',
                        'button[aria-label*="copy"]',
                        'button[aria-label*="复制"]',
                        # 通用：role=button 含 copy
                        '[role="button"][aria-label*="copy"]',
                        '[role="button"][aria-label*="Copy"]',
                        # 旧版混淆类名（保留兼容）
                        'div.d8ed1726',
                        '[class*="copy"][role="button"]',
                        'button[class*="copy"]',
                    ]
                    for ds_sel in ds_selectors:
                        try:
                            ds_btns = await self.page.locator(ds_sel).all()
                            if not ds_btns:
                                continue
                            # 倒序遍历（最后=最新），先 bounding_box 坐标过滤，再 is_visible
                            for btn in reversed(ds_btns):
                                try:
                                    box = await btn.bounding_box()
                                    if not box:
                                        continue
                                    cx = box['x'] + box['width'] / 2
                                    cy = box['y'] + box['height'] / 2
                                    if input_box and not (ds_x_min <= cx <= ds_x_max and ds_y_min <= cy <= ds_y_max):
                                        continue
                                    if not await btn.is_visible(timeout=100):
                                        continue
                                    eprint(f"  [步骤1] ✅ DS专用选择器命中: {ds_sel}, X={box['x']:.0f}, Y={box['y']:.0f}")
                                    eprint(f"  [性能] DS专用查找耗时: {(time.time()-_t)*1000:.0f}ms（命中）")
                                    result = btn
                                    break
                                except Exception:
                                    continue
                            if result:
                                break
                        except Exception:
                            continue
                except Exception as e:
                    eprint(f"  [步骤1] DS专用查找失败: {e}")

            if not result:
                eprint(f"  [性能] DS专用查找耗时: {(time.time()-_t)*1000:.0f}ms（未命中）")

            # ===== 第三步（fallback）：JS扫描坐标约束范围内的按钮 =====
            if not result:
                _t = time.time()
                eprint("  [步骤2] JS扫描约束范围（fallback）...")
                try:
                    js_x_min  = ds_x_min  if ds_x_min  is not None else 0
                    js_x_max  = ds_x_max  if ds_x_max  is not None else 9999
                    js_y_min  = ds_y_min  if ds_y_min  is not None else 0
                    js_y_max  = ds_y_max  if ds_y_max  is not None else 99999
                    js_fallback = await self.page.evaluate_handle(f"""() => {{
                        const xMin = {js_x_min}, xMax = {js_x_max};
                        const yMin = {js_y_min}, yMax = {js_y_max};
                        const all = [...document.querySelectorAll('button, [role="button"]')];
                        for (let i = all.length - 1; i >= 0; i--) {{
                            const btn = all[i];
                            const rect = btn.getBoundingClientRect();
                            if (rect.width < 5 || rect.height < 5) continue;
                            const cx = rect.left + rect.width / 2;
                            const cy = rect.top + rect.height / 2;
                            if (cx >= xMin && cx <= xMax && cy >= yMin && cy <= yMax) {{
                                return btn;
                            }}
                        }}
                        return null;
                    }}""")
                    if js_fallback:
                        btn = js_fallback.as_element()
                        box = await btn.bounding_box() if btn else None
                        if box:
                            result = btn
                            eprint(f"  [步骤2] ✅ JS扫描命中: X={box['x']:.0f}, Y={box['y']:.0f}")
                except Exception as e:
                    eprint(f"  [步骤2] JS扫描失败: {e}")
                eprint(f"  [性能] JS扫描耗时: {(time.time()-_t)*1000:.0f}ms")

            # ===== 第三步：保存到历史记录 =====
            if result:
                try:
                    box = await result.bounding_box()
                    if box:
                        self.copy_finder.history.save(box['x'], box['y'], {'source': 'interactive'})
                        eprint(f"  [历史] 已保存新坐标 ({box['x']:.0f}, {box['y']:.0f})")
                        self.copy_finder.history.update_cache(result, box)
                except Exception as e:
                    eprint(f"  [历史] 保存失败: {e}")

            eprint(f"  [性能] 复制按钮总查找耗时: {(time.time()-_find_start)*1000:.0f}ms")
            return result

# ==================== 豆包 Handler ====================

class DoubaoHandler(BaseHandler):
    """豆包聊天平台处理器"""

    def __init__(self, page):
        super().__init__(page, "豆包")
        self.copy_finder = CopyButtonFinder(page, "豆包")
        self._db_last_selector = None  # Cycle 20: 上次成功的选择器缓存

    async def check_login_status(self):
        """豆包专用登录状态检查

        豆包 (doubao.com) 页面特征：
        - 未登录：页面有明显的"登录"按钮，通常在顶部导航栏
        - 已登录：有用户头像、昵称等信息
        - 豆包使用 Semi Design 组件库（class 前缀 semi-）
        - 注意：登录弹窗(semi-modal)打开时，底层的"登录"按钮仍 is_visible()=True，
          因此需要先检查弹窗是否存在，弹窗存在期间不检查底层按钮
        """
        iprint(f"\n[{self.platform_name}] 检查登录状态...")

        # 0. 检查登录弹窗是否仍然打开（semi-modal）
        #    弹窗打开意味着用户正在登录中，此时底层的"登录"按钮仍visible但不应作为判断依据
        modal_open = False
        try:
            modal = self.page.locator('.semi-modal')
            if await modal.first.is_visible(timeout=500):
                modal_open = True
                dprint(f"  [检测] 登录弹窗仍然打开，用户正在登录中...")
        except:
            pass

        if modal_open:
            # 弹窗仍在，继续等待用户完成登录
            return False

        # 1.5 检查是否在全页登录/落地页（非聊天界面）
        # 豆包的全页登录页面特征：手机号登录/扫码登录选项卡、"你好，我是豆包"等
        # 注意：这不是 .semi-modal 弹窗，而是整个页面替换为登录/落地页
        landing_page_indicators = [
            'div:has-text("手机号登录")',
            'div:has-text("扫码登录")',
            '[class*="login-tab"]',
            '[class*="qrcode"]',
            'div:has-text("下载电脑版")',
            'div:has-text("你好，我是豆包")',
        ]
        for selector in landing_page_indicators:
            try:
                if await self.page.locator(selector).first.is_visible(timeout=800):
                    iprint(f"  [检测] 检测到落地页元素 ({selector})，未登录")
                    return False
            except:
                continue

        # 1. 弹窗已关闭，检查是否仍有"登录"按钮（未登录）
        login_selectors = [
            'button:has-text("登录")',
            'button:has-text("注册")',
            'a:has-text("登录")',
        ]
        for selector in login_selectors:
            try:
                elems = await self.page.locator(selector).all()
                for elem in elems:
                    if await elem.is_visible(timeout=500):
                        text = await elem.text_content()
                        text = (text or '').strip()
                        if '退出' in text:
                            continue
                        if any(kw in text for kw in ['登录', '注册', 'Log in', 'Sign in']):
                            iprint(f"  [发现] 弹窗已关闭但仍有登录按钮 (\"{text}\")，未登录")
                            return False
            except:
                continue

        # 2. 正向确认：检查用户头像/信息
        user_selectors = [
            '[class*="avatar"]',
            '[class*="Avatar"]',
            '[class*="user-info"]',
            '[class*="UserInfo"]',
            '[class*="user-name"]',
            '[class*="UserName"]',
        ]
        for selector in user_selectors:
            try:
                elems = await self.page.locator(selector).all()
                for elem in elems:
                    if await elem.is_visible(timeout=500):
                        box = await elem.bounding_box()
                        if box and box['width'] > 10 and box['height'] > 10:
                            iprint(f"  [OK] 检测到用户信息区域 ({selector})，已登录")
                            return True
            except:
                continue

        # 3. 无弹窗 + 无登录按钮 → 已登录
        iprint("  [OK] 无登录弹窗且无登录按钮，认为已登录")
        return True

    async def wait_for_login(self, timeout=300):
        """豆包专用：等待用户登录

        豆包的登录流程：
        1. 点击页面上的登录按钮
        2. 弹出登录弹窗（手机号 / 二维码）
        3. 用户完成登录后弹窗消失
        """
        # 先尝试点击登录按钮触发登录弹窗
        await self._click_doubao_login_button()

        iprint("\n" + "="*60)
        iprint(f"[WARN]  请在浏览器中完成豆包登录")
        iprint("   1. 手机号验证码登录")
        iprint("   2. 或扫码登录")
        iprint("="*60)

        start_time = time.time()
        while time.time() - start_time < timeout:
            await asyncio.sleep(2)

            if await self.check_login_status():
                elapsed = time.time() - start_time
                iprint(f"  [OK] 豆包登录成功！ (耗时: {elapsed:.1f}秒)")
                return True

            elapsed = time.time() - start_time
            if int(elapsed) % 10 == 0:
                iprint(f"  [等待登录] 已等待 {elapsed:.1f}秒...")

        iprint(f"  [WARN] 豆包登录超时 ({timeout}秒)")
        return False

    async def _click_doubao_login_button(self):
        """尝试点击豆包右上角的登录按钮

        豆包的登录按钮在页面右上角，非常明显。
        特征：位于页面顶部（y < 100），靠右侧（x > viewport_width * 0.5）
        """
        viewport = self.page.viewport_size or {'width': 1280, 'height': 720}

        login_selectors = [
            'button:has-text("登录")',
            'a:has-text("登录")',
            'div[role="button"]:has-text("登录")',
            '[class*="login"] button',
            '[class*="Login"] button',
            '[class*="login"]',
            '[class*="Login"]',
            '[class*="sign-in"]',
            '[class*="SignIn"]',
            'button:has-text("注册")',
            'a:has-text("注册")',
        ]

        # 第一轮：优先找右上角区域的登录按钮
        for selector in login_selectors:
            try:
                elems = await self.page.locator(selector).all()
                for elem in elems:
                    if not await elem.is_visible(timeout=500):
                        continue
                    text = await elem.text_content()
                    text = (text or '').strip()
                    if '退出' in text:
                        continue
                    box = await elem.bounding_box()
                    if not box:
                        continue
                    # 右上角区域：y < 120, x > viewport一半
                    if box['y'] < 120 and box['x'] > viewport['width'] * 0.4:
                        iprint(f"  [点击] 找到豆包右上角登录按钮: {selector} "
                               f"(x={box['x']:.0f}, y={box['y']:.0f}, text=\"{text[:20]}\")")
                        await elem.click()
                        await asyncio.sleep(1)
                        return True
            except:
                continue

        # 第二轮：放宽位置限制，只要是可见的登录按钮就点击
        for selector in login_selectors:
            try:
                elems = await self.page.locator(selector).all()
                for elem in elems:
                    if not await elem.is_visible(timeout=500):
                        continue
                    text = await elem.text_content()
                    text = (text or '').strip()
                    if '退出' in text:
                        continue
                    if any(kw in text for kw in ['登录', '注册', 'Log in', 'Sign in']):
                        box = await elem.bounding_box()
                        pos_info = f"(x={box['x']:.0f}, y={box['y']:.0f})" if box else ""
                        iprint(f"  [点击] 找到豆包登录按钮（放宽定位）: {selector} {pos_info} text=\"{text[:20]}\"")
                        await elem.click()
                        await asyncio.sleep(1)
                        return True
            except:
                continue

        iprint("  [豆包] 未找到登录按钮")
        return False

    # 在 DoubaoHandler 类中添加专门的侧边栏处理方法
    async def handle_doubao_sidebar(self):
        """专门处理豆包侧边栏 - 增强版"""
        print("\n[豆包侧边栏] 检查并处理...")
        
        try:
            # 等待侧边栏完全加载
            await asyncio.sleep(1)
            
            # 获取视口大小
            viewport = self.page.viewport_size
            if not viewport:
                viewport = {'width': 1280, 'height': 720}
            
            # 豆包侧边栏特定选择器
            sidebar_selectors = [
                'div[class*="sidebar"]',
                'div[class*="drawer"]',
                'div[class*="SlidePanel"]',
                'div[role="dialog"]',
                '.semi-modal',
                '.semi-drawer'
            ]
            
            # 关闭按钮特定选择器
            close_selectors = [
                'button[class*="close"]',
                'button[aria-label*="关闭"]',
                '.semi-button.semi-button-tertiary.semi-button-with-icon',
                'button.semi-button:has(svg)',
                '.semi-icon-close',
                'svg[class*="close"]',
                'button:has(svg[viewBox="0 0 14 14"])'
            ]
            
            # 先检查是否有侧边栏存在
            sidebar_exists = False
            for selector in sidebar_selectors:
                try:
                    if await self.page.locator(selector).first.is_visible(timeout=1000):
                        sidebar_exists = True
                        break
                except:
                    continue
            
            if not sidebar_exists:
                print("  [OK] 未检测到侧边栏")
                return True
            
            # 多次尝试关闭
            for attempt in range(3):
                print(f"  [尝试 {attempt + 1}/3]")
                closed = False
                
                # 方法1: 找关闭按钮点击
                for selector in close_selectors:
                    try:
                        buttons = await self.page.locator(selector).all()
                        for btn in buttons:
                            if not await btn.is_visible(timeout=500):
                                continue
                            
                            box = await btn.bounding_box()
                            if not box:
                                continue
                            
                            # 检查是否在右上角区域
                            if box['x'] > viewport['width'] - 300 and box['y'] < 150:
                                print(f"    找到关闭按钮 ({box['x']:.0f}, {box['y']:.0f})")
                                await btn.click()
                                print(f"    已点击")
                                await asyncio.sleep(1)
                                
                                # 验证是否关闭
                                still_exists = False
                                for s in sidebar_selectors:
                                    if await self.page.locator(s).first.is_visible(timeout=500):
                                        still_exists = True
                                        break
                                
                                if not still_exists:
                                    print(f"    [OK] 侧边栏已关闭")
                                    closed = True
                                    break
                    except:
                        continue
                    if closed:
                        break
                
                if closed:
                    break
                
                # 方法2: 直接点击右上角
                if not closed:
                    try:
                        click_x = viewport['width'] - 50
                        click_y = 50
                        print(f"    直接点击坐标 ({click_x}, {click_y})")
                        await self.page.mouse.click(click_x, click_y)
                        await asyncio.sleep(1)
                        
                        # 检查是否关闭
                        still_exists = False
                        for s in sidebar_selectors:
                            if await self.page.locator(s).first.is_visible(timeout=500):
                                still_exists = True
                                break
                        
                        if not still_exists:
                            print(f"    [OK] 侧边栏已关闭")
                            closed = True
                            break
                    except:
                        pass
                
                # 方法3: 按ESC键
                if not closed:
                    try:
                        print(f"    按ESC键")
                        await self.page.keyboard.press('Escape')
                        await asyncio.sleep(1)
                        
                        # 检查是否关闭
                        still_exists = False
                        for s in sidebar_selectors:
                            if await self.page.locator(s).first.is_visible(timeout=500):
                                still_exists = True
                                break
                        
                        if not still_exists:
                            print(f"    [OK] 侧边栏已关闭")
                            closed = True
                            break
                    except:
                        pass
                
                if not closed:
                    print(f"    第{attempt+1}次尝试未成功，继续...")
            
            # 最终检查
            sidebar_still_exists = False
            for selector in sidebar_selectors:
                if await self.page.locator(selector).first.is_visible(timeout=500):
                    sidebar_still_exists = True
                    break
            
            if sidebar_still_exists:
                print(f"  [警告] 侧边栏可能仍未完全关闭，执行页面刷新动作！")
                try:
                    await self.page.reload(wait_until='domcontentloaded', timeout=30000)
                    iprint("  [OK] 页面刷新成功")
                    await asyncio.sleep(3)  # 等待刷新后页面加载         
                except Exception as e:
                    iprint(f"  [WARN] 页面刷新失败: {e}")
                return True
            else:
                print(f"  [OK] 侧边栏处理完成")
                return True
                
        except Exception as e:
            print(f"  [错误] 处理侧边栏失败: {e}")
            return False
    
    async def find_input_box(self):
        """查找输入框，显示序号和高亮"""
        iprint(f"\n[{self.platform_name}] 定位输入框...")

        # 注：曾有强制 page.reload()+sleep(3)+networkidle+sleep(2) 共 ~10s 的等待，
        # 已移除——keep-alive 会话页面已就绪，无需重新加载。

        selectors = [
            'textarea[placeholder*="输入"]',
            'textarea[placeholder*="提问"]',
            '.chat-input textarea',
            '.input-area textarea',
            '[class*="input"] textarea',
            'div[contenteditable="true"]',
            '.semi-input-textarea'
        ]

        # 第一轮：正常查找，给足够渲染时间
        candidates = []
        for selector in selectors:
            elements = await self.page.locator(selector).all()
            for elem in elements:
                if await elem.is_visible(timeout=2000):
                    box = await elem.bounding_box()
                    if box and box['width'] > 200 and box['height'] > 20:
                        candidates.append(elem)
                        dprint(f"    候选: {selector}")

        if not candidates:
            # 第二轮：等待特定选择器出现后再试（应对DOM渲染延迟）
            # Cycle 20: 2s→1s, 减少无谓等待
            iprint("  [重试] 第一轮未找到输入框，等待1s后重试...")
            await asyncio.sleep(1)
            for selector in selectors:
                try:
                    elem = await self.page.wait_for_selector(selector, timeout=5000)
                    if elem and await elem.is_visible(timeout=2000):
                        box = await elem.bounding_box()
                        if box and box['width'] > 200 and box['height'] > 20:
                            candidates.append(elem)
                            dprint(f"    候选(重试): {selector}")
                            break
                except Exception:
                    continue

        if not candidates:
            # 第三轮：reload兜底（防止会话切换导致DOM状态异常）
            # Cycle 20: sleep(3)→sleep(1.5), wait_for timeout 8000→5000
            iprint("  [重试] 第二轮仍未找到输入框，尝试页面刷新...")
            try:
                await self.page.reload(timeout=30000)
                await asyncio.sleep(0.8)
                for selector in selectors:
                    try:
                        elem = await self.page.wait_for_selector(selector, timeout=5000)
                        if elem and await elem.is_visible(timeout=2000):
                            box = await elem.bounding_box()
                            if box and box['width'] > 200 and box['height'] > 20:
                                candidates.append(elem)
                                dprint(f"    候选(刷新): {selector}")
                                break
                    except Exception:
                        continue
            except Exception as e:
                iprint(f"  [错误] 页面刷新失败: {e}")

            if not candidates:
                # 第三轮刷新后仍未找到输入框 → 可能页面已跳转到登录/落地页
                iprint("  [检测] 刷新后仍未找到输入框，检查登录状态...")
                logged_in = await self.check_login_status()
                if not logged_in:
                    iprint("  [检测] 确认已退出登录，标记为未登录状态")
                    return None
                # 已登录但找不到输入框 → 可能是页面异常，再 reload 一次
                iprint("  [检测] 已登录但无输入框，再次刷新页面...")
                try:
                    await self.page.reload(timeout=30000)
                    await asyncio.sleep(1.5)
                    for selector in selectors:
                        try:
                            elem = await self.page.wait_for_selector(selector, timeout=5000)
                            if elem and await elem.is_visible(timeout=2000):
                                box = await elem.bounding_box()
                                if box and box['width'] > 200 and box['height'] > 20:
                                    candidates.append(elem)
                                    dprint(f"    候选(二次刷新): {selector}")
                                    break
                        except Exception:
                            continue
                except Exception as e:
                    iprint(f"  [错误] 二次刷新失败: {e}")

            if not candidates:
                return None

        iprint(f"  [OK] 自动选择输入框 [1]（共 {len(candidates)} 个候选）")
        return candidates[0]

    async def find_copy_buttons(self, input_element=None, min_y: float = None):
            """查找复制按钮 - 豆包专用版

            Args:
                input_element: 输入框元素
                min_y: 用户消息回显的Y坐标，复制按钮必须在此之下
            """
            try:
                # 使用豆包专用的查找方法
                return await self.find_doubao_copy_buttons(input_element, min_y=min_y)

            except Exception as e:
                eprint(f"  [错误] 查找复制按钮失败: {e}")
                return None

    async def find_doubao_copy_buttons(self, input_element=None, min_y: float = None):
        """豆包专用复制按钮查找方法 - 只查找输入框左上方

        Args:
            input_element: 输入框元素
            min_y: 用户消息回显的Y坐标，复制按钮必须在此之下（防止匹配历史响应）
        """
        eprint(f"\n[豆包专用] 开始查找复制按钮...")
        if min_y:
            eprint(f"  [限制] 只查找 Y > {min_y:.0f} 的按钮（防止匹配历史响应）")
        _find_start = time.time()

        # 获取输入框位置，定义统一约束
        input_box = None
        if input_element:
            try:
                input_box = await input_element.bounding_box()
            except Exception:
                pass
        db_x_min = input_box['x'] - 150      if input_box else None
        db_x_max = input_box['x'] + 300     if input_box else None
        db_y_min = (min_y + 50)             if min_y is not None else 0
        db_y_max = input_box['y'] - 5       if input_box else None
        if input_box:
            eprint(f"  [约束] X=[{db_x_min:.0f},{db_x_max:.0f}], Y=[{db_y_min:.0f},{db_y_max:.0f}]")

        # ===== 第一步（最优先）：历史坐标 elementFromPoint（O(1)）=====
        _t = time.time()
        try:
            best_coord = self.copy_finder.history.get_best_coord()
            if best_coord:
                target_x, target_y = best_coord
                eprint(f"  [历史] 尝试历史坐标 ({target_x:.0f}, {target_y:.0f})...")
                coord_ok = (input_box and
                            db_x_min <= target_x <= db_x_max and
                            db_y_min <= target_y <= db_y_max)
                if not coord_ok:
                    eprint(f"  [历史] 超出约束范围，跳过")
                else:
                    elem = await self.page.evaluate_handle(
                        f'() => document.elementFromPoint({target_x}, {target_y})')
                    if elem:
                        btn = elem.as_element()
                        box = await btn.bounding_box() if btn else None
                        if box:
                            # P1修复：验证元素含copy关键词，防止误命中无关元素
                            try:
                                combined = await self.page.evaluate("""(btn) => {
                                    return [btn.textContent||'',btn.getAttribute('aria-label')||'',btn.getAttribute('title')||'',btn.getAttribute('class')||''].join(' ').toLowerCase();
                                }""", btn)
                                if not any(k in combined for k in ['copy', '复制', '拷贝', 'content_copy']):
                                    eprint(f"  [历史] ⚠️ 不含copy关键词，清除历史坐标")
                                    self.copy_finder.history.history.clear()
                                else:
                                    eprint(f"  [历史] ✅ 命中 ({box['x']:.0f},{box['y']:.0f})")
                                    eprint(f"  [性能] 复制按钮查找耗时: {(time.time()-_find_start)*1000:.0f}ms（历史命中）")
                                    self.copy_finder.history.update_cache(btn, box)
                                    return btn
                            except Exception:
                                eprint(f"  [历史] ✅ 命中 ({box['x']:.0f},{box['y']:.0f})")
                                eprint(f"  [性能] 复制按钮查找耗时: {(time.time()-_find_start)*1000:.0f}ms（历史命中）")
                                self.copy_finder.history.update_cache(btn, box)
                                return btn
        except Exception as e:
            eprint(f"  [历史] 历史坐标查找失败: {e}")
        eprint(f"  [性能] 历史坐标耗时: {(time.time()-_t)*1000:.0f}ms（未命中）")

        # 基线 v1.1.1 优化：历史未命中时才滚动，避免历史命中仍花费 ~2.5s 滚动
        await self.copy_finder.scroll_to_bottom()

        # ===== Cycle 20: 缓存选择器快速路径（O(1) DOM 扫描，跳过全量扫描）=====
        if self._db_last_selector:
            try:
                _cached_btn = self.page.locator(self._db_last_selector).first
                if await _cached_btn.is_visible(timeout=100):
                    _box = await _cached_btn.bounding_box()
                    if _box and 10 <= _box['width'] <= 80 and 10 <= _box['height'] <= 80:
                        _cx = _box['x'] + _box['width'] / 2
                        _cy = _box['y'] + _box['height'] / 2
                        if input_box and (input_box['x'] - 100 <= _cx <= input_box['x'] + 300 and
                                          _cy <= input_box['y'] + 50):
                            eprint(f"  [缓存选择器] ✅ {self._db_last_selector} 命中 ({_box['x']:.0f},{_box['y']:.0f})")
                            return _cached_btn
            except Exception:
                self._db_last_selector = None

        # ===== 第二步：精确选择器（倒序+先 bbox 坐标过滤+再 is_visible）=====
        _t = time.time()
        try:
            db_fast_selectors = [
                'button[class*="copy"]',
                'button[aria-label*="copy"]',
                'button[title*="复制"]',
                '[class*="copy-btn"]',
                'button:has(.semi-icon-copy)',
            ]
            for db_sel in db_fast_selectors:
                try:
                    db_btns = await self.page.locator(db_sel).all()
                    if not db_btns:
                        continue
                    for btn in reversed(db_btns):
                        try:
                            box = await btn.bounding_box()
                            if not box:
                                continue
                            cx = box['x'] + box['width'] / 2
                            cy = box['y'] + box['height'] / 2
                            if input_box and not (db_x_min <= cx <= db_x_max and db_y_min <= cy <= db_y_max):
                                continue
                            if not await btn.is_visible(timeout=100):
                                continue
                            eprint(f"  [快速] ✅ 豆包专用命中: {db_sel}, X={box['x']:.0f}, Y={box['y']:.0f}")
                            eprint(f"  [性能] 豆包快速路径耗时: {(time.time()-_t)*1000:.0f}ms（命中）")
                            self._db_last_selector = db_sel  # 缓存成功选择器
                            return btn
                        except Exception:
                            continue
                except Exception:
                    continue
        except Exception as e:
            eprint(f"  [快速] 豆包快速路径失败: {e}")
        eprint(f"  [性能] 豆包快速路径耗时: {(time.time()-_t)*1000:.0f}ms（未命中，走完整查找）")

        # 输入框已在上方获取
        if not input_box:
            eprint("  [错误] 没有输入框位置信息")
            return None

        # ===== 第三步（JS直接定位）：在约束范围内取 Y 最大行 X 最小的 button（O(n)，无hover）=====
        _t = time.time()
        try:
            js_elem = await self.page.evaluate_handle(f"""() => {{
                const xMin = {db_x_min}, xMax = {db_x_max};
                const yMin = {db_y_min}, yMax = {db_y_max if db_y_max is not None else 99999};
                // 优先语义选择：含 copy 关键词的 button（O(1)，缩小候选集）
                const copyKeywords = ['copy', '复制', '拷贝', 'content_copy'];
                const allButtons = [...document.querySelectorAll('button')];
                const candidates = allButtons.filter(btn => {{
                    const r = btn.getBoundingClientRect();
                    if (r.width < 5 || r.height < 5) return false;
                    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
                    if (cx < xMin || cx > xMax || cy < yMin || cy > yMax) return false;
                    const combined = [
                        btn.textContent || '',
                        btn.getAttribute('aria-label') || '',
                        btn.getAttribute('title') || '',
                        btn.getAttribute('class') || ''
                    ].join(' ').toLowerCase();
                    return copyKeywords.some(k => combined.includes(k));
                }});
                // 无语义命中时返回 null，让下游步骤（JS语义 / hover验证）处理
                const pool = candidates;
                if (!pool.length) return null;
                pool.sort((a, b) => {{
                    const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
                    const ya = ra.top + ra.height / 2, yb = rb.top + rb.height / 2;
                    if (Math.abs(ya - yb) > 5) return yb - ya;  // Y 降序
                    return (ra.left + ra.width / 2) - (rb.left + rb.width / 2);  // 同行 X 升序
                }});
                const maxY = pool[0].getBoundingClientRect().top + pool[0].getBoundingClientRect().height / 2;
                const sameRow = pool.filter(b => {{
                    const r = b.getBoundingClientRect();
                    return Math.abs(r.top + r.height / 2 - maxY) <= 5;
                }});
                return sameRow[0];  // Y 最大行中 X 最小的按钮（=复制按钮）
            }}""")
            if js_elem:
                js_btn = js_elem.as_element()
                if js_btn:
                    js_box = await js_btn.bounding_box()
                    if js_box:
                        eprint(f"  [JS直接] ✅ 命中: X={js_box['x']:.0f}, Y={js_box['y']:.0f}")
                        eprint(f"  [性能] 豆包JS直接定位耗时: {(time.time()-_t)*1000:.0f}ms")
                        self.copy_finder.history.update_cache(js_btn, js_box)
                        # Cycle 20: 从JS元素生成选择器缓存
                        _db_gen_sel = await js_btn.evaluate('el => el.id ? "#" + CSS.escape(el.id) : "button." + [...el.classList].filter(c => !c.startsWith("_")).slice(0,2).map(c => CSS.escape(c)).join(".")')
                        if _db_gen_sel and _db_gen_sel != 'button.':
                            self._db_last_selector = _db_gen_sel
                        return js_btn
        except Exception as e:
            eprint(f"  [JS直接] 失败: {e}")
        eprint(f"  [性能] 豆包JS直接定位耗时: {(time.time()-_t)*1000:.0f}ms（未命中，走完整扫描）")

        # ===== 第三步补充（JS语义查询）：在约束范围内找含 copy 关键词的 button，无需 hover =====
        _t = time.time()
        try:
            js_semantic_elem = await self.page.evaluate_handle(f"""() => {{
                const xMin = {db_x_min}, xMax = {db_x_max};
                const yMin = {db_y_min}, yMax = {db_y_max if db_y_max is not None else 99999};
                const copyKeywords = ['copy', '复制', '拷贝', 'content_copy'];
                const all = [...document.querySelectorAll('button')];
                for (let i = all.length - 1; i >= 0; i--) {{
                    const btn = all[i];
                    const r = btn.getBoundingClientRect();
                    if (r.width < 5 || r.height < 5) continue;
                    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
                    if (cx < xMin || cx > xMax || cy < yMin || cy > yMax) continue;
                    const combined = [
                        btn.textContent || '',
                        btn.getAttribute('aria-label') || '',
                        btn.getAttribute('title') || '',
                        btn.getAttribute('class') || ''
                    ].join(' ').toLowerCase();
                    if (copyKeywords.some(k => combined.includes(k))) return btn;
                }}
                return null;
            }}""")
            if js_semantic_elem:
                js_sem_btn = js_semantic_elem.as_element()
                if js_sem_btn:
                    js_sem_box = await js_sem_btn.bounding_box()
                    if js_sem_box:
                        eprint(f"  [JS语义] ✅ 命中: X={js_sem_box['x']:.0f}, Y={js_sem_box['y']:.0f}")
                        eprint(f"  [性能] 豆包JS语义查询耗时: {(time.time()-_t)*1000:.0f}ms（命中）")
                        self.copy_finder.history.update_cache(js_sem_btn, js_sem_box)
                        # Cycle 20: 从JS元素生成选择器缓存
                        _db_sem_sel = await js_sem_btn.evaluate('el => el.id ? "#" + CSS.escape(el.id) : "button." + [...el.classList].filter(c => !c.startsWith("_")).slice(0,2).map(c => CSS.escape(c)).join(".")')
                        if _db_sem_sel and _db_sem_sel != 'button.':
                            self._db_last_selector = _db_sem_sel
                        return js_sem_btn
        except Exception as e:
            eprint(f"  [JS语义] 失败: {e}")
        eprint(f"  [性能] 豆包JS语义查询耗时: {(time.time()-_t)*1000:.0f}ms（未命中）")

        try:
            # input_box 已在上方获取，直接使用统一约束
            eprint(f"  [输入框位置] ({input_box['x']:.0f}, {input_box['y']:.0f}) 大小: {input_box['width']:.0f}x{input_box['height']:.0f}")

            # 统一搜索区域（复用已定义的 db_x_min/db_x_max/db_y_min/db_y_max）
            search_area = {
                'x_min': db_x_min,
                'x_max': db_x_max,
                'y_min': db_y_min,
                'y_max': db_y_max,
            }

            eprint(f"  [搜索区域] X=[{search_area['x_min']:.0f},{search_area['x_max']:.0f}], Y=[{search_area['y_min']:.0f},{search_area['y_max']:.0f}]")

            # 豆包特有的复制按钮选择器（只保留 button 标签，非 button 元素无法被点击）
            doubao_selectors = [
                'button[class*="copy"]',
                'button[class*="Copy"]',
                'button[aria-label*="copy"]',
                'button[title*="复制"]',
                'button:has(svg)',
                'button.w-fit',
                'button.rounded-4',
                'button.flex.cursor-pointer',
                'button',  # 最后兜底：所有 button（坐标约束已过滤）
            ]
            
            # 收集左上方区域的所有可能按钮
            area_buttons = []
            
            for selector in doubao_selectors:
                try:
                    elements = await self.page.locator(selector).all()
                    for elem in reversed(elements):  # 倒序：最后=最新消息
                        # 先用 bounding_box（无 timeout）做区域过滤，避免 N×100ms 累积
                        box = await elem.bounding_box()
                        if not box:
                            continue

                        # 不在区域内直接跳过，不调 is_visible（省去 N×100ms）
                        cx = box['x'] + box['width'] / 2
                        cy = box['y'] + box['height'] / 2
                        if not (search_area['x_min'] <= cx <= search_area['x_max'] and
                                search_area['y_min'] <= cy <= search_area['y_max']):
                            continue

                        if not await elem.is_visible(timeout=100):
                            continue
                            
                        # 计算到输入框左上角的距离
                        btn_center_x = box['x'] + box['width']/2
                        btn_center_y = box['y'] + box['height']/2
                        distance = ((btn_center_x - input_box['x'])**2 + 
                                   (btn_center_y - input_box['y'])**2)**0.5

                        # 获取元素信息用于判断
                        try:
                            # 尝试获取所有可能的提示信息
                            text = await elem.text_content() or ""
                            title = await elem.get_attribute('title') or ""
                            aria = await elem.get_attribute('aria-label') or ""
                            class_name = await elem.get_attribute('class') or ""

                            # 优先用静态属性判断（避免 hover+sleep 的开销）
                            copy_keywords = ['复制', 'copy', '拷贝', 'content_copy', 'copy-icon', '📋', '⎘']
                            static_text = (text + " " + title + " " + aria + " " + class_name).lower()
                            has_copy_static = any(k in static_text for k in copy_keywords)

                            # 仅在静态属性未命中时才获取 tooltip
                            tooltip_text = ""
                            if not has_copy_static:
                                try:
                                    # C68: 通过 aria-describedby 直接读取 Radix UI tooltip（O(1)，跳过 hover）
                                    # Doubao 各按钮有 aria-describedby="radix-:rbX:" 指向预渲染 tooltip 元素
                                    desc_tooltip = await elem.evaluate("""(btn) => {
                                        const descId = btn.getAttribute('aria-describedby');
                                        if (descId) {
                                            const el = document.getElementById(descId);
                                            if (el) return el.textContent || el.innerText || '';
                                        }
                                        // 备用: 检查 data-state="open" 的 tooltip
                                        const openTip = document.querySelector('[role="tooltip"][data-state="open"]');
                                        if (openTip) return openTip.textContent || '';
                                        return '';
                                    }""")
                                    if desc_tooltip:
                                        tooltip_text = desc_tooltip
                                        eprint(f"    [aria-describedby] {desc_tooltip}")
                                except Exception:
                                    pass

                                if not tooltip_text or not any(k in tooltip_text.lower() for k in ['复制', 'copy', '拷贝', 'content_copy']):
                                    try:
                                        # C69: aria-describedby 惰性渲染 → JS pointerenter 触发 Radix UI
                                        # Radix UI tooltip 在 pointerenter 前不渲染到 DOM（惰性渲染）
                                        # Playwright hover actionability 检查对此类按钮可能超时
                                        # 改用 JS 事件直接触发，绕过 Playwright 可操作性检查
                                        _desc_id = await elem.get_attribute('aria-describedby')
                                        if _desc_id:
                                            await elem.evaluate("""(btn) => {
                                                btn.dispatchEvent(new PointerEvent('pointerenter', { bubbles: true, cancelable: true }));
                                                btn.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true, cancelable: true }));
                                            }""")
                                            await asyncio.sleep(0.3)  # 等待 React/Radix UI 渲染 tooltip
                                            _js_tip = await self.page.evaluate("""(descId) => {
                                                const el = document.getElementById(descId);
                                                if (el) return el.textContent || el.innerText || '';
                                                const openTip = document.querySelector('[role="tooltip"][data-state="open"]');
                                                if (openTip) return openTip.textContent || '';
                                                return '';
                                            }""", _desc_id)
                                            if _js_tip and any(k in _js_tip.lower() for k in ['复制', 'copy', '拷贝', 'content_copy']):
                                                tooltip_text = _js_tip
                                                eprint(f"    [JS pointerenter] {_js_tip}")
                                            # 清理: 关闭 tooltip
                                            await elem.evaluate("""(btn) => {
                                                btn.dispatchEvent(new PointerEvent('pointerleave', { bubbles: true, cancelable: true }));
                                                btn.dispatchEvent(new MouseEvent('mouseleave', { bubbles: true, cancelable: true }));
                                            }""")
                                    except Exception as e:
                                        eprint(f"    [JS pointerenter] 失败: {e}")

                                if not tooltip_text or not any(k in tooltip_text.lower() for k in ['复制', 'copy', '拷贝', 'content_copy']):
                                    try:
                                        # 以上未命中 → 走 Playwright hover 路径（降级）
                                        # 先移除可能的高亮
                                        await self.page.evaluate("""
                                            () => {
                                                const labels = document.querySelectorAll('[id^="highlight-label-"]');
                                                labels.forEach(label => label.remove());
                                            }
                                        """)
                                        # 鼠标悬浮（C68: timeout 2000→1000；C70: force=True 绕过 actionability 检查）
                                        # Radix UI tooltip trigger 按钮可能因 CSS 动画/pointer-events 处理
                                        # 导致 Playwright actionability 检查超时（~7-10s/候选）
                                        # force=True 跳过可见性/稳定性/pointer-events 检查，直接执行 hover
                                        await elem.hover(timeout=1000, force=True)
                                        await asyncio.sleep(0.15)  # DB hover路径优化: 0.3→0.15

                                        # 获取悬浮提示（多种方式）
                                        # 方法1: 通过 evaluate 获取可能的提示元素
                                        tooltip_text = await self.page.evaluate("""() => {
                                            // 查找常见的提示元素
                                            const selectors = [
                                                '[role="tooltip"]',
                                                '.tooltip',
                                                '[class*="tooltip"]',
                                                '[class*="Tooltip"]',
                                                '.semi-tooltip',
                                                '.ant-tooltip',
                                                'div[class*="popover"]',
                                                'div[class*="Popover"]'
                                            ];

                                            for (const selector of selectors) {
                                                const tooltips = document.querySelectorAll(selector);
                                                for (const tip of tooltips) {
                                                    if (tip.offsetParent !== null) {
                                                        const text = tip.textContent || tip.innerText || '';
                                                        if (text.trim()) {
                                                            return text.trim();
                                                        }
                                                    }
                                                }
                                            }
                                            return '';
                                        }""")

                                        # 方法2: 如果没找到，尝试从元素属性获取
                                        if not tooltip_text:
                                            # 检查鼠标悬浮后属性是否变化
                                            new_title = await elem.get_attribute('title') or ""
                                            new_aria = await elem.get_attribute('aria-label') or ""

                                            if new_title and new_title != title:
                                                tooltip_text = new_title
                                            elif new_aria and new_aria != aria:
                                                tooltip_text = new_aria

                                        # 方法3: 尝试从父元素获取提示
                                        if not tooltip_text:
                                            parent = await elem.evaluateHandle('el => el.parentElement')
                                            if parent:
                                                parent_title = await parent.get_attribute('title') or ""
                                                parent_aria = await parent.get_attribute('aria-label') or ""
                                                if parent_title:
                                                    tooltip_text = parent_title
                                                elif parent_aria:
                                                    tooltip_text = parent_aria

                                    except Exception as e:
                                        eprint(f"    悬浮提示获取失败: {e}")
                                        tooltip_text = ""

                            # 调试输出
                            eprint(f"\n  [候选元素] 位置: ({box['x']:.0f}, {box['y']:.0f}) 距离: {distance:.0f}px")
                            if text.strip():
                                eprint(f"    文本: {text[:50]}")
                            if title:
                                eprint(f"    title: {title}")
                            if aria:
                                eprint(f"    aria-label: {aria}")
                            if class_name:
                                eprint(f"    class: {class_name[:80]}")
                            if tooltip_text:
                                eprint(f"    [悬浮提示] {tooltip_text}")

                            # 综合判断是否为复制按钮
                            all_text = (text + " " + title + " " + aria + " " + tooltip_text).lower()
                            copy_keywords = ['复制', 'copy', '拷贝', 'content_copy', 'copy-icon', '📋', '⎘']

                            is_copy = any(keyword in all_text for keyword in copy_keywords)

                            if is_copy:
                                eprint(f"    [OK] 检测到复制关键词!")

                            area_buttons.append({
                                'button': elem,
                                'distance': distance,
                                'box': box,
                                'is_copy': is_copy,
                                'tooltip': tooltip_text
                            })

                        except Exception as e:
                            eprint(f"    获取元素信息失败: {e}")
                            continue

                except Exception as e:
                    continue

            if not area_buttons:
                eprint("  [信息] 左上方区域未找到任何按钮")
                return None

            # 按 Y 降序（最靠下=最新消息），同 Y 按 X 升序（从左到右，第一个是复制按钮）
            area_buttons.sort(key=lambda x: (-x['box']['y'], x['box']['x']))

            eprint(f"\n  在左上方区域找到 {len(area_buttons)} 个按钮")
            copy_buttons = [b for b in area_buttons if b['is_copy']]
            eprint(f"  其中疑似复制按钮: {len(copy_buttons)} 个")

            # 优先选 is_copy=True 中 Y 最大（最靠下=最新消息）的按钮
            if copy_buttons:
                best = copy_buttons[0]  # 已按 Y 降序 X 升序，第一个即最靠下最左
                btn = best['button']
                # 确保返回的是 <button> 元素：若当前元素非 button，向上找祖先 button
                try:
                    tag = await btn.evaluate('el => el.tagName.toLowerCase()')
                    if tag != 'button':
                        ancestor = btn.locator('xpath=ancestor::button[1]')
                        if await ancestor.count() > 0:
                            btn = ancestor
                            box = await btn.bounding_box()
                            if box:
                                eprint(f"  [选中] 已升级到祖先 button: X={box['x']:.0f}, Y={box['y']:.0f}")
                except Exception:
                    pass
                eprint(f"  [选中] is_copy 最靠下按钮 Y={best['box']['y']:.0f}, 悬浮提示: {best.get('tooltip','')}")
                eprint(f"  [性能] 复制按钮查找耗时: {(time.time()-_find_start)*1000:.0f}ms（命中）")
                # Cycle 20: 从选中按钮生成选择器缓存
                try:
                    _db_sel = await btn.evaluate('el => el.id ? "#" + CSS.escape(el.id) : "button." + [...el.classList].filter(c => !c.startsWith("_")).slice(0,2).map(c => CSS.escape(c)).join(".")')
                    if _db_sel and _db_sel != 'button.':
                        self._db_last_selector = _db_sel
                except Exception:
                    pass
                return btn
                    # # 调试模式需要用户确认，非调试模式自动选择
                    # if DEBUG:
                    #     resp = input(f"\n 调试模式{DEBUG}   是否使用此按钮？(y/n/q-退出): ").strip().lower()
                    #     if resp == 'y':
                    #         return button
                    #     elif resp == 'q':
                    #         return None
                    # else:
                    #     # 非调试模式自动选择第一个检测到的复制按钮
                    #     return button
            
            eprint(f"\n  [信息] 未找到合适的复制按钮")
            eprint(f"  [性能] 复制按钮查找耗时: {(time.time()-_find_start)*1000:.0f}ms（未命中）")
            return None

        except Exception as e:
            eprint(f"  [错误] 查找复制按钮失败: {e}")
            return None


# ==================== Kimi Handler ====================

class KimiHandler(BaseHandler):
    """Kimi聊天平台处理器"""

    def __init__(self, page):
        super().__init__(page, "Kimi")
        self.copy_finder = CopyButtonFinder(page, "Kimi")

    async def check_login_status(self):
        """Kimi专用登录状态检查

        Kimi 页面结构（未登录时）：
        - 侧边栏底部有 div.not-login-container（文字"登录"）
        - div.user-info 存在但文字为"登录"
        - 侧边栏折叠时这些元素 x 为负数，但仍然存在于 DOM 中

        策略：
        1. 检查 class 含 "not-login" 的元素是否存在（不要求在视口内）→ 未登录
        2. 检查 user-info 区域文字是否为"登录"→ 未登录
        3. 正向确认：user-info 文字不是"登录"→ 已登录
        注意：Kimi 未登录时也有输入框，不能用输入框存在来判断已登录
        """
        iprint(f"\n[{self.platform_name}] 检查登录状态...")

        # 1. 最明确的信号：class 含 "not-login" 的元素存在 → 未登录
        # 即使侧边栏折叠（x<0），元素仍存在且 width/height > 0
        try:
            not_login = await self.page.locator('[class*="not-login"]').all()
            for elem in not_login:
                try:
                    box = await elem.bounding_box()
                    if box and box['width'] > 0 and box['height'] > 0:
                        iprint(f"  [发现] class含\"not-login\"的元素(x={box['x']:.0f})，未登录")
                        return False
                except:
                    continue
        except:
            pass

        # 2. 检查 user-info 区域的文字：如果文字是"登录"，说明未登录
        try:
            user_info_elems = await self.page.locator('[class*="user-info"]').all()
            for elem in user_info_elems:
                try:
                    text = await elem.text_content()
                    text = (text or '').strip()
                    if text in ('登录', '立即登录', '登录/注册'):
                        iprint(f"  [发现] user-info区域文字为\"{text}\"，未登录")
                        return False
                    # user-info 有内容且不是"登录" → 可能已登录（有用户名）
                    if text and text not in ('登录', '立即登录', '登录/注册'):
                        iprint(f"  [OK] user-info区域有用户信息 (\"{text[:20]}\")，已登录")
                        return True
                except:
                    continue
        except:
            pass

        # 3. 检查 button/a/div 中的登录文字（先读 text_content 快速过滤，仅对匹配项做昂贵的 is_visible 检查）
        try:
            btns = await self.page.locator('button, a, [role="button"]').all()
            for btn in btns:
                try:
                    text = await btn.text_content()
                    text = (text or '').strip()
                    if text in ('登录', '立即登录', '登录/注册', 'Log in', 'Sign in'):
                        if await btn.is_visible(timeout=100):
                            iprint(f"  [发现] 检测到登录按钮 (text=\"{text}\")，未登录")
                            return False
                except:
                    continue
        except:
            pass

        # 注意：Kimi 未登录时也有输入框，不能用输入框存在来判断已登录
        # 三个反向检测都没触发（未发现登录按钮/弹窗） → 默认认为已登录
        iprint("  [OK] 未检测到登录按钮，默认认为已登录")
        return True

    async def detect_login_popup(self):
        """检测 Kimi 提交后是否弹出了登录弹窗

        Kimi 的登录弹窗特征：
        - modal / dialog 覆盖层
        - 包含"登录""注册""微信扫码"等文字
        - class 含 modal/dialog/login 等关键词
        """
        popup_selectors = [
            '[class*="modal"]',
            '[class*="Modal"]',
            '[class*="dialog"]',
            '[class*="Dialog"]',
            '[role="dialog"]',
            '[class*="login-modal"]',
            '[class*="LoginModal"]',
            '[class*="auth"]',
            '[class*="Auth"]',
        ]
        for selector in popup_selectors:
            try:
                elems = await self.page.locator(selector).all()
                for elem in elems:
                    if not await elem.is_visible(timeout=500):
                        continue
                    text = await elem.text_content()
                    text = (text or '').strip()
                    # 弹窗内包含登录相关文字
                    if any(kw in text for kw in ['登录', '注册', '微信', '扫码', 'Log in', 'Sign in']):
                        iprint(f"  [Kimi] 检测到登录弹窗: {selector}")
                        return True
            except:
                continue

        # 也检查 iframe 形式的登录弹窗
        try:
            iframes = await self.page.locator('iframe').all()
            for iframe in iframes:
                if await iframe.is_visible(timeout=500):
                    src = await iframe.get_attribute('src') or ''
                    if any(kw in src.lower() for kw in ['login', 'auth', 'sso', 'passport']):
                        iprint(f"  [Kimi] 检测到登录iframe: {src[:80]}")
                        return True
        except:
            pass

        return False

    async def wait_for_login_after_submit(self, timeout=300):
        """Kimi专用：提交后触发的登录弹窗等待

        流程：
        1. 检测登录弹窗是否出现
        2. 提示用户完成登录
        3. 轮询等待弹窗消失 + 登录状态变为已登录
        """
        iprint("\n[Kimi] 检测提交后是否触发登录弹窗...")

        # 等待弹窗出现（最多5秒）
        popup_found = False
        for _ in range(10):
            if await self.detect_login_popup():
                popup_found = True
                break
            await asyncio.sleep(0.5)

        if not popup_found:
            iprint("  [Kimi] 未检测到登录弹窗，可能已登录")
            return True

        iprint("\n" + "="*60)
        iprint("[WARN]  Kimi 需要登录才能使用")
        iprint("   请在弹窗中完成登录（微信扫码 / 手机号）")
        iprint("="*60)

        start_time = time.time()
        while time.time() - start_time < timeout:
            await asyncio.sleep(2)

            # 弹窗消失 + 登录状态检查
            popup_still = await self.detect_login_popup()
            if not popup_still:
                # 弹窗消失了，再确认登录状态
                await asyncio.sleep(1)
                if await self.check_login_status():
                    elapsed = time.time() - start_time
                    iprint(f"  [OK] Kimi 登录成功！ (耗时: {elapsed:.1f}秒)")
                    return True

            elapsed = time.time() - start_time
            if int(elapsed) % 10 == 0:
                iprint(f"  [等待登录] 已等待 {elapsed:.1f}秒...")

        iprint(f"  [WARN] Kimi 登录超时 ({timeout}秒)")
        return False

    async def _find_sidebar_login_button(self):
        """查找 Kimi 左侧侧边栏底部的登录按钮

        Kimi 侧边栏打开时，底部有明显的"登录"按钮。
        特征：位于页面左侧（0 < x < 300），需要侧边栏展开才可见。
        如果 x 为负数说明侧边栏已折叠，按钮不可交互。
        """
        sidebar_login_selectors = [
            '[class*="not-login"]',
            'aside button:has-text("登录")',
            'aside a:has-text("登录")',
            'nav button:has-text("登录")',
            'nav a:has-text("登录")',
            '[class*="sidebar"] button:has-text("登录")',
            '[class*="sidebar"] a:has-text("登录")',
            '[class*="user-info"]:has-text("登录")',
            '[class*="user-info-container"]:has-text("登录")',
        ]

        for selector in sidebar_login_selectors:
            try:
                elems = await self.page.locator(selector).all()
                for elem in elems:
                    if not await elem.is_visible(timeout=500):
                        continue
                    box = await elem.bounding_box()
                    if not box:
                        continue
                    text = await elem.text_content()
                    text = (text or '').strip()
                    if '登录' not in text or '退出' in text:
                        continue
                    # 必须在可视区域内（x > 0 表示侧边栏已展开）
                    if box['x'] > 0 and box['x'] < 300 and box['width'] > 0 and box['height'] > 0:
                        iprint(f"  [Kimi] 找到侧边栏登录按钮: {selector} "
                               f"(x={box['x']:.0f}, y={box['y']:.0f}, text=\"{text[:20]}\")")
                        return elem
                    elif box['x'] <= 0:
                        iprint(f"  [Kimi] 登录按钮存在但在视口外(x={box['x']:.0f})，侧边栏未展开")
            except:
                continue

        return None

    async def _open_sidebar(self):
        """尝试打开 Kimi 的侧边栏

        左上角有"展开导航"按钮（门形图标），class="icon-button expand-btn"。
        位置：约 (19, 16)，大小 32x32。
        注意：页面可能有多个 expand-btn（展开/收起），需通过位置区分。
        """
        iprint("  [Kimi] 尝试展开侧边栏...")

        # 查找所有 expand-btn 或 icon-button，选左上角那个
        expand_selectors = [
            '.expand-btn',
            '[class*="expand-btn"]',
            '.icon-button.expand-btn',
        ]

        for selector in expand_selectors:
            try:
                all_btns = await self.page.locator(selector).all()
                for btn in all_btns:
                    if not await btn.is_visible(timeout=500):
                        continue
                    box = await btn.bounding_box()
                    if box and box['x'] < 80 and box['y'] < 80:
                        iprint(f"  [Kimi] 找到展开导航按钮: {selector} (x={box['x']:.0f}, y={box['y']:.0f})")
                        await btn.click()
                        await asyncio.sleep(1)
                        return True
            except:
                continue

        # 回退：在左上角区域找 class 含 icon-button 的小 DIV
        try:
            btns = await self.page.locator('.icon-button').all()
            for btn in btns:
                if not await btn.is_visible(timeout=300):
                    continue
                box = await btn.bounding_box()
                if box and box['x'] < 60 and box['y'] < 60 and box['width'] < 50:
                    iprint(f"  [Kimi] 找到左上角图标按钮 (x={box['x']:.0f}, y={box['y']:.0f})")
                    await btn.click()
                    await asyncio.sleep(1)
                    return True
        except:
            pass

        iprint("  [Kimi] 未找到展开导航按钮")
        return False

    async def wait_for_login(self, timeout=300):
        """Kimi专用：覆写基类方法

        Kimi 登录策略（按优先级）：
        1. 先尝试打开侧边栏 → 点击底部登录按钮
        2. 如果侧边栏打不开或无登录按钮 → 在输入框提交测试 prompt 触发登录弹窗
        完成登录后，主流程会刷新页面并重新提交正式 prompt。
        """
        login_triggered = False

        # === 策略1：尝试打开侧边栏，点击登录按钮 ===
        iprint("\n[Kimi] 策略1: 尝试通过侧边栏登录...")

        # 先检查侧边栏是否已展开
        sidebar_btn = await self._find_sidebar_login_button()
        if not sidebar_btn:
            # 侧边栏可能未展开，尝试展开
            opened = await self._open_sidebar()
            if opened:
                await asyncio.sleep(1)
                sidebar_btn = await self._find_sidebar_login_button()

        if sidebar_btn:
            try:
                await sidebar_btn.click(timeout=5000)
                await asyncio.sleep(1)
                iprint("  [Kimi] 已点击侧边栏登录按钮")
                login_triggered = True
            except Exception as e:
                iprint(f"  [Kimi] 侧边栏登录按钮点击失败: {e}")

        # === 策略2：通过提交 prompt 触发登录弹窗 ===
        if not login_triggered:
            iprint("\n[Kimi] 策略2: 通过提交 prompt 触发登录...")
            input_box = await self.find_input_box()
            if input_box:
                try:
                    await input_box.click()
                    await asyncio.sleep(0.3)
                    await self.fill_input(input_box, "你好")
                    await asyncio.sleep(0.3)
                    await self.page.keyboard.press('Enter')
                    iprint("  [Kimi] 已提交测试内容，等待登录弹窗...")
                    login_triggered = True
                    await asyncio.sleep(2)
                except Exception as e:
                    iprint(f"  [Kimi] 提交触发失败: {e}")
            else:
                iprint("  [Kimi] 未找到输入框")

        if not login_triggered:
            iprint("  [Kimi] 两种策略均失败，等待用户手动操作...")

        # === 等待用户完成登录 ===
        return await self._wait_for_login_completion(timeout)

    async def _wait_for_login_completion(self, timeout=300):
        """等待用户完成 Kimi 登录（通用等待逻辑）"""
        iprint("\n" + "="*60)
        iprint("[WARN]  请在浏览器中完成 Kimi 登录")
        iprint("   1. 微信扫码登录")
        iprint("   2. 或使用手机号登录")
        iprint("="*60)

        start_time = time.time()
        while time.time() - start_time < timeout:
            await asyncio.sleep(2)

            # 检查登录弹窗是否消失 + 登录状态
            popup_visible = await self.detect_login_popup()
            if not popup_visible:
                # 弹窗消失或不存在，检查登录状态
                if await self.check_login_status():
                    elapsed = time.time() - start_time
                    iprint(f"  [OK] Kimi 登录成功！ (耗时: {elapsed:.1f}秒)")
                    return True

            elapsed = time.time() - start_time
            if int(elapsed) % 10 == 0:
                iprint(f"  [等待登录] 已等待 {elapsed:.1f}秒...")

        iprint(f"  [WARN] Kimi 登录超时 ({timeout}秒)")
        return False

    async def find_input_box(self):
        """查找输入框，显示序号和高亮"""
        iprint(f"\n[{self.platform_name}] 定位输入框...")

        selectors = [
            'textarea[placeholder*="输入"]',
            'textarea[placeholder*="提问"]',
            '.chat-input textarea',
            '.input-area textarea',
            '[contenteditable="true"]',
            '[role="textbox"]',
            # Cycle 33: 扩展选择器 — kimi.com 可能使用更宽泛的类名
            'textarea:not([style*="display:none"]):not([style*="hidden"])',
            'div[contenteditable="true"]',
            '[class*="input"] textarea',
            '[class*="chat"] textarea',
            '[class*="editor"]',
            '[class*="inputarea"]',
            '[class*="input-area"]',
        ]

        # 优先：is_visible(timeout=100) 快速过滤，避免 wait_for 逐个等满 1000ms
        for selector in selectors:
            try:
                elem = self.page.locator(selector).first
                if not await elem.is_visible(timeout=100):
                    continue
                box = await elem.bounding_box()
                if box and box['width'] > 200 and box['height'] > 20:
                    iprint(f"  [OK] 找到输入框: {selector}")
                    return elem
            except:
                continue

        # 降级：等待渲染中的元素（页面刚加载时）
        for selector in selectors:
            try:
                elem = self.page.locator(selector).first
                await elem.wait_for(state="visible", timeout=2000)
                box = await elem.bounding_box()
                if box and box['width'] > 200 and box['height'] > 20:
                    iprint(f"  [OK] 找到输入框 (wait): {selector}")
                    return elem
            except:
                continue

        candidates = []
        for selector in selectors:
            elements = await self.page.locator(selector).all()
            for elem in elements:
                if await elem.is_visible(timeout=100):
                    box = await elem.bounding_box()
                    if box and box['width'] > 200 and box['height'] > 20:
                        candidates.append(elem)
                        dprint(f"    候选: {selector}")

        if not candidates:
            return None

        # 自动选择第一个
        iprint(f"  [OK] 找到 {len(candidates)} 个输入框候选，选择第一个")
        return candidates[0]

    async def find_copy_buttons(self, input_element=None, min_y: float = None):
        """Kimi专用复制按钮查找

        Args:
            input_element: 输入框元素
            min_y: 用户消息回显的Y坐标，复制按钮必须在此之下（防止匹配历史响应）

        Kimi页面结构：
        - 响应消息: div.segment.segment-assistant
        - 操作栏: div.segment-assistant-actions > div.segment-assistant-actions-content
        - 复制按钮: div.icon-button 内的 svg[name="Copy"]（不是 <button> 标签！）
        - 操作栏始终可见，无需 hover 触发
        - 5个图标：Copy, Refresh, Share, Like, Dislike
        """
        iprint(f"\n[{self.platform_name}] 开始查找复制按钮...")
        _find_start = time.time()

        # 获取输入框位置，定义统一约束
        input_box = None
        if input_element:
            try:
                input_box = await input_element.bounding_box()
            except Exception:
                pass
        ki_x_min = input_box['x'] - 50      if input_box else None
        ki_x_max = input_box['x'] + 300     if input_box else None
        ki_y_min = (min_y + 50)             if min_y is not None else 0
        ki_y_max = input_box['y'] + 50      if input_box else None  # 允许复制按钮在输入框略下方（输入框在底部时 -5 过严）
        if input_box:
            iprint(f"  [约束] X=[{ki_x_min:.0f},{ki_x_max:.0f}], Y=[{ki_y_min:.0f},{ki_y_max:.0f}]")

        # ===== 第一步（最优先）：历史坐标 elementFromPoint（O(1)）=====
        _t = time.time()
        try:
            best_coord = self.copy_finder.history.get_best_coord()
            if best_coord:
                target_x, target_y = best_coord
                iprint(f"  [历史] 尝试历史坐标 ({target_x:.0f}, {target_y:.0f})...")
                coord_ok = (input_box and
                            ki_x_min <= target_x <= ki_x_max and
                            ki_y_min <= target_y <= ki_y_max)
                if not coord_ok:
                    iprint(f"  [历史] 超出约束范围，跳过")
                else:
                    elem = await self.page.evaluate_handle(
                        f'() => document.elementFromPoint({target_x}, {target_y})')
                    if elem:
                        btn = elem.as_element()
                        box = await btn.bounding_box() if btn else None
                        if box:
                            # P1修复：验证元素含copy关键词，防止误命中无关元素
                            try:
                                combined = await self.page.evaluate("""(el) => {
                                    return [el.textContent||'',el.getAttribute('aria-label')||'',el.getAttribute('title')||'',el.getAttribute('name')||'',el.getAttribute('class')||''].join(' ').toLowerCase();
                                }""", btn)
                                if not any(k in combined for k in ['copy', '复制', '拷贝', 'content_copy']):
                                    iprint(f"  [历史] ⚠️ 不含copy关键词，清除历史坐标")
                                    self.copy_finder.history.history.clear()
                                else:
                                    iprint(f"  [历史] ✅ 命中 ({box['x']:.0f},{box['y']:.0f})")
                                    iprint(f"  [性能] 复制按钮查找耗时: {(time.time()-_find_start)*1000:.0f}ms（历史命中）")
                                    self.copy_finder.history.update_cache(btn, box)
                                    return btn
                            except Exception:
                                iprint(f"  [历史] ✅ 命中 ({box['x']:.0f},{box['y']:.0f})")
                                iprint(f"  [性能] 复制按钮查找耗时: {(time.time()-_find_start)*1000:.0f}ms（历史命中）")
                                self.copy_finder.history.update_cache(btn, box)
                                return btn
        except Exception as e:
            iprint(f"  [历史] 历史坐标查找失败: {e}")
        iprint(f"  [性能] 历史坐标耗时: {(time.time()-_t)*1000:.0f}ms（未命中）")

        # 历史未命中时强制滚动到底部，确保最新回复可见
        iprint(f"  [{self.platform_name}] 滚动到底部...")
        try:
            await self.page.evaluate("""
                () => {
                    window.scrollTo(0, document.documentElement.scrollHeight);
                    const containers = document.querySelectorAll(
                        '[class*="chat"], [class*="scroll"], [class*="conversation"], [class*="message-list"]'
                    );
                    containers.forEach(c => {
                        if (c.scrollHeight > c.clientHeight) {
                            c.scrollTop = c.scrollHeight;
                        }
                    });
                }
            """)
            await self.page.keyboard.press('End')
            await asyncio.sleep(0.5)
        except Exception as e:
            iprint(f"  [{self.platform_name}] 滚动失败（忽略）: {e}")

        # hover 助手响应区域，确保操作栏处于活跃状态
        try:
            assistant_areas = await self.page.locator('[class*="segment-assistant"]').all()
            if assistant_areas:
                last_area = assistant_areas[-1]
                if await last_area.is_visible(timeout=100):
                    await last_area.hover(timeout=500)
        except Exception:
            pass

        # ===== 方式A: 直接通过 svg[name="Copy"] 定位（倒序+首次命中即返回）=====
        try:
            copy_svgs = await self.page.locator('svg[name="Copy"]').all()
            if copy_svgs:
                ki_candidates = []
                for svg in copy_svgs:
                    try:
                        svg_box = await svg.bounding_box()
                        if not svg_box:
                            continue
                        cx = svg_box['x'] + svg_box['width'] / 2
                        cy = svg_box['y'] + svg_box['height'] / 2
                        if input_box and not (ki_x_min <= cx <= ki_x_max and ki_y_min <= cy <= ki_y_max):
                            continue
                        if not await svg.is_visible(timeout=50):
                            continue
                        in_assistant = await svg.evaluate(
                            'el => !!el.closest("[class*=\\"segment-assistant\\"]")')
                        if not in_assistant:
                            continue
                        ki_candidates.append({'svg': svg, 'cx': cx, 'cy': cy})
                    except Exception:
                        continue
                if ki_candidates:
                    # Y 最大（最靠下=最新消息），同 Y 按 X 升序（第一个是复制按钮）
                    ki_candidates.sort(key=lambda b: (-b['cy'], b['cx']))
                    best_svg = ki_candidates[0]['svg']
                    best_cx, best_cy = ki_candidates[0]['cx'], ki_candidates[0]['cy']
                    parent = best_svg.locator('xpath=ancestor::div[contains(@class,"icon-button")][1]')
                    if await parent.count() > 0 and await parent.is_visible(timeout=50):
                        box = await parent.bounding_box()
                        if box:
                            iprint(f"  [OK] 找到复制按钮（方式A）: X={box['x']:.0f}, Y={box['y']:.0f}")
                            iprint(f"  [性能] 方式A耗时: {(time.time()-_find_start)*1000:.0f}ms")
                            return parent
                    else:
                        iprint(f"  [OK] 找到复制按钮(svg，方式A): X={best_cx:.0f}, Y={best_cy:.0f}")
                        iprint(f"  [性能] 方式A耗时: {(time.time()-_find_start)*1000:.0f}ms")
                        return best_svg
        except Exception as e:
            iprint(f"  [方式A] svg[name=Copy] 查找失败: {e}")

        # ===== 方式B: 通过操作栏 class 定位（加坐标验证）=====
        try:
            actions = await self.page.locator('.segment-assistant-actions-content').all()
            if actions:
                action_bar = actions[-1]  # 最后一个（最新消息）
                if await action_bar.is_visible(timeout=100):
                    first_btn = action_bar.locator('.icon-button').first
                    if await first_btn.is_visible(timeout=100):
                        box = await first_btn.bounding_box()
                        if box:
                            cx = box['x'] + box['width'] / 2
                            cy = box['y'] + box['height'] / 2
                            if input_box and not (ki_x_min <= cx <= ki_x_max and ki_y_min <= cy <= ki_y_max):
                                iprint(f"  [方式B] 找到按钮但超出约束范围，跳过")
                            else:
                                iprint(f"  [OK] 找到复制按钮 (方式B): X={box['x']:.0f}, Y={box['y']:.0f}")
                                iprint(f"  [性能] 方式B耗时: {(time.time()-_find_start)*1000:.0f}ms")
                                return first_btn
        except Exception as e:
            iprint(f"  [方式B] 查找失败: {e}")

        # ===== 方式C: JS 扫描约束范围（fallback）=====
        iprint("  [WARN] Kimi专用方式未找到，JS扫描约束范围...")
        try:
            js_x_min = ki_x_min if ki_x_min is not None else 0
            js_x_max = ki_x_max if ki_x_max is not None else 9999
            js_y_min = ki_y_min if ki_y_min is not None else 0
            js_y_max = ki_y_max if ki_y_max is not None else 99999
            js_result = await self.page.evaluate_handle(f"""() => {{
                const xMin = {js_x_min}, xMax = {js_x_max};
                const yMin = {js_y_min}, yMax = {js_y_max};
                const all = [...document.querySelectorAll('svg[name="Copy"]')];
                for (let i = all.length - 1; i >= 0; i--) {{
                    const svg = all[i];
                    const inAssistant = !!svg.closest('[class*="segment-assistant"]');
                    if (!inAssistant) continue;
                    const rect = svg.getBoundingClientRect();
                    const cx = rect.left + rect.width / 2;
                    const cy = rect.top + rect.height / 2;
                    if (cx >= xMin && cx <= xMax && cy >= yMin && cy <= yMax && rect.width > 0) return svg;
                }}
                return null;
            }}""")
            if js_result:
                btn = js_result.as_element()
                if btn:
                    box = await btn.bounding_box()
                    if box:
                        iprint(f"  [OK] 方式C JS命中: X={box['x']:.0f}, Y={box['y']:.0f}")
                        iprint(f"  [性能] 方式C耗时: {(time.time()-_find_start)*1000:.0f}ms")
                        return btn
        except Exception as e:
            iprint(f"  [方式C] JS扫描失败: {e}")
        iprint(f"  [性能] 方式C耗时: {(time.time()-_find_start)*1000:.0f}ms（未命中）")

        # ===== 5. DOM 文本提取回退（直接读取最新响应文本）=====
        # Cycle 24: 新增 — 当所有 UI 选择器失效时，直接从 DOM 提取响应内容
        iprint("  [DOM回退] 尝试直接提取响应文本...")
        dom_selectors = [
            '[class*="segment-assistant"]',  # KM专用
            '[class*="segment-actions"]',
            '[data-role="assistant"]',
            '[class*="message"]:not([class*="user"])',
            '[class*="response"]',
            '[class*="content"]:not([class*="input"]):not([class*="header"])',
            'div[class*="chat"]',
        ]
        for sel in dom_selectors:
            try:
                last_elem = self.page.locator(sel).last
                # Cycle 34: 跳过 is_visible 检查 — 响应内容可能已在视口外，
                # 直接读 inner_text 后验长度即可，避免 ~300ms/selector 等待
                # Cycle 35: 添加 timeout=2000，非匹配选择器默认等 30s 会级联阻塞
                # Cycle 36: timeout=2000→300 — 17个选择器×2s=34s最坏情况，
                # 300ms足够判断元素不存在或未渲染，失败后快速fallthrough
                text = await last_elem.inner_text(timeout=150)
                if text and len(text.strip()) > 20:
                    self._pre_copied_content = text
                    iprint(f"  [DOM回退] ✅ 从 {sel} 提取响应: {len(text)} 字符")
                    iprint(f"  [性能] 复制按钮查找(DOM回退)耗时: {(time.time()-_find_start)*1000:.0f}ms")
                    try:
                        return await self.page.locator('body').first
                    except:
                        return None
            except Exception:
                continue

        iprint(f"  [DOM回退] 所有选择器均未提取到有效内容")

        # ===== 终极回退 — 页面级 JS 扫描所有可见文本 =====
        # Cycle 36: 当所有 DOM 选择器都失败时，通过 JS 扫描页面中所有可见文本节点
        iprint("  [DOM回退-终极] 扫描页面所有可见文本...")
        try:
            current_prompt = getattr(self, '_current_prompt', '') or ''
            body_text = await self.page.evaluate(f"""() => {{
                const walker = document.createTreeWalker(
                    document.body,
                    NodeFilter.SHOW_TEXT,
                    null,
                    false
                );
                let texts = [];
                let node;
                while (node = walker.nextNode()) {{
                    const text = node.textContent.trim();
                    if (text.length > 20) {{
                        const rect = node.parentElement?.getBoundingClientRect();
                        if (rect && rect.width > 100 && rect.height > 20) {{
                            texts.push({{text: text, len: text.length, y: rect.top}});
                        }}
                    }}
                }}
                texts.sort((a, b) => b.len - a.len);
                return texts.slice(0, 3).map(t => t.text).join('\\n---SEPARATOR---\\n');
            }}"""
            )
            if body_text:
                parts = body_text.split('\\n---SEPARATOR---\\n')
                for part in parts:
                    if part.strip() and (not current_prompt or current_prompt[:30] not in part):
                        self._pre_copied_content = part.strip()
                        iprint(f"  [DOM回退-终极] ✅ 页面扫描提取响应: {len(part.strip())} 字符")
                        iprint(f"  [性能] 复制按钮查找(终极回退)耗时: {(time.time()-_find_start)*1000:.0f}ms")
                        try:
                            return await self.page.locator('body').first
                        except:
                            return None
        except Exception as e:
            iprint(f"  [DOM回退-终极] 扫描失败: {e}")

        await self._save_debug_screenshot("copy_button_failed")
        return None


# ==================== 千问 Handler ====================

class QianwenHandler(BaseHandler):
    """通义千问聊天平台处理器"""

    def __init__(self, page):
        super().__init__(page, "千问")
        self.copy_finder = CopyButtonFinder(page, "千问")
        self._qw_last_selector = None  # Cycle 20: 上次成功的选择器缓存
        self._qw_markdown_action_sel = None  # Cycle 23: 缓存成功定位操作栏的选择器

    async def check_login_status(self):
        """千问专用登录状态检查

        千问特殊性：
        1. 未登录也有聊天输入框（匿名可用），不能靠输入框判断已登录
        2. 已登录页面可能有"退出登录"文字，不能靠搜索"登录"判断未登录
        3. 未登录时页面有独立的"登录"按钮（不含"退出"字样）

        策略：先排除"未登录"（检查独立登录按钮），再确认"已登录"（用户头像等）
        """
        iprint(f"\n[{self.platform_name}] 检查登录状态...")

        # ===== 1. 优先检查：是否有明确的独立"登录"按钮 → 未登录 =====
        # 千问未登录时左下角有"登录"按钮，排除"退出登录"等复合文字
        try:
            login_btn = self.page.locator('button:has-text("登录"):not(:has-text("退出"))').first
            if await login_btn.is_visible(timeout=1500):
                # 进一步确认：按钮文字应该是纯"登录"，不是"登录/注册"之类的导航
                btn_text = await login_btn.text_content()
                btn_text = (btn_text or '').strip()
                if btn_text == '登录' or btn_text == '登录/注册':
                    iprint(f"  [发现] 检测到独立登录按钮 (text=\"{btn_text}\")，未登录")
                    return False
        except:
            pass

        # 也检查链接形式的"登录"入口
        try:
            login_link = self.page.locator('a:has-text("登录"):not(:has-text("退出"))').first
            if await login_link.is_visible(timeout=500):
                link_text = await login_link.text_content()
                link_text = (link_text or '').strip()
                if '登录' in link_text and '退出' not in link_text and len(link_text) < 10:
                    iprint(f"  [发现] 检测到登录链接 (text=\"{link_text}\")，未登录")
                    return False
        except:
            pass

        # ===== 2. 正向确认：检查用户头像/信息区域（只有已登录才有）=====
        user_selectors = [
            '[class*="avatar"]',
            '[class*="Avatar"]',
            '[class*="user-info"]',
            '[class*="UserInfo"]',
            '[class*="profile"]',
        ]
        for selector in user_selectors:
            try:
                elems = await self.page.locator(selector).all()
                for elem in elems:
                    if await elem.is_visible(timeout=500):
                        iprint(f"  [OK] 检测到用户头像/信息区域，已登录")
                        return True
            except:
                continue

        # ===== 3. 辅助确认：检查聊天输入框存在（千问匿名也有，但至少说明页面正常）=====
        input_selectors = [
            'textarea[placeholder*="输入"]',
            'textarea[placeholder*="发送"]',
            'textarea[placeholder*="提问"]',
            'textarea[placeholder*="问"]',
            '[data-testid="chat-input"]',
            'div[contenteditable="true"]',
        ]
        has_input = False
        for selector in input_selectors:
            try:
                elem = self.page.locator(selector).first
                if await elem.is_visible(timeout=1000):
                    has_input = True
                    break
            except:
                continue

        if has_input:
            # 有输入框且没有登录按钮 → 认为已登录
            iprint("  [OK] 有聊天输入框且无登录按钮，已登录")
            return True

        # 默认认为已登录（与 DeepSeek 策略一致）
        iprint("  [OK] 未检测到明确的登录按钮，认为已登录")
        return True

    async def find_input_box(self):
        """查找千问输入框"""
        iprint(f"\n[{self.platform_name}] 定位输入框...")

        # 首选：JS 一次性查所有 contenteditable/textarea，取 Y 最大（最靠底部=输入框）
        # 日志确认：千问当前版本输入框是无特定 id/class 的 div[contenteditable="true"]
        # 用 JS 直接查比 Playwright 逐个 wait_for 快 100 倍（<50ms vs 14s）
        try:
            result = await self.page.evaluate("""() => {
                const elems = [
                    ...document.querySelectorAll('div[contenteditable="true"], textarea')
                ];
                let best = null;
                for (const el of elems) {
                    const r = el.getBoundingClientRect();
                    if (r.width > 200 && r.height > 20 && r.width < 2000) {
                        if (!best || r.y > best.y) {
                            best = { y: r.y, w: r.width, h: r.height };
                        }
                    }
                }
                return best;
            }""")
            if result:
                # 用 Playwright 定位同一个元素（取 Y 最大的那个）
                all_elems = await self.page.locator(
                    'div[contenteditable="true"], textarea'
                ).all()
                candidates = []
                for elem in all_elems:
                    try:
                        box = await elem.bounding_box()
                        if box and box['width'] > 200 and box['height'] > 20 and box['width'] < 2000:
                            candidates.append((box['y'], elem))
                    except:
                        continue
                if candidates:
                    candidates.sort(key=lambda c: -c[0])
                    iprint(f"  [OK] 找到输入框: contenteditable（Y={candidates[0][0]:.0f}，共{len(candidates)}个候选）")
                    return candidates[0][1]
        except Exception as e:
            iprint(f"  [JS快速路径] 失败: {e}")

        # 降级：精确选择器逐个尝试（千问历史版本或页面结构变化时的兜底）
        fallback_selectors = [
            '#search-input',
            'div[id*="input"]',
            'div[class*="chat-input"][contenteditable="true"]',
            'div[class*="input-area"][contenteditable="true"]',
            'div[class*="editor"][contenteditable="true"]',
            'div[contenteditable="true"][class*="input"]',
            'textarea[placeholder*="输入"]',
            'textarea[placeholder*="发送"]',
            'textarea[placeholder*="提问"]',
            'textarea[placeholder*="问"]',
            '[data-testid="chat-input"]',
            '.chat-input textarea',
            '#chat-input',
            'textarea:visible',
        ]
        for selector in fallback_selectors:
            try:
                elements = await self.page.locator(selector).all()
                for elem in elements:
                    if await elem.is_visible(timeout=100):
                        box = await elem.bounding_box()
                        if box and box['width'] > 200:
                            iprint(f"  [OK] 找到输入框（降级）: {selector}")
                            return elem
            except Exception:
                continue

        iprint("  [WARN] 未找到输入框，请检查页面是否已加载或需要登录")
        return None

    # 千问附件转换后的兜底 prompt
    QW_ATTACHMENT_FALLBACK_PROMPT = "请阅读附件后按附件要求进行回复。"
    # 只有原始文本超过此长度才检测附件转换（避免短文本误判）
    QW_ATTACHMENT_DETECTION_THRESHOLD = 500

    async def fill_input(self, input_element, text):
        """千问输入框填写 - 使用剪贴板粘贴，并检测附件转换

        千问前端会对粘贴的长文本自动转换为附件上传：
        - 粘贴后输入框内容被替换为千问默认 prompt（如"总结归纳文档的关键信息"）
        - 原始文本内容变成附件
        当检测到附件转换时，清空输入框并填入兜底 prompt 引导 LLM 阅读附件内容。

        检测策略（基于内容比对，不依赖 DOM 选择器）：
        - 只有原始文本 > 500 字符时才检测（避免短文本误判）
        - 粘贴后读取输入框内容
        - 如果内容长度远小于原始文本（<10%）且不以原始文本开头 → 附件转换
        - 此时多等一会让千问 JS 完成处理，再清空并填入兜底 prompt
        """
        # 保存当前 prompt，用于后续排除用户消息容器
        self._current_prompt = text

        try:
            # Use clipboard to paste (needed for QW attachment detection)
            clipboard_ok = ClipboardLock.copy_with_lock(text)
            if not clipboard_ok:
                iprint(f"  [千问] 剪贴板锁获取失败，尝试直接复制")
                try:
                    pyperclip.copy(text)
                except Exception as cb_err:
                    # Cycle 30: 多平台并发时 OpenClipboard 竞争导致全部失败
                    # Cycle 31: 跳过 BaseHandler.fill_input（\\n 触发单行提交），使用专用键盘输入
                    iprint(f"  [千问] 直接复制也失败 ({cb_err})，回退到键盘直接输入...")
                    fallback_ok = await self._qw_keyboard_fill(input_element, text)
                    if fallback_ok:
                        iprint(f"  [千问] 键盘回退输入成功")
                        return True
                    iprint(f"  [千问] 键盘回退也失败")
                    return False
            await input_element.click()
            await asyncio.sleep(0.3)
            # 全选清空后粘贴
            await self.page.keyboard.press("Control+a")
            await asyncio.sleep(0.1)
            await self.page.keyboard.press("Control+v")
            # Cycle 23: 按文本长度动态调整等待时间
            _txt_len = len(text.strip())
            if _txt_len > 1000:
                _qw_sleep = 1.5   # 长文本（有附件转换风险），保持原等待时间
            elif _txt_len > 500:
                _qw_sleep = 0.8   # 中等文本
            else:
                _qw_sleep = 0.5   # 短文本，快速粘贴即可
            await asyncio.sleep(_qw_sleep)

            # 验证内容：检测千问是否将粘贴内容转换为附件
            current = await self.get_input_value(input_element)
            current_stripped = (current or "").strip()
            text_stripped = text.strip()

            # 核心检测逻辑：检查输入框内容是否以原始文本开头
            if not current_stripped:
                # 输入框为空 → 粘贴失败
                # Cycle 30: 多平台并发时 OpenClipboard 竞争导致 pyperclip.copy() 全部失败
                # Cycle 31: 跳过 BaseHandler.fill_input（\n 触发单行提交），使用专用键盘输入
                iprint(f"  [千问] 粘贴后输入框为空，剪贴板可能被其他进程占用，回退到键盘直接输入...")
                fallback_ok = await self._qw_keyboard_fill(input_element, text)
                if fallback_ok:
                    iprint(f"  [千问] 键盘回退输入成功")
                    return True
                iprint(f"  [千问] 键盘回退也失败")
                return False

            # 检查内容是否匹配（输入框内容以原始文本开头）
            if current_stripped == text_stripped[:len(current_stripped)]:
                # 内容匹配 → 正常粘贴成功
                iprint(f"  [千问] 粘贴成功，长度: {len(current_stripped)}")
                return True

            # 内容不匹配，检查是否是附件转换
            # 简单规则：只有当原始文本足够长（> 1000字符）时才检测附件转换
            QW_ATTACHMENT_THRESHOLD = 1000  # 附件转换检测阈值

            if len(text_stripped) > QW_ATTACHMENT_THRESHOLD:
                # 原始文本较长但内容不匹配 → 疑似附件转换
                iprint(f"  [千问附件转换] 疑似附件转换（原始文本 {len(text_stripped)} 字 > {QW_ATTACHMENT_THRESHOLD} 阈值）")
                iprint(f"  [千问附件转换] 输入框当前: '{current_stripped}' ({len(current_stripped)}字)")
                iprint(f"  [千问附件转换] 原始prompt: {len(text_stripped)}字")

                # 再等一下确保千问 JS 完全处理完毕（默认 prompt 可能异步填入）
                await asyncio.sleep(1.0)

                # 重新读取（千问可能在这期间更新了输入框内容）
                current2 = await self.get_input_value(input_element)
                current2_stripped = (current2 or "").strip()
                if current2_stripped != current_stripped:
                    iprint(f"  [千问附件转换] 千问更新了输入框: '{current2_stripped}'")

                # 清空千问默认 prompt，填入我们的兜底 prompt
                iprint(f"  [千问附件转换] 填入兜底 prompt: {self.QW_ATTACHMENT_FALLBACK_PROMPT}")
                await input_element.click()
                await asyncio.sleep(0.2)
                await self.page.keyboard.press("Control+a")
                await asyncio.sleep(0.2)
                await self.page.keyboard.press("Backspace")
                await asyncio.sleep(0.3)
                # 使用 evaluate 直接设置值（比 press_sequentially 更可靠，不受千问 React 拦截）
                try:
                    await self.page.evaluate('''(el) => {
                        el.focus();
                        el.textContent = '';
                    }''', await input_element.element_handle())
                    await asyncio.sleep(0.1)
                except Exception:
                    pass
                await input_element.press_sequentially(self.QW_ATTACHMENT_FALLBACK_PROMPT, delay=30)
                await asyncio.sleep(0.5)

                # 验证兜底 prompt 是否写入成功
                final = await self.get_input_value(input_element)
                final_stripped = (final or "").strip()
                if self.QW_ATTACHMENT_FALLBACK_PROMPT in final_stripped:
                    iprint(f"  [附件转换] 兜底 prompt 写入成功")
                else:
                    # press_sequentially 也失败，用 JS 直接注入
                    iprint(f"  [附件转换] press_sequentially 未生效（当前: '{final_stripped}'），尝试 JS 注入")
                    try:
                        await self.page.evaluate('''(args) => {
                            const [selector, text] = args;
                            // 尝试通过 contenteditable 元素注入
                            const el = document.querySelector(selector) ||
                                       document.querySelector('[contenteditable="true"]') ||
                                       document.querySelector('textarea');
                            if (el) {
                                el.focus();
                                if (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') {
                                    el.value = text;
                                    el.dispatchEvent(new Event('input', {bubbles: true}));
                                } else {
                                    el.textContent = text;
                                    el.dispatchEvent(new Event('input', {bubbles: true}));
                                }
                            }
                        }''', ['[contenteditable="true"]', self.QW_ATTACHMENT_FALLBACK_PROMPT])
                        await asyncio.sleep(0.3)
                        iprint(f"  [千问附件转换] JS 注入完成")
                    except Exception as js_err:
                        iprint(f"  [千问附件转换] JS 注入失败: {js_err}")
                return True

            # 原始文本 <= 1000字符，内容不匹配也可能是正常情况，继续提交
            iprint(f"  [千问] 原始文本较短（{len(text_stripped)} 字 <= {QW_ATTACHMENT_THRESHOLD} 阈值），跳过附件转换检测，继续提交")
            return True

        except Exception as e:
            dprint(f"    填写失败: {e}")
            return False

    async def _qw_keyboard_fill(self, input_element, text, label="千问"):
        """千问专用键盘输入回退 — 替换 newlines 避免单行 contenteditable 触发提交

        QW 输入框是单行 contenteditable div，.type(text) 中的 \\n 会触发 Enter
        导致提交不完整内容。先 sanitize（\\n→空格），再用 keyboard.type 逐字符
        触发 React 合成事件。JS 直接注入作为第二回退（附件转换场景已验证有效）。
        """
        sanitized = text.replace('\r\n', ' ').replace('\n', ' ').replace('\r', ' ')
        iprint(f"  [{label}] 键盘输入回退 ({len(sanitized)} 字符, newlines→空格)")

        # 方法1: click + clear + keyboard.type (逐字符触发 React 合成事件)
        try:
            await input_element.click()
            await asyncio.sleep(0.2)
            await input_element.evaluate('el => { el.focus(); el.textContent = ""; }')
            await asyncio.sleep(0.1)
            await input_element.type(sanitized, delay=0)
            await asyncio.sleep(0.3)
            actual = await self.get_input_value(input_element)
            if actual and len(actual.strip()) > 0:
                iprint(f"  [{label}] 键盘输入成功, 长度: {len(actual.strip())}")
                return True
            iprint(f"  [{label}] 键盘输入后内容为空, 尝试 JS 注入")
        except Exception as e:
            iprint(f"  [{label}] 键盘输入异常: {e}")

        # 方法2: JS 直接注入 textContent + dispatchEvent
        # 已验证在千问 contenteditable 上有效（附件转换回退场景 line 5854-5894）
        try:
            await input_element.evaluate(
                '(el, t) => { el.focus(); el.textContent = t; '
                'el.dispatchEvent(new Event("input", {bubbles: true})); }',
                sanitized
            )
            await asyncio.sleep(0.3)
            actual = await self.get_input_value(input_element)
            if actual and len(actual.strip()) > 0:
                iprint(f"  [{label}] JS 注入成功, 长度: {len(actual.strip())}")
                return True
            iprint(f"  [{label}] JS 注入后内容仍为空")
        except Exception as e:
            iprint(f"  [{label}] JS 注入异常: {e}")

        return False

    async def find_copy_buttons(self, input_element=None, min_y: float = None):
        """千问专用复制按钮查找 — 优先通过下拉菜单"复制为Markdown"

        Args:
            input_element: 输入框元素，用于确定复制按钮位置约束
            min_y: 保留参数（兼容性），实际使用 input_element 计算约束

        千问页面结构：
        - 左侧边栏(X<256) + 主内容区(X>256)
        - 响应消息容器: div[class*="answerItem"]
        - 操作栏: answerItem 内 div.mt-4 区域，始终可见
        - 复制按钮旁有下拉箭头，点击后弹出菜单含"复制为Markdown"选项
        - 优先使用"复制为Markdown"以获取格式化内容

        位置约束：
        - 复制按钮Y坐标：输入框上方350px内
        - 复制按钮X坐标：输入框左上角X正负200px内
        """
        iprint(f"\n[{self.platform_name}] ========== 开始查找复制按钮 ==========")
        self._pre_copied_content = None  # 重置
        _find_start = time.time()

        # 获取输入框位置，定义统一约束
        input_box = None
        if input_element:
            try:
                input_box = await input_element.bounding_box()
                if input_box:
                    iprint(f"  [输入框位置] X={input_box['x']:.0f}, Y={input_box['y']:.0f}")
            except Exception as e:
                iprint(f"  [警告] 获取输入框位置失败: {e}")
        qw_x_min = input_box['x'] - 50      if input_box else None
        qw_x_max = input_box['x'] + 300     if input_box else None
        qw_y_min = (min_y + 50)             if min_y is not None else 0
        qw_y_max = input_box['y'] - 5       if input_box else None
        if input_box:
            iprint(f"  [约束] X=[{qw_x_min:.0f},{qw_x_max:.0f}], Y=[{qw_y_min:.0f},{qw_y_max:.0f}]")

        # ===== 第一步（最优先）：历史坐标 elementFromPoint（O(1)）=====
        # 放在滚动之前——页面上一步已完成强制滚动到底部，历史命中时可省去 scroll_to_bottom 的 ~2.5s
        _t = time.time()
        try:
            best_coord = self.copy_finder.history.get_best_coord()
            if best_coord:
                target_x, target_y = best_coord
                iprint(f"  [历史] 尝试历史坐标 ({target_x:.0f}, {target_y:.0f})...")
                coord_ok = (input_box and
                            qw_x_min <= target_x <= qw_x_max and
                            qw_y_min <= target_y <= qw_y_max)
                if not coord_ok:
                    iprint(f"  [历史] 超出约束范围，跳过")
                else:
                    elem = await self.page.evaluate_handle(
                        f'() => document.elementFromPoint({target_x}, {target_y})')
                    if elem:
                        btn = elem.as_element()
                        box = await btn.bounding_box() if btn else None
                        if box:
                            # P1修复：验证元素含copy关键词，防止误命中无关元素
                            try:
                                combined = await self.page.evaluate("""(btn) => {
                                    return [btn.textContent||'',btn.getAttribute('aria-label')||'',btn.getAttribute('title')||'',btn.getAttribute('class')||''].join(' ').toLowerCase();
                                }""", btn)
                                if not any(k in combined for k in ['copy', '复制', '拷贝', 'content_copy']):
                                    iprint(f"  [历史] ⚠️ 不含copy关键词，清除历史坐标")
                                    self.copy_finder.history.history.clear()
                                else:
                                    iprint(f"  [历史] ✅ 命中 ({box['x']:.0f},{box['y']:.0f})")
                                    iprint(f"  [性能] 历史命中耗时: {(time.time()-_find_start)*1000:.0f}ms")
                                    self.copy_finder.history.update_cache(btn, box)
                                    return btn
                            except Exception:
                                iprint(f"  [历史] ✅ 命中 ({box['x']:.0f},{box['y']:.0f})")
                                iprint(f"  [性能] 历史命中耗时: {(time.time()-_find_start)*1000:.0f}ms")
                                self.copy_finder.history.update_cache(btn, box)
                                return btn
        except Exception as e:
            iprint(f"  [历史] 历史坐标查找失败: {e}")
        iprint(f"  [性能] 历史坐标耗时: {(time.time()-_t)*1000:.0f}ms（未命中）")

        # ===== Cycle 20: 缓存选择器快速路径（O(1) DOM 扫描，跳过滚动 + 全量扫描）=====
        if self._qw_last_selector:
            try:
                _cached_btn = self.page.locator(self._qw_last_selector).first
                if await _cached_btn.is_visible(timeout=100):
                    _box = await _cached_btn.bounding_box()
                    if _box and 10 <= _box['width'] <= 80 and 10 <= _box['height'] <= 80:
                        _cx = _box['x'] + _box['width'] / 2
                        _cy = _box['y'] + _box['height'] / 2
                        if input_box and (qw_x_min <= _cx <= qw_x_max and qw_y_min <= _cy <= qw_y_max):
                            iprint(f"  [缓存选择器] ✅ {self._qw_last_selector} 命中 ({_box['x']:.0f},{_box['y']:.0f})")
                            self.copy_finder.history.save(_cx, _cy, {'source': 'qw_selector_cache'})
                            return _cached_btn
            except Exception as e:
                iprint(f"  [缓存选择器] 失效: {e}")
                self._qw_last_selector = None

        # ===== 历史未命中时强制滚动到底部，确保最新回复可见 =====
        iprint("  [滚动] 千问开始滚动到页面底部...")
        try:
            # 方式1: 多次滚动主窗口（Cycle 66: 2→1次，容器定位已有历史坐标+缓存选择器双重快速路径）
            for i in range(1):
                await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await asyncio.sleep(0.15)
            # 方式2: 滚动所有可滚动容器
            await self.page.evaluate("""
                () => {
                    const selectors = [
                        '[class*="scroll"]', '[class*="chat"]', '[class*="message"]',
                        '[class*="conversation"]', '[class*="content"]', 'main', 'article'
                    ];
                    selectors.forEach(sel => {
                        try {
                            document.querySelectorAll(sel).forEach(el => {
                                if (el.scrollHeight > el.clientHeight) {
                                    el.scrollTop = el.scrollHeight;
                                }
                            });
                        } catch(e) {}
                    });
                }
            """)
            # 方式3: End键（Cycle 20: sleep 0.5→0.3s）
            await self.page.keyboard.press('End')
            await asyncio.sleep(0.3)
            iprint("  [滚动] 千问滚动完成")
        except Exception as e:
            iprint(f"  [滚动] 千问滚动失败（忽略）: {e}")

        # ===== 1. 找到最新的响应容器（先 bounding_box 坐标过滤，再 is_visible）=====
        response_container = None

        container_selectors = [
            '[class*="chatItem"]',
            '[class*="chat-item"]',
            '[class*="messageItem"]',
            '[class*="message-item"]',
            '[class*="answerItem"]',
            '[class*="answer-item"]',
            '[class*="response"]',
            '[class*="message-content"]',
            '.chat-message.assistant',
            '[data-role="assistant"]',
            '[class*="conversation"] [class*="message"]:last-child',
            '[class*="dialog"] [class*="msg"]:last-child',
        ]

        # 获取当前 prompt（用于排除用户消息容器）
        current_prompt = getattr(self, '_current_prompt', '') or ''
        prompt_preview = current_prompt[:50] if current_prompt else ''

        iprint("  [步骤1] 查找响应容器...")
        if prompt_preview:
            iprint(f"  [排除] 将排除包含用户prompt的容器: '{prompt_preview}...'")
        for selector in container_selectors:
            try:
                elements = await self.page.locator(selector).all()
                valid_containers = []
                for elem in elements:
                    # 先 bounding_box 坐标过滤（不要求 is_visible，因为页面已滚动到底部）
                    box = await elem.bounding_box()
                    # 容器本身只需满足：主内容区(X>10)、宽度足够、Y在约束范围内
                    # Cycle 33: 放宽坐标过滤 — QW 新版 UI 响应容器可能靠左放置 (x=50~120)
                    # Cycle 35: 进一步放宽 — QW 新版 UI 容器可能 x=0~10（全宽布局）
                    if not box or box['x'] <= 10 or box['width'] <= 50:
                        continue
                    if input_box and box['y'] > qw_y_max:  # 容器底部超过输入框
                        continue
                    # Cycle 33: 不检查 is_visible — 响应流完成后页面已滚动到底部，
                    # 最新响应容器在视口外 but 仍然是有效的 DOM 节点
                    if box:
                            # 验证容器内容：排除包含用户 prompt 的容器
                            try:
                                text_content = await elem.inner_text()
                                # 如果容器文本完全等于用户 prompt，则是用户消息容器
                                if current_prompt and text_content.strip() == current_prompt.strip():
                                    iprint(f"  [排除] 跳过用户消息容器 (Y={box['y']:.0f})")
                                    continue
                                # 如果容器文本开头就是用户 prompt，也可能是用户消息
                                if current_prompt and text_content.strip().startswith(current_prompt.strip()):
                                    iprint(f"  [排除] 跳过疑似用户消息容器 (Y={box['y']:.0f})")
                                    continue
                            except:
                                pass
                            valid_containers.append({'elem': elem, 'y': box['y'], 'box': box})

                if valid_containers:
                    # 按Y坐标降序，选择最靠下（最新）的
                    valid_containers.sort(key=lambda c: c['y'], reverse=True)
                    response_container = valid_containers[0]['elem']
                    box = valid_containers[0]['box']
                    iprint(f"  [响应容器] ✓ 找到: {selector}")
                    iprint(f"             位置: X={box['x']:.0f}, Y={box['y']:.0f}, 尺寸: {box['width']:.0f}x{box['height']:.0f}")
                    break
                else:
                    iprint(f"  [响应容器] ✗ {selector}: 无有效容器")
            except Exception as e:
                iprint(f"  [响应容器] ✗ {selector}: {type(e).__name__}")
                continue

        if not response_container:
            iprint("  [错误] 未找到响应容器，尝试页面级Markdown复制...")
            md_content = await self._try_copy_as_markdown(None, max_y=qw_y_max)
            if md_content:
                self._pre_copied_content = md_content
                iprint(f"  [OK] 已通过页面级'复制为Markdown'获取内容: {len(md_content)} 字符")
                iprint(f"  [性能] 复制按钮查找(Markdown)耗时: {(time.time()-_find_start)*1000:.0f}ms")
                try:
                    return await self.page.locator('body').first
                except:
                    return None
            iprint("  [错误] 页面级Markdown复制也失败，尝试页面级查找...")
            page_level_result = await self._find_copy_button_page_level(input_element, min_y=min_y, input_box=input_box)
            if page_level_result:
                return page_level_result
            # Cycle 36: 页面级查找也失败时，继续执行 DOM 回退（fallthrough 到步骤5/5b/5c）
            iprint("  [错误] 页面级查找也失败，继续 DOM 回退...")
            # 强制滚动到底部确保最新内容可见
            try:
                await self.page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
                await asyncio.sleep(0.5)
            except Exception:
                pass

        # ===== 2. 尝试"复制为Markdown"（完成整个复制操作并缓存结果）=====
        md_content = await self._try_copy_as_markdown(response_container, max_y=qw_y_max)
        if md_content:
            self._pre_copied_content = md_content
            iprint(f"  [OK] 已通过'复制为Markdown'获取内容: {len(md_content)} 字符")
            iprint(f"  [性能] 复制按钮查找(Markdown)耗时: {(time.time()-_find_start)*1000:.0f}ms")
            # 返回 response_container 作为占位（不会被实际点击，因为主流程会优先检查 _pre_copied_content）
            return response_container

        # ===== 3. 回退：直接找普通复制按钮（多种选择器）=====
        iprint("  [回退] 尝试直接复制按钮...")
        copy_selectors = [
            'div.cursor-pointer',
            'button[class*="copy"]',
            '[class*="copy-btn"]',
            '[aria-label*="复制"]',
            '[title*="复制"]',
            'button:has(svg)',
            'div:has(svg)',      # 千问新版操作图标为 div 包裹 svg
            'span:has(svg)',
            '[role="button"]:has(svg)',
        ]

        for selector in copy_selectors:
            try:
                copy_elements = await response_container.locator(selector).all()
                if copy_elements:
                    # 收集所有可见的，按Y坐标排序
                    valid_buttons = []
                    for elem in copy_elements:
                        if await elem.is_visible(timeout=300):
                            box = await elem.bounding_box()
                            if box and box['x'] > 200:
                                # 谨慎增量 v1.1.3：增加 Y 约束，防止命中历史消息中的按钮
                                if input_box and box['y'] > qw_y_max:
                                    continue
                                valid_buttons.append({'elem': elem, 'y': box['y'], 'x': box['x']})

                    if valid_buttons:
                        valid_buttons.sort(key=lambda b: (-b['y'], b['x']))
                        best = valid_buttons[0]
                        iprint(f"  [OK] 找到复制按钮({selector}): X={best['x']:.0f}, Y={best['y']:.0f}")
                        iprint(f"  [性能] 复制按钮查找(直接)耗时: {(time.time()-_find_start)*1000:.0f}ms")
                        self._qw_last_selector = selector  # 缓存成功选择器
                        return best['elem']
            except:
                continue

        # ===== 4. 页面级查找 =====
        iprint("  [回退] 容器内未找到，尝试页面级查找...")
        result = await self._find_copy_button_page_level(input_element, input_box=input_box)
        iprint(f"  [性能] 复制按钮查找耗时: {(time.time()-_find_start)*1000:.0f}ms")
        if result:
            return result

        # ===== 5. 如果已找到响应容器，直接从容器提取文本（快速路径，避免17选择器循环）=====
        # Cycle 66: 将容器提取提前到 DOM 选择器循环之前 — 当 response_container 已定位
        # 时，容器 inner_text 提取仅需 ~1 次 DOM 操作，跳过 17 选择器 × 150ms 的最坏情况 ~2.5s
        if response_container:
            try:
                text = await response_container.inner_text()
                if text and len(text.strip()) > 20:
                    self._pre_copied_content = text
                    iprint(f"  [DOM回退-容器] ✅ 从已定位的响应容器提取: {len(text)} 字符")
                    iprint(f"  [性能] 复制按钮查找(容器回退)耗时: {(time.time()-_find_start)*1000:.0f}ms")
                    try:
                        return await self.page.locator('body').first
                    except:
                        return None
            except Exception as e:
                iprint(f"  [DOM回退-容器] 提取失败: {e}")

        # ===== 5a. DOM 文本提取回退（容器快速路径失败时的后备）=====
        # Cycle 22: 新增 — 当所有 UI 选择器失效时，直接从 DOM 提取响应内容
        # 参考 GPT handler 的 data-message-author-role 回退模式
        iprint("  [DOM回退] 尝试直接提取响应文本...")
        dom_selectors = [
            '[class*="segment-assistant"]',  # KM专用
            '[class*="segment-actions"]',  # KM操作栏
            '[class*="answerItem"]',
            '[class*="answer-item"]',
            '[class*="chatItem"]',
            '[class*="chat-item"]',
            '[class*="messageItem"]',
            '[data-role="assistant"]',
            '[class*="response"]',
            '[class*="content"]:not([class*="input"]):not([class*="header"])',
            'div[class*="message"]:not([class*="user"]):not([class*="input"])',
            # Cycle 33: QW专用DOM选择器 — 千问新版页面结构
            '[class*="assistant"]',
            '[class*="result"]',
            '[class*="answer"]',
            '[class*="reply"]',
            '[class*="conversation"]',
            '[class*="dialog"]',
            # Cycle 35: QW新版页面补充选择器
            '[class*="output"]',
            '[class*="generation"]',
            '[class*="completion"]',
            '[class*="stream"]',
            '[class*="assistant"] div:not([class*="input"]):not([class*="header"])',
            # 通用回退：页面中所有大段文本块
            'div[class*="text"]:not([class*="input"]):not([class*="header"]):not([class*="footer"])',
        ]
        for sel in dom_selectors:
            try:
                last_elem = self.page.locator(sel).last
                # Cycle 34: 跳过 is_visible 检查 — 响应内容可能已在视口外，
                # 直接读 inner_text 后验长度即可，避免 ~300ms/selector 等待
                # Cycle 36: timeout=2000→300 — 17个选择器×2s=34s最坏情况，
                # 300ms足够判断元素不存在或未渲染，失败后快速fallthrough
                text = await last_elem.inner_text(timeout=150)
                if text and len(text.strip()) > 20:
                    self._pre_copied_content = text
                    iprint(f"  [DOM回退] ✅ 从 {sel} 提取响应: {len(text)} 字符")
                    iprint(f"  [性能] 复制按钮查找(DOM回退)耗时: {(time.time()-_find_start)*1000:.0f}ms")
                    try:
                        return await self.page.locator('body').first
                    except:
                        return None
            except Exception:
                continue

        # ===== 5b. Cycle 36: 终极回退 — 页面级 JS 扫描所有可见文本 =====
        # 当所有 DOM 选择器和容器都失败时，通过 JS 扫描页面中所有可见文本节点，
        # 排除用户 prompt，找到最大文本块
        iprint("  [DOM回退-终极] 扫描页面所有可见文本...")
        try:
            current_prompt = getattr(self, '_current_prompt', '') or ''
            body_text = await self.page.evaluate(f"""() => {{
                const walker = document.createTreeWalker(
                    document.body,
                    NodeFilter.SHOW_TEXT,
                    null,
                    false
                );
                let texts = [];
                let node;
                while (node = walker.nextNode()) {{
                    const text = node.textContent.trim();
                    if (text.length > 20) {{
                        const rect = node.parentElement?.getBoundingClientRect();
                        if (rect && rect.width > 100 && rect.height > 20) {{
                            texts.push({{
                                text: text,
                                len: text.length,
                                y: rect.top
                            }});
                        }}
                    }}
                }}
                // 按长度降序
                texts.sort((a, b) => b.len - a.len);
                return texts.slice(0, 3).map(t => t.text).join('\\n---SEPARATOR---\\n');
            }}"""
            )
            if body_text:
                # 排除用户 prompt，取最长段落
                parts = body_text.split('\\n---SEPARATOR---\\n')
                for part in parts:
                    if part.strip() and (not current_prompt or current_prompt[:30] not in part):
                        self._pre_copied_content = part.strip()
                        iprint(f"  [DOM回退-终极] ✅ 页面扫描提取响应: {len(part.strip())} 字符")
                        iprint(f"  [性能] 复制按钮查找(终极回退)耗时: {(time.time()-_find_start)*1000:.0f}ms")
                        try:
                            return await self.page.locator('body').first
                        except:
                            return None
        except Exception as e:
            iprint(f"  [DOM回退-终极] 扫描失败: {e}")

        iprint(f"  [DOM回退] 所有选择器均未提取到有效内容")
        await self._save_debug_screenshot("copy_button_failed")
        return None

    async def _save_debug_screenshot(self, reason: str):
        """保存调试截图"""
        try:
            from datetime import datetime
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            screenshot_path = f"debug_{self.platform_name}_{reason}_{timestamp}.png"
            await self.page.screenshot(path=screenshot_path)
            iprint(f"  [DEBUG] 已保存诊断截图: {screenshot_path}")
        except Exception as e:
            iprint(f"  [DEBUG] 保存截图失败: {e}")

    async def _find_copy_button_page_level(self, input_element=None, min_y: float = None, input_box: dict = None):
        """页面级复制按钮查找（统一坐标约束，无扩展回退）"""
        iprint("  [页面级] 开始查找...")

        # 先滚动到底部
        try:
            await self.page.evaluate("""
                () => {
                    window.scrollTo(0, document.documentElement.scrollHeight);
                    const containers = document.querySelectorAll('[class*="chat"], [class*="scroll"], [class*="message"]');
                    containers.forEach(c => { if (c.scrollHeight > c.clientHeight) c.scrollTop = c.scrollHeight; });
                }
            """)
            await asyncio.sleep(0.3)
        except:
            pass

        # 统一约束
        x_min = input_box['x'] - 50      if input_box else None
        x_max = input_box['x'] + 300     if input_box else None
        y_min = (min_y + 50)             if min_y is not None else 0
        y_max = input_box['y'] - 5       if input_box else None
        if input_box:
            iprint(f"  [页面级] 约束: X=[{x_min:.0f},{x_max:.0f}], Y=[{y_min:.0f},{y_max:.0f}]")

        page_selectors = [
            '[class*="copy"]',
            '[aria-label*="复制"]',
            '[title*="复制"]',
            'button:has-text("复制")',
            'button:has(svg[class*="copy"])',
            'button:has(svg[class*="Copy"])',
            'div:has(svg[class*="copy"])',
            'div:has(svg[class*="Copy"])',
            'span:has(svg[class*="copy"])',
            'span:has(svg[class*="Copy"])',
            'svg[class*="copy"]',
            'svg[class*="Copy"]',
            '[class*="action"] svg',
            '[class*="Action"] svg',
        ]

        for selector in page_selectors:
            try:
                elements = await self.page.locator(selector).all()
                valid_buttons = []
                for elem in elements:
                    box = await elem.bounding_box()
                    if not box or box['width'] >= 200:
                        continue
                    cx = box['x'] + box['width'] / 2
                    cy = box['y'] + box['height'] / 2
                    if input_box and not (x_min <= cx <= x_max and y_min <= cy <= y_max):
                        continue
                    if not await elem.is_visible(timeout=100):
                        continue
                    valid_buttons.append({'elem': elem, 'y': cy, 'x': cx})

                if valid_buttons:
                    valid_buttons.sort(key=lambda b: (-b['y'], b['x']))
                    best = valid_buttons[0]
                    iprint(f"  [OK] 页面级找到复制按钮({selector}): Y={best['y']:.0f}, X={best['x']:.0f}")
                    try:
                        self.copy_finder.history.save(best['x'], best['y'], {'source': 'qw_page'})
                    except Exception:
                        pass
                    return best['elem']
            except:
                continue

        iprint(f"  [页面级] 约束范围内未找到复制按钮")
        return None

    async def _try_copy_as_markdown(self, response_container, max_y=None):
        """通过下拉菜单完成"复制为Markdown"操作并返回剪贴板内容

        完成整个复制流程：点击下拉箭头 → 点击菜单项 → 读取剪贴板。
        不返回元素（因为弹出菜单会消失），直接返回内容字符串。

        Returns:
            str: 剪贴板内容（Markdown 格式），失败返回 None
        """
        try:
            locator_root = response_container if response_container else self.page

            # ===== Cycle 23: 缓存选择器快速命中 =====
            if self._qw_markdown_action_sel:
                try:
                    cached_divs = await locator_root.locator(self._qw_markdown_action_sel).all()
                    if cached_divs:
                        copy_divs = cached_divs
                        iprint(f"  [下拉] 缓存命中: {self._qw_markdown_action_sel}")
                    else:
                        self._qw_markdown_action_sel = None
                except Exception:
                    self._qw_markdown_action_sel = None

            if not self._qw_markdown_action_sel:
                # 找操作栏中的可点击元素（千问不同版本用不同 class，兼容多种写法）
                action_bar_selectors = [
                'div.cursor-pointer',
                '[class*="action"] div',
                '[class*="toolbar"] div',
                '[class*="footer"] div',
                '[class*="operation"] div',
                'div[role="button"]',
                'span[role="button"]',
            ]
            copy_divs = []
            for sel in action_bar_selectors:
                try:
                    found = await locator_root.locator(sel).all()
                    if found:
                        copy_divs = found
                        self._qw_markdown_action_sel = sel
                        iprint(f"  [下拉] 找到操作栏元素（选择器: {sel}）: {len(found)} 个")
                        break
                except Exception:
                    continue
            if not copy_divs:
                iprint("  [下拉] 未找到操作栏元素")
                return None

            # ===== 找到下拉箭头 =====
            dropdown_trigger = None

            # 方式A：遍历 cursor-pointer，找含下拉特征的小元素
            for i, div in enumerate(copy_divs):
                try:
                    if not await div.is_visible(timeout=300):
                        continue
                    box = await div.bounding_box()
                    if not box or box['x'] < 250:
                        continue
                    # 谨慎增量 v1.1.3：增加 Y 约束，防止选中历史消息的下拉箭头
                    if max_y is not None and box['y'] > max_y:
                        continue
                    inner_html = await div.inner_html()
                    lower_html = inner_html.lower()
                    # 下拉箭头特征：含三角/箭头SVG，或尺寸很小
                    if any(kw in lower_html for kw in ['arrow', 'dropdown', 'expand', 'chevron',
                                                        'caret', 'polyline', 'triangle',
                                                        'm7.41', 'm16.59', 'rotate']):
                        dropdown_trigger = div
                        iprint(f"  [下拉] 通过SVG特征找到下拉箭头 (第{i}个)")
                        break
                    # 宽度很小（< 30px）的按钮可能是下拉箭头
                    if box['width'] < 30 and box['height'] < 30:
                        dropdown_trigger = div
                        iprint(f"  [下拉] 通过小尺寸找到下拉箭头 (第{i}个, {box['width']:.0f}x{box['height']:.0f})")
                        break
                except:
                    continue

            # 方式B：第1个是复制图标，第2个通常是下拉箭头
            if not dropdown_trigger and len(copy_divs) >= 2:
                candidate = copy_divs[1]
                try:
                    if await candidate.is_visible(timeout=300):
                        box = await candidate.bounding_box()
                        if box and box['x'] > 250:
                            # 谨慎增量 v1.1.3：增加 Y 约束，防止选中历史消息的下拉箭头
                            if max_y is not None and box['y'] > max_y:
                                pass
                            else:
                                dropdown_trigger = candidate
                                iprint(f"  [下拉] 使用第2个 cursor-pointer 作为下拉箭头")
                except:
                    pass

            # 方式C：查找 aria-haspopup 或 dropdown 类
            if not dropdown_trigger:
                try:
                    dd = locator_root.locator('[aria-haspopup], [class*="dropdown"], [class*="Dropdown"]').first
                    if await dd.is_visible(timeout=500):
                        dropdown_trigger = dd
                        iprint(f"  [下拉] 通过 aria-haspopup 找到下拉触发器")
                except:
                    pass

            if not dropdown_trigger:
                iprint("  [下拉] 未找到下拉箭头")
                return None

            # 基线 v1.1.1 修复：保存下拉箭头坐标，供下次历史命中快速定位
            try:
                dd_box = await dropdown_trigger.bounding_box()
                if dd_box:
                    self.copy_finder.history.save(
                        dd_box['x'] + dd_box['width']/2,
                        dd_box['y'] + dd_box['height']/2,
                        platform='QW'
                    )
            except Exception:
                pass

            # ===== 点击下拉箭头并立即查找菜单项 =====
            # 获取跨进程剪贴板锁，整个"清空→点击→等待→读取"作为原子操作
            iprint("[剪贴板锁] 等待获取剪贴板互斥锁（下拉Markdown）...")
            ClipboardLock.acquire(timeout=60)
            iprint("[剪贴板锁] 已获取剪贴板互斥锁")
            try:
                try:
                    pyperclip.copy('')
                except Exception as clip_err:
                    iprint(f"  [警告] 清空剪贴板失败: {clip_err}，继续尝试...")
                await dropdown_trigger.click()
                iprint("  [下拉] 已点击下拉箭头，等待菜单...")

                # 在页面级查找"复制为Markdown"菜单项（定义在轮询前，供轮询检测使用）
                menu_selectors = [
                    'text=复制为Markdown',
                    'text=复制为 Markdown',
                    ':text("复制为Markdown")',
                    '[role="menuitem"]:has-text("Markdown")',
                    '[class*="menu"] >> text=Markdown',
                    '[class*="Menu"] >> text=Markdown',
                    '[role="menu"] >> text=Markdown',
                    'li:has-text("Markdown")',
                ]

                # 轮询等待下拉菜单出现（替代固定0.8s，通常~150ms即可出现）
                menu_ready = False
                for _ in range(10):
                    await asyncio.sleep(0.1)
                    for sel in menu_selectors[:3]:
                        try:
                            if await self.page.locator(sel).first.is_visible(timeout=50):
                                menu_ready = True
                                break
                        except:
                            continue
                    if menu_ready:
                        break
                if not menu_ready:
                    await asyncio.sleep(0.3)  # 保险等待

                md_option = None
                for sel in menu_selectors:
                    try:
                        option = self.page.locator(sel).first
                        if await option.is_visible(timeout=800):
                            md_option = option
                            iprint(f"  [下拉] 找到菜单项: {sel}")
                            break
                    except:
                        continue

                if not md_option:
                    iprint("  [下拉] 菜单中未找到'复制为Markdown'选项，关闭菜单")
                    await self.page.keyboard.press("Escape")
                    await asyncio.sleep(0.3)
                    return None

                # ===== 立即点击"复制为Markdown"并读取剪贴板 =====
                await md_option.click()
                iprint("  [下拉] 已点击'复制为Markdown'")

                # 轮询等待浏览器异步写剪贴板（每200ms检查，有内容立即释放锁）
                content = None
                for _ in range(10):  # 最多等2s（10 × 200ms），Cycle 24 回退: 5→10 还原
                    await asyncio.sleep(0.2)
                    c = pyperclip.paste()
                    if c and c.strip():
                        content = c
                        break

                if content and len(content.strip()) > 0:
                    # 验证内容不是用户 prompt（防止并发冲突）
                    current_prompt = getattr(self, '_current_prompt', '') or ''
                    if current_prompt and content.strip() == current_prompt.strip():
                        iprint("  [下拉] 警告：读取到的是用户prompt，可能是并发冲突")
                        # 重试一次（仍持锁）
                        await asyncio.sleep(0.5)
                        content = pyperclip.paste()
                        if content and content.strip() == current_prompt.strip():
                            iprint("  [下拉] 仍然是用户prompt，放弃")
                            return None

                    # 验证内容长度合理（响应通常比 prompt 长）
                    if current_prompt and len(content.strip()) < len(current_prompt.strip()) * 0.5:
                        iprint(f"  [下拉] 警告：内容({len(content)}字符)比prompt({len(current_prompt)}字符)短很多，可能是并发冲突")

                    iprint(f"  [下拉] 剪贴板获取成功: {len(content)} 字符")
                    return content
                else:
                    iprint("  [下拉] 点击后剪贴板为空")
                    return None
            finally:
                ClipboardLock.release()
                iprint("[剪贴板锁] 已释放剪贴板互斥锁（下拉Markdown）")

        except Exception as e:
            iprint(f"  [下拉] 复制为Markdown 失败: {e}")
            # 尝试关闭可能残留的菜单
            try:
                await self.page.keyboard.press("Escape")
            except:
                pass
            return None


# ==================== 填写输入框并提交 ====================

async def fill_and_submit(page, handler, input_element, form_data):
    """填写输入框并使用回车提交（自动完成，无需确认）

    注意：input_element 可能已失效，需要重新验证或重新查找
    """
    if not input_element:
        iprint("[错误] 没有输入框可填写")
        return False, ""

    iprint("\n" + "="*60)
    iprint("开始填写并提交")
    iprint("="*60)

    if isinstance(form_data, dict):
        value = list(form_data.values())[0] if form_data.values() else ""
    else:
        value = form_data

    value_str = str(value)
    input_preview = value_str[:15] + "..." if len(value_str) > 15 else value_str

    iprint(f"\n[输入框] 准备填写: {input_preview}")

    # ===== 方案C：提交前检测页面加载/生成状态 =====
    # 如果页面上次对话的响应还在生成中，等待完成后再提交新prompt
    # Cycle 28: GPT 跳过预等待 — chatgpt.com 的 [class*="generating"] 等指示器
    # 在流式完成后残留在 DOM 中，stale_count 需 3×2s=6s 才能跳过。
    # GPT 流式检测 (stable_required=8=2.4s) 已足够可靠，无需额外预等待。
    _skip_pre_submit = (
        hasattr(handler, 'platform_name')
        and handler.platform_name in ('ChatGPT', 'Kimi',)
    )
    MAX_PRE_SUBMIT_WAIT = 30  # 最多等待30秒
    pre_wait_start = time.time()
    prev_indicator_count = -1
    stale_count = 0  # 连续未减少次数，用于检测stale indicators
    while not _skip_pre_submit and (time.time() - pre_wait_start) < MAX_PRE_SUBMIT_WAIT:
        try:
            # 检测通用加载指示器
            loading_indicators = await page.evaluate("""
                () => {
                    const indicators = document.querySelectorAll(
                        '[class*="loading"], [class*="spinner"], [class*="generating"], ' +
                        '[class*="typing"], [class*="stream"], svg[class*="spin"]'
                    );
                    return indicators.length;
                }
            """)
            if loading_indicators > 0:
                # 去重：连续3次(6s)指示器数量不减少 → 判定为stale，跳过等待
                if loading_indicators == prev_indicator_count:
                    stale_count += 1
                    if stale_count >= 3:
                        iprint(f"  [等待] {loading_indicators} 个加载指示器 {stale_count*2}s 无变化，判定为stale残留，跳过等待")
                        break
                else:
                    stale_count = 0
                    prev_indicator_count = loading_indicators
                iprint(f"  [等待] 检测到 {loading_indicators} 个加载指示器，等待上次响应完成...")
                await asyncio.sleep(2)
                continue
            # 检测豆包专用生成状态
            db_generating = await page.evaluate("""
                () => {
                    const items = document.querySelectorAll('[class*="answerItem"], [class*="answer-item"]');
                    if (items.length === 0) return false;
                    const last = items[items.length - 1];
                    return last.textContent.length < 50 || last.querySelector('[class*="loading"]') !== null;
                }
            """)
            if db_generating:
                iprint("  [等待] 检测到豆包响应仍在生成中...")
                await asyncio.sleep(2)
                continue
            break
        except Exception:
            break
    if (time.time() - pre_wait_start) >= MAX_PRE_SUBMIT_WAIT:
        iprint("  [警告] 等待上次响应超时，将尝试直接提交新prompt")

    try:
        # 验证元素是否仍然有效，如果无效则重新查找
        try:
            # 尝试获取 bounding_box 来验证元素是否仍然存在于 DOM 中
            box = await input_element.bounding_box(timeout=2000)
            if not box:
                iprint("  [警告] 输入框 bounding_box 为空，尝试重新查找...")
                raise Exception("元素无效")
        except Exception as elem_err:
            iprint(f"  [警告] 输入框可能已失效: {elem_err}，重新查找...")
            # 重新查找输入框
            if hasattr(handler, 'find_input_box'):
                input_element = await handler.find_input_box()
                if not input_element:
                    iprint("[错误] 重新查找输入框失败")
                    return False, ""
                iprint("  [OK] 重新找到输入框")

        # 尝试滚动到输入框，失败则使用 JavaScript 强制滚动
        # Cycle 29: GPT 输入框始终在底部可见，缩短滚动超时 5000→1500ms
        _scroll_timeout = 1500 if _skip_pre_submit else 5000
        try:
            await input_element.scroll_into_view_if_needed(timeout=_scroll_timeout)
        except Exception as scroll_err:
            iprint(f"  [滚动] scroll_into_view_if_needed 失败，尝试 JS 滚动...")
            try:
                # 使用 input_element.evaluate 而不是 page.evaluate，更可靠
                await input_element.evaluate("""
                    (element) => {
                        if (element) {
                            element.scrollIntoView({ behavior: 'instant', block: 'center' });
                        }
                    }
                """)
                await asyncio.sleep(0.5)
            except Exception as js_err:
                iprint(f"  [滚动] JS 滚动也失败: {js_err}")
                # 继续尝试，不放弃

        await asyncio.sleep(0.3)

        try:
            await input_element.click(timeout=5000)
        except Exception as click_err:
            iprint(f"  [点击] click 失败: {click_err}，检查是否有模态弹框...")
            # 尝试关闭可能遮挡的模态弹框（Claude fixed z-modal 等）
            try:
                dismissed = await page.evaluate("""
                    () => {
                        // 查找并移除 fixed/modal 遮挡层
                        const modals = document.querySelectorAll('[class*="z-modal"],[class*="modal"],[data-state="open"][class*="fixed"]');
                        for (const m of modals) {
                            const style = window.getComputedStyle(m);
                            if (style.position === 'fixed' && style.zIndex > 10) {
                                m.remove();
                                return true;
                            }
                        }
                        return false;
                    }
                """)
                if dismissed:
                    iprint("  [点击] 已移除模态遮挡层，重试点击...")
                    await asyncio.sleep(0.3)
                    await input_element.click(timeout=3000)
                else:
                    raise click_err
            except Exception as modal_err:
                iprint(f"  [点击] 模态处理后仍失败: {modal_err}，尝试 JS focus...")
                try:
                    # 用 focus + 冒泡 MouseEvent，比 el.click() 更兼容 Lexical/ProseMirror 等富文本框
                    await input_element.evaluate("""el => {
                        el.focus();
                        el.dispatchEvent(new MouseEvent('mousedown', {bubbles: true, cancelable: true}));
                        el.dispatchEvent(new MouseEvent('mouseup',   {bubbles: true, cancelable: true}));
                        el.dispatchEvent(new MouseEvent('click',     {bubbles: true, cancelable: true}));
                    }""")
                    iprint("  [点击] JS focus + MouseEvent 完成")
                except Exception as js_click_err:
                    iprint(f"  [点击] JS 点击也失败: {js_click_err}")

        await asyncio.sleep(0.5)
        
        iprint(f"  开始输入 ({len(value_str)} 字符)...")
        
        fill_success = await handler.fill_input(input_element, value_str)
        if not fill_success:
            raise Exception("填写失败")
        
        filled_value = await handler.get_input_value(input_element)
        if filled_value:
            iprint(f"  [OK] 填写完成，长度: {len(filled_value)} 字符")
        else:
            iprint(f"  [WARN] 填写完成，但无法验证")

        await asyncio.sleep(0.5)

        # 提交前确保焦点在输入框（fill_input 结束后的 sleep 期间页面事件可能导致失焦）
        try:
            await input_element.click(timeout=2000)
        except Exception:
            try:
                await input_element.focus()
            except Exception:
                pass

        # 检查 handler 是否有特殊的提交方法
        if hasattr(handler, 'submit_prompt') and callable(getattr(handler, 'submit_prompt')):
            submit_success = await handler.submit_prompt(input_element)
            if submit_success:
                iprint("  [OK] 已通过特殊方法提交")
            else:
                iprint("  [WARN] 特殊提交失败，尝试回车")
                await page.keyboard.press('Enter')
        else:
            await page.keyboard.press('Enter')
            iprint("  [OK] 已按回车提交")

        # ===== 关键：提交后立即滚动到页面底部 =====
        # 后台窗口不会自动滚动，需要强制滚动确保能看到最新响应
        iprint("  [滚动] 提交后滚动到页面底部...")
        try:
            # 方式1: 多次滚动主窗口
            for i in range(3):
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await asyncio.sleep(0.1)
            # 方式2: 滚动所有可滚动容器
            await page.evaluate("""
                () => {
                    const selectors = [
                        '[class*="scroll"]', '[class*="chat"]', '[class*="message"]',
                        '[class*="conversation"]', '[class*="thread"]', '[class*="content"]',
                        '[class*="react-scroll"]', 'main', 'article', 'section'
                    ];
                    selectors.forEach(sel => {
                        try {
                            document.querySelectorAll(sel).forEach(el => {
                                if (el.scrollHeight > el.clientHeight) {
                                    el.scrollTop = el.scrollHeight;
                                }
                            });
                        } catch(e) {}
                    });
                }
            """)
            # 方式3: End键
            await page.keyboard.press('End')
            await asyncio.sleep(0.3)
            iprint("  [滚动] 提交后滚动完成")
        except Exception as e:
            iprint(f"  [滚动] 提交后滚动失败（忽略）: {e}")

        return True, value_str
        
    except Exception as e:
        iprint(f"  [ERR] 操作失败: {e}")
        return False, ""


# ==================== 点击复制按钮获取内容 ====================

async def click_copy_button_and_get_content(page, copy_button, exclude_content: str = None):
    """点击复制按钮并获取剪贴板内容

    Args:
        page: Playwright page 对象
        copy_button: 复制按钮元素
        exclude_content: 要排除的内容（如用户 prompt），如果读取到相同内容则重试

    关键设计：整个"清空→点击→等待→读取"流程持续持有剪贴板跨进程锁，
    防止多个并发子进程（如 GPT 和 GM 同时完成）互相覆盖剪贴板内容。

    v2.0 增强: 外层重试循环 — 首次拷贝失败时自动重试最多3次，
    缓解 Windows 跨进程剪贴板竞争（多个测试实例重叠执行时的 OpenClipboard 竞争）。

    Cycle 29: 增加 _CLIPBOARD_LOCKED 标记传播。如果 _click_copy_attempt 返回该标记，
    表示剪贴板被系统锁定且 DOM 回退也失败，跳过剩余重试直接返回标记给调用方。
    """
    # Cycle 29: 标记剪贴板是否永久锁定（跳过后续所有 clipboard 操作）
    _CLIPBOARD_LOCKED = "_CLIPBOARD_PERMANENTLY_LOCKED"
    max_retries = 3
    last_error = None
    for attempt in range(1, max_retries + 1):
        if attempt > 1:
            iprint(f"\n  [重试 {attempt}/{max_retries}] 重新执行复制流程...")
            await asyncio.sleep(0.5)

        result = await _click_copy_attempt(page, copy_button, exclude_content)
        if result == _CLIPBOARD_LOCKED:
            iprint("  [剪贴板] 剪贴板被系统锁定且 DOM 回退也失败，跳过剩余重试")
            return _CLIPBOARD_LOCKED  # 向上传播标记，让调用方也跳过重试
        if result is not None:
            # 成功获取内容，立即返回
            if attempt > 1:
                iprint(f"  [OK] 重试 {attempt} 后成功获取内容")
            return result
        iprint(f"  [重试 {attempt}/{max_retries}] 复制结果为空，准备重试")
        last_error = "clipboard_empty_after_retry"

    iprint(f"  [ERR] 复制失败（已重试 {max_retries} 次）")
    return None


async def _click_copy_attempt(page, copy_button, exclude_content: str = None):
    """单次复制尝试（内部函数，由 click_copy_button_and_get_content 调用）"""
    # 注意：此函数不单独获取剪贴板锁，由调用方负责锁管理
    # 锁内只做 click → poll → paste，scroll/hover/overlay 在锁外完成
    # （但为保持向后兼容，此函数仍包含完整锁逻辑，方便独立调用）
    iprint("\n" + "="*60)
    iprint("执行复制操作")
    iprint("="*60)

    if not copy_button:
        iprint("[错误] 没有找到复制按钮")
        return None

    await highlight_element_with_index(page, copy_button, "点击", 'green', duration=0.1)

    # === 基线 v1.1.1 优化：锁外准备（scroll/hover/overlay），锁内只做 click+read ===
    # 原设计：整个流程都在锁内，持锁 7-15s
    # 优化后：scroll/hover/overlay（~0.5-2s）在锁外，锁内仅 copy→click→poll→paste（~0.5-3s）
    # Cycle 52: CD copy_button ElementHandle 悬空修复
    # Claude.ai 首次点击后重新渲染 DOM，导致重试时 scroll_into_view_if_needed() 抛出
    # "Element is not attached to the DOM" 且未被 catch → 全局崩溃。
    # 修复：wrap scroll/hover 在 try/except 中，悬空时返回 None 让外层重试重新解析元素。
    try:
        await copy_button.scroll_into_view_if_needed()
    except Exception as e:
        iprint(f"  [ERR] 复制按钮元素已失效（DOM 重渲染，需重新查找）: {type(e).__name__}")
        return None  # 返回 None 让调用方重新解析元素再重试
    await asyncio.sleep(0.2)
    try:
        overlay_sels = [
            'button[aria-label="滚动到底部"]',
            'button[aria-label*="滚动到底部"]',
            'button[aria-label="Scroll to bottom"]',
            'button[aria-label*="Scroll to bottom"]',
            'button[data-testid="scroll-to-bottom-button"]',
        ]
        for sel in overlay_sels:
            overlay = page.locator(sel).first
            if await overlay.is_visible(timeout=100):
                await overlay.click(timeout=500)
                await asyncio.sleep(0.2)
                iprint(f"  [浮层] 已消除遮挡按钮: {sel}")
                break
    except Exception:
        pass

    # 保守优化：点击前先 hover 按钮，确保按钮处于激活状态
    try:
        await copy_button.hover(timeout=500)
        await asyncio.sleep(0.1)
        iprint("  [OK] 已 hover 复制按钮")
    except Exception as e:
        iprint(f"  [hover] hover 失败（{type(e).__name__}），尝试JS激活...")
        try:
            await page.evaluate('''el => {
                el.dispatchEvent(new MouseEvent('mouseenter', {bubbles: true}));
                el.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
            }''', copy_button)
            await asyncio.sleep(0.3)
            iprint("  [OK] JS mouseenter/mouseover 激活完成")
        except Exception as e2:
            iprint(f"  [hover-JS] JS激活失败（继续尝试点击）: {type(e2).__name__}")

    # 获取跨进程剪贴板锁，整个"清空→点击→等待→读取"作为原子操作
    iprint("[剪贴板锁] 等待获取剪贴板互斥锁...")
    if not ClipboardLock.acquire(timeout=60):
        iprint("[剪贴板锁] 获取锁超时，继续尝试（无锁模式）")

    iprint("[剪贴板锁] 已获取剪贴板互斥锁")

    try:
        # 清空剪贴板，避免获取旧内容（带重试，缓解Windows剪贴板竞争）
        clipboard_cleared = False
        for attempt in range(3):
            try:
                pyperclip.copy('')
                clipboard_cleared = True
                iprint("  [剪贴板] 已清空")
                break
            except Exception as clip_err:
                iprint(f"  [警告] 清空剪贴板失败(尝试{attempt+1}/3): {clip_err}")
                if attempt < 2:
                    # Cycle 29: 指数退避 0.5s → 1s → 2s
                    await asyncio.sleep(0.5 * (2 ** attempt))
        if not clipboard_cleared:
            iprint("  [警告] 剪贴板清空最终失败，继续尝试...")

        # 尝试点击复制按钮 - 三种方式确保成功
        click_success = False

        # 方式1: 普通点击
        try:
            await copy_button.click(timeout=5000)
            iprint("  [OK] 已点击复制按钮（普通点击）")
            click_success = True
        except Exception as e1:
            iprint(f"  [方式1] 普通点击失败: {type(e1).__name__}")

            # 方式2: 强制点击（绕过actionability检查）
            if not click_success:
                try:
                    await copy_button.click(force=True, timeout=3000)
                    iprint("  [OK] 已点击复制按钮（强制点击）")
                    click_success = True
                except Exception as e2:
                    iprint(f"  [方式2] 强制点击失败: {type(e2).__name__}")

                    # 方式3: JavaScript直接点击（page.evaluate）
                    if not click_success:
                        try:
                            await page.evaluate('el => el.click()', copy_button)
                            iprint("  [OK] 已点击复制按钮（JS点击）")
                            click_success = True
                        except Exception as e3:
                            iprint(f"  [方式3] JS点击失败: {e3}")

                    # 方式4: dispatch_event（兼容 shadow DOM 元素，Gemini 等）
                    if not click_success:
                        try:
                            await copy_button.dispatch_event('click')
                            iprint("  [OK] 已点击复制按钮（dispatch_event）")
                            click_success = True
                        except Exception as e4:
                            iprint(f"  [方式4] dispatch_event失败: {type(e4).__name__}")

        # 补充：无论哪种方式点击成功，额外用 JS click 确保复制事件触发
        # 部分平台（Claude/ChatGPT）的复制 handler 只响应 JS click 事件链
        if click_success:
            try:
                await page.evaluate('el => el.click()', copy_button)
                iprint("  [OK] JS click 补充触发复制事件")
            except Exception as e_js:
                iprint(f"  [JS补充] JS click 失败（忽略）: {e_js}")

        if not click_success:
            iprint("  [ERR] 所有点击方式都失败")
            return None

        # 轮询等待浏览器异步写剪贴板（每200ms检查一次，有内容立即释放锁）
        # 原 sleep(2) 固定持锁2s，6平台排队总等待~12s；轮询后通常200~600ms即可释放
        clipboard_content = None
        clipboard_poll_failures = 0
        for _ in range(15):  # 最多等3s（15 × 200ms）
            await asyncio.sleep(0.2)
            try:
                content = pyperclip.paste()
                if content and content.strip():
                    clipboard_content = content
                    break
            except Exception as paste_err:
                clipboard_poll_failures += 1
                # Windows 剪贴板竞争：浏览器/其他进程正在持有剪贴板
                iprint(f"  [警告] 读取剪贴板失败(轮询中): {paste_err}")
                # 短暂退让后继续轮询
                await asyncio.sleep(0.1)
        # Cycle 29: 如果清空也失败且轮询全部失败，剪贴板被系统锁定
        if not clipboard_cleared and clipboard_poll_failures >= 10:
            iprint("  [剪贴板锁] 剪贴板被系统锁定（清空+读取均失败），跳过兜底等待，直接DOM回退")
            # 不返回标记 — 让后续逻辑进入 DOM 回退分支
            clipboard_content = None
        # 兜底：3s仍为空则再等1s（豆包等慢平台），同样保护 paste()
        elif not clipboard_content:
            await asyncio.sleep(1)
            try:
                clipboard_content = pyperclip.paste() or None
            except Exception as paste_err2:
                iprint(f"  [警告] 读取剪贴板失败(兜底): {paste_err2}")
                clipboard_content = None

        # DOM回退：剪贴板仍为空时，尝试从页面直接提取响应文本
        if not clipboard_content:
            iprint("  [回退] 剪贴板为空，尝试从DOM提取内容...")
            try:
                dom_selectors = [
                    # Gemini 专用自定义标签/选择器
                    'model-response:last-of-type',
                    'chat-turn-container:last-of-type',
                    'message-content:last-of-type',
                    'div[data-turn-id]:last-of-type',
                    # ChatGPT / 通用选择器
                    '[data-message-author-role="assistant"]:last-of-type',
                    '[class*="response"]:last-of-type',
                    '[class*="message-content"]:last-of-type',
                    '[data-turn-response]:last-of-type',
                    'article:last-of-type',
                    '[class*="markdown-body"]:last-of-type',
                    '[class*="prose"]:last-of-type',
                    '[class*="chat-message"]:last-of-type',
                    '[class*="answer-content"]:last-of-type',
                ]
                for sel in dom_selectors:
                    try:
                        elem = page.locator(sel)
                        if await elem.is_visible(timeout=300):
                            text = await elem.inner_text()
                            if text and len(text.strip()) > 10:
                                iprint(f"  [OK] 从DOM提取内容成功({sel}): {len(text)} 字符")
                                clipboard_content = text
                                break
                    except Exception:
                        continue
            except Exception as e:
                iprint(f"  [回退] DOM提取失败: {e}")

        if clipboard_content:
            # 验证内容不是要排除的内容（防止并发剪贴板冲突）
            if exclude_content and clipboard_content.strip() == exclude_content.strip():
                iprint("  [警告] 读取到的是要排除的内容，可能是并发剪贴板冲突")
                await asyncio.sleep(0.5)
                try:
                    clipboard_content = pyperclip.paste()
                except Exception as paste_err3:
                    iprint(f"  [警告] 重试读取剪贴板失败: {paste_err3}")
                    clipboard_content = None
                if exclude_content and clipboard_content and clipboard_content.strip() == exclude_content.strip():
                    iprint("  [警告] 重试后仍是排除内容，放弃")
                    return None

            iprint(f"  [OK] 成功获取剪贴板内容，长度: {len(clipboard_content)} 字符")
            return clipboard_content
        else:
            iprint("  [警告] 剪贴板仍为空，放弃")
            return None

    except Exception as e:
        iprint(f"  [ERR] 点击复制按钮失败: {e}")
        return None
    finally:
        # 无论成功或失败，都必须释放锁
        ClipboardLock.release()
        iprint("[剪贴板锁] 已释放剪贴板互斥锁")


# ==================== 数据加载 ====================

def load_input_data(file_path=None, data_string=None, is_base64=False, check_size_only=False, raw_content=False):
    """
    加载输入数据，支持Base64解码
    
    Args:
        file_path: 文件路径
        data_string: 数据字符串
        is_base64: 是否base64编码
        check_size_only: 如果为True，只返回数据大小，不返回完整数据
        raw_content: 如果为True，不添加OpenClaw提示词，直接返回原始内容
    
    Returns:
        如果check_size_only为True，返回数据大小
        否则返回处理后的数据
    """
    # Base64解码函数
    def decode_if_base64(content, is_base64):
        """如果is_base64为True，进行Base64解码"""
        if not is_base64:
            return content
        
        try:
            import base64
            decoded_bytes = base64.b64decode(content)
            decoded_content = decoded_bytes.decode('utf-8')
            return decoded_content
        except Exception as e:
            iprint(f"[Base64] 解码失败: {e}")
            return content
    
    # 优先使用data_string
    if data_string:
        # 如果是Base64编码，先解码
        if is_base64:
            data_string = decode_if_base64(data_string, is_base64)
        
        if check_size_only:
            return len(data_string)
        
        iprint("\n[数据加载] 从命令行参数读取")
        iprint(f"[数据加载] 参数长度: {len(data_string)} 字符")
        
        # 根据raw_content决定是否添加提示词
        if not raw_content:
            final_content = f"{CLAW2DS_PROMPT_DATA}\n{data_string}"
            iprint(f"[提示] 已添加OpenClaw请求报文Prompt")
        else:
            final_content = data_string
            iprint(f"[提示] 使用原始内容，不添加OpenClaw前缀")
        
        try:
            data = json.loads(final_content)
            iprint("[数据格式] JSON格式")
        except json.JSONDecodeError as e:
            iprint(f"[数据格式] 非JSON格式，作为文本处理: {e}")
            data = {"text": final_content}
            iprint("[数据格式] 文本格式")
        
        return data
    
    # 如果没有data_string但有file_path
    elif file_path and os.path.exists(file_path):
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read().strip()
            
            if check_size_only:
                return len(content)
            
            iprint(f"\n[数据加载] 从文件读取: {file_path}")
            iprint(f"[数据加载] 文件内容长度: {len(content)} 字符")
            
            # 如果是Base64编码，先解码
            if is_base64:
                content = decode_if_base64(content, is_base64)
            
            # 根据raw_content决定是否添加提示词
            if not raw_content:
                final_content = f"{CLAW2DS_PROMPT_FILE}\n{content}"
                iprint(f"[提示] 已添加OpenClaw请求报文文件Prompt")
            else:
                final_content = content
                iprint(f"[提示] 使用原始内容，不添加OpenClaw前缀")
            
            try:
                data = json.loads(final_content)
                iprint("[数据格式] JSON格式")
            except json.JSONDecodeError as e:
                iprint(f"[数据格式] 非JSON格式，作为文本处理: {e}")
                data = {"text": final_content}
                iprint("[数据格式] 文本格式")
            
            return data
            
        except Exception as e:
            iprint(f"[错误] 读取文件失败: {e}")
            return None
    
    return None if check_size_only else 0

# ==================== 主函数 ====================
async def main():
    parser = argparse.ArgumentParser(description='通用表单自动填写工具 - 最终交互版')
    
    # 平台选择参数（互斥）
    platform_group = parser.add_mutually_exclusive_group()
    platform_group.add_argument('--BO', '-BO', action='store_true', help='使用百度ONEAPI平台(默认)')
    platform_group.add_argument('--DS', '-DS', action='store_true', help='使用DeepSeek平台 ')
    platform_group.add_argument('--DB', '-DB', action='store_true', help='使用豆包平台')
    platform_group.add_argument('--KM', '-KM', action='store_true', help='使用Kimi平台')
    platform_group.add_argument('--QW', '-QW', action='store_true', help='使用通义千问平台')
    platform_group.add_argument('--GPT', '-GPT', action='store_true', help='使用ChatGPT平台')
    platform_group.add_argument('--GM', '-GM', action='store_true', help='使用Gemini平台')
    platform_group.add_argument('--CD', '-CD', action='store_true', help='使用Claude平台')
    
    # 原有的参数
    parser.add_argument('--url', '-u', help='目标页面URL（优先级高于平台简写）')
    parser.add_argument('--file', '-f', help='附件文件路径（用于上传给大模型）')
    parser.add_argument('--data', '-d', help='数据字符串（作为输入框的prompt）')
    
    # ===== 新增：直接文件内容作为prompt参数（与-d互斥）=====
    parser.add_argument('--df', '-df', dest='direct_file', help='直接读取文件内容作为输入框的prompt（不添加OpenClaw前缀）')
    
    parser.add_argument('--no-save', action='store_true', help='不保存响应结果')
    parser.add_argument('--debug', action='store_true', help='开启调试模式')
    parser.add_argument('--no-debug', action='store_true', help='强制关闭调试模式')
    parser.add_argument('--timeout', type=int, default=480, help='页面加载超时时间(秒)')

    # Base64解码支持
    parser.add_argument('--base64', action='store_true', help='输入数据是base64编码的（与-d、-f或-df配合使用）')
    
    # 文件上传相关参数
    parser.add_argument('--upload-only', action='store_true', help='只上传文件，不发送文本（仅DeepSeek平台）')

    # 强制刷新页面（忽略5分钟间隔，用于首次搜索或用户手动重试）
    parser.add_argument('--refresh-page', action='store_true', help='强制刷新页面，不保留当前会话')

    args = parser.parse_args()
    
    # ===== 参数互斥检查 =====
    # -d 和 -df 不能同时使用
    if args.data and args.direct_file:
        parser.error("参数 --data/-d 和 --df/-df 不能同时使用")
    
    # 如果没有提供任何prompt源（-d 或 -df），则必须有 -f 参数（使用默认prompt）
    if not args.data and not args.direct_file and not args.file:
        parser.error("请提供输入内容：使用 --data/-d 或 --df/-df 提供prompt，或使用 --file/-f 提供附件文件（此时使用默认prompt）")
    
    global DEBUG
    if args.no_debug:
        DEBUG = False
    elif args.debug:
        DEBUG = True

    # 输出参数信息用于调试
    iprint("\n" + "="*60)
    iprint("命令行参数:")
    iprint(f"  --file/-f: {args.file if args.file else 'None'}")
    iprint(f"  --data/-d: {'[已提供]' if args.data else 'None'}")
    iprint(f"  --df/-df: {args.direct_file if args.direct_file else 'None'}")
    iprint(f"  --base64: {args.base64}")
    iprint(f"  --upload-only: {args.upload_only}")
    iprint(f"  --debug: {args.debug}")
    iprint(f"  --no-debug: {args.no_debug}")
    iprint("="*60 + "\n")
    
    # 确定目标URL
    target_url = args.url  # 优先使用用户指定的URL
    
    if not target_url:
        # 根据平台简写选择
        if args.DB:
            target_url = DB
            iprint(f"[平台选择] 使用豆包平台")
        elif args.BO:
            target_url = BO
            iprint(f"[平台选择] 使用百度ONEAPI平台")
        elif args.KM:
            target_url = KM
            iprint(f"[平台选择] 使用Kimi平台")
        elif args.QW:
            target_url = QW
            iprint(f"[平台选择] 使用通义千问平台")
        elif args.GPT:
            target_url = GPT
            iprint(f"[平台选择] 使用ChatGPT平台")
        elif args.GM:
            target_url = GM
            iprint(f"[平台选择] 使用Gemini平台")
        elif args.CD:
            target_url = CD
            iprint(f"[平台选择] 使用Claude平台")
        else:
            # 默认使用DeepSeek
            target_url = DS
            iprint(f"使用DeepSeek平台 (默认)")
    
    # 检查pyperclip - 添加重试逻辑处理Windows剪贴板锁定
    clipboard_ready = False
    for retry in range(3):
        try:
            # 使用剪贴板锁进行初始化测试
            ClipboardLock.copy_with_lock('test')
            ClipboardLock.paste_with_lock()
            clipboard_ready = True
            # 关键修复：测试成功后立即清空剪贴板，避免残留 "test" 内容
            ClipboardLock.copy_with_lock('')
            break
        except Exception as e:
            if retry < 2:
                iprint(f"[警告] 剪贴板初始化失败，等待后重试... ({retry+1}/3)")
                time.sleep(1)
            else:
                iprint("[警告] pyperclip初始化失败，请安装: pip install pyperclip")
                iprint(f"错误信息: {e}")
                # 不直接返回，尝试继续执行（某些平台可能不需要剪贴板）
                # return

    if not clipboard_ready:
        iprint("[警告] 剪贴板不可用，复制功能可能受影响")
    
    platform_name = get_platform_name(target_url)
    monitor_start = time.time()  # MONITOR日志的时间基准

    iprint("="*60)
    iprint(f"通用表单自动填写工具 - {platform_name}版")
    iprint("="*60)
    iprint(f"目标URL: {target_url}")
    iprint(f"调试模式: {'开启' if DEBUG else '关闭'}")
    iprint(f"加载超时: {args.timeout}秒")
    iprint("="*60)
    
    # ===== 修复：文件路径检查 =====
    # 获取当前工作目录
    current_dir = os.getcwd()
    iprint(f"[调试] 当前工作目录: {current_dir}")
    
    # 检查附件文件是否存在
    if args.file:
        # 先按原样检查
        if os.path.exists(args.file):
            iprint(f"[OK] 附件文件存在: {args.file}")
        else:
            # 尝试拼接当前目录
            full_path = os.path.join(current_dir, args.file)
            if os.path.exists(full_path):
                iprint(f"[修复] 附件文件路径修正: {full_path}")
                args.file = full_path
            else:
                iprint(f"[错误] 附件文件不存在: {args.file}")
                iprint(f"[尝试] 尝试路径: {full_path}")
                return
    
    # 检查prompt文件是否存在
    if args.direct_file:
        iprint(f"[调试] 检查prompt文件: {args.direct_file}")
        # 先按原样检查
        if os.path.exists(args.direct_file):
            iprint(f"[OK] prompt文件存在: {args.direct_file}")
        else:
            # 尝试拼接当前目录
            full_path = os.path.join(current_dir, args.direct_file)
            if os.path.exists(full_path):
                iprint(f"[修复] prompt文件路径修正: {full_path}")
                args.direct_file = full_path
            else:
                # 尝试使用绝对路径
                abs_path = os.path.abspath(args.direct_file)
                if os.path.exists(abs_path):
                    iprint(f"[修复] prompt文件使用绝对路径: {abs_path}")
                    args.direct_file = abs_path
                else:
                    iprint(f"[错误] prompt文件不存在: {args.direct_file}")
                    iprint(f"[尝试] 尝试路径: {full_path}")
                    iprint(f"[尝试] 绝对路径: {abs_path}")
                    return
    
    # 初始化浏览器
    browser_manager = BrowserManager()
    # 设置目标 URL，用于标签页复用
    browser_manager.target_url = target_url

    browser_connected = False
    if browser_manager.load_state():
        iprint("\n[浏览器] 尝试连接已保存的浏览器...")
        browser_connected = await browser_manager.connect_to_existing_browser()

    if not browser_connected:
        iprint("\n[浏览器] 启动新浏览器...")
        if not await browser_manager.launch_new_browser(target_url):
            iprint("[X] 浏览器启动失败")
            elapsed = time.time() - monitor_start
            print(f"###MONITOR###{{\"stage\":\"error\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"error\":\"browser_launch_failed\"}}", flush=True)
            return
        iprint("[浏览器] 等待浏览器加载...")
        # Gemini 新浏览器需要更长时间加载 cookie/session
        wait_time = 15 if 'gemini.google.com' in target_url else 5
        await asyncio.sleep(wait_time)

    page = browser_manager.page

    # ===== 导航逻辑 =====
    # 规则：
    # 1. 不在目标页面 → 导航到目标页面
    # 2. 强制刷新（--refresh-page）→ 刷新页面
    # 3. 在目标页面且间隔>5分钟 → 刷新页面（新会话）
    # 4. 在目标页面且间隔≤5分钟 → 不刷新（同一会话）
    # 5. ChatGPT/Claude 特殊处理：始终开始新对话
    current_url = page.url
    last_request_time = getattr(browser_manager, 'last_request_time', 0) or 0
    # last_request_time=0 表示本进程首次连接，不触发刷新（避免 Unix 时间戳导致误判）
    time_since_last = (time.time() - last_request_time) if last_request_time > 0 else 0
    REFRESH_INTERVAL = 600  # 10分钟 = 600秒（Cycle 46: 300→600，消除 UAT 6 prompt × 9 平台全量回归中不必要的 reload）

    # ChatGPT/Claude 需要开始新对话（不能在旧对话中继续）
    need_new_chat = any(domain in target_url for domain in ['chatgpt.com', 'claude.ai'])
    # 强制刷新：由 multi_search.py 通过 --refresh-page 参数传入
    force_refresh = getattr(args, 'refresh_page', False)

    if target_url not in current_url:
        # 不在目标页面，需要导航
        iprint(f"\n[导航] 当前URL: {current_url}，导航到目标页面...")
        try:
            await page.goto(target_url, wait_until='domcontentloaded', timeout=30000)
            iprint("导航成功")
            elapsed = time.time() - monitor_start
            print(f"###MONITOR###{{\"stage\":\"navigate\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f}}}", flush=True)
        except Exception as e:
            iprint(f"导航超时: {e}")
        await asyncio.sleep(3)
    elif force_refresh:
        # 强制刷新（首次搜索 / 用户重试 / 间隔60分钟）
        iprint(f"\n[刷新] 强制刷新页面（忽略间隔限制）...")
        try:
            await page.reload(wait_until='domcontentloaded', timeout=30000)
            iprint("页面刷新成功")
            elapsed = time.time() - monitor_start
            print(f"###MONITOR###{{\"stage\":\"navigate\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"action\":\"reload\"}}", flush=True)
        except Exception as e:
            iprint(f"页面刷新失败: {e}，尝试重新导航...")
            try:
                await page.goto(target_url, wait_until='domcontentloaded', timeout=30000)
                iprint("重新导航成功")
                elapsed = time.time() - monitor_start
                print(f"###MONITOR###{{\"stage\":\"navigate\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"action\":\"reload_goto\"}}", flush=True)
            except Exception as e2:
                iprint(f"重新导航也失败: {e2}")
        await asyncio.sleep(3)
    elif need_new_chat:
        # ChatGPT/Claude: 始终导航到主页开始新对话
        iprint(f"\n[新对话] {platform_name} 需要开始新对话，导航到主页...")
        try:
            await page.goto(target_url, wait_until='domcontentloaded', timeout=30000)
            iprint("导航成功")
            elapsed = time.time() - monitor_start
            print(f"###MONITOR###{{\"stage\":\"navigate\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"action\":\"new_chat\"}}", flush=True)
        except Exception as e:
            iprint(f"导航超时: {e}")
        await asyncio.sleep(3)
    elif not browser_connected:
        # 新启动浏览器且已在目标页面
        iprint(f"\n[页面] 新浏览器已在目标页面")
    elif time_since_last > REFRESH_INTERVAL:
        # 复用浏览器，但间隔超过5分钟，刷新页面开启新会话
        iprint(f"\n[刷新] 距上次请求 {time_since_last:.0f}秒 > 5分钟，刷新页面开启新会话...")
        try:
            await page.reload(wait_until='domcontentloaded', timeout=30000)
            iprint("页面刷新成功")
            elapsed = time.time() - monitor_start
            print(f"###MONITOR###{{\"stage\":\"navigate\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"action\":\"refresh_interval\"}}", flush=True)
        except Exception as e:
            iprint(f"页面刷新失败: {e}，尝试重新导航...")
            try:
                await page.goto(target_url, wait_until='domcontentloaded', timeout=30000)
                iprint("重新导航成功")
                elapsed = time.time() - monitor_start
                print(f"###MONITOR###{{\"stage\":\"navigate\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"action\":\"refresh_interval_goto\"}}", flush=True)
            except Exception as e2:
                iprint(f"重新导航也失败: {e2}")
        await asyncio.sleep(3)
    else:
        # 复用浏览器，间隔≤5分钟，同一会话，不刷新
        iprint(f"\n[页面] 距上次请求 {time_since_last:.0f}秒 ≤ 5分钟，保持当前会话（不刷新）")

    await analyze_page(page, "初始页面")

    # ===== 方案B：验证当前页面是否为预期平台页面 =====
    current_url_after_nav = page.url
    target_domain = urlparse(target_url).netloc
    if target_domain and target_domain not in current_url_after_nav:
        iprint(f"\n[验证] 当前页面异常: {current_url_after_nav}")
        iprint(f"[验证] 预期平台: {target_domain}，将强制导航到目标页面...")
        try:
            await page.goto(target_url, wait_until='domcontentloaded', timeout=30000)
            iprint("[验证] 强制导航成功")
            elapsed = time.time() - monitor_start
            print(f"###MONITOR###{{\"stage\":\"navigate\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"action\":\"verify_nav\"}}", flush=True)
            await asyncio.sleep(3)
        except Exception as e:
            iprint(f"[验证] 强制导航失败: {e}")

    # 获取平台处理器
    handler = get_platform_handler(page, target_url)

    # 检查并处理登录
    logged_in = await handler.check_login_status()
    if not logged_in:
        iprint("[错误] 请登录")
        login_success = await handler.wait_for_login(timeout=300)
        if not login_success:
            iprint("[错误] 登录失败，退出")
            elapsed = time.time() - monitor_start
            print(f"###MONITOR###{{\"stage\":\"error\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"error\":\"login_failed\"}}", flush=True)
            await browser_manager.close(keep_browser=True)
            return
        iprint("✓ 登录验证通过")
        # Kimi 登录后需要刷新页面（因为之前提交了触发登录的测试内容）
        if isinstance(handler, KimiHandler):
            iprint("[Kimi] 登录成功，刷新页面开始正式对话...")
            try:
                await page.goto(target_url, wait_until='domcontentloaded', timeout=30000)
                await asyncio.sleep(3)
            except Exception as e:
                iprint(f"[Kimi] 刷新页面失败: {e}")

    # ===== 核心逻辑：根据参数组合确定操作模式 =====
    """
    参数逻辑说明：
    ----------------------------------------------------------------------
    1. -f 参数：附件文件（用于上传给大模型）
    2. -d 参数：数据字符串（作为输入框的prompt）
    3. -df 参数：prompt文件（文件内容作为输入框的prompt）
    
    关键关系：
    - -d 与 -df 互斥（不能同时使用）
    - -f 可以与其他参数任意组合
    
    详细逻辑：
    
    情况1：带 -f 参数（有附件上传）
        a) 有 -d 参数 → 使用 -d 的datastring作为输入框prompt
        b) 没有 -d 参数，但有 -df 参数 → 使用 -df 的文件内容作为输入框prompt
        c) 没有 -d 和 -df 参数 → 使用默认的 CLAW2DS_PROMPT_FILE 作为输入框prompt
    
    情况2：带 -d 参数（无附件上传）
        a) 有 -f 参数 → 见情况1
        b) 没有 -f 和 -df 参数 → 直接使用 -d 的datastring作为输入框prompt
    
    情况3：带 -df 参数（无附件上传）
        a) 有 -f 参数 → 见情况1
        b) 没有 -f 参数 → 直接使用 -df 的文件内容作为输入框prompt
    ----------------------------------------------------------------------
    """
    
    use_file_upload = False  # 是否使用附件上传模式
    text_data = None         # 输入框的prompt内容
    
    # ===== 第一步：判断是否使用附件上传模式 =====
    # 如果有 -f 参数，则使用附件上传模式
    if args.file:
        use_file_upload = True
        iprint(f"\n[模式识别] 附件上传模式 (使用文件: {args.file})")
        
        # ===== 第二步：确定附件上传模式下的prompt来源 =====
        # 情况1a: 有 -d 参数
        if args.data:
            iprint("[prompt来源] 使用 --data 参数内容")
            # 检查数据大小
            data_size = load_input_data(None, args.data, args.base64, check_size_only=True, raw_content=True)
            if data_size > FILE_UPLOAD_THRESHOLD:
                iprint(f"[警告] --data 内容较大 ({data_size} 字符)，可能影响上传性能")
            
            # 加载数据（raw_content=True 表示不添加OpenClaw前缀）
            text_data = load_input_data(None, args.data, args.base64, raw_content=True)
        
        # 情况1b: 没有 -d 参数，但有 -df 参数
        elif args.direct_file:
            iprint(f"[prompt来源] 使用 --df 文件内容: {args.direct_file}")
            # 检查文件大小
            file_size = load_input_data(args.direct_file, None, args.base64, check_size_only=True, raw_content=True)
            if file_size > FILE_UPLOAD_THRESHOLD:
                iprint(f"[警告] --df 文件内容较大 ({file_size} 字符)，可能影响上传性能")
            
            # 加载数据（raw_content=True 表示不添加OpenClaw前缀）
            text_data = load_input_data(args.direct_file, None, args.base64, raw_content=True)
        
        # 情况1c: 没有 -d 和 -df 参数
        else:
            iprint("[prompt来源] 使用默认 OpenClaw 提示词 (CLAW2DS_PROMPT_FILE)")
            text_data = {"text": CLAW2DS_PROMPT_FILE}
    
    # ===== 第三步：无附件上传的文本模式 =====
    else:
        iprint("\n[模式识别] 纯文本模式")
        
        # 情况2: 有 -d 参数
        if args.data:
            iprint("[prompt来源] 使用 --data 参数内容")
            # 检查数据大小
            data_size = load_input_data(None, args.data, args.base64, check_size_only=True, raw_content=True)
            if data_size > FILE_UPLOAD_THRESHOLD:
                iprint(f"[警告] --data 内容较大 ({data_size} 字符)，建议考虑使用附件上传模式")
            
            # 加载数据（raw_content=True 表示不添加OpenClaw前缀）
            text_data = load_input_data(None, args.data, args.base64, raw_content=True)
        
        # 情况3: 有 -df 参数
        elif args.direct_file:
            iprint(f"[prompt来源] 使用 --df 文件内容: {args.direct_file}")
            # 检查文件大小
            file_size = load_input_data(args.direct_file, None, args.base64, check_size_only=True, raw_content=True)
            if file_size > FILE_UPLOAD_THRESHOLD:
                iprint(f"[警告] --df 文件内容较大 ({file_size} 字符)，建议考虑使用附件上传模式")
            
            # 加载数据（raw_content=True 表示不添加OpenClaw前缀）
            text_data = load_input_data(args.direct_file, None, args.base64, raw_content=True)
        
        # 这种情况不应该发生（已经在参数检查中拦截）
        else:
            iprint("[错误] 未提供prompt内容")
            elapsed = time.time() - monitor_start
            print(f"###MONITOR###{{\"stage\":\"error\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"error\":\"no_prompt\"}}", flush=True)
            await browser_manager.close(keep_browser=True)
            return
    
    # ===== 根据模式执行相应操作 =====
    if use_file_upload:
        # 附件上传模式
        iprint(f"\n[调试] === 附件上传模式调试 ===")
        iprint(f"[调试] platform_name = '{platform_name}'")
        iprint(f"[调试] handler 类型 = {type(handler).__name__}")
        iprint(f"[调试] 是否有 upload_file_with_filechooser = {hasattr(handler, 'upload_file_with_filechooser')}")
        iprint(f"[调试] platform_name == 'DeepSeek' = {platform_name == 'DeepSeek'}")
        iprint(f"[调试] 条件结果 = {platform_name == 'DeepSeek' and hasattr(handler, 'upload_file_with_filechooser')}")
        if platform_name == "DeepSeek" and hasattr(handler, 'upload_file_with_filechooser'):
            iprint("\n" + "="*60)
            iprint("执行附件上传模式")
            iprint("="*60)

            # ===== 性能计时：各阶段耗时 =====
            stage_start = time.time()
            total_start = time.time()

            # 上传附件文件
            upload_success = await handler.upload_file_with_filechooser(args.file)
            iprint(f"[性能] 附件上传耗时: {(time.time() - stage_start)*1000:.0f}ms")
            if not upload_success:
                iprint("[错误] 附件上传失败")
                elapsed = time.time() - total_start
                print(f"###MONITOR###{{\"stage\":\"error\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"error\":\"upload_failed\"}}", flush=True)
                await browser_manager.close(keep_browser=True)
                return

            iprint("\n[OK] 附件上传成功，准备发送prompt")

            # 查找输入框
            stage_start = time.time()
            input_element = await handler.find_input_box()
            iprint(f"[性能] 输入框定位耗时: {(time.time() - stage_start)*1000:.0f}ms")
            if not input_element:
                # Cycle 29: Kimi 输入框未找到 → 重载页面重试
                if isinstance(handler, KimiHandler):
                    iprint("[Kimi] 输入框未找到，重载页面重试...")
                    try:
                        await page.goto(target_url, wait_until='domcontentloaded', timeout=30000)
                        await asyncio.sleep(3)
                        input_element = await handler.find_input_box()
                        if input_element:
                            iprint("[Kimi] 重载后找到输入框")
                        else:
                            iprint("[错误] 重载后仍未找到输入框")
                    except Exception as e:
                        iprint(f"[Kimi] 重载失败: {e}")

                if not input_element:
                    iprint("[错误] 没有找到输入框")
            
            # 聚焦输入框
            await handler.focus_input_box(input_element)

            # ===== 优化8: 网络监听暂时禁用 =====
            # TODO: DeepSeek响应格式解析待完善

            # 填写prompt并提交
            stage_start = time.time()
            submit_success, input_text = await fill_and_submit(page, handler, input_element, text_data)
            iprint(f"[性能] 填写提交耗时: {(time.time() - stage_start)*1000:.0f}ms")

            if not submit_success:
                iprint("[错误] 提交失败")
                elapsed = time.time() - total_start
                print(f"###MONITOR###{{\"stage\":\"error\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"error\":\"submit_failed\"}}", flush=True)
                await browser_manager.close(keep_browser=True)
                return

            # 等待响应（优化6: 预加载）
            iprint("\n[等待响应] 等待AI响应...")

            # 创建预加载管理器
            preload_manager = None
            preload_selectors = None
            if _BROWSER_AUTOMATION_LOADED:
                try:
                    preload_manager = _PreloadManager(page)
                    # 预加载常用元素：输入框、复制按钮区域
                    preload_selectors = [
                        ("input_box", 'textarea, [contenteditable="true"], .chat-input'),
                        ("copy_area", '.response-actions, .message-footer, [class*="copy"]'),
                    ]
                    print("  [预加载] 已启动元素预加载")
                except Exception as e:
                    print(f"  [预加载] 初始化失败: {e}")
                    preload_manager = None
            else:
                print("  [预加载] 外部模块未加载，跳过预加载")

            stage_start = time.time()
            stable, content, length = await wait_for_page_stable_streaming(
                page, timeout=args.timeout,
                preload_manager=preload_manager,
                preload_selectors=preload_selectors
            )
            iprint(f"[性能] 等待响应耗时: {(time.time() - stage_start)*1000:.0f}ms")

            # 检查提交是否成功（stable=False 表示无新内容生成）
            if not stable:
                iprint("\n[错误] 提交失败或响应未生成，跳过复制按钮操作")
                iprint("  可能原因：附件上传失败、prompt 未成功提交、或平台限制")
                elapsed = time.time() - total_start
                print(f"###MONITOR###{{\"stage\":\"error\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"error\":\"response_not_stable\"}}", flush=True)
                await browser_manager.close(keep_browser=True)
                return

            # MONITOR: 响应完成（附件模式）
            elapsed = time.time() - total_start
            print(f"###MONITOR###{{\"stage\":\"response_complete\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"length\":{length}}}", flush=True)

            # 保存页面内容作为预复制内容，防止复制按钮定位失败时内容丢失
            if content and not (hasattr(handler, '_pre_copied_content') and handler._pre_copied_content):
                handler._pre_copied_content = content
                print(f"  [预复制] 已保存页面内容 ({len(content)} 字符) 作为复制回退", flush=True)

            # 保存预加载管理器供后续使用
            if preload_manager:
                page._preload_manager = preload_manager

            # 流式响应完成后，强制滚动到页面底部
            # 后台运行时浏览器可能不会自动滚动，导致复制按钮定位到旧消息
            sys.stderr.write("  [滚动] 强制滚动到页面底部，确保最新回复可见...\n")
            sys.stderr.flush()
            try:
                # 方式0（最优先）: 调用平台原生滚动按钮（如 ChatGPT 的一键到底按钮）
                if hasattr(handler, '_click_scroll_to_bottom'):
                    _native_ok = await handler._click_scroll_to_bottom()
                    if _native_ok:
                        sys.stderr.write("  [滚动] 原生滚动按钮成功\n")
                        sys.stderr.flush()

                # 方式1: 多次滚动主窗口（确保触发所有滚动事件）
                for i in range(5):
                    await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    await asyncio.sleep(0.15)
                sys.stderr.write("  [滚动] window.scrollTo 完成 5 次\n")
                sys.stderr.flush()

                # 方式2: 滚动所有可滚动容器（更全面的选择器）
                scroll_result = await page.evaluate("""
                    () => {
                        const scrolled = [];
                        const selectors = [
                            '[class*="scroll"]', '[class*="chat"]', '[class*="message"]',
                            '[class*="conversation"]', '[class*="thread"]', '[class*="content"]',
                            '[class*="react-scroll"]', '[class*="ReactScroll"]',
                            '.rc-scroll', '.ant-scroll', '.semi-scroll',
                            '[data-scroll]', '[style*="overflow"]',
                            'main', 'article', 'section', 'div[overflow]'
                        ];
                        selectors.forEach(sel => {
                            try {
                                document.querySelectorAll(sel).forEach(el => {
                                    if (el.scrollHeight > el.clientHeight) {
                                        const oldTop = el.scrollTop;
                                        el.scrollTop = el.scrollHeight;
                                        if (el.scrollTop !== oldTop) {
                                            scrolled.push({tag: el.tagName, class: el.className.substring(0, 40)});
                                        }
                                    }
                                });
                            } catch(e) {}
                        });
                        return scrolled;
                    }
                """)
                await asyncio.sleep(0.5)
                if scroll_result:
                    print(f"  [滚动] 滚动了 {len(scroll_result)} 个容器")

                # 方式3: 多次使用 End 键
                for i in range(5):
                    await page.keyboard.press('End')
                    await asyncio.sleep(0.15)

                # 方式4: PageDown 确保到底
                await page.keyboard.press('PageDown')
                await asyncio.sleep(0.3)

                # 方式5: 最后确认滚动
                await page.evaluate("window.scrollTo(0, Number.MAX_SAFE_INTEGER)")

                # 关键：等待页面稳定
                print("  [滚动] 等待页面稳定...")
                await asyncio.sleep(0.8)

                # ===== 验证滚动效果 =====
                scroll_verify = await page.evaluate("""
                    () => {
                        return {
                            windowScrollY: window.scrollY,
                            documentHeight: document.documentElement.scrollHeight,
                            viewportHeight: window.innerHeight,
                            isAtBottom: (window.scrollY + window.innerHeight) >= document.documentElement.scrollHeight - 100
                        };
                    }
                """)
                print(f"  [滚动诊断] scrollY={scroll_verify['windowScrollY']:.0f}, " +
                       f"docHeight={scroll_verify['documentHeight']:.0f}, " +
                       f"viewport={scroll_verify['viewportHeight']:.0f}, " +
                       f"到底={scroll_verify['isAtBottom']}")

                print("  [滚动] 滚动完成")
            except Exception as e:
                print(f"  [滚动] 滚动失败（忽略）: {e}")

            # ===== 优化8: 暂时禁用网络监听，直接使用复制按钮 =====
            # TODO: DeepSeek响应格式解析待完善
            clipboard_content = None
            content_source = None
            content_retrieval_start = time.time()

            # 添加重试机制：最多尝试3次
            max_retries = 3

            # 以输入框位置为基准限定复制按钮搜索范围
            # 复制按钮应该在输入框上方 600px 范围内（页面滚动到底后）
            # 2026-05-02: 从350px扩展至600px，适配GM/DB长响应场景（复制按钮可达400-600px以上）
            min_y = None
            INPUT_BOX_SEARCH_RANGE = 600  # 输入框上方搜索范围（像素）
            try:
                if input_element:
                    input_box = await input_element.bounding_box()
                    if input_box:
                        min_y = input_box['y'] - INPUT_BOX_SEARCH_RANGE
                        sys.stderr.write(f"[复制操作] 以输入框为基准约束: Y > {min_y:.0f}（输入框 Y={input_box['y']:.0f}，上方{INPUT_BOX_SEARCH_RANGE}px范围内）\n")
                else:
                    sys.stderr.write(f"[复制操作] 无输入框，不设置 Y 约束\n")
            except Exception as e:
                sys.stderr.write(f"[复制操作] 获取输入框位置失败: {e}，不设置 Y 约束\n")
            except Exception as e:
                sys.stderr.write(f"[复制操作] 获取参考位置失败: {e}\n")
                sys.stderr.flush()

            for retry in range(max_retries):
                if retry > 0:
                    sys.stderr.write(f"\n[重试] 第 {retry + 1} 次尝试查找复制按钮...\n")
                    sys.stderr.flush()
                    # 等待页面稳定，不主动滚动
                    await asyncio.sleep(0.5)

                # 直接使用复制按钮方式
                sys.stderr.write("\n" + "="*50 + "\n")
                sys.stderr.write(f"[复制操作] 尝试复制按钮 (第{retry + 1}次)...\n")
                sys.stderr.write("="*50 + "\n")
                sys.stderr.flush()
                # MONITOR: 开始查找复制按钮
                stage_start = time.time()
                print(f"###MONITOR###{{\"stage\":\"copy_locate_start\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f}}}", flush=True)
                find_start = time.time()
                copy_button = await handler.find_copy_buttons(input_element, min_y=min_y)
                iprint(f"[性能] 复制按钮查找耗时: {(time.time() - find_start)*1000:.0f}ms")
                sys.stderr.write(f"[复制操作] 查找结果: {'找到' if copy_button else '未找到'}\n")
                sys.stderr.flush()
                # MONITOR: 复制按钮查找完成
                print(f"###MONITOR###{{\"stage\":\"copy_locate_done\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"found\":{str(copy_button is not None).lower()}}}", flush=True)

                # 优先使用预复制内容（如千问"复制为Markdown"已在 find_copy_buttons 中完成）
                if hasattr(handler, '_pre_copied_content') and handler._pre_copied_content:
                    clipboard_content = handler._pre_copied_content
                    handler._pre_copied_content = None
                    content_source = "复制按钮(Markdown)"
                    content_retrieval_time = time.time() - content_retrieval_start
                    sys.stderr.write(f"\n[复制操作] OK 通过预复制获取Markdown内容")
                    sys.stderr.flush()
                    break  # 成功，跳出重试循环
                elif copy_button:
                    # 获取要排除的内容（防止并发剪贴板冲突）
                    exclude_content = getattr(handler, '_current_prompt', None)
                    clipboard_content = await click_copy_button_and_get_content(page, copy_button, exclude_content=exclude_content)
                    # Cycle 29: 剪贴板锁定标记检测 — 跳过剩余重试
                    if clipboard_content == "_CLIPBOARD_PERMANENTLY_LOCKED":
                        sys.stderr.write("[复制操作] 剪贴板被系统锁定，跳过剩余重试\n")
                        clipboard_content = None
                        break
                    if clipboard_content:
                        content_source = "复制按钮"
                        content_retrieval_time = time.time() - content_retrieval_start
                        sys.stderr.write(f"\n[复制操作] OK 通过复制按钮获取内容: {len(clipboard_content)} 字符\n")
                        sys.stderr.write(f"[耗时] 复制按钮方式耗时: {content_retrieval_time*1000:.0f}ms\n")
                        sys.stderr.flush()
                        # MONITOR: 复制完成
                        elapsed = time.time() - total_start
                        print(f"###MONITOR###{{\"stage\":\"copy_done\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"length\":{len(clipboard_content)}}}", flush=True)
                        break  # 成功，跳出重试循环
                    else:
                        sys.stderr.write(f"[复制操作] 找到按钮但复制内容为空，清除历史坐标避免重复命中错误按钮\n")
                        sys.stderr.flush()
                        try:
                            handler.copy_finder.history.history.clear()
                            # 同时清除文件，防止重试子进程重新加载错误坐标
                            hf = handler.copy_finder.history.history_file
                            if hf and os.path.exists(hf):
                                import json as _json
                                with open(hf, 'w', encoding='utf-8') as _f:
                                    _json.dump([], _f)
                        except Exception:
                            pass
                else:
                    sys.stderr.write(f"[复制操作] 未找到复制按钮\n")
                    sys.stderr.flush()

                if retry < max_retries - 1:
                    sys.stderr.write(f"[重试] 等待1秒后重试...\n")
                    sys.stderr.flush()
                    await asyncio.sleep(1)

            # 保存内容
            if clipboard_content:
                sys.stderr.write(f"[DEBUG] 成功获取内容（来源: {content_source}），准备保存到文件\n")
                sys.stderr.flush()

                # 显示总耗时对比
                print(f"\n{'='*50}")
                print(f"[性能统计] 内容获取方式: {content_source}")
                print(f"[性能统计] 获取耗时: {content_retrieval_time*1000:.0f}ms")
                print(f"{'='*50}")

                save_path = save_clipboard_to_file(clipboard_content, platform_name, input_text[:15])

                sys.stderr.write(f"[DEBUG] save_path: {save_path}\n")
                sys.stderr.flush()

                if save_path:
                    sys.stderr.write(f"[DEBUG] 文件已保存，准备输出路径到 stdout\n")
                    sys.stderr.flush()

                    # 统一使用 safe_output
                    safe_output(f"\n@@@PATH_START@@@{save_path}@@@PATH_END@@@\n")
                    safe_output(f"\n###RESULT_PATH###:{save_path}\n")

                    sys.stderr.write("[DEBUG] 路径已输出到 stdout\n")
                    sys.stderr.flush()
                else:
                    sys.stderr.write("[DEBUG] save_path 为空，文件保存失败\n")
                    sys.stderr.flush()
            else:
                sys.stderr.write("[ERROR] 复制操作失败，未获取到任何内容\n")
                sys.stderr.flush()
                print("[ERROR] 复制操作失败，未获取到任何内容")
                # 保存一个错误文件，让 proxy 知道发生了什么
                error_content = '{"error": "复制按钮定位或点击失败，无法获取响应内容"}'
                save_path = save_clipboard_to_file(error_content, platform_name, "error")
                if save_path:
                    safe_output(f"\n###RESULT_PATH###:{save_path}\n")
                    print(f"[ERROR] 已保存错误信息到: {save_path}")
        
        else:
            iprint(f"[错误] 当前平台 {platform_name} 不支持附件上传模式")
            # 如果是 DeepSeek 但没有方法，给出更具体的错误
            if platform_name == "DeepSeek" and not hasattr(handler, 'upload_file_with_filechooser'):
                iprint(f"[调试] 处理器是 DeepSeekHandler 但缺少 upload_file_with_filechooser 方法")
            elif platform_name != "DeepSeek":
                iprint(f"[调试] 平台名称应该是 'DeepSeek'，但却是 '{platform_name}'")
            elapsed = time.time() - monitor_start
            print(f"###MONITOR###{{\"stage\":\"error\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"error\":\"unsupported_attach_mode\"}}", flush=True)
    
    else:
        # 纯文本模式
        iprint("\n" + "="*60)
        iprint("执行纯文本模式")
        iprint("="*60)

        # ===== 性能计时：各阶段耗时 =====
        stage_start = time.time()
        total_start = time.time()

        # 定位输入框
        input_element = await handler.find_input_box()
        iprint(f"[性能] 输入框定位耗时: {(time.time() - stage_start)*1000:.0f}ms")
        
        if not input_element:
            # Cycle 29: Kimi 输入框未找到 → 重载页面重试
            if isinstance(handler, KimiHandler):
                iprint("[Kimi] 输入框未找到，重载页面重试...")
                try:
                    await page.goto(target_url, wait_until='domcontentloaded', timeout=30000)
                    await asyncio.sleep(3)
                    input_element = await handler.find_input_box()
                    if input_element:
                        iprint("[Kimi] 重载后找到输入框")
                    else:
                        iprint("[错误] 重载后仍未找到输入框")
                except Exception as e:
                    iprint(f"[Kimi] 重载失败: {e}")

            # Doubao 输入框未找到 → 可能是登录状态丢失，重新检查登录
            if isinstance(handler, DoubaoHandler):
                iprint("[豆包] 输入框未找到，重新检查登录状态...")
                logged_in = await handler.check_login_status()
                if not logged_in:
                    iprint("[豆包] 登录状态已丢失，等待重新登录...")
                    login_success = await handler.wait_for_login(timeout=300)
                    if login_success:
                        iprint("[豆包] 重新登录成功，查找输入框...")
                        await asyncio.sleep(2)
                        input_element = await handler.find_input_box()
                        if input_element:
                            iprint("[豆包] 登录后找到输入框")
                        else:
                            iprint("[错误] 登录后仍未找到输入框")
                    else:
                        iprint("[错误] 豆包重新登录失败")

            if not input_element:
                iprint("[错误] 没有找到输入框，退出")
                elapsed = time.time() - total_start
                print(f"###MONITOR###{{\"stage\":\"error\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"error\":\"input_not_found\"}}", flush=True)
                await browser_manager.close(keep_browser=True)
                return

        # MONITOR: 输入框找到
        elapsed = time.time() - total_start
        print(f"###MONITOR###{{\"stage\":\"input_found\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f}}}", flush=True)

        # 聚焦输入框
        await handler.focus_input_box(input_element)

        # ===== 优化8: 网络拦截（暂时禁用，回退到复制按钮）=====
        # TODO: 网络拦截解析SSE格式有问题，暂时禁用
        interceptor = None
        # try:
        #     interceptor = await setup_network_interceptor(page)
        #     iprint("[优化8] 网络拦截已启动")
        # except Exception as e:
        #     iprint(f"[优化8] 网络拦截启动失败: {e}，将使用剪贴板方式")

        # 填写prompt并提交
        stage_start = time.time()
        submit_success, input_text = await fill_and_submit(page, handler, input_element, text_data)
        iprint(f"[性能] 填写提交耗时: {(time.time() - stage_start)*1000:.0f}ms")

        if not submit_success:
            iprint("[错误] 提交失败")
            elapsed = time.time() - total_start
            print(f"###MONITOR###{{\"stage\":\"error\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"error\":\"submit_failed\"}}", flush=True)
            if interceptor:
                await interceptor.stop_intercept()
            await browser_manager.close(keep_browser=True)
            return

        # MONITOR: 提交成功
        elapsed = time.time() - total_start
        print(f"###MONITOR###{{\"stage\":\"submitted\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"prompt_len\":{len(input_text) if input_text else 0}}}", flush=True)

        # Kimi：提交后检测是否触发了登录弹窗（侧边栏关闭时的场景）
        if isinstance(handler, KimiHandler) and hasattr(handler, 'detect_login_popup'):
            await asyncio.sleep(1)
            if await handler.detect_login_popup():
                iprint("[Kimi] 提交触发了登录弹窗，等待用户登录...")
                login_ok = await handler._wait_for_login_completion(timeout=300)
                if not login_ok:
                    iprint("[错误] Kimi 登录失败，退出")
                    elapsed = time.time() - total_start
                    print(f"###MONITOR###{{\"stage\":\"error\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"error\":\"kimi_login_failed\"}}", flush=True)
                    await browser_manager.close(keep_browser=True)
                    return
                # 登录成功后刷新页面，重新提交
                iprint("[Kimi] 登录成功，刷新页面重新提交...")
                try:
                    await page.goto(target_url, wait_until='domcontentloaded', timeout=30000)
                    await asyncio.sleep(3)
                except Exception as e:
                    iprint(f"[Kimi] 刷新失败: {e}")
                # 重新查找输入框并提交
                input_element = await handler.find_input_box()
                if input_element:
                    await handler.focus_input_box(input_element)
                    submit_success, input_text = await fill_and_submit(page, handler, input_element, text_data)
                    if not submit_success:
                        iprint("[错误] Kimi 重新提交失败")
                        elapsed = time.time() - total_start
                        print(f"###MONITOR###{{\"stage\":\"error\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"error\":\"kimi_resubmit_failed\"}}", flush=True)
                        await browser_manager.close(keep_browser=True)
                        return
                else:
                    iprint("[错误] Kimi 登录后未找到输入框")
                    elapsed = time.time() - total_start
                    print(f"###MONITOR###{{\"stage\":\"error\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"error\":\"kimi_login_no_input\"}}", flush=True)
                    await browser_manager.close(keep_browser=True)
                    return

        # 等待响应（优化6: 预加载）
        # 创建预加载管理器
        preload_manager = None
        preload_selectors = None
        if _BROWSER_AUTOMATION_LOADED:
            try:
                preload_manager = _PreloadManager(page)
                preload_selectors = [
                    ("input_box", 'textarea, [contenteditable="true"], .chat-input'),
                    ("copy_area", '.response-actions, .message-footer, [class*="copy"]'),
                ]
                print("  [预加载] 已启动元素预加载")
            except Exception as e:
                print(f"  [预加载] 初始化失败: {e}")
                preload_manager = None
        else:
            print("  [预加载] 外部模块未加载，跳过预加载")

        stage_start = time.time()
        stable, content, length = await wait_for_page_stable_streaming(
            page, timeout=args.timeout,
            preload_manager=preload_manager,
            preload_selectors=preload_selectors
        )
        iprint(f"[性能] 等待响应耗时: {(time.time() - stage_start)*1000:.0f}ms")

        # 检查提交是否成功（stable=False 表示无新内容生成）
        if not stable:
            iprint("\n[错误] 提交失败或响应未生成，跳过复制按钮操作")
            iprint("  可能原因：prompt 未成功提交、网络问题、或平台限制")
            elapsed = time.time() - total_start
            print(f"###MONITOR###{{\"stage\":\"error\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"error\":\"response_not_stable\"}}", flush=True)
            await browser_manager.close(keep_browser=True)
            return

        # MONITOR: 响应完成（纯文本模式）
        elapsed = time.time() - total_start
        print(f"###MONITOR###{{\"stage\":\"response_complete\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"length\":{length}}}", flush=True)

        # 保存页面内容作为预复制内容，防止复制按钮定位失败时内容丢失
        # 使用 _response_page_content 而非 _pre_copied_content，因为 find_copy_buttons 会重置后者
        if content:
            handler._response_page_content = content
            print(f"  [预复制] 已保存页面内容 ({len(content)} 字符) 作为复制回退", flush=True)

        # 保存预加载管理器供后续使用
        if preload_manager:
            page._preload_manager = preload_manager

        # 豆包侧边栏处理已禁用：豆包左侧导航栏是正常页面布局，不需要关闭
        # 之前 handle_doubao_sidebar() 误判导航栏为弹出侧边栏，关闭失败后刷新页面导致回复内容丢失

        # ===== 关键修复：流式响应完成后，强制滚动到页面底部 =====
        # 后台运行时浏览器不会自动滚动，必须强制滚动确保最新回复可见
        print("  [滚动] 强制滚动到页面底部，确保最新回复可见...")
        try:
            # 方式1: 多次滚动主窗口（确保触发所有滚动事件）
            for i in range(5):
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await asyncio.sleep(0.15)
            print("  [滚动] window.scrollTo 完成 5 次")

            # 方式2: 滚动所有可滚动容器（更全面的选择器）
            scroll_result = await page.evaluate("""
                () => {
                    const scrolled = [];
                    const selectors = [
                        '[class*="scroll"]', '[class*="chat"]', '[class*="message"]',
                        '[class*="conversation"]', '[class*="thread"]', '[class*="content"]',
                        '[class*="react-scroll"]', '[class*="ReactScroll"]',
                        '.rc-scroll', '.ant-scroll', '.semi-scroll',
                        '[data-scroll]', '[style*="overflow"]',
                        'main', 'article', 'section', 'div[overflow]'
                    ];
                    selectors.forEach(sel => {
                        try {
                            document.querySelectorAll(sel).forEach(el => {
                                if (el.scrollHeight > el.clientHeight) {
                                    const oldTop = el.scrollTop;
                                    el.scrollTop = el.scrollHeight;
                                    if (el.scrollTop !== oldTop) {
                                        scrolled.push({tag: el.tagName, class: el.className.substring(0, 40)});
                                    }
                                }
                            });
                        } catch(e) {}
                    });
                    return scrolled;
                }
            """)
            await asyncio.sleep(0.5)
            if scroll_result:
                print(f"  [滚动] 滚动了 {len(scroll_result)} 个容器")

            # 方式3: 多次使用 End 键
            for i in range(5):
                await page.keyboard.press('End')
                await asyncio.sleep(0.15)

            # 方式4: PageDown 确保到底
            await page.keyboard.press('PageDown')
            await asyncio.sleep(0.3)

            # 方式5: 最后确认滚动
            await page.evaluate("window.scrollTo(0, Number.MAX_SAFE_INTEGER)")

            # 关键：等待页面稳定
            print("  [滚动] 等待页面稳定...")
            await asyncio.sleep(0.8)

            # ===== 验证滚动效果 =====
            scroll_verify = await page.evaluate("""
                () => {
                    return {
                        windowScrollY: window.scrollY,
                        documentHeight: document.documentElement.scrollHeight,
                        viewportHeight: window.innerHeight,
                        isAtBottom: (window.scrollY + window.innerHeight) >= document.documentElement.scrollHeight - 100
                    };
                }
            """)
            print(f"  [滚动诊断] scrollY={scroll_verify['windowScrollY']:.0f}, " +
                   f"docHeight={scroll_verify['documentHeight']:.0f}, " +
                   f"viewport={scroll_verify['viewportHeight']:.0f}, " +
                   f"到底={scroll_verify['isAtBottom']}")

            print("  [滚动] 滚动完成")
        except Exception as e:
            print(f"  [滚动] 滚动失败（忽略）: {e}")

        # ===== 优化8: 优先尝试网络拦截获取内容 =====
        clipboard_content = None
        content_source = None
        content_retrieval_start = time.time()  # 记录内容获取开始时间

        # 停止网络拦截并获取捕获的内容
        if interceptor:
            await interceptor.stop_intercept()
            clipboard_content = interceptor.get_captured_content()
            if clipboard_content:
                content_source = "网络拦截"
                content_retrieval_time = time.time() - content_retrieval_start
                print(f"\n[优化8] ✅ 从网络拦截获取内容: {len(clipboard_content)} 字符")
                sys.stderr.write(f"[耗时]  网络拦截方式耗时: {content_retrieval_time*1000:.0f}ms")

        # 如果网络拦截失败，回退到复制按钮方式
        if not clipboard_content:
            # 复制按钮查找仅尝试1次，失败后立即报错（由上层调用方决定是否重试整个流程）
            max_retries = 1

            # 以输入框位置为基准限定复制按钮搜索范围
            # 复制按钮应该在输入框上方 600px 范围内（页面滚动到底后）
            # 2026-05-02: 从350px扩展至600px，适配GM/DB长响应场景（复制按钮可达400-600px以上）
            min_y = None
            INPUT_BOX_SEARCH_RANGE = 600  # 输入框上方搜索范围（像素）
            try:
                if input_element:
                    input_box = await input_element.bounding_box()
                    if input_box:
                        min_y = input_box['y'] - INPUT_BOX_SEARCH_RANGE
                        sys.stderr.write(f"[复制操作] 以输入框为基准约束: Y > {min_y:.0f}（输入框 Y={input_box['y']:.0f}，上方{INPUT_BOX_SEARCH_RANGE}px范围内）\n")
                else:
                    sys.stderr.write(f"[复制操作] 无输入框，不设置 Y 约束\n")
            except Exception as e:
                sys.stderr.write(f"[复制操作] 获取输入框位置失败: {e}，不设置 Y 约束\n")
            except Exception as e:
                sys.stderr.write(f"[复制操作]  获取参考位置失败: {e}")

            for retry in range(max_retries):
                if retry > 0:
                    sys.stderr.write(f"\n[重试] 第 {retry + 1} 次尝试查找复制按钮...\n")
                    sys.stderr.flush()
                    # 等待页面稳定，不主动滚动
                    await asyncio.sleep(0.5)

                sys.stderr.write("\n" + "="*50 + "\n")
                sys.stderr.write(f"[复制操作] 尝试复制按钮 (第{retry + 1}次)...\n")
                sys.stderr.write("="*50 + "\n")
                sys.stderr.flush()
                # MONITOR: 开始查找复制按钮
                print(f"###MONITOR###{{\"stage\":\"copy_locate_start\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f}}}", flush=True)
                find_start = time.time()
                copy_button = await handler.find_copy_buttons(input_element, min_y=min_y)
                iprint(f"[性能] 复制按钮查找耗时: {(time.time() - find_start)*1000:.0f}ms")
                sys.stderr.write(f"[复制操作] 查找结果: {'找到' if copy_button else '未找到'}\n")
                sys.stderr.flush()
                # MONITOR: 复制按钮查找完成
                print(f"###MONITOR###{{\"stage\":\"copy_locate_done\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"found\":{str(copy_button is not None).lower()}}}", flush=True)

                # 优先使用预复制内容（如千问"复制为Markdown"已在 find_copy_buttons 中完成）
                if hasattr(handler, '_pre_copied_content') and handler._pre_copied_content:
                    clipboard_content = handler._pre_copied_content
                    handler._pre_copied_content = None
                    content_source = "复制按钮(Markdown)"
                    content_retrieval_time = time.time() - content_retrieval_start
                    sys.stderr.write(f"\n[复制操作] OK 通过预复制获取Markdown内容: {len(clipboard_content)} 字符\n")
                    sys.stderr.write(f"[耗时] 预复制方式耗时: {content_retrieval_time*1000:.0f}ms\n")
                    sys.stderr.flush()
                    # MONITOR: 复制完成（预复制）
                    elapsed = time.time() - total_start
                    print(f"###MONITOR###{{\"stage\":\"copy_done\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"length\":{len(clipboard_content)},\"method\":\"pre_copy\"}}", flush=True)
                    break
                elif copy_button:
                    # 获取要排除的内容（防止并发剪贴板冲突）
                    exclude_content = getattr(handler, '_current_prompt', None)
                    clipboard_content = await click_copy_button_and_get_content(page, copy_button, exclude_content=exclude_content)
                    # Cycle 29: 剪贴板锁定标记检测 — 跳过剩余重试
                    if clipboard_content == "_CLIPBOARD_PERMANENTLY_LOCKED":
                        sys.stderr.write("[复制操作] 剪贴板被系统锁定，跳过剩余重试\n")
                        clipboard_content = None
                        break
                    if clipboard_content:
                        content_source = "复制按钮"
                        content_retrieval_time = time.time() - content_retrieval_start
                        sys.stderr.write(f"\n[复制操作] OK 通过复制按钮获取内容: {len(clipboard_content)} 字符\n")
                        sys.stderr.write(f"[耗时] 复制按钮方式耗时: {content_retrieval_time*1000:.0f}ms\n")
                        sys.stderr.flush()
                        # MONITOR: 复制完成
                        elapsed = time.time() - total_start
                        print(f"###MONITOR###{{\"stage\":\"copy_done\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"length\":{len(clipboard_content)}}}", flush=True)
                        break

                if retry < max_retries - 1:
                    sys.stderr.write(f"[重试] 等待1秒后重试...\n")
                    sys.stderr.flush()
                    await asyncio.sleep(1)

        # 最终回退：复制按钮全部失败但已保存页面内容
        if not clipboard_content and hasattr(handler, '_response_page_content') and handler._response_page_content:
            clipboard_content = handler._response_page_content
            handler._response_page_content = None
            content_source = "页面内容回退"
            content_retrieval_time = time.time() - content_retrieval_start
            sys.stderr.write(f"\n[复制操作] OK 通过页面内容回退获取: {len(clipboard_content)} 字符\n")
            sys.stderr.write(f"[耗时] 页面内容回退耗时: {content_retrieval_time*1000:.0f}ms\n")
            sys.stderr.flush()
            elapsed = time.time() - total_start
            print(f"###MONITOR###{{\"stage\":\"copy_done\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"length\":{len(clipboard_content)},\"method\":\"page_content_fallback\"}}", flush=True)

        # 保存内容
        if clipboard_content:
            sys.stderr.write(f"[DEBUG] 成功获取内容（来源: {content_source}），准备保存到文件\n")
            sys.stderr.flush()

            # 显示总耗时对比
            print(f"\n{'='*50}")
            print(f"[性能统计] 内容获取方式: {content_source}")
            print(f"[性能统计] 获取耗时: {content_retrieval_time*1000:.0f}ms")
            print(f"{'='*50}")

            save_path = save_clipboard_to_file(clipboard_content, platform_name, input_text[:15])

            sys.stderr.write(f"[DEBUG] save_path: {save_path}\n")
            sys.stderr.flush()

            if save_path:
                safe_output(f"\n@@@PATH_START@@@{save_path}@@@PATH_END@@@\n")
                safe_output(f"\n###RESULT_PATH###:{save_path}\n")

                sys.stderr.write("[DEBUG] 路径已输出到 stdout\n")
                sys.stderr.flush()
            else:
                sys.stderr.write("[DEBUG] save_path 为空，文件保存失败\n")
                sys.stderr.flush()
        else:
            sys.stderr.write("[ERROR] 复制操作失败，未获取到任何内容\n")
            sys.stderr.flush()
            print("[ERROR] 复制操作失败，未获取到任何内容")
            print("[COPY_FAILED] 页面响应已完成但复制按钮定位失败")
            # MONITOR: 复制失败
            elapsed = time.time() - total_start
            print(f"###MONITOR###{{\"stage\":\"error\",\"platform\":\"{platform_name}\",\"time\":{elapsed:.1f},\"error\":\"copy_failed\"}}", flush=True)
            # 保存一个错误文件，让 multi_search 知道发生了什么
            error_content = '{"error": "COPY_FAILED: 页面响应已完成但复制按钮定位或点击失败，无法获取响应内容"}'
            save_path = save_clipboard_to_file(error_content, platform_name, "error")
            if save_path:
                safe_output(f"\n###RESULT_PATH###:{save_path}\n")
                print(f"[ERROR] 已保存错误信息到: {save_path}")
    
    # 输出完成信息
    iprint("\n" + "="*60)
    iprint("操作完成！")
    iprint("="*60)
    # 输出各阶段耗时汇总
    if 'total_start' in dir():
        iprint(f"[性能汇总] 总耗时: {(time.time() - total_start)*1000:.0f}ms")
    iprint(f"浏览器调试端口: {browser_manager.cdp_port}")
    iprint(f"浏览器进程PID: {browser_manager.browser_pid}")
    iprint("浏览器保持运行，下次运行可复用")

    # 保存状态（更新最后请求时间）
    browser_manager.save_state()

    await browser_manager.close(keep_browser=True)
    await asyncio.sleep(0.5)
    return None


async def llmchat_resp(attachment_file=None, platform="DS", prompt_file=None, prompt_text=None, timeout=300):
    """
    通用大模型调用函数
    :param attachment_file: 附件文件路径（对应 -f 参数）
    :param platform: 大模型平台 "DS"/"DB"/"KM"
    :param prompt_file: prompt文件路径（对应 -df 参数）
    :param prompt_text: prompt文本内容（对应 -d 参数）
    :param timeout: 超时时间（秒）
    :return: 大模型响应的原始数据
    """
    iprint(f"\n{'='*60}")
    iprint(f"【大模型调用】平台: {platform}, 超时: {timeout}秒")
    if attachment_file:
        iprint(f"【附件文件】: {attachment_file}")
    if prompt_file:
        iprint(f"【prompt文件】: {prompt_file}")
    elif prompt_text:
        iprint(f"【prompt文本】: {prompt_text[:50]}...")
    iprint(f"{'='*60}")
    
    # 参数校验
    if prompt_file and prompt_text:
        raise ValueError("prompt_file 和 prompt_text 不能同时使用")
    
    if not attachment_file and not prompt_file and not prompt_text:
        raise ValueError("必须提供 attachment_file、prompt_file 或 prompt_text 之一")
    
    # 备份原始命令行参数
    sys_argv = sys.argv.copy()
    global DEBUG
    original_debug = DEBUG
    
    # 临时文件列表（用于清理）
    temp_files = []
    
    try:
        # 构建命令行参数
        sys.argv = [sys.argv[0]]
        
        # 平台参数
        if platform == "DS":
            sys.argv.append("--DS")
        elif platform == "DB":
            sys.argv.append("--DB")
        elif platform == "KM":
            sys.argv.append("--KM")
        elif platform == "QW":
            sys.argv.append("--QW")
        elif platform == "BO" or platform == "BS":
            sys.argv.append("--BO")

        # -f 参数：附件文件
        if attachment_file:
            sys.argv.extend(["--file", attachment_file])
        
        # ===== 关键修正：根据参数类型选择不同的参数 =====
        if prompt_file:
            # 情况：有 prompt 文件 → 使用 --df
            sys.argv.append("--df")
            sys.argv.append(prompt_file)
            iprint(f"[参数] 使用 --df: {prompt_file}")
            
        elif prompt_text:
            # 情况：有 prompt 文本 → 使用 --d（数据字符串）
            sys.argv.append("--d")
            sys.argv.append(prompt_text)
            iprint(f"[参数] 使用 --d: {prompt_text[:50]}...")
        
        # 超时参数
        sys.argv.extend(["--timeout", str(timeout)])
        
        # 强制关闭调试模式
        DEBUG = False
        
        # 捕获输出
        import io
        stdout_capture = io.StringIO()
        stderr_capture = io.StringIO()
        
        iprint("[调用] 执行原脚本主函数...")
        iprint(f"[命令行] {' '.join(sys.argv)}")
        
        original_stdout = sys.stdout
        original_stderr = sys.stderr
        start_time = time.time()
        
        try:
            sys.stdout = stdout_capture
            sys.stderr = stderr_capture
            await main()
        finally:
            sys.stdout = original_stdout
            sys.stderr = original_stderr

        elapsed = time.time() - start_time
        sys.stderr.write(f"[耗时]  大模型调用完成，耗时: {elapsed:.1f}秒")

        # 将捕获的输出打印到控制台（便于调试）
        captured_output = stdout_capture.getvalue()
        if captured_output:
            print("\n--- llmchat 执行日志 ---")
            print(captured_output)
            print("--- 日志结束 ---\n")
        
        DEBUG = original_debug
        output = stdout_capture.getvalue()
        
        # 解析输出找到结果文件
        import re
        result_file = None
        
        # 尝试多种路径标记
        path_match = re.search(r'@@@PATH_START@@@(.+?)@@@PATH_END@@@', output)
        if path_match:
            result_file = path_match.group(1).strip()
            iprint(f"[结果] 从PATH标记找到文件: {result_file}")
        
        if not result_file:
            path_match = re.search(r'###RESULT_PATH###:([^\n]+)', output)
            if path_match:
                result_file = path_match.group(1).strip()
                iprint(f"[结果] 从RESULT_PATH找到文件: {result_file}")
        
        if not result_file:
            import glob
            txt_files = glob.glob(os.path.join(LLMRSP_DIR, "*.txt"))
            if txt_files:
                # 只使用本次调用期间生成的文件，防止误用旧缓存数据
                recent_files = [f for f in txt_files if os.path.getmtime(f) > start_time]
                if recent_files:
                    recent_files.sort(key=lambda x: os.path.getmtime(x), reverse=True)
                    result_file = recent_files[0]
                    iprint(f"[结果] 使用本次调用期间生成的文件: {result_file}")
                else:
                    iprint(f"[警告] llmRsp目录中无本次调用产生的新文件，不使用历史缓存")
        
        if result_file and os.path.exists(result_file):
            with open(result_file, 'r', encoding='utf-8') as f:
                result_content = f.read()
            
            iprint(f"[结果] 成功读取响应文件，大小: {len(result_content)} 字符")
            
            try:
                return json.loads(result_content)
            except json.JSONDecodeError:
                return result_content
        else:
            iprint(f"[错误] 未找到生成的结果文件")
            return None
            
    except Exception as e:
        iprint(f"[错误] 调用过程异常: {e}")
        traceback.print_exc()
        return None
    finally:
        sys.argv = sys_argv
        DEBUG = original_debug
        
        # 清理临时文件（如果有）
        for temp_file in temp_files:
            try:
                if os.path.exists(temp_file):
                    os.unlink(temp_file)
                    iprint(f"[清理] 已删除临时文件: {temp_file}")
            except:
                pass

def save_optimized_to_file(data, file_path=None):
    """
    【新增】保存优化后的数据到文件
    :param data: 优化后的数据
    :param file_path: 指定文件路径（可选）
    :return: 保存的文件路径
    """
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    
    if file_path is None:
        file_path = os.path.join(LLMRSP_DIR, f"optimized_data_{timestamp}.json")
    
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    
    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    
    iprint(f"[保存] 优化数据已保存到: {file_path}")
    return file_path


# ==================== 新平台处理器 ====================

class ChatGPTHandler(BaseHandler):
    """ChatGPT (chatgpt.com) 平台处理器

    页面特征：
    - 输入框: textarea 或 contenteditable div
    - 复制按钮: 响应区域底部的复制图标
    - 需要登录才能使用
    """

    def __init__(self, page):
        super().__init__(page, "ChatGPT")
        self.copy_finder = CopyButtonFinder(page, "ChatGPT")
        self._pre_copied_content = None

    async def check_login_status(self):
        """检查登录状态 - ChatGPT 特殊处理"""
        iprint(f"\n[{self.platform_name}] 检查登录状态...")

        # ChatGPT 未登录时会有 "Log in" 或 "Sign up" 按钮
        try:
            login_btn = self.page.locator('button:has-text("Log in"), button:has-text("Sign up"), a:has-text("Log in")').first
            if await login_btn.is_visible(timeout=2000):
                iprint("  [发现] 检测到登录按钮，未登录")
                return False
        except:
            pass

        # 已登录标志：存在可用的输入框
        input_selectors = [
            '#prompt-textarea',
            'textarea[placeholder*="Message"]',
            'textarea[data-id*="root"]',
            'div[contenteditable="true"]',
            'textarea',
        ]
        for selector in input_selectors:
            try:
                elem = self.page.locator(selector).first
                if await elem.is_visible(timeout=1500):
                    # 同 find_input_box：过滤 fallback textarea（wcDTda_fallbackTextarea 等）
                    cls = await elem.get_attribute('class') or ''
                    if 'fallback' in cls.lower():
                        continue
                    box = await elem.bounding_box()
                    if box and box['width'] > 100:
                        iprint(f"  [OK] 检测到输入框 ({selector})，已登录")
                        return True
            except:
                continue

        # 检查用户菜单（已登录标志）
        try:
            user_menu = self.page.locator('button[aria-label*="User"], [data-testid*="user"], [class*="user-menu"]').first
            if await user_menu.is_visible(timeout=1000):
                iprint("  [OK] 检测到用户菜单，已登录")
                return True
        except:
            pass

        iprint("  [WARN] 未检测到明确登录状态，默认认为未登录")
        return False

    async def find_input_box(self):
        """查找输入框 - ChatGPT 特定选择器"""
        iprint(f"\n[{self.platform_name}] 定位输入框...")

        selectors = [
            # 优先：新版 UI 的 contenteditable div（真实输入框，ChatGPT 2025+ 主要形态）
            'div[contenteditable="true"][id="prompt-textarea"]',
            'div[contenteditable="true"]',
            # 再：通过 data-id 或 placeholder 精确匹配 textarea（排除 fallback）
            'textarea[data-id*="root"]',
            'textarea[placeholder*="Message"]',
            'textarea[placeholder*="消息"]',
            'textarea[id="prompt-textarea"]',
            # 最后兜底：任意 textarea（但要过滤 wcDTda_fallbackTextarea 等隐藏 fallback）
            'textarea',
        ]

        def is_fallback_elem(elem_class: str) -> bool:
            """过滤隐藏的 fallback textarea（ChatGPT 页面有 wcDTda_fallbackTextarea）"""
            return 'fallback' in elem_class.lower()

        # 优先：is_visible(timeout=100) 快速跳过不存在元素，避免 wait_for 逐个等满超时
        for selector in selectors:
            try:
                elem = self.page.locator(selector).first
                if not await elem.is_visible(timeout=100):
                    continue
                cls = await elem.get_attribute('class') or ''
                if is_fallback_elem(cls):
                    dprint(f"  [跳过] fallback 元素: {cls[:60]}")
                    continue
                box = await elem.bounding_box()
                if box and box['width'] > 100:
                    iprint(f"  [OK] 找到输入框: {selector}")
                    return elem
            except:
                continue
        # 降级：.all() 逐个检查（兼容旧逻辑）
        for selector in selectors:
            try:
                elements = await self.page.locator(selector).all()
                for elem in elements:
                    if await elem.is_visible(timeout=500):
                        cls = await elem.get_attribute('class') or ''
                        if is_fallback_elem(cls):
                            continue
                        box = await elem.bounding_box()
                        if box and box['width'] > 100:
                            iprint(f"  [OK] 找到输入框 (fallback): {selector}")
                            return elem
            except:
                continue

        # 兜底：短间隔轮询等待输入框出现（ChatGPT 新对话页面有时输入框延迟出现）
        # Cycle 24: 3×0.5s → 2×0.5s poll, final 1s→0.5s
        iprint(f"  [等待] 输入框未找到，开始轮询等待（2×0.5s + 0.5s）...")
        for poll_i in range(2):
            await asyncio.sleep(0.5)
            for selector in selectors[:4]:
                try:
                    elem = self.page.locator(selector).first
                    if not await elem.is_visible(timeout=100):
                        continue
                    cls = await elem.get_attribute('class') or ''
                    if is_fallback_elem(cls):
                        continue
                    box = await elem.bounding_box()
                    if box and box['width'] > 100:
                        iprint(f"  [OK] 找到输入框 (轮询{poll_i+1}): {selector}")
                        return elem
                except:
                    continue
        # 最后一次短等待
        await asyncio.sleep(0.5)
        for selector in selectors[:4]:
            try:
                elem = self.page.locator(selector).first
                if not await elem.is_visible(timeout=2000):
                    continue
                cls = await elem.get_attribute('class') or ''
                if is_fallback_elem(cls):
                    continue
                box = await elem.bounding_box()
                if box and box['width'] > 100:
                    iprint(f"  [OK] 找到输入框 (最终重试): {selector}")
                    return elem
            except:
                continue
        return None

    async def fill_input(self, input_element, text):
        """ChatGPT 输入框填写 - 处理 wcDTda_fallbackTextarea 等隐藏 textarea"""
        self._current_prompt = text
        try:
            # 先尝试 JS focus + 触发事件（对隐藏 textarea 更可靠）
            is_visible = await input_element.is_visible(timeout=200)
            if not is_visible:
                iprint("  [ChatGPT] 输入框不可见，尝试 JS 强制 focus")
                await input_element.evaluate("""(el, t) => {
                    el.removeAttribute('style');
                    el.style.visibility = 'visible';
                    el.style.display = 'block';
                    el.focus();
                    const nativeInputValueSetter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value').set;
                    nativeInputValueSetter.call(el, t);
                    el.dispatchEvent(new Event('input', { bubbles: true }));
                    el.dispatchEvent(new Event('change', { bubbles: true }));
                }""", text)
                val = await input_element.evaluate('el => el.value')
                if val and len(val.strip()) > 0:
                    iprint(f"  [ChatGPT] JS 强制填写成功 ({len(val)} 字符)")
                    return True
                iprint("  [ChatGPT] JS 强制填写失败，尝试重新查找可见输入框")
                # 重新找一个可见输入框
                visible_selectors = [
                    '#prompt-textarea',
                    'div[contenteditable="true"]',
                    'textarea[placeholder*="Message"]',
                ]
                for sel in visible_selectors:
                    try:
                        elem = self.page.locator(sel).first
                        if await elem.is_visible(timeout=300):
                            box = await elem.bounding_box()
                            if box and box['width'] > 100:
                                input_element = elem
                                iprint(f"  [ChatGPT] 改用可见输入框: {sel}")
                                break
                    except:
                        continue
            # 通用 fill_input 逻辑
            return await super().fill_input(input_element, text)
        except Exception as e:
            iprint(f"  [ChatGPT] fill_input 异常: {e}")
            return False

    async def _click_scroll_to_bottom(self) -> bool:
        """点击 ChatGPT 原生'滚动到底部'按钮，返回是否成功到底。

        多种 selector 尝试 + JS 兜底扫描底部浮动按钮。
        """
        # 已知的 selector（覆盖不同版本 ChatGPT）
        selectors = [
            'button[data-testid="scroll-to-bottom-button"]',
            'button[data-testid*="scroll-to-bottom"]',
            'button[aria-label="Scroll to bottom"]',
            'button[aria-label="scroll to bottom"]',
            'button[aria-label*="Scroll to bottom"]',
            'button[aria-label*="scroll to bottom"]',
            'button[aria-label="滚动到底部"]',
            'button[aria-label*="滚动到底部"]',
            'button[title*="bottom"]',
            'button[title*="Bottom"]',
        ]
        for sel in selectors:
            try:
                btn = self.page.locator(sel).first
                if await btn.is_visible(timeout=500):
                    iprint(f"  [滚动] 原生按钮命中 selector: {sel}")
                    await btn.click()
                    await asyncio.sleep(0.5)
                    if not await btn.is_visible(timeout=500):
                        iprint("  [滚动] 原生滚动完成（按钮已消失，确认到底）")
                        return True
                    else:
                        iprint("  [滚动⚠] 点击后按钮仍可见，可能未到底")
                        return False
            except Exception:
                continue

        # JS 兜底：扫描页面底部中央的按钮（ChatGPT 滚动按钮通常在底部居中）
        try:
            clicked = await self.page.evaluate("""
                () => {
                    const buttons = Array.from(document.querySelectorAll('button'));
                    const vw = window.innerWidth, vh = window.innerHeight;
                    // 排除复制类按钮（aria-label 含 copy/复制/复制回复）
                    const COPY_LABELS = ['copy', '复制', 'copy message', 'copy response'];
                    const isCopyBtn = (btn) => {
                        const label = (btn.getAttribute('aria-label') || btn.title || '').toLowerCase();
                        return COPY_LABELS.some(k => label.includes(k));
                    };
                    const candidates = [];
                    for (const btn of buttons) {
                        if (isCopyBtn(btn)) continue;
                        const r = btn.getBoundingClientRect();
                        if (r.width < 10 || r.height < 10) continue;
                        const inBottom = r.top > vh * 0.55 && r.bottom < vh + 10;
                        const inCenter = r.left > vw * 0.2 && r.right < vw * 0.8;
                        const style = window.getComputedStyle(btn);
                        // 扩展：fixed/sticky/absolute 都算浮动按钮
                        const isFloat = ['fixed','sticky','absolute'].includes(style.position);
                        if (inBottom && inCenter && r.width < 160) {
                            const label = (btn.getAttribute('aria-label') || btn.title || btn.textContent || '').trim().substring(0,30);
                            candidates.push({label, pos: style.position, x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), isFloat, btn});
                            // 优先：isFloat 按钮
                            if (isFloat) {
                                btn.click();
                                return 'clicked:' + label;
                            }
                        }
                    }
                    // 次选：没有 isFloat 时，尝试空标签小按钮（ChatGPT scroll↓ 为 pos:relative 小圆圈）
                    // Cycle 33: 放宽过滤 — 真实滚动按钮 w=32-33，旧 c.w<30 会漏过
                    for (const c of candidates) {
                        if (!c.label && c.w < 45) {
                            c.btn.click();
                            return 'clicked_fallback:pos=' + c.pos + ',x=' + c.x + ',y=' + c.y;
                        }
                    }
                    return candidates.length > 0 ? 'candidates:' + JSON.stringify(candidates.map(c=>({label:c.label,pos:c.pos,x:c.x,y:c.y,w:c.w,isFloat:c.isFloat}))) : null;
                }
            """)
            if clicked:
                if clicked.startswith('clicked:') or clicked.startswith('clicked_fallback:'):
                    iprint(f"  [滚动] JS扫描命中底部按钮: '{clicked}'")
                    await asyncio.sleep(0.8)
                    return True
                else:
                    iprint(f"  [滚动] JS扫描发现候选但未点击: {clicked}")
        except Exception as e:
            iprint(f"  [滚动] JS扫描失败: {e}")

        iprint("  [滚动] 原生按钮未找到（页面已在底部或按钮不可见）")
        return False

    async def find_copy_buttons(self, input_element=None, min_y: float = None):
        """查找复制按钮 - ChatGPT专用"""
        iprint(f"\n[{self.platform_name}] ========== 开始查找复制按钮 ==========")
        self._pre_copied_content = None
        _find_start = time.time()

        # 获取输入框位置
        input_box = None
        if input_element:
            try:
                input_box = await input_element.bounding_box()
                if input_box:
                    iprint(f"  [输入框位置] X={input_box['x']:.0f}, Y={input_box['y']:.0f}")
            except Exception as e:
                iprint(f"  [警告] 获取输入框位置失败: {e}")

        # ===== 步骤1：历史坐标（O(1)，第二次起命中）=====
        try:
            best_coord = self.copy_finder.history.get_best_coord()
            if best_coord:
                target_x, target_y = best_coord
                # 统一约束：X=[ix-50, ix+300]，Y=[min_y+50, iy-5]
                y_ok = True
                if input_box:
                    x_min_h = input_box['x'] - 50
                    x_max_h = input_box['x'] + 300
                    y_min_h = (min_y + 50) if min_y is not None else 0
                    y_max_h = input_box['y'] - 5
                    y_ok = (y_min_h <= target_y <= y_max_h and
                            x_min_h <= target_x <= x_max_h)
                    if not y_ok:
                        iprint(f"  [历史] ({target_x:.0f},{target_y:.0f}) 超出约束范围，清除")
                        self.copy_finder.history.history.clear()
                if y_ok:
                    elem = await self.page.evaluate_handle(
                        f'() => document.elementFromPoint({target_x}, {target_y})')
                    if elem:
                        btn = elem.as_element()
                        box = await btn.bounding_box() if btn else None
                        if box and 10 <= box['width'] <= 100 and 10 <= box['height'] <= 100:
                            # P2修复：验证元素含copy关键词，防止误命中无关元素
                            try:
                                combined = await self.page.evaluate("""(btn) => {
                                    return [btn.textContent||'',btn.getAttribute('aria-label')||'',btn.getAttribute('title')||'',btn.getAttribute('class')||''].join(' ').toLowerCase();
                                }""", btn)
                                if not any(k in combined for k in ['copy', '复制', '拷贝', 'content_copy']):
                                    iprint(f"  [历史] ⚠️ 不含copy关键词，清除历史坐标")
                                    self.copy_finder.history.history.clear()
                                else:
                                    iprint(f"  [历史] ✅ elementFromPoint命中 ({box['x']:.0f},{box['y']:.0f})")
                                    self.copy_finder.history.update_cache(btn, box)
                                    iprint(f"  [性能] 历史坐标耗时: {(time.time()-_find_start)*1000:.0f}ms（命中）")
                                    return btn
                            except Exception:
                                iprint(f"  [历史] ✅ elementFromPoint命中 ({box['x']:.0f},{box['y']:.0f})")
                                self.copy_finder.history.update_cache(btn, box)
                                iprint(f"  [性能] 历史坐标耗时: {(time.time()-_find_start)*1000:.0f}ms（命中）")
                                return btn
                        elif not (0 < target_y < 2000):
                            iprint(f"  [历史] Y={target_y:.0f} 超出视口，清除无效历史坐标")
                            self.copy_finder.history.history.clear()
        except Exception as e:
            iprint(f"  [历史] 历史查找失败: {e}")

        # ===== 步骤2：滚动到底部 + hover最后一条响应 =====
        await self._click_scroll_to_bottom()
        try:
            for sel in ['[data-message-author-role="assistant"]', '.markdown', 'article']:
                elems = await self.page.locator(sel).all()
                if elems and await elems[-1].is_visible(timeout=100):
                    await elems[-1].hover(timeout=1000, force=True)
                    await asyncio.sleep(0.3)
                    iprint(f"  [hover] hover响应区域 ({sel})")
                    break
        except Exception:
            pass
        await self._click_scroll_to_bottom()

        # ===== 步骤3：精确 aria-label 倒序查找（统一坐标约束）=====
        exact_selectors = [
            'button[aria-label="复制回复"]',
            'button[aria-label="复制消息"]',
            'button[data-testid="copy-turn-action-button"]',
            'button[aria-label*="Copy"]',
            'button[aria-label*="copy"]',
            'button[aria-label*="复制"]',
        ]
        if input_box:
            gpt_x_min = input_box['x'] - 50
            gpt_x_max = input_box['x'] + 300
            gpt_y_min = (min_y + 50) if min_y is not None else 0
            gpt_y_max = input_box['y'] - 5
        for selector in exact_selectors:
            try:
                btns = await self.page.locator(selector).all()
                if not btns:
                    continue
                candidates = []
                for btn in btns:
                    try:
                        box = await btn.bounding_box()
                        if not box:
                            continue
                        cx = box['x'] + box['width'] / 2
                        cy = box['y'] + box['height'] / 2
                        if input_box and not (gpt_x_min <= cx <= gpt_x_max and gpt_y_min <= cy <= gpt_y_max):
                            continue
                        candidates.append({'btn': btn, 'cx': cx, 'cy': cy})
                    except Exception:
                        continue
                if candidates:
                    candidates.sort(key=lambda b: (-b['cy'], b['cx']))
                    best = candidates[0]
                    iprint(f"  [OK] 精确选择器命中({selector}): Y={best['cy']:.0f}, X={best['cx']:.0f}")
                    self.copy_finder.history.save(best['cx'], best['cy'], {'source': 'gpt_exact'})
                    iprint(f"  [性能] 复制按钮查找耗时: {(time.time()-_find_start)*1000:.0f}ms")
                    return best['btn']
            except Exception:
                continue

        # ===== 步骤4 fallback：在最后一个assistant消息区域内查找（统一坐标约束）=====
        try:
            for sel in ['[data-message-author-role="assistant"]', 'article']:
                elems = await self.page.locator(sel).all()
                if not elems:
                    continue
                last = elems[-1]
                if not await last.is_visible(timeout=100):
                    continue
                copy_btns = await last.locator('button:has(svg use), button[aria-label*="Copy"], button[data-testid="copy-turn-action-button"]').all()
                candidates = []
                for btn in copy_btns:
                    try:
                        box = await btn.bounding_box()
                        if not box:
                            continue
                        cx = box['x'] + box['width'] / 2
                        cy = box['y'] + box['height'] / 2
                        if input_box and not (gpt_x_min <= cx <= gpt_x_max and gpt_y_min <= cy <= gpt_y_max):
                            continue
                        if box['width'] < 10 or box['width'] > 80 or box['height'] < 10 or box['height'] > 80:
                            continue
                        candidates.append({'btn': btn, 'cx': cx, 'cy': cy})
                    except Exception:
                        continue
                if candidates:
                    candidates.sort(key=lambda b: (-b['cy'], b['cx']))
                    best = candidates[0]
                    iprint(f"  [fallback] 找到复制按钮: Y={best['cy']:.0f}, X={best['cx']:.0f}")
                    self.copy_finder.history.save(best['cx'], best['cy'], {'source': 'gpt_fallback'})
                    iprint(f"  [性能] 复制按钮查找耗时: {(time.time()-_find_start)*1000:.0f}ms")
                    return best['btn']
        except Exception as e:
            iprint(f"  [fallback] 查找失败: {e}")

        # ===== 步骤5 JS直点：坐标约束范围内最小图标按钮（无label，w=24~45，hover后出现）=====
        # 背景：日志多次出现"JS扫描发现候选但未点击: candidates:[{label:'',w:32,...}]"
        # 原因：步骤2末尾的 _click_scroll_to_bottom JS 扫描用 c.w < 30 过滤，w=32~33 的真实复制按钮被漏过
        # 此步骤在坐标约束范围内直接用 JS 查找并点击最靠近底部的小图标按钮
        try:
            y_min_js = (min_y + 50) if min_y is not None else 0
            y_max_js = input_box['y'] - 5 if input_box else 9999
            x_min_js = input_box['x'] - 50 if input_box else 0
            x_max_js = input_box['x'] + 300 if input_box else 9999
            result_js = await self.page.evaluate(f"""
                () => {{
                    const yMin={y_min_js}, yMax={y_max_js}, xMin={x_min_js}, xMax={x_max_js};
                    const COPY_LABELS = ['copy','复制','copy message','copy response'];
                    // 只用 aria-label / title 判断（不用 textContent，避免继承父容器文字误排除）
                    const isCopyExclude = (btn) => {{
                        const label = (btn.getAttribute('aria-label') || btn.title || '').trim();
                        if (!label) return false;  // 无明确label = 保留（小图标按钮）
                        const lower = label.toLowerCase();
                        return !COPY_LABELS.some(k => lower.includes(k));  // 有label但不是复制 = 排除
                    }};
                    const buttons = Array.from(document.querySelectorAll('button'));
                    const candidates = [];
                    const debugInfo = [];
                    for (const btn of buttons) {{
                        const r = btn.getBoundingClientRect();
                        if (!r || r.width < 10 || r.height < 10) continue;
                        if (r.width > 80 || r.height > 80) continue;  // 只要小图标按钮（含32-33px真实复制按钮）
                        const cx = r.left + r.width/2, cy = r.top + r.height/2;
                        if (cx < xMin || cx > xMax || cy < yMin || cy > yMax) continue;
                        // 到达这里说明尺寸和坐标都满足，再做label过滤
                        if (isCopyExclude(btn)) {{
                            debugInfo.push(`excluded:label=${{(btn.getAttribute('aria-label')||btn.title||'').trim().substring(0,20)}},x=${{Math.round(cx)}},y=${{Math.round(cy)}},w=${{Math.round(r.width)}}`);
                            continue;
                        }}
                        candidates.push({{btn, cx, cy, w: r.width}});
                        debugInfo.push(`candidate:x=${{Math.round(cx)}},y=${{Math.round(cy)}},w=${{Math.round(r.width)}}`);
                    }}
                    if (!candidates.length) return 'debug:' + debugInfo.slice(-10).join('|');
                    // 取 Y 最大（最靠近底部）的按钮
                    candidates.sort((a,b) => b.cy - a.cy);
                    candidates[0].btn.click();
                    return `clicked:x=${{Math.round(candidates[0].cx)}},y=${{Math.round(candidates[0].cy)}},w=${{Math.round(candidates[0].w)}}`;
                }}
            """)
            if result_js and result_js.startswith('debug:'):
                iprint(f"  [步骤5] 无 candidates，debugInfo: {result_js[6:]}")
            if result_js and result_js.startswith('clicked:'):
                iprint(f"  [步骤5 JS直点] ✅ {result_js}")
                # JS 已完成点击，等待剪贴板更新，然后读取并存入 _pre_copied_content
                # 不返回元素（避免 click_copy_button_and_get_content 再次 hover+click 导致双击）
                await asyncio.sleep(0.8)
                try:
                    clipboard_text = pyperclip.paste()
                    if clipboard_text and len(clipboard_text) > 20:
                        cx_val = float(result_js.split('x=')[1].split(',')[0])
                        cy_val = float(result_js.split('y=')[1].split(',')[0])
                        self.copy_finder.history.save(cx_val, cy_val, {'source': 'gpt_js_direct'})
                        self._pre_copied_content = clipboard_text
                        iprint(f"  [步骤5] 剪贴板读取成功: {len(clipboard_text)} 字符，存入预复制路径")
                        iprint(f"  [性能] 复制按钮查找耗时: {(time.time()-_find_start)*1000:.0f}ms")
                        return None  # 调用方通过 _pre_copied_content 读取，不再需要 copy_button
                    else:
                        iprint(f"  [步骤5] JS click 后剪贴板为空，可能需要 hover 激活，继续走兜底")
                except Exception as e2:
                    iprint(f"  [步骤5] 读取剪贴板失败: {e2}")
        except Exception as e:
            iprint(f"  [步骤5 JS直点] 失败: {e}")

        # ===== 步骤6: Playwright 穿透 shadow DOM 查找（ChatGPT 复制按钮可能在 shadow DOM 内）=====
        try:
            shadow_selectors = [
                'button[aria-label="Copy" i]',
                'button[aria-label*="Copy" i]',
                'button[title*="Copy" i]',
                'button[data-testid="copy-turn-action-button"]',
                '[data-message-author-role="assistant"] button',
            ]
            for sel in shadow_selectors:
                try:
                    btn = self.page.locator(sel).last
                    if await btn.is_visible(timeout=500):
                        box = await btn.bounding_box()
                        if box:
                            cx = box['x'] + box['width'] / 2
                            cy = box['y'] + box['height'] / 2
                            if input_box and (gpt_x_min <= cx <= gpt_x_max and gpt_y_min <= cy <= gpt_y_max):
                                iprint(f"  [shadow] Playwright命中复制按钮({sel}): Y={cy:.0f}, X={cx:.0f}")
                                self.copy_finder.history.save(cx, cy, {'source': 'gpt_shadow'})
                                return btn
                except Exception:
                    continue
        except Exception as e:
            iprint(f"  [shadow] 查找失败: {e}")

        # ===== 步骤7: DOM 文本提取回退（直接读取 assistant 消息文本）=====
        # Cycle 36: 去掉 is_visible 检查 — 强制滚动到底部后响应区在视口外，
        # is_visible(timeout=500) 返回 False 导致 DOM 回退也失败（COPY_FAILED 回归根因）
        # Cycle 36b: 扩展选择器 — ChatGPT DOM 可能没有 data-message-author-role 属性
        assistant_selectors = [
            '[data-message-author-role="assistant"]',
            '[data-message-role="assistant"]',
            '[data-role="assistant"]',
            '[class*="assistant"]',
            '.group:last-child .w-full:last-child',
            '.markdown',
            '[class*="message-content"]',
            'div[class*="conversation"] div:last-child',
        ]
        for gpt_sel in assistant_selectors:
            try:
                last_assistant = self.page.locator(gpt_sel).last
                text = await last_assistant.inner_text(timeout=500)
                if text and len(text.strip()) > 50:
                    self._pre_copied_content = text
                    iprint(f"  [DOM回退] 从 {gpt_sel} 提取响应: {len(text)} 字符")
                    iprint(f"  [性能] 复制按钮查找(DOM回退)耗时: {(time.time()-_find_start)*1000:.0f}ms")
                    return None  # 调用方通过 _pre_copied_content 读取
            except Exception:
                continue

        iprint(f"  [ERROR] 未找到复制按钮，耗时: {(time.time()-_find_start)*1000:.0f}ms")
        return None


class GeminiHandler(BaseHandler):
    """Gemini (gemini.google.com) 平台处理器

    页面特征：
    - 输入框: textarea 或 contenteditable div
    - 复制按钮: 响应区域的复制图标
    - 需要 Google 账号登录
    """

    def __init__(self, page):
        super().__init__(page, "Gemini")
        self.copy_finder = CopyButtonFinder(page, "Gemini")
        self._pre_copied_content = None
        self._gm_last_selector = None  # Cycle 51: 上次成功的选择器缓存（类似 DB _db_last_selector）

    async def fill_input(self, input_element, text):
        """Gemini 输入框填写 - 使用剪贴板粘贴（更可靠）

        Gemini 的 rich-textarea 输入框比较特殊，使用 fill() 或 type() 可能导致：
        1. prompt 被拆分成多段输入
        2. 在输入过程中触发意外提交
        使用剪贴板粘贴可以避免这些问题。
        """
        # 保存当前 prompt，用于后续排除用户消息容器
        self._current_prompt = text

        try:
            # 使用剪贴板锁防止并发进程冲突（一次锁内完成，避免两次等锁）
            ClipboardLock.copy_with_lock(text)
            iprint(f"  [Gemini] 已将 {len(text)} 字符写入剪贴板（使用锁）")

            # 点击输入框确保聚焦（降低超时，失败时用 JS 强制聚焦）
            try:
                await input_element.click(timeout=2000)
            except Exception as click_err:
                iprint(f"  [Gemini] 普通点击失败({type(click_err).__name__})，尝试 JS 聚焦...")
                try:
                    await input_element.focus()
                except Exception:
                    await self.page.evaluate("arguments => arguments[0].focus()", input_element)
            await asyncio.sleep(0.3)

            # 全选清空后粘贴
            await self.page.keyboard.press("Control+a")
            await asyncio.sleep(0.1)
            await self.page.keyboard.press("Control+v")
            await asyncio.sleep(0.3)

            # Gemini 验证：粘贴后检查输入框是否确实有内容（防止剪贴板粘贴失败）
            await asyncio.sleep(0.1)
            try:
                verify_text = await input_element.input_value()
            except Exception:
                # rich-textarea 不支持 input_value()，回退到 textContent
                verify_text = await input_element.text_content() or ""
            try:
                if not verify_text or len(verify_text.strip()) < len(text) * 0.5:
                    # 验证失败：尝试重新粘贴一次
                    iprint(f"  [Gemini] 验证失败 (内容长度 {len(verify_text or '')} < 预期 {len(text)} 的50%)，尝试重新粘贴...")
                    await input_element.click(timeout=3000)
                    await self.page.keyboard.press("Control+a")
                    await asyncio.sleep(0.1)
                    await self.page.keyboard.press("Control+v")
                    await asyncio.sleep(0.3)
                    try:
                        verify_text2 = await input_element.input_value()
                    except Exception:
                        verify_text2 = await input_element.text_content() or ""
                    if not verify_text2 or len(verify_text2.strip()) < len(text) * 0.5:
                        iprint(f"  [Gemini] 重新粘贴仍失败，可能输入框类型不支持剪贴板粘贴")
                        return False
                    iprint(f"  [Gemini] 重新粘贴成功，内容长度: {len(verify_text2)}")
                else:
                    iprint(f"  [Gemini] 粘贴验证通过，内容长度: {len(verify_text.strip())}")
            except Exception as verify_err:
                iprint(f"  [Gemini] 粘贴验证异常: {verify_err}，继续提交（可能输入框不是标准input）")

            return True

        except Exception as e:
            iprint(f"  [Gemini] fill_input 异常: {e}")
            return False

    async def submit_prompt(self, input_element):
        """Gemini 提交

        实测 Enter 可直接提交。早期注释"rich-textarea 不支持回车"未经验证，
        基于此引入的多层按钮查找逻辑反而造成 button:has(svg) 匹配 60+ 按钮、
        耗时 30s 且点错按钮的 bug。现简化为：Enter → Ctrl+Enter → 按钮查找。
        """
        iprint(f"  [Gemini] 开始提交 prompt...")

        # 确保提交前焦点在输入框（fill_input 粘贴完成后焦点可能因页面事件丢失）
        try:
            await input_element.click(timeout=2000)
            await asyncio.sleep(0.1)
        except Exception:
            try:
                await input_element.focus()
            except Exception:
                pass

        # 方式1: Enter（实测可用，最简单可靠）
        try:
            await self.page.keyboard.press("Enter")
            await asyncio.sleep(0.5)
            iprint(f"  [Gemini] 已按 Enter 提交")
            return True
        except Exception as e:
            iprint(f"  [Gemini] Enter 失败: {e}")

        # 方式2: Ctrl+Enter
        try:
            await self.page.keyboard.press("Control+Enter")
            await asyncio.sleep(0.5)
            iprint(f"  [Gemini] 已按 Ctrl+Enter 提交")
            return True
        except Exception as e:
            iprint(f"  [Gemini] Ctrl+Enter 失败: {e}")

        # 方式3: 精确按钮选择器（Enter/Ctrl+Enter 均失败时才尝试）
        send_button_selectors = [
            'button[aria-label*="Send"]',
            'button[aria-label*="Send message"]',
            'button[aria-label*="发送"]',
            'button[aria-label*="Submit"]',
            'button[type="submit"]',
            '[class*="send-button"]',
            '[class*="submit-button"]',
        ]
        for selector in send_button_selectors:
            try:
                buttons = await self.page.locator(selector).all()
                for btn in buttons:
                    try:
                        if await btn.is_visible(timeout=500):
                            box = await btn.bounding_box()
                            if box and 20 < box['width'] < 80 and 20 < box['height'] < 80:
                                await btn.click(timeout=3000)
                                iprint(f"  [Gemini] 已点击发送按钮: {selector}")
                                return True
                    except:
                        continue
            except:
                continue

        return False

    async def check_login_status(self):
        """检查登录状态 - Gemini 特殊处理

        逻辑：
        1. 如果发现 "Sign in" 按钮 → 明确未登录
        2. 如果发现输入区域或用户头像 → 明确已登录
        3. 如果都没发现 → 默认认为已登录（避免误判导致不必要的等待）

        Cycle=9: 增加 CAPTCHA/Google Sorry 页面检测。
        当 page URL 包含 google.com/sorry 时，标记为 CAPTCHA 封锁状态，
        并在控制台输出明确的重新登录提示。
        """
        iprint(f"\n[{self.platform_name}] 检查登录状态...")

        # ===== cycle=9: CAPTCHA 检测 — 检查当前 URL 是否在 CAPTCHA 页面 =====
        try:
            current_url = self.page.url
            if 'google.com/sorry' in current_url or 'www.google.com/sorry' in current_url:
                iprint("  [CAPTCHA] ⛔ 检测到 Google CAPTCHA 验证墙 (www.google.com/sorry/)")
                iprint("  [CAPTCHA] ⛔ 当前 session 被 Google 封锁，请在浏览器中完成人机验证")
                iprint("  [CAPTCHA] ⛔ 建议操作: 1) 手动打开 Gemini 页面完成 CAPTCHA; 2) 重新登录 Google 账号")
                # 标记到 handler 供后续逻辑参考
                self._captcha_blocked = True
                return False
        except Exception:
            pass

        # Gemini 未登录时会显示 "Sign in" 按钮

        # Gemini 未登录时会显示 "Sign in" 按钮
        try:
            # 先检查是否有登录按钮（更可靠）
            login_btn = self.page.locator('button:has-text("Sign in"), a:has-text("Sign in"), [data-test-id="sign-in-button"]').first
            if await login_btn.is_visible(timeout=2000):
                iprint("  [发现] 检测到 Sign in 按钮，未登录")
                return False
        except:
            pass

        # 已登录标志：存在可用的输入区域
        # Gemini 2026 UI: 输入框可能是 textarea 或 contenteditable
        input_selectors = [
            'textarea[aria-label*="Enter a prompt"]',
            'textarea[placeholder*="Enter"]',
            'textarea[placeholder*="prompt"]',
            'div[contenteditable="true"]',
            '.ql-editor',
            'textarea',
            'rich-textarea',  # Gemini 专用组件
            '[class*="input-container"] textarea',
            '[class*="composer"] textarea',
        ]
        for selector in input_selectors:
            try:
                elem = self.page.locator(selector).first
                if await elem.is_visible(timeout=1500):
                    box = await elem.bounding_box()
                    if box and box['width'] > 100:
                        iprint(f"  [OK] 检测到输入区域 ({selector})，已登录")
                        return True
            except:
                continue

        # 检查是否有用户头像（已登录标志）
        try:
            # Gemini 用户头像选择器
            avatar = self.page.locator('[class*="avatar"], [class*="Avatar"], [aria-label*="Account"], [class*="user-icon"], button[aria-label*="Account"]').first
            if await avatar.is_visible(timeout=1000):
                iprint("  [OK] 检测到用户头像，已登录")
                return True
        except:
            pass

        # 关键修复：如果没有发现 "Sign in" 按钮，默认认为已登录
        # 避免因选择器不匹配导致误判为未登录，触发不必要的300秒等待
        iprint("  [OK] 未发现登录按钮，默认认为已登录")
        return True

    async def find_input_box(self):
        """查找输入框 - Gemini 2026 UI适配，含页面加载等待重试"""
        iprint(f"\n[{self.platform_name}] 定位输入框...")

        # 最大重试次数（页面可能尚未完全加载或被 ConfigLoader 覆盖）
        # Cycle 20: retry_delay 3→1.5, 实测GM页面加载通常<2s, 减少无谓等待
        max_retries = 3
        retry_delay = 1.5  # 秒（Cycle 20 优化: 3→1.5）

        for attempt in range(1, max_retries + 1):
            if attempt > 1:
                iprint(f"  [重试 {attempt}/{max_retries}] 等待页面加载后重新尝试...")
                await asyncio.sleep(retry_delay)
                try:
                    await self.page.wait_for_load_state('domcontentloaded', timeout=5000)
                except:
                    pass
                await asyncio.sleep(1)

            # 先尝试等待页面加载完成（domcontentloaded 足够，networkidle 可达10s）
            if attempt == 1:
                try:
                    await self.page.wait_for_load_state('domcontentloaded', timeout=3000)
                except:
                    pass

            # 等待页面稳定（缩短至0.5s，rich-textarea 加载很快）
            await asyncio.sleep(0.5)

            # 尝试关闭可能遮挡输入框的浮层（弹窗/cookie提示等）
            dismiss_selectors = [
                'button:has-text("Dismiss")', 'button:has-text("Close")',
                'button:has-text("关闭")', 'button:has-text("取消")',
                '[aria-label="Close"]', '[aria-label="Dismiss"]',
                'button.mdc-icon-button[aria-label*="close"]',
            ]
            for sel in dismiss_selectors:
                try:
                    btn = self.page.locator(sel).first
                    if await btn.is_visible(timeout=500):
                        await btn.click(timeout=2000)
                        iprint(f"  [浮层] 已关闭覆盖浮层: {sel}")
                        await asyncio.sleep(0.5)
                except Exception:
                    pass

            # 尝试按 Escape 关闭可能的模态框
            try:
                await self.page.keyboard.press("Escape")
                await asyncio.sleep(0.3)
            except Exception:
                pass

        # 注意：不再自动点击 "New chat" 按钮
        # 如果页面已经在对话中，输入框应该已经可见
        # 点击 "New chat" 可能导致页面状态变化，影响 prompt 填写
        # try:
        #     new_chat_btn = self.page.locator('button:has-text("New chat"), button:has-text("新对话"), [aria-label*="New chat"], [aria-label*="新对话"]').first
        #     if await new_chat_btn.is_visible(timeout=2000):
        #         iprint("  [发现] 找到 'New chat' 按钮，尝试点击...")
        #         await new_chat_btn.click(timeout=5000)
        #         await asyncio.sleep(2)
        # except:
        #     pass

        # Gemini 2026 UI 选择器（按优先级排序）
            selectors = [
                # Gemini 专用组件
                'rich-textarea',
                'rich-textarea textarea',
                'rich-textarea [contenteditable="true"]',
                # 新版UI
                'div[contenteditable="true"][class*="editor"]',
                '[class*="input-container"] textarea',
                '[class*="composer"] textarea',
                '[class*="chat-input"] textarea',
                # 通用选择器
                'textarea[aria-label*="Enter a prompt"]',
                'textarea[placeholder*="Enter"]',
                'textarea[placeholder*="prompt"]',
                'div[contenteditable="true"]',
                '.ql-editor',
                'textarea',
            ]

            for selector in selectors:
                try:
                    iprint(f"  [尝试] 选择器: {selector}")
                    elements = await self.page.locator(selector).all()
                    iprint(f"  [发现] {len(elements)} 个元素")
                    for elem in elements:
                        try:
                            if await elem.is_visible(timeout=1000):
                                box = await elem.bounding_box()
                                if box and box['width'] > 100 and box['height'] > 20:
                                    iprint(f"  [OK] 找到输入框: {selector}, 尺寸: {box['width']:.0f}x{box['height']:.0f}")
                                    return elem
                        except:
                            continue
                except Exception as e:
                    iprint(f"  [错误] 选择器 {selector} 失败: {e}")
                    continue

            # 如果所有选择器都失败，尝试获取所有可见的输入元素
            if attempt < max_retries:
                iprint(f"  [重试] 第{attempt}次未找到，将重试...")
            else:
                iprint("  [备选] 尝试查找所有可见输入元素...")
                try:
                    all_inputs = await self.page.locator('textarea, [contenteditable="true"], [role="textbox"]').all()
                    iprint(f"  [发现] {len(all_inputs)} 个候选输入元素")
                    for elem in all_inputs:
                        try:
                            if await elem.is_visible(timeout=500):
                                box = await elem.bounding_box()
                                if box and box['width'] > 100 and box['height'] > 20:
                                    iprint(f"  [OK] 找到备选输入框, 尺寸: {box['width']:.0f}x{box['height']:.0f}")
                                    return elem
                        except:
                            continue
                except Exception as e:
                    iprint(f"  [错误] 备选查找失败: {e}")

        return None

    async def find_copy_buttons(self, input_element=None, min_y: float = None):
        """查找复制按钮 - 使用位置约束（Gemini专用）

        Gemini特点：        - 用户prompt和AI响应都有复制按钮
        - 需要选择最靠近输入框的按钮（AI响应的）
        - 强制滚动到底部确保看到AI响应

        位置约束：
        - 复制按钮Y坐标：输入框上方400px内
        - 优先选择最靠近输入框的按钮
        - X坐标：输入框左上角X正负300px内
        """
        iprint(f"\n[{self.platform_name}] ========== 开始查找复制按钮 ==========")
        self._pre_copied_content = None

        INPUT_Y_RANGE = 400  # Gemini 输入框上方搜索范围
        INPUT_X_RANGE = 300  # X坐标允许范围
        SCREEN_HEIGHT = 900

        # 获取输入框位置，定义统一约束
        input_box = None
        if input_element:
            try:
                input_box = await input_element.bounding_box()
                if input_box:
                    iprint(f"  [输入框位置] X={input_box['x']:.0f}, Y={input_box['y']:.0f}")
            except Exception as e:
                iprint(f"  [警告] 获取输入框位置失败: {e}")
        gm_x_min = input_box['x'] - 150      if input_box else None
        gm_x_max = input_box['x'] + 300     if input_box else None
        gm_y_min = (min_y + 50)             if min_y is not None else 0
        gm_y_max = input_box['y'] - 5       if input_box else None
        if input_box:
            iprint(f"  [约束] X=[{gm_x_min:.0f},{gm_x_max:.0f}], Y=[{gm_y_min:.0f},{gm_y_max:.0f}]")

        # ===== 第一步（最优先）：历史坐标 elementFromPoint（O(1)）=====
        # 放在滚动之前——页面上一步已完成强制滚动到底部，历史命中时可省去 ~8s 滚动+hover
        _find_start = time.time()
        try:
            best_coord = self.copy_finder.history.get_best_coord()
            if best_coord:
                target_x, target_y = best_coord
                iprint(f"  [历史] 找到历史坐标 ({target_x:.0f}, {target_y:.0f})")
                coord_ok = (input_box and
                            gm_x_min <= target_x <= gm_x_max and
                            gm_y_min <= target_y <= gm_y_max)
                if not coord_ok:
                    iprint(f"  [历史] 超出约束范围，跳过")
                else:
                    try:
                        elem = await self.page.evaluate_handle(
                            f'() => document.elementFromPoint({target_x}, {target_y})')
                        if elem:
                            btn = elem.as_element()
                            box = await btn.bounding_box() if btn else None
                            if box:
                                try:
                                    combined = await self.page.evaluate("""(btn) => {
                                        return [btn.textContent||'',btn.getAttribute('aria-label')||'',btn.getAttribute('title')||'',btn.getAttribute('class')||''].join(' ').toLowerCase();
                                    }""", btn)
                                    if not any(k in combined for k in ['copy', '复制', '拷贝', 'content_copy']):
                                        iprint(f"  [历史] ⚠️ 不含copy关键词，清除历史坐标")
                                        self.copy_finder.history.history.clear()
                                    else:
                                        iprint(f"  [历史] ✅ 在历史坐标附近找到复制按钮")
                                        iprint(f"  [性能] 历史坐标查找耗时: {(time.time()-_find_start)*1000:.0f}ms（命中）")
                                        self.copy_finder.history.update_cache(btn, box)
                                        return btn
                                except Exception:
                                    iprint(f"  [历史] ✅ 在历史坐标附近找到复制按钮")
                                    iprint(f"  [性能] 历史坐标查找耗时: {(time.time()-_find_start)*1000:.0f}ms（命中）")
                                    self.copy_finder.history.update_cache(btn, box)
                                    return btn
                    except Exception as e:
                        iprint(f"  [历史] elementFromPoint失败: {e}")
                    iprint("  [历史] 历史坐标附近未找到有效按钮")
        except Exception as e:
            iprint(f"  [历史] 历史查找失败: {e}")
        iprint(f"  [性能] 历史坐标耗时: {(time.time()-_find_start)*1000:.0f}ms（未命中）")

        # ===== Cycle 51: 缓存选择器快速路径（O(1) DOM 扫描，跳过全量滚动+扫描）=====
        if self._gm_last_selector:
            try:
                _cached_btn = self.page.locator(self._gm_last_selector).first
                if await _cached_btn.is_visible(timeout=100):
                    _box = await _cached_btn.bounding_box()
                    if _box and 8 <= _box['width'] <= 100 and 8 <= _box['height'] <= 100:
                        _cx = _box['x'] + _box['width'] / 2
                        _cy = _box['y'] + _box['height'] / 2
                        if input_box and (gm_x_min <= _cx <= gm_x_max and gm_y_min <= _cy <= gm_y_max):
                            iprint(f"  [缓存选择器] ✅ {self._gm_last_selector} 命中 ({_box['x']:.0f},{_box['y']:.0f})")
                            return _cached_btn
            except Exception:
                self._gm_last_selector = None

        # 历史未命中时强制滚动到底部 + hover
        iprint("  [滚动] 开始滚动到页面底部...")
        try:
            # Cycle 20: 先检查是否已在底部（如CD C.1优化），跳过冗余滚动
            is_at_bottom = await self.page.evaluate("""
                () => (window.scrollY + window.innerHeight) >= document.documentElement.scrollHeight - 100
            """)
            if is_at_bottom:
                iprint("  [滚动] 页面已在底部，跳过滚动序列")
            else:
                # 方式1: 单次 window.scrollTo（Cycle 51: 3→1次，缓存命中时已跳过，此为兜底）
                await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await asyncio.sleep(0.1)
                iprint("  [滚动] window.scrollTo 完成")

                # 方式2: 滚动所有可滚动容器
                scroll_result = await self.page.evaluate("""
                    () => {
                        const scrolled = [];
                        const selectors = [
                            '[class*="scroll"]', '[class*="chat"]', '[class*="message"]',
                            '[class*="conversation"]', '[class*="thread"]', '[class*="content"]',
                            '[data-scroll]', '[style*="overflow"]',
                            'main', 'article', 'section', 'div[overflow]'
                        ];
                        selectors.forEach(sel => {
                            try {
                                document.querySelectorAll(sel).forEach(el => {
                                    if (el.scrollHeight > el.clientHeight) {
                                        const oldTop = el.scrollTop;
                                        el.scrollTop = el.scrollHeight;
                                        if (el.scrollTop !== oldTop) {
                                            scrolled.push({tag: el.tagName, class: el.className.substring(0, 30)});
                                        }
                                    }
                                });
                            } catch(e) {}
                        });
                        return scrolled;
                    }
                """)
                await asyncio.sleep(0.3)
                if scroll_result:
                    iprint(f"  [滚动] 滚动了 {len(scroll_result)} 个容器")

                # 方式3: 单次 End 键（Cycle 51: 2→1次）
                await self.page.keyboard.press("End")
                await asyncio.sleep(0.1)

                # 方式4: 确认滚动（Cycle 51: 移除 MAX_SAFE_INTEGER，单次 End 足够触发懒加载）
                # 等待页面稳定（Cycle 51: 0.8s→0.5s，减少冗余等待）
                iprint("  [滚动] 等待页面稳定...")
                await asyncio.sleep(0.5)

                # ===== 验证滚动效果 =====
                scroll_verify = await self.page.evaluate("""
                    () => {
                        return {
                            windowScrollY: window.scrollY,
                            documentHeight: document.documentElement.scrollHeight,
                            viewportHeight: window.innerHeight,
                            isAtBottom: (window.scrollY + window.innerHeight) >= document.documentElement.scrollHeight - 100
                        };
                    }
                """)
                iprint(f"  [滚动诊断] scrollY={scroll_verify['windowScrollY']:.0f}, " +
                       f"docHeight={scroll_verify['documentHeight']:.0f}, " +
                       f"viewport={scroll_verify['viewportHeight']:.0f}, " +
                       f"到底={scroll_verify['isAtBottom']}")

            iprint("  [滚动] 滚动完成")
        except Exception as e:
            iprint(f"  [滚动] 滚动异常: {e}")

        # Gemini 特殊处理：hover响应区域以显示复制按钮
        iprint("  [hover] Gemini尝试hover响应区域以显示复制按钮...")
        try:
            # Gemini 的响应区域选择器（保守优化：增加更多选择器提高匹配率）
            response_selectors = [
                '[class*="response"]',
                '[class*="model-response"]',
                '[data-turn-response]',
                'message-content',
                '[class*="message-content"]',
                '[class*="conversation"]',  # 新增
                'div[data-turn-id]',  # 新增
                'article',  # 新增
            ]
            for sel in response_selectors:
                try:
                    elements = await self.page.locator(sel).all()
                    if elements:
                        # 选择最后一个响应区域（最新的AI响应）
                        last_response = elements[-1]
                        if await last_response.is_visible(timeout=500):
                            await last_response.hover(timeout=2000)
                            await asyncio.sleep(0.5)
                            iprint(f"  [hover] 成功hover响应区域: {sel}")
                            break
                except:
                    continue
        except Exception as e:
            iprint(f"  [hover] Gemini hover失败: {e}")

        # ===== 步骤2：现有定位逻辑 =====
        # Gemini 特定的复制按钮选择器（扩展匹配范围）
        copy_selectors = [
            # 优先匹配明确的复制按钮
            'button[aria-label*="Copy"]',
            'button[aria-label*="copy"]',
            'button[title*="Copy"]',
            'button[title*="copy"]',
            # Gemini 特定的复制按钮类名
            'button[class*="copy-button"]',
            'button[class*="copyButton"]',
            '[class*="copy-button"]',
            '[class*="copyButton"]',
            # 通用 SVG 图标按钮（复制图标通常是小型按钮）
            'button:has(svg)',
            # 更通用的选择器
            'button[data-test-id*="copy"]',
            '[data-test-id*="copy"]',
            # Gemini 2026 UI 可能使用的选择器
            'button[aria-label*="复制"]',
            'button[title*="复制"]',
        ]

        # 统一约束（已在步骤1定义 gm_x_min/gm_x_max/gm_y_min/gm_y_max，直接使用）
        iprint(f"  [搜索] 约束: X=[{gm_x_min:.0f},{gm_x_max:.0f}], Y=[{gm_y_min:.0f},{gm_y_max:.0f}]" if input_box else "  [搜索] 无输入框，跳过约束")

        for selector in copy_selectors:
            try:
                elements = await self.page.locator(selector).all()
                valid_buttons = []
                for elem in elements:
                    try:
                        box = await elem.bounding_box()
                        if not box or box['width'] < 8 or box['width'] > 100 or box['height'] < 8 or box['height'] > 100:
                            continue
                        center_x = box['x'] + box['width'] / 2
                        center_y = box['y'] + box['height'] / 2
                        # 坐标约束前置（先过滤，再 is_visible）
                        if input_box and not (gm_x_min <= center_x <= gm_x_max and gm_y_min <= center_y <= gm_y_max):
                            continue
                        if not await elem.is_visible(timeout=100):
                            continue
                        distance = input_box['y'] - center_y if input_box else center_y
                        valid_buttons.append({'elem': elem, 'y': center_y, 'x': center_x, 'dist': distance})
                        iprint(f"    [Gemini候选] Y={center_y:.0f}, X={center_x:.0f}, dist={distance:.0f}")
                    except:
                        continue

                if valid_buttons:
                    # Gemini: 取 Y 最大（最靠下=最新响应）的行，同行 X 升序取第4个
                    valid_buttons.sort(key=lambda b: (-b['y'], b['x']))
                    # 找 Y 最大的行（允许 ±5px 误差归为同一行）
                    max_y = valid_buttons[0]['y']
                    same_row = [b for b in valid_buttons if abs(b['y'] - max_y) <= 5]
                    # 取第4个（从左到右），不足4个则取最后一个
                    idx = min(3, len(same_row) - 1)
                    best = same_row[idx]
                    iprint(f"  [OK] Gemini选择复制按钮（同行第{idx+1}个）: Y={best['y']:.0f}, X={best['x']:.0f}, 同行共{len(same_row)}个")
                    try:
                        self.copy_finder.history.save(best['x'], best['y'], {'source': 'gemini'})
                    except Exception as e:
                        iprint(f"  [历史] 保存失败: {e}")
                    # Cycle 51: 缓存成功选择器
                    try:
                        self._gm_last_selector = selector
                    except Exception:
                        pass
                    iprint(f"  [性能] 复制按钮查找总耗时: {(time.time()-_find_start)*1000:.0f}ms（命中）")
                    return best['elem']
            except Exception as e:
                iprint(f"  [搜索] Gemini {selector} 异常: {e}")
                continue

        # ===== 回退：从 Gemini 响应容器直接提取文本 =====
        try:
            gm_dom_selectors = [
                'model-response:last-of-type',
                'chat-turn-container:last-of-type',
                'div[data-turn-id]:last-of-type',
                'message-content:last-of-type',
                '[class*="response"]:last-of-type',
                'article:last-of-type',
            ]
            for sel in gm_dom_selectors:
                try:
                    elem = self.page.locator(sel).last
                    if await elem.is_visible(timeout=500):
                        text = await elem.inner_text()
                        if text and len(text.strip()) > 50:
                            self._pre_copied_content = text
                            iprint(f"  [DOM回退] 从{sel}提取响应: {len(text)} 字符")
                            iprint(f"  [性能] 复制按钮查找(DOM回退)耗时: {(time.time()-_find_start)*1000:.0f}ms")
                            return None
                except Exception:
                    continue
        except Exception as e:
            iprint(f"  [DOM回退] 失败: {e}")

        iprint(f"  [ERROR] 约束范围内未找到复制按钮")
        iprint(f"  [性能] 复制按钮查找总耗时: {(time.time()-_find_start)*1000:.0f}ms（未命中）")
        return None


class ClaudeHandler(BaseHandler):
    """Claude (claude.ai) 平台处理器

    页面特征：
    - 输入框: textarea 或 contenteditable div
    - 复制按钮: 响应区域的复制图标
    - 需要 Anthropic 账号登录
    """

    def __init__(self, page):
        super().__init__(page, "Claude")
        self.copy_finder = CopyButtonFinder(page, "Claude")
        self._pre_copied_content = None
        self._cd_last_selector = None  # C.2: 上次成功的复制按钮选择器缓存

    async def check_login_status(self):
        """检查登录状态 - Claude 特殊处理（登录较慢）"""
        iprint(f"\n[{self.platform_name}] 检查登录状态...")

        # URL 快速检查：chrome-error:// 或非 claude.ai 页面，跳过登录检测
        try:
            current_url = self.page.url
            if current_url.startswith("chrome-error://") or current_url.startswith("about:"):
                iprint(f"  [URL异常] 当前URL={current_url[:60]}，跳过登录检测，视为已登录")
                return True
            if "claude.ai" not in current_url and "anthropic.com" not in current_url:
                iprint(f"  [URL检查] 非Claude域名，URL={current_url[:60]}，等待重定向...")
                # 主动等待重定向（region-unavailable等场景），超时15s后判定不可用
                if "unavailable" in current_url or "claude.com" in current_url:
                    for _ in range(15):
                        await asyncio.sleep(1)
                        new_url = self.page.url
                        if "claude.ai" in new_url:
                            iprint(f"  [重定向成功] 已跳转到 claude.ai")
                            break
                    else:
                        iprint(f"  [错误] 等待重定向超时(15s)，Claude当前不可用(region-unavailable)")
                        return False
        except Exception:
            pass

        # 先尝试关闭可能遮挡输入框的弹框（与 find_input_box 保持一致）
        dismiss_selectors = [
            'button[data-testid="close-button"]',
            'button[aria-label="Close"]',
            'button[aria-label="close"]',
            'button:has-text("Close")',
            'button:has-text("Dismiss")',
            'button:has-text("Got it")',
            'button:has-text("OK")',
            'button:has-text("Continue")',
            'button:has-text("Accept")',
        ]
        for sel in dismiss_selectors:
            try:
                btn = self.page.locator(sel).first
                if await btn.is_visible(timeout=500):
                    iprint(f"  [关闭弹框] 命中: {sel}")
                    await btn.click(timeout=2000)
                    await asyncio.sleep(0.5)
                    break
            except Exception:
                pass

        # Claude 未登录时会有 "Log in" 或 "Sign in" 按钮
        # 注意：只在 claude.ai 域名下才信任此检测，防止导航后误判其他页面的 CTA 按钮
        try:
            current_url = self.page.url
            on_claude_domain = "claude.ai" in current_url or "anthropic.com" in current_url
            login_btn = self.page.locator('button:has-text("Log in"), button:has-text("Sign in"), a:has-text("Log in")').first
            if await login_btn.is_visible(timeout=2000):
                if on_claude_domain:
                    iprint("  [发现] 检测到登录按钮，未登录")
                    return False
                else:
                    iprint(f"  [跳过] 非Claude域名({current_url[:50]})检测到按钮，忽略")
        except:
            pass

        # 已登录标志：存在可用的输入框（等待更长时间）
        input_selectors = [
            'div[contenteditable="true"]',
            'textarea[placeholder*="Message"]',
            'textarea[placeholder*="How can"]',
            '.ProseMirror',
            'textarea',
        ]
        for selector in input_selectors:
            try:
                elem = self.page.locator(selector).first
                # Claude 登录可能较慢，给更长的等待时间
                if await elem.is_visible(timeout=3000):
                    box = await elem.bounding_box()
                    if box and box['width'] > 100:
                        iprint(f"  [OK] 检测到输入框 ({selector})，已登录")
                        return True
            except:
                continue

        # 检查用户菜单（已登录标志）
        try:
            user_menu = self.page.locator('button[aria-label*="User"], [class*="user-menu"], [data-testid*="user"]').first
            if await user_menu.is_visible(timeout=1500):
                iprint("  [OK] 检测到用户菜单，已登录")
                return True
        except:
            pass

        iprint("  [WARN] 未检测到明确登录状态，默认认为未登录")
        return False

    async def find_input_box(self):
        """查找输入框"""
        iprint(f"\n[{self.platform_name}] 定位输入框...")

        # 先尝试关闭可能遮挡的模态弹框（如 cookie 同意、升级提示等）
        dismiss_selectors = [
            'button[data-testid="close-button"]',
            'button[aria-label="Close"]',
            'button[aria-label="close"]',
            'button:has-text("Close")',
            'button:has-text("Dismiss")',
            'button:has-text("Got it")',
            'button:has-text("OK")',
            'button:has-text("Continue")',
            'button:has-text("Accept")',
        ]
        for sel in dismiss_selectors:
            try:
                btn = self.page.locator(sel).first
                if await btn.is_visible(timeout=500):
                    iprint(f"  [关闭弹框] 命中: {sel}")
                    await btn.click(timeout=2000)
                    await asyncio.sleep(0.5)
                    break
            except Exception:
                pass
        # 兜底：按 Escape 关闭模态
        try:
            await self.page.keyboard.press("Escape")
            await asyncio.sleep(0.3)
        except Exception:
            pass

        selectors = [
            'div[contenteditable="true"]',
            'textarea[placeholder*="Message"]',
            'textarea[placeholder*="How can"]',
            '.ProseMirror',
            'textarea',
        ]
        # 优先用 wait_for 等待元素出现（模态关闭后页面可能重绘）
        for selector in selectors:
            try:
                elem = self.page.locator(selector).first
                await elem.wait_for(state="visible", timeout=5000)
                box = await elem.bounding_box()
                if box and box['width'] > 100:
                    iprint(f"  [OK] 找到输入框: {selector}")
                    return elem
            except:
                continue
        # 降级：.all() 逐个检查
        for selector in selectors:
            try:
                elements = await self.page.locator(selector).all()
                for elem in elements:
                    if await elem.is_visible(timeout=500):
                        box = await elem.bounding_box()
                        if box and box['width'] > 100:
                            iprint(f"  [OK] 找到输入框 (fallback): {selector}")
                            return elem
            except:
                continue
        return None

    async def fill_input(self, input_element, text):
        """Claude 输入框填写 - 使用剪贴板粘贴触发 ProseMirror 内部 transaction

        Claude 输入框是 ProseMirror（contenteditable div），直接 fill() 只改 DOM 的 textContent，
        不触发 ProseMirror 内部的 insertText transaction，导致 Enter 提交时取的是空内容。
        剪贴板粘贴（Ctrl+V）走 ProseMirror 的 paste handler，状态正确更新。
        """
        self._current_prompt = text
        try:
            ClipboardLock.copy_with_lock(text)
            iprint(f"  [Claude] 已将 {len(text)} 字符写入剪贴板")

            # 点击确保聚焦
            try:
                await input_element.click(timeout=3000)
            except Exception:
                await input_element.focus()
            await asyncio.sleep(0.2)

            # 全选清空后粘贴
            await self.page.keyboard.press("Control+a")
            await asyncio.sleep(0.1)
            await self.page.keyboard.press("Control+v")
            await asyncio.sleep(0.5)

            iprint(f"  [Claude] 剪贴板粘贴完成")
            return True
        except Exception as e:
            iprint(f"  [Claude] fill_input 异常: {e}")
            return False

    async def submit_prompt(self, input_element=None):
        """Claude 提交 - 点击发送按钮（Enter 在新对话页面会触发导航而非提交）"""
        send_selectors = [
            'button[aria-label*="Send Message"]',
            'button[aria-label*="Send"]',
            'button[data-testid*="send"]',
            'button[type="submit"]',
        ]
        for sel in send_selectors:
            try:
                btn = self.page.locator(sel).last
                if await btn.is_visible(timeout=500):
                    await btn.click(timeout=3000)
                    iprint(f"  [Claude] 已点击发送按钮: {sel}")
                    return True
            except Exception as e:
                dprint(f"  [Claude] 发送按钮 {sel} 失败: {e}")
                continue
        # 降级：Ctrl+Enter（比单独 Enter 更安全，不会触发导航）
        await self.page.keyboard.press("Control+Enter")
        iprint("  [Claude] 已按 Ctrl+Enter 提交")
        return True

    async def find_copy_buttons(self, input_element=None, min_y: float = None):
        """查找复制按钮 - 使用位置约束（Claude专用）

        Claude特点：
        - 响应可能很长，需要强制滚动到底部
        - 优先选择最靠近输入框的按钮

        位置约束：
        - 复制按钮Y坐标：输入框上方400px内
        - 优先选择最靠近输入框的按钮
        - X坐标：输入框左上角X正负300px内
        """
        iprint(f"\n[{self.platform_name}] ========== 开始查找复制按钮 ==========")
        self._pre_copied_content = None

        INPUT_Y_RANGE = 400  # Claude 输入框上方搜索范围
        INPUT_X_RANGE = 300  # X坐标允许范围
        SCREEN_HEIGHT = 900

        # 获取输入框位置，定义统一约束
        input_box = None
        if input_element:
            try:
                input_box = await input_element.bounding_box()
                if input_box:
                    iprint(f"  [输入框位置] X={input_box['x']:.0f}, Y={input_box['y']:.0f}")
            except Exception as e:
                iprint(f"  [警告] 获取输入框位置失败: {e}")
        cd_x_min = input_box['x'] - 50      if input_box else None
        cd_x_max = input_box['x'] + 300     if input_box else None
        cd_y_min = (min_y + 50)             if min_y is not None else 0
        cd_y_max = input_box['y'] - 5       if input_box else None
        if input_box:
            iprint(f"  [约束] X=[{cd_x_min:.0f},{cd_x_max:.0f}], Y=[{cd_y_min:.0f},{cd_y_max:.0f}]")

        # ===== 第一步（最优先）：历史坐标 elementFromPoint（O(1)）=====
        # 放在滚动之前——页面上一步已完成强制滚动到底部，历史命中时可省去 ~8s 滚动
        _find_start = time.time()  # 真正的查找开始（不含滚动）
        try:
            best_coord = self.copy_finder.history.get_best_coord()
            if best_coord:
                target_x, target_y = best_coord
                iprint(f"  [历史] 找到历史坐标 ({target_x:.0f}, {target_y:.0f})")
                y_ok = (input_box and
                        cd_x_min <= target_x <= cd_x_max and
                        cd_y_min <= target_y <= cd_y_max)
                if not y_ok:
                    iprint(f"  [历史] 超出约束范围，跳过")
                if y_ok:
                    elem = await self.page.evaluate_handle(
                        f'() => document.elementFromPoint({target_x}, {target_y})')
                    if elem:
                        btn = elem.as_element()
                        box = await btn.bounding_box() if btn else None
                        # 基线 v1.1.1 修复：放宽尺寸约束 100px → 300px
                        if box and 10 <= box['width'] <= 300 and 10 <= box['height'] <= 300:
                            try:
                                tag = await self.page.evaluate('el => el.tagName', btn)
                                label = await self.page.evaluate('el => el.getAttribute("aria-label") || el.getAttribute("title") || ""', btn)
                                iprint(f"  [历史] ✅ elementFromPoint命中 ({box['x']:.0f},{box['y']:.0f}) tag={tag} label='{label}'")
                            except Exception:
                                iprint(f"  [历史] ✅ elementFromPoint命中 ({box['x']:.0f},{box['y']:.0f})")
                            self.copy_finder.history.update_cache(btn, box)
                            return btn
                    iprint("  [历史] 历史坐标未命中")
        except Exception as e:
            iprint(f"  [历史] 历史查找失败: {e}")

        # ===== C.2: 缓存选择器快速路径（O(1) DOM 扫描，跳过滚动 + 全量扫描）=====
        if self._cd_last_selector:
            try:
                _cached_btn = self.page.locator(self._cd_last_selector).first
                if await _cached_btn.is_visible(timeout=100):
                    _box = await _cached_btn.bounding_box()
                    if _box and 10 <= _box['width'] <= 100 and 10 <= _box['height'] <= 100:
                        _cx = _box['x'] + _box['width'] / 2
                        _cy = _box['y'] + _box['height'] / 2
                        if input_box and (cd_x_min <= _cx <= cd_x_max and cd_y_min <= _cy <= cd_y_max):
                            iprint(f"  [缓存选择器] ✅ {self._cd_last_selector} 命中 ({_box['x']:.0f},{_box['y']:.0f})")
                            self.copy_finder.history.save(_cx, _cy, {'source': 'claude_selector_cache'})
                            return _cached_btn
            except Exception as e:
                iprint(f"  [缓存选择器] 失效: {e}")
                self._cd_last_selector = None  # 失效时清理

        # ===== 历史未命中：强制滚动到底部 =====
        # C.1 优化：wait_for_page_stable_streaming 已滚动到底，先检查是否已在底部
        try:
            _is_already_bottom = await self.page.evaluate("""
                () => (window.scrollY + window.innerHeight) >= document.documentElement.scrollHeight - 100
            """)
        except:
            _is_already_bottom = False

        if _is_already_bottom:
            iprint("  [滚动] 页面已在底部，跳过强制滚动（wait_for_page_stable_streaming 已滚动）")
        else:
            iprint("  [滚动] 开始滚动到页面底部...")
            try:
                # 方式1: 多次滚动主窗口
                for i in range(5):
                    await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    await asyncio.sleep(0.2)
                iprint("  [滚动] window.scrollTo 完成 5 次")

                # 方式2: 滚动所有可滚动容器
                scroll_result = await self.page.evaluate("""
                    () => {
                        const scrolled = [];
                        const selectors = [
                            '[class*="scroll"]', '[class*="chat"]', '[class*="message"]',
                            '[class*="conversation"]', '[class*="content"]', '[class*="thread"]',
                            'main', 'article', 'section', 'div[overflow]'
                        ];
                        selectors.forEach(sel => {
                            try {
                                document.querySelectorAll(sel).forEach(el => {
                                    if (el.scrollHeight > el.clientHeight) {
                                        const oldTop = el.scrollTop;
                                        el.scrollTop = el.scrollHeight;
                                        if (el.scrollTop !== oldTop) {
                                            scrolled.push({tag: el.tagName, class: el.className.substring(0, 30)});
                                        }
                                    }
                                });
                            } catch(e) {}
                        });
                        return scrolled;
                    }
                """)
                await asyncio.sleep(0.5)
                if scroll_result:
                    iprint(f"  [滚动] 滚动了 {len(scroll_result)} 个容器")

                # 方式3: 使用 End 键多次
                for i in range(5):
                    await self.page.keyboard.press("End")
                    await asyncio.sleep(0.15)

                # 方式4: PageDown 确保到底
                await self.page.keyboard.press("PageDown")
                await asyncio.sleep(0.3)

                # 方式5: 最后再次确认滚动
                await self.page.evaluate("window.scrollTo(0, Number.MAX_SAFE_INTEGER)")

                # 关键：等待页面稳定
                iprint("  [滚动] 等待页面稳定...")
                await asyncio.sleep(1.0)

                # ===== 验证滚动效果 =====
                scroll_verify = await self.page.evaluate("""
                    () => {
                        return {
                            windowScrollY: window.scrollY,
                            documentHeight: document.documentElement.scrollHeight,
                            viewportHeight: window.innerHeight,
                            isAtBottom: (window.scrollY + window.innerHeight) >= document.documentElement.scrollHeight - 100
                        };
                    }
                """)
                iprint(f"  [滚动诊断] scrollY={scroll_verify['windowScrollY']:.0f}, " +
                       f"docHeight={scroll_verify['documentHeight']:.0f}, " +
                       f"viewport={scroll_verify['viewportHeight']:.0f}, " +
                       f"到底={scroll_verify['isAtBottom']}")
            except Exception as e:
                iprint(f"  [滚动] 滚动异常: {e}")

            # ===== CD专项：页面级滚动到底但内层容器仍有内容时，穿透内层滚动容器 =====
            try:
                if scroll_verify['isAtBottom'] and scroll_verify['documentHeight'] <= scroll_verify['viewportHeight'] + 50:
                    iprint("  [CD内层穿透] 页面级已到底但内容短，检测内层滚动容器...")
                    inner_scroll = await self.page.evaluate("""
                        () => {
                            const all = document.querySelectorAll('*');
                            const scrollable = [];
                            for (const el of all) {
                                if (el.scrollHeight > el.clientHeight + 50 && el.clientHeight > 0) {
                                    scrollable.push({
                                        tag: el.tagName,
                                        cls: (el.className || '').substring(0, 40),
                                        scrollH: el.scrollHeight,
                                        clientH: el.clientHeight,
                                        scrollTop: el.scrollTop
                                    });
                                }
                            }
                            scrollable.sort((a, b) => (b.scrollH - b.clientH) - (a.scrollH - a.clientH));
                            if (scrollable.length > 0) {
                                const best = scrollable[0];
                                return {found: true, best: best, all: scrollable.slice(0, 5)};
                            }
                            return {found: false};
                        }
                    """)
                    if inner_scroll.get('found'):
                        best = inner_scroll['best']
                        iprint(f"  [CD内层穿透] 最大可滚动容器: {best['tag']}.{best['cls']}, scrollH={best['scrollH']}, clientH={best['clientH']}, scrollTop={best['scrollTop']}")
                        await self.page.evaluate("""
                            () => {
                                const all = document.querySelectorAll('*');
                                for (const el of all) {
                                    if (el.scrollHeight > el.clientHeight + 50 && el.clientHeight > 0) {
                                        el.scrollTop = el.scrollHeight;
                                    }
                                }
                            }
                        """)
                        await asyncio.sleep(0.8)
                        iprint("  [CD内层穿透] 所有内层容器已强制滚动到底")
                    else:
                        iprint("  [CD内层穿透] 未发现额外可滚动容器")
            except Exception as e:
                iprint(f"  [CD内层穿透] 异常: {e}")

            # ===== cycle=9: CD复制按钮增强 — 按响应容器逐项滚动到视口 =====
            try:
                iprint("  [CD scrollIntoView] 对响应消息容器执行 scrollIntoView...")
                cd_scrollinto_result = await self.page.evaluate("""
                    () => {
                        const results = [];
                        const responseSelectors = [
                            '[class*="message"]',
                            '[class*="response"]',
                            '[class*="conversation"] article',
                            '[class*="thread"] article',
                            'article[class*="message"]',
                            '[class*="chat"] [class*="item"]',
                            '[data-testid*="message"]',
                            '[class*="prose"]',
                            '.ProseMirror',
                            '[contenteditable="false"]',
                        ];
                        const foundElements = [];
                        const seen = new Set();
                        responseSelectors.forEach(sel => {
                            try {
                                document.querySelectorAll(sel).forEach(el => {
                                    const key = el.tagName + (el.className || '') + el.innerHTML.substring(0, 50);
                                    if (!seen.has(key) && el.isConnected) {
                                        seen.add(key);
                                        foundElements.push(el);
                                    }
                                });
                            } catch(e) {}
                        });
                        foundElements.sort((a, b) => {
                            const pos = a.compareDocumentPosition(b);
                            return (pos & Node.DOCUMENT_POSITION_FOLLOWING) ? -1 : 1;
                        });
                        const last3 = foundElements.slice(-3);
                        let scrolledCount = 0;
                        last3.forEach(el => {
                            try {
                                el.scrollIntoView({behavior: 'instant', block: 'center'});
                                scrolledCount++;
                            } catch(e) {}
                        });
                        return {
                            totalFound: foundElements.length,
                            scrolledCount: scrolledCount,
                            lastTag: last3.length > 0 ? last3[last3.length-1].tagName : 'none'
                        };
                    }
                """)
                iprint(f"  [CD scrollIntoView] 找到 {cd_scrollinto_result['totalFound']} 个响应容器，滚动 {cd_scrollinto_result['scrolledCount']} 个")
                await asyncio.sleep(0.8)
            except Exception as e:
                iprint(f"  [CD scrollIntoView] 异常: {e}")

            iprint("  [滚动] 滚动完成")

        try:
            _sb = self.page.locator(
                'button[aria-label*="滚动到底部"], button[aria-label*="Scroll to bottom"], '
                'button[aria-label*="scroll to bottom"], button[data-testid*="scroll-to-bottom"]'
            ).first
            if await _sb.is_visible(timeout=100):
                iprint("  [WARN] Claude原生滚动按钮仍可见，说明内层容器未到底，点击它滚动到底部...")
                try:
                    await _sb.click(timeout=2000)
                    await asyncio.sleep(0.8)
                    iprint("  [OK] 已点击滚动按钮，等待页面稳定")
                except Exception as e_sb:
                    iprint(f"  [WARN] 点击滚动按钮失败（{type(e_sb).__name__}），继续查找")
        except Exception:
            pass

        # ===== 步骤2：现有定位逻辑 =====
        # Claude 特定的复制按钮选择器（扩展匹配范围）
        copy_selectors = [
            # 优先匹配明确的复制按钮
            'button[aria-label*="Copy"]',
            'button[aria-label*="copy"]',
            'button[title*="Copy"]',
            'button[title*="copy"]',
            # Claude 特定的复制按钮
            '[data-testid*="copy-button"]',
            '[data-testid*="copyButton"]',
            'button[class*="copy"]',
            # 通用 SVG 图标按钮
            'button:has(svg)',
            # Claude 2026 UI 可能使用的选择器
            'button[aria-label*="复制"]',
            'button[title*="复制"]',
            '[class*="copy-button"]',
            '[class*="copyButton"]',
        ]

        # 统一约束（已在步骤1定义 cd_x_min/cd_x_max/cd_y_min/cd_y_max，直接使用）
        iprint(f"  [搜索] 约束: X=[{cd_x_min:.0f},{cd_x_max:.0f}], Y=[{cd_y_min:.0f},{cd_y_max:.0f}]" if input_box else "  [搜索] 无输入框，跳过约束")

        for selector in copy_selectors:
            try:
                elements = await self.page.locator(selector).all()
                valid_buttons = []
                for elem in elements:
                    try:
                        box = await elem.bounding_box()
                        if not box:
                            continue
                        if box['width'] < 10 or box['width'] > 100 or box['height'] < 10 or box['height'] > 100:
                            continue
                        center_x = box['x'] + box['width'] / 2
                        center_y = box['y'] + box['height'] / 2
                        # 坐标约束前置（先过滤，再 is_visible）
                        if input_box and not (cd_x_min <= center_x <= cd_x_max and cd_y_min <= center_y <= cd_y_max):
                            continue
                        if not await elem.is_visible(timeout=100):
                            continue
                        valid_buttons.append({'elem': elem, 'y': center_y, 'x': center_x})
                        iprint(f"    [Claude候选] Y={center_y:.0f}, X={center_x:.0f}")
                    except:
                        continue

                if valid_buttons:
                    valid_buttons.sort(key=lambda b: (-b['y'], b['x']))
                    best = valid_buttons[0]
                    iprint(f"  [OK] 选择最靠下的复制按钮({selector}): Y={best['y']:.0f}, X={best['x']:.0f}")
                    try:
                        self.copy_finder.history.save(best['x'], best['y'], {'source': 'claude'})
                    except Exception as e:
                        iprint(f"  [历史] 保存失败: {e}")
                    self._cd_last_selector = selector  # C.2: 缓存成功选择器
                    return best['elem']
            except Exception as e:
                iprint(f"  [搜索] {selector} 异常: {e}")
                continue

        iprint(f"  [ERROR] 屏幕可视范围内未找到复制按钮")
        return None


if __name__ == "__main__":
    # ...
    import logging
    # 彻底关闭 asyncio 的资源警告，防止干扰 stderr
    logging.getLogger('asyncio').setLevel(logging.CRITICAL)
    # 强制让剩下的垃圾回收静默
    #sys.stderr = open(os.devnull, 'w')   
    
    try:
        asyncio.run(main())
    except Exception as e:
        print(f"错误: {e}")
        traceback.print_exc()
    finally:
        print("\n按回车键退出...")
        # try:
        #     input()  # 等待用户按回车
        # except EOFError:
        #     pass  # 非交互模式（如被proxy调用），忽略