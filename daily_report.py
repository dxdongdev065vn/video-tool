#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
daily_report.py — Theo dõi & xuất báo cáo số lượng video render thực tế theo ngày.
=================================================================================
- Lưu log theo từng ngày tại %APPDATA%\\VideoTool\\daily_reports\\render_YYYY-MM-DD.json
- Chỉ giữ log tối đa 3 ngày gần nhất trong AppData, các file cũ hơn tự động xóa.
- Hỗ trợ xuất báo cáo ra file .txt hoặc .csv (UTF-8 BOM để mở Excel không lỗi font).
"""

import csv
import datetime as _dt
import json
import os
import threading
from pathlib import Path

RETENTION_DAYS = 3
_LOCK = threading.Lock()


def get_report_dir(report_dir=None) -> Path:
    """Trả về thư mục lưu báo cáo ngày trong AppData (tự tạo nếu chưa có)."""
    if report_dir is not None:
        p = Path(report_dir)
    else:
        base = (
            os.environ.get("APPDATA")
            or os.environ.get("LOCALAPPDATA")
            or str(Path.home())
        )
        p = Path(base) / "VideoTool" / "daily_reports"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _parse_report_date(path: Path):
    """Đọc ngày YYYY-MM-DD từ tên file render_YYYY-MM-DD.json."""
    stem = path.stem
    if not stem.startswith("render_"):
        return None
    try:
        return _dt.date.fromisoformat(stem[len("render_"):])
    except ValueError:
        return None


def cleanup_old_reports(report_dir=None, today=None, retention_days=RETENTION_DAYS) -> int:
    """Xóa các file log cũ hơn retention_days (mặc định giữ 3 ngày trong AppData)."""
    rdir = get_report_dir(report_dir)
    ref_day = today or _dt.date.today()
    removed = 0
    for f in rdir.glob("render_*.json"):
        fdate = _parse_report_date(f)
        if fdate is None:
            continue
        if (ref_day - fdate).days >= int(retention_days):
            try:
                f.unlink(missing_ok=True)
                removed += 1
            except OSError:
                pass
    return removed


def _empty_day_data(date_str: str) -> dict:
    return {
        "date": date_str,
        "rendered_count": 0,
        "failed_count": 0,
        "total_elapsed_sec": 0.0,
        "total_size_bytes": 0,
        "entries": [],
    }


def _load_day_data(path: Path, date_str: str) -> dict:
    if not path.is_file():
        return _empty_day_data(date_str)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return _empty_day_data(date_str)
        base = _empty_day_data(date_str)
        base.update(data)
        if not isinstance(base.get("entries"), list):
            base["entries"] = []
        return base
    except (OSError, json.JSONDecodeError):
        return _empty_day_data(date_str)


def _save_day_data(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def record_rendered_video(
    source_video: str,
    output_path: str = "",
    status: str = "success",
    elapsed_sec: float = 0.0,
    size_bytes: int = 0,
    error: str = "",
    report_dir=None,
    now=None,
) -> dict:
    """
    Ghi nhận 1 video đã render vào log ngày hiện tại trong AppData.
    status='success' mới được tính vào rendered_count (số video render thực tế).
    """
    cur_dt = now or _dt.datetime.now()
    day = cur_dt.date()
    date_str = day.isoformat()

    with _LOCK:
        rdir = get_report_dir(report_dir)
        cleanup_old_reports(report_dir=rdir, today=day)
        fpath = rdir / f"render_{date_str}.json"
        data = _load_day_data(fpath, date_str)
        entry = {
            "time": cur_dt.strftime("%H:%M:%S"),
            "source": Path(source_video).name if source_video else "",
            "output": str(output_path or ""),
            "status": status,
            "elapsed_sec": round(float(elapsed_sec or 0.0), 2),
            "size_bytes": int(size_bytes or 0),
        }
        if error:
            entry["error"] = str(error)
        data["entries"].append(entry)
        if status == "success":
            data["rendered_count"] = int(data.get("rendered_count", 0)) + 1
            data["total_elapsed_sec"] = round(
                float(data.get("total_elapsed_sec", 0.0)) + float(elapsed_sec or 0.0), 2
            )
            data["total_size_bytes"] = int(data.get("total_size_bytes", 0)) + int(size_bytes or 0)
        elif status == "failed":
            data["failed_count"] = int(data.get("failed_count", 0)) + 1
        _save_day_data(fpath, data)
        return data


def get_daily_summary(date_str=None, report_dir=None, today=None) -> dict:
    """Đọc thống kê render của 1 ngày (mặc định hôm nay), đồng thời dọn log > 3 ngày."""
    ref_day = today or _dt.date.today()
    target_str = date_str or ref_day.isoformat()
    with _LOCK:
        rdir = get_report_dir(report_dir)
        cleanup_old_reports(report_dir=rdir, today=ref_day)
        fpath = rdir / f"render_{target_str}.json"
        return _load_day_data(fpath, target_str)


def list_recent_summaries(days: int = RETENTION_DAYS, report_dir=None, today=None) -> list:
    """Trả về danh sách báo cáo tối đa `days` ngày gần nhất (mới nhất trước)."""
    ref_day = today or _dt.date.today()
    with _LOCK:
        rdir = get_report_dir(report_dir)
        cleanup_old_reports(report_dir=rdir, today=ref_day, retention_days=days)
        out = []
        for offset in range(int(days)):
            d = (ref_day - _dt.timedelta(days=offset)).isoformat()
            fpath = rdir / f"render_{d}.json"
            out.append(_load_day_data(fpath, d))
        return out


def _fmt_size(size_bytes: int) -> str:
    mb = (size_bytes or 0) / (1024 * 1024)
    if mb >= 1024:
        return f"{mb / 1024:.2f} GB"
    return f"{mb:.1f} MB"


def _fmt_duration(sec: float) -> str:
    sec = int(round(float(sec or 0)))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}h {m:02d}m {s:02d}s"
    if m > 0:
        return f"{m}m {s:02d}s"
    return f"{s}s"


def format_report_text(summary: dict, recent_summaries=None) -> str:
    """Tạo nội dung báo cáo dạng text tiếng Việt để hiển thị hoặc xuất .txt."""
    lines = [
        f"BÁO CÁO RENDER VIDEO THỰC TẾ — NGÀY {summary.get('date', '')}",
        "=" * 64,
        f"Số video render thành công : {summary.get('rendered_count', 0)}",
        f"Số video lỗi               : {summary.get('failed_count', 0)}",
        f"Tổng dung lượng đầu ra     : {_fmt_size(summary.get('total_size_bytes', 0))}",
        f"Tổng thời gian render      : {_fmt_duration(summary.get('total_elapsed_sec', 0))}",
        "",
    ]
    if recent_summaries:
        lines.append("Tổng hợp 3 ngày gần nhất (lưu trong AppData):")
        for day_sum in recent_summaries:
            lines.append(
                f"  - {day_sum.get('date')}: {day_sum.get('rendered_count', 0)} video thành công"
                f", {day_sum.get('failed_count', 0)} lỗi"
                f" ({_fmt_size(day_sum.get('total_size_bytes', 0))})"
            )
        lines.append("")

    entries = summary.get("entries") or []
    lines.append(f"Chi tiết các video trong ngày ({len(entries)} lượt):")
    lines.append("-" * 64)
    if not entries:
        lines.append("  (Chưa có video nào được render trong ngày này.)")
    else:
        for idx, e in enumerate(entries, start=1):
            st = "Thành công" if e.get("status") == "success" else f"Lỗi ({e.get('error', '')})"
            lines.append(
                f"{idx:3d}. [{e.get('time', '')}] {e.get('source', '')} | {st} | "
                f"{_fmt_duration(e.get('elapsed_sec', 0))} | {_fmt_size(e.get('size_bytes', 0))}"
            )
            if e.get("output"):
                lines.append(f"     -> {e.get('output')}")
    return "\n".join(lines) + "\n"


def export_daily_report(dest_path, date_str=None, report_dir=None, today=None) -> Path:
    """Xuất báo cáo ngày ra file .txt hoặc .csv."""
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    summary = get_daily_summary(date_str=date_str, report_dir=report_dir, today=today)
    recent = list_recent_summaries(days=RETENTION_DAYS, report_dir=report_dir, today=today)

    if dest.suffix.lower() == ".csv":
        with dest.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["Ngày", "Thời gian", "Video nguồn", "File đầu ra", "Trạng thái", "Thời gian render (s)", "Dung lượng (bytes)", "Lỗi"])
            for e in summary.get("entries") or []:
                writer.writerow([
                    summary.get("date", ""),
                    e.get("time", ""),
                    e.get("source", ""),
                    e.get("output", ""),
                    e.get("status", ""),
                    e.get("elapsed_sec", 0),
                    e.get("size_bytes", 0),
                    e.get("error", ""),
                ])
            writer.writerow([])
            writer.writerow(["Tổng video thành công", summary.get("rendered_count", 0)])
            writer.writerow(["Tổng video lỗi", summary.get("failed_count", 0)])
            writer.writerow(["Tổng dung lượng (bytes)", summary.get("total_size_bytes", 0)])
            writer.writerow(["Tổng thời gian render (s)", summary.get("total_elapsed_sec", 0)])
    else:
        dest.write_text(format_report_text(summary, recent), encoding="utf-8")
    return dest
