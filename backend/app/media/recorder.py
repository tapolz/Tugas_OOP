import logging
import os
import shutil
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone

from app.core.config import REC_SEG_SEC

log = logging.getLogger(__name__)

REC_DIR = "recordings"
CLIP_DIR = "clips"
THUMB_DIR = "thumbs"

RTSP_SEG_SEC = 60
SEG_EXTS = (".ts", ".mp4")
FMT = "%Y%m%d_%H%M%S"
KEEP_HOURS = 72

COVERAGE_GAP_TOLERANCE_S = 5
CUT_DELAY_S = 5.0
SEGMENT_CLOSE_GRACE_S = 15


def _rec_dir(cam_id: str) -> str:
  return os.path.join(REC_DIR, cam_id)


def _to_utc_naive(local_dt: datetime) -> datetime:
  return local_dt.astimezone(timezone.utc).replace(tzinfo=None)


class Recorder:
  def __init__(self):
    self._procs: dict[str, tuple[subprocess.Popen, str]] = {}
    self._lock = threading.Lock()

  def start(self, cam_id: str, rtsp_url: str) -> None:
    with self._lock:
      if cam_id in self._procs and self._procs[cam_id][0].poll() is None:
        return
      out_dir = _rec_dir(cam_id)
      os.makedirs(out_dir, exist_ok=True)
      proc = subprocess.Popen(self._ffmpeg_command(rtsp_url, out_dir), stdin=subprocess.DEVNULL)
      self._procs[cam_id] = (proc, rtsp_url)
      log.info("Perekam %s dimulai", cam_id)

  @staticmethod
  def _ffmpeg_command(rtsp_url: str, out_dir: str) -> list[str]:
    return [
      "ffmpeg", "-loglevel", "error",
      "-rtsp_transport", "tcp", "-i", rtsp_url,
      "-c", "copy", "-an",
      "-f", "segment", "-segment_time", str(RTSP_SEG_SEC),
      "-reset_timestamps", "1", "-strftime", "1",
      os.path.join(out_dir, "%Y%m%d_%H%M%S.ts"),
    ]

  def ensure_alive(self) -> None:
    with self._lock:
      items = list(self._procs.items())
    for cam_id, (proc, url) in items:
      if proc.poll() is not None:
        log.warning("Perekam %s mati, mulai ulang", cam_id)
        with self._lock:
          self._procs.pop(cam_id, None)
        self.start(cam_id, url)

  def stop_all(self) -> None:
    with self._lock:
      procs = list(self._procs.values())
      self._procs.clear()
    for proc, _ in procs:
      proc.terminate()
    for proc, _ in procs:
      try:
        proc.wait(timeout=5)
      except subprocess.TimeoutExpired:
        proc.kill()


recorder = Recorder()


def _seg_len(path: str) -> int:
  return REC_SEG_SEC if path.endswith(".mp4") else RTSP_SEG_SEC


def _segments(cam_id: str) -> list[tuple[datetime, str]]:
  d = _rec_dir(cam_id)
  if not os.path.isdir(d):
    return []
  out: list[tuple[datetime, str]] = []
  for f in sorted(os.listdir(d)):
    stem, ext = os.path.splitext(f)
    if ext not in SEG_EXTS:
      continue
    try:
      start = _to_utc_naive(datetime.strptime(stem, FMT))
    except ValueError:
      continue
    out.append((start, os.path.join(d, f)))
  return out


def coverage(cam_id: str) -> list[tuple[datetime, datetime]]:
  out: list[list[datetime]] = []
  for start, path in _segments(cam_id):
    end = start + timedelta(seconds=_seg_len(path))
    if out and (start - out[-1][1]).total_seconds() <= COVERAGE_GAP_TOLERANCE_S:
      out[-1][1] = max(out[-1][1], end)
    else:
      out.append([start, end])
  return [(a, b) for a, b in out]


def _pick_segments(cam_id: str, t_start: datetime, t_end: datetime) -> list[tuple[datetime, str]]:
  segs = _segments(cam_id)
  picked = []
  for i, (start, path) in enumerate(segs):
    end = segs[i + 1][0] if i + 1 < len(segs) else start + timedelta(seconds=_seg_len(path))
    if end > t_start and start < t_end:
      picked.append((start, path))
  return picked


def _write_concat_list(list_path: str, paths: list[str]) -> None:
  with open(list_path, "w") as f:
    for p in paths:
      f.write("file '{}'\n".format(os.path.abspath(p).replace("\\", "/")))


def _cut_command(
  list_path: str, picked: list[tuple[datetime, str]],
  t_start: datetime, t_end: datetime, tmp_path: str,
) -> list[str]:
  if picked[0][1].endswith(".mp4"):
    codec = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-an"]
  else:
    codec = ["-c", "copy"]
  offset = max(0.0, (t_start - picked[0][0]).total_seconds())
  duration = (t_end - t_start).total_seconds()
  return [
    "ffmpeg", "-loglevel", "error", "-y",
    "-f", "concat", "-safe", "0", "-i", list_path,
    "-ss", f"{offset:.2f}", "-t", f"{duration:.2f}",
    *codec, "-movflags", "+faststart", tmp_path,
  ]


def cut_clip(cam_id: str, t_start: datetime, t_end: datetime, out_path: str) -> bool:
  if not shutil.which("ffmpeg"):
    log.error("ffmpeg tidak ditemukan di PATH, klip tidak bisa dibuat")
    return False
  picked = _pick_segments(cam_id, t_start, t_end)
  if not picked:
    log.warning("Tidak ada segmen untuk %s %s..%s", cam_id, t_start, t_end)
    return False

  os.makedirs(os.path.dirname(out_path), exist_ok=True)
  list_path = out_path + ".txt"
  tmp_path = out_path[:-4] + ".part.mp4"
  _write_concat_list(list_path, [p for _, p in picked])
  try:
    result = subprocess.run(
      _cut_command(list_path, picked, t_start, t_end, tmp_path),
      stderr=subprocess.PIPE,
      text=True,
    )
  finally:
    os.remove(list_path)

  if result.returncode != 0:
    log.error("ffmpeg gagal (kode %s) untuk %s: %s", result.returncode, out_path, result.stderr[-800:])
    if os.path.exists(tmp_path):
      os.remove(tmp_path)
    return False
  os.replace(tmp_path, out_path)
  return True


def cut_async(cam_id: str, t_start: datetime, t_end: datetime, out_path: str,
              wait: float = CUT_DELAY_S) -> None:
  def job():
    time.sleep(wait)
    deadline = time.time() + REC_SEG_SEC + SEGMENT_CLOSE_GRACE_S
    while time.time() < deadline:
      segs = _segments(cam_id)
      if not segs or not segs[-1][1].endswith(".mp4") or segs[-1][0] >= t_end:
        break
      time.sleep(1.0)
    cut_clip(cam_id, t_start, t_end, out_path)
  threading.Thread(target=job, daemon=True).start()


def cleanup_old() -> None:
  limit = time.time() - KEEP_HOURS * 3600
  if not os.path.isdir(REC_DIR):
    return
  for cam_id in os.listdir(REC_DIR):
    d = _rec_dir(cam_id)
    for f in os.listdir(d):
      p = os.path.join(d, f)
      if f.endswith(SEG_EXTS) and os.path.getmtime(p) < limit:
        os.remove(p)
