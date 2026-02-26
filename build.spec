# -*- mode: python ; coding: utf-8 -*-
"""
音频信息校验工具 - PyInstaller 打包配置
支持 macOS / Windows / Linux 三平台打包为独立可执行文件

用法：python3 -m PyInstaller build.spec --clean
"""

import sys
from PyInstaller.utils.hooks import collect_submodules

# 收集 mutagen 所有子模块，避免运行时 import 失败
mutagen_hiddenimports = collect_submodules('mutagen')

a = Analysis(
    ['src/main.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[
        *mutagen_hiddenimports,
        'openpyxl',
        'csv',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'pytest',
        'hypothesis',
        'pytest_cov',
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='AudioValidator',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='assets/icon.icns' if sys.platform == 'darwin' else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='AudioValidator',
)

# macOS 专用：生成 .app 包
if sys.platform == 'darwin':
    app = BUNDLE(
        coll,
        name='AudioValidator.app',
        icon='assets/icon.icns',
        bundle_identifier='com.audiovalidator.app',
        info_plist={
            'CFBundleShortVersionString': '0.3.0',
            'CFBundleName': 'AudioValidator',
            'CFBundleDisplayName': '音频信息校验工具',
            'NSHighResolutionCapable': True,
            'LSBackgroundOnly': False,
        },
    )
