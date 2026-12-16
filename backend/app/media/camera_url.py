from urllib.parse import quote

from app.models import Camera


def build_rtsp_url(cam: Camera) -> str:
  auth = ""
  if cam.username:
    user = quote(cam.username, safe="")
    pwd = quote(cam.password or "", safe="")
    auth = f"{user}:{pwd}@"
  return f"rtsp://{auth}{cam.host}:{cam.port}/{cam.stream.lstrip('/')}"
