# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('01_mirror.py', '.'), ('02_speed.py', '.'), ('03_image_overlay.py', '.'), ('04_sticker.py', '.'), ('05_batch.py', '.'), ('06_chunk.py', '.'), ('07_media_info.py', '.'), ('08_preview.py', '.'), ('09_silence.py', '.'), ('common.py', '.'), ('no_console.py', '.'), ('gpu_detect.py', '.'), ('layout_preview.py', '.'), ('video_processor.py', '.'), ('daily_report.py', '.')],
    hiddenimports=['common', 'no_console', 'gpu_detect', 'layout_preview', 'video_processor', 'daily_report', 'numpy', 'PIL', 'concurrent.futures', 'ctypes', 'fractions', 'platform', 'tempfile', 'random', 'shutil', 'json', 'argparse', 'importlib.util', 'collections'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='VideoTool',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
