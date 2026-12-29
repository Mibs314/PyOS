import json
import os
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from tkinter import messagebox
import customtkinter as ctk

from _notify import send_notification

PYOS_DIR = Path(__file__).resolve().parent.parent
SETTINGS_FILE = PYOS_DIR / "settings.json"

# Match PyOS theme if settings.json exists
_mode, _theme = "dark", "blue"
if SETTINGS_FILE.exists():
    try:
        _data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        _mode = _data.get("appearance_mode", _mode)
        _theme = _data.get("color_theme", _theme)
    except (json.JSONDecodeError, OSError):
        pass

ctk.set_appearance_mode(_mode)
ctk.set_default_color_theme(_theme)

FEATURED_PACKAGES = [
    ("psutil", "System & Hardware Info", "Powers CPU, RAM, disk, and process monitoring tools."),
    ("pillow", "Image Processing (PIL)", "Load, resize, filter, and display images in CustomTkinter."),
    ("requests", "HTTP & Web APIs", "Fetch web data, weather, and REST APIs easily."),
    ("pygame", "Audio & 2D Graphics", "Play MP3/WAV audio files or build arcade mini-games."),
    ("pyperclip", "Clipboard Manager", "Read and copy text to the system clipboard reliably."),
    ("matplotlib", "Charts & Graphing", "Plot data visualizations and math graphs."),
    ("qrcode", "QR Code Generator", "Generate scannable QR codes from links or text."),
    ("rich", "Enhanced CLI Output", "Formatted tables, colors, and progress bars for terminal apps."),
]

def get_target_python() -> str:
    """Targets PyOS_Portable/runtime/python.exe when present, otherwise current Python."""
    bundled = PYOS_DIR / "runtime" / "python.exe"
    if os.name == "nt" and bundled.exists():
        return str(bundled)
    return sys.executable


class AppStore(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("PyOS App Store & Package Manager")
        self.geometry("760x580")
        self.minsize(660, 500)

        self.target_py = get_target_python()
        self.installed_map: dict[str, str] = {}
        self.is_busy = False

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # --- Top Header & PyPI Search Bar ---
        top = ctk.CTkFrame(self, corner_radius=12)
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))
        top.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(top, text="PyOS Store", font=("Segoe UI", 20, "bold")).grid(
            row=0, column=0, padx=16, pady=12, sticky="w"
        )

        self.search_entry = ctk.CTkEntry(
            top, placeholder_text="Search any PyPI package (e.g. numpy, beautifulsoup4)...", height=34
        )
        self.search_entry.grid(row=0, column=1, padx=(8, 8), pady=12, sticky="ew")
        self.search_entry.bind("<Return>", lambda _: self.search_pypi())

        self.search_btn = ctk.CTkButton(top, text="Search PyPI", width=110, height=34, command=self.search_pypi)
        self.search_btn.grid(row=0, column=2, padx=(0, 16), pady=12)

        # --- View Switcher ---
        nav = ctk.CTkFrame(self, fg_color="transparent")
        nav.grid(row=1, column=0, sticky="ew", padx=16, pady=4)
        nav.grid_columnconfigure(1, weight=1)

        self.tab_view = ctk.CTkSegmentedButton(
            nav,
            values=["Featured Libraries", "Search Result", "Installed Runtime"],
            command=self._on_tab_change,
        )
        self.tab_view.set("Featured Libraries")
        self.tab_view.grid(row=0, column=0, sticky="w")

        runtime_label = "Portable runtime/" if "runtime" in self.target_py.lower() else "System Python"
        ctk.CTkLabel(nav, text=f"Target: {runtime_label}", text_color="gray70", font=("Segoe UI", 12)).grid(
            row=0, column=1, sticky="e"
        )

        # --- Main Scrollable Content ---
        self.scroll = ctk.CTkScrollableFrame(self)
        self.scroll.grid(row=2, column=0, sticky="nsew", padx=16, pady=8)
        self.scroll.grid_columnconfigure(0, weight=1)

        # --- Live Pip Console Output ---
        console_frame = ctk.CTkFrame(self, corner_radius=10)
        console_frame.grid(row=3, column=0, sticky="ew", padx=16, pady=(4, 16))
        console_frame.grid_columnconfigure(0, weight=1)

        self.status_lbl = ctk.CTkLabel(
            console_frame, text="Ready", font=("Segoe UI", 12, "bold"), text_color="gray75"
        )
        self.status_lbl.grid(row=0, column=0, padx=12, pady=(6, 2), sticky="w")

        self.log_box = ctk.CTkTextbox(console_frame, height=95, font=("Consolas", 11))
        self.log_box.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="ew")
        self.log_box.insert("1.0", f"Using interpreter: {self.target_py}\n")
        self.log_box.configure(state="disabled")

        self.last_search_result = None
        self.refresh_installed(render_after=True)

    # --- Logging & Thread Helpers ---
    def _log(self, text: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.insert("end", text)
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _on_tab_change(self, value: str) -> None:
        if value == "Featured Libraries":
            self._render_featured()
        elif value == "Search Result":
            self._render_search_result()
        elif value == "Installed Runtime":
            self._render_installed()

    # --- Query Installed Packages ---
    def refresh_installed(self, render_after: bool = False) -> None:
        def worker():
            try:
                out = subprocess.check_output(
                    [self.target_py, "-m", "pip", "list", "--format=json"],
                    text=True,
                    stderr=subprocess.DEVNULL,
                )
                items = json.loads(out)
                mapping = {item["name"].lower(): item["version"] for item in items}
            except Exception:
                mapping = {}

            def finish():
                self.installed_map = mapping
                if render_after:
                    self._on_tab_change(self.tab_view.get())

            self.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    # --- Search PyPI JSON API ---
    def search_pypi(self) -> None:
        query = self.search_entry.get().strip()
        if not query:
            return

        self.status_lbl.configure(text=f"Searching PyPI for '{query}'...")
        self.search_btn.configure(state="disabled")

        def worker():
            safe_name = urllib.parse.quote(query.lower())
            url = f"https://pypi.org{safe_name}/json"
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "PyOS-AppStore/1.0"})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                info = payload.get("info", {})
                result = {
                    "found": True,
                    "name": info.get("name", query),
                    "version": info.get("version", "latest"),
                    "summary": info.get("summary") or "No description provided on PyPI.",
                    "author": info.get("author") or "Unknown",
                }
            except urllib.error.HTTPError as err:
                result = {"found": False, "error": f"Package '{query}' was not found on PyPI (HTTP {err.code})."}
            except Exception as err:
                result = {"found": False, "error": f"Network error: {err}"}

            def finish():
                self.search_btn.configure(state="normal")
                self.status_lbl.configure(text="Ready")
                self.last_search_result = result
                self.tab_view.set("Search Result")
                self._render_search_result()

            self.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    # --- Install / Uninstall Execution ---
    def run_pip_action(self, action: str, pkg_name: str) -> None:
        if self.is_busy:
            messagebox.showinfo("Busy", "Please wait for the current pip task to finish.")
            return

        if action == "uninstall":
            if pkg_name.lower() in {"pip", "setuptools", "wheel", "customtkinter"}:
                messagebox.showwarning("Protected Package", f"'{pkg_name}' is required by PyOS and cannot be removed.")
                return
            if not messagebox.askyesno("Uninstall Package", f"Uninstall '{pkg_name}' from PyOS runtime?"):
                return

        self.is_busy = True
        self.status_lbl.configure(text=f"Running: pip {action} {pkg_name}...")
        self._log(f"\n> pip {action} {pkg_name}\n")

        cmd = [self.target_py, "-m", "pip", action]
        if action == "uninstall":
            cmd.append("-y")
        cmd.append(pkg_name)

        def worker():
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                )
                assert proc.stdout is not None
                for line in proc.stdout:
                    self.after(0, self._log, line)
                code = proc.wait()
            except Exception as err:
                self.after(0, self._log, f"Error: {err}\n")
                code = 1

            def finish():
                self.is_busy = False
                if code == 0:
                    self.status_lbl.configure(text=f"Completed: {action} {pkg_name}")
                    self._log(f"Done ({pkg_name}).\n")
                    action_label = "Installed" if action == "install" else "Uninstalled"
                    send_notification(
                        f"Package {action_label}",
                        f"{pkg_name} was {action}ed successfully.",
                    )
                else:
                    self.status_lbl.configure(text=f"Failed: {action} {pkg_name}")
                self.refresh_installed(render_after=True)

            self.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    # --- UI Card Renderers ---
    def _clear_scroll(self) -> None:
        for w in self.scroll.winfo_children():
            w.destroy()

    def _make_package_row(self, row_idx: int, name: str, subtitle: str, desc: str) -> None:
        card = ctk.CTkFrame(self.scroll, corner_radius=10)
        card.grid(row=row_idx, column=0, sticky="ew", padx=6, pady=5)
        card.grid_columnconfigure(0, weight=1)

        installed_ver = self.installed_map.get(name.lower())
        badge = f"  •  Installed (v{installed_ver})" if installed_ver else ""

        ctk.CTkLabel(card, text=f"{name} — {subtitle}{badge}", font=("Segoe UI", 14, "bold")).grid(
            row=0, column=0, padx=14, pady=(10, 2), sticky="w"
        )
        ctk.CTkLabel(
            card, text=desc, text_color="gray70", font=("Segoe UI", 12), wraplength=520, justify="left"
        ).grid(row=1, column=0, padx=14, pady=(0, 10), sticky="w")

        if installed_ver:
            ctk.CTkButton(
                card,
                text="Uninstall",
                width=95,
                height=30,
                fg_color="#c92a2a",
                hover_color="#a61e1e",
                command=lambda p=name: self.run_pip_action("uninstall", p),
            ).grid(row=0, column=1, rowspan=2, padx=14)
        else:
            ctk.CTkButton(
                card,
                text="Install",
                width=95,
                height=30,
                fg_color="#2b8a3e",
                hover_color="#237032",
                command=lambda p=name: self.run_pip_action("install", p),
            ).grid(row=0, column=1, rowspan=2, padx=14)

    def _render_featured(self) -> None:
        self._clear_scroll()
        for idx, (pkg, title, desc) in enumerate(FEATURED_PACKAGES):
            self._make_package_row(idx, pkg, title, desc)

    def _render_search_result(self) -> None:
        self._clear_scroll()
        if not self.last_search_result:
            ctk.CTkLabel(
                self.scroll, text="Type a package name in the search bar above to look it up on PyPI.", text_color="gray70"
            ).grid(row=0, column=0, pady=30)
            return

        if not self.last_search_result["found"]:
            ctk.CTkLabel(self.scroll, text=self.last_search_result["error"], text_color="#ff6b6b").grid(
                row=0, column=0, pady=30
            )
            return

        res = self.last_search_result
        self._make_package_row(
            0,
            res["name"],
            f"Latest v{res['version']} (by {res['author']})",
            res["summary"],
        )

    def _render_installed(self) -> None:
        self._clear_scroll()
        if not self.installed_map:
            ctk.CTkLabel(self.scroll, text="No installed packages detected.", text_color="gray70").grid(
                row=0, column=0, pady=30
            )
            return

        for idx, (name, ver) in enumerate(sorted(self.installed_map.items())):
            self._make_package_row(idx, name, f"Version {ver}", "Installed in your PyOS Python runtime.")


if __name__ == "__main__":
    app = AppStore()
    app.mainloop()
