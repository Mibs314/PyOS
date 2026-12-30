# PyOS

A self-contained, desktop-style Python environment built with **CustomTkinter**. PyOS provides a unified hub with local account security, live theming, desktop wallpapers, a bottom application dock, cross-process notifications, and an integrated suite of everyday utilities.

---

## Features

* **Local Account Security:** Salted PBKDF2-HMAC-SHA256 password hashing (`users.json`), brute-force login lockout, and configurable inactivity auto-lock.
* **Customizable Desktop Hub:**
  * Live **Dark / Light / System** appearance mode syncing across open apps.
  * Custom desktop **Wallpapers** and hex **Accent Colors**.
  * Auto-generated rounded app icons with support for custom `.png` icons (`icons/`).
* **Smart App Launcher & Taskbar:**
  * Automatically detects GUI vs. CLI Python scripts (`apps/`).
  * Bottom taskbar showing active apps with hover tooltips, one-click window focus, and process termination.
  * Built-in **+ Add App** importer to install external `.py` scripts.
* **Cross-Process Notification System:** Floating toast banners (`notifications.json`) with toggleable sound alerts.
* **Built-In Auto-Updater (Windows & macOS):** Checks GitHub Releases for newer versions of `PyOS.exe` (Windows), `PyOS.app` (macOS), and default `apps.zip`—automatically downloading, swapping, and relaunching PyOS while preserving user accounts, custom apps, icons, and settings.


### Included Default Apps (`apps/`)
* **Notes:** Rich text/code editor with a saved notes sidebar, word counter, and File Manager integration.
* **File Manager:** Multi-pane browser with thumbnail image previews, file creation templates, and direct launching into PyOS Photos and Notes.
* **Image Viewer (PyOS Photos):** Gallery viewer with zoom, rotation, grayscale/blur filters, and export.
* **Mail:** Full SMTP/IMAP email client with an inbox reader, contacts book, and file attachments.
* **System Monitor / Task Manager:** Real-time CPU, RAM, and disk usage meters with active task management.
* **Control Panel (Settings):** Central configuration for appearance mode, auto-lock timeout, notification chimes, and account passwords.
* **App Store:** Browse featured Python libraries, search PyPI, and manage packages inside your Python environment.
* **Everyday Tools:** Browser, Chatbot, Calculator, Timer/Stopwatch, and Terminal.

---

## Installation & Quick Start

### Option 1: Windows (No Python Required — `PyOS_Portable.zip`)
1. Go to the [Releases](https://github.com) page and download **`PyOS_Portable.zip`**.
2. **Extract the entire `.zip` archive** (`Right-click -> Extract All...`) to a folder on your PC (such as `Desktop` or `Documents`).
   > **Important:** Do not run `PyOS.exe` directly from inside the unextracted `.zip` preview, or Windows will prevent PyOS from saving your user account and settings.
3. Open the extracted `PyOS_Portable` folder and double-click **`PyOS.exe`**.
   *(If Windows SmartScreen displays a prompt for an unrecognized app, click **More info -> Run anyway**.)*
4. Create a local username and password on the first-time setup screen, then sign in.

### Option 2: macOS (`PyOS-macOS.zip` or Running from Source)
1. **Using the Prebuilt App (`PyOS-macOS.zip`):**
   * Download **`PyOS-macOS.zip`** from the [Releases](https://github.com) page and extract it in Finder.
   * Make sure **Python 3.10+** (with Tkinter) and the required packages (`pip3 install customtkinter pillow psutil`) are installed so child apps can launch.
   * **Right-click (or Control-click) `PyOS.app` -> Open -> Open** on first launch to approve macOS Gatekeeper.
   * To update later, click the version badge in the top bar—PyOS will automatically download, replace, and relaunch `PyOS.app` alongside any updated default apps.
2. **Running from Source:**
   ```bash
   git clone https://github.com
   cd PyOS
   pip3 install customtkinter pillow psutil
   python3 main.py
   ```

## Project Structure

```text
PyOS/
├── main.py                # Main PyOS Hub, authentication, taskbar, and auto-updater
├── pyos.ico               # Application icon
├── apps/                  # Installed Python applications
│   ├── _notify.py         # Shared cross-process notification helper
│   ├── _theme_sync.py     # Shared live Dark/Light theme synchronization helper
│   ├── app_store.py
│   ├── file_manager.py
│   ├── image_viewer.py
│   ├── messages.py
│   ├── notes.py
│   ├── settings.py
│   └── ...
└── icons/                 # Custom user-assigned PNG app icons (auto-created)
```

*(Local user files such as `users.json`, `settings.json`, `mail_config.json`, `notes/`, and `wallpapers/` are created automatically at runtime and excluded from version control.)*

---

## Building `PyOS.exe` from Source (Windows)

To compile your own standalone executable with PyInstaller:

```powershell
pip install pyinstaller customtkinter pillow psutil
python -m PyInstaller --clean -y --onefile --noconsole --icon pyos.ico --add-data "pyos.ico;." --collect-all customtkinter --collect-all PIL --name PyOS main.py
```

The compiled executable will be created at `dist\PyOS.exe`.
