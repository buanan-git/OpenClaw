#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
周报自动化工具 - 跨平台打包脚本（自检版）
功能：
1. 自动检查运行环境
2. 自动下载缺失的依赖
3. 支持Windows/macOS/Linux
最小依赖：仅需Python 3.8+
"""

import os
import sys
import shutil
import subprocess
import json
import platform
import zipfile
import tarfile
import urllib.request
import urllib.error
from pathlib import Path
from typing import Optional, List, Tuple

# ==================== 配置 ====================
PROJECT_NAME = "周报自动化工具"
VERSION = "1.0.0"
PYTHON_MIN_VERSION = (3, 8)

# 路径配置
BASE_DIR = Path(__file__).parent.parent.absolute()
SCRIPTS_DIR = BASE_DIR / "scripts"
CONFIG_DIR = BASE_DIR / "config"
PYTHON_DIR = BASE_DIR / "python"  # Windows嵌入式Python
BUILD_DIR = BASE_DIR / "build"
DIST_DIR = BASE_DIR / "dist"
RELEASE_DIR = BASE_DIR / "release"

# 通用模块目录
TOKENLESS_SCRIPTS_DIR = BASE_DIR.parent / "TokenLess" / "scripts"
LIBS_DIR = BASE_DIR.parent / "libs"

# 平台检测
CURRENT_PLATFORM = platform.system().lower()
IS_WINDOWS = CURRENT_PLATFORM == "windows"
IS_MACOS = CURRENT_PLATFORM == "darwin"
IS_LINUX = CURRENT_PLATFORM == "linux"

# 需要的文件
CORE_SCRIPTS = ["weeklyreport_auto.py", "fetch_okr_final.py", "submit_okr_ds_final.py"]
PROJECT_SCRIPTS = ["config_loader.py"]
TOKENLESS_MODULES = ["llmchat_final.py", "llmapi_v10.py"]
LIBS_MODULES = ["browser_automation.py"]

# 必需的Python包
REQUIRED_PACKAGES = [
    "playwright",
    "requests",
    "pyperclip",
    "openai",
    "httpx",
]

# ==================== 颜色输出 ====================
class Colors:
    """终端颜色"""
    RED = '\033[91m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    RESET = '\033[0m'
    BOLD = '\033[1m'

def print_color(text: str, color: str = Colors.RESET):
    """彩色输出"""
    print(f"{color}{text}{Colors.RESET}")

def print_success(text: str):
    print_color(f"✅ {text}", Colors.GREEN)

def print_error(text: str):
    print_color(f"❌ {text}", Colors.RED)

def print_warning(text: str):
    print_color(f"⚠️ {text}", Colors.YELLOW)

def print_info(text: str):
    print_color(f"ℹ️ {text}", Colors.CYAN)

def print_header(text: str):
    print(f"\n{'='*60}")
    print_color(f"  {text}", Colors.BOLD + Colors.BLUE)
    print(f"{'='*60}")

# ==================== 环境检查 ====================
def check_python_version() -> bool:
    """检查Python版本"""
    current = sys.version_info[:2]
    if current < PYTHON_MIN_VERSION:
        print_error(f"Python版本过低: {current[0]}.{current[1]}")
        print_info(f"需要Python {PYTHON_MIN_VERSION[0]}.{PYTHON_MIN_VERSION[1]}+")
        
        # 尝试自动安装
        if try_auto_install_python():
            print_warning("Python已安装，请重新运行此脚本")
        return False
    print_success(f"Python版本: {current[0]}.{current[1]}")
    return True

def print_install_python_guide():
    """打印Python安装指南"""
    print()
    print_color("=" * 60, Colors.YELLOW)
    print_color("  Python 安装指南", Colors.BOLD + Colors.CYAN)
    print_color("=" * 60, Colors.YELLOW)
    
    if IS_WINDOWS:
        print("""
方法1: 官方安装包（推荐）
  1. 访问: https://www.python.org/downloads/windows/
  2. 下载: Python 3.12.x Windows installer (64-bit)
  3. 运行安装程序，勾选 "Add Python to PATH"
  4. 重启终端后运行: python --version

方法2: Microsoft Store
  1. 打开 Microsoft Store
  2. 搜索 "Python 3.12"
  3. 点击安装
  4. 重启终端后运行: python --version

方法3: winget（Windows 10/11）
  > winget install Python.Python.3.12
""")
    elif IS_MACOS:
        print("""
方法1: 官方安装包（推荐）
  1. 访问: https://www.python.org/downloads/macos/
  2. 下载: Python 3.12.x macOS installer
  3. 运行安装程序
  4. 重启终端后运行: python3 --version

方法2: Homebrew（推荐开发者）
  $ brew install python@3.12
  $ python3 --version

方法3: pyenv（管理多版本）
  $ brew install pyenv
  $ pyenv install 3.12
  $ pyenv global 3.12
""")
    else:  # Linux
        print("""
方法1: 系统包管理器

  Ubuntu/Debian:
    $ sudo apt update
    $ sudo apt install python3.12 python3-pip

  CentOS/RHEL/Fedora:
    $ sudo dnf install python3.12 python3-pip
    # 或
    $ sudo yum install python3.12 python3-pip

  Arch Linux:
    $ sudo pacman -S python

方法2: pyenv（管理多版本）
  $ curl https://pyenv.run | bash
  $ pyenv install 3.12
  $ pyenv global 3.12
""")
    
    print_color("=" * 60, Colors.YELLOW)
    print()

def check_python_command() -> bool:
    """检查Python命令是否可用"""
    print_info(f"当前Python路径: {sys.executable}")
    return True

def try_auto_install_python() -> bool:
    """尝试自动安装Python"""
    print_warning("未检测到Python，尝试自动安装...")
    
    if IS_MACOS:
        # 检查Homebrew
        brew_result = subprocess.run(["which", "brew"], capture_output=True)
        if brew_result.returncode == 0:
            print_info("检测到Homebrew，使用brew安装Python...")
            result = subprocess.run(
                ["brew", "install", "python@3.12"],
                capture_output=True, text=True, timeout=600
            )
            if result.returncode == 0:
                print_success("Python安装成功！")
                print_warning("请关闭当前终端，重新打开后运行此脚本")
                return True
            else:
                print_error(f"brew安装失败: {result.stderr[:200]}")
        else:
            print_info("未检测到Homebrew，请先安装Homebrew:")
            print_info('  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"')
        
        print_install_python_guide()
        return False
    
    elif IS_LINUX:
        # 检测包管理器并安装
        # apt
        apt_check = subprocess.run(["which", "apt-get"], capture_output=True)
        if apt_check.returncode == 0:
            print_info("检测到apt，尝试安装Python...")
            subprocess.run(["sudo", "apt-get", "update"], capture_output=True)
            result = subprocess.run(
                ["sudo", "apt-get", "install", "-y", "python3", "python3-pip"],
                capture_output=True, text=True, timeout=600
            )
            if result.returncode == 0:
                print_success("Python安装成功！")
                return True
            print_error(f"apt安装失败: {result.stderr[:200]}")
        
        # dnf
        dnf_check = subprocess.run(["which", "dnf"], capture_output=True)
        if dnf_check.returncode == 0:
            print_info("检测到dnf，尝试安装Python...")
            result = subprocess.run(
                ["sudo", "dnf", "install", "-y", "python3", "python3-pip"],
                capture_output=True, text=True, timeout=600
            )
            if result.returncode == 0:
                print_success("Python安装成功！")
                return True
        
        # pacman
        pacman_check = subprocess.run(["which", "pacman"], capture_output=True)
        if pacman_check.returncode == 0:
            print_info("检测到pacman，尝试安装Python...")
            result = subprocess.run(
                ["sudo", "pacman", "-S", "--noconfirm", "python"],
                capture_output=True, text=True, timeout=600
            )
            if result.returncode == 0:
                print_success("Python安装成功！")
                return True
        
        print_install_python_guide()
        return False
    
    else:  # Windows
        # 检查winget
        winget_result = subprocess.run(["where", "winget"], capture_output=True)
        if winget_result.returncode == 0:
            print_info("检测到winget，尝试安装Python...")
            result = subprocess.run(
                ["winget", "install", "Python.Python.3.12", "--accept-source-agreements", "--accept-package-agreements"],
                capture_output=True, text=True, timeout=600
            )
            if result.returncode == 0:
                print_success("Python安装成功！")
                print_warning("请关闭当前终端，重新打开后运行此脚本")
                return True
        
        # 检查chocolatey
        choco_result = subprocess.run(["where", "choco"], capture_output=True)
        if choco_result.returncode == 0:
            print_info("检测到Chocolatey，尝试安装Python...")
            result = subprocess.run(
                ["choco", "install", "python", "-y"],
                capture_output=True, text=True, timeout=600
            )
            if result.returncode == 0:
                print_success("Python安装成功！")
                print_warning("请关闭当前终端，重新打开后运行此脚本")
                return True
        
        print_install_python_guide()
        return False

def check_pip() -> bool:
    """检查pip是否可用"""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "--version"],
            capture_output=True, text=True, timeout=30
        )
        if result.returncode == 0:
            print_success(f"pip可用: {result.stdout.strip().split()[1]}")
            return True
    except Exception:
        pass
    
    print_warning("pip不可用，尝试安装...")
    return install_pip()

def install_pip() -> bool:
    """安装pip"""
    try:
        # 下载get-pip.py
        get_pip_url = "https://bootstrap.pypa.io/get-pip.py"
        get_pip_path = Path(tempfile.gettempdir()) / "get-pip.py"
        
        print_info("下载pip安装脚本...")
        urllib.request.urlretrieve(get_pip_url, get_pip_path)
        
        # 运行安装
        result = subprocess.run(
            [sys.executable, str(get_pip_path), "--user"],
            capture_output=True, text=True, timeout=120
        )
        
        if result.returncode == 0:
            print_success("pip安装成功")
            return True
        else:
            print_error(f"pip安装失败: {result.stderr}")
            return False
    except Exception as e:
        print_error(f"pip安装异常: {e}")
        return False

def check_package(package_name: str) -> bool:
    """检查Python包是否已安装"""
    try:
        __import__(package_name)
        return True
    except ImportError:
        return False

def install_package(package_name: str) -> bool:
    """安装Python包"""
    print_info(f"安装 {package_name}...")
    
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", package_name, "--quiet", "--user"],
            capture_output=True, text=True, timeout=300
        )
        
        if result.returncode == 0:
            print_success(f"{package_name} 安装成功")
            return True
        else:
            # 尝试不带--user
            result = subprocess.run(
                [sys.executable, "-m", "pip", "install", package_name, "--quiet"],
                capture_output=True, text=True, timeout=300
            )
            if result.returncode == 0:
                print_success(f"{package_name} 安装成功")
                return True
        
        print_error(f"{package_name} 安装失败: {result.stderr[:200]}")
        return False
    except subprocess.TimeoutExpired:
        print_error(f"{package_name} 安装超时")
        return False
    except Exception as e:
        print_error(f"{package_name} 安装异常: {e}")
        return False

def ensure_dependencies() -> bool:
    """确保所有依赖已安装"""
    print_header("检查依赖环境")
    
    missing = []
    for pkg in REQUIRED_PACKAGES:
        # 处理包名与导入名不同的情况
        import_name = pkg.replace("-", "_")
        if pkg == "pyperclip":
            import_name = "pyperclip"
        elif pkg == "openai":
            import_name = "openai"
        
        if check_package(import_name):
            print_success(f"{pkg} 已安装")
        else:
            missing.append(pkg)
    
    if not missing:
        return True
    
    print_warning(f"缺少依赖包: {', '.join(missing)}")
    print_info("开始自动安装缺失的依赖...")
    
    success = True
    for pkg in missing:
        if not install_package(pkg):
            success = False
    
    return success

def check_playwright_browsers() -> bool:
    """检查Playwright浏览器驱动"""
    try:
        # 检查chromium是否已安装
        result = subprocess.run(
            [sys.executable, "-m", "playwright", "install", "--dry-run", "chromium"],
            capture_output=True, text=True, timeout=60
        )
        
        if "already installed" in result.stdout.lower() or result.returncode == 0:
            print_success("Playwright浏览器驱动已安装")
            return True
    except Exception:
        pass
    
    print_warning("Playwright浏览器驱动未安装")
    return install_playwright_browsers()

def install_playwright_browsers() -> bool:
    """安装Playwright浏览器驱动"""
    print_info("安装Playwright浏览器驱动（可能需要几分钟）...")
    
    try:
        result = subprocess.run(
            [sys.executable, "-m", "playwright", "install", "chromium"],
            capture_output=True, text=True, timeout=600
        )
        
        if result.returncode == 0:
            print_success("Playwright浏览器驱动安装成功")
            return True
        else:
            print_warning(f"浏览器驱动安装输出: {result.stderr[:200]}")
            # 不阻止继续，可能已安装
            return True
    except subprocess.TimeoutExpired:
        print_warning("浏览器驱动安装超时，稍后可能需要手动安装")
        return True  # 不阻止继续
    except Exception as e:
        print_warning(f"浏览器驱动安装异常: {e}")
        return True  # 不阻止继续

# ==================== 文件检查 ====================
def check_source_files() -> Tuple[bool, List[str]]:
    """检查源文件是否存在"""
    print_header("检查源文件")
    
    missing = []
    
    # 检查项目脚本
    for script in CORE_SCRIPTS + PROJECT_SCRIPTS:
        path = SCRIPTS_DIR / script
        if path.exists():
            print_success(f"scripts/{script}")
        else:
            print_error(f"scripts/{script} 不存在")
            missing.append(f"scripts/{script}")
    
    # 检查main.py
    main_py = BASE_DIR / "main.py"
    if main_py.exists():
        print_success("main.py")
    else:
        print_error("main.py 不存在")
        missing.append("main.py")
    
    # 检查TokenLess模块
    for module in TOKENLESS_MODULES:
        path = TOKENLESS_SCRIPTS_DIR / module
        if path.exists():
            print_success(f"TokenLess/scripts/{module}")
        else:
            print_error(f"TokenLess/scripts/{module} 不存在")
            missing.append(f"TokenLess/scripts/{module}")
    
    # 检查libs模块
    for module in LIBS_MODULES:
        path = LIBS_DIR / module
        if path.exists():
            print_success(f"libs/{module}")
        else:
            print_error(f"libs/{module} 不存在")
            missing.append(f"libs/{module}")
    
    # 检查config目录
    if CONFIG_DIR.exists():
        print_success("config/ 目录")
    else:
        print_warning("config/ 目录不存在，将创建空目录")
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    
    return len(missing) == 0, missing

# ==================== 打包函数 ====================
def create_build_structure() -> Path:
    """创建打包目录结构"""
    print_header("创建打包目录")
    
    platform_suffix = f"_{CURRENT_PLATFORM}"
    target_dir = BUILD_DIR / f"{PROJECT_NAME}{platform_suffix}"
    
    # 清理旧目录
    if target_dir.exists():
        try:
            shutil.rmtree(target_dir)
        except PermissionError:
            import time
            backup = target_dir.parent / f"{target_dir.name}_bak_{int(time.time())}"
            print_warning(f"目录被占用，备份到: {backup.name}")
            target_dir.rename(backup)
    
    # 创建子目录
    subdirs = [
        "scripts",
        "config/prompts",
        "config/history",
        "chrome_data",
        "output",
    ]
    
    for subdir in subdirs:
        (target_dir / subdir).mkdir(parents=True, exist_ok=True)
    
    print_success(f"目录创建完成: {target_dir}")
    return target_dir

def copy_scripts(target_dir: Path):
    """复制脚本文件"""
    print_header("复制脚本文件")
    
    scripts_target = target_dir / "scripts"
    
    # 复制核心脚本
    for script in CORE_SCRIPTS:
        src = SCRIPTS_DIR / script
        if src.exists():
            shutil.copy2(src, scripts_target / script)
            print_success(f"复制: {script}")
    
    # 复制项目脚本
    for script in PROJECT_SCRIPTS:
        src = SCRIPTS_DIR / script
        if src.exists():
            shutil.copy2(src, scripts_target / script)
            print_success(f"复制: {script}")
    
    # 复制TokenLess模块
    for module in TOKENLESS_MODULES:
        src = TOKENLESS_SCRIPTS_DIR / module
        if src.exists():
            shutil.copy2(src, scripts_target / module)
            print_success(f"复制(TokenLess): {module}")
    
    # 复制libs模块
    for module in LIBS_MODULES:
        src = LIBS_DIR / module
        if src.exists():
            shutil.copy2(src, scripts_target / module)
            print_success(f"复制(libs): {module}")
    
    # 复制main.py
    main_py = BASE_DIR / "main.py"
    if main_py.exists():
        shutil.copy2(main_py, target_dir / "main.py")
        print_success("复制: main.py")

def copy_config(target_dir: Path):
    """复制配置文件"""
    print_header("复制配置文件")
    
    config_target = target_dir / "config"
    
    if CONFIG_DIR.exists():
        for item in CONFIG_DIR.glob("*"):
            if item.is_dir():
                shutil.copytree(item, config_target / item.name, dirs_exist_ok=True)
            else:
                shutil.copy2(item, config_target / item.name)
        print_success("配置文件复制完成")

def create_launcher(target_dir: Path):
    """创建启动脚本"""
    print_header("创建启动脚本")
    
    if IS_WINDOWS:
        create_windows_launcher(target_dir)
    else:
        create_unix_launcher(target_dir)

def create_windows_launcher(target_dir: Path):
    """创建Windows启动脚本"""
    # 主启动脚本
    bat = """@echo off
chcp 65001 >nul
title 周报自动化工具

echo ========================================
echo     周报自动化工具 v""" + VERSION + """
echo ========================================
echo.

REM 设置环境变量
set PYTHONUTF8=1
if exist "%LOCALAPPDATA%\\ms-playwright" set PLAYWRIGHT_BROWSERS_PATH=%LOCALAPPDATA%\\ms-playwright

echo 正在启动...
pythonw "%~dp0main.py"
"""
    
    (target_dir / "启动周报工具.bat").write_text(bat, encoding='utf-8')
    print_success("创建: 启动周报工具.bat")
    
    # 调试脚本
    debug_bat = """@echo off
chcp 65001 >nul
title 周报自动化工具 - 调试模式

echo ========================================
echo     周报自动化工具 - 调试模式
echo ========================================
echo.

set PYTHONUTF8=1
if exist "%LOCALAPPDATA%\\ms-playwright" set PLAYWRIGHT_BROWSERS_PATH=%LOCALAPPDATA%\\ms-playwright

python "%~dp0main.py"

echo.
echo 程序已退出 (代码: %errorlevel%)
pause
"""
    
    (target_dir / "debug_start.bat").write_text(debug_bat, encoding='utf-8')
    print_success("创建: debug_start.bat")

def create_unix_launcher(target_dir: Path):
    """创建Unix启动脚本"""
    sh = """#!/bin/bash
# 周报自动化工具 v""" + VERSION + """

cd "$(dirname "$0")"

export PYTHONUTF8=1
export PLAYWRIGHT_BROWSERS_PATH="$HOME/.cache/ms-playwright"

echo "========================================"
echo "    周报自动化工具 v""" + VERSION + """
echo "========================================"
echo

python3 main.py

echo
echo "程序已退出"
"""
    
    launcher = target_dir / "start.sh"
    launcher.write_text(sh)
    os.chmod(launcher, 0o755)
    print_success("创建: start.sh")
    
    # macOS .app
    if IS_MACOS:
        app_dir = target_dir / f"{PROJECT_NAME}.app"
        contents = app_dir / "Contents"
        macos = contents / "MacOS"
        macos.mkdir(parents=True, exist_ok=True)
        
        app_launcher = macos / PROJECT_NAME
        app_launcher.write_text(f"""#!/bin/bash
cd "$(dirname "$0")/../../"
./start.sh
""")
        os.chmod(app_launcher, 0o755)
        
        plist = contents / "Info.plist"
        plist.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>{PROJECT_NAME}</string>
    <key>CFBundleVersion</key>
    <string>{VERSION}</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleExecutable</key>
    <string>{PROJECT_NAME}</string>
</dict>
</plist>
""")
        print_success(f"创建: {PROJECT_NAME}.app")

def create_readme(target_dir: Path):
    """创建说明文件"""
    platform_name = "Windows" if IS_WINDOWS else ("macOS" if IS_MACOS else "Linux")
    
    readme = f"""# {PROJECT_NAME} v{VERSION}

## 系统要求
- {platform_name} 64位
- Python 3.8+

## 运行方法

"""
    
    if IS_WINDOWS:
        readme += """双击 `启动周报工具.bat` 运行程序。

调试模式: 双击 `debug_start.bat` 查看详细输出。
"""
    else:
        readme += """```bash
./start.sh
```

或直接运行:
```bash
python3 main.py
```
"""
    
    readme += """
## 首次运行

1. 程序会自动打开配置页面
2. 填写员工ID和团队成员ID列表
3. 同意用户协议后点击启动

## 注意事项

- 首次运行需要联网下载Playwright浏览器驱动
- 请确保能够访问百度OKR系统
"""
    
    (target_dir / "README.md").write_text(readme, encoding='utf-8')
    print_success("创建: README.md")

def create_release(target_dir: Path) -> Optional[Path]:
    """创建发布包"""
    print_header("创建发布包")
    
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    
    platform_name = "Windows" if IS_WINDOWS else ("macOS" if IS_MACOS else "Linux")
    
    if IS_WINDOWS:
        archive_name = f"{PROJECT_NAME}_v{VERSION}_{platform_name}.zip"
        archive_path = RELEASE_DIR / archive_name
        
        with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk(target_dir):
                for file in files:
                    file_path = Path(root) / file
                    arcname = file_path.relative_to(target_dir.parent)
                    zf.write(file_path, arcname)
    else:
        archive_name = f"{PROJECT_NAME}_v{VERSION}_{platform_name}.tar.gz"
        archive_path = RELEASE_DIR / archive_name
        
        with tarfile.open(archive_path, 'w:gz') as tf:
            tf.add(target_dir, arcname=target_dir.name)
    
    size_mb = archive_path.stat().st_size / (1024 * 1024)
    
    print_success(f"发布包: {archive_path.name}")
    print_info(f"大小: {size_mb:.2f} MB")
    
    return archive_path

# ==================== 主函数 ====================
def check_environment() -> bool:
    """完整环境检查"""
    print_header("环境检查")
    print_info(f"平台: {platform.system()} {platform.machine()}")
    print_info(f"工作目录: {BASE_DIR}")
    
    # Python命令检测
    if not check_python_command():
        return False
    
    # Python版本
    if not check_python_version():
        return False
    
    # pip
    if not check_pip():
        return False
    
    # 依赖包
    if not ensure_dependencies():
        print_warning("部分依赖安装失败，继续打包...")
    
    # Playwright浏览器
    check_playwright_browsers()
    
    return True

def main():
    import tempfile
    
    print_color(f"\n{'='*60}", Colors.BOLD)
    print_color(f"  {PROJECT_NAME} v{VERSION} - 打包工具", Colors.BOLD + Colors.CYAN)
    print_color(f"{'='*60}\n", Colors.BOLD)
    
    # 1. 环境检查
    if not check_environment():
        print_error("环境检查失败，请先解决上述问题")
        return False
    
    # 2. 源文件检查
    files_ok, missing = check_source_files()
    if not files_ok:
        print_error(f"缺少必要文件:\n  - " + "\n  - ".join(missing))
        print_info("请确保以下目录结构正确:")
        print_info("  - BaiduOKR_WeeklyReport/scripts/")
        print_info("  - BaiduOKR_WeeklyReport/main.py")
        print_info("  - TokenLess/scripts/")
        print_info("  - libs/")
        return False
    
    # 3. 创建打包目录
    target_dir = create_build_structure()
    
    # 4. 复制文件
    copy_scripts(target_dir)
    copy_config(target_dir)
    
    # 5. 创建启动脚本
    create_launcher(target_dir)
    create_readme(target_dir)
    
    # 6. 创建发布包
    archive_path = create_release(target_dir)
    
    # 完成
    print_header("打包完成")
    print_success(f"输出目录: {target_dir}")
    if archive_path:
        print_success(f"发布包: {archive_path}")
    
    print("\n使用方法:")
    if IS_WINDOWS:
        print("  双击 '启动周报工具.bat' 运行程序")
    else:
        print("  ./start.sh")
    
    return True

if __name__ == "__main__":
    import tempfile
    success = main()
    sys.exit(0 if success else 1)
