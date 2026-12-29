import customtkinter as ctk
from time import perf_counter

from _notify import send_notification
from _theme_sync import init_theme, sync_live_theme
# 1. Apply saved appearance mode & accent color before creating widgets
init_theme()

root = ctk.CTk()
root.title("Stopwatch and Timer")

sync_live_theme(root)

root.after(500, lambda: root.state("zoomed"))

title_font = ctk.CTkFont(family="Segoe UI", size=20, weight="bold")
body_font = ctk.CTkFont(family="Segoe UI", size=14)
large_font = ctk.CTkFont(family="Segoe UI", size=50)

update_id = None


def format_time(seconds, show_hundredths=True):
    total_hundredths = max(0, int(seconds * 100))
    hours, remainder = divmod(total_hundredths, 360000)
    minutes, remainder = divmod(remainder, 6000)
    whole_seconds, fractional = divmod(remainder, 100)
    result = f"{hours:02}:{minutes:02}:{whole_seconds:02}"
    return f"{result}.{fractional:02}" if show_hundredths else result


def cancel_update():
    global update_id
    if update_id is not None:
        root.after_cancel(update_id)
        update_id = None


def schedule_update(callback):
    global update_id
    update_id = root.after(30, callback)


def clear_screen():
    cancel_update()
    for widget in root.winfo_children():
        widget.destroy()


def stopwatch():
    clear_screen()
    elapsed = 0.0
    started_at = None
    running = False
    last_lap = 0.0

    navigation = ctk.CTkFrame(root, fg_color="transparent")
    navigation.pack(fill="x", padx=20, pady=(15, 0))
    ctk.CTkButton(
        navigation, text="Timer", font=body_font, command=countdown_timer
    ).pack(side="right")

    ctk.CTkLabel(root, text="Stopwatch", font=title_font).pack(pady=10)
    time_label = ctk.CTkLabel(root, text=format_time(0), font=large_font)
    time_label.pack(pady=15)

    controls = ctk.CTkFrame(root, fg_color="transparent")
    controls.pack(pady=5)

    lap_frame = ctk.CTkScrollableFrame(root, label_text="Laps", height=220)
    lap_frame.pack(fill="both", expand=True, padx=30, pady=15)

    def update_time():
        global update_id
        update_id = None
        if not running:
            return
        current_elapsed = elapsed + perf_counter() - started_at
        time_label.configure(text=format_time(current_elapsed))
        schedule_update(update_time)

    def toggle():
        nonlocal elapsed, started_at, running
        if running:
            elapsed += perf_counter() - started_at
            running = False
            cancel_update()
            time_label.configure(text=format_time(elapsed))
            start_button.configure(text="Start")
            lap_button.configure(state="disabled")
        else:
            running = True
            started_at = perf_counter()
            start_button.configure(text="Stop")
            lap_button.configure(state="normal")
            update_time()

    def reset():
        nonlocal elapsed, started_at, running, last_lap
        running = False
        elapsed = 0.0
        started_at = None
        last_lap = 0.0
        cancel_update()
        time_label.configure(text=format_time(0))
        start_button.configure(text="Start")
        lap_button.configure(state="disabled")
        for widget in lap_frame.winfo_children():
            widget.destroy()

    def record_lap():
        nonlocal last_lap
        current_elapsed = elapsed + perf_counter() - started_at
        lap_number = len(lap_frame.winfo_children()) + 1
        split = current_elapsed - last_lap
        ctk.CTkLabel(
            lap_frame,
            text=f"Lap {lap_number}:  {format_time(current_elapsed)}"
            f"    Split: {format_time(split)}",
            font=body_font,
        ).pack(anchor="w", padx=10, pady=4)
        last_lap = current_elapsed

    start_button = ctk.CTkButton(
        controls, text="Start", font=body_font, command=toggle
    )
    start_button.pack(side="left", padx=5)
    lap_button = ctk.CTkButton(
        controls, text="Lap", font=body_font, command=record_lap, state="disabled"
    )
    lap_button.pack(side="left", padx=5)
    ctk.CTkButton(controls, text="Reset", font=body_font, command=reset).pack(
        side="left", padx=5
    )


def countdown_timer():
    clear_screen()
    remaining = None
    started_at = None
    running = False

    navigation = ctk.CTkFrame(root, fg_color="transparent")
    navigation.pack(fill="x", padx=20, pady=(15, 0))
    ctk.CTkButton(
        navigation, text="Stopwatch", font=body_font, command=stopwatch
    ).pack(side="left")

    ctk.CTkLabel(root, text="Timer", font=title_font).pack(pady=10)

    input_row = ctk.CTkFrame(root, fg_color="transparent")
    input_row.pack(pady=10)
    duration_entries = []
    for field_name, default in (("Hours", "0"), ("Minutes", "1"), ("Seconds", "0")):
        field = ctk.CTkFrame(input_row, fg_color="transparent")
        field.pack(side="left", padx=8)
        ctk.CTkLabel(field, text=field_name, font=body_font).pack()
        entry = ctk.CTkEntry(field, width=90, justify="center", font=body_font)
        entry.insert(0, default)
        entry.pack(pady=5)
        duration_entries.append(entry)

    time_label = ctk.CTkLabel(root, text="00:01:00", font=large_font)
    time_label.pack(pady=20)
    status_label = ctk.CTkLabel(
        root, text="Set a duration and press Start.", font=body_font
    )
    status_label.pack(pady=5)

    controls = ctk.CTkFrame(root, fg_color="transparent")
    controls.pack(pady=10)

    def read_duration():
        values = []
        for entry, name in zip(duration_entries, ("Hours", "Minutes", "Seconds")):
            value = entry.get().strip()
            if not value.isdecimal():
                raise ValueError(f"{name} must be a whole number.")
            values.append(int(value))
        hours, minutes, seconds = values
        if minutes > 59 or seconds > 59:
            raise ValueError("Minutes and seconds must be between 0 and 59.")
        total = hours * 3600 + minutes * 60 + seconds
        if total <= 0:
            raise ValueError("Enter a duration greater than zero.")
        return total

    def update_preview(event=None):
        if running:
            return
        try:
            time_label.configure(
                text=format_time(read_duration(), show_hundredths=False)
            )
            status_label.configure(text="Set a duration and press Start.")
        except ValueError as error:
            status_label.configure(text=str(error))

    for entry in duration_entries:
        entry.bind("<KeyRelease>", update_preview)

    def set_inputs_enabled(enabled):
        state = "normal" if enabled else "disabled"
        for entry in duration_entries:
            entry.configure(state=state)

    def update_timer():
        global update_id
        nonlocal remaining, running
        update_id = None
        if not running:
            return
        remaining = max(0.0, remaining - (perf_counter() - started_at))
        started_at_local = perf_counter()
        time_label.configure(text=format_time(remaining, show_hundredths=False))
        if remaining <= 0:
            running = False
            remaining = None
            start_button.configure(text="Start")
            set_inputs_enabled(True)
            status_label.configure(text="Time's up!")
            send_notification("Timer", "Time is up!")
            return
        start_next_tick(started_at_local)

    def start_next_tick(tick_started_at):
        nonlocal started_at
        started_at = tick_started_at
        schedule_update(update_timer)

    def toggle():
        nonlocal remaining, started_at, running
        if running:
            remaining = max(0.0, remaining - (perf_counter() - started_at))
            running = False
            cancel_update()
            time_label.configure(text=format_time(remaining, show_hundredths=False))
            start_button.configure(text="Start")
            set_inputs_enabled(True)
            status_label.configure(text="Paused.")
            return

        if remaining is None:
            try:
                remaining = read_duration()
            except ValueError as error:
                status_label.configure(text=str(error))
                return
        running = True
        started_at = perf_counter()
        start_button.configure(text="Pause")
        set_inputs_enabled(False)
        status_label.configure(text="Timer running.")
        update_timer()

    def reset():
        nonlocal remaining, started_at, running
        running = False
        remaining = None
        started_at = None
        cancel_update()
        set_inputs_enabled(True)
        start_button.configure(text="Start")
        try:
            display_duration = read_duration()
        except ValueError:
            display_duration = 0
        time_label.configure(
            text=format_time(display_duration, show_hundredths=False)
        )
        status_label.configure(text="Set a duration and press Start.")

    start_button = ctk.CTkButton(
        controls, text="Start", font=body_font, command=toggle
    )
    start_button.pack(side="left", padx=5)
    ctk.CTkButton(controls, text="Reset", font=body_font, command=reset).pack(
        side="left", padx=5
    )


stopwatch()
root.mainloop()
