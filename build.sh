#!/bin/bash
# ============================================
# 音频信息校验工具 - 打包脚本 (macOS / Linux)
# 用法: chmod +x build.sh && ./build.sh
# ============================================

set -e

echo "=== 音频信息校验工具 - 开始打包 ==="

# 安装依赖
echo ">>> 安装依赖..."
pip3 install pyinstaller Pillow
pip3 install -r requirements.txt

# 生成应用图标（仅 macOS）
if [[ "$OSTYPE" == "darwin"* ]]; then
    echo ">>> 生成应用图标..."
    mkdir -p assets
    python3 assets/generate_icon.py
fi

# 执行打包
echo ">>> 开始 PyInstaller 打包..."
DIST_ROOT="dist"
TIMESTAMP=$(date +%Y%m%d-%H%M%S)
DIST_DIR="${DIST_DIR:-${DIST_ROOT}/build-${TIMESTAMP}}"
mkdir -p "$DIST_DIR"
python3 -m PyInstaller build.spec --clean -y --distpath "$DIST_DIR"
echo "$DIST_DIR" > "${DIST_ROOT}/.latest_build"

echo "=== 打包完成 ==="
echo "输出目录: ${DIST_DIR}"

# macOS 下会生成 .app 包
if [[ "$OSTYPE" == "darwin"* ]]; then
    echo "macOS 应用包: ${DIST_DIR}/AudioValidator.app"
    echo ""
    echo "提示: 可以将 ${DIST_DIR}/AudioValidator.app 拖到 /Applications 目录使用"
else
    echo "可执行文件: dist/AudioValidator/AudioValidator"
fi
