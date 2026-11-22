"""Zentrale Konfiguration, geladen aus der .env-Datei."""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on", "ja")


PC_URL = os.getenv(
    "PC_URL",
    "https://www.pokemoncenter.com/de-de/category/trading-card-game"
    "?category=elite-trainer-box%2Ctins",
)
# Startwert fuer das Pruefintervall. In der Weboberflaeche aenderbar - der dort
# gesetzte Wert liegt in der Datenbank und hat Vorrang (siehe db.check_interval).
CHECK_INTERVAL_SECONDS = int(os.getenv("CHECK_INTERVAL_SECONDS", "90"))
# Grenzen fuer das im Frontend einstellbare Intervall.
# Unter ~30 s wird man vom Bot-Schutz sehr schnell ausgesperrt.
INTERVAL_MIN_SECONDS = int(os.getenv("INTERVAL_MIN_SECONDS", "30"))
INTERVAL_MAX_SECONDS = int(os.getenv("INTERVAL_MAX_SECONDS", "86400"))
HEADLESS = _bool("HEADLESS", False)
# Fenster aus dem sichtbaren Bereich schieben (laeuft weiter, stoert aber nicht).
BROWSER_OFFSCREEN = _bool("BROWSER_OFFSCREEN", False)

# Secrets aus der Umgebung nehmen statt sie dort zu lassen: sonst erbt sie der Browser
# (Chromium laeuft mit fremden Seiten-Skripten und ohne Sandbox).
TELEGRAM_BOT_TOKEN = os.environ.pop("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.pop("TELEGRAM_CHAT_ID", "").strip()
ZENTRALE_TOKEN = os.environ.pop("ZENTRALE_TOKEN", "").strip()
NOTIFY_ON = {
    x.strip().lower()
    for x in os.getenv("NOTIFY_ON", "new,restock").split(",")
    if x.strip()
}

# Drop-Alarm: benachrichtigen, wenn Warteschlange/Captcha erkannt wird.
QUEUE_ALERT = _bool("QUEUE_ALERT", True)
# Waehrend eine Queue ansteht, fruehestens alle X Minuten erneut alarmieren.
QUEUE_ALERT_COOLDOWN_MINUTES = int(os.getenv("QUEUE_ALERT_COOLDOWN_MINUTES", "30"))
# Auffangnetz: Wenn die Seite X Minuten am Stueck nicht normal erreichbar ist
# (blocked/error/leer), ebenfalls alarmieren - auch ohne erkannte Queue.
# Genau das passiert bei einem Drop, wenn der Bot-Schutz komplett dicht macht.
UNREACHABLE_ALERT_AFTER_MINUTES = int(
    os.getenv("UNREACHABLE_ALERT_AFTER_MINUTES", "20"))

# Diagnose: HTML + Screenshot jeder fehlgeschlagenen Pruefung speichern,
# damit man hinterher sieht, was wirklich auf der Seite stand.
SAVE_DIAGNOSTICS = _bool("SAVE_DIAGNOSTICS", True)
DIAG_KEEP = int(os.getenv("DIAG_KEEP", "20"))

WEB_HOST = os.getenv("WEB_HOST", "127.0.0.1")
WEB_PORT = int(os.getenv("WEB_PORT", "8080"))

# Schreibbare Daten (DB, Browser-Profil, Diagnose). Standard: Projektordner.
DATA_DIR = Path(os.getenv("PCALERTS_DATA_DIR", str(BASE_DIR)))
DB_PATH = DATA_DIR / "pcalerts.db"
PROFILE_DIR = DATA_DIR / ".pw-profile"
DIAG_DIR = DATA_DIR / ".pw-diag"

TELEGRAM_ENABLED = bool(TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID)
