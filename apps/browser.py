import importlib
import os
import sys
import webbrowser
from tkinter import messagebox
from urllib.parse import urlencode, urlsplit, urlunsplit
import customtkinter as ctk
from _theme_sync import init_theme, sync_live_theme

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
        self.geometry("980x640")
        self.minsize(680, 440)

        self.recent_urls: list[str] = []
        self.nav_history: list[str] = []
        self.nav_index: int = -1
        self._skip_history_push: bool = False
        self._user_editing_url: bool = False

        self.embedded_browser = None
        self._embedded_backend = ""
        self.current_url = HOME_URL

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self._build_navbar()
        self._build_security_banner()
        self._build_content()
        self._bind_shortcuts()

        self._on_engine_change(self.engine_menu.get())
        if self.embedded_browser is not None:
            self.open_url(initial_url)
        self._sync_embedded_url()

    def _build_navbar(self):
        navbar = ctk.CTkFrame(self, corner_radius=0)
        navbar.grid(row=0, column=0, sticky="ew")
        navbar.grid_columnconfigure(5, weight=1)

        self.back_btn = ctk.CTkButton(
            navbar,
            text="←",
            width=36,
            height=34,
            fg_color="gray30",
            hover_color="gray22",
            state="disabled",
            command=self.go_back,
        )
        self.back_btn.grid(row=0, column=0, padx=(10, 3), pady=10)

        self.forward_btn = ctk.CTkButton(
            navbar,
            text="→",
            width=36,
            height=34,
            fg_color="gray30",
            hover_color="gray22",
            state="disabled",
            command=self.go_forward,
        )
        self.forward_btn.grid(row=0, column=1, padx=3, pady=10)

        self.reload_btn = ctk.CTkButton(
            navbar,
            text="↻",
            width=36,
            height=34,
            fg_color="gray30",
            hover_color="gray22",
            command=self.reload_page,
        )
        self.reload_btn.grid(row=0, column=2, padx=3, pady=10)

        ctk.CTkButton(
            navbar,
            text="Home",
            width=64,
            height=34,
            command=lambda: self.open_url(HOME_URL),
        ).grid(row=0, column=3, padx=(3, 6), pady=10)

        self.security_badge = ctk.CTkLabel(
            navbar,
            text="🔒 HTTPS",
            width=84,
            height=32,
            corner_radius=8,
            fg_color=("#d3f9d8", "#1b4332"),
            text_color=("#1b4332", "#8ce99a"),
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        )
        self.security_badge.grid(row=0, column=4, padx=(2, 6), pady=10)

        self.url_entry = ctk.CTkEntry(
            navbar,
            placeholder_text="Enter a website (https://...) or search...",
            height=36,
        )
        self.url_entry.grid(row=0, column=5, sticky="ew", padx=6, pady=10)

        # Reclaim Win32 focus from WebView2 when clicking the URL bar & pause auto-overwrite while typing
        self.url_entry.bind("<Button-1>", self._focus_url_entry, add="+")
        self.url_entry._entry.bind("<Button-1>", self._focus_url_entry, add="+")
        self.url_entry._entry.bind("<FocusIn>", lambda _e: setattr(self, "_user_editing_url", True), add="+")
        self.url_entry._entry.bind("<FocusOut>", lambda _e: setattr(self, "_user_editing_url", False), add="+")
        self.url_entry.bind("<Return>", self.navigate)

        self.engine_menu = ctk.CTkOptionMenu(
            navbar,
            values=[EMBEDDED_ENGINE, *SEARCH_ENGINES],
            width=120,
            height=36,
            command=self._on_engine_change,
        )
        self.engine_menu.grid(row=0, column=6, padx=6, pady=10)
        has_embedded = (
            importlib.util.find_spec("tkwebview") is not None
            or importlib.util.find_spec("tkinterweb") is not None
        )
        self.engine_menu.set(EMBEDDED_ENGINE if has_embedded else "Google")

        ctk.CTkButton(
            navbar,
            text="Open",
            width=62,
            height=34,
            command=self.navigate,
        ).grid(row=0, column=7, padx=(0, 6), pady=10)

        ctk.CTkButton(
            navbar,
            text="↗ External",
            width=90,
            height=34,
            fg_color="gray35",
            hover_color="gray25",
            command=self.open_in_external_browser,
        ).grid(row=0, column=8, padx=(0, 10), pady=10)

    def _focus_url_entry(self, _event=None):
        self._user_editing_url = True
        self.focus_force()
        self.url_entry.focus_set()
        self.url_entry._entry.focus_set()

    def _bind_shortcuts(self):
        self.bind("<Alt-Left>", lambda _e: self.go_back())
        self.bind("<Alt-Right>", lambda _e: self.go_forward())
        self.bind("<F5>", lambda _e: self.reload_page())
        self.bind("<Control-r>", lambda _e: self.reload_page())
        self.bind("<Command-r>", lambda _e: self.reload_page())
        self.bind("<Control-l>", lambda _e: self._focus_url_entry())

    def _update_nav_buttons(self):
        can_back = self.nav_index > 0
        can_forward = 0 <= self.nav_index < len(self.nav_history) - 1
        self.back_btn.configure(state="normal" if can_back else "disabled")
        self.forward_btn.configure(state="normal" if can_forward else "disabled")

    def _push_history(self, url: str):
        if self._skip_history_push:
            self._skip_history_push = False
            self._update_nav_buttons()
            return

        if 0 <= self.nav_index < len(self.nav_history) and self.nav_history[self.nav_index] == url:
            self._update_nav_buttons()
            return

        del self.nav_history[self.nav_index + 1 :]
        self.nav_history.append(url)
        self.nav_index = len(self.nav_history) - 1
        self._update_nav_buttons()

    def _set_url_entry_text(self, url: str, force: bool = False):
        focused = self.focus_get()
        if focused not in (self.url_entry, self.url_entry._entry):
            self._user_editing_url = False

        if force or not self._user_editing_url:
            self._user_editing_url = False
            self.url_entry.delete(0, "end")
            self.url_entry.insert(0, url)

    def _on_embedded_navigated(self, live_url: str):
        """Called whenever the embedded browser navigates via in-page links, forms, or redirects."""
        if not live_url or not live_url.startswith(("http://", "https://")):
            return
        if live_url == self.current_url:
            return
        safe, _ = is_safe_web_url(live_url)
        if not safe:
            return

        self.current_url = live_url
        self._update_security_badge(live_url)
        self._push_history(live_url)
        self._add_recent_url(live_url)
        self._set_url_entry_text(live_url, force=True)

    def _sync_embedded_url(self):
        """Polls the embedded webview every 400ms so in-page searches and links update the URL bar & Back button."""
        if self.winfo_exists() and self.embedded_browser is not None:
            cur = getattr(self.embedded_browser, "current_url", None)
            if isinstance(cur, str) and cur.startswith(("http://", "https://")) and cur != self.current_url:
                self._on_embedded_navigated(cur)
            else:
                live_url = self._extract_embedded_url()
                if live_url and live_url != self.current_url:
                    self._on_embedded_navigated(live_url)

        self.after(400, self._sync_embedded_url)

    def _call_widget_method(self, candidates: tuple[str, ...]) -> bool:
        if self.embedded_browser is None:
            return False
        for name in candidates:
            fn = getattr(self.embedded_browser, name, None)
            if callable(fn):
                try:
                    fn()
                    return True
                except Exception:
                    continue
        return False

    def go_back(self):
        if self.nav_index > 0:
            self.nav_index -= 1
            target_url = self.nav_history[self.nav_index]
            self._update_nav_buttons()
            self._skip_history_push = True
            self.open_url(target_url)
        elif self.engine_menu.get() == EMBEDDED_ENGINE:
            self._call_widget_method(("go_back", "back"))

    def go_forward(self):
        if self.nav_index < len(self.nav_history) - 1:
            self.nav_index += 1
            target_url = self.nav_history[self.nav_index]
            self._update_nav_buttons()
            self._skip_history_push = True
            self.open_url(target_url)
        elif self.engine_menu.get() == EMBEDDED_ENGINE:
            self._call_widget_method(("go_forward", "forward"))

    def reload_page(self):
        if self.engine_menu.get() == EMBEDDED_ENGINE and self.embedded_browser is not None:
            if not self._call_widget_method(("reload", "refresh")):
                self._skip_history_push = True
                self.open_url(self.current_url)
        elif self.current_url:
            self._skip_history_push = True
            self.open_url(self.current_url)

    def _build_security_banner(self):
        self.banner = ctk.CTkFrame(self, corner_radius=0, height=28, fg_color=("gray86", "gray18"))
        self.banner.grid(row=1, column=0, sticky="ew")
        self.banner_lbl = ctk.CTkLabel(
            self.banner,
            text="Security Tip: Use '↗ External' to open your system browser before signing into sensitive accounts.",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=("gray25", "gray75"),
        )
        self.banner_lbl.pack(side="left", padx=12, pady=3)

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

            # Bind window._pyos_url_changed(url) in JS directly to Python
            def _js_report_url(new_url: str):
                if isinstance(new_url, str) and new_url.startswith(("http://", "https://")):
                    self.after(0, lambda u=new_url: self._on_embedded_navigated(u))

            if hasattr(self.embedded_browser, "bindjs"):
                self.embedded_browser.bindjs("_pyos_url_changed", _js_report_url)

            self.banner_lbl.configure(
                text="Engine: Windows WebView2  •  Use '↗ External' before signing into accounts."
            )
            return
        except Exception:
            pass

        # 2. Fallback to tkinterweb (cross-platform embedded HTML widget)
        try:
            tkweb_module = importlib.import_module("tkinterweb")
            self.embedded_browser = tkweb_module.HtmlFrame(
                self.embedded_frame,
                messages_enabled=False,
                on_link_click=self.open_url,
                on_form_submit=self._on_html_form_submit,
                on_done_loading=lambda: self.after(50, self._sync_embedded_url),
            )
            self._embedded_backend = "tkinterweb"
            self.embedded_browser.grid(row=0, column=0, sticky="nsew")
            self.embedded_frame.grid_columnconfigure(0, weight=1)
            self.embedded_frame.grid_rowconfigure(0, weight=1)
            self.banner_lbl.configure(
                text="Engine: TkinterWeb  •  Use '↗ External' before signing into accounts."
            )
            return
        except Exception as error:
            self._show_embedded_error(f"{type(error).__name__}: {error}\nInterpreter: {sys.executable}")

    def _inject_url_tracker_js(self):
        """Injects a JS watcher into tkwebview that calls window._pyos_url_changed(window.location.href)."""
        browser = self.embedded_browser
        if self._embedded_backend != "tkwebview" or browser is None:
            return

        js = (
            "if (!window.__pyosUrlHook) {"
            "  window.__pyosUrlHook = true;"
            "  window.__pyosLastUrl = '';"
            "  var report = function() {"
            "    var u = window.location.href;"
            "    if (u && u !== window.__pyosLastUrl && u.indexOf('http') === 0) {"
            "      window.__pyosLastUrl = u;"
            "      if (typeof window._pyos_url_changed === 'function') {"
            "        window._pyos_url_changed(u);"
            "      }"
            "    }"
            "  };"
            "  report();"
            "  setInterval(report, 300);"
            "}"
        )
        # In tkwebview, eval() or send() executes JS inside the active WebView2 document
        for method_name in ("eval", "send"):
            fn = getattr(browser, method_name, None)
            if callable(fn):
                try:
                    fn(js)
                    return
                except Exception:
                    continue

    def _extract_embedded_url(self) -> str | None:
        """Reads the live URL across tkwebview (WebView2) and tkinterweb."""
        browser = self.embedded_browser
        if browser is None:
            return None

        if self._embedded_backend == "tkwebview":
            self._inject_url_tracker_js()

        # Check location() / current_url across widgets
        for attr in ("location", "current_url", "url"):
            val = getattr(browser, attr, None)
            if callable(val):
                try:
                    val = val()
                except Exception:
                    val = None
            if isinstance(val, str) and val.startswith(("http://", "https://")):
                return val

        return None

    def _on_html_form_submit(self, url: str, data=None, method: str = "GET"):
        if not url:
            return
        if method.upper() == "GET" and data:
            sep = "&" if "?" in url else "?"
            query = data.lstrip("?") if isinstance(data, str) else urlencode(data)
            url = f"{url}{sep}{query}"
        self.open_url(url)

    def _show_embedded_error(self, error):
        self.embedded_frame.grid_remove()
        self.landing_frame.grid()
        self.engine_menu.set("Google")
        self.status_label.configure(
            text="Embedded browser unavailable—switched to Google (external browser). Install 'tkinterweb' for embedded browsing."
        )
        messagebox.showinfo(
            "Switched to External Browser",
            "Embedded browser backend is not installed on this OS:\n"
            f"{error}\n\n"
            "Pynternet switched to Google (opens in your default browser).",
        )

    def _format_url(self, raw_input):
        text = raw_input.strip()
        if not text:
            return ""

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
        self._user_editing_url = False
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
        self._push_history(url)

        if self.engine_menu.get() == EMBEDDED_ENGINE:
            self._ensure_embedded_browser()
            if self.embedded_browser is None:
                return

            if self._embedded_backend == "tkinterweb":
                if hasattr(self.embedded_browser, "load_website"):
                    self.embedded_browser.load_website(url)
                else:
                    self.embedded_browser.load_url(url)
            else:
                if hasattr(self.embedded_browser, "navigate"):
                    self.embedded_browser.navigate(url)
                elif hasattr(self.embedded_browser, "load_url"):
                    self.embedded_browser.load_url(url)
                self.after(600, self._inject_url_tracker_js)

            self._set_url_entry_text(url, force=True)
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

        self._set_url_entry_text(url, force=True)
        self.status_label.configure(text=f"Opened in your default browser:\n{url}")
        self._add_recent_url(url)

    def _clear_history(self):
        self.recent_urls.clear()
        self.nav_history.clear()
        self.nav_index = -1
        self._update_nav_buttons()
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
