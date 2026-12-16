from __future__ import annotations

import customtkinter as ctk

import config as C
import services as api
from components.charts import PeakProbHistogram, summarize_stats
from components.common import KpiCard, banner
from components.formatters import fmt_dec

DAYS_OPTIONS: list[tuple[str, int | None]] = [
  ("Semua waktu", None),
  ("7 hari terakhir", 7),
  ("30 hari terakhir", 30),
  ("90 hari terakhir", 90),
]
DAYS_MAP = dict(DAYS_OPTIONS)


def _cam_label(cam: dict) -> str:
  return "Kamera Lokal" if cam.get("isLocal") else cam["name"]


class StatsTab(ctk.CTkFrame):

  def __init__(self, master):
    super().__init__(master, fg_color="transparent")
    self.cams: dict[str, str | None] = {"Semua kamera": None}
    self._gen = 0
    self._detection_disabled = False
    self.msg: ctk.CTkLabel | None = None

    bar = ctk.CTkFrame(
      self, fg_color=C.CARD, border_width=1, border_color=C.BORDER, corner_radius=C.R_MD
    )
    bar.pack(fill="x", pady=(0, 12))

    ctk.CTkLabel(
      bar, text="Kamera:", text_color=C.TEXT_SECONDARY, font=ctk.CTkFont(size=12, weight="bold")
    ).pack(side="left", padx=(14, 6), pady=10)
    self.cam_menu = ctk.CTkOptionMenu(
      bar,
      values=["Semua kamera"],
      width=190,
      height=32,
      corner_radius=C.R_SM,
      fg_color="white",
      text_color=C.TEXT,
      button_color=C.BORDER,
      button_hover_color=C.BORDER_STRONG,
      dropdown_text_color=C.TEXT,
      dropdown_fg_color="white",
      command=lambda _v: self.load_stats(),
    )
    self.cam_menu.set("Semua kamera")
    self.cam_menu.pack(side="left", pady=10)

    ctk.CTkLabel(
      bar, text="Rentang:", text_color=C.TEXT_SECONDARY, font=ctk.CTkFont(size=12, weight="bold")
    ).pack(side="left", padx=(18, 6), pady=10)
    self.days_menu = ctk.CTkOptionMenu(
      bar,
      values=[label for label, _ in DAYS_OPTIONS],
      width=150,
      height=32,
      corner_radius=C.R_SM,
      fg_color="white",
      text_color=C.TEXT,
      button_color=C.BORDER,
      button_hover_color=C.BORDER_STRONG,
      dropdown_text_color=C.TEXT,
      dropdown_fg_color="white",
      command=lambda _v: self.load_stats(),
    )
    self.days_menu.set("Semua waktu")
    self.days_menu.pack(side="left", pady=10)

    ctk.CTkButton(
      bar,
      text="Muat ulang",
      width=96,
      height=32,
      corner_radius=C.R_SM,
      fg_color=C.ACCENT,
      hover_color=C.ACCENT_HOVER,
      font=ctk.CTkFont(size=12, weight="bold"),
      command=self.load_stats,
    ).pack(side="right", padx=14, pady=10)

    self.kpi_row = ctk.CTkFrame(self, fg_color="transparent")
    self.kpi_row.pack(fill="x", pady=(0, 12))
    self.kpi_row.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="skpi")
    self.kpi_total = KpiCard(self.kpi_row, "TOTAL KEJADIAN", "–", "Riwayat tersimpan")
    self.kpi_thr = KpiCard(self.kpi_row, "AMBANG DETEKSI", "0,40", "Batas klasifikasi positif", accent=C.ACCENT)
    self.kpi_near = KpiCard(self.kpi_row, "MEPET AMBANG", "–", "0,40 sampai < 0,60", accent=C.WARN)
    self.kpi_high = KpiCard(self.kpi_row, "KEYAKINAN TINGGI", "–", "≥ 0,60", accent=C.DANGER)
    for idx, card in enumerate((self.kpi_total, self.kpi_thr, self.kpi_near, self.kpi_high)):
      card.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 6, 0 if idx == 3 else 6))

    self.hist = PeakProbHistogram(self, height=320)
    self.hist.pack(fill="both", expand=True)

  def set_detection_disabled(self, disabled: bool) -> None:
    self._detection_disabled = disabled

  def set_cameras(self, cams: list[dict]) -> None:
    prev = self.cam_menu.get()
    self.cams = {"Semua kamera": None}
    for c in cams:
      self.cams[_cam_label(c)] = c["id"]
    names = list(self.cams.keys())
    self.cam_menu.configure(values=names)
    if prev in self.cams:
      self.cam_menu.set(prev)
    else:
      self.cam_menu.set("Semua kamera")

  def _error(self, text: str | None) -> None:
    if self.msg:
      self.msg.destroy()
      self.msg = None
    if text:
      self.msg = banner(self, text)
      self.msg.configure(wraplength=760)
      self.msg.pack(fill="x", pady=(0, 10), before=self.kpi_row)

  def load_stats(self) -> None:
    self._gen += 1
    gen = self._gen
    cid = self.cams.get(self.cam_menu.get())
    days = DAYS_MAP.get(self.days_menu.get())

    def ok(data: dict) -> None:
      if gen != self._gen or not self.winfo_exists():
        return
      self._error(None)
      s = summarize_stats(data)
      thr = s["threshold"]
      near_hi = min(1.0, round(thr + 0.20, 2))
      self.kpi_total.set(str(s["total"]), self.days_menu.get())
      self.kpi_thr.set(fmt_dec(thr), f"Ambang {round(thr * 100)}%")
      self.kpi_near.set(
        f"{s['near_count']} ({s['near_pct']:.0f}%)",
        f"{fmt_dec(thr)} sampai < {fmt_dec(near_hi)}",
      )
      self.kpi_high.set(
        f"{s['high_count']} ({s['high_pct']:.0f}%)",
        f"≥ {fmt_dec(near_hi)}",
      )
      self.hist.set_stats(data, detection_disabled=self._detection_disabled)

    def fail(e: Exception) -> None:
      if gen != self._gen or not self.winfo_exists():
        return
      self._error(f"Gagal memuat statistik: {e}")

    api.run_bg(lambda: api.fetch_stats(camera_id=cid, days=days), ok, fail)
