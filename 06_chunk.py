#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
06_chunk.py â€” CHá»¨C NÄ‚NG RIÃŠNG 6: Xá»­ lÃ½ video dÃ i theo tá»«ng Ä‘oáº¡n rá»“i ghÃ©p láº¡i
=============================================================================
DÃ nh cho video dÃ i (< 3GB, 1 tiáº¿ng trá»Ÿ lÃªn). Quy trÃ¬nh 3 bÆ°á»›c:

  1. Cáº®T ÄOáº N: ffmpeg -f segment -c copy cáº¯t video gá»‘c thÃ nh tá»«ng Ä‘oáº¡n
     (máº·c Ä‘á»‹nh 300s/Ä‘oáº¡n, cáº¯t táº¡i keyframe nÃªn Ä‘oáº¡n thá»±c táº¿ dÃ i hÆ¡n
     1 chÃºt). BÆ°á»›c nÃ y chá»‰ copy, khÃ´ng encode láº¡i nÃªn ráº¥t nhanh.
  2. Xá»¬ LÃ Tá»ªNG ÄOáº N: má»—i Ä‘oáº¡n Ä‘Æ°á»£c xá»­ lÃ½ nhÆ° 1 video riÃªng báº±ng Ä‘Ãºng
     hÃ m process_one_video cá»§a 05_batch.py (mirror -> speed -> áº£nh ->
     sticker -> H.264 .mp4, khung 9:16 náº¿u báº­t) nÃªn cháº¥t lÆ°á»£ng vÃ  bá»‘ cá»¥c
     giá»‘ng há»‡t Ä‘Æ°á»ng xá»­ lÃ½ 1 láº§n. Äoáº¡n nÃ o Ä‘Ã£ xá»­ lÃ½ xong rá»“i thÃ¬ Bá»Ž QUA
     (tiáº¿p tá»¥c dá»Ÿ dang) â€” há»ng giá»¯a chá»«ng chá»‰ lÃ m láº¡i Ä‘Ãºng Ä‘oáº¡n Ä‘Ã³.
  3. GHÃ‰P Láº I: ffmpeg concat (copy, khÃ´ng encode láº¡i) ná»‘i cÃ¡c Ä‘oáº¡n Ä‘Ã£
     xá»­ lÃ½ thÃ nh video hoÃ n chá»‰nh, +faststart Ä‘á»ƒ má»Ÿ nhanh.

ThÆ° má»¥c lÃ m viá»‡c: <thÆ° má»¥c ra>/<tÃªn video>_chunks/ â€” chá»©a cÃ¡c Ä‘oáº¡n gá»‘c
(segNNN.mp4), cÃ¡c Ä‘oáº¡n Ä‘Ã£ xá»­ lÃ½ (segNNN_done.mp4) vÃ  file concat.txt.
GhÃ©p xong thÃ¬ tá»± xÃ³a (trá»« khi --keep-chunks). Muá»‘n lÃ m láº¡i tá»« Ä‘áº§u thÃ¬
táº¯t resume (hoáº·c xÃ³a thÆ° má»¥c _chunks rá»“i cháº¡y láº¡i).

LÆ¯U Ã á»” ÄÄ¨A: lÃºc Ä‘ang lÃ m, tool cáº§n chá»— trá»‘ng khoáº£ng 2 láº§n dung lÆ°á»£ng
video gá»‘c (Ä‘oáº¡n gá»‘c + Ä‘oáº¡n Ä‘Ã£ xá»­ lÃ½ + file hoÃ n chá»‰nh). GhÃ©p xong thÃ¬
Ä‘oáº¡n táº¡m bá»‹ xÃ³a, chá»‰ cÃ²n file hoÃ n chá»‰nh.

Cháº¡y Ä‘á»™c láº­p (1 video dÃ i):
    python 06_chunk.py --video video_dai.mp4 -o video_dai_done.mp4 --images ./anh --stickers ./sticker
    python 06_chunk.py --video video_dai.mp4 -o video_dai_done.mp4 --chunk-seconds 600 --no-resume
    python 06_chunk.py --video video_dai.mp4 -o video_dai_done.mp4 --keep-chunks --dry-run
"""
import argparse
import importlib.util
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import (check_ffmpeg, get_info, print_info,
                    run, validate_params)

BASE = Path(__file__).parent


def load_tool(filename: str, func_name: str):
    """Náº¡p 1 file tool theo Ä‘Æ°á»ng dáº«n (tÃªn file báº¯t Ä‘áº§u báº±ng sá»‘ nÃªn pháº£i
    dÃ¹ng importlib thay vÃ¬ import thÆ°á»ng)."""
    path = BASE / filename
    spec = importlib.util.spec_from_file_location(filename.replace(".py", ""), path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return getattr(mod, func_name)


def split_video(video, segment_seconds, work_dir, log=print):
    """
    Cáº¯t video gá»‘c thÃ nh tá»«ng Ä‘oáº¡n báº±ng segment muxer (copy, khÃ´ng encode).
    Cáº¯t táº¡i keyframe nÃªn Ä‘oáº¡n thá»±c táº¿ cÃ³ thá»ƒ dÃ i hÆ¡n segment_seconds 1 chÃºt.
    Tráº£ vá» list Path cÃ¡c Ä‘oáº¡n theo thá»© tá»±. XÃ³a Ä‘oáº¡n gá»‘c cÅ© trÆ°á»›c khi cáº¯t.
    """
    check_ffmpeg()
    video, work_dir = Path(video), Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    # Chá»‰ xÃ³a Ä‘oáº¡n Gá»C cÅ© (segNNN.mp4), giá»¯ láº¡i Ä‘oáº¡n ÄÃƒ Xá»¬ LÃ (segNNN_done.mp4)
    # Ä‘á»ƒ láº§n cháº¡y sau váº«n tiáº¿p tá»¥c Ä‘Æ°á»£c.
    for old in work_dir.glob("seg*.mp4"):
        if not old.name.endswith("_done.mp4"):
            old.unlink(missing_ok=True)
    pattern = work_dir / "seg%03d.mp4"
    cmd = ["ffmpeg", "-y", "-i", str(video),
           "-f", "segment", "-segment_time", str(int(segment_seconds)),
           "-segment_format", "mp4", "-reset_timestamps", "1",
           "-c", "copy", "-map", "0", str(pattern)]
    log(f"[CHUNK] Cáº¯t {video.name} thÃ nh Ä‘oáº¡n {int(segment_seconds)}s (copy, khÃ´ng encode)...")
    run(cmd, dry_run=False, log=log)
    segs = sorted(work_dir.glob("seg*.mp4"))
    segs = [s for s in segs if not s.name.endswith("_done.mp4")]
    if not segs:
        raise RuntimeError(f"KhÃ´ng cáº¯t Ä‘Æ°á»£c Ä‘oáº¡n nÃ o tá»« {video.name}.")
    for s in segs:
        si = get_info(s)
        log(f"[CHUNK]   {s.name}: {si['duration']:.1f}s")
    return segs


def process_video_chunked(video, img, stk, out,
                          mirror=True, speed=1.2,
                          image_on=True, image_mode="corner", image_opacity=0.85,
                          sticker_on=True, sticker_scale=0.15,
                          sticker_position="bottom-right",
                          sticker_left=0, sticker_right=0,
                          sticker_top=0, sticker_bottom=0,
                          frame_916=True, video_scale=0.94, video_position="center",
                          video_left=0, video_right=0,
                          video_top=0, video_bottom=0,
                          auto_fit_offset=False, auto_fit_margin=15,
                          video_direction=None, auto_blur_fill=True,
                          enc="libx264", quality_mode="source", quality_value="",
                          preset="medium", threads=4,
                          chunk_seconds=300, resume=True, keep_chunks=False,
                          dry_run=False, log=print, info=None, progress=None,
                          process_one=None):
    """
    Xá»­ lÃ½ 1 video dÃ i theo tá»«ng Ä‘oáº¡n rá»“i ghÃ©p láº¡i thÃ nh video hoÃ n chá»‰nh.
    img/stk lÃ  Path hoáº·c None. out lÃ  file mp4 hoÃ n chá»‰nh.
    Tráº£ vá» Ä‘Æ°á»ng dáº«n file output.
    """
    check_ffmpeg()
    validate_params(speed=speed, video_scale=video_scale,
                    image_opacity=image_opacity, sticker_scale=sticker_scale,
                    quality_mode=quality_mode, quality_value=quality_value,
                    chunk_seconds=chunk_seconds,
                    video_left=video_left, video_right=video_right,
                    video_top=video_top, video_bottom=video_bottom,
                    sticker_left=sticker_left, sticker_right=sticker_right,
                    sticker_top=sticker_top, sticker_bottom=sticker_bottom)
    video, out = Path(video), Path(out)
    if info is None:
        info = print_info(video, log=log)
    # info Ä‘Ã£ cÃ³ sáºµn thÃ¬ nÆ¡i gá»i (05_batch.py) Ä‘Ã£ ghi dÃ²ng [INFO].
    # Tá»± quÃ©t GPU khi encoder cÃ²n lÃ  "auto" (VD: gá»i qua video_processor
    # chunk mÃ  khÃ´ng quÃ©t trÆ°á»›c) â€” náº¿u khÃ´ng, encode_args sáº½ rÆ¡i vá»
    # nhÃ¡nh dá»± phÃ²ng vÃ  bá» qua bitrate Ä‘Ã£ chá»n.
    if enc == "auto":
        from gpu_detect import detect_gpu
        det = detect_gpu() if not dry_run else None
        enc = det["encoder"] if det else "libx264"
        preset = preset or (det["preset"] if det else "medium")
        threads = threads or (det["threads"] if det else 4)
        log(f"[GPU] {det['gpu'] if det else '(dry-run, chÆ°a quÃ©t)'} | Encoder: {enc} "
            f"(preset {preset}, threads {threads})")
    # Encoder Ä‘Ã£ chá»n tay nhÆ°ng thiáº¿u preset/threads (VD CLI chunk) -> máº·c Ä‘á»‹nh.
    preset = preset or ("medium" if enc in ("libx264", "h264_nvenc", "h264_qsv")
                        else "balanced" if enc == "h264_amf" else "medium")
    threads = threads or 4
    total_out = (info["duration"] or 0) / speed if speed else (info["duration"] or 0)
    log(f"[CHUNK] {video.name}: gá»‘c {info['duration']:.1f}s "
        f"({info['duration']/60:.1f} phÃºt) -> ra ~{total_out:.0f}s "
        f"({total_out/60:.1f} phÃºt), chia Ä‘oáº¡n {int(chunk_seconds)}s.")
    if dry_run:
        log(f"(dry-run) Sáº½ chia {video.name} thÃ nh Ä‘oáº¡n {int(chunk_seconds)}s, "
            f"xá»­ lÃ½ tá»«ng Ä‘oáº¡n rá»“i ghÃ©p láº¡i -> {out.name}")
        return out

    work_dir = out.parent / f"{out.stem}_chunks"
    work_dir.mkdir(parents=True, exist_ok=True)

    # --- BÆ°á»›c 1: cáº¯t Ä‘oáº¡n (nhanh, copy) ---
    segs = split_video(video, chunk_seconds, work_dir, log=log)
    if progress:
        progress(3)
    log(f"[CHUNK] CÃ³ {len(segs)} Ä‘oáº¡n, xá»­ lÃ½ tá»«ng Ä‘oáº¡n...")

    # --- BÆ°á»›c 2: xá»­ lÃ½ tá»«ng Ä‘oáº¡n (Ä‘oáº¡n xong rá»“i thÃ¬ bá» qua khi resume) ---
    process_one = process_one or load_tool("05_batch.py", "process_one_video")
    seg_outs = []
    for i, seg in enumerate(segs, start=1):
        seg_out = work_dir / f"{seg.stem}_done.mp4"
        if resume and seg_out.exists() and seg_out.stat().st_size > 0:
            try:
                si = get_info(seg_out)
                if si["duration"] > 0:
                    log(f"[CHUNK] Äoáº¡n {i}/{len(segs)} Ä‘Ã£ cÃ³ ({seg_out.name}, "
                        f"{si['duration']:.1f}s) â€” bá» qua, khÃ´ng lÃ m láº¡i.")
                    seg_outs.append(seg_out)
                    if progress:
                        progress(3 + int(i / len(segs) * 94))
                    continue
            except Exception:
                pass  # File Ä‘oáº¡n há»ng thÃ¬ xá»­ lÃ½ láº¡i
        log(f"[CHUNK] --- Äoáº¡n {i}/{len(segs)}: {seg.name} ---")
        seg_info = print_info(seg, log=log)
        # Giá»¯ bitrate má»¥c tiÃªu cá»§a video gá»‘c cho tá»«ng Ä‘oáº¡n: Ä‘oáº¡n nhiá»u cáº£nh tÄ©nh
        # hoáº·c khÃ´ng Ä‘á»c Ä‘Æ°á»£c stream bit_rate sáº½ khÃ´ng bá»‹ tá»¥t bitrate xuá»‘ng tháº¥p.
        if info.get("bitrate"):
            seg_info["bitrate"] = info["bitrate"]
        segment_progress = None
        if progress:
            segment_progress = lambda pct, n=i: progress(
                3 + int(((n - 1) + pct / 100) / len(segs) * 94)
            )
        process_one(seg, img, stk, seg_out,
                    mirror=mirror, speed=speed,
                    image_on=image_on, image_mode=image_mode,
                    image_opacity=image_opacity,
                    sticker_on=sticker_on, sticker_scale=sticker_scale,
                    sticker_position=sticker_position,
                    sticker_left=sticker_left, sticker_right=sticker_right,
                    sticker_top=sticker_top, sticker_bottom=sticker_bottom,
                    frame_916=frame_916, video_scale=video_scale,
                    video_position=video_position,
                    video_left=video_left, video_right=video_right,
                    video_top=video_top, video_bottom=video_bottom,
                    auto_fit_offset=auto_fit_offset, auto_fit_margin=auto_fit_margin,
                    video_direction=video_direction, auto_blur_fill=auto_blur_fill,
                    enc=enc, quality_mode=quality_mode,
                    quality_value=quality_value,
                    preset=preset, threads=threads, info=seg_info, log=log,
                    progress=segment_progress)
        seg_outs.append(seg_out)

    # --- BÆ°á»›c 3: ghÃ©p láº¡i (concat copy, khÃ´ng encode láº¡i) ---
    list_path = work_dir / "concat.txt"
    lines = []
    for p in seg_outs:
        # ÄÆ°á»ng dáº«n tuyá»‡t Ä‘á»‘i, dáº¥u / Ä‘á»ƒ cháº¡y Ä‘Æ°á»£c cáº£ trÃªn Windows
        ap = str(p.resolve()).replace("\\", "/").replace("'", "'\\''")
        lines.append(f"file '{ap}'\n")
    list_path.write_text("".join(lines), encoding="utf-8")
    log(f"[CHUNK] GhÃ©p {len(seg_outs)} Ä‘oáº¡n láº¡i (concat, khÃ´ng encode láº¡i)...")
    if progress:
        progress(98)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0",
           "-i", str(list_path), "-c", "copy",
           "-movflags", "+faststart", str(out)]
    run(cmd, dry_run=False, log=log)
    print_info(out, log=log)

    # --- Dá»n Ä‘oáº¡n táº¡m ---
    if not keep_chunks:
        for p in work_dir.glob("seg*.mp4"):
            p.unlink(missing_ok=True)
        list_path.unlink(missing_ok=True)
        try:
            work_dir.rmdir()
        except OSError:
            pass
        log(f"[CHUNK] ÄÃ£ xÃ³a thÆ° má»¥c Ä‘oáº¡n táº¡m {work_dir.name}/.")
    else:
        log(f"[CHUNK] Giá»¯ láº¡i thÆ° má»¥c Ä‘oáº¡n táº¡m: {work_dir}")
    if progress:
        progress(100)
    log(f"[XONG] GhÃ©p xong {len(seg_outs)} Ä‘oáº¡n -> {out} ({out.stat().st_size/1024:.0f} KB)")
    return out


def main():
    p = argparse.ArgumentParser(description="6. Xá»­ lÃ½ 1 video dÃ i theo tá»«ng Ä‘oáº¡n rá»“i ghÃ©p láº¡i")
    p.add_argument("--video", required=True, help="1 file video dÃ i")
    p.add_argument("-o", "--output", required=True, help="File mp4 hoÃ n chá»‰nh")
    p.add_argument("--images", default="", help="ThÆ° má»¥c chá»©a áº£nh ghÃ©p (láº¥y áº£nh Ä‘áº§u tiÃªn)")
    p.add_argument("--stickers", default="", help="ThÆ° má»¥c chá»©a sticker (láº¥y sticker Ä‘áº§u tiÃªn)")
    p.add_argument("--no-mirror", dest="mirror", action="store_false")
    p.add_argument("--mirror", dest="mirror", action="store_true")
    p.add_argument("--speed", type=float, default=1.2)
    p.add_argument("--no-image", dest="image_on", action="store_false")
    p.add_argument("--image-on", dest="image_on", action="store_true")
    p.add_argument("--image-mode", default="corner", choices=["corner", "full", "banner"])
    p.add_argument("--image-opacity", type=float, default=0.85)
    p.add_argument("--no-sticker", dest="sticker_on", action="store_false")
    p.add_argument("--sticker-on", dest="sticker_on", action="store_true")
    p.add_argument("--sticker-scale", type=float, default=0.15)
    p.add_argument("--sticker-position", default="auto-corners",
                   choices=["auto-corners", "bottom-right", "top-right", "bottom-left", "top-left",
                            "center", "top", "bottom", "left", "right"])
    p.add_argument("--sticker-left", type=float, default=0)
    p.add_argument("--sticker-right", type=float, default=0)
    p.add_argument("--sticker-top", type=float, default=0)
    p.add_argument("--sticker-bottom", type=float, default=0)
    p.add_argument("--no-frame-916", dest="frame_916", action="store_false")
    p.add_argument("--frame-916", dest="frame_916", action="store_true")
    p.add_argument("--video-scale", type=float, default=0.94)
    p.add_argument("--video-position", default="center",
                   choices=["center", "top", "bottom", "left", "right",
                            "top-left", "top-right", "bottom-left", "bottom-right"])
    p.add_argument("--video-left", type=float, default=0)
    p.add_argument("--video-right", type=float, default=0)
    p.add_argument("--video-top", type=float, default=0)
    p.add_argument("--video-bottom", type=float, default=0)
    p.add_argument("--auto-alt-offset", action="store_true",
                   help="Auto Ä‘á»‘i xá»©ng: video cháºµn Ä‘áº£o hÆ°á»›ng lá»‡ch left<->right, top<->bottom")
    p.add_argument("--auto-fit-offset", action="store_true",
                   help="Video lá»‡ch tÃ¢m thÃ¬ tá»± phÃ³ng Ä‘á»ƒ ná»n chá»‰ lá»™ tá»‘i Ä‘a --auto-fit-margin px")
    p.add_argument("--auto-fit-margin", type=float, default=15)
    p.add_argument("--encoder", default="auto")
    p.add_argument("--quality-mode", default="source",
                   choices=["source", "bitrate", "crf"])
    p.add_argument("--quality-value", default="")
    p.add_argument("--preset", default=None)
    p.add_argument("--threads", type=int, default=None)
    p.add_argument("--chunk-seconds", type=int, default=300)
    p.add_argument("--no-resume", dest="resume", action="store_false")
    p.add_argument("--resume", dest="resume", action="store_true")
    p.add_argument("--keep-chunks", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(mirror=True, image_on=True, sticker_on=True, frame_916=True,
                   resume=True)
    a = p.parse_args()

    from common import IMAGE_EXTS, STICKER_EXTS, list_files
    from gpu_detect import detect_gpu
    img = None
    if a.images:
        imgs = list_files(a.images, IMAGE_EXTS)
        img = imgs[0] if imgs else None
    stk = None
    if a.stickers:
        stks = list_files(a.stickers, STICKER_EXTS)
        stk = stks[0] if stks else None
    det = detect_gpu() if (a.encoder == "auto" and not a.dry_run) else None
    enc = det["encoder"] if det else (a.encoder if a.encoder != "auto" else "libx264")
    preset = a.preset or (det["preset"] if det else "medium")
    threads = a.threads or (det["threads"] if det else 4)
    process_video_chunked(
        Path(a.video), img, stk, Path(a.output),
        mirror=a.mirror, speed=a.speed,
        image_on=a.image_on, image_mode=a.image_mode, image_opacity=a.image_opacity,
        sticker_on=a.sticker_on, sticker_scale=a.sticker_scale,
        sticker_position=a.sticker_position,
        sticker_left=a.sticker_left, sticker_right=a.sticker_right,
        sticker_top=a.sticker_top, sticker_bottom=a.sticker_bottom,
        frame_916=a.frame_916, video_scale=a.video_scale,
        video_position=a.video_position,
        video_left=a.video_left, video_right=a.video_right,
        video_top=a.video_top, video_bottom=a.video_bottom,
        auto_fit_offset=a.auto_fit_offset, auto_fit_margin=a.auto_fit_margin,
        enc=enc, quality_mode=a.quality_mode, quality_value=a.quality_value,
        preset=preset, threads=threads,
        chunk_seconds=a.chunk_seconds, resume=a.resume,
        keep_chunks=a.keep_chunks, dry_run=a.dry_run)


if __name__ == "__main__":
    main()
