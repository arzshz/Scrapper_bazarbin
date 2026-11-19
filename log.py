import logging

import requests
import telebot

from secret import (
    PROXY_SERVER,
    PROXY_PORT,
    TELEGRAM_BOT_TOKEN,
    LOG_CHANNEL_ID,
    TOKEN_LOGGING,
)

logger = logging.getLogger(__name__)

_logging_bot = None
_bot_username = None
_proxy_configured = False


def _proxy_url():
    if PROXY_SERVER and PROXY_PORT:
        return f"socks5h://{PROXY_SERVER}:{PROXY_PORT}"
    return None


def _configure_proxy():
    global _proxy_configured
    if _proxy_configured:
        return
    proxy_url = _proxy_url()
    if proxy_url:
        telebot.apihelper.proxy = {"http": proxy_url, "https": proxy_url}
    _proxy_configured = True


def _get_logging_bot():
    global _logging_bot
    if _logging_bot is None:
        _configure_proxy()
        _logging_bot = telebot.TeleBot(TOKEN_LOGGING)
    return _logging_bot


def get_bot_username(proxies=None):
    global _bot_username
    if _bot_username is not None:
        return _bot_username

    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getMe"
        proxy_url = _proxy_url()
        if proxies is None and proxy_url:
            proxies = {"http": proxy_url, "https": proxy_url}
        response = requests.get(url, proxies=proxies, timeout=10)
        data = response.json()
        if data.get("ok"):
            _bot_username = data["result"]["username"]
        return _bot_username
    except Exception as e:
        logger.warning("Exception in get_bot_username: %s", e)
        return None


def add_log(the_error, is_scraper=None):
    """Send one message to the log channel. Never raises into the caller."""
    try:
        prefix = "" if is_scraper else f"{get_bot_username()} - "
        _get_logging_bot().send_message(LOG_CHANNEL_ID, f"{prefix}{the_error}")
    except Exception as e:
        logger.warning("Could not write to the log channel: %s", e)
