import json
from pathlib import Path
import time
import uuid

PYOS_DIR = Path(__file__).resolve().parent.parent
NOTIFY_FILE = PYOS_DIR / "notifications.json"

def send_notification(title: str, message: str, duration_ms: int = 3500) -> None:
    """Queues a notification toast for the PyOS Hub to display."""
    queue: list[dict] = []
    if NOTIFY_FILE.exists():
        try:
            data = json.loads(NOTIFY_FILE.read_text(encoding="utf-8"))
            if isinstance(data, list):
                queue = data
        except (json.JSONDecodeError, OSError):
            queue = []

    queue.append(
        {
            "id": uuid.uuid4().hex,
            "title": title,
            "message": message,
            "duration_ms": duration_ms,
            "timestamp": time.time(),
        }
    )
    NOTIFY_FILE.write_text(json.dumps(queue, indent=2), encoding="utf-8")
