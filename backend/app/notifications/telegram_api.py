from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
import uuid

from app.core.config import TELEGRAM_API_BASE, TELEGRAM_BOT_TOKEN

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
TIMEOUT_S = 20
MAX_RETRY_AFTER_S = 30

Files = dict[str, tuple[str, bytes, str]]


def _multipart(fields: dict, files: Files) -> tuple[bytes, str]:
  boundary = uuid.uuid4().hex
  parts: list[bytes] = []
  for name, value in fields.items():
    parts.append(
      f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode("utf-8")
    )
  for name, (filename, data, ctype) in files.items():
    parts.append(
      (f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
       f"Content-Type: {ctype}\r\n\r\n").encode("utf-8") + data + b"\r\n"
    )
  parts.append(f"--{boundary}--\r\n".encode())
  return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def _retry_after(raw_body: str) -> float | None:
  try:
    return float(json.loads(raw_body)["parameters"]["retry_after"])
  except Exception:
    return None


def call(method: str, fields: dict, files: Files | None = None) -> dict | None:
  url = f"{TELEGRAM_API_BASE}/bot{TELEGRAM_BOT_TOKEN}/{method}"
  if files:
    body, ctype = _multipart(fields, files)
  else:
    body, ctype = json.dumps(fields).encode(), "application/json"

  for attempt in range(MAX_ATTEMPTS):
    req = urllib.request.Request(url, data=body, headers={"Content-Type": ctype})
    try:
      with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
        return json.load(r).get("result")
    except urllib.error.HTTPError as e:
      raw = e.read().decode("utf-8", "replace")
      wait = _retry_after(raw)
      if e.code == 429 and wait:
        time.sleep(min(wait, MAX_RETRY_AFTER_S))
        continue
      if 400 <= e.code < 500:
        log.error("Telegram %s ditolak (%s): %s", method, e.code, raw[:200])
        return None
      log.warning("Telegram %s error server (%s), coba lagi", method, e.code)
    except Exception as e:
      log.warning("Telegram %s gagal (%s), coba lagi", method, type(e).__name__)
    time.sleep(2 ** attempt)

  log.error("Telegram %s gagal setelah %d percobaan", method, MAX_ATTEMPTS)
  return None
