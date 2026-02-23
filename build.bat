@echo off
REM ============================================
REM 音频信息校验工具 - 打包脚本 (Windows)
REM 用法: 双击运行或在命令行执行 build.bat
REM ============================================

echo === 音频信息校验工具 - 开始打包 ===

REM 安装 PyInstaller（如果尚未安装）
echo ^>^>^> 检查并安装 PyInstaller...
pip install pyinstaller

REM 安装运行时依赖
echo ^>^>^> 安装项目依赖...
pip install -r requirements.txt

REM 执行打包
echo ^>^>^> 开始 PyInstaller 打包...
pyinstaller build.spec --clean

echo === 打包完成 ===
echo 可执行文件: dist\AudioValidator.exe
pause
