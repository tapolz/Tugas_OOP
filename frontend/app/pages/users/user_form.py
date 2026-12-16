from __future__ import annotations

from typing import Callable

import customtkinter as ctk

import config as C
import services as api
from components.common import PillBadge, banner
from pages.users.policy_ui import (
  LABEL_TO_ROLE,
  ROLES,
  assignable_roles_for,
  validate_user_form,
)

R = C.R_SM

class UserForm(ctk.CTkFrame):

  def __init__(self, master, on_saved: Callable[[dict, str], None], on_close: Callable[[str | None], None],
               taken_emails: Callable[[], set[str]]):
    super().__init__(
      master,
      fg_color=C.CARD,
      border_width=1,
      border_color=C.BORDER,
      corner_radius=C.R_MD,
      width=350,
    )
    self.on_saved = on_saved
    self.on_close = on_close
    self.taken_emails = taken_emails
    self.editing: dict | None = None
    self._busy = False
    self._show_pw = False
    self._cameras: list[dict] = []
    self._cam_vars: dict[str, ctk.BooleanVar] = {}
    self._err_w: ctk.CTkLabel | None = None

    self.title = ctk.CTkLabel(
      self, text="Tambah Pengguna", anchor="w", text_color=C.TEXT,
      font=ctk.CTkFont(size=16, weight="bold"),
    )
    self.title.pack(fill="x", padx=18, pady=(18, 8))

    self.name = self._field("Nama lengkap", "Contoh: Budi Santoso")
    self.email = self._field("Email", "nama@example.com")

    pw_wrap = ctk.CTkFrame(self, fg_color="transparent")
    pw_wrap.pack(fill="x", padx=18, pady=4)
    self.pw_label = ctk.CTkLabel(
      pw_wrap, text="Password", anchor="w", text_color=C.TEXT,
      font=ctk.CTkFont(size=12, weight="bold"),
    )
    self.pw_label.pack(fill="x")
    pw_row = ctk.CTkFrame(pw_wrap, fg_color="transparent")
    pw_row.pack(fill="x", pady=(4, 0))
    self.password = ctk.CTkEntry(
      pw_row, placeholder_text="Minimal 8 karakter", show="•",
      border_color=C.BORDER_STRONG, fg_color="white", text_color=C.TEXT,
      corner_radius=R, height=34,
    )
    self.password.pack(side="left", fill="x", expand=True)
    self.eye_btn = ctk.CTkButton(
      pw_row, text="Lihat", width=56, height=34, corner_radius=R,
      fg_color=C.CARD_ALT, hover_color=C.HOVER, text_color=C.TEXT_SECONDARY,
      font=ctk.CTkFont(size=12, weight="bold"), command=self._toggle_pw,
    )
    self.eye_btn.pack(side="left", padx=(6, 0))
    self.pw_note = ctk.CTkLabel(
      pw_wrap, text="Minimal 8 karakter.", anchor="w", justify="left", wraplength=300,
      text_color=C.MUTED, font=ctk.CTkFont(size=11),
    )
    self.pw_note.pack(fill="x", pady=(2, 0))
    self.password._note = self.pw_note
    self.password._hint = "Minimal 8 karakter."
    self.password.bind("<KeyRelease>", lambda _e: self._error(self.password, None), add="+")

    self.role_section = ctk.CTkFrame(self, fg_color="transparent")
    self.role_section.pack(fill="x", padx=18, pady=(8, 0))
    ctk.CTkLabel(
      self.role_section, text="Role", anchor="w", text_color=C.TEXT,
      font=ctk.CTkFont(size=12, weight="bold"),
    ).pack(fill="x", pady=(0, 4))
    self.role = ctk.CTkSegmentedButton(
      self.role_section,
      values=["User"],
      corner_radius=R,
      font=ctk.CTkFont(size=12, weight="bold"),
      command=self._on_role,
      **C.SEG_STYLE,
    )
    self.role.set("User")
    self.role.pack(anchor="w")
    self.role_hint = ctk.CTkLabel(
      self.role_section, text="", anchor="w", justify="left", wraplength=310,
      text_color=C.MUTED, font=ctk.CTkFont(size=12),
    )
    self.role_hint.pack(fill="x", pady=(4, 0))

    self.self_info = ctk.CTkFrame(
      self, fg_color=C.BG, border_width=1, border_color=C.BORDER, corner_radius=R
    )
    info_row = ctk.CTkFrame(self.self_info, fg_color="transparent")
    info_row.pack(fill="x", padx=12, pady=(10, 4))
    ctk.CTkLabel(
      info_row, text="Role:", text_color=C.MUTED, font=ctk.CTkFont(size=12, weight="bold")
    ).pack(side="left")
    self.self_role_badge = PillBadge(info_row, "Admin", bg=C.ACCENT_SOFT, fg=C.ACCENT, font_size=11)
    self.self_role_badge.pack(side="left", padx=(6, 14))
    ctk.CTkLabel(
      info_row, text="Status:", text_color=C.MUTED, font=ctk.CTkFont(size=12, weight="bold")
    ).pack(side="left")
    self.self_status_badge = PillBadge(info_row, "● Aktif", bg=C.OK_BG, fg=C.OK, font_size=11)
    self.self_status_badge.pack(side="left", padx=(6, 0))
    ctk.CTkLabel(
      self.self_info,
      text="Role dan status akun Anda sendiri tidak dapat diubah.",
      anchor="w",
      justify="left",
      wraplength=295,
      text_color=C.MUTED,
      font=ctk.CTkFont(size=11),
    ).pack(fill="x", padx=12, pady=(2, 10))

    self.cam_section = ctk.CTkFrame(self, fg_color="transparent")
    ctk.CTkLabel(
      self.cam_section, text="Akses Kamera", anchor="w", text_color=C.TEXT,
      font=ctk.CTkFont(size=12, weight="bold"),
    ).pack(fill="x", pady=(10, 2))
    ctk.CTkLabel(
      self.cam_section, text="Pilih kamera yang boleh dilihat akun User ini.",
      anchor="w", text_color=C.MUTED, font=ctk.CTkFont(size=11),
    ).pack(fill="x", pady=(0, 6))
    self.cam_list_box = ctk.CTkFrame(
      self.cam_section, fg_color=C.BG, border_width=1, border_color=C.BORDER,
      corner_radius=R,
    )
    self.cam_list_box.pack(fill="x")

    self.status_section = ctk.CTkFrame(self, fg_color="transparent")
    ctk.CTkLabel(
      self.status_section, text="Status Akun", anchor="w", text_color=C.TEXT,
      font=ctk.CTkFont(size=12, weight="bold"),
    ).pack(fill="x", pady=(10, 4))
    self.active = ctk.CTkSwitch(
      self.status_section, text="Akun aktif", onvalue=True, offvalue=False,
      progress_color=C.ACCENT,
    )
    self.active.select()
    self.active.pack(anchor="w")

    self.footer_row = ctk.CTkFrame(self, fg_color="transparent")
    self.footer_row.pack(fill="x", padx=18, pady=18)
    self.btn = ctk.CTkButton(
      self.footer_row, text="Tambah Pengguna", width=134, height=36, corner_radius=R,
      fg_color=C.ACCENT, hover_color=C.ACCENT_HOVER,
      font=ctk.CTkFont(size=13, weight="bold"), command=self.submit,
    )
    self.btn.pack(side="right")
    self.cancel_btn = ctk.CTkButton(
      self.footer_row, text="Batal", width=72, height=36, corner_radius=R,
      fg_color="transparent", text_color=C.MUTED, hover_color=C.HOVER,
      command=lambda: self.on_close(None),
    )
    self.cancel_btn.pack(side="right", padx=(0, 8))

    self._update_role_ui()

  def set_cameras(self, cameras: list[dict]) -> None:
    self._cameras = list(cameras)
    selected = {cid for cid, var in self._cam_vars.items() if var.get()}
    self._rebuild_camera_checks(selected)

  def _rebuild_camera_checks(self, selected: set[str]) -> None:
    for w in self.cam_list_box.winfo_children():
      w.destroy()
    self._cam_vars = {}
    if not self._cameras:
      ctk.CTkLabel(
        self.cam_list_box, text="Belum ada kamera tersedia.",
        text_color=C.MUTED, font=ctk.CTkFont(size=12),
      ).pack(anchor="w", padx=10, pady=8)
      return
    for cam in self._cameras:
      cid = cam["id"]
      var = ctk.BooleanVar(value=cid in selected)
      self._cam_vars[cid] = var
      label = "Kamera Lokal" if cam.get("isLocal") else cam["name"]
      cb = ctk.CTkCheckBox(
        self.cam_list_box,
        text=label,
        variable=var,
        checkbox_width=18,
        checkbox_height=18,
        fg_color=C.ACCENT,
        hover_color=C.ACCENT_HOVER,
        text_color=C.TEXT,
        font=ctk.CTkFont(size=12),
      )
      cb.pack(anchor="w", padx=10, pady=5)

  def _field(self, label: str, placeholder: str, hint: str = ""):
    wrap = ctk.CTkFrame(self, fg_color="transparent")
    wrap.pack(fill="x", padx=18, pady=4)
    ctk.CTkLabel(
      wrap, text=label, anchor="w", text_color=C.TEXT,
      font=ctk.CTkFont(size=12, weight="bold"),
    ).pack(fill="x")
    entry = ctk.CTkEntry(
      wrap, placeholder_text=placeholder, border_color=C.BORDER_STRONG,
      fg_color="white", text_color=C.TEXT, corner_radius=R, height=34,
    )
    entry.pack(fill="x", pady=(4, 0))
    note = ctk.CTkLabel(
      wrap, text=hint, anchor="w", justify="left", wraplength=300,
      text_color=C.MUTED, font=ctk.CTkFont(size=11),
    )
    if hint:
      note.pack(fill="x", pady=(2, 0))
    entry._note, entry._hint, entry._wrap = note, hint, wrap
    entry.bind("<KeyRelease>", lambda _e, en=entry: self._error(en, None), add="+")
    return entry

  def _toggle_pw(self) -> None:
    self._show_pw = not self._show_pw
    self.password.configure(show="" if self._show_pw else "•")
    self.eye_btn.configure(text="Tutup" if self._show_pw else "Lihat")

  def _show_banner(self, text: str | None) -> None:
    if self._err_w:
      self._err_w.destroy()
      self._err_w = None
    if text:
      self._err_w = banner(self, text)
      self._err_w.configure(wraplength=300)
      self._err_w.pack(fill="x", padx=18, pady=(0, 8), before=self.name._wrap)

  def _error(self, entry: ctk.CTkEntry, msg: str | None) -> None:
    entry.configure(border_color=C.DANGER if msg else C.BORDER_STRONG)
    text = msg or entry._hint
    note = entry._note
    if text:
      note.configure(text=text, text_color=C.DANGER if msg else C.MUTED)
      note.pack(fill="x", pady=(2, 0))
    else:
      note.pack_forget()

  def _role_key(self) -> str:
    return LABEL_TO_ROLE.get(self.role.get(), "user")

  def _on_role(self, _val: str) -> None:
    self._update_role_ui()

  def _update_role_ui(self) -> None:
    actor = api.get_current_user()
    is_self = bool(self.editing and actor and self.editing["id"] == actor["id"])
    if is_self:
      self.role_section.pack_forget()
      self.cam_section.pack_forget()
      self.status_section.pack_forget()
      self.self_info.pack(fill="x", padx=18, pady=(12, 0), before=self.footer_row)
      return

    self.self_info.pack_forget()
    if not self.role_section.winfo_ismapped():
      anchor = self.status_section if self.status_section.winfo_ismapped() else self.footer_row
      self.role_section.pack(fill="x", padx=18, pady=(8, 0), before=anchor)

    role = self._role_key()
    self.role_hint.configure(text=ROLES.get(role, {}).get("desc", ""))
    if role == "user":
      anchor = self.status_section if self.status_section.winfo_ismapped() else self.footer_row
      self.cam_section.pack(fill="x", padx=18, before=anchor)
    else:
      self.cam_section.pack_forget()

  def _set_busy(self, busy: bool) -> None:
    self._busy = busy
    st = "disabled" if busy else "normal"
    self.btn.configure(
      state=st,
      text="Menyimpan..." if busy else ("Simpan Perubahan" if self.editing else "Tambah Pengguna"),
    )
    self.cancel_btn.configure(state=st)
    self.name.configure(state=st)
    self.email.configure(state=st)
    self.password.configure(state=st)

  def reset(self) -> None:
    self.editing = None
    self._show_banner(None)
    self.title.configure(text="Tambah Pengguna Baru")
    self.btn.configure(text="Tambah Pengguna")
    self.pw_label.configure(text="Password")
    self.password.configure(placeholder_text="Minimal 8 karakter")
    self.password._hint = "Minimal 8 karakter."
    for e in (self.name, self.email, self.password):
      e.configure(state="normal")
      e.delete(0, "end")
      self._error(e, None)

    actor = api.get_current_user()
    roles = assignable_roles_for(actor) or ["user"]
    self.role.configure(values=[ROLES[k]["label"] for k in roles], state="normal")
    self.role.set(ROLES["user"]["label"])
    self._rebuild_camera_checks(set())
    self.status_section.pack_forget()
    self.self_info.pack_forget()
    self.active.configure(state="normal")
    self.active.select()
    self._update_role_ui()

  def load(self, user: dict) -> None:
    self.reset()
    self.editing = dict(user)
    actor = api.get_current_user()
    is_self = bool(actor and user["id"] == actor["id"])

    self.title.configure(text="Profil Saya" if is_self else "Edit Pengguna")
    self.btn.configure(text="Simpan Perubahan")
    self.pw_label.configure(text="Password baru (opsional)")
    self.password.configure(placeholder_text="Kosongkan jika tidak diubah")
    self.password._hint = "Kosongkan jika tidak ingin mengganti password."
    self._error(self.password, None)

    self.name.insert(0, user["name"])
    self.email.insert(0, user["email"])

    if is_self:
      r_info = ROLES.get(user["role"], ROLES["user"])
      self.self_role_badge.set_style(r_info["label"], bg=r_info["bg"], fg=r_info["fg"])
      active = bool(user.get("isActive", True))
      self.self_status_badge.set_style(
        "● Aktif" if active else "● Nonaktif",
        bg=C.OK_BG if active else C.CARD_ALT,
        fg=C.OK if active else C.MUTED,
      )
    else:
      roles = assignable_roles_for(actor)
      if user["role"] not in roles:
        roles = [user["role"]] + roles
      self.role.configure(
        values=[ROLES[k]["label"] for k in roles],
        state="normal" if len(roles) > 1 else "disabled",
      )
      self.role.set(ROLES[user["role"]]["label"])

      self.status_section.pack(fill="x", padx=18, before=self.footer_row)
      if user.get("isActive", True):
        self.active.select()
      else:
        self.active.deselect()
      self.active.configure(state="normal")
      self._rebuild_camera_checks(set(user.get("cameraIds") or []))

    self._update_role_ui()

  def submit(self) -> None:
    if self._busy:
      return
    self._show_banner(None)
    is_edit = self.editing is not None
    v = {
      "name": self.name.get().strip(),
      "email": self.email.get().strip(),
      "password": self.password.get(),
    }
    own = self.editing["email"].lower() if self.editing else None
    taken = self.taken_emails()
    if own:
      taken = taken - {own}
    errors = validate_user_form(v, taken, is_edit=is_edit)
    self._error(self.name, errors.get("name"))
    self._error(self.email, errors.get("email"))
    self._error(self.password, errors.get("password"))
    if errors:
      return

    role = self._role_key()
    selected_cams = sorted(cid for cid, var in self._cam_vars.items() if var.get())
    actor = api.get_current_user()
    is_self = bool(self.editing and actor and self.editing["id"] == actor["id"])

    self._set_busy(True)

    if not is_edit:
      def do_create() -> dict:
        created = api.create_user({
          "name": v["name"],
          "email": v["email"],
          "password": v["password"],
          "role": role,
        })
        if role == "user" and selected_cams:
          created = api.assign_user_cameras(created["id"], selected_cams)
        return created

      api.run_bg(
        do_create,
        lambda u: self._done(u, "Pengguna berhasil ditambahkan."),
        self._fail,
      )
    else:
      assert self.editing is not None
      uid = self.editing["id"]
      orig = self.editing
      patch: dict = {}
      if v["name"] != orig["name"]:
        patch["name"] = v["name"]
      if v["email"].lower() != orig["email"].lower():
        patch["email"] = v["email"]
      if v["password"]:
        patch["password"] = v["password"]
      if not is_self:
        if role != orig["role"]:
          patch["role"] = role
        new_active = bool(self.active.get())
        if new_active != bool(orig.get("isActive", True)):
          patch["isActive"] = new_active

      orig_cams = sorted(orig.get("cameraIds") or [])
      need_cam_update = (not is_self) and role == "user" and (selected_cams != orig_cams)

      def do_update() -> dict:
        updated = api.update_user(uid, patch) if patch else dict(orig)
        if need_cam_update:
          updated = api.assign_user_cameras(uid, selected_cams)
        return updated

      api.run_bg(
        do_update,
        lambda u: self._done(u, "Perubahan pengguna disimpan."),
        self._fail,
      )

  def _done(self, user: dict, msg: str) -> None:
    if not self.winfo_exists():
      return
    self._set_busy(False)
    self.on_saved(user, msg)

  def _fail(self, e: Exception) -> None:
    if not self.winfo_exists():
      return
    self._set_busy(False)
    self._show_banner(str(e))
