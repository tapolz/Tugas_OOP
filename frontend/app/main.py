from __future__ import annotations

import sys
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image

import services as api
import config as C
from pages.cameras import CamerasPage
from pages.history import HistoryPage
from pages.live import LivePage
from pages.login import LoginView
from pages.playground import PlaygroundPage
from pages.users import ROLES, UsersPage
from components.common import Page, PillBadge
from components.formatters import initials

ASSETS = Path(__file__).parent / "assets"

MENUS: list[tuple[str, str, str, type[Page], str]] = [
  ("live", "Deteksi Langsung", "◉", LivePage, "view_live"),
  ("history", "Riwayat & Statistik", "◷", HistoryPage, "view_history"),
  ("playground", "Uji Video", "▶", PlaygroundPage, "use_playground"),
  ("cameras", "Kamera", "▣", CamerasPage, "manage_cameras"),
  ("users", "Pengguna", "◎", UsersPage, "manage_users"),
]


class App(ctk.CTk):
  def __init__(self):
    super().__init__()
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")
    self.title("Deteksi Kekerasan")
    self.geometry("1360x820")
    self.minsize(1040, 680)
    self.configure(fg_color=C.BG)
    self.grid_columnconfigure(0, weight=1)
    self.grid_rowconfigure(0, weight=1)

    self.shell: ctk.CTkFrame | None = None
    self.login_view: LoginView | None = None
    self.splash: ctk.CTkFrame | None = None
    self.pages: dict[str, Page] = {}
    self.nav: dict[str, ctk.CTkButton] = {}
    self.current: str | None = None
    self._logo_imgs: list[ctk.CTkImage] = []
    self._profile_name: ctk.CTkLabel | None = None
    self._profile_avatar: ctk.CTkLabel | None = None
    self._profile_role: PillBadge | None = None

    api.set_unauthorized_handler(self._on_session_expired)
    api.pump(self)
    self.protocol("WM_DELETE_WINDOW", self._close)

    self._bootstrap_session()

  def _clear_root(self) -> None:
    if self.current and self.current in self.pages:
      self.pages[self.current].on_hide()
    self.current = None
    self.pages = {}
    self.nav = {}
    for w in (self.shell, self.login_view, self.splash):
      if w is not None and w.winfo_exists():
        w.destroy()
    self.shell = self.login_view = self.splash = None

  def _bootstrap_session(self) -> None:
    saved = api.load_saved_token()
    if not saved:
      self._show_login()
      return

    self._clear_root()
    self.splash = ctk.CTkFrame(self, fg_color=C.BG)
    self.splash.grid(row=0, column=0, sticky="nsew")
    ctk.CTkLabel(
      self.splash,
      text="Memulihkan sesi...",
      text_color=C.MUTED,
      font=ctk.CTkFont(size=14, weight="bold"),
    ).place(relx=0.5, rely=0.5, anchor="center")

    api.set_session(saved, None, remember=False)

    def ok(user: dict) -> None:
      if not self.winfo_exists():
        return
      api.set_session(saved, user, remember=False)
      self._show_shell(user)

    def fail(_e: Exception) -> None:
      if not self.winfo_exists():
        return
      api.set_session(None, None)
      self._show_login()

    api.run_bg(api.fetch_me, ok, fail)

  def _show_login(self, notice: str | None = None) -> None:
    self._clear_root()
    self.login_view = LoginView(self, on_login=self._show_shell, notice=notice)
    self.login_view.grid(row=0, column=0, sticky="nsew")

  def _on_session_expired(self, msg: str) -> None:
    if not self.winfo_exists():
      return
    api.set_session(None, None)
    if self.login_view is None:
      self._show_login(notice=msg or "Sesi Anda telah berakhir. Silakan masuk kembali.")

  def _logout(self) -> None:
    if not messagebox.askyesno("Keluar", "Yakin ingin keluar dari akun ini?"):
      return
    api.run_bg(api.logout, lambda _: self._show_login(), lambda _: self._show_login())

  def _show_shell(self, user: dict) -> None:
    self._clear_root()
    self.shell = ctk.CTkFrame(self, fg_color=C.BG)
    self.shell.grid(row=0, column=0, sticky="nsew")
    self.shell.grid_columnconfigure(2, weight=1)
    self.shell.grid_rowconfigure(0, weight=1)

    self._build_sidebar(self.shell, user)

    ctk.CTkFrame(self.shell, width=1, fg_color=C.BORDER, corner_radius=0).grid(
      row=0, column=1, sticky="ns"
    )

    self.content = ctk.CTkFrame(self.shell, fg_color="transparent")
    self.content.grid(row=0, column=2, sticky="nsew", padx=26, pady=20)
    self.content.grid_rowconfigure(0, weight=1)
    self.content.grid_columnconfigure(0, weight=1)

    perms = set(user.get("permissions") or [])
    first_key = next((k for k, _l, _ic, _cls, p in MENUS if p in perms), "live")
    self.show(first_key)

  def _build_sidebar(self, parent: ctk.CTkFrame, user: dict) -> None:
    side = ctk.CTkFrame(parent, width=264, fg_color=C.SIDEBAR_BG, corner_radius=0)
    side.grid(row=0, column=0, sticky="nsw")
    side.grid_propagate(False)
    side.grid_columnconfigure(0, weight=1)
    side.grid_rowconfigure(1, weight=1)

    logos = ctk.CTkFrame(side, fg_color=C.BG, corner_radius=C.R_MD)
    logos.grid(row=0, column=0, sticky="ew", padx=18, pady=(18, 16))
    inner = ctk.CTkFrame(logos, fg_color="transparent")
    inner.pack(pady=10)
    self._logo_imgs = []
    seen_second = False
    for name, h in (("logo1.png", 42), ("logo2_.png", 36), ("logo2.png", 36)):
      if name == "logo2.png" and seen_second:
        continue
      path = ASSETS / name
      if not path.exists():
        continue
      if name.startswith("logo2"):
        seen_second = True
      im = Image.open(path)
      img = ctk.CTkImage(light_image=im, size=(int(im.width * h / im.height), h))
      if self._logo_imgs:
        ctk.CTkFrame(inner, width=1, height=26, fg_color=C.BORDER).pack(side="left", padx=12)
      ctk.CTkLabel(inner, image=img, text="").pack(side="left")
      self._logo_imgs.append(img)

    nav_box = ctk.CTkFrame(side, fg_color="transparent")
    nav_box.grid(row=1, column=0, sticky="nsew", padx=16)

    ctk.CTkLabel(
      nav_box,
      text="MENU UTAMA",
      anchor="w",
      text_color=C.MUTED,
      font=ctk.CTkFont(size=11, weight="bold"),
    ).pack(fill="x", padx=6, pady=(0, 6))

    perms = set(user.get("permissions") or [])
    self.nav = {}
    for key, label, icon, _cls, req_perm in MENUS:
      if req_perm not in perms:
        continue
      btn = ctk.CTkButton(
        nav_box,
        text=f"  {icon}   {label}",
        anchor="w",
        height=42,
        corner_radius=C.R_MD,
        fg_color="transparent",
        text_color=C.TEXT_SECONDARY,
        hover_color=C.HOVER,
        font=ctk.CTkFont(size=13, weight="bold"),
        command=lambda k=key: self.show(k),
      )
      btn.pack(fill="x", pady=3)
      self.nav[key] = btn

    footer = ctk.CTkFrame(side, fg_color="transparent")
    footer.grid(row=2, column=0, sticky="ew", padx=16, pady=(8, 16))
    ctk.CTkFrame(footer, height=1, fg_color=C.BORDER).pack(fill="x", pady=(0, 10))

    profile = ctk.CTkFrame(footer, fg_color=C.BG, corner_radius=C.R_MD)
    profile.pack(fill="x")
    prow = ctk.CTkFrame(profile, fg_color="transparent")
    prow.pack(fill="x", padx=10, pady=10)

    r_info = ROLES.get(user.get("role", "user"), ROLES["user"])
    self._profile_avatar = ctk.CTkLabel(
      prow,
      text=initials(user.get("name", "?")),
      width=36,
      height=36,
      corner_radius=18,
      fg_color=r_info["bg"],
      text_color=r_info["fg"],
      font=ctk.CTkFont(size=12, weight="bold"),
    )
    self._profile_avatar.pack(side="left", padx=(0, 10))

    pmeta = ctk.CTkFrame(prow, fg_color="transparent")
    pmeta.pack(side="left", fill="x", expand=True)
    self._profile_name = ctk.CTkLabel(
      pmeta,
      text=user.get("name", ""),
      anchor="w",
      text_color=C.TEXT,
      font=ctk.CTkFont(size=13, weight="bold"),
    )
    self._profile_name.pack(fill="x")
    self._profile_role = PillBadge(
      pmeta, r_info["label"], bg=r_info["bg"], fg=r_info["fg"], font_size=11
    )
    self._profile_role.pack(anchor="w", pady=(2, 0))

    actions = ctk.CTkFrame(footer, fg_color="transparent")
    actions.pack(fill="x", pady=(8, 0))
    if "manage_users" in perms:
      ctk.CTkButton(
        actions,
        text="Profil",
        height=34,
        corner_radius=C.R_SM,
        fg_color="white",
        border_width=1,
        border_color=C.BORDER_STRONG,
        text_color=C.TEXT_SECONDARY,
        hover_color=C.HOVER,
        font=ctk.CTkFont(size=12, weight="bold"),
        command=self._open_my_profile,
      ).pack(side="left", fill="x", expand=True, padx=(0, 6))
    ctk.CTkButton(
      actions,
      text="Keluar",
      height=34,
      corner_radius=C.R_SM,
      fg_color=C.DANGER_BG,
      text_color=C.DANGER,
      hover_color=C.DANGER_BORDER,
      font=ctk.CTkFont(size=12, weight="bold"),
      command=self._logout,
    ).pack(side="left", fill="x", expand=True)

  def _on_profile_updated(self, user: dict) -> None:
    if self._profile_name and self._profile_name.winfo_exists():
      self._profile_name.configure(text=user.get("name", ""))
    if self._profile_avatar and self._profile_avatar.winfo_exists():
      self._profile_avatar.configure(text=initials(user.get("name", "?")))

  def _open_my_profile(self) -> None:
    if "users" not in self.nav:
      return
    self.show("users")
    page = self.pages.get("users")
    if isinstance(page, UsersPage):
      self.after(250, page.open_self_profile)

  def show(self, key: str) -> None:
    if key == self.current or key not in self.nav:
      return
    if self.current and self.current in self.pages:
      self.pages[self.current].on_hide()
      self.pages[self.current].grid_forget()
      self.nav[self.current].configure(fg_color="transparent", text_color=C.TEXT_SECONDARY)
    if key not in self.pages:
      cls = next(c for k, _l, _ic, c, _p in MENUS if k == key)
      if cls is UsersPage:
        self.pages[key] = UsersPage(self.content, on_profile_updated=self._on_profile_updated)
      else:
        self.pages[key] = cls(self.content)
    self.pages[key].grid(row=0, column=0, sticky="nsew")
    self.nav[key].configure(fg_color=C.ACCENT_SOFT, text_color=C.ACCENT)
    self.current = key
    self.pages[key].on_show()

  def _close(self) -> None:
    if self.current and self.current in self.pages:
      self.pages[self.current].on_hide()
    self.destroy()
    sys.exit(0)


if __name__ == "__main__":
  App().mainloop()
