#!/bin/bash
# ============================================
# 音频信息校验工具 - PKG 安装包制作脚本
# 用法: bash make-pkg.sh
# 前提: 先运行 bash build.sh 生成 dist/AudioValidator.app
# ============================================

set -e

APP_NAME="AudioValidator"
APP_PATH="${APP_PATH:-}"
DIST_ROOT="dist"
OUT_DIR="${OUT_DIR:-${DIST_ROOT}}"
PKG_FINAL="${OUT_DIR}/${APP_NAME}.pkg"
PKG_VERSION="0.3.0"
PKG_IDENTIFIER="com.audiovalidator.app"
PAYLOAD_DIR="${OUT_DIR}/pkg-payload"
SCRIPTS_DIR="${OUT_DIR}/pkg-scripts"
COMPONENT_PKG="${OUT_DIR}/${APP_NAME}-component.pkg"
COMPONENT_PLIST="${OUT_DIR}/component.plist"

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

echo "=== 开始制作 PKG 安装包 ==="

# 1. 先移除源 .app 的隔离属性
echo ">>> 移除源文件隔离属性..."
# 某些系统文件可能返回 Invalid argument，不应中断打包流程
xattr -cr "$APP_PATH" 2>/dev/null || true

# 2. 准备 payload（安装内容）
echo ">>> 准备安装内容..."
rm -rf "$PAYLOAD_DIR"
mkdir -p "$PAYLOAD_DIR/Applications"
cp -R "$APP_PATH" "$PAYLOAD_DIR/Applications/"

# 3. 创建 postinstall 脚本（安装完成后自动执行）
echo ">>> 创建安装后脚本..."
rm -rf "$SCRIPTS_DIR"
mkdir -p "$SCRIPTS_DIR"

cat > "$SCRIPTS_DIR/postinstall" << 'POSTINSTALL_EOF'
#!/bin/bash
# 安装后自动移除隔离属性，避免 Gatekeeper 拦截
# 此脚本由 macOS Installer 以 root 权限自动执行

APP_INSTALL_PATH="/Applications/AudioValidator.app"

# 移除所有扩展属性（包括 com.apple.quarantine）
if [ -d "$APP_INSTALL_PATH" ]; then
    xattr -cr "$APP_INSTALL_PATH" 2>/dev/null || true
fi

exit 0
POSTINSTALL_EOF

chmod +x "$SCRIPTS_DIR/postinstall"

# 4. 创建组件 plist，禁用 bundle relocation（避免安装到构建目录）
cat > "$COMPONENT_PLIST" << 'PLIST_EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<array>
  <dict>
    <key>RootRelativeBundlePath</key>
    <string>Applications/AudioValidator.app</string>
    <key>BundleIsRelocatable</key>
    <false/>
    <key>BundleHasStrictIdentifier</key>
    <true/>
    <key>BundleOverwriteAction</key>
    <string>upgrade</string>
  </dict>
</array>
</plist>
PLIST_EOF

# 5. 构建 component pkg
echo ">>> 构建组件包..."
rm -f "$COMPONENT_PKG"
pkgbuild \
    --root "$PAYLOAD_DIR" \
    --component-plist "$COMPONENT_PLIST" \
    --scripts "$SCRIPTS_DIR" \
    --identifier "$PKG_IDENTIFIER" \
    --version "$PKG_VERSION" \
    --install-location "/" \
    "$COMPONENT_PKG"

# 6. 构建最终 pkg（使用 productbuild 可以自定义安装界面）
echo ">>> 构建最终安装包..."
rm -f "$PKG_FINAL"

# 创建 distribution.xml（控制安装流程，无 license 弹窗）
cat > "${OUT_DIR}/distribution.xml" << DIST_EOF
<?xml version="1.0" encoding="utf-8"?>
<installer-gui-script minSpecVersion="2">
    <title>音频信息校验工具</title>
    <welcome file="welcome.html" />
    <options customize="never" require-scripts="false" hostArchitectures="arm64,x86_64" />
    <choices-outline>
        <line choice="default">
            <line choice="${PKG_IDENTIFIER}"/>
        </line>
    </choices-outline>
    <choice id="default"/>
    <choice id="${PKG_IDENTIFIER}" visible="false">
        <pkg-ref id="${PKG_IDENTIFIER}"/>
    </choice>
    <pkg-ref id="${PKG_IDENTIFIER}" version="${PKG_VERSION}" onConclusion="none">${APP_NAME}-component.pkg</pkg-ref>
</installer-gui-script>
DIST_EOF

# 创建欢迎页面（简洁干净，无广告无弹窗）
mkdir -p "${OUT_DIR}/pkg-resources"
cat > "${OUT_DIR}/pkg-resources/welcome.html" << 'WELCOME_EOF'
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
    padding: 20px;
    color: #333;
    line-height: 1.6;
}
h1 { font-size: 22px; color: #1a237e; margin-bottom: 8px; }
.version { font-size: 13px; color: #666; margin-bottom: 20px; }
p { font-size: 14px; margin-bottom: 12px; }
.features { padding-left: 20px; }
.features li { margin-bottom: 6px; font-size: 13px; }
.note { font-size: 12px; color: #888; margin-top: 20px; border-top: 1px solid #eee; padding-top: 12px; }
</style>
</head>
<body>
<h1>音频信息校验工具</h1>
<div class="version">版本 0.3.0</div>
<p>批量校验音频文件元信息的桌面工具，帮助您快速定位不合规的音频文件。</p>
<p>功能特性：</p>
<ul class="features">
<li>支持 WAV、MP3、FLAC、AAC、OGG 格式</li>
<li>导入 Excel/CSV 期望参数自动对比</li>
<li>不一致项红色标记，一目了然</li>
<li>校验结果导出为 Excel 文件</li>
</ul>
<p class="note">应用将安装到 /Applications 目录。点击"继续"开始安装。</p>
</body>
</html>
WELCOME_EOF

# 使用 productbuild 生成最终 pkg
productbuild \
    --distribution "${OUT_DIR}/distribution.xml" \
    --resources "${OUT_DIR}/pkg-resources" \
    --package-path "${OUT_DIR}" \
    "$PKG_FINAL"

# 7. 清理临时文件
rm -rf "$PAYLOAD_DIR" "$SCRIPTS_DIR" "$COMPONENT_PKG" "$COMPONENT_PLIST" "${OUT_DIR}/distribution.xml" "${OUT_DIR}/pkg-resources"

# 7. 显示结果
PKG_SIZE=$(du -h "$PKG_FINAL" | cut -f1)
echo ""
echo "=== PKG 安装包制作完成 ==="
echo "文件: ${PKG_FINAL}"
echo "大小: ${PKG_SIZE}"
echo ""
echo "安装方式:"
echo "  双击 ${APP_NAME}.pkg → 按提示点击继续/安装"
echo "  安装完成后直接从启动台或 /Applications 打开即可"
echo "  （隔离属性已在安装过程中自动移除，无需额外操作）"
