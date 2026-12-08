from __future__ import annotations

import os
import random
from tkinter import filedialog
from typing import Any

import cv2
import customtkinter as ctk

import config as C
from widgets import Page, PageHeader, VideoPlayer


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
    ln = (min(rnd(0.1, 0.6) * duration, 40) if not out
        else rnd(4, 15) if violence else rnd(10, 40))
    end = min(duration, t + ln)
    if duration - end < 3:
      end = duration
    out.append(dict(start=t, end=end, label="violence" if violence else "not_violence",
                    confidence=rnd(0.7, 0.98) if violence else rnd(0.85, 0.99)))
    t, violence = end, not violence
  return out


def summary(item: dict) -> str:
  if item["status"] == "processing":
    return f"Processing {int(item['progress'])}%"
  return "Violence" if any(s["label"] == "violence" for s in item["segments"]) else "Not violence"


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

    head = PageHeader(self, "Playground")
    head.set_sub("Classify violence in your own footage")
    head.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 16))

    left = ctk.CTkFrame(self, fg_color="transparent")
    left.grid(row=1, column=0, sticky="nsew", padx=(0, 20))
    self.player = VideoPlayer(left)
    self.player.pack(fill="x")
    self.name_lbl = ctk.CTkLabel(left, text="", anchor="w", text_color=C.TEXT,
                                  font=ctk.CTkFont(size=13, weight="bold"))
    self.name_lbl.pack(fill="x", pady=(10, 0))
    self.result_lbl = ctk.CTkLabel(left, text='Choose a video and click "Upload and classify"',
                                    anchor="w", justify="left", text_color=C.MUTED)
    self.result_lbl.pack(fill="x")
    self.progress = ctk.CTkProgressBar(left, height=6, progress_color=C.TEXT)
    self.progress.set(0)
    self.seg_frame = ctk.CTkScrollableFrame(left, label_text="Segments", height=200,
                                            fg_color=C.CARD, border_width=1,
                                            border_color=C.BORDER)
    ctk.CTkLabel(left, text="Simulation: results are randomly generated, not from a real model.",
                  anchor="w", text_color=C.FAINT, font=ctk.CTkFont(size=11)
                  ).pack(side="bottom", fill="x", pady=(8, 0))

    right = ctk.CTkFrame(self, fg_color="transparent", width=360)
    right.grid(row=1, column=1, sticky="nsew")
    form = ctk.CTkFrame(right, fg_color=C.CARD, border_width=1, border_color=C.BORDER,
                        corner_radius=10)
    form.pack(fill="x")
    ctk.CTkLabel(form, text="Classify a video", anchor="w", text_color=C.TEXT,
                  font=ctk.CTkFont(size=15, weight="bold")).pack(fill="x", padx=16, pady=(14, 0))
    ctk.CTkLabel(form, text="MP4 or WebM play best; other formats are still analyzed.",
                  anchor="w", text_color=C.MUTED, font=ctk.CTkFont(size=11), wraplength=320,
                  justify="left").pack(fill="x", padx=16)
    ctk.CTkButton(form, text="Pilih video...", fg_color="white", text_color=C.TEXT,
                  border_width=1, border_color=C.BORDER, hover_color="#f3f4f6",
                  command=self._pick).pack(anchor="w", padx=16, pady=(12, 0))
    self.file_lbl = ctk.CTkLabel(form, text="", anchor="w", text_color=C.MUTED, wraplength=320,
                                  justify="left", font=ctk.CTkFont(size=11))
    self.file_lbl.pack(fill="x", padx=16)
    self.go_btn = ctk.CTkButton(form, text="Upload and classify", fg_color=C.TEXT,
                                hover_color="#374151", state="disabled", command=self._classify)
    self.go_btn.pack(fill="x", padx=16, pady=(10, 16))

    hist = ctk.CTkFrame(right, fg_color=C.CARD, border_width=1, border_color=C.BORDER,
                        corner_radius=10)
    hist.pack(fill="both", expand=True, pady=(16, 0))
    ctk.CTkLabel(hist, text="History", anchor="w", text_color=C.TEXT,
                  font=ctk.CTkFont(size=14, weight="bold")).pack(fill="x", padx=16, pady=(12, 4))
    self.hist_list = ctk.CTkScrollableFrame(hist, fg_color="transparent")
    self.hist_list.pack(fill="both", expand=True, padx=4, pady=(0, 8))
    self._render_history()

  def on_show(self) -> None:
    pass

  def on_hide(self) -> None:
    self.player.pause()

  def _pick(self) -> None:
    path = filedialog.askopenfilename(
      title="Pilih video",
      filetypes=[("Video", "*.mp4 *.webm *.avi *.mov *.mkv"), ("Semua file", "*.*")])
    if path:
      self.file = path
      self.file_lbl.configure(text=os.path.basename(path))
      self.go_btn.configure(state="normal")

  def _classify(self) -> None:
    if not self.file:
      return
    item: dict[str, Any] = dict(id=self._next_id, name=os.path.basename(self.file),
                                path=self.file, duration=video_duration(self.file),
                                status="processing", progress=0.0, segments=[])
    self._next_id += 1
    self.items.insert(0, item)
    self.file = None
    self.file_lbl.configure(text="")
    self.go_btn.configure(state="disabled")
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
      if lbl:
        lbl.configure(text=self._sub(it))
    sel = self._selected()
    if sel and sel["status"] == "processing":
      self.progress.set(sel["progress"] / 100)
      self.result_lbl.configure(text=f"Classifying... {int(sel['progress'])}%")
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
    return f"{fmt(it['duration'])} · {summary(it)}"

  def _render_detail(self) -> None:
    sel = self._selected()
    self.progress.pack_forget()
    self.seg_frame.pack_forget()
    if not sel:
      self.name_lbl.configure(text="")
      self.result_lbl.configure(text='Choose a video and click "Upload and classify"',
                                text_color=C.MUTED)
      return
    self.name_lbl.configure(text=sel["name"])
    if sel["status"] == "processing":
      self.result_lbl.configure(text=f"Classifying... {int(sel['progress'])}%",
                                text_color=C.TEXT)
      self.progress.set(sel["progress"] / 100)
      self.progress.pack(fill="x", pady=(6, 0))
      return
    n = sum(1 for s in sel["segments"] if s["label"] == "violence")
    if n:
      self.result_lbl.configure(text=f"Result: Violence detected ({n} segments)",
                                text_color=C.DANGER)
    else:
      self.result_lbl.configure(text="Result: No violence detected", text_color=C.TEXT)
    for w in self.seg_frame.winfo_children():
      w.destroy()
    for seg in sel["segments"]:
      v = seg["label"] == "violence"
      ctk.CTkButton(
          self.seg_frame, anchor="w", fg_color="transparent", hover_color="#f3f4f6",
          text_color=C.DANGER if v else C.MUTED,
          text=f"{fmt(seg['start'])} - {fmt(seg['end'])}      "
                f"{'Violence' if v else 'Not violence'} ({round(seg['confidence'] * 100)}%)",
          command=lambda s=seg: self.player.seek(s["start"])).pack(fill="x")
    self.seg_frame.pack(fill="x", pady=(10, 0))

  def _render_history(self) -> None:
    for w in self.hist_list.winfo_children():
      w.destroy()
    self._row_lbl = {}
    if not self.items:
      ctk.CTkLabel(self.hist_list, text="No videos yet.", text_color=C.FAINT).pack(pady=8)
      return
    for it in self.items:
      on = it["id"] == self.selected_id
      row = ctk.CTkFrame(self.hist_list, fg_color="#f3f4f6" if on else "transparent",
                          corner_radius=8)
      row.pack(fill="x", pady=1)
      txt = ctk.CTkFrame(row, fg_color="transparent")
      txt.pack(side="left", fill="x", expand=True, padx=8, pady=6)
      ctk.CTkLabel(txt, text=it["name"], anchor="w", text_color=C.TEXT).pack(fill="x")
      sub = ctk.CTkLabel(txt, text=self._sub(it), anchor="w", text_color=C.MUTED,
                          font=ctk.CTkFont(size=11))
      sub.pack(fill="x")
      self._row_lbl[it["id"]] = sub
      ctk.CTkButton(row, text="Delete", width=56, fg_color="transparent",
                    text_color=C.FAINT, hover_color=C.DANGER_BG,
                    command=lambda i=it["id"]: self._remove(i)).pack(side="right", padx=4)
      for w in (row, txt, *txt.winfo_children()):
        w.bind("<Button-1>", lambda _e, i=it["id"]: self._select(i), add=True)