import os
import platform
from pathlib import Path
from tkinter import messagebox
import customtkinter as ctk
import psutil

from _theme_sync import init_theme, sync_live_theme

init_theme()


class SystemMonitorApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("PyOS System Monitor")
        self.geometry("680x500")
        self.minsize(600, 440)

        # Prime psutil cpu_percent so the first UI tick returns an accurate reading
        psutil.cpu_percent(interval=None)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # Header
        header = ctk.CTkFrame(self, corner_radius=12)
        header.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))
        header.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(header, text="System Resource Monitor", font=("Segoe UI", 18, "bold")).grid(
            row=0, column=0, padx=16, pady=12, sticky="w"
        )
        sys_info = f"{platform.system()} {platform.release()}  •  {psutil.cpu_count(logical=True)} Logical Cores"
        ctk.CTkLabel(header, text=sys_info, text_color="gray70").grid(row=0, column=1, padx=16, sticky="e")

        # Gauges Card (CPU, RAM, Disk)
        gauges = ctk.CTkFrame(self, corner_radius=12)
        gauges.grid(row=1, column=0, sticky="ew", padx=16, pady=8)
        for col in range(3):
            gauges.grid_columnconfigure(col, weight=1)

        self.cpu_val, self.cpu_bar = self._create_meter(gauges, 0, "CPU Usage")
        self.ram_val, self.ram_bar = self._create_meter(gauges, 1, "Memory (RAM)")
        self.disk_val, self.disk_bar = self._create_meter(gauges, 2, "Storage (Disk)")

        # Active Python / PyOS Processes List
        proc_header = ctk.CTkFrame(self, fg_color="transparent")
        proc_header.grid(row=2, column=0, sticky="nsew", padx=16, pady=(8, 16))
        proc_header.grid_columnconfigure(0, weight=1)
        proc_header.grid_rowconfigure(1, weight=1)

        top_row = ctk.CTkFrame(proc_header, fg_color="transparent")
        top_row.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        top_row.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(top_row, text="Active Python & PyOS Tasks", font=("Segoe UI", 15, "bold")).grid(
            row=0, column=0, sticky="w"
        )
        ctk.CTkButton(top_row, text="Refresh Tasks", width=110, height=28, command=self.refresh_tasks).grid(
            row=0, column=1, sticky="e"
        )

        self.task_scroll = ctk.CTkScrollableFrame(proc_header)
        self.task_scroll.grid(row=1, column=0, sticky="nsew")
        self.task_scroll.grid_columnconfigure(0, weight=1)

        sync_live_theme(self)
        self._update_metrics()
        self.refresh_tasks()

    def _create_meter(self, parent, col: int, title: str):
        box = ctk.CTkFrame(parent, fg_color=("gray88", "gray20"), corner_radius=10)
        box.grid(row=0, column=col, padx=10, pady=12, sticky="nsew")
        box.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(box, text=title, font=("Segoe UI", 13, "bold")).grid(
            row=0, column=0, padx=12, pady=(10, 2), sticky="w"
        )
        val_lbl = ctk.CTkLabel(box, text="0%", font=("Segoe UI", 12), text_color="gray70")
        val_lbl.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="w")

        bar = ctk.CTkProgressBar(box)
        bar.set(0)
        bar.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="ew")
        return val_lbl, bar

    def _update_metrics(self) -> None:
        if not self.winfo_exists():
            return

        cpu = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage(Path.home().anchor or "/")

        self.cpu_val.configure(text=f"{cpu:.1f}%")
        self.cpu_bar.set(min(cpu / 100.0, 1.0))

        used_gb = mem.used / (1024**3)
        total_gb = mem.total / (1024**3)
        self.ram_val.configure(text=f"{mem.percent:.1f}% ({used_gb:.1f} / {total_gb:.1f} GB)")
        self.ram_bar.set(min(mem.percent / 100.0, 1.0))

        d_used = disk.used / (1024**3)
        d_total = disk.total / (1024**3)
        self.disk_val.configure(text=f"{disk.percent:.1f}% ({d_used:.0f} / {d_total:.0f} GB)")
        self.disk_bar.set(min(disk.percent / 100.0, 1.0))

        self.after(1000, self._update_metrics)

    def refresh_tasks(self) -> None:
        for w in self.task_scroll.winfo_children():
            w.destroy()

        my_pid = os.getpid()
        found = []

        for proc in psutil.process_iter(["pid", "name", "cmdline", "memory_info"]):
            try:
                name = (proc.info["name"] or "").lower()
                if "python" in name or "pyos" in name:
                    cmd = proc.info.get("cmdline") or []
                    script_label = next(
                        (Path(arg).name for arg in cmd[1:] if arg.endswith(".py")),
                        proc.info["name"],
                    )
                    ram_mb = (proc.info["memory_info"].rss / (1024**2)) if proc.info["memory_info"] else 0
                    found.append((proc.info["pid"], script_label, ram_mb))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        if not found:
            ctk.CTkLabel(self.task_scroll, text="No active Python tasks detected.").grid(row=0, column=0, pady=20)
            return

        for idx, (pid, label, ram_mb) in enumerate(found):
            row = ctk.CTkFrame(self.task_scroll, corner_radius=8)
            row.grid(row=idx, column=0, sticky="ew", padx=4, pady=4)
            row.grid_columnconfigure(0, weight=1)

            tag = " (This Window)" if pid == my_pid else ""
            ctk.CTkLabel(row, text=f"{label}{tag}", font=("Segoe UI", 13, "bold")).grid(
                row=0, column=0, padx=12, pady=8, sticky="w"
            )
            ctk.CTkLabel(row, text=f"PID: {pid}  •  {ram_mb:.1f} MB", text_color="gray70").grid(
                row=0, column=1, padx=12
            )

            btn_state = "disabled" if pid == my_pid else "normal"
            ctk.CTkButton(
                row,
                text="End Task",
                width=85,
                height=26,
                fg_color="#c92a2a",
                hover_color="#a61e1e",
                state=btn_state,
                command=lambda p=pid, n=label: self.end_task(p, n),
            ).grid(row=0, column=2, padx=(0, 10), pady=6)

    def end_task(self, pid: int, name: str) -> None:
        if not messagebox.askyesno("End Task", f"Force close '{name}' (PID {pid})?"):
            return
        try:
            psutil.Process(pid).terminate()
            self.after(300, self.refresh_tasks)
        except (psutil.NoSuchProcess, psutil.AccessDenied) as err:
            messagebox.showerror("Error", f"Could not end process:\n{err}")

if __name__ == "__main__":
    app = SystemMonitorApp()
    app.mainloop()
