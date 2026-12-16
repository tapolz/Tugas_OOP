from __future__ import annotations

import time

import customtkinter as ctk

import config as C
import services as api
from components.charts import RealtimeProbChart
from components.common import PillBadge
from components.formatters import pct
from components.video import VideoSurface

MODE_FRIENDLY = {"while_watched": "Saat ditonton", "always": "Selalu aktif"}


class CameraCard(ctk.CTkFrame):
  def __init__(self, master, cam: dict, show_chart: bool = True):
    super().__init__(
      master,
      fg_color=C.CARD,
      border_width=1,
      border_color=C.BORDER,
      corner_radius=C.R_MD,
    )
    self.cam = cam
    self.alarm = False
    self._seq = -1
    self._born = time.monotonic()
    self._cam_state = ""

    self.head = ctk.CTkFrame(self, fg_color="transparent", corner_radius=C.R_SM)
    self.head.pack(fill="x", padx=10, pady=(10, 8))
    left = ctk.CTkFrame(self.head, fg_color="transparent")
    left.pack(side="left", fill="x", expand=True, padx=4, pady=2)
    name_row = ctk.CTkFrame(left, fg_color="transparent")
    name_row.pack(anchor="w")
    ctk.CTkLabel(
      name_row,
      text="Kamera Lokal" if cam.get("isLocal") else cam["name"],
      anchor="w",
      text_color=C.TEXT,
      font=ctk.CTkFont(size=15, weight="bold"),
    ).pack(side="left")
    if cam.get("isLocal"):
      PillBadge(name_row, "Lokal", bg=C.ACCENT_SOFT, fg=C.ACCENT, font_size=11).pack(
        side="left", padx=(8, 0)
      )

    self.status_pill = PillBadge(
      self.head,
      "● Menghubungkan",
      bg=C.ACCENT_SOFT,
      fg=C.ACCENT,
      font_size=11,
    )
    self.status_pill.pack(side="right", padx=4, pady=2)

    self.box = ctk.CTkFrame(
      self,
      fg_color=C.VIDEO_BG,
      corner_radius=C.R_SM,
      border_width=0,
      border_color=C.DANGER,
    )
    self.box.pack(fill="x", padx=12)
    self.surface = VideoSurface(self.box)
    self.surface.pack(fill="x", padx=2, pady=2)
    self.surface.show_message("Menghubungkan ke kamera...")
    self.badge = ctk.CTkLabel(
      self.surface,
      text="",
      corner_radius=999,
      height=26,
      padx=10,
      text_color="white",
      fg_color="#1e293b",
      font=ctk.CTkFont(size=12, weight="bold"),
    )

    self.chart = RealtimeProbChart(self, height=128)
    if show_chart:
      self.chart.pack(fill="x", padx=12, pady=(10, 0))

    if cam.get("isLocal"):
      info = "Kamera bawaan perangkat"
    else:
      mode_txt = MODE_FRIENDLY.get(cam.get("connectMode", ""), "Saat ditonton")
      info = f"Kamera jaringan · Mode: {mode_txt}"
    self.info_lbl = ctk.CTkLabel(
      self,
      text=info,
      anchor="w",
      text_color=C.MUTED,
      font=ctk.CTkFont(size=12),
    )
    self.info_lbl.pack(fill="x", padx=12, pady=(8, 10))

    self.stream = api.MjpegStream(api.stream_url(cam["id"]))
    self.stream.start()

  def set_chart_visible(self, visible: bool) -> None:
    if visible:
      if not self.chart.winfo_ismapped():
        self.chart.pack(fill="x", padx=12, pady=(10, 0), before=self.info_lbl)
    else:
      self.chart.pack_forget()

  def _set_cam_state(self, state: str) -> None:
    if state == self._cam_state:
      return
    self._cam_state = state
    if state == "alarm":
      self.status_pill.set_style("● ALARM", bg=C.DANGER, fg="white")
    elif state == "online":
      self.status_pill.set_style("● Aktif", bg=C.OK_BG, fg=C.OK)
    elif state == "connecting":
      self.status_pill.set_style("● Menghubungkan", bg=C.ACCENT_SOFT, fg=C.ACCENT)
    elif state == "standby":
      self.status_pill.set_style("● Standby", bg=C.CARD_ALT, fg=C.MUTED)
    else:
      self.status_pill.set_style("● Gagal terhubung", bg=C.DANGER_BG, fg=C.DANGER)

  def refresh(
    self,
    det: dict | None,
    history: list[dict],
    threshold: float,
    *,
    detection_disabled: bool,
    sse_connected: bool,
  ) -> None:
    s = self.stream
    now = time.monotonic()
    failed = False
    if s.seq != self._seq and s.latest:
      self._seq = s.seq
      self.surface.show_jpeg(s.latest)
    elif self._seq < 0 and (s.failed or now - self._born > 8):
      self.surface.show_message("Gagal terhubung ke kamera")
      failed = True
    elif self._seq >= 0 and now - s.last_ts > 6:
      self.surface.show_message("Koneksi kamera terputus — mencoba ulang...")
      self._seq = -1
      self._born = now
      failed = True

    has_video = self._seq >= 0
    alarm = bool(has_video and det and det.get("alarm"))
    prob = det.get("prob") if (det and has_video) else None
    peak = det.get("peak") if det else None

    if alarm != self.alarm:
      self.alarm = alarm
      self.configure(
        border_color=C.DANGER if alarm else C.BORDER,
        border_width=3 if alarm else 1,
      )
      self.head.configure(fg_color=C.DANGER_BG if alarm else "transparent")
      self.box.configure(border_width=3 if alarm else 0)

    if alarm:
      self._set_cam_state("alarm")
    elif has_video:
      self._set_cam_state("online")
    elif failed:
      self._set_cam_state("failed")
    elif self.cam.get("statusText") == "Standby" and now - self._born < 2.5:
      self._set_cam_state("standby")
    else:
      self._set_cam_state("connecting")

    if alarm:
      self.badge.configure(
        text=f"● KEKERASAN TERDETEKSI · puncak {pct(peak)}%", fg_color=C.DANGER
      )
      self.badge.place(x=10, y=10)
    elif prob is not None:
      thr = det.get("threshold", threshold) if det else threshold
      bg = C.WARN if prob >= thr * 0.75 else "#1e293b"
      self.badge.configure(text=f"● Aman · {pct(prob)}%", fg_color=bg)
      self.badge.place(x=10, y=10)
    else:
      self.badge.place_forget()

    thr = (
      float(det.get("threshold", threshold))
      if (det and det.get("threshold") is not None)
      else threshold
    )
    self.chart.update_data(
      history,
      thr,
      detection_disabled=detection_disabled,
      connected=sse_connected,
    )

  def close(self) -> None:
    self.stream.stop()
