from __future__ import annotations

import customtkinter as ctk

import config as C
import services as api
from components.common import Page, PageHeader, PillBadge, StateMessage
from pages.live.camera_card import CameraCard

class LivePage(Page):
  def __init__(self, master):
    super().__init__(master, fg_color="transparent")
    self.grid_rowconfigure(2, weight=1)
    self.grid_columnconfigure(0, weight=1)

    self.columns = 2
    self.show_charts = True
    self._cams: list[dict] = []
    self._banner_mode: str = ""

    top = ctk.CTkFrame(self, fg_color="transparent")
    top.grid(row=0, column=0, sticky="ew", pady=(0, 12))
    self.header = PageHeader(top, "Deteksi Langsung")
    self.header.pack(side="left")

    controls = ctk.CTkFrame(top, fg_color="transparent")
    controls.pack(side="right")

    self.status_pill = PillBadge(controls, "● Menghubungkan...", bg=C.CARD_ALT, fg=C.MUTED)
    self.status_pill.pack(side="left", padx=(0, 10))

    self.chart_toggle = ctk.CTkSwitch(
      controls,
      text="Grafik Probabilitas",
      onvalue=True,
      offvalue=False,
      progress_color=C.ACCENT,
      text_color=C.TEXT_SECONDARY,
      font=ctk.CTkFont(size=12, weight="bold"),
      command=self._toggle_charts,
    )
    self.chart_toggle.select()
    self.chart_toggle.pack(side="left", padx=(0, 10))

    self.layout_seg = ctk.CTkSegmentedButton(
      controls,
      values=["2 Kolom", "1 Kolom"],
      corner_radius=C.R_SM,
      font=ctk.CTkFont(size=12, weight="bold"),
      command=self._on_layout,
      **C.SEG_STYLE,
    )
    self.layout_seg.set("2 Kolom")
    self.layout_seg.pack(side="left", padx=(0, 8))

    ctk.CTkButton(
      controls,
      text="Muat ulang",
      width=96,
      height=32,
      corner_radius=C.R_SM,
      fg_color="white",
      text_color=C.TEXT_SECONDARY,
      border_width=1,
      border_color=C.BORDER_STRONG,
      hover_color=C.HOVER,
      font=ctk.CTkFont(size=12, weight="bold"),
      command=self.on_show,
    ).pack(side="left")

    self.alert_banner = ctk.CTkFrame(
      self,
      fg_color=C.WARN_BG,
      border_width=1,
      border_color=C.WARN_BORDER,
      corner_radius=C.R_MD,
    )
    self.alert_title = ctk.CTkLabel(
      self.alert_banner,
      text="",
      anchor="w",
      text_color=C.WARN,
      font=ctk.CTkFont(size=13, weight="bold"),
    )
    self.alert_title.pack(fill="x", padx=14, pady=(10, 2))
    self.alert_desc = ctk.CTkLabel(
      self.alert_banner,
      text="",
      anchor="w",
      justify="left",
      wraplength=880,
      text_color=C.TEXT_SECONDARY,
      font=ctk.CTkFont(size=12),
    )
    self.alert_desc.pack(fill="x", padx=14, pady=(0, 10))

    self.body: ctk.CTkBaseClass | None = None
    self.detection = api.DetectionClient()
    self.cards: list[CameraCard] = []
    self._job: str | None = None
    self._gen = 0

  def _update_alert_banner(self, mode: str) -> None:
    if mode == self._banner_mode:
      return
    self._banner_mode = mode
    if mode == "disabled":
      self.alert_banner.configure(fg_color=C.WARN_BG, border_color=C.WARN_BORDER)
      self.alert_title.configure(
        text="⚠ Deteksi Kekerasan Sedang Nonaktif di Server", text_color=C.WARN
      )
      self.alert_desc.configure(
        text="Video kamera tetap dapat dipantau, tetapi alarm otomatis dan grafik probabilitas tidak aktif. "
             "Jalankan backend dengan DETECTION_ENABLED=1 lalu klik Muat ulang."
      )
      self.alert_banner.grid(row=1, column=0, sticky="ew", pady=(0, 12))
    elif mode == "connecting":
      self.alert_banner.configure(fg_color=C.ACCENT_SOFT, border_color=C.ACCENT_BORDER)
      self.alert_title.configure(
        text="Menghubungkan ke Layanan Deteksi...", text_color=C.ACCENT
      )
      self.alert_desc.configure(
        text="Sedang membangun koneksi pemantauan real-time ke server. Pastikan backend berjalan normal."
      )
      self.alert_banner.grid(row=1, column=0, sticky="ew", pady=(0, 12))
    else:
      self.alert_banner.grid_remove()

  def on_show(self) -> None:
    self._gen += 1
    self._stop_cards()
    self.detection.start()
    self._set_body(StateMessage(self, "Memuat daftar kamera..."))
    gen = self._gen

    def ok(cams: list[dict]) -> None:
      if gen == self._gen and self.winfo_exists():
        self._cams = cams
        self._render(cams)

    def fail(e: Exception) -> None:
      if gen == self._gen and self.winfo_exists():
        self._error(str(e))

    api.run_bg(lambda: api.list_cameras(include_local=True), ok, fail)

  def on_hide(self) -> None:
    self._gen += 1
    self._stop_cards()
    self.detection.stop()

  def _on_layout(self, val: str) -> None:
    self.columns = 1 if val == "1 Kolom" else 2
    if self._cams:
      self._stop_cards()
      self._render(self._cams)

  def _toggle_charts(self) -> None:
    self.show_charts = bool(self.chart_toggle.get())
    for card in self.cards:
      card.set_chart_visible(self.show_charts)

  def _set_body(self, widget) -> None:
    if self.body is not None:
      self.body.destroy()
    self.body = widget
    widget.grid(row=2, column=0, sticky="nsew")

  def _stop_cards(self) -> None:
    if self._job:
      self.after_cancel(self._job)
      self._job = None
    for c in self.cards:
      c.close()
    self.cards = []

  def _error(self, msg: str) -> None:
    self.header.set_sub("")
    self._set_body(
      StateMessage(self, msg, title="Kamera gagal dimuat", error=True, on_retry=self.on_show)
    )

  def _render(self, cams: list[dict]) -> None:
    self.header.set_sub(f"{len(cams)} kamera")
    if not cams:
      can_manage = api.has_permission("manage_cameras")
      msg = (
        "Tambahkan kamera baru melalui menu Kamera."
        if can_manage
        else "Belum ada kamera yang ditugaskan ke akun Anda. Hubungi Admin untuk mendapatkan akses."
      )
      self._set_body(StateMessage(self, msg, title="Belum ada kamera"))
      return

    cols = min(self.columns, max(1, len(cams)))
    scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
    for c in range(cols):
      scroll.grid_columnconfigure(c, weight=1, uniform="cam")
    self._set_body(scroll)
    for i, cam in enumerate(cams):
      card = CameraCard(scroll, cam, show_chart=self.show_charts)
      card.grid(row=i // cols, column=i % cols, sticky="nsew", padx=8, pady=(0, 16))
      self.cards.append(card)
    self._tick()

  def _tick(self) -> None:
    if self.detection.disabled:
      self.status_pill.set_style("● Deteksi Nonaktif", bg=C.WARN_BG, fg=C.WARN)
      self._update_alert_banner("disabled")
    elif self.detection.connected:
      self.status_pill.set_style("● Deteksi Aktif", bg=C.OK_BG, fg=C.OK)
      self._update_alert_banner("ok")
    else:
      self.status_pill.set_style("● Menghubungkan...", bg=C.ACCENT_SOFT, fg=C.ACCENT)
      self._update_alert_banner("connecting")

    thr = self.detection.threshold
    for card in self.cards:
      cid = card.cam["id"]
      det = self.detection.get_state(cid)
      hist = self.detection.get_history(cid)
      card.refresh(
        det,
        hist,
        thr,
        detection_disabled=self.detection.disabled,
        sse_connected=self.detection.connected,
      )
    self._job = self.after(C.FRAME_TICK_MS, self._tick)
