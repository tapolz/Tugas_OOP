from __future__ import annotations

import io
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image

import config as C
import services as api
from components.common import KpiCard, Page, PageHeader, PillBadge, StateMessage, banner
from components.formatters import fmt_date, fmt_duration, pct
from pages.history.recordings_tab import RecordingsTab
from pages.history.stats_tab import StatsTab, _cam_label
from pages.history.video_modal import VideoModal

THUMB = (176, 99)


def _bind_click(widget, cb, *, skip: set | None = None) -> None:
  if skip and widget in skip:
    return
  widget.bind("<Button-1>", cb, add="+")
  for child in widget.winfo_children():
    _bind_click(child, cb, skip=skip)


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
    self._detection_disabled = False
    self.msg: ctk.CTkLabel | None = None
    self._event_cam_map: dict[str, str | None] = {"Semua kamera": None}

    top = ctk.CTkFrame(self, fg_color="transparent")
    top.grid(row=0, column=0, sticky="ew", pady=(0, 10))
    self.header = PageHeader(top, "Riwayat & Statistik")
    self.header.pack(side="left")

    self.event_filters = ctk.CTkFrame(top, fg_color="transparent")
    self.event_filters.pack(side="right")

    self.cam_filter = ctk.CTkOptionMenu(
      self.event_filters,
      values=["Semua kamera"],
      width=170,
      height=34,
      corner_radius=C.R_SM,
      fg_color="white",
      text_color=C.TEXT,
      button_color=C.BORDER,
      button_hover_color=C.BORDER_STRONG,
      dropdown_fg_color="white",
      dropdown_text_color=C.TEXT,
      command=lambda _v: self._apply(),
    )
    self.cam_filter.set("Semua kamera")
    self.cam_filter.pack(side="left", padx=(0, 8))

    self.search = ctk.CTkEntry(
      self.event_filters,
      width=250,
      height=34,
      corner_radius=C.R_SM,
      placeholder_text="Cari nama kamera atau tanggal...",
      fg_color="white",
      border_color=C.BORDER_STRONG,
      text_color=C.TEXT,
    )
    self.search.pack(side="left")
    self.search.bind("<KeyRelease>", lambda _e: self._apply())

    self.tabs = ctk.CTkTabview(
      self,
      fg_color="transparent",
      segmented_button_fg_color=C.SEG_STYLE["fg_color"],
      segmented_button_selected_color=C.SEG_STYLE["selected_color"],
      segmented_button_selected_hover_color=C.SEG_STYLE["selected_hover_color"],
      segmented_button_unselected_color=C.SEG_STYLE["unselected_color"],
      segmented_button_unselected_hover_color=C.SEG_STYLE["unselected_hover_color"],
      text_color=C.TEXT,
      command=self._on_tab,
    )
    self.tabs.grid(row=1, column=0, sticky="nsew")
    t_events = self.tabs.add("Kejadian")
    t_stats = self.tabs.add("Statistik")
    t_rec = self.tabs.add("Rekaman")

    self._t_events = t_events
    t_events.grid_rowconfigure(1, weight=1)
    t_events.grid_columnconfigure(0, weight=1)
    self.list = ctk.CTkScrollableFrame(t_events, fg_color="transparent")
    self.list.grid(row=1, column=0, sticky="nsew")

    self.stats_tab = StatsTab(t_stats)
    self.stats_tab.pack(fill="both", expand=True)

    self.recordings = RecordingsTab(t_rec)
    self.recordings.pack(fill="both", expand=True)

  def on_show(self) -> None:
    if self._job:
      self.after_cancel(self._job)
      self._job = None
    self._visible = True
    self._sig = None
    self._check_detection_status()
    self._load_cameras()
    self._load()
    if self.tabs.get() == "Statistik":
      self.stats_tab.load_stats()

  def on_hide(self) -> None:
    self._visible = False
    if self._job:
      self.after_cancel(self._job)
      self._job = None

  def _check_detection_status(self) -> None:
    def ok(st: dict) -> None:
      if not self.winfo_exists():
        return
      disabled = not bool(st.get("enabled", True))
      self._detection_disabled = disabled
      self.stats_tab.set_detection_disabled(disabled)
      self._sig = None
      self._apply()

    api.run_bg(api.fetch_detection_status, ok)

  def _load_cameras(self) -> None:
    def ok(cams: list[dict]) -> None:
      if not self.winfo_exists():
        return
      self.recordings.set_cameras(cams)
      self.stats_tab.set_cameras(cams)
      prev = self.cam_filter.get()
      self._event_cam_map = {"Semua kamera": None}
      for c in cams:
        self._event_cam_map[_cam_label(c)] = c["id"]
      names = list(self._event_cam_map.keys())
      self.cam_filter.configure(values=names)
      self.cam_filter.set(prev if prev in self._event_cam_map else "Semua kamera")
      if self.tabs.get() == "Statistik":
        self.stats_tab.load_stats()

    api.run_bg(lambda: api.list_cameras(include_local=True), ok)

  def _on_tab(self) -> None:
    tab = self.tabs.get()
    if tab == "Kejadian":
      self.event_filters.pack(side="right")
      self._apply()
    else:
      self.event_filters.pack_forget()
      if tab == "Statistik":
        self.header.set_sub("Sebaran probabilitas puncak")
        self.stats_tab.load_stats()
      else:
        self.header.set_sub("Putar rekaman 1 menit")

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
      self.msg = banner(self._t_events, text)
      self.msg.configure(wraplength=760)
      self.msg.grid(row=0, column=0, sticky="ew", pady=(0, 8))

  def _load_failed(self, e: Exception) -> None:
    if self.winfo_exists():
      self._show_error(f"Tidak bisa memuat riwayat dari server ({e}).")

  def _loaded(self, events: list[dict]) -> None:
    if not self.winfo_exists():
      return
    self.events = events
    self._show_error(None)
    self._apply()

  def _filtered(self) -> list[dict]:
    q = self.search.get().strip().lower()
    cid = self._event_cam_map.get(self.cam_filter.get())
    out = self.events
    if cid:
      out = [e for e in out if e.get("cameraId") == cid]
    if q:
      out = [e for e in out if q in f"{e['cameraName']} {fmt_date(e['startedAt'])}".lower()]
    return out

  def _apply(self) -> None:
    shown = self._filtered()
    if self.tabs.get() == "Kejadian":
      suffix = " · Deteksi nonaktif" if self._detection_disabled else ""
      self.header.set_sub(f"{len(shown)} kejadian{suffix}")
    sig = (
      self._detection_disabled,
      tuple(
        (
          e["id"],
          e["ongoing"],
          bool(e.get("videoUrl")),
          e["durationSec"] if e["ongoing"] else 0,
        )
        for e in shown
      ),
    )
    if sig == self._sig:
      return
    self._sig = sig
    for w in self.list.winfo_children():
      w.destroy()
    if not self.events:
      if self._detection_disabled:
        msg = (
          "Belum ada kejadian kekerasan yang tercatat.\n"
          "Catatan: deteksi kekerasan saat ini sedang nonaktif di server, "
          "sehingga kejadian baru tidak akan terekam."
        )
      else:
        msg = "Belum ada kejadian kekerasan yang terekam."
      StateMessage(self.list, msg, title="Riwayat kosong").pack(fill="x")
    elif not shown:
      StateMessage(
        self.list,
        "Tidak ada kejadian yang cocok dengan filter atau pencarian.",
        title="Tidak ditemukan",
      ).pack(fill="x")
    can_delete = api.has_permission("delete_history")
    for ev in shown:
      self._row(ev, can_delete=can_delete)

  def _row(self, ev: dict, *, can_delete: bool) -> None:
    row = ctk.CTkFrame(
      self.list, fg_color=C.CARD, border_width=1, border_color=C.BORDER, corner_radius=C.R_MD
    )
    row.pack(fill="x", pady=5)

    thumb = ctk.CTkLabel(
      row,
      text="Tidak ada\npratinjau",
      width=THUMB[0],
      height=THUMB[1],
      fg_color=C.VIDEO_BG,
      text_color="#cbd5e1",
      corner_radius=C.R_SM,
      font=ctk.CTkFont(size=11),
    )
    thumb.pack(side="left", padx=12, pady=10)
    if ev.get("thumbUrl"):
      self._load_thumb(ev["thumbUrl"], thumb)

    info = ctk.CTkFrame(row, fg_color="transparent")
    info.pack(side="left", fill="x", expand=True, padx=4)
    title_row = ctk.CTkFrame(info, fg_color="transparent")
    title_row.pack(anchor="w")
    ctk.CTkLabel(
      title_row,
      text=ev["cameraName"],
      anchor="w",
      text_color=C.TEXT,
      font=ctk.CTkFont(size=14, weight="bold"),
    ).pack(side="left")
    if ev.get("ongoing"):
      PillBadge(title_row, "● Berlangsung", bg=C.DANGER_BG, fg=C.DANGER, font_size=11).pack(
        side="left", padx=(8, 0)
      )

    ctk.CTkLabel(
      info,
      text=fmt_date(ev["startedAt"]),
      anchor="w",
      text_color=C.MUTED,
      font=ctk.CTkFont(size=12),
    ).pack(anchor="w", pady=(2, 0))

    skip_widgets: set = set()
    if can_delete and not ev.get("ongoing"):
      del_btn = ctk.CTkButton(
        row,
        text="Hapus",
        width=66,
        height=30,
        corner_radius=C.R_SM,
        fg_color="transparent",
        text_color=C.DANGER,
        hover_color=C.DANGER_BG,
        font=ctk.CTkFont(size=12, weight="bold"),
        command=lambda e=ev: self._delete_event(e),
      )
      del_btn.pack(side="right", padx=(0, 12))
      skip_widgets.add(del_btn)

    peak_val = float(ev.get("peakProb") or 0.0)
    near_thr = peak_val < (C.DEFAULT_THRESHOLD + 0.20)
    p_bg = C.WARN_BG if near_thr else C.DANGER_BG
    p_fg = C.WARN if near_thr else C.DANGER

    col_peak = ctk.CTkFrame(row, fg_color="transparent", width=96)
    col_peak.pack(side="right", padx=(0, 14))
    ctk.CTkLabel(col_peak, text="Puncak", text_color=C.MUTED, font=ctk.CTkFont(size=11)).pack()
    PillBadge(col_peak, f"{pct(peak_val)}%", bg=p_bg, fg=p_fg, font_size=12).pack(pady=(2, 0))

    col_dur = ctk.CTkFrame(row, fg_color="transparent", width=78)
    col_dur.pack(side="right", padx=(0, 10))
    ctk.CTkLabel(col_dur, text="Durasi", text_color=C.MUTED, font=ctk.CTkFont(size=11)).pack()
    ctk.CTkLabel(
      col_dur, text=fmt_duration(ev["durationSec"]), text_color=C.TEXT,
      font=ctk.CTkFont(size=13, weight="bold"),
    ).pack(pady=(2, 0))

    _bind_click(row, lambda _e, e=ev: VideoModal(self.winfo_toplevel(), e), skip=skip_widgets)
    row.configure(cursor="hand2")

  def _delete_event(self, ev: dict) -> None:
    if not messagebox.askyesno(
      "Hapus Kejadian",
      f"Yakin ingin menghapus riwayat kejadian dari {ev['cameraName']} ({fmt_date(ev['startedAt'])})?",
    ):
      return

    def ok(_res) -> None:
      if not self.winfo_exists():
        return
      self.events = [e for e in self.events if e["id"] != ev["id"]]
      self._sig = None
      self._apply()

    def fail(e: Exception) -> None:
      if self.winfo_exists():
        messagebox.showerror("Gagal menghapus kejadian", str(e))

    api.run_bg(lambda: api.delete_event(ev["id"]), ok, fail)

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
