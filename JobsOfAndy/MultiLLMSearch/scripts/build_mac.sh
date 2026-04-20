#!/bin/bash
# ============================================================
# Multi-LLM-Search macOS 打包脚本
#
# 用法（两种方式）：
#
#   方式 A（推荐）：从 Windows/WSL 导出后在 Mac 上运行
#     1. Windows: python scripts/build.py --export-mac
#     2. 将 MultiLLMSearch_mac_source/ 复制到 Mac
#     3. cd MultiLLMSearch_mac_source && chmod +x build_mac.sh && ./build_mac.sh
#
#   方式 B：直接在 Mac 上运行（需要 libs/ 目录存在）
#     cd MultiLLMSearch && ./scripts/build_mac.sh
#
# 前提：
#   - Python 3.8+
#   - Xcode Command Line Tools: xcode-select --install
#   - Google Chrome 或 Edge（Web 平台搜索需要）
#
# 经验教训（from OKR 周报项目 pyinstaller_debugging.md）：
#   - DYLD_LIBRARY_PATH: PyInstaller 设置的环境变量会传给 Chrome 子进程导致崩溃
#   - quarantine: macOS 下载的文件有 quarantine 属性，必须 xattr -cr 清除
#   - codesign: .dylib/.so 必须在主程序之前签名
#   - Playwright: 跳过浏览器下载，用系统 Chrome via CDP
#   - aiohttp-socks: SOCKS 代理依赖必须安装
# ============================================================

set -e

APP_NAME="MultiLLMSearch"
VERSION="1.0.0"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# 定位项目目录和 build.py
if [ -f "$SCRIPT_DIR/scripts/build.py" ]; then
    # 从导出根目录运行（Mac 导出包）
    PROJECT_DIR="$SCRIPT_DIR"
    BUILD_PY="$SCRIPT_DIR/scripts/build.py"
elif [ -f "$SCRIPT_DIR/build.py" ]; then
    # 从 scripts/ 目录运行
    PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
    BUILD_PY="$SCRIPT_DIR/build.py"
else
    echo "[ERROR] 找不到 build.py，请确认运行目录正确"
    echo "  当前目录: $SCRIPT_DIR"
    echo "  期望结构: MultiLLMSearch_mac_source/scripts/build.py"
    exit 1
fi

cd "$PROJECT_DIR"

echo "=============================================="
echo " $APP_NAME macOS 打包"
echo " 版本: $VERSION"
echo " 目录: $PROJECT_DIR"
echo " 时间: $(date '+%Y-%m-%d %H:%M:%S')"
echo "=============================================="

# ============================================================
# Step 1: 环境检查
# ============================================================
echo ""
echo "[Step 1] 环境检查..."

# Python（优先 python3）
PYTHON=""
for py in python3 python; do
    if command -v "$py" &>/dev/null; then
        PY_VER=$("$py" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>/dev/null)
        PY_MAJOR=$("$py" -c "import sys; print(sys.version_info.major)" 2>/dev/null)
        PY_MINOR=$("$py" -c "import sys; print(sys.version_info.minor)" 2>/dev/null)
        if [ "$PY_MAJOR" -ge 3 ] && [ "$PY_MINOR" -ge 8 ] 2>/dev/null; then
            PYTHON="$py"
            break
        fi
    fi
done

if [ -z "$PYTHON" ]; then
    echo "[ERROR] 未找到 Python 3.8+，请安装"
    echo "  brew install python3"
    exit 1
fi
echo "  Python: $($PYTHON --version 2>&1) ($PYTHON)"

# Xcode CLI
if xcode-select -p &>/dev/null; then
    echo "  Xcode CLI: $(xcode-select -p)"
else
    echo "[WARN] 未安装 Xcode Command Line Tools"
    echo "  运行: xcode-select --install"
    echo "  安装后重新运行此脚本"
fi

# Chrome / Edge
CHROME_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
EDGE_PATH="/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"
if [ -f "$CHROME_PATH" ]; then
    echo "  浏览器: Chrome 已安装"
elif [ -f "$EDGE_PATH" ]; then
    echo "  浏览器: Edge 已安装"
else
    echo "[WARN] 未找到 Chrome/Edge，Web 平台搜索功能将不可用"
fi

# 源码完整性检查
echo ""
echo "[Step 1.5] 源码完整性检查..."
MISSING=0
for f in main.py scripts/multi_search.py scripts/config_loader.py scripts/llmapi_v10.py; do
    if [ ! -f "$PROJECT_DIR/$f" ]; then
        echo "  [MISSING] $f"
        MISSING=$((MISSING + 1))
    fi
done
if [ "$MISSING" -gt 0 ]; then
    echo "[ERROR] $MISSING 个关键文件缺失"
    echo "  请确认已从 Windows 运行 'python scripts/build.py --export-mac' 并完整复制目录"
    exit 1
fi
echo "  源码完整性检查通过"

# ============================================================
# Step 2: 安装依赖
# ============================================================
echo ""
echo "[Step 2] 安装依赖..."

# 跳过 Playwright 浏览器下载（用系统 Chrome via CDP）
export PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1

PKGS="aiohttp aiohttp-socks pyperclip playwright pyinstaller"
echo "  安装: $PKGS"

$PYTHON -m pip install -q \
    -i https://pypi.tuna.tsinghua.edu.cn/simple \
    --trusted-host pypi.tuna.tsinghua.edu.cn \
    $PKGS

# 验证关键依赖
echo "  验证依赖..."
$PYTHON -c "import aiohttp; print(f'  aiohttp: {aiohttp.__version__}')"
$PYTHON -c "import PyInstaller; print(f'  PyInstaller: {PyInstaller.__version__}')"
$PYTHON -c "
try:
    import aiohttp_socks
    print('  aiohttp-socks: OK')
except ImportError:
    print('  [WARN] aiohttp-socks 导入失败，SOCKS 代理不可用')
"

# ============================================================
# Step 3: PyInstaller 打包（调用 build.py）
# ============================================================
echo ""
echo "[Step 3] 运行 PyInstaller 打包..."
$PYTHON "$BUILD_PY" --skip-deps   # 依赖已在 Step 2 安装

# ============================================================
# Step 4: macOS 签名
# ============================================================
echo ""
echo "[Step 4] macOS 签名..."

RELEASE_DIR="$PROJECT_DIR/release"
OUTPUT_DIR=$(ls -d "$RELEASE_DIR"/${APP_NAME}_v*_mac 2>/dev/null | sort -V | tail -1)

if [ -z "$OUTPUT_DIR" ] || [ ! -d "$OUTPUT_DIR" ]; then
    echo "[ERROR] 未找到打包输出目录"
    echo "  查找路径: $RELEASE_DIR/${APP_NAME}_v*_mac"
    ls -la "$RELEASE_DIR"/ 2>/dev/null || echo "  release/ 目录不存在"
    exit 1
fi

echo "  输出目录: $OUTPUT_DIR"

# 4a: 清除 quarantine（防止"来自不明开发者"）
echo "  清除 quarantine 属性..."
xattr -cr "$OUTPUT_DIR" 2>/dev/null || true

# 4b: 签名 .dylib 和 .so（必须在主程序之前）
echo "  签名动态库..."
SIGN_COUNT=0
find "$OUTPUT_DIR" \( -name "*.dylib" -o -name "*.so" \) | while read -r lib; do
    codesign --force --sign - "$lib" 2>/dev/null || true
    SIGN_COUNT=$((SIGN_COUNT + 1))
done
echo "  已签名动态库文件"

# 4c: 签名主程序
MAIN_EXE="$OUTPUT_DIR/$APP_NAME"
if [ -f "$MAIN_EXE" ]; then
    codesign --force --sign - "$MAIN_EXE" 2>/dev/null || true
    chmod +x "$MAIN_EXE"
    echo "  已签名并设置可执行权限: $APP_NAME"
else
    echo "[WARN] 未找到主程序: $MAIN_EXE"
fi

# ============================================================
# Step 5: 验证打包结果
# ============================================================
echo ""
echo "[Step 5] 验证打包结果..."

VERIFY_OK=true

# 检查主程序
if [ ! -f "$OUTPUT_DIR/$APP_NAME" ]; then
    echo "  [FAIL] 主程序 $APP_NAME 不存在"
    VERIFY_OK=false
fi

# 检查 config（EXE 同级可写位置）
if [ ! -f "$OUTPUT_DIR/config/config.json" ]; then
    echo "  [FAIL] config/config.json 不存在"
    VERIFY_OK=false
else
    echo "  config/config.json: OK"
fi

# 检查 API Key 已清空
API_KEY=$($PYTHON -c "
import json
with open('$OUTPUT_DIR/config/config.json') as f:
    c = json.load(f)
print(c.get('llm_platforms',{}).get('BO',{}).get('api_config',{}).get('api_key',''))
" 2>/dev/null)
if [ -n "$API_KEY" ]; then
    echo "  [WARN] config.json 中 API Key 未清空，分发前请手动清理！"
fi

if [ "$VERIFY_OK" = true ]; then
    echo "  验证通过"
else
    echo "  [WARN] 验证发现问题，请检查上方日志"
fi

# ============================================================
# Step 6: 打 ZIP
# ============================================================
echo ""
echo "[Step 6] 创建 ZIP..."

DIRNAME=$(basename "$OUTPUT_DIR")
cd "$RELEASE_DIR"
rm -f "${DIRNAME}.zip"
zip -r -q "${DIRNAME}.zip" "$DIRNAME"
ZIP_SIZE=$(du -h "${DIRNAME}.zip" | cut -f1)
echo "  ${DIRNAME}.zip ($ZIP_SIZE)"
cd "$PROJECT_DIR"

# ============================================================
# 完成
# ============================================================
echo ""
echo "=============================================="
echo " 打包完成!"
echo " 输出: $OUTPUT_DIR"
echo " ZIP:  $RELEASE_DIR/${DIRNAME}.zip"
echo ""
echo " 运行方式:"
echo "   cd $(basename "$OUTPUT_DIR")"
echo "   ./$APP_NAME"
echo "   # 然后浏览器打开 http://localhost:8082"
echo ""
echo " 注意事项:"
echo "   - 首次运行可能需要: 系统偏好设置 → 安全性 → 仍要打开"
echo "   - config/config.json 中 API Key 为空，需要在页面上填写"
echo "   - Web 搜索需要系统已安装 Chrome 或 Edge"
echo "=============================================="
