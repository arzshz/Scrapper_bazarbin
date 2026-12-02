"""Compare a forwarded channel post with its corrected MongoDB document.

The archive is sometimes corrected after the channel post is published (for
example USDT or gold prices are fixed by hand). The forwarded Telegram post
then still shows the old numbers, so the bot sends a follow-up message that
contains only the corrected USDT and/or gold block.
"""

import statistics
import threading

from get_text_from_db import (
    _usdt_display_pair,
    _usdt_is_legacy,
    get_gold_section,
    get_usdt_section,
)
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


def _positive_number(value):
    """Return a usable price, treating zero and negatives as missing.

    Some archived records store 0 for an unknown gold price, and the channel
    post renders those as "خطا". They must not count as a real price.
    """
    number = _number(value)
    return number if number is not None and number > 0 else None


def _has_prices(table):
    """True when a gold table contains at least one usable price."""
    if not isinstance(table, dict):
        return False
    return any(_positive_number(value) is not None for value in table.values())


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
    """Count ask/bid values that differ between the database and the post.

    The channel normally lists ask then bid, but some venues occasionally
    publish the pair in the opposite order, and older text imports stored the
    channel columns swapped. Compare the sorted pair so column order never
    counts as a correction, while still counting each wrong price once.
    """
    if not isinstance(db_usdt, dict) or not isinstance(post_usdt, dict):
        return 0

    mismatches = 0
    for venue, entry in post_usdt.items():
        if venue == "median" or not isinstance(entry, dict):
            continue
        db_entry = db_usdt.get(venue)
        if not isinstance(db_entry, dict):
            continue

        db_values = sorted(
            value
            for value in (_number(db_entry.get("ask")), _number(db_entry.get("bid")))
            if value is not None
        )
        if not db_values:
            continue
        post_values = sorted(
            value
            for value in (_number(entry.get("ask")), _number(entry.get("bid")))
            if value is not None
        )

        # A venue has at most two prices (ask and bid). A missing/error post
        # value ("خطا") is wrong when the database has a corrected value.
        differing = sum(a != b for a, b in zip(db_values, post_values))
        differing += abs(len(db_values) - len(post_values))
        mismatches += min(differing, 2)
    return mismatches


def _gold_values(doc):
    table = _table(doc.get("gold_prices"))
    stocks = doc.get("stocks") if isinstance(doc.get("stocks"), dict) else {}

    values = {key: _positive_number(table.get(key)) for key in GOLD_ITEMS}
    values["ounce"] = _positive_number(stocks.get("xauusd")) or _positive_number(
        table.get("ounce")
    )
    values["silver"] = (
        _positive_number(stocks.get("xagusd"))
        or _positive_number(table.get("silver_ounce"))
        or _positive_number(table.get("xagusd"))
    )
    return values


def _display_million(value):
    """Compare gold the way it is displayed (million toman, 3 decimals).

    Stored prices are absolute toman (for example 1,815,000,000), while the
    channel post shows million toman (1815.0). Gold coins can be worth more
    than 1000 million, so use a toman-scale threshold instead of assuming
    that any value below 1000 is already in million.
    """
    if value is None:
        return None
    if value < 1_000_000:  # already in million toman
        return round(value, 3)
    return int(value / 1000) / 1000


def _gold_present(doc, key):
    """Whether a document actually lists a gold item.

    This distinguishes an item that the channel post omitted (nothing to
    correct) from one that it listed as "خطا" (a value to correct).
    """
    if not isinstance(doc, dict):
        return False
    table = _table(doc.get("gold_prices"))
    stocks = doc.get("stocks") if isinstance(doc.get("stocks"), dict) else {}

    if key == "ounce":
        return "xauusd" in stocks or "ounce" in table
    if key == "silver":
        return "xagusd" in stocks or "silver_ounce" in table or "xagusd" in table
    return key in table


def compare_gold(db_doc, post_doc):
    """Count gold prices that differ between the database and the post."""
    db_values = _gold_values(db_doc)
    post_values = _gold_values(post_doc)

    def wrong(key, normalize):
        db_price = db_values[key]
        if db_price is None:
            # There is no corrected value to send.
            return False
        if not _gold_present(post_doc, key):
            # The channel post never listed this item.
            return False
        post_price = post_values[key]
        if post_price is None:
            # The channel post listed the item as "خطا".
            return True
        return normalize(db_price) != normalize(post_price)

    mismatches = 0
    for key in ("ounce", "silver"):
        if wrong(key, int):
            mismatches += 1

    for key in GOLD_ITEMS:
        if wrong(key, _display_million):
            mismatches += 1

    return mismatches


def usdt_extrema(usdt):
    """Return emoji marks for the lowest ask and the highest bid.

    ``{"venue": {"before": "✴️", "after": "❇️"}}``. Ties keep the first
    venue, matching the channel's own calculation. Values use the same
    ask/bid orientation as the rendered rows, so legacy swapped documents
    mark the venue the channel actually marked.
    """
    legacy = _usdt_is_legacy(usdt)

    venues = []
    for key, entry in usdt.items():
        if key in ("median", "median_price") or not isinstance(entry, dict):
            continue
        ask, bid = _usdt_display_pair(entry, legacy)
        venues.append((key, _number(ask), _number(bid)))

    min_ask_key = None
    min_ask_value = None
    max_bid_key = None
    max_bid_value = None
    for key, ask, bid in venues:
        if ask is not None and (min_ask_value is None or ask < min_ask_value):
            min_ask_key = key
            min_ask_value = ask
        if bid is not None and (max_bid_value is None or bid > max_bid_value):
            max_bid_key = key
            max_bid_value = bid

    marks = {}
    if min_ask_key is not None:
        marks.setdefault(min_ask_key, {})["before"] = "✴️"
    if max_bid_key is not None:
        marks.setdefault(max_bid_key, {})["after"] = "❇️"
    return marks


def usdt_median(usdt):
    """Median of every numeric ask and bid price in the USDT section.

    Prices are positive, so round half up to an integer, matching the way the
    channel prints its median line.
    """
    values = []
    for key, entry in usdt.items():
        if key in ("median", "median_price") or not isinstance(entry, dict):
            continue
        for field in ("ask", "bid"):
            value = _number(entry.get(field))
            if value is not None:
                values.append(value)
    if not values:
        return None
    return int(statistics.median(values) + 0.5)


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
        usdt_text = get_usdt_section(
            db_usdt,
            median_price=usdt_median(db_usdt),
            emoji_map=usdt_extrema(db_usdt),
        )
        if usdt_text:
            sections.append(usdt_text)

    if compare_gold(db_doc, post_doc) >= GOLD_MISMATCH_LIMIT:
        stocks = db_doc.get("stocks")
        stocks = stocks if isinstance(stocks, dict) else {}
        gold_text = get_gold_section(db_doc.get("gold_prices"), stocks, db_usdt)
        if gold_text:
            sections.append(gold_text)

    return "\n\n\n".join(sections)
