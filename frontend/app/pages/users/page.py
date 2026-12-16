from __future__ import annotations

from tkinter import messagebox
from typing import Callable

import customtkinter as ctk

import config as C
import services as api
from components.common import KpiCard, Page, PageHeader, PillBadge, StateMessage, banner
from components.formatters import fmt_relative_date, initials
from pages.users.policy_ui import (
  ROLES,
  assignable_roles_for,
  can_edit_target,
  can_manage_target,
  role_level,
)
from pages.users.roles_view import RolesView
from pages.users.user_form import UserForm

R = C.R_SM

def text_btn(master, text: str, command, color: str, hover: str, width: int = 56):
  return ctk.CTkButton(
    master,
    text=text,
    width=width,
    height=28,
    corner_radius=R,
    fg_color="transparent",
    text_color=color,
    hover_color=hover,
    font=ctk.CTkFont(size=12, weight="bold"),
    command=command,
  )


def table_cols(f: ctk.CTkFrame, last_width: int = 124) -> None:
  f.grid_columnconfigure(0, weight=4, minsize=210)
  f.grid_columnconfigure(1, minsize=114)
  f.grid_columnconfigure(2, minsize=96)
  f.grid_columnconfigure(3, weight=3, minsize=150)
  f.grid_columnconfigure(4, weight=2, minsize=130)
  f.grid_columnconfigure(5, minsize=last_width)


class UsersPage(Page):
  def __init__(self, master, on_profile_updated: Callable[[dict], None] | None = None):
    super().__init__(master, fg_color="transparent")
    self.on_profile_updated = on_profile_updated
    self.grid_rowconfigure(3, weight=1)
    self.grid_columnconfigure(0, weight=1)

    self.users: list[dict] = []
    self.cameras: list[dict] = []
    self.cam_names: dict[str, str] = {C.LOCAL_CAMERA_ID: "Kamera Lokal"}
    self.form_open = False
    self.flash_w: ctk.CTkBaseClass | None = None
    self._gen = 0

    top = ctk.CTkFrame(self, fg_color="transparent")
    top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
    self.header = PageHeader(top, "Pengguna")
    self.header.pack(side="left")
    ctk.CTkButton(
      top, text="Muat ulang", width=96, height=32, corner_radius=R,
      fg_color="white", text_color=C.TEXT_SECONDARY, border_width=1,
      border_color=C.BORDER_STRONG, hover_color=C.HOVER,
      font=ctk.CTkFont(size=12, weight="bold"), command=self.on_show,
    ).pack(side="right")

    kpi_row = ctk.CTkFrame(self, fg_color="transparent")
    kpi_row.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 14))
    kpi_row.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="ukpi")
    self.kpi_total = KpiCard(kpi_row, "TOTAL AKUN", "–", "Semua role")
    self.kpi_active = KpiCard(kpi_row, "AKUN AKTIF", "–", "Dapat masuk", accent=C.OK)
    self.kpi_admin = KpiCard(kpi_row, "ADMIN & SUPER ADMIN", "–", "Akses semua kamera", accent=C.ACCENT)
    self.kpi_user = KpiCard(kpi_row, "AKUN USER", "–", "Akses per kamera")
    for idx, card in enumerate((self.kpi_total, self.kpi_active, self.kpi_admin, self.kpi_user)):
      card.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 6, 0 if idx == 3 else 6))

    self.bar = ctk.CTkFrame(self, fg_color="transparent")
    self.bar.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, 12))
    self.tabs = ctk.CTkSegmentedButton(
      self.bar,
      values=["Daftar Pengguna", "Role & Akses"],
      corner_radius=R,
      font=ctk.CTkFont(size=12, weight="bold"),
      command=lambda _v: self._switch(),
      **C.SEG_STYLE,
    )
    self.tabs.set("Daftar Pengguna")
    self.tabs.pack(side="left")

    self.filter_bar = ctk.CTkFrame(self.bar, fg_color="transparent")
    self.filter_bar.pack(side="right")
    self.search = ctk.CTkEntry(
      self.filter_bar,
      placeholder_text="Cari nama atau email...",
      width=210,
      height=34,
      border_color=C.BORDER_STRONG,
      fg_color="white",
      text_color=C.TEXT,
      corner_radius=R,
    )
    self.search.pack(side="left")
    self.search.bind("<KeyRelease>", lambda _e: self._render_list())

    self.role_filter = ctk.CTkOptionMenu(
      self.filter_bar,
      values=["Semua role"] + [r["label"] for r in ROLES.values()],
      width=130,
      height=34,
      corner_radius=R,
      fg_color="white",
      text_color=C.TEXT,
      button_color=C.BORDER,
      button_hover_color=C.BORDER_STRONG,
      dropdown_text_color=C.TEXT,
      dropdown_fg_color="white",
      command=lambda _v: self._render_list(),
    )
    self.role_filter.pack(side="left", padx=(8, 0))

    self.status_filter = ctk.CTkOptionMenu(
      self.filter_bar,
      values=["Semua status", "Aktif", "Nonaktif"],
      width=120,
      height=34,
      corner_radius=R,
      fg_color="white",
      text_color=C.TEXT,
      button_color=C.BORDER,
      button_hover_color=C.BORDER_STRONG,
      dropdown_text_color=C.TEXT,
      dropdown_fg_color="white",
      command=lambda _v: self._render_list(),
    )
    self.status_filter.pack(side="left", padx=(8, 0))

    self.add_btn = ctk.CTkButton(
      self.filter_bar,
      text="+ Tambah Pengguna",
      width=142,
      height=34,
      corner_radius=R,
      fg_color=C.ACCENT,
      hover_color=C.ACCENT_HOVER,
      font=ctk.CTkFont(size=12, weight="bold"),
      command=lambda: self._open_form(None),
    )
    self.add_btn.pack(side="left", padx=(8, 0))

    self.state_holder = ctk.CTkFrame(self, fg_color="transparent")
    self.list_card = ctk.CTkFrame(
      self, fg_color=C.CARD, border_width=1, border_color=C.BORDER, corner_radius=C.R_MD
    )
    self.list_frame = ctk.CTkScrollableFrame(self.list_card, fg_color="transparent")
    self.list_frame.pack(fill="both", expand=True, padx=14, pady=10)

    self.form_wrap = ctk.CTkScrollableFrame(self, width=370, fg_color="transparent")
    self.form = UserForm(
      self.form_wrap,
      on_saved=self._on_form_saved,
      on_close=self._close_form,
      taken_emails=lambda: {u["email"].lower() for u in self.users},
    )
    self.form.pack(fill="x")
    self.roles_view: RolesView | None = None

  def on_show(self) -> None:
    self._gen += 1
    gen = self._gen
    self._close_form()
    self._show_state("Memuat data pengguna dan kamera...")

    def load_all() -> tuple[list[dict], list[dict]]:
      users = api.list_users()
      cams = api.list_cameras(include_local=True)
      return users, cams

    def ok(res: tuple[list[dict], list[dict]]) -> None:
      if gen != self._gen or not self.winfo_exists():
        return
      users, cams = res
      self.users = users
      self.cameras = cams
      self.cam_names = {
        C.LOCAL_CAMERA_ID: "Kamera Lokal",
        **{c["id"]: ("Kamera Lokal" if c.get("isLocal") else c["name"]) for c in cams},
      }
      self.form.set_cameras(cams)
      self._update_kpis()
      self._switch()

    def fail(e: Exception) -> None:
      if gen != self._gen or not self.winfo_exists():
        return
      self.header.set_sub("")
      self._show_state(str(e), title="Gagal memuat daftar pengguna", error=True, on_retry=self.on_show)

    api.run_bg(load_all, ok, fail)

  def open_self_profile(self) -> None:
    me = api.get_current_user()
    if not me:
      return
    self.tabs.set("Daftar Pengguna")
    match = next((u for u in self.users if u["id"] == me["id"]), None)
    if match:
      self._switch()
      self._open_form(match)

  def _show_state(self, text: str, *, title: str | None = None, error: bool = False, on_retry=None) -> None:
    self.list_card.grid_forget()
    self.form_wrap.grid_forget()
    if self.roles_view:
      self.roles_view.destroy()
      self.roles_view = None
    for w in self.state_holder.winfo_children():
      w.destroy()
    StateMessage(self.state_holder, text, title=title, error=error, on_retry=on_retry).pack(fill="both", expand=True)
    self.state_holder.grid(row=3, column=0, columnspan=2, sticky="nsew")

  def _update_kpis(self) -> None:
    total = len(self.users)
    active = sum(1 for u in self.users if u.get("isActive", True))
    inactive = total - active
    admins = sum(1 for u in self.users if u.get("role") in ("admin", "super_admin"))
    regular = sum(1 for u in self.users if u.get("role") == "user")
    self.kpi_total.set(str(total), f"{inactive} nonaktif" if inactive else "Semua aktif")
    self.kpi_active.set(str(active), f"{round(active / total * 100) if total else 0}% dari total")
    self.kpi_admin.set(str(admins), "Akses semua kamera")
    self.kpi_user.set(str(regular), "Akses per kamera")

  def _switch(self) -> None:
    users_tab = self.tabs.get() == "Daftar Pengguna"
    self._close_form()
    self.state_holder.grid_forget()
    self.list_card.grid_forget()
    if self.roles_view:
      self.roles_view.destroy()
      self.roles_view = None

    actor = api.get_current_user()
    can_create = bool(assignable_roles_for(actor))
    self.add_btn.configure(state="normal" if can_create else "disabled")

    if users_tab:
      self.filter_bar.pack(side="right")
      self.list_card.grid(row=3, column=0, sticky="nsew")
      self._render_list()
    else:
      self.filter_bar.pack_forget()
      counts: dict[str, int] = {}
      for u in self.users:
        counts[u["role"]] = counts.get(u["role"], 0) + 1
      self.header.set_sub(f"{len(ROLES)} tingkatan role")
      self.roles_view = RolesView(self, counts)
      self.roles_view.grid(row=3, column=0, columnspan=2, sticky="new")

  def _open_form(self, user: dict | None) -> None:
    if user:
      self.form.load(user)
    else:
      self.form.reset()
    self.form_open = True
    self.list_card.grid_configure(padx=(0, 16))
    self.form_wrap.grid(row=3, column=1, sticky="ns")

  def _close_form(self, message: str | None = None) -> None:
    self.form_wrap.grid_forget()
    self.form_open = False
    self.list_card.grid_configure(padx=0)
    if message:
      self._flash(message)

  def _flash(self, text: str, *, ok: bool = True) -> None:
    if self.flash_w:
      self.flash_w.destroy()
    self.flash_w = banner(self.bar, text, ok=ok)
    self.flash_w.pack(side="left", padx=12)
    self.after(3500, self._clear_flash)

  def _clear_flash(self) -> None:
    if self.flash_w and self.flash_w.winfo_exists():
      self.flash_w.destroy()
    self.flash_w = None

  def _camera_summary(self, u: dict) -> tuple[str, str]:
    if u.get("role") in ("super_admin", "admin"):
      return "Semua kamera", C.MUTED
    ids = u.get("cameraIds") or []
    if not ids:
      return "Belum ditugaskan", C.WARN
    names = [self.cam_names.get(cid, cid[:8]) for cid in ids]
    return ", ".join(names), C.TEXT_SECONDARY

  def _visible(self) -> list[dict]:
    q = self.search.get().strip().lower()
    rf = self.role_filter.get()
    sf = self.status_filter.get()
    out = []
    for u in self.users:
      role_info = ROLES.get(u["role"], ROLES["user"])
      if rf != "Semua role" and role_info["label"] != rf:
        continue
      active = bool(u.get("isActive", True))
      if sf == "Aktif" and not active:
        continue
      if sf == "Nonaktif" and active:
        continue
      if q and q not in u["name"].lower() and q not in u["email"].lower():
        continue
      out.append(u)
    return sorted(out, key=lambda u: (-role_level(u["role"]), u["name"].lower()))

  def _render_list(self) -> None:
    shown = self._visible()
    n = len(self.users)
    self.header.set_sub(f"{n} akun" if len(shown) == n else f"{len(shown)} dari {n} akun")
    lf = self.list_frame
    for w in lf.winfo_children():
      w.destroy()
    self._table_head(lf)
    if not shown:
      StateMessage(
        lf,
        "Tidak ada pengguna yang cocok dengan pencarian atau filter.",
        title="Tidak ditemukan",
      ).pack(fill="x")
      return
    for u in shown:
      self._row(lf, u)

  def _table_head(self, parent) -> None:
    head = ctk.CTkFrame(parent, fg_color="transparent")
    head.pack(fill="x", pady=(2, 6))
    table_cols(head)
    font = ctk.CTkFont(size=11, weight="bold")
    for c, t in enumerate(["PENGGUNA", "ROLE", "STATUS", "AKSES KAMERA", "TERAKHIR AKTIF", "AKSI"]):
      ctk.CTkLabel(
        head, text=t, anchor="e" if c == 5 else "w", text_color=C.MUTED, font=font
      ).grid(row=0, column=c, sticky="e" if c == 5 else "w", padx=(0, 8))
    ctk.CTkFrame(parent, height=1, fg_color=C.BORDER).pack(fill="x")

  def _row(self, parent, u: dict) -> None:
    actor = api.get_current_user()
    is_self = bool(actor and actor["id"] == u["id"])
    r_info = ROLES.get(u["role"], ROLES["user"])

    g = ctk.CTkFrame(parent, fg_color="transparent")
    g.pack(fill="x", pady=8)
    table_cols(g)
    small = ctk.CTkFont(size=12)

    user_cell = ctk.CTkFrame(g, fg_color="transparent")
    user_cell.grid(row=0, column=0, sticky="w", padx=(0, 8))
    avatar = ctk.CTkLabel(
      user_cell,
      text=initials(u["name"]),
      width=34,
      height=34,
      corner_radius=17,
      fg_color=r_info["bg"],
      text_color=r_info["fg"],
      font=ctk.CTkFont(size=12, weight="bold"),
    )
    avatar.pack(side="left", padx=(0, 10))
    info = ctk.CTkFrame(user_cell, fg_color="transparent")
    info.pack(side="left")
    name_row = ctk.CTkFrame(info, fg_color="transparent")
    name_row.pack(anchor="w")
    ctk.CTkLabel(
      name_row, text=u["name"], anchor="w", text_color=C.TEXT,
      font=ctk.CTkFont(size=13, weight="bold"),
    ).pack(side="left")
    if is_self:
      PillBadge(name_row, "Anda", bg=C.ACCENT_SOFT, fg=C.ACCENT, font_size=10).pack(side="left", padx=(6, 0))
    ctk.CTkLabel(
      info, text=u["email"], anchor="w", text_color=C.MUTED,
      font=ctk.CTkFont(size=12),
    ).pack(anchor="w")

    PillBadge(g, r_info["label"], bg=r_info["bg"], fg=r_info["fg"], font_size=11).grid(
      row=0, column=1, sticky="w", padx=(0, 8)
    )

    active = bool(u.get("isActive", True))
    PillBadge(
      g,
      "● Aktif" if active else "● Nonaktif",
      bg=C.OK_BG if active else C.CARD_ALT,
      fg=C.OK if active else C.MUTED,
      font_size=11,
    ).grid(row=0, column=2, sticky="w", padx=(0, 8))

    cam_txt, cam_color = self._camera_summary(u)
    ctk.CTkLabel(
      g, text=cam_txt, anchor="w", justify="left", wraplength=190,
      text_color=cam_color, font=small,
    ).grid(row=0, column=3, sticky="w", padx=(0, 8))

    ctk.CTkLabel(
      g, text=fmt_relative_date(u.get("lastActive")), anchor="w",
      text_color=C.MUTED, font=small,
    ).grid(row=0, column=4, sticky="w", padx=(0, 8))

    act = ctk.CTkFrame(g, fg_color="transparent")
    act.grid(row=0, column=5, sticky="e")
    if can_edit_target(actor, u):
      text_btn(act, "Edit", lambda x=u: self._open_form(x), C.ACCENT, C.ACCENT_SOFT).pack(side="left")
    if can_manage_target(actor, u):
      text_btn(act, "Hapus", lambda x=u: self._delete(x), C.DANGER, C.DANGER_BG, width=56).pack(side="left")
    if not can_edit_target(actor, u) and not can_manage_target(actor, u):
      ctk.CTkLabel(act, text="Terkunci", text_color=C.MUTED, font=ctk.CTkFont(size=12)).pack(side="right", padx=6)

    ctk.CTkFrame(parent, height=1, fg_color=C.BORDER).pack(fill="x")

  def _on_form_saved(self, user: dict, msg: str) -> None:
    idx = next((i for i, u in enumerate(self.users) if u["id"] == user["id"]), None)
    if idx is not None:
      self.users[idx] = user
    else:
      self.users.append(user)

    me = api.get_current_user()
    if me and me["id"] == user["id"]:
      api.set_current_user(user)
      if self.on_profile_updated:
        self.on_profile_updated(user)

    self._update_kpis()
    self._close_form(msg)
    self._render_list()

  def _delete(self, user: dict) -> None:
    if not messagebox.askyesno(
      "Hapus Pengguna",
      f'Yakin ingin menghapus akun "{user["name"]}" ({user["email"]})?\n'
      "Semua sesi masuk pengguna ini akan segera dicabut.",
    ):
      return

    def ok(_res) -> None:
      if not self.winfo_exists():
        return
      self.users = [u for u in self.users if u["id"] != user["id"]]
      if self.form.editing and self.form.editing["id"] == user["id"]:
        self._close_form()
      self._update_kpis()
      self._render_list()
      self._flash(f'Pengguna "{user["name"]}" dihapus.')

    def fail(e: Exception) -> None:
      if self.winfo_exists():
        messagebox.showerror("Gagal menghapus pengguna", str(e))

    api.run_bg(lambda: api.delete_user(user["id"]), ok, fail)
