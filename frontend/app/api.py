from __future__ import annotations

import json
import queue
import threading
import time
import traceback
from datetime import datetime, timezone
from typing import Any, Callable

import requests

from config import API_BASE

_session = requests.Session()
NETWORK_MSG = "Tidak bisa terhubung ke server. Pastikan backend aktif."


class ApiError(Exception):
  def __init__(self, message: str, status: int = 0):
    super().__init__(message)
    self.status = status


def _detail(res: requests.Response) -> str | None:
  try:
    body = res.json()
  except ValueError:
    return None
  d = (body.get("detail") or body.get("message")) if isinstance(body, dict) else None
  return d if isinstance(d, str) else None


def request(method: str, path: str, *, timeout: float = 15, **kw) -> requests.Response:
  try:
    res = _session.request(method, f"{API_BASE}{path}", timeout=timeout, **kw)
  except requests.RequestException:
    raise ApiError(NETWORK_MSG)
  if not res.ok:
    raise ApiError(_detail(res) or f"HTTP {res.status_code} dari {path.split('?')[0]}", res.status_code)
  return res


def list_cameras(include_local: bool = False) -> list[dict]:
  q = "?include_local=true" if include_local else ""
  return request("GET", f"/api/cameras{q}").json()


def create_camera(payload: dict) -> dict:
  return request("POST", "/api/cameras", json=payload).json()


def delete_camera(camera_id: str) -> None:
  request("DELETE", f"/api/cameras/{camera_id}")


def stream_url(camera_id: str) -> str:
  return f"{API_BASE}/api/cameras/{camera_id}/stream"


def fetch_history(limit: int = 200) -> list[dict]:
  return request("GET", f"/api/detection/history?limit={limit}").json()


def fetch_recording_ranges(camera_id: str) -> list[dict]:
  return request("GET", "/api/detection/recordings", params={"camera_id": camera_id}).json()


def iso_utc(dt: datetime) -> str:
  return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def download_recording_clip(camera_id: str, start: datetime, end: datetime, dest: str) -> None:
  params = {"camera_id": camera_id, "start": iso_utc(start), "end": iso_utc(end)}
  res = request("GET", "/api/detection/recordings/play", params=params, timeout=180, stream=True)
  _save(res, dest)


def download_file(url: str, dest: str) -> None:
  try:
    res = _session.get(url, stream=True, timeout=120)
  except requests.RequestException:
    raise ApiError(NETWORK_MSG)
  if not res.ok:
    raise ApiError(_detail(res) or f"HTTP {res.status_code}", res.status_code)
  _save(res, dest)


def fetch_bytes(url: str) -> bytes:
  try:
    res = _session.get(url, timeout=15)
  except requests.RequestException:
    raise ApiError(NETWORK_MSG)
  if not res.ok:
    raise ApiError(f"HTTP {res.status_code}", res.status_code)
  return res.content


def _save(res: requests.Response, dest: str) -> None:
  with res, open(dest, "wb") as f:
    for chunk in res.iter_content(chunk_size=64 * 1024):
      f.write(chunk)


class MjpegStream:
  def __init__(self, url: str):
    self.url = url
    self.latest: bytes | None = None
    self.seq = 0
    self.last_ts = 0.0
    self._stop = threading.Event()
    self._thread = threading.Thread(target=self._run, daemon=True)

  def start(self) -> None:
    self._thread.start()

  def stop(self) -> None:
    self._stop.set()

  def _run(self) -> None:
    while not self._stop.is_set():
      try:
        with _session.get(self.url, stream=True, timeout=(5, 6)) as r:
          r.raise_for_status()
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
              del buf[: b + 2]
      except Exception:
        pass
      self._stop.wait(2)


class DetectionClient:
  def __init__(self):
    self.states: dict[str, dict] = {}
    self.connected = False
    self._stop = threading.Event()
    self._thread: threading.Thread | None = None

  def start(self) -> None:
    if self._thread and self._thread.is_alive():
      return
    self._stop.clear()
    self._thread = threading.Thread(target=self._run, daemon=True)
    self._thread.start()

  def stop(self) -> None:
    self._stop.set()
    self.connected = False

  def _run(self) -> None:
    url = f"{API_BASE}/api/detection/stream"
    while not self._stop.is_set():
      try:
        with _session.get(url, stream=True, timeout=(5, 40),
                          headers={"Accept": "text/event-stream"}) as r:
          r.raise_for_status()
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
    if event == "snapshot":
      self.states = msg
    else:
      cid = msg.pop("camera_id", None)
      if cid:
        self.states[cid] = msg


_q: "queue.Queue[tuple[Callable | None, Any]]" = queue.Queue()


def run_bg(fn: Callable[[], Any], ok: Callable[[Any], None] | None = None,
           err: Callable[[Exception], None] | None = None) -> None:
  def work():
    try:
      res = fn()
    except Exception as e:
      _q.put((err, e))
    else:
      _q.put((ok, res))
  threading.Thread(target=work, daemon=True).start()


def pump(root) -> None:
  try:
    while True:
      cb, arg = _q.get_nowait()
      if cb:
          try:
            cb(arg)
          except Exception:
            traceback.print_exc()
  except queue.Empty:
    pass
  root.after(30, pump, root)