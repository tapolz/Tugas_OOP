from __future__ import annotations

import asyncio
import logging
import os
import threading
import time
from datetime import timedelta
from typing import TYPE_CHECKING, NamedTuple

import numpy as np

from app.detection.detection import event_store
from app.detection.alarm_state import CamState, Transition, advance
from app.media.camera_stream import CameraStream, stream_registry
from app.core.config import MAX_BATCH, N_OFF, N_ON, POST_ROLL, PRE_ROLL, STRIDE, THR_OFF, THR_ON
from app.notifications.notifier import TelegramNotifier
from app.media.recorder import CLIP_DIR, cut_async
from app.detection.state_stream import StateBroadcaster
from app.core.timeutil import utcnow

if TYPE_CHECKING:
  from app.detection.violence_model import ViolenceDetector

log = logging.getLogger(__name__)


class Job(NamedTuple):
  cam_id: str
  end_ts: float
  clip: np.ndarray
  snapshot: bytes | None


class DetectionService:
  def __init__(self, detector: ViolenceDetector):
    self.detector = detector
    self.notifier = TelegramNotifier()
    self._states: dict[str, CamState] = {}
    self._bus = StateBroadcaster()
    self._stop = threading.Event()
    self._thread: threading.Thread | None = None

  def start(self, loop: asyncio.AbstractEventLoop) -> None:
    self._bus.bind(loop)
    event_store.close_stale_events()
    self.notifier.start()
    self._thread = threading.Thread(target=self._run, daemon=True, name="detection")
    self._thread.start()
    log.info(
      "Deteksi aktif: on>=%.2f x%d, off<%.2f x%d, stride %.1fs, batch %d",
      THR_ON, N_ON, THR_OFF, N_OFF, STRIDE, MAX_BATCH,
    )

  def stop(self) -> None:
    self._stop.set()
    if self._thread:
      self._thread.join(timeout=15)
    for st in self._states.values():
      if st.alarm:
        self._finish_event(st)
    self.notifier.stop()

  def subscribe(self) -> asyncio.Queue:
    return self._bus.subscribe()

  def unsubscribe(self, q: asyncio.Queue) -> None:
    self._bus.unsubscribe(q)

  def snapshot(self) -> dict:
    return {cid: st.public() for cid, st in list(self._states.items())}

  def _publish(self, st: CamState) -> None:
    self._bus.publish({"camera_id": st.cam_id, **st.public()})

  def _run(self) -> None:
    while not self._stop.is_set():
      t0 = time.monotonic()
      try:
        self._cycle()
      except Exception:
        log.exception("Putaran deteksi gagal")
      self._stop.wait(max(0.0, STRIDE - (time.monotonic() - t0)))

  def _cycle(self) -> None:
    streams = dict(stream_registry.items())
    self._drop_removed_cameras(streams)
    jobs = self._collect_jobs(streams)
    for i in range(0, len(jobs), MAX_BATCH):
      self._infer(jobs[i : i + MAX_BATCH])

  def _drop_removed_cameras(self, streams: dict[str, CameraStream]) -> None:
    for cam_id in [c for c in self._states if c not in streams]:
      st = self._states.pop(cam_id)
      self._on_lost(st, publish=False)

  def _collect_jobs(self, streams: dict[str, CameraStream]) -> list[Job]:
    jobs: list[Job] = []
    for cam_id, stream in streams.items():
      st = self._states.setdefault(cam_id, CamState(cam_id=cam_id))
      got = stream.get_clip()
      if got is None:
        if st.alarm or st.prob is not None:
          self._on_lost(st)
        continue
      end_ts, clip, snap = got
      if end_ts != st.last_end_ts:
        jobs.append(Job(cam_id, end_ts, clip, snap))
    return jobs

  def _infer(self, chunk: list[Job]) -> None:
    t = time.monotonic()
    try:
      probs = self.detector.predict(np.stack([j.clip for j in chunk]))
    except Exception:
      log.exception("Inferensi gagal")
      return
    latency_ms = (time.monotonic() - t) * 1000
    for job, p in zip(chunk, probs):
      self._update(job, float(p), latency_ms)

  def _update(self, job: Job, p: float, latency_ms: float) -> None:
    st = self._states[job.cam_id]
    transition = advance(st, p, job.end_ts, latency_ms)

    if transition is Transition.STARTED:
      self._start_event(st, p, job.snapshot)
    elif transition is Transition.ENDED:
      self._finish_event(st)
    elif transition is Transition.PEAK_RAISED and st.event_id is not None:
      if event_store.update_peak(st.event_id, st.peak):
        st.peak_saved = st.peak
    self._publish(st)

  def _on_lost(self, st: CamState, publish: bool = True) -> None:
    if st.alarm:
      self._finish_event(st)
    st.reset_after_lost()
    if publish:
      self._publish(st)

  def _start_event(self, st: CamState, p: float, snap: bytes | None) -> None:
    st.event_id = event_store.open_event(st.cam_id, st.peak)
    st.peak_saved = st.peak
    if st.event_id is not None and snap:
      event_store.save_thumbnail(st.cam_id, st.event_id, snap)
    self._notify_start(st, p, snap)

  def _finish_event(self, st: CamState) -> None:
    self._notify_end(st)
    if st.event_id is None:
      return
    span = event_store.close_event(st.event_id, st.peak)
    if span:
      started_at, ended_at = span
      cut_async(
        st.cam_id,
        started_at - timedelta(seconds=PRE_ROLL),
        ended_at + timedelta(seconds=POST_ROLL),
        os.path.join(CLIP_DIR, st.cam_id, f"{st.event_id}.mp4"),
      )
    st.event_id = None

  def _notify_start(self, st: CamState, p: float, snap: bytes | None) -> None:
    try:
      if not self.notifier.enabled:
        return
      st.cam_name = event_store.camera_name(st.cam_id)
      st.tg_key = self.notifier.notify_start(
        cam_id=st.cam_id,
        cam_name=st.cam_name,
        event_id=st.event_id,
        started_at=st.started_at or utcnow(),
        prob=p,
        snapshot=snap,
      )
    except Exception:
      log.exception("Gagal menyiapkan notifikasi Telegram")

  def _notify_end(self, st: CamState) -> None:
    try:
      self.notifier.notify_end(
        st.tg_key,
        cam_name=st.cam_name or st.cam_id,
        event_id=st.event_id,
        started_at=st.started_at or utcnow(),
        ended_at=utcnow(),
        peak=st.peak,
      )
    except Exception:
      log.exception("Gagal menyiapkan ringkasan Telegram")
    st.tg_key = None
