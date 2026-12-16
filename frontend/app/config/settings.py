import os

API_BASE = os.environ.get("API_BASE_URL", "http://localhost:8000").rstrip("/")

REFRESH_HISTORY_MS = 10_000
FRAME_TICK_MS = 66
LOCAL_CAMERA_ID = "local"
DEFAULT_THRESHOLD = 0.40
PROB_HISTORY_MAX = 60

