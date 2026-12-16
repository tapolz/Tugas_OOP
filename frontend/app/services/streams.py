from __future__ import annotations

import io
import json
import threading
import time
from collections import deque
from typing import Any

import requests
from PIL import Image

from config.settings import API_BASE, DEFAULT_THRESHOLD, PROB_HISTORY_MAX
from services.client import _auth_headers, _notify_unauthorized, _session

class MjpegStream:
  def __init__(self, url: str):
    self.url = url
    self.latest: bytes | None = None
    self.seq = 0
    self.last_ts = 0.0
    self.failed = False
    self._stop = threading.Event()
    self._thread = threading.Thread(target=self._run, daemon=True)

  def start(self) -> None:
    self._thread.start()

  def stop(self) -> None:
    self._stop.set()

  def _run(self) -> None:
    while not self._stop.is_set():
      try:
        with _session.get(self.url, stream=True, timeout=(5, 6), headers=_auth_headers()) as r:
          if r.status_code == 401:
            _notify_unauthorized("Sesi berakhir. Silakan login kembali.")
            return
          r.raise_for_status()
          self.failed = False
          buf = bytearray()
          for chunk in r.iter_content(chunk_size=None):
            if self._stop.is_set():
              return
            buf += chunk
            while True:
              a = buf.find(b"\xff\xd8")
              if a < 0:
                buf.clear()
                break
              b = buf.find(b"\xff\xd9", a + 2)
              if b < 0:
                del buf[:a]
                break
              self.latest = bytes(buf[a : b + 2])
              self.seq += 1
              self.last_ts = time.monotonic()
              self.failed = False
              del buf[: b + 2]
      except Exception:
        self.failed = True
      self._stop.wait(2)


class DetectionClient:

  def __init__(self, max_points: int = PROB_HISTORY_MAX):
    self.max_points = max_points
    self.states: dict[str, dict] = {}
    self.history: dict[str, deque[dict]] = {}
    self.threshold: float = DEFAULT_THRESHOLD
    self.connected = False
    self.disabled = False
    self._data_lock = threading.Lock()
    self._stop = threading.Event()
    self._thread: threading.Thread | None = None

  def start(self) -> None:
    if self._thread and self._thread.is_alive():
      return
    self._stop.clear()
    self.disabled = False
    self._thread = threading.Thread(target=self._run, daemon=True)
    self._thread.start()

  def stop(self) -> None:
    self._stop.set()
    self.connected = False

  def get_state(self, camera_id: str) -> dict | None:
    with self._data_lock:
      st = self.states.get(camera_id)
      return dict(st) if st else None

  def get_history(self, camera_id: str) -> list[dict]:
    with self._data_lock:
      buf = self.history.get(camera_id)
      return list(buf) if buf else []

  def _record(self, cid: str, msg: dict) -> None:
    prob = msg.get("prob")
    thr = msg.get("threshold")
    if isinstance(thr, (int, float)):
      self.threshold = float(thr)
    if prob is None:
      return
    buf = self.history.setdefault(cid, deque(maxlen=self.max_points))
    sample = {
      "ts": time.monotonic(),
      "prob": float(prob),
      "alarm": bool(msg.get("alarm")),
      "threshold": float(thr) if isinstance(thr, (int, float)) else self.threshold,
      "latency_ms": msg.get("latency_ms"),
      "updated_at": msg.get("updated_at"),
    }
    if buf and sample["updated_at"] and buf[-1].get("updated_at") == sample["updated_at"]:
      return
    buf.append(sample)

  def _run(self) -> None:
    url = f"{API_BASE}/api/detection/stream"
    while not self._stop.is_set():
      try:
        headers = _auth_headers({"Accept": "text/event-stream"})
        with _session.get(url, stream=True, timeout=(5, 40), headers=headers) as r:
          if r.status_code == 401:
            _notify_unauthorized("Sesi berakhir. Silakan login kembali.")
            return
          if r.status_code == 503:
            self.disabled = True
            self.connected = False
            self._stop.wait(10)
            continue
          r.raise_for_status()
          self.disabled = False
          self.connected = True
          buf = ""
          for chunk in r.iter_content(chunk_size=None):
            if self._stop.is_set():
              return
            buf += chunk.decode("utf-8", "ignore").replace("\r\n", "\n")
            while "\n\n" in buf:
              block, buf = buf.split("\n\n", 1)
              self._handle(block)
      except Exception:
        pass
      self.connected = False
      self._stop.wait(3)

  def _handle(self, block: str) -> None:
    event, data = "message", []
    for line in block.split("\n"):
      if line.startswith("event:"):
        event = line[6:].strip()
      elif line.startswith("data:"):
        data.append(line[5:].strip())
    if not data:
      return
    try:
      msg = json.loads("\n".join(data))
    except ValueError:
      return
    with self._data_lock:
      if event == "snapshot" and isinstance(msg, dict):
        self.states = dict(msg)
        for cid, st in msg.items():
          if isinstance(st, dict):
            self._record(cid, st)
      elif isinstance(msg, dict):
        cid = msg.pop("camera_id", None)
        if cid:
          self.states[cid] = msg
          self._record(cid, msg)
