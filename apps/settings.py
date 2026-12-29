import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
from tkinter import messagebox
import customtkinter as ctk
from _notify import send_notification

# Locate PyOS root directory (one level above apps/)
PYOS_DIR = Path(__file__).resolve().parent.parent
SETTINGS_FILE = PYOS_DIR / "settings.json"
USERS_FILE = PYOS_DIR / "users.json"

DEFAULT_SETTINGS = {
    "appearance_mode": "dark",
    "color_theme": "blue",
    "idle_timeout_minutes": 3,
    "notification_sound": True,
}

def load_settings() -> dict:
    if SETTINGS_FILE.exists():
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            return {**DEFAULT_SETTINGS, **data}
        except (json.JSONDecodeError, OSError):
            pass
    return DEFAULT_SETTINGS.copy()

cfg = load_settings()
ctk.set_appearance_mode(cfg["appearance_mode"])
ctk.set_default_color_theme(cfg["color_theme"])

class SettingsApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("PyOS Control Panel")
        self.geometry("620x480")
        self.minsize(560, 440)

        self.settings = load_settings()
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Left Navigation Sidebar
        sidebar = ctk.CTkFrame(self, width=165, corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_rowconfigure(4, weight=1)

        ctk.CTkLabel(sidebar, text="Settings", font=("Segoe UI", 20, "bold")).grid(
            row=0, column=0, padx=20, pady=(20, 16), sticky="w"
        )

        self.nav_buttons = {}
        for idx, (key, label) in enumerate(
            [("personalization", "Appearance"), ("security", "Security & Lock"), ("accounts", "User Accounts")],
            start=1,
        ):
            btn = ctk.CTkButton(
                sidebar,
                text=label,
                anchor="w",
                fg_color="transparent",
                text_color=("gray10", "gray90"),
                hover_color=("gray80", "gray25"),
                command=lambda k=key: self.show_tab(k),
            )
            btn.grid(row=idx, column=0, padx=12, pady=4, sticky="ew")
            self.nav_buttons[key] = btn

        # Right Content Area
        self.content = ctk.CTkFrame(self, fg_color="transparent")
        self.content.grid(row=0, column=1, sticky="nsew", padx=20, pady=20)
        self.content.grid_columnconfigure(0, weight=1)

        self.show_tab("personalization")

    def _clear_content(self) -> None:
        for w in self.content.winfo_children():
            w.destroy()

    def show_tab(self, tab_name: str) -> None:
        for key, btn in self.nav_buttons.items():
            btn.configure(fg_color=("gray75", "gray28") if key == tab_name else "transparent")
        self._clear_content()

        if tab_name == "personalization":
            self._build_appearance_tab()
        elif tab_name == "security":
            self._build_security_tab()
        elif tab_name == "accounts":
            self._build_accounts_tab()

    # --- Tab 1: Appearance ---
    def _build_appearance_tab(self) -> None:
        ctk.CTkLabel(self.content, text="Appearance & Theme", font=("Segoe UI", 18, "bold")).grid(
            row=0, column=0, sticky="w", pady=(0, 14)
        )

        card = ctk.CTkFrame(self.content, corner_radius=12)
        card.grid(row=1, column=0, sticky="ew", pady=6)
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(card, text="System Mode", font=("Segoe UI", 14, "bold")).grid(
            row=0, column=0, padx=16, pady=(14, 4), sticky="w"
        )
        mode_seg = ctk.CTkSegmentedButton(
            card,
            values=["Dark", "Light", "System"],
            command=self._preview_mode,
        )
        mode_seg.set(self.settings["appearance_mode"].capitalize())
        mode_seg.grid(row=1, column=0, padx=16, pady=(0, 14), sticky="ew")

        ctk.CTkLabel(card, text="Accent Color (applies on next PyOS launch)", font=("Segoe UI", 14, "bold")).grid(
            row=2, column=0, padx=16, pady=(4, 4), sticky="w"
        )
        self.theme_menu = ctk.CTkOptionMenu(card, values=["blue", "dark-blue", "green"])
        self.theme_menu.set(self.settings["color_theme"])
        self.theme_menu.grid(row=3, column=0, padx=16, pady=(0, 16), sticky="w")

        ctk.CTkLabel(card, text="System Sounds", font=("Segoe UI", 14, "bold")).grid(
            row=4, column=0, padx=16, pady=(4, 4), sticky="w"
        )

        sound_row = ctk.CTkFrame(card, fg_color="transparent")
        sound_row.grid(row=5, column=0, padx=16, pady=(0, 16), sticky="ew")
        sound_row.grid_columnconfigure(0, weight=1)

        self.sound_switch = ctk.CTkSwitch(
            sound_row,
            text="Play chime on notification alerts",
        )
        if self.settings.get("notification_sound", True):
            self.sound_switch.select()
        else:
            self.sound_switch.deselect()
        self.sound_switch.grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            sound_row,
            text="Test Notification",
            width=130,
            height=28,
            fg_color="gray35",
            hover_color="gray25",
            command=self._test_notification,
        ).grid(row=0, column=1, sticky="e")



        ctk.CTkButton(self.content, text="Save Appearance Settings", command=self._save_appearance).grid(
            row=2, column=0, pady=16, sticky="e"
        )

    def _preview_mode(self, choice: str) -> None:
        ctk.set_appearance_mode(choice.lower())
        self.settings["appearance_mode"] = choice.lower()

    def _save_appearance(self) -> None:
     self.settings["color_theme"] = self.theme_menu.get()
     self.settings["notification_sound"] = bool(self.sound_switch.get())
     SETTINGS_FILE.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")
     messagebox.showinfo("Saved", "Appearance & sound settings saved!")


    # --- Tab 2: Security & Lock ---
    def _build_security_tab(self) -> None:
        ctk.CTkLabel(self.content, text="Session & Lock Timing", font=("Segoe UI", 18, "bold")).grid(
            row=0, column=0, sticky="w", pady=(0, 14)
        )

        card = ctk.CTkFrame(self.content, corner_radius=12)
        card.grid(row=1, column=0, sticky="ew", pady=6)
        card.grid_columnconfigure(0, weight=1)

        mins = int(self.settings.get("idle_timeout_minutes", 3))
        self.timeout_lbl = ctk.CTkLabel(
            card, text=f"Auto-lock after inactivity: {mins} minute(s)", font=("Segoe UI", 14, "bold")
        )
        self.timeout_lbl.grid(row=0, column=0, padx=16, pady=(16, 6), sticky="w")

        self.timeout_slider = ctk.CTkSlider(
            card,
            from_=1,
            to=30,
            number_of_steps=29,
            command=lambda v: self.timeout_lbl.configure(text=f"Auto-lock after inactivity: {int(v)} minute(s)"),
        )
        self.timeout_slider.set(mins)
        self.timeout_slider.grid(row=1, column=0, padx=16, pady=(0, 16), sticky="ew")

        ctk.CTkButton(self.content, text="Save Security Settings", command=self._save_security).grid(
            row=2, column=0, pady=16, sticky="e"
        )

    def _save_security(self) -> None:
        self.settings["idle_timeout_minutes"] = int(self.timeout_slider.get())
        SETTINGS_FILE.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")
        send_notification(
            "Security Settings Saved",
            "Restart PyOS to apply the updated auto-lock timer.",
        )

    # --- Tab 3: User Accounts ---
    def _build_accounts_tab(self) -> None:
        ctk.CTkLabel(self.content, text="Change Account Password", font=("Segoe UI", 18, "bold")).grid(
            row=0, column=0, sticky="w", pady=(0, 14)
        )

        users = self._load_users()
        if not users:
            ctk.CTkLabel(self.content, text="No users found in users.json.").grid(row=1, column=0, sticky="w")
            return

        card = ctk.CTkFrame(self.content, corner_radius=12)
        card.grid(row=1, column=0, sticky="ew", pady=6)
        card.grid_columnconfigure(0, weight=1)

        self.user_menu = ctk.CTkOptionMenu(card, values=list(users.keys()))
        self.user_menu.grid(row=0, column=0, padx=16, pady=(16, 8), sticky="ew")

        self.old_pw = ctk.CTkEntry(card, placeholder_text="Current Password", show="•")
        self.old_pw.grid(row=1, column=0, padx=16, pady=6, sticky="ew")

        self.new_pw = ctk.CTkEntry(card, placeholder_text="New Password (6+ chars)", show="•")
        self.new_pw.grid(row=2, column=0, padx=16, pady=(6, 16), sticky="ew")

        ctk.CTkButton(self.content, text="Update Password", command=self._change_password).grid(
            row=2, column=0, pady=16, sticky="e"
        )

    def _load_users(self) -> dict:
        if not USERS_FILE.exists():
            return {}
        try:
            return json.loads(USERS_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}

    def _change_password(self) -> None:
        users = self._load_users()
        uname = self.user_menu.get()
        rec = users.get(uname)
        if not rec:
            return

        old_salt = base64.b64decode(rec["salt"])
        old_expected = base64.b64decode(rec["hash"])
        old_check = hashlib.pbkdf2_hmac("sha256", self.old_pw.get().encode("utf-8"), old_salt, int(rec["iters"]))

        if not hmac.compare_digest(old_check, old_expected):
            messagebox.showerror("Authentication Failed", "Current password is incorrect.")
            return

        new_raw = self.new_pw.get()
        if len(new_raw) < 6:
            messagebox.showerror("Invalid Password", "New password must be at least 6 characters.")
            return

        new_salt = os.urandom(16)
        iters = 600_000
        new_digest = hashlib.pbkdf2_hmac("sha256", new_raw.encode("utf-8"), new_salt, iters)
        users[uname] = {
            "iters": iters,
            "salt": base64.b64encode(new_salt).decode("ascii"),
            "hash": base64.b64encode(new_digest).decode("ascii"),
        }
        USERS_FILE.write_text(json.dumps(users, indent=2), encoding="utf-8")
        self.old_pw.delete(0, "end")
        self.new_pw.delete(0, "end")
        send_notification("Password Updated", f"The password for '{uname}' was updated.")
    def _test_notification(self) -> None:
        sound_on = bool(self.sound_switch.get())
        self.settings["notification_sound"] = sound_on
        SETTINGS_FILE.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")

        status = "with chime enabled" if sound_on else "muted"
        send_notification("Control Panel Test", f"Notification preview ({status}).")

if __name__ == "__main__":
    app = SettingsApp()
    app.mainloop()
