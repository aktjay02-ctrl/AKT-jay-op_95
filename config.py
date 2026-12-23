"""Settings. Har value env variable se aati hai; env khali ho to HARDCODED wali use hoti hai."""
import os

# ====== HARDCODE OPTION ======
# Sirf PRIVATE GitHub repo me bharein. Railway Variables use karna zyada safe hai.
HARDCODED_BOT_TOKEN = "9131022392:AAErVGT8e3ofGjpKF_ptgWIVuQWrmlbpdlQ"   # e.g. "123456789:AA...."
HARDCODED_OWNER_ID = 9179672129    # aapka numeric Telegram ID
# =============================


def _int(name, default):
    try:
        return int(os.getenv(name, "").strip() or default)
    except ValueError:
        raise SystemExit(f"{name} number hona chahiye")


BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip() or HARDCODED_BOT_TOKEN.strip()
OWNER_ID = _int("OWNER_ID", HARDCODED_OWNER_ID)
DATA_DIR = os.path.abspath(os.getenv("DATA_DIR", "data"))
API_BASE = os.getenv("TELEGRAM_API_BASE", "https://api.telegram.org").rstrip("/")
MAX_RUNNING = _int("MAX_RUNNING", 5)
MAX_FILE_KB = _int("MAX_FILE_KB", 1024)
MAX_RESTARTS = _int("MAX_RESTARTS", 3)
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
