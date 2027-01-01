import json
from pathlib import Path
import random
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

SCORE_FILE = Path(__file__).resolve().parent.parent / "2048_highscore.json"

TILE_STYLES = {
    0: ("#252a34", "#252a34"),
    2: ("#eee4da", "#2b2d42"),
    4: ("#ede0c8", "#2b2d42"),
    8: ("#f2b179", "#ffffff"),
    16: ("#f59563", "#ffffff"),
    32: ("#f67c5f", "#ffffff"),
    64: ("#f65e3b", "#ffffff"),
    128: ("#edcf72", "#ffffff"),
    256: ("#edcc61", "#ffffff"),
    512: ("#edc850", "#ffffff"),
    1024: ("#edc53f", "#ffffff"),
    2048: ("#2f9e44", "#ffffff"),
}


class Game2048App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("PyOS 2048")
        self.geometry("460x560")
        self.resizable(False, False)
        sync_live_theme(self)

        self.best_score = self._load_best()
        self.score = 0
        self.won_notified = False
        self.grid_data = [[0] * 4 for _ in range(4)]
        self.cells: list[list[ctk.CTkLabel]] = []

        self._build_ui()
        self._bind_keys()
        self.new_game()

    def _load_best(self) -> int:
        if SCORE_FILE.exists():
            try:
                return int(json.loads(SCORE_FILE.read_text(encoding="utf-8")).get("best", 0))
            except Exception:
                pass
        return 0

    def _save_best(self) -> None:
        try:
            SCORE_FILE.write_text(json.dumps({"best": self.best_score}, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)

        top = ctk.CTkFrame(self, corner_radius=12)
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 10))
        top.grid_columnconfigure(1, weight=1)

        self.score_lbl = ctk.CTkLabel(
            top, text=f"Score: 0  •  Best: {self.best_score}", font=("Segoe UI", 15, "bold")
        )
        self.score_lbl.grid(row=0, column=0, padx=14, pady=12, sticky="w")

        ctk.CTkButton(
            top,
            text="New Game",
            width=100,
            fg_color=get_accent_color("#1971c2"),
            command=self.new_game,
        ).grid(row=0, column=2, padx=14, pady=12)

        board = ctk.CTkFrame(self, corner_radius=14, fg_color="#181c24")
        board.grid(row=1, column=0, padx=16, pady=6)

        for r in range(4):
            row_widgets = []
            for c in range(4):
                lbl = ctk.CTkLabel(
                    board,
                    text="",
                    width=92,
                    height=92,
                    corner_radius=10,
                    font=("Segoe UI", 26, "bold"),
                )
                lbl.grid(row=r, column=c, padx=6, pady=6)
                row_widgets.append(lbl)
            self.cells.append(row_widgets)

        self.status_lbl = ctk.CTkLabel(
            self,
            text="Use Arrow Keys or W A S D to slide & merge tiles",
            text_color="gray65",
            font=("Segoe UI", 12),
        )
        self.status_lbl.grid(row=2, column=0, pady=(8, 14))

    def _bind_keys(self) -> None:
        for key in ("<Left>", "<a>", "<A>"):
            self.bind(key, lambda _: self.move("left"))
        for key in ("<Right>", "<d>", "<D>"):
            self.bind(key, lambda _: self.move("right"))
        for key in ("<Up>", "<w>", "<W>"):
            self.bind(key, lambda _: self.move("up"))
        for key in ("<Down>", "<s>", "<S>"):
            self.bind(key, lambda _: self.move("down"))

    def new_game(self) -> None:
        self.score = 0
        self.won_notified = False
        self.grid_data = [[0] * 4 for _ in range(4)]
        self.status_lbl.configure(text="Use Arrow Keys or W A S D to slide & merge tiles", text_color="gray65")
        self._spawn_tile()
        self._spawn_tile()
        self._refresh_ui()

    def _spawn_tile(self) -> None:
        empty = [(r, c) for r in range(4) for c in range(4) if self.grid_data[r][c] == 0]
        if empty:
            r, c = random.choice(empty)
            self.grid_data[r][c] = 4 if random.random() < 0.1 else 2

    def _compress_and_merge(self, row: list[int]) -> list[int]:
        nums = [x for x in row if x != 0]
        merged: list[int] = []
        skip = False
        for i in range(len(nums)):
            if skip:
                skip = False
                continue
            if i + 1 < len(nums) and nums[i] == nums[i + 1]:
                val = nums[i] * 2
                merged.append(val)
                self.score += val
                if val == 2048 and not self.won_notified:
                    self.won_notified = True
                    send_notification("PyOS 2048", "You reached the 2048 tile!")
                skip = True
            else:
                merged.append(nums[i])
        return merged + [0] * (4 - len(merged))

    def move(self, direction: str) -> None:
        before = [row[:] for row in self.grid_data]

        if direction == "left":
            self.grid_data = [self._compress_and_merge(r) for r in self.grid_data]
        elif direction == "right":
            self.grid_data = [self._compress_and_merge(r[::-1])[::-1] for r in self.grid_data]
        elif direction == "up":
            cols = [[self.grid_data[r][c] for r in range(4)] for c in range(4)]
            cols = [self._compress_and_merge(col) for col in cols]
            self.grid_data = [[cols[c][r] for c in range(4)] for r in range(4)]
        elif direction == "down":
            cols = [[self.grid_data[r][c] for r in range(4)] for c in range(4)]
            cols = [self._compress_and_merge(col[::-1])[::-1] for col in cols]
            self.grid_data = [[cols[c][r] for c in range(4)] for r in range(4)]

        if self.grid_data != before:
            if self.score > self.best_score:
                self.best_score = self.score
                self._save_best()
            self._spawn_tile()
            self._refresh_ui()
            if not self._can_move():
                self.status_lbl.configure(text="Game Over! Click New Game to try again.", text_color="#ff6b6b")

    def _can_move(self) -> bool:
        for r in range(4):
            for c in range(4):
                val = self.grid_data[r][c]
                if val == 0:
                    return True
                if c < 3 and val == self.grid_data[r][c + 1]:
                    return True
                if r < 3 and val == self.grid_data[r + 1][c]:
                    return True
        return False

    def _refresh_ui(self) -> None:
        self.score_lbl.configure(text=f"Score: {self.score}  •  Best: {self.best_score}")
        for r in range(4):
            for c in range(4):
                val = self.grid_data[r][c]
                bg, fg = TILE_STYLES.get(val, (get_accent_color("#7950f2"), "#ffffff"))
                self.cells[r][c].configure(text=str(val) if val else "", fg_color=bg, text_color=fg)


if __name__ == "__main__":
    Game2048App().mainloop()
