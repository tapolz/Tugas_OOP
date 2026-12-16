from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from services.client import _save, download_file, fetch_bytes, request

def fetch_detection_status() -> dict:
  return request("GET", "/api/detection/status").json()


def fetch_history(limit: int = 200, camera_id: str | None = None) -> list[dict]:
  params: dict[str, Any] = {"limit": limit}
  if camera_id:
    params["camera_id"] = camera_id
  return request("GET", "/api/detection/history", params=params).json()


def delete_event(event_id: int) -> None:
  request("DELETE", f"/api/detection/events/{event_id}")


def fetch_stats(camera_id: str | None = None, days: int | None = None) -> dict:
  params: dict[str, Any] = {}
  if camera_id:
    params["camera_id"] = camera_id
  if days is not None:
    params["days"] = days
  return request("GET", "/api/detection/stats", params=params).json()


def fetch_recording_ranges(camera_id: str) -> list[dict]:
  return request("GET", "/api/detection/recordings", params={"camera_id": camera_id}).json()


def iso_utc(dt: datetime) -> str:
  return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def download_recording_clip(camera_id: str, start: datetime, end: datetime, dest: str) -> None:
  params = {"camera_id": camera_id, "start": iso_utc(start), "end": iso_utc(end)}
  res = request("GET", "/api/detection/recordings/play", params=params, timeout=180, stream=True)
  _save(res, dest)
