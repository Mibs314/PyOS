import json
import math
from pathlib import Path
import random
import time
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

SAVE_FILE = Path(__file__).resolve().parent.parent / "virtual_pet_save.json"
CANVAS_W = 420
CANVAS_H = 260


class VirtualPetApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("PyOS Virtual Pet")
        self.geometry("460x530")
        self.resizable(False, False)
        sync_live_theme(self)

        self.pet_state = self._load_state()
        self.pet_x = CANVAS_W / 2
        self.target_x = CANVAS_W / 2
        self.facing = 1
        self.tick_count = 0
        self.action_state = "idle"  # idle, eating, playing, sleeping, heart
        self.action_timer = 0
        self.particles: list[dict] = []
        self.warned_low = False

        self._build_ui()
        self._update_bars()
        self._animate()
        self._decay_loop()

    def _load_state(self) -> dict:
        default = {
            "name": "Mochi",
            "hunger": 80.0,
            "happiness": 85.0,
            "energy": 90.0,
            "sleeping": False,
            "last_seen": time.time(),
        }
        if SAVE_FILE.exists():
            try:
                raw = json.loads(SAVE_FILE.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    state = {**default, **raw}
                    elapsed_mins = max(0.0, (time.time() - float(state["last_seen"])) / 60.0)
                    decay = min(40.0, elapsed_mins * 0.25)
                    state["hunger"] = max(10.0, state["hunger"] - decay)
                    state["happiness"] = max(10.0, state["happiness"] - decay * 0.8)
                    if state["sleeping"]:
                        state["energy"] = min(100.0, state["energy"] + elapsed_mins * 0.6)
                    else:
                        state["energy"] = max(10.0, state["energy"] - decay * 0.5)
                    return state
            except Exception:
                pass
        return default

    def _save_state(self) -> None:
        self.pet_state["last_seen"] = time.time()
        try:
            SAVE_FILE.write_text(json.dumps(self.pet_state, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)

        # --- Top Header ---
        top = ctk.CTkFrame(self, corner_radius=12)
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        top.grid_columnconfigure(1, weight=1)

        self.name_lbl = ctk.CTkLabel(
            top, text=f"🐾 {self.pet_state['name']}", font=("Segoe UI", 18, "bold")
        )
        self.name_lbl.grid(row=0, column=0, padx=14, pady=10, sticky="w")

        self.mood_lbl = ctk.CTkLabel(
            top, text="Feeling Cozy", text_color="gray70", font=("Segoe UI", 13)
        )
        self.mood_lbl.grid(row=0, column=1, padx=8, pady=10, sticky="e")

        ctk.CTkButton(
            top,
            text="Rename",
            width=72,
            height=28,
            fg_color="gray35",
            hover_color="gray25",
            command=self._rename_pet,
        ).grid(row=0, column=2, padx=(4, 12), pady=10)

        # --- Pet Habitat Canvas ---
        habitat = ctk.CTkFrame(self, corner_radius=14)
        habitat.grid(row=1, column=0, padx=16, pady=4)

        self.canvas = tk.Canvas(
            habitat,
            width=CANVAS_W,
            height=CANVAS_H,
            bg="#151922",
            highlightthickness=0,
        )
        self.canvas.pack(padx=10, pady=10)
        self.canvas.bind("<Button-1>", self._pet_clicked)

        # --- Status Bars ---
        stats = ctk.CTkFrame(self, corner_radius=12)
        stats.grid(row=2, column=0, sticky="ew", padx=16, pady=8)
        stats.grid_columnconfigure(1, weight=1)

        self.hunger_bar = self._make_stat_row(stats, 0, "🍎 Hunger", "#ff922b")
        self.happy_bar = self._make_stat_row(stats, 1, "💖 Happy", "#f06595")
        self.energy_bar = self._make_stat_row(stats, 2, "⚡ Energy", "#51cf66")

        # --- Action Buttons ---
        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.grid(row=3, column=0, sticky="ew", padx=16, pady=(4, 14))
        for i in range(4):
            actions.grid_columnconfigure(i, weight=1)

        accent = get_accent_color("#1971c2")

        ctk.CTkButton(
            actions, text="🍎 Feed", height=36, fg_color=accent, command=self.feed_pet
        ).grid(row=0, column=0, padx=(0, 5), sticky="ew")

        ctk.CTkButton(
            actions, text="🎾 Play", height=36, fg_color=accent, command=self.play_pet
        ).grid(row=0, column=1, padx=5, sticky="ew")

        ctk.CTkButton(
            actions, text="✨ Pet", height=36, fg_color=accent, command=self.cuddle_pet
        ).grid(row=0, column=2, padx=5, sticky="ew")

        self.sleep_btn = ctk.CTkButton(
            actions,
            text="Wake Up" if self.pet_state["sleeping"] else "💤 Sleep",
            height=36,
            fg_color="gray35",
            hover_color="gray25",
            command=self.toggle_sleep,
        )
        self.sleep_btn.grid(row=0, column=3, padx=(5, 0), sticky="ew")

    def _make_stat_row(self, parent, row: int, label: str, color: str) -> ctk.CTkProgressBar:
        ctk.CTkLabel(parent, text=label, font=("Segoe UI", 12, "bold"), width=82, anchor="w").grid(
            row=row, column=0, padx=(12, 8), pady=5
        )
        bar = ctk.CTkProgressBar(parent, height=12, progress_color=color)
        bar.grid(row=row, column=1, padx=(0, 14), pady=5, sticky="ew")
        return bar

    def _rename_pet(self) -> None:
        dialog = ctk.CTkInputDialog(text="Enter a new name for your pet:", title="Rename Pet")
        new_name = (dialog.get_input() or "").strip()
        if new_name:
            self.pet_state["name"] = new_name[:18]
            self.name_lbl.configure(text=f"🐾 {self.pet_state['name']}")
            self._save_state()

    def _spawn_particles(self, symbol: str, color: str, count: int = 5) -> None:
        for _ in range(count):
            self.particles.append(
                {
                    "x": self.pet_x + random.uniform(-28, 28),
                    "y": CANVAS_H - 95 + random.uniform(-15, 10),
                    "vy": random.uniform(-1.6, -0.7),
                    "symbol": symbol,
                    "color": color,
                    "life": 36,
                }
            )

    def _pet_clicked(self, event) -> None:
        if abs(event.x - self.pet_x) < 55 and event.y > CANVAS_H - 135:
            self.cuddle_pet()
        else:
            self.target_x = max(70, min(CANVAS_W - 70, float(event.x)))

    def feed_pet(self) -> None:
        if self.pet_state["sleeping"]:
            self.toggle_sleep()
        self.pet_state["hunger"] = min(100.0, self.pet_state["hunger"] + 22.0)
        self.pet_state["energy"] = min(100.0, self.pet_state["energy"] + 5.0)
        self.action_state = "eating"
        self.action_timer = 35
        self._spawn_particles("🍓", "#ff6b6b", 5)
        self._update_bars()
        self._save_state()

    def play_pet(self) -> None:
        if self.pet_state["sleeping"]:
            self.toggle_sleep()
        if self.pet_state["energy"] < 15.0:
            self.mood_lbl.configure(text="Too sleepy to play!")
            return
        self.pet_state["happiness"] = min(100.0, self.pet_state["happiness"] + 20.0)
        self.pet_state["energy"] = max(0.0, self.pet_state["energy"] - 12.0)
        self.pet_state["hunger"] = max(0.0, self.pet_state["hunger"] - 8.0)
        self.action_state = "playing"
        self.action_timer = 45
        self._spawn_particles("★", "#fcc419", 6)
        self._update_bars()
        self._save_state()

    def cuddle_pet(self) -> None:
        if self.pet_state["sleeping"]:
            self._spawn_particles("z", "#74c0fc", 3)
            return
        self.pet_state["happiness"] = min(100.0, self.pet_state["happiness"] + 10.0)
        self.action_state = "heart"
        self.action_timer = 30
        self._spawn_particles("♥", "#f06595", 5)
        self._update_bars()
        self._save_state()

    def toggle_sleep(self) -> None:
        self.pet_state["sleeping"] = not self.pet_state["sleeping"]
        self.sleep_btn.configure(text="Wake Up" if self.pet_state["sleeping"] else "💤 Sleep")
        self.action_state = "sleeping" if self.pet_state["sleeping"] else "idle"
        self._update_bars()
        self._save_state()

    def _update_bars(self) -> None:
        self.hunger_bar.set(self.pet_state["hunger"] / 100.0)
        self.happy_bar.set(self.pet_state["happiness"] / 100.0)
        self.energy_bar.set(self.pet_state["energy"] / 100.0)

        if self.pet_state["sleeping"]:
            mood = "Sleeping peacefully..."
        elif self.pet_state["hunger"] < 25:
            mood = "Hungry for snacks!"
        elif self.pet_state["energy"] < 25:
            mood = "Getting sleepy..."
        elif self.pet_state["happiness"] > 75:
            mood = "Super happy & cozy!"
        else:
            mood = "Chilling on your desktop"
        self.mood_lbl.configure(text=mood)

    def _decay_loop(self) -> None:
        if not self.winfo_exists():
            return

        if self.pet_state["sleeping"]:
            self.pet_state["energy"] = min(100.0, self.pet_state["energy"] + 2.5)
            self.pet_state["hunger"] = max(0.0, self.pet_state["hunger"] - 0.6)
            if self.pet_state["energy"] >= 100.0:
                self.toggle_sleep()
                send_notification("PyOS Virtual Pet", f"{self.pet_state['name']} is wide awake and energized!")
        else:
            self.pet_state["hunger"] = max(0.0, self.pet_state["hunger"] - 1.2)
            self.pet_state["happiness"] = max(0.0, self.pet_state["happiness"] - 0.9)
            self.pet_state["energy"] = max(0.0, self.pet_state["energy"] - 0.8)

            if self.pet_state["hunger"] < 20.0 and not self.warned_low:
                self.warned_low = True
                send_notification("PyOS Virtual Pet", f"{self.pet_state['name']} is getting hungry!")
            elif self.pet_state["hunger"] >= 30.0:
                self.warned_low = False

        self._update_bars()
        self._save_state()
        self.after(6000, self._decay_loop)

    def _animate(self) -> None:
        if not self.winfo_exists():
            return

        self.tick_count += 1
        if self.action_timer > 0:
            self.action_timer -= 1
            if self.action_timer == 0 and not self.pet_state["sleeping"]:
                self.action_state = "idle"

        # Wander movement when awake
        if not self.pet_state["sleeping"]:
            if abs(self.target_x - self.pet_x) < 3.0:
                if random.random() < 0.02:
                    self.target_x = random.uniform(75, CANVAS_W - 75)
            else:
                step = 1.4 if self.action_state == "playing" else 0.75
                if self.target_x > self.pet_x:
                    self.pet_x += step
                    self.facing = 1
                else:
                    self.pet_x -= step
                    self.facing = -1
        else:
            if self.tick_count % 35 == 0:
                self._spawn_particles("z", "#74c0fc", 1)

        self._draw_scene()
        self.after(45, self._animate)

    def _draw_scene(self) -> None:
        self.canvas.delete("all")
        is_night = self.pet_state["sleeping"]

        # Sky & Room Background
        sky_color = "#10141d" if is_night else "#1a2234"
        floor_color = "#1c2436" if is_night else "#253047"
        self.canvas.create_rectangle(0, 0, CANVAS_W, CANVAS_H - 46, fill=sky_color, outline="")
        self.canvas.create_rectangle(0, CANVAS_H - 46, CANVAS_W, CANVAS_H, fill=floor_color, outline="")

        # Cozy Window
        win_x1, win_y1, win_x2, win_y2 = 42, 28, 126, 108
        win_bg = "#0b132b" if is_night else "#339af0"
        self.canvas.create_rectangle(win_x1, win_y1, win_x2, win_y2, fill=win_bg, outline="#3b4252", width=3)
        if is_night:
            self.canvas.create_oval(56, 40, 74, 58, fill="#ffe066", outline="")
        else:
            self.canvas.create_oval(88, 40, 108, 60, fill="#ffd43b", outline="")
        self.canvas.create_line(84, win_y1, 84, win_y2, fill="#3b4252", width=2)
        self.canvas.create_line(win_x1, 68, win_x2, 68, fill="#3b4252", width=2)

        # Cozy Pet Bed
        self.canvas.create_oval(
            CANVAS_W - 135, CANVAS_H - 60, CANVAS_W - 35, CANVAS_H - 28,
            fill="#5f3dc4", outline="#7950f2", width=2
        )

        # Pet Bounce & Coordinates
        if is_night:
            bob = math.sin(self.tick_count * 0.08) * 1.5
        elif self.action_state == "playing":
            bob = -abs(math.sin(self.tick_count * 0.25)) * 18
        else:
            bob = math.sin(self.tick_count * 0.14) * 3.5

        cx = self.pet_x
        cy = CANVAS_H - 68 + bob

        # Ground shadow
        self.canvas.create_oval(cx - 32, CANVAS_H - 42, cx + 32, CANVAS_H - 28, fill="#0e121a", outline="")

        # Pet Body (Slime / Cat-blob hybrid in accent color)
        body_col = get_accent_color("#4dabf7")
        # Ears
        self.canvas.create_polygon(cx - 28, cy - 18, cx - 18, cy - 44, cx - 6, cy - 22, fill=body_col, outline="")
        self.canvas.create_polygon(cx + 28, cy - 18, cx + 18, cy - 44, cx + 6, cy - 22, fill=body_col, outline="")
        # Main body
        self.canvas.create_oval(cx - 36, cy - 30, cx + 36, cy + 28, fill=body_col, outline="#e7f5ff", width=2)

        # Face expression
        eye_offset = self.facing * 5
        if is_night:
            # Closed sleeping eyes
            self.canvas.create_line(cx - 16 + eye_offset, cy - 2, cx - 6 + eye_offset, cy - 2, fill="#111827", width=2)
            self.canvas.create_line(cx + 6 + eye_offset, cy - 2, cx + 16 + eye_offset, cy - 2, fill="#111827", width=2)
        else:
            blink = (self.tick_count % 70) in (0, 1)
            if blink:
                self.canvas.create_line(cx - 15 + eye_offset, cy - 4, cx - 7 + eye_offset, cy - 4, fill="#111827", width=2)
                self.canvas.create_line(cx + 7 + eye_offset, cy - 4, cx + 15 + eye_offset, cy - 4, fill="#111827", width=2)
            else:
                self.canvas.create_oval(cx - 15 + eye_offset, cy - 9, cx - 7 + eye_offset, cy + 1, fill="#111827", outline="")
                self.canvas.create_oval(cx + 7 + eye_offset, cy - 9, cx + 15 + eye_offset, cy + 1, fill="#111827", outline="")
                # Eye sparkles
                self.canvas.create_oval(cx - 13 + eye_offset, cy - 7, cx - 10 + eye_offset, cy - 4, fill="#ffffff", outline="")
                self.canvas.create_oval(cx + 9 + eye_offset, cy - 7, cx + 12 + eye_offset, cy - 4, fill="#ffffff", outline="")

        # Blush cheeks
        self.canvas.create_oval(cx - 23 + eye_offset, cy + 2, cx - 15 + eye_offset, cy + 7, fill="#ff8787", outline="")
        self.canvas.create_oval(cx + 15 + eye_offset, cy + 2, cx + 23 + eye_offset, cy + 7, fill="#ff8787", outline="")

        # Mouth
        if self.action_state in ("eating", "playing", "heart"):
            self.canvas.create_arc(
                cx - 6 + eye_offset, cy + 1, cx + 6 + eye_offset, cy + 11,
                start=180, extent=180, fill="#ff6b6b", outline="#111827", width=1.5
            )
        else:
            self.canvas.create_arc(
                cx - 5 + eye_offset, cy + 2, cx + 5 + eye_offset, cy + 9,
                start=190, extent=160, style="arc", outline="#111827", width=2
            )

        # Floating Particles
        alive = []
        for p in self.particles:
            p["y"] += p["vy"]
            p["life"] -= 1
            if p["life"] > 0:
                self.canvas.create_text(
                    p["x"], p["y"], text=p["symbol"], fill=p["color"], font=("Segoe UI", 14, "bold")
                )
                alive.append(p)
        self.particles = alive


if __name__ == "__main__":
    VirtualPetApp().mainloop()
