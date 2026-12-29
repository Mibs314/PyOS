import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from tkinter import messagebox, simpledialog
import customtkinter as ctk
from PIL import Image, ImageOps

APPS_DIR = Path(__file__).resolve().parent
PYOS_DIR = APPS_DIR.parent
SETTINGS_FILE = PYOS_DIR / "settings.json"
IMAGE_VIEWER_SCRIPT = APPS_DIR / "image_viewer.py"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".tiff"}
NOTES_SCRIPT = APPS_DIR / "notes.py"
TEXT_EXTS = {".txt", ".md", ".py", ".json", ".log", ".csv", ".ini", ".cfg"}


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


def get_gui_python() -> str:
    """Uses portable runtime/pythonw.exe when available, otherwise current interpreter."""
    bundled_pyw = PYOS_DIR / "runtime" / "pythonw.exe"
    bundled_py = PYOS_DIR / "runtime" / "python.exe"
    if os.name == "nt":
        if bundled_pyw.exists():
            return str(bundled_pyw)
        if bundled_py.exists():
            return str(bundled_py)
        pyw = Path(sys.executable).with_name("pythonw.exe")
        if pyw.exists():
            return str(pyw)
    return sys.executable


def format_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0:
            return f"{int(size)} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} PB"

FILE_TEMPLATES = {
    ".txt (Plain Text)": (".txt", ""),
    ".py (Python Script)": (".py", '# New PyOS Script\n\ndef main():\n    print("Hello from PyOS!")\n\nif __name__ == "__main__":\n    main()\n'),
    ".md (Markdown Note)": (".md", "# New Note\n\nWrite your notes here...\n"),
    ".json (JSON Data)": (".json", "{\n  \"name\": \"PyOS Item\",\n  \"items\": []\n}\n"),
    ".csv (Spreadsheet CSV)": (".csv", "Name,Value,Notes\n"),
    ".png (Blank Image)": (".png", None),
    "Custom Extension...": ("", ""),
}

class NewFileDialog(ctk.CTkToplevel):
    """Modal dialog to create a new file with a chosen extension and starter template."""

    def __init__(self, master):
        super().__init__(master)
        self.title("Create New File")
        self.geometry("380x270")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()

        self.result: tuple[str, str | None, bool] | None = None
        self.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self, text="Create New File", font=("Segoe UI", 16, "bold")).grid(
            row=0, column=0, padx=20, pady=(16, 8), sticky="w"
        )

        self.type_menu = ctk.CTkOptionMenu(
            self, values=list(FILE_TEMPLATES.keys()), command=self._on_type_change
        )
        self.type_menu.grid(row=1, column=0, padx=20, pady=6, sticky="ew")

        self.name_entry = ctk.CTkEntry(
            self, placeholder_text="File name (e.g. ideas or script.py)", height=34
        )
        self.name_entry.grid(row=2, column=0, padx=20, pady=6, sticky="ew")
        self.name_entry.bind("<Return>", lambda _: self._confirm())

        self.open_after_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            self, text="Open immediately after creating", variable=self.open_after_var
        ).grid(row=3, column=0, padx=20, pady=(6, 12), sticky="w")

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.grid(row=4, column=0, padx=20, pady=(4, 16), sticky="e")

        ctk.CTkButton(
            btn_row, text="Cancel", width=85, fg_color="gray35", hover_color="gray25", command=self.destroy
        ).grid(row=0, column=0, padx=(0, 8))

        ctk.CTkButton(
            btn_row,
            text="Create",
            width=95,
            fg_color="#2b8a3e",
            hover_color="#237032",
            command=self._confirm,
        ).grid(row=0, column=1)

        self.after(50, self.name_entry.focus_set)

    def _on_type_change(self, choice: str) -> None:
        if choice == "Custom Extension...":
            self.name_entry.configure(placeholder_text="Full file name (e.g. data.xml or style.css)")
        else:
            ext, _ = FILE_TEMPLATES[choice]
            self.name_entry.configure(placeholder_text=f"File name (auto-adds {ext})")

    def _confirm(self) -> None:
        raw_name = self.name_entry.get().strip()
        if not raw_name:
            messagebox.showwarning("Missing Name", "Please enter a file name.", parent=self)
            return

        choice = self.type_menu.get()
        default_ext, template = FILE_TEMPLATES[choice]

        # Append the chosen extension automatically unless the user already typed one
        if default_ext and not Path(raw_name).suffix:
            final_name = f"{raw_name}{default_ext}"
        else:
            final_name = raw_name

        if not Path(final_name).suffix:
            messagebox.showwarning(
                "Missing Extension", "Please include a file extension (e.g. .txt or .html).", parent=self
            )
            return

        self.result = (final_name, template, self.open_after_var.get())
        self.destroy()

    def show(self) -> tuple[str, str | None, bool] | None:
        self.wait_window()
        return self.result


class FileManagerApp(ctk.CTk):
    def __init__(self, start_dir: Path | None = None):
        super().__init__()
        self.title("PyOS File Manager")
        self.geometry("1020x640")
        self.minsize(820, 520)

        self.current_dir: Path = (start_dir or PYOS_DIR).resolve()
        self.history: list[Path] = [self.current_dir]
        self.history_idx: int = 0
        self.selected_path: Path | None = None
        self.row_widgets: dict[Path, ctk.CTkFrame] = {}
        self._last_mode: str | None = None

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # --- Top Navigation & Action Bar ---
        topbar = ctk.CTkFrame(self, corner_radius=12)
        topbar.grid(row=0, column=0, columnspan=3, sticky="ew", padx=14, pady=(14, 6))
        topbar.grid_columnconfigure(3, weight=1)

        self.back_btn = ctk.CTkButton(topbar, text="◀", width=36, state="disabled", command=self.go_back)
        self.back_btn.grid(row=0, column=0, padx=(12, 4), pady=10)

        self.fwd_btn = ctk.CTkButton(topbar, text="▶", width=36, state="disabled", command=self.go_forward)
        self.fwd_btn.grid(row=0, column=1, padx=4, pady=10)

        ctk.CTkButton(topbar, text="▲ Up", width=62, command=self.go_up).grid(
            row=0, column=2, padx=(4, 8), pady=10
        )

        self.path_entry = ctk.CTkEntry(topbar, height=34, font=("Consolas", 12))
        self.path_entry.grid(row=0, column=3, padx=4, pady=10, sticky="ew")
        self.path_entry.bind("<Return>", lambda _: self.navigate_from_entry())

        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.refresh_listing(keep_selection=True))
        self.search_entry = ctk.CTkEntry(
            topbar, textvariable=self.search_var, placeholder_text="Filter folder...", width=170, height=34
        )
        self.search_entry.grid(row=0, column=4, padx=(8, 6), pady=10)

        ctk.CTkButton(
            topbar,
            text="+ File",
            width=76,
            fg_color="#2b8a3e",
            hover_color="#237032",
            command=self.create_file,
        ).grid(row=0, column=5, padx=4, pady=10)

        ctk.CTkButton(topbar, text="+ Folder", width=82, command=self.create_folder).grid(
            row=0, column=6, padx=4, pady=10
        )
        ctk.CTkButton(topbar, text="↻", width=36, command=self.refresh_listing).grid(
            row=0, column=7, padx=(4, 12), pady=10
        )


        # --- Left Places Sidebar ---
        sidebar = ctk.CTkFrame(self, width=180, corner_radius=12)
        sidebar.grid(row=1, column=0, sticky="nsew", padx=(14, 6), pady=6)
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(sidebar, text="Places", font=("Segoe UI", 15, "bold")).grid(
            row=0, column=0, padx=14, pady=(14, 8), sticky="w"
        )

        places = [
            ("PyOS Root", PYOS_DIR),
            ("PyOS Apps", APPS_DIR),
            ("Desktop", Path.home() / "Desktop"),
            ("Documents", Path.home() / "Documents"),
            ("Downloads", Path.home() / "Downloads"),
            ("Pictures", Path.home() / "Pictures"),
        ]
        for idx, (label, target) in enumerate(places, start=1):
            if target.exists():
                ctk.CTkButton(
                    sidebar,
                    text=label,
                    anchor="w",
                    fg_color="transparent",
                    text_color=("gray10", "gray90"),
                    hover_color=("gray80", "gray25"),
                    command=lambda p=target: self.navigate_to(p),
                ).grid(row=idx, column=0, padx=10, pady=3, sticky="ew")

        # --- Center File & Folder List ---
        self.file_scroll = ctk.CTkScrollableFrame(self, corner_radius=12)
        self.file_scroll.grid(row=1, column=1, sticky="nsew", padx=6, pady=6)
        self.file_scroll.grid_columnconfigure(0, weight=1)

        # --- Right Inspector & Image Preview Pane ---
        self.inspector = ctk.CTkFrame(self, width=270, corner_radius=12)
        self.inspector.grid(row=1, column=2, sticky="nsew", padx=(6, 14), pady=6)
        self.inspector.grid_propagate(False)
        self.inspector.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self.inspector, text="Inspector", font=("Segoe UI", 15, "bold")).grid(
            row=0, column=0, padx=14, pady=(14, 8), sticky="w"
        )

        self.preview_box = ctk.CTkFrame(
            self.inspector, height=180, corner_radius=10, fg_color=("gray85", "gray18")
        )
        self.preview_box.grid(row=1, column=0, padx=14, pady=6, sticky="ew")
        self.preview_box.grid_propagate(False)
        self.preview_box.grid_columnconfigure(0, weight=1)
        self.preview_box.grid_rowconfigure(0, weight=1)

        self.preview_lbl = ctk.CTkLabel(
            self.preview_box, text="Select a file\nto preview", text_color="gray65", font=("Segoe UI", 12)
        )
        self.preview_lbl.grid(row=0, column=0, padx=8, pady=8)

        self.meta_lbl = ctk.CTkLabel(
            self.inspector,
            text="",
            justify="left",
            anchor="nw",
            wraplength=235,
            font=("Segoe UI", 12),
            text_color="gray75",
        )
        self.meta_lbl.grid(row=2, column=0, padx=14, pady=(8, 12), sticky="ew")

        self.open_btn = ctk.CTkButton(
            self.inspector, text="Open", state="disabled", command=self.open_selected
        )
        self.open_btn.grid(row=3, column=0, padx=14, pady=4, sticky="ew")

        self.rename_btn = ctk.CTkButton(
            self.inspector,
            text="Rename",
            fg_color="gray35",
            hover_color="gray25",
            state="disabled",
            command=self.rename_selected,
        )
        self.rename_btn.grid(row=4, column=0, padx=14, pady=4, sticky="ew")

        self.delete_btn = ctk.CTkButton(
            self.inspector,
            text="Delete",
            fg_color="#c92a2a",
            hover_color="#a61e1e",
            state="disabled",
            command=self.delete_selected,
        )
        self.delete_btn.grid(row=5, column=0, padx=14, pady=4, sticky="ew")

        # --- Bottom Status Bar ---
        self.status_lbl = ctk.CTkLabel(
            self, text="", anchor="w", font=("Segoe UI", 12), text_color="gray70"
        )
        self.status_lbl.grid(row=2, column=0, columnspan=3, sticky="ew", padx=18, pady=(2, 10))

        self._sync_live_theme()
        self.navigate_to(self.current_dir, record_history=False)

    def _sync_live_theme(self) -> None:
        if not self.winfo_exists():
            return
        mode = _read_settings().get("appearance_mode", "dark").lower()
        if mode != self._last_mode:
            ctk.set_appearance_mode(mode)
            self._last_mode = mode
        self.after(1000, self._sync_live_theme)

    # --- Navigation ---
    def navigate_to(self, target: Path, record_history: bool = True) -> None:
        try:
            resolved = target.resolve()
        except OSError as err:
            messagebox.showerror("Invalid Path", str(err))
            return

        if not resolved.is_dir():
            messagebox.showerror("Not a Folder", f"Directory does not exist:\n{resolved}")
            return

        self.current_dir = resolved
        self.path_entry.delete(0, "end")
        self.path_entry.insert(0, str(self.current_dir))

        if record_history:
            self.history = self.history[: self.history_idx + 1]
            if not self.history or self.history[-1] != self.current_dir:
                self.history.append(self.current_dir)
                self.history_idx = len(self.history) - 1

        self.back_btn.configure(state="normal" if self.history_idx > 0 else "disabled")
        self.fwd_btn.configure(state="normal" if self.history_idx < len(self.history) - 1 else "disabled")

        self.selected_path = None
        self._update_inspector(None)
        self.refresh_listing()

    def navigate_from_entry(self) -> None:
        raw = self.path_entry.get().strip()
        if raw:
            self.navigate_to(Path(raw))

    def go_back(self) -> None:
        if self.history_idx > 0:
            self.history_idx -= 1
            self.navigate_to(self.history[self.history_idx], record_history=False)

    def go_forward(self) -> None:
        if self.history_idx < len(self.history) - 1:
            self.history_idx += 1
            self.navigate_to(self.history[self.history_idx], record_history=False)

    def go_up(self) -> None:
        parent = self.current_dir.parent
        if parent != self.current_dir:
            self.navigate_to(parent)

    # --- Directory Listing ---
    def refresh_listing(self, keep_selection: bool = False) -> None:
        for w in self.file_scroll.winfo_children():
            w.destroy()
        self.row_widgets.clear()

        query = self.search_var.get().strip().lower()
        try:
            entries = list(self.current_dir.iterdir())
        except PermissionError:
            ctk.CTkLabel(
                self.file_scroll, text="Access denied to this folder.", text_color="#ff6b6b"
            ).grid(row=0, column=0, pady=30)
            return

        if query:
            entries = [p for p in entries if query in p.name.lower()]

        # Sort folders first, then files alphabetically
        entries.sort(key=lambda p: (not p.is_dir(), p.name.lower()))

        if not entries:
            ctk.CTkLabel(
                self.file_scroll, text="This folder is empty.", text_color="gray65"
            ).grid(row=0, column=0, pady=30)
            self.status_lbl.configure(text="0 items")
            return

        for idx, item in enumerate(entries):
            is_dir = item.is_dir()
            is_img = not is_dir and item.suffix.lower() in IMAGE_EXTS

            if is_dir:
                icon = "📁"
                detail = "Folder"
            elif is_img:
                icon = "🖼️"
                try:
                    detail = f"Image  •  {format_size(item.stat().st_size)}"
                except OSError:
                    detail = "Image"
            else:
                icon = "📄"
                try:
                    detail = format_size(item.stat().st_size)
                except OSError:
                    detail = "File"

            row = ctk.CTkFrame(
                self.file_scroll, corner_radius=8, fg_color=("gray88", "gray20")
            )
            row.grid(row=idx, column=0, sticky="ew", padx=4, pady=3)
            row.grid_columnconfigure(1, weight=1)

            icon_lbl = ctk.CTkLabel(row, text=icon, font=("Segoe UI", 15), width=30)
            icon_lbl.grid(row=0, column=0, padx=(10, 4), pady=7)

            name_lbl = ctk.CTkLabel(
                row, text=item.name, font=("Segoe UI", 13, "bold" if is_dir else "normal"), anchor="w"
            )
            name_lbl.grid(row=0, column=1, padx=4, pady=7, sticky="ew")

            meta_lbl = ctk.CTkLabel(
                row, text=detail, font=("Segoe UI", 12), text_color="gray65", anchor="e"
            )
            meta_lbl.grid(row=0, column=2, padx=(8, 12), pady=7)

            for widget in (row, icon_lbl, name_lbl, meta_lbl):
                widget.bind("<Button-1>", lambda _, p=item: self.select_item(p))
                widget.bind("<Double-Button-1>", lambda _, p=item: self.activate_item(p))

            self.row_widgets[item] = row

        self.status_lbl.configure(text=f"{len(entries)} item(s) in {self.current_dir}")

        if keep_selection and self.selected_path in self.row_widgets:
            self.select_item(self.selected_path)

    # --- Selection & Inspector ---
    def select_item(self, item: Path) -> None:
        self.selected_path = item
        for path, frame in self.row_widgets.items():
            if path == item:
                frame.configure(fg_color=("#3b8ed0", "#1f538d"))
            else:
                frame.configure(fg_color=("gray88", "gray20"))
        self._update_inspector(item)

    def _update_inspector(self, item: Path | None) -> None:
        self.preview_lbl.configure(image=None)
        self.preview_lbl._image_ref = None

        if item is None or not item.exists():
            self.preview_lbl.configure(text="Select a file\nto preview")
            self.meta_lbl.configure(text="")
            self.open_btn.configure(text="Open", state="disabled")
            self.rename_btn.configure(state="disabled")
            self.delete_btn.configure(state="disabled")
            return

        self.open_btn.configure(state="normal")
        self.rename_btn.configure(state="normal")
        self.delete_btn.configure(state="normal")

        try:
            st = item.stat()
            mod_time = time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime))
        except OSError:
            st = None
            mod_time = "Unknown"

        if item.is_dir():
            self.preview_lbl.configure(text="📁 Folder")
            self.meta_lbl.configure(text=f"Name: {item.name}\nType: Directory\nModified: {mod_time}")
            self.open_btn.configure(text="Open Folder")
            return

        size_str = format_size(st.st_size) if st else "Unknown"
        ext = item.suffix.lower()

        if ext in IMAGE_EXTS:
            self.open_btn.configure(text="Open in PyOS Photos")
            try:
                with Image.open(item) as opened:
                    opened = ImageOps.exif_transpose(opened)
                    orig_w, orig_h = opened.size
                    thumb = opened.convert("RGBA")
                    thumb.thumbnail((220, 155))
                    ctk_thumb = ctk.CTkImage(
                        light_image=thumb, dark_image=thumb, size=thumb.size
                    )
                    self.preview_lbl.configure(image=ctk_thumb, text="")
                    self.preview_lbl._image_ref = ctk_thumb
                    self.meta_lbl.configure(
                        text=(
                            f"Name: {item.name}\n"
                            f"Dimensions: {orig_w} × {orig_h} px\n"
                            f"Size: {size_str}\n"
                            f"Modified: {mod_time}"
                        )
                    )
                    return
            except Exception:
                self.preview_lbl.configure(text="🖼️ Preview unavailable")
        elif ext in TEXT_EXTS:
            self.preview_lbl.configure(text=f"📝 {ext.upper()}")
            self.open_btn.configure(text="Open in PyOS Notes")
        else:
            self.preview_lbl.configure(text=f"📄 {ext.upper() or 'FILE'}")
            self.open_btn.configure(text="Open File")

        self.meta_lbl.configure(
            text=f"Name: {item.name}\nType: {ext or 'File'}\nSize: {size_str}\nModified: {mod_time}"
        )

    # --- Opening Files & PyOS Photos Integration ---
    def activate_item(self, item: Path) -> None:
        self.select_item(item)
        self.open_selected()

    def open_selected(self) -> None:
        item = self.selected_path
        if not item or not item.exists():
            return

        if item.is_dir():
            self.navigate_to(item)
            return

        ext = item.suffix.lower()
        if ext in IMAGE_EXTS:
            self.open_in_image_viewer(item)
            return

        if ext in TEXT_EXTS:
            self.open_in_notes(item)
            return

        # Fallback: open other files with the OS default handler
        try:
            if os.name == "nt":
                os.startfile(str(item))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(item)])
            else:
                subprocess.Popen(["xdg-open", str(item)])
        except Exception as err:
            messagebox.showerror("Cannot Open File", f"Failed to open '{item.name}':\n{err}")

    def open_in_notes(self, text_path: Path) -> None:
        if not NOTES_SCRIPT.exists():
            messagebox.showerror("PyOS Notes Missing", f"Could not find notes.py in:\n{APPS_DIR}")
            return

        py_exe = get_gui_python()
        subprocess.Popen([py_exe, str(NOTES_SCRIPT), str(text_path)], cwd=str(APPS_DIR))


    def open_in_image_viewer(self, image_path: Path) -> None:
        if not IMAGE_VIEWER_SCRIPT.exists():
            messagebox.showerror(
                "PyOS Photos Missing",
                f"Could not find image_viewer.py in:\n{APPS_DIR}",
            )
            return

        py_exe = get_gui_python()
        subprocess.Popen(
            [py_exe, str(IMAGE_VIEWER_SCRIPT), str(image_path)],
            cwd=str(APPS_DIR),
        )
    def create_file(self) -> None:
        dialog = NewFileDialog(self)
        outcome = dialog.show()
        if not outcome:
            return

        file_name, template, open_after = outcome
        new_file = self.current_dir / file_name

        if new_file.exists():
            messagebox.showerror("Already Exists", f"'{file_name}' already exists in this folder.")
            return

        try:
            if new_file.suffix.lower() in IMAGE_EXTS and template is None:
                blank = Image.new("RGBA", (800, 600), (255, 255, 255, 255))
                if new_file.suffix.lower() in {".jpg", ".jpeg"}:
                    blank = blank.convert("RGB")
                blank.save(new_file)
            else:
                new_file.write_text(template or "", encoding="utf-8")

            self.refresh_listing()
            self.select_item(new_file)

            if open_after:
                self.open_selected()
        except OSError as err:
            messagebox.showerror("Create File Failed", f"Could not create '{file_name}':\n{err}")

    # --- Create, Rename, Delete ---
    def create_folder(self) -> None:
        name = simpledialog.askstring("New Folder", "Enter folder name:", parent=self)
        if not name or not name.strip():
            return
        new_dir = self.current_dir / name.strip()
        try:
            new_dir.mkdir(exist_ok=False)
            self.refresh_listing()
            self.select_item(new_dir)
        except FileExistsError:
            messagebox.showerror("Already Exists", f"'{name.strip()}' already exists here.")
        except OSError as err:
            messagebox.showerror("Error", f"Could not create folder:\n{err}")

    def rename_selected(self) -> None:
        item = self.selected_path
        if not item or not item.exists():
            return
        new_name = simpledialog.askstring(
            "Rename", f"Rename '{item.name}' to:", initialvalue=item.name, parent=self
        )
        if not new_name or not new_name.strip() or new_name.strip() == item.name:
            return
        target = item.with_name(new_name.strip())
        try:
            item.rename(target)
            self.selected_path = target
            self.refresh_listing(keep_selection=True)
        except OSError as err:
            messagebox.showerror("Rename Failed", f"Could not rename item:\n{err}")

    def delete_selected(self) -> None:
        item = self.selected_path
        if not item or not item.exists():
            return
        kind = "folder and all its contents" if item.is_dir() else "file"
        if not messagebox.askyesno("Confirm Delete", f"Permanently delete this {kind}?\n\n{item.name}"):
            return
        try:
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()
            self.selected_path = None
            self._update_inspector(None)
            self.refresh_listing()
        except OSError as err:
            messagebox.showerror("Delete Failed", f"Could not delete item:\n{err}")

if __name__ == "__main__":
    arg_dir = Path(sys.argv[1]) if len(sys.argv) > 1 and Path(sys.argv[1]).is_dir() else None
    app = FileManagerApp(start_dir=arg_dir)
    app.mainloop()
