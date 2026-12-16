from __future__ import annotations

import atexit
import os
import shutil
import tempfile
from tkinter import filedialog, messagebox

import customtkinter as ctk

import config as C
import services as api
from components.formatters import fmt_date, fmt_duration, parse_iso, pct
from components.video import VideoPlayer

TMP = tempfile.mkdtemp(prefix="violence_ui_")
atexit.register(shutil.rmtree, TMP, True)


class VideoModal(ctk.CTkToplevel):
  def __init__(self, master, ev: dict):
    super().__init__(master)
    self.ev = ev
    self.path: str | None = None
    self.title(f"Rekaman {ev['cameraName']}")
    self.geometry("880x620")
    self.configure(fg_color=C.CARD)
    self.bind("<Escape>", lambda _e: self.destroy())

    head = ctk.CTkFrame(self, fg_color="transparent")
    head.pack(fill="x", padx=18, pady=(16, 10))
    left = ctk.CTkFrame(head, fg_color="transparent")
    left.pack(side="left", fill="x", expand=True)
    ctk.CTkLabel(
      left,
      text=ev["cameraName"],
      anchor="w",
      text_color=C.TEXT,
      font=ctk.CTkFont(size=17, weight="bold"),
    ).pack(fill="x")
    ctk.CTkLabel(
      left,
      anchor="w",
      text_color=C.MUTED,
      font=ctk.CTkFont(size=12),
      text=f"{fmt_date(ev['startedAt'])}  ·  Durasi {fmt_duration(ev['durationSec'])}  ·  "
           f"Probabilitas puncak {pct(ev['peakProb'])}%",
    ).pack(fill="x")

    self.can_export = api.has_permission("export_history")
    self.dl_btn = ctk.CTkButton(
      head,
      text="Unduh Klip",
      width=106,
      height=34,
      corner_radius=C.R_SM,
      state="disabled",
      fg_color=C.DISABLED_BG,
      text_color=C.DISABLED_TEXT,
      hover_color=C.ACCENT_HOVER,
      font=ctk.CTkFont(size=12, weight="bold"),
      command=self._download,
    )
    if self.can_export:
      self.dl_btn.pack(side="right")

    self.player = VideoPlayer(self)
    self.player.pack(fill="x", padx=18, pady=(0, 18))

    if ev.get("videoUrl"):
      self.player.surface.show_message("Mengunduh klip...")
      dest = os.path.join(TMP, f"event_{ev['id']}.mp4")
      api.run_bg(
        lambda: api.download_file(ev["videoUrl"], dest),
        lambda _: self._ready(dest),
        self._fail,
      )
    else:
      self.player.surface.show_message(
        "Rekaman tersedia setelah kejadian selesai"
        if ev.get("ongoing")
        else "Rekaman belum tersedia"
      )

  def _ready(self, path: str) -> None:
    if not self.winfo_exists():
      return
    self.path = path
    if self.can_export:
      self.dl_btn.configure(state="normal", fg_color=C.ACCENT, text_color="white")
    self.player.load(path, autoplay=True)

  def _fail(self, e: Exception) -> None:
    if self.winfo_exists():
      self.player.surface.show_message(f"Gagal mengunduh klip: {e}")

  def _download(self) -> None:
    if not self.path:
      return
    stamp = parse_iso(self.ev["startedAt"]).strftime("%Y%m%d-%H%M%S")
    dest = filedialog.asksaveasfilename(
      parent=self,
      defaultextension=".mp4",
      initialfile=f"kejadian-{self.ev['id']}-{stamp}.mp4",
      filetypes=[("MP4", "*.mp4")],
    )
    if dest:
      shutil.copy(self.path, dest)
      messagebox.showinfo("Unduh", "Klip berhasil disimpan.", parent=self)
