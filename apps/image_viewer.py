import json
import sys
from pathlib import Path
from tkinter import filedialog, messagebox
import customtkinter as ctk
from PIL import Image, ImageFilter, ImageOps

from _notify import send_notification

PYOS_DIR = Path(__file__).resolve().parent.parent
SETTINGS_FILE = PYOS_DIR / "settings.json"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".tiff"}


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


class ImageViewerApp(ctk.CTk):
    def __init__(self, initial_file: str | None = None):
        super().__init__()
        self.title("PyOS Photos")
        self.geometry("900x640")
        self.minsize(680, 480)

        self.folder_images: list[Path] = []
        self.current_index: int = -1
        self.base_image: Image.Image | None = None
        self.edited_image: Image.Image | None = None

        self.zoom_factor: float = 1.0
        self.fit_to_window: bool = True
        self.rotation_deg: int = 0
        self.grayscale_on: bool = False
        self.blur_on: bool = False
        self._last_mode: str | None = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # --- Top Toolbar ---
        toolbar = ctk.CTkFrame(self, corner_radius=12)
        toolbar.grid(row=0, column=0, sticky="ew", padx=14, pady=(14, 6))
        toolbar.grid_columnconfigure(3, weight=1)

        ctk.CTkButton(toolbar, text="Open Image", width=105, command=self.open_dialog).grid(
            row=0, column=0, padx=(12, 6), pady=10
        )
        self.prev_btn = ctk.CTkButton(toolbar, text="◀ Prev", width=75, state="disabled", command=self.prev_image)
        self.prev_btn.grid(row=0, column=1, padx=4, pady=10)

        self.next_btn = ctk.CTkButton(toolbar, text="Next ▶", width=75, state="disabled", command=self.next_image)
        self.next_btn.grid(row=0, column=2, padx=4, pady=10)

        self.file_lbl = ctk.CTkLabel(
            toolbar, text="No image loaded", font=("Segoe UI", 13, "bold"), text_color="gray75"
        )
        self.file_lbl.grid(row=0, column=3, padx=12, sticky="w")

        self.save_btn = ctk.CTkButton(
            toolbar,
            text="Save As...",
            width=95,
            fg_color="#2b8a3e",
            hover_color="#237032",
            state="disabled",
            command=self.save_as,
        )
        self.save_btn.grid(row=0, column=4, padx=(6, 12), pady=10)

        # --- Main Image Viewport ---
        self.viewer_frame = ctk.CTkFrame(self, corner_radius=12, fg_color=("gray88", "gray14"))
        self.viewer_frame.grid(row=1, column=0, sticky="nsew", padx=14, pady=6)
        self.viewer_frame.grid_columnconfigure(0, weight=1)
        self.viewer_frame.grid_rowconfigure(0, weight=1)

        self.img_label = ctk.CTkLabel(
            self.viewer_frame,
            text="Click 'Open Image' to view a photo\n(Supports PNG, JPG, GIF, BMP, WEBP)",
            font=("Segoe UI", 15),
            text_color="gray65",
        )
        self.img_label.grid(row=0, column=0, sticky="nsew", padx=12, pady=12)

        # --- Bottom Controls & Metadata Bar ---
        controls = ctk.CTkFrame(self, corner_radius=12)
        controls.grid(row=2, column=0, sticky="ew", padx=14, pady=(6, 14))
        controls.grid_columnconfigure(6, weight=1)

        ctk.CTkButton(controls, text="↺ 90°", width=65, command=lambda: self.rotate(-90)).grid(
            row=0, column=0, padx=(12, 4), pady=10
        )
        ctk.CTkButton(controls, text="↻ 90°", width=65, command=lambda: self.rotate(90)).grid(
            row=0, column=1, padx=4, pady=10
        )

        self.gray_switch = ctk.CTkSwitch(controls, text="Grayscale", command=self.toggle_filters)
        self.gray_switch.grid(row=0, column=2, padx=12, pady=10)

        self.blur_switch = ctk.CTkSwitch(controls, text="Blur", command=self.toggle_filters)
        self.blur_switch.grid(row=0, column=3, padx=8, pady=10)

        ctk.CTkButton(controls, text="-", width=36, command=lambda: self.change_zoom(0.8)).grid(
            row=0, column=4, padx=(12, 2), pady=10
        )
        ctk.CTkButton(controls, text="+", width=36, command=lambda: self.change_zoom(1.25)).grid(
            row=0, column=5, padx=(2, 4), pady=10
        )

        self.info_lbl = ctk.CTkLabel(controls, text="", font=("Segoe UI", 12), text_color="gray70")
        self.info_lbl.grid(row=0, column=6, padx=12, sticky="e")

        ctk.CTkButton(controls, text="Fit Window", width=95, command=self.reset_view).grid(
            row=0, column=7, padx=(4, 12), pady=10
        )

        # Keyboard shortcuts & window resize hook
        self.bind("<Left>", lambda _: self.prev_image())
        self.bind("<Right>", lambda _: self.next_image())
        self.viewer_frame.bind("<Configure>", lambda _: self._render_current())

        self._sync_live_theme()

        if initial_file and Path(initial_file).is_file():
            self.load_path(Path(initial_file))

    def _sync_live_theme(self) -> None:
        if not self.winfo_exists():
            return
        mode = _read_settings().get("appearance_mode", "dark").lower()
        if mode != self._last_mode:
            ctk.set_appearance_mode(mode)
            self._last_mode = mode
        self.after(1000, self._sync_live_theme)

    # --- File & Gallery Loading ---
    def open_dialog(self) -> None:
        path_str = filedialog.askopenfilename(
            title="Select an Image",
            filetypes=[("Image Files", "*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tiff"), ("All Files", "*.*")],
        )
        if path_str:
            self.load_path(Path(path_str))

    def load_path(self, img_path: Path) -> None:
        try:
            with Image.open(img_path) as opened:
                opened = ImageOps.exif_transpose(opened)
                self.base_image = opened.convert("RGBA")
        except Exception as err:
            messagebox.showerror("Cannot Open Image", f"Failed to load '{img_path.name}':\n{err}")
            return

        # Scan sibling images in the same folder for Next/Prev browsing
        parent = img_path.parent
        self.folder_images = sorted(
            p for p in parent.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS
        )
        try:
            self.current_index = self.folder_images.index(img_path)
        except ValueError:
            self.folder_images = [img_path]
            self.current_index = 0

        # Reset per-image transforms
        self.rotation_deg = 0
        self.fit_to_window = True
        self.zoom_factor = 1.0
        self.gray_switch.deselect()
        self.blur_switch.deselect()

        has_gallery = len(self.folder_images) > 1
        self.prev_btn.configure(state="normal" if has_gallery else "disabled")
        self.next_btn.configure(state="normal" if has_gallery else "disabled")
        self.save_btn.configure(state="normal")

        self._apply_edits()

    def prev_image(self) -> None:
        if len(self.folder_images) > 1:
            self.current_index = (self.current_index - 1) % len(self.folder_images)
            self.load_path(self.folder_images[self.current_index])

    def next_image(self) -> None:
        if len(self.folder_images) > 1:
            self.current_index = (self.current_index + 1) % len(self.folder_images)
            self.load_path(self.folder_images[self.current_index])

    # --- Transformations & Rendering ---
    def rotate(self, degrees: int) -> None:
        if self.base_image is None:
            return
        self.rotation_deg = (self.rotation_deg + degrees) % 360
        self._apply_edits()

    def toggle_filters(self) -> None:
        if self.base_image is None:
            return
        self._apply_edits()

    def change_zoom(self, multiplier: float) -> None:
        if self.edited_image is None:
            return
        self.fit_to_window = False
        self.zoom_factor = max(0.1, min(self.zoom_factor * multiplier, 5.0))
        self._render_current()

    def reset_view(self) -> None:
        if self.edited_image is None:
            return
        self.fit_to_window = True
        self.zoom_factor = 1.0
        self._render_current()

    def _apply_edits(self) -> None:
        if self.base_image is None:
            return
        img = self.base_image.copy()

        if self.rotation_deg:
            img = img.rotate(-self.rotation_deg, expand=True)
        if self.gray_switch.get() == 1:
            img = ImageOps.grayscale(img).convert("RGBA")
        if self.blur_switch.get() == 1:
            img = img.filter(ImageFilter.GaussianBlur(radius=3))

        self.edited_image = img
        self._render_current()

    def _render_current(self) -> None:
        if self.edited_image is None:
            return

        orig_w, orig_h = self.edited_image.size
        box_w = max(self.viewer_frame.winfo_width() - 32, 120)
        box_h = max(self.viewer_frame.winfo_height() - 32, 120)

        if self.fit_to_window:
            scale = min(box_w / orig_w, box_h / orig_h, 1.0)
            self.zoom_factor = scale
        else:
            scale = self.zoom_factor

        disp_w = max(1, int(orig_w * scale))
        disp_h = max(1, int(orig_h * scale))

        ctk_img = ctk.CTkImage(light_image=self.edited_image, dark_image=self.edited_image, size=(disp_w, disp_h))
        self.img_label.configure(image=ctk_img, text="")
        self.img_label._image_ref = ctk_img  # Keep reference so garbage collector doesn't clear it

        current_path = self.folder_images[self.current_index]
        counter = f"[{self.current_index + 1}/{len(self.folder_images)}] " if len(self.folder_images) > 1 else ""
        self.file_lbl.configure(text=f"{counter}{current_path.name}")
        self.info_lbl.configure(text=f"{orig_w} × {orig_h} px  •  {int(scale * 100)}%")

    def save_as(self) -> None:
        if self.edited_image is None:
            return
        current_path = self.folder_images[self.current_index]
        out_str = filedialog.asksaveasfilename(
            title="Save Edited Image",
            initialfile=f"{current_path.stem}_edited.png",
            defaultextension=".png",
            filetypes=[("PNG Image", "*.png"), ("JPEG Image", "*.jpg"), ("WEBP Image", "*.webp")],
        )
        if not out_str:
            return

        out_path = Path(out_str)
        to_save = self.edited_image.convert("RGB") if out_path.suffix.lower() in {".jpg", ".jpeg"} else self.edited_image
        to_save.save(out_path)
        send_notification("Image Saved", f"Saved edited image to {out_path.name}.")

if __name__ == "__main__":
    arg_file = sys.argv[1] if len(sys.argv) > 1 else None
    app = ImageViewerApp(initial_file=arg_file)
    app.mainloop()
