import hashlib
import os
import secrets
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session, select

from app.core.database import SessionDep
from app.models import AuthToken, User, UserPublic
from app.auth.policy import PolicyError
from app.auth.roles import Permission, has_permission, permissions_of
from app.core.timeutil import utcnow

TOKEN_TTL = timedelta(hours=int(os.environ.get("TOKEN_TTL_HOURS", 24)))
LAST_ACTIVE_STEP = timedelta(seconds=60)

bearer = HTTPBearer(auto_error=False)


def _hash_token(token: str) -> str:
  return hashlib.sha256(token.encode()).hexdigest()


def create_token(session: Session, user: User) -> tuple[str, datetime]:
  now = utcnow()
  for old in session.exec(
    select(AuthToken).where(AuthToken.user_id == user.id, AuthToken.expires_at <= now)
  ).all():
    session.delete(old)

  token = secrets.token_urlsafe(32)
  expires = now + TOKEN_TTL
  session.add(AuthToken(
    token_hash=_hash_token(token), user_id=user.id, created_at=now, expires_at=expires,
  ))
  user.last_active = now
  session.add(user)
  session.commit()
  return token, expires


def revoke_token(session: Session, token: str) -> None:
  row = session.get(AuthToken, _hash_token(token))
  if row:
    session.delete(row)
    session.commit()


def _unauthorized(detail: str) -> HTTPException:
  return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def get_current_user(
  session: SessionDep,
  credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
  if credentials is None:
    raise _unauthorized("Belum login.")

  row = session.get(AuthToken, _hash_token(credentials.credentials))
  now = utcnow()
  if row is None:
    raise _unauthorized("Token tidak valid.")
  if row.expires_at <= now:
    session.delete(row)
    session.commit()
    raise _unauthorized("Sesi sudah berakhir, silakan login lagi.")

  user = session.get(User, row.user_id)
  if user is None:
    raise _unauthorized("Token tidak valid.")
  if not user.is_active:
    raise HTTPException(status_code=403, detail="Akun tidak aktif.")

  if user.last_active is None or now - user.last_active > LAST_ACTIVE_STEP:
    user.last_active = now
    session.add(user)
    session.commit()
  return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require(permission: Permission):

  def checker(user: CurrentUser) -> User:
    if not has_permission(user.role, permission):
      raise HTTPException(status_code=403, detail="Anda tidak punya izin untuk aksi ini.")
    return user

  return checker


def to_public(user: User) -> UserPublic:
  return UserPublic(
    id=user.id,
    name=user.name,
    email=user.email,
    role=user.role,
    isActive=user.is_active,
    lastActive=user.last_active,
    permissions=sorted(p.value for p in permissions_of(user.role)),
  )


def register_error_handlers(app: FastAPI) -> None:

  @app.exception_handler(PolicyError)
  async def _policy_error(request: Request, exc: PolicyError):
    return JSONResponse(status_code=403, content={"detail": str(exc)})
