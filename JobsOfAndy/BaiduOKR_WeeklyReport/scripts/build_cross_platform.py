#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
周报自动化工具 - 跨平台打包脚本
支持: Windows, macOS, Linux
"""

import os
import sys
import shutil
import subprocess
import json
import platform
import zipfile
import tarfile
from pathlib import Path

# ==================== 配置 ====================
PROJECT_NAME = "周报自动化工具"
VERSION = "1.0.0"
PYTHON_VERSION = "3.12.4"

# 路径配置
BASE_DIR = Path(__file__).parent.parent.absolute()
SCRIPTS_DIR = BASE_DIR / "scripts"
CONFIG_DIR = BASE_DIR / "config"
PYTHON_DIR = BASE_DIR / "python"  # 嵌入式Python目录
BUILD_DIR = BASE_DIR / "build"
DIST_DIR = BASE_DIR / "dist"
RELEASE_DIR = BASE_DIR / "release"

# 通用模块目录
TOKENLESS_SCRIPTS_DIR = BASE_DIR.parent / "TokenLess" / "scripts"
LIBS_DIR = BASE_DIR.parent / "libs"

# 平台检测
CURRENT_PLATFORM = platform.system().lower()  # windows, darwin, linux
IS_WINDOWS = CURRENT_PLATFORM == "windows"
IS_MACOS = CURRENT_PLATFORM == "darwin"
IS_LINUX = CURRENT_PLATFORM == "linux"

# 需要保护的核心脚本（本项目特有）
CORE_SCRIPTS = [
    "weeklyreport_auto.py",
    "fetch_okr_final.py",
    "submit_okr_ds_final.py",
]

# 项目特有的配置加载器
PROJECT_SCRIPTS = [
    "config_loader.py",
]

# 需要从TokenLess目录复制的通用模块
TOKENLESS_MODULES = [
    "llmchat_final.py",
    "llmapi_v10.py",
]

# 需要从libs目录复制的通用库
LIBS_MODULES = [
    "browser_automation.py",
]

# 所有需要的脚本
ALL_NEEDED_SCRIPTS = CORE_SCRIPTS + PROJECT_SCRIPTS + TOKENLESS_MODULES + LIBS_MODULES

# Python可执行文件名（跨平台）
PYTHON_EXE = "python.exe" if IS_WINDOWS else "python3"

# ==================== 工具函数 ====================
def print_header(text):
    """打印分隔线标题"""
    print("\n" + "=" * 60)
    print(f" {text}")
    print("=" * 60)

def run_command(cmd, check=True):
    """运行命令并实时显示输出"""
    print(f"执行: {' '.join(str(c) for c in cmd)}")
    result = subprocess.run(cmd, capture_output=False, text=True)
    if check and result.returncode != 0:
        print(f"错误: 命令返回 {result.returncode}")
        return False
    return True

def get_python_exe():
    """获取Python可执行文件路径"""
    if IS_WINDOWS:
        return PYTHON_DIR / "python.exe"
    else:
        # macOS/Linux: 使用系统Python或虚拟环境
        return Path(sys.executable)

def get_pyarmor_exe():
    """查找PyArmor可执行文件（跨平台）"""
    # 方法1: 当前Python环境的Scripts/bin目录
    python_dir = Path(sys.executable).parent
    if IS_WINDOWS:
        pyarmor_exe = python_dir / "Scripts" / "pyarmor.exe"
    else:
        pyarmor_exe = python_dir / "pyarmor"
    
    if pyarmor_exe.exists():
        return str(pyarmor_exe)
    
    # 方法2: 直接在PATH中查找
    return "pyarmor"

def ensure_pyarmor():
    """确保PyArmor已安装"""
    print("检查PyArmor...")
    
    pyarmor_exe = get_pyarmor_exe()
    
    result = subprocess.run(
        [pyarmor_exe, "--version"],
        capture_output=True, text=True
    )
    
    if result.returncode == 0:
        print(f"✅ 检测到PyArmor: {result.stdout.strip()}")
        return pyarmor_exe
    
    # 未安装，自动安装
    print("PyArmor未安装，正在自动安装...")
    install_result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "pyarmor"],
        capture_output=True, text=True
    )
    
    if install_result.returncode == 0:
        print("✅ PyArmor安装成功")
        return get_pyarmor_exe()
    else:
        print(f"❌ PyArmor安装失败: {install_result.stderr}")
        return None

# ==================== 跨平台支持 ====================
def check_embedded_python():
    """检查嵌入式Python（仅Windows需要）"""
    if not IS_WINDOWS:
        print("✅ 使用系统Python环境")
        return True
    
    python_exe = PYTHON_DIR / "python.exe"
    if not python_exe.exists():
        print(f"❌ 未找到嵌入式Python: {python_exe}")
        print("\n请先下载嵌入式Python:")
        print(f"1. 访问: https://www.python.org/downloads/windows/")
        print(f"2. 下载: Windows embeddable package (64-bit)")
        print(f"3. 解压到: {PYTHON_DIR}")
        return False
    
    print(f"✅ 找到嵌入式Python: {python_exe}")
    return True

def create_portable_structure():
    """创建便携版目录结构"""
    print_header("创建便携版目录结构")
    
    # 平台特定的目录名
    platform_suffix = f"_{CURRENT_PLATFORM}"
    target_dir = BUILD_DIR / f"{PROJECT_NAME}{platform_suffix}"
    
    if target_dir.exists():
        try:
            shutil.rmtree(target_dir)
        except PermissionError:
            import time
            backup_name = target_dir.parent / f"{PROJECT_NAME}{platform_suffix}_backup_{int(time.time())}"
            print(f"⚠️ 目录被占用，重命名为: {backup_name.name}")
            target_dir.rename(backup_name)
    
    # 创建必要的子目录
    subdirs = [
        "python",
        "scripts",
        "config",
        "config/history",
        "config/prompts",
        "chrome_data",
        "output",
        "scripts/WeeklyReport",
        "scripts/llmRsp"
    ]
    
    for subdir in subdirs:
        (target_dir / subdir).mkdir(parents=True, exist_ok=True)
        print(f"创建: {subdir}")
    
    return target_dir

def copy_python_runtime(target_dir):
    """复制Python运行时（跨平台）"""
    print("复制Python运行时...")
    
    if IS_WINDOWS:
        # Windows: 复制嵌入式Python
        python_target = target_dir / "python"
        if PYTHON_DIR.exists():
            shutil.copytree(PYTHON_DIR, python_target, dirs_exist_ok=True)
            print("✅ 已复制嵌入式Python")
        else:
            print("⚠️ 未找到嵌入式Python，将使用系统Python")
    else:
        # macOS/Linux: 创建虚拟环境或复制当前环境
        print("创建虚拟环境...")
        venv_dir = target_dir / "venv"
        result = subprocess.run(
            [sys.executable, "-m", "venv", str(venv_dir)],
            capture_output=True
        )
        if result.returncode == 0:
            print(f"✅ 已创建虚拟环境: {venv_dir}")
        else:
            print("⚠️ 虚拟环境创建失败，将依赖系统Python")

def install_dependencies(target_dir):
    """安装依赖包"""
    print_header("安装依赖包")
    
    if IS_WINDOWS:
        python_exe = target_dir / "python" / "python.exe"
        pip_target = target_dir / "python" / "Lib" / "site-packages"
        pip_target.mkdir(parents=True, exist_ok=True)
    else:
        python_exe = target_dir / "venv" / "bin" / "python"
        if not python_exe.exists():
            python_exe = Path(sys.executable)
        pip_target = None
    
    # 完整依赖列表
    packages = [
        "playwright",
        "requests",
        "pyperclip",
        "openai",
        "httpx",
        "anyio",
        "sniffio",
        "h11",
        "certifi",
        "charset-normalizer",
        "idna",
        "urllib3",
        "greenlet",
        "pyee",
        "websockets",
        "tenacity",
    ]
    
    for package in packages:
        print(f"  安装: {package}")
        cmd = [str(python_exe), "-m", "pip", "install", package, "--quiet"]
        if pip_target:
            cmd.extend(["--target", str(pip_target)])
        subprocess.run(cmd, capture_output=True)
    
    # 安装Playwright浏览器驱动
    print("安装Playwright浏览器驱动...")
    subprocess.run([str(python_exe), "-m", "playwright", "install", "chromium"])
    
    print("✅ 依赖安装完成")

def copy_tokenless_modules(target_dir):
    """从TokenLess目录复制通用模块"""
    if not TOKENLESS_SCRIPTS_DIR.exists():
        print(f"⚠️ TokenLess目录不存在: {TOKENLESS_SCRIPTS_DIR}")
        return
    
    scripts_target = target_dir / "scripts"
    for module in TOKENLESS_MODULES:
        src = TOKENLESS_SCRIPTS_DIR / module
        if src.exists():
            shutil.copy2(src, scripts_target / module)
            print(f"复制(TokenLess): {module}")
        else:
            print(f"⚠️ TokenLess中不存在: {module}")

def copy_libs_modules(target_dir):
    """从libs目录复制通用库"""
    if not LIBS_DIR.exists():
        print(f"⚠️ libs目录不存在: {LIBS_DIR}")
        return
    
    scripts_target = target_dir / "scripts"
    for module in LIBS_MODULES:
        src = LIBS_DIR / module
        if src.exists():
            shutil.copy2(src, scripts_target / module)
            print(f"复制(libs): {module}")
        else:
            print(f"⚠️ libs中不存在: {module}")

def obfuscate_and_copy_scripts(target_dir):
    """混淆并复制脚本"""
    print("处理脚本文件...")
    
    scripts_target = target_dir / "scripts"
    obfuscated_dir = BUILD_DIR / "obfuscated"
    
    if obfuscated_dir.exists():
        shutil.rmtree(obfuscated_dir)
    obfuscated_dir.mkdir(parents=True, exist_ok=True)
    
    # 清除环境变量避免PyArmor冲突
    saved_env = {}
    for key in ['PYTHONHOME', 'PYTHONPATH']:
        if key in os.environ:
            saved_env[key] = os.environ.pop(key)
    
    try:
        pyarmor_exe = ensure_pyarmor()
        
        if pyarmor_exe:
            success_count = 0
            for script in CORE_SCRIPTS:
                src_file = SCRIPTS_DIR / script
                if not src_file.exists():
                    print(f"⚠️ 跳过不存在的脚本: {script}")
                    continue
                
                script_output = obfuscated_dir / script.replace('.py', '')
                script_output.mkdir(parents=True, exist_ok=True)
                
                cmd = [
                    pyarmor_exe, "gen",
                    "--output", str(script_output),
                    "--enable-rft",
                    "--enable-bcc",
                    "--enable-jit",
                    str(src_file)
                ]
                
                print(f"加密: {script}...")
                result = subprocess.run(cmd, capture_output=True, text=True)
                
                if result.returncode == 0:
                    encrypted_files = list(script_output.glob("*.py"))
                    for ef in encrypted_files:
                        if ef.name == script:
                            shutil.copy2(ef, scripts_target / script)
                            print(f"  ✅ 已加密: {script}")
                            success_count += 1
                            break
                else:
                    print(f"  ❌ 加密失败，使用原文件")
                    shutil.copy2(src_file, scripts_target / script)
            
            print(f"\n加密完成: {success_count}/{len(CORE_SCRIPTS)} 个脚本")
        else:
            # 无PyArmor，直接复制
            for script in CORE_SCRIPTS:
                src = SCRIPTS_DIR / script
                if src.exists():
                    shutil.copy2(src, scripts_target / script)
                    print(f"复制: {script}")
        
        # 复制项目特有脚本
        for script in PROJECT_SCRIPTS:
            src = SCRIPTS_DIR / script
            if src.exists():
                shutil.copy2(src, scripts_target / script)
                print(f"复制(项目): {script}")
        
        # 复制通用模块
        copy_tokenless_modules(target_dir)
        copy_libs_modules(target_dir)
        
    finally:
        for key, value in saved_env.items():
            os.environ[key] = value

def copy_config_files(target_dir):
    """复制配置文件"""
    print("复制配置文件...")
    
    config_target = target_dir / "config"
    
    if CONFIG_DIR.exists():
        for item in CONFIG_DIR.glob("*"):
            if item.is_dir():
                shutil.copytree(item, config_target / item.name, dirs_exist_ok=True)
            else:
                shutil.copy2(item, config_target / item.name)
        print("✅ 已复制配置文件")

def create_launcher_scripts(target_dir):
    """创建启动脚本（跨平台）"""
    print("创建启动脚本...")
    
    # 复制main.py
    main_py = BASE_DIR / "main.py"
    if main_py.exists():
        shutil.copy2(main_py, target_dir / "main.py")
        print("复制: main.py")
    
    if IS_WINDOWS:
        create_windows_launchers(target_dir)
    else:
        create_unix_launchers(target_dir)

def create_windows_launchers(target_dir):
    """创建Windows启动脚本"""
    # 批处理启动器
    bat_content = """@echo off
chcp 65001 >nul
title 周报自动化工具

echo ========================================
echo     周报自动化工具 - 启动器
echo ========================================
echo.

REM 设置嵌入式Python路径
set PYTHONHOME=%~dp0python
set PATH=%~dp0python;%~dp0python\\Scripts;%PATH%

REM 设置Playwright浏览器路径
if exist "%LOCALAPPDATA%\\ms-playwright" (
    set PLAYWRIGHT_BROWSERS_PATH=%LOCALAPPDATA%\\ms-playwright
)

REM 设置UTF-8编码
set PYTHONUTF8=1

echo 正在启动主程序...
start "" "%~dp0python\\python.exe" "%~dp0main.py"

echo 程序已启动，请查看浏览器窗口
exit
"""
    
    with open(target_dir / "启动周报工具.bat", 'w', encoding='utf-8') as f:
        f.write(bat_content)
    print("创建: 启动周报工具.bat")
    
    # 调试启动脚本
    debug_bat = """@echo off
chcp 65001 >nul
title 周报自动化工具 - 调试模式

echo ========================================
echo     周报自动化工具 - 调试模式
echo ========================================
echo.

set PYTHONHOME=%~dp0python
set PATH=%~dp0python;%~dp0python\\Scripts;%PATH%
set PLAYWRIGHT_BROWSERS_PATH=%LOCALAPPDATA%\\ms-playwright
set PYTHONUTF8=1

echo Python路径: %PYTHONHOME%
echo Playwright路径: %PLAYWRIGHT_BROWSERS_PATH%
echo.

"%~dp0python\\python.exe" "%~dp0main.py"

echo.
echo 程序已退出，错误代码: %errorlevel%
pause
"""
    
    with open(target_dir / "debug_start.bat", 'w', encoding='utf-8') as f:
        f.write(debug_bat)
    print("创建: debug_start.bat")

def create_unix_launchers(target_dir):
    """创建Unix/macOS启动脚本"""
    # Shell启动器
    sh_content = """#!/bin/bash
# 周报自动化工具启动器

cd "$(dirname "$0")"

echo "========================================"
echo "    周报自动化工具 - 启动器"
echo "========================================"
echo

# 设置环境变量
export PYTHONUTF8=1
export PLAYWRIGHT_BROWSERS_PATH="$HOME/.cache/ms-playwright"

# 检测Python路径
if [ -d "venv" ]; then
    PYTHON="./venv/bin/python"
elif [ -d "python" ]; then
    PYTHON="./python/bin/python3"
else
    PYTHON="python3"
fi

echo "Python: $PYTHON"
echo "正在启动主程序..."

$PYTHON main.py

echo
echo "程序已退出"
"""
    
    launcher_path = target_dir / "start.sh"
    with open(launcher_path, 'w', encoding='utf-8') as f:
        f.write(sh_content)
    
    # 设置可执行权限
    os.chmod(launcher_path, 0o755)
    print("创建: start.sh")
    
    # macOS .app包（可选）
    if IS_MACOS:
        create_macos_app(target_dir)

def create_macos_app(target_dir):
    """创建macOS .app应用包"""
    app_dir = target_dir / f"{PROJECT_NAME}.app"
    contents = app_dir / "Contents"
    macos = contents / "MacOS"
    resources = contents / "Resources"
    
    macos.mkdir(parents=True, exist_ok=True)
    resources.mkdir(parents=True, exist_ok=True)
    
    # 创建可执行脚本
    launcher = macos / PROJECT_NAME
    launcher.write_text(f"""#!/bin/bash
cd "$(dirname "$0")/../../"
./start.sh
""")
    os.chmod(launcher, 0o755)
    
    # 创建Info.plist
    plist = contents / "Info.plist"
    plist.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>{PROJECT_NAME}</string>
    <key>CFBundleDisplayName</key>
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
    
    print(f"创建: {PROJECT_NAME}.app")

def create_readme(target_dir):
    """创建说明文件"""
    platform_name = "Windows" if IS_WINDOWS else ("macOS" if IS_MACOS else "Linux")
    
    readme_content = f"""# {PROJECT_NAME} v{VERSION}

## 系统要求

- {platform_name} 64位
- Python {PYTHON_VERSION}+

## 使用方法

"""
    
    if IS_WINDOWS:
        readme_content += """
### Windows

1. 双击 `启动周报工具.bat` 启动程序
2. 或双击 `debug_start.bat` 查看调试信息
3. 首次运行会打开配置页面，填写员工ID等信息
4. 同意协议后点击"启动程序"

### 注意事项

- 首次运行需要联网下载Playwright浏览器驱动
- 请确保网络畅通，能够访问百度OKR系统
"""
    else:
        readme_content += f"""
### {'macOS' if IS_MACOS else 'Linux'}

1. 打开终端，进入程序目录
2. 运行: `./start.sh`
3. 或直接运行: `python3 main.py`
4. 首次运行会打开配置页面，填写员工ID等信息
5. 同意协议后点击"启动程序"

{'### macOS' if IS_MACOS else ''}

{'也可以双击 `周报自动化工具.app` 启动' if IS_MACOS else ''}

### 注意事项

- 首次运行需要联网下载Playwright浏览器驱动
- 运行: `python3 -m playwright install chromium`
- 请确保网络畅通，能够访问百度OKR系统
"""
    
    readme_path = target_dir / "README.md"
    with open(readme_path, 'w', encoding='utf-8') as f:
        f.write(readme_content)
    print("创建: README.md")

def create_release_package(target_dir):
    """创建发布包"""
    print_header("创建发布包")
    
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    
    platform_name = "Windows" if IS_WINDOWS else ("macOS" if IS_MACOS else "Linux")
    archive_base = f"{PROJECT_NAME}_v{VERSION}_{platform_name}"
    
    if IS_WINDOWS:
        # Windows: ZIP格式
        archive_path = RELEASE_DIR / f"{archive_base}.zip"
        with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk(target_dir):
                for file in files:
                    file_path = Path(root) / file
                    arcname = file_path.relative_to(target_dir.parent)
                    zf.write(file_path, arcname)
    else:
        # macOS/Linux: tar.gz格式
        archive_path = RELEASE_DIR / f"{archive_base}.tar.gz"
        with tarfile.open(archive_path, 'w:gz') as tf:
            tf.add(target_dir, arcname=target_dir.name)
    
    # 计算文件大小
    size_mb = archive_path.stat().st_size / (1024 * 1024)
    
    print(f"✅ 发布包已创建: {archive_path.name}")
    print(f"   大小: {size_mb:.1f} MB")
    print(f"   位置: {archive_path}")
    
    return archive_path

# ==================== 主函数 ====================
def main():
    print_header(f"{PROJECT_NAME} v{VERSION} - 跨平台打包")
    print(f"当前平台: {platform.system()} {platform.machine()}")
    
    # 检查Python环境
    if not check_embedded_python():
        return False
    
    # 创建目录结构
    target_dir = create_portable_structure()
    
    # 复制Python运行时
    copy_python_runtime(target_dir)
    
    # 安装依赖
    install_dependencies(target_dir)
    
    # 处理脚本文件
    print_header("处理脚本文件")
    obfuscate_and_copy_scripts(target_dir)
    
    # 复制配置文件
    copy_config_files(target_dir)
    
    # 创建启动脚本
    print_header("创建启动脚本")
    create_launcher_scripts(target_dir)
    
    # 创建说明文件
    create_readme(target_dir)
    
    # 创建发布包
    archive_path = create_release_package(target_dir)
    
    # 完成
    print_header("打包完成")
    print(f"✅ 输出目录: {target_dir}")
    print(f"✅ 发布包: {archive_path}")
    
    if IS_WINDOWS:
        print("\n使用方法:")
        print("  双击 '启动周报工具.bat' 即可运行")
    else:
        print("\n使用方法:")
        print("  ./start.sh")
    
    return True

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
