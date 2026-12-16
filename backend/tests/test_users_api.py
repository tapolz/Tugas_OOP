import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.auth.auth import register_error_handlers
from app.core.database import get_session
from app.models import Camera, User, UserCamera
from app.auth.roles import Role
from app.routers import auth as auth_router
from app.routers import users as users_router
from app.core.security import hash_password

PASSWORDS = {
  "super": "pw-super", "ani": "pw-ani", "cici": "pw-cici", "budi": "pw-budi", "dedi": "pw-dedi",
}


@pytest.fixture
def client():
  engine = create_engine(
    "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
  )
  SQLModel.metadata.create_all(engine)
  roles = {
    "super": Role.SUPER_ADMIN, "ani": Role.ADMIN, "cici": Role.ADMIN,
    "budi": Role.USER, "dedi": Role.USER,
  }
  with Session(engine) as s:
    for name, role in roles.items():
      s.add(User(name=name.title(), email=f"{name}@x.id",
                 password_hash=hash_password(PASSWORDS[name]), role=role))
    s.add(Camera(name="Kamera 1", path_name="cam1", host="h", port=554, stream="s"))
    s.commit()
    camera_id = s.exec(select(Camera.id)).first()

  def override_session():
    with Session(engine) as s:
      yield s

  app = FastAPI()
  register_error_handlers(app)
  app.include_router(auth_router.router)
  app.include_router(users_router.router)
  app.dependency_overrides[get_session] = override_session
  with TestClient(app) as c:
    c.engine = engine
    c.camera_id = camera_id
    yield c


def login(c, name, password=None):
  return c.post("/api/auth/login",
                json={"email": f"{name}@x.id", "password": password or PASSWORDS[name]})


def H(c, name):
  token = login(c, name).json()["token"]
  return {"Authorization": f"Bearer {token}"}


def uid(c, name):
  with Session(c.engine) as s:
    return s.exec(select(User.id).where(User.email == f"{name}@x.id")).one()


def new_user(email="eko@x.id", **extra):
  return {"name": "Eko", "email": email, "password": "password123", **extra}


def test_list_tanpa_token_401(client):
  assert client.get("/api/users").status_code == 401


def test_list_user_biasa_403(client):
  assert client.get("/api/users", headers=H(client, "budi")).status_code == 403


def test_list_admin_ok(client):
  r = client.get("/api/users", headers=H(client, "ani"))
  assert r.status_code == 200
  data = r.json()
  assert len(data) == 5
  assert all("password_hash" not in u and "cameraIds" in u for u in data)


def test_buat_user_default_role(client):
  r = client.post("/api/users", json=new_user(), headers=H(client, "ani"))
  assert r.status_code == 201
  assert r.json()["role"] == "user"
  assert login(client, "eko", "password123").status_code == 200


def test_user_biasa_tidak_boleh_buat(client):
  r = client.post("/api/users", json=new_user(), headers=H(client, "budi"))
  assert r.status_code == 403


def test_admin_tidak_boleh_buat_admin(client):
  r = client.post("/api/users", json=new_user(role="admin"), headers=H(client, "ani"))
  assert r.status_code == 403


def test_super_admin_boleh_buat_admin(client):
  r = client.post("/api/users", json=new_user(role="admin"), headers=H(client, "super"))
  assert r.status_code == 201
  assert r.json()["role"] == "admin"


@pytest.mark.parametrize("actor", ["super", "ani"])
def test_tidak_ada_yang_boleh_buat_super_admin(client, actor):
  r = client.post("/api/users", json=new_user(role="super_admin"), headers=H(client, actor))
  assert r.status_code == 403


def test_email_dobel_409(client):
  r = client.post("/api/users", json=new_user("BUDI@x.id"), headers=H(client, "ani"))
  assert r.status_code == 409


def test_password_terlalu_pendek_422(client):
  body = new_user()
  body["password"] = "pendek"
  assert client.post("/api/users", json=body, headers=H(client, "ani")).status_code == 422


def test_role_tidak_dikenal_422(client):
  r = client.post("/api/users", json=new_user(role="owner"), headers=H(client, "super"))
  assert r.status_code == 422


def test_super_admin_naikkan_user(client):
  r = client.patch(f"/api/users/{uid(client, 'budi')}", json={"role": "admin"},
                   headers=H(client, "super"))
  assert r.status_code == 200
  assert r.json()["role"] == "admin"


def test_admin_tidak_boleh_naikkan_user(client):
  r = client.patch(f"/api/users/{uid(client, 'budi')}", json={"role": "admin"},
                   headers=H(client, "ani"))
  assert r.status_code == 403


def test_super_admin_tidak_bisa_ubah_role_sendiri(client):
  r = client.patch(f"/api/users/{uid(client, 'super')}", json={"role": "user"},
                   headers=H(client, "super"))
  assert r.status_code == 403


def test_super_admin_tidak_bisa_nonaktifkan_diri(client):
  r = client.patch(f"/api/users/{uid(client, 'super')}", json={"isActive": False},
                   headers=H(client, "super"))
  assert r.status_code == 403


def test_admin_tidak_bisa_menyentuh_super_admin(client):
  headers = H(client, "ani")
  sid = uid(client, "super")
  assert client.patch(f"/api/users/{sid}", json={"isActive": False}, headers=headers).status_code == 403
  assert client.patch(f"/api/users/{sid}", json={"name": "Hack"}, headers=headers).status_code == 403


def test_nonaktifkan_user_memutus_sesi(client):
  budi = H(client, "budi")
  r = client.patch(f"/api/users/{uid(client, 'budi')}", json={"isActive": False},
                   headers=H(client, "ani"))
  assert r.status_code == 200
  assert client.get("/api/auth/me", headers=budi).status_code == 401
  assert login(client, "budi").status_code == 403


def test_admin_ubah_nama_user(client):
  r = client.patch(f"/api/users/{uid(client, 'budi')}", json={"name": "Budi Baru"},
                   headers=H(client, "ani"))
  assert r.status_code == 200
  assert r.json()["name"] == "Budi Baru"


def test_admin_tidak_boleh_ubah_admin_lain(client):
  r = client.patch(f"/api/users/{uid(client, 'cici')}", json={"name": "X"},
                   headers=H(client, "ani"))
  assert r.status_code == 403


def test_ganti_password_sendiri(client):
  headers = H(client, "super")
  r = client.patch(f"/api/users/{uid(client, 'super')}", json={"password": "password-baru"},
                   headers=headers)
  assert r.status_code == 200
  assert client.get("/api/auth/me", headers=headers).status_code == 200
  assert login(client, "super").status_code == 401
  assert login(client, "super", "password-baru").status_code == 200


def test_reset_password_user_mencabut_token(client):
  budi = H(client, "budi")
  r = client.patch(f"/api/users/{uid(client, 'budi')}", json={"password": "password-baru"},
                   headers=H(client, "ani"))
  assert r.status_code == 200
  assert client.get("/api/auth/me", headers=budi).status_code == 401
  assert login(client, "budi", "password-baru").status_code == 200


def test_email_dobel_saat_ubah_409(client):
  r = client.patch(f"/api/users/{uid(client, 'budi')}", json={"email": "dedi@x.id"},
                   headers=H(client, "ani"))
  assert r.status_code == 409


def test_hapus_user(client):
  budi_id = uid(client, "budi")
  assert client.delete(f"/api/users/{budi_id}", headers=H(client, "ani")).status_code == 204
  assert login(client, "budi").status_code == 401


def test_hapus_diri_sendiri_403(client):
  assert client.delete(f"/api/users/{uid(client, 'ani')}", headers=H(client, "ani")).status_code == 403


def test_hapus_super_admin_403(client):
  assert client.delete(f"/api/users/{uid(client, 'super')}", headers=H(client, "ani")).status_code == 403


def test_admin_tidak_boleh_hapus_admin(client):
  assert client.delete(f"/api/users/{uid(client, 'cici')}", headers=H(client, "ani")).status_code == 403


def test_hapus_user_tidak_ada_404(client):
  assert client.delete("/api/users/9999", headers=H(client, "ani")).status_code == 404


def test_tugaskan_kamera(client):
  wanted = ["local", client.camera_id]
  r = client.put(f"/api/users/{uid(client, 'budi')}/cameras", json={"cameraIds": wanted},
                 headers=H(client, "ani"))
  assert r.status_code == 200
  assert sorted(r.json()["cameraIds"]) == sorted(wanted)
  r = client.put(f"/api/users/{uid(client, 'budi')}/cameras", json={"cameraIds": ["local"]},
                 headers=H(client, "ani"))
  assert r.json()["cameraIds"] == ["local"]


def test_kamera_tidak_dikenal_400(client):
  r = client.put(f"/api/users/{uid(client, 'budi')}/cameras", json={"cameraIds": ["ngawur"]},
                 headers=H(client, "ani"))
  assert r.status_code == 400


def test_tugaskan_ke_admin_400(client):
  r = client.put(f"/api/users/{uid(client, 'cici')}/cameras", json={"cameraIds": ["local"]},
                 headers=H(client, "super"))
  assert r.status_code == 400


def test_admin_tidak_boleh_tugaskan_ke_admin(client):
  r = client.put(f"/api/users/{uid(client, 'cici')}/cameras", json={"cameraIds": ["local"]},
                 headers=H(client, "ani"))
  assert r.status_code == 403


def test_user_biasa_tidak_boleh_tugaskan(client):
  r = client.put(f"/api/users/{uid(client, 'dedi')}/cameras", json={"cameraIds": ["local"]},
                 headers=H(client, "budi"))
  assert r.status_code == 403


def test_hapus_user_ikut_hapus_penugasan(client):
  budi_id = uid(client, "budi")
  headers = H(client, "ani")
  client.put(f"/api/users/{budi_id}/cameras", json={"cameraIds": ["local"]}, headers=headers)
  assert client.delete(f"/api/users/{budi_id}", headers=headers).status_code == 204
  with Session(client.engine) as s:
    assert s.exec(select(UserCamera).where(UserCamera.user_id == budi_id)).all() == []
