from __future__ import annotations

import logging
import os
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from transformers import AutoConfig, AutoModel

from typing import Any

from app.detection.violence_preprocess import IMG_SIZE, N_FRAMES

log = logging.getLogger(__name__)


VJEPA_ID = "facebook/vjepa2-vitl-fpc64-256"
_MEAN = (0.485, 0.456, 0.406)
_STD = (0.229, 0.224, 0.225)


class VJEPA2Video(nn.Module):
  def __init__(self, backbone: Any):
    super().__init__()
    self.backbone = backbone
    d: int = backbone.config.hidden_size
    self.norm_in = nn.LayerNorm(d)
    self.query = nn.Parameter(torch.randn(1, 1, d) * 0.02)
    self.attn = nn.MultiheadAttention(d, num_heads=d // 64, dropout=0.1, batch_first=True)
    self.norm = nn.LayerNorm(d)
    self.head = nn.Linear(d, 1)

  def forward(self, x: torch.Tensor) -> torch.Tensor:
    tok = self.backbone.get_vision_features(pixel_values_videos=x)
    tok = self.norm_in(tok)
    q = self.query.expand(tok.size(0), -1, -1)
    z, _ = self.attn(q, tok, tok)
    return self.head(self.norm(z.squeeze(1))).squeeze(-1).float()


def _build_backbone(cache_dir: Path) -> nn.Module:
  cfg_dir = cache_dir / "vjepa2_config"
  if cfg_dir.exists():
    cfg = AutoConfig.from_pretrained(cfg_dir)
  else:
    cfg = AutoConfig.from_pretrained(VJEPA_ID)
    cfg.save_pretrained(cfg_dir)
  return AutoModel.from_config(cfg)


class ViolenceDetector:
  def __init__(self, model: VJEPA2Video, device: str, fp16: bool = False):
    self.device = torch.device(device)
    self.model = model.eval().to(self.device)
    self.fp16 = fp16 and self.device.type == "cuda"
    self._mean = torch.tensor(_MEAN, device=self.device).view(1, 1, 3, 1, 1)
    self._std = torch.tensor(_STD, device=self.device).view(1, 1, 3, 1, 1)

  @torch.inference_mode()
  def predict(self, clips: np.ndarray) -> np.ndarray:
    if clips.ndim == 4:
      clips = clips[None]
    if clips.dtype != np.uint8 or clips.shape[1:] != (N_FRAMES, IMG_SIZE, IMG_SIZE, 3):
      raise ValueError(
        f"Butuh uint8 (B,{N_FRAMES},{IMG_SIZE},{IMG_SIZE},3), dapat {clips.dtype} {clips.shape}"
      )
    x = torch.from_numpy(np.ascontiguousarray(clips)).to(self.device)
    x = x.permute(0, 1, 4, 2, 3).float().div_(255)
    x = (x - self._mean) / self._std
    with torch.autocast(self.device.type, dtype=torch.float16, enabled=self.fp16):
      logit = self.model(x)
    return torch.sigmoid(logit.float()).cpu().numpy()

  def warmup(self) -> None:
    dummy = np.zeros((N_FRAMES, IMG_SIZE, IMG_SIZE, 3), np.uint8)
    self.predict(dummy)


def load_detector(
  checkpoint: str | Path | None = None,
  device: str | None = None,
  fp16: bool = False,
) -> ViolenceDetector:
  ckpt_path = Path(checkpoint or os.environ.get("VIOLENCE_CKPT", "weights/best.pt"))
  if not ckpt_path.exists():
    raise FileNotFoundError(f"Checkpoint tidak ditemukan: {ckpt_path.resolve()}")

  device = device or ("cuda" if torch.cuda.is_available() else "cpu")
  if device == "cpu":
    log.warning("CUDA tidak tersedia, model jalan di CPU dan akan lambat (ViT-L).")

  t0 = time.time()
  model = VJEPA2Video(_build_backbone(ckpt_path.parent))

  ck = torch.load(ckpt_path, map_location="cpu", weights_only=False)
  state = {k.removeprefix("module."): v for k, v in ck["model"].items()}
  model.load_state_dict(state, strict=True)
  log.info("Checkpoint dimuat (epoch %s) dalam %.1f dtk", ck.get("epoch"), time.time() - t0)

  detector = ViolenceDetector(model, device, fp16)
  detector.warmup()
  log.info("Detektor siap di %s (fp16=%s)", device, detector.fp16)
  return detector
