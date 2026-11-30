import customtkinter as ctk

class SettingsFrame(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, corner_radius=10, **kwargs)

        self.title_label = ctk.CTkLabel(
            self, text="Pengaturan", font=ctk.CTkFont(size=24, weight="bold")
        )
        self.title_label.grid(row=0, column=0, padx=20, pady=(20, 15), sticky="w")

        self.theme_label = ctk.CTkLabel(self, text="Mode Tampilan:")
        self.theme_label.grid(row=1, column=0, padx=20, pady=(5, 5), sticky="w")

        self.theme_option = ctk.CTkOptionMenu(
            self,
            values=["System", "Dark", "Light"],
            command=self.change_appearance_mode,
        )
        self.theme_option.grid(row=2, column=0, padx=20, pady=(0, 20), sticky="w")

    def change_appearance_mode(self, new_mode: str):
        ctk.set_appearance_mode(new_mode)