import re
from typing import Literal

lines = None

# Bidirectional control characters that Telegram posts sometimes contain
# (RLM/LRM etc.). They must be removed before parsing numbers.
BIDI_MARKS = dict.fromkeys(
    map(
        ord, "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\ufeff"
    ),
    None,
)

GOLD_KEYS = {
    "اونس طلا": "ounce",
    "مظنه بازار تهران": "tehran_market_price",
    "طلای 18 عیار": "18_karat_gold",
    "سکه قدیم": "old_coin",
    "سکه جدید": "new_coin",
    "نیم سکه": "half_coin",
    "ربع سکه": "quarter_coin",
    "اونس نقره": "silver_ounce",
}

COIN_KEYS = {
    "بیت‌کوین": "btc",
    "اتر": "eth",
    "بی‌ان‌بی": "bnb",
    "BNB": "bnb",
    "ماتیک": "pol",
    "فانتوم": "ftm",
    "مونرو": "xmr",
}

STOCK_KEYS = {
    "USOIL": "usoil",
    "UKOIL": "ukoil",
    "TTF1": "ttf1",
    "US10Y": "us10y",
    "SP500": "sp500",
    "DJI": "dji",
    "XAUUSD": "xauusd",
    "XAGUSD": "xagusd",
}


def _strip_bidi(text):
    return str(text).translate(BIDI_MARKS)


def _leading_label(text):
    """Return an uppercase label even when the post wraps it in a link."""
    cleaned = _strip_bidi(text).strip()
    return re.sub(r"^[\[\s]+", "", cleaned).upper()


def get_data(text):
    data_dict = get_data_dict()
    (
        s_usd,
        e_usd,
        s_usdt,
        e_usdt,
        s_gold,
        e_gold,
        s_gas,
        e_gas,
        s_crypto,
        e_crypto,
        s_stocks,
        e_stocks,
    ) = [None for _ in range(12)]

    global lines
    lines = text.split("\n")

    for idx, line in enumerate(lines):
        if "دلار (USD)" in line:
            s_usd = idx + 1
            data_dict["currency_rates"]["usd"] = {}
        elif "USDT (تتر)" in line:
            if s_usd is not None:
                e_usd = idx - 1
            s_usdt = idx + 1
        elif "طلا (GOLD)" in line:
            if s_usdt is not None:
                e_usdt = idx - 1
            s_gold = idx + 1
        elif "Ethereum Gas" in line or "Average Simple Transaction Fee" in line:
            if s_gold is not None:
                e_gold = idx - 1
            s_gas = idx + 1
        elif "رمز ارز (Cryptocurrency)" in line:
            if s_gas is not None:
                e_gas = idx - 1
            s_crypto = idx + 1
        elif "War Consequences" in line or "کالا و شاخص" in line:
            if s_crypto is not None:
                e_crypto = idx - 1
            s_stocks = idx + 1
        elif re.match(r"^\d{4}[/-]\d{1,2}[/-]\d{1,2}", line.strip()):
            if s_gas is not None and e_gas is None:
                e_gas = idx - 1
            if s_crypto is not None and e_crypto is None:
                e_crypto = idx - 1
            if s_stocks is not None:
                e_stocks = idx - 1

    # Close every section at the next section header, even when an optional
    # section (for example gold) is missing. Otherwise the section before the
    # gap is never filled: e.g. a post with USDT and no gold section used to
    # drop all USDT prices.
    def _next_start(current, candidates):
        later = [value for value in candidates if value is not None and value > current]
        return min(later) if later else None

    def _end_of(current, candidates):
        following = _next_start(current, candidates)
        return (following - 2) if following is not None else (len(lines) - 1)

    if s_usd is not None:
        e_usd = _end_of(s_usd, [s_usdt, s_gold, s_gas, s_crypto, s_stocks])
    if s_usdt is not None:
        e_usdt = _end_of(s_usdt, [s_gold, s_gas, s_crypto, s_stocks])
    if s_gold is not None:
        e_gold = _end_of(s_gold, [s_gas, s_crypto, s_stocks])
    if s_gas is not None:
        e_gas = _end_of(s_gas, [s_crypto, s_stocks])
    if s_crypto is not None:
        e_crypto = _end_of(s_crypto, [s_stocks])
    if s_stocks is not None and e_stocks is None:
        e_stocks = len(lines) - 1

    if s_usd is not None and e_usd is not None:
        data_dict = fill_usd(data_dict, s_usd, e_usd)

    if s_usdt is not None and e_usdt is not None:
        data_dict = fill_usdt(data_dict, s_usdt, e_usdt)

    if s_gold is not None and e_gold is not None:
        data_dict = fill_gold(data_dict, s_gold, e_gold)

    if s_gas is not None and e_gas is not None:
        data_dict = fill_gas(data_dict, s_gas, e_gas)

    if s_crypto is not None and e_crypto is not None:
        data_dict = fill_crypto(data_dict, s_crypto, e_crypto)

    if s_stocks is not None and e_stocks is not None:
        data_dict = fill_stocks(data_dict, s_stocks, e_stocks)

    return data_dict


def get_data_dict():
    return {
        "currency_rates": {
            "usdt": {
                "nobitex_150": {"ask": "", "bid": ""},
                "nobitex_5000": {"ask": "", "bid": ""},
                "wallex": {"ask": "", "bid": ""},
                "bitpin": {"ask": "", "bid": ""},
                "ramzinex": {"ask": "", "bid": ""},
            },
        },
        "gold_prices": {"tala.ir": {}},
        "crypto": {
            "eth_gas": [],
        },
        "stocks": {},
        "timestamp": None,
    }


def _link_map(line):
    """Return {venue: url} for links found in a USD line."""
    found = {}
    # Markdown-style links: "[سبزه](https://...)"
    for name, url in re.findall(r"\[([^\]]+)\]\((https?://[^)]+)\)", line):
        if "سبزه" in name:
            found["sabze"] = url
        elif "تهران" in name:
            found["tehran"] = url
    # Plain links used by newer posts: "سبزه (https://...)"
    for name, url in re.findall(r"(سبزه|تهران)\s*\((https?://[^)]+)\)", line):
        found.setdefault("sabze" if name == "سبزه" else "tehran", url)
    return found


def fill_usd(final_dict, start, end):
    usd = final_dict["currency_rates"]["usd"]
    for i in range(start, end + 1):
        line = lines[i]
        if "|" in line:
            parts = line.split("|")
            if len(parts) < 2:
                continue
            buy = to_int(parts[0].split(":")[-1].strip())
            sell = to_int(parts[1].strip())
            links = _link_map(line)

            if "فردایی" in line or "نقدی" in line:
                group = "fardayie" if "فردایی" in line else "naghdi"
                usd.setdefault(group, {})
                for ch in ("sabze", "tehran"):
                    entry = {"buy": buy, "sell": sell}
                    if ch in links:
                        entry["url"] = links[ch]
                    usd[group][ch] = entry
            elif "بن‌بست" in line or "بن بست" in line:
                usd.setdefault("bonbast", {"buy": buy, "sell": sell})
            elif "سبزه" in line or "تهران" in line:
                if "combination" not in usd:
                    entry = {"buy": buy, "sell": sell}
                    for ch, url in links.items():
                        entry[f"{ch}_url"] = url
                    usd["combination"] = entry
        elif line and "tgju" in line:
            usd.setdefault("tgju", {"price": to_int(line.split(":")[-1])})
    return final_dict


def fill_usdt(final_dict, start, end):
    usdt = final_dict["currency_rates"]["usdt"]

    # New header carries the median: "USDT (تتر): 270,262"
    header = lines[start - 1] if start > 0 else ""
    median_match = re.search(r":\s*([\d,\.]+)", header)
    if median_match:
        usdt["median"] = {"price": to_int(median_match.group(1))}

    for i in range(start, end + 1):
        line = lines[i].strip()
        if not line:
            continue

        match = re.search(r"\[(.*?)\]", line)
        if match:
            name = match.group(1).strip().lower()
        else:
            # Newer posts use plain links: "Nobitex (https://...): ..."
            plain = re.match(r"^\W*([^(]+?)\s*\(https?://", line)
            if plain:
                name = plain.group(1).strip().lower()
            else:
                # Forwarded posts may keep only the label: "Nobitex: ..."
                label = re.match(r"^\W*([^:]+?)\s*:", line)
                if not label:
                    continue
                name = label.group(1).strip().lower()
        # "Nobitex 150" and "Nobitex_150" address the same venue.
        name = re.sub(r"\s+", "_", name)
        parts = line.split("|")
        if len(parts) < 2:
            continue

        # Channel posts list the ask (sell) price first, then the bid.
        ask = to_int(
            parts[0].split(":")[-1].replace("✴️", "").replace("❇️", "").strip()
        )
        bid = to_int(parts[1].replace("✴️", "").replace("❇️", "").strip())

        entry = usdt.setdefault(name, {"ask": "", "bid": ""})
        entry["bid"] = bid
        entry["ask"] = ask

        for emoji in ("❇️", "✴️"):
            if emoji in line:
                after_colon = line[line.rfind(":") + 1 :]
                emoji_pos = after_colon.find(emoji)
                first_digit = re.search(r"\d", after_colon)
                entry["emoji"] = emoji
                entry["emoji_position"] = (
                    "before"
                    if first_digit and emoji_pos < first_digit.start()
                    else "after"
                )
                break
    return final_dict


def fill_gold(final_dict, start, end):
    header = lines[start - 1] if start > 0 else ""
    source = "estjt.ir" if "estjt" in header.lower() else "tala.ir"
    table = final_dict["gold_prices"].setdefault(source, {})

    for i in range(start, end + 1):
        line = lines[i]
        if not line.strip():
            continue
        for key, value in GOLD_KEYS.items():
            if key not in line:
                continue

            after = _strip_bidi(line.split(":")[-1])
            after = after.replace("$", "").replace("€", "").strip()
            entry = {}
            if "|" in after:
                price_text, bubble_text = after.split("|", 1)
                entry["price"] = to_int(price_text)
                bubble = to_int(bubble_text)
                if bubble != "خطا":
                    entry["bubble"] = bubble
            else:
                entry["price"] = to_int(after)

            table[value] = entry
            break
    return final_dict


def fill_gas(final_dict, start, end):
    crypto = final_dict["crypto"]
    crypto.setdefault("eth_gas", [])

    for i in range(start, end + 1):
        line = lines[i]
        if not line.strip():
            continue

        # Legacy Ethereum gas line: "[Etherscan](...): 0.125 | 0.105 | 0.115"
        if "|" in line:
            parts = [p.strip() for p in line.split("|")]
            if len(parts) < 3:
                continue
            prices = [parts[-3].split(":")[-1].strip(), parts[-2], parts[-1]]
            new_prices = []
            for price in prices:
                if price == "خطا":
                    new_prices.append(price)
                    continue
                try:
                    new_prices.append(float(_strip_bidi(price)))
                except ValueError:
                    new_prices.append("خطا")
            crypto["eth_gas"].extend(new_prices)
            continue

        # New fee lines: "BTC (https://blockchair.com/bitcoin): $0.34"
        stripped = _leading_label(line)
        if stripped.startswith("BTC"):
            key = "btc_fee"
        elif stripped.startswith("ETH"):
            key = "eth_fee"
        else:
            continue
        price = to_int(line.split(":")[-1])
        if price != "خطا":
            crypto[key] = {"price": price}

    return final_dict


def fill_crypto(final_dict, start, end):
    for i in range(start, end + 1):
        line = lines[i]
        for key, value in COIN_KEYS.items():
            if key in line:
                price = to_int(line.split(":")[-1])
                final_dict["crypto"][value] = {"price": price}
                break
    return final_dict


def fill_stocks(final_dict, start, end):
    stocks = final_dict.setdefault("stocks", {})

    for i in range(start, end + 1):
        stripped = _leading_label(lines[i])
        if not stripped:
            continue
        upper = stripped
        for label, key in STOCK_KEYS.items():
            if not upper.startswith(label):
                continue

            after = _strip_bidi(lines[i]).split(":")[-1]
            price_match = re.search(r"[-+]?\d[\d,]*(?:\.\d+)?", after)
            if not price_match:
                break

            entry = {"price": to_int(price_match.group(0))}
            change_match = re.search(r"\(\s*([+-]?\d+(?:\.\d+)?)\s*%\s*\)", after)
            if change_match:
                entry["change"] = float(change_match.group(1))
            stocks[key] = entry
            break

    return final_dict


def to_int(price: str | None) -> Literal["خطا"] | float | int:
    if price is None:
        return "خطا"
    if isinstance(price, (int, float)):
        return price

    text = _strip_bidi(price)
    for ch in ("$", "€", "£", "¥", "%", "✴️", "❇️", "\u00a0"):
        text = text.replace(ch, "")
    text = text.replace(",", "").strip()
    if not text or text == "خطا":
        return "خطا"

    try:
        value = float(text)
    except ValueError:
        return "خطا"
    if value.is_integer():
        return int(value)
    return value
