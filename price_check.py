"""Compare a forwarded channel post with its corrected MongoDB document.

The archive is sometimes corrected after the channel post is published (for
example USDT or gold prices are fixed by hand). The forwarded Telegram post
then still shows the old numbers, so the bot sends a follow-up message that
contains only the corrected USDT and/or gold block.
"""

import threading

from get_text_from_db import get_gold_section, get_usdt_section
from modify.db_data import get_data

# A USDT correction is sent only when more than this many ask/bid values differ.
USDT_MISMATCH_LIMIT = 3
# Any wrong gold price is enough to send a correction.
GOLD_MISMATCH_LIMIT = 1

GOLD_ITEMS = (
    "18_karat_gold",
    "new_coin",
    "old_coin",
    "half_coin",
    "quarter_coin",
)

# Bidirectional marks sometimes wrap prices in channel posts.
BIDI_MARKS = dict.fromkeys(
    map(
        ord, "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\ufeff"
    ),
    None,
)

# db_data keeps the current post in a module-level variable while parsing.
_DATA_LOCK = threading.Lock()


def _number(value):
    """Return a float for a price-like value, or None when it is unusable."""
    if isinstance(value, dict):
        value = value.get("price")
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)

    text = (
        str(value)
        .translate(BIDI_MARKS)
        .replace(",", "")
        .replace("$", "")
        .replace("€", "")
        .replace("%", "")
        .strip()
    )
    if not text or text == "خطا":
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _has_prices(table):
    """True when a gold table contains at least one usable price."""
    if not isinstance(table, dict):
        return False
    return any(_number(value) is not None for value in table.values())


def _table(gold_prices):
    """Pick the gold table (tala.ir, estjt.ir, ...) with real prices."""
    if not isinstance(gold_prices, dict):
        return {}

    candidates = []
    for key in ("tala.ir", "estjt.ir"):
        table = gold_prices.get(key)
        if isinstance(table, dict) and table:
            candidates.append(table)
    candidates += [
        table
        for key, table in gold_prices.items()
        if key not in ("tala.ir", "estjt.ir") and isinstance(table, dict) and table
    ]

    for table in candidates:
        if _has_prices(table):
            return table
    return candidates[0] if candidates else {}


def _parse_post(post_text):
    if not post_text:
        return {}
    try:
        with _DATA_LOCK:
            return get_data(post_text)
    except Exception:
        return {}


def compare_usdt(db_usdt, post_usdt):
    """Count ask/bid values that differ between the database and the post."""
    if not isinstance(db_usdt, dict) or not isinstance(post_usdt, dict):
        return 0

    mismatches = 0
    for venue, entry in post_usdt.items():
        if venue == "median" or not isinstance(entry, dict):
            continue
        db_entry = db_usdt.get(venue)
        if not isinstance(db_entry, dict):
            continue

        post_ask = _number(entry.get("ask"))
        post_bid = _number(entry.get("bid"))
        db_ask = _number(db_entry.get("ask"))
        db_bid = _number(db_entry.get("bid"))
        if None in (post_ask, post_bid, db_ask, db_bid):
            continue

        # Older records stored the columns in the opposite order, so compare
        # as an unordered pair and never report a pure swap as a correction.
        post_pair = sorted((post_ask, post_bid))
        db_pair = sorted((db_ask, db_bid))
        mismatches += sum(1 for a, b in zip(post_pair, db_pair) if a != b)
    return mismatches


def _gold_values(doc):
    table = _table(doc.get("gold_prices"))
    stocks = doc.get("stocks") if isinstance(doc.get("stocks"), dict) else {}

    values = {key: _number(table.get(key)) for key in GOLD_ITEMS}
    values["ounce"] = _number(stocks.get("xauusd")) or _number(table.get("ounce"))
    values["silver"] = (
        _number(stocks.get("xagusd"))
        or _number(table.get("silver_ounce"))
        or _number(table.get("xagusd"))
    )
    return values


def _display_million(value):
    """Compare gold the way it is displayed (million toman, 3 decimals)."""
    if value is None:
        return None
    if value < 1000:  # already in million toman
        return round(value, 3)
    return int(value / 1000) / 1000


def compare_gold(db_doc, post_doc):
    """Count gold prices that differ between the database and the post."""
    db_values = _gold_values(db_doc)
    post_values = _gold_values(post_doc)

    mismatches = 0
    for key in ("ounce", "silver"):
        db_price, post_price = db_values[key], post_values[key]
        if db_price is None or post_price is None:
            continue
        if int(db_price) != int(post_price):
            mismatches += 1

    for key in GOLD_ITEMS:
        db_price, post_price = db_values[key], post_values[key]
        if db_price is None or post_price is None:
            continue
        if _display_million(db_price) != _display_million(post_price):
            mismatches += 1

    return mismatches


def build_correction(db_doc, post_text):
    """Return the corrected USDT/gold blocks for a forwarded post, if any.

    Each selected block contains every row of that section (all exchanges and
    the median for USDT, every gold item for gold), not just the values that
    were wrong.
    """
    if not isinstance(db_doc, dict):
        return ""

    post_doc = _parse_post(post_text)
    if not post_doc:
        return ""

    currency = db_doc.get("currency_rates")
    currency = currency if isinstance(currency, dict) else {}
    db_usdt = currency.get("usdt")
    db_usdt = db_usdt if isinstance(db_usdt, dict) else {}

    post_currency = post_doc.get("currency_rates")
    post_currency = post_currency if isinstance(post_currency, dict) else {}
    post_usdt = post_currency.get("usdt")
    post_usdt = post_usdt if isinstance(post_usdt, dict) else {}

    sections = []

    if compare_usdt(db_usdt, post_usdt) > USDT_MISMATCH_LIMIT:
        usdt_text = get_usdt_section(db_usdt)
        if usdt_text:
            sections.append(usdt_text)

    if compare_gold(db_doc, post_doc) >= GOLD_MISMATCH_LIMIT:
        stocks = db_doc.get("stocks")
        stocks = stocks if isinstance(stocks, dict) else {}
        gold_text = get_gold_section(db_doc.get("gold_prices"), stocks, db_usdt)
        if gold_text:
            sections.append(gold_text)

    return "\n\n\n".join(sections)
