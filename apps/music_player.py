import ctypes
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox
import wave
import customtkinter as ctk

try:
    import pygame
    pygame.mixer.init()
    HAS_PYGAME = True
except Exception:
    HAS_PYGAME = False

if os.name == "nt":
    import winsound
else:
    winsound = None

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
STATE_FILE = PYOS_DIR / "music_player_state.json"
SOUNDS_DIR = PYOS_DIR / "sounds"

SUPPORTED_EXTS = (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac")


class AudioBackend:
    """Handles cross-platform playback via pygame (if installed) or native Windows/macOS APIs."""

    def __init__(self):
        self.mac_proc: subprocess.Popen | None = None
        self.win_mci_open = False
        self.is_playing = False
        self.is_paused = False
        self.volume = 0.8

    def set_volume(self, value: float) -> None:
        self.volume = max(0.0, min(1.0, value))
        if HAS_PYGAME:
            pygame.mixer.music.set_volume(self.volume)
        elif os.name == "nt" and self.win_mci_open:
            vol_1000 = int(self.volume * 1000)
            ctypes.windll.winmm.mciSendStringW(f"setaudio pyos_track volume to {vol_1000}", None, 0, None)

    def play(self, file_path: Path) -> tuple[bool, str]:
        self.stop()
        path_str = str(file_path.resolve())
        ext = file_path.suffix.lower()

        if HAS_PYGAME:
            try:
                pygame.mixer.music.load(path_str)
                pygame.mixer.music.set_volume(self.volume)
                pygame.mixer.music.play()
                self.is_playing = True
                self.is_paused = False
                return True, "Playing (pygame engine)"
            except Exception as err:
                return False, f"Pygame playback error: {err}"

        if sys.platform == "darwin":
            try:
                self.mac_proc = subprocess.Popen(
                    ["afplay", "-v", str(self.volume), path_str],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                self.is_playing = True
                self.is_paused = False
                return True, "Playing (macOS afplay)"
            except Exception as err:
                return False, f"macOS audio error: {err}"

        if os.name == "nt":
            if ext == ".wav" and winsound is not None:
                try:
                    winsound.PlaySound(path_str, winsound.SND_FILENAME | winsound.SND_ASYNC)
                    self.is_playing = True
                    self.is_paused = False
                    return True, "Playing WAV (Windows native)"
                except Exception as err:
                    return False, f"WAV playback error: {err}"
            else:
                try:
                    winmm = ctypes.windll.winmm
                    winmm.mciSendStringW("close pyos_track", None, 0, None)
                    rc = winmm.mciSendStringW(f'open "{path_str}" alias pyos_track', None, 0, None)
                    if rc != 0:
                        return False, "Unsupported format. Install 'pygame' in PyOS Store for full format support."
                    self.win_mci_open = True
                    self.set_volume(self.volume)
                    winmm.mciSendStringW("play pyos_track", None, 0, None)
                    self.is_playing = True
                    self.is_paused = False
                    return True, "Playing MP3 (Windows MCI)"
                except Exception as err:
                    return False, f"Windows MCI error: {err}"

        return False, "No supported audio backend found."

    def toggle_pause(self) -> bool:
        if not self.is_playing:
            return False

        if HAS_PYGAME:
            if self.is_paused:
                pygame.mixer.music.unpause()
                self.is_paused = False
            else:
                pygame.mixer.music.pause()
                self.is_paused = True
            return True

        if os.name == "nt" and self.win_mci_open:
            winmm = ctypes.windll.winmm
            if self.is_paused:
                winmm.mciSendStringW("resume pyos_track", None, 0, None)
                self.is_paused = False
            else:
                winmm.mciSendStringW("pause pyos_track", None, 0, None)
                self.is_paused = True
            return True

        return False

    def stop(self) -> None:
        if HAS_PYGAME:
            try:
                pygame.mixer.music.stop()
            except Exception:
                pass
        if self.mac_proc is not None:
            if self.mac_proc.poll() is None:
                self.mac_proc.terminate()
            self.mac_proc = None
        if os.name == "nt":
            if winsound is not None:
                try:
                    winsound.PlaySound(None, 0)
                except Exception:
                    pass
            if self.win_mci_open:
                ctypes.windll.winmm.mciSendStringW("close pyos_track", None, 0, None)
                self.win_mci_open = False

        self.is_playing = False
        self.is_paused = False

    def check_finished(self) -> bool:
        if not self.is_playing or self.is_paused:
            return False
        if HAS_PYGAME:
            return not pygame.mixer.music.get_busy()
        if sys.platform == "darwin" and self.mac_proc is not None:
            return self.mac_proc.poll() is not None
        if os.name == "nt" and self.win_mci_open:
            buf = ctypes.create_unicode_buffer(64)
            ctypes.windll.winmm.mciSendStringW("status pyos_track mode", buf, 64, None)
            return buf.value.strip().lower() == "stopped"
        return False


class MusicPlayerApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("PyOS Music & Sound Player")
        self.geometry("620x520")
        self.minsize(560, 460)
        sync_live_theme(self)

        self.backend = AudioBackend()
        self.playlist: list[Path] = []
        self.current_index: int = -1
        self.loop_mode = False
        self.row_buttons: list[ctk.CTkButton] = []

        self._build_ui()
        self._load_saved_playlist()
        self._poll_playback()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # --- Top Action Bar ---
        top = ctk.CTkFrame(self, corner_radius=12)
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        top.grid_columnconfigure(0, weight=1)

        engine_tag = "Engine: pygame.mixer" if HAS_PYGAME else "Engine: Built-in OS Audio"
        ctk.CTkLabel(top, text=f"🎵 PyOS Player  •  {engine_tag}", font=("Segoe UI", 15, "bold")).grid(
            row=0, column=0, padx=14, pady=10, sticky="w"
        )

        ctk.CTkButton(top, text="+ Add Files", width=95, command=self.add_files).grid(
            row=0, column=1, padx=4, pady=10
        )
        ctk.CTkButton(top, text="+ Folder", width=85, command=self.add_folder).grid(
            row=0, column=2, padx=4, pady=10
        )
        ctk.CTkButton(
            top,
            text="Demo Chimes",
            width=105,
            fg_color="gray35",
            hover_color="gray25",
            command=self.create_demo_sounds,
        ).grid(row=0, column=3, padx=(4, 12), pady=10)

        # --- Now Playing Card ---
        now_card = ctk.CTkFrame(self, corner_radius=12)
        now_card.grid(row=1, column=0, sticky="ew", padx=16, pady=4)
        now_card.grid_columnconfigure(0, weight=1)

        self.track_lbl = ctk.CTkLabel(
            now_card, text="No track selected", font=("Segoe UI", 17, "bold"), anchor="w"
        )
        self.track_lbl.grid(row=0, column=0, padx=16, pady=(12, 2), sticky="ew")

        self.status_lbl = ctk.CTkLabel(
            now_card,
            text="Add MP3/WAV files or click 'Demo Chimes' to generate sample tones.",
            text_color="gray70",
            font=("Segoe UI", 12),
            anchor="w",
        )
        self.status_lbl.grid(row=1, column=0, padx=16, pady=(0, 12), sticky="ew")

        # --- Scrollable Playlist ---
        self.list_frame = ctk.CTkScrollableFrame(self, label_text="Playlist Queue")
        self.list_frame.grid(row=2, column=0, sticky="nsew", padx=16, pady=6)
        self.list_frame.grid_columnconfigure(0, weight=1)

        # --- Transport & Volume Controls ---
        controls = ctk.CTkFrame(self, corner_radius=12)
        controls.grid(row=3, column=0, sticky="ew", padx=16, pady=(4, 14))
        controls.grid_columnconfigure(5, weight=1)

        accent = get_accent_color("#1971c2")

        ctk.CTkButton(controls, text="⏮", width=44, height=36, command=self.prev_track).grid(
            row=0, column=0, padx=(12, 4), pady=10
        )
        self.play_btn = ctk.CTkButton(
            controls, text="▶ Play", width=92, height=36, fg_color=accent, command=self.play_or_pause
        )
        self.play_btn.grid(row=0, column=1, padx=4, pady=10)

        ctk.CTkButton(
            controls,
            text="⏹",
            width=44,
            height=36,
            fg_color="gray35",
            hover_color="#a61e1e",
            command=self.stop_track,
        ).grid(row=0, column=2, padx=4, pady=10)

        ctk.CTkButton(controls, text="⏭", width=44, height=36, command=self.next_track).grid(
            row=0, column=3, padx=4, pady=10
        )

        self.loop_btn = ctk.CTkButton(
            controls,
            text="🔁 Off",
            width=68,
            height=36,
            fg_color="gray35",
            command=self._toggle_loop,
        )
        self.loop_btn.grid(row=0, column=4, padx=6, pady=10)

        vol_box = ctk.CTkFrame(controls, fg_color="transparent")
        vol_box.grid(row=0, column=5, padx=(8, 14), pady=10, sticky="e")

        ctk.CTkLabel(vol_box, text="🔊", font=("Segoe UI", 14)).pack(side="left", padx=(0, 6))
        self.vol_slider = ctk.CTkSlider(
            vol_box, from_=0.0, to=1.0, width=110, command=self._on_volume_change
        )
        self.vol_slider.set(0.8)
        self.vol_slider.pack(side="left")

    def _on_volume_change(self, val: float) -> None:
        self.backend.set_volume(float(val))

    def _toggle_loop(self) -> None:
        self.loop_mode = not self.loop_mode
        accent = get_accent_color("#1971c2")
        self.loop_btn.configure(
            text="🔁 On" if self.loop_mode else "🔁 Off",
            fg_color=accent if self.loop_mode else "gray35",
        )

    def _load_saved_playlist(self) -> None:
        if STATE_FILE.exists():
            try:
                data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
                paths = [Path(p) for p in data.get("playlist", []) if Path(p).is_file()]
                self.playlist = paths
            except Exception:
                self.playlist = []
        self._render_playlist()

    def _save_playlist(self) -> None:
        try:
            STATE_FILE.write_text(
                json.dumps({"playlist": [str(p) for p in self.playlist]}, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    def add_files(self) -> None:
        files = filedialog.askopenfilenames(
            title="Select Audio Files",
            filetypes=[("Audio Files", "*.mp3 *.wav *.m4a *.aac *.ogg *.flac"), ("All Files", "*.*")],
        )
        if not files:
            return
        for f in files:
            p = Path(f)
            if p not in self.playlist:
                self.playlist.append(p)
        self._save_playlist()
        self._render_playlist()

    def add_folder(self) -> None:
        folder = filedialog.askdirectory(title="Select Music Folder")
        if not folder:
            return
        added = 0
        for p in sorted(Path(folder).iterdir()):
            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS and p not in self.playlist:
                self.playlist.append(p)
                added += 1
        self._save_playlist()
        self._render_playlist()
        if added:
            send_notification("PyOS Music Player", f"Added {added} audio track(s) to queue.")

    def create_demo_sounds(self) -> None:
        """Synthesizes pleasant polyphonic WAV chimes using only Python's standard library."""
        SOUNDS_DIR.mkdir(exist_ok=True)
        presets = [
            ("cozy_chime.wav", [523.25, 659.25, 783.99, 1046.50], 1.8),
            ("focus_bell.wav", [440.00, 554.37, 659.25], 2.2),
            ("retro_levelup.wav", [392.00, 523.25, 659.25, 783.99], 1.4),
        ]
        sample_rate = 44100
        for filename, freqs, duration in presets:
            out_path = SOUNDS_DIR / filename
            total_samples = int(sample_rate * duration)
            with wave.open(str(out_path), "w") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sample_rate)
                frames = bytearray()
                for i in range(total_samples):
                    t = i / sample_rate
                    env = math.exp(-2.2 * t)
                    val = sum(math.sin(2 * math.pi * f * t) for f in freqs) / len(freqs)
                    sample = int(max(-32767, min(32767, val * env * 24000)))
                    frames.extend(struct.pack("<h", sample))
                wf.writeframes(bytes(frames))

            if out_path not in self.playlist:
                self.playlist.append(out_path)

        self._save_playlist()
        self._render_playlist()
        send_notification("PyOS Sound Player", "Generated 3 demo chime WAV files in sounds/!")

    def _render_playlist(self) -> None:
        for w in self.list_frame.winfo_children():
            w.destroy()
        self.row_buttons.clear()

        if not self.playlist:
            ctk.CTkLabel(
                self.list_frame,
                text="Queue is empty. Click '+ Add Files', '+ Folder', or 'Demo Chimes'.",
                text_color="gray65",
            ).grid(row=0, column=0, pady=24)
            return

        accent = get_accent_color("#1971c2")
        for idx, track in enumerate(self.playlist):
            is_active = idx == self.current_index
            row = ctk.CTkFrame(self.list_frame, corner_radius=8, fg_color=("gray84", "gray22"))
            row.grid(row=idx, column=0, sticky="ew", padx=4, pady=3)
            row.grid_columnconfigure(0, weight=1)

            prefix = "▶ " if is_active else f"{idx + 1}. "
            btn = ctk.CTkButton(
                row,
                text=f"{prefix}{track.stem}  ({track.suffix.lower()})",
                anchor="w",
                fg_color=accent if is_active else "transparent",
                hover_color=("gray75", "gray30"),
                command=lambda i=idx: self.play_index(i),
            )
            btn.grid(row=0, column=0, padx=(6, 4), pady=4, sticky="ew")
            self.row_buttons.append(btn)

            del_btn = ctk.CTkButton(
                row,
                text="✕",
                width=28,
                height=26,
                fg_color="transparent",
                hover_color="#a61e1e",
                command=lambda i=idx: self.remove_index(i),
            )
            del_btn.grid(row=0, column=1, padx=(0, 6), pady=4)

    def remove_index(self, idx: int) -> None:
        if 0 <= idx < len(self.playlist):
            if idx == self.current_index:
                self.stop_track()
                self.current_index = -1
            elif idx < self.current_index:
                self.current_index -= 1
            self.playlist.pop(idx)
            self._save_playlist()
            self._render_playlist()

    def play_index(self, idx: int) -> None:
        if not (0 <= idx < len(self.playlist)):
            return
        track = self.playlist[idx]
        if not track.is_file():
            messagebox.showerror("File Missing", f"Could not find:\n{track}")
            return

        ok, msg = self.backend.play(track)
        if ok:
            self.current_index = idx
            self.track_lbl.configure(text=track.stem)
            self.status_lbl.configure(text=f"{msg}  •  {track.name}", text_color="#51cf66")
            self.play_btn.configure(text="⏸ Pause" if (HAS_PYGAME or os.name == "nt") else "▶ Playing")
            self._render_playlist()
        else:
            self.status_lbl.configure(text=msg, text_color="#ff6b6b")

    def play_or_pause(self) -> None:
        if not self.playlist:
            return
        if not self.backend.is_playing:
            target = self.current_index if self.current_index >= 0 else 0
            self.play_index(target)
            return

        if self.backend.toggle_pause():
            if self.backend.is_paused:
                self.play_btn.configure(text="▶ Resume")
                self.status_lbl.configure(text="Paused", text_color="gray75")
            else:
                self.play_btn.configure(text="⏸ Pause")
                self.status_lbl.configure(text="Playing", text_color="#51cf66")
        else:
            # Restart current track on backends without mid-stream pause (e.g., winsound/afplay)
            self.play_index(self.current_index)

    def stop_track(self) -> None:
        self.backend.stop()
        self.play_btn.configure(text="▶ Play")
        self.status_lbl.configure(text="Stopped", text_color="gray70")

    def next_track(self) -> None:
        if not self.playlist:
            return
        nxt = (self.current_index + 1) % len(self.playlist)
        self.play_index(nxt)

    def prev_track(self) -> None:
        if not self.playlist:
            return
        prv = (self.current_index - 1) % len(self.playlist)
        self.play_index(prv)

    def _poll_playback(self) -> None:
        if not self.winfo_exists():
            return
        if self.backend.check_finished():
            if self.loop_mode and self.current_index >= 0:
                self.play_index(self.current_index)
            elif self.current_index + 1 < len(self.playlist):
                self.play_index(self.current_index + 1)
            else:
                self.stop_track()
        self.after(500, self._poll_playback)

    def _on_close(self) -> None:
        self.backend.stop()
        self.destroy()


if __name__ == "__main__":
    MusicPlayerApp().mainloop()
