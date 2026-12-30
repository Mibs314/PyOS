import json
from pathlib import Path
import customtkinter as ctk

PYOS_DIR = Path(__file__).resolve().parent.parent
SETTINGS_FILE = PYOS_DIR / "settings.json"
SETTINGS_PATH = Path(__file__).resolve().parent.parent / "settings.json"


def get_accent_color(default: str = "#1971c2") -> str:
    """Returns the user's saved PyOS accent hex color, falling back to the active CTk button theme."""
    if SETTINGS_PATH.exists():
        try:
            data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("accent_color"):
                return str(data["accent_color"])
        except (OSError, json.JSONDecodeError):
            pass
    try:
        fg = ctk.ThemeManager.theme["CTkButton"]["fg_color"]
        return fg[1] if isinstance(fg, (list, tuple)) else str(fg)
    except Exception:
        return default


def _read_settings() -> dict:
    if SETTINGS_FILE.exists():
        try:
            return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def init_theme() -> None:
    """Call once at the top of an app before creating any widgets."""
    cfg = _read_settings()
    ctk.set_appearance_mode(cfg.get("appearance_mode", "dark"))
    ctk.set_default_color_theme(cfg.get("color_theme", "blue"))


def sync_live_theme(root: ctk.CTk, interval_ms: int = 1000) -> None:
    """Call after creating your root window so Dark/Light/System shifts live."""
    last_mode = None

    def _poll() -> None:
        nonlocal last_mode
        if not root.winfo_exists():
            return

        current_mode = _read_settings().get("appearance_mode", "dark").lower()
        if current_mode != last_mode:
            ctk.set_appearance_mode(current_mode)
            last_mode = current_mode

        root.after(interval_ms, _poll)

    _poll()
