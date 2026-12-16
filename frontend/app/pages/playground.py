from __future__ import annotations

import os
import random
from tkinter import filedialog
from typing import Any

import cv2
import customtkinter as ctk

import config as C
from components.common import Page, PageHeader, PillBadge
from components.video import VideoPlayer


def fmt(sec: float) -> str:
  return f"{int(sec // 60):02d}.{int(sec % 60):02d}"


def video_duration(path: str) -> float:
  cap = cv2.VideoCapture(path)
  try:
    fps = cap.get(cv2.CAP_PROP_FPS) or 0
    n = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
    return n / fps if fps and n else 60.0
  finally:
    cap.release()


def generate_segments(duration: float) -> list[dict]:
  rnd = random.uniform
  if random.random() < 0.3:
    return [dict(start=0, end=duration, label="not_violence", confidence=rnd(0.85, 0.99))]
  out, t, violence = [], 0.0, False
  while t < duration:
    ln = (
      min(rnd(0.1, 0.6) * duration, 40)
      if not out
      else rnd(4, 15) if violence else rnd(10, 40)
    )
    end = min(duration, t + ln)
    if duration - end < 3:
      end = duration
    out.append(
      dict(
        start=t,
        end=end,
        label="violence" if violence else "not_violence",
        confidence=rnd(0.7, 0.98) if violence else rnd(0.85, 0.99),
      )
    )
    t, violence = end, not violence
  return out


def summary(item: dict) -> str:
  if item["status"] == "processing":
    return f"Memproses {int(item['progress'])}%"
  return "Kekerasan" if any(s["label"] == "violence" for s in item["segments"]) else "Aman"


class PlaygroundPage(Page):
  def __init__(self, master):
    super().__init__(master, fg_color="transparent")
    self.grid_columnconfigure(0, weight=1)
    self.grid_rowconfigure(1, weight=1)
    self.items: list[dict[str, Any]] = []
    self.selected_id: int | None = None
    self.file: str | None = None
    self._next_id = 1
    self._job: str | None = None
    self._row_lbl: dict[int, ctk.CTkLabel] = {}

    head = PageHeader(self, "Uji Video", "Uji klasifikasi kekerasan pada rekaman video")
    head.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

    left = ctk.CTkFrame(self, fg_color="transparent")
    left.grid(row=1, column=0, sticky="nsew", padx=(0, 18))

    player_card = ctk.CTkFrame(
      left, fg_color=C.CARD, border_width=1, border_color=C.BORDER, corner_radius=C.R_MD
    )
    player_card.pack(fill="x")
    self.player = VideoPlayer(player_card, max_height=340)
    self.player.pack(fill="x", padx=12, pady=12)

    meta = ctk.CTkFrame(left, fg_color="transparent")
    meta.pack(fill="x", pady=(10, 0))
    self.name_lbl = ctk.CTkLabel(
      meta, text="", anchor="w", text_color=C.TEXT, font=ctk.CTkFont(size=14, weight="bold")
    )
    self.name_lbl.pack(fill="x")
    self.result_lbl = ctk.CTkLabel(
      meta,
      text='Pilih video di panel kanan lalu klik "Analisis Video".',
      anchor="w",
      justify="left",
      text_color=C.MUTED,
      font=ctk.CTkFont(size=12),
    )
    self.result_lbl.pack(fill="x", pady=(2, 0))

    self.progress = ctk.CTkProgressBar(left, height=8, progress_color=C.ACCENT)
    self.progress.set(0)
    self.seg_frame = ctk.CTkScrollableFrame(
      left,
      label_text="Segmen Deteksi (klik untuk lompat ke waktu)",
      height=150,
      fg_color=C.CARD,
      border_width=1,
      border_color=C.BORDER,
      corner_radius=C.R_MD,
    )
    ctk.CTkLabel(
      left,
      text="Mode simulasi: hasil segmen dibuat secara acak untuk demonstrasi antarmuka.",
      anchor="w",
      text_color=C.MUTED,
      font=ctk.CTkFont(size=12),
    ).pack(side="bottom", fill="x", pady=(8, 0))

    right = ctk.CTkFrame(self, fg_color="transparent", width=350)
    right.grid(row=1, column=1, sticky="nsew")
    right.grid_propagate(False)
    right.grid_rowconfigure(1, weight=1)
    right.grid_columnconfigure(0, weight=1)

    form = ctk.CTkFrame(
      right, fg_color=C.CARD, border_width=1, border_color=C.BORDER, corner_radius=C.R_MD
    )
    form.grid(row=0, column=0, sticky="ew")
    ctk.CTkLabel(
      form,
      text="Analisis Video",
      anchor="w",
      text_color=C.TEXT,
      font=ctk.CTkFont(size=15, weight="bold"),
    ).pack(fill="x", padx=16, pady=(16, 2))
    ctk.CTkLabel(
      form,
      text="Format MP4 atau WebM paling optimal; format video lain tetap didukung.",
      anchor="w",
      text_color=C.MUTED,
      font=ctk.CTkFont(size=12),
      wraplength=310,
      justify="left",
    ).pack(fill="x", padx=16)

    ctk.CTkButton(
      form,
      text="Pilih file video...",
      height=36,
      corner_radius=C.R_SM,
      fg_color="white",
      text_color=C.TEXT,
      border_width=1,
      border_color=C.BORDER_STRONG,
      hover_color=C.HOVER,
      font=ctk.CTkFont(size=12, weight="bold"),
      command=self._pick,
    ).pack(anchor="w", padx=16, pady=(12, 0))

    self.file_badge = PillBadge(form, "", bg=C.ACCENT_SOFT, fg=C.ACCENT, font_size=12)

    self.go_btn = ctk.CTkButton(
      form,
      text="Analisis Video",
      height=38,
      corner_radius=C.R_SM,
      fg_color=C.DISABLED_BG,
      text_color=C.DISABLED_TEXT,
      hover_color=C.ACCENT_HOVER,
      font=ctk.CTkFont(size=13, weight="bold"),
      state="disabled",
      command=self._classify,
    )
    self.go_btn.pack(fill="x", padx=16, pady=(12, 16))

    hist = ctk.CTkFrame(
      right, fg_color=C.CARD, border_width=1, border_color=C.BORDER, corner_radius=C.R_MD
    )
    hist.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
    ctk.CTkLabel(
      hist,
      text="Riwayat Uji",
      anchor="w",
      text_color=C.TEXT,
      font=ctk.CTkFont(size=14, weight="bold"),
    ).pack(fill="x", padx=16, pady=(14, 4))
    self.hist_list = ctk.CTkScrollableFrame(hist, fg_color="transparent")
    self.hist_list.pack(fill="both", expand=True, padx=6, pady=(0, 8))
    self._render_history()

  def on_show(self) -> None:
    pass

  def on_hide(self) -> None:
    self.player.pause()

  def _set_go_enabled(self, on: bool) -> None:
    if on:
      self.go_btn.configure(state="normal", fg_color=C.ACCENT, text_color="white")
    else:
      self.go_btn.configure(state="disabled", fg_color=C.DISABLED_BG, text_color=C.DISABLED_TEXT)

  def _pick(self) -> None:
    path = filedialog.askopenfilename(
      title="Pilih video",
      filetypes=[("Video", "*.mp4 *.webm *.avi *.mov *.mkv"), ("Semua file", "*.*")],
    )
    if path:
      self.file = path
      dur = video_duration(path)
      fname = os.path.basename(path)
      self.file_badge.configure(text=f"{fname}  ({fmt(dur)})")
      self.file_badge.pack(anchor="w", padx=16, pady=(8, 0), before=self.go_btn)
      self._set_go_enabled(True)
      self.name_lbl.configure(text=fname)
      self.result_lbl.configure(
        text='File siap dianalisis. Klik "Analisis Video" untuk memulai.', text_color=C.ACCENT
      )
      self.player.load(path, autoplay=False)

  def _classify(self) -> None:
    if not self.file:
      return
    item: dict[str, Any] = dict(
      id=self._next_id,
      name=os.path.basename(self.file),
      path=self.file,
      duration=video_duration(self.file),
      status="processing",
      progress=0.0,
      segments=[],
    )
    self._next_id += 1
    self.items.insert(0, item)
    self.file = None
    self.file_badge.pack_forget()
    self._set_go_enabled(False)
    self._select(item["id"])
    if not self._job:
      self._job = self.after(200, self._tick)

  def _tick(self) -> None:
    self._job = None
    busy = False
    for it in self.items:
      if it["status"] != "processing":
        continue
      it["progress"] = min(100.0, it["progress"] + 4 + random.random() * 8)
      if it["progress"] >= 100:
        it["segments"] = generate_segments(it["duration"])
        it["status"] = "done"
        if it["id"] == self.selected_id:
          self._render_detail()
      else:
        busy = True
      lbl = self._row_lbl.get(it["id"])
      if lbl and lbl.winfo_exists():
        lbl.configure(text=self._sub(it))
    sel = self._selected()
    if sel and sel["status"] == "processing":
      self.progress.set(sel["progress"] / 100)
      self.result_lbl.configure(text=f"Menganalisis video... {int(sel['progress'])}%")
    if busy:
      self._job = self.after(200, self._tick)

  def _selected(self) -> dict[str, Any] | None:
    return next((i for i in self.items if i["id"] == self.selected_id), None)

  def _select(self, item_id: int | None) -> None:
    self.selected_id = item_id
    sel = self._selected()
    if sel:
      self.player.load(sel["path"], autoplay=False)
    else:
      self.player.clear()
    self._render_detail()
    self._render_history()

  def _remove(self, item_id: int) -> None:
    self.items = [i for i in self.items if i["id"] != item_id]
    if self.selected_id == item_id:
      self._select(self.items[0]["id"] if self.items else None)
    else:
      self._render_history()

  @staticmethod
  def _sub(it: dict) -> str:
    return f"{fmt(it['duration'])}  ·  {summary(it)}"

  def _render_detail(self) -> None:
    sel = self._selected()
    self.progress.pack_forget()
    self.seg_frame.pack_forget()
    if not sel:
      self.name_lbl.configure(text="")
      self.result_lbl.configure(
        text='Pilih video di panel kanan lalu klik "Analisis Video".', text_color=C.MUTED
      )
      return
    self.name_lbl.configure(text=sel["name"])
    if sel["status"] == "processing":
      self.result_lbl.configure(
        text=f"Menganalisis video... {int(sel['progress'])}%", text_color=C.ACCENT
      )
      self.progress.set(sel["progress"] / 100)
      self.progress.pack(fill="x", pady=(6, 0))
      return
    n = sum(1 for s in sel["segments"] if s["label"] == "violence")
    if n:
      self.result_lbl.configure(
        text=f"Hasil: Terdeteksi kekerasan ({n} segmen)", text_color=C.DANGER
      )
    else:
      self.result_lbl.configure(text="Hasil: Tidak ada kekerasan terdeteksi", text_color=C.OK)
    for w in self.seg_frame.winfo_children():
      w.destroy()
    for seg in sel["segments"]:
      v = seg["label"] == "violence"
      row = ctk.CTkFrame(self.seg_frame, fg_color="transparent")
      row.pack(fill="x", pady=2)
      ctk.CTkButton(
        row,
        anchor="w",
        height=32,
        corner_radius=C.R_SM,
        fg_color=C.DANGER_BG if v else C.BG,
        hover_color=C.DANGER_BORDER if v else C.HOVER,
        text_color=C.DANGER if v else C.TEXT_SECONDARY,
        font=ctk.CTkFont(size=12, weight="bold" if v else "normal"),
        text=f"{fmt(seg['start'])} – {fmt(seg['end'])}    "
             f"{'Kekerasan' if v else 'Aman'} ({round(seg['confidence'] * 100)}%)",
        command=lambda s=seg: self.player.seek(s["start"]),
      ).pack(fill="x")
    self.seg_frame.pack(fill="x", pady=(10, 0))

  def _render_history(self) -> None:
    for w in self.hist_list.winfo_children():
      w.destroy()
    self._row_lbl = {}
    if not self.items:
      ctk.CTkLabel(
        self.hist_list, text="Belum ada video diuji.", text_color=C.MUTED, font=ctk.CTkFont(size=12)
      ).pack(pady=14)
      return
    for it in self.items:
      on = it["id"] == self.selected_id
      row = ctk.CTkFrame(
        self.hist_list, fg_color=C.ACCENT_SOFT if on else "transparent", corner_radius=C.R_SM
      )
      row.pack(fill="x", pady=2)
      txt = ctk.CTkFrame(row, fg_color="transparent")
      txt.pack(side="left", fill="x", expand=True, padx=8, pady=6)
      ctk.CTkLabel(
        txt,
        text=it["name"],
        anchor="w",
        text_color=C.ACCENT if on else C.TEXT,
        font=ctk.CTkFont(size=12, weight="bold" if on else "normal"),
      ).pack(fill="x")
      sub = ctk.CTkLabel(
        txt, text=self._sub(it), anchor="w", text_color=C.MUTED, font=ctk.CTkFont(size=11)
      )
      sub.pack(fill="x")
      self._row_lbl[it["id"]] = sub
      ctk.CTkButton(
        row,
        text="Hapus",
        width=54,
        height=26,
        corner_radius=C.R_SM,
        fg_color="transparent",
        text_color=C.MUTED,
        hover_color=C.DANGER_BG,
        font=ctk.CTkFont(size=11),
        command=lambda i=it["id"]: self._remove(i),
      ).pack(side="right", padx=4)
      for w in (row, txt, *txt.winfo_children()):
        w.bind("<Button-1>", lambda _e, i=it["id"]: self._select(i), add=True)
