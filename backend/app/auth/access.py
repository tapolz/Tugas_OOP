from typing import Annotated

from fastapi import Depends, HTTPException
from sqlmodel import Session, select

from app.auth.auth import require
from app.models import User, UserCamera
from app.auth.roles import Permission, has_permission

LiveUser = Annotated[User, Depends(require(Permission.VIEW_LIVE))]
HistoryUser = Annotated[User, Depends(require(Permission.VIEW_HISTORY))]
CameraManager = Annotated[User, Depends(require(Permission.MANAGE_CAMERAS))]
HistoryDeleter = Annotated[User, Depends(require(Permission.DELETE_HISTORY))]


def allowed_camera_ids(session: Session, user: User) -> set[str] | None:
  if has_permission(user.role, Permission.VIEW_ALL_CAMERAS):
    return None
  rows = session.exec(select(UserCamera.camera_id).where(UserCamera.user_id == user.id)).all()
  return set(rows)


def can_see(allowed: set[str] | None, camera_id: str) -> bool:
  return allowed is None or camera_id in allowed


def ensure_camera_access(session: Session, user: User, camera_id: str) -> None:
  if not can_see(allowed_camera_ids(session, user), camera_id):
    raise HTTPException(status_code=403, detail="Anda tidak punya akses ke kamera ini.")


def ensure_permission(user: User, permission: Permission) -> None:
  if not has_permission(user.role, permission):
    raise HTTPException(status_code=403, detail="Anda tidak punya izin untuk aksi ini.")
