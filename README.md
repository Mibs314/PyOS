# PyOS

A self-contained, desktop-style Python environment built with **CustomTkinter** for Windows, macOS, and Linux.

## What's New in v1.1.6

- **Zero-Setup Portable Runtimes:** Both `PyOS_Portable.zip` (Windows) and `PyOS-macOS.zip` (macOS) bundle their own standalone Python runtime and dependencies—no pre-installed Python or `pip` setup required.
- **Ctrl+K / Cmd+K Quick Search:** Instantly filter installed apps by name or GUI/CLI mode and press `Enter` to launch the top match.
- **New Built-In Apps:**
  - **PyOS Calendar (`calendar_app.py`):** Monthly grid with daily event scheduling and toast alerts.
  - **PyOS Snake (`snake.py`):** Classic arcade Snake with speed presets and persistent high scores.
  - **Multi-Tab AI Chat (`chatbot.py`):** Switch between the offline Ragebait Chatbot and a free, keyless AI assistant tab.
  - **Hardened Pynternet (`browser.py`):** HTTPS security indicator, scheme filtering, external browser pop-out, and cross-platform embedded browsing (`tkwebview` on Windows, `tkinterweb` on macOS/Linux).
- **One-Click Cross-Platform Auto-Updater:** Updates `PyOS.exe` or `PyOS.app`, syncs default apps (`apps.zip`) and the macOS `runtime/`, and preserves user accounts, settings, icons, and custom apps.

## Quick Start

### Windows (`PyOS_Portable.zip`)
1. Download **`PyOS_Portable.zip`** from the **Releases** page and extract the entire archive (`Right-click -> Extract All...`).
2. Open the extracted `PyOS_Portable` folder and double-click **`PyOS.exe`** *(click **More info -> Run anyway** if SmartScreen prompts)*.
3. Create a local username and password on first launch.

### macOS (`PyOS-macOS.zip`)
1. Download **`PyOS-macOS.zip`** from the **Releases** page and extract it in Finder.
2. Move the entire **`PyOS_macOS`** folder (keeping `PyOS.app`, `apps/`, and `runtime/` together) into `/Applications`.
3. Clear the download quarantine flag once in Terminal and launch:
   ```bash
   xattr -cr /Applications/PyOS_macOS && open /Applications/PyOS_macOS/PyOS.app
   ```

### Running from Source
```bash
git clone https://github.com/Mibs314/PyOS
cd PyOS
pip install -r requirements.txt
python main.py
```
