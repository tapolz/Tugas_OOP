import customtkinter as ctk
import config
from ui.widgets.sidebar import Sidebar
from ui.frames.home_frame import HomeFrame
from ui.frames.settings_frame import SettingsFrame

class App(ctk.CTk):
    def __init__(self):
        super().__init__()

        # Setup Window Utama
        self.title(config.APP_NAME)
        self.geometry(config.WINDOW_SIZE)
        self.minsize(config.MIN_WIDTH, config.MIN_HEIGHT)

        # Konfigurasi Grid Utama (Kolom 0 = Sidebar, Kolom 1 = Konten Utama)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        # Inisialisasi Sidebar
        self.sidebar = Sidebar(self, switch_frame_callback=self.select_frame)
        self.sidebar.grid(row=0, column=0, sticky="nsew")

        # Inisialisasi semua halaman (Frames)
        self.frames = {
            "home": HomeFrame(self),
            "settings": SettingsFrame(self),
        }

        # Tampilkan halaman awal
        self.select_frame("home")

    def select_frame(self, name: str):
        # Sembunyikan semua frame terlebih dahulu
        for frame in self.frames.values():
            frame.grid_forget()

        # Tampilkan frame yang dipilih
        selected_frame = self.frames.get(name)
        if selected_frame:
            selected_frame.grid(row=0, column=1, padx=20, pady=20, sticky="nsew")