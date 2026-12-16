import asyncio
import json
import os
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from sqlmodel import Session, select

from app.auth.access import (
  HistoryDeleter, HistoryUser, LiveUser, allowed_camera_ids, can_see,
  ensure_camera_access, ensure_permission,
)
from app.core.database import SessionDep
from app.models import (
  Camera, HistoryItem, StatsResponse, ViolenceEvent, ViolenceEventPublic,
)
from app.auth.roles import Permission
import re
from app.media.recorder import CLIP_DIR, THUMB_DIR, coverage, cut_clip
from app.core.config import THR_ON


router = APIRouter(prefix="/api/detection", tags=["detection"])

LOCAL_CAMERA_ID = "local"

PLAY_DIR = os.path.join(CLIP_DIR, "_playback")
MAX_PLAY_SEC = 600
_CAM_ID = re.compile(r"^[\w-]+$")

def _svc(request: Request):
  return getattr(request.app.state, "detection", None)


def _utc_naive(dt: datetime) -> datetime:
  if dt.tzinfo is None:
    return dt
  return dt.astimezone(timezone.utc).replace(tzinfo=None)


@router.get("/recordings")
def recordings(camera_id: str, session: SessionDep, user: HistoryUser):
  if not _CAM_ID.match(camera_id):
    raise HTTPException(status_code=400, detail="camera_id tidak valid")
  ensure_camera_access(session, user, camera_id)
  return [{"start": _iso(a), "end": _iso(b)} for a, b in coverage(camera_id)]


@router.get("/recordings/play")
def recording_play(camera_id: str, start: datetime, end: datetime, session: SessionDep, user: HistoryUser):
  if not _CAM_ID.match(camera_id):
    raise HTTPException(status_code=400, detail="camera_id tidak valid")
  ensure_camera_access(session, user, camera_id)
  t0, t1 = _utc_naive(start), _utc_naive(end)
  dur = (t1 - t0).total_seconds()
  if dur <= 0 or dur > MAX_PLAY_SEC:
    raise HTTPException(status_code=400, detail=f"Durasi harus 1..{MAX_PLAY_SEC} detik")

  key = f"{int(t0.replace(tzinfo=timezone.utc).timestamp())}_{int(dur)}.mp4"
  out = os.path.join(PLAY_DIR, camera_id, key)
  if not os.path.isfile(out) and not cut_clip(camera_id, t0, t1, out):
    raise HTTPException(status_code=404, detail="Tidak ada rekaman di rentang itu")
  return FileResponse(out, media_type="video/mp4")


@router.get("/status")
def status(request: Request, session: SessionDep, user: LiveUser):
  svc = _svc(request)
  if svc is None:
    return {"enabled": False, "cameras": {}}
  allowed = allowed_camera_ids(session, user)
  return {
    "enabled": True,
    "cameras": {cid: st for cid, st in svc.snapshot().items() if can_see(allowed, cid)},
  }


def _clip_path(ev: ViolenceEvent) -> str:
  return os.path.join(CLIP_DIR, ev.camera_id, f"{ev.id}.mp4")


def _thumb_path(ev: ViolenceEvent) -> str:
  return os.path.join(THUMB_DIR, ev.camera_id, f"{ev.id}.jpg")


def _iso(dt: datetime) -> str:
  return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


def _camera_names(session: Session, ids: set[str]) -> dict[str, str]:
  names = {LOCAL_CAMERA_ID: "Local Camera"}
  rest = [i for i in ids if i != LOCAL_CAMERA_ID]
  if rest:
    for cam in session.exec(select(Camera).where(Camera.id.in_(rest))).all():
      names[cam.id] = cam.name
  return names


def _limit_to_visible(q, session: Session, user, camera_id: str | None):
  allowed = allowed_camera_ids(session, user)
  if camera_id:
    if not can_see(allowed, camera_id):
      raise HTTPException(status_code=403, detail="Anda tidak punya akses ke kamera ini.")
    return q.where(ViolenceEvent.camera_id == camera_id)
  if allowed is None:
    return q
  if not allowed:
    return None
  return q.where(ViolenceEvent.camera_id.in_(allowed))


def _event_for(session: Session, user, event_id: int) -> ViolenceEvent:
  ev = session.get(ViolenceEvent, event_id)
  if ev is None:
    raise HTTPException(status_code=404, detail="Event tidak ditemukan")
  ensure_camera_access(session, user, ev.camera_id)
  return ev


@router.get("/events", response_model=list[ViolenceEventPublic])
def events(
  session: SessionDep,
  user: HistoryUser,
  camera_id: str | None = None,
  limit: int = Query(default=50, ge=1, le=500),
):
  q = select(ViolenceEvent).order_by(ViolenceEvent.id.desc()).limit(limit)
  q = _limit_to_visible(q, session, user, camera_id)
  if q is None:
    return []
  return [
    ViolenceEventPublic(
      id=e.id,
      camera_id=e.camera_id,
      started_at=e.started_at,
      ended_at=e.ended_at,
      peak_prob=e.peak_prob,
      has_video=os.path.isfile(_clip_path(e)),
    )
    for e in session.exec(q).all()
  ]


@router.get("/history", response_model=list[HistoryItem])
def history(
  request: Request,
  session: SessionDep,
  user: HistoryUser,
  camera_id: str | None = None,
  limit: int = Query(default=200, ge=1, le=500),
  offset: int = Query(default=0, ge=0),
):
  q = (
    select(ViolenceEvent)
    .order_by(ViolenceEvent.started_at.desc(), ViolenceEvent.id.desc())
    .offset(offset)
    .limit(limit)
  )
  q = _limit_to_visible(q, session, user, camera_id)
  if q is None:
    return []
  rows = session.exec(q).all()
  names = _camera_names(session, {e.camera_id for e in rows})
  now = datetime.now(timezone.utc).replace(tzinfo=None)

  out: list[HistoryItem] = []
  for e in rows:
    assert e.id is not None
    ongoing = e.ended_at is None
    end = e.ended_at or now
    out.append(
      HistoryItem(
        id=e.id,
        cameraId=e.camera_id,
        cameraName=names.get(e.camera_id, "Kamera dihapus"),
        startedAt=_iso(e.started_at),
        endedAt=_iso(e.ended_at) if e.ended_at else None,
        durationSec=max(0, round((end - e.started_at).total_seconds())),
        peakProb=e.peak_prob,
        thumbUrl=(
          str(request.url_for("event_thumbnail", event_id=e.id))
          if os.path.isfile(_thumb_path(e)) else None
        ),
        videoUrl=(
          str(request.url_for("event_video", event_id=e.id))
          if os.path.isfile(_clip_path(e)) else None
        ),
        ongoing=ongoing,
      )
    )
  return out


HIST_BINS = 10


@router.get("/stats", response_model=StatsResponse)
def stats(
  session: SessionDep,
  user: HistoryUser,
  camera_id: str | None = None,
  days: int | None = Query(default=None, ge=1, le=365),
):
  edges = [round(i / HIST_BINS, 2) for i in range(HIST_BINS + 1)]
  bins = [0] * HIST_BINS

  q = select(ViolenceEvent.peak_prob)
  q = _limit_to_visible(q, session, user, camera_id)
  if q is None:
    return StatsResponse(total=0, threshold=THR_ON, edges=edges, bins=bins)

  if days is not None:
    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
    q = q.where(ViolenceEvent.started_at >= since)

  probs = session.exec(q).all()
  for p in probs:
    idx = min(int(p * HIST_BINS), HIST_BINS - 1)
    bins[max(idx, 0)] += 1

  return StatsResponse(total=len(probs), threshold=THR_ON, edges=edges, bins=bins)


@router.get("/events/{event_id}/video")
def event_video(event_id: int, session: SessionDep, user: HistoryUser, download: bool = False):
  if download:
    ensure_permission(user, Permission.EXPORT_HISTORY)
  ev = _event_for(session, user, event_id)
  path = _clip_path(ev)
  if not os.path.isfile(path):
    raise HTTPException(status_code=404, detail="Klip belum tersedia")
  if not download:
    return FileResponse(path, media_type="video/mp4")

  stamp = ev.started_at.strftime("%Y%m%d-%H%M%S")
  return FileResponse(
    path,
    media_type="video/mp4",
    filename=f"kejadian-{ev.id}-{stamp}.mp4",
    content_disposition_type="attachment",
  )


@router.get("/events/{event_id}/thumbnail")
def event_thumbnail(event_id: int, session: SessionDep, user: HistoryUser):
  ev = _event_for(session, user, event_id)
  path = _thumb_path(ev)
  if not os.path.isfile(path):
    raise HTTPException(status_code=404, detail="Thumbnail tidak tersedia")
  return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.delete("/events/{event_id}", status_code=204)
def delete_event(event_id: int, session: SessionDep, user: HistoryDeleter):
  ev = session.get(ViolenceEvent, event_id)
  if ev is None:
    raise HTTPException(status_code=404, detail="Event tidak ditemukan")
  if ev.ended_at is None:
    raise HTTPException(status_code=409, detail="Kejadian masih berlangsung, belum bisa dihapus.")
  for path in (_clip_path(ev), _thumb_path(ev)):
    try:
      os.remove(path)
    except FileNotFoundError:
      pass
  session.delete(ev)
  session.commit()


@router.get("/stream")
async def detection_stream(request: Request, session: SessionDep, user: LiveUser):
  svc = _svc(request)
  if svc is None:
    raise HTTPException(status_code=503, detail="Detection is disabled")
  allowed = allowed_camera_ids(session, user)

  async def gen():
    q = svc.subscribe()
    try:
      yield "retry: 3000\n\n"
      yield f"event: snapshot\ndata: {json.dumps({c: st for c, st in svc.snapshot().items() if can_see(allowed, c)})}\n\n"
      while not await request.is_disconnected():
        try:
          msg = await asyncio.wait_for(q.get(), timeout=15)
        except asyncio.TimeoutError:
          yield ": ping\n\n"
          continue
        if can_see(allowed, msg.get("camera_id", "")):
          yield f"data: {json.dumps(msg)}\n\n"
    finally:
      svc.unsubscribe(q)

  return StreamingResponse(
    gen(),
    media_type="text/event-stream",
    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
  )
