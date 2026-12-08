import os

API_BASE = os.environ.get("API_BASE_URL", "http://localhost:8000").rstrip("/")

REFRESH_HISTORY_MS = 10_000   # auto-refresh halaman History
FRAME_TICK_MS = 66            # ~15 fps untuk preview live
LOCAL_CAMERA_ID = "local"

BG = "#f9fafb"
CARD = "#ffffff"
BORDER = "#e5e7eb"
TEXT = "#111827"
MUTED = "#6b7280"
FAINT = "#9ca3af"
ACCENT = "#1a56db"
ACCENT_HOVER = "#1e40af"
DANGER = "#dc2626"
DANGER_BG = "#fef2f2"
OK = "#15803d"
OK_BG = "#f0fdf4"
VIDEO_BG = "#18181b"