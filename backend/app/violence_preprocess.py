import cv2
import numpy as np

IMG_SIZE = 256
N_FRAMES = 16
SRC_FPS = 15
WINDOW_SEC = 5
BUFFER_FRAMES = SRC_FPS * WINDOW_SEC 


def prepare_frame(frame_bgr: np.ndarray, size: int = IMG_SIZE) -> np.ndarray:
  h, w = frame_bgr.shape[:2]
  scale = size / max(h, w)
  nh, nw = round(h * scale), round(w * scale)
  small = cv2.resize(frame_bgr, (nw, nh), interpolation=cv2.INTER_AREA)
  small = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
  out = np.zeros((size, size, 3), np.uint8)
  top, left = (size - nh) // 2, (size - nw) // 2
  out[top:top + nh, left:left + nw] = small
  return out


def clip_indices(n_available: int = BUFFER_FRAMES) -> np.ndarray:
  return np.linspace(0, n_available - 1, N_FRAMES).round().astype(int)