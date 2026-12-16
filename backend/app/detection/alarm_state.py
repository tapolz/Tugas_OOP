from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum, auto

from app.core.config import N_OFF, N_ON, THR_OFF, THR_ON
from app.core.timeutil import utcnow

PEAK_SAVE_MARGIN = 0.01


class Transition(Enum):
  NONE = auto()
  STARTED = auto()
  ENDED = auto()
  PEAK_RAISED = auto()


@dataclass
class CamState:
  cam_id: str = ""
  prob: float | None = None
  alarm: bool = False
  hits: int = 0
  misses: int = 0
  peak: float = 0.0
  peak_saved: float = 0.0
  last_end_ts: float = 0.0
  latency_ms: float | None = None
  updated_at: str | None = None
  event_id: int | None = None
  started_at: datetime | None = None
  cam_name: str = ""
  tg_key: str | None = None

  def public(self) -> dict:
    return {
      "prob": self.prob,
      "alarm": self.alarm,
      "peak": self.peak if self.alarm else None,
      "event_id": self.event_id,
      "latency_ms": self.latency_ms,
      "updated_at": self.updated_at,
      "threshold": THR_ON
    }

  def reset_after_lost(self) -> None:
    self.alarm, self.hits, self.misses = False, 0, 0
    self.prob, self.last_end_ts = None, 0.0


def advance(st: CamState, p: float, end_ts: float, latency_ms: float) -> Transition:
  st.last_end_ts = end_ts
  st.prob = p
  st.latency_ms = round(latency_ms, 1)
  st.updated_at = datetime.now(timezone.utc).isoformat()

  if not st.alarm:
    st.hits = st.hits + 1 if p >= THR_ON else 0
    if st.hits < N_ON:
      return Transition.NONE
    st.alarm, st.misses, st.peak = True, 0, p
    st.started_at = utcnow()
    return Transition.STARTED

  st.peak = max(st.peak, p)
  st.misses = st.misses + 1 if p < THR_OFF else 0
  if st.misses >= N_OFF:
    st.alarm, st.hits = False, 0
    return Transition.ENDED
  if st.peak > st.peak_saved + PEAK_SAVE_MARGIN:
    return Transition.PEAK_RAISED
  return Transition.NONE
