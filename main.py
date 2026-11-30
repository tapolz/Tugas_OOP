import customtkinter as ctk
import config
from ui.app import App

def main():
    ctk.set_appearance_mode(config.APPEARANCE_MODE)
    ctk.set_default_color_theme(config.COLOR_THEME)

    app = App()
    app.mainloop()

if __name__ == "__main__":
    main()