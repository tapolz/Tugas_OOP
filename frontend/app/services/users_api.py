from __future__ import annotations

from typing import Any

from services.client import request

def list_users() -> list[dict]:
  return request("GET", "/api/users").json()


def create_user(payload: dict) -> dict:
  return request("POST", "/api/users", json=payload).json()


def update_user(user_id: int, payload: dict) -> dict:
  return request("PATCH", f"/api/users/{user_id}", json=payload).json()


def delete_user(user_id: int) -> None:
  request("DELETE", f"/api/users/{user_id}")


def assign_user_cameras(user_id: int, camera_ids: list[str]) -> dict:
  return request("PUT", f"/api/users/{user_id}/cameras", json={"cameraIds": camera_ids}).json()
