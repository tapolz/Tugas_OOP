from __future__ import annotations

import tkinter as tk
import customtkinter as ctk

import config as C
from components.formatters import fmt_dec

def summarize_stats(stats: dict | None) -> dict[str, Any]:
  if not stats:
    return {
      "total": 0,
      "threshold": C.DEFAULT_THRESHOLD,
      "near_count": 0,
      "near_pct": 0.0,
      "high_count": 0,
      "high_pct": 0.0,
      "below_count": 0,
    }
  total = int(stats.get("total") or 0)
  thr = float(stats.get("threshold") or C.DEFAULT_THRESHOLD)
  edges = list(stats.get("edges") or [])
  bins = list(stats.get("bins") or [])
  near_count = 0
  high_count = 0
  below_count = 0
  near_upper = min(1.0, round(thr + 0.20, 2))
  for i, count in enumerate(bins):
    if i + 1 >= len(edges):
      break
    lo = float(edges[i])
    hi = float(edges[i + 1])
    if hi <= thr + 1e-9:
      below_count += count
    elif lo < near_upper - 1e-9:
      near_count += count
    else:
      high_count += count
  near_pct = (near_count / total * 100.0) if total > 0 else 0.0
  high_pct = (high_count / total * 100.0) if total > 0 else 0.0
  return {
    "total": total,
    "threshold": thr,
    "near_count": near_count,
    "near_pct": near_pct,
    "high_count": high_count,
    "high_pct": high_pct,
    "below_count": below_count,
  }


class PeakProbHistogram(ctk.CTkFrame):

  def __init__(self, master, height: int = 300):
    super().__init__(
      master,
      fg_color=C.CARD,
      border_width=1,
      border_color=C.BORDER,
      corner_radius=C.R_MD,
    )
    self._stats: dict | None = None
    self._detection_disabled = False
    self._bar_rects: list[tuple[float, float, float, float, int]] = []
    self._hover_bin: int | None = None

    head = ctk.CTkFrame(self, fg_color="transparent")
    head.pack(fill="x", padx=16, pady=(14, 4))
    left = ctk.CTkFrame(head, fg_color="transparent")
    left.pack(side="left", fill="x", expand=True)
    ctk.CTkLabel(
      left,
      text="Distribusi Probabilitas Puncak",
      anchor="w",
      text_color=C.TEXT,
      font=ctk.CTkFont(size=15, weight="bold"),
    ).pack(fill="x")
    ctk.CTkLabel(
      left,
      text="Menunjukkan seberapa yakin model pada tiap kejadian serta porsi kejadian yang mepet ambang.",
      anchor="w",
      text_color=C.MUTED,
      font=ctk.CTkFont(size=12),
    ).pack(fill="x")

    self.legend = ctk.CTkFrame(head, fg_color="transparent")
    self.legend.pack(side="right", padx=(12, 0))
    self._render_legend(show_below=False, thr=C.DEFAULT_THRESHOLD)

    self.canvas = tk.Canvas(
      self,
      height=height,
      bg=C.CARD,
      bd=0,
      highlightthickness=0,
    )
    self.canvas.pack(fill="both", expand=True, padx=12, pady=(4, 12))
    self.canvas.bind("<Configure>", lambda _e: self._redraw())
    self.canvas.bind("<Motion>", self._on_motion)
    self.canvas.bind("<Leave>", self._on_leave)

  def _render_legend(self, *, show_below: bool, thr: float) -> None:
    for w in self.legend.winfo_children():
      w.destroy()
    near_hi = min(1.0, round(thr + 0.20, 2))
    items = [
      (f"Mepet ambang ({fmt_dec(thr)} – <{fmt_dec(near_hi)})", C.WARN_BAR),
      (f"Keyakinan tinggi (≥{fmt_dec(near_hi)})", C.DANGER),
    ]
    if show_below:
      items.append((f"Di bawah ambang (<{fmt_dec(thr)})", C.FAINT))
    for label, color in items:
      item = ctk.CTkFrame(self.legend, fg_color="transparent")
      item.pack(side="left", padx=(10, 0))
      ctk.CTkFrame(item, width=10, height=10, corner_radius=3, fg_color=color).pack(side="left", padx=(0, 5))
      ctk.CTkLabel(item, text=label, text_color=C.MUTED, font=ctk.CTkFont(size=12)).pack(side="left")

  def set_stats(self, stats: dict | None, *, detection_disabled: bool = False) -> None:
    self._stats = stats
    self._detection_disabled = detection_disabled
    self._hover_bin = None
    s = summarize_stats(stats)
    self._render_legend(show_below=s["below_count"] > 0, thr=s["threshold"])
    self._redraw()

  def _on_motion(self, event) -> None:
    hit = None
    for x1, y1, x2, y2, idx in self._bar_rects:
      if x1 <= event.x <= x2 and y1 - 18 <= event.y <= y2:
        hit = idx
        break
    if hit != self._hover_bin:
      self._hover_bin = hit
      self._redraw()

  def _on_leave(self, _event) -> None:
    if self._hover_bin is not None:
      self._hover_bin = None
      self._redraw()

  def _bar_color(self, lo: float, hi: float, thr: float, hovered: bool) -> str:
    near_upper = min(1.0, round(thr + 0.20, 2))
    if hi <= thr + 1e-9:
      return "#475569" if hovered else "#64748b"
    if lo < near_upper - 1e-9:
      return "#b45309" if hovered else C.WARN_BAR
    return "#b91c1c" if hovered else C.DANGER

  def _redraw(self) -> None:
    c = self.canvas
    w = c.winfo_width()
    h = c.winfo_height()
    if w < 60 or h < 60:
      return
    c.delete("all")
    self._bar_rects = []

    stats = self._stats
    if not stats:
      c.create_text(
        w / 2, h / 2, text="Memuat data statistik...", fill=C.MUTED, font=("TkDefaultFont", 10)
      )
      return

    total = int(stats.get("total") or 0)
    thr = float(stats.get("threshold") or C.DEFAULT_THRESHOLD)

    if total == 0:
      pad = 16
      c.create_rectangle(pad, pad, w - pad, h - pad, fill="#f8fafc", outline=C.BORDER)
      c.create_text(
        w / 2, h / 2 - (14 if self._detection_disabled else 6),
        text="Belum ada data kejadian untuk filter ini.",
        fill=C.TEXT,
        font=("TkDefaultFont", 11, "bold"),
      )
      sub = (
        "Deteksi kekerasan sedang nonaktif di server, sehingga kejadian baru belum tercatat."
        if self._detection_disabled
        else f"Grafik sebaran probabilitas puncak (ambang {fmt_dec(thr)}) akan muncul otomatis setelah kejadian terekam."
      )
      c.create_text(
        w / 2, h / 2 + 12,
        text=sub,
        fill=C.WARN if self._detection_disabled else C.MUTED,
        font=("TkDefaultFont", 9),
      )
      return

    pad_l, pad_r, pad_t, pad_b = 46, 20, 28, 44
    pw = max(20, w - pad_l - pad_r)
    ph = max(20, h - pad_t - pad_b)

    edges = list(stats.get("edges") or [round(i / 10, 2) for i in range(11)])
    bins = list(stats.get("bins") or [0] * max(0, len(edges) - 1))
    nbins = len(bins)
    if nbins == 0:
      return

    max_val = max(bins) if bins else 0
    y_max = max(4, max_val)
    step = max(1, (y_max + 3) // 4)
    y_max = step * 4

    c.create_rectangle(pad_l, pad_t, pad_l + pw, pad_t + ph, fill="#f8fafc", outline="")

    near_lo = max(0.0, min(1.0, thr))
    near_hi = max(0.0, min(1.0, round(thr + 0.20, 2)))
    c.create_rectangle(
      pad_l + near_lo * pw, pad_t, pad_l + near_hi * pw, pad_t + ph, fill="#fffbeb", outline=""
    )

    for k in range(5):
      val = k * step
      y = pad_t + ph * (1.0 - val / y_max)
      c.create_line(pad_l, y, pad_l + pw, y, fill="#e2e8f0", width=1)
      c.create_text(
        pad_l - 8, y, text=str(val), anchor="e", fill=C.MUTED, font=("TkDefaultFont", 9)
      )

    c.create_text(
      pad_l + pw / 2, pad_t + ph + 32,
      text="Rentang Probabilitas Puncak",
      fill=C.MUTED, font=("TkDefaultFont", 9, "bold"),
    )

    slot_w = pw / nbins
    gap = max(4.0, min(12.0, slot_w * 0.22))
    for i, count in enumerate(bins):
      lo = float(edges[i]) if i < len(edges) else i / nbins
      hi = float(edges[i + 1]) if i + 1 < len(edges) else (i + 1) / nbins
      x1 = pad_l + i * slot_w + gap / 2
      x2 = pad_l + (i + 1) * slot_w - gap / 2
      y2 = pad_t + ph
      bar_h = (count / y_max) * ph if y_max > 0 else 0
      y1 = y2 - bar_h
      hovered = self._hover_bin == i
      color = self._bar_color(lo, hi, thr, hovered)

      if count > 0:
        c.create_rectangle(x1, y1, x2, y2, fill=color, outline="")
        c.create_text(
          (x1 + x2) / 2, max(pad_t + 8, y1 - 9),
          text=str(count),
          fill=C.TEXT if hovered else C.TEXT_SECONDARY,
          font=("TkDefaultFont", 9, "bold"),
        )
      else:
        c.create_line(x1, y2 - 1, x2, y2 - 1, fill="#cbd5e1", width=1)

      self._bar_rects.append((x1, min(y1, y2 - 20), x2, y2, i))
      lbl = f"{lo:.1f}–{hi:.1f}".replace(".", ",") if slot_w >= 54 else f"{lo:.1f}".replace(".", ",")
      c.create_text(
        (x1 + x2) / 2, pad_t + ph + 14,
        text=lbl,
        fill=C.TEXT if hovered else C.MUTED,
        font=("TkDefaultFont", 8, "bold" if hovered else "normal"),
      )

    x_thr = pad_l + max(0.0, min(1.0, thr)) * pw
    c.create_line(x_thr, pad_t - 4, x_thr, pad_t + ph, fill=C.DANGER, width=2, dash=(6, 4))
    badge_w = 92
    bx = min(max(x_thr - badge_w / 2, pad_l + 2), pad_l + pw - badge_w - 2)
    c.create_rectangle(bx, 4, bx + badge_w, 22, fill=C.DANGER_BG, outline=C.DANGER_BORDER)
    c.create_text(
      bx + badge_w / 2, 13,
      text=f"Ambang {fmt_dec(thr)}",
      fill=C.DANGER,
      font=("TkDefaultFont", 8, "bold"),
    )

    if self._hover_bin is not None and 0 <= self._hover_bin < nbins:
      i = self._hover_bin
      count = bins[i]
      lo = float(edges[i])
      hi = float(edges[i + 1])
      pct_share = (count / total * 100.0) if total > 0 else 0.0
      near_upper = min(1.0, round(thr + 0.20, 2))
      if hi <= thr + 1e-9:
        zone = "Di bawah ambang"
      elif lo < near_upper - 1e-9:
        zone = "Mepet ambang (rawan salah alarm)"
      else:
        zone = "Keyakinan tinggi"

      sep = "<" if i < nbins - 1 else "≤"
      line1 = f"{fmt_dec(lo)} sampai {sep}{fmt_dec(hi)}: {count} kejadian ({pct_share:.1f}%)"
      x1, y1, x2, _y2, _ = self._bar_rects[i]
      cx = (x1 + x2) / 2
      tw, th = 248, 38
      tx = min(max(cx - tw / 2, pad_l + 4), pad_l + pw - tw - 4)
      ty = max(pad_t + 4, y1 - th - 14)
      c.create_rectangle(tx, ty, tx + tw, ty + th, fill=C.TEXT, outline="")
      c.create_text(tx + 10, ty + 12, text=line1, anchor="w", fill="white", font=("TkDefaultFont", 8, "bold"))
      c.create_text(tx + 10, ty + 27, text=zone, anchor="w", fill="#cbd5e1", font=("TkDefaultFont", 8))
