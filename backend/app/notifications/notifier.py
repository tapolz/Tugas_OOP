from __future__ import annotations

import logging
import queue
import threading
import time
import uuid
from datetime import datetime
from typing import Any, NamedTuple

from app.notifications import telegram_api
from app.core.config import SNAP_FRAME, TELEGRAM_CHAT_ID, TELEGRAM_COOLDOWN, TELEGRAM_ENABLED
from app.notifications.telegram_messages import end_text, start_caption

log = logging.getLogger(__name__)

QUEUE_MAX = 50
STOP_TIMEOUT_S = 15


class _Message(NamedTuple):
  kind: str
  key: str
  photo: bytes | None
  text: str


class TelegramNotifier:
  def __init__(self) -> None:
    self._q: queue.Queue[_Message | None] = queue.Queue(maxsize=QUEUE_MAX)
    self._thread: threading.Thread | None = None
    self._msg_ids: dict[str, int] = {}
    self._last_sent: dict[str, float] = {}

  @property
  def enabled(self) -> bool:
    return TELEGRAM_ENABLED

  def start(self) -> None:
    if not TELEGRAM_ENABLED:
      log.info("Telegram nonaktif (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID belum diisi)")
      return
    self._thread = threading.Thread(target=self._worker, daemon=True, name="telegram")
    self._thread.start()
    log.info("Telegram aktif: kirim frame ke-%d, cooldown %.0fs", SNAP_FRAME, TELEGRAM_COOLDOWN)

  def stop(self) -> None:
    if not self._thread:
      return
    try:
      self._q.put(None, timeout=2.0)
    except queue.Full:
      log.warning("Antrean Telegram penuh saat berhenti")
    self._thread.join(timeout=STOP_TIMEOUT_S)

  def notify_start(self, *, cam_id: str, cam_name: str, event_id: int | None,
                   started_at: datetime, prob: float, snapshot: bytes | None) -> str | None:
    if not TELEGRAM_ENABLED or not snapshot:
      return None
    now = time.monotonic()
    if now - self._last_sent.get(cam_id, float("-inf")) < TELEGRAM_COOLDOWN:
      log.info("Telegram: %s masih dalam cooldown, notifikasi dilewati", cam_id)
      return None
    key = uuid.uuid4().hex
    message = _Message("start", key, snapshot, start_caption(cam_name, started_at, prob))
    try:
      self._q.put_nowait(message)
    except queue.Full:
      log.warning("Antrean Telegram penuh, notifikasi dibuang")
      return None
    self._last_sent[cam_id] = now
    return key

  def notify_end(self, key: str | None, *, cam_name: str, event_id: int | None,
                 started_at: datetime, ended_at: datetime, peak: float) -> None:
    if not TELEGRAM_ENABLED or not key:
      return
    message = _Message("end", key, None, end_text(cam_name, started_at, ended_at))
    try:
      self._q.put_nowait(message)
    except queue.Full:
      log.warning("Antrean Telegram penuh, ringkasan dibuang")

  def _worker(self) -> None:
    while True:
      message = self._q.get()
      if message is None:
        return
      try:
        if message.kind == "start":
          self._send_start(message)
        else:
          self._send_end(message)
      except Exception:
        log.exception("Pengiriman Telegram gagal")

  def _send_start(self, m: _Message) -> None:
    assert m.photo is not None
    result = telegram_api.call(
      "sendPhoto",
      {"chat_id": TELEGRAM_CHAT_ID, "caption": m.text, "parse_mode": "HTML"},
      {"photo": ("frame.jpg", m.photo, "image/jpeg")},
    )
    if result and "message_id" in result:
      self._msg_ids[m.key] = result["message_id"]

  def _send_end(self, m: _Message) -> None:
    payload: dict[str, Any] = {"chat_id": TELEGRAM_CHAT_ID, "text": m.text, "parse_mode": "HTML"}
    reply_to = self._msg_ids.pop(m.key, None)
    if reply_to:
      payload["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
    telegram_api.call("sendMessage", payload)
