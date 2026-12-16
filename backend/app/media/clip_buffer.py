from __future__ import annotations

import threading
import time
from collections import deque
from typing import NamedTuple

import cv2
import numpy as np

from app.core.config import SNAP_ENABLED, SNAP_FRAME, SNAP_MAX_W, SNAP_QUALITY
from app.detection.violence_preprocess import N_FRAMES, SRC_FPS, WINDOW_SEC, prepare_frame

RING_FRAMES = SRC_FPS * (WINDOW_SEC + 1)
MIN_FILL_RATIO = 0.9


class Entry(NamedTuple):
  ts: float
  frame: np.ndarray
  snapshot: bytes | None


def encode_snapshot(frame_bgr: np.ndarray) -> bytes | None:
  h, w = frame_bgr.shape[:2]
  if w > SNAP_MAX_W:
    frame_bgr = cv2.resize(
      frame_bgr, (SNAP_MAX_W, round(h * SNAP_MAX_W / w)), interpolation=cv2.INTER_AREA
    )
  ok, buf = cv2.imencode(".jpg", frame_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), SNAP_QUALITY])
  return buf.tobytes() if ok else None


class ClipBuffer:
  def __init__(self) -> None:
    self._items: deque[Entry] = deque(maxlen=RING_FRAMES)
    self._lock = threading.Lock()
    self._last_push_ts = 0.0

  def push(self, now: float, frame_bgr: np.ndarray) -> None:
    if now - self._last_push_ts < 1.0 / SRC_FPS - 0.005:
      return
    self._last_push_ts = now
    entry = Entry(
      ts=now,
      frame=prepare_frame(frame_bgr),
      snapshot=encode_snapshot(frame_bgr) if SNAP_ENABLED else None,
    )
    with self._lock:
      self._items.append(entry)

  def clear(self) -> None:
    with self._lock:
      self._items.clear()
    self._last_push_ts = 0.0

  def get_clip(
    self, window: float = WINDOW_SEC, max_age: float = 2.0
  ) -> tuple[float, np.ndarray, bytes | None] | None:
    with self._lock:
      items = list(self._items)
    if len(items) < 2:
      return None

    ts = np.fromiter((e.ts for e in items), dtype=np.float64, count=len(items))
    end = float(ts[-1])
    if time.monotonic() - end > max_age:
      return None
    if end - ts[0] < window * MIN_FILL_RATIO:
      return None

    targets = np.linspace(end - window, end, N_FRAMES)
    idx = np.abs(ts[None, :] - targets[:, None]).argmin(axis=1)
    snap_pos = min(max(SNAP_FRAME, 1), N_FRAMES) - 1
    return end, np.stack([items[i].frame for i in idx]), items[idx[snap_pos]].snapshot
