from __future__ import annotations

import logging
import os
from datetime import datetime

from sqlmodel import Session, select

from app.media.camera_stream import LOCAL_CAMERA_ID
from app.core.config import LOCAL_CAMERA_NAME
from app.core.database import engine
from app.models import Camera, ViolenceEvent
from app.media.recorder import THUMB_DIR
from app.core.timeutil import utcnow

log = logging.getLogger(__name__)


def camera_name(cam_id: str) -> str:
  if cam_id == LOCAL_CAMERA_ID:
    return LOCAL_CAMERA_NAME
  try:
    with Session(engine) as s:
      cam = s.get(Camera, cam_id)
      if cam:
        return cam.name
  except Exception:
    log.exception("Gagal membaca nama kamera")
  return cam_id


def open_event(cam_id: str, peak: float) -> int | None:
  try:
    with Session(engine) as s:
      ev = ViolenceEvent(camera_id=cam_id, started_at=utcnow(), peak_prob=peak)
      s.add(ev)
      s.commit()
      s.refresh(ev)
      event_id = ev.id
    log.warning("ALARM kekerasan di kamera %s (P=%.2f)", cam_id, peak)
    return event_id
  except Exception:
    log.exception("Gagal menyimpan event")
    return None


def update_peak(event_id: int, peak: float) -> bool:
  try:
    with Session(engine) as s:
      ev = s.get(ViolenceEvent, event_id)
      if ev is None:
        return False
      ev.peak_prob = peak
      s.add(ev)
      s.commit()
      return True
  except Exception:
    log.exception("Gagal update event")
    return False


def close_event(event_id: int, peak: float) -> tuple[datetime, datetime] | None:
  try:
    with Session(engine) as s:
      ev = s.get(ViolenceEvent, event_id)
      if ev is None:
        return None
      ev.ended_at, ev.peak_prob = utcnow(), peak
      s.add(ev)
      s.commit()
      return ev.started_at, ev.ended_at
  except Exception:
    log.exception("Gagal menutup event")
    return None


def close_stale_events() -> None:
  try:
    with Session(engine) as s:
      for ev in s.exec(select(ViolenceEvent).where(ViolenceEvent.ended_at == None)):
        ev.ended_at = utcnow()
        s.add(ev)
      s.commit()
  except Exception:
    log.exception("Gagal membersihkan event lama")


def save_thumbnail(cam_id: str, event_id: int, jpeg: bytes) -> None:
  try:
    d = os.path.join(THUMB_DIR, cam_id)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f"{event_id}.jpg"), "wb") as f:
      f.write(jpeg)
  except Exception:
    log.exception("Gagal menyimpan thumbnail")
