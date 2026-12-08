from __future__ import annotations

import logging
import os
import queue
import threading
import time
from datetime import datetime, timedelta

import cv2
import numpy as np

from app.config import REC_SEG_SEC

log = logging.getLogger(__name__)

QUEUE_MAX = 150
FPS_PROBE_FRAMES = 15
FPS_MIN, FPS_MAX = 5.0, 60.0
DROP_LOG_INTERVAL_S = 5.0

Item = tuple[float, np.ndarray]


def _clamp_fps(fps: float) -> float:
  return min(max(fps, FPS_MIN), FPS_MAX)


class SegmentRecorder:
  def __init__(self, record_dir: str, default_fps: float) -> None:
    self._dir = record_dir
    self._default_fps = float(default_fps)

    self._q: queue.Queue[Item | None] = queue.Queue(maxsize=QUEUE_MAX)
    self._thread = threading.Thread(target=self._run, daemon=True, name="recorder")
    self._dropped = 0
    self._last_drop_log = 0.0

    self._fourcc = cv2.VideoWriter.fourcc(*"mp4v")
    self._writer: cv2.VideoWriter | None = None
    self._fps = 0.0
    self._seg_start = 0.0
    self._seg_frames = 0
    self._pending: list[Item] = []

  def start(self) -> None:
    self._thread.start()

  def push(self, now: float, frame: np.ndarray) -> None:
    """Hanya titip frame ke antrean, tidak menyentuh disk."""
    try:
      self._q.put_nowait((now, frame))
    except queue.Full:
      self._dropped += 1
      if now - self._last_drop_log > DROP_LOG_INTERVAL_S:
        log.warning(
          "Antrean rekam penuh, %d frame dibuang (disk/encoder lambat)", self._dropped
        )
        self._last_drop_log = now

  def stop(self) -> None:
    try:
      self._q.put(None, timeout=2.0)
    except queue.Full:
      try:
        while True:
          self._q.get_nowait()
      except queue.Empty:
        pass
      self._q.put(None)
    self._thread.join(timeout=5.0)

  def _run(self) -> None:
    while True:
      item = self._q.get()
      if item is None:
        break
      t, frame = item
      if self._writer is None:
        self._open_first_segment(t, frame)
      else:
        self._write(t, frame)

    if self._writer is None and self._pending:
      self._fps = self._default_fps
      self._begin_segment(self._pending)
      self._pending = []
    if self._writer is not None:
      self._writer.release()

  def _open_first_segment(self, t: float, frame: np.ndarray) -> None:
    self._pending.append((t, frame))
    if len(self._pending) < FPS_PROBE_FRAMES:
      return
    span = self._pending[-1][0] - self._pending[0][0]
    fps = (len(self._pending) - 1) / span if span > 0 else self._default_fps
    self._fps = _clamp_fps(fps)
    batch, self._pending = self._pending, []
    self._begin_segment(batch)

  def _begin_segment(self, batch: list[Item]) -> None:
    first_t, first_frame = batch[0]
    h, w = first_frame.shape[:2]
    self._writer = self._open_writer(first_t, (w, h))
    self._seg_start, self._seg_frames = first_t, 0
    for _, f in batch:
      self._writer.write(f)
      self._seg_frames += 1

  def _write(self, t: float, frame: np.ndarray) -> None:
    assert self._writer is not None
    if t - self._seg_start >= REC_SEG_SEC:
      self._rotate(t, frame)
    self._writer.write(frame)
    self._seg_frames += 1

  def _rotate(self, t: float, frame: np.ndarray) -> None:
    assert self._writer is not None
    self._writer.release()
    span = t - self._seg_start
    if span > 0 and self._seg_frames > 1:
      self._fps = _clamp_fps(self._seg_frames / span)
    h, w = frame.shape[:2]
    self._writer = self._open_writer(t, (w, h))
    self._seg_start, self._seg_frames = t, 0

  def _open_writer(self, first_t: float, size: tuple[int, int]) -> cv2.VideoWriter:
    os.makedirs(self._dir, exist_ok=True)
    start_dt = datetime.now() - timedelta(seconds=time.monotonic() - first_t)
    path = os.path.join(self._dir, start_dt.strftime("%Y%m%d_%H%M%S") + ".mp4")
    writer = cv2.VideoWriter(path, self._fourcc, self._fps, size)
    if writer.isOpened():
      log.info("Rekam segmen baru: %s (%.1f fps)", os.path.abspath(path), self._fps)
    else:
      log.error("Gagal membuka file rekaman %s", path)
    return writer