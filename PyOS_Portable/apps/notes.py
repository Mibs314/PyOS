import json
import sys
from pathlib import Path
from tkinter import filedialog, messagebox
import customtkinter as ctk

from _notify import send_notification

APPS_DIR = Path(__file__).resolve().parent
PYOS_DIR = APPS_DIR.parent
SETTINGS_FILE = PYOS_DIR / "settings.json"
NOTES_DIR = PYOS_DIR / "notes"

TEXT_FILETYPES = [
    ("Text & Code Files", "*.txt *.md *.py *.json *.log *.csv *.ini *.cfg"),
    ("Text Documents", "*.txt"),
    ("Markdown Files", "*.md"),
    ("Python Scripts", "*.py"),
    ("All Files", "*.*"),
]


def _read_settings() -> dict:
    if SETTINGS_FILE.exists():
        try:
            return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {}


_cfg = _read_settings()
ctk.set_appearance_mode(_cfg.get("appearance_mode", "dark"))
ctk.set_default_color_theme(_cfg.get("color_theme", "blue"))


class NotesApp(ctk.CTk):
    def __init__(self, initial_file: str | None = None):
        super().__init__()
        self.title("PyOS Notes")
        self.geometry("920x620")
        self.minsize(720, 480)

        NOTES_DIR.mkdir(exist_ok=True)
        self.current_file: Path | None = None
        self.is_dirty: bool = False
        self.font_size: int = 14
        self._last_mode: str | None = None

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # --- Top Toolbar ---
        toolbar = ctk.CTkFrame(self, corner_radius=12)
        toolbar.grid(row=0, column=0, columnspan=2, sticky="ew", padx=14, pady=(14, 6))
        toolbar.grid_columnconfigure(4, weight=1)

        ctk.CTkButton(toolbar, text="+ New", width=75, command=self.new_note).grid(
            row=0, column=0, padx=(12, 4), pady=10
        )
        ctk.CTkButton(toolbar, text="Open...", width=80, command=self.open_dialog).grid(
            row=0, column=1, padx=4, pady=10
        )
        ctk.CTkButton(
            toolbar,
            text="Save",
            width=75,
            fg_color="#2b8a3e",
            hover_color="#237032",
            command=self.save_file,
        ).grid(row=0, column=2, padx=4, pady=10)

        ctk.CTkButton(toolbar, text="Save As...", width=85, command=self.save_as_dialog).grid(
            row=0, column=3, padx=4, pady=10
        )

        self.file_lbl = ctk.CTkLabel(
            toolbar, text="Untitled Note", font=("Segoe UI", 13, "bold"), text_color="gray75"
        )
        self.file_lbl.grid(row=0, column=4, padx=14, sticky="w")

        ctk.CTkButton(toolbar, text="A-", width=38, command=lambda: self.change_font(-2)).grid(
            row=0, column=5, padx=2, pady=10
        )
        ctk.CTkButton(toolbar, text="A+", width=38, command=lambda: self.change_font(2)).grid(
            row=0, column=6, padx=(2, 12), pady=10
        )

        # --- Left Quick-Notes Sidebar ---
        sidebar = ctk.CTkFrame(self, width=210, corner_radius=12)
        sidebar.grid(row=1, column=0, sticky="nsew", padx=(14, 6), pady=6)
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        sidebar.grid_rowconfigure(1, weight=1)

        side_head = ctk.CTkFrame(sidebar, fg_color="transparent")
        side_head.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        side_head.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(side_head, text="Saved Notes", font=("Segoe UI", 14, "bold")).grid(
            row=0, column=0, sticky="w"
        )
        ctk.CTkButton(side_head, text="↻", width=30, height=26, command=self.refresh_sidebar).grid(
            row=0, column=1, sticky="e"
        )

        self.notes_scroll = ctk.CTkScrollableFrame(sidebar, fg_color="transparent")
        self.notes_scroll.grid(row=1, column=0, sticky="nsew", padx=6, pady=(0, 8))
        self.notes_scroll.grid_columnconfigure(0, weight=1)

        # --- Main Text Editor ---
        editor_frame = ctk.CTkFrame(self, corner_radius=12)
        editor_frame.grid(row=1, column=1, sticky="nsew", padx=(6, 14), pady=6)
        editor_frame.grid_columnconfigure(0, weight=1)
        editor_frame.grid_rowconfigure(0, weight=1)

        self.textbox = ctk.CTkTextbox(
            editor_frame,
            wrap="word",
            font=("Consolas", self.font_size),
            undo=True,
            corner_radius=10,
        )
        self.textbox.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        self.textbox.bind("<KeyRelease>", self._on_text_modified)

        # --- Bottom Status Bar ---
        self.status_lbl = ctk.CTkLabel(
            self, text="Words: 0  •  Characters: 0", anchor="w", font=("Segoe UI", 12), text_color="gray70"
        )
        self.status_lbl.grid(row=2, column=0, columnspan=2, sticky="ew", padx=18, pady=(2, 10))

        # Keyboard Shortcuts & Close Hook
        self.bind("<Control-s>", lambda _: self.save_file())
        self.bind("<Control-o>", lambda _: self.open_dialog())
        self.bind("<Control-n>", lambda _: self.new_note())
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        self._sync_live_theme()
        self.refresh_sidebar()

        if initial_file and Path(initial_file).is_file():
            self.load_file(Path(initial_file))

    def _sync_live_theme(self) -> None:
        if not self.winfo_exists():
            return
        mode = _read_settings().get("appearance_mode", "dark").lower()
        if mode != self._last_mode:
            ctk.set_appearance_mode(mode)
            self._last_mode = mode
        self.after(1000, self._sync_live_theme)

    # --- Sidebar & Title Helpers ---
    def refresh_sidebar(self) -> None:
        for w in self.notes_scroll.winfo_children():
            w.destroy()

        NOTES_DIR.mkdir(exist_ok=True)
        files = sorted(
            (p for p in NOTES_DIR.iterdir() if p.is_file()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )

        if not files:
            ctk.CTkLabel(
                self.notes_scroll, text="No notes in PyOS/notes/\nyet.", text_color="gray65", font=("Segoe UI", 12)
            ).grid(row=0, column=0, pady=20)
            return

        for idx, note_path in enumerate(files):
            active = self.current_file is not None and self.current_file.resolve() == note_path.resolve()
            ctk.CTkButton(
                self.notes_scroll,
                text=note_path.name,
                anchor="w",
                height=30,
                fg_color=("#3b8ed0", "#1f538d") if active else "transparent",
                text_color="white" if active else ("gray10", "gray90"),
                hover_color=("gray80", "gray25"),
                command=lambda p=note_path: self.open_from_sidebar(p),
            ).grid(row=idx, column=0, pady=2, sticky="ew")

    def _update_header(self) -> None:
        name = self.current_file.name if self.current_file else "Untitled Note"
        star = " *" if self.is_dirty else ""
        self.file_lbl.configure(text=f"{name}{star}")
        self.title(f"PyOS Notes — {name}{star}")

    def _update_counts(self) -> None:
        content = self.textbox.get("1.0", "end-1c")
        words = len(content.split())
        chars = len(content)
        loc = str(self.current_file) if self.current_file else "Unsaved buffer"
        self.status_lbl.configure(text=f"Words: {words}  •  Characters: {chars}  •  {loc}")

    def _on_text_modified(self, _event=None) -> None:
        if not self.is_dirty:
            self.is_dirty = True
            self._update_header()
        self._update_counts()

    def change_font(self, delta: int) -> None:
        self.font_size = max(10, min(self.font_size + delta, 32))
        self.textbox.configure(font=("Consolas", self.font_size))

    # --- File Operations ---
    def _confirm_discard(self) -> bool:
        if not self.is_dirty:
            return True
        return messagebox.askyesno("Unsaved Changes", "You have unsaved changes. Discard them?")

    def new_note(self) -> None:
        if not self._confirm_discard():
            return
        self.textbox.delete("1.0", "end")
        self.current_file = None
        self.is_dirty = False
        self._update_header()
        self._update_counts()
        self.refresh_sidebar()

    def open_from_sidebar(self, path: Path) -> None:
        if self.current_file and self.current_file.resolve() == path.resolve():
            return
        if not self._confirm_discard():
            return
        self.load_file(path)

    def open_dialog(self) -> None:
        if not self._confirm_discard():
            return
        path_str = filedialog.askopenfilename(
            title="Open Text File",
            initialdir=str(NOTES_DIR),
            filetypes=TEXT_FILETYPES,
        )
        if path_str:
            self.load_file(Path(path_str))

    def load_file(self, path: Path) -> None:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as err:
            messagebox.showerror("Open Failed", f"Could not read '{path.name}':\n{err}")
            return

        self.textbox.delete("1.0", "end")
        self.textbox.insert("1.0", text)
        self.current_file = path.resolve()
        self.is_dirty = False
        self._update_header()
        self._update_counts()
        self.refresh_sidebar()

    def save_file(self) -> None:
        if self.current_file is None:
            self.save_as_dialog()
            return
        self._write_to_path(self.current_file)

    def save_as_dialog(self) -> None:
        default_name = self.current_file.name if self.current_file else "note.txt"
        path_str = filedialog.asksaveasfilename(
            title="Save Note As",
            initialdir=str(NOTES_DIR),
            initialfile=default_name,
            defaultextension=".txt",
            filetypes=TEXT_FILETYPES,
        )
        if path_str:
            self._write_to_path(Path(path_str))
    def _write_to_path(self, target: Path) -> None:
        try:
            content = self.textbox.get("1.0", "end-1c")
            target.write_text(content, encoding="utf-8")
            self.current_file = target.resolve()
            self.is_dirty = False
            self._update_header()
            self._update_counts()
            self.refresh_sidebar()
            send_notification("Note Saved", f"Saved {target.name}.")
        except OSError as err:
            messagebox.showerror("Save Failed", f"Could not save '{target.name}':\n{err}")

    def on_close(self) -> None:
        if self._confirm_discard():
            self.destroy()

if __name__ == "__main__":
    arg_file = sys.argv[1] if len(sys.argv) > 1 else None
    app = NotesApp(initial_file=arg_file)
    app.mainloop()
