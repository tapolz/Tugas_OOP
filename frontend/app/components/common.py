from __future__ import annotations

import customtkinter as ctk

import config as C

class PageHeader(ctk.CTkFrame):
  def __init__(self, master, title: str, subtitle: str = ""):
    super().__init__(master, fg_color="transparent")
    row = ctk.CTkFrame(self, fg_color="transparent")
    row.pack(anchor="w")
    ctk.CTkLabel(
      row, text=title, font=ctk.CTkFont(size=24, weight="bold"), text_color=C.TEXT
    ).pack(side="left")
    self.sub = ctk.CTkLabel(
      row,
      text=subtitle,
      text_color=C.MUTED,
      font=ctk.CTkFont(size=13, weight="bold"),
    )
    self.sub.pack(side="left", padx=(12, 0), pady=(5, 0))

  def set_sub(self, text: str) -> None:
    self.sub.configure(text=text)


class PillBadge(ctk.CTkLabel):

  def __init__(self, master, text: str, *, bg: str = C.CARD_ALT, fg: str = C.TEXT_SECONDARY,
               font_size: int = 12, bold: bool = True, **kw):
    super().__init__(
      master,
      text=text,
      fg_color=bg,
      text_color=fg,
      corner_radius=999,
      padx=10,
      pady=3,
      font=ctk.CTkFont(size=font_size, weight="bold" if bold else "normal"),
      **kw,
    )

  def set_style(self, text: str, *, bg: str, fg: str) -> None:
    self.configure(text=text, fg_color=bg, text_color=fg)


class KpiCard(ctk.CTkFrame):

  def __init__(self, master, title: str, value: str = "–", sub: str = "",
               accent: str = C.TEXT):
    super().__init__(
      master,
      fg_color=C.CARD,
      border_width=1,
      border_color=C.BORDER,
      corner_radius=C.R_MD,
    )
    ctk.CTkLabel(
      self, text=title, anchor="w", text_color=C.MUTED,
      font=ctk.CTkFont(size=11, weight="bold"),
    ).pack(fill="x", padx=14, pady=(12, 2))
    self.val_lbl = ctk.CTkLabel(
      self, text=value, anchor="w", text_color=accent,
      font=ctk.CTkFont(size=22, weight="bold"),
    )
    self.val_lbl.pack(fill="x", padx=14)
    self.sub_lbl = ctk.CTkLabel(
      self, text=sub, anchor="w", text_color=C.MUTED,
      font=ctk.CTkFont(size=12),
    )
    self.sub_lbl.pack(fill="x", padx=14, pady=(2, 12))

  def set(self, value: str, sub: str = "", accent: str | None = None) -> None:
    kw = {"text": value}
    if accent is not None:
      kw["text_color"] = accent
    self.val_lbl.configure(**kw)
    self.sub_lbl.configure(text=sub)


class StateMessage(ctk.CTkFrame):
  def __init__(self, master, text: str, *, title: str | None = None, error: bool = False,
               on_retry=None):
    super().__init__(master, fg_color="transparent")
    box = ctk.CTkFrame(self, fg_color="transparent")
    box.pack(pady=32)
    if title:
      ctk.CTkLabel(
        box,
        text=title,
        font=ctk.CTkFont(size=16, weight="bold"),
        text_color=C.DANGER if error else C.TEXT,
      ).pack(pady=(0, 6))
    ctk.CTkLabel(
      box,
      text=text,
      text_color=C.DANGER if error else C.MUTED,
      wraplength=540,
      justify="center",
      font=ctk.CTkFont(size=13),
    ).pack(pady=(0, 12))
    if on_retry:
      ctk.CTkButton(
        box,
        text="Coba lagi",
        width=120,
        height=34,
        corner_radius=C.R_SM,
        fg_color=C.ACCENT,
        hover_color=C.ACCENT_HOVER,
        command=on_retry,
      ).pack()


def banner(master, text: str, ok: bool = False, warn: bool = False) -> ctk.CTkLabel:
  if ok:
    bg, fg = C.OK_BG, C.OK
  elif warn:
    bg, fg = C.WARN_BG, C.WARN
  else:
    bg, fg = C.DANGER_BG, C.DANGER
  return ctk.CTkLabel(
    master,
    text=text,
    anchor="w",
    justify="left",
    wraplength=360,
    corner_radius=C.R_SM,
    padx=12,
    pady=8,
    fg_color=bg,
    text_color=fg,
    font=ctk.CTkFont(size=12, weight="bold"),
  )

class Page(ctk.CTkFrame):
  def on_show(self) -> None:
    pass

  def on_hide(self) -> None:
    pass
