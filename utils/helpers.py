import os
import sys

def get_asset_path(relative_path: str) -> str:
    """Mengambil path absolut aset, aman untuk development maupun PyInstaller (.exe)."""
    base_path = getattr(sys, "_MEIPASS", os.path.abspath("."))
    return os.path.join(base_path, "assets", relative_path)