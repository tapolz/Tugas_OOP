from __future__ import annotations

import customtkinter as ctk

import config as C
from components.common import PillBadge
from pages.users.policy_ui import ACCESS, ROLES, _ALL

class RolesView(ctk.CTkFrame):

  def __init__(self, master, counts: dict[str, int]):
    super().__init__(master, fg_color="transparent")
    ctk.CTkLabel(
      self,
      text="Aturan akses ini diterapkan penuh di backend maupun antarmuka aplikasi. "
           "Pembatasan per kamera berlaku khusus untuk role User.",
      anchor="w",
      text_color=C.MUTED,
      font=ctk.CTkFont(size=12),
    ).pack(fill="x", pady=(0, 12))

    card = ctk.CTkFrame(
      self, fg_color=C.CARD, border_width=1, border_color=C.BORDER, corner_radius=C.R_MD
    )
    card.pack(anchor="w", fill="x")

    head = ctk.CTkFrame(card, fg_color=C.CARD_ALT, corner_radius=0)
    head.pack(fill="x", padx=1, pady=(1, 0))
    self._configure_cols(head)

    ctk.CTkLabel(
      head, text="FITUR & HAK AKSES", anchor="w", text_color=C.MUTED,
      font=ctk.CTkFont(size=11, weight="bold"),
    ).grid(row=0, column=0, sticky="w", padx=(18, 12), pady=12)

    for c, (key, r) in enumerate(ROLES.items()):
      cell = ctk.CTkFrame(head, fg_color="transparent")
      cell.grid(row=0, column=1 + c, padx=(8, 18 if c == len(ROLES) - 1 else 8), pady=10)
      PillBadge(cell, r["label"], bg=r["bg"], fg=r["fg"], font_size=12).pack()
      ctk.CTkLabel(
        cell, text=f"{counts.get(key, 0)} akun", text_color=C.MUTED,
        font=ctk.CTkFont(size=11),
      ).pack(pady=(2, 0))

    for i, (label, values) in enumerate(ACCESS):
      ctk.CTkFrame(card, height=1, fg_color=C.BORDER).pack(fill="x")
      row_bg = C.CARD if i % 2 == 0 else C.BG
      row = ctk.CTkFrame(card, fg_color=row_bg, corner_radius=0)
      row.pack(fill="x", padx=1)
      self._configure_cols(row)

      ctk.CTkLabel(
        row, text=label, anchor="w", text_color=C.TEXT, font=ctk.CTkFont(size=12)
      ).grid(row=0, column=0, sticky="w", padx=(18, 12), pady=10)

      for c, key in enumerate(ROLES):
        v = values[key]
        pad_r = 18 if c == len(ROLES) - 1 else 8
        if isinstance(v, str):
          PillBadge(
            row, v,
            bg=C.ACCENT_SOFT if v == _ALL else C.WARN_BG,
            fg=C.ACCENT if v == _ALL else C.WARN,
            font_size=11,
          ).grid(row=0, column=1 + c, padx=(8, pad_r), pady=8)
        else:
          ctk.CTkLabel(
            row,
            text="✓" if v else "–",
            text_color=C.OK if v else C.FAINT,
            font=ctk.CTkFont(size=15, weight="bold" if v else "normal"),
          ).grid(row=0, column=1 + c, padx=(8, pad_r), pady=8)

  @staticmethod
  def _configure_cols(f: ctk.CTkFrame) -> None:
    f.grid_columnconfigure(0, weight=2, minsize=260)
    f.grid_columnconfigure(1, weight=1, minsize=150)
    f.grid_columnconfigure(2, weight=1, minsize=150)
    f.grid_columnconfigure(3, weight=1, minsize=175)
