from __future__ import annotations

import re

import customtkinter as ctk

import config as C
import services as api
from components.common import banner

MODE_LABEL = {"while_watched": "Saat ditonton", "always": "Selalu aktif"}
MODE_HINT = {
  "while_watched": "Menarik stream hanya saat ada pengguna yang memantau.",
  "always": "Menarik stream terus-menerus di latar belakang untuk deteksi & rekaman.",
}


def slugify_path(name: str) -> str:
  s = re.sub(r"[^A-Za-z0-9_-]+", "-", name.strip().lower())
  return s.strip("-_")


def validate(values: dict[str, str]) -> dict[str, str]:
  e: dict[str, str] = {}
  if not values["name"]:
    e["name"] = "Nama kamera wajib diisi."
  p = values["pathName"]
  if not p:
    e["pathName"] = "Path name wajib diisi."
  elif not re.fullmatch(r"[A-Za-z0-9_-]+", p):
    e["pathName"] = "Hanya huruf, angka, '-', dan '_' yang diperbolehkan."
  h = values["host"]
  if not h:
    e["host"] = "Host / IP wajib diisi."
  elif not re.fullmatch(r"[A-Za-z0-9.-]+", h):
    e["host"] = "Alamat IP atau domain tidak valid."
  port = values["port"]
  if not port:
    e["port"] = "Port wajib diisi."
  elif not (port.isdigit() and 1 <= int(port) <= 65535):
    e["port"] = "Port harus berupa angka 1–65535."
  if not values["stream"]:
    e["stream"] = "Nama stream wajib diisi."
  return e


class Field(ctk.CTkFrame):
  def __init__(self, master, label: str, placeholder: str = "", required=False, show=None,
               hint: str = "", with_toggle: bool = False):
    super().__init__(master, fg_color="transparent")
    self._show_secret = False
    self._is_secret = bool(show)
    ctk.CTkLabel(
      self,
      text=label + (" *" if required else ""),
      anchor="w",
      text_color=C.TEXT,
      font=ctk.CTkFont(size=12, weight="bold"),
    ).pack(fill="x")

    if with_toggle:
      row = ctk.CTkFrame(self, fg_color="transparent")
      row.pack(fill="x", pady=(4, 0))
      self.entry = ctk.CTkEntry(
        row,
        placeholder_text=placeholder,
        show=show,
        height=34,
        corner_radius=C.R_SM,
        border_color=C.BORDER_STRONG,
        fg_color="white",
        text_color=C.TEXT,
      )
      self.entry.pack(side="left", fill="x", expand=True)
      self._eye = ctk.CTkButton(
        row,
        text="Lihat",
        width=52,
        height=34,
        corner_radius=C.R_SM,
        fg_color=C.CARD_ALT,
        hover_color=C.HOVER,
        text_color=C.TEXT_SECONDARY,
        font=ctk.CTkFont(size=11, weight="bold"),
        command=self._toggle,
      )
      self._eye.pack(side="left", padx=(4, 0))
    else:
      self.entry = ctk.CTkEntry(
        self,
        placeholder_text=placeholder,
        show=show,
        height=34,
        corner_radius=C.R_SM,
        border_color=C.BORDER_STRONG,
        fg_color="white",
        text_color=C.TEXT,
      )
      self.entry.pack(fill="x", pady=(4, 0))

    self.note = ctk.CTkLabel(
      self, text=hint, anchor="w", justify="left", wraplength=300,
      text_color=C.MUTED, font=ctk.CTkFont(size=11),
    )
    if hint:
      self.note.pack(fill="x", pady=(2, 0))
    self._hint = hint
    self.entry.bind("<KeyRelease>", lambda _e: self.set_error(None), add="+")

  def _toggle(self) -> None:
    self._show_secret = not self._show_secret
    self.entry.configure(show="" if self._show_secret else "•")
    self._eye.configure(text="Tutup" if self._show_secret else "Lihat")

  def get(self) -> str:
    return self.entry.get().strip()

  def set(self, val: str) -> None:
    self.entry.delete(0, "end")
    if val:
      self.entry.insert(0, val)

  def clear(self) -> None:
    self.entry.delete(0, "end")
    self.set_error(None)

  def set_error(self, msg: str | None) -> None:
    self.entry.configure(border_color=C.DANGER if msg else C.BORDER_STRONG)
    text = msg or self._hint
    if text:
      self.note.configure(text=text, text_color=C.DANGER if msg else C.MUTED)
      self.note.pack(fill="x", pady=(2, 0))
    else:
      self.note.pack_forget()

  def set_enabled(self, on: bool) -> None:
    self.entry.configure(state="normal" if on else "disabled")


class CameraForm(ctk.CTkFrame):
  def __init__(self, master, on_success):
    super().__init__(
      master,
      fg_color=C.CARD,
      border_width=1,
      border_color=C.BORDER,
      corner_radius=C.R_MD,
      width=360,
    )
    self.on_success = on_success
    self._path_manual = False
    self.msg: ctk.CTkLabel | None = None

    self.title_lbl = ctk.CTkLabel(
      self,
      text="Tambah Kamera RTSP",
      anchor="w",
      text_color=C.TEXT,
      font=ctk.CTkFont(size=16, weight="bold"),
    )
    self.title_lbl.pack(fill="x", padx=18, pady=(18, 8))

    self.f_name = Field(self, "Nama Kamera", "Contoh: Lobby Utama", required=True)
    self.f_path = Field(
      self,
      "Path Name",
      "lobby-utama",
      required=True,
      hint="Terisi otomatis dari nama kamera. Tidak dapat diubah nanti.",
    )
    self.f_host = Field(self, "Host / IP", "192.168.1.80", required=True)
    for f in (self.f_name, self.f_path, self.f_host):
      f.pack(fill="x", padx=18, pady=4)

    self.f_name.entry.bind("<KeyRelease>", self._on_name_change, add="+")
    self.f_path.entry.bind("<KeyRelease>", self._on_path_manual, add="+")

    row = ctk.CTkFrame(self, fg_color="transparent")
    row.pack(fill="x", padx=18)
    row.grid_columnconfigure((0, 1), weight=1, uniform="a")
    self.f_port = Field(row, "Port", "554", required=True)
    self.f_port.set("554")
    self.f_stream = Field(row, "Stream", "stream1", required=True)
    self.f_port.grid(row=0, column=0, sticky="ew", padx=(0, 6), pady=4)
    self.f_stream.grid(row=0, column=1, sticky="ew", padx=(6, 0), pady=4)
    self.f_user = Field(row, "Username", "opsional")
    self.f_pass = Field(row, "Password", "opsional", show="•", with_toggle=True)
    self.f_user.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=4)
    self.f_pass.grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=4)

    ctk.CTkLabel(
      self,
      text="Mode Koneksi",
      anchor="w",
      text_color=C.TEXT,
      font=ctk.CTkFont(size=12, weight="bold"),
    ).pack(fill="x", padx=18, pady=(10, 4))
    self.mode = ctk.CTkSegmentedButton(
      self,
      values=list(MODE_LABEL.values()),
      corner_radius=C.R_SM,
      font=ctk.CTkFont(size=12, weight="bold"),
      command=lambda _v: self._update_hint(),
      **C.SEG_STYLE,
    )
    self.mode.set(MODE_LABEL["while_watched"])
    self.mode.pack(anchor="w", padx=18)
    self.hint = ctk.CTkLabel(
      self,
      text=MODE_HINT["while_watched"],
      anchor="w",
      justify="left",
      wraplength=310,
      text_color=C.MUTED,
      font=ctk.CTkFont(size=12),
    )
    self.hint.pack(fill="x", padx=18, pady=(6, 0))

    self.btn = ctk.CTkButton(
      self,
      text="Tambah Kamera",
      width=144,
      height=36,
      corner_radius=C.R_SM,
      fg_color=C.ACCENT,
      hover_color=C.ACCENT_HOVER,
      font=ctk.CTkFont(size=13, weight="bold"),
      command=self.submit,
    )
    self.btn.pack(anchor="e", padx=18, pady=18)
    self._fields = [
      self.f_name,
      self.f_path,
      self.f_host,
      self.f_port,
      self.f_stream,
      self.f_user,
      self.f_pass,
    ]

  def _on_name_change(self, _e=None) -> None:
    if not self._path_manual:
      self.f_path.set(slugify_path(self.f_name.get()))

  def _on_path_manual(self, _e=None) -> None:
    self._path_manual = bool(self.f_path.get())

  def _mode_key(self) -> str:
    label = self.mode.get()
    return next(k for k, v in MODE_LABEL.items() if v == label)

  def _update_hint(self) -> None:
    self.hint.configure(text=MODE_HINT[self._mode_key()])

  def _show(self, text: str | None, ok: bool = False) -> None:
    if self.msg:
      self.msg.destroy()
      self.msg = None
    if text:
      self.msg = banner(self, text, ok=ok)
      self.msg.configure(wraplength=310)
      self.msg.pack(fill="x", padx=18, pady=(0, 8), before=self.f_name)

  def _busy(self, on: bool) -> None:
    self.btn.configure(
      state="disabled" if on else "normal",
      text="Menyimpan..." if on else "Tambah Kamera",
    )
    for f in self._fields:
      f.set_enabled(not on)

  def submit(self) -> None:
    self._show(None)
    v = {
      k: f.get()
      for k, f in (
        ("name", self.f_name),
        ("pathName", self.f_path),
        ("host", self.f_host),
        ("port", self.f_port),
        ("stream", self.f_stream),
      )
    }
    errors = validate(v)
    for key, f in (
      ("name", self.f_name),
      ("pathName", self.f_path),
      ("host", self.f_host),
      ("port", self.f_port),
      ("stream", self.f_stream),
    ):
      f.set_error(errors.get(key))
    if errors:
      return
    payload = {**v, "port": int(v["port"]), "connectMode": self._mode_key()}
    if self.f_user.get():
      payload["username"] = self.f_user.get()
    if self.f_pass.entry.get():
      payload["password"] = self.f_pass.entry.get()
    self._busy(True)
    api.run_bg(lambda: api.create_camera(payload), self._ok, self._fail)

  def _ok(self, cam: dict) -> None:
    if not self.winfo_exists():
      return
    self._busy(False)
    for f in self._fields:
      f.clear()
    self._path_manual = False
    self.f_port.set("554")
    self._show("Kamera berhasil ditambahkan.", ok=True)
    self.after(3000, lambda: self._show(None) if self.winfo_exists() else None)
    self.on_success(cam)

  def _fail(self, e: Exception) -> None:
    if not self.winfo_exists():
      return
    self._busy(False)
    self._show(str(e))
