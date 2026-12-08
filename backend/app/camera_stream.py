from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass

import cv2
import numpy as np

from app.clip_buffer import ClipBuffer
from app.recorder import REC_DIR
from app.segment_recorder import SegmentRecorder
from app.violence_preprocess import SRC_FPS, WINDOW_SEC

os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")

log = logging.getLogger(__name__)

LOCAL_CAMERA_ID = "local"

OPEN_TIMEOUT_MS = 5000
READ_TIMEOUT_MS = 5000
READ_FAIL_LIMIT_S = 1.5
STALL_TIMEOUT_S = 4.0
RECONNECT_DELAY_S = 2.0
STREAM_PREFIXES = ("rtsp://", "rtsps://", "http://", "https://")


@dataclass
class _Heartbeat:
  last: float


class CameraStream:
  def __init__(
    self,
    source: int | str,
    connect_mode: str = "while_watched",
    fps: int = 30,
    jpeg_quality: int = 70,
    width: int = 1280,
    height: int = 720,
    record_dir: str | None = None,
  ):
    self.source = source
    self.connect_mode = connect_mode
    self.fps = fps
    self.jpeg_quality = jpeg_quality
    self.width = width
    self.height = height
    self.record_dir = record_dir
    self._lock = threading.Lock()
    self._viewers = 0
    self._stop_evt = threading.Event()
    self._stop_evt.set()
    self._thread: threading.Thread | None = None
    self._frame: bytes | None = None
    self._frame_id = 0
    self._has_signal = False
    self._clips = ClipBuffer()
    self._recorder: SegmentRecorder | None = None

  @property
  def _is_file(self) -> bool:
    """Sumber berupa file video (untuk uji), bukan kamera/stream jaringan."""
    return isinstance(self.source, str) and not self.source.lower().startswith(STREAM_PREFIXES)

  @property
  def has_signal(self) -> bool:
    return self._has_signal

  def _ensure_running_locked(self) -> None:
    if self._thread and self._thread.is_alive() and not self._stop_evt.is_set():
      return
    old = self._thread
    self._stop_evt.set()
    if old and old.is_alive():
      old.join(timeout=3.0)
    self._stop_evt = threading.Event()
    self._thread = threading.Thread(
      target=self._capture_loop, args=(self._stop_evt,), daemon=True
    )
    self._thread.start()

  def start_background(self) -> None:
    with self._lock:
      self._ensure_running_locked()

  def add_viewer(self) -> None:
    with self._lock:
      self._viewers += 1
      self._ensure_running_locked()

  def remove_viewer(self) -> None:
    with self._lock:
      self._viewers = max(0, self._viewers - 1)
      if self._viewers == 0:
        self._frame = None
        if self.connect_mode != "always":
          self._stop_evt.set()

  def stop(self) -> None:
    with self._lock:
      self._viewers = 0
      self._stop_evt.set()
      thread = self._thread
    if thread and thread.is_alive():
      thread.join(timeout=10.0)

  def get_frame(self) -> tuple[int, bytes | None]:
    return self._frame_id, self._frame

  def get_clip(
    self, window: float = WINDOW_SEC, max_age: float = 2.0
  ) -> tuple[float, np.ndarray, bytes | None] | None:
    return self._clips.get_clip(window, max_age)

  def _open_capture(self) -> cv2.VideoCapture:
    if isinstance(self.source, int):
      cap = cv2.VideoCapture(self.source, cv2.CAP_DSHOW)
      cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter.fourcc(*"MJPG"))
      cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
      cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
      cap.set(cv2.CAP_PROP_FPS, self.fps)
      cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
      return cap
    if self._is_file:
      return cv2.VideoCapture(self.source)
    return cv2.VideoCapture(
      self.source,
      cv2.CAP_FFMPEG,
      [
        cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, OPEN_TIMEOUT_MS,
        cv2.CAP_PROP_READ_TIMEOUT_MSEC, READ_TIMEOUT_MS,
      ],
    )

  def _is_current(self, stop: threading.Event) -> bool:
    return self._stop_evt is stop

  def _capture_loop(self, stop: threading.Event) -> None:
    while not stop.is_set():
      cap = self._open_capture()
      if cap.isOpened():
        self._run_session(cap, stop)
      else:
        log.warning("Kamera %s gagal dibuka, coba lagi", self.source)
        if self._is_current(stop):
          self._has_signal = False
        cap.release()
      stop.wait(RECONNECT_DELAY_S)

    if self._is_current(stop):
      self._frame = None
      self._has_signal = False
      self._clips.clear()

  def _run_session(self, cap: cv2.VideoCapture, stop: threading.Event) -> None:
    heartbeat = _Heartbeat(time.monotonic())
    done = threading.Event()
    threading.Thread(
      target=self._watchdog, args=(cap, stop, done, heartbeat), daemon=True
    ).start()
    self._start_recorder()

    try:
      self._read_frames(cap, stop, heartbeat)
    finally:
      done.set()
      cap.release()
      self._stop_recorder()
      if self._is_current(stop):
        self._has_signal = False
        self._clips.clear()

  def _read_frames(
    self, cap: cv2.VideoCapture, stop: threading.Event, heartbeat: _Heartbeat
  ) -> None:
    file_dt = 1.0 / (cap.get(cv2.CAP_PROP_FPS) or SRC_FPS) if self._is_file else 0.0
    next_t = time.monotonic()
    last_ok = next_t

    while not stop.is_set():
      ok, frame = cap.read()
      now = time.monotonic()
      if not ok or frame is None:
        if self._is_file:
          return
        if now - last_ok > READ_FAIL_LIMIT_S:
          log.warning("Gagal baca frame >%.1fs, reconnect", READ_FAIL_LIMIT_S)
          return
        stop.wait(0.01)
        continue

      last_ok = heartbeat.last = now
      self._has_signal = True
      self._clips.push(now, frame)
      if self._recorder:
        self._recorder.push(now, frame)
      if self._viewers > 0:
        self._publish_frame(frame)

      if file_dt:
        next_t += file_dt
        delay = next_t - time.monotonic()
        if delay > 0:
          stop.wait(delay)
        else:
          next_t = time.monotonic()

  def _publish_frame(self, frame: np.ndarray) -> None:
    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), self.jpeg_quality])
    if ok:
      self._frame = buf.tobytes()
      self._frame_id += 1

  def _watchdog(
    self,
    cap: cv2.VideoCapture,
    stop: threading.Event,
    done: threading.Event,
    heartbeat: _Heartbeat,
  ) -> None:
    while not done.wait(1.0):
      if stop.is_set():
        return
      if time.monotonic() - heartbeat.last > STALL_TIMEOUT_S:
        log.error("Capture macet >%.0fs, paksa release kamera", STALL_TIMEOUT_S)
        cap.release()
        return

  def _start_recorder(self) -> None:
    if not self.record_dir:
      return
    recorder = SegmentRecorder(self.record_dir, default_fps=self.fps)
    recorder.start()
    self._recorder = recorder

  def _stop_recorder(self) -> None:
    recorder, self._recorder = self._recorder, None
    if recorder:
      recorder.stop()


class StreamRegistry:
  def __init__(self):
    self._lock = threading.Lock()
    self._streams: dict[str, CameraStream] = {
      LOCAL_CAMERA_ID: CameraStream(
        source=0,
        connect_mode="always",
        width=640,
        height=480,
        jpeg_quality=70,
        record_dir=os.path.join(REC_DIR, LOCAL_CAMERA_ID),
      )
    }

  def get(self, camera_id: str) -> CameraStream | None:
    with self._lock:
      return self._streams.get(camera_id)

  def items(self) -> list[tuple[str, CameraStream]]:
    with self._lock:
      return list(self._streams.items())

  def get_or_create(
    self,
    camera_id: str,
    source: int | str,
    connect_mode: str = "while_watched",
  ) -> CameraStream:
    with self._lock:
      stream = self._streams.get(camera_id)
      if stream is None:
        stream = CameraStream(source=source, connect_mode=connect_mode)
        self._streams[camera_id] = stream
    if connect_mode == "always":
      stream.start_background()
    return stream

  def remove(self, camera_id: str) -> None:
    with self._lock:
      stream = self._streams.pop(camera_id, None)
    if stream:
      stream.stop()

  def stop_all(self) -> None:
    with self._lock:
      streams = list(self._streams.values())
      self._streams.clear()
    for stream in streams:
      stream.stop()


stream_registry = StreamRegistry()