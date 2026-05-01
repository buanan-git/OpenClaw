#!/usr/bin/env python3
"""
百度工时填报自动脚本 - 增强版（依赖自动安装 + 智能提交）
目标URL: https://eop.baidu-int.com/product/weekly/working

功能：
1. 自动检查并安装依赖（playwright等）
2. 自动检测用户电脑中的Chrome浏览器路径
3. 自动切换到上个月，遍历所有周，提取所有项目信息
4. 支持浏览器复用：可保存浏览器状态，下次运行直接使用已打开的浏览器
5. 提供交互式选择菜单，让用户选择需要填报的项目
6. 自动切换到当月，遍历所有周，每周重复以下流程：
   a. 对于每个选中的项目：检测是否已存在，如已存在则跳过
   b. 在新行中，从左到右依次点击每一天的单元格
   c. 根据历史数据中对应星期几的备注数据填写当天内容
7. 智能提交：只提交工时满8小时的天数，不足的天数给出提示

使用说明：
    - 确保已安装 Python 3.8+
    - 运行脚本：python workLog_read_submit_enhanced.py
    - 脚本会自动检查并安装所需依赖

配置项：
    DRY_RUN: 预览模式，只读取不填写
    AUTO_SUBMIT: 是否自动点击保存/提交按钮
    DEBUG: 输出详细调试信息
"""

# ==================== 标准库导入 ====================
import asyncio
import socket
import json
import re
import os
import signal
import subprocess
import time
import platform
import sys
import shutil
from datetime import datetime, timedelta, date
from typing import Optional, List, Tuple, Dict, Any

# ==================== 自动设置 PATH（使用 Homebrew）====================

def find_chrome_path() -> Optional[str]:
    """
    自动检测用户电脑中的Chrome浏览器安装路径

    Returns:
        Optional[str]: Chrome的完整路径，如果未找到则返回None
    """
    system = platform.system()

    # Windows系统下的Chrome路径
    if system == "Windows":
        windows_paths = [
            os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ]

        for path in windows_paths:
            if os.path.exists(path):
                return path

        # 尝试通过注册表查找
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                 r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe")
            chrome_path = winreg.QueryValue(key, None)
            if os.path.exists(chrome_path):
                return chrome_path
        except:
            pass

    # macOS系统下的Chrome路径
    elif system == "Darwin":
        macos_paths = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Chrome.app/Contents/MacOS/Chrome",
            os.path.expanduser("~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
        ]

        for path in macos_paths:
            if os.path.exists(path):
                return path

        # 尝试通过mdfind查找
        if shutil.which("mdfind"):
            try:
                result = subprocess.check_output(
                    ["mdfind", "kMDItemCFBundleIdentifier == com.google.Chrome"],
                    stderr=subprocess.DEVNULL,
                    text=True
                ).strip()
                if result:
                    chrome_path = result + "/Contents/MacOS/Google Chrome"
                    if os.path.exists(chrome_path):
                        return chrome_path
            except:
                pass

    # Linux系统下的Chrome路径
    else:
        linux_paths = [
            "/usr/bin/google-chrome",
            "/usr/bin/google-chrome-stable",
            "/usr/bin/chromium-browser",
            "/usr/bin/chromium",
            "/opt/google/chrome/google-chrome",
            "/usr/share/applications/google-chrome.desktop",
        ]

        for path in linux_paths:
            if os.path.exists(path):
                return path

        # 尝试通过which命令查找
        chrome_commands = ["google-chrome", "google-chrome-stable", "chromium-browser", "chromium"]
        for cmd in chrome_commands:
            chrome_path = shutil.which(cmd)
            if chrome_path:
                return chrome_path

    return None


def setup_environment() -> None:
    """
    自动设置环境：
    1. 设置 Homebrew 的 PATH
    2. 创建并使用虚拟环境（解决 PEP 668 externally-managed-environment 问题）
    3. 安装 playwright（如果需要）
    4. 导入 playwright
    5. 检测并设置 Chrome
    6. 安装缺失的 Chrome（如果需要）
    """
    global CHROME_PATH

    # ========== 1. 设置 Homebrew PATH ==========
    brew_path = shutil.which("brew")
    if brew_path:
        try:
            brew_prefix = subprocess.check_output(["brew", "--prefix"], text=True).strip()
            brew_bin = os.path.join(brew_prefix, "bin")

            # 添加 Homebrew bin 到 PATH
            if brew_bin not in os.environ.get("PATH", ""):
                os.environ["PATH"] = f"{brew_bin}:{os.environ.get('PATH', '')}"
                sys.path.insert(0, brew_bin)

                # 添加 site-packages 路径
                python_version = f"{sys.version_info.major}.{sys.version_info.minor}"
                site_paths = [
                    os.path.join(brew_prefix, "lib", f"python{python_version}", "site-packages"),
                    os.path.join(brew_prefix, "lib", f"python{sys.version_info.major}", "site-packages"),
                ]

                for site_path in site_paths:
                    if os.path.exists(site_path) and site_path not in sys.path:
                        sys.path.insert(0, site_path)

                # 使用 Homebrew 的 Python
                brew_python = os.path.join(brew_bin, f"python{python_version}")
                if os.path.exists(brew_python):
                    sys.executable = brew_python

        except Exception:
            pass

    # ========== 2. 设置虚拟环境（解决 PEP 668 问题）==========
    print("="*60)
    print("[环境设置] 设置虚拟环境...")
    print("="*60)

    # 获取脚本所在目录，在其中创建 .venv
    script_dir = os.path.dirname(os.path.abspath(__file__))
    venv_path = os.path.join(script_dir, ".venv")
    venv_python = None

    # 根据操作系统确定虚拟环境的路径
    if platform.system() == "Windows":
        venv_python = os.path.join(venv_path, "Scripts", "python.exe")
        venv_pip_module = os.path.join(venv_path, "Scripts", "pip.exe")
    else:
        venv_python = os.path.join(venv_path, "bin", "python")
        venv_pip_module = os.path.join(venv_path, "bin", "pip")

    # 检查虚拟环境是否存在
    if not os.path.exists(venv_path):
        print(f"  [创建] 创建虚拟环境: {venv_path}")
        try:
            subprocess.run(
                [sys.executable, "-m", "venv", venv_path],
                check=True,
                capture_output=True,
                text=True
            )
            print("  [OK] 虚拟环境创建成功")
        except subprocess.CalledProcessError as e:
            print(f"  [失败] 虚拟环境创建失败: {e.stderr}")
            sys.exit(1)
    else:
        print(f"  [OK] 虚拟环境已存在: {venv_path}")

    # 确认 Python 和 pip 在虚拟环境中存在
    if not os.path.exists(venv_python):
        print(f"  [失败] 虚拟环境 Python 不存在: {venv_python}")
        sys.exit(1)

    # 虚拟环境的 site-packages 路径
    python_version = f"{sys.version_info.major}.{sys.version_info.minor}"
    venv_site_packages = os.path.join(
        venv_path,
        "lib",
        f"python{python_version}",
        "site-packages"
    )

    # 添加虚拟环境的 site-packages 到 sys.path
    if os.path.exists(venv_site_packages) and venv_site_packages not in sys.path:
        sys.path.insert(0, venv_site_packages)
        print(f"  [OK] 已添加虚拟环境到 Python 路径")

    # ========== 3. 检查并安装 playwright ==========
    print("\n[依赖检查] 检查 playwright...")
    print("="*60)

    try:
        __import__("playwright")
        print("  [OK] playwright 已安装")
    except ImportError:
        print("  [缺少] playwright 未安装")

        # 使用虚拟环境的 pip 安装 playwright
        try:
            print("  [安装] 正在通过虚拟环境的 pip 安装 playwright...")
            result = subprocess.run(
                [venv_pip_module, "install", "playwright"],
                capture_output=True,
                text=True
            )

            if result.returncode == 0:
                print("  [OK] pip 安装成功")

                # 安装 playwright 浏览器驱动
                print("  [浏览器驱动] 正在安装 Playwright 浏览器驱动...")
                driver_result = subprocess.run(
                    [venv_python, "-m", "playwright", "install", "chromium"],
                    capture_output=True,
                    text=True
                )
                if driver_result.returncode == 0:
                    print("  [OK] Playwright 浏览器驱动安装完成")
                else:
                    print(f"  [警告] 浏览器驱动安装失败: {driver_result.stderr[:200]}")

            else:
                print("  [失败] pip 安装失败:")
                print(f"    {result.stderr}")
                sys.exit(1)

        except Exception as e:
            print(f"  [失败] playwright 安装出错: {e}")
            print(f"  请手动运行: {venv_pip_module} install playwright")
            sys.exit(1)

    print("="*60)

    # ========== 4. 导入 playwright ==========
    try:
        global async_playwright
        from playwright.async_api import async_playwright
        print("\n[导入] playwright 导入成功")
    except ImportError as e:
        print(f"\n[错误] 无法导入 playwright: {e}")
        print("  [调试信息]")
        print(f"    Python版本: {sys.version}")
        print(f"    Python路径: {sys.executable}")
        print(f"    虚拟环境路径: {venv_path}")
        print(f"    sys.path: {sys.path}")
        print(f"  请手动运行: {venv_pip_module} install playwright")
        sys.exit(1)

    # ========== 5. 检测 Chrome ==========
    print("\n[环境设置] 检测 Chrome 浏览器...")
    chrome_path = find_chrome_path()

    if chrome_path:
        print(f"  [OK] 找到 Chrome: {chrome_path}")
        CHROME_PATH = chrome_path
    else:
        print(f"  [未找到] Chrome 浏览器")

        # ========== 6. 自动安装 Chrome ==========
        if brew_path:
            print(f"  [安装] 正在通过 Homebrew 安装 Chrome...")
            try:
                result = subprocess.run(
                    ["brew", "install", "--cask", "google-chrome"],
                    capture_output=True,
                    text=True
                )

                if result.returncode == 0:
                    print(f"  [OK] Chrome 安装成功")

                    # 重新检测 Chrome
                    chrome_path = find_chrome_path()
                    if chrome_path:
                        print(f"  [OK] 找到安装的 Chrome: {chrome_path}")
                        CHROME_PATH = chrome_path
                    else:
                        print(f"  [提示] Chrome 安装成功但路径检测失败，可能需要重启或手动指定")
                        CHROME_PATH = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
                else:
                    print(f"  [失败] Chrome 安装失败:")
                    print(f"    {result.stderr}")
                    CHROME_PATH = None

            except Exception as e:
                print(f"  [失败] Chrome 安装出错: {e}")
                CHROME_PATH = None
        else:
            print(f"  [提示] 未找到 Homebrew，无法自动安装 Chrome")
            print(f"  [提示] 请手动从 https://www.google.com/chrome/ 下载安装")
            CHROME_PATH = None


# 全局变量：Chrome 路径
CHROME_PATH: Optional[str] = None

# 在导入任何其他模块之前先设置环境
setup_environment()


# ==================== 配置区域 ====================

DRY_RUN = False               # 预览模式：只读取不填写
AUTO_SUBMIT = True           # 是否自动保存/提交
DEBUG = True                  # 输出详细调试信息

BASE_URL = "https://eop.baidu-int.com/product/weekly/working"

# 管理类工时code
MANAGEMENT_CODES = ["acguanli", "acpeixun", "acxiujia"]

# 有效的工时code模式
VALID_CODE_PATTERNS = [
    r'acguanli',
    r'acpeixun',
    r'acxiujia',
    r'AC\d{5}',
    r'SQ\d{5}'
]

# 数据文件
DATA_FILE = "extracted_work_hours.json"

# 浏览器状态保存文件
BROWSER_STATE_FILE = "browser_state.json"
BROWSER_DEBUG_DIR = "browser_debug"

# 一周的天数（周一至周日）
WEEK_DAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


# ==================== 浏览器管理器 ====================

class BrowserManager:
    """
    浏览器管理器，支持复用已打开的浏览器

    功能：
    1. 保存和恢复浏览器状态
    2. 连接到已存在的浏览器
    3. 启动新的浏览器
    4. 清理浏览器资源
    """

    def __init__(self):
        self.browser = None
        self.context = None
        self.page = None
        self.playwright = None
        self.cdp_port = None
        self.browser_pid = None
        self.browser_process = None

    def save_state(self) -> None:
        """保存浏览器状态到文件"""
        if self.cdp_port and self.browser_pid:
            state = {
                "cdp_port": self.cdp_port,
                "browser_pid": self.browser_pid,
                "timestamp": time.time()
            }
            with open(BROWSER_STATE_FILE, "w", encoding="utf-8") as f:
                json.dump(state, f)
            iprint(f"[浏览器] 状态已保存到 {BROWSER_STATE_FILE}")

    def load_state(self) -> bool:
        """从文件加载浏览器状态"""
        if os.path.exists(BROWSER_STATE_FILE):
            try:
                with open(BROWSER_STATE_FILE, "r", encoding="utf-8") as f:
                    state = json.load(f)

                # 检查浏览器进程是否还在运行
                if self._is_process_running(state.get("browser_pid")):
                    self.cdp_port = state.get("cdp_port")
                    self.browser_pid = state.get("browser_pid")
                    iprint(f"[浏览器] 从文件加载状态成功: 端口={self.cdp_port}, PID={self.browser_pid}")
                    return True
                else:
                    iprint("[浏览器] 保存的浏览器进程已不存在")
            except Exception as e:
                iprint(f"[浏览器] 加载状态失败: {e}")
        return False

    def _is_process_running(self, pid: Optional[int]) -> bool:
        """
        检查进程是否在运行

        Args:
            pid: 进程ID

        Returns:
            bool: 进程是否在运行
        """
        if not pid:
            return False
        try:
            if platform.system() == "Windows":
                # Windows下使用tasklist检查进程
                result = subprocess.run(
                    f'tasklist /FI "PID eq {pid}"',
                    shell=True,
                    capture_output=True,
                    text=True
                )
                return str(pid) in result.stdout
            else:
                os.kill(pid, 0)
                return True
        except:
            return False

    async def connect_to_existing_browser(self) -> bool:
        """连接到已存在的浏览器"""
        if not self.cdp_port:
            return False

        try:
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.connect_over_cdp(
                f"http://127.0.0.1:{self.cdp_port}"
            )

            # 获取现有的context和page
            contexts = self.browser.contexts
            if contexts:
                self.context = contexts[0]
                pages = self.context.pages
                if pages:
                    self.page = pages[0]
                    iprint("[浏览器] 成功连接到已存在的浏览器")
                    return True
                else:
                    # 如果没有页面，创建一个新页面
                    self.page = await self.context.new_page()
                    return True

            iprint("[浏览器] 未找到现有的context")
            return False
        except Exception as e:
            iprint(f"[浏览器] 连接失败: {e}")
            return False

    async def launch_new_browser(self) -> bool:
        """启动新的浏览器"""
        if not CHROME_PATH:
            iprint("[X] 未找到Chrome浏览器，请手动安装或配置CHROME_PATH")
            return False

        # 创建调试目录
        os.makedirs(BROWSER_DEBUG_DIR, exist_ok=True)

        # 生成一个随机端口
        import random
        self.cdp_port = random.randint(9222, 9299)

        iprint(f"[浏览器] 启动新浏览器，调试端口: {self.cdp_port}")
        iprint(f"[浏览器] Chrome路径: {CHROME_PATH}")

        # 构建启动命令
        cmd = [
            CHROME_PATH,
            f"--remote-debugging-port={self.cdp_port}",
            f"--user-data-dir={os.path.abspath(BROWSER_DEBUG_DIR)}",
            "--no-first-run",
            "--no-default-browser-check",
            "--restore-last-session",  # 恢复上次会话，保持登录态
            BASE_URL
        ]

        try:
            # 启动浏览器进程
            if platform.system() == "Windows":
                self.browser_process = subprocess.Popen(
                    cmd,
                    shell=False,
                    creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, 'CREATE_NO_WINDOW') else 0
                )
            else:
                self.browser_process = subprocess.Popen(cmd)

            self.browser_pid = self.browser_process.pid
            iprint(f"[浏览器] 浏览器进程PID: {self.browser_pid}")

            # 等待浏览器启动
            iprint("[浏览器] 等待浏览器启动...")
            await asyncio.sleep(5)

            # 通过playwright连接
            self.playwright = await async_playwright().start()

            # 尝试多次连接
            max_retries = 5
            for i in range(max_retries):
                try:
                    self.browser = await self.playwright.chromium.connect_over_cdp(
                        f"http://127.0.0.1:{self.cdp_port}"
                    )
                    break
                except Exception as e:
                    if i < max_retries - 1:
                        iprint(f"[浏览器] 连接尝试 {i+1}/{max_retries} 失败，等待重试...")
                        await asyncio.sleep(2)
                    else:
                        raise e

            self.context = self.browser.contexts[0] if self.browser.contexts else await self.browser.new_context()
            self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()

            # 保存状态
            self.save_state()
            iprint("[浏览器] 新浏览器启动并连接成功")
            return True
        except Exception as e:
            iprint(f"[浏览器] 连接新浏览器失败: {e}")
            return False

    async def ensure_page(self) -> bool:
        """确保有可用的页面"""
        if not self.browser:
            return False

        # 更新contexts和pages
        self.context = self.browser.contexts[0] if self.browser.contexts else None
        if not self.context:
            self.context = await self.browser.new_context()

        self.page = self.context.pages[0] if self.context.pages else None
        if not self.page:
            self.page = await self.context.new_page()

        return True

    async def close(self, keep_browser: bool = True) -> None:
        """
        关闭连接，可选择是否保留浏览器

        Args:
            keep_browser: 是否保留浏览器进程
        """
        if self.playwright:
            if keep_browser:
                # 只断开连接，不关闭浏览器
                await self.playwright.stop()
                iprint("[浏览器] 已断开连接，浏览器进程继续运行")
            else:
                # 关闭浏览器和连接
                if self.browser:
                    await self.browser.close()
                await self.playwright.stop()
                if self.browser_process:
                    self.browser_process.terminate()
                # 删除状态文件
                if os.path.exists(BROWSER_STATE_FILE):
                    os.remove(BROWSER_STATE_FILE)
                iprint("[浏览器] 浏览器已关闭")


# ==================== 工具函数 ====================

def dprint(*args, **kwargs) -> None:
    """
    调试输出，自动flush

    Args:
        *args: 输出内容
        **kwargs: 输出参数
    """
    if DEBUG:
        print(*args, **kwargs, flush=True)


def iprint(*args, **kwargs) -> None:
    """
    普通信息输出，强制flush

    Args:
        *args: 输出内容
        **kwargs: 输出参数
    """
    print(*args, **kwargs, flush=True)


def is_valid_code(text: str) -> bool:
    """
    判断文本是否包含有效的工时code

    Args:
        text: 待检查的文本

    Returns:
        bool: 是否包含有效code
    """
    if not text:
        return False
    text_lower = text.lower()
    for pattern in VALID_CODE_PATTERNS:
        if re.search(pattern, text_lower):
            return True
    return False


def is_management_code(code_str: str) -> bool:
    """
    判断是否为管理类工时code

    Args:
        code_str: 待检查的code字符串

    Returns:
        bool: 是否为管理类code
    """
    if not code_str:
        return False
    code_lower = code_str.lower()
    return any(mgmt in code_lower for mgmt in MANAGEMENT_CODES)


def is_project_code(code_str: str) -> bool:
    """
    判断是否为项目类工时code (AC+5位数字 或 SQ+5位数字)

    Args:
        code_str: 待检查的code字符串

    Returns:
        bool: 是否为项目类code
    """
    if not code_str:
        return False
    pattern = r'^(AC|SQ)\d{5}$'
    return bool(re.match(pattern, code_str.upper()))


def extract_project_name(text: str) -> Optional[str]:
    """
    从文本中提取括号内的项目名称
    例如: "请搜索项目号acxiujia (休假) 删除查看" -> "休假"

    Args:
        text: 包含项目名称的文本

    Returns:
        Optional[str]: 提取的项目名称，未找到则返回None
    """
    if not text:
        return None

    # 匹配括号内的内容
    match = re.search(r'\(([^)]+)\)', text)
    if match:
        return match.group(1).strip()

    return None


def extract_code(text: str) -> Optional[str]:
    """
    从文本中提取工时code
    例如: "请搜索项目号acxiujia (休假) 删除查看" -> "acxiujia"

    Args:
        text: 包含code的文本

    Returns:
        Optional[str]: 提取的code，未找到则返回None
    """
    if not text:
        return None

    # 匹配有效的code模式
    for pattern in VALID_CODE_PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(0).strip()

    return None


def extract_date(text: str) -> Optional[str]:
    """
    从文本中提取日期
    例如: "日期：2026-01-26（星期一）" -> "2026-01-26（星期一）"

    Args:
        text: 包含日期的文本

    Returns:
        Optional[str]: 提取的日期，未找到则返回None
    """
    if not text:
        return None

    # 匹配 "日期：" 后面的完整日期
    match = re.search(r'日期[：:]\s*(\d{4}-\d{2}-\d{2}（[^）]+）)', text)
    if match:
        return match.group(1).strip()

    # 直接匹配日期
    match = re.search(r'(\d{4}-\d{2}-\d{2}（[^）]+）)', text)
    if match:
        return match.group(1).strip()

    return None


def clean_text(text: str) -> str:
    """
    清理文本，移除多余空格和特殊字符

    Args:
        text: 待清理的文本

    Returns:
        str: 清理后的文本
    """
    if not text:
        return ""
    return re.sub(r'\s+', ' ', text).strip()


def extract_number(text: str) -> Optional[str]:
    """
    从文本中提取数字部分（包括小数）

    Args:
        text: 包含数字的文本

    Returns:
        Optional[str]: 提取的数字，未找到则返回None
    """
    if not text:
        return None
    match = re.search(r'(\d+(?:\.\d+)?)', text)
    if match:
        return match.group(1)
    return None


# ==================== 管理类备注解析 ====================

def parse_management_remark(remark_text: str) -> Dict[str, Optional[str]]:
    """
    解析管理类工时的备注文本
    格式: 【subtaskHour；subTask】taskRemark

    Args:
        remark_text: 备注文本

    Returns:
        Dict: 包含subtaskHour、subTask、taskRemark的字典
    """
    result = {
        "subtaskHour": None,
        "subTask": None,
        "taskRemark": None
    }

    if not remark_text or not remark_text.strip():
        return result

    dprint(f"        解析管理类备注: {remark_text[:100]}...")

    # 确保去除任何可能的"备注X："前缀
    cleaned_text = re.sub(r'^备注[123]?[：:]\s*', '', remark_text)
    if cleaned_text != remark_text:
        dprint(f"        已去除备注前缀: {cleaned_text[:100]}...")
        remark_text = cleaned_text

    # 匹配【】内的内容
    bracket_match = re.search(r'【([^】]+)】', remark_text)
    if bracket_match:
        bracket_content = bracket_match.group(1).strip()
        # 按分号（中英文）分割【】内的内容
        parts = [p.strip() for p in re.split(r'[;；]', bracket_content) if p.strip()]
        if len(parts) >= 1:
            # 提取数字部分
            result["subtaskHour"] = extract_number(parts[0])
            dprint(f"          原始工时文本: {parts[0]}, 提取数字: {result['subtaskHour']}")
        if len(parts) >= 2:
            result["subTask"] = parts[1]

        # 获取【】后的内容
        remaining = remark_text.replace(f'【{bracket_content}】', '').strip()
        if remaining:
            result["taskRemark"] = remaining
    else:
        # 如果没有【】，整个文本作为taskRemark
        result["taskRemark"] = remark_text

    dprint(f"        备注解析结果: subtaskHour={result['subtaskHour']}, subTask={result['subTask']}, taskRemark={result['taskRemark']}")

    return result


# ==================== 日期工具函数 ====================

def get_current_month_range() -> Tuple[date, date]:
    """
    获取当前月的开始和结束日期

    Returns:
        Tuple[date, date]: (本月第一天, 本月最后一天)
    """
    today = date.today()
    first_day = today.replace(day=1)
    if first_day.month == 12:
        next_month_first = first_day.replace(year=first_day.year+1, month=1, day=1)
    else:
        next_month_first = first_day.replace(month=first_day.month+1, day=1)
    last_day = next_month_first - timedelta(days=1)
    return first_day, last_day


def get_last_month_range() -> Tuple[date, date]:
    """
    获取上个月的开始和结束日期

    Returns:
        Tuple[date, date]: (上月第一天, 上月最后一天)
    """
    today = date.today()
    first_day_this = today.replace(day=1)
    last_day_last = first_day_this - timedelta(days=1)
    first_day_last = last_day_last.replace(day=1)
    return first_day_last, last_day_last


def format_month_param(dt: date) -> str:
    """
    格式化日期为月份参数

    Args:
        dt: 日期对象

    Returns:
        str: 格式化的月份字符串，如 "2025-03"
    """
    return dt.strftime("%Y-%m")


def get_target_url(month_param: Optional[str] = None) -> str:
    """
    获取目标URL

    Args:
        month_param: 月份参数，如 "2025-03"

    Returns:
        str: 目标URL
    """
    if month_param:
        return f"{BASE_URL}?month={month_param}"
    return BASE_URL


def get_week_label_from_date(target_date: date) -> str:
    """
    根据日期获取对应的周标签
    返回格式: MM/DD-MM/DD

    Args:
        target_date: 目标日期

    Returns:
        str: 周标签，如 "02/02-02/08"
    """
    # 找到本周的周一
    monday = target_date - timedelta(days=target_date.weekday())
    # 找到本周的周日
    sunday = monday + timedelta(days=6)

    # 格式化为 MM/DD
    start_str = monday.strftime("%m/%d")
    end_str = sunday.strftime("%m/%d")

    return f"{start_str}-{end_str}"


def get_all_weeks_of_month(year: int, month: int) -> List[str]:
    """
    获取指定月份所有周的标签列表（从周一开始）

    Args:
        year: 年份
        month: 月份

    Returns:
        List[str]: 周标签列表
    """
    first_day = date(year, month, 1)
    # 找到第一个周一
    first_monday = first_day - timedelta(days=first_day.weekday())
    if first_monday.month != month:
        first_monday = first_monday + timedelta(days=7)

    weeks = []
    current_monday = first_monday

    while current_monday.month == month:
        week_label = get_week_label_from_date(current_monday)
        weeks.append(week_label)
        current_monday = current_monday + timedelta(days=7)

    return weeks


def get_last_three_months_weeks() -> List[Tuple[str, int, int]]:
    """
    获取最近三个月的所有周标签

    Returns:
        List[Tuple[str, int, int]]: 按时间倒序排列的周列表，每个元素为 (week_label, year, month)
    """
    today = date.today()
    all_weeks = []

    # 获取当前月
    current_year = today.year
    current_month = today.month

    # 获取当前月的所有周
    current_month_weeks = get_all_weeks_of_month(current_year, current_month)
    for week in current_month_weeks:
        all_weeks.append((week, current_year, current_month))

    # 获取前两个月
    for i in range(1, 3):
        # 计算前i个月的年份和月份
        if current_month - i <= 0:
            # 跨年情况
            prev_year = current_year - 1
            prev_month = current_month - i + 12
        else:
            prev_year = current_year
            prev_month = current_month - i

        prev_month_weeks = get_all_weeks_of_month(prev_year, prev_month)
        for week in prev_month_weeks:
            all_weeks.append((week, prev_year, prev_month))

    # 按时间倒序排序（最近的在前）
    all_weeks.sort(key=lambda x: (x[1], x[2]), reverse=True)

    return all_weeks


def get_month_name(year: int, month: int) -> str:
    """
    获取月份的中文名称

    Args:
        year: 年份
        month: 月份

    Returns:
        str: 月份中文名称，如 "2025年三月"
    """
    month_names = ["一月", "二月", "三月", "四月", "五月", "六月",
                   "七月", "八月", "九月", "十月", "十一月", "十二月"]
    return f"{year}年{month_names[month-1]}"


# ==================== 网络检测 ====================

def check_network() -> bool:
    """
    检查内网连接

    Returns:
        bool: 网络是否可用
    """
    iprint("\n[网络检测] 检查内网连接...")
    try:
        socket.gethostbyname("eop.baidu-int.com")
        iprint("  [OK] 内网域名解析正常")
        return True
    except:
        iprint("  [X] 内网域名解析失败，请检查VPN")
        return False


# ==================== 页面辅助函数 ====================

async def analyze_page(page, context: str = "") -> None:
    """
    分析页面信息

    Args:
        page: Playwright页面对象
        context: 上下文描述
    """
    if not DEBUG:
        return
    dprint(f"\n[页面分析] {context}")
    try:
        title = await page.title()
        dprint(f"  标题: {title}")
    except:
        pass
    input_cnt = await page.evaluate("document.querySelectorAll('input:not([type=hidden]), textarea').length")
    dprint(f"  可见输入框数量: {input_cnt}")
    dprint(f"  当前URL: {page.url}")


async def find_scroll_container(page) -> Tuple[str, Tuple[int, int]]:
    """
    查找页面滚动容器

    Args:
        page: Playwright页面对象

    Returns:
        Tuple[str, Tuple[int, int]]: (选择器, (x, y) 坐标)
    """
    containers = await page.evaluate("""() => {
        const all = document.querySelectorAll("*");
        const result = [];
        for (let el of all) {
            const style = window.getComputedStyle(el);
            if (el.scrollHeight > el.clientHeight + 100 &&
                el.scrollHeight > 500 &&
                (style.overflowY === 'auto' || style.overflowY === 'scroll')) {
                const rect = el.getBoundingClientRect();
                result.push({
                    class: el.className,
                    id: el.id,
                    tag: el.tagName,
                    scrollHeight: el.scrollHeight,
                    x: rect.left + rect.width / 2,
                    y: rect.top + rect.height / 2
                });
            }
        }
        result.sort((a, b) => b.scrollHeight - a.scrollHeight);
        return result.slice(0, 1);
    }""")
    if containers:
        first = containers[0]
        if first.get("class"):
            selector = f"[class*='{first['class'].split()[0]}']"
        elif first.get("id"):
            selector = f"#{first['id']}"
        else:
            selector = first["tag"].lower()
        return selector, (first.get("x", 960), first.get("y", 600))
    return "body", (960, 600)


async def scroll_page(page) -> None:
    """滚动页面加载内容"""
    iprint("  滚动加载...", end=" ")
    selector, center = await find_scroll_container(page)
    await page.mouse.move(center[0], center[1])
    await asyncio.sleep(0.5)
    for i in range(20):
        await page.mouse.wheel(0, 300)
        await asyncio.sleep(0.2)
    iprint("OK")
    await asyncio.sleep(2)


# ==================== 月份切换 ====================

async def switch_to_month(page, target_month: str) -> bool:
    """
    切换到指定月份（格式如 '2025-02'）

    Args:
        page: Playwright页面对象
        target_month: 目标月份

    Returns:
        bool: 切换是否成功
    """
    iprint(f"\n[月份切换] 切换到 {target_month}")
    try:
        month_picker = page.locator('.ant-calendar-picker, .month-picker, [class*="month"]:has-text("/")').first
        if await month_picker.count() > 0 and await month_picker.is_visible():
            await month_picker.click()
            await asyncio.sleep(1)
            target_opt = page.get_by_text(target_month.replace('-', '/'), exact=False).first
            if await target_opt.is_visible():
                await target_opt.click()
                iprint(f"  [OK] 点击月份选择器选择 {target_month}")
                await asyncio.sleep(2)
                return True
            else:
                iprint(f"  [!] 未找到目标月份选项: {target_month}")
        else:
            iprint("  [!] 未找到月份选择器")
    except Exception as e:
        iprint(f"  [!] 月份选择器点击失败: {e}")

    try:
        url = get_target_url(target_month)
        iprint(f"  [尝试] 直接导航到 {url}")
        await page.goto(url, wait_until='domcontentloaded', timeout=15000)
        iprint(f"  [OK] 通过URL导航到 {target_month}")
        await asyncio.sleep(2)
        return True
    except Exception as e:
        iprint(f"  [!] URL导航失败: {e}")

    iprint("  [X] 无法切换月份，请手动检查页面")
    return False


# ==================== 周切换 ====================

async def switch_to_week(page, week_label: str) -> bool:
    """
    切换到指定的周

    Args:
        page: Playwright页面对象
        week_label: 周标签

    Returns:
        bool: 切换是否成功
    """
    dprint(f"  [周切换] 尝试切换到: {week_label}")
    try:
        week_locator = page.get_by_text(week_label, exact=False).first
        if await week_locator.is_visible(timeout=3000):
            await week_locator.click()
            dprint(f"    [OK] 点击周标签: {week_label}")
            await asyncio.sleep(2)
            return True
    except Exception as e:
        dprint(f"    [!] 点击失败: {e}")

    if "（本周）" in week_label:
        base = week_label.replace("（本周）", "")
        try:
            week_locator = page.get_by_text(base, exact=False).first
            if await week_locator.is_visible():
                await week_locator.click()
                dprint(f"    [OK] 点击周标签(去后缀): {base}")
                await asyncio.sleep(2)
                return True
        except Exception as e:
            dprint(f"    [!] 点击失败: {e}")

    dprint(f"    [X] 无法找到周标签: {week_label}")
    return False


# ==================== 获取表格结构 ====================

async def get_table_structure(page) -> Dict[str, Any]:
    """
    获取表格结构

    Args:
        page: Playwright页面对象

    Returns:
        Dict: 表格结构信息
    """
    structure = {
        "projects": [],      # 原始项目文本
        "project_names": [],  # 提取后的项目名称
        "project_codes": [],  # 提取后的项目code
        "day_headers": []
    }

    try:
        await page.wait_for_selector("table", timeout=10000)
    except:
        dprint("    [X] 未找到表格")
        return structure

    # 获取表头（星期几）
    structure["day_headers"] = await page.evaluate("""() => {
        const headers = [];
        const headerRow = document.querySelector('thead tr, .ant-table-thead tr');
        if (headerRow) {
            const cells = headerRow.querySelectorAll('th, td');
            for (let cell of cells) {
                let text = cell.textContent.trim();
                if (text.includes('星期一')) headers.push('周一');
                else if (text.includes('星期二')) headers.push('周二');
                else if (text.includes('星期三')) headers.push('周三');
                else if (text.includes('星期四')) headers.push('周四');
                else if (text.includes('星期五')) headers.push('周五');
                else if (text.includes('星期六')) headers.push('周六');
                else if (text.includes('星期日')) headers.push('周日');
            }
        }
        return headers;
    }""")

    # 获取所有项目行
    structure["projects"] = await page.evaluate("""() => {
        const projects = [];
        const tbody = document.querySelector('tbody');
        if (tbody) {
            const rows = tbody.querySelectorAll('tr');
            for (let row of rows) {
                if (row.style.display === 'none') continue;
                const cells = row.querySelectorAll('td');
                if (cells.length < 2) continue;
                const projectCell = cells[0];
                let projectName = projectCell.textContent.trim();
                if (projectName && !projectName.includes('合计') && !projectName.includes('总计')) {
                    projects.push(projectName);
                }
            }
        }
        return projects;
    }""")

    # 提取项目名称和code
    for project_text in structure["projects"]:
        name = extract_project_name(project_text)
        code = extract_code(project_text)
        structure["project_names"].append(name if name else project_text)
        structure["project_codes"].append(code)

    dprint(f"      表格结构: {len(structure['projects'])}个项目")
    for i, (orig, name, code) in enumerate(zip(structure["projects"], structure["project_names"], structure["project_codes"])):
        dprint(f"        项目[{i}]: {orig[:50]}... -> name={name}, code={code}")

    return structure


# ==================== 等待右侧面板加载完成 ====================

async def wait_for_right_panel_ready(page) -> None:
    """等待右侧信息区域完全加载"""
    dprint("        等待右侧面板加载...")

    # 等待网络空闲
    try:
        await page.wait_for_load_state("networkidle", timeout=5000)
    except:
        pass

    # 等待包含"工时编辑"的区域出现
    try:
        await page.wait_for_selector('text=工时编辑', timeout=5000)
        dprint("        检测到'工时编辑'区域")
    except:
        dprint("        未检测到'工时编辑'区域")

    # 等待可能出现的加载动画消失
    try:
        loading = page.locator('.ant-spin, .loading, [class*="loading"]').first
        if await loading.is_visible(timeout=2000):
            await loading.wait_for(state="hidden", timeout=5000)
            dprint("        加载动画消失")
    except:
        pass

    # 额外等待确保数据加载
    await asyncio.sleep(1)

    dprint("        右侧面板准备就绪")


# ==================== 获取右侧面板容器 ====================

async def get_right_panel(page):
    """
    获取包含"工时编辑"的右侧面板容器

    Args:
        page: Playwright页面对象

    Returns:
        面板定位器或None
    """
    try:
        # 方法1：查找包含"工时编辑"标题的具体容器
        title_elem = page.locator('text=工时编辑').first
        if await title_elem.count() > 0:
            dprint("        找到'工时编辑'标题")

            # 获取标题的父容器（向上查找3层）
            panel = title_elem
            for i in range(3):
                parent = panel.locator('xpath=..').first
                if await parent.count() > 0:
                    panel = parent
                    panel_text = await panel.text_content()
                    if "工时code" in panel_text or "日期" in panel_text:
                        dprint(f"        找到包含关键字段的容器（第{i+1}层）")
                        return panel
                else:
                    break

        # 方法2：查找包含特定类名的容器
        selectors = [
            'div[class*="right"]:has-text("工时编辑")',
            'div[class*="detail"]:has-text("工时编辑")',
            'div[class*="sidebar"]:has-text("工时编辑")',
            'div:has-text("工时编辑"):has-text("工时code")'
        ]

        for selector in selectors:
            try:
                panel = page.locator(selector).first
                if await panel.count() > 0 and await panel.is_visible():
                    panel_text = await panel.text_content()
                    if "工时code" in panel_text or "日期" in panel_text:
                        dprint(f"        通过选择器找到右侧面板: {selector}")
                        return panel
            except:
                continue

        # 方法3：筛选所有包含"工时编辑"的div
        all_divs = await page.locator('div:has-text("工时编辑")').all()
        for div in all_divs:
            if await div.is_visible():
                div_text = await div.text_content()
                if ("工时code" in div_text or "日期" in div_text) and "main-navigation" not in div_text:
                    dprint("        通过文本筛选找到右侧面板")
                    return div

        dprint("        [警告] 未找到合适的右侧面板")
    except Exception as e:
        dprint(f"        查找右侧面板失败: {e}")

    return None


# ==================== 获取总工时 ====================

async def get_day_total_hours(page, day_index: int) -> Optional[float]:
    """
    获取指定天的总工时

    Args:
        page: Playwright页面对象
        day_index: 天在周中的索引（0=周一，6=周日）

    Returns:
        Optional[float]: 总工时，获取失败返回None
    """
    try:
        # 列索引：第1列是项目名称，第2-8列是周一至周日
        col_index = day_index + 2

        # 获取底部汇总行
        total_row = await page.evaluate(f"""() => {{
            const tbody = document.querySelector('tbody');
            if (!tbody) return null;

            const rows = tbody.querySelectorAll('tr');
            for (let row of rows) {{
                const cells = row.querySelectorAll('td');
                if (cells.length > 1) {{
                    const firstCell = cells[0].textContent.trim();
                    if (firstCell.includes('合计') || firstCell.includes('总计')) {{
                        const targetCell = cells[{col_index - 1}];
                        const text = targetCell.textContent.trim();
                        // 提取数字
                        const match = text.match(/([\\d.]+)/);
                        return match ? parseFloat(match[1]) : 0;
                    }}
                }}
            }}
            return null;
        }}""")

        if total_row is not None:
            iprint(f"      [工时计算] {WEEK_DAYS[day_index]} 总工时: {total_row}H")
            return total_row

        # 如果没有找到汇总行，尝试逐个单元格计算
        cells = await page.locator(f'tbody tr td:nth-child({col_index})').all()
        total_hours = 0.0
        for cell in cells:
            try:
                cell_text = await cell.text_content()
                match = re.search(r'(\d+(?:\.\d+)?)', cell_text)
                if match:
                    total_hours += float(match.group(1))
            except:
                pass

        iprint(f"      [工时计算] {WEEK_DAYS[day_index]} 总工时: {total_hours}H")
        return total_hours

    except Exception as e:
        iprint(f"      [工时计算] 获取总工时失败: {e}")
        return None


# ==================== 验证勾选天数的工时是否满8小时 ====================

async def validate_hours_before_submit(page, checked_days: List[int]) -> Tuple[bool, Optional[List[Dict[str, Any]]]]:
    """
    验证勾选的天数是否工时满8小时
    返回满足8小时的天数索引列表

    Args:
        page: Playwright页面对象
        checked_days: 已勾选的天索引列表 [0, 1, 3, ...]

    Returns:
        Tuple[bool, Optional[List[Dict]]]:
            - 第一个元素：True表示有天可以提交，False表示没有
            - 第二个元素：
                - 如果有不足天数：包含所有不足天数的信息
                - 如果都满足：None
    """
    iprint(f"\n  [验证] 开始检查勾选天数的工时是否满8小时...")

    sufficient_days = []  # 满足8小时的天数索引
    insufficient_days = []  # 不足8小时的天数信息

    for day_index in checked_days:
        total_hours = await get_day_total_hours(page, day_index)

        if total_hours is None:
            iprint(f"    [警告] {WEEK_DAYS[day_index]} 无法获取工时，跳过")
            continue

        if total_hours >= 8.0:
            sufficient_days.append(day_index)
            iprint(f"    [通过] {WEEK_DAYS[day_index]} 工时: {total_hours}H (满足8H)")
        else:
            insufficient_days.append({
                "day_index": day_index,
                "day": WEEK_DAYS[day_index],
                "hours": total_hours
            })
            iprint(f"    [不足] {WEEK_DAYS[day_index]} 工时: {total_hours}H (不足8H)")

    # 输出汇总信息
    if sufficient_days:
        iprint(f"  [验证结果] {len(sufficient_days)} 天满足8小时要求，可以提交")
        iprint(f"    可提交天数: {', '.join([WEEK_DAYS[i] for i in sufficient_days])}")

    if insufficient_days:
        iprint(f"  [验证结果] {len(insufficient_days)} 天工时不足8小时，暂不提交")

    return (len(sufficient_days) > 0, insufficient_days if insufficient_days else None)


# ==================== 智能提交工时（只提交满足8小时的天数）====================

async def smart_submit_hours(page, checked_days: List[int]) -> bool:
    """
    智能提交工时：只提交满足8小时的天数，不足的天数给出提示

    Args:
        page: Playwright页面对象
        checked_days: 已勾选的天索引列表

    Returns:
        bool: 提交操作是否成功执行（无论是否有天可以提交）
    """
    iprint(f"\n  [智能提交] 开始智能提交工时...")

    # 1. 验证工时并区分满足/不足的天数
    has_sufficient, insufficient_days = await validate_hours_before_submit(page, checked_days)

    # 2. 如果有不足的天数，先取消勾选这些天
    sufficient_days = []
    if insufficient_days:
        iprint(f"\n  [处理] 正在取消勾选工时不足的天数...")

        for day_info in insufficient_days:
            day_index = day_info["day_index"]

            # 取消勾选该天的列头
            try:
                col_index = day_index + 2
                header_checkbox = page.locator(
                    f'thead tr:first-child th:nth-child({col_index}) input[type="checkbox"]'
                ).first

                if await header_checkbox.count() > 0:
                    await header_checkbox.scroll_into_view_if_needed()
                    await asyncio.sleep(0.5)
                    await header_checkbox.click()
                    iprint(f"    [取消勾选] {day_info['day']} (工时: {day_info['hours']}H)")
            except Exception as e:
                iprint(f"    [取消勾选失败] {day_info['day']}: {e}")

        # 输出提示信息
        iprint(f"\n{'='*60}")
        iprint("[重要提示] 以下天数工时不足8小时，暂未提交：")
        for day_info in insufficient_days:
            iprint(f"  - {day_info['day']}: 当前 {day_info['hours']}H，需要补充 {8.0 - day_info['hours']}H")
        iprint("  请到工时页面手动调整后再次提交")
        iprint(f"{'='*60}")

    # 3. 获取满足8小时的天数列表
    all_checked = checked_days
    if insufficient_days:
        insufficient_indices = [d["day_index"] for d in insufficient_days]
        sufficient_days = [d for d in all_checked if d not in insufficient_indices]
    else:
        sufficient_days = all_checked

    # 4. 如果没有满足的天数，直接返回
    if not sufficient_days:
        iprint(f"\n  [跳过提交] 没有天满足8小时要求，不执行提交操作")
        return True

    # 5. 执行提交操作
    iprint(f"\n  [提交] 准备提交以下天数: {', '.join([WEEK_DAYS[i] for i in sufficient_days])}")

    try:
        # 查找提交按钮
        submit_button = None

        strategies = [
            {'name': '蓝底白字提交按钮', 'selector': 'button.ant-btn-primary:has-text("提交已勾选工时")'},
            {'name': '包含提交文本的主按钮', 'selector': 'button.ant-btn-primary:has-text("提交")'},
            {'name': '任何提交已勾选工时按钮', 'selector': 'button:has-text("提交已勾选工时")'},
            {'name': '任何提交按钮', 'selector': 'button:has-text("提交")'}
        ]

        for strategy in strategies:
            iprint(f"    [策略] 尝试: {strategy['name']}")
            elements = await page.locator(strategy['selector']).all()

            for elem in elements:
                if await elem.is_visible():
                    text = await elem.text_content()
                    classes = await elem.get_attribute('class')
                    iprint(f"      找到元素: text='{text}', class='{classes}'")

                    # 优先选择"提交已勾选工时"按钮
                    if text and ('提交已勾选工时' in text or '提交已勾选' in text):
                        submit_button = elem
                        iprint(f"    [OK] 找到提交已勾选工时按钮")
                        break
                    elif text and '提交' in text and not submit_button:
                        submit_button = elem
                        iprint(f"    [暂存] 找到提交按钮")

            if submit_button:
                break

        if not submit_button:
            iprint(f"    [X] 未找到提交按钮")
            return False

        # 用户确认是否提交
        iprint(f"\n{'='*60}")
        iprint(f"[确认] 即将提交以下天数: {', '.join([WEEK_DAYS[i] for i in sufficient_days])}")
        iprint(f"{'='*60}")
        confirm = input(f"\n  是否确认提交? (Y/N): ").strip().upper()

        if confirm != 'Y':
            iprint(f"\n  [取消] 用户取消提交，不执行提交操作")
            return True

        iprint(f"\n  [确认] 用户确认提交，继续执行...")

        # 点击提交按钮
        button_text = await submit_button.text_content()
        iprint(f"    [点击] 准备点击提交按钮: '{button_text}'")

        await submit_button.scroll_into_view_if_needed()
        await asyncio.sleep(0.5)

        try:
            await submit_button.click()
            iprint(f"    [OK] 已点击提交按钮")
        except Exception as click_error:
            iprint(f"    [重试] 直接点击失败，尝试JavaScript点击: {click_error}")
            await submit_button.evaluate('el => el.click()')
            iprint(f"    [OK] JavaScript点击成功")

        await asyncio.sleep(2)

        # 处理确认弹框
        iprint(f"    [弹框] 检查是否有确认弹框...")
        confirm_selectors = [
            'button:has-text("确 定")',
            'button:has-text("确定")',
            '.ant-btn-primary:has-text("确 定")',
            '.ant-btn-primary:has-text("确定")',
            'button:has-text("确认")'
        ]

        confirm_clicked = False
        for selector in confirm_selectors:
            try:
                confirm_btn = page.locator(selector).first
                if await confirm_btn.count() > 0 and await confirm_btn.is_visible(timeout=2000):
                    btn_text = await confirm_btn.text_content()
                    iprint(f"      [找到] 确认按钮: '{btn_text}'")
                    await confirm_btn.click()
                    iprint(f"      [OK] 点击确认按钮")
                    confirm_clicked = True
                    await asyncio.sleep(1)
                    break
            except:
                continue

        if not confirm_clicked:
            iprint(f"    [弹框] 未找到确认弹框或已自动关闭")

        # 等待提交完成
        await asyncio.sleep(3)
        iprint(f"    [完成] 提交操作执行完毕")

        # 6. 恢复被取消勾选的天数（可选）
        if insufficient_days:
            iprint(f"\n  [恢复] 正在恢复被取消勾选的天数...")
            for day_info in insufficient_days:
                day_index = day_info["day_index"]
                try:
                    col_index = day_index + 2
                    header_checkbox = page.locator(
                        f'thead tr:first-child th:nth-child({col_index}) input[type="checkbox"]'
                    ).first
                    if await header_checkbox.count() > 0:
                        await header_checkbox.scroll_into_view_if_needed()
                        await asyncio.sleep(0.5)
                        await header_checkbox.click()
                        iprint(f"    [恢复勾选] {day_info['day']}")
                except Exception as e:
                    iprint(f"    [恢复失败] {day_info['day']}: {e}")

        return True

    except Exception as e:
        iprint(f"    [X] 提交失败: {e}")
        return False


# ==================== 数据加载 ====================

def load_extracted_data() -> Optional[List[Dict[str, Any]]]:
    """从文件加载已提取的数据"""
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            iprint(f"\n[数据加载] 从 {DATA_FILE} 加载数据成功")

            # 打印加载的数据预览
            iprint(f"\n[加载数据预览]")
            for week_data in data:
                iprint(f"  周 {week_data['week_label']}: {len(week_data['cells'])} 个单元格")
                for cell in week_data['cells'][:3]:  # 只预览前3个
                    if cell["work_type"] == "management":
                        iprint(f"    {cell['date']}: {cell['work_code']} - {len(cell.get('parsed_remarks', []))}条备注")
                    else:
                        iprint(f"    {cell['date']}: {cell['work_code']} - 产品表格: {len(cell.get('product_hours_table', []))}行")

            return data
        except Exception as e:
            iprint(f"\n[数据加载] 加载失败: {e}")
            return None
    return None


# ==================== 交互式选择历史周 ====================

def select_weeks_to_read() -> List[Tuple[str, int, int]]:
    """
    交互式选择要读取的历史周
    返回: 选中的周列表，每个元素为 (week_label, year, month)
    """
    iprint("\n" + "="*60)
    iprint("请选择要读取的历史周（最近三个月）：")
    iprint("="*60)

    # 获取最近三个月的所有周
    available_weeks = get_last_three_months_weeks()

    # 按月份分组显示
    today = date.today()
    current_year = today.year
    current_month = today.month

    # 按月份分组
    month_groups = {}
    for week, year, month in available_weeks:
        key = f"{year}-{month}"
        if key not in month_groups:
            month_groups[key] = []
        month_groups[key].append((week, year, month))

    # 按时间倒序排列月份
    sorted_months = sorted(month_groups.keys(), reverse=True)

    week_index = 1
    week_map = {}

    for month_key in sorted_months:
        year, month = map(int, month_key.split('-'))
        month_name = get_month_name(year, month)

        # 标记当前月
        if year == current_year and month == current_month:
            iprint(f"\n【本月 - {month_name}】")
        else:
            iprint(f"\n【{month_name}】")

        weeks_in_month = month_groups[month_key]
        # 当月内的周按时间正序排列
        weeks_in_month.sort(key=lambda x: x[0])

        for week, w_year, w_month in weeks_in_month:
            week_map[str(week_index)] = (week, w_year, w_month)
            iprint(f"  [{week_index}] {week}")
            week_index += 1

    iprint(f"\n[0] 全部读取")

    # 输入选择
    choice = input("\n请输入要读取的周编号（多个用逗号分隔，0=全部）: ").strip()

    if choice == '0':
        # 返回所有周（按时间正序）
        result = sorted(available_weeks, key=lambda x: (x[1], x[2], x[0]))
        iprint(f"\n[选择] 读取全部周: {[w[0] for w in result]}")
        return result
    else:
        indices = [x.strip() for x in choice.split(',') if x.strip()]
        valid_indices = []
        for idx in indices:
            if idx in week_map:
                valid_indices.append(idx)
            else:
                iprint(f"  无效编号: {idx}")

        if valid_indices:
            selected_weeks = [week_map[idx] for idx in valid_indices]
            # 按时间正序排序
            selected_weeks.sort(key=lambda x: (x[1], x[2], x[0]))
            iprint(f"\n[选择] 读取选中的周: {[w[0] for w in selected_weeks]}")
            return selected_weeks
        else:
            iprint(f"\n[警告] 输入无效，默认读取全部周")
            return sorted(available_weeks, key=lambda x: (x[1], x[2], x[0]))


# ==================== 交互式选择要填报的项目 ====================

def select_projects_to_fill(extracted_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    交互式选择需要填报的项目
    返回: 选中的项目列表（每个项目包含完整的数据）
    """
    if not extracted_data or len(extracted_data) == 0:
        iprint("[错误] 没有提取到任何数据")
        return []

    # 取最后一周的数据作为参考
    last_week = extracted_data[-1]
    all_cells = last_week["cells"]

    iprint(f"\n[调试] 最后一周共有 {len(all_cells)} 个单元格数据")

    # 按项目分组，保留完整的数据
    projects = {}
    for cell in all_cells:
        key = f"{cell['work_code']}|{cell['project_name']}"
        if key not in projects:
            if cell["work_type"] == "project":
                projects[key] = {
                    "work_code": cell["work_code"],
                    "project_name": cell["project_name"],
                    "work_type": cell["work_type"],
                    "phase": cell.get("phase"),
                    "role": cell.get("role"),
                    "total_hours": cell.get("total_hours"),
                    "product_hours_table": cell.get("product_hours_table", []),
                    "remark": cell.get("remark")
                }
                iprint(f"[调试] 添加项目类项目: {cell['work_code']} - {cell['project_name']}")
                iprint(f"        product_hours_table: {cell.get('product_hours_table', [])}")
                iprint(f"        remark: {cell.get('remark')}")
            else:
                projects[key] = {
                    "work_code": cell["work_code"],
                    "project_name": cell["project_name"],
                    "work_type": cell["work_type"],
                    "parsed_remarks": cell.get("parsed_remarks", [])
                }
                iprint(f"[调试] 添加管理类项目: {cell['work_code']} - {cell['project_name']}")
                iprint(f"        parsed_remarks: {cell.get('parsed_remarks', [])}")

    iprint(f"\n" + "="*60)
    iprint("请选择需要填报的项目：")
    iprint("="*60)

    project_list = list(projects.values())
    iprint(f"[调试] 共找到 {len(project_list)} 个项目")

    # 显示项目列表
    for i, proj in enumerate(project_list, 1):
        if proj["work_type"] == "project":
            iprint(f"  [{i}] {proj['work_code']} - {proj['project_name']} (项目类)")
        else:
            iprint(f"  [{i}] {proj['work_code']} - {proj['project_name']} (管理类)")

    iprint(f"  [0] 全部填报")

    # 输入选择
    choice = input("\n请输入要填报的项目编号（多个用逗号分隔，0=全部）: ").strip()

    if choice == '0':
        iprint(f"\n[选择] 填报全部项目")
        return project_list
    else:
        indices = [x.strip() for x in choice.split(',') if x.strip()]
        valid_indices = []
        for idx in indices:
            try:
                idx_num = int(idx)
                if 1 <= idx_num <= len(project_list):
                    valid_indices.append(idx_num - 1)
                else:
                    iprint(f"  无效编号: {idx}")
            except ValueError:
                iprint(f"  无效编号: {idx}")

        if valid_indices:
            selected_projects = [project_list[i] for i in valid_indices]
            iprint(f"\n[选择] 填报选中的项目: {[p['work_code'] for p in selected_projects]}")
            return selected_projects
        else:
            iprint(f"\n[警告] 输入无效，默认填报全部项目")
            return project_list


# ==================== 获取当前月和上个月的所有周 ====================

def get_current_and_last_month_weeks() -> List[Tuple[str, int, int]]:
    """
    获取当前月和上个月的所有周标签
    返回: 按时间倒序排列的周列表
    """
    today = date.today()
    all_weeks = []

    # 获取当前月
    current_year = today.year
    current_month = today.month

    # 获取当前月的所有周
    current_month_weeks = get_all_weeks_of_month(current_year, current_month)
    for week in current_month_weeks:
        all_weeks.append((week, current_year, current_month))

    # 获取上个月
    if current_month == 1:
        last_month_year = current_year - 1
        last_month = 12
    else:
        last_month_year = current_year
        last_month = current_month - 1

    last_month_weeks = get_all_weeks_of_month(last_month_year, last_month)
    for week in last_month_weeks:
        all_weeks.append((week, last_month_year, last_month))

    # 按时间倒序排列（最近的在前）
    all_weeks.sort(key=lambda x: (x[1], x[2]), reverse=True)

    return all_weeks


# ==================== 交互式选择要填报的周 ====================

async def select_weeks_to_fill(timeout: int = 15) -> List[Tuple[str, int, int]]:
    """
    交互式选择要填报的周（支持当月和上个月）
    timeout: 等待超时时间（秒）
    返回: 选中的周列表，每个元素为 (week_label, year, month)
    """
    iprint("\n" + "="*60)
    iprint("请选择要填报的周（15秒内无选择则自动填报当月所有周）：")
    iprint("="*60)

    # 获取当前月和上个月的所有周
    available_weeks = get_current_and_last_month_weeks()

    # 按月份分组显示
    today = date.today()
    current_year = today.year
    current_month = today.month

    # 按月份分组
    month_groups = {}
    for week, year, month in available_weeks:
        key = f"{year}-{month}"
        if key not in month_groups:
            month_groups[key] = []
        month_groups[key].append((week, year, month))

    # 按时间倒序排列月份
    sorted_months = sorted(month_groups.keys(), reverse=True)

    week_index = 1
    week_map = {}

    for month_key in sorted_months:
        year, month = map(int, month_key.split('-'))
        month_name = get_month_name(year, month)

        # 标记当前月
        if year == current_year and month == current_month:
            iprint(f"\n【本月 - {month_name}】")
        else:
            iprint(f"\n【{month_name}】")

        weeks_in_month = month_groups[month_key]
        # 当月内的周按时间正序排列
        weeks_in_month.sort(key=lambda x: x[0])

        for week, w_year, w_month in weeks_in_month:
            week_map[str(week_index)] = (week, w_year, w_month)
            iprint(f"  [{week_index}] {week}")
            week_index += 1

    iprint(f"\n[0] 填报当月所有周")
    iprint("[a] 只填报本周")

    # 添加上个月的快捷选项
    if len(sorted_months) >= 2:
        last_month_key = sorted_months[1]
        last_year, last_month = map(int, last_month_key.split('-'))
        iprint(f"[b] 只填报 {get_month_name(last_year, last_month)}")

    # 异步等待用户输入，带超时
    try:
        # 使用 asyncio.wait_for 设置超时
        choice = await asyncio.wait_for(
            asyncio.get_event_loop().run_in_executor(
                None, lambda: input("\n请输入要填报的周编号（多个用逗号分隔）: ").strip()
            ),
            timeout=timeout
        )
    except asyncio.TimeoutError:
        iprint(f"\n[超时] {timeout}秒内无输入，默认填报当月所有周")
        # 返回当前月的所有周
        current_month_weeks = [week for week in available_weeks if week[1] == current_year and week[2] == current_month]
        return current_month_weeks

    selected_weeks = []

    if choice == '0':
        # 填报当月所有周
        selected_weeks = [week for week in available_weeks if week[1] == current_year and week[2] == current_month]
        iprint(f"\n[选择] 填报当月所有周: {[w[0] for w in selected_weeks]}")
    elif choice.lower() == 'a':
        # 只填报本周
        today = date.today()
        current_week = get_week_label_from_date(today)
        # 在所有可用周中查找本周
        for week, year, month in available_weeks:
            if week == current_week:
                selected_weeks = [(week, year, month)]
                iprint(f"\n[选择] 只填报本周: {current_week}")
                break
        if not selected_weeks:
            iprint(f"\n[警告] 本周 {current_week} 不在可用周列表中，将填报当月所有周")
            selected_weeks = [week for week in available_weeks if week[1] == current_year and week[2] == current_month]
    elif choice.lower() == 'b' and len(sorted_months) >= 2:
        # 只填报上个月
        last_month_key = sorted_months[1]
        last_year, last_month = map(int, last_month_key.split('-'))
        selected_weeks = [week for week in available_weeks if week[1] == last_year and week[2] == last_month]
        iprint(f"\n[选择] 只填报 {get_month_name(last_year, last_month)}: {[w[0] for w in selected_weeks]}")
    else:
        try:
            indices = [x.strip() for x in choice.split(',') if x.strip()]
            valid_indices = []
            for idx in indices:
                if idx in week_map:
                    valid_indices.append(idx)
                else:
                    iprint(f"  无效编号: {idx}")

            if valid_indices:
                selected_weeks = [week_map[idx] for idx in valid_indices]
                # 按时间正序排序
                selected_weeks.sort(key=lambda x: (x[1], x[2], x[0]))
                iprint(f"\n[选择] 填报选中的周: {[w[0] for w in selected_weeks]}")
            else:
                iprint(f"\n[警告] 输入无效，默认填报当月所有周")
                selected_weeks = [week for week in available_weeks if week[1] == current_year and week[2] == current_month]
        except:
            iprint(f"\n[警告] 输入格式错误，默认填报当月所有周")
            selected_weeks = [week for week in available_weeks if week[1] == current_year and week[2] == current_month]

    return selected_weeks


# ==================== 获取所有填报组容器 ====================

async def get_group_containers(right_panel) -> List:
    """获取右侧面板中所有独立的填报组容器"""
    containers = []

    try:
        # 方法1：查找包含"工时(H)"标签的独立卡片或区块
        # 通常每个组会有类似 card, block, item 的容器
        group_selectors = [
            'div[class*="card"]',
            'div[class*="block"]',
            'div[class*="item"]',
            'div[class*="group"]',
            'div[class*="section"]',
            'div[class*="container"]:has(div:has-text("工时(H)"))',
            'div:has(> div:has-text("工时(H)"))'  # 直接包含工时(H)标签的父div
        ]

        for selector in group_selectors:
            elements = await right_panel.locator(selector).all()
            valid_groups = []

            for elem in elements:
                # 检查这个元素是否包含"工时(H)"标签
                has_hours = await elem.locator('text=工时(H)').count() > 0
                if has_hours:
                    valid_groups.append(elem)

            if valid_groups:
                containers = valid_groups
                dprint(f"        通过选择器 '{selector}' 找到 {len(containers)} 个组容器")
                break

        # 方法2：如果没找到，尝试通过相邻的"工时(H)"标签来分组
        if not containers:
            hours_labels = await right_panel.locator('text=工时(H)').all()
            if not hours_labels:
                hours_labels = await right_panel.locator('text=/工时\\(H\\)[：:]/').all()

            for label in hours_labels:
                # 向上查找最近的包含该标签的容器
                container = label
                for _ in range(5):  # 向上找5层
                    parent = container.locator('xpath=..').first
                    if await parent.count() > 0:
                        container = parent
                        # 检查这个容器是否合适（包含关键字段）
                        container_text = await container.text_content()
                        if "工时(H)" in container_text and ("工作内容" in container_text or "备注" in container_text):
                            containers.append(container)
                            break
                    else:
                        break

            # 去重
            unique_containers = []
            seen = set()
            for c in containers:
                try:
                    html = await c.evaluate('el => el.outerHTML')
                    if html not in seen:
                        seen.add(html)
                        unique_containers.append(c)
                except:
                    unique_containers.append(c)
            containers = unique_containers

            dprint(f"        通过相邻标签找到 {len(containers)} 个组容器")

        # 方法3：通过定位点查找（查找包含"工时(H)"且后面跟着"工作内容"的区块）
        if not containers:
            # 查找所有包含"工时(H)"的div，并且它后面还有"工作内容"
            all_divs = await right_panel.locator('div:has-text("工时(H)")').all()
            for div in all_divs:
                div_text = await div.text_content()
                if "工作内容" in div_text or "备注" in div_text:
                    containers.append(div)

            dprint(f"        通过文本匹配找到 {len(containers)} 个组容器")

    except Exception as e:
        dprint(f"        获取组容器失败: {e}")

    return containers


# ==================== 读取右侧面板信息 ====================

async def read_right_panel_info(page, panel, expected_code: str) -> Optional[Dict[str, Any]]:
    """在右侧面板内分行读取所有信息"""
    result = {
        "work_code": expected_code,
        "date": None,
        "total_hours": None,
        "phase": None,
        "role": None,
        "remarks": [],  # 存储原始备注文本
        "parsed_remarks": [],  # 存储解析后的备注
        "product_hours_table": [],
        "remark": None
    }

    # 调试：获取面板文本
    if DEBUG:
        try:
            panel_text = await panel.text_content()
            result["raw_panel_text"] = panel_text[:500] + "..." if len(panel_text) > 500 else panel_text
        except:
            pass

    # 1. 读取日期
    try:
        date_elem = panel.locator('text=/日期[：:]/').first
        if await date_elem.count() > 0:
            date_container = date_elem.locator('xpath=..').first
            if await date_container.count() > 0:
                date_text = await date_container.text_content()
                match = re.search(r'日期[：:]\s*(\d{4}-\d{2}-\d{2}（[^）]+）)', date_text)
                if match:
                    result["date"] = match.group(1).strip()
                else:
                    match = re.search(r'日期[：:]\s*(\d{4}-\d{2}-\d{2})', date_text)
                    if match:
                        result["date"] = match.group(1).strip()
        dprint(f"        日期: {result['date']}")
    except Exception as e:
        dprint(f"        读取日期失败: {e}")

    # 2. 根据类型读取不同字段
    if is_management_code(expected_code):
        dprint("        识别为管理类工时")

        # 读取工时(H)
        try:
            hours_elem = panel.locator('text=/工时\\(H\\)[：:]/').first
            if await hours_elem.count() > 0:
                hours_container = hours_elem.locator('xpath=..').first
                if await hours_container.count() > 0:
                    hours_text = await hours_container.text_content()
                    match = re.search(r'工时\(H\)[：:]\s*([\d.]+)', hours_text)
                    if match:
                        result["total_hours"] = match.group(1).strip()
        except:
            pass
        dprint(f"        工时(H): {result['total_hours']}")

        # 读取所有备注行 - 基于调试结构优化
        try:
            dprint("        开始查找所有备注行...")

            # 查找所有备注标签（class='label'的div）
            label_elements = await panel.locator('div.label, [class*="label"]').all()
            remark_labels = []

            for elem in label_elements:
                if await elem.is_visible():
                    text = await elem.text_content()
                    if text and '备注' in text:
                        remark_labels.append(elem)
                        dprint(f"        找到备注标签: {text.strip()}")

            dprint(f"        找到 {len(remark_labels)} 个备注标签")

            # 遍历每个备注标签，获取其父容器中的完整内容
            for label in remark_labels:
                # 获取父容器
                parent = label.locator('xpath=..').first
                if await parent.count() > 0:
                    parent_text = await parent.text_content()
                    dprint(f"        父容器内容: {parent_text[:100]}...")

                    if parent_text and parent_text.strip():
                        # 确保不重复添加
                        if parent_text not in result["remarks"]:
                            result["remarks"].append(parent_text.strip())
                            result["parsed_remarks"].append(parse_management_remark(parent_text.strip()))
                            dprint(f"        从父容器添加备注: {parent_text[:50]}...")

            # 如果通过标签找不到，回退到查找所有包含备注的div容器
            if len(result["remarks"]) == 0:
                dprint("        回退方法：查找所有包含备注的div容器...")
                remark_divs = await panel.locator('div:has-text("备注")').all()
                dprint(f"        找到 {len(remark_divs)} 个包含备注的div容器")

                for div in remark_divs:
                    if await div.is_visible():
                        div_text = await div.text_content()
                        if div_text and '备注' in div_text and div_text not in result["remarks"]:
                            result["remarks"].append(div_text.strip())
                            result["parsed_remarks"].append(parse_management_remark(div_text.strip()))
                            dprint(f"        从div添加备注: {div_text[:50]}...")

        except Exception as e:
            dprint(f"        读取备注失败: {e}")

        dprint(f"        最终备注列表: 共 {len(result['remarks'])} 条")
        for i, remark in enumerate(result["remarks"]):
            dprint(f"        备注{i+1}: {remark[:100]}...")
        dprint(f"        解析后备注: {result['parsed_remarks']}")

    elif is_project_code(expected_code):
        dprint("        识别为项目类工时")

        # 读取工时阶段
        try:
            phase_elem = panel.locator('text=/工时阶段[：:]/').first
            if await phase_elem.count() > 0:
                phase_container = phase_elem.locator('xpath=..').first
                if await phase_container.count() > 0:
                    phase_text = await phase_container.text_content()
                    match = re.search(r'工时阶段[：:]\s*(.+)', phase_text)
                    if match:
                        result["phase"] = match.group(1).strip()
        except:
            pass
        dprint(f"        工时阶段: {result['phase']}")

        # 读取工时角色
        try:
            role_elem = panel.locator('text=/工时角色[：:]/').first
            if await role_elem.count() > 0:
                role_container = role_elem.locator('xpath=..').first
                if await role_container.count() > 0:
                    role_text = await role_container.text_content()
                    match = re.search(r'工时角色[：:]\s*(.+)', role_text)
                    if match:
                        result["role"] = match.group(1).strip()
        except:
            pass
        dprint(f"        工时角色: {result['role']}")

        # 读取工时(H)
        try:
            hours_elem = panel.locator('text=/工时\\(H\\)[：:]/').first
            if await hours_elem.count() > 0:
                hours_container = hours_elem.locator('xpath=..').first
                if await hours_container.count() > 0:
                    hours_text = await hours_container.text_content()
                    match = re.search(r'工时\(H\)[：:]\s*([\d.]+)', hours_text)
                    if match:
                        result["total_hours"] = match.group(1).strip()
        except:
            pass
        dprint(f"        工时(H): {result['total_hours']}")

        # 读取产品(L3)工时表格
        try:
            tables = await panel.locator('table').all()
            table_data = []
            seen_rows = set()

            for table in tables:
                if await table.is_visible():
                    rows = await table.locator('tr').all()
                    for row in rows[1:]:
                        cells = await row.locator('td').all()
                        if len(cells) >= 2:
                            product = (await cells[0].text_content() or "").strip()
                            hours = (await cells[1].text_content() or "").strip()
                            row_key = f"{product}|{hours}"
                            if (product or hours) and row_key not in seen_rows:
                                seen_rows.add(row_key)
                                table_data.append({"product": product, "hours": hours})

            result["product_hours_table"] = table_data
        except:
            pass
        dprint(f"        产品工时表格: {result['product_hours_table']}")

        # 读取备注
        try:
            remark_elem = panel.locator('text=/备注[：:]/').first
            if await remark_elem.count() > 0:
                remark_container = remark_elem.locator('xpath=..').first
                if await remark_container.count() > 0:
                    remark_text = await remark_container.text_content()
                    match = re.search(r'备注[：:]\s*(.+)', remark_text)
                    if match:
                        result["remark"] = match.group(1).strip()
        except:
            pass
        dprint(f"        备注: {result['remark']}")

    return result if any([result["date"], result["remarks"], result["phase"]]) else None


# ==================== 读取单元格工时 ====================

async def read_cell_hour(cell) -> Tuple[bool, float]:
    """读取单元格内的文字内容，判断是否包含"0H"并提取工时数值"""
    try:
        cell_text = await cell.text_content()
        dprint(f"        单元格原始文本: {cell_text}")

        if not cell_text:
            return False, 0

        if "0H" in cell_text:
            dprint(f"        单元格包含0H，跳过")
            return True, 0

        match = re.search(r'(\d+(?:\.\d+)?)', cell_text)
        if match:
            hour_value = float(match.group(1))
            dprint(f"        提取到工时: {hour_value}")
            return False, hour_value
        else:
            dprint(f"        未提取到数字，设为0")
            return False, 0

    except Exception as e:
        dprint(f"        读取单元格内容失败: {e}")
        return False, 0


# ==================== 点击单元格并读取信息 ====================

async def click_cell_and_read_info(page, row_index: int, col_index: int, expected_code: str) -> Optional[Dict[str, Any]]:
    """点击单元格，读取所有信息"""
    dprint(f"      [点击] 预期code: {expected_code}, 行{row_index+1}, 列{col_index+2}")

    try:
        cell = page.locator(f'tbody tr:nth-child({row_index+1}) td:nth-child({col_index+2})').first
        if await cell.count() == 0 or not await cell.is_visible():
            dprint(f"      [X] 找不到单元格")
            return None

        should_skip, hour_value = await read_cell_hour(cell)

        if should_skip:
            return {"skip": True, "reason": "zero_hour"}

        await cell.click()
        await wait_for_right_panel_ready(page)

    except Exception as e:
        dprint(f"      [X] 点击单元格失败: {e}")
        return None

    right_panel = await get_right_panel(page)
    if not right_panel:
        dprint("      [X] 未找到右侧面板")
        return None

    info = await read_right_panel_info(page, right_panel, expected_code)
    if info:
        info["hour_value"] = hour_value

    return info


# ==================== 提取指定周的数据 ====================

async def extract_week_data_by_label(page, week_label: str) -> Optional[Dict[str, Any]]:
    """
    提取指定周的数据
    返回: 该周的数据结构
    """
    iprint(f"\n  [提取] 开始处理周: {week_label}")

    if not await switch_to_week(page, week_label):
        iprint(f"    [X] 无法切换到周 {week_label}")
        return None

    await scroll_page(page)

    # 获取表格结构
    structure = await get_table_structure(page)

    week_data = {
        "week_label": week_label,
        "cells": []
    }

    # 遍历每个项目行
    for p_idx, (project_orig, project_name, project_code) in enumerate(zip(structure["projects"], structure["project_names"], structure["project_codes"])):
        for d_idx, day in enumerate(structure["day_headers"]):
            # 读取单元格信息
            cell_info = await click_cell_and_read_info(page, p_idx, d_idx, project_code)

            if cell_info and cell_info.get("work_code"):
                cell_data = {
                    "project_name": project_name,
                    "work_code": cell_info.get("work_code"),
                    "date": cell_info.get("date"),
                    "day": day,
                    "work_type": "management" if is_management_code(cell_info["work_code"]) else "project",
                }

                if cell_data["work_type"] == "management":
                    cell_data["parsed_remarks"] = cell_info.get("parsed_remarks", [])
                else:
                    cell_data["phase"] = cell_info.get("phase")
                    cell_data["role"] = cell_info.get("role")
                    cell_data["total_hours"] = cell_info.get("total_hours")
                    cell_data["product_hours_table"] = cell_info.get("product_hours_table", [])
                    cell_data["remark"] = cell_info.get("remark")

                week_data["cells"].append(cell_data)

    if week_data["cells"]:
        iprint(f"    [OK] 该周提取到 {len(week_data['cells'])} 个有效单元格数据")

        # 打印该周提取到的数据预览
        for cell in week_data["cells"][:3]:  # 只预览前3个
            if cell["work_type"] == "management":
                iprint(f"      {cell['date']}: {cell['work_code']} - {len(cell.get('parsed_remarks', []))}条备注")
            else:
                iprint(f"      {cell['date']}: {cell['work_code']} - 产品表格: {len(cell.get('product_hours_table', []))}行")

        return week_data
    else:
        iprint(f"    [X] 该周未提取到有效数据")
        return None


# ==================== 提取选中的历史周数据 ====================

async def extract_selected_weeks_data(page, selected_weeks: List[Tuple[str, int, int]]) -> List[Dict[str, Any]]:
    """
    提取选中的多个周的数据
    selected_weeks: 选中的周列表，每个元素为 (week_label, year, month)
    """
    iprint("\n[数据提取] 开始遍历选中的周...")

    all_weeks_data = []

    for week_index, (week_label, year, month) in enumerate(selected_weeks):
        iprint(f"\n  [进度] 第 {week_index+1}/{len(selected_weeks)} 周: {week_label}")

        week_data = await extract_week_data_by_label(page, week_label)
        if week_data:
            all_weeks_data.append(week_data)

    if all_weeks_data:
        iprint(f"\n  共提取 {len(all_weeks_data)} 周的数据")

        # 打印完整的提取数据
        iprint(f"\n  [完整提取数据]")
        json_output = json.dumps(all_weeks_data, ensure_ascii=False, indent=2)
        iprint(json_output[:1000] + "..." if len(json_output) > 1000 else json_output)

        with open(DATA_FILE, "w", encoding="utf-8") as f:
            f.write(json_output)
        iprint(f"\n  数据已保存到 {DATA_FILE}")

        return all_weeks_data
    else:
        iprint("  [X] 未能提取任何周数据")
        return []


# ==================== 获取指定天的备注数据 ====================

def get_remarks_for_day(project_data: Dict[str, Any], day_index: int, all_extracted_data: Optional[List[Dict[str, Any]]] = None) -> Any:
    """
    根据星期几从历史数据中获取对应的备注数据
    day_index: 0=周一, 1=周二, ..., 6=周日
    all_extracted_data: 完整的历史数据，用于按天查找
    返回: 该天对应的 parsed_remarks 列表（可能包含多条）
    """
    work_code = project_data["work_code"]
    work_type = project_data["work_type"]

    iprint(f"\n      [按天获取] 开始获取 {work_code} 星期{day_index+1}的数据")

    # 如果有完整历史数据，从中查找对应天数的数据
    if all_extracted_data and len(all_extracted_data) > 0:
        # 遍历所有周的数据
        for week_data in all_extracted_data:
            for cell in week_data.get("cells", []):
                # 匹配相同的项目code
                if cell.get("work_code") == work_code:
                    # 从日期中提取星期几
                    date_str = cell.get("date", "")
                    if date_str:
                        # 解析日期中的星期，格式如 "2026-01-26（星期一）"
                        day_match = re.search(r'（([^）]+)）', date_str)
                        if day_match:
                            day_name = day_match.group(1)
                            # 将中文星期转换为索引
                            day_map = {"星期一": 0, "星期二": 1, "星期三": 2, "星期四": 3, "星期五": 4, "星期六": 5, "星期日": 6}
                            if day_name in day_map and day_map[day_name] == day_index:
                                iprint(f"      [找到] 找到匹配的数据: {date_str}")

                                if work_type == "management":
                                    parsed_remarks = cell.get("parsed_remarks", [])
                                    iprint(f"      [数据] 管理类工时，共 {len(parsed_remarks)} 条备注")
                                    for i, remark in enumerate(parsed_remarks):
                                        iprint(f"            备注{i+1}: 工时={remark.get('subtaskHour')}, 工作={remark.get('subTask')}")
                                    return parsed_remarks
                                else:
                                    # 对于项目类，返回整个cell数据
                                    project_data_copy = project_data.copy()
                                    project_data_copy["product_hours_table"] = cell.get("product_hours_table", [])
                                    project_data_copy["remark"] = cell.get("remark", "")
                                    iprint(f"      [数据] 项目类工时，产品表格: {cell.get('product_hours_table', [])}")
                                    iprint(f"            备注: {cell.get('remark', '')}")
                                    return project_data_copy

    # 如果没找到匹配的数据，降级使用原有的parsed_remarks
    iprint(f"      [降级] 未找到匹配的星期数据，使用默认数据")
    if work_type == "management":
        all_parsed_remarks = project_data.get("parsed_remarks", [])
        iprint(f"      [默认] 项目 {work_code} 共有 {len(all_parsed_remarks)} 条备注")
        return all_parsed_remarks
    else:
        return project_data


# ==================== 点击单元格 ====================

async def click_day_cell(page, project_index: int, day_index: int) -> bool:
    """
    点击指定项目行、指定天的单元格
    project_index: 项目在表格中的行索引（从0开始）
    day_index: 天在周中的索引（0=周一，6=周日）
    """
    try:
        # 表格列索引：第1列是项目名称，第2-8列是周一至周日
        col_index = day_index + 2  # +2因为第1列是项目名称

        cell = page.locator(f'tbody tr:nth-child({project_index + 1}) td:nth-child({col_index})').first

        if await cell.count() == 0 or not await cell.is_visible():
            iprint(f"      [X] 找不到单元格: 行{project_index+1}, 列{col_index}")
            return False

        # 获取单元格文本，检查是否已填写
        cell_text = await cell.text_content()
        iprint(f"      [单元格] 当前内容: {cell_text}")

        # 点击单元格
        await cell.click()
        iprint(f"      [OK] 点击单元格: 行{project_index+1}, 列{col_index} ({WEEK_DAYS[day_index]})")

        # 等待右侧面板加载
        await wait_for_right_panel_ready(page)
        return True

    except Exception as e:
        iprint(f"      [X] 点击单元格失败: {e}")
        return False


# ==================== 检查项目是否已存在 ====================

async def check_project_exists(page, work_code: str, project_name: str) -> Tuple[bool, int]:
    """
    检查当前表格中是否已存在指定的项目
    返回: (exists, row_index) - 如果存在返回True和行索引，否则返回False, -1
    """
    try:
        # 获取表格结构
        structure = await get_table_structure(page)

        for i, (code, name) in enumerate(zip(structure["project_codes"], structure["project_names"])):
            # 比较code（忽略大小写）或名称（模糊匹配）
            if code and work_code.lower() == code.lower():
                iprint(f"      [检测] 项目已存在: {code} (行 {i+1})")
                return True, i
            elif name and project_name and (project_name in name or name in project_name):
                iprint(f"      [检测] 项目可能已存在 (名称匹配): {name} (行 {i+1})")
                return True, i

        return False, -1
    except Exception as e:
        iprint(f"      [检测] 检查项目存在性失败: {e}")
        return False, -1


# ==================== 新增项目并输入code ====================

async def add_project_and_input_code(page, work_code: str, project_name: str) -> bool:
    """
    专门处理新增项目并输入项目号
    """
    # 1. 查找并点击"新增项目"按钮
    try:
        add_button = page.locator('button[class*="ant-btn-primary"]:has-text("新增项目"), button:has-text("新增项目"):has([class*="primary"]), .ant-btn-primary:has-text("新增项目")').first

        if await add_button.count() == 0 or not await add_button.is_visible():
            add_button = page.locator('button:has-text("新增项目")').first

        if await add_button.count() == 0 or not await add_button.is_visible():
            iprint(f"  [X] 未找到新增项目按钮")
            return False

        button_text = await add_button.text_content()
        iprint(f"  [OK] 找到新增项目按钮: {button_text}")

        await add_button.click()
        iprint(f"  [OK] 点击新增项目按钮")
        await asyncio.sleep(3)
    except Exception as e:
        iprint(f"  [X] 点击新增项目按钮失败: {e}")
        return False

    # 2. 定位新增行
    try:
        iprint(f"  [定位] 正在查找新增行...")

        rows = await page.locator('tbody tr').all()
        iprint(f"  [信息] 当前共有 {len(rows)} 行")

        if not rows:
            iprint(f"  [X] 未找到任何行")
            return False

        new_row = rows[-1]

        # 验证这是否是新增行
        row_text = await new_row.text_content()
        if "请搜索项目号" not in row_text:
            for row in rows:
                row_text = await row.text_content()
                if "请搜索项目号" in row_text:
                    new_row = row
                    iprint(f"  [OK] 找到包含'请搜索项目号'的行")
                    break

        iprint(f"  [OK] 找到新增行")

        # 3. 找到项目名称列并点击
        project_cell = new_row.locator('td').first

        if await project_cell.count() == 0:
            iprint(f"  [X] 未找到项目名称单元格")
            return False

        iprint(f"  [点击] 点击项目名称单元格...")
        await project_cell.scroll_into_view_if_needed()
        await asyncio.sleep(0.5)
        await project_cell.click()
        await asyncio.sleep(1)

        # 4. 在新行中直接查找输入框
        iprint(f"  [查找] 查找输入框...")

        search_input = new_row.locator('input[type="text"], input[class*="search"], input[class*="ant-select"], input[class*="ant-input"]').first

        if await search_input.count() == 0:
            search_input = page.locator('.ant-select-search__field, input[class*="search"], input[role="combobox"]').first

        if await search_input.count() == 0:
            iprint(f"  [X] 未找到搜索输入框")
            return False

        await search_input.wait_for(state="visible", timeout=10000)
        iprint(f"  [OK] 输入框已可见")

        await search_input.click()
        await asyncio.sleep(0.5)
        await search_input.clear()

        # 输入workcode - 按字符逐个输入
        iprint(f"  [输入] 开始输入workcode: {work_code}")
        for char in work_code:
            await search_input.type(char, delay=0.2)
            await asyncio.sleep(0.1)

        iprint(f"  [OK] 输入完成")
        await asyncio.sleep(2)
        await search_input.press("Enter")
        await asyncio.sleep(2)

        # 选择弹出的项目
        project_option = page.locator(f'text={work_code}').first
        if await project_option.count() == 0 and project_name:
            project_option = page.locator(f'text={project_name}').first

        if await project_option.count() > 0 and await project_option.is_visible():
            await project_option.click()
            iprint(f"  [OK] 选择项目: {work_code}")
            await asyncio.sleep(2)
        else:
            # 也可能通过项目名称匹配
            if project_name:
                project_option = page.locator(f'text={project_name}').first
                if await project_option.count() > 0 and await project_option.is_visible():
                    await project_option.click()
                    iprint(f"  [OK] 选择项目: {project_name}")
                    await asyncio.sleep(2)

        iprint(f"  [OK] 项目添加完成")
        return True

    except Exception as e:
        iprint(f"  [X] 输入workcode失败: {e}")
        return False


# ==================== 检测当天是否为节假日 ====================

async def check_weekday_has_holiday(page, day_index: int) -> bool:
    """
    检测指定天是否为休息日，决定是否跳过填写

    逻辑：
    1. 如果表头有"休"字样 → 休息日（跳过）
    2. 如果表头有"班"字样 → 工作日（不跳过）
    3. 如果都没有特殊标记：
       - 周一至周五（day_index 0-4）→ 工作日（不跳过）
       - 周六、周日（day_index 5-6）→ 休息日（跳过）

    day_index: 天在周中的索引（0=周一，6=周日）
    返回: True=休息日（跳过），False=工作日（可填写）
    """
    try:
        # 表头列索引：第1列是项目名称，第2-8列是周一至周日
        col_index = day_index + 2

        # 定位表头单元格
        header_cell = page.locator(f'thead tr:first-child th:nth-child({col_index})').first

        if await header_cell.count() == 0:
            dprint(f"      [检测] 未找到表头第{col_index}列")
            # 如果找不到表头，按默认逻辑处理
            return day_index >= 5  # 周六、周日跳过

        # 获取表头内容
        header_text = await header_cell.text_content() or ""
        dprint(f"      [检测] 表头内容: '{header_text}'")

        # 1. 检查是否有"休"字样（调休的休息日）
        if "休" in header_text:
            iprint(f"      [检测] 表头有'休'标记，当天为调休休息日，跳过")
            return True

        # 2. 检查是否有"班"字样（调休的工作日）
        if "班" in header_text:
            iprint(f"      [检测] 表头有'班'标记，当天为调休工作日，填写")
            return False

        # 3. 没有特殊标记，按默认逻辑处理
        # 周一至周五（day_index 0-4）→ 工作日（不跳过）
        # 周六、周日（day_index 5-6）→ 休息日（跳过）
        if day_index >= 5:  # 周六、周日
            day_label = WEEK_DAYS[day_index]
            iprint(f"      [检测] {day_label} 是休息日，跳过")
            return True
        else:  # 周一至周五
            return False

    except Exception as e:
        dprint(f"      [检测] 检查休息日失败: {e}")
        # 出错时按默认逻辑：周六、周日跳过
        return day_index >= 5


# ==================== 检测当天是否已有8H ====================

async def check_bottom_row_has_8h(page, day_index: int) -> bool:
    """
    检测指定天所在列的底部汇总行是否有"8H"
    day_index: 天在周中的索引（0=周一，6=周日）
    返回: True=有8H（跳过），False=无8H（可填写）
    """
    try:
        # 列索引
        col_index = day_index + 2

        # 获取所有行
        rows = await page.locator('tbody tr').all()
        if not rows:
            return False

        # 最后一行通常是汇总行
        last_row = rows[-1]
        cell = last_row.locator(f'td:nth-child({col_index})').first

        if await cell.count() > 0:
            cell_text = await cell.text_content() or ""
            if "8H" in cell_text:
                iprint(f"      [检测] 底部汇总已有8H，跳过")
                return True

        return False
    except Exception as e:
        dprint(f"      [检测] 检查底部8H失败: {e}")
        return False


# ==================== 点击新增一组按钮 ====================

async def click_add_group_button(page, right_panel) -> bool:
    """在右侧面板中查找蓝底白字的'+新增一组'按钮并点击"""
    iprint(f"    [新增一组] 查找'+新增一组'按钮...")

    try:
        add_group_btn = right_panel.locator('button[class*="ant-btn-primary"]:has-text("新增一组"), .ant-btn-primary:has-text("新增一组"), button:has-text("+新增一组")').first

        if await add_group_btn.count() == 0:
            add_group_btn = right_panel.locator('button:has-text("新增一组")').first

        if await add_group_btn.count() == 0:
            add_group_btn = right_panel.locator('text=+新增一组, [class*="add"]:has-text("新增一组")').first

        if await add_group_btn.count() > 0 and await add_group_btn.is_visible():
            button_text = await add_group_btn.text_content()
            iprint(f"      [OK] 找到'+新增一组'按钮: {button_text}")

            await add_group_btn.scroll_into_view_if_needed()
            await asyncio.sleep(0.5)
            await add_group_btn.click()
            iprint(f"      [OK] 点击'+新增一组'按钮")

            await asyncio.sleep(2)
            await page.wait_for_load_state("networkidle", timeout=5000)
            return True
        else:
            iprint(f"      [!] 未找到'+新增一组'按钮")
            return False
    except Exception as e:
        iprint(f"      [X] 点击'+新增一组'按钮失败: {e}")
        return False


# ==================== 下拉框处理函数 ====================

async def find_dropdown_option_direct(page, target_text: str):
    """
    直接使用精确的CSS选择器查找下拉选项
    根据百度EOP的实际DOM结构
    """
    iprint(f"      [直接查找] 尝试直接定位选项: '{target_text}'")

    # 尝试多种可能的选项选择器（根据百度EOP的实际结构）
    option_selectors = [
        # 针对rc-cascader组件的选择器
        '.rc-cascader-menu-item',
        '.rc-cascader-menu-item-content',
        'li[title*="' + target_text + '"]',
        'li[data-path-key*="' + target_text + '"]',
        'div[title*="' + target_text + '"]',

        # 针对Ant Design的选择器
        '.ant-select-dropdown-menu-item',
        '.ant-cascader-menu-item',
        'li[role="menuitem"]',
        'div[role="option"]',

        # 通用选择器
        'li:has-text("' + target_text + '")',
        'div[class*="option"]:has-text("' + target_text + '")',
        '[role="option"]:has-text("' + target_text + '")',

        # 针对EOP可能的特定类名
        '.menu-item',
        '.dropdown-item',
        '.select-option'
    ]

    for selector in option_selectors:
        try:
            # 查找所有匹配的元素
            elements = await page.locator(selector).all()
            for elem in elements:
                if await elem.is_visible():
                    text = await elem.text_content()
                    if text and (target_text in text or text in target_text):
                        iprint(f"      [直接查找] 使用选择器 '{selector}' 找到匹配选项: '{text}'")
                        return elem
        except:
            continue

    return None


async def get_all_dropdown_options(page) -> List[str]:
    """
    获取当前所有可见的下拉列表选项
    返回选项列表
    """
    options = []

    # 先尝试定位下拉列表容器
    dropdown_containers = [
        '.rc-cascader-menus',
        '.ant-select-dropdown',
        '.ant-cascader-menus',
        'div[class*="dropdown"]',
        'div[class*="menu"]',
        '[role="listbox"]',
        'body > div:last-child'  # 有时下拉框是body的直接子元素
    ]

    container = None
    for selector in dropdown_containers:
        container = page.locator(selector).first
        if await container.count() > 0 and await container.is_visible():
            iprint(f"      [选项获取] 找到下拉容器: {selector}")
            break

    if not container or await container.count() == 0:
        container = page  # 如果找不到特定容器，使用整个页面

    # 获取所有可能的选项元素
    option_selectors = [
        '.rc-cascader-menu-item',
        'li[role="menuitem"]',
        'li[class*="menu-item"]',
        'div[class*="option"]',
        '[role="option"]'
    ]

    for selector in option_selectors:
        elements = await container.locator(selector).all()
        for elem in elements:
            if await elem.is_visible():
                text = await elem.text_content()
                if text and text.strip():
                    options.append(text.strip())

        if options:
            iprint(f"      [选项获取] 使用选择器 '{selector}' 找到 {len(options)} 个选项")
            break

    # 去重
    unique_options = []
    seen = set()
    for opt in options:
        if opt not in seen:
            seen.add(opt)
            unique_options.append(opt)

    return unique_options


async def simple_scroll_and_select(page, target_text: str):
    """
    简化的滚动查找和选择方法
    """
    iprint(f"      [滚动选择] 开始查找选项: '{target_text}'")

    # 首先尝试直接查找
    option = await find_dropdown_option_direct(page, target_text)
    if option:
        iprint(f"      [滚动选择] 直接找到选项")
        return option

    # 获取下拉列表容器
    dropdown_containers = [
        '.rc-cascader-menus',
        '.ant-select-dropdown',
        '.ant-cascader-menus',
        'div[class*="dropdown"]',
        'div[class*="menu"]'
    ]

    scroll_container = None
    for selector in dropdown_containers:
        container = page.locator(selector).first
        if await container.count() > 0 and await container.is_visible():
            scroll_container = container
            iprint(f"      [滚动选择] 找到滚动容器: {selector}")
            break

    if not scroll_container:
        iprint(f"      [滚动选择] 未找到滚动容器，使用页面")
        scroll_container = page

    # 向下滚动查找
    max_scrolls = 20
    for scroll_count in range(max_scrolls):
        # 滚动前先获取当前可见选项
        current_options = await get_all_dropdown_options(page)
        iprint(f"      [滚动选择] 第 {scroll_count + 1} 次滚动前可见选项: {current_options}")

        # 检查是否有匹配的
        for opt_text in current_options:
            if target_text in opt_text or opt_text in target_text:
                iprint(f"      [滚动选择] 找到匹配选项: '{opt_text}'")
                # 重新定位这个选项
                matched_option = await find_dropdown_option_direct(page, opt_text)
                if matched_option:
                    return matched_option

        # 向下滚动
        try:
            await scroll_container.evaluate('el => el.scrollTop += 200')
            iprint(f"      [滚动选择] 第 {scroll_count + 1} 次向下滚动")
        except:
            await scroll_container.hover()
            await page.mouse.wheel(0, 200)

        await asyncio.sleep(0.5)

    iprint(f"      [滚动选择] 未找到选项: '{target_text}'")
    return None


async def close_dropdown(page) -> None:
    """关闭可能打开的下拉列表"""
    try:
        # 点击页面空白处关闭下拉列表
        await page.mouse.click(10, 10)
        await asyncio.sleep(0.5)
        iprint(f"      [关闭] 点击页面空白处关闭下拉列表")

        # 再次检查是否还有下拉列表存在，如果有，按ESC键
        dropdown_exists = await page.locator('.rc-cascader-menus, .ant-select-dropdown, div[class*="dropdown"]').first.is_visible()
        if dropdown_exists:
            await page.keyboard.press('Escape')
            await asyncio.sleep(0.5)
            iprint(f"      [关闭] 按ESC键关闭下拉列表")
    except:
        pass


# ==================== 点击保存按钮 ====================

async def click_save_button(page) -> bool:
    """查找并点击保存按钮"""
    iprint("\n[保存] 开始查找保存按钮...")

    save_button = None

    # 策略1: 根据HTML结构精确查找 - 使用drawer-footer-wrap容器
    strategies = [
        {
            "name": "drawer-footer-wrap容器内的保存按钮",
            "selector": 'div.drawer-footer-wrap button.ant-btn-primary:has-text("保 存")'
        },
        {
            "name": "蓝色保存按钮",
            "selector": 'button.ant-btn-primary:has-text("保存")'
        },
        {
            "name": "任何保存按钮",
            "selector": 'button:has-text("保存")'
        },
    ]

    for strategy in strategies:
        iprint(f"  [策略] 尝试: {strategy['name']}")
        try:
            save_button = page.locator(strategy['selector']).first
            if await save_button.count() > 0 and await save_button.is_visible():
                button_text = await save_button.text_content()
                iprint(f"    [OK] 找到保存按钮: '{button_text}'")
                break
        except:
            continue

    if not save_button:
        iprint(f"  [X] 未找到保存按钮")
        return False

    # 点击保存按钮
    try:
        iprint(f"  [点击] 准备点击保存按钮...")
        await save_button.scroll_into_view_if_needed()
        await asyncio.sleep(0.5)

        await save_button.click()
        iprint(f"  [OK] 已点击保存按钮")

        await asyncio.sleep(2)
        return True
    except Exception as e:
        iprint(f"  [X] 点击保存按钮失败: {e}")
        return False


# ==================== 在指定容器中填写备注 ====================

async def fill_single_remark_in_container(page, group_container, remark_data: Dict[str, Any], remark_index: int) -> bool:
    """
    在指定的组容器内填写备注数据
    """
    iprint(f"    [填写第{remark_index+1}条] 在指定容器内填写...")

    # 1. 填写工时(H) - 只取数字部分
    try:
        iprint(f"      [定位] 在容器内查找'工时(H)'标签...")
        hours_label = group_container.locator('text=工时(H)').first

        if await hours_label.count() == 0:
            hours_label = group_container.locator('text=/工时\\(H\\)[：:]/').first

        if await hours_label.count() > 0:
            iprint(f"      [OK] 找到'工时(H)'标签")

            # 获取标签所在的行或容器
            hours_container = hours_label.locator('xpath=ancestor::div[1]').first
            if await hours_container.count() == 0:
                hours_container = hours_label.locator('xpath=..').first

            # 在容器内查找输入框
            hours_input = hours_container.locator('input[type="number"]').first

            if await hours_input.count() == 0:
                # 如果找不到，尝试查找附近的输入框
                hours_input = hours_label.locator('xpath=following::input[1]').first

            if await hours_input.count() > 0 and remark_data.get('subtaskHour'):
                hour_value = str(remark_data['subtaskHour'])
                iprint(f"      [填写] 工时数值: {hour_value}")
                await hours_input.click()
                await hours_input.clear()
                await hours_input.fill(hour_value)
                iprint(f"      [OK] 填写工时(H): {hour_value}")
            else:
                iprint(f"      [!] 未找到工时输入框")
        else:
            iprint(f"      [!] 未找到'工时(H)'标签")
    except Exception as e:
        iprint(f"      [X] 填写工时失败: {e}")

    # 2. 选择工作内容（下拉列表）
    try:
        if remark_data.get('subTask'):
            iprint(f"      [定位] 在容器内查找'工作内容'标签...")
            work_label = group_container.locator('text=工作内容').first

            if await work_label.count() == 0:
                work_label = group_container.locator('text=/工作内容[：:]/').first

            if await work_label.count() > 0:
                iprint(f"      [OK] 找到'工作内容'标签")

                # 获取标签所在的行或容器
                work_container = work_label.locator('xpath=ancestor::div[1]').first
                if await work_container.count() == 0:
                    work_container = work_label.locator('xpath=..').first

                # 查找下拉框
                dropdown = work_container.locator('.ant-select, [role="combobox"], [class*="select"]').first

                if await dropdown.count() > 0:
                    iprint(f"      [下拉] 找到工作内容下拉框")
                    await dropdown.click()
                    await asyncio.sleep(0.5)

                    # 尝试选择选项
                    subtask = remark_data['subTask']
                    iprint(f"      [选择] 目标工作内容: {subtask}")

                    option_selectors = [
                        f'.ant-select-dropdown-item:has-text("{subtask}")',
                        f'[class*="dropdown"] [class*="item"]:has-text("{subtask}")',
                        f'li:has-text("{subtask}")',
                    ]

                    option_selected = False
                    for selector in option_selectors:
                        try:
                            option = page.locator(selector).first
                            if await option.count() > 0 and await option.is_visible():
                                await option.click()
                                option_selected = True
                                iprint(f"      [OK] 已选择工作内容: {subtask}")
                                break
                        except:
                            continue

                    if not option_selected:
                        iprint(f"      [!] 未找到匹配的工作内容选项")

                    await asyncio.sleep(0.5)
                else:
                    iprint(f"      [!] 未找到工作内容下拉框")
    except Exception as e:
        iprint(f"      [X] 选择工作内容失败: {e}")

    # 3. 填写备注
    try:
        if remark_data.get('taskRemark'):
            iprint(f"      [定位] 在容器内查找'备注'标签...")
            remark_label = group_container.locator('text=备注, text=/备注[：:]/').first

            if await remark_label.count() > 0:
                iprint(f"      [OK] 找到'备注'标签")

                # 获取标签所在的行或容器
                remark_container = remark_label.locator('xpath=ancestor::div[1]').first
                if await remark_container.count() == 0:
                    remark_container = remark_label.locator('xpath=..').first

                # 查找备注输入框
                remark_input = remark_container.locator('input[type="text"], textarea').first

                if await remark_input.count() > 0:
                    task_remark = remark_data['taskRemark']
                    iprint(f"      [填写] 备注: {task_remark}")
                    await remark_input.click()
                    await remark_input.clear()
                    await remark_input.fill(task_remark)
                    iprint(f"      [OK] 填写备注: {task_remark}")
                else:
                    iprint(f"      [!] 未找到备注输入框")
    except Exception as e:
        iprint(f"      [X] 填写备注失败: {e}")

    return True


# ==================== 填写管理类工时单天数据 ====================

async def fill_management_day(page, day_remarks: List[Dict[str, Any]]) -> bool:
    """
    填写管理类工时的单天数据
    day_remarks: 该天对应的备注数据列表
    """
    if not day_remarks or len(day_remarks) == 0:
        iprint(f"      [跳过] 当天没有需要填写的数据")
        return True

    iprint(f"    [填写管理类工时] 共有 {len(day_remarks)} 条备注")

    # 获取右侧面板
    right_panel = await get_right_panel(page)
    if not right_panel:
        iprint(f"      [X] 未找到右侧面板")
        return False

    if DRY_RUN:
        iprint(f"      [预览] 将填写以下 {len(day_remarks)} 条数据:")
        for i, remark_data in enumerate(day_remarks):
            iprint(f"        第{i+1}条: 工时={remark_data.get('subtaskHour')}, 工作={remark_data.get('subTask')}, 备注={remark_data.get('taskRemark')}")
        return True

    # 获取组容器
    group_containers = await get_group_containers(right_panel)
    iprint(f"      [初始化] 找到 {len(group_containers)} 个组容器")

    if not group_containers:
        iprint(f"      [警告] 未找到组容器，将使用整个面板")
        group_containers = [right_panel]

    # 填写第一条备注
    if len(group_containers) > 0:
        await fill_single_remark_in_container(page, group_containers[0], day_remarks[0], 0)

    # 填写剩余备注（如果有）
    for i in range(1, len(day_remarks)):
        iprint(f"\n      [进度] 准备填写第 {i+1}/{len(day_remarks)} 条备注")

        click_success = await click_add_group_button(page, right_panel)
        if not click_success:
            iprint(f"      [X] 无法点击'+新增一组'按钮，停止填写剩余备注")
            break

        # 获取新的组容器
        group_containers = await get_group_containers(right_panel)

        if len(group_containers) > i:
            await fill_single_remark_in_container(page, group_containers[i], day_remarks[i], i)
        else:
            iprint(f"      [!] 未找到足够多的组容器")

    # 点击保存按钮
    if AUTO_SUBMIT and not DRY_RUN:
        await click_save_button(page)

    return True


# ==================== 填写项目类工时单天数据 ====================

async def fill_project_day(page, project_data: Dict[str, Any]) -> bool:
    """
    填写项目类工时的单天数据
    流程：
    1. 找到"工时(H):"标签
    2. 点击其右侧的"新增一行"按钮激活表格表单
    3. 为每条产品工时数据：
       a. 如果是第一条，直接使用已生成的行
       b. 如果是后续行，点击"新增一行"添加新行
       c. **直接定位下拉框组件，使用JavaScript点击选择器绕过可见性检查**
       d. 从弹出的选项中选择匹配的产品
       e. **使用Tab键切换到工时输入框**，填写工时数值
    4. 最后填写备注
    """
    work_code = project_data["work_code"]
    product_hours_table = project_data.get("product_hours_table", [])
    remark = project_data.get("remark", "")

    iprint(f"    [填写项目类工时] {work_code}")
    iprint(f"      产品工时表格: {product_hours_table}")
    iprint(f"      备注: {remark}")

    # 获取右侧面板
    right_panel = await get_right_panel(page)
    if not right_panel:
        iprint(f"      [X] 未找到右侧面板")
        return False

    if DRY_RUN:
        iprint(f"      [预览] 将填写以下产品工时数据:")
        for i, item in enumerate(product_hours_table):
            iprint(f"        第{i+1}行: 产品={item.get('product')}, 工时={item.get('hours')}")
        if remark:
            iprint(f"        备注: {remark}")
        return True

    # 1. 定位到"工时(H):"标签
    try:
        iprint(f"      [定位] 查找'工时(H):'标签...")
        hours_label = right_panel.locator('text=工时(H)').first
        if await hours_label.count() == 0:
            hours_label = right_panel.locator('text=/工时\\(H\\)[：:]/').first

        if await hours_label.count() == 0:
            iprint(f"      [X] 未找到'工时(H):'标签")
            return False

        iprint(f"      [OK] 找到'工时(H):'标签")

        # 2. 查找"新增一行"按钮
        add_row_button = right_panel.locator('button:has-text("新增一行"), .ant-btn-primary:has-text("新增一行"), button[class*="add"]:has-text("一行")').first

        if await add_row_button.count() == 0:
            iprint(f"      [X] 未找到'新增一行'按钮")
            return False

        button_text = await add_row_button.text_content()
        iprint(f"      [OK] 找到'新增一行'按钮: {button_text}")

        # 3. 处理产品工时表格
        if product_hours_table and len(product_hours_table) > 0:
            iprint(f"      [表格] 开始填写产品工时表格，共 {len(product_hours_table)} 行")

            # 对于第一条数据，需要点击一次"新增一行"来激活表格
            iprint(f"      [点击] 点击'新增一行'按钮激活表格")
            await add_row_button.scroll_into_view_if_needed()
            await asyncio.sleep(0.5)
            await add_row_button.click()
            await asyncio.sleep(2)  # 等待表格出现

            # 查找表格 - 可能有多个表格区域，找到包含产品的那个
            tables = await right_panel.locator('table').all()
            product_table = None

            for table in tables:
                table_text = await table.text_content()
                if '产品' in table_text or 'L3' in table_text:
                    product_table = table
                    break

            if not product_table:
                iprint(f"      [X] 未找到产品表格")
                return False

            iprint(f"      [OK] 找到产品表格")

            # 获取表头信息用于调试
            headers = await product_table.locator('th').all_text_contents()
            iprint(f"      表头: {headers}")

            # 处理每一行数据
            for row_index, row_data in enumerate(product_hours_table):
                iprint(f"\n      [行 {row_index+1}/{len(product_hours_table)}] 处理产品: {row_data.get('product')}, 工时: {row_data.get('hours')}")

                # 如果是第一条之后的行，需要再次点击"新增一行"
                if row_index > 0:
                    iprint(f"        [操作] 点击'新增一行'添加新行")
                    await add_row_button.click()
                    await asyncio.sleep(1.5)

                # 获取所有数据行
                rows = await product_table.locator('tbody tr').all()

                if row_index >= len(rows):
                    iprint(f"        [警告] 找不到第 {row_index+1} 行，使用最后一行")
                    current_row = rows[-1] if rows else None
                else:
                    current_row = rows[row_index]

                if not current_row:
                    iprint(f"        [X] 无法获取当前行")
                    continue

                # 获取当前行的两个单元格
                cells = await current_row.locator('td').all()
                if len(cells) < 2:
                    iprint(f"        [X] 单元格数量不足: {len(cells)}")
                    continue

                product_cell = cells[0]  # 第一列：产品下拉框
                hours_cell = cells[1]    # 第二列：工时输入框（备用方案）

                # ==== 直接定位下拉框组件，使用JavaScript点击选择器 ====
                iprint(f"        [下拉框] 直接定位下拉框组件...")

                # 确保表格可见
                await product_table.scroll_into_view_if_needed()
                await asyncio.sleep(0.5)

                # 直接在当前行中查找 Ant Design Select 组件
                select_component = current_row.locator('.ant-select, [class*="ant-select"]').first

                if await select_component.count() > 0:
                    iprint(f"        [OK] 找到 Ant Design Select 组件")

                    # 使用JavaScript点击选择器，绕过可见性检查
                    iprint(f"        [点击] 使用JavaScript点击选择器")
                    await select_component.evaluate('''
                        el => {
                            // 尝试点击选择器元素
                            const selector = el.querySelector('.ant-select-selector, [role="combobox"]');
                            if (selector) {
                                selector.click();
                            } else {
                                el.click();
                            }
                        }
                    ''')

                    await asyncio.sleep(2)  # 等待下拉列表出现

                    # 获取目标产品名称
                    target_product = row_data.get('product', '')
                    iprint(f"        [选择] 查找产品选项: '{target_product}'")

                    # 获取所有可见选项用于调试
                    all_options = await get_all_dropdown_options(page)
                    iprint(f"        [调试] 下拉列表所有可见选项: {all_options}")

                    # 尝试直接查找选项
                    option_elem = await find_dropdown_option_direct(page, target_product)

                    # 如果没找到，尝试滚动查找
                    if not option_elem:
                        iprint(f"        [尝试] 直接查找失败，尝试滚动查找")
                        option_elem = await simple_scroll_and_select(page, target_product)

                    if option_elem:
                        # 确保选项可见
                        await option_elem.scroll_into_view_if_needed()
                        await asyncio.sleep(0.5)

                        # 尝试点击
                        try:
                            await option_elem.click()
                            iprint(f"        [OK] 点击选择产品: '{target_product}'")

                            # ==== 关键改进：选择产品后按Tab键切换到工时输入框 ====
                            iprint(f"        [Tab] 第一次按Tab键切换到工时输入框")
                            await asyncio.sleep(0.5)  # 等待下拉列表完全关闭
                            await page.keyboard.press('Tab')
                            await asyncio.sleep(0.5)
                            # 第二次按Tab键切换
                            await page.keyboard.press('Tab')

                            # 获取工时数值
                            hour_value = str(row_data.get('hours', ''))
                            if hour_value:
                                iprint(f"        [填写] 工时数值: {hour_value}")

                                # ==== 优化2：以键盘输入形式填写 ====
                                # 逐个字符输入，模拟人工输入
                                for char in hour_value:
                                    await page.keyboard.type(char)
                                    await asyncio.sleep(0.1)  # 每个字符间隔0.1秒

                                iprint(f"        [OK] 工时数值输入完成: {hour_value}")

                                iprint(f"        [OK] 填写工时: {hour_value}")
                            else:
                                iprint(f"        [跳过] 工时值为空")

                        except Exception as click_error:
                            iprint(f"        [重试] 直接点击失败，尝试JavaScript点击: {click_error}")
                            try:
                                await option_elem.evaluate('el => el.click()')
                                iprint(f"        [OK] JavaScript点击选择产品: '{target_product}'")

                                # 同样需要Tab切换
                                iprint(f"        [Tab] 按Tab键切换到工时输入框")
                                await asyncio.sleep(0.5)
                                await page.keyboard.press('Tab')

                                hour_value = str(row_data.get('hours', ''))
                                if hour_value:
                                    await page.keyboard.type(hour_value)
                                    await asyncio.sleep(0.2)
                                    await page.keyboard.press('Tab')
                                    iprint(f"        [OK] 填写工时: {hour_value}")

                            except Exception as js_error:
                                iprint(f"        [X] JavaScript点击也失败: {js_error}")
                    else:
                        iprint(f"        [X] 未找到匹配的产品选项: '{target_product}'")

                    # 等待下拉列表关闭
                    await asyncio.sleep(1)
                    await close_dropdown(page)
                else:
                    iprint(f"        [X] 未找到 Select 组件")
                    continue

                await asyncio.sleep(0.5)

            iprint(f"\n      [表格] 产品工时表格填写完成")
        else:
            iprint(f"      [跳过] 没有产品工时数据")

        # 4. 填写备注
        if remark and remark.strip():
            iprint(f"      [备注] 填写备注")

            # 查找备注标签和输入框
            remark_label = right_panel.locator('text=备注').first
            if await remark_label.count() == 0:
                remark_label = right_panel.locator('text=/备注[：:]/').first

            if await remark_label.count() > 0:
                iprint(f"      [OK] 找到'备注'标签")

                # 查找备注输入框
                remark_container = remark_label.locator('xpath=ancestor::div[1]').first
                if await remark_container.count() == 0:
                    remark_container = remark_label.locator('xpath=..').first

                remark_input = remark_container.locator('textarea, input[type="text"]').first

                if await remark_input.count() == 0:
                    remark_input = remark_label.locator('xpath=following::textarea[1]').first

                if await remark_input.count() > 0:
                    await close_dropdown(page)
                    await remark_input.click()
                    await remark_input.clear()
                    await remark_input.fill(remark)
                    iprint(f"      [OK] 填写备注: {remark[:50]}...")
                else:
                    iprint(f"      [X] 未找到备注输入框")
            else:
                iprint(f"      [跳过] 未找到备注标签")
        else:
            iprint(f"      [跳过] 没有备注数据")

        iprint(f"\n      [完成] 项目类工时填写完毕")
        return True

    except Exception as e:
        iprint(f"      [X] 填写项目类工时失败: {e}")
        return False


# ==================== 新增项目并填写一周数据 ====================

async def add_project_and_fill_week(page, project_data: Dict[str, Any], extracted_data: Optional[List[Dict[str, Any]]]) -> bool:
    """
    核心流程：
    1. 检查项目是否已存在，如存在则跳过
    2. 点击"新增项目"按钮，输入workcode创建新行
    3. 在新行中，从左到右依次点击每一天的单元格（周一至周日）
    4. 每天根据项目类型填写数据
    """
    work_code = project_data["work_code"]
    project_name = project_data["project_name"]
    work_type = project_data["work_type"]

    iprint(f"\n{'='*60}")
    iprint(f"[项目] 处理 {work_code} - {project_name} (类型: {work_type})")
    iprint(f"{'='*60}")

    # 打印项目完整数据
    if work_type == "project":
        iprint(f"  [数据] 产品工时表格: {project_data.get('product_hours_table', [])}")
        iprint(f"  [数据] 备注: {project_data.get('remark')}")
    else:
        iprint(f"  [数据] 备注数据: {len(project_data.get('parsed_remarks', []))} 条")

    # 1. 检查项目是否已存在
    exists, existing_row = await check_project_exists(page, work_code, project_name)
    if exists:
        iprint(f"  [跳过] 项目已存在，无需重复填报")
        return True

    # 2. 调用新增项目函数
    if not await add_project_and_input_code(page, work_code, project_name):
        iprint(f"  [X] 新增项目失败")
        return False

    # 3. 获取新行的索引
    try:
        rows = await page.locator('tbody tr').all()
        project_index = len(rows) - 1
        iprint(f"  [信息] 新项目行索引: {project_index + 1}")
    except Exception as e:
        iprint(f"  [X] 获取行索引失败: {e}")
        project_index = -1

    # 4. 循环填写一周的每一天
    days_filled = 0
    for day_index, day_label in enumerate(WEEK_DAYS):
        iprint(f"\n  [天 {day_index+1}/7] 处理 {day_label}")

        # 点击当天的单元格
        if not await click_day_cell(page, project_index, day_index):
            iprint(f"    [X] 无法点击 {day_label} 的单元格，跳过")
            continue

        # 在点击单元格之前添加检测
        # 检测1: 检查表头是否有黄色"休"文字
        if await check_weekday_has_holiday(page, day_index):
            iprint(f"    [跳过] {day_label} 表头有'休'标记，跳过")
            continue

        # 检测2: 检查底部汇总行是否有"8H"
        if await check_bottom_row_has_8h(page, day_index):
            iprint(f"    [跳过] {day_label} 底部已有8H汇总，跳过")
            continue

        # 根据项目类型获取当天数据
        if work_type == "management":
            day_data = get_remarks_for_day(project_data, day_index, extracted_data)
            iprint(f"    [准备填写] 管理类工时，当天有 {len(day_data) if isinstance(day_data, list) else 1} 条备注")

            if not await fill_management_day(page, day_data if isinstance(day_data, list) else []):
                iprint(f"    [X] 填写 {day_label} 数据失败")
                continue
        else:
            day_data = get_remarks_for_day(project_data, day_index, extracted_data)
            iprint(f"    [准备填写] 项目类工时")
            if isinstance(day_data, dict):
                iprint(f"      产品表格: {day_data.get('product_hours_table', [])}")
                iprint(f"      备注: {day_data.get('remark', '')}")
            else:
                iprint(f"      [警告] 获取到的数据类型不正确")
                continue

            if not await fill_project_day(page, day_data):
                iprint(f"    [X] 填写 {day_label} 数据失败")
                continue

        days_filled += 1

        # 点击保存
        if AUTO_SUBMIT and not DRY_RUN:
            if await click_save_button(page):
                iprint(f"    [OK] {day_label} 数据保存成功")
            else:
                iprint(f"    [警告] {day_label} 数据可能未保存")

        await asyncio.sleep(2)
        iprint(f"    [OK] {day_label} 填写完成")

    iprint(f"\n[项目完成] {work_code} - {project_name}: 填写 {days_filled}/7 天")

    return days_filled > 0


# ==================== 处理指定周 ====================

async def process_week(page, week_label: str, selected_projects: List[Dict[str, Any]], extracted_data: Optional[List[Dict[str, Any]]]) -> bool:
    """
    处理指定周的所有项目
    """
    iprint(f"\n{'#'*60}")
    iprint(f"[周] 开始处理周: {week_label}")
    iprint(f"{'#'*60}")

    # 切换到指定周
    if not await switch_to_week(page, week_label):
        iprint(f"  [X] 无法切换到周 {week_label}")
        return False

    # 等待页面加载
    await scroll_page(page)
    await asyncio.sleep(2)

    week_success_count = 0
    week_skip_count = 0

    # 处理每个项目
    for i, project in enumerate(selected_projects):
        iprint(f"\n[进度] 周 {week_label} - 项目 {i+1}/{len(selected_projects)}")

        success = await add_project_and_fill_week(page, project, extracted_data)
        if success:
            week_success_count += 1
        else:
            week_skip_count += 1

        await asyncio.sleep(3)

    iprint(f"\n[周完成] {week_label} 统计:")
    iprint(f"  - 成功/跳过: {week_success_count + week_skip_count}/{len(selected_projects)}")
    iprint(f"  - 实际新增: {week_success_count}")
    iprint(f"  - 已存在跳过: {week_skip_count}")

    # ===== 智能提交工时 =====
    if week_success_count > 0 and AUTO_SUBMIT and not DRY_RUN:
        iprint(f"\n{'='*60}")
        iprint(f"[提交] 开始提交周 {week_label} 的已勾选工时")
        iprint(f"{'='*60}")

        # 1. 勾选每一天的列头
        days_checked = 0
        checked_days = []
        for day_index, day_label in enumerate(WEEK_DAYS):
            iprint(f"\n  [天 {day_index+1}/7] 勾选 {day_label}")

            if await check_weekday_header(page, day_index):
                days_checked += 1
                checked_days.append(day_index)

            await asyncio.sleep(1)  # 避免操作过快

        iprint(f"\n  [勾选完成] 成功勾选 {days_checked}/7 天")

        if days_checked > 0:
            # 2. 使用智能提交（只提交满足8小时的天数）
            if await smart_submit_hours(page, checked_days):
                iprint(f"\n  [提交成功] 周 {week_label} 工时已提交")
            else:
                iprint(f"\n  [提交失败] 周 {week_label} 工时提交失败，请手动处理")
        else:
            iprint(f"\n  [跳过提交] 没有成功勾选任何天")

    return True


# ==================== 勾选当天列头 ====================

async def check_weekday_header(page, day_index: int) -> bool:
    """
    勾选指定天所在列的列头复选框

    Args:
        page: Playwright页面对象
        day_index: 天在周中的索引（0=周一，6=周日）

    Returns:
        bool: 勾选是否成功
    """
    try:
        # 列索引：第1列是项目名称，第2-8列是周一至周日
        col_index = day_index + 2

        # 定位表头行的复选框
        header_checkbox = page.locator(
            f'thead tr:first-child th:nth-child({col_index}) input[type="checkbox"]'
        ).first

        if await header_checkbox.count() == 0:
            # 尝试查找其他类型的勾选元素
            header_checkbox = page.locator(
                f'thead tr:first-child th:nth-child({col_index}) .ant-checkbox-input, '
                f'thead tr:first-child th:nth-child({col_index}) [role="checkbox"]'
            ).first

        if await header_checkbox.count() == 0:
            iprint(f"    [列头勾选] 未找到第{day_index+1}天列头的复选框")
            return False

        # 检查是否已经勾选
        is_checked = await header_checkbox.is_checked() if hasattr(header_checkbox, 'is_checked') else False

        if is_checked:
            iprint(f"    [列头勾选] 第{day_index+1}天列头已勾选，跳过")
            return True

        # 点击勾选
        await header_checkbox.scroll_into_view_if_needed()
        await asyncio.sleep(0.5)
        await header_checkbox.click()
        iprint(f"    [列头勾选] 成功勾选第{day_index+1}天列头 ({WEEK_DAYS[day_index]})")
        await asyncio.sleep(1)
        return True

    except Exception as e:
        iprint(f"    [列头勾选] 勾选第{day_index+1}天列头失败: {e}")
        return False


# ==================== 主流程 ====================

async def main():
    """主函数"""
    iprint("="*60)
    iprint("百度工时填报自动脚本 - 增强版")
    iprint("  - 依赖自动检查与安装")
    iprint("  - Chrome自动检测")
    iprint("  - 智能提交（只提交工时满8小时的天数）")
    iprint("="*60)

    # 依赖检查已在脚本启动时自动完成（setup_environment）

    # 1. 检查网络
    if not check_network():
        resp = input("\n网络检查失败，是否继续? (y/N): ")
        if resp.lower() != 'y':
            return

    # 2. 初始化浏览器管理器
    browser_manager = BrowserManager()

    # 3. 尝试连接到现有浏览器或启动新浏览器
    browser_connected = False
    if browser_manager.load_state():
        browser_connected = await browser_manager.connect_to_existing_browser()

    if not browser_connected:
        iprint("\n[浏览器] 启动新浏览器...")
        if not await browser_manager.launch_new_browser():
            iprint("[X] 浏览器启动失败")
            return

    await browser_manager.ensure_page()
    page = browser_manager.page

    # 4. 导航到目标页面
    current_url = page.url
    if BASE_URL not in current_url:
        iprint(f"\n[导航] 当前URL: {current_url}，导航到目标页面...")
        await page.goto(BASE_URL, wait_until='domcontentloaded', timeout=30000)

    await analyze_page(page, "当前页面")

    # 5. 检查登录状态
    password_input = page.locator('input[type="password"]').first
    if await password_input.is_visible(timeout=5000):
        iprint("[!] 检测到密码输入框，请手动登录")
        input("登录完成后按 Enter 继续...")

    iprint("[OK] 登录验证通过")

    # 6. 显示配置信息并确认是否提交
    iprint("\n" + "="*60)
    iprint("工时填报脚本已准备就绪")
    iprint("="*60)

    # 显示当前配置
    iprint("\n[当前配置]")
    iprint(f"  预览模式 (DRY_RUN): {'是' if DRY_RUN else '否'}")
    iprint(f"  自动提交 (AUTO_SUBMIT): {'是' if AUTO_SUBMIT else '否'}")
    iprint(f"  调试模式 (DEBUG): {'是' if DEBUG else '否'}")

    # 显示智能提交说明
    iprint("\n[智能提交说明]")
    iprint("  - 自动检测每天工时是否满8小时")
    iprint("  - 只提交满足8小时要求的天数")
    iprint("  - 不足8小时的天数将跳过并给出提示")

    # 确认是否继续
    iprint("\n" + "-"*60)
    confirm = input("是否确认开始填报工时? (Y/N): ").strip().upper()

    if confirm != 'Y':
        iprint("\n[取消] 用户取消操作，脚本退出")
        await browser_manager.close(keep_browser=True)
        return

    iprint("\n[确认] 开始执行工时填报...")
    iprint("="*60)

    # 7. 工时读取和选择流程
    today = date.today()
    current_month = today.strftime("%Y-%m")
    last_month = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")

    year, month = map(int, current_month.split('-'))
    weeks_in_month = get_all_weeks_of_month(year, month)

    iprint(f"当前月份: {current_month}")
    iprint(f"参考月份: {last_month}")
    iprint(f"当月共有 {len(weeks_in_month)} 周: {weeks_in_month}")

    iprint("\n" + "="*60)
    iprint("调试选项：")
    iprint("="*60)
    iprint("1. 重新读取历史数据（可选择最近三个月中的具体周）")
    iprint("2. 使用已保存的数据文件 (extracted_work_hours.json)")

    data_choice = input("\n请选择 [1/2] (默认 1): ").strip()

    extracted_data = None

    if data_choice == '2':
        extracted_data = load_extracted_data()
        if not extracted_data:
            iprint("[警告] 未找到有效的数据文件，将重新读取历史数据")
            data_choice = '1'

    if data_choice != '2':
        # 切换到上月（作为初始月份，实际会遍历多个月份）
        if not await switch_to_month(page, last_month):
            iprint("[X] 无法切换到上月，请检查月份选择器")
            await browser_manager.close(keep_browser=True)
            return

        await scroll_page(page)

        # 交互式选择要读取的周（最近三个月）
        selected_weeks = select_weeks_to_read()

        if not selected_weeks:
            iprint("[X] 没有选择任何周，退出")
            await browser_manager.close(keep_browser=True)
            return

        # 提取选中的周数据
        extracted_data = await extract_selected_weeks_data(page, selected_weeks)

        if not extracted_data:
            iprint("[X] 未能提取到任何周数据，退出")
            await browser_manager.close(keep_browser=True)
            return

    # 选择要填报的项目
    selected_projects = select_projects_to_fill(extracted_data)

    if not selected_projects:
        iprint("[X] 没有选择任何项目，退出")
        await browser_manager.close(keep_browser=True)
        return

    # 交互式选择要填报的周（支持当月和上个月）
    selected_weeks = await select_weeks_to_fill(timeout=15)

    iprint(f"\n[填报计划] 将处理以下周: {[w[0] for w in selected_weeks]}")

    # 在开始填报之前，先切换到第一个要填报的周的月份
    if selected_weeks:
        first_week_label, first_year, first_month = selected_weeks[0]
        target_month = f"{first_year}-{first_month:02d}"
        iprint(f"\n[月份切换] 准备开始填报，切换到第一个周的月份: {target_month}")
        if not await switch_to_month(page, target_month):
            iprint(f"[X] 无法切换到 {target_month}，无法开始填报")
            await browser_manager.close(keep_browser=True)
            return

    # 遍历选中的周
    weeks_processed = 0

    for week_index, (week_label, year, month) in enumerate(selected_weeks):
        iprint(f"\n{'#'*60}")
        iprint(f"[周进度] 第 {week_index+1}/{len(selected_weeks)} 周: {week_label}")
        iprint(f"{'#'*60}")

        # 确保在正确的月份（如果跨月了才切换）
        target_month = f"{year}-{month:02d}"
        if week_index > 0 and target_month != current_month:
            iprint(f"[月份切换] 跨月切换到 {target_month}")
            if not await switch_to_month(page, target_month):
                iprint(f"[X] 无法切换到 {target_month}，跳过此周")
                continue

        # 处理当前周
        success = await process_week(page, week_label, selected_projects, extracted_data)

        if success:
            weeks_processed += 1

        if week_index < len(selected_weeks) - 1:
            iprint(f"\n[切换] 准备切换到下一周...")
            await asyncio.sleep(5)

    iprint("\n" + "="*60)
    iprint("所有操作完成！")
    iprint("="*60)
    iprint(f"处理周数: {weeks_processed}/{len(selected_weeks)}")

    iprint("\n浏览器状态已保存，下次运行脚本将自动复用当前浏览器")
    iprint(f"浏览器调试端口: {browser_manager.cdp_port}")
    iprint(f"浏览器进程PID: {browser_manager.browser_pid}")
    iprint("\n" + "="*60)

    # 8. 关闭浏览器连接（保留浏览器进程）
    await browser_manager.close(keep_browser=True)

    iprint("\n" + "="*60)
    iprint("脚本执行完成！")
    iprint("="*60)


if __name__ == "__main__":
    asyncio.run(main())
