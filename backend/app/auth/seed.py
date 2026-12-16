import logging
import os

from sqlmodel import Session, select

from app.models import User
from app.auth.roles import Role
from app.core.security import hash_password

log = logging.getLogger("app.seed")

SEED_NAME = os.environ.get("SUPERADMIN_NAME", "Super Admin")
SEED_EMAIL = os.environ.get("SUPERADMIN_EMAIL", "superadmin@example.com")
SEED_PASSWORD = os.environ.get("SUPERADMIN_PASSWORD", "ganti-password-ini")


def ensure_super_admin(session: Session) -> User | None:
  existing = session.exec(select(User).where(User.role == Role.SUPER_ADMIN)).first()
  if existing:
    return None
  user = User(
    name=SEED_NAME,
    email=SEED_EMAIL,
    password_hash=hash_password(SEED_PASSWORD),
    role=Role.SUPER_ADMIN,
  )
  session.add(user)
  session.commit()
  session.refresh(user)
  log.warning("Super Admin dibuat: %s. Segera ganti passwordnya.", SEED_EMAIL)
  return user
