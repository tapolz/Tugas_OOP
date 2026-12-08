from __future__ import annotations

import itertools
import re
from tkinter import messagebox

import customtkinter as ctk

import config as C
from widgets import Page, PageHeader, StateMessage, banner

# ---------------------------------------------------------------------------
# UI DUMMY: belum terhubung ke backend. Data hidup di memori dan hilang saat
# aplikasi ditutup. Saat API siap, ganti DUMMY_USERS dan operasi di UsersPage
# (_added / _saved / _delete) dengan pemanggilan api.py.
# ---------------------------------------------------------------------------

R = 6  # satu radius untuk semua elemen

# Prinsip: Viewer hanya melihat (dan dibatasi kamera tertentu), Operator memakai
# semua fitur pantau tanpa mengubah/menghapus, Admin bisa semuanya.
# Urutan = hierarki, dari paling tinggi ke paling rendah.
ROLES: dict[str, dict] = {
  "admin": {
    "label": "Admin",
    "desc": "Akses penuh: kamera, user, dan hapus data.",
  },
  "operator": {
    "label": "Operator",
    "desc": "Memantau semua kamera dan memakai playground. Tidak bisa mengubah atau menghapus.",
  },
  "viewer": {
    "label": "Viewer",
    "desc": "Hanya melihat live dan riwayat dari kamera yang ditugaskan.",
  },
}
ASSIGNABLE = list(ROLES)
LABEL_TO_ROLE = {v["label"]: k for k, v in ROLES.items()}

# Matriks akses: True = boleh, False = tidak, str = boleh dengan catatan.
_ALL, _ASSIGNED = "Semua kamera", "Kamera ditugaskan"
ACCESS: list[tuple[str, dict[str, bool | str]]] = [
  ("Live Detection",                 {"admin": _ALL, "operator": _ALL, "viewer": _ASSIGNED}),
  ("History: lihat",                 {"admin": _ALL, "operator": _ALL, "viewer": _ASSIGNED}),
  ("History: ekspor",                {"admin": True, "operator": True, "viewer": False}),
  ("History: hapus",                 {"admin": True, "operator": False, "viewer": False}),
  ("Video Playground",               {"admin": True, "operator": True, "viewer": False}),
  ("Cameras: lihat daftar",          {"admin": True, "operator": True, "viewer": False}),
  ("Cameras: tambah / edit / hapus", {"admin": True, "operator": False, "viewer": False}),
  ("Users: kelola akun & role",      {"admin": True, "operator": False, "viewer": False}),
]

STATUS = {"active": ("Aktif", C.OK), "inactive": ("Nonaktif", C.FAINT)}

CURRENT_USER_ID = 1  # akun yang sedang login (Admin)

DUMMY_USERS: list[dict] = [
  {"id": 1, "name": "Rina Kusuma", "email": "rina.kusuma@example.com",
   "role": "admin", "status": "active", "cameras": _ALL, "last": "Sekarang"},
  {"id": 2, "name": "Budi Santoso", "email": "budi.santoso@example.com",
   "role": "admin", "status": "active", "cameras": _ALL, "last": "Kemarin 17.40"},
  {"id": 3, "name": "Dewi Lestari", "email": "dewi.lestari@example.com",
   "role": "operator", "status": "active", "cameras": _ALL, "last": "Hari ini 08.03"},
  {"id": 4, "name": "Andi Pratama", "email": "andi.pratama@example.com",
   "role": "operator", "status": "inactive", "cameras": _ALL, "last": "3 Des 2026 14.20"},
  {"id": 5, "name": "Siti Rahma", "email": "siti.rahma@example.com",
   "role": "viewer", "status": "active", "cameras": "Lobby", "last": "6 Des 2026 11.05"},
  {"id": 6, "name": "Fajar Nugroho", "email": "fajar.nugroho@example.com",
   "role": "viewer", "status": "inactive", "cameras": "Lobby, Gedung A",
   "last": "20 Nov 2026 16.48"},
]
_ids = itertools.count(100)


def validate(v: dict[str, str], taken: set[str], role: str) -> dict[str, str]:
  e: dict[str, str] = {}
  if not v["name"]:
    e["name"] = "Nama wajib diisi."
  if not v["email"]:
    e["email"] = "Email wajib diisi."
  elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v["email"]):
    e["email"] = "Format email tidak valid."
  elif v["email"].lower() in taken:
    e["email"] = "Email sudah dipakai user lain."
  if role == "viewer" and not v["cameras"]:
    e["cameras"] = "Viewer perlu minimal satu kamera."
  return e


def text_btn(master, text: str, command, color: str, hover: str, width: int = 52):
  return ctk.CTkButton(master, text=text, width=width, height=26, corner_radius=R,
                       fg_color="transparent", text_color=color, hover_color=hover,
                       font=ctk.CTkFont(size=12), command=command)


def table_cols(f: ctk.CTkFrame, last_width: int = 110) -> None:
  """Lebar kolom dipakai bersama oleh header dan baris agar sejajar."""
  f.grid_columnconfigure(0, weight=4, minsize=200)
  f.grid_columnconfigure(1, minsize=100)
  f.grid_columnconfigure(2, minsize=90)
  f.grid_columnconfigure(3, weight=3, minsize=140)
  f.grid_columnconfigure(4, weight=2, minsize=130)
  f.grid_columnconfigure(5, minsize=last_width)


class UserForm(ctk.CTkFrame):
  """Form tambah / edit user. Mode edit aktif lewat load(user)."""

  def __init__(self, master, on_add, on_save, on_close, taken_emails):
    super().__init__(master, fg_color=C.CARD, border_width=1, border_color=C.BORDER,
                     corner_radius=R, width=340)
    self.on_add, self.on_save, self.on_close = on_add, on_save, on_close
    self.taken_emails = taken_emails
    self.editing: dict | None = None

    self.title = ctk.CTkLabel(self, text="Tambah user", anchor="w", text_color=C.TEXT,
                              font=ctk.CTkFont(size=15, weight="bold"))
    self.title.pack(fill="x", padx=16, pady=(16, 8))

    self.name = self._field("Nama", "Nama lengkap")
    self.email = self._field("Email", "nama@example.com")
    # Field kamera hanya tampil untuk Viewer (lihat _update_hint).
    self.cameras = self._field("Akses kamera", "Gedung A, Lobby", hint="Pisahkan dengan koma.")

    self.role_label = self._label("Role")
    self.role = ctk.CTkSegmentedButton(
      self, values=[ROLES[k]["label"] for k in ASSIGNABLE], corner_radius=R,
      command=self._on_role)
    self.role.set(ROLES["viewer"]["label"])
    self.role.pack(anchor="w", padx=16)
    self.role_hint = ctk.CTkLabel(self, text="", anchor="w", justify="left", wraplength=300,
                                  text_color=C.MUTED, font=ctk.CTkFont(size=11))
    self.role_hint.pack(fill="x", padx=16, pady=(4, 0))

    self._label("Status")
    self.active = ctk.CTkSwitch(self, text="Aktif", onvalue=True, offvalue=False,
                                progress_color=C.ACCENT)
    self.active.select()
    self.active.pack(anchor="w", padx=16)

    row = ctk.CTkFrame(self, fg_color="transparent")
    row.pack(fill="x", padx=16, pady=16)
    self.btn = ctk.CTkButton(row, text="Tambah", width=90, corner_radius=R,
                             fg_color=C.ACCENT, hover_color=C.ACCENT_HOVER, command=self.submit)
    self.btn.pack(side="right")
    ctk.CTkButton(row, text="Batal", width=70, corner_radius=R, fg_color="transparent",
                  text_color=C.MUTED, hover_color="#f3f4f6",
                  command=lambda: self.on_close(None)).pack(side="right", padx=(0, 6))
    self._update_hint()

  # -- helpers -------------------------------------------------------------
  def _label(self, text: str) -> ctk.CTkLabel:
    lbl = ctk.CTkLabel(self, text=text, anchor="w", text_color=C.TEXT,
                       font=ctk.CTkFont(size=12, weight="bold"))
    lbl.pack(fill="x", padx=16, pady=(10, 4))
    return lbl

  def _field(self, label: str, placeholder: str, hint: str = ""):
    wrap = ctk.CTkFrame(self, fg_color="transparent")
    wrap.pack(fill="x", padx=16, pady=4)
    ctk.CTkLabel(wrap, text=label, anchor="w", text_color=C.TEXT,
                 font=ctk.CTkFont(size=12, weight="bold")).pack(fill="x")
    entry = ctk.CTkEntry(wrap, placeholder_text=placeholder, border_color=C.BORDER,
                         fg_color="white", text_color=C.TEXT, corner_radius=R)
    entry.pack(fill="x", pady=(4, 0))
    note = ctk.CTkLabel(wrap, text=hint, anchor="w", justify="left", wraplength=300,
                        text_color=C.FAINT, font=ctk.CTkFont(size=11))
    if hint:
      note.pack(fill="x")
    entry._note, entry._hint, entry._wrap = note, hint, wrap  # type: ignore[attr-defined]
    return entry

  def _error(self, entry: ctk.CTkEntry, msg: str | None) -> None:
    entry.configure(border_color=C.DANGER if msg else C.BORDER)
    text = msg or entry._hint  # type: ignore[attr-defined]
    note = entry._note  # type: ignore[attr-defined]
    if text:
      note.configure(text=text, text_color=C.DANGER if msg else C.FAINT)
      note.pack(fill="x")
    else:
      note.pack_forget()

  def _role_key(self) -> str:
    return LABEL_TO_ROLE[self.role.get()]

  def _on_role(self, _value: str) -> None:
    # Beralih ke Viewer dari Admin/Operator: buang isian "Semua kamera".
    if self._role_key() == "viewer" and self.cameras.get().strip() == _ALL:
      self.cameras.delete(0, "end")
    self._update_hint()

  def _update_hint(self) -> None:
    role = self._role_key()
    self.role_hint.configure(text=ROLES[role]["desc"])
    wrap = self.cameras._wrap  # type: ignore[attr-defined]
    if role == "viewer":
      wrap.pack(fill="x", padx=16, pady=4, before=self.role_label)
    else:
      wrap.pack_forget()

  # -- state ---------------------------------------------------------------
  def load(self, user: dict) -> None:
    self.reset()
    self.editing = user
    self.title.configure(text="Edit user")
    self.btn.configure(text="Simpan")
    for e, val in ((self.name, user["name"]), (self.email, user["email"]),
                   (self.cameras, user["cameras"] if user["role"] == "viewer" else "")):
      e.delete(0, "end")
      e.insert(0, val)
    self.role.set(ROLES[user["role"]]["label"])
    # Akun sendiri dikunci agar tidak bisa menurunkan role / menonaktifkan diri.
    me = user["id"] == CURRENT_USER_ID
    self.role.configure(state="disabled" if me else "normal")
    if user["status"] == "active":
      self.active.select()
    else:
      self.active.deselect()
    self.active.configure(state="disabled" if me else "normal")
    self._update_hint()
    if me:
      self.role_hint.configure(text="Ini akun kamu: role dan status tidak bisa diubah.")

  def reset(self) -> None:
    self.editing = None
    self.title.configure(text="Tambah user")
    self.btn.configure(text="Tambah")
    for e in (self.name, self.email, self.cameras):
      e.delete(0, "end")
      self._error(e, None)
    self.role.configure(state="normal")
    self.role.set(ROLES["viewer"]["label"])  # default: hak paling kecil
    self.active.configure(state="normal")
    self.active.select()
    self._update_hint()

  def submit(self) -> None:
    role = self._role_key()
    v = {"name": self.name.get().strip(), "email": self.email.get().strip(),
         "cameras": self.cameras.get().strip()}
    own = self.editing["email"].lower() if self.editing else None
    errors = validate(v, self.taken_emails() - {own} if own else self.taken_emails(), role)
    self._error(self.name, errors.get("name"))
    self._error(self.email, errors.get("email"))
    self._error(self.cameras, errors.get("cameras"))
    if errors:
      return
    data = {"name": v["name"], "email": v["email"], "role": role,
            "cameras": v["cameras"] if role == "viewer" else _ALL,
            "status": "active" if self.active.get() else "inactive"}
    if self.editing:
      if self.editing["id"] == CURRENT_USER_ID:
        data["role"], data["status"] = self.editing["role"], "active"
      self.on_save(self.editing["id"], data)
      self.on_close("Perubahan disimpan.")
    else:
      self.on_add({**data, "id": next(_ids), "last": "Belum pernah"})
      self.on_close("User ditambahkan.")


class RolesView(ctk.CTkFrame):
  """Matriks akses: baris = fitur / aksi, kolom = role (urut hierarki)."""

  def __init__(self, master, counts: dict[str, int]):
    super().__init__(master, fg_color="transparent")
    ctk.CTkLabel(self, text="Hapus data (history, kamera, user) hanya untuk Admin. "
                            "Pembatasan kamera hanya berlaku untuk Viewer.",
                 anchor="w", text_color=C.MUTED, font=ctk.CTkFont(size=12)
                 ).pack(fill="x", pady=(0, 10))

    grid = ctk.CTkFrame(self, fg_color=C.CARD, border_width=1, border_color=C.BORDER,
                        corner_radius=R)
    grid.pack(fill="x")
    ncols = 1 + len(ROLES)
    grid.grid_columnconfigure(0, weight=1, minsize=240)
    for c in range(len(ROLES)):
      grid.grid_columnconfigure(1 + c, minsize=150)

    ctk.CTkLabel(grid, text="AKSES", anchor="w", text_color=C.FAINT,
                 font=ctk.CTkFont(size=10, weight="bold")
                 ).grid(row=0, column=0, sticky="w", padx=(16, 0), pady=(12, 8))
    for c, (key, r) in enumerate(ROLES.items()):
      head = ctk.CTkFrame(grid, fg_color="transparent")
      head.grid(row=0, column=1 + c, pady=(10, 8))
      ctk.CTkLabel(head, text=r["label"], text_color=C.TEXT,
                   font=ctk.CTkFont(size=13, weight="bold")).pack()
      ctk.CTkLabel(head, text=f"{counts.get(key, 0)} user", text_color=C.FAINT,
                   font=ctk.CTkFont(size=11)).pack()

    gr = 0
    for i, (label, values) in enumerate(ACCESS):
      gr = 1 + i * 2
      ctk.CTkFrame(grid, height=1, fg_color=C.BORDER).grid(
        row=gr, column=0, columnspan=ncols, sticky="ew")
      ctk.CTkLabel(grid, text=label, anchor="w", text_color=C.TEXT, font=ctk.CTkFont(size=12)
                   ).grid(row=gr + 1, column=0, sticky="w", padx=(16, 0), pady=9)
      for c, key in enumerate(ROLES):
        v = values[key]
        if isinstance(v, str):
          lbl = ctk.CTkLabel(grid, text=v, text_color=C.MUTED, font=ctk.CTkFont(size=11))
        else:
          lbl = ctk.CTkLabel(grid, text="✓" if v else "–", text_color=C.OK if v else C.FAINT,
                             font=ctk.CTkFont(size=14, weight="bold" if v else "normal"))
        lbl.grid(row=gr + 1, column=1 + c)
    ctk.CTkFrame(grid, height=4, fg_color="transparent").grid(row=gr + 2, column=0)

    ctk.CTkLabel(self, text="Matriks ini belum diberlakukan di aplikasi.", anchor="w",
                 text_color=C.FAINT, font=ctk.CTkFont(size=11)).pack(fill="x", pady=(8, 0))


class UsersPage(Page):
  def __init__(self, master):
    super().__init__(master, fg_color="transparent")
    self.grid_rowconfigure(2, weight=1)
    self.grid_columnconfigure(0, weight=1)
    self.users = [dict(u) for u in DUMMY_USERS]
    self.form_open = False
    self.flash_w: ctk.CTkBaseClass | None = None

    self.header = PageHeader(self, "Users")
    self.header.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

    self.bar = ctk.CTkFrame(self, fg_color="transparent")
    self.bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 10))
    self.tabs = ctk.CTkSegmentedButton(self.bar, values=["Daftar user", "Role & akses"],
                                       corner_radius=R, command=lambda _v: self._switch())
    self.tabs.set("Daftar user")
    self.tabs.pack(side="left")

    self.filter_bar = ctk.CTkFrame(self.bar, fg_color="transparent")
    self.filter_bar.pack(side="right")
    self.search = ctk.CTkEntry(self.filter_bar, placeholder_text="Cari nama atau email",
                               width=220, border_color=C.BORDER, fg_color="white",
                               text_color=C.TEXT, corner_radius=R)
    self.search.pack(side="left")
    self.search.bind("<KeyRelease>", lambda _e: self._render_list())
    self.role_filter = ctk.CTkOptionMenu(
      self.filter_bar, values=["Semua role"] + [r["label"] for r in ROLES.values()], width=130,
      corner_radius=R, fg_color="white", text_color=C.TEXT, button_color="#e5e7eb",
      button_hover_color="#d1d5db", dropdown_text_color=C.TEXT, dropdown_fg_color="white",
      command=lambda _v: self._render_list())
    self.role_filter.pack(side="left", padx=(8, 0))
    ctk.CTkButton(self.filter_bar, text="+ Tambah user", width=110, corner_radius=R,
                  fg_color=C.ACCENT, hover_color=C.ACCENT_HOVER,
                  command=lambda: self._open_form(None)).pack(side="left", padx=(8, 0))

    self.list_frame = ctk.CTkScrollableFrame(self, fg_color="transparent")
    self.form_wrap = ctk.CTkScrollableFrame(self, width=360, fg_color="transparent")
    self.form = UserForm(self.form_wrap, on_add=self._added, on_save=self._saved,
                         on_close=self._close_form,
                         taken_emails=lambda: {u["email"].lower() for u in self.users})
    self.form.pack(fill="x")
    self.roles_view: RolesView | None = None
    self._switch()

  def _switch(self) -> None:
    users_tab = self.tabs.get() == "Daftar user"
    self._close_form()
    self.list_frame.grid_forget()
    if self.roles_view:
      self.roles_view.destroy()
      self.roles_view = None
    if users_tab:
      self.filter_bar.pack(side="right")
      self.list_frame.grid(row=2, column=0, sticky="nsew")
      self._render_list()
    else:
      self.filter_bar.pack_forget()
      counts: dict[str, int] = {}
      for u in self.users:
        counts[u["role"]] = counts.get(u["role"], 0) + 1
      self.header.set_sub(f"{len(ROLES)} role")
      self.roles_view = RolesView(self, counts)
      self.roles_view.grid(row=2, column=0, columnspan=2, sticky="new")

  def _open_form(self, user: dict | None) -> None:
    if user:
      self.form.load(user)
    else:
      self.form.reset()
    self.form_open = True
    self.list_frame.grid_configure(padx=(0, 16))
    self.form_wrap.grid(row=2, column=1, sticky="ns")

  def _close_form(self, message: str | None = None) -> None:
    self.form.reset()
    self.form_wrap.grid_forget()
    self.form_open = False
    self.list_frame.grid_configure(padx=0)
    if message:
      self._flash(message)

  def _flash(self, text: str) -> None:
    if self.flash_w:
      self.flash_w.destroy()
    self.flash_w = banner(self.bar, text, ok=True)
    self.flash_w.pack(side="left", padx=12)
    self.after(3000, self._clear_flash)

  def _clear_flash(self) -> None:
    if self.flash_w:
      self.flash_w.destroy()
      self.flash_w = None

  def _visible(self) -> list[dict]:
    q = self.search.get().strip().lower()
    rf = self.role_filter.get()
    out = []
    for u in self.users:
      if rf != "Semua role" and ROLES[u["role"]]["label"] != rf:
        continue
      if q and q not in u["name"].lower() and q not in u["email"].lower():
        continue
      out.append(u)
    rank = {k: i for i, k in enumerate(ROLES)}
    return sorted(out, key=lambda u: (rank[u["role"]], u["name"].lower()))

  def _render_list(self) -> None:
    shown = self._visible()
    n = len(self.users)
    self.header.set_sub(f"{n} users" if len(shown) == n else f"{len(shown)} dari {n} users")
    lf = self.list_frame
    for w in lf.winfo_children():
      w.destroy()
    self._table_head(lf)
    if not shown:
      StateMessage(lf, "Tidak ada user yang cocok dengan pencarian atau filter.",
                   title="Tidak ditemukan").pack(fill="x")
      return
    for u in shown:
      self._row(lf, u)

  def _table_head(self, parent) -> None:
    head = ctk.CTkFrame(parent, fg_color="transparent")
    head.pack(fill="x", pady=(0, 4))
    table_cols(head)
    font = ctk.CTkFont(size=10, weight="bold")
    for c, t in enumerate(["NAMA", "ROLE", "STATUS", "KAMERA", "TERAKHIR AKTIF", ""]):
      ctk.CTkLabel(head, text=t, anchor="w", text_color=C.FAINT, font=font
                   ).grid(row=0, column=c, sticky="w", padx=(0, 8))
    ctk.CTkFrame(parent, height=1, fg_color=C.BORDER).pack(fill="x")

  def _row(self, parent, u: dict) -> None:
    g = ctk.CTkFrame(parent, fg_color="transparent")
    g.pack(fill="x", pady=7)
    table_cols(g)
    small = ctk.CTkFont(size=12)

    name = ctk.CTkFrame(g, fg_color="transparent")
    name.grid(row=0, column=0, sticky="w", padx=(0, 8))
    ctk.CTkLabel(name, text=u["name"], anchor="w", text_color=C.TEXT,
                 font=ctk.CTkFont(size=13, weight="bold")).pack(fill="x")
    ctk.CTkLabel(name, text=u["email"], anchor="w", text_color=C.MUTED,
                 font=ctk.CTkFont(size=11)).pack(fill="x")

    ctk.CTkLabel(g, text=ROLES[u["role"]]["label"], anchor="w", text_color=C.TEXT,
                 font=small).grid(row=0, column=1, sticky="w", padx=(0, 8))

    label, color = STATUS[u["status"]]
    st = ctk.CTkFrame(g, fg_color="transparent")
    st.grid(row=0, column=2, sticky="w", padx=(0, 8))
    ctk.CTkLabel(st, text="●", text_color=color, font=ctk.CTkFont(size=10), width=14
                 ).pack(side="left")
    ctk.CTkLabel(st, text=label, text_color=C.MUTED, font=small).pack(side="left")

    ctk.CTkLabel(g, text=u["cameras"], anchor="w", justify="left", wraplength=190,
                 text_color=C.MUTED, font=small).grid(row=0, column=3, sticky="w", padx=(0, 8))
    ctk.CTkLabel(g, text=u["last"], anchor="w", text_color=C.MUTED,
                 font=small).grid(row=0, column=4, sticky="w", padx=(0, 8))

    act = ctk.CTkFrame(g, fg_color="transparent")
    act.grid(row=0, column=5, sticky="e")
    text_btn(act, "Edit", lambda x=u: self._open_form(x), C.ACCENT, "#eef2ff").pack(side="left")
    if u["id"] != CURRENT_USER_ID:
      text_btn(act, "Hapus", lambda x=u: self._delete(x), C.MUTED, C.DANGER_BG,
               width=56).pack(side="left")
    ctk.CTkFrame(parent, height=1, fg_color=C.BORDER).pack(fill="x")

  def _added(self, user: dict) -> None:
    self.users.append(user)
    self._render_list()

  def _saved(self, uid: int, data: dict) -> None:
    for u in self.users:
      if u["id"] == uid:
        u.update(data)
    self._render_list()

  def _delete(self, user: dict) -> None:
    if not messagebox.askyesno("Hapus user", f'Yakin ingin menghapus user "{user["name"]}"?'):
      return
    self.users = [u for u in self.users if u["id"] != user["id"]]
    if self.form.editing and self.form.editing["id"] == user["id"]:
      self._close_form()
    self._render_list()

  def on_show(self) -> None:
    if self.tabs.get() == "Daftar user":
      self._render_list()