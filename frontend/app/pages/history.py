from __future__ import annotations

import atexit
import io
import os
import shutil
import tempfile
from datetime import datetime, timedelta
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image

import api
import config as C
from widgets import (Page, PageHeader, StateMessage, VideoPlayer, banner, fmt_date, fmt_duration,
                     parse_iso, pct)

TMP = tempfile.mkdtemp(prefix="violence_ui_")
atexit.register(shutil.rmtree, TMP, True)

THUMB = (176, 99)


def _bind_click(widget, cb) -> None:
  widget.bind("<Button-1>", cb, add="+")
  for child in widget.winfo_children():
    _bind_click(child, cb)


class VideoModal(ctk.CTkToplevel):
  def __init__(self, master, ev: dict):
    super().__init__(master)
    self.ev = ev
    self.path: str | None = None
    self.title(f"Rekaman {ev['cameraName']}")
    self.geometry("860x600")
    self.configure(fg_color=C.CARD)
    self.bind("<Escape>", lambda _e: self.destroy())

    head = ctk.CTkFrame(self, fg_color="transparent")
    head.pack(fill="x", padx=16, pady=(14, 8))
    left = ctk.CTkFrame(head, fg_color="transparent")
    left.pack(side="left", fill="x", expand=True)
    ctk.CTkLabel(left, text=ev["cameraName"], anchor="w", text_color=C.TEXT,
                  font=ctk.CTkFont(size=16, weight="bold")).pack(fill="x")
    ctk.CTkLabel(left, anchor="w", text_color=C.MUTED,
                  text=f"{fmt_date(ev['startedAt'])} · {fmt_duration(ev['durationSec'])} · "
                      f"puncak {pct(ev['peakProb'])}%").pack(fill="x")
    self.dl_btn = ctk.CTkButton(head, text="Unduh", width=90, state="disabled",
                                fg_color=C.TEXT, hover_color="#374151", command=self._download)
    self.dl_btn.pack(side="right")

    self.player = VideoPlayer(self)
    self.player.pack(fill="x", padx=16, pady=(0, 16))

    if ev.get("videoUrl"):
      self.player.surface.show_message("Mengunduh klip...")
      dest = os.path.join(TMP, f"event_{ev['id']}.mp4")
      api.run_bg(lambda: api.download_file(ev["videoUrl"], dest),
                  lambda _: self._ready(dest), self._fail)
    else:
      self.player.surface.show_message(
        "Rekaman tersedia setelah kejadian selesai" if ev.get("ongoing")
        else "Rekaman belum tersedia")

  def _ready(self, path: str) -> None:
    if not self.winfo_exists():
      return
    self.path = path
    self.dl_btn.configure(state="normal")
    self.player.load(path, autoplay=True)

  def _fail(self, e: Exception) -> None:
    if self.winfo_exists():
      self.player.surface.show_message(f"Gagal mengunduh klip: {e}")

  def _download(self) -> None:
    if not self.path:
      return
    stamp = parse_iso(self.ev["startedAt"]).strftime("%Y%m%d-%H%M%S")
    dest = filedialog.asksaveasfilename(parent=self, defaultextension=".mp4",
                                        initialfile=f"kejadian-{self.ev['id']}-{stamp}.mp4",
                                        filetypes=[("MP4", "*.mp4")])
    if dest:
      shutil.copy(self.path, dest)
      messagebox.showinfo("Unduh", "Klip tersimpan.", parent=self)


class RecordingsTab(ctk.CTkFrame):
  CLIP_SEC = 60
  FMT = "%Y-%m-%d %H:%M"

  def __init__(self, master):
    super().__init__(master, fg_color="transparent")
    self.cams: dict[str, str] = {}   # nama -> id
    self.ranges: list[dict] = []
    self.busy = False
    self.msg: ctk.CTkLabel | None = None

    bar = ctk.CTkFrame(self, fg_color=C.CARD, border_width=1, border_color=C.BORDER,
                        corner_radius=12)
    bar.pack(fill="x", pady=(0, 10))
    bar.grid_columnconfigure((0, 1), weight=1)
    ctk.CTkLabel(bar, text="Kamera", anchor="w", text_color=C.MUTED).grid(
        row=0, column=0, sticky="w", padx=14, pady=(10, 0))
    ctk.CTkLabel(bar, text="Menit mulai (YYYY-MM-DD HH:MM, waktu lokal)", anchor="w",
                  text_color=C.MUTED).grid(row=0, column=1, sticky="w", padx=14, pady=(10, 0))
    self.cam_menu = ctk.CTkOptionMenu(bar, values=["-"], command=self._on_camera,
                                      fg_color="white", text_color=C.TEXT,
                                      button_color=C.BORDER, button_hover_color="#d1d5db")
    self.cam_menu.grid(row=1, column=0, sticky="ew", padx=14, pady=(2, 12))
    self.start_entry = ctk.CTkEntry(bar, fg_color="white", text_color=C.TEXT,
                                    border_color=C.BORDER)
    self.start_entry.grid(row=1, column=1, sticky="ew", padx=14, pady=(2, 12))
    self.play_btn = ctk.CTkButton(bar, text="Putar 1 menit", fg_color=C.TEXT,
                                  hover_color="#374151", command=self.play)
    self.play_btn.grid(row=1, column=2, padx=(0, 14), pady=(2, 12))

    self.err_box = ctk.CTkFrame(self, fg_color="transparent")
    self.err_box.pack(fill="x")
    self.range_lbl = ctk.CTkLabel(self, text="", anchor="w", text_color=C.MUTED,
                                  font=ctk.CTkFont(size=12))
    self.range_lbl.pack(fill="x", pady=(0, 8))
    self.player = VideoPlayer(self)
    self.player.pack(fill="x")

  def _error(self, text: str | None) -> None:
    if self.msg:
      self.msg.destroy()
      self.msg = None
    if text:
      self.msg = banner(self.err_box, text)
      self.msg.configure(wraplength=700)
      self.msg.pack(fill="x", pady=(0, 8))

  def load_cameras(self) -> None:
      api.run_bg(lambda: api.list_cameras(include_local=True), self._cams_ok,
                  lambda e: self._error(f"Tidak bisa memuat daftar kamera ({e})."))

  def _cams_ok(self, cams: list[dict]) -> None:
    self.cams = {c["name"]: c["id"] for c in cams}
    if not cams:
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
    api.run_bg(lambda: api.fetch_recording_ranges(cid), self._ranges_ok,
                lambda e: self._error(f"Tidak bisa memuat daftar rekaman ({e})."))

  def _ranges_ok(self, ranges: list[dict]) -> None:
    self.ranges = ranges
    self._error(None)
    self.start_entry.delete(0, "end")
    if ranges:
      self.range_lbl.configure(
        text=f"Rekaman: {fmt_date(ranges[0]['start'])} – {fmt_date(ranges[-1]['end'])}")
      last = ranges[-1]
      s = max(parse_iso(last["end"]) - timedelta(seconds=120), parse_iso(last["start"]))
      self.start_entry.insert(0, s.strftime(self.FMT))
    else:
      self.range_lbl.configure(text="Belum ada rekaman untuk kamera ini.")

  def play(self) -> None:
    cid = self.cams.get(self.cam_menu.get())
    if not cid or self.busy:
      return
    try:
      start = datetime.strptime(self.start_entry.get().strip(), self.FMT)  # waktu lokal
    except ValueError:
      self._error("Format waktu harus YYYY-MM-DD HH:MM, contoh 2026-12-08 05:30.")
      return
    end = start + timedelta(seconds=self.CLIP_SEC)
    dest = os.path.join(TMP, f"rec_{cid}_{int(start.timestamp())}.mp4")
    self.busy = True
    self._error(None)
    self.player.clear()
    self.player.surface.show_message("Memproses klip...")
    self.play_btn.configure(state="disabled", text="Memproses...")
    api.run_bg(lambda: api.download_recording_clip(cid, start, end, dest),
                lambda _: self._played(dest), self._play_fail)

  def _done(self) -> None:
    self.busy = False
    self.play_btn.configure(state="normal", text="Putar 1 menit")

  def _played(self, path: str) -> None:
    self._done()
    self.player.load(path, autoplay=True)

  def _play_fail(self, e: Exception) -> None:
    self._done()
    self.player.clear()
    self._error(str(e))


class HistoryPage(Page):
  def __init__(self, master):
    super().__init__(master, fg_color="transparent")
    self.grid_rowconfigure(1, weight=1)
    self.grid_columnconfigure(0, weight=1)
    self.events: list[dict] = []
    self._sig: tuple | None = None
    self._thumbs: dict[str, Image.Image] = {}
    self._job: str | None = None
    self._visible = False
    self.msg: ctk.CTkLabel | None = None

    top = ctk.CTkFrame(self, fg_color="transparent")
    top.grid(row=0, column=0, sticky="ew", pady=(0, 12))
    self.header = PageHeader(top, "History")
    self.header.pack(side="left")
    self.query = ctk.StringVar()
    self.query.trace_add("write", lambda *_: self._apply())
    self.search = ctk.CTkEntry(top, textvariable=self.query, width=280, corner_radius=20,
                                placeholder_text="Cari kamera atau tanggal...",
                                fg_color="white", border_color=C.BORDER, text_color=C.TEXT)
    self.search.pack(side="right")

    self.tabs = ctk.CTkTabview(self, fg_color="transparent", command=self._on_tab)
    self.tabs.grid(row=1, column=0, sticky="nsew")
    t_events = self.tabs.add("Kejadian")
    t_rec = self.tabs.add("Rekaman")
    t_events.grid_rowconfigure(1, weight=1)
    t_events.grid_columnconfigure(0, weight=1)

    self.err_box = ctk.CTkFrame(t_events, fg_color="transparent")
    self.err_box.grid(row=0, column=0, sticky="ew")
    self.list = ctk.CTkScrollableFrame(t_events, fg_color="transparent")
    self.list.grid(row=1, column=0, sticky="nsew")
    self.recordings = RecordingsTab(t_rec)
    self.recordings.pack(fill="both", expand=True)

  def on_show(self) -> None:
    self._visible = True
    self._sig = None
    self.recordings.load_cameras()
    self._load()

  def on_hide(self) -> None:
    self._visible = False
    if self._job:
      self.after_cancel(self._job)
      self._job = None

  def _on_tab(self) -> None:
    on_events = self.tabs.get() == "Kejadian"
    if on_events:
      self.search.pack(side="right")
    else:
      self.search.pack_forget()
      self.header.set_sub("")
    if on_events:
      self._apply()

  def _load(self) -> None:
    if not self._visible:
      return
    api.run_bg(api.fetch_history, self._loaded, self._load_failed)
    self._job = self.after(C.REFRESH_HISTORY_MS, self._load)

  def _show_error(self, text: str | None) -> None:
    if self.msg:
      self.msg.destroy()
      self.msg = None
    if text:
      self.msg = banner(self.err_box, text)
      self.msg.configure(wraplength=700)
      self.msg.pack(fill="x", pady=(0, 8))

  def _load_failed(self, _e: Exception) -> None:
    self._show_error("Tidak bisa memuat riwayat dari server.")

  def _loaded(self, events: list[dict]) -> None:
    self.events = events
    self._show_error(None)
    self._apply()

  def _filtered(self) -> list[dict]:
    q = self.query.get().strip().lower()
    if not q:
      return self.events
    return [e for e in self.events if q in f"{e['cameraName']} {fmt_date(e['startedAt'])}".lower()]

  def _apply(self) -> None:
    shown = self._filtered()
    if self.tabs.get() == "Kejadian":
      self.header.set_sub(f"{len(shown)} kejadian")
    sig = tuple((e["id"], e["ongoing"], bool(e.get("videoUrl")),
                  e["durationSec"] if e["ongoing"] else 0) for e in shown)
    if sig == self._sig:
      return
    self._sig = sig
    for w in self.list.winfo_children():
      w.destroy()
    if not self.events:
      StateMessage(self.list, "Belum ada kejadian kekerasan yang terekam.").pack(fill="x")
    elif not shown:
      StateMessage(self.list, f'Tidak ada kejadian yang cocok dengan "{self.query.get()}".'
                    ).pack(fill="x")
    for ev in shown:
      self._row(ev)

  def _row(self, ev: dict) -> None:
    row = ctk.CTkFrame(self.list, fg_color=C.CARD, border_width=1, border_color=C.BORDER,
                        corner_radius=12)
    row.pack(fill="x", pady=5)
    thumb = ctk.CTkLabel(row, text="Tidak ada\npratinjau", width=THUMB[0], height=THUMB[1],
                          fg_color=C.VIDEO_BG, text_color="#71717a", corner_radius=8)
    thumb.pack(side="left", padx=10, pady=10)
    if ev.get("thumbUrl"):
      self._load_thumb(ev["thumbUrl"], thumb)

    info = ctk.CTkFrame(row, fg_color="transparent")
    info.pack(side="left", fill="x", expand=True, padx=6)
    ctk.CTkLabel(info, text=ev["cameraName"], anchor="w", text_color=C.TEXT,
                  font=ctk.CTkFont(size=14, weight="bold")).pack(fill="x")
    line = fmt_date(ev["startedAt"]) + ("   ● Berlangsung" if ev["ongoing"] else "")
    ctk.CTkLabel(info, text=line, anchor="w",
                  text_color=C.DANGER if ev["ongoing"] else C.MUTED).pack(fill="x")

    for title, value, color in (("Puncak", f"{pct(ev['peakProb'])}%", C.DANGER),
                                ("Durasi", fmt_duration(ev["durationSec"]), C.TEXT)):
        col = ctk.CTkFrame(row, fg_color="transparent", width=80)
        col.pack(side="right", padx=(0, 14))
        ctk.CTkLabel(col, text=title, text_color=C.FAINT, font=ctk.CTkFont(size=11)).pack()
        ctk.CTkLabel(col, text=value, text_color=color,
                      font=ctk.CTkFont(size=13, weight="bold")).pack()
    _bind_click(row, lambda _e, e=ev: VideoModal(self.winfo_toplevel(), e))
    row.configure(cursor="hand2")

  def _load_thumb(self, url: str, label: ctk.CTkLabel) -> None:
    def show(im: Image.Image) -> None:
      if label.winfo_exists():
        label.configure(image=ctk.CTkImage(light_image=im, size=THUMB), text="")

    if url in self._thumbs:
      show(self._thumbs[url])
      return

    def work() -> Image.Image:
      im = Image.open(io.BytesIO(api.fetch_bytes(url))).convert("RGB")
      return im.resize(THUMB)

    def ok(im: Image.Image) -> None:
      self._thumbs[url] = im
      show(im)

    api.run_bg(work, ok)