"""Rotating logs: bot.log (sab), error.log (errors), audit.log (kisne kya kiya)."""
import logging
import os
import sys
from logging.handlers import RotatingFileHandler

import config

LOG_DIR = os.path.join(config.DATA_DIR, "logs")


def redact(text):
    """Bot token kabhi log ya chat me na jaye."""
    if config.BOT_TOKEN:
        text = text.replace(config.BOT_TOKEN, "<BOT_TOKEN>")
    return text


class RedactingFormatter(logging.Formatter):
    def format(self, record):
        return redact(super().format(record))


def _file(name, level=logging.DEBUG):
    handler = RotatingFileHandler(
        os.path.join(LOG_DIR, name), maxBytes=1_000_000, backupCount=5, encoding="utf-8"
    )
    handler.setLevel(level)
    handler.setFormatter(RedactingFormatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(threadName)s | %(message)s"
    ))
    return handler


def setup():
    os.makedirs(LOG_DIR, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(getattr(logging, config.LOG_LEVEL, logging.INFO))
    console = logging.StreamHandler(sys.stdout)  # Railway "Deploy Logs" me dikhta hai
    console.setFormatter(RedactingFormatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"))
    for handler in (console, _file("bot.log"), _file("error.log", logging.ERROR)):
        root.addHandler(handler)
    logging.getLogger("audit").addHandler(_file("audit.log"))
