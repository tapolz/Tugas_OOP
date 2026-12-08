from typing import Literal
from uuid import uuid4
from pydantic import BaseModel, Field as PydanticField
from sqlmodel import Field, SQLModel
from datetime import datetime
from sqlmodel import Field, SQLModel
from pydantic import NaiveDatetime


# --- Tabel Database (SQLite) ---
class Camera(SQLModel, table=True):
  id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
  name: str
  path_name: str = Field(unique=True, index=True)
  host: str
  port: int
  stream: str
  username: str | None = None
  password: str | None = None
  connect_mode: str = Field(default="while_watched")
  has_signal: bool = Field(default=False)
  thumbnail: str | None = None


# --- Schema Request (Payload dari Form Svelte) ---
class CameraCreate(BaseModel):
  name: str = PydanticField(min_length=1)
  pathName: str = PydanticField(min_length=1, pattern=r"^[a-zA-Z0-9_-]+$")
  host: str = PydanticField(min_length=1)
  port: int = PydanticField(ge=1, le=65535)
  stream: str = PydanticField(min_length=1)
  username: str | None = None
  password: str | None = None
  connectMode: Literal["while_watched", "always"] = "while_watched"


# --- Schema Response ---
class CameraPublic(BaseModel):
  id: str
  name: str
  url: str
  isLocal: bool
  hasSignal: bool
  thumbnail: str | None = None
  statusText: str
  statusType: Literal["normal", "standby"]
  connectMode: str

class ViolenceEvent(SQLModel, table=True):
  id: int | None = Field(default=None, primary_key=True)
  camera_id: str = Field(index=True)
  started_at: NaiveDatetime            # UTC
  ended_at: NaiveDatetime | None = None
  peak_prob: float


class ViolenceEventPublic(BaseModel):
  id: int
  camera_id: str
  started_at: datetime
  ended_at: datetime | None = None
  peak_prob: float
  has_video: bool


class HistoryItem(BaseModel):
  id: int
  cameraId: str
  cameraName: str
  startedAt: str
  endedAt: str | None = None
  durationSec: int
  peakProb: float
  thumbUrl: str | None = None
  videoUrl: str | None = None
  ongoing: bool