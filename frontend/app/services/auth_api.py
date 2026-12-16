from __future__ import annotations

from typing import Any

import requests

from config.settings import API_BASE
from services.client import (
  ApiError,
  _session,
  clear_saved_token,
  get_token,
  request,
  set_session,
)

def login(email: str, password: str) -> dict:
  res = request(
    "POST",
    "/api/auth/login",
    json={"email": email, "password": password},
    handle_unauth=False,
  )
  return res.json()


def logout() -> None:
  try:
    if get_token():
      request("POST", "/api/auth/logout", timeout=5, handle_unauth=False)
  except ApiError:
    pass
  finally:
    set_session(None, None)


def fetch_me() -> dict:
  return request("GET", "/api/auth/me", handle_unauth=False).json()


def health_check() -> bool:
  try:
    res = _session.get(f"{API_BASE}/", timeout=3)
    return res.ok
  except requests.RequestException:
    return False
