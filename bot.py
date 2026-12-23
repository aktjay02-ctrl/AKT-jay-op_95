"""Telegram Hosting Bot: .py / .js upload karo, run karo, logs dekho."""
import json
import logging
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

import config
import logger

logger.setup()

import runner
import telegram_api as tg

log = logging.getLogger("bot")
audit = logging.getLogger("audit")

USERS_FILE = os.path.join(config.DATA_DIR, "users.json")
NAME_RE = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,39}\.(py|js)$")
PKG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-\[\]]*([=<>~!]=?[A-Za-z0-9_.]+)?$")
STARTED = time.time()

HELP = """🤖 Hosting Bot

.py ya .js file bhejo, phir:
/list - files aur buttons
/run file - start
/stop file - band
/restart file - restart
/logs file [lines] - script logs
/getlog file - log file download
/delete file - hatao
/status - server status
/id - aapka Telegram ID

Sirf owner:
/install package - pip install
/adduser id, /removeuser id, /users
/botlogs [bot|error|audit]"""


def load_users():
    try:
        with open(USERS_FILE, encoding="utf-8") as handle:
            return set(json.load(handle))
    except (FileNotFoundError, ValueError):
        return set()


def save_users(users):
    with open(USERS_FILE, "w", encoding="utf-8") as handle:
        json.dump(sorted(users), handle)


def is_owner(uid):
    return config.OWNER_ID != 0 and uid == config.OWNER_ID


def allowed(uid):
    return is_owner(uid) or uid in load_users()


def buttons_for(name):
    pairs = [("▶️", "run"), ("⏹", "stop"), ("🔁", "restart"), ("📜", "logs"), ("🗑", "delete")]
    return [[{"text": icon, "callback_data": f"{cmd}:{name}"} for icon, cmd in pairs]]


def install(chat, package):
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", "--upgrade", "--target", runner.PACKAGES, package],
            capture_output=True, text=True, timeout=300, env=runner.child_env(),
        )
        output = logger.redact(result.stdout + result.stderr)
        log.info("pip install %s exit=%s\n%s", package, result.returncode, output)
        mark = "✅" if result.returncode == 0 else "❌"
        tg.send(chat, f"{mark} {package}\n{output[-1500:]}")
    except subprocess.TimeoutExpired:
        tg.send(chat, "❌ Install timeout (5 min)")


def script_command(cmd, args, chat):
    if not args:
        return tg.send(chat, f"Use: /{cmd} filename.py")
    name = args[0]
    if not NAME_RE.match(name) or name not in runner.files():
        return tg.send(chat, "❌ File nahi mili. /list dekho")
    if cmd == "run":
        tg.send(chat, runner.start(name, chat))
    elif cmd == "stop":
        tg.send(chat, runner.stop(name))
    elif cmd == "restart":
        runner.stop(name)
        tg.send(chat, runner.start(name, chat))
    elif cmd == "logs":
        lines = int(args[1]) if len(args) > 1 and args[1].isdigit() else 30
        tg.send(chat, runner.tail(name, max(1, min(lines, 200))) or "Log khali hai")
    elif cmd == "getlog":
        if os.path.exists(runner.log_path(name)):
            with open(runner.log_path(name), "rb") as handle:
                tg.send_file(chat, name + ".log", handle.read())
        else:
            tg.send(chat, "Log khali hai")
    elif cmd == "delete":
        runner.stop(name)
        os.remove(runner.path_of(name))
        for path in (runner.log_path(name), runner.log_path(name) + ".1"):
            if os.path.exists(path):
                os.remove(path)
        tg.send(chat, f"🗑 {name} delete ho gaya")


def command(uid, chat, text):
    parts = text.split()
    cmd, args = parts[0].lstrip("/").split("@")[0].lower(), parts[1:]
    audit.info("user=%s cmd=%s args=%s", uid, cmd, args)

    if cmd in ("start", "help"):
        tg.send(chat, HELP)
    elif cmd == "id":
        tg.send(chat, f"Aapka ID: {uid}")
    elif cmd == "list":
        if not runner.files():
            return tg.send(chat, "Koi file nahi. .py ya .js bhejo")
        for name in runner.files():
            state = "🟢 chal raha" if name in runner.procs else "⚪ band"
            tg.send(chat, f"{name} - {state}", buttons_for(name))
    elif cmd in ("run", "stop", "restart", "logs", "getlog", "delete"):
        script_command(cmd, args, chat)
    elif cmd == "status":
        disk = shutil.disk_usage(config.DATA_DIR)
        running = "\n".join(
            f"• {n} (PID {i['proc'].pid}, {int(time.time() - i['started'])}s)"
            for n, i in list(runner.procs.items())
        ) or "kuch nahi"
        tg.send(chat, f"Uptime: {int(time.time() - STARTED)}s\nFiles: {len(runner.files())}\n"
                      f"Disk free: {disk.free // 2**20} MB\nRunning:\n{running}")
    elif cmd in ("install", "adduser", "removeuser", "users", "botlogs"):
        if not is_owner(uid):
            return tg.send(chat, "⛔ Sirf owner")
        owner_command(cmd, args, chat)
    else:
        tg.send(chat, "Unknown command. /help")


def owner_command(cmd, args, chat):
    users = load_users()
    if cmd == "users":
        tg.send(chat, "Users: " + (", ".join(map(str, sorted(users))) or "koi nahi"))
    elif cmd == "botlogs":
        kind = args[0] if args and args[0] in ("bot", "error", "audit") else "bot"
        path = os.path.join(logger.LOG_DIR, kind + ".log")
        with open(path, "rb") as handle:
            data = handle.read()
        if data:
            tg.send_file(chat, kind + ".log", data)
        else:
            tg.send(chat, "Log khali hai")
    elif not args:
        tg.send(chat, f"Use: /{cmd} value")
    elif cmd == "install":
        if not PKG_RE.match(args[0]):
            return tg.send(chat, "❌ Package naam galat hai")
        tg.send(chat, f"⏳ Installing {args[0]}...")
        threading.Thread(target=install, args=(chat, args[0]), daemon=True).start()
    elif args[0].isdigit():
        uid = int(args[0])
        users.add(uid) if cmd == "adduser" else users.discard(uid)
        save_users(users)
        tg.send(chat, "✅ Ho gaya")
    else:
        tg.send(chat, "❌ Numeric ID do")


def upload(uid, chat, document):
    name = document.get("file_name", "")
    if not NAME_RE.match(name):
        return tg.send(chat, "❌ Sirf .py / .js; naam me sirf letters, numbers, _ - . (max 40)")
    limit = config.MAX_FILE_KB * 1024
    if document.get("file_size", 0) > limit:
        return tg.send(chat, f"❌ Max {config.MAX_FILE_KB} KB")
    data = tg.download(document["file_id"], limit)
    was_running = name in runner.procs
    with open(runner.path_of(name), "wb") as handle:
        handle.write(data)
    audit.info("user=%s upload=%s bytes=%s", uid, name, len(data))
    note = "\nPurana version chal raha hai, 🔁 dabao" if was_running else ""
    tg.send(chat, f"✅ {name} save ho gaya{note}", buttons_for(name))


def handle(update):
    query = update.get("callback_query")
    message = query["message"] if query else update.get("message")
    if not message:
        return
    uid = (query or message)["from"]["id"]
    chat = message["chat"]["id"]
    if query:
        tg.call("answerCallbackQuery", callback_query_id=query["id"])
    # Logs me secrets ho sakte hain, isliye sirf private chat
    if message["chat"].get("type") != "private":
        return
    text = message.get("text", "")
    if not allowed(uid):
        audit.warning("DENIED user=%s", uid)
        return tg.send(chat, f"⛔ Access nahi hai. Aapka ID: {uid}")
    if query:
        cmd, _, name = query.get("data", "").partition(":")
        command(uid, chat, f"/{cmd} {name}")
    elif "document" in message:
        upload(uid, chat, message["document"])
    elif text.startswith("/"):
        command(uid, chat, text)


def main():
    if not config.BOT_TOKEN:
        raise SystemExit("BOT_TOKEN set karo (env variable ya config.py)")
    if not config.OWNER_ID:
        log.warning("OWNER_ID set nahi hai. Bot ko /start bhejo, ID milegi, phir set karo.")

    def on_exit(*_):
        log.info("Shutdown signal")
        runner.shutdown()
        sys.exit(0)

    signal.signal(signal.SIGTERM, on_exit)
    signal.signal(signal.SIGINT, on_exit)

    runner.notify = tg.send
    runner.restore()
    threading.Thread(target=runner.monitor, daemon=True, name="monitor").start()
    log.info("Bot started")

    offset = 0
    while True:
        try:
            updates = tg.poll(offset)
        except tg.TelegramError as exc:
            if exc.code in (401, 404):
                raise SystemExit("BOT_TOKEN galat hai")
            log.error("Polling error: %s", exc)
            time.sleep(5)
            continue
        for update in updates:
            offset = update["update_id"] + 1
            try:
                handle(update)
            except Exception as exc:
                log.exception("Update %s fail", update["update_id"])
                chat = (update.get("message") or {}).get("chat", {})
                if chat.get("type") == "private" and allowed(chat.get("id")):
                    tg.send(chat["id"], logger.redact(f"❌ Error: {exc}"))


if __name__ == "__main__":
    main()
