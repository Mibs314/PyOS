import email
from email.header import decode_header
from email.message import EmailMessage
import imaplib
import json
import mimetypes
from pathlib import Path
import smtplib
import ssl
import subprocess
import sys
import threading
from tkinter import filedialog, messagebox
import customtkinter as ctk
from urllib.parse import urlsplit

from _notify import send_notification

APPS_DIR = Path(__file__).resolve().parent
PYOS_BROWSER = APPS_DIR / "browser.py"
PYOS_DIR = APPS_DIR.parent
SETTINGS_FILE = PYOS_DIR / "settings.json"
MAIL_CONFIG_FILE = PYOS_DIR / "mail_config.json"
CONTACTS_FILE = PYOS_DIR / "contacts.json"

PROVIDER_PRESETS = {
    "Gmail (App Password)": {
        "smtp_host": "https://gmail.com",
        "smtp_port": 587,
        "imap_host": "https://gmail.com",
        "imap_port": 993,
        "web_url": "https://google.com",
        "help_url": "https://google.com",
    },
    "Yahoo Mail (App Password)": {
        "smtp_host": "https://yahoo.com",
        "smtp_port": 587,
        "imap_host": "https://yahoo.com",
        "imap_port": 993,
        "web_url": "https://yahoo.com",
        "help_url": "https://yahoo.com",
    },
    "iCloud Mail (App Password)": {
        "smtp_host": "https://me.com",
        "smtp_port": 587,
        "imap_host": "https://me.com",
        "imap_port": 993,
        "web_url": "https://icloud.com",
        "help_url": "https://apple.com",
    },
    "Outlook / Custom Server": {
        "smtp_host": "https://outlook.com",
        "smtp_port": 587,
        "imap_host": "https://office365.com",
        "imap_port": 993,
        "web_url": "https://office.com",
        "help_url": "https://microsoft.com",
    },
}


def _read_settings() -> dict:
    if SETTINGS_FILE.exists():
        try:
            return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {}

_cfg = _read_settings()
ctk.set_appearance_mode(_cfg.get("appearance_mode", "dark"))
ctk.set_default_color_theme(_cfg.get("color_theme", "blue"))

def decode_mime_words(raw_val: str | None) -> str:
    if not raw_val:
        return ""
    parts = decode_header(raw_val)
    decoded = []
    for chunk, charset in parts:
        if isinstance(chunk, bytes):
            decoded.append(chunk.decode(charset or "utf-8", errors="replace"))
        else:
            decoded.append(chunk)
    return "".join(decoded)

def extract_body_and_attachments(msg: email.message.Message) -> tuple[str, list[str]]:
    body_text = ""
    attachments: list[str] = []

    if msg.is_multipart():
        for part in msg.walk():
            disp = str(part.get("Content-Disposition") or "")
            filename = part.get_filename()
            if filename or "attachment" in disp.lower():
                attachments.append(decode_mime_words(filename) or "unnamed_attachment")
                continue

            if part.get_content_type() == "text/plain" and not body_text:
                payload = part.get_payload(decode=True)
                if payload is not None:
                    charset = part.get_content_charset() or "utf-8"
                    body_text = payload.decode(charset, errors="replace")
    else:
        payload = msg.get_payload(decode=True)
        if payload is not None:
            charset = msg.get_content_charset() or "utf-8"
            body_text = payload.decode(charset, errors="replace")

    return body_text.strip() or "(No plain-text body)", attachments

class PyOSMailApp(ctk.CTk):
    def __init__(self, initial_attachment: str | None = None):
        super().__init__()
        self.title("PyOS Mail")
        self.geometry("1040x660")
        self.minsize(840, 540)

        self.mail_cfg = self._load_json(MAIL_CONFIG_FILE, {})
        self.contacts: dict[str, str] = self._load_json(CONTACTS_FILE, {})
        self.attachments: list[Path] = []
        self.inbox_messages: list[dict] = []
        self._last_mode: str | None = None

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # --- Left Sidebar Navigation ---
        sidebar = ctk.CTkFrame(self, width=185, corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        sidebar.grid_rowconfigure(5, weight=1)

        ctk.CTkLabel(sidebar, text="PyOS Mail", font=("Segoe UI", 20, "bold")).grid(
            row=0, column=0, padx=18, pady=(20, 14), sticky="w"
        )

        ctk.CTkButton(
            sidebar,
            text="+ Compose",
            height=36,
            fg_color="#2b8a3e",
            hover_color="#237032",
            command=lambda: self.show_view("compose"),
        ).grid(row=1, column=0, padx=14, pady=(0, 12), sticky="ew")

        self.nav_btns: dict[str, ctk.CTkButton] = {}
        for idx, (key, label) in enumerate(
            [("inbox", "Inbox"), ("contacts", "Contacts"), ("setup", "Account Setup")],
            start=2,
        ):
            btn = ctk.CTkButton(
                sidebar,
                text=label,
                anchor="w",
                fg_color="transparent",
                text_color=("gray10", "gray90"),
                hover_color=("gray80", "gray25"),
                command=lambda k=key: self.show_view(k),
            )
            btn.grid(row=idx, column=0, padx=12, pady=3, sticky="ew")
            self.nav_btns[key] = btn

        self.acct_badge = ctk.CTkLabel(
            sidebar,
            text=self.mail_cfg.get("email") or "Not configured",
            font=("Segoe UI", 11),
            text_color="gray65",
            wraplength=155,
        )
        self.acct_badge.grid(row=6, column=0, padx=14, pady=14, sticky="sw")

        # --- Main Content Area ---
        self.main_area = ctk.CTkFrame(self, fg_color="transparent")
        self.main_area.grid(row=0, column=1, sticky="nsew", padx=16, pady=16)
        self.main_area.grid_columnconfigure(0, weight=1)
        self.main_area.grid_rowconfigure(0, weight=1)

        self._sync_live_theme()

        if initial_attachment and Path(initial_attachment).is_file():
            self.attachments.append(Path(initial_attachment).resolve())
            self.show_view("compose")
        elif not self.mail_cfg.get("email"):
            self.show_view("setup")
        else:
            self.show_view("inbox")

    def _sync_live_theme(self) -> None:
        if not self.winfo_exists():
            return
        mode = _read_settings().get("appearance_mode", "dark").lower()
        if mode != self._last_mode:
            ctk.set_appearance_mode(mode)
            self._last_mode = mode
        self.after(1000, self._sync_live_theme)

    @staticmethod
    def _load_json(path: Path, default):
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                pass
        return default

    def _clear_main(self) -> None:
        for w in self.main_area.winfo_children():
            w.destroy()

    def show_view(self, view_name: str) -> None:
        for key, btn in self.nav_btns.items():
            btn.configure(fg_color=("gray75", "gray28") if key == view_name else "transparent")
        self._clear_main()

        if view_name == "inbox":
            self._build_inbox_view()
        elif view_name == "compose":
            self._build_compose_view()
        elif view_name == "contacts":
            self._build_contacts_view()
        elif view_name == "setup":
            self._build_setup_view()

    # =========================================================================
    # VIEW 1: INBOX READER (IMAP)
    # =========================================================================
    def _build_inbox_view(self) -> None:
        container = ctk.CTkFrame(self.main_area, fg_color="transparent")
        container.grid(row=0, column=0, sticky="nsew")
        container.grid_columnconfigure(1, weight=1)
        container.grid_rowconfigure(1, weight=1)

        # Top Bar
        top = ctk.CTkFrame(container, corner_radius=12)
        top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        top.grid_columnconfigure(0, weight=1)

        self.inbox_status = ctk.CTkLabel(
            top, text="Inbox (Latest 15 Messages)", font=("Segoe UI", 16, "bold")
        )
        self.inbox_status.grid(row=0, column=0, padx=16, pady=10, sticky="w")

        self.fetch_btn = ctk.CTkButton(top, text="↻ Refresh Inbox", width=130, command=self.fetch_inbox)
        self.fetch_btn.grid(row=0, column=1, padx=14, pady=10)

        # Left Message List
        self.msg_list_scroll = ctk.CTkScrollableFrame(container, width=320, corner_radius=12)
        self.msg_list_scroll.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        self.msg_list_scroll.grid_columnconfigure(0, weight=1)

        # Right Reading Pane
        reader = ctk.CTkFrame(container, corner_radius=12)
        reader.grid(row=1, column=1, sticky="nsew")
        reader.grid_columnconfigure(0, weight=1)
        reader.grid_rowconfigure(2, weight=1)

        self.read_subj = ctk.CTkLabel(
            reader, text="Select a message to read", font=("Segoe UI", 16, "bold"), anchor="w", wraplength=480
        )
        self.read_subj.grid(row=0, column=0, padx=16, pady=(14, 4), sticky="ew")

        self.read_meta = ctk.CTkLabel(
            reader, text="", font=("Segoe UI", 12), text_color="gray70", anchor="w", justify="left"
        )
        self.read_meta.grid(row=1, column=0, padx=16, pady=(0, 8), sticky="ew")

        self.read_body = ctk.CTkTextbox(reader, wrap="word", font=("Segoe UI", 13), state="disabled")
        self.read_body.grid(row=2, column=0, padx=14, pady=(0, 14), sticky="nsew")

        if self.inbox_messages:
            self._render_inbox_list()
        elif self.mail_cfg.get("email"):
            self.fetch_inbox()

    def fetch_inbox(self) -> None:
        if not self.mail_cfg.get("email") or not self.mail_cfg.get("password"):
            messagebox.showwarning("Account Required", "Please configure your email and App Password first.")
            self.show_view("setup")
            return

        self.fetch_btn.configure(state="disabled", text="Syncing...")
        self.inbox_status.configure(text="Connecting to IMAP server...")

        def worker():
            try:
                ctx = ssl.create_default_context()
                host = self.mail_cfg["imap_host"]
                port = int(self.mail_cfg["imap_port"])
                with imaplib.IMAP4_SSL(host, port, ssl_context=ctx, timeout=20) as mail:
                    mail.login(self.mail_cfg["email"], self.mail_cfg["password"])
                    mail.select("INBOX")
                    _, search_data = mail.search(None, "ALL")
                    all_ids = search_data[0].split()
                    latest_ids = list(reversed(all_ids[-15:]))

                    fetched = []
                    for msg_id in latest_ids:
                        _, msg_data = mail.fetch(msg_id, "(RFC822)")
                        raw_bytes = msg_data[0][1]
                        parsed = email.message_from_bytes(raw_bytes)
                        body, atts = extract_body_and_attachments(parsed)
                        fetched.append(
                            {
                                "subject": decode_mime_words(parsed.get("Subject")) or "(No Subject)",
                                "from": decode_mime_words(parsed.get("From")) or "Unknown Sender",
                                "date": parsed.get("Date") or "",
                                "body": body,
                                "attachments": atts,
                            }
                        )
                self.after(0, lambda: self._on_inbox_loaded(fetched, None))
            except Exception as err:
                self.after(0, lambda e=str(err): self._on_inbox_loaded([], e))

        threading.Thread(target=worker, daemon=True).start()

    def _on_inbox_loaded(self, messages: list[dict], error: str | None) -> None:
        if not self.winfo_exists():
            return
        self.fetch_btn.configure(state="normal", text="↻ Refresh Inbox")
        if error:
            self.inbox_status.configure(text="Inbox Sync Failed")
            messagebox.showerror("IMAP Error", f"Could not fetch emails:\n{error}")
            return

        self.inbox_messages = messages
        self.inbox_status.configure(text=f"Inbox ({len(messages)} recent messages)")
        self._render_inbox_list()

    def _render_inbox_list(self) -> None:
        for w in self.msg_list_scroll.winfo_children():
            w.destroy()

        if not self.inbox_messages:
            ctk.CTkLabel(self.msg_list_scroll, text="Inbox is empty.", text_color="gray65").grid(
                row=0, column=0, pady=30
            )
            return

        for idx, item in enumerate(self.inbox_messages):
            card = ctk.CTkFrame(self.msg_list_scroll, corner_radius=8, fg_color=("gray88", "gray20"))
            card.grid(row=idx, column=0, sticky="ew", padx=4, pady=4)
            card.grid_columnconfigure(0, weight=1)

            sender_short = item["from"].split("<")[0].strip().strip('"') or item["from"]
            subj_short = item["subject"][:38] + ("..." if len(item["subject"]) > 38 else "")

            l1 = ctk.CTkLabel(card, text=sender_short, font=("Segoe UI", 13, "bold"), anchor="w")
            l1.grid(row=0, column=0, padx=10, pady=(6, 0), sticky="ew")

            l2 = ctk.CTkLabel(card, text=subj_short, font=("Segoe UI", 12), text_color="gray70", anchor="w")
            l2.grid(row=1, column=0, padx=10, pady=(0, 6), sticky="ew")

            for widget in (card, l1, l2):
                widget.bind("<Button-1>", lambda _, m=item: self._display_email(m))

    def _display_email(self, item: dict) -> None:
        self.read_subj.configure(text=item["subject"])
        att_line = f"\nAttachments: {', '.join(item['attachments'])}" if item["attachments"] else ""
        self.read_meta.configure(text=f"From: {item['from']}\nDate: {item['date']}{att_line}")

        self.read_body.configure(state="normal")
        self.read_body.delete("1.0", "end")
        self.read_body.insert("1.0", item["body"])
        self.read_body.configure(state="disabled")

    # =========================================================================
    # VIEW 2: COMPOSE & SEND EMAIL (SMTP + ATTACHMENTS)
    # =========================================================================
    def _build_compose_view(self) -> None:
        card = ctk.CTkFrame(self.main_area, corner_radius=12)
        card.grid(row=0, column=0, sticky="nsew")
        card.grid_columnconfigure(1, weight=1)
        card.grid_rowconfigure(4, weight=1)

        ctk.CTkLabel(card, text="New Email", font=("Segoe UI", 18, "bold")).grid(
            row=0, column=0, columnspan=3, padx=16, pady=(14, 10), sticky="w"
        )

        # Recipient Row + Contacts Dropdown
        ctk.CTkLabel(card, text="To:", font=("Segoe UI", 13, "bold")).grid(
            row=1, column=0, padx=(16, 8), pady=6, sticky="w"
        )
        self.to_entry = ctk.CTkEntry(card, placeholder_text="recipient@example.com", height=34)
        self.to_entry.grid(row=1, column=1, padx=4, pady=6, sticky="ew")

        contact_names = ["Pick Contact..."] + sorted(self.contacts.keys())
        self.contact_picker = ctk.CTkOptionMenu(
            card, values=contact_names, width=165, command=self._insert_contact_email
        )
        self.contact_picker.grid(row=1, column=2, padx=(6, 16), pady=6)

        # Subject Row
        ctk.CTkLabel(card, text="Subject:", font=("Segoe UI", 13, "bold")).grid(
            row=2, column=0, padx=(16, 8), pady=6, sticky="w"
        )
        self.subj_entry = ctk.CTkEntry(card, placeholder_text="Email subject...", height=34)
        self.subj_entry.grid(row=2, column=1, columnspan=2, padx=(4, 16), pady=6, sticky="ew")

        # Attachments Bar
        att_bar = ctk.CTkFrame(card, fg_color="transparent")
        att_bar.grid(row=3, column=0, columnspan=3, padx=16, pady=4, sticky="ew")
        att_bar.grid_columnconfigure(1, weight=1)

        ctk.CTkButton(att_bar, text="📎 Attach File", width=115, command=self._add_attachment).grid(
            row=0, column=0, sticky="w"
        )
        self.att_lbl = ctk.CTkLabel(att_bar, text="", font=("Segoe UI", 12), text_color="gray70", anchor="w")
        self.att_lbl.grid(row=0, column=1, padx=10, sticky="ew")

        ctk.CTkButton(
            att_bar,
            text="Clear",
            width=60,
            fg_color="gray35",
            hover_color="gray25",
            command=self._clear_attachments,
        ).grid(row=0, column=2, sticky="e")

        self._refresh_attachment_label()

        # Body Box
        self.compose_body = ctk.CTkTextbox(card, wrap="word", font=("Segoe UI", 13))
        self.compose_body.grid(row=4, column=0, columnspan=3, padx=16, pady=(6, 10), sticky="nsew")

        # Send Button Row
        self.send_btn = ctk.CTkButton(
            card,
            text="Send Email",
            width=140,
            height=36,
            fg_color="#2b8a3e",
            hover_color="#237032",
            command=self.send_email,
        )
        self.send_btn.grid(row=5, column=2, padx=16, pady=(0, 14), sticky="e")

    def _insert_contact_email(self, choice: str) -> None:
        if choice in self.contacts:
            self.to_entry.delete(0, "end")
            self.to_entry.insert(0, self.contacts[choice])

    def _add_attachment(self) -> None:
        paths = filedialog.askopenfilenames(title="Select Files to Attach")
        for p in paths:
            resolved = Path(p).resolve()
            if resolved not in self.attachments:
                self.attachments.append(resolved)
        self._refresh_attachment_label()

    def _clear_attachments(self) -> None:
        self.attachments.clear()
        self._refresh_attachment_label()

    def _refresh_attachment_label(self) -> None:
        if not self.attachments:
            self.att_lbl.configure(text="No files attached")
        else:
            names = ", ".join(p.name for p in self.attachments)
            self.att_lbl.configure(text=f"Attached ({len(self.attachments)}): {names}")

    def send_email(self) -> None:
        if not self.mail_cfg.get("email") or not self.mail_cfg.get("password"):
            messagebox.showwarning("Account Required", "Please configure your email and App Password first.")
            self.show_view("setup")
            return

        recipient = self.to_entry.get().strip()
        subject = self.subj_entry.get().strip()
        body = self.compose_body.get("1.0", "end-1c")

        if not recipient:
            messagebox.showwarning("Missing Recipient", "Please enter a recipient email address.")
            return

        msg = EmailMessage()
        msg["From"] = self.mail_cfg["email"]
        msg["To"] = recipient
        msg["Subject"] = subject or "(No Subject)"
        msg.set_content(body)

        for file_path in self.attachments:
            if not file_path.is_file():
                continue
            ctype, _ = mimetypes.guess_type(str(file_path))
            maintype, subtype = (ctype or "application/octet-stream").split("/", 1)
            msg.add_attachment(
                file_path.read_bytes(),
                maintype=maintype,
                subtype=subtype,
                filename=file_path.name,
            )

        self.send_btn.configure(state="disabled", text="Sending...")

        def worker():
            try:
                ctx = ssl.create_default_context()
                host = self.mail_cfg["smtp_host"]
                port = int(self.mail_cfg["smtp_port"])
                if port == 465:
                    with smtplib.SMTP_SSL(host, port, context=ctx, timeout=20) as smtp:
                        smtp.login(self.mail_cfg["email"], self.mail_cfg["password"])
                        smtp.send_message(msg)
                else:
                    with smtplib.SMTP(host, port, timeout=20) as smtp:
                        smtp.starttls(context=ctx)
                        smtp.login(self.mail_cfg["email"], self.mail_cfg["password"])
                        smtp.send_message(msg)
                self.after(0, lambda: self._on_send_complete(None))
            except Exception as err:
                self.after(0, lambda e=str(err): self._on_send_complete(e))

        threading.Thread(target=worker, daemon=True).start()

    def _on_send_complete(self, error: str | None) -> None:
        if not self.winfo_exists():
            return
        self.send_btn.configure(state="normal", text="Send Email")
        if error:
            messagebox.showerror("Send Failed", f"Could not send email:\n{error}")
            return

        send_notification("Email Sent", f"Your email to {self.to_entry.get().strip()} was sent.")
        self.to_entry.delete(0, "end")
        self.subj_entry.delete(0, "end")
        self.compose_body.delete("1.0", "end")
        self._clear_attachments()

    # =========================================================================
    # VIEW 3: CONTACTS BOOK
    # =========================================================================
    def _build_contacts_view(self) -> None:
        card = ctk.CTkFrame(self.main_area, corner_radius=12)
        card.grid(row=0, column=0, sticky="nsew")
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(card, text="Contacts Book", font=("Segoe UI", 18, "bold")).grid(
            row=0, column=0, padx=16, pady=(14, 8), sticky="w"
        )

        add_row = ctk.CTkFrame(card, fg_color="transparent")
        add_row.grid(row=1, column=0, padx=16, pady=6, sticky="ew")
        add_row.grid_columnconfigure(1, weight=1)

        self.c_name_entry = ctk.CTkEntry(add_row, placeholder_text="Contact Name", width=180)
        self.c_name_entry.grid(row=0, column=0, padx=(0, 6))

        self.c_email_entry = ctk.CTkEntry(add_row, placeholder_text="email@example.com")
        self.c_email_entry.grid(row=0, column=1, padx=6, sticky="ew")

        ctk.CTkButton(add_row, text="+ Add Contact", width=115, command=self._add_contact).grid(
            row=0, column=2, padx=(6, 0)
        )

        self.contacts_scroll = ctk.CTkScrollableFrame(card)
        self.contacts_scroll.grid(row=2, column=0, padx=16, pady=(8, 16), sticky="nsew")
        self.contacts_scroll.grid_columnconfigure(0, weight=1)

        self._render_contacts()

    def _add_contact(self) -> None:
        name = self.c_name_entry.get().strip()
        addr = self.c_email_entry.get().strip()
        if not name or "@" not in addr:
            messagebox.showwarning("Invalid Contact", "Enter a name and valid email address.")
            return
        self.contacts[name] = addr
        CONTACTS_FILE.write_text(json.dumps(self.contacts, indent=2), encoding="utf-8")
        self.c_name_entry.delete(0, "end")
        self.c_email_entry.delete(0, "end")
        self._render_contacts()

    def _delete_contact(self, name: str) -> None:
        if name in self.contacts:
            del self.contacts[name]
            CONTACTS_FILE.write_text(json.dumps(self.contacts, indent=2), encoding="utf-8")
            self._render_contacts()

    def _render_contacts(self) -> None:
        for w in self.contacts_scroll.winfo_children():
            w.destroy()

        if not self.contacts:
            ctk.CTkLabel(self.contacts_scroll, text="No saved contacts yet.", text_color="gray65").grid(
                row=0, column=0, pady=24
            )
            return

        for idx, (name, addr) in enumerate(sorted(self.contacts.items())):
            row = ctk.CTkFrame(self.contacts_scroll, corner_radius=8)
            row.grid(row=idx, column=0, sticky="ew", padx=4, pady=4)
            row.grid_columnconfigure(0, weight=1)

            ctk.CTkLabel(row, text=f"{name}  —  {addr}", font=("Segoe UI", 13)).grid(
                row=0, column=0, padx=12, pady=8, sticky="w"
            )
            ctk.CTkButton(
                row,
                text="Email",
                width=70,
                height=26,
                command=lambda e=addr: self._compose_to_address(e),
            ).grid(row=0, column=1, padx=4, pady=6)

            ctk.CTkButton(
                row,
                text="✕",
                width=32,
                height=26,
                fg_color="#c92a2a",
                hover_color="#a61e1e",
                command=lambda n=name: self._delete_contact(n),
            ).grid(row=0, column=2, padx=(0, 8), pady=6)

    def _compose_to_address(self, addr: str) -> None:
        self.show_view("compose")
        self.to_entry.insert(0, addr)

    # =========================================================================
    # VIEW 4: ACCOUNT SETUP (SMTP / IMAP)
    # =========================================================================
    def _build_setup_view(self) -> None:
        card = ctk.CTkFrame(self.main_area, corner_radius=12)
        card.grid(row=0, column=0, sticky="nsew")
        card.grid_columnconfigure(1, weight=1)

        # Header Row with "? Password Help" and "Open Webmail" buttons
        header_row = ctk.CTkFrame(card, fg_color="transparent")
        header_row.grid(row=0, column=0, columnspan=2, padx=18, pady=(16, 4), sticky="ew")
        header_row.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(header_row, text="Email Account Setup", font=("Segoe UI", 18, "bold")).grid(
            row=0, column=0, sticky="w"
        )

        ctk.CTkButton(
            header_row,
            text="? App Password Help",
            width=155,
            height=30,
            fg_color="gray35",
            hover_color="gray25",
            command=self._show_password_help,
        ).grid(row=0, column=1, padx=(0, 8))

        self.webmail_btn = ctk.CTkButton(
            header_row,
            text="Open Gmail ↗",
            width=130,
            height=30,
            command=self._open_selected_webmail,
        )
        self.webmail_btn.grid(row=0, column=2)

        ctk.CTkLabel(
            card,
            text="Use a generated App Password (not your regular login password) to connect PyOS Mail.",
            text_color="gray70",
            font=("Segoe UI", 12),
        ).grid(row=1, column=0, columnspan=2, padx=18, pady=(0, 12), sticky="w")

        ctk.CTkLabel(card, text="Provider Preset:").grid(row=2, column=0, padx=18, pady=6, sticky="w")
        self.preset_menu = ctk.CTkOptionMenu(
            card, values=list(PROVIDER_PRESETS.keys()), command=self._apply_preset
        )
        self.preset_menu.grid(row=2, column=1, padx=18, pady=6, sticky="ew")

        # Match the dropdown to the currently saved SMTP server if present
        saved_smtp = self.mail_cfg.get("smtp_host", "https://gmail.com")
        for label, info in PROVIDER_PRESETS.items():
            if info["smtp_host"] == saved_smtp:
                self.preset_menu.set(label)
                break

        self.email_entry = ctk.CTkEntry(card, placeholder_text="you@gmail.com")
        self.pass_entry = ctk.CTkEntry(card, placeholder_text="16-character App Password", show="•")
        self.smtp_host_entry = ctk.CTkEntry(card, placeholder_text="https://gmail.com")
        self.smtp_port_entry = ctk.CTkEntry(card, placeholder_text="587")
        self.imap_host_entry = ctk.CTkEntry(card, placeholder_text="https://gmail.com")
        self.imap_port_entry = ctk.CTkEntry(card, placeholder_text="993")

        fields = [
            ("Email Address:", self.email_entry, self.mail_cfg.get("email", "")),
            ("App Password:", self.pass_entry, self.mail_cfg.get("password", "")),
            ("SMTP Server:", self.smtp_host_entry, self.mail_cfg.get("smtp_host", "https://gmail.com")),
            ("SMTP Port:", self.smtp_port_entry, str(self.mail_cfg.get("smtp_port", 587))),
            ("IMAP Server:", self.imap_host_entry, self.mail_cfg.get("imap_host", "https://gmail.com")),
            ("IMAP Port:", self.imap_port_entry, str(self.mail_cfg.get("imap_port", 993))),
        ]

        for idx, (label, entry, val) in enumerate(fields, start=3):
            ctk.CTkLabel(card, text=label).grid(row=idx, column=0, padx=18, pady=5, sticky="w")
            entry.insert(0, val)
            entry.grid(row=idx, column=1, padx=18, pady=5, sticky="ew")

        ctk.CTkButton(
            card,
            text="Save Account Settings",
            fg_color="#2b8a3e",
            hover_color="#237032",
            command=self._save_account_settings,
        ).grid(row=9, column=1, padx=18, pady=16, sticky="e")

        self._update_webmail_button_label()

    def _update_webmail_button_label(self) -> None:
        provider_short = self.preset_menu.get().split(" (")[0].split(" /")[0]
        self.webmail_btn.configure(text=f"Open {provider_short} ↗")

    def _apply_preset(self, choice: str) -> None:
        preset = PROVIDER_PRESETS[choice]
        for entry, val in [
            (self.smtp_host_entry, preset["smtp_host"]),
            (self.smtp_port_entry, str(preset["smtp_port"])),
            (self.imap_host_entry, preset["imap_host"]),
            (self.imap_port_entry, str(preset["imap_port"])),
        ]:
            entry.delete(0, "end")
            entry.insert(0, val)
        self._update_webmail_button_label()

    def _open_selected_webmail(self) -> None:
        preset = PROVIDER_PRESETS.get(self.preset_menu.get())
        if preset:
            self._open_in_pyos_browser(preset["web_url"])

    def _open_in_pyos_browser(self, url: str) -> None:
        if not PYOS_BROWSER.is_file():
            messagebox.showerror(
                "Browser Unavailable",
                f"Could not find PyOS Browser at:\n{PYOS_BROWSER}",
                parent=self,
            )
            return

        try:
            subprocess.Popen(
                [sys.executable, str(PYOS_BROWSER), url],
                cwd=str(APPS_DIR),
            )
        except OSError as err:
            messagebox.showerror(
                "Browser Unavailable",
                f"Could not open PyOS Browser:\n{err}",
                parent=self,
            )

    def _show_password_help(self) -> None:
        choice = self.preset_menu.get()
        preset = PROVIDER_PRESETS[choice]
        provider_name = choice.split(" (")[0].split(" /")[0]

        explanation = (
            "Why doesn't my regular password work?\n"
            "Email providers block normal passwords in third-party desktop apps to protect your account.\n\n"
            "How to create an App Password:\n"
            f"1. Open your {provider_name} Account Security settings.\n"
            "2. Turn on 2-Step Verification (Two-Factor Authentication).\n"
            "3. Open 'App Passwords', name it 'PyOS Mail', and generate a 16-character code.\n"
            "4. Paste that 16-character code into the App Password box here.\n\n"
            f"Would you like to open the {provider_name} App Password page in your browser now?"
        )
        if messagebox.askyesno("How App Passwords Work", explanation, parent=self):
            self._open_in_pyos_browser(preset["help_url"])


    @staticmethod
    def _clean_host(raw: str) -> str:
        """Extracts just the bare domain name even if a full URL was pasted."""
        cleaned = raw.strip()
        if "://" in cleaned:
            parsed = urlsplit(cleaned)
            return (parsed.hostname or parsed.netloc or "").strip()
        return cleaned.split("/")[0].split(":")[0].strip()

    def _save_account_settings(self) -> None:
        addr = self.email_entry.get().strip()
        pw = self.pass_entry.get().strip().replace(" ", "")
        smtp_host = self._clean_host(self.smtp_host_entry.get())
        imap_host = self._clean_host(self.imap_host_entry.get())

        if not addr or not pw or not smtp_host or not imap_host:
            messagebox.showwarning("Missing Info", "Please fill in your email, App Password, SMTP server, and IMAP server.")
            return

        self.mail_cfg = {
            "email": addr,
            "password": pw,
            "smtp_host": smtp_host,
            "smtp_port": int(self.smtp_port_entry.get().strip() or 587),
            "imap_host": imap_host,
            "imap_port": int(self.imap_port_entry.get().strip() or 993),
        }
        MAIL_CONFIG_FILE.write_text(json.dumps(self.mail_cfg, indent=2), encoding="utf-8")
        self.acct_badge.configure(text=addr)
        send_notification("Email Settings Saved", "Your email account settings were saved.")
        self.show_view("inbox")


if __name__ == "__main__":
    att_arg = sys.argv[1] if len(sys.argv) > 1 else None
    app = PyOSMailApp(initial_attachment=att_arg)
    app.mainloop()

