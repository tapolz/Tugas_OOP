import asyncio
import os
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.auth.auth import register_error_handlers
from app.core.database import get_session
from app.models import Camera, User, UserCamera, ViolenceEvent
from app.auth.roles import ROLE_PERMISSIONS, Permission, Role
from app.routers import auth as auth_router
from app.routers import cameras as cameras_router
from app.routers import detection as detection_router
from app.routers import users as users_router
from app.core.security import hash_password

PASSWORDS = {"super": "pw-super", "ani": "pw-ani", "budi": "pw-budi", "dedi": "pw-dedi"}
ROLES = {"super": Role.SUPER_ADMIN, "ani": Role.ADMIN, "budi": Role.USER, "dedi": Role.USER}
T0 = datetime(2026, 1, 1, 10, 0, 0)


class FakeDetection:

  def __init__(self, messages=()):
    self.messages = list(messages)

  def snapshot(self):
    return {"cam1": {"alarm": False}, "cam2": {"alarm": True}, "local": {"alarm": False}}

  def subscribe(self):
    q: asyncio.Queue = asyncio.Queue()
    for m in self.messages:
      q.put_nowait(m)
    return q

  def unsubscribe(self, q):
    pass


@pytest.fixture
def client(tmp_path, monkeypatch):
  clips, thumbs = tmp_path / "clips", tmp_path / "thumbs"
  monkeypatch.setattr(detection_router, "CLIP_DIR", str(clips))
  monkeypatch.setattr(detection_router, "THUMB_DIR", str(thumbs))
  monkeypatch.setattr(detection_router, "coverage", lambda cam_id: [(T0, T0 + timedelta(minutes=5))])
  monkeypatch.setattr(cameras_router, "stream_registry", SimpleNamespace(
    get=lambda cid: None, get_or_create=lambda **kw: None, remove=lambda cid: None,
  ))

  engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
  SQLModel.metadata.create_all(engine)
  with Session(engine) as s:
    for name, role in ROLES.items():
      s.add(User(name=name.title(), email=f"{name}@x.id",
                 password_hash=hash_password(PASSWORDS[name]), role=role))
    s.add(Camera(id="cam1", name="Kamera 1", path_name="cam1", host="h", port=554, stream="s"))
    s.add(Camera(id="cam2", name="Kamera 2", path_name="cam2", host="h", port=554, stream="s"))
    s.commit()
    budi = s.exec(select(User).where(User.email == "budi@x.id")).one()
    s.add(UserCamera(user_id=budi.id, camera_id="cam1"))
    s.add(ViolenceEvent(id=1, camera_id="cam1", started_at=T0, ended_at=T0 + timedelta(seconds=30), peak_prob=0.9))
    s.add(ViolenceEvent(id=2, camera_id="cam2", started_at=T0, ended_at=T0 + timedelta(seconds=30), peak_prob=0.8))
    s.add(ViolenceEvent(id=3, camera_id="cam1", started_at=T0 + timedelta(hours=1), peak_prob=0.7))
    s.commit()

  for cam, ev in (("cam1", 1), ("cam2", 2)):
    (clips / cam).mkdir(parents=True)
    (clips / cam / f"{ev}.mp4").write_bytes(b"video")
  (thumbs / "cam1").mkdir(parents=True)
  (thumbs / "cam1" / "1.jpg").write_bytes(b"jpg")

  def override_session():
    with Session(engine) as s:
      yield s

  app = FastAPI()
  register_error_handlers(app)
  for r in (auth_router, users_router, cameras_router, detection_router):
    app.include_router(r.router)
  app.state.detection = FakeDetection()
  app.dependency_overrides[get_session] = override_session
  with TestClient(app) as c:
    c.engine = engine
    c.app_ = app
    c.clips, c.thumbs = clips, thumbs
    yield c


def H(c, name):
  r = c.post("/api/auth/login", json={"email": f"{name}@x.id", "password": PASSWORDS[name]})
  return {"Authorization": f"Bearer {r.json()['token']}"}


PROTECTED = [
  ("get", "/api/cameras"),
  ("get", "/api/cameras/cam1"),
  ("get", "/api/cameras/cam1/stream"),
  ("post", "/api/cameras"),
  ("delete", "/api/cameras/cam1"),
  ("get", "/api/detection/status"),
  ("get", "/api/detection/stream"),
  ("get", "/api/detection/events"),
  ("get", "/api/detection/history"),
  ("get", "/api/detection/events/1/video"),
  ("get", "/api/detection/events/1/thumbnail"),
  ("delete", "/api/detection/events/1"),
  ("get", "/api/detection/recordings?camera_id=cam1"),
  ("get", "/api/detection/recordings/play?camera_id=cam1&start=2026-01-01T10:00:00Z&end=2026-01-01T10:00:10Z"),
]


@pytest.mark.parametrize("method,url", PROTECTED)
def test_tanpa_token_401(client, method, url):
  assert getattr(client, method)(url).status_code == 401


def test_daftar_kamera_per_role(client):
  ids = lambda name: sorted(c["id"] for c in client.get("/api/cameras", headers=H(client, name)).json())
  assert ids("ani") == ["cam1", "cam2"]
  assert ids("super") == ["cam1", "cam2"]
  assert ids("budi") == ["cam1"]
  assert ids("dedi") == []


def test_kamera_lokal_hanya_untuk_yang_ditugaskan(client):
  h = H(client, "budi")
  assert "local" not in [c["id"] for c in client.get("/api/cameras?include_local=true", headers=h).json()]
  with Session(client.engine) as s:
    budi = s.exec(select(User).where(User.email == "budi@x.id")).one()
    s.add(UserCamera(user_id=budi.id, camera_id="local"))
    s.commit()
  assert "local" in [c["id"] for c in client.get("/api/cameras?include_local=true", headers=h).json()]
  assert "local" in [c["id"] for c in client.get("/api/cameras?include_local=true", headers=H(client, "ani")).json()]


def test_detail_kamera(client):
  assert client.get("/api/cameras/cam1", headers=H(client, "budi")).status_code == 200
  assert client.get("/api/cameras/cam2", headers=H(client, "budi")).status_code == 403
  assert client.get("/api/cameras/cam2", headers=H(client, "ani")).status_code == 200


def test_kamera_tidak_ada_404_admin_403_user(client):
  assert client.get("/api/cameras/xxx", headers=H(client, "ani")).status_code == 404
  assert client.get("/api/cameras/xxx", headers=H(client, "budi")).status_code == 403


def test_stream_ditolak_untuk_kamera_lain(client):
  assert client.get("/api/cameras/cam2/stream", headers=H(client, "budi")).status_code == 403
  assert client.get("/api/cameras/local/stream", headers=H(client, "budi")).status_code == 403
  assert client.get("/api/cameras/cam1/stream", headers=H(client, "dedi")).status_code == 403


def test_stream_lolos_auth_untuk_yang_berhak(client):
  assert client.get("/api/cameras/local/stream", headers=H(client, "ani")).status_code == 503


def test_user_tidak_boleh_tambah_atau_hapus_kamera(client):
  h = H(client, "budi")
  body = {"name": "K3", "pathName": "k3", "host": "h", "port": 554, "stream": "s"}
  assert client.post("/api/cameras", json=body, headers=h).status_code == 403
  assert client.delete("/api/cameras/cam1", headers=h).status_code == 403


def test_admin_tambah_kamera(client):
  body = {"name": "K3", "pathName": "k3", "host": "h", "port": 554, "stream": "s"}
  assert client.post("/api/cameras", json=body, headers=H(client, "ani")).status_code == 201


def test_hapus_kamera_ikut_hapus_penugasan(client):
  assert client.delete("/api/cameras/cam1", headers=H(client, "ani")).status_code == 204
  with Session(client.engine) as s:
    assert s.exec(select(UserCamera).where(UserCamera.camera_id == "cam1")).all() == []


def test_events_disaring_per_user(client):
  ids = lambda name, q="": sorted(e["id"] for e in client.get(f"/api/detection/events{q}", headers=H(client, name)).json())
  assert ids("ani") == [1, 2, 3]
  assert ids("budi") == [1, 3]
  assert ids("dedi") == []


def test_history_disaring_per_user(client):
  ids = lambda name, q="": sorted(e["id"] for e in client.get(f"/api/detection/history{q}", headers=H(client, name)).json())
  assert ids("ani") == [1, 2, 3]
  assert ids("budi") == [1, 3]
  assert ids("dedi") == []
  assert ids("ani", "?camera_id=cam2") == [2]


def test_history_filter_kamera_lain_403(client):
  h = H(client, "budi")
  assert client.get("/api/detection/history?camera_id=cam2", headers=h).status_code == 403
  assert client.get("/api/detection/events?camera_id=cam2", headers=h).status_code == 403
  assert client.get("/api/detection/history?camera_id=cam1", headers=h).status_code == 200


def test_url_video_dan_thumbnail_di_history_bisa_dipakai_user(client):
  h = H(client, "budi")
  item = next(i for i in client.get("/api/detection/history", headers=h).json() if i["id"] == 1)
  assert item["videoUrl"] and item["thumbUrl"]
  assert client.get(item["videoUrl"], headers=h).status_code == 200
  assert client.get(item["thumbUrl"], headers=h).status_code == 200


def test_video_kamera_sendiri_boleh_kamera_lain_tidak(client):
  h = H(client, "budi")
  assert client.get("/api/detection/events/1/video", headers=h).status_code == 200
  assert client.get("/api/detection/events/2/video", headers=h).status_code == 403
  assert client.get("/api/detection/events/2/thumbnail", headers=h).status_code == 403
  assert client.get("/api/detection/events/2/video", headers=H(client, "ani")).status_code == 200


def test_event_tidak_ada_404(client):
  assert client.get("/api/detection/events/99/video", headers=H(client, "ani")).status_code == 404


def test_user_boleh_ekspor_history_miliknya(client):
  r = client.get("/api/detection/events/1/video?download=true", headers=H(client, "budi"))
  assert r.status_code == 200
  assert "attachment" in r.headers["content-disposition"]


def test_ekspor_butuh_izin_export_history(client, monkeypatch):
  monkeypatch.setitem(ROLE_PERMISSIONS, Role.USER,
                      frozenset({Permission.VIEW_LIVE, Permission.VIEW_HISTORY}))
  h = H(client, "budi")
  assert client.get("/api/detection/events/1/video?download=true", headers=h).status_code == 403
  assert client.get("/api/detection/events/1/video", headers=h).status_code == 200


def test_user_tidak_boleh_hapus_history(client):
  assert client.delete("/api/detection/events/1", headers=H(client, "budi")).status_code == 403


def test_admin_hapus_event_beserta_file(client):
  assert client.delete("/api/detection/events/1", headers=H(client, "ani")).status_code == 204
  assert not (client.clips / "cam1" / "1.mp4").exists()
  assert not (client.thumbs / "cam1" / "1.jpg").exists()
  assert client.delete("/api/detection/events/1", headers=H(client, "ani")).status_code == 404


def test_event_berlangsung_tidak_bisa_dihapus(client):
  assert client.delete("/api/detection/events/3", headers=H(client, "ani")).status_code == 409


def test_rekaman_per_kamera(client):
  h = H(client, "budi")
  assert client.get("/api/detection/recordings?camera_id=cam1", headers=h).status_code == 200
  assert client.get("/api/detection/recordings?camera_id=cam2", headers=h).status_code == 403
  url = "/api/detection/recordings/play?camera_id=cam2&start=2026-01-01T10:00:00Z&end=2026-01-01T10:00:10Z"
  assert client.get(url, headers=h).status_code == 403


def test_status_disaring(client):
  cams = lambda name: set(client.get("/api/detection/status", headers=H(client, name)).json()["cameras"])
  assert cams("ani") == {"cam1", "cam2", "local"}
  assert cams("budi") == {"cam1"}
  assert cams("dedi") == set()


def test_sse_hanya_mengirim_kamera_yang_ditugaskan(client):
  msgs = [{"camera_id": "cam2", "alarm": True}, {"camera_id": "cam1", "alarm": True}]
  fake = FakeDetection(msgs)

  async def collect(user_name):
    with Session(client.engine) as s:
      user = s.exec(select(User).where(User.email == f"{user_name}@x.id")).one()
      calls = {"n": 0}

      async def is_disconnected():
        calls["n"] += 1
        return calls["n"] > 2

      req = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(detection=fake)),
                            is_disconnected=is_disconnected)
      resp = await detection_router.detection_stream(req, s, user)
      return "".join([chunk async for chunk in resp.body_iterator])

  budi = asyncio.run(collect("budi"))
  assert "cam1" in budi and "cam2" not in budi
  ani = asyncio.run(collect("ani"))
  assert "cam1" in ani and "cam2" in ani


def test_sse_mati_503_untuk_yang_berhak(client):
  client.app_.state.detection = None
  assert client.get("/api/detection/stream", headers=H(client, "budi")).status_code == 503


def test_skenario_demo_tiga_akun(client):
  sup = H(client, "super")
  r = client.post("/api/users", json={"name": "Rina", "email": "rina@x.id", "password": "pw-rina-123", "role": "admin"}, headers=sup)
  assert r.status_code == 201
  rina = {"Authorization": "Bearer " + client.post(
    "/api/auth/login", json={"email": "rina@x.id", "password": "pw-rina-123"}).json()["token"]}
  r = client.post("/api/users", json={"name": "Tono", "email": "tono@x.id", "password": "pw-tono-123"}, headers=rina)
  assert r.status_code == 201 and r.json()["role"] == "user"
  tono_id = r.json()["id"]
  assert client.post("/api/users", json={"name": "X", "email": "x@x.id", "password": "pw-xxxx-123", "role": "admin"}, headers=rina).status_code == 403
  assert client.put(f"/api/users/{tono_id}/cameras", json={"cameraIds": ["cam2"]}, headers=rina).status_code == 200
  tono = {"Authorization": "Bearer " + client.post(
    "/api/auth/login", json={"email": "tono@x.id", "password": "pw-tono-123"}).json()["token"]}
  assert [c["id"] for c in client.get("/api/cameras", headers=tono).json()] == ["cam2"]
  assert [e["id"] for e in client.get("/api/detection/history", headers=tono).json()] == [2]
  assert client.get("/api/detection/events/1/video", headers=tono).status_code == 403
  assert client.get("/api/users", headers=tono).status_code == 403
  assert client.delete("/api/detection/events/2", headers=tono).status_code == 403
  client.put(f"/api/users/{tono_id}/cameras", json={"cameraIds": []}, headers=rina)
  assert client.get("/api/cameras", headers=tono).json() == []
  assert client.get("/api/detection/history", headers=tono).json() == []
  client.patch(f"/api/users/{tono_id}", json={"isActive": False}, headers=rina)
  assert client.get("/api/cameras", headers=tono).status_code == 401
