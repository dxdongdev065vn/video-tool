@echo off
REM ============================================================
REM  build_exe.bat - Dong goi Video Tool v2 (PyQt6) thanh 1 file .exe
REM  Ket qua: dist\VideoTool.exe  (can co ffmpeg/ffprobe tren may chay)
REM ============================================================
setlocal enabledelayedexpansion
chcp 65001 >nul 2>nul
cd /d "%~dp0"

python -m pip install --upgrade pyinstaller >nul
if errorlevel 1 (
    echo [!] Khong cai duoc PyInstaller.
    exit /b 1
)

REM Cac file tool duoc nap bang importlib theo duong dan nen phai dong goi dang du lieu (.py)
set DATA=
for %%F in (01_mirror.py 02_speed.py 03_image_overlay.py 04_sticker.py 05_batch.py 06_chunk.py 07_media_info.py 08_preview.py 09_silence.py common.py no_console.py gpu_detect.py layout_preview.py video_processor.py daily_report.py) do (
    set DATA=!DATA! --add-data "%%F;."
)

python -m PyInstaller --noconfirm --clean --onefile --windowed --name VideoTool ^
  !DATA! ^
  --hidden-import common --hidden-import no_console --hidden-import gpu_detect --hidden-import layout_preview --hidden-import video_processor --hidden-import daily_report --hidden-import numpy --hidden-import PIL ^
  ^
  --hidden-import concurrent.futures --hidden-import ctypes --hidden-import fractions ^
  --hidden-import platform --hidden-import tempfile --hidden-import random ^
  --hidden-import shutil --hidden-import json --hidden-import argparse ^
  --hidden-import importlib.util --hidden-import collections ^
  --exclude-module tkinter ^
  main.py
if errorlevel 1 (
    echo [!] Build that bai.
    exit /b 1
)
echo.
echo [XONG] File exe: %~dp0dist\VideoTool.exe
endlocal

