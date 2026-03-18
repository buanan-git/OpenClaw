#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
周报自动化工具 - 便携版打包脚本
功能：打包包含嵌入式Python的完整应用
"""

import os
import sys
import shutil
import subprocess
import json
import zipfile
from pathlib import Path

# ==================== 配置 ====================
PROJECT_NAME = "周报自动化工具"
VERSION = "1.0.0"
PYTHON_VERSION = "3.12.4"

# 路径配置
BASE_DIR = Path(__file__).parent.parent.absolute()  # 这是项目根目录
SCRIPTS_DIR = BASE_DIR / "scripts"
CONFIG_DIR = BASE_DIR / "config"
PYTHON_DIR = BASE_DIR / "python"  # 嵌入式Python目录
BUILD_DIR = BASE_DIR / "build"
DIST_DIR = BASE_DIR / "dist"
RELEASE_DIR = BASE_DIR / "release"

# 通用模块目录
TOKENLESS_SCRIPTS_DIR = BASE_DIR.parent / "TokenLess" / "scripts"
LIBS_DIR = BASE_DIR.parent / "libs"

# 需要保护的核心脚本（本项目特有，不共享）
CORE_SCRIPTS = [
    "weeklyreport_auto.py",
    "fetch_okr_final.py",
    "submit_okr_ds_final.py",
]

# 项目特有的配置加载器（不是TokenLess的通用版）
PROJECT_SCRIPTS = [
    "config_loader.py",  # BaiduOKR项目特有版本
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

# 所有需要的脚本（用于依赖检查）
ALL_NEEDED_SCRIPTS = CORE_SCRIPTS + PROJECT_SCRIPTS + TOKENLESS_MODULES + LIBS_MODULES

# ==================== 工具函数 ====================
def print_header(text):
    """打印标题"""
    print("\n" + "=" * 60)
    print(f" {text}")
    print("=" * 60)

def run_command(cmd, cwd=None):
    """运行命令"""
    print(f"执行: {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"错误: {result.stderr}")
        return False
    if result.stdout:
        print(result.stdout)
    return True

def check_embedded_python():
    """检查嵌入式Python是否存在"""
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

def install_dependencies_to_embedded():
    """安装依赖到嵌入式Python"""
    print_header("安装依赖到嵌入式Python")
    
    python_exe = PYTHON_DIR / "python.exe"
    
    # 创建site-packages目录
    site_packages = PYTHON_DIR / "Lib" / "site-packages"
    site_packages.mkdir(parents=True, exist_ok=True)
    
    # 修改._pth文件以允许site-packages
    pth_file = next(PYTHON_DIR.glob("python*._pth"), None)
    if pth_file:
        with open(pth_file, 'r') as f:
            content = f.read()
        if 'import site' in content and content.startswith('#import site'):
            content = content.replace('#import site', 'import site')
            with open(pth_file, 'w') as f:
                f.write(content)
            print("✅ 已启用site-packages")
    
    # 下载并安装pip
    print("正在安装pip...")
    get_pip = PYTHON_DIR / "get-pip.py"
    if not get_pip.exists():
        import urllib.request
        urllib.request.urlretrieve("https://bootstrap.pypa.io/get-pip.py", get_pip)
    
    run_command([str(python_exe), str(get_pip), "--no-warn-script-location"])
    
    # 安装依赖
    print("正在安装依赖包...")
    # 完整依赖列表（根据实际需要添加）
    packages = [
        "playwright",
        "requests", 
        "pyperclip",      # 剪贴板操作
        "openai",         # OpenAI API
        "httpx",          # HTTP客户端
        "anyio",          # 异步IO
        "sniffio",        # 异步检测
        "h11",            # HTTP/1.1协议
        "certifi",        # SSL证书
        "charset-normalizer",  # 字符编码
        "idna",           # 国际化域名
        "urllib3",        # URL处理
        "greenlet",       # 协程支持
        "pyee",           # 事件发射器
        "websockets",     # WebSocket
        "tenacity",       # 重试机制
    ]
    for package in packages:
        print(f"  安装: {package}")
        run_command([
            str(python_exe), "-m", "pip", "install", package,
            "--target", str(site_packages),
            "--quiet"
        ])
    
    # 安装Playwright浏览器驱动
    print("正在安装Playwright浏览器驱动...")
    run_command([str(python_exe), "-m", "playwright", "install", "chromium"])
    
    print("✅ 依赖安装完成")

def create_portable_structure():
    """创建便携版目录结构"""
    print_header("创建便携版目录结构")
    
    # 创建目标目录
    target_dir = BUILD_DIR / PROJECT_NAME
    if target_dir.exists():
        # 尝试删除，如果失败则重命名
        try:
            shutil.rmtree(target_dir)
        except PermissionError:
            # 文件被占用，重命名旧目录
            import time
            backup_name = target_dir.parent / f"{PROJECT_NAME}_backup_{int(time.time())}"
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

def copy_embedded_python(target_dir):
    """复制嵌入式Python"""
    print("复制嵌入式Python...")
    
    # 复制整个python目录
    python_target = target_dir / "python"
    shutil.copytree(PYTHON_DIR, python_target, dirs_exist_ok=True)
    print(f"✅ 已复制嵌入式Python ({sum(f.stat().st_size for f in PYTHON_DIR.rglob('*')) / 1024 / 1024:.1f} MB)")

def find_pyarmor_exe():
    """查找pyarmor可执行文件"""
    # 方法1: 在Python Scripts目录中查找
    python_dir = Path(sys.executable).parent
    pyarmor_exe = python_dir / "Scripts" / "pyarmor.exe"
    if pyarmor_exe.exists():
        return str(pyarmor_exe)
    
    # 方法2: 直接在Python目录中查找
    pyarmor_exe = python_dir / "pyarmor.exe"
    if pyarmor_exe.exists():
        return str(pyarmor_exe)
    
    # 方法3: 用户目录中查找 (pip install --user)
    import site
    for site_path in site.getusersitepackages().split(os.pathsep):
        user_scripts = Path(site_path).parent / "Scripts" / "pyarmor.exe"
        if user_scripts.exists():
            return str(user_scripts)
    
    # 方法4: 假设在PATH中
    return "pyarmor"

def ensure_pyarmor():
    """确保PyArmor已安装"""
    print("检查PyArmor...")
    
    # 查找pyarmor可执行文件
    pyarmor_exe = find_pyarmor_exe()
    
    # 检查是否已安装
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
        # 重新查找
        return find_pyarmor_exe()
    else:
        print(f"❌ PyArmor安装失败: {install_result.stderr}")
        return None

def copy_tokenless_modules(target_dir):
    """从TokenLess目录复制通用模块"""
    if not TOKENLESS_SCRIPTS_DIR.exists():
        print(f"⚠️ TokenLess目录不存在: {TOKENLESS_SCRIPTS_DIR}")
        return
    
    scripts_target = target_dir / "scripts"
    copied = []
    
    for module in TOKENLESS_MODULES:
        src = TOKENLESS_SCRIPTS_DIR / module
        if src.exists():
            shutil.copy2(src, scripts_target / module)
            copied.append(module)
            print(f"复制(TokenLess): {module}")
        else:
            print(f"⚠️ TokenLess中不存在: {module}")
    
    return copied

def copy_libs_modules(target_dir):
    """从libs目录复制通用库"""
    if not LIBS_DIR.exists():
        print(f"⚠️ libs目录不存在: {LIBS_DIR}")
        return []
    
    scripts_target = target_dir / "scripts"
    copied = []
    
    for module in LIBS_MODULES:
        src = LIBS_DIR / module
        if src.exists():
            shutil.copy2(src, scripts_target / module)
            copied.append(module)
            print(f"复制(libs): {module}")
        else:
            print(f"⚠️ libs中不存在: {module}")
    
    return copied

def obfuscate_and_copy_scripts(target_dir):
    """混淆并复制脚本"""
    print("处理脚本文件...")
    
    scripts_target = target_dir / "scripts"
    obfuscated_dir = BUILD_DIR / "obfuscated"
    
    # 清理旧的混淆目录
    if obfuscated_dir.exists():
        shutil.rmtree(obfuscated_dir)
    obfuscated_dir.mkdir(parents=True, exist_ok=True)
    
    # 确保PyArmor已安装
    pyarmor_exe = ensure_pyarmor()
    pyarmor_available = pyarmor_exe is not None
    
    # ========== 关键：清除PYTHONHOME环境变量 ==========
    # PyArmor会继承PYTHONHOME导致路径冲突
    saved_env = {}
    for key in ['PYTHONHOME', 'PYTHONPATH']:
        if key in os.environ:
            saved_env[key] = os.environ.pop(key)
    print(f"已清除环境变量: {list(saved_env.keys())}")
    
    try:
        if pyarmor_available:
            try:
                # PyArmor 8+ 使用 pyarmor gen 命令
                # 对每个核心脚本单独加密
                success_count = 0
                for script in CORE_SCRIPTS:
                    src_file = SCRIPTS_DIR / script
                    if not src_file.exists():
                        print(f"⚠️ 跳过不存在的脚本: {script}")
                        continue
                    
                    # 为每个脚本创建输出目录
                    script_output = obfuscated_dir / script.replace('.py', '')
                    script_output.mkdir(parents=True, exist_ok=True)
                    
                    # 使用 pyarmor gen 加密单个脚本
                    cmd = [
                        pyarmor_exe, "gen",
                        "--output", str(script_output),
                        "--enable-rft",  # 相对文件时间
                        "--enable-bcc",  # 字节码编译
                        "--enable-jit",  # JIT保护
                        str(src_file)
                    ]
                    
                    print(f"加密: {script}...")
                    result = subprocess.run(cmd, capture_output=True, text=True)
                    
                    if result.returncode == 0:
                        # 查找加密后的.py文件
                        encrypted_files = list(script_output.glob("*.py"))
                        if encrypted_files:
                            # 复制加密后的脚本
                            for ef in encrypted_files:
                                if ef.name == script:
                                    shutil.copy2(ef, scripts_target / script)
                                    print(f"  ✅ 已加密: {script}")
                                    success_count += 1
                                    break
                        else:
                            # 有些情况下输出文件名可能不同
                            shutil.copy2(src_file, scripts_target / script)
                            print(f"  ⚠️ 加密输出未找到，使用原文件: {script}")
                    else:
                        error_preview = result.stderr[:200] if result.stderr else '未知错误'
                        print(f"  ❌ 加密失败: {error_preview}")
                        # 加密失败，复制原文件
                        shutil.copy2(src_file, scripts_target / script)
                
                # 复制pyarmor运行时文件（如果存在）
                pyarmor_runtime = obfuscated_dir / "pyarmor_runtime_000000"
                if pyarmor_runtime.exists():
                    runtime_target = scripts_target / "pyarmor_runtime_000000"
                    shutil.copytree(pyarmor_runtime, runtime_target, dirs_exist_ok=True)
                    print("✅ 已复制PyArmor运行时")
                
                print(f"\n加密完成: {success_count}/{len(CORE_SCRIPTS)} 个脚本")
                
            except Exception as e:
                print(f"❌ 加密过程出错: {e}")
                print("   将直接复制源代码...")
                pyarmor_available = False
        
        if not pyarmor_available:
            # 未安装PyArmor或加密失败，直接复制
            print("\n直接复制脚本文件（无加密保护）...")
            for script in CORE_SCRIPTS:
                src = SCRIPTS_DIR / script
                if src.exists():
                    shutil.copy2(src, scripts_target / script)
                    print(f"复制: {script}")
        
        # 复制项目特有脚本（不加密）
        print("\n复制项目特有脚本...")
        for script in PROJECT_SCRIPTS:
            src = SCRIPTS_DIR / script
            if src.exists():
                shutil.copy2(src, scripts_target / script)
                print(f"复制(项目): {script}")
        
        # 复制TokenLess通用模块（不加密）
        print("\n复制通用模块(TokenLess)...")
        copy_tokenless_modules(target_dir)
        
        # 复制libs通用库（不加密）
        print("\n复制通用库(libs)...")
        copy_libs_modules(target_dir)
        
    finally:
        # 恢复环境变量
        for key, value in saved_env.items():
            os.environ[key] = value

def copy_config_files(target_dir):
    """复制配置文件"""
    print("复制配置文件...")
    
    config_target = target_dir / "config"
    
    # 复制整个config目录
    if CONFIG_DIR.exists():
        for item in CONFIG_DIR.glob("*"):
            if item.is_dir():
                shutil.copytree(item, config_target / item.name, dirs_exist_ok=True)
            else:
                shutil.copy2(item, config_target / item.name)
        print("✅ 已复制配置文件")

def create_launcher_scripts(target_dir):
    """创建启动脚本"""
    print("创建启动脚本...")
    
    # 复制main.py作为主程序
    main_py = BASE_DIR / "main.py"
    if main_py.exists():
        shutil.copy2(main_py, target_dir / "main.py")
        print("复制: main.py")
    
    # 创建启动批处理文件（带环境变量配置）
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

REM 设置Playwright浏览器路径（使用用户已安装的驱动）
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
    
    # 创建调试启动脚本
    debug_bat = """@echo off
chcp 65001 >nul
title 周报自动化工具 - 调试模式

echo ========================================
echo     周报自动化工具 - 调试模式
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

echo Python路径: %PYTHONHOME%
echo Playwright路径: %PLAYWRIGHT_BROWSERS_PATH%
echo 当前目录: %~dp0
echo.
echo 正在启动主程序...
echo.

"%~dp0python\\python.exe" "%~dp0main.py"

echo.
echo ========================================
echo 程序已退出，错误代码: %errorlevel%
echo ========================================
pause
"""
    
    with open(target_dir / "debug_start.bat", 'w', encoding='utf-8') as f:
        f.write(debug_bat)
    print("创建: debug_start.bat (调试模式)")
    
    # 创建无控制台启动的VBS脚本
    vbs_content = """' 周报自动化工具启动器 (无控制台)
Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
WshShell.Run "cmd /c start 启动周报工具.bat", 0, False
"""
    
    with open(target_dir / "启动周报工具.vbs", 'w', encoding='utf-8') as f:
        f.write(vbs_content)
    print("创建: 启动周报工具.vbs (无控制台)")

def create_readme(target_dir):
    """创建README文件"""
    readme_content = f"""# {PROJECT_NAME} v{VERSION}

## 简介
这是一个团队周报自动化工具，可以自动获取、优化和提交周报。

## 系统要求
- Windows 10/11 64位
- Chrome浏览器（已安装）
- 无需预装Python（已内置）

## 快速开始
1. **首次使用**：
   - 双击 `启动周报工具.bat` 或 `启动周报工具.vbs`
   - 程序会自动打开浏览器配置页面
   - 阅读并同意用户协议
   - 配置你的员工ID和团队信息
   - 点击"启动主程序"

2. **首次登录**：
   - 浏览器会自动打开LLM平台的登录页面
   - 请手动完成登录
   - 登录成功后关闭浏览器窗口
   - 后续使用将自动保持登录状态

3. **日常使用**：
   - 直接双击 `启动周报工具.vbs`（无控制台窗口）
   - 程序会自动运行，无需任何操作
   - 完成后会显示结果

## 配置文件
编辑 `config/config.json` 可以修改：
- `user.my_id`: 你的员工ID
- `user.staff_ids`: 团队所有成员ID列表
- `weekly_report.target_week`: 目标周（0=本周，1=上周，2=上上周）
- `weekly_report.default_platform`: 默认LLM平台（BS/DS/DB/KM）

## 目录说明
- `python/` - 嵌入式Python解释器
- `scripts/` - 核心脚本（已加密保护）
- `config/` - 配置文件
- `chrome_data/` - 浏览器数据
- `output/` - 输出文件

## 技术支持
如有问题请联系: support@openclaw.com

## 版本信息
- 版本: {VERSION}
- Python: {PYTHON_VERSION}
- 更新日期: {subprocess.check_output(["date", "/T"], shell=True, text=True).strip()}
"""
    
    with open(target_dir / "README.txt", 'w', encoding='utf-8') as f:
        f.write(readme_content)
    print("创建: README.txt")

def create_zip_package(target_dir):
    """创建ZIP压缩包"""
    print_header("创建发布包")
    
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    zip_name = RELEASE_DIR / f"{PROJECT_NAME}_v{VERSION}_Portable.zip"
    
    with zipfile.ZipFile(zip_name, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for file in target_dir.rglob("*"):
            if file.is_file():
                arcname = file.relative_to(target_dir.parent)
                zipf.write(file, arcname)
    
    # 计算大小
    size_mb = zip_name.stat().st_size / 1024 / 1024
    print(f"✅ 发布包已创建: {zip_name} ({size_mb:.1f} MB)")
    
    return zip_name

def main():
    """主函数"""
    print_header(f"{PROJECT_NAME} 便携版打包脚本 v{VERSION}")
    
    # 1. 检查嵌入式Python
    if not check_embedded_python():
        return False
    
    # 2. 安装依赖到嵌入式Python
    install_dependencies_to_embedded()
    
    # 3. 创建便携版目录结构
    target_dir = create_portable_structure()
    
    # 4. 复制嵌入式Python
    copy_embedded_python(target_dir)
    
    # 5. 混淆并复制脚本
    obfuscate_and_copy_scripts(target_dir)
    
    # 6. 复制配置文件
    copy_config_files(target_dir)
    
    # 7. 创建启动脚本
    create_launcher_scripts(target_dir)
    
    # 8. 创建README
    create_readme(target_dir)
    
    # 9. 创建ZIP包
    zip_file = create_zip_package(target_dir)
    
    print_header("打包完成")
    print(f"输出目录: {target_dir}")
    print(f"发布包: {zip_file}")
    print(f"\n发布包大小: {zip_file.stat().st_size / 1024 / 1024:.1f} MB")
    print("\n分发说明:")
    print("1. 将ZIP文件解压到用户电脑")
    print("2. 用户双击 '启动周报工具.vbs' 即可运行")
    print("3. 无需安装Python，开箱即用")
    
    return True

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)