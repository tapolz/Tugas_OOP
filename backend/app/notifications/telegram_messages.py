from __future__ import annotations

import html
from datetime import datetime, timezone, tzinfo
from functools import lru_cache

from app.core.config import TELEGRAM_TZ

_HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
_BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
_ZONA = {7: "WIB", 8: "WITA", 9: "WIT"}


@lru_cache(maxsize=1)
def _tz() -> tzinfo | None:
  try:
    from zoneinfo import ZoneInfo
    return ZoneInfo(TELEGRAM_TZ)
  except Exception:
    return None


def _local(utc_naive: datetime) -> datetime:
  return utc_naive.replace(tzinfo=timezone.utc).astimezone(_tz())


def _zone_label(dt: datetime) -> str:
  offset = dt.utcoffset()
  if offset is None:
    return ""
  hours = offset.total_seconds() / 3600
  if hours in (7, 8, 9):
    return _ZONA[int(hours)]
  return f"UTC{hours:+g}"


def _fmt_dur(seconds: float) -> str:
  s = max(0, round(seconds))
  h, s = divmod(s, 3600)
  m, s = divmod(s, 60)
  if h:
    return f"{h} jam {m} menit"
  if m:
    return f"{m} menit {s} detik"
  return f"{s} detik"


def start_caption(cam_name: str, started_at: datetime, prob: float) -> str:
  dt = _local(started_at)
  return "\n".join([
    f"<b>Kekerasan terdeteksi di {html.escape(cam_name)}</b>",
    f"{_HARI[dt.weekday()]}, {dt.day} {_BULAN[dt.month - 1]} {dt.year} "
    f"pukul {dt:%H:%M:%S} {_zone_label(dt)}",
    f"Tingkat keyakinan: {prob * 100:.0f}%",
  ])


def end_text(cam_name: str, started_at: datetime, ended_at: datetime) -> str:
  a, b = _local(started_at), _local(ended_at)
  return "\n".join([
    f"<b>Kejadian di {html.escape(cam_name)} selesai</b>",
    f"Berlangsung {_fmt_dur((ended_at - started_at).total_seconds())} "
    f"({a:%H:%M:%S} - {b:%H:%M:%S} {_zone_label(b)})",
  ])
