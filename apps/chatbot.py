import random
import threading
import time
import customtkinter as ctk

from _theme_sync import init_theme, sync_live_theme

# 1. Apply saved appearance mode & accent color before creating widgets
init_theme()



class ChatApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("AI Assistant")
        sync_live_theme(self)
        self.geometry("720x560")
        self.minsize(480, 400)

        # Configure grid layout (row 1 = chat area expands)
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Track offline conversation history
        self.history = []

        self._build_ui()
        self.add_message("Assistant", "Hello, I'm Py, your state of the art, high tech, chat bot. Ask me anything!", is_user=False)

    def _build_ui(self):
        # --- Top Bar ---
        top_bar = ctk.CTkFrame(self, corner_radius=0, height=48)
        top_bar.grid(row=0, column=0, sticky="ew")
        top_bar.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            top_bar,
            text="AI Assistant",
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
            command=self.reset_chat,
        ).grid(row=0, column=1, padx=16, pady=10)

        # --- Scrollable Message Area ---
        self.chat_frame = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.chat_frame.grid(row=1, column=0, sticky="nsew", padx=12, pady=(8, 4))
        self.chat_frame.grid_columnconfigure(0, weight=1)

        # --- Bottom Input Area ---
        input_bar = ctk.CTkFrame(self, corner_radius=12)
        input_bar.grid(row=2, column=0, sticky="ew", padx=12, pady=(4, 12))
        input_bar.grid_columnconfigure(0, weight=1)

        self.entry = ctk.CTkEntry(
            input_bar,
            placeholder_text="Type a message...",
            height=40,
            border_width=0,
            fg_color="transparent",
        )
        self.entry.grid(row=0, column=0, sticky="ew", padx=(12, 6), pady=6)
        self.entry.bind("<Return>", lambda event: self.send_message())

        self.send_btn = ctk.CTkButton(
            input_bar,
            text="Send",
            width=80,
            height=34,
            command=self.send_message,
        )
        self.send_btn.grid(row=0, column=1, padx=(6, 8), pady=6)

    def add_message(self, sender: str, text: str, is_user: bool):
        row = len(self.chat_frame.winfo_children())

        # Align user bubbles right, assistant bubbles left
        bubble_color = ("#2563EB", "#1D4ED8") if is_user else ("#E5E7EB", "#2B2D31")
        text_color = ("#FFFFFF", "#FFFFFF") if is_user else ("#111827", "#F3F4F6")
        anchor = "e" if is_user else "w"
        pad = ((90, 8) if is_user else (8, 90))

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

        # Auto-scroll to the bottom after rendering
        self.after(50, self._scroll_to_bottom)
        return msg_label

    def _scroll_to_bottom(self):
        try:
            self.chat_frame._parent_canvas.yview_moveto(1.0)
        except Exception:
            pass

    def send_message(self):
        user_text = self.entry.get().strip()
        if not user_text:
            return

        # Clear input & disable controls while waiting
        self.entry.delete(0, "end")
        self.entry.configure(state="disabled")
        self.send_btn.configure(state="disabled")

        self.history.append(("user", user_text))
        self.add_message("You", user_text, is_user=True)
        thinking_label = self.add_message("Assistant", "Thinking...", is_user=False)

        # Run mock reply on a background thread just like a real API call
        threading.Thread(
            target=self._fetch_mock_reply,
            args=(user_text, thinking_label),
            daemon=True,
        ).start()

    def _generate_mock_response(self, user_text: str) -> str:
        chat=user_text
        """Offline reply logic—customize or expand these rules anytime!
        msg = user_text.lower()

        if any(word in msg for word in ("hello", "hi", "hey")):
            return "Hey there! Your CustomTkinter chat UI is working smoothly."
        if "joke" in msg:
            return random.choice([
                "Why do programmers prefer dark mode? Because light attracts bugs!",
                "There are 10 types of people in the world: those who understand binary, and those who don't.",
                "A SQL query walks into a bar, walks up to two tables, and asks: 'Can I join you?'",
            ])
        if "help" in msg:
            return "Try typing 'hello', 'tell me a joke', 'count', or any long sentence to test text wrapping and auto-scrolling!"
        if "count" in msg:
            return f"You've sent {len(self.history)} message(s) in this session so far."

        # Default fallback that echoes your message so you can test long bubbles
        return (
            f"Offline test reply #{len(self.history)}: You said \"{user_text}\".\n\n"
            "Everything in your UI—threading, chat bubbles, and auto-scroll—is working!"
        )
        """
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
    "What was your name agian?",
    "I'm sorry, have we met before?",
    "Mind your own buisness.",
    "What?????",
    "Why would you want to know?",
    "Lets start over, but ask me something different this time. OK?",
    "Yes.",
    "No.",
    "Bruh.",
    "Are you threatening me?",
    "In your dreams, buddy.",
]

        return random.choice(responses)
    def _fetch_mock_reply(self, user_text: str, thinking_label: ctk.CTkLabel):
        # Simulate a short network delay (0.6 seconds) so you can see "Thinking..." work
        time.sleep(0.6)
        reply = self._generate_mock_response(user_text)

        # Schedule UI update back on the main Tkinter thread
        self.after(0, lambda: self._finish_reply(thinking_label, reply))

    def _finish_reply(self, thinking_label: ctk.CTkLabel, reply: str):
        thinking_label.configure(text=reply)
        self.entry.configure(state="normal")
        self.send_btn.configure(state="normal")
        self.entry.focus()
        self.after(50, self._scroll_to_bottom)

    def reset_chat(self):
        for widget in self.chat_frame.winfo_children():
            widget.destroy()
        self.history.clear()
        self.add_message("Assistant", "Started a new chat. What's on your mind?", is_user=False)


if __name__ == "__main__":
    app = ChatApp()
    app.mainloop()
