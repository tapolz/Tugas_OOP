import customtkinter as ctk

class HomeFrame(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, corner_radius=10, **kwargs)

        self.grid_columnconfigure(0, weight=1)

        self.title_label = ctk.CTkLabel(
            self, text="Selamat Datang di Beranda", font=ctk.CTkFont(size=24, weight="bold")
        )
        self.title_label.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="w")

        self.desc_label = ctk.CTkLabel(
            self,
            text="Struktur dasar CustomTkinter berhasil dijalankan.",
            font=ctk.CTkFont(size=14),
        )
        self.desc_label.grid(row=1, column=0, padx=20, pady=(0, 20), sticky="w")

        self.action_btn = ctk.CTkButton(
            self, text="Tes Tombol", command=self.on_button_click
        )
        self.action_btn.grid(row=2, column=0, padx=20, pady=10, sticky="w")

    def on_button_click(self):
        self.desc_label.configure(text="Tombol berhasil ditekan!")