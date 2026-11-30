import customtkinter as ctk

class Sidebar(ctk.CTkFrame):
    def __init__(self, master, switch_frame_callback, **kwargs):
        super().__init__(master, width=200, corner_radius=0, **kwargs)
        self.switch_frame = switch_frame_callback

        # Mencegah frame menyusut mengikuti ukuran tombol
        self.grid_propagate(False)
        self.grid_rowconfigure(4, weight=1)

        # Judul / Logo Sidebar
        self.logo_label = ctk.CTkLabel(
            self, text="My App", font=ctk.CTkFont(size=20, weight="bold")
        )
        self.logo_label.grid(row=0, column=0, padx=20, pady=(20, 20))

        # Tombol Navigasi
        self.home_btn = ctk.CTkButton(
            self,
            text="Beranda",
            corner_radius=6,
            height=40,
            fg_color="transparent",
            text_color=("gray10", "gray90"),
            hover_color=("gray70", "gray30"),
            anchor="w",
            command=lambda: self.switch_frame("home"),
        )
        self.home_btn.grid(row=1, column=0, padx=15, pady=5, sticky="ew")

        self.settings_btn = ctk.CTkButton(
            self,
            text="Pengaturan",
            corner_radius=6,
            height=40,
            fg_color="transparent",
            text_color=("gray10", "gray90"),
            hover_color=("gray70", "gray30"),
            anchor="w",
            command=lambda: self.switch_frame("settings"),
        )
        self.settings_btn.grid(row=2, column=0, padx=15, pady=5, sticky="ew")