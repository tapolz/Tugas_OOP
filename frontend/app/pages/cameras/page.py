from __future__ import annotations

from tkinter import messagebox

import customtkinter as ctk

import config as C
import services as api
from components.common import Page, PageHeader, PillBadge, StateMessage
from pages.cameras.camera_form import MODE_LABEL, CameraForm

class CamerasPage(Page):
  def __init__(self, master):
    super().__init__(master, fg_color="transparent")
    self.grid_rowconfigure(1, weight=1)
    self.grid_columnconfigure(0, weight=1)

    top = ctk.CTkFrame(self, fg_color="transparent")
    top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 14))
    self.header = PageHeader(top, "Kamera")
    self.header.pack(side="left")
    ctk.CTkButton(
      top,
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
    ).pack(side="right")

    self.cameras: list[dict] = []
    self.body: ctk.CTkBaseClass | None = None
    self.form: CameraForm | None = None
    self.form_wrap: ctk.CTkScrollableFrame | None = None
    self.list_card: ctk.CTkFrame | None = None
    self.list_frame: ctk.CTkScrollableFrame | None = None

  def on_show(self) -> None:
    self._clear()
    self.body = StateMessage(self, "Memuat daftar kamera...")
    self.body.grid(row=1, column=0, columnspan=2, sticky="nsew")
    api.run_bg(api.list_cameras, self._loaded, self._error)

  def on_hide(self) -> None:
    pass

  def _clear(self) -> None:
    for w in (self.body, self.form_wrap, self.list_card):
      if w is not None:
        w.destroy()
    self.body = self.form = self.form_wrap = self.list_card = self.list_frame = None

  def _error(self, e: Exception) -> None:
    if not self.winfo_exists():
      return
    self._clear()
    self.header.set_sub("")
    self.body = StateMessage(
      self, str(e), title="Daftar kamera gagal dimuat", error=True, on_retry=self.on_show
    )
    self.body.grid(row=1, column=0, columnspan=2, sticky="nsew")

  def _loaded(self, cams: list[dict]) -> None:
    if not self.winfo_exists():
      return
    self._clear()
    self.cameras = cams
    self.list_card = ctk.CTkFrame(
      self, fg_color=C.CARD, border_width=1, border_color=C.BORDER, corner_radius=C.R_MD
    )
    self.list_card.grid(row=1, column=0, sticky="nsew", padx=(0, 16))
    self.list_frame = ctk.CTkScrollableFrame(self.list_card, fg_color="transparent")
    self.list_frame.pack(fill="both", expand=True, padx=14, pady=10)

    self.form_wrap = ctk.CTkScrollableFrame(self, width=380, fg_color="transparent")
    self.form_wrap.grid(row=1, column=1, sticky="ns")
    self.form = CameraForm(self.form_wrap, on_success=self._added)
    self.form.pack(fill="x")
    self._render_list()

  def _render_list(self) -> None:
    self.header.set_sub(f"{len(self.cameras)} kamera RTSP")
    lf = self.list_frame
    if lf is None:
      return
    for w in lf.winfo_children():
      w.destroy()
    if not self.cameras:
      StateMessage(
        lf,
        "Belum ada kamera RTSP. Tambahkan kamera baru melalui form di sebelah kanan.",
        title="Daftar kamera kosong",
      ).pack(fill="x")
      return
    for cam in self.cameras:
      row = ctk.CTkFrame(lf, fg_color="transparent")
      row.pack(fill="x")
      inner = ctk.CTkFrame(row, fg_color="transparent")
      inner.pack(fill="x", pady=12)

      left = ctk.CTkFrame(inner, fg_color="transparent")
      left.pack(side="left", fill="x", expand=True)
      name_row = ctk.CTkFrame(left, fg_color="transparent")
      name_row.pack(anchor="w")
      ctk.CTkLabel(
        name_row,
        text=cam["name"],
        anchor="w",
        text_color=C.TEXT,
        font=ctk.CTkFont(size=14, weight="bold"),
      ).pack(side="left")

      st = cam.get("statusText", "Standby")
      if st == "Online":
        st_lbl, st_bg, st_fg = "● Aktif", C.OK_BG, C.OK
      elif st == "Connecting":
        st_lbl, st_bg, st_fg = "● Menghubungkan", C.ACCENT_SOFT, C.ACCENT
      else:
        st_lbl, st_bg, st_fg = "● Standby", C.CARD_ALT, C.MUTED
      PillBadge(name_row, st_lbl, bg=st_bg, fg=st_fg, font_size=11).pack(side="left", padx=(8, 0))

      mode_txt = MODE_LABEL.get(cam.get("connectMode", ""), "Saat ditonton")
      ctk.CTkLabel(
        left,
        text=f"Mode: {mode_txt}",
        anchor="w",
        text_color=C.MUTED,
        font=ctk.CTkFont(size=12),
      ).pack(fill="x", pady=(3, 0))

      ctk.CTkButton(
        inner,
        text="Hapus",
        width=68,
        height=30,
        corner_radius=C.R_SM,
        fg_color="transparent",
        text_color=C.DANGER,
        hover_color=C.DANGER_BG,
        font=ctk.CTkFont(size=12, weight="bold"),
        command=lambda c=cam: self._delete(c),
      ).pack(side="right")
      ctk.CTkFrame(row, height=1, fg_color=C.BORDER).pack(fill="x")

  def _added(self, cam: dict) -> None:
    self.cameras.insert(0, cam)
    self._render_list()

  def _delete(self, cam: dict) -> None:
    if not messagebox.askyesno(
      "Hapus Kamera",
      f'Yakin ingin menghapus kamera "{cam["name"]}"?\nPenugasan pengguna ke kamera ini juga akan dihapus.',
    ):
      return

    def ok(_) -> None:
      if not self.winfo_exists():
        return
      self.cameras = [c for c in self.cameras if c["id"] != cam["id"]]
      self._render_list()

    def fail(e: Exception) -> None:
      if self.winfo_exists():
        messagebox.showerror("Gagal menghapus", str(e))

    api.run_bg(lambda: api.delete_camera(cam["id"]), ok, fail)
