#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
common.py â€” HÃ m dÃ¹ng chung cho cÃ¡c tool riÃªng láº».
KHÃ”NG chá»©a quy trÃ¬nh, KHÃ”NG tá»± cháº¡y bÆ°á»›c nÃ o khÃ¡c.
Má»—i tool chá»‰ import nhá»¯ng hÃ m nÃ³ cáº§n.
"""
import json
import hashlib
import os
import random
import re
import shutil
import tempfile
import threading
import no_console  # noqa: F401  (ffmpeg/ffprobe cháº¡y ngáº§m, khÃ´ng báº­t cá»­a sá»• CMD)
import subprocess
import sys
import time
from collections import deque
from pathlib import Path

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "C:/Windows/Fonts/arial.ttf",
]


def ensure_ffmpeg_path():
    """Giá»¯ báº£n FFmpeg Ä‘Ã£ probe; chá»‰ tÃ¬m báº£n cá»¥c bá»™ khi PATH chÆ°a cÃ³."""
    if not sys.platform.startswith("win"):
        return
    selected = os.environ.get("VIDEO_TOOL_FFMPEG_DIR", "")
    if selected and (Path(selected) / "ffmpeg.exe").is_file():
        bin_dir = selected
    elif shutil.which("ffmpeg"):
        return
    else:
        local_app = os.environ.get("LOCALAPPDATA", "")
        root = Path(local_app) / "Programs" / "ffmpeg" if local_app else None
        if not root or not root.is_dir():
            return
        candidates = list(root.glob("modern/**/ffmpeg.exe"))
        if not candidates:
            candidates = list(root.glob("**/ffmpeg.exe"))
        if not candidates:
            return
        bin_dir = str(candidates[0].parent)
    parts = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    norm = os.path.normcase(bin_dir.rstrip("\\/"))
    parts = [p for p in parts if os.path.normcase(p.rstrip("\\/")) != norm]
    os.environ["PATH"] = os.pathsep.join([bin_dir] + parts)


ensure_ffmpeg_path()


def check_ffmpeg():
    ensure_ffmpeg_path()
    missing = [name for name in ("ffmpeg", "ffprobe")
               if shutil.which(name) is None]
    if missing:
        raise RuntimeError(
            f"KhÃ´ng tÃ¬m tháº¥y {', '.join(missing)}. HÃ£y cháº¡y setup_python.bat."
        )


def _format_command(cmd):
    return " ".join(
        f'"{part}"' if " " in str(part) else str(part) for part in cmd
    )


_PROGRESS_KEY = re.compile(
    r"^(frame|fps|stream_\d+_\d+_q|bitrate|total_size|out_time_us|out_time_ms|"
    r"out_time|dup_frames|drop_frames|speed|progress)=")


def run(cmd, dry_run=False, log=print, progress=None, duration=None):
    """Cháº¡y lá»‡nh, ghi command/thá»i gian/lá»—i vÃ  phÃ¡t tiáº¿n Ä‘á»™ FFmpeg thá»±c."""
    cmd = [str(part) for part in cmd]
    log(f"[CMD] {_format_command(cmd)}")
    if dry_run:
        return None
    tracked_cmd = cmd
    is_ffmpeg = Path(cmd[0]).name.lower().startswith("ffmpeg")
    # LuÃ´n báº­t -progress cho ffmpeg Ä‘á»ƒ cÃ³ nhá»‹p log Ä‘á»‹nh ká»³ (trÆ°á»›c Ä‘Ã¢y khi khÃ´ng
    # cÃ³ callback progress, log Ä‘á»©ng yÃªn hÃ ng chá»¥c phÃºt trong lÃºc encode).
    if is_ffmpeg:
        tracked_cmd = cmd[:1] + ["-progress", "pipe:1", "-nostats"] + cmd[1:]

    no_console.raise_if_paused()
    started = time.monotonic()
    proc = subprocess.Popen(
        tracked_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    tail = deque(maxlen=80)
    last_percent = -1
    assert proc.stdout is not None

    # Nhá»‹p log: má»—i HEARTBEAT giÃ¢y ghi 1 dÃ²ng tiáº¿n Ä‘á»™ (ká»ƒ cáº£ khi ffmpeg im).
    HEARTBEAT = float(os.environ.get("VT_HEARTBEAT", "30"))
    state = {"t": None, "speed": "", "frame": ""}
    done_evt = threading.Event()

    def _beat():
        while not done_evt.wait(HEARTBEAT):
            run_s = time.monotonic() - started
            t = state["t"]
            if t is not None and duration:
                pct = min(99.0, t / float(duration) * 100)
                msg = f"{pct:.0f}% ({t:.0f}/{float(duration):.0f}s)"
            elif t is not None:
                msg = f"Ä‘Ã£ xá»­ lÃ½ {t:.0f}s video"
            else:
                msg = "chÆ°a cÃ³ dá»¯ liá»‡u tiáº¿n Ä‘á»™ (Ä‘ang khá»Ÿi Ä‘á»™ng/Ä‘á»c file)"
            extra = f" | speed {state['speed']}" if state["speed"] else ""
            try:
                log(f"[TIáº¾N Äá»˜] ffmpeg cháº¡y {run_s:.0f}s: {msg}{extra}")
            except Exception:
                pass

    beat_thread = threading.Thread(target=_beat, daemon=True)
    beat_thread.start()
    try:
        for raw in proc.stdout:
            line = raw.rstrip()
            if line and not _PROGRESS_KEY.match(line):
                tail.append(line)
            elapsed_us = None
            if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                elapsed_us = line.partition("=")[2]
            elif line.startswith("speed="):
                state["speed"] = line.partition("=")[2].strip()
            elif line == "progress=end" and progress:
                progress(100)
            if elapsed_us:
                try:
                    state["t"] = max(0.0, float(elapsed_us) / 1_000_000)
                except (TypeError, ValueError):
                    continue
                if progress and duration:
                    try:
                        percent = min(99, int(state["t"] / float(duration) * 100))
                    except (TypeError, ValueError, ZeroDivisionError):
                        continue
                    if percent > last_percent:
                        last_percent = percent
                        progress(percent)
        returncode = proc.wait()
    finally:
        done_evt.set()
    elapsed = time.monotonic() - started
    output = "\n".join(tail)
    if returncode != 0 and no_console.is_paused():
        raise no_console.PausedError("ÄÃ£ táº¡m dá»«ng.")
    if returncode != 0:
        log(f"[Lá»–I] Lá»‡nh tháº¥t báº¡i (exit {returncode}, {elapsed:.1f}s).")
        for line in list(tail)[-20:]:
            log(f"[FFMPEG] {line}")
        raise RuntimeError(f"ffmpeg/ffprobe tháº¥t báº¡i: {cmd[0]}")
    log(f"[CMD] HoÃ n táº¥t sau {elapsed:.1f}s.")
    return subprocess.CompletedProcess(cmd, returncode, output, "")


def ffmpeg_major() -> int:
    """PhiÃªn báº£n chÃ­nh cá»§a ffmpeg Ä‘ang dÃ¹ng (0 náº¿u khÃ´ng Ä‘á»c Ä‘Æ°á»£c, VD báº£n git)."""
    try:
        r = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, timeout=15)
        m = re.search(r"ffmpeg version\s+(?:n)?(\d+)", (r.stdout or "").splitlines()[0], re.I)
        return int(m.group(1)) if m else 0
    except Exception:
        return 0


_FILTER_SCRIPT_THRESHOLD = 6000  # kÃ½ tá»±; Windows giá»›i háº¡n ~32767 cho cáº£ dÃ²ng lá»‡nh


def filter_complex_args(fc: str, tmp_dir):
    """Tráº£ vá» (args, file_táº¡m|None) Ä‘á»ƒ truyá»n filter_complex cho ffmpeg.
    Graph dÃ i (VD cáº¯t khoáº£ng láº·ng nhiá»u Ä‘oáº¡n) ghi ra file Ä‘á»ƒ trÃ¡nh
    [WinError 206] 'The filename or extension is too long'.
    ffmpeg >= 7 dÃ¹ng -/filter_complex, báº£n cÅ© dÃ¹ng -filter_complex_script."""
    if len(fc) < _FILTER_SCRIPT_THRESHOLD:
        return ["-filter_complex", fc], None
    script = Path(tmp_dir) / f".fc_{os.getpid()}_{threading.get_ident()}_{time.time_ns()}.txt"
    script.write_text(fc, encoding="utf-8")
    major = ffmpeg_major()
    opt = "-filter_complex_script" if 0 < major < 7 else "-/filter_complex"
    return [opt, str(script)], script


_ASSET_LOCK = threading.Lock()


def asset_cache_dir() -> Path:
    d = Path(tempfile.gettempdir()) / "VideoTool_assets"
    d.mkdir(parents=True, exist_ok=True)
    return d


def clear_asset_cache():
    shutil.rmtree(Path(tempfile.gettempdir()) / "VideoTool_assets", ignore_errors=True)


def prescale_asset(path, kind, width, height=0):
    """Scale áº£nh ná»n / sticker Má»˜T Láº¦N ra PNG Ä‘Ãºng kÃ­ch thÆ°á»›c cuá»‘i (cÃ³ cache),
    Ä‘á»ƒ ffmpeg khÃ´ng pháº£i scale/crop/Ä‘á»•i mÃ u láº¡i á»Ÿ tá»«ng frame.
    kind='bg'     : phá»§ kÃ­n width x height rá»“i crop giá»¯a.
    kind='sticker': scale theo chiá»u ngang = width, giá»¯ tá»‰ lá»‡, giá»¯ alpha.
    Lá»—i báº¥t ká»³ -> tráº£ None Ä‘á»ƒ nÆ¡i gá»i dÃ¹ng Ä‘Æ°á»ng cÅ© (scale trong filter)."""
    try:
        src = Path(path).resolve()
        st = src.stat()
        key = hashlib.sha1(
            f"{src}|{st.st_mtime_ns}|{st.st_size}|{kind}|{width}|{height}".encode("utf-8")
        ).hexdigest()[:20]
        dst = asset_cache_dir() / f"{kind}_{key}.png"
        with _ASSET_LOCK:
            if dst.is_file() and dst.stat().st_size > 0:
                return dst
            if kind == "bg":
                vf = (f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                      f"crop={width}:{height}")
            else:
                vf = f"scale={width}:-2,format=rgba"
            tmp = dst.with_name(dst.stem + ".tmp.png")
            r = subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vf", vf,
                 "-frames:v", "1", "-update", "1", str(tmp)],
                capture_output=True, text=True)
            if r.returncode != 0 or not tmp.is_file() or tmp.stat().st_size == 0:
                tmp.unlink(missing_ok=True)
                return None
            os.replace(tmp, dst)
            return dst
    except Exception:
        return None


def get_info(path: Path) -> dict:
    """Chá»‰ Ä‘á»c thÃ´ng tin video, khÃ´ng xá»­ lÃ½ gÃ¬ thÃªm."""
    cmd = ["ffprobe", "-v", "quiet", "-print_format", "json",
           "-show_format", "-show_streams", str(path)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"KhÃ´ng Ä‘á»c Ä‘Æ°á»£c file: {path}\n{result.stderr}")
    data = json.loads(result.stdout)
    info = {"duration": 0.0, "width": 0, "height": 0, "fps": 0.0,
            "vcodec": "", "acodec": "", "has_audio": False, "has_video": False,
            "bitrate": 0, "container_bitrate": 0, "audio_bitrate": 0,
            "file_size": 0}
    for s in data.get("streams", []):
        if s.get("codec_type") == "video":
            info["has_video"] = True
            info["width"] = int(s.get("width", 0))
            info["height"] = int(s.get("height", 0))
            info["vcodec"] = s.get("codec_name", "")
            try:
                info["bitrate"] = int(s.get("bit_rate", 0) or 0)
            except (ValueError, TypeError):
                pass
            num, _, den = s.get("avg_frame_rate", "0/1").partition("/")
            try:
                if float(den) != 0:
                    info["fps"] = float(num) / float(den)
            except ValueError:
                pass
        elif s.get("codec_type") == "audio":
            info["has_audio"] = True
            info["acodec"] = s.get("codec_name", "")
            try:
                info["audio_bitrate"] = int(s.get("bit_rate", 0) or 0)
            except (ValueError, TypeError):
                pass
    fmt = data.get("format", {}) or {}
    try:
        info["duration"] = float(fmt.get("duration", 0) or 0)
    except ValueError:
        pass
    try:
        info["container_bitrate"] = int(fmt.get("bit_rate", 0) or 0)
    except (ValueError, TypeError):
        pass
    try:
        info["file_size"] = int(fmt.get("size", 0) or Path(path).stat().st_size)
    except (ValueError, TypeError, OSError):
        pass

    # Nhiá»u file (.mkv, .webm, hoáº·c Ä‘oáº¡n cáº¯t segment) khÃ´ng ghi stream bit_rate.
    # Khi Ä‘Ã³ suy ra bitrate video tá»« container_bitrate hoáº·c (file_size * 8 / duration).
    if info["bitrate"] <= 0:
        total_bps = info["container_bitrate"]
        if total_bps <= 0 and info["duration"] > 0 and info["file_size"] > 0:
            total_bps = int(info["file_size"] * 8 / info["duration"])
        if total_bps > 0:
            abps = info["audio_bitrate"] or (128_000 if info["has_audio"] else 0)
            info["bitrate"] = max(1, total_bps - abps)
    return info


def find_font():
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            return p
    for base in ["/usr/share/fonts", "/usr/local/share/fonts"]:
        if os.path.isdir(base):
            for root, _, files in os.walk(base):
                for f in files:
                    if f.lower().endswith((".ttf", ".otf")) and "sans" in f.lower():
                        return os.path.join(root, f)
    return None


def format_info_line(path, info: dict) -> str:
    """DÃ²ng [INFO] mÃ´ táº£ 1 video tá»« dict info Ä‘Ã£ Ä‘á»c (khÃ´ng gá»i ffprobe láº¡i)."""
    br = f", {info['bitrate']/1000:.0f}kbps" if info.get("bitrate") else ""
    return (f"[INFO] {Path(path).name}: {info['width']}x{info['height']}, "
            f"{info['fps']:.2f}fps, {info['duration']:.1f}s, "
            f"v={info['vcodec']} a={info['acodec'] or 'khÃ´ng cÃ³ audio'}{br}")


def print_info(path: Path, log=print):
    info = get_info(path)
    log(format_info_line(path, info))
    return info


# ---------------------------------------------------------------------------
# Bitrate / cháº¥t lÆ°á»£ng â€” giá»¯ nguyÃªn cháº¥t lÆ°á»£ng, chá»‰nh bitrate tÃ¹y Ã½
# ---------------------------------------------------------------------------
def parse_bitrate(text) -> int:
    """'8M' -> 8000000, '8000k' -> 8000000, 8000000 -> 8000000."""
    if isinstance(text, (int, float)):
        return int(text)
    t = str(text).strip().lower().replace("bps", "")
    if not t:
        return 0
    mult = 1
    if t.endswith("m"):
        mult, t = 1_000_000, t[:-1]
    elif t.endswith("k"):
        mult, t = 1_000, t[:-1]
    try:
        return int(float(t) * mult)
    except ValueError:
        raise ValueError(f"Bitrate khÃ´ng há»£p lá»‡: {text!r}. VD: 8M, 4000k.")


def format_bitrate(bps: int) -> str:
    if bps >= 1_000_000:
        return f"{bps/1_000_000:g}M"
    return f"{bps//1000}k"


# Bitrate tá»‘i thiá»ƒu: video nguá»“n cÃ³ bitrate quÃ¡ tháº¥p (VD: 13kbps vÃ¬ toÃ n mÃ u
# trÆ¡n) thÃ¬ giá»¯ nguyÃªn sáº½ lÃ m video ra bá»‹ xÃ¡m/máº¥t mÃ u vÃ¬ khÃ´ng Ä‘á»§ bit.
MIN_BITRATE_BPS = 800_000


def resolve_target_bitrate(quality_mode: str, quality_value: str, info: dict):
    """
    quality_mode: 'source' (bitrate gá»‘c) | 'bitrate' (nháº­p tay) | 'crf'.
    Tráº£ vá» (target_bps | None, crf | None).
    Bitrate Ä‘Ã­ch khÃ´ng bao giá» dÆ°á»›i MIN_BITRATE_BPS (trá»« CRF).
    """
    if quality_mode == "crf":
        try:
            crf = int(quality_value)
        except (ValueError, TypeError):
            crf = 20
        return None, max(0, min(51, crf))
    if quality_mode == "bitrate":
        bps = parse_bitrate(quality_value)
        if bps <= 0:
            bps = info.get("bitrate") or 5_000_000
        return max(bps, MIN_BITRATE_BPS), None
    # source: giá»¯ bitrate gá»‘c cá»§a video
    bps = info.get("bitrate") or 0
    if bps <= 0:
        return None, 20  # KhÃ´ng Ä‘á»c Ä‘Æ°á»£c bitrate gá»‘c -> dÃ¹ng CRF 20
    return max(bps, MIN_BITRATE_BPS), None


def encode_args(encoder: str, quality_mode: str, quality_value: str,
                preset: str, threads: int, info: dict):
    """
    Tráº£ vá» list tham sá»‘ encode video H.264 cho ffmpeg.
    - libx264: CRF hoáº·c -b:v/-maxrate/-bufsize.
    - h264_nvenc: -cq (CRF tÆ°Æ¡ng Ä‘Æ°Æ¡ng) hoáº·c -b:v VBR.
    - h264_qsv: -global_quality hoáº·c -b:v.
    - h264_amf: -qp (CQP) hoáº·c -b:v VBR.
    - h264_vaapi: -b:v (luÃ´n dÃ¹ng bitrate, cáº§n hwupload trong filter).
    """
    target_bps, crf = resolve_target_bitrate(quality_mode, quality_value, info)
    args = []
    if encoder == "libx264":
        args += ["-c:v", "libx264", "-preset", preset, "-pix_fmt", "yuv420p"]
        if target_bps:
            args += ["-b:v", format_bitrate(target_bps),
                     "-maxrate", format_bitrate(int(target_bps * 1.25)),
                     "-bufsize", format_bitrate(target_bps * 2)]
        else:
            args += ["-crf", str(crf)]
        args += ["-threads", str(max(1, threads))]
    elif encoder == "h264_nvenc":
        args += ["-c:v", "h264_nvenc", "-preset", preset, "-pix_fmt", "yuv420p"]
        if os.environ.get("VIDEO_TOOL_NVENC_NOBF") == "1":
            # NVENC tháº¿ há»‡ cÅ© (VD GTX 750 Ti): khÃ´ng há»— trá»£ B-frame; táº¯t Ä‘á»ƒ trÃ¡nh lá»—i.
            args += ["-bf", "0"]
        if target_bps:
            args += ["-b:v", format_bitrate(target_bps),
                     "-maxrate", format_bitrate(int(target_bps * 1.25)),
                     "-bufsize", format_bitrate(target_bps * 2)]
        else:
            args += ["-rc", "vbr", "-cq", str(crf)]
    elif encoder == "h264_qsv":
        args += ["-c:v", "h264_qsv", "-preset", preset]
        if target_bps:
            args += ["-b:v", format_bitrate(target_bps),
                     "-maxrate", format_bitrate(int(target_bps * 1.25)),
                     "-bufsize", format_bitrate(target_bps * 2)]
        else:
            args += ["-global_quality", str(crf)]
    elif encoder == "h264_amf":
        args += ["-c:v", "h264_amf", "-quality", preset]
        if target_bps:
            args += ["-rc", "vbr_peak", "-b:v", format_bitrate(target_bps),
                     "-maxrate", format_bitrate(int(target_bps * 1.25)),
                     "-bufsize", format_bitrate(target_bps * 2)]
        else:
            args += ["-rc", "cqp", "-qp", str(crf)]
    elif encoder == "h264_vaapi":
        args += ["-c:v", "h264_vaapi"]
        if target_bps:
            args += ["-b:v", format_bitrate(target_bps),
                     "-maxrate", format_bitrate(int(target_bps * 1.25)),
                     "-bufsize", format_bitrate(target_bps * 2)]
        else:
            args += ["-b:v", "5M"]
    else:  # encoder láº¡ -> vá» libx264 cho an toÃ n
        args += ["-c:v", "libx264", "-preset", preset, "-pix_fmt", "yuv420p",
                 "-crf", str(crf if crf is not None else 20)]
    return args


# ---------------------------------------------------------------------------
# Import folder + ghÃ©p cáº·p
# ---------------------------------------------------------------------------
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
STICKER_EXTS = {".png", ".webp"}  # sticker cáº§n kÃªnh alpha


def list_files(folder: Path, exts):
    if not folder or not Path(folder).is_dir():
        return []
    out = [p for p in sorted(Path(folder).iterdir())
           if p.is_file() and p.suffix.lower() in exts]
    return out


def pair_files(videos, others, mode="order", seed=0):
    """
    GhÃ©p tá»«ng video vá»›i 1 file khÃ¡c (áº£nh / sticker) theo thá»© tá»±.
    - order: xáº¿p theo tÃªn file, video 1 <-> áº£nh 1, video 2 <-> áº£nh 2...
    - shuffle: xÃ¡o trá»™n thá»© tá»± file ghÃ©p (seed cá»‘ Ä‘á»‹nh Ä‘á»ƒ láº·p láº¡i Ä‘Æ°á»£c).
    - Náº¿u Ã­t file ghÃ©p hÆ¡n video thÃ¬ láº·p láº¡i tá»« Ä‘áº§u (cÃ³ ghi log á»Ÿ nÆ¡i gá»i).
    Tráº£ vá» list (video, file_ghep | None).
    """
    others = list(others or [])
    if mode == "shuffle" and len(others) > 1:
        rnd = random.Random(seed)
        others = others[:]
        rnd.shuffle(others)
    pairs = []
    for i, v in enumerate(videos):
        o = others[i % len(others)] if others else None
        pairs.append((v, o))
    return pairs


def vf_for_encoder(vf_chain: str, encoder: str) -> str:
    """ThÃªm hwupload cho VAAPI, cÃ¡c encoder khÃ¡c giá»¯ nguyÃªn.
    VAAPI cáº§n format=nv12 TRÆ¯á»šC hwupload, nÃªn Ä‘á»•i format=yuv420p
    thÃ nh format=nv12 thay vÃ¬ xáº¿p 2 filter format liÃªn tiáº¿p."""
    if encoder == "h264_vaapi":
        if "format=yuv420p" in vf_chain:
            return vf_chain.replace("format=yuv420p", "format=nv12,hwupload")
        return vf_chain + ",format=nv12,hwupload"
    return vf_chain


def atempo_chain(speed: float):
    """TÃ¡ch speed thÃ nh chuá»—i atempo (má»—i atempo tá»‘i Ä‘a 2.0)."""
    if speed <= 0:
        raise ValueError("Speed pháº£i > 0.")
    parts, rest = [], float(speed)
    while rest > 2.0:
        parts.append("atempo=2.0")
        rest /= 2.0
    parts.append(f"atempo={rest:.4f}")
    return ",".join(parts)


def validate_params(speed=1.0, video_scale=0.94, image_opacity=0.85,
                    sticker_scale=0.15, quality_mode="source",
                    quality_value="", chunk_seconds=300,
                    video_left=0, video_right=0, video_top=0, video_bottom=0,
                    sticker_left=0, sticker_right=0, sticker_top=0, sticker_bottom=0):
    """
    Kiá»ƒm tra cÃ¡c sá»‘ ngÆ°á»i dÃ¹ng nháº­p TRÆ¯á»šC khi cháº¡y ffmpeg, bÃ¡o lá»—i rÃµ
    rÃ ng báº±ng tiáº¿ng Viá»‡t thay vÃ¬ Ä‘á»ƒ ffmpeg ná»• vá»›i lá»—i khÃ³ hiá»ƒu
    (VD: speed=0 -> setpts=PTS/0.0000, chia cho 0).
    Cháº¥p nháº­n cáº£ sá»‘ vÃ  chuá»—i sá»‘. NÃ©m ValueError khi sai.
    """
    def _num(value, name, example):
        try:
            return float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{name} pháº£i lÃ  sá»‘, VD: {example}. "
                             f"Hiá»‡n táº¡i: {value!r}.")

    def _coord(value, name):
        if value in (None, ""):
            return 0.0
        val = _num(value, name, "20")
        if not (-5000 <= val <= 5000):
            raise ValueError(f"{name} pháº£i tá»« -5000 Ä‘áº¿n 5000 px, hiá»‡n táº¡i: {val}.")
        return val

    speed = _num(speed, "Speed", "1.2")
    if not (0 < speed <= 8):
        raise ValueError(f"Speed pháº£i tá»« 0.01 Ä‘áº¿n 8, hiá»‡n táº¡i: {speed}.")
    video_scale = _num(video_scale, "Tá»‰ lá»‡ video (khung 9:16)", "0.94")
    if not (0 < video_scale <= 1):
        raise ValueError(f"Tá»‰ lá»‡ video pháº£i tá»« 0.01 Ä‘áº¿n 1, hiá»‡n táº¡i: {video_scale}.")
    image_opacity = _num(image_opacity, "Äá»™ má» áº£nh", "0.85")
    if not (0 <= image_opacity <= 1):
        raise ValueError(f"Äá»™ má» áº£nh pháº£i tá»« 0 Ä‘áº¿n 1, hiá»‡n táº¡i: {image_opacity}.")
    sticker_scale = _num(sticker_scale, "Cá»¡ sticker", "0.15")
    if not (0 < sticker_scale <= 1):
        raise ValueError(f"Cá»¡ sticker pháº£i tá»« 0.01 Ä‘áº¿n 1, hiá»‡n táº¡i: {sticker_scale}.")
    chunk_seconds = _num(chunk_seconds, "Äá»™ dÃ i má»—i Ä‘oáº¡n", "300")
    if not (10 <= chunk_seconds <= 3600):
        raise ValueError(f"Äá»™ dÃ i má»—i Ä‘oáº¡n pháº£i tá»« 10 Ä‘áº¿n 3600 giÃ¢y, hiá»‡n táº¡i: {chunk_seconds}.")
    _coord(video_left, "Tá»a Ä‘á»™ Left cá»§a video")
    _coord(video_right, "Tá»a Ä‘á»™ Right cá»§a video")
    _coord(video_top, "Tá»a Ä‘á»™ Top cá»§a video")
    _coord(video_bottom, "Tá»a Ä‘á»™ Bottom cá»§a video")
    _coord(sticker_left, "Tá»a Ä‘á»™ Left cá»§a sticker")
    _coord(sticker_right, "Tá»a Ä‘á»™ Right cá»§a sticker")
    _coord(sticker_top, "Tá»a Ä‘á»™ Top cá»§a sticker")
    _coord(sticker_bottom, "Tá»a Ä‘á»™ Bottom cá»§a sticker")
    if quality_mode == "bitrate":
        if not str(quality_value).strip():
            raise ValueError("Cháº¿ Ä‘á»™ bitrate yÃªu cáº§u nháº­p giÃ¡ trá»‹ (VD: 8M, 4000k).")
        parse_bitrate(quality_value)  # NÃ©m ValueError rÃµ rÃ ng náº¿u sai
    elif quality_mode == "crf" and str(quality_value).strip():
        try:
            c = int(str(quality_value).strip())
            if not (0 <= c <= 51):
                raise ValueError
        except ValueError:
            raise ValueError(f"CRF pháº£i lÃ  sá»‘ nguyÃªn tá»« 0 Ä‘áº¿n 51 (VD: 20). Hiá»‡n táº¡i: {quality_value!r}.")
    return True


def _parse_coord(val) -> int:
    if val in (None, ""):
        return 0
    return int(round(float(val)))


VIDEO_DIR_CYCLE = ("top", "bottom", "left", "right")


def video_direction(index=0):
    """HÆ°á»›ng lá»‡ch cá»§a video thá»© `index` (0-based) khi báº­t Auto Ä‘á»‘i xá»©ng:
    video 1 -> top, 2 -> bottom, 3 -> left, 4 -> right, rá»“i láº·p láº¡i."""
    return VIDEO_DIR_CYCLE[int(index) % len(VIDEO_DIR_CYCLE)]


def alternate_offsets(left=0, right=0, top=0, bottom=0, index=0, enabled=False):
    """
    Auto Ä‘á»‘i xá»©ng 4 hÆ°á»›ng: láº¥y Ä‘á»™ lá»›n lá»‡ch m = max(|left-right|, |top-bottom|)
    ngÆ°á»i dÃ¹ng nháº­p, rá»“i xoay vÃ²ng hÆ°á»›ng lá»‡ch theo tá»«ng video:
    video 1 lá»‡ch LÃŠN m px (top), video 2 lá»‡ch XUá»NG (bottom),
    video 3 lá»‡ch TRÃI (left), video 4 lá»‡ch PHáº¢I (right), rá»“i láº·p láº¡i.
    Tráº£ vá» (left, right, top, bottom) theo quy Æ°á»›c dx = left - right,
    dy = top - bottom (dy < 0: lÃªn, dx < 0: sang trÃ¡i).
    """
    if not enabled:
        return left, right, top, bottom
    m = max(abs(_parse_coord(left) - _parse_coord(right)),
            abs(_parse_coord(top) - _parse_coord(bottom)))
    direction = video_direction(index)
    if direction == "top":
        return 0, 0, -m, 0
    if direction == "bottom":
        return 0, 0, m, 0
    if direction == "left":
        return -m, 0, 0, 0
    return m, 0, 0, 0


def _direction_from_offsets(dx, dy):
    if dx == 0 and dy == 0:
        return None
    if abs(dy) >= abs(dx):
        return "top" if dy < 0 else "bottom"
    return "left" if dx < 0 else "right"


def resolve_video_layout(src_w, src_h, video_scale=0.94,
                         left=0, right=0, top=0, bottom=0,
                         direction=None, margin=15, blur_fill=True,
                         frame_w=None, frame_h=None):
    """
    Bá»‘ cá»¥c "auto co giÃ£n" khi video lá»‡ch vá» 1 hÆ°á»›ng (khÃ´ng cáº¯t video):
      - Video Ä‘Æ°á»£c phÃ³ng Ä‘á»ƒ 2 cáº¡nh ngang trá»¥c vuÃ´ng gÃ³c cÃ¡ch mÃ©p khung `margin` px.
      - Cáº¡nh phÃ­a hÆ°á»›ng lá»‡ch cÃ¡ch mÃ©p <= margin px (tÃ¹y Ä‘á»™ lá»‡ch m).
      - Cáº¡nh Ä‘á»‘i diá»‡n cÃ²n láº¡i khoáº£ng thá»«a lá»›n -> tráº£ vá» `strips` (hÃ¬nh chá»¯ nháº­t
        cáº§n lÃ m má» theo video thay vÃ¬ lá»™ áº£nh ná»n).
    Chá»‰ Ã¡p dá»¥ng khi video Ä‘Ã£ gáº§n láº¥p Ä‘áº§y khung theo Cáº¢ HAI trá»¥c (>= 85%);
    video ngang trong khung dá»c (ná»n lá»™ trÃªn/dÆ°á»›i lÃ  chá»§ Ã½) tráº£ vá» None.
    Tráº£ vá» dict(fg_w, fg_h, x, y, direction, gap_d, leftover, strips) hoáº·c None.
    """
    fw = int(frame_w or FRAME_916_W)
    fh = int(frame_h or FRAME_916_H)
    dx = _parse_coord(left) - _parse_coord(right)
    dy = _parse_coord(top) - _parse_coord(bottom)
    m = max(abs(dx), abs(dy))
    direction = direction or _direction_from_offsets(dx, dy)
    if direction not in VIDEO_DIR_CYCLE or src_w <= 0 or src_h <= 0:
        return None
    ratio0 = min(fw * video_scale / src_w, fh * video_scale / src_h)
    base_w, base_h = src_w * ratio0, src_h * ratio0
    horiz = direction in ("left", "right")
    f_a, f_c = (fw, fh) if horiz else (fh, fw)
    base_a, base_c = (base_w, base_h) if horiz else (base_h, base_w)
    src_a, src_c = (src_w, src_h) if horiz else (src_h, src_w)
    if base_a / f_a < 0.85 or base_c / f_c < 0.85:
        return None

    size_c = f_c - 2 * margin
    size_a = size_c * src_a / src_c
    if size_a > f_a - margin:
        size_a = f_a - margin
        size_c = size_a * src_c / src_a
    size_a = max(2, int(size_a) // 2 * 2)
    size_c = max(2, int(size_c) // 2 * 2)
    gap_total = f_a - size_a
    gap_d = int(max(0, min(margin, gap_total / 2 - m, gap_total)))
    leftover = gap_total - gap_d
    pos_a = gap_d if direction in ("top", "left") else f_a - size_a - gap_d
    pos_c = (f_c - size_c) // 2
    if horiz:
        fg_w, fg_h, x, y = size_a, size_c, pos_a, pos_c
    else:
        fg_w, fg_h, x, y = size_c, size_a, pos_c, pos_a

    strips = []
    if blur_fill and leftover > margin:
        if direction == "top":
            strips.append((0, gap_d + size_a, fw, leftover))
        elif direction == "bottom":
            strips.append((0, 0, fw, leftover))
        elif direction == "left":
            strips.append((gap_d + size_a, 0, leftover, fh))
        else:
            strips.append((0, 0, leftover, fh))
    return {"fg_w": fg_w, "fg_h": fg_h, "x": x, "y": y,
            "direction": direction, "gap_d": gap_d, "leftover": leftover,
            "strips": strips}


def resolve_video_overlay_expr(video_position="center",
                               left=0, right=0, top=0, bottom=0):
    """
    TÃ­nh biá»ƒu thá»©c (x_expr, y_expr) cho FFmpeg overlay video lÃªn khung 9:16.
    - Ngang: cÄƒn theo video_position ('left'/'top-left'/'bottom-left',
      'right'/'top-right'/'bottom-right', hoáº·c giá»¯a) rá»“i cá»™ng (left - right).
    - Dá»c: cÄƒn theo video_position ('top'/'top-left'/'top-right',
      'bottom'/'bottom-left'/'bottom-right', hoáº·c giá»¯a) rá»“i cá»™ng (top - bottom).
    """
    l_px = _parse_coord(left)
    r_px = _parse_coord(right)
    t_px = _parse_coord(top)
    b_px = _parse_coord(bottom)
    dx = l_px - r_px
    dy = t_px - b_px

    pos = (video_position or "center").strip().lower()
    if pos in ("left", "top-left", "bottom-left"):
        base_x = "0"
    elif pos in ("right", "top-right", "bottom-right"):
        base_x = "W-w"
    else:
        base_x = "(W-w)/2"

    if pos in ("top", "top-left", "top-right"):
        base_y = "0"
    elif pos in ("bottom", "bottom-left", "bottom-right"):
        base_y = "H-h"
    else:
        base_y = "(H-h)/2"

    x_expr = f"{base_x}{dx:+d}" if dx else base_x
    y_expr = f"{base_y}{dy:+d}" if dy else base_y
    return x_expr, y_expr


STICKER_CORNER_CYCLE = (
    "top-right",
    "bottom-left",
    "top-left",
    "bottom-right",
)


def resolve_sticker_position(sticker_position="auto-corners", index=0) -> str:
    """
    Tráº£ vá» vá»‹ trÃ­ sticker thá»±c táº¿ cho video thá»© `index` (0-based).
    - Náº¿u sticker_position lÃ  'auto-corners' (hoáº·c 'auto' / '4-corners'),
      tá»± Ä‘á»™ng luÃ¢n chuyá»ƒn qua 4 gÃ³c:
      video 1 -> top-right, video 2 -> bottom-left,
      video 3 -> top-left, video 4 -> bottom-right, rá»“i láº·p láº¡i.
    - NgÆ°á»£c láº¡i giá»¯ nguyÃªn vá»‹ trÃ­ cá»‘ Ä‘á»‹nh ngÆ°á»i dÃ¹ng Ä‘Ã£ chá»n.
    """
    pos = (sticker_position or "auto-corners").strip().lower()
    if pos in ("auto-corners", "auto", "4-corners", "auto_corners"):
        return STICKER_CORNER_CYCLE[int(index) % len(STICKER_CORNER_CYCLE)]
    return pos


def resolve_sticker_overlay_expr(sticker_position="bottom-right",
                                 left=0, right=0, top=0, bottom=0,
                                 default_margin=20, index=0):
    """
    TÃ­nh biá»ƒu thá»©c (x_expr, y_expr) cho FFmpeg overlay sticker.
    - Dá»±a trÃªn vá»‹ trÃ­ gá»‘c (auto-corners, bottom-right, top-right, bottom-left,
      top-left, center, top, bottom, left, right) vá»›i lá» máº·c Ä‘á»‹nh default_margin (20px),
      sau Ä‘Ã³ dá»‹ch theo tá»a Ä‘á»™ (left - right, top - bottom).
    """
    l_px = _parse_coord(left)
    r_px = _parse_coord(right)
    t_px = _parse_coord(top)
    b_px = _parse_coord(bottom)
    dx = l_px - r_px
    dy = t_px - b_px
    m = int(default_margin)

    pos = resolve_sticker_position(sticker_position, index=index)
    base_map = {
        "bottom-right": (f"W-w-{m}", f"H-h-{m}"),
        "top-right": (f"W-w-{m}", f"{m}"),
        "bottom-left": (f"{m}", f"H-h-{m}"),
        "top-left": (f"{m}", f"{m}"),
        "center": ("(W-w)/2", "(H-h)/2"),
        "top": ("(W-w)/2", f"{m}"),
        "bottom": ("(W-w)/2", f"H-h-{m}"),
        "left": (f"{m}", "(H-h)/2"),
        "right": (f"W-w-{m}", "(H-h)/2"),
    }
    base_x, base_y = base_map.get(pos, base_map["bottom-right"])
    x_expr = f"{base_x}{dx:+d}" if dx else base_x
    y_expr = f"{base_y}{dy:+d}" if dy else base_y
    return x_expr, y_expr


# ---------------------------------------------------------------------------
# Filter graph chung â€” mirror + speed + áº£nh + sticker trong 1 láº§n encode
# ---------------------------------------------------------------------------
def build_filter_graph(info: dict, mirror=False, speed=1.0,
                       image=None, image_mode="corner", image_opacity=0.85,
                       sticker=None, sticker_scale=0.15,
                       sticker_position="bottom-right",
                       sticker_left=0, sticker_right=0,
                       sticker_top=0, sticker_bottom=0,
                       encoder="libx264"):
    """
    XÃ¢y filter_complex cho 1 video. Input video lÃ  [0:v]/[0:a],
    áº£nh vÃ  sticker lÃ  cÃ¡c input tiáº¿p theo theo thá»© tá»± thÃªm vÃ o
    (áº£nh trÆ°á»›c, sticker sau â€” xem 05_batch.py).
    Tráº£ vá» (filter_complex, video_out_label, audio_label | None).
    """
    w, h = info["width"], info["height"]
    fps = info["fps"] or 30.0
    parts = []
    if mirror:
        parts.append("hflip")
    if abs(speed - 1.0) > 0.001:
        parts.append(f"setpts=PTS/{speed:.4f}")
        parts.append(f"fps={fps:.2f}")
    vchain = ",".join(parts)
    if vchain:
        vchain += ","
    vchain += "format=yuv420p"
    if encoder == "h264_vaapi":
        vchain = vchain.replace("format=yuv420p", "format=nv12,hwupload")
    filters = [f"[0:v]{vchain}[v0]"]
    cur, img_idx = "[v0]", 1

    if image is not None:
        if image_mode == "full":
            scale = f"scale={w}:{h}"
            x, y = "0", "0"
        elif image_mode == "banner":
            scale = f"scale={w}:{max(2, h // 4)}"
            x, y = "0", "0"
        else:  # corner: áº£nh nhá» gÃ³c pháº£i dÆ°á»›i, rá»™ng 25% video
            scale = f"scale={max(2, w // 4)}:-2"
            x, y = "W-w-20", "H-h-20"
        filters.append(f"[{img_idx}:v]{scale},format=rgba,"
                       f"colorchannelmixer=aa={image_opacity}[img]")
        filters.append(f"{cur}[img]overlay={x}:{y}[v1]")
        cur, img_idx = "[v1]", img_idx + 1

    if sticker is not None:
        sw = max(2, int(w * sticker_scale))
        sx, sy = resolve_sticker_overlay_expr(
            sticker_position,
            left=sticker_left, right=sticker_right,
            top=sticker_top, bottom=sticker_bottom,
        )
        filters.append(f"[{img_idx}:v]scale={sw}:-2,format=rgba[stk]")
        filters.append(f"{cur}[stk]overlay={sx}:{sy}[v2]")
        cur = "[v2]"

    audio_filter = None
    if info.get("has_audio") and abs(speed - 1.0) > 0.001:
        audio_filter = f"[0:a]{atempo_chain(speed)}[aout]"
        filters.append(audio_filter)

    return ";".join(filters), cur, ("[aout]" if audio_filter else None)


# ---------------------------------------------------------------------------
# Khung 9:16 â€” áº£nh lÃ m ná»n, video phá»§ lÃªn trÃªn (nhÆ° áº£nh máº«u CapCut)
# ---------------------------------------------------------------------------
FRAME_916_W, FRAME_916_H = 1080, 1920


def build_916_filter_graph(info: dict, mirror=False, speed=1.0,
                           sticker=None, sticker_scale=0.15,
                           sticker_position="bottom-right",
                           sticker_left=0, sticker_right=0,
                           sticker_top=0, sticker_bottom=0,
                           video_scale=0.94, video_position="center",
                           video_left=0, video_right=0,
                           video_top=0, video_bottom=0,
                           auto_fit_offset=False, auto_fit_margin=15,
                           video_direction=None, auto_blur_fill=True,
                           encoder="libx264", assets_prescaled=False):
    """
    XÃ¢y filter_complex cho khung 9:16 (1080x1920) â€” bá»‘ cá»¥c nhÆ° áº£nh máº«u:
      - Ná»n: áº£nh (input [1:v]) scale láº¥p Ä‘áº§y 1080x1920 rá»“i crop giá»¯a.
        KhÃ´ng cÃ³ áº£nh thÃ¬ input [1:v] lÃ  mÃ u Ä‘en (xem 05_batch.py).
      - Video (input [0:v]): mirror/speed xong, scale vá»«a khung
        1080*video_scale x 1920*video_scale (giá»¯ tá»‰ lá»‡), phá»§ lÃªn ná»n,
        cÄƒn theo video_position vÃ  dá»‹ch theo tá»a Ä‘á»™ left/right/top/bottom.
      - Sticker (input [2:v], náº¿u cÃ³): phá»§ lÃªn trÃªn cÃ¹ng, cÄƒn theo
        sticker_position vÃ  dá»‹ch theo tá»a Ä‘á»™ left/right/top/bottom.
    Tráº£ vá» (filter_complex, video_out_label, audio_label | None).
    """
    fps = info["fps"] or 30.0
    layout = None
    if auto_fit_offset:
        # Video lá»‡ch 1 hÆ°á»›ng: phÃ³ng video (khÃ´ng cáº¯t), 3 cáº¡nh <= margin px,
        # pháº§n thá»«a á»Ÿ cáº¡nh Ä‘á»‘i diá»‡n Ä‘Æ°á»£c lÃ m má» theo chÃ­nh video.
        layout = resolve_video_layout(
            info.get("width", 0), info.get("height", 0), video_scale,
            video_left, video_right, video_top, video_bottom,
            direction=video_direction, margin=auto_fit_margin,
            blur_fill=auto_blur_fill)

    # --- Chuá»—i tiá»n xá»­ lÃ½ video: mirror -> speed ---
    pre = []
    if mirror:
        pre.append("hflip")
    if abs(speed - 1.0) > 0.001:
        pre.append(f"setpts=PTS/{speed:.4f}")
        pre.append(f"fps={fps:.2f}")
    pre_chain = ",".join(pre)
    # Tá»‘i Æ°u: hflip sau scale (láº­t áº£nh Ä‘Ã£ thu nhá», ráº» hÆ¡n láº­t khung gá»‘c 1080p/4K).
    # NhÃ¡nh lÃ m má» dáº£i thá»«a (strips) váº«n láº­t trÆ°á»›c vÃ¬ cáº¯t vÃ¹ng theo khung gá»‘c Ä‘Ã£ láº­t.
    timing_chain = ",".join(p for p in pre if p != "hflip")
    flip_tail = ",hflip" if mirror else ""
    fmt_tail = ",format=nv12,hwupload" if encoder == "h264_vaapi" else ",format=yuv420p"

    bg_label = "[bg]"
    if layout is None:
        box_w = max(2, int(FRAME_916_W * video_scale))
        box_h = max(2, int(FRAME_916_H * video_scale))
        scale_f = f"scale={box_w}:{box_h}:force_original_aspect_ratio=decrease"
        vchain = (timing_chain + "," if timing_chain else "") + scale_f + flip_tail + fmt_tail
        filters = [f"[0:v]{vchain}[vfg]"]
    else:
        strips = layout["strips"]
        scale_f = f"scale={layout['fg_w']}:{layout['fg_h']}"
        if strips:
            head = f"[0:v]{pre_chain}," if pre_chain else "[0:v]"
            filters = [f"{head}split=2[vfgin][vbgin]",
                       f"[vfgin]{scale_f}{fmt_tail}[vfg]"]
            sx0, sy0, sw0, sh0 = strips[0]
            cw, ch = FRAME_916_W // 8, FRAME_916_H // 8
            cx, cy = sx0 * cw // FRAME_916_W, sy0 * ch // FRAME_916_H
            cw2 = max(2, min(cw - cx, -(-sw0 * cw // FRAME_916_W)))
            ch2 = max(2, min(ch - cy, -(-sh0 * ch // FRAME_916_H)))
            blur_r = max(1, min(6, min(sw0, sh0) // 4 - 1))
            # Láº¥y Ä‘Ãºng vÃ¹ng video tÆ°Æ¡ng á»©ng vá»›i dáº£i thá»«a, phÃ³ng lÃªn + lÃ m má»
            filters.append(
                f"[vbgin]scale={cw}:{ch}:force_original_aspect_ratio=increase,"
                f"crop={cw}:{ch},crop={cw2}:{ch2}:{cx}:{cy},"
                f"scale={sw0}:{sh0}:flags=bicubic,boxblur={blur_r}:2,format=yuv420p[strip]")
        else:
            vchain = (timing_chain + "," if timing_chain else "") + scale_f + flip_tail + fmt_tail
            filters = [f"[0:v]{vchain}[vfg]"]

    # --- Ná»n: áº£nh láº¥p Ä‘áº§y 1080x1920 (crop giá»¯a) ---
    if assets_prescaled:
        # áº¢nh ná»n Ä‘Ã£ scale/crop sáºµn Ä‘Ãºng 1080x1920 (prescale_asset) -> chá»‰ Ä‘á»•i mÃ u
        filters.append("[1:v]format=yuv420p[bg]")
    else:
        filters.append(f"[1:v]scale={FRAME_916_W}:{FRAME_916_H}:"
                       f"force_original_aspect_ratio=increase,"
                       f"crop={FRAME_916_W}:{FRAME_916_H},format=yuv420p[bg]")

    # --- Phá»§ video lÃªn ná»n ---
    if layout is None:
        vx, vy = resolve_video_overlay_expr(
            video_position,
            left=video_left, right=video_right,
            top=video_top, bottom=video_bottom,
        )
    else:
        vx, vy = str(layout["x"]), str(layout["y"])
        if layout["strips"]:
            sx0, sy0, _, _ = layout["strips"][0]
            filters.append(f"[bg][strip]overlay={sx0}:{sy0}[bgb]")
            bg_label = "[bgb]"
    filters.append(f"{bg_label}[vfg]overlay={vx}:{vy}[v1]")
    cur = "[v1]"

    # --- Sticker lÃªn trÃªn cÃ¹ng (tÃ­nh theo khung 1080x1920) ---
    if sticker is not None:
        sw = max(2, int(FRAME_916_W * sticker_scale))
        sx, sy = resolve_sticker_overlay_expr(
            sticker_position,
            left=sticker_left, right=sticker_right,
            top=sticker_top, bottom=sticker_bottom,
        )
        if assets_prescaled:
            filters.append("[2:v]format=yuva420p[stk]")
        else:
            filters.append(f"[2:v]scale={sw}:-2,format=rgba[stk]")
        filters.append(f"{cur}[stk]overlay={sx}:{sy}[v2]")
        cur = "[v2]"

    audio_filter = None
    if info.get("has_audio") and abs(speed - 1.0) > 0.001:
        audio_filter = f"[0:a]{atempo_chain(speed)}[aout]"
        filters.append(audio_filter)

    return ";".join(filters), cur, ("[aout]" if audio_filter else None)

