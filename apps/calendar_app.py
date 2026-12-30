import calendar
from datetime import date, datetime
import json
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk

from _notify import send_notification
from _theme_sync import get_accent_color, init_theme, sync_live_theme

init_theme()

EVENTS_DB = Path(__file__).resolve().parent.parent / "calendar_events.json"


class PyCalendarApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("PyOS Calendar")
        self.geometry("920x580")
        self.minsize(720, 480)
        sync_live_theme(self)

        today = date.today()
        self.view_year = today.year
        self.view_month = today.month
        self.selected_day = today
        self.events = self._load_events()

        self.grid_columnconfigure(0, weight=3)
        self.grid_columnconfigure(1, weight=2)
        self.grid_rowconfigure(0, weight=1)

        self._build_month_pane()
        self._build_agenda_pane()
        self._draw_month_grid()
        self._draw_day_agenda()

    def _load_events(self) -> dict:
        if EVENTS_DB.exists():
            try:
                raw = json.loads(EVENTS_DB.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    return raw
            except (OSError, json.JSONDecodeError):
                pass
        return {}

    def _save_events(self) -> None:
        EVENTS_DB.write_text(json.dumps(self.events, indent=2), encoding="utf-8")

    def _build_month_pane(self) -> None:
        left = ctk.CTkFrame(self, corner_radius=12)
        left.grid(row=0, column=0, sticky="nsew", padx=(14, 7), pady=14)
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(2, weight=1)

        nav = ctk.CTkFrame(left, fg_color="transparent")
        nav.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        nav.grid_columnconfigure(1, weight=1)

        ctk.CTkButton(nav, text="<", width=36, command=lambda: self._shift_month(-1)).grid(row=0, column=0)
        self.month_banner = ctk.CTkLabel(nav, text="", font=("Segoe UI", 18, "bold"))
        self.month_banner.grid(row=0, column=1)
        ctk.CTkButton(nav, text="Today", width=64, command=self._jump_today).grid(row=0, column=2, padx=6)
        ctk.CTkButton(nav, text=">", width=36, command=lambda: self._shift_month(1)).grid(row=0, column=3)

        hdr = ctk.CTkFrame(left, fg_color="transparent")
        hdr.grid(row=1, column=0, sticky="ew", padx=12)
        for col, name in enumerate(["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]):
            hdr.grid_columnconfigure(col, weight=1)
            ctk.CTkLabel(hdr, text=name, text_color="gray65", font=("Segoe UI", 12, "bold")).grid(
                row=0, column=col, pady=4
            )

        self.days_grid = ctk.CTkFrame(left, fg_color="transparent")
        self.days_grid.grid(row=2, column=0, sticky="nsew", padx=12, pady=(4, 12))
        for col in range(7):
            self.days_grid.grid_columnconfigure(col, weight=1)
        for row in range(6):
            self.days_grid.grid_rowconfigure(row, weight=1)

    def _build_agenda_pane(self) -> None:
        right = ctk.CTkFrame(self, corner_radius=12)
        right.grid(row=0, column=1, sticky="nsew", padx=(7, 14), pady=14)
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)

        self.agenda_title = ctk.CTkLabel(right, text="", font=("Segoe UI", 16, "bold"), anchor="w")
        self.agenda_title.grid(row=0, column=0, sticky="ew", padx=14, pady=(14, 8))

        self.agenda_scroll = ctk.CTkScrollableFrame(right)
        self.agenda_scroll.grid(row=1, column=0, sticky="nsew", padx=14, pady=6)

        form = ctk.CTkFrame(right, fg_color="transparent")
        form.grid(row=2, column=0, sticky="ew", padx=14, pady=(6, 14))
        form.grid_columnconfigure(1, weight=1)

        self.time_box = ctk.CTkEntry(form, placeholder_text="09:00", width=70)
        self.time_box.grid(row=0, column=0, padx=(0, 6))

        self.note_box = ctk.CTkEntry(form, placeholder_text="Event title...")
        self.note_box.grid(row=0, column=1, sticky="ew", padx=(0, 6))
        self.note_box.bind("<Return>", lambda _: self._create_event())

        ctk.CTkButton(form, text="Add", width=64, command=self._create_event).grid(row=0, column=2)

    def _shift_month(self, delta: int) -> None:
        m = self.view_month + delta
        y = self.view_year
        if m < 1:
            m, y = 12, y - 1
        elif m > 12:
            m, y = 1, y + 1
        self.view_month, self.view_year = m, y
        self._draw_month_grid()

    def _jump_today(self) -> None:
        t = date.today()
        self.view_year, self.view_month, self.selected_day = t.year, t.month, t
        self._draw_month_grid()
        self._draw_day_agenda()

    def _draw_month_grid(self) -> None:
        for child in self.days_grid.winfo_children():
            child.destroy()

        self.month_banner.configure(text=f"{calendar.month_name[self.view_month]} {self.view_year}")
        cal = calendar.Calendar(firstweekday=6)
        weeks = cal.monthdatescalendar(self.view_year, self.view_month)
        accent = get_accent_color()
        today = date.today()

        for r, week in enumerate(weeks[:6]):
            for c, d in enumerate(week):
                iso = d.isoformat()
                has_items = bool(self.events.get(iso))
                label = f"{d.day}\n•" if has_items else str(d.day)

                if d == self.selected_day:
                    fg = accent
                elif d == today:
                    fg = ("gray75", "gray32")
                else:
                    fg = ("gray88", "gray20")

                txt_col = ("gray55", "gray48") if d.month != self.view_month else ("gray10", "gray95")
                btn = ctk.CTkButton(
                    self.days_grid,
                    text=label,
                    fg_color=fg,
                    text_color=txt_col,
                    corner_radius=8,
                    command=lambda target=d: self._select_day(target),
                )
                btn.grid(row=r, column=c, sticky="nsew", padx=3, pady=3)

    def _select_day(self, chosen: date) -> None:
        self.selected_day = chosen
        self.view_year, self.view_month = chosen.year, chosen.month
        self._draw_month_grid()
        self._draw_day_agenda()

    def _draw_day_agenda(self) -> None:
        for child in self.agenda_scroll.winfo_children():
            child.destroy()

        iso = self.selected_day.isoformat()
        self.agenda_title.configure(text=self.selected_day.strftime("%A, %b %d, %Y"))
        items = self.events.get(iso, [])

        if not items:
            ctk.CTkLabel(self.agenda_scroll, text="No events scheduled.", text_color="gray60").pack(pady=24)
            return

        for idx, item in enumerate(items):
            row = ctk.CTkFrame(self.agenda_scroll, corner_radius=8)
            row.pack(fill="x", pady=4)
            text = f"{item.get('time', '--:--')}  •  {item.get('title', '')}"
            ctk.CTkLabel(row, text=text, anchor="w").pack(side="left", fill="x", expand=True, padx=10, pady=6)
            ctk.CTkButton(
                row,
                text="✕",
                width=28,
                height=26,
                fg_color="transparent",
                hover_color="#c92a2a",
                command=lambda i=idx: self._delete_event(i),
            ).pack(side="right", padx=6)

    def _create_event(self) -> None:
        title = self.note_box.get().strip()
        if not title:
            return
        when = self.time_box.get().strip() or datetime.now().strftime("%H:%M")
        iso = self.selected_day.isoformat()
        self.events.setdefault(iso, []).append({"time": when, "title": title})
        self.events[iso].sort(key=lambda e: e.get("time", ""))
        self._save_events()

        self.note_box.delete(0, "end")
        self._draw_month_grid()
        self._draw_day_agenda()
        send_notification("Calendar Event Added", f"{iso} at {when}: {title}")

    def _delete_event(self, index: int) -> None:
        iso = self.selected_day.isoformat()
        items = self.events.get(iso, [])
        if 0 <= index < len(items):
            items.pop(index)
            if not items:
                self.events.pop(iso, None)
            self._save_events()
            self._draw_month_grid()
            self._draw_day_agenda()


if __name__ == "__main__":
    app = PyCalendarApp()
    app.mainloop()
