import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field as PydanticField
from sqlmodel import func, select

from app.auth.auth import _hash_token, bearer, require, to_public
from app.core.database import SessionDep
from app.models import AuthToken, Camera, User, UserCamera, UserPublic
from app.auth.policy import UserPolicy
from app.auth.roles import Permission, Role
from app.core.security import hash_password

router = APIRouter(prefix="/api/users", tags=["users"])

LOCAL_CAMERA_ID = "local"
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

ManageUsers = Annotated[User, Depends(require(Permission.MANAGE_USERS))]
AssignCameras = Annotated[User, Depends(require(Permission.ASSIGN_CAMERAS))]


class UserDetail(UserPublic):
  cameraIds: list[str] = []


class UserCreate(BaseModel):
  name: str = PydanticField(min_length=1, max_length=100)
  email: str = PydanticField(pattern=EMAIL_PATTERN)
  password: str = PydanticField(min_length=8, max_length=128)
  role: Role | None = None


class UserUpdate(BaseModel):
  name: str | None = PydanticField(default=None, min_length=1, max_length=100)
  email: str | None = PydanticField(default=None, pattern=EMAIL_PATTERN)
  password: str | None = PydanticField(default=None, min_length=8, max_length=128)
  role: Role | None = None
  isActive: bool | None = None


class CameraAssignment(BaseModel):
  cameraIds: list[str]


def _get_or_404(session, user_id: int) -> User:
  user = session.get(User, user_id)
  if user is None:
    raise HTTPException(status_code=404, detail="Akun tidak ditemukan.")
  return user


def _clean_name(name: str) -> str:
  name = name.strip()
  if not name:
    raise HTTPException(status_code=422, detail="Nama tidak boleh kosong.")
  return name


def _ensure_email_free(session, email: str, exclude_id: int | None = None) -> None:
  query = select(User).where(func.lower(User.email) == email)
  if exclude_id is not None:
    query = query.where(User.id != exclude_id)
  if session.exec(query).first():
    raise HTTPException(status_code=409, detail="Email sudah dipakai akun lain.")


def _camera_ids(session, user_id: int) -> list[str]:
  rows = session.exec(
    select(UserCamera.camera_id).where(UserCamera.user_id == user_id)
  ).all()
  return sorted(rows)


def _detail(session, user: User) -> UserDetail:
  return UserDetail(**to_public(user).model_dump(), cameraIds=_camera_ids(session, user.id))


def _revoke_tokens(session, user_id: int, keep_hash: str | None = None) -> None:
  for t in session.exec(select(AuthToken).where(AuthToken.user_id == user_id)).all():
    if t.token_hash != keep_hash:
      session.delete(t)


@router.get("", response_model=list[UserDetail])
def list_users(session: SessionDep, actor: ManageUsers):
  users = session.exec(select(User).order_by(User.id)).all()
  links: dict[int, list[str]] = {}
  for link in session.exec(select(UserCamera)).all():
    links.setdefault(link.user_id, []).append(link.camera_id)
  return [
    UserDetail(**to_public(u).model_dump(), cameraIds=sorted(links.get(u.id, [])))
    for u in users
  ]


@router.post("", response_model=UserDetail, status_code=201)
def create_user(body: UserCreate, session: SessionDep, actor: ManageUsers):
  role = UserPolicy.check_create(actor, body.role)
  email = body.email.strip().lower()
  _ensure_email_free(session, email)
  user = User(
    name=_clean_name(body.name),
    email=email,
    password_hash=hash_password(body.password),
    role=role,
  )
  session.add(user)
  session.commit()
  session.refresh(user)
  return _detail(session, user)


@router.patch("/{user_id}", response_model=UserDetail)
def update_user(
  user_id: int,
  body: UserUpdate,
  session: SessionDep,
  actor: ManageUsers,
  credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
):
  target = _get_or_404(session, user_id)
  if not body.model_dump(exclude_unset=True):
    return _detail(session, target)

  UserPolicy.check_edit_profile(actor, target)
  change_role = body.role is not None and body.role is not target.role
  change_active = body.isActive is not None and body.isActive != target.is_active
  if change_role:
    UserPolicy.check_change_role(actor, target, body.role)
  if change_active:
    UserPolicy.check_set_active(actor, target, body.isActive)

  new_email = None
  if body.email is not None:
    new_email = body.email.strip().lower()
    _ensure_email_free(session, new_email, exclude_id=target.id)
  new_name = _clean_name(body.name) if body.name is not None else None

  if new_name is not None:
    target.name = new_name
  if new_email is not None:
    target.email = new_email
  if body.password is not None:
    target.password_hash = hash_password(body.password)
    is_self = actor.id == target.id
    keep = _hash_token(credentials.credentials) if (is_self and credentials) else None
    _revoke_tokens(session, target.id, keep_hash=keep)
  if change_role:
    target.role = body.role
  if change_active:
    target.is_active = body.isActive
    if not body.isActive:
      _revoke_tokens(session, target.id)

  session.add(target)
  session.commit()
  session.refresh(target)
  return _detail(session, target)


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, session: SessionDep, actor: ManageUsers):
  target = _get_or_404(session, user_id)
  UserPolicy.check_delete(actor, target)
  _revoke_tokens(session, target.id)
  for link in session.exec(select(UserCamera).where(UserCamera.user_id == target.id)).all():
    session.delete(link)
  session.flush()
  session.delete(target)
  session.commit()


@router.put("/{user_id}/cameras", response_model=UserDetail)
def assign_cameras(user_id: int, body: CameraAssignment, session: SessionDep, actor: AssignCameras):
  target = _get_or_404(session, user_id)
  UserPolicy.check_assign_cameras(actor, target)
  if target.role is not Role.USER:
    raise HTTPException(
      status_code=400,
      detail="Kamera hanya ditugaskan ke akun User. Admin ke atas sudah melihat semua kamera.",
    )

  wanted = set(body.cameraIds)
  known = set(session.exec(select(Camera.id)).all()) | {LOCAL_CAMERA_ID}
  unknown = sorted(wanted - known)
  if unknown:
    raise HTTPException(status_code=400, detail=f"Kamera tidak dikenal: {', '.join(unknown)}")

  existing = {
    link.camera_id: link
    for link in session.exec(select(UserCamera).where(UserCamera.user_id == target.id)).all()
  }
  for camera_id, link in existing.items():
    if camera_id not in wanted:
      session.delete(link)
  for camera_id in wanted - existing.keys():
    session.add(UserCamera(user_id=target.id, camera_id=camera_id))
  session.commit()
  return _detail(session, target)
