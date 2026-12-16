import os

SNAP_ENABLED = os.environ.get("SNAPSHOT_ENABLED", "1") == "1"
SNAP_FRAME = int(os.environ.get("TELEGRAM_SNAP_FRAME", 8))
SNAP_MAX_W = int(os.environ.get("TELEGRAM_SNAP_MAX_W", 960))
SNAP_QUALITY = int(os.environ.get("TELEGRAM_SNAP_QUALITY", 85))

REC_SEG_SEC = 30

LOCAL_CAMERA_NAME = "Local Camera"
THR_ON = float(os.environ.get("VIOLENCE_THR_ON", 0.4))
N_ON = int(os.environ.get("VIOLENCE_N_ON", 1))
THR_OFF = float(os.environ.get("VIOLENCE_THR_OFF", 0.2))
N_OFF = int(os.environ.get("VIOLENCE_N_OFF", 3))
STRIDE = float(os.environ.get("VIOLENCE_STRIDE", 1.0))
MAX_BATCH = int(os.environ.get("VIOLENCE_MAX_BATCH", 4))
PRE_ROLL = float(os.environ.get("CLIP_PRE_ROLL", 6.0))
POST_ROLL = float(os.environ.get("CLIP_POST_ROLL", 3.0))

RECORD_ENABLED = os.environ.get("RECORD_ENABLED", "1") == "1"
DETECTION_ENABLED = os.environ.get("DETECTION_ENABLED", "1") == "1"
VIOLENCE_FP16 = os.environ.get("VIOLENCE_FP16", "0") == "1"
CORS_ORIGINS = [o.strip() for o in os.environ.get("CORS_ORIGINS", "*").split(",") if o.strip()]

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "9203561511:AAHFUK-Fk3kHmpmohrVCWhuWbto06ViNg-0").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "8721131904").strip()
TELEGRAM_ENABLED = (
  bool(TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID)
  and os.environ.get("TELEGRAM_ENABLED", "1") == "1"
)
TELEGRAM_API_BASE = os.environ.get("TELEGRAM_API_BASE", "https://api.telegram.org").rstrip("/")
TELEGRAM_COOLDOWN = float(os.environ.get("TELEGRAM_COOLDOWN", 30))
TELEGRAM_TZ = os.environ.get("TELEGRAM_TZ", "Asia/Jakarta")
