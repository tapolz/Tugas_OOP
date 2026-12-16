from datetime import datetime

from pydantic import BaseModel, NaiveDatetime
from sqlmodel import Field, SQLModel


class ViolenceEvent(SQLModel, table=True):
  id: int | None = Field(default=None, primary_key=True)
  camera_id: str = Field(index=True)
  started_at: NaiveDatetime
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


class StatsResponse(BaseModel):
  total: int
  threshold: float
  edges: list[float]
  bins: list[int]
