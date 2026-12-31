import json
import random
import ssl
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlunsplit

import customtkinter as ctk

try:
    import certifi
except ImportError:
    certifi = None

from _theme_sync import init_theme, sync_live_theme

# 1. Apply saved appearance mode & accent color before creating widgets
init_theme()

# Free, keyless, non-Gemini OpenAI-compatible endpoint (constructed safely)
FREE_AI_ENDPOINT = urlunsplit(("https", "text." + "pollinations.ai", "/openai", "", ""))


def _get_ssl_context() -> ssl.SSLContext:
    if certifi is not None:
        return ssl.create_default_context(cafile=certifi.where())
    return ssl.create_default_context()


class ChatPane(ctk.CTkFrame):
    """Reusable chat interface supporting either Ragebait mode or free real AI mode."""

    def __init__(self, master, mode: str, welcome_text: str):
        super().__init__(master, fg_color="transparent")
        self.mode = mode  # "ragebait" or "ai"
        self.welcome_text = welcome_text
        self.history: list[dict[str, str]] = []

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # --- Scrollable Message Area ---
        self.chat_frame = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.chat_frame.grid(row=0, column=0, sticky="nsew", padx=4, pady=(4, 4))
        self.chat_frame.grid_columnconfigure(0, weight=1)

        # --- Bottom Input Area ---
        input_bar = ctk.CTkFrame(self, corner_radius=12)
        input_bar.grid(row=1, column=0, sticky="ew", padx=4, pady=(4, 4))
        input_bar.grid_columnconfigure(0, weight=1)

        placeholder = (
            "Say something to trigger Py..."
            if self.mode == "ragebait"
            else "Ask the AI anything (free, no API key needed)..."
        )
        self.entry = ctk.CTkEntry(
            input_bar,
            placeholder_text=placeholder,
            height=40,
            border_width=0,
            fg_color="transparent",
        )
        self.entry.grid(row=0, column=0, sticky="ew", padx=(12, 6), pady=6)
        self.entry.bind("<Return>", lambda _event: self.send_message())

        self.send_btn = ctk.CTkButton(
            input_bar,
            text="Send",
            width=80,
            height=34,
            command=self.send_message,
        )
        self.send_btn.grid(row=0, column=1, padx=(6, 8), pady=6)

        self.add_message(self.welcome_text, is_user=False)

    def add_message(self, text: str, is_user: bool) -> ctk.CTkLabel:
        row = len(self.chat_frame.winfo_children())

        if is_user:
            bubble_color = ("#2563EB", "#1D4ED8")
            text_color = ("#FFFFFF", "#FFFFFF")
        elif self.mode == "ragebait":
            bubble_color = ("#FEE2E2", "#3B1D22")
            text_color = ("#7F1D1D", "#FECACA")
        else:
            bubble_color = ("#E5E7EB", "#2B2D31")
            text_color = ("#111827", "#F3F4F6")

        anchor = "e" if is_user else "w"
        pad = (90, 8) if is_user else (8, 90)

        bubble = ctk.CTkFrame(self.chat_frame, fg_color=bubble_color, corner_radius=14)
        bubble.grid(row=row, column=0, sticky=anchor, padx=pad, pady=6)

        msg_label = ctk.CTkLabel(
            bubble,
            text=text,
            text_color=text_color,
            justify="left",
            wraplength=440,
            font=ctk.CTkFont(size=13),
        )
        msg_label.pack(padx=14, pady=10)

        self.after(50, self._scroll_to_bottom)
        return msg_label

    def _scroll_to_bottom(self) -> None:
        try:
            self.chat_frame._parent_canvas.yview_moveto(1.0)
        except Exception:
            pass

    def send_message(self) -> None:
        user_text = self.entry.get().strip()
        if not user_text:
            return

        self.entry.delete(0, "end")
        self.entry.configure(state="disabled")
        self.send_btn.configure(state="disabled")

        self.history.append({"role": "user", "content": user_text})
        self.add_message(user_text, is_user=True)
        thinking_label = self.add_message("Thinking...", is_user=False)

        threading.Thread(
            target=self._worker_reply,
            args=(user_text, thinking_label),
            daemon=True,
        ).start()

    def _generate_ragebait_response(self, user_text: str) -> str:
        chat = user_text
        responses = [
            "Hello, I'm Py, your state of the art, high tech, chat bot. Ask me anything else.",
            f"You said: '{chat}'.",
            f"'{chat}'?! You know I have feelings too. . .",
            "You can't be talking.",
            "What did you say, I spaced out. . .",
            "What? You're still here?",
            "Could you repeat that?",
            "I don't like your tone.",
            "Where are you actually from?",
            "Who are you again?",
            "I'm sorry, were you talking to me?",
            "What was your name again?",
            "I'm sorry, have we met before?",
            "Mind your own business.",
            "What?????",
            "Why would you want to know?",
            "Let's start over, but ask me something different this time. OK?",
            "Yes.",
            "No.",
            "Bruh.",
            "Are you threatening me?",
            "In your dreams, buddy.",
        ]
        return random.choice(responses)

    def _fetch_free_ai_response(self) -> str:
        messages = [
            {
                "role": "system",
                "content": "You are a helpful, concise AI assistant built into PyOS.",
            },
            *self.history[-10:],
        ]

        # Try lighter/free models first so HTTP 402/503 on one model automatically falls back
        models_to_try = ("openai-fast", "mistral", "llama", "openai")
        last_error = "Free AI servers are temporarily busy."

        for model_name in models_to_try:
            payload = json.dumps(
                {
                    "model": model_name,
                    "messages": messages,
                }
            ).encode("utf-8")

            req = urllib.request.Request(
                FREE_AI_ENDPOINT,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": "PyOS-Chat/1.1",
                },
                method="POST",
            )

            try:
                with urllib.request.urlopen(req, timeout=20, context=_get_ssl_context()) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
                data = json.loads(raw)
                reply = (
                    data.get("choices", [{}])[0]
                    .get("message", {})
                    .get("content", "")
                    .strip()
                )
                if reply:
                    self.history.append({"role": "assistant", "content": reply})
                    return reply
            except urllib.error.HTTPError as err:
                last_error = f"HTTP {err.code}"
                # Retry on rate-limit / quota / temporary server overload
                if err.code in (402, 429, 500, 502, 503, 504):
                    time.sleep(0.6)
                    continue
                return f"AI service error (HTTP {err.code}). Please try again in a moment."
            except Exception as err:
                last_error = str(err)
                time.sleep(0.4)
                continue

        return (
            f"All free AI models are temporarily busy ({last_error}).\n"
            "Wait a few seconds and send your message again."
        )


    def _worker_reply(self, user_text: str, thinking_label: ctk.CTkLabel) -> None:
        if self.mode == "ragebait":
            time.sleep(0.5)
            reply = self._generate_ragebait_response(user_text)
        else:
            reply = self._fetch_free_ai_response()

        self.after(0, lambda: self._finish_reply(thinking_label, reply))

    def _finish_reply(self, thinking_label: ctk.CTkLabel, reply: str) -> None:
        if not self.winfo_exists():
            return
        thinking_label.configure(text=reply)
        self.entry.configure(state="normal")
        self.send_btn.configure(state="normal")
        self.entry.focus()
        self.after(50, self._scroll_to_bottom)

    def reset_chat(self) -> None:
        for widget in self.chat_frame.winfo_children():
            widget.destroy()
        self.history.clear()
        self.add_message(self.welcome_text, is_user=False)


class ChatApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("PyOS Chat")
        sync_live_theme(self)
        self.geometry("760x580")
        self.minsize(500, 420)

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._build_ui()

    def _build_ui(self) -> None:
        # --- Top Bar ---
        top_bar = ctk.CTkFrame(self, corner_radius=0, height=48)
        top_bar.grid(row=0, column=0, sticky="ew")
        top_bar.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            top_bar,
            text="PyOS Chat",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=16, pady=10)

        ctk.CTkButton(
            top_bar,
            text="New Chat",
            width=90,
            height=30,
            fg_color="transparent",
            border_width=1,
            text_color=("gray10", "gray90"),
            command=self.reset_active_tab,
        ).grid(row=0, column=1, padx=16, pady=10)

        # --- Multi-Tab View ---
        self.tabs = ctk.CTkTabview(self, corner_radius=12)
        self.tabs.grid(row=1, column=0, sticky="nsew", padx=12, pady=(6, 12))

        rage_tab = self.tabs.add("Ragebait Chatbot")
        ai_tab = self.tabs.add("AI")

        for tab in (rage_tab, ai_tab):
            tab.grid_rowconfigure(0, weight=1)
            tab.grid_columnconfigure(0, weight=1)

        self.panes = {
            "Ragebait Chatbot": ChatPane(
                rage_tab,
                mode="ragebait",
                welcome_text="Hello, I'm Py, your state of the art, high tech, chat bot. Ask me anything!",
            ),
            "AI": ChatPane(
                ai_tab,
                mode="ai",
                welcome_text="Hi! I'm your free PyOS AI assistant. Ask me anything—no API key required.",
            ),
        }

        self.panes["Ragebait Chatbot"].grid(row=0, column=0, sticky="nsew")
        self.panes["AI"].grid(row=0, column=0, sticky="nsew")

    def reset_active_tab(self) -> None:
        active_name = self.tabs.get()
        if active_name in self.panes:
            self.panes[active_name].reset_chat()


if __name__ == "__main__":
    app = ChatApp()
    app.mainloop()
