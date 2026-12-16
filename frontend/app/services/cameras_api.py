from __future__ import annotations

from typing import Any
from urllib.parse import quote

from config.settings import API_BASE
from services.client import get_token, request

def list_cameras(include_local: bool = False) -> list[dict]:
  q = "?include_local=true" if include_local else ""
  return request("GET", f"/api/cameras{q}").json()


def create_camera(payload: dict) -> dict:
  return request("POST", "/api/cameras", json=payload).json()


def delete_camera(camera_id: str) -> None:
  request("DELETE", f"/api/cameras/{camera_id}")


def stream_url(camera_id: str) -> str:
  return f"{API_BASE}/api/cameras/{camera_id}/stream"
