import asyncio
import logging
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session, select

from app.camera_stream import LOCAL_CAMERA_ID, stream_registry
from app.camera_url import build_rtsp_url
from app.config import CORS_ORIGINS, DETECTION_ENABLED, RECORD_ENABLED, VIOLENCE_FP16
from app.database import create_db_and_tables, engine
from app.models import Camera
from app.recorder import cleanup_old, recorder
from app.routers import cameras, detection

if TYPE_CHECKING:
  from app.detection import DetectionService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app.main")

RECORDER_CHECK_INTERVAL_S = 30   # cek ffmpeg yang mati
CLEANUP_EVERY_N_CHECKS = 120     # hapus rekaman lama tiap 120 x 30 dtk = 1 jam


async def _recorder_watchdog() -> None:
  """Hidupkan ulang ffmpeg yang mati dan hapus rekaman lama secara berkala."""
  checks = 0
  while True:
    await asyncio.sleep(RECORDER_CHECK_INTERVAL_S)
    await asyncio.to_thread(recorder.ensure_alive)
    checks += 1
    if checks % CLEANUP_EVERY_N_CHECKS == 0:
      await asyncio.to_thread(cleanup_old)


def _start_always_on_cameras() -> None:
  """Kamera bermode "always" langsung ditarik (dan direkam) sejak server hidup."""
  with Session(engine) as session:
    cameras_always = session.exec(select(Camera).where(Camera.connect_mode == "always")).all()
    for cam in cameras_always:
      url = build_rtsp_url(cam)
      stream_registry.get_or_create(
        camera_id=cam.id,
        source=url,
        connect_mode=cam.connect_mode,
      )
      if RECORD_ENABLED:
        recorder.start(str(cam.id), url)


async def _start_detection() -> "DetectionService | None":
  """Muat model dan jalankan deteksi. None bila dimatikan atau model gagal dimuat."""
  if not DETECTION_ENABLED:
    return None
  try:
    # import di sini: torch/transformers berat dan tidak perlu bila deteksi mati
    from app.detection import DetectionService
    from app.violence_model import load_detector

    detector = await asyncio.to_thread(load_detector, None, None, VIOLENCE_FP16)
    service = DetectionService(detector)
    service.start(asyncio.get_running_loop())
    return service
  except Exception:
    log.exception("Deteksi dinonaktifkan: model gagal dimuat")
    return None


@asynccontextmanager
async def lifespan(app: FastAPI):
  create_db_and_tables()
  _start_always_on_cameras()
  rec_task = asyncio.create_task(_recorder_watchdog()) if RECORD_ENABLED else None
  app.state.detection = await _start_detection()

  local = stream_registry.get(LOCAL_CAMERA_ID)
  if local:
    local.start_background()

  yield

  if app.state.detection:
    app.state.detection.stop()
  if rec_task:
    rec_task.cancel()
  recorder.stop_all()
  stream_registry.stop_all()


app = FastAPI(title="Camera Backend API", lifespan=lifespan)

app.add_middleware(
  CORSMiddleware,
  allow_origins=CORS_ORIGINS,
  allow_credentials=False,
  allow_methods=["*"],
  allow_headers=["*"],
)

app.include_router(cameras.router)
app.include_router(detection.router)


@app.get("/")
def health_check():
  return {"status": "ok"}