import importlib
import sys
import webbrowser
from urllib.parse import quote_plus, urlsplit

import customtkinter as ctk
from tkinter import messagebox

from _theme_sync import init_theme, sync_live_theme

# 1. Apply saved appearance mode & accent color before creating widgets
init_theme()


HOME_URL = "https://www.google.com/"
EMBEDDED_ENGINE = "Embedded"

SEARCH_ENGINES = {
    "Google": "https://www.google.com/search?q={query}",
    "DuckDuckGo": "https://duckduckgo.com/?q={query}",
    "Wikipedia": "https://en.wikipedia.org/w/index.php?search={query}",
}


class Pynternet(ctk.CTk):
    def __init__(self, initial_url=HOME_URL):
        super().__init__()
        self.title("Pynternet")
        sync_live_theme(self)
        self.geometry("900x600")
        self.minsize(600, 400)
        self.recent_urls = []
        self.embedded_browser = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_navbar()
        self._build_content()
        self.bind_all("<Button-1>", lambda event: event.widget.focus_force(), add="+")
        self._on_engine_change(self.engine_menu.get())
        if self.embedded_browser is not None:
            self.open_url(initial_url)

    def _build_navbar(self):
        navbar = ctk.CTkFrame(self, corner_radius=0)
        navbar.grid(row=0, column=0, sticky="ew")
        navbar.grid_columnconfigure(1, weight=1)

        ctk.CTkButton(
            navbar,
            text="Home",
            width=70,
            command=lambda: self.open_url(HOME_URL),
        ).grid(row=0, column=0, padx=(10, 8), pady=10)

        self.url_entry = ctk.CTkEntry(
            navbar,
            placeholder_text="Enter a website or search...",
            height=36,
        )
        self.url_entry.grid(row=0, column=1, sticky="ew", padx=8, pady=10)
        self.url_entry.bind("<Return>", lambda event: self.navigate())

        self.engine_menu = ctk.CTkOptionMenu(
            navbar,
            values=[EMBEDDED_ENGINE, *SEARCH_ENGINES],
            width=130,
            height=36,
            command=self._on_engine_change,
        )
        self.engine_menu.grid(row=0, column=2, padx=8, pady=10)
        self.engine_menu.set(EMBEDDED_ENGINE)

        ctk.CTkButton(
            navbar,
            text="Open",
            width=70,
            command=self.navigate,
        ).grid(row=0, column=3, padx=(0, 10), pady=10)

    def _build_content(self):
        content = ctk.CTkFrame(self)
        content.grid(row=1, column=0, sticky="nsew", padx=12, pady=12)
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(0, weight=1)

        self.landing_frame = ctk.CTkFrame(content, fg_color="transparent")
        self.landing_frame.grid(row=0, column=0, sticky="nsew")
        self.landing_frame.grid_columnconfigure(0, weight=1)
        self.landing_frame.grid_rowconfigure(2, weight=1)
        ctk.CTkLabel(
            self.landing_frame,
            text="Pynternet",
            font=ctk.CTkFont(family="Segoe UI", size=24, weight="bold"),
        ).grid(row=0, column=0, padx=16, pady=(20, 8))

        self.status_label = ctk.CTkLabel(
            self.landing_frame,
            text="Choose a search engine to open websites externally, or select Embedded.",
            wraplength=700,
        )
        self.status_label.grid(row=1, column=0, padx=16, pady=(0, 16))

        self.recent_frame = ctk.CTkScrollableFrame(
            self.landing_frame,
            label_text="Recently opened",
        )
        self.recent_frame.grid(row=2, column=0, sticky="nsew", padx=16, pady=(0, 16))

        self.embedded_frame = ctk.CTkFrame(content)

    def _on_engine_change(self, engine):
        if engine == EMBEDDED_ENGINE:
            self.landing_frame.grid_remove()
            self.embedded_frame.grid(row=0, column=0, sticky="nsew")
            self._ensure_embedded_browser()
        else:
            self.embedded_frame.grid_remove()
            self.landing_frame.grid()

    def _ensure_embedded_browser(self):
        if self.embedded_browser is not None:
            return

        try:
            webview_module = importlib.import_module("tkwebview")
        except (ImportError, OSError) as error:
            self._show_embedded_error(error)
            return

        try:
            self.embedded_browser = webview_module.TkWebview(master=self.embedded_frame)
        except (OSError, webview_module.core.webview_exception) as error:
            self._show_embedded_error(error)
            return

        self.embedded_browser.grid(row=0, column=0, sticky="nsew")
        self.embedded_frame.grid_columnconfigure(0, weight=1)
        self.embedded_frame.grid_rowconfigure(0, weight=1)

    def _show_embedded_error(self, error):
        self.embedded_frame.grid_remove()
        self.landing_frame.grid()
        self.status_label.configure(
            text="Embedded browser unavailable. Install tkwebview and the Microsoft Edge WebView2 Runtime."
        )
        messagebox.showerror(
            "Embedded Browser Unavailable",
            "Could not initialize the embedded browser:\n"
            f"{error}\n\n"
            "Install tkwebview and the Microsoft Edge WebView2 Runtime, then restart PyOS.",
        )

    def _format_url(self, raw_input):
        text = raw_input.strip()
        if not text:
            return ""

        parsed = urlsplit(text)
        if parsed.scheme.lower() in ("http", "https") and parsed.netloc:
            return text

        if not any(character.isspace() for character in text) and (
            "." in text or text.startswith("localhost")
        ):
            return f"https://{text}"

        engine = self.engine_menu.get()
        if engine == EMBEDDED_ENGINE:
            engine = "Google"
        return SEARCH_ENGINES[engine].format(query=quote_plus(text))

    def navigate(self, _event=None):
        url = self._format_url(self.url_entry.get())
        if url:
            self.open_url(url)

    def open_url(self, url):
        if self.engine_menu.get() == EMBEDDED_ENGINE:
            self._ensure_embedded_browser()
            if self.embedded_browser is None:
                return

            self.embedded_browser.navigate(url)
            self.url_entry.delete(0, "end")
            self.url_entry.insert(0, url)
            self._add_recent_url(url)
            return

        try:
            opened = webbrowser.open_new_tab(url)
        except (OSError, webbrowser.Error) as error:
            messagebox.showerror("Browser Error", f"Could not open {url}:\n{error}")
            return

        if not opened:
            messagebox.showerror(
                "Browser Error",
                "Could not open a browser. Check that a default browser is configured.",
            )
            return

        self.url_entry.delete(0, "end")
        self.url_entry.insert(0, url)
        self.status_label.configure(text=f"Opened in your default browser:\n{url}")
        self._add_recent_url(url)

    def _add_recent_url(self, url):
        if url in self.recent_urls:
            self.recent_urls.remove(url)
        self.recent_urls.insert(0, url)
        del self.recent_urls[10:]

        for widget in self.recent_frame.winfo_children():
            widget.destroy()
        for recent_url in self.recent_urls:
            ctk.CTkButton(
                self.recent_frame,
                text=recent_url,
                anchor="w",
                command=lambda address=recent_url: self.open_url(address),
            ).pack(fill="x", padx=8, pady=4)


if __name__ == "__main__":
    initial_url = sys.argv[1] if len(sys.argv) > 1 else HOME_URL
    app = Pynternet(initial_url=initial_url)
    app.mainloop()
