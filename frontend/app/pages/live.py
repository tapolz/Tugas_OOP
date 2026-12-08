from __future__ import annotations

import time

import customtkinter as ctk

import api
import config as C
from widgets import Page, PageHeader, StateMessage, VideoSurface, pct

COLUMNS = 2


class CameraCard(ctk.CTkFrame):
  def __init__(self, master, cam: dict):
    super().__init__(master, fg_color="transparent")
    self.cam = cam
    self.alarm = False
    self._seq = -1
    self._born = time.monotonic()

    self.box = ctk.CTkFrame(self, fg_color=C.VIDEO_BG, corner_radius=10,
                            border_width=0, border_color=C.DANGER)
    self.box.pack(fill="x")
    self.surface = VideoSurface(self.box)
    self.surface.pack(fill="x", padx=3, pady=3)
    self.surface.show_message("Menghubungkan...")
    self.badge = ctk.CTkLabel(self.surface, text="", corner_radius=6, height=24,
                              text_color="white", fg_color="#3f3f46",
                              font=ctk.CTkFont(size=12, weight="bold"))

    row = ctk.CTkFrame(self, fg_color="transparent")
    row.pack(fill="x", pady=(8, 0))
    ctk.CTkLabel(row, text=cam["name"], anchor="w", text_color=C.TEXT,
                  font=ctk.CTkFont(size=14, weight="bold")).pack(side="left")
    self.status = ctk.CTkLabel(row, text=cam.get("statusText", ""), text_color=C.TEXT)
    self.status.pack(side="right")
    info = cam["url"] + ("  ·  Local" if cam.get("isLocal") else "")
    ctk.CTkLabel(self, text=info, anchor="w", text_color=C.MUTED,
                  font=ctk.CTkFont(family="Courier", size=11)).pack(fill="x")

    self.stream = api.MjpegStream(api.stream_url(cam["id"]))
    self.stream.start()

  def refresh(self, det: dict | None) -> None:
    s = self.stream
    if s.seq != self._seq and s.latest:
      self._seq = s.seq
      self.surface.show_jpeg(s.latest)
    elif self._seq < 0 and time.monotonic() - self._born > 8:
      self.surface.show_message("No signal")
    elif self._seq >= 0 and time.monotonic() - s.last_ts > 6:
      self.surface.show_message("No signal")
      self._seq = -1
      self._born = time.monotonic()

    has_video = self._seq >= 0
    alarm = bool(has_video and det and det.get("alarm"))
    prob = det.get("prob") if (det and has_video) else None
    peak = det.get("peak") if det else None
    if alarm != self.alarm:
      self.alarm = alarm
      self.box.configure(border_width=4 if alarm else 0)
      self.status.configure(text="Alarm" if alarm else self.cam.get("statusText", ""),
                            text_color=C.DANGER if alarm else C.TEXT)
    if alarm:
      self.badge.configure(text=f"Kekerasan terdeteksi · {pct(peak)}%",
                            fg_color=C.DANGER)
      self.badge.place(x=8, y=8)
    elif prob is not None:
      self.badge.configure(text=f"Aman · {pct(prob)}%", fg_color="#3f3f46")
      self.badge.place(x=8, y=8)
    else:
      self.badge.place_forget()

  def close(self) -> None:
    self.stream.stop()


class LivePage(Page):
  def __init__(self, master):
    super().__init__(master, fg_color="transparent")
    self.grid_rowconfigure(1, weight=1)
    self.grid_columnconfigure(0, weight=1)
    self.header = PageHeader(self, "Live")
    self.header.grid(row=0, column=0, sticky="w", pady=(0, 16))
    self.body: ctk.CTkBaseClass | None = None
    self.detection = api.DetectionClient()
    self.cards: list[CameraCard] = []
    self._job: str | None = None
    self._gen = 0

  def on_show(self) -> None:
    self._gen += 1
    self._stop_cards()
    self.detection.start()
    self._set_body(StateMessage(self, "Memuat kamera..."))
    gen = self._gen

    def ok(cams: list[dict]) -> None:
      if gen == self._gen:
        self._render(cams)

    def fail(e: Exception) -> None:
      if gen == self._gen:
        self._error(str(e))

    api.run_bg(lambda: api.list_cameras(include_local=True), ok, fail)

  def on_hide(self) -> None:
    self._gen += 1
    self._stop_cards()
    self.detection.stop()

  def _set_body(self, widget) -> None:
    if self.body is not None:
      self.body.destroy()
    self.body = widget
    widget.grid(row=1, column=0, sticky="nsew")

  def _stop_cards(self) -> None:
    if self._job:
      self.after_cancel(self._job)
      self._job = None
    for c in self.cards:
      c.close()
    self.cards = []

  def _error(self, msg: str) -> None:
    self.header.set_sub("")
    self._set_body(StateMessage(self, msg, title="Kamera gagal dimuat", error=True,
                                on_retry=self.on_show))

  def _render(self, cams: list[dict]) -> None:
    self.header.set_sub(f"{len(cams)} cameras")
    if not cams:
      self._set_body(StateMessage(self, "Tambahkan kamera di menu Cameras.",
                                  title="Belum ada kamera"))
      return
    scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
    for c in range(COLUMNS):
      scroll.grid_columnconfigure(c, weight=1, uniform="cam")
    self._set_body(scroll)
    for i, cam in enumerate(cams):
      card = CameraCard(scroll, cam)
      card.grid(row=i // COLUMNS, column=i % COLUMNS, sticky="nsew", padx=8, pady=(0, 20))
      self.cards.append(card)
    self._tick()

  def _tick(self) -> None:
    states = self.detection.states
    for card in self.cards:
      card.refresh(states.get(card.cam["id"]))
    self._job = self.after(C.FRAME_TICK_MS, self._tick)