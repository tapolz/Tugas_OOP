from __future__ import annotations

from datetime import datetime, timezone

_MONTHS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def parse_iso(iso: str) -> datetime:
  dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
  if dt.tzinfo is None:
    dt = dt.replace(tzinfo=timezone.utc)
  return dt.astimezone()


def fmt_date(iso: str | None) -> str:
  if not iso:
    return "Belum pernah"
  d = parse_iso(iso)
  return f"{d.day} {_MONTHS[d.month - 1]} {d.year} {d:%H.%M}"


def fmt_dt(dt: datetime) -> str:
  return f"{dt.day} {_MONTHS[dt.month - 1]} {dt.year} {dt:%H.%M}"


def fmt_relative_date(iso: str | None) -> str:
  if not iso:
    return "Belum pernah"
  d = parse_iso(iso)
  now = datetime.now().astimezone()
  diff = (now - d).total_seconds()
  if diff < 60:
    return "Baru saja"
  if diff < 3600:
    return f"{int(diff // 60)} menit lalu"
  if d.date() == now.date():
    return f"Hari ini {d:%H.%M}"
  if (now.date() - d.date()).days == 1:
    return f"Kemarin {d:%H.%M}"
  return fmt_dt(d)


def fmt_duration(sec: int) -> str:
  m = sec // 60
  return f"{m}m {sec % 60}d" if m > 0 else f"{sec}d"


def fmt_clock(sec: float) -> str:
  sec = max(0, int(sec))
  return f"{sec // 60:02d}:{sec % 60:02d}"


def fmt_dec(v: float) -> str:
  return f"{v:.2f}".replace(".", ",")


def pct(v: float | None) -> int:
  return round((v or 0) * 100)


def initials(name: str) -> str:
  parts = [p for p in name.strip().split() if p]
  if not parts:
    return "?"
  if len(parts) == 1:
    return parts[0][:2].upper()
  return (parts[0][0] + parts[-1][0]).upper()
