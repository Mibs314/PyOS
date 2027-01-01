from pathlib import Path
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox
import customtkinter as ctk
from PIL import Image, ImageDraw

try:
    from _notify import send_notification
except ImportError:
    def send_notification(title: str, message: str, duration_ms: int = 3500) -> None:
        pass

try:
    from _theme_sync import get_accent_color, init_theme, sync_live_theme
    init_theme()
except ImportError:
    def get_accent_color(default: str = "#1971c2") -> str:
        return default
    def sync_live_theme(_win) -> None:
        pass

PYOS_DIR = Path(__file__).resolve().parent.parent
APPS_DIR = PYOS_DIR / "apps"
ICONS_DIR = PYOS_DIR / "icons"

GRID_N = 16
CELL_PX = 26
PALETTE = ["#fa5252", "#fd7e14", "#fab005", "#40c057", "#15aabf", "#228be6", "#7950f2", "#f8f9fa", "#212529"]


class PixelStudioApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("PyOS Pixel Studio")
        self.geometry("520x610")
        self.resizable(False, False)
        sync_live_theme(self)

        self.current_color = "#228be6"
        self.pixels: list[list[str | None]] = [[None] * GRID_N for _ in range(GRID_N)]

        self._build_ui()
        self._redraw()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)

        # Toolbar
        bar = ctk.CTkFrame(self, corner_radius=12)
        bar.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))

        self.color_preview = ctk.CTkButton(
            bar, text="Color", width=72, fg_color=self.current_color, command=self._pick_custom_color
        )
        self.color_preview.pack(side="left", padx=(12, 6), pady=10)

        ctk.CTkButton(bar, text="Clear", width=65, fg_color="gray35", command=self._clear).pack(
            side="left", padx=4, pady=10
        )

        ctk.CTkButton(bar, text="Save PNG", width=85, command=self._export_png).pack(
            side="right", padx=(4, 12), pady=10
        )

        ctk.CTkButton(
            bar,
            text="Set as App Icon",
            width=125,
            fg_color=get_accent_color("#2b8a3e"),
            command=self._apply_to_app,
        ).pack(side="right", padx=4, pady=10)

        # Palette Swatches
        swatches = ctk.CTkFrame(self, corner_radius=10)
        swatches.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 8))
        for hex_col in PALETTE:
            btn = ctk.CTkButton(
                swatches,
                text="",
                width=34,
                height=28,
                corner_radius=6,
                fg_color=hex_col,
                hover_color=hex_col,
                command=lambda c=hex_col: self._set_color(c),
            )
            btn.pack(side="left", padx=6, pady=8)

        # Drawing Canvas
        wrap = ctk.CTkFrame(self, corner_radius=12)
        wrap.grid(row=2, column=0, padx=16, pady=4)

        size = GRID_N * CELL_PX
        self.canvas = tk.Canvas(wrap, width=size, height=size, bg="#181c24", highlightthickness=0)
        self.canvas.pack(padx=12, pady=12)

        self.canvas.bind("<Button-1>", lambda e: self._paint(e, erase=False))
        self.canvas.bind("<B1-Motion>", lambda e: self._paint(e, erase=False))
        self.canvas.bind("<Button-3>", lambda e: self._paint(e, erase=True))
        self.canvas.bind("<B3-Motion>", lambda e: self._paint(e, erase=True))

        ctk.CTkLabel(
            self,
            text="Left-click / drag to draw  •  Right-click / drag to erase",
            text_color="gray65",
            font=("Segoe UI", 12),
        ).grid(row=3, column=0, pady=(4, 12))

    def _set_color(self, hex_col: str) -> None:
        self.current_color = hex_col
        self.color_preview.configure(fg_color=hex_col)

    def _pick_custom_color(self) -> None:
        picked = colorchooser.askcolor(color=self.current_color, title="Choose Pixel Color")[1]
        if picked:
            self._set_color(picked)

    def _paint(self, event, erase: bool) -> None:
        c, r = event.x // CELL_PX, event.y // CELL_PX
        if 0 <= r < GRID_N and 0 <= c < GRID_N:
            self.pixels[r][c] = None if erase else self.current_color
            self._redraw()

    def _clear(self) -> None:
        self.pixels = [[None] * GRID_N for _ in range(GRID_N)]
        self._redraw()

    def _redraw(self) -> None:
        self.canvas.delete("all")
        for r in range(GRID_N):
            for c in range(GRID_N):
                x1, y1 = c * CELL_PX, r * CELL_PX
                x2, y2 = x1 + CELL_PX, y1 + CELL_PX
                checker = "#1e232e" if (r + c) % 2 == 0 else "#171b24"
                fill = self.pixels[r][c] or checker
                self.canvas.create_rectangle(x1, y1, x2, y2, fill=fill, outline="#262c3a")

    def _render_image(self) -> Image.Image:
        img = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        scale = 128 // GRID_N
        for r in range(GRID_N):
            for c in range(GRID_N):
                col = self.pixels[r][c]
                if col:
                    draw.rectangle(
                        [c * scale, r * scale, (c + 1) * scale - 1, (r + 1) * scale - 1],
                        fill=col,
                    )
        return img

    def _export_png(self) -> None:
        out = filedialog.asksaveasfilename(
            title="Save Pixel Art",
            defaultextension=".png",
            filetypes=[("PNG Image", "*.png")],
        )
        if out:
            self._render_image().save(out, "PNG")
            send_notification("Pixel Studio", f"Saved artwork to {Path(out).name}")

    def _apply_to_app(self) -> None:
        apps = sorted(p.stem for p in APPS_DIR.glob("*.py") if not p.name.startswith("_"))
        if not apps:
            return
        dialog = ctk.CTkInputDialog(
            text=f"Enter app filename stem to apply icon:\n({', '.join(apps)})",
            title="Apply Custom PyOS Icon",
        )
        target = (dialog.get_input() or "").strip().lower()
        if target in apps:
            ICONS_DIR.mkdir(exist_ok=True)
            self._render_image().save(ICONS_DIR / f"{target}.png", "PNG")
            send_notification("Icon Updated", f"Applied custom pixel icon to '{target}'! Click Refresh in Hub.")
        elif target:
            messagebox.showerror("Not Found", f"No app named '{target}.py' found in apps/.")


if __name__ == "__main__":
    PixelStudioApp().mainloop()
