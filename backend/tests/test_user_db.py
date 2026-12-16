import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.models import User, UserCamera
from app.auth.roles import Role
from app.core.security import hash_password, verify_password
from app.auth.seed import ensure_super_admin


@pytest.fixture
def session():
  engine = create_engine(
    "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
  )
  SQLModel.metadata.create_all(engine)
  with Session(engine) as s:
    yield s


def test_hash_bukan_plaintext_dan_bisa_diverifikasi():
  h = hash_password("rahasia123")
  assert "rahasia123" not in h
  assert verify_password("rahasia123", h)
  assert not verify_password("salah", h)


def test_hash_berbeda_tiap_kali_karena_salt():
  assert hash_password("sama") != hash_password("sama")


def test_verify_menolak_format_rusak():
  assert not verify_password("x", "bukan-hash")
  assert not verify_password("x", "md5$aa$bb")


def test_seed_membuat_satu_super_admin(session):
  user = ensure_super_admin(session)
  assert user is not None and user.role is Role.SUPER_ADMIN and user.is_active
  assert verify_password("ganti-password-ini", user.password_hash)


def test_seed_idempoten(session):
  ensure_super_admin(session)
  assert ensure_super_admin(session) is None
  admins = session.exec(select(User).where(User.role == Role.SUPER_ADMIN)).all()
  assert len(admins) == 1


def test_role_default_user_dan_cocok_dengan_policy(session):
  from app.auth.policy import UserPolicy

  sa = ensure_super_admin(session)
  u = User(name="Budi", email="budi@x.id", password_hash="-")
  session.add(u)
  session.commit()
  assert u.role is Role.USER
  assert UserPolicy.check_create(sa) is Role.USER
  UserPolicy.check_delete(sa, u)


def test_email_unik(session):
  session.add(User(name="A", email="a@x.id", password_hash="-"))
  session.commit()
  session.add(User(name="B", email="a@x.id", password_hash="-"))
  with pytest.raises(Exception):
    session.commit()


def test_penugasan_kamera(session):
  u = User(name="Budi", email="budi@x.id", password_hash="-")
  session.add(u)
  session.commit()
  session.add(UserCamera(user_id=u.id, camera_id="local"))
  session.commit()
  rows = session.exec(select(UserCamera).where(UserCamera.user_id == u.id)).all()
  assert [r.camera_id for r in rows] == ["local"]
