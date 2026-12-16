from __future__ import annotations

import re

import config as C

ROLES: dict[str, dict] = {
  "super_admin": {
    "label": "Super Admin",
    "level": 3,
    "bg": C.PURPLE_BG,
    "fg": C.PURPLE,
    "desc": "Akses penuh termasuk mengelola akun Admin dan User.",
  },
  "admin": {
    "label": "Admin",
    "level": 2,
    "bg": C.ACCENT_SOFT,
    "fg": C.ACCENT,
    "desc": "Mengelola kamera, uji video, hapus riwayat, serta mengelola akun User.",
  },
  "user": {
    "label": "User",
    "level": 1,
    "bg": C.CARD_ALT,
    "fg": C.TEXT_SECONDARY,
    "desc": "Memantau deteksi langsung, riwayat, statistik, dan ekspor klip dari kamera yang ditugaskan.",
  },
}
LABEL_TO_ROLE = {v["label"]: k for k, v in ROLES.items()}

_ALL, _ASSIGNED = "Semua kamera", "Kamera ditugaskan"
ACCESS: list[tuple[str, dict[str, bool | str]]] = [
  ("Deteksi Langsung & Grafik Real-Time", {"super_admin": _ALL, "admin": _ALL, "user": _ASSIGNED}),
  ("Riwayat & Statistik Histogram",       {"super_admin": _ALL, "admin": _ALL, "user": _ASSIGNED}),
  ("Riwayat: unduh / ekspor klip",        {"super_admin": True, "admin": True, "user": True}),
  ("Riwayat: hapus kejadian",             {"super_admin": True, "admin": True, "user": False}),
  ("Uji Video",                           {"super_admin": True, "admin": True, "user": False}),
  ("Kamera: tambah / hapus kamera",       {"super_admin": True, "admin": True, "user": False}),
  ("Pengguna: kelola User & akses kamera",{"super_admin": True, "admin": True, "user": False}),
  ("Pengguna: kelola akun Admin",         {"super_admin": True, "admin": False, "user": False}),
]


def role_level(role: str) -> int:
  return ROLES.get(role, {}).get("level", 0)


def can_manage_target(actor: dict | None, target: dict) -> bool:
  if not actor or not actor.get("isActive", True):
    return False
  if target.get("role") == "super_admin":
    return False
  return role_level(actor.get("role", "")) > role_level(target.get("role", ""))


def can_edit_target(actor: dict | None, target: dict) -> bool:
  if not actor:
    return False
  return actor.get("id") == target.get("id") or can_manage_target(actor, target)


def assignable_roles_for(actor: dict | None) -> list[str]:
  if not actor:
    return []
  r = actor.get("role")
  if r == "super_admin":
    return ["admin", "user"]
  if r == "admin":
    return ["user"]
  return []


def validate_user_form(
  v: dict[str, str],
  taken_emails: set[str],
  *,
  is_edit: bool,
) -> dict[str, str]:
  e: dict[str, str] = {}
  if not v["name"]:
    e["name"] = "Nama wajib diisi."
  elif len(v["name"]) > 100:
    e["name"] = "Nama maksimal 100 karakter."

  if not v["email"]:
    e["email"] = "Email wajib diisi."
  elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v["email"]):
    e["email"] = "Format email tidak valid."
  elif v["email"].lower() in taken_emails:
    e["email"] = "Email sudah dipakai akun lain."

  pw = v.get("password", "")
  if not is_edit:
    if not pw:
      e["password"] = "Password wajib diisi."
    elif len(pw) < 8:
      e["password"] = "Password minimal 8 karakter."
  elif pw and len(pw) < 8:
    e["password"] = "Password baru minimal 8 karakter."
  return e
