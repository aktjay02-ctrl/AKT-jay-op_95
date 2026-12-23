"""Scripts ko start/stop/monitor karta hai aur unke logs rakhta hai."""
import json
import logging
import os
import signal
import subprocess
import sys
import threading
import time

import config
from logger import LOG_DIR, redact

log = logging.getLogger("runner")

PROJECTS = os.path.join(config.DATA_DIR, "projects")
PACKAGES = os.path.join(config.DATA_DIR, "packages")
SCRIPT_LOGS = os.path.join(LOG_DIR, "scripts")
STATE = os.path.join(config.DATA_DIR, "running.json")
for folder in (PROJECTS, PACKAGES, SCRIPT_LOGS):
    os.makedirs(folder, exist_ok=True)

procs = {}  # name -> {proc, started, restarts, chat}
lock = threading.RLock()
stopping = False  # shutdown ke time monitor state na badle
notify = lambda chat, text: None  # bot.py set karta hai


def path_of(name):
    return os.path.join(PROJECTS, name)


def log_path(name):
    return os.path.join(SCRIPT_LOGS, name + ".log")


def files():
    return sorted(os.listdir(PROJECTS))


def child_env():
    env = {k: v for k, v in os.environ.items() if k not in ("BOT_TOKEN", "OWNER_ID")}
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONPATH"] = PACKAGES
    return env


def _write_log(name, text):
    path = log_path(name)
    if os.path.exists(path) and os.path.getsize(path) > 1_000_000:
        os.replace(path, path + ".1")
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {redact(text.rstrip())}\n")


def tail(name, lines=30):
    try:
        with open(log_path(name), encoding="utf-8", errors="replace") as handle:
            return "".join(handle.readlines()[-lines:])
    except FileNotFoundError:
        return ""


def _pump(name, proc):
    for raw in iter(lambda: proc.stdout.readline(4096), b""):
        _write_log(name, raw.decode("utf-8", "replace"))
    proc.stdout.close()


def _save_state():
    data = {name: item["chat"] for name, item in procs.items()}
    with open(STATE, "w", encoding="utf-8") as handle:
        json.dump(data, handle)


def start(name, chat, restarts=0):
    with lock:
        if not os.path.isfile(path_of(name)):
            return "❌ File nahi mili"
        if name in procs:
            return "⚠️ Pehle se chal raha hai"
        if len(procs) >= config.MAX_RUNNING:
            return f"⚠️ Limit: ek saath {config.MAX_RUNNING} scripts"
        command = ["node"] if name.endswith(".js") else [sys.executable]
        try:
            proc = subprocess.Popen(
                command + [path_of(name)], cwd=PROJECTS, env=child_env(),
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        except OSError as exc:
            log.exception("Start fail: %s", name)
            return f"❌ Start fail: {exc}"
        procs[name] = {"proc": proc, "started": time.time(), "restarts": restarts, "chat": chat}
        _write_log(name, f"===== START pid={proc.pid} =====")
        threading.Thread(target=_pump, args=(name, proc), daemon=True, name=f"log-{name}").start()
        _save_state()
        log.info("Started %s pid=%s", name, proc.pid)
        return f"▶️ {name} start ho gaya (PID {proc.pid})"


def _kill(proc):
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            return
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            continue
    proc.wait()


def stop(name):
    with lock:
        item = procs.pop(name, None)
        if not item:
            return "⚠️ Chal nahi raha"
        _kill(item["proc"])
        _write_log(name, "===== STOPPED =====")
        _save_state()
        log.info("Stopped %s", name)
        return f"⏹ {name} band ho gaya"


def shutdown():
    """Deploy/restart par processes band karo, par state rakho taaki wapas chalein."""
    global stopping
    with lock:
        stopping = True
        for item in procs.values():
            _kill(item["proc"])


def restore():
    try:
        with open(STATE, encoding="utf-8") as handle:
            saved = json.load(handle)
    except (FileNotFoundError, ValueError):
        return
    for name, chat in saved.items():
        log.info("Restore %s: %s", name, start(name, chat))


def check():
    """Crash pakdo, limit tak auto-restart karo."""
    with lock:
        if stopping:
            return
        for name, item in list(procs.items()):
            code = item["proc"].poll()
            if code is None:
                continue
            procs.pop(name)
            _save_state()
            _write_log(name, f"===== EXIT code={code} =====")
            log.warning("%s exit code=%s", name, code)
            if code == 0:
                notify(item["chat"], f"✅ {name} poora ho gaya")
                continue
            # 10 minute se zyada chala ho to restart count reset
            count = 0 if time.time() - item["started"] > 600 else item["restarts"]
            notify(item["chat"], f"💥 {name} crash (code {code})\n\n{tail(name, 15)}")
            if count < config.MAX_RESTARTS:
                notify(item["chat"], f"🔁 Restart {count + 1}/{config.MAX_RESTARTS}\n"
                       + start(name, item["chat"], count + 1))
            else:
                notify(item["chat"], f"🛑 {name}: baar baar crash, ab restart nahi hoga")


def monitor():
    while True:
        try:
            check()
        except Exception:
            log.exception("Monitor error")
        time.sleep(3)
