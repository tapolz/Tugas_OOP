import sys
from pathlib import Path

import customtkinter as ctk
from PIL import Image

import api
import config as C
from pages.cameras import CamerasPage
from pages.history import HistoryPage
from pages.live import LivePage
from pages.playground import PlaygroundPage
from widgets import Page

from pages.playground import PlaygroundPage
from pages.users import UsersPage

ASSETS = Path(__file__).parent / "assets"

MENUS: list[tuple[str, str, type[Page]]] = [
  ("live", "Live Detection", LivePage),
  ("history", "History Detection", HistoryPage),
  ("playground", "Video Playground", PlaygroundPage),
  ("cameras", "Cameras", CamerasPage),
  ("users", "Users", UsersPage),
]

class App(ctk.CTk):
  def __init__(self):
    super().__init__()
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")
    self.title("Violence Detection")
    self.geometry("1360x840")
    self.minsize(1000, 640)
    self.configure(fg_color=C.BG)
    self.grid_columnconfigure(1, weight=1)
    self.grid_rowconfigure(0, weight=1)

    self._build_sidebar()
    self.content = ctk.CTkFrame(self, fg_color="transparent")
    self.content.grid(row=0, column=1, sticky="nsew", padx=28, pady=24)
    self.content.grid_rowconfigure(0, weight=1)
    self.content.grid_columnconfigure(0, weight=1)

    self.pages: dict[str, Page] = {}
    self.current: str | None = None
    self.show("live")

    api.pump(self)
    self.protocol("WM_DELETE_WINDOW", self._close)

  def _build_sidebar(self) -> None:
    side = ctk.CTkFrame(self, width=260, fg_color="white", corner_radius=0)
    side.grid(row=0, column=0, sticky="nsw")
    side.grid_propagate(False)

    logos = ctk.CTkFrame(side, fg_color="#f9fafb", corner_radius=16)
    logos.pack(fill="x", padx=20, pady=(24, 28))
    inner = ctk.CTkFrame(logos, fg_color="transparent")
    inner.pack(pady=14)
    self._logo_imgs = []
    for i, (name, h) in enumerate((("logo1.png", 48), ("logo2.png", 40))):
      path = ASSETS / name
      if not path.exists():
        continue
      im = Image.open(path)
      img = ctk.CTkImage(light_image=im, size=(int(im.width * h / im.height), h))
      self._logo_imgs.append(img)
      if i:
        ctk.CTkFrame(inner, width=1, height=32, fg_color=C.BORDER).pack(side="left", padx=12)
      ctk.CTkLabel(inner, image=img, text="").pack(side="left")

    self.nav: dict[str, ctk.CTkButton] = {}
    for key, label, _cls in MENUS:
      btn = ctk.CTkButton(side, text=label, anchor="w", height=42, corner_radius=21,
                          fg_color="transparent", text_color="#4b5563",
                          hover_color="#f3f4f6", font=ctk.CTkFont(size=14, weight="bold"),
                          command=lambda k=key: self.show(k))
      btn.pack(fill="x", padx=20, pady=3)
      self.nav[key] = btn

  def show(self, key: str) -> None:
    if key == self.current:
      return
    if self.current:
      self.pages[self.current].on_hide()
      self.pages[self.current].grid_forget()
      self.nav[self.current].configure(fg_color="transparent", text_color="#4b5563")
    if key not in self.pages:
      cls = next(c for k, _l, c in MENUS if k == key)
      self.pages[key] = cls(self.content)
    self.pages[key].grid(row=0, column=0, sticky="nsew")
    self.nav[key].configure(fg_color="#eef2ff", text_color="#3b82f6")
    self.current = key
    self.pages[key].on_show()

  def _close(self) -> None:
    if self.current:
      self.pages[self.current].on_hide()
    self.destroy()
    sys.exit(0)


if __name__ == "__main__":
  App().mainloop()