import asyncio
from urllib.parse import quote
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlmodel import select

from app.auth.access import (
  CameraManager, LiveUser, allowed_camera_ids, can_see, ensure_camera_access,
)
from app.media.camera_stream import stream_registry
from app.core.database import SessionDep
from app.models import Camera, CameraCreate, CameraPublic, UserCamera

router = APIRouter(prefix="/api/cameras", tags=["cameras"])

LOCAL_CAMERA_ID = "local"


def build_rtsp_url(cam: Camera) -> str:
  auth = ""
  if cam.username:
    user = quote(cam.username, safe="")
    pwd = quote(cam.password or "", safe="")
    auth = f"{user}:{pwd}@"
  return f"rtsp://{auth}{cam.host}:{cam.port}/{cam.stream.lstrip('/')}"


def _get_local_camera(request: Request) -> CameraPublic:
  return CameraPublic(
    id=LOCAL_CAMERA_ID,
    name="Local Camera",
    url=str(request.url_for("stream_camera", camera_id=LOCAL_CAMERA_ID)),
    isLocal=True,
    hasSignal=True,
    thumbnail=None,
    statusText="Online",
    statusType="normal",
    connectMode="while_watched",
  )


def _to_public(cam: Camera, request: Request) -> CameraPublic:
  stream = stream_registry.get(cam.id)
  has_signal = stream.has_signal if stream else cam.has_signal
  is_standby = cam.connect_mode == "while_watched" and not has_signal

  return CameraPublic(
    id=cam.id,
    name=cam.name,
    url=str(request.url_for("stream_camera", camera_id=cam.id)),
    isLocal=False,
    hasSignal=has_signal,
    thumbnail=cam.thumbnail,
    statusText="Standby" if is_standby else ("Online" if has_signal else "Connecting"),
    statusType="standby" if is_standby else "normal",
    connectMode=cam.connect_mode,
  )


@router.get("/{camera_id}/stream", name="stream_camera")
async def stream_camera(camera_id: str, request: Request, session: SessionDep, user: LiveUser):
  ensure_camera_access(session, user, camera_id)
  if camera_id == LOCAL_CAMERA_ID:
    stream = stream_registry.get(LOCAL_CAMERA_ID)
  else:
    cam = session.get(Camera, camera_id)
    if not cam:
      raise HTTPException(status_code=404, detail="Camera not found")
    stream = stream_registry.get_or_create(
      camera_id=cam.id,
      source=build_rtsp_url(cam),
      connect_mode=cam.connect_mode,
    )

  if stream is None:
    raise HTTPException(status_code=503, detail="Stream is not available")

  async def frame_generator():
    stream.add_viewer()
    last_frame_id = -1
    try:
      while not await request.is_disconnected():
        frame_id, frame = stream.get_frame()
        if frame is not None and frame_id != last_frame_id:
            last_frame_id = frame_id
            yield (
              b"--frame\r\n"
              b"Content-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
            )
        else:
          await asyncio.sleep(0.005)
    finally:
      stream.remove_viewer()

  return StreamingResponse(
    frame_generator(),
    media_type="multipart/x-mixed-replace; boundary=frame",
  )


@router.post("", response_model=CameraPublic, status_code=201)
def create_camera(payload: CameraCreate, request: Request, session: SessionDep, user: CameraManager):
  if payload.pathName.lower() == LOCAL_CAMERA_ID:
      raise HTTPException(
        status_code=400,
        detail="Path name 'local' is reserved for the local camera.",
      )

  existing = session.exec(
      select(Camera).where(Camera.path_name == payload.pathName)
  ).first()
  if existing:
      raise HTTPException(
        status_code=409,
        detail=f"Path name '{payload.pathName}' is already in use.",
      )

  db_camera = Camera(
    name=payload.name,
    path_name=payload.pathName,
    host=payload.host,
    port=payload.port,
    stream=payload.stream,
    username=payload.username,
    password=payload.password,
    connect_mode=payload.connectMode,
  )
  session.add(db_camera)
  session.commit()
  session.refresh(db_camera)

  if db_camera.connect_mode == "always":
    stream_registry.get_or_create(
      camera_id=db_camera.id,
      source=build_rtsp_url(db_camera),
      connect_mode=db_camera.connect_mode,
    )

  return _to_public(db_camera, request)


@router.get("", response_model=list[CameraPublic])
def list_cameras(
  request: Request,
  session: SessionDep,
  user: LiveUser,
  include_local: bool = Query(default=False),
):
  allowed = allowed_camera_ids(session, user)
  query = select(Camera)
  if allowed is not None:
    query = query.where(Camera.id.in_(allowed))
  result = [_to_public(cam, request) for cam in session.exec(query).all()]

  if include_local and can_see(allowed, LOCAL_CAMERA_ID):
    result.insert(0, _get_local_camera(request))

  return result


@router.get("/{camera_id}", response_model=CameraPublic)
def get_camera(camera_id: str, request: Request, session: SessionDep, user: LiveUser):
  ensure_camera_access(session, user, camera_id)
  if camera_id == LOCAL_CAMERA_ID:
    return _get_local_camera(request)

  cam = session.get(Camera, camera_id)
  if not cam:
    raise HTTPException(status_code=404, detail="Camera not found")
  return _to_public(cam, request)


@router.delete("/{camera_id}", status_code=204)
def delete_camera(camera_id: str, session: SessionDep, user: CameraManager):
  if camera_id == LOCAL_CAMERA_ID:
    raise HTTPException(status_code=400, detail="Local camera cannot be deleted")

  cam = session.get(Camera, camera_id)
  if not cam:
    raise HTTPException(status_code=404, detail="Camera not found")

  stream_registry.remove(camera_id)
  for link in session.exec(select(UserCamera).where(UserCamera.camera_id == camera_id)).all():
    session.delete(link)
  session.delete(cam)
  session.commit()
