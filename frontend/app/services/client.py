from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

import requests

from config.settings import API_BASE
from services.async_runner import _q

_session = requests.Session()
_lock = threading.Lock()
_token: str | None = None
_current_user: dict | None = None
_on_unauthorized: Callable[[str], None] | None = None
_unauth_fired = False

SESSION_FILE = Path.home() / ".violence_detection_session.json"
NETWORK_MSG = "Tidak bisa terhubung ke server. Pastikan backend aktif."


class ApiError(Exception):
  def __init__(self, message: str, status: int = 0):
    super().__init__(message)
    self.status = status


def set_unauthorized_handler(cb: Callable[[str], None] | None) -> None:
  global _on_unauthorized
  _on_unauthorized = cb


def set_session(token: str | None, user: dict | None = None, *, remember: bool = False) -> None:
  global _token, _current_user, _unauth_fired
  with _lock:
    _token = token
    _current_user = user
    _unauth_fired = False
    if token:
      _session.headers["Authorization"] = f"Bearer {token}"
    else:
      _session.headers.pop("Authorization", None)
  if token and remember:
    _save_token_file(token)
  elif token is None:
    clear_saved_token()


def get_token() -> str | None:
  with _lock:
    return _token


def get_current_user() -> dict | None:
  with _lock:
    return dict(_current_user) if _current_user else None


def set_current_user(user: dict | None) -> None:
  global _current_user
  with _lock:
    _current_user = dict(user) if user else None


def has_permission(perm: str) -> bool:
  u = get_current_user()
  if not u:
    return False
  return perm in (u.get("permissions") or [])


def _auth_headers(extra: dict[str, str] | None = None) -> dict[str, str]:
  headers = dict(extra or {})
  tok = get_token()
  if tok:
    headers["Authorization"] = f"Bearer {tok}"
  return headers


def _save_token_file(token: str) -> None:
  try:
    SESSION_FILE.write_text(json.dumps({"token": token, "api_base": API_BASE}), encoding="utf-8")
    try:
      os.chmod(SESSION_FILE, 0o600)
    except OSError:
      pass
  except OSError:
    pass


def load_saved_token() -> str | None:
  try:
    if not SESSION_FILE.is_file():
      return None
    data = json.loads(SESSION_FILE.read_text(encoding="utf-8"))
    if isinstance(data, dict) and data.get("token"):
      return str(data["token"])
  except (OSError, ValueError):
    pass
  return None


def clear_saved_token() -> None:
  try:
    SESSION_FILE.unlink(missing_ok=True)
  except OSError:
    pass


def _detail(res: requests.Response) -> str | None:
  try:
    body = res.json()
  except ValueError:
    return None
  if isinstance(body, dict):
    d = body.get("detail") or body.get("message")
    if isinstance(d, str):
      return d
    if isinstance(d, list) and d:
      first = d[0]
      if isinstance(first, dict) and first.get("msg"):
        return str(first["msg"])
  return None


def _notify_unauthorized(msg: str) -> None:
  global _unauth_fired
  with _lock:
    if _unauth_fired:
      return
    _unauth_fired = True
  cb = _on_unauthorized
  if cb:
    _q.put((cb, msg))


def request(method: str, path: str, *, timeout: float = 15, handle_unauth: bool = True, **kw) -> requests.Response:
  headers = _auth_headers(kw.pop("headers", None))
  try:
    res = _session.request(method, f"{API_BASE}{path}", timeout=timeout, headers=headers, **kw)
  except requests.RequestException:
    raise ApiError(NETWORK_MSG)
  if not res.ok:
    msg = _detail(res) or f"HTTP {res.status_code} dari {path.split('?')[0]}"
    if res.status_code == 401 and handle_unauth and not path.startswith("/api/auth/login"):
      _notify_unauthorized(msg)
    raise ApiError(msg, res.status_code)
  return res

def download_file(url: str, dest: str) -> None:
  try:
    res = _session.get(url, stream=True, timeout=120, headers=_auth_headers())
  except requests.RequestException:
    raise ApiError(NETWORK_MSG)
  if not res.ok:
    raise ApiError(_detail(res) or f"HTTP {res.status_code}", res.status_code)
  _save(res, dest)


def fetch_bytes(url: str) -> bytes:
  try:
    res = _session.get(url, timeout=15, headers=_auth_headers())
  except requests.RequestException:
    raise ApiError(NETWORK_MSG)
  if not res.ok:
    raise ApiError(f"HTTP {res.status_code}", res.status_code)
  return res.content


def _save(res: requests.Response, dest: str) -> None:
  with res, open(dest, "wb") as f:
    for chunk in res.iter_content(chunk_size=64 * 1024):
      f.write(chunk)
