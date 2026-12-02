from datetime import datetime as dt
from datetime import timedelta, timezone

import jdatetime
import re
import telebot
from pymongo import ASCENDING, MongoClient
from telebot import types

from get_text_from_db import get_text
from log import add_log
from parsers import parse_date_and_time, tehran_tz, english_to_persian
from price_check import build_correction
from secret import *

# Telegram's "Markdown"/"MarkdownV2" parsers reject ordinary text containing
# underscores, e.g. the signature "@bazar_bin" or plain URLs such as
# "USDT_IRT" ("can't parse entities: Can't find end of the entity"). The
# project also uses the short "md" name. All of them are accepted here and
# rendered as Telegram text_link entities, which look identical to Markdown
# links but cannot fail on underscores.
MARKDOWN_PARSE_MODES = {"md", "Markdown", "MarkdownV2"}
MARKDOWN_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")


def _utf16_len(text):
    """Telegram entity offsets/lengths are counted in UTF-16 code units."""
    return len(text.encode("utf-16-le")) // 2


def markdown_to_entities(text):
    """Turn "[label](url)" into plain text plus Telegram text_link entities."""
    parts, entities, position, offset = [], [], 0, 0

    for match in MARKDOWN_LINK_RE.finditer(text):
        plain = text[position : match.start()]
        parts.append(plain)
        offset += _utf16_len(plain)

        label, url = match.group(1), match.group(2)
        parts.append(label)
        entities.append(
            types.MessageEntity(
                type="text_link",
                offset=offset,
                length=_utf16_len(label),
                url=url,
            )
        )
        offset += _utf16_len(label)
        position = match.end()

    parts.append(text[position:])
    return "".join(parts), entities


def forwarded_post_text(sent_message):
    """Return a forwarded post's text with its [label](url) links restored.

    Telegram stores Markdown links as text_link entities, so message.text only
    contains the labels. Restoring them lets the post parser recognise venues.
    """
    text = getattr(sent_message, "text", None)
    entities = getattr(sent_message, "entities", None)
    if not text:
        # Channel posts may be photo captions instead of plain text.
        text = getattr(sent_message, "caption", None) or ""
        entities = getattr(sent_message, "caption_entities", None)
    entities = entities or []
    links = [
        entity
        for entity in entities
        if getattr(entity, "type", None) == "text_link" and getattr(entity, "url", None)
    ]
    if not links:
        return text

    units = text.encode("utf-16-le")
    # Work backwards so the earlier UTF-16 offsets stay valid.
    for entity in sorted(links, key=lambda item: item.offset, reverse=True):
        start = entity.offset * 2
        end = (entity.offset + entity.length) * 2
        label = units[start:end].decode("utf-16-le")
        replacement = f"[{label}]({entity.url})".encode("utf-16-le")
        units = units[:start] + replacement + units[end:]
    return units.decode("utf-16-le")


class BazarBinBot(telebot.TeleBot):
    """TeleBot that accepts the project's Markdown modes.

    Telegram's own Markdown parsers fail on underscores in normal text (for
    example "@bazar_bin"), so links are sent as text_link entities instead.
    The rendered message is the same, but sending never breaks.
    """

    def send_message(self, chat_id, text, parse_mode=None, **kwargs):
        if parse_mode in MARKDOWN_PARSE_MODES:
            text, entities = markdown_to_entities(text)
            if entities:
                kwargs["entities"] = entities
            parse_mode = None
        return super().send_message(chat_id, text, parse_mode=parse_mode, **kwargs)


bot = BazarBinBot(TELEGRAM_BOT_TOKEN)
mongo_client = MongoClient("mongodb://localhost:27017/")
db = mongo_client["bazarbin_data"]
collection = db["prices"]

# Keep the nearest-document lookup fast.
try:
    collection.create_index([("timestamp", ASCENDING)])
except Exception as e:
    print(f"Could not create timestamp index: {e}")

# Optional: shared chat-id recorder (pip install -e /path/to/bot_users_manager).
try:
    import users_manager

    users_manager.install(bot, bot_name="scrapper_bazarbin")  # telegram bots
except ImportError as e:
    print(
        "users_manager is not installed; user tracking is disabled. "
        f"Install it with: pip install -e /path/to/bot_users_manager ({e})"
    )

# Match a post in the same narrow window first, then fall back to the nearest
# post within MATCH_MAX_DISTANCE (the channel publishes roughly every 5 min).
MATCH_WINDOW = timedelta(minutes=2, seconds=30)
MATCH_MAX_DISTANCE = timedelta(minutes=10)

# ===== TELEGRAM BOT HANDLERS =====
@bot.message_handler(commands=["start"])
def send_welcome(message):
    welcome_text = """
..:: بات بازاربین ::..

با ارسال یک تاریخ یا ساعت، اطلاعات بازار در آن زمان را دریافت کنید.


راهنمای وارد کردن تاریخ و ساعت (فرمت های قابل قبول):
/input_help
    """
    bot.reply_to(message, welcome_text)


@bot.message_handler(commands=["input_help"])
def input_help_handler(message):
    help_message = """..::  راهنمای وارد کردن تاریخ و ساعت  ::..

- تاریخ شمسی و میلادی در فرمت های مختلف قابل قبول است.

- بین اجزای تاریخ امکان قرارگیری - یا / یا فاصله (space) وجود دارد. امکان اینکه چیزی قرار نگیرد هم وجود دارد.

- تاریخ بدون وارد کردن صفر ها هم ممکن است قابل قبول باشد.
   • مثلا ۱۴۰۴۱۱ قابل قبول است.
   • اما ۱۴۰۴۱۱۱ قابل قبول نیست چون امکان تشخیص اینکه ۱۱ فروردین است یا ۱ بهمن وجود ندارد.

- تاریخ را می توان به شکل وابسته به زمان حال وارد کرد.
   • بعنوان مثال برای یک سال و دو روز پیش بنویسید:
<blockquote>-1y-2d</blockquote>
   • بعنوان مثال برای ۱۱ ماه پیش بنویسید:
<blockquote>-1y+1m</blockquote>
   یا
<blockquote>-11m</blockquote>

- ساعت بر اساس منطقه زمانی ایران هست.

- بین اجزا ساعت امکان قرارگیری : یا فاصله (space) وجود دارد. امکان اینکه چیزی قرار نگیرد هم وجود دارد.

- ساعت را می توان به شکل وابسته به زمان حال وارد کرد.
   • بعنوان مثال برای دو ساعت قبل بنویسید:
<blockquote>-2h</blockquote>

- ۰ یا now به معنی «همین الان» است.

- فقط اطلاعات بعد از ۱۴۰۲/۰۱/۱۸ یا ۲۰۲۳/۰۴/۰۷ در دسترس هستند.
"""
    bot.send_message(message.chat.id, help_message, parse_mode="HTML")


@bot.message_handler(func=lambda message: True)
def handle_date_input(message):
    if not message.text:
        return

    chat_id = message.chat.id
    try:
        result = parse_date_and_time(message.text)

        gregorian_day = str(result)[:10]
        jalali_day = convert_to_jalali(str(result)) or gregorian_day
        input_time = str(result)[11:16]

        if result > dt.now(tehran_tz):
            txt = "پیشبینی اطلاعات بازار در آینده از عهده ما خارج است 🗿"
            bot.reply_to(message, txt)
            return
        else:
            greg = english_to_persian(gregorian_day).replace("-", "/")
            shamsi = english_to_persian(jalali_day).replace("-", "/")
            txt = f"✅ ساعت و تاریخ دریافت شدند.\nمیلادی: {greg}\nشمسی: {shamsi}\nساعت: {english_to_persian(input_time)}\n🔍 در تلاش برای یافتن اطلاعات بازار در تاریخ و ساعت مورد نظر هستیم ..."
            bot.reply_to(message, txt)

        # Get the closest message for that datetime
        msg = get_nearest_data(result)

        if msg and "message_id" in msg and CHANNEL_USERNAME:
            try:
                msg_id = int(msg["message_id"])
                sent = bot.forward_message(chat_id, _channel_chat_id(), msg_id)
            except Exception as e:
                add_log(f"Could not forward message {msg.get('message_id')}: {e}")
            else:
                # The database may have been corrected after the post was
                # published; send the fixed USDT/gold blocks right after it.
                correction = ""
                try:
                    correction = build_correction(msg, forwarded_post_text(sent))
                except Exception as e:
                    add_log(f"Price correction failed for message {msg_id}: {e}")
                if correction:
                    try:
                        bot.send_message(
                            chat_id,
                            correction,
                            parse_mode="Markdown",
                            disable_web_page_preview=True,
                        )
                    except Exception as e:
                        # The post itself was forwarded, so never turn a
                        # correction failure into a user-facing error.
                        add_log(
                            f"Could not send price correction for message {msg_id}: {e}"
                        )
                    else:
                        add_log(f"Sent price correction for message {msg_id}")
                return

        if msg:
            txt = get_text(msg)
            if not txt:
                txt = "📭 پیامی یافت نشد."
            else:
                txt += f"\n\n{to_jalali(_to_tehran(msg['timestamp']))}"
                username = str(CHANNEL_USERNAME or "").strip().lstrip("@")
                if username and not username.lstrip("-").isdigit():
                    txt += f"\n🆔 @{username}"
            bot.send_message(
                chat_id,
                txt,
                parse_mode="Markdown",
                disable_web_page_preview=True,
            )
        else:
            bot.reply_to(message, "📭 پیامی یافت نشد.")
    except ValueError as e:
        err = f"{str(e)}\nراهنمای وارد کردن تاریخ و ساعت (فرمت های قابل قبول):\n/input_help"
        bot.reply_to(message, err)
        add_log(
            f"ValueError in parse_date_and_time:\nMessage Text: {message.text}\n{str(e)}"
        )
    except Exception as e:
        error = f"❌ مشکلی پیش آمده:\n{str(e)}"
        bot.reply_to(message, error)
        add_log(error)


def _channel_chat_id():
    value = str(CHANNEL_USERNAME).strip().lstrip("@")
    # Numeric ids (e.g. -100...) must be passed as ints, not as @username.
    if value.lstrip("-").isdigit():
        return int(value)
    return f"@{value}"


def _as_utc(value: dt) -> dt:
    """Timestamps are stored as naive UTC by pymongo; normalize both shapes."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _to_tehran(value: dt) -> dt:
    return _as_utc(value).astimezone(tehran_tz)


def get_nearest_data(dt_object: dt, max_distance: timedelta = MATCH_MAX_DISTANCE):
    target = _as_utc(dt_object)
    target_naive = target.replace(tzinfo=None)

    start = target_naive - MATCH_WINDOW
    end = target_naive + MATCH_WINDOW
    docs = list(collection.find({"timestamp": {"$gte": start, "$lte": end}}))
    if docs:
        return min(docs, key=lambda doc: abs(_as_utc(doc["timestamp"]) - target))

    # Nothing in the tight window: take the closest document on either side,
    # but never return data older/newer than max_distance.
    candidates = []
    before = collection.find_one(
        {"timestamp": {"$lt": start}}, sort=[("timestamp", -1)]
    )
    after = collection.find_one({"timestamp": {"$gt": end}}, sort=[("timestamp", 1)])
    if before:
        candidates.append(before)
    if after:
        candidates.append(after)
    if not candidates:
        return None

    nearest = min(candidates, key=lambda doc: abs(_as_utc(doc["timestamp"]) - target))
    if abs(_as_utc(nearest["timestamp"]) - target) > max_distance:
        return None
    return nearest


def to_jalali(dt_object: dt) -> str:
    jalali_date = jdatetime.datetime.fromgregorian(datetime=dt_object)
    return jalali_date.strftime("%Y/%m/%d   %H:%M")


def convert_to_jalali(date_str):
    try:
        gregorian_dt = dt.strptime(date_str[:10], "%Y-%m-%d")
        jd = jdatetime.date.fromgregorian(date=gregorian_dt)
        return jd.strftime("%Y-%m-%d")
    except ValueError as e:
        error = f"Exception in convert_to_jalali:\n{e}"
        add_log(error)
        return None


if __name__ == "__main__":
    if PROXY_SERVER and PROXY_PORT:
        proxy_url = f"socks5h://{PROXY_SERVER}:{PROXY_PORT}"
        telebot.apihelper.proxy = {"http": proxy_url, "https": proxy_url}
    commands = [
        types.BotCommand(command="start", description="شروع"),
        types.BotCommand(
            command="input_help", description="راهنمای وارد کردن تاریخ و ساعت"
        ),
    ]
    bot.set_my_commands(commands)
    print("Bot is Polling ...")
    add_log(f"Bot Started at {dt.now(tehran_tz).strftime('%Y-%m-%d %H:%M:%S')}")
    bot.polling()
    add_log(f"Bot Stopped at {dt.now(tehran_tz).strftime('%Y-%m-%d %H:%M:%S')}")
