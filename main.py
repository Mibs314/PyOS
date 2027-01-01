import ast
import base64
import hashlib
import hmac
import json
import os
import subprocess
import sys
import time
from pathlib import Path
import customtkinter as ctk
import shutil
from tkinter import filedialog, messagebox
from PIL import Image, ImageDraw, ImageFont, ImageTk
import ctypes
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox
import tempfile
import urllib.error
import urllib.request
import zipfile
import threading
from urllib.parse import urlunsplit
import shlex
try:
    import winsound
except ImportError:
    winsound = None
import webbrowser
import ssl
try:
    import certifi
except ImportError:
    certifi = None

if getattr(sys, "frozen", False):
    exe_path = Path(sys.executable).resolve()
    app_bundle = next((p for p in exe_path.parents if p.suffix == ".app"), None)
    if sys.platform == "darwin" and app_bundle is not None:
        BASE_DIR = app_bundle.parent
    else:
        BASE_DIR = exe_path.parent
else:
    BASE_DIR = Path(__file__).resolve().parent




APPS_DIR = BASE_DIR / "apps"
USERS_FILE = BASE_DIR / "users.json"
SETTINGS_FILE = BASE_DIR / "settings.json"
WALLPAPERS_DIR = BASE_DIR / "wallpapers"
NOTIFY_FILE = BASE_DIR / "notifications.json"

APP_VERSION = "1.1.7"
GITHUB_REPO = "Mibs314/PyOS"
LATEST_RELEASE_API = urlunsplit(("https", "api." + "github.com", f"/repos/{GITHUB_REPO}/releases/latest", "", ""))
RELEASES_PAGE_URL = urlunsplit(("https", "github.com", f"/{GITHUB_REPO}/releases/latest", "", ""))


def _get_ssl_context() -> ssl.SSLContext:
    """Uses certifi's bundled CA roots if installed so frozen builds don't depend on old OS root stores."""
    if certifi is not None:
        return ssl.create_default_context(cafile=certifi.where())
    return ssl.create_default_context()


GUI_MODULES = {
    "tkinter",
    "customtkinter",
    "PyQt5",
    "PyQt6",
    "PySide2",
    "PySide6",
    "wx",
    "kivy",
    "pygame",
    "arcade",
}


def is_cli_script(script_path: Path) -> bool:
    """Returns True if the script appears to be a terminal/CLI app."""
    try:
        source = script_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return True

    # Allow manual override via magic comment in the first 5 lines
    header = "\n".join(source.splitlines()[:5]).lower()
    if "# pyos: cli" in header:
        return True
    if "# pyos: gui" in header:
        return False

    try:
        tree = ast.parse(source, filename=str(script_path))
    except SyntaxError:
        return True

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in GUI_MODULES:
                    return False
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".")[0] in GUI_MODULES:
                return False

    return True


def get_python_interpreters() -> tuple[str | None, str | None]:
    """Finds (python_cli, python_gui) paths even when frozen with PyInstaller."""
    if not getattr(sys, "frozen", False):
        py_cli = sys.executable
        pyw = Path(py_cli).with_name("pythonw.exe")
        py_gui = str(pyw) if os.name == "nt" and pyw.exists() else py_cli
        return py_cli, py_gui

    # Check bundled portable runtime/ folder first (Windows PyOS_Portable)
    if os.name == "nt":
        bundled_cli = BASE_DIR / "runtime" / "python.exe"
        bundled_gui = BASE_DIR / "runtime" / "pythonw.exe"
        if bundled_cli.is_file():
            return str(bundled_cli), str(bundled_gui if bundled_gui.is_file() else bundled_cli)

    if sys.platform == "darwin":
        bundled_mac = BASE_DIR / "runtime" / "bin" / "python3"
        if bundled_mac.is_file():
            return str(bundled_mac), str(bundled_mac)

        mac_candidates = [
            "/Library/Frameworks/Python.framework/Versions/Current/bin/python3",
            "/opt/homebrew/bin/python3",
            "/usr/local/bin/python3",
        ]
        for candidate in mac_candidates:
            if Path(candidate).is_file():
                return candidate, candidate


def _clean_child_env() -> dict[str, str]:
    """Strips PyInstaller _MEIPASS / Tcl / Tk environment variables so child Python runtimes boot cleanly."""
    env = os.environ.copy()
    for var in (
        "TCL_LIBRARY",
        "TK_LIBRARY",
        "PYTHONHOME",
        "PYTHONPATH",
        "_MEIPASS2",
        "_PYI_ARCHIVE_FILE",
        "_PYI_APPLICATION_HOME_DIR",
        "_PYI_PARENT_PROCESS_LEVEL",
    ):
        env.pop(var, None)

    meipass = getattr(sys, "_MEIPASS", None)
    if meipass and "PATH" in env:
        meipass_norm = os.path.normcase(os.path.abspath(meipass))
        parts = [
            p for p in env["PATH"].split(os.pathsep)
            if p and os.path.normcase(os.path.abspath(p)) != meipass_norm
        ]
        env["PATH"] = os.pathsep.join(parts)

    return env




# --- Configuration ---
# --- Configuration ---

def _parse_version(ver_str: str) -> tuple[int, ...]:
    cleaned = ver_str.strip().lstrip("vV").split("-")[0]
    parts = []
    for chunk in cleaned.split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts) or (0,)

DEFAULT_ACCENT = "#1971c2"
DEFAULT_SETTINGS = {
    "appearance_mode": "dark",
    "color_theme": "blue",
    "idle_timeout_minutes": 3,
    "wallpaper": "",
    "accent_color": DEFAULT_ACCENT,
    "notification_sound": True,
}

def _load_pyos_settings() -> dict:
    if SETTINGS_FILE.exists():
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {**DEFAULT_SETTINGS, **data}
        except (json.JSONDecodeError, OSError):
            pass
    return DEFAULT_SETTINGS.copy()

ICONS_DIR = BASE_DIR / "icons"

def get_bundled_resource(filename: str) -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / filename
    return BASE_DIR / filename

# Built-in color + glyph presets for your default PyOS apps
APP_ICON_PRESETS = {
    "notes": ("#f59f00", "📝"),
    "file_manager": ("#228be6", "📁"),
    "timer": ("#e64980", "⏱"),
    "browser": ("#15aabf", "🌐"),
    "chatbot": ("#7950f2", "🤖"),
    "calculator": ("#40c057", "🧮"),
    "terminal": ("#343a40", ">_"),
    "settings": ("#495057", "⚙"),
    "task_manager": ("#fa5252", "📊"),
    "app_store": ("#12b886", "🛍"),
    "image_viewer": ("#be4bdb", "🖼"),
    "messages": ("#339af0", "✉"),
    "calendar_app": ("#e8590c", "📅"),
    "snake": ("#2f9e44", "🐍"),
    "game_2048": ("#f59f00", "🔢"),
    "pixel_studio": ("#e64980", "🎨"),
    "music_player": ("#e64980", "🎵"),
    "virtual_pet": ("#f06595", "🐾"),
}

FALLBACK_COLORS = ["#228be6", "#40c057", "#7950f2", "#f59f00", "#e64980", "#15aabf"]

def get_app_icon(script_path: Path, size: int = 44) -> ctk.CTkImage:
    """Loads icons/<stem>.png if present, or draws a pixel-centered rounded app badge."""
    # Boost logical size slightly on macOS Retina displays so cards & dock icons feel balanced
    if sys.platform == "darwin":
        size = int(size * 1.35)

    ICONS_DIR.mkdir(exist_ok=True)
    custom_png = ICONS_DIR / f"{script_path.stem}.png"

    if custom_png.is_file():
        try:
            with Image.open(custom_png) as img:
                rgba = img.convert("RGBA")
                return ctk.CTkImage(light_image=rgba, dark_image=rgba, size=(size, size))
        except Exception:
            pass

    # Render at 3x resolution so CTkImage stays sharp on Retina / 4K displays
    px = size * 3
    stem = script_path.stem.lower()
    if stem in APP_ICON_PRESETS:
        bg_hex, badge_text = APP_ICON_PRESETS[stem]
    else:
        bg_hex = FALLBACK_COLORS[sum(ord(c) for c in stem) % len(FALLBACK_COLORS)]
        parts = [p[0].upper() for p in stem.split("_") if p]
        badge_text = "".join(parts[:2]) or "PY"

    clean_glyph = badge_text.replace("\ufe0f", "")

    canvas = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((0, 0, px - 1, px - 1), radius=int(px * 0.24), fill=bg_hex)

    # Include both Windows and macOS system font paths so Pillow never falls back to the tiny bitmap font
    font_candidates = (
        "/System/Library/Fonts/Apple Color Emoji.ttc",
        "/System/Library/Fonts/SFNS.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial.ttf",
        "seguiemj.ttf",
        "segoeui.ttf",
        "arial.ttf",
    )
    font = None
    font_px = int(px * 0.46)
    for font_name in font_candidates:
        try:
            # Apple Color Emoji .ttc requires explicit strike size (e.g. 64 or 96) if scalable size fails
            if "Apple Color Emoji" in font_name:
                for strike in (96, 64, 48, 32):
                    try:
                        font = ImageFont.truetype(font_name, size=strike)
                        break
                    except OSError:
                        continue
            else:
                font = ImageFont.truetype(font_name, size=font_px)
            if font is not None:
                break
        except OSError:
            continue

    if font is None:
        try:
            font = ImageFont.load_default(size=font_px)
        except TypeError:
            font = ImageFont.load_default()

    # Render glyph onto a temporary layer, crop to visible ink, and scale cleanly to fit the badge
    tmp = Image.new("RGBA", (px * 2, px * 2), (0, 0, 0, 0))
    tmp_draw = ImageDraw.Draw(tmp)
    try:
        tmp_draw.text((px, px), clean_glyph, fill="white", font=font, anchor="mm", embedded_color=True)
    except TypeError:
        tmp_draw.text((px, px), clean_glyph, fill="white", font=font, anchor="mm")

    ink_box = tmp.getbbox()
    if ink_box:
        cropped = tmp.crop(ink_box)
        target_dim = int(px * 0.56)
        scale = min(target_dim / cropped.width, target_dim / cropped.height)
        new_w = max(1, int(cropped.width * scale))
        new_h = max(1, int(cropped.height * scale))
        cropped = cropped.resize((new_w, new_h), Image.Resampling.LANCZOS)

        paste_x = (px - new_w) // 2
        paste_y = (px - new_h) // 2
        canvas.alpha_composite(cropped, (paste_x, paste_y))

    return ctk.CTkImage(light_image=canvas, dark_image=canvas, size=(size, size))
def focus_process_window(pid: int) -> bool:
    """Brings the main visible window for the given PID to the foreground on Windows or macOS."""
    if os.name == "nt":
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        matched_hwnds: list[int] = []

        def enum_cb(hwnd, _lparam):
            if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
                proc_id = ctypes.c_ulong()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(proc_id))
                if proc_id.value == pid:
                    matched_hwnds.append(hwnd)
            return True

        user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
        if not matched_hwnds:
            return False

        hwnd = matched_hwnds[0]
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        else:
            user32.ShowWindow(hwnd, 5)  # SW_SHOW

        fg_hwnd = user32.GetForegroundWindow()
        fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None)
        cur_tid = kernel32.GetCurrentThreadId()
        if fg_tid and fg_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, fg_tid, True)
            user32.SetForegroundWindow(hwnd)
            user32.BringWindowToTop(hwnd)
            user32.AttachThreadInput(cur_tid, fg_tid, False)
        else:
            user32.SetForegroundWindow(hwnd)
            user32.BringWindowToTop(hwnd)
        return True

    if sys.platform == "darwin":
        apple_script = (
            'tell application "System Events"\n'
            f"    set frontmost of (first process whose unix id is {int(pid)}) to true\n"
            "end tell"
        )
        try:
            subprocess.Popen(
                ["osascript", "-e", apple_script],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        except OSError:
            return False

    return False

HASH_ITERS = 600_000
MAX_ATTEMPTS = 5
LOCKOUT_SECONDS = 30

_initial_cfg = _load_pyos_settings()
IDLE_TIMEOUT_MS = int(_initial_cfg.get("idle_timeout_minutes", 3)) * 60_000
ctk.set_appearance_mode(str(_initial_cfg.get("appearance_mode", "dark")).lower())
ctk.set_default_color_theme(str(_initial_cfg.get("color_theme", "blue")))

class SecurityManager:
    """Handles salted PBKDF2 password hashing and brute-force lockouts."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.failed_attempts = 0
        self.locked_until = 0.0
        self.users = self._load_users()

    def _load_users(self) -> dict:
        if not self.db_path.exists():
            return {}
        try:
            return json.loads(self.db_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}

    def _save_users(self) -> None:
        self.db_path.write_text(json.dumps(self.users, indent=2), encoding="utf-8")

    def has_users(self) -> bool:
        return len(self.users) > 0

    def _derive(self, raw_pw: str, salt: bytes, iters: int) -> bytes:
        return hashlib.pbkdf2_hmac("sha256", raw_pw.encode("utf-8"), salt, iters)

    def register(self, username: str, password: str) -> tuple[bool, str]:
        username = username.strip()
        if len(username) < 3 or len(password) < 6:
            return False, "Username (3+ chars) and password (6+ chars) required."
        if username in self.users:
            return False, "Username already exists."

        salt = os.urandom(16)
        digest = self._derive(password, salt, HASH_ITERS)
        self.users[username] = {
            "iters": HASH_ITERS,
            "salt": base64.b64encode(salt).decode("ascii"),
            "hash": base64.b64encode(digest).decode("ascii"),
        }
        self._save_users()
        return True, "Account created."

    def authenticate(self, username: str, password: str) -> tuple[bool, str]:
        now = time.time()
        if now < self.locked_until:
            wait = int(self.locked_until - now) + 1
            return False, f"System locked. Try again in {wait}s."

        record = self.users.get(username.strip())
        if not record:
            self._record_failure()
            return False, "Invalid credentials."

        salt = base64.b64decode(record["salt"])
        expected = base64.b64decode(record["hash"])
        candidate = self._derive(password, salt, int(record["iters"]))

        if hmac.compare_digest(candidate, expected):
            self.failed_attempts = 0
            return True, "Authenticated."

        self._record_failure()
        remaining = max(0, MAX_ATTEMPTS - self.failed_attempts)
        if remaining == 0:
            return False, f"Too many attempts. Locked for {LOCKOUT_SECONDS}s."
        return False, f"Invalid credentials ({remaining} attempts left)."

    def _record_failure(self) -> None:
        self.failed_attempts += 1
        if self.failed_attempts >= MAX_ATTEMPTS:
            self.locked_until = time.time() + LOCKOUT_SECONDS
            self.failed_attempts = 0


class AuthFrame(ctk.CTkFrame):
    """Sign-in and first-time setup screen."""

    def __init__(self, master, security: SecurityManager, on_success):
        super().__init__(master, corner_radius=16)
        self.security = security
        self.on_success = on_success
        self.register_mode = not security.has_users()

        self.grid_columnconfigure(0, weight=1)

        self.title_lbl = ctk.CTkLabel(self, text="PyOS Security", font=("Segoe UI", 26, "bold"))
        self.title_lbl.grid(row=0, column=0, padx=32, pady=(28, 4))

        self.sub_lbl = ctk.CTkLabel(self, text="", text_color="gray70")
        self.sub_lbl.grid(row=1, column=0, padx=32, pady=(0, 18))

        self.user_entry = ctk.CTkEntry(self, placeholder_text="Username", width=260, height=38)
        self.user_entry.grid(row=2, column=0, padx=32, pady=8)

        self.pass_entry = ctk.CTkEntry(self, placeholder_text="Password", show="•", width=260, height=38)
        self.pass_entry.grid(row=3, column=0, padx=32, pady=8)
        self.pass_entry.bind("<Return>", lambda _: self._submit())

        self.status_lbl = ctk.CTkLabel(self, text="", text_color="#ff6b6b", wraplength=260)
        self.status_lbl.grid(row=4, column=0, padx=32, pady=(4, 8))

        self.submit_btn = ctk.CTkButton(self, text="", width=260, height=38, command=self._submit)
        self.submit_btn.grid(row=5, column=0, padx=32, pady=(4, 10))

        self.toggle_btn = ctk.CTkButton(
            self, text="", fg_color="transparent", hover_color="gray25", command=self._toggle_mode
        )
        self.toggle_btn.grid(row=6, column=0, padx=32, pady=(0, 24))

        self._refresh_labels()

    def _refresh_labels(self) -> None:
        if self.register_mode:
            self.sub_lbl.configure(text="Create a local PyOS account")
            self.submit_btn.configure(text="Create Account")
            self.toggle_btn.configure(text="Already have an account? Sign In")
        else:
            self.sub_lbl.configure(text="Sign in to unlock your workspace")
            self.submit_btn.configure(text="Unlock PyOS")
            self.toggle_btn.configure(text="Create a new user account")

    def _toggle_mode(self) -> None:
        self.register_mode = not self.register_mode
        self.status_lbl.configure(text="")
        self._refresh_labels()

    def _submit(self) -> None:
        user = self.user_entry.get()
        pw = self.pass_entry.get()
        if self.register_mode:
            ok, msg = self.security.register(user, pw)
            if ok:
                self.register_mode = False
                self._refresh_labels()
                self.pass_entry.delete(0, "end")
                self.status_lbl.configure(text="Account created. Please sign in.", text_color="#51cf66")
            else:
                self.status_lbl.configure(text=msg, text_color="#ff6b6b")
            return

        ok, msg = self.security.authenticate(user, pw)
        if ok:
            self.pass_entry.delete(0, "end")
            self.status_lbl.configure(text="")
            self.on_success(user.strip())
        else:
            self.status_lbl.configure(text=msg, text_color="#ff6b6b")

class CTkTooltip:
    """Lightweight hover tooltip for CustomTkinter widgets."""

    def __init__(self, widget, text: str, delay_ms: int = 300):
        self.widget = widget
        self.text = text
        self.delay_ms = delay_ms
        self.tip_window: tk.Toplevel | None = None
        self.after_id: str | None = None

        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")
        widget.bind("<Destroy>", self._hide, add="+")

    def _schedule(self, _event=None) -> None:
        self._cancel_timer()
        self.after_id = self.widget.after(self.delay_ms, self._show)

    def _cancel_timer(self) -> None:
        if self.after_id is not None:
            try:
                self.widget.after_cancel(self.after_id)
            except Exception:
                pass
            self.after_id = None

    def _show(self) -> None:
        if self.tip_window is not None or not self.widget.winfo_exists():
            return

        x = self.widget.winfo_rootx() + (self.widget.winfo_width() // 2) - 35
        y = self.widget.winfo_rooty() - 32

        tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_attributes("-topmost", True)
        tw.wm_geometry(f"+{max(0, x)}+{max(0, y)}")

        is_dark = ctk.get_appearance_mode().lower() == "dark"
        bg_color = "#1f242d" if is_dark else "#f1f3f5"
        fg_color = "#f8f9fa" if is_dark else "#111827"
        border_color = "#3b4252" if is_dark else "#ced4da"

        frame = tk.Frame(tw, bg=border_color, padx=1, pady=1)
        frame.pack()
        tk.Label(
            frame,
            text=self.text,
            bg=bg_color,
            fg=fg_color,
            font=("Segoe UI", 10, "bold"),
            padx=8,
            pady=3,
        ).pack()

        self.tip_window = tw

    def _hide(self, _event=None) -> None:
        self._cancel_timer()
        if self.tip_window is not None:
            try:
                self.tip_window.destroy()
            except Exception:
                pass
            self.tip_window = None
class NotificationToast:
    """Floating bottom-right notification banner inside the PyOS window."""

    active_toasts: list[tk.Toplevel] = []

    @classmethod
    def show(cls, master, title: str, message: str, duration_ms: int = 3500) -> None:
        root = master.winfo_toplevel()
        if not root.winfo_exists():
            return

        toast = tk.Toplevel(root)
        toast.wm_overrideredirect(True)
        toast.wm_attributes("-topmost", True)

        is_dark = ctk.get_appearance_mode().lower() == "dark"
        bg = "#1e222b" if is_dark else "#ffffff"
        fg = "#f8f9fa" if is_dark else "#111827"
        sub_fg = "#adb5bd" if is_dark else "#495057"
        accent = _load_pyos_settings().get("accent_color", DEFAULT_ACCENT)

        outer = tk.Frame(toast, bg=accent, padx=2, pady=2)
        outer.pack(fill="both", expand=True)

        body = tk.Frame(outer, bg=bg, padx=14, pady=10)
        body.pack(fill="both", expand=True)

        header = tk.Frame(body, bg=bg)
        header.pack(fill="x")

        tk.Label(
            header, text=title, bg=bg, fg=fg, font=("Segoe UI", 11, "bold"), anchor="w"
        ).pack(side="left", fill="x", expand=True)

        close_lbl = tk.Label(
            header, text="✕", bg=bg, fg=sub_fg, font=("Segoe UI", 10, "bold"), cursor="hand2"
        )
        close_lbl.pack(side="right", padx=(10, 0))

        tk.Label(
            body,
            text=message,
            bg=bg,
            fg=sub_fg,
            font=("Segoe UI", 10),
            wraplength=260,
            justify="left",
            anchor="w",
        ).pack(fill="x", pady=(4, 0))

        cls.active_toasts.append(toast)
        cls._reposition_all(root)

        sound_enabled = bool(_load_pyos_settings().get("notification_sound", True))
        if sound_enabled and winsound is not None:
         try:
             winsound.MessageBeep(winsound.MB_ICONASTERISK)
         except RuntimeError:
             pass


        def dismiss(_event=None) -> None:
            if toast in cls.active_toasts:
                cls.active_toasts.remove(toast)
            if toast.winfo_exists():
                toast.destroy()
            cls._reposition_all(root)

        close_lbl.bind("<Button-1>", dismiss)
        toast.after(duration_ms, dismiss)

    @classmethod
    def _reposition_all(cls, root) -> None:
        cls.active_toasts = [t for t in cls.active_toasts if t.winfo_exists()]
        root.update_idletasks()
        base_x = root.winfo_rootx() + root.winfo_width() - 315
        base_y = root.winfo_rooty() + root.winfo_height() - 135

        for idx, toast in enumerate(reversed(cls.active_toasts)):
            toast.update_idletasks()
            h = toast.winfo_reqheight()
            y = base_y - idx * (h + 10)
            toast.wm_geometry(f"295x{h}+{max(0, base_x)}+{max(0, y)}")

class DesktopFrame(ctk.CTkFrame):
    """Main application launcher grid with built-in app importer and bottom taskbar."""

    def __init__(self, master, username: str, on_lock):
        super().__init__(master, fg_color="transparent")
        self.username = username
        self.on_lock = on_lock
        self.running_apps: list[dict] = []  # Each entry: {"name": str, "proc": subprocess.Popen, "mode": str}

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # --- Top Bar ---
        topbar = ctk.CTkFrame(self, height=54, corner_radius=12)
        topbar.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))
        topbar.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(topbar, text="PyOS Hub", font=("Segoe UI", 20, "bold")).grid(
            row=0, column=0, padx=16, pady=10
        )
        self.clock_lbl = ctk.CTkLabel(topbar, text="", text_color="gray75")
        self.clock_lbl.grid(row=0, column=1, padx=16)

        ctk.CTkButton(
            topbar,
            text="+ Add App",
            width=105,
            fg_color="#2b8a3e",
            hover_color="#237032",
            command=self.import_app,
        ).grid(row=0, column=2, padx=6)

        ctk.CTkButton(topbar, text="Refresh", width=90, command=self.load_apps).grid(
            row=0, column=3, padx=6
        )
        ctk.CTkButton(topbar, text="Wallpaper", width=90, command=self.choose_wallpaper).grid(
        row=0, column=4, padx=4
        )
        ctk.CTkButton(topbar, text="Accent", width=75, command=self.choose_accent_color).grid(
        row=0, column=5, padx=4
        )
        self.update_btn = ctk.CTkButton(
            topbar,
            text=f"v{APP_VERSION}",
            width=72,
            fg_color="gray35",
            hover_color="gray25",
            command=lambda: self.check_for_updates(silent=False),
        )
        self.update_btn.grid(row=0, column=6, padx=4)
        CTkTooltip(self.update_btn, "Check for PyOS & default app updates")

        ctk.CTkButton(
            topbar,
            text=f"Lock ({username})",
            width=120,
            fg_color="#c92a2a",
            hover_color="#a61e1e",
            command=self.lock_now,
        ).grid(row=0, column=7, padx=(6, 16))

        # --- Live Search Bar (Ctrl+K / Cmd+K) ---
        search_bar = ctk.CTkFrame(self, height=42, corner_radius=10)
        search_bar.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 6))
        search_bar.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(search_bar, text="🔍", font=("Segoe UI", 14)).grid(
            row=0, column=0, padx=(12, 6), pady=6
        )
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.load_apps())

        self.search_entry = ctk.CTkEntry(
            search_bar,
            textvariable=self.search_var,
            placeholder_text="Search apps by name or type (Ctrl+K) — press Enter to launch top match...",
            height=30,
            border_width=0,
            fg_color="transparent",
        )
        self.search_entry.grid(row=0, column=1, sticky="ew", padx=4, pady=6)
        self.search_entry.bind("<Return>", self._launch_first_search_match)
        self.search_entry.bind("<Escape>", lambda _: self._clear_search())

        self.clear_search_btn = ctk.CTkButton(
            search_bar,
            text="✕",
            width=28,
            height=26,
            fg_color="transparent",
            hover_color="gray30",
            command=self._clear_search,
        )
        self.clear_search_btn.grid(row=0, column=2, padx=(4, 10), pady=6)

        root_win = self.winfo_toplevel()
        root_win.bind("<Control-k>", self._focus_search, add="+")
        root_win.bind("<Command-k>", self._focus_search, add="+")

        # --- Center App Grid Container ---
                # Center App Grid Container (transparent so wallpaper shows behind cards)
        self.scroll = ctk.CTkScrollableFrame(
            self,
            label_text="Installed Applications (apps/ folder)",
            fg_color="transparent",
        )
        self._setup_wallpaper_layer()
        self.scroll.grid(row=2, column=0, sticky="nsew", padx=16, pady=(4, 6))
        for col in range(3):
            self.scroll.grid_columnconfigure(col, weight=1)


        # --- Bottom PyOS Taskbar ---
        taskbar = ctk.CTkFrame(self, height=48, corner_radius=12)
        taskbar.grid(row=3, column=0, sticky="ew", padx=16, pady=(4, 14))
        taskbar.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            taskbar, text="Running Apps:", font=("Segoe UI", 13, "bold"), text_color="gray75"
        ).grid(row=0, column=0, padx=(14, 8), pady=8)

        self.taskbar_items_frame = ctk.CTkFrame(taskbar, fg_color="transparent")
        self.taskbar_items_frame.grid(row=0, column=1, sticky="ew", pady=4)

        self.close_all_btn = ctk.CTkButton(
            taskbar,
            text="Close All",
            width=85,
            height=28,
            fg_color="gray35",
            hover_color="#a61e1e",
            state="disabled",
            command=self.close_all_apps,
        )
        self.close_all_btn.grid(row=0, column=2, padx=(8, 12), pady=8)

        self._tick_clock()
        self.load_apps()
        self._render_taskbar()
        self._poll_running_apps()
        self._poll_notifications()
        self.after(3000, lambda: self.check_for_updates(silent=True))

    def _tick_clock(self) -> None:
        if self.winfo_exists():
            self.clock_lbl.configure(text=time.strftime("%a, %b %d  •  %I:%M:%S %p"))
            self.after(1000, self._tick_clock)

    # --- App Import & Removal ---
    def import_app(self) -> None:
        """Opens a file dialog to copy a .py script into the PyOS apps/ folder."""
        file_path = filedialog.askopenfilename(
            title="Select a Python App to Install",
            filetypes=[("Python Scripts", "*.py")],
        )
        if not file_path:
            return

        src = Path(file_path)
        if src.suffix.lower() != ".py":
            messagebox.showerror("Invalid File", "Please select a valid .py Python script.")
            return

        APPS_DIR.mkdir(exist_ok=True)
        dest = APPS_DIR / src.name

        if dest.exists():
            if dest.resolve() == src.resolve():
                messagebox.showinfo("Already Installed", f"'{src.name}' is already in your apps folder.")
                return
            overwrite = messagebox.askyesno(
                "App Already Exists",
                f"'{src.name}' is already installed in PyOS.\nDo you want to overwrite it?",
            )
            if not overwrite:
                return

        try:
            shutil.copy2(src, dest)
            self.load_apps()
            NotificationToast.show(
                self,
                "App Installed",
                f"'{src.stem.replace('_', ' ').title()}' was added to PyOS!",
            )
        except OSError as err:
            messagebox.showerror("Install Failed", f"Could not copy file:\n{err}")

    def remove_app(self, script_path: Path) -> None:
        """Deletes an app script from the apps/ folder after confirmation."""
        confirm = messagebox.askyesno(
            "Remove App",
            f"Remove '{script_path.name}' from PyOS?\n(Your original file outside PyOS will not be touched.)",
        )
        if confirm and script_path.exists():
            script_path.unlink()
            self.load_apps()

    def set_custom_icon(self, script_path: Path) -> None:
        """Lets the user pick a PNG file and saves it to icons/<app_name>.png."""
        png_path = filedialog.askopenfilename(
            title=f"Choose Icon for {script_path.stem}",
            filetypes=[("PNG Images", "*.png"), ("All Images", "*.png *.jpg *.jpeg *.webp")],
        )
        if not png_path:
            return

        ICONS_DIR.mkdir(exist_ok=True)
        dest = ICONS_DIR / f"{script_path.stem}.png"
        try:
            with Image.open(png_path) as img:
                img.convert("RGBA").resize((128, 128), Image.Resampling.LANCZOS).save(dest, "PNG")
            self.load_apps()
        except Exception as err:
            messagebox.showerror("Icon Error", f"Could not set icon:\n{err}")

    # --- App Grid ---
    def load_apps(self) -> None:
        canvas = self.scroll._parent_canvas
        for item_id in getattr(self, "_card_window_ids", []):
            canvas.delete(item_id)
        for card in getattr(self, "_card_widgets", []):
            if card.winfo_exists():
                card.destroy()

        self._card_window_ids: list[int] = []
        self._card_widgets: list[ctk.CTkFrame] = []
        self._accent_buttons = []

        APPS_DIR.mkdir(exist_ok=True)
        all_scripts = sorted(p for p in APPS_DIR.glob("*.py") if not p.name.startswith("_"))
        query = self.search_var.get().strip().lower() if hasattr(self, "search_var") else ""

        if query:
            scripts = [
                p for p in all_scripts
                if query in p.stem.replace("_", " ").lower()
                or query in p.name.lower()
                or (query in ("cli", "terminal") and is_cli_script(p))
                or (query == "gui" and not is_cli_script(p))
            ]
        else:
            scripts = all_scripts

        self._visible_scripts = scripts

        if not scripts:
            current_query = self.search_var.get().strip() if hasattr(self, "search_var") else ""
            empty_msg = (
                f"No matching apps found for '{current_query}'."
                if current_query
                else "No apps found. Click '+ Add App' above to import a .py script."
            )
            empty_lbl = ctk.CTkLabel(
                canvas,
                text=empty_msg,
                text_color="gray85",
                fg_color=("gray85", "gray20"),
                corner_radius=10,
                padx=20,
                pady=14,
            )
            self._card_widgets.append(empty_lbl)
            win_id = canvas.create_window(320, 120, window=empty_lbl, anchor="center")
            self._card_window_ids.append(win_id)
            return



        for script in scripts:
            card = ctk.CTkFrame(canvas, corner_radius=12)
            card.grid_columnconfigure(1, weight=1)

            icon_img = get_app_icon(script, size=44)
            icon_lbl = ctk.CTkLabel(card, image=icon_img, text="")
            icon_lbl._image_ref = icon_img
            icon_lbl.grid(row=0, column=0, rowspan=2, padx=(14, 10), pady=(14, 10), sticky="nw")

            display_name = script.stem.replace("_", " ").title()
            ctk.CTkLabel(card, text=display_name, font=("Segoe UI", 16, "bold"), anchor="w").grid(
                row=0, column=1, columnspan=2, padx=(0, 14), pady=(14, 2), sticky="ew"
            )

            mode_tag = "CLI" if is_cli_script(script) else "GUI"
            ctk.CTkLabel(
                card,
                text=f"{script.name}  •  {mode_tag}",
                text_color="gray65",
                font=("Segoe UI", 12),
                anchor="w",
            ).grid(row=1, column=1, columnspan=2, padx=(0, 14), pady=(0, 10), sticky="ew")

            launch_btn = ctk.CTkButton(
                card, text="Launch", height=32, command=lambda p=script: self.launch_app(p)
            )
            launch_btn.grid(row=2, column=0, columnspan=2, padx=(14, 6), pady=(0, 14), sticky="ew")
            CTkTooltip(launch_btn, f"Launch {display_name} ({mode_tag})")
            self._accent_buttons.append(launch_btn)

            btn_group = ctk.CTkFrame(card, fg_color="transparent")
            btn_group.grid(row=2, column=2, padx=(0, 14), pady=(0, 14))

            icon_btn = ctk.CTkButton(
                btn_group,
                text="🖼️",
                width=32,
                height=32,
                fg_color="gray30",
                hover_color="gray22",
                command=lambda p=script: self.set_custom_icon(p),
            )
            icon_btn.grid(row=0, column=0, padx=(0, 4))
            CTkTooltip(icon_btn, f"Change icon for {display_name}")

            remove_btn = ctk.CTkButton(
                btn_group,
                text="✕",
                width=32,
                height=32,
                fg_color="gray30",
                hover_color="#a61e1e",
                command=lambda p=script: self.remove_app(p),
            )
            remove_btn.grid(row=0, column=1)
            CTkTooltip(remove_btn, f"Remove {display_name}")

            self._card_widgets.append(card)
            win_id = canvas.create_window(0, 0, window=card, anchor="nw")
            self._card_window_ids.append(win_id)

        self._apply_accent_color(_load_pyos_settings().get("accent_color", DEFAULT_ACCENT))
        self.after(20, self._layout_canvas_cards)
    def _focus_search(self, _event=None) -> str:
        if hasattr(self, "search_entry") and self.search_entry.winfo_exists():
            self.search_entry.focus_set()
            self.search_entry.select_range(0, "end")
        return "break"

    def _clear_search(self) -> None:
        if hasattr(self, "search_var"):
            self.search_var.set("")
        if hasattr(self, "search_entry") and self.search_entry.winfo_exists():
            self.search_entry.focus_set()

    def _launch_first_search_match(self, _event=None) -> None:
        matches = getattr(self, "_visible_scripts", [])
        if matches:
            self.launch_app(matches[0])
            self._clear_search()
    def _layout_canvas_cards(self) -> None:
        """Measures actual card dimensions and arranges them without overlap over the wallpaper."""
        if not self.winfo_exists() or not getattr(self, "_card_window_ids", None):
            return

        canvas = self.scroll._parent_canvas
        canvas.update_idletasks()
        canvas_w = canvas.winfo_width()
        if canvas_w <= 1:
            self.after(30, self._layout_canvas_cards)
            return

        pad = 16
        min_card_w = 240
        cols = max(1, min(3, (canvas_w - pad) // (min_card_w + pad)))
        card_w = max(min_card_w, (canvas_w - pad * (cols + 1)) // cols)

        # First pass: apply width so each card reports its true required height
        for win_id in self._card_window_ids:
            canvas.itemconfigure(win_id, width=card_w)
        canvas.update_idletasks()

        # Measure the tallest card in the grid so every row has clean clearance
        max_card_h = 140
        for card in getattr(self, "_card_widgets", []):
            if card.winfo_exists():
                max_card_h = max(max_card_h, card.winfo_reqheight())

        for idx, win_id in enumerate(self._card_window_ids):
            r, c = divmod(idx, cols)
            x = pad + c * (card_w + pad)
            y = pad + r * (max_card_h + pad)
            canvas.coords(win_id, x, y)
            canvas.tag_raise(win_id)

        total_rows = (len(self._card_window_ids) + cols - 1) // cols
        total_h = pad + total_rows * (max_card_h + pad)
        canvas.configure(scrollregion=(0, 0, canvas_w, total_h))

        if getattr(self, "_bg_canvas_item", None) is not None:
            canvas.tag_lower(self._bg_canvas_item)


    # --- Process Launching & Taskbar Tracking ---
    def launch_app(self, script_path: Path) -> None:
        if script_path.stem.lower() == "task_manager":
            for index, entry in enumerate(self.running_apps):
                same_script = entry["path"].resolve() == script_path.resolve()
                if same_script and entry["proc"].poll() is None:
                    self.focus_running_app(index)
                    return

        cli_mode = is_cli_script(script_path)
        py_cli, py_gui = get_python_interpreters()
        interpreter = py_cli if cli_mode else py_gui

        if not interpreter:
            messagebox.showerror(
                "Python Not Found",
                "PyOS is running as a standalone .exe and could not find Python on your system PATH to run this script.",
            )
            return

        child_env = _clean_child_env()

        if cli_mode:
            if os.name == "nt":
                cmd = f'"{interpreter}" "{script_path}" & echo. & pause'
                proc = subprocess.Popen(
                    f'cmd.exe /c "title {script_path.stem} && {cmd}"',
                    cwd=str(script_path.parent),
                    env=child_env,
                    creationflags=subprocess.CREATE_NEW_CONSOLE,
                )
            elif sys.platform == "darwin":
                shell_cmd = (
                    f"cd {shlex.quote(str(script_path.parent))} && "
                    f"{shlex.quote(interpreter)} {shlex.quote(str(script_path))}"
                )
                escaped_cmd = shell_cmd.replace("\\", "\\\\").replace('"', '\\"')
                apple_script = (
                    'tell application "Terminal"\n'
                    "    activate\n"
                    f'    do script "{escaped_cmd}"\n'
                    "end tell"
                )
                proc = subprocess.Popen(["osascript", "-e", apple_script], env=child_env)
            else:
                proc = subprocess.Popen(
                    [interpreter, str(script_path)],
                    cwd=str(script_path.parent),
                    env=child_env,
                )
        else:
            proc = subprocess.Popen(
                [interpreter, str(script_path)],
                cwd=str(script_path.parent),
                env=child_env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
            )

            def _watch_early_crash(p=proc, name=script_path.name):
                try:
                    _, err = p.communicate(timeout=1.0)
                    if p.returncode not in (0, None) and err:
                        self.after(0, lambda: messagebox.showerror(f"{name} Error", err[-800:]))
                except subprocess.TimeoutExpired:
                    pass

            threading.Thread(target=_watch_early_crash, daemon=True).start()
        display_name = script_path.stem.replace("_", " ").title()
        self.running_apps.append(
            {
                "name": display_name,
                "path": script_path,
                "proc": proc,
                "mode": "CLI" if cli_mode else "GUI",
            }
        )
        self._render_taskbar()

    def _poll_running_apps(self) -> None:
        """Removes apps whose processes have exited and refreshes the taskbar."""
        if not self.winfo_exists():
            return

        still_running = [entry for entry in self.running_apps if entry["proc"].poll() is None]
        if len(still_running) != len(self.running_apps):
            self.running_apps = still_running
            self._render_taskbar()

        self.after(1000, self._poll_running_apps)

    def focus_running_app(self, index: int) -> None:
        if 0 <= index < len(self.running_apps):
            proc = self.running_apps[index]["proc"]
            if proc.poll() is None:
                focus_process_window(proc.pid)

    def _render_taskbar(self) -> None:
        for widget in self.taskbar_items_frame.winfo_children():
            widget.destroy()

        if not self.running_apps:
            self.close_all_btn.configure(state="disabled")
            ctk.CTkLabel(
                self.taskbar_items_frame,
                text="No active apps",
                text_color="gray60",
                font=("Segoe UI", 12),
            ).pack(side="left", padx=4)
            return

        self.close_all_btn.configure(state="normal")
        for idx, entry in enumerate(self.running_apps):
            pill = ctk.CTkFrame(
                self.taskbar_items_frame,
                corner_radius=8,
                fg_color=("gray82", "gray24"),
            )
            pill.pack(side="left", padx=4, pady=2)

            # Icon button: clicking restores & brings the app window to front
            mini_icon = get_app_icon(entry["path"], size=26)
            icon_btn = ctk.CTkButton(
                pill,
                image=mini_icon,
                text="",
                width=32,
                height=30,
                corner_radius=6,
                fg_color="transparent",
                hover_color=("gray72", "gray32"),
                command=lambda i=idx: self.focus_running_app(i),
            )
            icon_btn._image_ref = mini_icon
            icon_btn.pack(side="left", padx=(4, 2), pady=3)
            CTkTooltip(icon_btn, f"{entry['name']} ({entry['mode']})")

            # Small close button beside the icon
            close_btn = ctk.CTkButton(
                pill,
                text="✕",
                width=20,
                height=24,
                corner_radius=6,
                fg_color="transparent",
                text_color=("gray20", "gray85"),
                hover_color="#c92a2a",
                command=lambda i=idx: self.close_running_app(i),
            )
            close_btn.pack(side="left", padx=(0, 4), pady=3)
            CTkTooltip(close_btn, f"Close {entry['name']}")



    def _terminate_proc(self, proc: subprocess.Popen) -> None:
        if proc.poll() is None:
            proc.terminate()
        try:
            proc.wait(timeout=1.5)
        except subprocess.TimeoutExpired:
            proc.kill()

    def close_running_app(self, index: int) -> None:
        if 0 <= index < len(self.running_apps):
            entry = self.running_apps.pop(index)
            self._terminate_proc(entry["proc"])
            self._render_taskbar()

    def close_all_apps(self) -> None:
        for entry in self.running_apps:
            self._terminate_proc(entry["proc"])
        self.running_apps.clear()
        self._render_taskbar()

    def lock_now(self) -> None:
        self.close_all_apps()
        self.on_lock()
    def _setup_wallpaper_layer(self) -> None:
        """Renders the wallpaper directly onto the scrollable app grid canvas."""
        self._wallpaper_source: Image.Image | None = None
        self._wallpaper_size: tuple[int, int] = (0, 0)
        self._bg_canvas_item: int | None = None
        self._tk_wallpaper = None

        # Hide CTkScrollableFrame's solid internal frame so the canvas wallpaper shows through
        if hasattr(self.scroll, "_frame"):
            self.scroll._frame.place_forget()

        self._load_saved_wallpaper()
        self.scroll._parent_canvas.bind("<Configure>", self._on_desktop_resize, add="+")

    def _on_desktop_resize(self, _event=None) -> None:
        if self._wallpaper_source is not None:
            self._render_wallpaper()
        self._layout_canvas_cards()


    def _load_saved_wallpaper(self) -> None:
        cfg = _load_pyos_settings()
        wp_str = cfg.get("wallpaper", "")
        self._wallpaper_source = None
        self._wallpaper_size = (0, 0)

        if wp_str and Path(wp_str).is_file():
            try:
                with Image.open(wp_str) as img:
                    self._wallpaper_source = img.convert("RGB")
            except Exception:
                self._wallpaper_source = None

        self._render_wallpaper()

    def _render_wallpaper(self) -> None:
        canvas = self.scroll._parent_canvas
        if self._wallpaper_source is None:
            if self._bg_canvas_item is not None:
                canvas.delete(self._bg_canvas_item)
                self._bg_canvas_item = None
            self._tk_wallpaper = None
            return

        w = max(canvas.winfo_width(), 640)
        h = max(canvas.winfo_height(), 380)
        if (w, h) == self._wallpaper_size:
            return
        self._wallpaper_size = (w, h)

        src_w, src_h = self._wallpaper_source.size
        scale = max(w / src_w, h / src_h)
        new_w, new_h = int(src_w * scale), int(src_h * scale)
        resized = self._wallpaper_source.resize((new_w, new_h), Image.Resampling.LANCZOS)

        left = (new_w - w) // 2
        top = (new_h - h) // 2
        cropped = resized.crop((left, top, left + w, top + h))

        self._tk_wallpaper = ImageTk.PhotoImage(cropped)
        if self._bg_canvas_item is None:
            self._bg_canvas_item = canvas.create_image(0, 0, anchor="nw", image=self._tk_wallpaper)
        else:
            canvas.itemconfig(self._bg_canvas_item, image=self._tk_wallpaper)
        canvas.tag_lower(self._bg_canvas_item)

    def choose_wallpaper(self) -> None:
        path_str = filedialog.askopenfilename(
            title="Select Desktop Wallpaper",
            filetypes=[("Image Files", "*.png *.jpg *.jpeg *.webp *.bmp")],
        )
        if not path_str:
            return

        WALLPAPERS_DIR.mkdir(exist_ok=True)
        src = Path(path_str)
        dest = WALLPAPERS_DIR / f"active_wallpaper{src.suffix.lower()}"
        try:
            shutil.copy2(src, dest)
            cfg = _load_pyos_settings()
            cfg["wallpaper"] = str(dest)
            SETTINGS_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
            self._load_saved_wallpaper()
            NotificationToast.show(self, "Wallpaper Updated", f"Applied {src.name} to desktop.")
        except Exception as err:
            messagebox.showerror("Wallpaper Error", f"Could not set wallpaper:\n{err}")

    def choose_accent_color(self) -> None:
        cfg = _load_pyos_settings()
        current_hex = cfg.get("accent_color", DEFAULT_ACCENT)
        picked = colorchooser.askcolor(color=current_hex, title="Pick PyOS Accent Color")
        hex_color = picked[1]
        if not hex_color:
            return

        cfg["accent_color"] = hex_color
        SETTINGS_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        self._apply_accent_color(hex_color)
        NotificationToast.show(self, "Accent Theme Updated", f"Accent color set to {hex_color}.")

    def _apply_accent_color(self, hex_color: str) -> None:
        """Applies custom accent hex color to primary hub buttons and card launch buttons."""
        for btn in getattr(self, "_accent_buttons", []):
            if btn.winfo_exists():
                btn.configure(fg_color=hex_color)
    def _poll_notifications(self) -> None:
        """Checks notifications.json for alerts sent by running apps and displays them."""
        if not self.winfo_exists():
            return

        if NOTIFY_FILE.exists():
            try:
                raw = NOTIFY_FILE.read_text(encoding="utf-8").strip()
                if raw:
                    items = json.loads(raw)
                    NOTIFY_FILE.write_text("[]", encoding="utf-8")
                    if isinstance(items, list):
                        for item in items:
                            NotificationToast.show(
                                self,
                                title=str(item.get("title", "PyOS Alert")),
                                message=str(item.get("message", "")),
                                duration_ms=int(item.get("duration_ms", 3500)),
                            )
            except (json.JSONDecodeError, OSError):
                pass

        self.after(800, self._poll_notifications)


    # --- Auto-Updater (PyOS.exe + Default apps.zip) ---
    # --- Auto-Updater (Windows PyOS.exe + macOS PyOS-macOS.zip + Default apps.zip) ---
    def check_for_updates(self, silent: bool = False) -> None:
        """Checks GitHub Releases in the background for newer PyOS binaries and apps.zip."""
        if hasattr(self, "update_btn") and self.update_btn.winfo_exists():
            self.update_btn.configure(state="disabled", text="Checking...")

        def worker():
            try:
                req = urllib.request.Request(
                    LATEST_RELEASE_API,
                    headers={
                        "User-Agent": f"PyOS-Updater/{APP_VERSION}",
                        "Accept": "application/vnd.github+json",
                    },
                )
                with urllib.request.urlopen(req, timeout=10, context=_get_ssl_context()) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))

                latest_tag = str(payload.get("tag_name", "")).strip()
                notes = str(payload.get("body") or "Bug fixes and app improvements.").strip()
                assets = payload.get("assets") or []

                exe_url = None
                mac_zip_url = None
                apps_zip_url = None
                for asset in assets:
                    name = str(asset.get("name", "")).lower()
                    url = asset.get("browser_download_url")
                    if name == "pyos.exe" or (name.startswith("pyos") and name.endswith(".exe")):
                        exe_url = url
                    elif name == "pyos-macos.zip" or ("macos" in name and name.endswith(".zip")):
                        mac_zip_url = url
                    elif name == "apps.zip":
                        apps_zip_url = url

                platform_bin_url = mac_zip_url if sys.platform == "darwin" else exe_url
                self.after(
                    0,
                    lambda: self._on_update_checked(
                        latest_tag, platform_bin_url, apps_zip_url, notes, None, silent
                    ),
                )
            except Exception as err:
                self.after(0, lambda e=str(err): self._on_update_checked("", None, None, "", e, silent))

        threading.Thread(target=worker, daemon=True).start()

    def _on_update_checked(
        self,
        latest_tag: str,
        bin_url: str | None,
        apps_zip_url: str | None,
        notes: str,
        error: str | None,
        silent: bool,
    ) -> None:
        if not self.winfo_exists():
            return
        if hasattr(self, "update_btn") and self.update_btn.winfo_exists():
            self.update_btn.configure(state="normal", text=f"v{APP_VERSION}")

        if error:
            if not silent:
                messagebox.showerror("Update Check Failed", f"Could not reach update server:\n{error}")
            return

        if not latest_tag or _parse_version(latest_tag) <= _parse_version(APP_VERSION):
            if not silent:
                NotificationToast.show(
                    self, "PyOS Up to Date", f"You are running the latest version (v{APP_VERSION})."
                )
            return

        short_notes = notes[:300] + ("..." if len(notes) > 300 else "")

        if not bin_url and not apps_zip_url:
            if not silent:
                if messagebox.askyesno(
                    "Update Available",
                    f"PyOS {latest_tag} is out, but no release binary was attached.\n"
                    f"Open the GitHub Releases page in your browser?",
                ):
                    webbrowser.open_new_tab(RELEASES_PAGE_URL)
            return

        included = []
        if bin_url:
            included.append("PyOS Hub (PyOS.app)" if sys.platform == "darwin" else "PyOS Hub (PyOS.exe)")
        if apps_zip_url:
            included.append("Default Apps (apps.zip)")

        prompt = (
            f"A new version of PyOS is available!\n\n"
            f"Current version: v{APP_VERSION}\n"
            f"Latest version:  {latest_tag}\n"
            f"Included:        {', '.join(included)}\n\n"
            f"Release Notes:\n{short_notes}\n\n"
            f"Install now? (Your custom apps, users, icons, and settings will be preserved.)"
        )
        if messagebox.askyesno("PyOS Update Available", prompt):
            self._download_and_apply_update(bin_url, apps_zip_url, latest_tag)

    def _download_and_apply_update(
        self, bin_url: str | None, apps_zip_url: str | None, version_tag: str
    ) -> None:
        if hasattr(self, "update_btn") and self.update_btn.winfo_exists():
            self.update_btn.configure(state="disabled", text="Updating...")
        NotificationToast.show(self, "Downloading Update", f"Fetching PyOS {version_tag}...")

        def worker():
            try:
                tmp_dir = Path(tempfile.gettempdir())
                headers = {"User-Agent": f"PyOS-Updater/{APP_VERSION}"}
                updated_apps_count = 0

                # 1. Download and extract default apps.zip (preserves user-added custom apps)
                if apps_zip_url:
                    staged_zip = tmp_dir / f"pyos_apps_{os.getpid()}.zip"
                    req_zip = urllib.request.Request(apps_zip_url, headers=headers)
                    with urllib.request.urlopen(req_zip, timeout=60, context=_get_ssl_context()) as resp:
                        staged_zip.write_bytes(resp.read())


                    updated_apps_count = self._extract_default_apps(staged_zip)
                    staged_zip.unlink(missing_ok=True)

                # 2. Stage platform binary if running as a compiled executable / .app bundle
                staged_target: Path | None = None
                if bin_url and getattr(sys, "frozen", False):
                    if sys.platform == "darwin":
                        staged_mac_zip = tmp_dir / f"PyOS_mac_{os.getpid()}.zip"
                        extract_dir = tmp_dir / f"pyos_extract_{os.getpid()}"
                        req_mac = urllib.request.Request(bin_url, headers=headers)
                        with urllib.request.urlopen(req_mac, timeout=90, context=_get_ssl_context()) as resp:
                            data = resp.read()

                        if len(data) < 1_000_000 or not data.startswith(b"PK"):
                            raise RuntimeError("Downloaded PyOS-macOS.zip was invalid or incomplete.")
                        staged_mac_zip.write_bytes(data)

                        shutil.rmtree(extract_dir, ignore_errors=True)
                        extract_dir.mkdir(parents=True, exist_ok=True)
                        subprocess.run(
                            ["ditto", "-x", "-k", str(staged_mac_zip), str(extract_dir)],
                            check=True,
                        )
                        staged_mac_zip.unlink(missing_ok=True)

                        found_apps = list(extract_dir.rglob("PyOS.app"))
                        if not found_apps:
                            raise RuntimeError("PyOS.app was not found inside PyOS-macOS.zip.")
                        staged_target = found_apps[0]
                    else:
                        staged_exe = tmp_dir / f"PyOS_update_{os.getpid()}.exe"
                        req_exe = urllib.request.Request(bin_url, headers=headers)
                        with urllib.request.urlopen(req_exe, timeout=90, context=_get_ssl_context()) as resp:
                            data = resp.read()

                        if len(data) < 1_000_000 or not data.startswith(b"MZ"):
                            raise RuntimeError("Downloaded PyOS.exe was invalid or incomplete.")
                        staged_exe.write_bytes(data)
                        staged_target = staged_exe

                self.after(0, lambda: self._finish_update(staged_target, updated_apps_count, version_tag))
            except Exception as err:
                self.after(0, lambda e=str(err): self._on_download_failed(e))

        threading.Thread(target=worker, daemon=True).start()

    def _launch_updater_script(self, staged_target: Path) -> None:
        """Swaps PyOS.exe (Windows) or PyOS.app (macOS) after this process exits, then relaunches."""
        pid = os.getpid()

        if sys.platform == "darwin":
            exe_path = Path(sys.executable).resolve()
            current_app = next((p for p in exe_path.parents if p.suffix == ".app"), None)
            if current_app is None:
                webbrowser.open_new_tab(RELEASES_PAGE_URL)
                return

            base_dir = current_app.parent
            current_runtime = base_dir / "runtime"
            staged_dir = staged_target.parent
            staged_runtime = staged_dir / "runtime"
            sh_path = Path(tempfile.gettempdir()) / f"pyos_swap_{pid}.sh"

            runtime_swap_cmd = ""
            if staged_runtime.is_dir():
                runtime_swap_cmd = (
                    f"rm -rf {shlex.quote(str(current_runtime))}\n"
                    f"mv {shlex.quote(str(staged_runtime))} {shlex.quote(str(current_runtime))}\n"
                    f"xattr -cr {shlex.quote(str(current_runtime))} 2>/dev/null || true\n"
                )

            sh_script = f"""#!/bin/bash
while kill -0 {pid} 2>/dev/null; do
    sleep 1
done
rm -rf {shlex.quote(str(current_app))}
mv {shlex.quote(str(staged_target))} {shlex.quote(str(current_app))}
xattr -cr {shlex.quote(str(current_app))} 2>/dev/null || true
{runtime_swap_cmd}rm -rf {shlex.quote(str(staged_dir))}
sleep 1
open -n {shlex.quote(str(current_app))}
rm -f "$0"
"""
            sh_path.write_text(sh_script, encoding="utf-8")
            sh_path.chmod(0o755)
            self.close_all_apps()

            subprocess.Popen(
                ["/bin/bash", str(sh_path)],
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self.winfo_toplevel().destroy()
            sys.exit(0)


        if os.name != "nt":
            webbrowser.open_new_tab(RELEASES_PAGE_URL)
            return

        current_exe = Path(sys.executable).resolve()
        bat_path = Path(tempfile.gettempdir()) / f"pyos_swap_{pid}.bat"

        bat_script = f"""@echo off
:wait_loop
tasklist /FI "PID eq {pid}" 2>NUL | find /I "{pid}" >NUL
if "%ERRORLEVEL%"=="0" (
    timeout /t 1 /nobreak >NUL
    goto wait_loop
)
move /Y "{staged_target}" "{current_exe}" >NUL
timeout /t 2 /nobreak >NUL
set "PYINSTALLER_RESET_ENVIRONMENT=1"
start "" "{current_exe}"
del "%~f0"
"""

        bat_path.write_text(bat_script, encoding="utf-8")
        self.close_all_apps()

        clean_env = os.environ.copy()
        clean_env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"

        subprocess.Popen(
            ["cmd.exe", "/c", str(bat_path)],
            env=clean_env,
            creationflags=subprocess.CREATE_NO_WINDOW,
            close_fds=True,
        )
        self.winfo_toplevel().destroy()
        sys.exit(0)



    def _extract_default_apps(self, zip_path: Path) -> int:
        """Extracts .py files from apps.zip into APPS_DIR without deleting custom user apps."""
        APPS_DIR.mkdir(exist_ok=True)
        count = 0
        with zipfile.ZipFile(zip_path, "r") as zf:
            for member in zf.infolist():
                if member.is_dir():
                    continue
                # Support zips structured either as "notes.py" or "apps/notes.py"
                rel_name = Path(member.filename).name
                if not rel_name.endswith(".py"):
                    continue
                dest = APPS_DIR / rel_name
                dest.write_bytes(zf.read(member))
                count += 1
        return count

    def _on_download_failed(self, error: str) -> None:
        if not self.winfo_exists():
            return
        if hasattr(self, "update_btn") and self.update_btn.winfo_exists():
            self.update_btn.configure(state="normal", text=f"v{APP_VERSION}")
        messagebox.showerror("Update Failed", f"Could not apply update:\n{error}")

    def _finish_update(self, staged_exe: Path | None, updated_apps: int, version_tag: str) -> None:
        if not self.winfo_exists():
            return

        if updated_apps > 0:
            self.load_apps()

        if staged_exe is not None:
            self._launch_updater_script(staged_exe)
            return

        # Apps-only update (or running directly from main.py source)
        if hasattr(self, "update_btn") and self.update_btn.winfo_exists():
            self.update_btn.configure(state="normal", text=f"v{APP_VERSION}")
        NotificationToast.show(
            self,
            "Apps Updated",
            f"Updated {updated_apps} default app file(s) from {version_tag}.",
        )


class PyOS(ctk.CTk):
    """Root window managing session state and inactivity auto-lock."""
    def __init__(self):
        super().__init__()
        self.title("PyOS")
        ico_path = get_bundled_resource("pyos.ico")
        if ico_path.exists():
            def _apply_window_icon():
                try:
                    self.iconbitmap(default=str(ico_path))
                    with Image.open(ico_path) as im:
                        ico_64 = ImageTk.PhotoImage(im.resize((64, 64), Image.Resampling.LANCZOS))
                        ico_32 = ImageTk.PhotoImage(im.resize((32, 32), Image.Resampling.LANCZOS))
                        self._win_icons = (ico_64, ico_32)
                        self.iconphoto(True, ico_64, ico_32)
                except Exception:
                    pass

            self.after(250, _apply_window_icon)


        self.geometry("860x560")
        self.minsize(680, 460)
        
        self.security = SecurityManager(USERS_FILE)
        self.current_view = None
        self.idle_timer = None
        self._last_mode = None

        self.bind_all("<Key>", self._reset_idle)
        self.bind_all("<Motion>", self._reset_idle)

        self._sync_live_theme()
        self.show_login()

    def _sync_live_theme(self) -> None:
        if not self.winfo_exists():
            return

        cfg = _load_pyos_settings()
        current_mode = str(cfg.get("appearance_mode", "dark")).lower()
        if current_mode != self._last_mode:
            ctk.set_appearance_mode(current_mode)
            self._last_mode = current_mode

        self.after(1000, self._sync_live_theme)


    def _clear_view(self) -> None:
        if self.current_view is not None:
            self.current_view.destroy()
            self.current_view = None

    def show_login(self) -> None:
        if self.idle_timer:
            self.after_cancel(self.idle_timer)
            self.idle_timer = None
        self._clear_view()
        self.current_view = AuthFrame(self, self.security, on_success=self.show_desktop)
        self.current_view.place(relx=0.5, rely=0.5, anchor="center")

    def show_desktop(self, username: str) -> None:
        self._clear_view()
        self.current_view = DesktopFrame(self, username=username, on_lock=self.show_login)
        self.current_view.pack(fill="both", expand=True)
        self._reset_idle()

    def _reset_idle(self, _event=None) -> None:
        if isinstance(self.current_view, DesktopFrame):
            if self.idle_timer:
                self.after_cancel(self.idle_timer)
            self.idle_timer = self.after(IDLE_TIMEOUT_MS, self.current_view.lock_now)


if __name__ == "__main__":
    APPS_DIR.mkdir(exist_ok=True)
    app = PyOS()
    app.mainloop()
