from __future__ import annotations

import os
import shutil
from datetime import datetime, timedelta
from tkinter import filedialog, messagebox

import customtkinter as ctk

import config as C
import services as api
from components.common import banner
from components.formatters import fmt_dt, parse_iso
from components.video import VideoPlayer
from pages.history.stats_tab import _cam_label
from pages.history.video_modal import TMP

class RecordingsTab(ctk.CTkFrame):
  CLIP_SEC = 60

  def __init__(self, master):
    super().__init__(master, fg_color="transparent")
    self.cams: dict[str, str] = {}
    self.ranges: list[dict] = []
    self._date_map: dict[str, datetime.date] = {}
    self.busy = False
    self.msg: ctk.CTkLabel | None = None
    self._preset_btns: list[tuple[ctk.CTkButton, int]] = []

    bar = ctk.CTkFrame(
      self, fg_color=C.CARD, border_width=1, border_color=C.BORDER, corner_radius=C.R_MD
    )
    bar.pack(fill="x", pady=(0, 10))
    bar.grid_columnconfigure(0, weight=2)
    bar.grid_columnconfigure(1, weight=3)

    ctk.CTkLabel(
      bar, text="Kamera", anchor="w", text_color=C.TEXT_SECONDARY,
      font=ctk.CTkFont(size=12, weight="bold"),
    ).grid(row=0, column=0, sticky="w", padx=14, pady=(12, 2))
    ctk.CTkLabel(
      bar, text="Pilih Tanggal & Jam Mulai (waktu lokal)", anchor="w", text_color=C.TEXT_SECONDARY,
      font=ctk.CTkFont(size=12, weight="bold"),
    ).grid(row=0, column=1, sticky="w", padx=14, pady=(12, 2))

    self.cam_menu = ctk.CTkOptionMenu(
      bar,
      values=["-"],
      command=self._on_camera,
      height=34,
      corner_radius=C.R_SM,
      fg_color="white",
      text_color=C.TEXT,
      button_color=C.BORDER,
      button_hover_color=C.BORDER_STRONG,
      dropdown_fg_color="white",
      dropdown_text_color=C.TEXT,
    )
    self.cam_menu.grid(row=1, column=0, sticky="ew", padx=14, pady=(2, 12))

    picker = ctk.CTkFrame(bar, fg_color="transparent")
    picker.grid(row=1, column=1, sticky="ew", padx=14, pady=(2, 12))

    self.date_menu = ctk.CTkOptionMenu(
      picker,
      values=["-"],
      width=145,
      height=34,
      corner_radius=C.R_SM,
      fg_color="white",
      text_color=C.TEXT,
      button_color=C.BORDER,
      button_hover_color=C.BORDER_STRONG,
      dropdown_fg_color="white",
      dropdown_text_color=C.TEXT,
    )
    self.date_menu.pack(side="left", padx=(0, 6))

    self.hour_menu = ctk.CTkOptionMenu(
      picker,
      values=[f"{h:02d}" for h in range(24)],
      width=70,
      height=34,
      corner_radius=C.R_SM,
      fg_color="white",
      text_color=C.TEXT,
      button_color=C.BORDER,
      button_hover_color=C.BORDER_STRONG,
      dropdown_fg_color="white",
      dropdown_text_color=C.TEXT,
    )
    self.hour_menu.set("00")
    self.hour_menu.pack(side="left")

    ctk.CTkLabel(
      picker, text=":", text_color=C.TEXT, font=ctk.CTkFont(size=14, weight="bold")
    ).pack(side="left", padx=4)

    self.min_menu = ctk.CTkOptionMenu(
      picker,
      values=[f"{m:02d}" for m in range(60)],
      width=70,
      height=34,
      corner_radius=C.R_SM,
      fg_color="white",
      text_color=C.TEXT,
      button_color=C.BORDER,
      button_hover_color=C.BORDER_STRONG,
      dropdown_fg_color="white",
      dropdown_text_color=C.TEXT,
    )
    self.min_menu.set("00")
    self.min_menu.pack(side="left")

    self.play_btn = ctk.CTkButton(
      bar,
      text="Putar 1 menit",
      height=34,
      width=120,
      corner_radius=C.R_SM,
      fg_color=C.DISABLED_BG,
      text_color=C.DISABLED_TEXT,
      hover_color=C.ACCENT_HOVER,
      state="disabled",
      font=ctk.CTkFont(size=12, weight="bold"),
      command=self.play,
    )
    self.play_btn.grid(row=1, column=2, padx=(0, 14), pady=(2, 12))

    self.preset_row = ctk.CTkFrame(self, fg_color="transparent")
    self.preset_row.pack(fill="x", pady=(0, 10))
    self.range_lbl = ctk.CTkLabel(
      self.preset_row,
      text="Memuat daftar kamera...",
      anchor="w",
      text_color=C.MUTED,
      font=ctk.CTkFont(size=12),
    )
    self.range_lbl.pack(side="left", fill="x", expand=True)

    for label, mins in (("1 jam lalu", 60), ("15 mnt lalu", 15), ("5 mnt lalu", 5)):
      b = ctk.CTkButton(
        self.preset_row,
        text=label,
        width=86,
        height=28,
        corner_radius=C.R_SM,
        fg_color=C.DISABLED_BG,
        border_width=1,
        border_color=C.BORDER,
        text_color=C.DISABLED_TEXT,
        hover_color=C.HOVER,
        state="disabled",
        font=ctk.CTkFont(size=12),
        command=lambda m=mins: self._apply_preset(m),
      )
      b.pack(side="right", padx=(6, 0))
      self._preset_btns.append((b, mins))

    self.player = VideoPlayer(self, max_height=420)
    self.player.pack(fill="x")

  def _set_picker_dt(self, dt: datetime) -> None:
    d_label = f"{dt.day} {['Jan','Feb','Mar','Apr','Mei','Jun','Jul','Agu','Sep','Okt','Nov','Des'][dt.month-1]} {dt.year}"
    if d_label in self._date_map:
      self.date_menu.set(d_label)
    self.hour_menu.set(f"{dt.hour:02d}")
    self.min_menu.set(f"{dt.minute:02d}")

  def _set_controls_state(self, has_ranges: bool) -> None:
    st = "normal" if has_ranges else "disabled"
    for w in (self.date_menu, self.hour_menu, self.min_menu):
      w.configure(state=st)
    if has_ranges:
      self.play_btn.configure(state="normal", fg_color=C.ACCENT, text_color="white")
    else:
      self.play_btn.configure(state="disabled", fg_color=C.DISABLED_BG, text_color=C.DISABLED_TEXT)

  def _update_preset_buttons(self) -> None:
    if not self.ranges:
      for b, _m in self._preset_btns:
        b.configure(state="disabled", fg_color=C.DISABLED_BG, text_color=C.DISABLED_TEXT)
      return
    earliest = parse_iso(self.ranges[0]["start"])
    latest = parse_iso(self.ranges[-1]["end"])
    for b, mins in self._preset_btns:
      in_range = (latest - timedelta(minutes=mins)) >= earliest
      if in_range:
        b.configure(state="normal", fg_color="white", text_color=C.TEXT_SECONDARY)
      else:
        b.configure(state="disabled", fg_color=C.DISABLED_BG, text_color=C.DISABLED_TEXT)

  def _apply_preset(self, minutes_back: int) -> None:
    if not self.ranges:
      return
    earliest = parse_iso(self.ranges[0]["start"])
    latest = parse_iso(self.ranges[-1]["end"])
    target = max(latest - timedelta(minutes=minutes_back), earliest)
    self._set_picker_dt(target)

  def _error(self, text: str | None) -> None:
    if self.msg:
      self.msg.destroy()
      self.msg = None
    if text:
      self.msg = banner(self, text)
      self.msg.configure(wraplength=760)
      self.msg.pack(fill="x", pady=(0, 8), before=self.player)

  def set_cameras(self, cams: list[dict]) -> None:
    self.cams = {_cam_label(c): c["id"] for c in cams}
    if not cams:
      self.cam_menu.configure(values=["-"])
      self.cam_menu.set("-")
      self.range_lbl.configure(text="Belum ada kamera yang tersedia.")
      self._set_controls_state(False)
      self._update_preset_buttons()
      return
    names = list(self.cams)
    self.cam_menu.configure(values=names)
    if self.cam_menu.get() not in self.cams:
      self.cam_menu.set(names[0])
      self._on_camera(names[0])

  def _on_camera(self, name: str) -> None:
    cid = self.cams.get(name)
    if not cid:
      return
    self.player.clear()
    self._error(None)
    self.ranges = []
    self._set_controls_state(False)
    self._update_preset_buttons()
    self.range_lbl.configure(text="Memuat rentang rekaman...")
    api.run_bg(
      lambda: api.fetch_recording_ranges(cid),
      self._ranges_ok,
      lambda e: self._ranges_fail(e),
    )

  def _ranges_fail(self, e: Exception) -> None:
    if not self.winfo_exists():
      return
    self.range_lbl.configure(text="Gagal memuat daftar rekaman.")
    self._error(f"Tidak bisa memuat daftar rekaman ({e}).")

  def _ranges_ok(self, ranges: list[dict]) -> None:
    if not self.winfo_exists():
      return
    self.ranges = ranges
    self._error(None)
    if ranges:
      start_dt = parse_iso(ranges[0]["start"])
      end_dt = parse_iso(ranges[-1]["end"])
      self.range_lbl.configure(
        text=f"Rekaman tersedia: {fmt_dt(start_dt)} – {fmt_dt(end_dt)}"
      )
      months = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
      self._date_map = {}
      cur = start_dt.date()
      while cur <= end_dt.date():
        lbl = f"{cur.day} {months[cur.month - 1]} {cur.year}"
        self._date_map[lbl] = cur
        cur += timedelta(days=1)
      self.date_menu.configure(values=list(self._date_map.keys()))
      default_t = max(end_dt - timedelta(seconds=60), start_dt)
      self._set_picker_dt(default_t)
      self._set_controls_state(True)
    else:
      self._date_map = {}
      self.date_menu.configure(values=["-"])
      self.date_menu.set("-")
      self.range_lbl.configure(text="Rekaman tidak ditemukan untuk kamera ini.")
      self._set_controls_state(False)
    self._update_preset_buttons()

  def play(self) -> None:
    cid = self.cams.get(self.cam_menu.get())
    if not cid or self.busy or not self.ranges:
      return
    sel_date = self._date_map.get(self.date_menu.get())
    if sel_date is None:
      self._error("Pilih tanggal rekaman terlebih dahulu.")
      return
    hour = int(self.hour_menu.get())
    minute = int(self.min_menu.get())
    start = datetime(sel_date.year, sel_date.month, sel_date.day, hour, minute)
    end = start + timedelta(seconds=self.CLIP_SEC)
    dest = os.path.join(TMP, f"rec_{cid}_{int(start.timestamp())}.mp4")

    self.busy = True
    self._error(None)
    self.player.clear("Memproses klip rekaman...")
    self.play_btn.configure(state="disabled", text="Memproses...")
    api.run_bg(
      lambda: api.download_recording_clip(cid, start, end, dest),
      lambda _: self._played(dest),
      self._play_fail,
    )

  def _done(self) -> None:
    self.busy = False
    self.play_btn.configure(
      state="normal", text="Putar 1 menit", fg_color=C.ACCENT, text_color="white"
    )

  def _played(self, path: str) -> None:
    if not self.winfo_exists():
      return
    self._done()
    self.player.load(path, autoplay=True)

  def _play_fail(self, e: Exception) -> None:
    if not self.winfo_exists():
      return
    self._done()
    self.player.clear("Rekaman tidak ditemukan pada menit tersebut.")
    self._error(str(e))
