#!/usr/bin/env bash
# build_ubuntu.sh - Dong goi Video Tool v2 (PyQt6) thanh 1 file chay tren Ubuntu/Debian
# Ket qua: dist/VideoTool  (can ffmpeg/ffprobe tren may chay: sudo apt install ffmpeg)
# Chay TREN UBUNTU (PyInstaller khong build cheo tu Windows):
#     chmod +x build_ubuntu.sh && ./build_ubuntu.sh
set -euo pipefail
cd "$(dirname "$0")"

sudo apt-get update
sudo apt-get install -y python3 python3-venv python3-pip ffmpeg \
    libgl1 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 \
    libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-xinerama0 libegl1

python3 -m venv .venv-build
source .venv-build/bin/activate
pip install --upgrade pip pyinstaller Pillow "PyQt6>=6.5.0"

DATA=()
for f in 01_mirror.py 02_speed.py 03_image_overlay.py 04_sticker.py 05_batch.py \
         06_chunk.py 07_media_info.py 08_preview.py 09_silence.py common.py no_console.py \
         gpu_detect.py layout_preview.py video_processor.py; do
    DATA+=(--add-data "$f:.")
done

pyinstaller --noconfirm --clean --onefile --windowed --name VideoTool \
    "${DATA[@]}" \
    --hidden-import common --hidden-import no_console --hidden-import gpu_detect --hidden-import layout_preview \
    --hidden-import concurrent.futures --hidden-import ctypes --hidden-import fractions \
    --hidden-import platform --hidden-import tempfile --hidden-import random \
    --hidden-import shutil --hidden-import json --hidden-import argparse \
    --hidden-import importlib.util --hidden-import collections \
    --exclude-module tkinter \
    main.py

echo
echo "[XONG] File chay: $(pwd)/dist/VideoTool"
