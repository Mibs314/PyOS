import json
from pathlib import Path
import random
import tkinter as tk
import customtkinter as ctk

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

SCORE_FILE = Path(__file__).resolve().parent.parent / "snake_highscore.json"

CELL_SIZE = 28
GRID_COLS = 26
GRID_ROWS = 22
CANVAS_W = CELL_SIZE * GRID_COLS
CANVAS_H = CELL_SIZE * GRID_ROWS

SPEEDS = {
    "Chill": 135,
    "Normal": 100,
    "Fast": 70,
}

class SnakeApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("PyOS Snake")
        self.geometry("800x740")
        self.resizable(False, False)
        sync_live_theme(self)

        self.high_score = self._load_high_score()
        self.score = 0
        self.direction = (1, 0)
        self.next_direction = (1, 0)
        self.snake: list[tuple[int, int]] = []
        self.food: tuple[int, int] = (0, 0)
        self.running = False
        self.paused = False
        self.after_id: str | None = None

        self._build_ui()
        self._bind_controls()
        self.new_game(auto_start=False)

    def _load_high_score(self) -> int:
        if SCORE_FILE.exists():
            try:
                data = json.loads(SCORE_FILE.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return int(data.get("high_score", 0))
            except (OSError, ValueError, json.JSONDecodeError):
                pass
        return 0

    def _save_high_score(self) -> None:
        try:
            SCORE_FILE.write_text(json.dumps({"high_score": self.high_score}, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)

        # --- Top Score & Controls Bar ---
        topbar = ctk.CTkFrame(self, corner_radius=12)
        topbar.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        topbar.grid_columnconfigure(1, weight=1)

        self.score_lbl = ctk.CTkLabel(
            topbar,
            text=f"Score: 0   •   Best: {self.high_score}",
            font=("Segoe UI", 15, "bold"),
        )
        self.score_lbl.grid(row=0, column=0, padx=14, pady=10, sticky="w")

        self.speed_menu = ctk.CTkOptionMenu(
            topbar,
            values=list(SPEEDS.keys()),
            width=100,
            command=lambda _: self.focus_set(),
        )
        self.speed_menu.set("Normal")
        self.speed_menu.grid(row=0, column=2, padx=6, pady=10)

        self.pause_btn = ctk.CTkButton(
            topbar,
            text="Pause",
            width=75,
            fg_color="gray35",
            hover_color="gray25",
            command=self.toggle_pause,
        )
        self.pause_btn.grid(row=0, column=3, padx=4, pady=10)

        self.restart_btn = ctk.CTkButton(
            topbar,
            text="New Game",
            width=95,
            fg_color=get_accent_color("#2b8a3e"),
            command=lambda: self.new_game(auto_start=True),
        )
        self.restart_btn.grid(row=0, column=4, padx=(4, 14), pady=10)

        # --- Game Board Canvas ---
        board_wrap = ctk.CTkFrame(self, corner_radius=12)
        board_wrap.grid(row=1, column=0, padx=16, pady=4)

        self.canvas = tk.Canvas(
            board_wrap,
            width=CANVAS_W,
            height=CANVAS_H,
            bg="#141820",
            highlightthickness=0,
        )
        self.canvas.pack(padx=10, pady=10)

        # --- Footer Hint ---
        ctk.CTkLabel(
            self,
            text="Controls: Arrow Keys or W A S D to move  •  Space to Pause  •  Enter for New Game",
            text_color="gray65",
            font=("Segoe UI", 12),
        ).grid(row=2, column=0, pady=(4, 12))

    def _bind_controls(self) -> None:
        self.bind("<Up>", lambda _: self._queue_dir(0, -1))
        self.bind("<Down>", lambda _: self._queue_dir(0, 1))
        self.bind("<Left>", lambda _: self._queue_dir(-1, 0))
        self.bind("<Right>", lambda _: self._queue_dir(1, 0))

        self.bind("<w>", lambda _: self._queue_dir(0, -1))
        self.bind("<W>", lambda _: self._queue_dir(0, -1))
        self.bind("<s>", lambda _: self._queue_dir(0, 1))
        self.bind("<S>", lambda _: self._queue_dir(0, 1))
        self.bind("<a>", lambda _: self._queue_dir(-1, 0))
        self.bind("<A>", lambda _: self._queue_dir(-1, 0))
        self.bind("<d>", lambda _: self._queue_dir(1, 0))
        self.bind("<D>", lambda _: self._queue_dir(1, 0))

        self.bind("<space>", lambda _: self.toggle_pause())
        self.bind("<Return>", lambda _: self.new_game(auto_start=True))

    def _queue_dir(self, dx: int, dy: int) -> None:
        # Start immediately if waiting on the title overlay
        if not self.running and not self.paused and len(self.snake) == 3 and self.score == 0:
            if (dx, dy) != (-1, 0):
                self.direction = (dx, dy)
                self.next_direction = (dx, dy)
                self.running = True
                self._tick()
            return

        # Prevent 180-degree self-reversal
        if (dx, dy) != (-self.direction[0], -self.direction[1]):
            self.next_direction = (dx, dy)

    def new_game(self, auto_start: bool = True) -> None:
        if self.after_id is not None:
            self.after_cancel(self.after_id)
            self.after_id = None

        mid_x, mid_y = GRID_COLS // 2, GRID_ROWS // 2
        self.snake = [(mid_x, mid_y), (mid_x - 1, mid_y), (mid_x - 2, mid_y)]
        self.direction = (1, 0)
        self.next_direction = (1, 0)
        self.score = 0
        self.paused = False
        self.running = auto_start
        self.pause_btn.configure(text="Pause")
        self._update_score_label()
        self._spawn_food()
        self._draw_board()
        self.focus_set()

        if auto_start:
            self._tick()
        else:
            self._draw_overlay("PYOS SNAKE", "Press any Arrow / WASD key or 'New Game' to start")

    def toggle_pause(self) -> None:
        if not self.running and not self.paused:
            return
        self.paused = not self.paused
        if self.paused:
            self.running = False
            if self.after_id is not None:
                self.after_cancel(self.after_id)
                self.after_id = None
            self.pause_btn.configure(text="Resume")
            self._draw_overlay("PAUSED", "Press Space or 'Resume' to continue")
        else:
            self.running = True
            self.pause_btn.configure(text="Pause")
            self._draw_board()
            self._tick()

    def _spawn_food(self) -> None:
        occupied = set(self.snake)
        free_cells = [
            (x, y)
            for x in range(GRID_COLS)
            for y in range(GRID_ROWS)
            if (x, y) not in occupied
        ]
        if free_cells:
            self.food = random.choice(free_cells)

    def _update_score_label(self) -> None:
        self.score_lbl.configure(text=f"Score: {self.score}   •   Best: {self.high_score}")

    def _tick(self) -> None:
        if not self.running or not self.winfo_exists():
            return

        self.direction = self.next_direction
        head_x, head_y = self.snake[0]
        new_head = (head_x + self.direction[0], head_y + self.direction[1])

        # Check wall or self collision
        hit_wall = not (0 <= new_head[0] < GRID_COLS and 0 <= new_head[1] < GRID_ROWS)
        hit_self = new_head in self.snake[:-1]
        if hit_wall or hit_self:
            self._game_over()
            return

        self.snake.insert(0, new_head)

        if new_head == self.food:
            self.score += 10
            if self.score > self.high_score:
                self.high_score = self.score
                self._save_high_score()
            self._update_score_label()
            self._spawn_food()
        else:
            self.snake.pop()

        self._draw_board()
        delay = SPEEDS.get(self.speed_menu.get(), 100)
        self.after_id = self.after(delay, self._tick)

    def _draw_board(self) -> None:
        self.canvas.delete("all")

        # Subtle grid lines
        for c in range(1, GRID_COLS):
            x = c * CELL_SIZE
            self.canvas.create_line(x, 0, x, CANVAS_H, fill="#1c222d")
        for r in range(1, GRID_ROWS):
            y = r * CELL_SIZE
            self.canvas.create_line(0, y, CANVAS_W, y, fill="#1c222d")

        # Draw apple/food
        fx, fy = self.food
        pad = 3
        self.canvas.create_oval(
            fx * CELL_SIZE + pad,
            fy * CELL_SIZE + pad,
            (fx + 1) * CELL_SIZE - pad,
            (fy + 1) * CELL_SIZE - pad,
            fill="#fa5252",
            outline="#ffa8a8",
            width=1,
        )

        # Draw snake segments
        head_color = get_accent_color("#40c057")
        for idx, (sx, sy) in enumerate(self.snake):
            x1, y1 = sx * CELL_SIZE + 2, sy * CELL_SIZE + 2
            x2, y2 = (sx + 1) * CELL_SIZE - 2, (sy + 1) * CELL_SIZE - 2
            fill_col = head_color if idx == 0 else "#51cf66"
            self.canvas.create_rectangle(x1, y1, x2, y2, fill=fill_col, outline="")

    def _draw_overlay(self, title: str, subtitle: str) -> None:
        self.canvas.create_rectangle(
        90, CANVAS_H // 2 - 68, CANVAS_W - 90, CANVAS_H // 2 + 68,
        fill="#0f131a",
        outline="#3b4252",
        width=2,
    )
        self.canvas.create_text(
        CANVAS_W // 2, CANVAS_H // 2 - 22,
        text=title,
        fill="#f8f9fa",
        font=("Segoe UI", 26, "bold"),
    )
        self.canvas.create_text(
        CANVAS_W // 2, CANVAS_H // 2 + 24,
        text=subtitle,
        fill="#adb5bd",
        font=("Segoe UI", 14),
    )


    def _game_over(self) -> None:
        self.running = False
        self._draw_board()
        is_new_record = self.score > 0 and self.score == self.high_score
        msg = (
            f"New High Score: {self.score}! Press Enter to play again"
            if is_new_record
            else f"Final Score: {self.score}  •  Press Enter to play again"
        )
        self._draw_overlay("GAME OVER", msg)
        if is_new_record:
            send_notification("PyOS Snake High Score!", f"You set a new record of {self.score} points!")


if __name__ == "__main__":
    app = SnakeApp()
    app.mainloop()
