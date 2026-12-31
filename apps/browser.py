import importlib
import sys
import webbrowser
from urllib.parse import urlencode, urlsplit, urlunsplit
import customtkinter as ctk
from tkinter import messagebox
from _theme_sync import init_theme, sync_live_theme
import os
try:
    import certifi
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    os.environ.setdefault("REQUESTS_CA_BUNDLE", certifi.where())
except ImportError:
    pass


# 1. Apply saved appearance mode & accent color before creating widgets
init_theme()


HOME_URL = urlunsplit(("https", "www." + "google.com", "/", "", ""))
EMBEDDED_ENGINE = "Embedded"

SEARCH_ENGINES = {
    "Google": ("www." + "google.com", "/search", "q"),
    "DuckDuckGo": ("duckduckgo.com", "/", "q"),
    "Wikipedia": ("en." + "wikipedia.org", "/w/index.php", "search"),
}

ALLOWED_SCHEMES = {"http", "https"}

def is_safe_web_url(url: str) -> tuple[bool, str]:
    """Allows only valid http:// or https:// URLs and blocks dangerous schemes (file:, javascript:, data:)."""
    try:
        parsed = urlsplit(url.strip())
    except ValueError:
        return False, "Invalid URL format."

    scheme = parsed.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        return False, f"Blocked unsafe URL scheme '{scheme or 'none'}://'. Only http:// and https:// are allowed."

    if not parsed.netloc:
        return False, "URL is missing a valid domain name."

    return True, ""


class Pynternet(ctk.CTk):
    def __init__(self, initial_url=HOME_URL):
        super().__init__()
        self.title("Pynternet")
        sync_live_theme(self)
        self.geometry("940x620")
        self.minsize(640, 420)
        self.recent_urls: list[str] = []
        self.embedded_browser = None
        self.current_url = HOME_URL

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self._build_navbar()
        self._build_security_banner()
        self._build_content()
        self.bind_all("<Button-1>", lambda event: event.widget.focus_force(), add="+")
        self._on_engine_change(self.engine_menu.get())
        if self.embedded_browser is not None:
            self.open_url(initial_url)
        self._sync_embedded_url()

    def _build_navbar(self):
        navbar = ctk.CTkFrame(self, corner_radius=0)
        navbar.grid(row=0, column=0, sticky="ew")
        navbar.grid_columnconfigure(2, weight=1)

        ctk.CTkButton(
            navbar,
            text="Home",
            width=68,
            command=lambda: self.open_url(HOME_URL),
        ).grid(row=0, column=0, padx=(10, 6), pady=10)

        self.security_badge = ctk.CTkLabel(
            navbar,
            text="🔒 HTTPS",
            width=86,
            height=32,
            corner_radius=8,
            fg_color=("#d3f9d8", "#1b4332"),
            text_color=("#1b4332", "#8ce99a"),
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        )
        self.security_badge.grid(row=0, column=1, padx=(2, 6), pady=10)

        self.url_entry = ctk.CTkEntry(
            navbar,
            placeholder_text="Enter a website (https://...) or search...",
            height=36,
        )
        self.url_entry.grid(row=0, column=2, sticky="ew", padx=6, pady=10)
        self.url_entry.bind("<Return>", lambda event: self.navigate())

        self.engine_menu = ctk.CTkOptionMenu(
            navbar,
            values=[EMBEDDED_ENGINE, *SEARCH_ENGINES],
            width=124,
            height=36,
            command=self._on_engine_change,
        )
        self.engine_menu.grid(row=0, column=3, padx=6, pady=10)
        has_embedded = importlib.util.find_spec("tkwebview") is not None or importlib.util.find_spec("tkinterweb") is not None
        self.engine_menu.set(EMBEDDED_ENGINE if has_embedded else "Google")


        ctk.CTkButton(
            navbar,
            text="Open",
            width=66,
            command=self.navigate,
        ).grid(row=0, column=4, padx=(0, 6), pady=10)

        ctk.CTkButton(
            navbar,
            text="↗ External",
            width=92,
            fg_color="gray35",
            hover_color="gray25",
            command=self.open_in_external_browser,
        ).grid(row=0, column=5, padx=(0, 10), pady=10)

    def _build_security_banner(self):
        self.banner = ctk.CTkFrame(self, corner_radius=0, height=28, fg_color=("gray86", "gray18"))
        self.banner.grid(row=1, column=0, sticky="ew")
        ctk.CTkLabel(
            self.banner,
            text="Security Tip: Use '↗ External' to open your system browser before signing into sensitive accounts.",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=("gray25", "gray75"),
        ).pack(side="left", padx=12, pady=3)

    def _build_content(self):
        content = ctk.CTkFrame(self)
        content.grid(row=2, column=0, sticky="nsew", padx=12, pady=12)
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(0, weight=1)

        self.landing_frame = ctk.CTkFrame(content, fg_color="transparent")
        self.landing_frame.grid(row=0, column=0, sticky="nsew")
        self.landing_frame.grid_columnconfigure(0, weight=1)
        self.landing_frame.grid_rowconfigure(2, weight=1)

        header_row = ctk.CTkFrame(self.landing_frame, fg_color="transparent")
        header_row.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 6))
        header_row.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header_row,
            text="Pynternet",
            font=ctk.CTkFont(family="Segoe UI", size=24, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            header_row,
            text="Clear History",
            width=105,
            height=28,
            fg_color="gray35",
            hover_color="#a61e1e",
            command=self._clear_history,
        ).grid(row=0, column=1, sticky="e")

        self.status_label = ctk.CTkLabel(
            self.landing_frame,
            text="Choose a search engine to open websites externally, or select Embedded.",
            wraplength=700,
            anchor="w",
        )
        self.status_label.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 12))

        self.recent_frame = ctk.CTkScrollableFrame(
            self.landing_frame,
            label_text="Recently opened (session only)",
        )
        self.recent_frame.grid(row=2, column=0, sticky="nsew", padx=16, pady=(0, 16))

        self.embedded_frame = ctk.CTkFrame(content)

    def _update_security_badge(self, url: str):
        scheme = urlsplit(url).scheme.lower()
        if scheme == "https":
            self.security_badge.configure(
                text="🔒 HTTPS",
                fg_color=("#d3f9d8", "#1b4332"),
                text_color=("#1b4332", "#8ce99a"),
            )
        elif scheme == "http":
            self.security_badge.configure(
                text="⚠️ HTTP",
                fg_color=("#ffe3e3", "#5c1a1a"),
                text_color=("#a61e1e", "#ffa8a8"),
            )
        else:
            self.security_badge.configure(
                text="🚫 Blocked",
                fg_color=("#ffe3e3", "#5c1a1a"),
                text_color=("#a61e1e", "#ffa8a8"),
            )

    def _sync_embedded_url(self):
        """Keeps the URL bar and HTTPS badge in sync if the embedded webview redirects."""
        if self.winfo_exists() and self.embedded_browser is not None:
            live_url = None
            for attr in ("url", "current_url"):
                val = getattr(self.embedded_browser, attr, None)
                if callable(val):
                    try:
                        val = val()
                    except Exception:
                        val = None
                if isinstance(val, str) and val.startswith(("http://", "https://")):
                    live_url = val
                    break

            if live_url and live_url != self.current_url:
                safe, _ = is_safe_web_url(live_url)
                if safe:
                    self.current_url = live_url
                    self._update_security_badge(live_url)
                    if self.focus_get() != self.url_entry:
                        self.url_entry.delete(0, "end")
                        self.url_entry.insert(0, live_url)

        self.after(1000, self._sync_embedded_url)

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

        # 1. Try tkwebview (Windows Edge WebView2)
        try:
            webview_module = importlib.import_module("tkwebview")
            self.embedded_browser = webview_module.TkWebview(master=self.embedded_frame)
            self._embedded_backend = "tkwebview"
            self.embedded_browser.grid(row=0, column=0, sticky="nsew")
            self.embedded_frame.grid_columnconfigure(0, weight=1)
            self.embedded_frame.grid_rowconfigure(0, weight=1)
            return
        except Exception:
            pass

        # 2. Fallback to tkinterweb (cross-platform embedded HTML widget for macOS/Linux/Windows)
        try:
            tkweb_module = importlib.import_module("tkinterweb")
            self.embedded_browser = tkweb_module.HtmlFrame(self.embedded_frame, messages_enabled=False)
            self._embedded_backend = "tkinterweb"
            self.embedded_browser.grid(row=0, column=0, sticky="nsew")
            self.embedded_frame.grid_columnconfigure(0, weight=1)
            self.embedded_frame.grid_rowconfigure(0, weight=1)
            return
        except Exception as error:
            self._show_embedded_error(f"{type(error).__name__}: {error}\nInterpreter: {sys.executable}")

    def _show_embedded_error(self, error):
        self.embedded_frame.grid_remove()
        self.landing_frame.grid()
        self.engine_menu.set("Google")
        self.status_label.configure(
            text="Embedded browser unavailable—switched to Google (external browser). Install 'tkinterweb' for macOS/Linux embedded browsing."
        )
        messagebox.showinfo(
            "Switched to External Browser",
            "Embedded browser backend is not installed on this OS:\n"
            f"{error}\n\n"
            "Pynternet switched to Google (opens in your default browser). "
            "To enable embedded browsing on macOS/Linux, install 'tkinterweb'.",
        )


    def _format_url(self, raw_input):
        text = raw_input.strip()
        if not text:
            return ""

        # Block explicit non-http(s) schemes before auto-prefixing https://
        if "://" in text or text.lower().startswith(("javascript:", "data:", "file:", "about:")):
            return text

        if not any(character.isspace() for character in text) and (
            "." in text or text.startswith("localhost")
        ):
            return f"https://{text}"

        engine = self.engine_menu.get()
        if engine == EMBEDDED_ENGINE:
            engine = "Google"
        host, path, param = SEARCH_ENGINES[engine]
        return urlunsplit(("https", host, path, urlencode({param: text}), ""))
    def navigate(self, _event=None):
        url = self._format_url(self.url_entry.get())
        if url:
            self.open_url(url)

    def open_in_external_browser(self):
        candidate = self._format_url(self.url_entry.get()) or self.current_url
        safe, reason = is_safe_web_url(candidate)
        if not safe:
            messagebox.showwarning("Blocked Unsafe URL", reason)
            return
        try:
            webbrowser.open_new_tab(candidate)
        except (OSError, webbrowser.Error) as error:
            messagebox.showerror("Browser Error", f"Could not open {candidate}:\n{error}")

    def open_url(self, url):
        safe, reason = is_safe_web_url(url)
        if not safe:
            self._update_security_badge(url)
            messagebox.showwarning("Blocked Unsafe URL", reason)
            return

        self.current_url = url
        self._update_security_badge(url)

        if self.engine_menu.get() == EMBEDDED_ENGINE:
            self._ensure_embedded_browser()
            if self.embedded_browser is None:
                return

            if getattr(self, "_embedded_backend", "") == "tkinterweb":
                self.embedded_browser.load_website(url)
            else:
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

    def _clear_history(self):
        self.recent_urls.clear()
        for widget in self.recent_frame.winfo_children():
            widget.destroy()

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
