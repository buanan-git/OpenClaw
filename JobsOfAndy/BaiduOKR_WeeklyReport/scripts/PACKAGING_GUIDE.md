# 周报自动化工具 - 打包指南

## 概述

本文档介绍如何将周报自动化工具打包成免安装的可执行文件，同时保护源代码不被用户获取。

---

## 打包方案对比

| 方案 | 代码保护强度 | 文件大小 | 启动速度 | 跨平台 | 推荐场景 |
|------|------------|---------|---------|--------|---------|
| PyInstaller + UPX | ⭐⭐ | 中 | 快 | ✅ | 快速原型 |
| PyInstaller + PyArmor | ⭐⭐⭐ | 中 | 快 | ✅ | 内部分发 |
| Nuitka | ⭐⭐⭐⭐⭐ | 大 | 慢 | ✅ | 商业发布 |
| Cython + PyInstaller | ⭐⭐⭐⭐ | 中 | 快 | ✅ | 敏感代码 |

---

## 方案一：PyInstaller + PyArmor（推荐用于内部署）

### 优点
- 打包速度快
- 文件体积适中
- 足够的代码保护

### 缺点
- 理论上可以被逆向（但难度较大）
- 需要安装额外工具

### 步骤

```bash
# 1. 安装依赖
pip install pyinstaller>=6.3.0 pyarmor>=8.3.0

# 2. 运行打包脚本
cd D:\OpenClaw\JobsOfAndy\BaiduOKR_WeeklyReport\scripts
python build_secure.py
```

### 输出
- `release/WeeklyReportTool_v1.0.0/` - 发布目录
- `release/WeeklyReportTool_v1.0.0_Windows.zip` - 发布压缩包

---

## 方案二：Nuitka编译（最强代码保护）

### 优点
- 编译成真正的机器码，几乎无法逆向
- 运行性能更好
- 无Python依赖

### 缺点
- 首次编译时间长（10-30分钟）
- 文件体积较大（100MB+）
- 需要C编译器（MSVC或MinGW）

### 环境准备

```bash
# 1. 安装Nuitka
pip install nuitka

# 2. 安装C编译器（Windows）
# 选项A: 安装Visual Studio Build Tools
# 下载: https://visualstudio.microsoft.com/downloads/
# 选择"Desktop development with C++"

# 选项B: 安装MinGW-w64
# 下载: https://www.mingw-w64.org/
```

### 编译命令

```bash
# Windows平台
python -m nuitka `
    --standalone `
    --onefile `
    --windows-disable-console `
    --windows-icon-from-ico=icon.ico `
    --include-data-dir=config=config `
    --include-data-dir=scripts=scripts `
    --include-package=playwright `
    --include-package=requests `
    main.py
```

### Nuitka打包脚本

详见 `build_nuitka.py` 文件。

---

## 方案三：便携版（嵌入式Python）

### 适用场景
- 需要用户可以修改配置
- 需要保留Python环境用于调试
- 对代码保护要求不高

### 步骤

```bash
# 1. 下载嵌入式Python
# 访问: https://www.python.org/downloads/windows/
# 下载: Windows embeddable package (64-bit)

# 2. 解压到项目目录的python/文件夹

# 3. 运行便携版打包脚本
python build.py
```

---

## 代码保护级别说明

### Level 1: 基础保护（PyInstaller默认）
- `.pyc` 字节码
- UPX压缩
- **保护强度**: 低，可用pyinstxtractor提取

### Level 2: 中等保护（PyInstaller + PyArmor）
- PyArmor加密字节码
- 运行时解密执行
- **保护强度**: 中，需要专业工具才能破解

### Level 3: 高级保护（Nuitka编译）
- 编译成C代码再编译成机器码
- 无Python源码和字节码
- **保护强度**: 高，逆向难度接近原生C++程序

### Level 4: 最高保护（Nuitka + 代码混淆）
- Nuitka编译
- 关键算法使用C扩展
- **保护强度**: 极高，几乎无法逆向

---

## 发布包结构

```
WeeklyReportTool_v1.0.0/
├── WeeklyReportTool.exe   # 主程序（无控制台）
├── config/                 # 配置文件目录
│   ├── config.json        # 主配置文件
│   ├── prompts/           # 提示词目录
│   └── history/           # 历史记录目录
├── chrome_data/           # 浏览器数据（运行时创建）
├── output/                # 输出目录（运行时创建）
├── 调试模式.bat           # 调试用启动脚本
└── README.txt             # 使用说明
```

---

## 用户使用流程

1. **首次启动**
   - 双击 `WeeklyReportTool.exe`
   - 浏览器自动打开配置页面
   - 阅读用户协议和隐私政策
   - 勾选"我同意"后才能继续

2. **配置信息**
   - 填写员工ID和团队信息
   - 选择目标周和LLM平台
   - 保存配置

3. **启动主程序**
   - 点击"启动程序"按钮
   - 程序开始自动执行
   - 首次使用会打开登录页面

4. **日常使用**
   - 直接双击exe即可
   - 无需重复登录

---

## 依赖检测

程序启动时会自动检测：
- ✅ Python环境（内置）
- ✅ Playwright库
- ✅ Chrome浏览器
- ✅ 配置文件

缺失依赖时会提示用户安装或自动处理。

---

## 跨平台支持

### Windows
- 打包为 `.exe` 可执行文件
- 使用PyInstaller或Nuitka
- 输出 `WeeklyReportTool.exe`

### macOS
- 打包为 `.app` 应用包
- 使用PyInstaller或Nuitka
- 需要在Mac上编译

### Linux
- 打包为ELF可执行文件
- 使用PyInstaller或Nuitka
- 需要在Linux上编译

**注意**: 由于平台的限制，需要在目标平台上编译对应的可执行文件。无法在Windows上编译Mac/Linux版本。

---

## 常见问题

### Q1: 打包后体积过大怎么办？
A: 
- 使用UPX压缩（PyInstaller默认开启）
- 排除不必要的模块（如tkinter、matplotlib）
- 考虑使用 `--onefile` 单文件模式

### Q2: 打包后运行报错？
A:
- 检查是否缺少hiddenimports
- 使用 `--debug` 参数查看详细日志
- 确保所有依赖都已正确打包

### Q3: 如何防止代码被逆向？
A:
- 使用Nuitka编译（最强保护）
- 关键算法写成C扩展
- 使用代码混淆工具

### Q4: 如何更新程序？
A:
- 直接替换exe文件
- 配置文件保留在config目录
- 用户数据不会丢失

---

## 技术支持

如有问题请联系：
- 📧 邮箱: support@openclaw.com
- 💬 社区: https://discord.com/invite/clawd
