from __future__ import annotations

import tkinter as tk
import customtkinter as ctk

import config as C
from components.formatters import fmt_dec

class RealtimeProbChart(ctk.CTkFrame):

  def __init__(self, master, height: int = 128, max_points: int = C.PROB_HISTORY_MAX):
    super().__init__(
      master,
      fg_color=C.CARD,
      border_width=1,
      border_color=C.BORDER,
      corner_radius=C.R_SM,
    )
    self.max_points = max_points
    self._samples: list[dict] = []
    self._threshold: float = C.DEFAULT_THRESHOLD
    self._status_text: str = "Menghubungkan..."
    self._status_disabled: bool = False
    self._hover_idx: int | None = None
    self._plot_coords: list[tuple[float, float]] = []
    self._last_sig: tuple | None = None

    top = ctk.CTkFrame(self, fg_color="transparent")
    top.pack(fill="x", padx=10, pady=(6, 2))
    ctk.CTkLabel(
      top,
      text="Probabilitas Real-Time",
      anchor="w",
      text_color=C.TEXT_SECONDARY,
      font=ctk.CTkFont(size=12, weight="bold"),
    ).pack(side="left")

    self.meta_lbl = ctk.CTkLabel(
      top,
      text="Menghubungkan...",
      anchor="e",
      text_color=C.MUTED,
      font=ctk.CTkFont(size=12, weight="bold"),
    )
    self.meta_lbl.pack(side="right")

    self.canvas = tk.Canvas(
      self,
      height=height,
      bg=C.CARD,
      bd=0,
      highlightthickness=0,
    )
    self.canvas.pack(fill="x", expand=True, padx=6, pady=(0, 6))
    self.canvas.bind("<Configure>", lambda _e: self._redraw())
    self.canvas.bind("<Motion>", self._on_motion)
    self.canvas.bind("<Leave>", self._on_leave)

  def update_data(
    self,
    samples: list[dict],
    threshold: float | None = None,
    *,
    detection_disabled: bool = False,
    connected: bool = False,
  ) -> None:
    thr = float(threshold) if isinstance(threshold, (int, float)) else self._threshold
    last_ts = samples[-1]["ts"] if samples else None
    last_p = samples[-1]["prob"] if samples else None
    if detection_disabled:
      st_txt = "Deteksi nonaktif"
    elif not connected:
      st_txt = "Menghubungkan..."
    else:
      st_txt = "Menunggu inferensi..."

    sig = (len(samples), last_ts, last_p, thr, st_txt)
    if sig == self._last_sig:
      return
    self._last_sig = sig
    self._samples = samples
    self._threshold = thr
    self._status_text = st_txt
    self._status_disabled = detection_disabled

    if samples:
      latest = samples[-1]
      p = latest["prob"]
      lat = latest.get("latency_ms")
      lat_txt = f" · {lat:.0f} ms" if isinstance(lat, (int, float)) else ""
      status_color = C.DANGER if p >= thr else (C.WARN if p >= thr * 0.75 else C.OK)
      self.meta_lbl.configure(
        text=f"{fmt_dec(p)} ({round(p * 100)}%){lat_txt}",
        text_color=status_color,
      )
    else:
      self.meta_lbl.configure(
        text=st_txt,
        text_color=C.WARN if detection_disabled else C.MUTED,
      )

    self._redraw()

  def _on_motion(self, event) -> None:
    if not self._plot_coords:
      return
    best_i = None
    best_d = 18.0
    for i, (px, _py) in enumerate(self._plot_coords):
      d = abs(event.x - px)
      if d < best_d:
        best_d = d
        best_i = i
    if best_i != self._hover_idx:
      self._hover_idx = best_i
      self._redraw()

  def _on_leave(self, _event) -> None:
    if self._hover_idx is not None:
      self._hover_idx = None
      self._redraw()

  def _redraw(self) -> None:
    c = self.canvas
    w = c.winfo_width()
    h = c.winfo_height()
    if w < 40 or h < 30:
      return
    c.delete("all")
    self._plot_coords = []

    pad_l, pad_r, pad_t, pad_b = 36, 12, 10, 18
    pw = max(10, w - pad_l - pad_r)
    ph = max(10, h - pad_t - pad_b)

    def y_of(val: float) -> float:
      v = max(0.0, min(1.0, val))
      return pad_t + ph * (1.0 - v)

    thr = max(0.0, min(1.0, self._threshold))
    y_thr = y_of(thr)

    c.create_rectangle(pad_l, pad_t, pad_l + pw, y_thr, fill="#fff5f5", outline="")
    c.create_rectangle(pad_l, y_thr, pad_l + pw, pad_t + ph, fill="#f8fafc", outline="")

    for tick in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
      yt = y_of(tick)
      c.create_line(pad_l, yt, pad_l + pw, yt, fill="#e2e8f0", width=1)
      c.create_text(
        pad_l - 6, yt, text=f"{tick:.1f}".replace(".", ","), anchor="e",
        fill=C.MUTED, font=("TkDefaultFont", 8),
      )

    c.create_line(pad_l, y_thr, pad_l + pw, y_thr, fill=C.DANGER, width=1.5, dash=(5, 3))
    c.create_rectangle(
      pad_l + pw - 80, max(pad_t + 1, y_thr - 16), pad_l + pw - 2, max(pad_t + 16, y_thr - 1),
      fill=C.DANGER_BG, outline=C.DANGER_BORDER,
    )
    c.create_text(
      pad_l + pw - 41, max(pad_t + 8, y_thr - 8),
      text=f"Ambang {fmt_dec(thr)}",
      fill=C.DANGER,
      font=("TkDefaultFont", 8, "bold"),
    )

    c.create_text(
      pad_l, pad_t + ph + 10, text=f"-{self.max_points} dtk", anchor="w",
      fill=C.MUTED, font=("TkDefaultFont", 8),
    )
    c.create_text(
      pad_l + pw, pad_t + ph + 10, text="Sekarang", anchor="e",
      fill=C.MUTED, font=("TkDefaultFont", 8),
    )

    if not self._samples:
      msg = (
        "Deteksi nonaktif — aktifkan di server untuk melihat grafik."
        if self._status_disabled
        else "Menunggu data inferensi model..."
      )
      safe_mid_y = (y_thr + pad_t + ph) / 2
      pill_w = min(pw - 16, 310)
      cx = pad_l + pw / 2
      c.create_rectangle(
        cx - pill_w / 2, safe_mid_y - 11, cx + pill_w / 2, safe_mid_y + 11,
        fill=C.WARN_BG if self._status_disabled else C.CARD,
        outline=C.WARN_BORDER if self._status_disabled else C.BORDER,
      )
      c.create_text(
        cx, safe_mid_y,
        text=msg,
        fill=C.WARN if self._status_disabled else C.MUTED,
        font=("TkDefaultFont", 8, "bold" if self._status_disabled else "normal"),
      )
      return

    n = len(self._samples)
    slots = max(1, self.max_points - 1)
    coords: list[tuple[float, float]] = []
    for i, s in enumerate(self._samples):
      offset = (self.max_points - n) + i
      x = pad_l + (offset / slots) * pw
      y = y_of(s["prob"])
      coords.append((x, y))
    self._plot_coords = coords

    if len(coords) >= 2:
      base_y = pad_t + ph
      poly = [(coords[0][0], base_y)] + coords + [(coords[-1][0], base_y)]
      flat = [v for pt in poly for v in pt]
      last_alarm = self._samples[-1]["prob"] >= thr
      c.create_polygon(
        flat,
        fill="#fee2e2" if last_alarm else "#dbeafe",
        outline="",
      )
      for i in range(len(coords) - 1):
        x1, y1 = coords[i]
        x2, y2 = coords[i + 1]
        p1, p2 = self._samples[i]["prob"], self._samples[i + 1]["prob"]
        seg_color = C.DANGER if (p1 >= thr or p2 >= thr) else C.ACCENT
        c.create_line(x1, y1, x2, y2, fill=seg_color, width=2.0, capstyle="round")

    lx, ly = coords[-1]
    lp = self._samples[-1]["prob"]
    dot_color = C.DANGER if lp >= thr else C.ACCENT
    c.create_oval(lx - 5, ly - 5, lx + 5, ly + 5, fill=C.DANGER_BG if lp >= thr else C.ACCENT_SOFT, outline="")
    c.create_oval(lx - 3, ly - 3, lx + 3, ly + 3, fill=dot_color, outline="white", width=1)

    if self._hover_idx is not None and 0 <= self._hover_idx < len(coords):
      hx, hy = coords[self._hover_idx]
      hp = self._samples[self._hover_idx]["prob"]
      c.create_line(hx, pad_t, hx, pad_t + ph, fill=C.BORDER_STRONG, dash=(3, 2))
      c.create_oval(hx - 4, hy - 4, hx + 4, hy + 4, fill=C.DANGER if hp >= thr else C.ACCENT, outline="white", width=1.5)
      age = max(0, len(coords) - 1 - self._hover_idx)
      tip = f"p={fmt_dec(hp)} ({round(hp * 100)}%) · -{age} dtk"
      tw = 134
      tx = min(max(hx - tw / 2, pad_l + 2), pad_l + pw - tw - 2)
      ty = max(pad_t + 2, hy - 26)
      c.create_rectangle(tx, ty, tx + tw, ty + 20, fill=C.TEXT, outline="")
      c.create_text(tx + tw / 2, ty + 10, text=tip, fill="white", font=("TkDefaultFont", 8, "bold"))
