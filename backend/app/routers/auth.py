from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlmodel import func, select

from app.auth.auth import CurrentUser, bearer, create_token, revoke_token, to_public
from app.core.database import SessionDep
from app.models import LoginRequest, LoginResponse, User, UserPublic
from app.core.security import hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

_DUMMY_HASH = hash_password("dummy-password")


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, session: SessionDep):
  email = body.email.strip().lower()
  user = session.exec(select(User).where(func.lower(User.email) == email)).first()
  password_ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
  if user is None or not password_ok:
    raise HTTPException(status_code=401, detail="Email atau password salah.")
  if not user.is_active:
    raise HTTPException(status_code=403, detail="Akun tidak aktif.")

  token, expires = create_token(session, user)
  return LoginResponse(token=token, expiresAt=expires, user=to_public(user))


@router.post("/logout", status_code=204)
def logout(
  session: SessionDep,
  credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
):
  if credentials:
    revoke_token(session, credentials.credentials)


@router.get("/me", response_model=UserPublic)
def me(user: CurrentUser):
  return to_public(user)
