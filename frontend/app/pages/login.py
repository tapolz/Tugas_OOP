from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

import customtkinter as ctk
from PIL import Image

import services as api
import config as C
from components.common import PillBadge, banner

ASSETS = Path(__file__).parent.parent / "assets"


def _load_logos(parent) -> list[ctk.CTkImage]:
  imgs: list[ctk.CTkImage] = []
  candidates = [("logo1.png", 44), ("logo2_.png", 38), ("logo2.png", 38)]
  seen_second = False
  for name, h in candidates:
    if name == "logo2.png" and seen_second:
      continue
    path = ASSETS / name
    if not path.exists():
      continue
    if name.startswith("logo2"):
      seen_second = True
    im = Image.open(path)
    img = ctk.CTkImage(light_image=im, size=(int(im.width * h / im.height), h))
    if imgs:
      ctk.CTkFrame(parent, width=1, height=28, fg_color=C.BORDER).pack(side="left", padx=12)
    ctk.CTkLabel(parent, image=img, text="").pack(side="left")
    imgs.append(img)
  return imgs


class LoginView(ctk.CTkFrame):

  def __init__(self, master, on_login: Callable[[dict], None], notice: str | None = None):
    super().__init__(master, fg_color=C.BG)
    self.on_login = on_login
    self._busy = False
    self._show_pw = False
    self._msg_w: ctk.CTkLabel | None = None

    self.grid_rowconfigure(0, weight=1)
    self.grid_columnconfigure(0, weight=1)

    center = ctk.CTkFrame(self, fg_color="transparent")
    center.grid(row=0, column=0)

    card = ctk.CTkFrame(
      center,
      fg_color=C.CARD,
      border_width=1,
      border_color=C.BORDER,
      corner_radius=C.R_LG,
    )
    card.pack(padx=24, pady=24)
    ctk.CTkFrame(card, width=372, height=1, fg_color="transparent").pack(padx=28)

    logo_bar = ctk.CTkFrame(card, fg_color=C.BG, corner_radius=C.R_MD)
    logo_bar.pack(fill="x", padx=28, pady=(24, 16))
    logo_inner = ctk.CTkFrame(logo_bar, fg_color="transparent")
    logo_inner.pack(pady=12)
    self._logos = _load_logos(logo_inner)

    ctk.CTkLabel(
      card,
      text="Masuk ke Aplikasi",
      anchor="w",
      text_color=C.TEXT,
      font=ctk.CTkFont(size=20, weight="bold"),
    ).pack(fill="x", padx=28)
    ctk.CTkLabel(
      card,
      text="Pantau kamera secara langsung, riwayat kejadian, dan statistik deteksi.",
      anchor="w",
      justify="left",
      wraplength=368,
      text_color=C.MUTED,
      font=ctk.CTkFont(size=12),
    ).pack(fill="x", padx=28, pady=(2, 10))

    status_row = ctk.CTkFrame(card, fg_color="transparent")
    status_row.pack(fill="x", padx=28, pady=(0, 8))
    self.srv_badge = PillBadge(status_row, "● Memeriksa server...", bg=C.CARD_ALT, fg=C.MUTED)
    self.srv_badge.pack(side="left")

    self.email_lbl = ctk.CTkLabel(
      card, text="Email", anchor="w", text_color=C.TEXT,
      font=ctk.CTkFont(size=12, weight="bold"),
    )
    self.email_lbl.pack(fill="x", padx=28, pady=(8, 4))

    self.email = ctk.CTkEntry(
      card,
      height=38,
      placeholder_text="contoh@email.com",
      fg_color="white",
      border_color=C.BORDER_STRONG,
      text_color=C.TEXT,
      corner_radius=C.R_SM,
    )
    self.email.pack(fill="x", padx=28)
    self.email_err = ctk.CTkLabel(
      card, text="", anchor="w", text_color=C.DANGER, font=ctk.CTkFont(size=12)
    )

    self.pw_lbl = ctk.CTkLabel(
      card, text="Password", anchor="w", text_color=C.TEXT,
      font=ctk.CTkFont(size=12, weight="bold"),
    )
    self.pw_lbl.pack(fill="x", padx=28, pady=(12, 4))
    pw_row = ctk.CTkFrame(card, fg_color="transparent")
    pw_row.pack(fill="x", padx=28)
    self.password = ctk.CTkEntry(
      pw_row,
      height=38,
      placeholder_text="Masukkan password",
      show="•",
      fg_color="white",
      border_color=C.BORDER_STRONG,
      text_color=C.TEXT,
      corner_radius=C.R_SM,
    )
    self.password.pack(side="left", fill="x", expand=True)
    self.eye_btn = ctk.CTkButton(
      pw_row,
      text="Lihat",
      width=64,
      height=38,
      corner_radius=C.R_SM,
      fg_color=C.CARD_ALT,
      hover_color=C.HOVER,
      text_color=C.TEXT_SECONDARY,
      font=ctk.CTkFont(size=12, weight="bold"),
      command=self._toggle_pw,
    )
    self.eye_btn.pack(side="left", padx=(6, 0))
    self.pw_err = ctk.CTkLabel(
      card, text="", anchor="w", text_color=C.DANGER, font=ctk.CTkFont(size=12)
    )

    self.remember = ctk.CTkCheckBox(
      card,
      text="Ingat sesi saya di perangkat ini",
      text_color=C.MUTED,
      font=ctk.CTkFont(size=12),
      checkbox_width=18,
      checkbox_height=18,
      fg_color=C.ACCENT,
      hover_color=C.ACCENT_HOVER,
    )
    self.remember.deselect()
    self.remember.pack(anchor="w", padx=28, pady=(14, 14))

    self._card = card
    self.btn = ctk.CTkButton(
      card,
      text="Masuk",
      height=40,
      corner_radius=C.R_SM,
      fg_color=C.ACCENT,
      hover_color=C.ACCENT_HOVER,
      font=ctk.CTkFont(size=14, weight="bold"),
      command=self.submit,
    )
    self.btn.pack(fill="x", padx=28)

    ctk.CTkLabel(
      card,
      text="Hubungi Admin jika akun nonaktif atau lupa password.",
      text_color=C.MUTED,
      font=ctk.CTkFont(size=12),
    ).pack(pady=(14, 22))

    if notice:
      self._show_msg(notice, warn=True)

    self.email.bind("<KeyRelease>", lambda _e: self._set_field_err(self.email, self.email_err, None))
    self.password.bind("<KeyRelease>", lambda _e: self._set_field_err(self.password, self.pw_err, None))
    self.email.bind("<Return>", self._on_email_enter)
    self.password.bind("<Return>", lambda _e: self.submit())
    self.after(100, self.email.focus_set)
    self._check_server()

  def _on_email_enter(self, _e=None) -> None:
    if self.password.get():
      self.submit()
    else:
      self.password.focus_set()

  def _set_field_err(self, entry: ctk.CTkEntry, lbl: ctk.CTkLabel, msg: str | None) -> None:
    entry.configure(border_color=C.DANGER if msg else C.BORDER_STRONG)
    if msg:
      lbl.configure(text=msg)
      target = self.pw_lbl if entry is self.email else self.remember
      lbl.pack(fill="x", padx=28, pady=(3, 0), before=target)
    else:
      lbl.pack_forget()

  def _check_server(self) -> None:
    def done(ok: bool) -> None:
      if not self.winfo_exists():
        return
      if ok:
        self.srv_badge.set_style("● Server terhubung", bg=C.OK_BG, fg=C.OK)
      else:
        self.srv_badge.set_style("● Server tidak terjangkau", bg=C.DANGER_BG, fg=C.DANGER)

    api.run_bg(api.health_check, done, lambda _e: done(False))

  def _toggle_pw(self) -> None:
    self._show_pw = not self._show_pw
    self.password.configure(show="" if self._show_pw else "•")
    self.eye_btn.configure(text="Sembunyi" if self._show_pw else "Lihat")

  def _show_msg(self, text: str | None, *, ok: bool = False, warn: bool = False) -> None:
    if self._msg_w:
      self._msg_w.destroy()
      self._msg_w = None
    if text:
      self._msg_w = banner(self._card, text, ok=ok, warn=warn)
      self._msg_w.configure(wraplength=348)
      self._msg_w.pack(fill="x", padx=28, pady=(0, 10), before=self.btn)

  def _set_busy(self, busy: bool) -> None:
    self._busy = busy
    state = "disabled" if busy else "normal"
    self.email.configure(state=state)
    self.password.configure(state=state)
    self.btn.configure(state=state, text="Memproses..." if busy else "Masuk")

  def submit(self) -> None:
    if self._busy:
      return
    email = self.email.get().strip()
    pw = self.password.get()

    email_err = None
    if not email:
      email_err = "Email wajib diisi."
    elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
      email_err = "Format email tidak valid."
    pw_err = "Password wajib diisi." if not pw else None

    self._set_field_err(self.email, self.email_err, email_err)
    self._set_field_err(self.password, self.pw_err, pw_err)
    if email_err or pw_err:
      (self.email if email_err else self.password).focus_set()
      return

    self._show_msg(None)
    self._set_busy(True)

    def ok(data: dict) -> None:
      if not self.winfo_exists():
        return
      self._set_busy(False)
      api.set_session(data["token"], data["user"], remember=bool(self.remember.get()))
      self.on_login(data["user"])

    def fail(e: Exception) -> None:
      if not self.winfo_exists():
        return
      self._set_busy(False)
      self._show_msg(str(e))
      self.password.focus_set()

    api.run_bg(lambda: api.login(email, pw), ok, fail)
