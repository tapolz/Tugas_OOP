from datetime import timedelta

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.auth.auth import register_error_handlers, require
from app.core.database import get_session
from app.models import User
from app.auth.policy import PolicyError
from app.auth.roles import Permission, Role
from app.routers import auth as auth_router
from app.core.security import hash_password


@pytest.fixture
def client():
  engine = create_engine(
    "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
  )
  SQLModel.metadata.create_all(engine)
  with Session(engine) as s:
    s.add(User(name="Super", email="super@x.id", password_hash=hash_password("pw-super"),
               role=Role.SUPER_ADMIN))
    s.add(User(name="Ani", email="ani@x.id", password_hash=hash_password("pw-ani"),
               role=Role.ADMIN))
    s.add(User(name="Budi", email="budi@x.id", password_hash=hash_password("pw-budi"),
               role=Role.USER))
    s.add(User(name="Mati", email="mati@x.id", password_hash=hash_password("pw-mati"),
               role=Role.USER, is_active=False))
    s.commit()

  def override_session():
    with Session(engine) as s:
      yield s

  app = FastAPI()
  register_error_handlers(app)
  app.include_router(auth_router.router)

  @app.get("/t/users")
  def t_users(user=Depends(require(Permission.MANAGE_USERS))):
    return {"ok": True}

  @app.get("/t/live")
  def t_live(user=Depends(require(Permission.VIEW_LIVE))):
    return {"ok": True}

  @app.get("/t/policy")
  def t_policy():
    raise PolicyError("ditolak oleh policy")

  app.dependency_overrides[get_session] = override_session
  with TestClient(app) as c:
    c.engine = engine
    yield c


def login(c, email, password):
  return c.post("/api/auth/login", json={"email": email, "password": password})


def bearer(token):
  return {"Authorization": f"Bearer {token}"}


def token_of(c, email, password):
  return login(c, email, password).json()["token"]


def test_login_berhasil(client):
  r = login(client, "budi@x.id", "pw-budi")
  assert r.status_code == 200
  body = r.json()
  assert body["token"]
  assert body["user"]["role"] == "user"
  assert "view_live" in body["user"]["permissions"]
  assert "delete_history" not in body["user"]["permissions"]


def test_password_salah(client):
  assert login(client, "budi@x.id", "salah").status_code == 401


def test_email_tidak_dikenal_pesannya_sama(client):
  r1 = login(client, "budi@x.id", "salah")
  r2 = login(client, "tidakada@x.id", "apa-saja")
  assert r2.status_code == 401
  assert r1.json()["detail"] == r2.json()["detail"]


def test_email_tidak_peka_huruf_besar(client):
  assert login(client, "BUDI@X.ID", "pw-budi").status_code == 200


def test_akun_nonaktif_tidak_bisa_login(client):
  assert login(client, "mati@x.id", "pw-mati").status_code == 403


def test_me_tanpa_token(client):
  assert client.get("/api/auth/me").status_code == 401


def test_me_token_ngawur(client):
  assert client.get("/api/auth/me", headers=bearer("ngawur")).status_code == 401


def test_me_dengan_token(client):
  token = token_of(client, "budi@x.id", "pw-budi")
  r = client.get("/api/auth/me", headers=bearer(token))
  assert r.status_code == 200
  assert r.json()["email"] == "budi@x.id"


def test_logout_mencabut_token(client):
  token = token_of(client, "budi@x.id", "pw-budi")
  assert client.post("/api/auth/logout", headers=bearer(token)).status_code == 204
  assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401


def test_token_kedaluwarsa(client, monkeypatch):
  monkeypatch.setattr("app.auth.TOKEN_TTL", timedelta(seconds=-1))
  token = token_of(client, "budi@x.id", "pw-budi")
  assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401


def test_akun_dinonaktifkan_setelah_login(client):
  token = token_of(client, "budi@x.id", "pw-budi")
  with Session(client.engine) as s:
    budi = s.exec(User.__table__.select().where(User.email == "budi@x.id")).first()
    s.execute(User.__table__.update().where(User.email == "budi@x.id").values(is_active=False))
    s.commit()
  assert client.get("/api/auth/me", headers=bearer(token)).status_code == 403


def test_user_biasa_ditolak_manage_users(client):
  token = token_of(client, "budi@x.id", "pw-budi")
  assert client.get("/t/users", headers=bearer(token)).status_code == 403


@pytest.mark.parametrize("email,pw", [("ani@x.id", "pw-ani"), ("super@x.id", "pw-super")])
def test_admin_dan_super_admin_lolos_manage_users(client, email, pw):
  token = token_of(client, email, pw)
  assert client.get("/t/users", headers=bearer(token)).status_code == 200


def test_user_boleh_view_live(client):
  token = token_of(client, "budi@x.id", "pw-budi")
  assert client.get("/t/live", headers=bearer(token)).status_code == 200


def test_policy_error_jadi_403(client):
  r = client.get("/t/policy")
  assert r.status_code == 403
  assert r.json()["detail"] == "ditolak oleh policy"
