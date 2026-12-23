"""Chhota Telegram Bot API client, sirf Python standard library."""
import json
import logging
import time
import urllib.error
import urllib.request
import uuid

import config

log = logging.getLogger("api")


class TelegramError(Exception):
    def __init__(self, message, code=0):
        super().__init__(message)
        self.code = code


def _open(request, timeout):
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            body = json.load(exc)
        except ValueError:
            body = {}
        raise TelegramError(body.get("description", str(exc)), exc.code) from None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise TelegramError(f"Network error: {exc}") from None


def call(method, http_timeout=30, **params):
    request = urllib.request.Request(
        f"{config.API_BASE}/bot{config.BOT_TOKEN}/{method}",
        data=json.dumps(params).encode(),
        headers={"Content-Type": "application/json"},
    )
    return _open(request, http_timeout)["result"]


def poll(offset):
    """Long polling: Telegram 30s wait karta hai, socket 40s."""
    return call("getUpdates", http_timeout=40, offset=offset, timeout=30)


def send(chat_id, text, buttons=None):
    """Message bhejo. Fail ho to log karo, bot band na ho."""
    params = {"chat_id": chat_id, "text": text[-4000:]}
    if buttons:
        params["reply_markup"] = {"inline_keyboard": buttons}
    for _ in range(2):
        try:
            return call("sendMessage", **params)
        except TelegramError as exc:
            log.warning("sendMessage fail: %s", exc)
            if exc.code != 429:
                break
            time.sleep(3)


def send_file(chat_id, filename, content):
    boundary = uuid.uuid4().hex
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat_id}\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"{filename}\"\r\n"
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode() + content + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(
        f"{config.API_BASE}/bot{config.BOT_TOKEN}/sendDocument",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    return _open(request, 60)["result"]


def download(file_id, limit):
    info = call("getFile", file_id=file_id)
    url = f"{config.API_BASE}/file/bot{config.BOT_TOKEN}/{info['file_path']}"
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read(limit + 1)
    except (urllib.error.URLError, OSError) as exc:
        raise TelegramError(f"Download fail: {exc}") from None
    if len(data) > limit:
        raise TelegramError("File bahut badi hai")
    return data
