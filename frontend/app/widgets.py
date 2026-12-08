from __future__ import annotations

import io
import time
import tkinter as tk
from datetime import datetime

import customtkinter as ctk
import cv2
from PIL import Image, ImageTk

import config as C

_MONTHS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def parse_iso(iso: str) -> datetime:
  return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone()


def fmt_date(iso: str) -> str:
  d = parse_iso(iso)
  return f"{d.day} {_MONTHS[d.month - 1]} {d.year} {d:%H.%M}"


def fmt_duration(sec: int) -> str:
  m = sec // 60
  return f"{m}m {sec % 60}d" if m > 0 else f"{sec}d"


def fmt_clock(sec: float) -> str:
  sec = max(0, int(sec))
  return f"{sec // 60:02d}:{sec % 60:02d}"


def pct(v: float | None) -> int:
  return round((v or 0) * 100)


class PageHeader(ctk.CTkFrame):
  def __init__(self, master, title: str):
    super().__init__(master, fg_color="transparent")
    ctk.CTkLabel(self, text=title, font=ctk.CTkFont(size=24, weight="bold"),
                  text_color=C.TEXT).pack(side="left")
    self.sub = ctk.CTkLabel(self, text="", text_color=C.FAINT,
                            font=ctk.CTkFont(size=13, weight="bold"))
    self.sub.pack(side="left", padx=(10, 0), pady=(8, 0))

  def set_sub(self, text: str) -> None:
    self.sub.configure(text=text)


class StateMessage(ctk.CTkFrame):
  def __init__(self, master, text: str, *, title: str | None = None, error: bool = False,
                on_retry=None):
    super().__init__(master, fg_color="transparent")
    if title:
      ctk.CTkLabel(self, text=title, font=ctk.CTkFont(size=15, weight="bold"),
                    text_color=C.DANGER if error else C.TEXT).pack(pady=(40, 4))
    ctk.CTkLabel(self, text=text, text_color=C.DANGER if error else C.MUTED,
                  wraplength=520, justify="center").pack(pady=(0 if title else 40, 8))
    if on_retry:
      ctk.CTkButton(self, text="Coba lagi", width=110, fg_color=C.TEXT,
                    hover_color="#374151", command=on_retry).pack()


def banner(master, text: str, ok: bool = False) -> ctk.CTkLabel:
  return ctk.CTkLabel(master, text=text, anchor="w", justify="left", wraplength=300,
                      corner_radius=8, padx=10, pady=6,
                      fg_color=C.OK_BG if ok else C.DANGER_BG,
                      text_color=C.OK if ok else C.DANGER)


class VideoSurface(ctk.CTkFrame):
  def __init__(self, master, aspect: float = 16 / 9, **kw):
    super().__init__(master, fg_color=C.VIDEO_BG, corner_radius=8, **kw)
    self.aspect = aspect
    self._photo: ImageTk.PhotoImage | None = None
    self._label = tk.Label(self, bg=C.VIDEO_BG, bd=0, highlightthickness=0)
    self._msg = tk.Label(self, bg=C.VIDEO_BG, fg="#a1a1aa", bd=0, wraplength=400)
    self.bind("<Configure>", self._on_configure)

  def _scale(self) -> float:
    try:
      return self._get_widget_scaling()
    except Exception:
      return 1.0

  def _on_configure(self, _e=None) -> None:
    w = self.winfo_width()
    want = max(40, int(w / self.aspect))
    if abs(self.winfo_height() - want) > 1:
      self.configure(height=int(want / self._scale()))

  def box_size(self) -> tuple[int, int]:
    return max(self.winfo_width(), 16), max(self.winfo_height(), 16)

  def show_image(self, im: Image.Image) -> None:
    w, h = self.box_size()
    if im.width > w or im.height > h:
      im.thumbnail((w, h), Image.Resampling.BILINEAR)
    self._photo = ImageTk.PhotoImage(im)
    self._msg.place_forget()
    self._label.configure(image=self._photo)
    self._label.place(relx=0.5, rely=0.5, anchor="center")

  def show_jpeg(self, data: bytes) -> None:
    im = Image.open(io.BytesIO(data))
    w, h = self.box_size()
    im.draft("RGB", (w, h))
    self.show_image(im.convert("RGB"))

  def show_message(self, text: str) -> None:
    self._label.place_forget()
    self._photo = None
    self._msg.configure(text=text)
    self._msg.place(relx=0.5, rely=0.5, anchor="center")


class VideoPlayer(ctk.CTkFrame):
  def __init__(self, master, aspect: float = 16 / 9):
    super().__init__(master, fg_color="transparent")
    self.surface = VideoSurface(self, aspect=aspect)
    self.surface.pack(fill="x")
    self.surface.show_message("Belum ada video")

    bar = ctk.CTkFrame(self, fg_color="transparent")
    bar.pack(fill="x", pady=(6, 0))
    self.btn = ctk.CTkButton(bar, text="▶", width=40, fg_color=C.TEXT, hover_color="#374151",
                              command=self.toggle, state="disabled")
    self.btn.pack(side="left")
    self.slider = ctk.CTkSlider(bar, from_=0, to=1, command=self._on_slider, state="disabled")
    self.slider.pack(side="left", fill="x", expand=True, padx=10)
    self.time_lbl = ctk.CTkLabel(bar, text="00:00 / 00:00", text_color=C.MUTED, width=100)
    self.time_lbl.pack(side="left")

    self._cap: cv2.VideoCapture | None = None
    self._fps = 25.0
    self._n = 0
    self._idx = 0
    self._playing = False
    self._t0 = 0.0
    self._base = 0.0
    self._job: str | None = None

  def load(self, path: str, autoplay: bool = True) -> None:
    self.release()
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
      self.surface.show_message("Klip tidak bisa diputar di aplikasi ini.")
      return
    self._cap = cap
    self._fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    self._n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    self._idx = 0
    self.btn.configure(state="normal")
    if self._n > 1:
      self.slider.configure(state="normal", from_=0, to=self._n - 1)
      self.slider.set(0)
    self._show_at(0)
    if autoplay:
      self.play()

  def clear(self, message: str = "Belum ada video") -> None:
    self.release()
    self.surface.show_message(message)

  def release(self) -> None:
    self._playing = False
    if self._job:
      self.after_cancel(self._job)
      self._job = None
    if self._cap:
      self._cap.release()
      self._cap = None
    self._n = 0
    self.btn.configure(text="▶", state="disabled")
    self.slider.configure(state="disabled")
    self.slider.set(0)
    self.time_lbl.configure(text="00:00 / 00:00")

  def destroy(self) -> None:
    self.release()
    super().destroy()

  def play(self) -> None:
    if not self._cap:
      return
    if self._n and self._idx >= self._n - 1:
      self._show_at(0)
    self._playing = True
    self._base = self._idx / self._fps
    self._t0 = time.monotonic()
    self.btn.configure(text="⏸")
    self._schedule(1)

  def pause(self) -> None:
    self._playing = False
    self.btn.configure(text="▶")

  def toggle(self) -> None:
    self.pause() if self._playing else self.play()

  def seek(self, sec: float, autoplay: bool = True) -> None:
    if not self._cap:
      return
    self._show_at(int(sec * self._fps))
    if autoplay:
      self.play()

  def _schedule(self, ms: int) -> None:
    if self._job:
      self.after_cancel(self._job)
    self._job = self.after(ms, self._tick)

  def _on_slider(self, value: float) -> None:
    was = self._playing
    self._show_at(int(value))
    if was:
      self.play()

  def _show_at(self, idx: int) -> None:
    cap = self._cap
    if not cap:
      return
    idx = max(0, idx)
    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
    ok, frame = cap.read()
    if ok:
      self._idx = idx + 1
      self._render_frame(frame)
    self._base = idx / self._fps
    self._t0 = time.monotonic()
    self._update_bar(idx)

  def _tick(self) -> None:
    self._job = None
    cap = self._cap
    if not (self._playing and cap):
      return
    target = int((self._base + time.monotonic() - self._t0) * self._fps)
    if target >= self._idx:
      for _ in range(min(target - self._idx, 60)):
        cap.grab()
        self._idx += 1
      ok, frame = cap.read()
      if not ok:
        self.pause()
        return
      self._idx += 1
      self._render_frame(frame)
      self._update_bar(self._idx - 1)
    self._schedule(8)

  def _render_frame(self, bgr) -> None:
    w, h = self.surface.box_size()
    ih, iw = bgr.shape[:2]
    s = min(w / iw, h / ih, 1.0)
    if s < 1.0:
        bgr = cv2.resize(bgr, (max(1, int(iw * s)), max(1, int(ih * s))),
                          interpolation=cv2.INTER_AREA)
    self.surface.show_image(Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)))

  def _update_bar(self, idx: int) -> None:
    if self._n > 1:
        self.slider.set(min(idx, self._n - 1))
    total = self._n / self._fps if self._n else 0
    self.time_lbl.configure(text=f"{fmt_clock(idx / self._fps)} / {fmt_clock(total)}")

class Page(ctk.CTkFrame):
  def on_show(self) -> None:
    pass

  def on_hide(self) -> None:
    pass