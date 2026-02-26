#!/bin/bash
# ============================================
# 音频信息校验工具 - DMG 镜像打包脚本
# 用法: bash make-dmg.sh
# 前提: 先运行 bash build.sh 生成 dist/AudioValidator.app
# ============================================

set -e

APP_NAME="AudioValidator"
APP_PATH="${APP_PATH:-}"
DIST_ROOT="dist"
OUT_DIR="${OUT_DIR:-${DIST_ROOT}}"
DMG_NAME="${APP_NAME}.dmg"
DMG_TEMP="${OUT_DIR}/${APP_NAME}-temp.dmg"
DMG_FINAL="${OUT_DIR}/${DMG_NAME}"
VOL_NAME="音频信息校验工具"
STAGING_DIR="${OUT_DIR}/dmg-staging"

if [ -z "$APP_PATH" ]; then
    if [ -n "$DIST_DIR" ] && [ -d "$DIST_DIR/${APP_NAME}.app" ]; then
        APP_PATH="${DIST_DIR}/${APP_NAME}.app"
    elif [ -f "${DIST_ROOT}/.latest_build" ]; then
        LATEST_DIR=$(cat "${DIST_ROOT}/.latest_build")
        if [ -d "${LATEST_DIR}/${APP_NAME}.app" ]; then
            APP_PATH="${LATEST_DIR}/${APP_NAME}.app"
        fi
    elif [ -d "${DIST_ROOT}/${APP_NAME}.app" ]; then
        APP_PATH="${DIST_ROOT}/${APP_NAME}.app"
    else
        LATEST_DIR=$(ls -dt ${DIST_ROOT}/build-* 2>/dev/null | head -n 1)
        if [ -n "$LATEST_DIR" ] && [ -d "${LATEST_DIR}/${APP_NAME}.app" ]; then
            APP_PATH="${LATEST_DIR}/${APP_NAME}.app"
        fi
    fi
fi

# 检查 .app 是否存在
if [ -z "$APP_PATH" ] || [ ! -d "$APP_PATH" ]; then
    echo "错误: 未找到 ${APP_PATH}"
    echo "请先运行 bash build.sh 进行打包"
    exit 1
fi

echo "=== 开始制作 DMG 镜像 ==="

# 1. 移除隔离属性（解决 Gatekeeper 拦截）
echo ">>> 移除隔离属性..."
# 某些系统文件可能返回 Invalid argument，不应中断打包流程
xattr -cr "$APP_PATH" 2>/dev/null || true

# 2. 创建临时目录
echo ">>> 准备 DMG 内容..."
mkdir -p "$OUT_DIR"
rm -rf "$STAGING_DIR"
mkdir -p "$STAGING_DIR"

# 复制 .app 到临时目录
cp -R "$APP_PATH" "$STAGING_DIR/"

# 创建 Applications 快捷方式（用户可以直接拖拽安装）
ln -s /Applications "$STAGING_DIR/Applications"

# 3. 创建 DMG
echo ">>> 创建 DMG 镜像..."
rm -f "$DMG_TEMP" "$DMG_FINAL"

# 创建临时可读写 DMG
hdiutil create \
    -volname "$VOL_NAME" \
    -srcfolder "$STAGING_DIR" \
    -ov \
    -format UDRW \
    "$DMG_TEMP"

# 转换为压缩只读 DMG（体积更小，更专业）
hdiutil convert "$DMG_TEMP" \
    -format UDZO \
    -imagekey zlib-level=9 \
    -o "$DMG_FINAL"

# 4. 清理临时文件
rm -rf "$STAGING_DIR" "$DMG_TEMP"

# 5. 显示结果
DMG_SIZE=$(du -h "$DMG_FINAL" | cut -f1)
echo ""
echo "=== DMG 镜像制作完成 ==="
echo "文件: ${DMG_FINAL}"
echo "大小: ${DMG_SIZE}"
echo ""
echo "使用方式:"
echo "  1. 双击 ${DMG_NAME} 打开镜像"
echo "  2. 将 ${APP_NAME} 拖到 Applications 文件夹"
echo "  3. 从启动台或 Applications 打开应用"
echo ""
echo "发送给他人时，对方收到后需要执行:"
echo "  xattr -cr /Applications/${APP_NAME}.app"
echo "  然后右键 → 打开（首次需要确认）"
