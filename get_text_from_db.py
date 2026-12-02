import statistics

RLM = "\u200f"
RTL_CHAR = "\u200e"

gold_dict = {
    "ounce": "اونس طلا",
    "tehran_market_price": "مظنه بازار تهران",
    "18_karat_gold": "طلای 18 عیار",
    "old_coin": "سکه قدیم",
    "new_coin": "سکه جدید",
    "half_coin": "نیم سکه",
    "quarter_coin": "ربع سکه",
    "silver_ounce": "اونس نقره",
    "xagusd": "اونس نقره",
}
coin_dict = {
    "btc": "بیت‌کوین",
    "eth": "اتر",
    "bnb": "BNB",
    "pol": "ماتیک",
    "ftm": "فانتوم",
    "xmr": "مونرو",
}
coin_link = {
    "btc": "https://www.tradingview.com/symbols/BINANCE:BTCUSDT/",
    "eth": "https://www.tradingview.com/symbols/BINANCE:ETHUSDT/",
    "bnb": "https://www.tradingview.com/symbols/BINANCE:BNBUSDT/",
    "pol": "https://www.tradingview.com/symbols/BINANCE:POLUSDT/",
    "ftm": "https://www.tradingview.com/symbols/BINANCE:FTMUSDT/",
    "xmr": "https://www.tradingview.com/symbols/BINANCE:XMRUSDT/",
}
usdt_link = {
    "nobitex_150": "https://nobitex.ir/panel/exchange/usdt-irt/",
    "nobitex_5000": "https://nobitex.ir/panel/exchange/usdt-irt/",
    "nobitex": "https://nobitex.ir/panel/exchange/usdt-irt/",
    "wallex": (
        "https://wallex.ir/app/trade/USDTTMN?" "trade-type=spot&trade-history=spot"
    ),
    "bitpin": "https://bitpin.ir/trade/USDT_IRT?side=buy&tab=spot",
    "ramzinex": "https://ramzinex.com/app/markets/11/spot",
    "tabdeal": "https://tabdeal.org/panel/trade/USDT_IRT?trade_type=spot",
}
usdt_names = {
    "nobitex_150": "Nobitex_150",
    "nobitex_5000": "Nobitex_5000",
    "nobitex": "Nobitex",
    "wallex": "Wallex",
    "bitpin": "Bitpin",
    "ramzinex": "Ramzinex",
    "tabdeal": "Tabdeal",
    "median": "میانه بازار",
}
usd_venue_names = {
    "sabze": "سبزه",
    "tehran": "تهران",
}
usd_venue_links = {
    "sabze": "https://t.me/tahran_sabza",
    "tehran": "https://t.me/dollar_tehran3bze",
}
stock_dict = {
    "usoil": "USOIL",
    "ukoil": "UKOIL",
    "ttf1": "TTF1",
    "us10y": "US10Y",
    "sp500": "SP500",
    "dji": "DJI",
    "xauusd": "XAU/USD",
    "xagusd": "XAG/USD",
}
stock_meta = {
    "usoil": ("USOIL", "https://www.tradingview.com/symbols/TVC:USOIL/", "$", ""),
    "ukoil": ("UKOIL", "https://www.tradingview.com/symbols/TVC:UKOIL/", "$", ""),
    "ttf1": ("TTF1", "https://www.tradingview.com/symbols/NYMEX:TTF1!/", "€", ""),
    "us10y": ("US10Y", "https://www.tradingview.com/symbols/TVC:US10Y/", "", "%"),
    "sp500": ("SP500", "https://www.tradingview.com/symbols/SP500/", "$", ""),
    "dji": ("DJI", "https://www.tradingview.com/symbols/TVC:DJI/", "$", ""),
    "xauusd": (
        "XAU/USD",
        "https://www.tradingview.com/symbols/OANDA:XAUUSD/",
        "$",
        "",
    ),
    "xagusd": (
        "XAG/USD",
        "https://www.tradingview.com/symbols/OANDA:XAGUSD/",
        "$",
        "",
    ),
}
gold_link = "https://www.estjt.ir/"
gold_ounce_link = "https://www.tradingview.com/symbols/OANDA:XAUUSD/"
silver_ounce_link = "https://www.tradingview.com/symbols/OANDA:XAGUSD/"
skip_stock_pairs = {"btcusdt", "ethusdt", "bnbusdt"}


def _is_missing(value):
    return value is None or value == "" or value == "خطا"


def to_str(price):
    if price is None:
        return "خطا"
    if isinstance(price, bool):
        return str(price)
    if isinstance(price, (int, float)):
        value = float(price)
    else:
        text = str(price).strip().replace(",", "").replace("$", "")
        if not text or text == "خطا":
            return "خطا"
        if text.endswith("%"):
            return text
        try:
            value = float(text)
        except ValueError:
            return text

    if value.is_integer():
        return f"{int(value):,}"
    text = f"{value:,}"
    if "e" in text.lower():
        text = f"{value:.10f}".rstrip("0").rstrip(".")
    return text


def _plain(value):
    """Numbers in the war section are written without thousands separators."""
    return to_str(value).replace(",", "")


def _extract_price(value):
    if isinstance(value, dict):
        return value.get("price")
    return value


def _extract_change(value):
    if not isinstance(value, dict):
        return value
    for key in ("change", "change_percent", "percent", "war_change"):
        if key in value:
            return value[key]
    return None


def _named(name, url):
    return f"[{name}]({url})" if url else name


def _format_value(value):
    """Format flat pairs, {'price': ...} values and loosely-shaped dicts."""
    if isinstance(value, dict):
        if "price" in value and "buy" not in value and "sell" not in value:
            return to_str(value["price"])
        if "buy" in value or "sell" in value:
            return f"{to_str(value.get('buy'))} | {to_str(value.get('sell'))}"
        return " | ".join(
            f"{key.replace('_', ' ')}: {to_str(item)}" for key, item in value.items()
        )
    return to_str(value)


def _usd_venue(key):
    return _named(
        usd_venue_names.get(key, key.replace("_", " ")), usd_venue_links.get(key)
    )


def _usd_relative_lines(label, value):
    if not isinstance(value, dict):
        return [f"{label}: {_format_value(value)}"]
    if "buy" in value or "sell" in value:
        return [f"{label}: {_format_value(value)}"]
    if "price" in value:
        return [f"{label}: {_format_value(value)}"]

    formatted = []
    for key, item in value.items():
        if not isinstance(item, dict):
            continue
        name = usd_venue_names.get(key, key.replace("_", " "))
        url = item.get("url") or usd_venue_links.get(key)
        formatted.append((_named(name, url), _format_value(item)))

    if not formatted:
        return [f"{label}: {_format_value(value)}"]

    values = [prices for _, prices in formatted]
    if len(formatted) > 1 and len(set(values)) == 1:
        names = " و ".join(name for name, _ in formatted)
        return [f"{label} {names}: {values[0]}"]
    return [f"{label} {name}: {prices}" for name, prices in formatted]


def _usd_section(usd):
    if not isinstance(usd, dict) or not usd:
        return ""

    lines = ["دلار (USD)"]
    order = [
        "sedaghat",
        "sabze",
        "tehran",
        "combination",
        "fardayie",
        "naghdi",
        "bonbast",
        "tgju",
    ]
    keys = [key for key in order if key in usd]
    keys += [key for key in usd if key not in order]

    for key in keys:
        value = usd.get(key)
        if key == "sedaghat":
            lines.append(f"صداقت: {_format_value(value)}")
        elif key in ("sabze", "tehran"):
            lines.append(f"{_usd_venue(key)}: {_format_value(value)}")
        elif key == "combination":
            sabze_url = value.get("sabze_url") or usd_venue_links["sabze"]
            tehran_url = value.get("tehran_url") or usd_venue_links["tehran"]
            lines.append(
                f"{_named('سبزه', sabze_url)} | "
                f"{_named('تهران', tehran_url)}: {_format_value(value)}"
            )
        elif key in ("fardayie", "naghdi"):
            label = "فردایی" if key == "fardayie" else "نقدی"
            lines.extend(_usd_relative_lines(label, value))
        elif key == "bonbast":
            lines.append(f"[بن‌بست](https://www.bonbast.com/): {_format_value(value)}")
        elif key == "tgju":
            lines.append(
                f"{RLM}[tgju](https://www.tgju.org/قیمت-دلار): "
                f"{RLM}{_format_value(value)}"
            )
        else:
            lines.append(f"{key.replace('_', ' ')}: {_format_value(value)}")

    return "\n".join(lines) if len(lines) > 1 else ""


def _usdt_is_legacy(usdt):
    """True when a document stored the channel's first column as "bid".

    Older text imports saved the channel's ask column under "bid", so almost
    every venue has bid > ask. A few genuine crossed quotes can also have
    bid > ask, so decide once per document instead of per venue.
    """
    ask_higher = 0
    bid_higher = 0
    for key, value in usdt.items():
        if key in ("median", "median_price") or not isinstance(value, dict):
            continue
        ask = _to_number(value.get("ask"))
        bid = _to_number(value.get("bid"))
        if ask is None or bid is None:
            continue
        if ask > bid:
            ask_higher += 1
        elif bid > ask:
            bid_higher += 1
    return bid_higher > ask_higher


def _usdt_display_pair(value, legacy):
    ask, bid = value.get("ask"), value.get("bid")
    ask_number, bid_number = _to_number(ask), _to_number(bid)
    if legacy and ask_number is not None and bid_number is not None:
        return bid, ask
    return ask, bid


def _usdt_section(usdt, median_price=None, emoji_map=None):
    if not isinstance(usdt, dict) or not usdt:
        return ""

    if median_price is None:
        median = usdt.get("median")
        if median is None:
            median = usdt.get("median_price")
        median_price = _extract_price(median)
    if _is_missing(median_price):
        lines = ["USDT (تتر)"]
    else:
        lines = [f"USDT (تتر): {to_str(median_price)}"]

    legacy = _usdt_is_legacy(usdt)

    # Keep the order the channel post used. The parser inserts venues in the
    # order they appear, so iterating the document preserves it.
    for key in usdt:
        if key in ("median", "median_price"):
            continue
        value = usdt.get(key)
        emoji = value.get("emoji") if isinstance(value, dict) else None
        position = value.get("emoji_position") if isinstance(value, dict) else None

        if isinstance(value, dict):
            ask, bid = _usdt_display_pair(value, legacy)
            if _is_missing(ask) and _is_missing(bid):
                continue
            prices = f"{to_str(ask)} | {to_str(bid)}"
        else:
            if _is_missing(value):
                continue
            prices = to_str(value)

        if emoji_map is not None:
            marks = emoji_map.get(key) or {}
            if marks.get("before"):
                prices = f"{marks['before']} {prices}"
            if marks.get("after"):
                prices = f"{prices} {marks['after']}"
        elif emoji:
            position = position or ("before" if emoji == "✴️" else "after")
            if position == "before":
                prices = f"{emoji} {prices}"
            else:
                prices = f"{prices} {emoji}"

        name = usdt_names.get(key, key)
        lines.append(f"{_named(name, usdt_link.get(key))}: {prices}")

    return "\n".join(lines)


def _to_number(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)

    text = (
        str(value)
        .replace(",", "")
        .replace("$", "")
        .replace("€", "")
        .replace("%", "")
        .replace("\u200e", "")
        .replace("\u200f", "")
        .strip()
    )
    if not text or text == "خطا":
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _gold_number(value):
    number = _to_number(value)
    if number is None or number == 0:
        return None
    return number


def _human_readable(value):
    """Convert an absolute toman value to million toman (estjt.ir display)."""
    number = _to_number(value)
    if number is None:
        return "خطا"
    return str(int(number / 1000) / 1000)


def _bubble_amount(value):
    bubble = int(value)
    sign = "-" if bubble < 0 else ""
    return f"{_human_readable(abs(bubble))}{sign}"


def _bubble_dict(gold_parts, usdt):
    ounce, gold_gr, coin, o_coin, n_coin, q_coin = (
        _gold_number(part) for part in gold_parts
    )
    bubbles = {
        "18_karat_gold": "خطا",
        "new_coin": "خطا",
        "old_coin": "خطا",
        "half_coin": "خطا",
        "quarter_coin": "خطا",
    }
    if gold_gr:
        global_price = None
        if ounce and usdt:
            global_price = (((ounce * usdt) / 31.1034768) * 3) / 4

        if global_price:
            bubbles["18_karat_gold"] = _bubble_amount(global_price - gold_gr)
            gold_gr_900 = (gold_gr * 900) / 750
            if coin:
                bubbles["new_coin"] = _bubble_amount(coin - (8.133 * gold_gr_900))
            if o_coin:
                bubbles["old_coin"] = _bubble_amount(o_coin - (8.133 * gold_gr_900))
            if n_coin:
                bubbles["half_coin"] = _bubble_amount(n_coin - (4.066 * gold_gr_900))
            if q_coin:
                bubbles["quarter_coin"] = _bubble_amount(q_coin - (2.033 * gold_gr_900))
    return bubbles


def _usdt_median(usdt):
    if not isinstance(usdt, dict):
        return None

    value = _to_number(_extract_price(usdt.get("median")))
    if value is not None:
        return value

    prices = []
    for key, entry in usdt.items():
        if key == "median" or not isinstance(entry, dict):
            continue
        for field in ("ask", "bid"):
            price = _to_number(entry.get(field))
            if price is not None:
                prices.append(price)
    return statistics.median(prices) if prices else None


def _gold_section(gold_prices, stocks, usdt):
    if not isinstance(gold_prices, dict) or not gold_prices:
        return ""

    tala = gold_prices.get("tala.ir")
    if not isinstance(tala, dict) or not tala:
        tala = None

    estjt = next(
        (
            value
            for key, value in gold_prices.items()
            if "estjt" in str(key).lower() and isinstance(value, dict) and value
        ),
        None,
    )

    def usable(candidate):
        if not isinstance(candidate, dict):
            return False
        return any(
            _gold_number(_extract_price(candidate.get(key))) is not None
            for key in (
                "18_karat_gold",
                "new_coin",
                "old_coin",
                "half_coin",
                "quarter_coin",
                "ounce",
            )
        )

    # Prefer tala.ir, but fall back to estjt.ir when tala.ir has no usable
    # prices (its cells are sometimes "خطا").
    if not usable(tala) and usable(estjt):
        table = estjt
    else:
        table = tala or estjt
    if not isinstance(table, dict) or not table:
        for value in gold_prices.values():
            if usable(value):
                table = value
                break
    if not isinstance(table, dict) or not table:
        for value in gold_prices.values():
            if isinstance(value, dict) and value:
                table = value
                break
    if not isinstance(table, dict) or not table:
        return ""

    # tala.ir stores absolute toman values; estjt.ir posts already use
    # million toman. Detect which scale we are looking at.
    sample_price = _to_number(_extract_price(table.get("18_karat_gold")))
    absolute = table is tala or (sample_price is not None and sample_price > 10000)

    median = _usdt_median(usdt)
    ounce = _gold_number(
        _extract_price(stocks.get("xauusd")) if isinstance(stocks, dict) else None
    ) or _gold_number(_extract_price(table.get("ounce")))

    if absolute:
        bubbles = _bubble_dict(
            [
                ounce,
                _extract_price(table.get("18_karat_gold")),
                _extract_price(table.get("new_coin")),
                _extract_price(table.get("old_coin")),
                _extract_price(table.get("half_coin")),
                _extract_price(table.get("quarter_coin")),
            ],
            median,
        )
    else:
        bubbles = {}
        for key in (
            "18_karat_gold",
            "new_coin",
            "old_coin",
            "half_coin",
            "quarter_coin",
        ):
            entry = table.get(key)
            bubbles[key] = entry.get("bubble") if isinstance(entry, dict) else None

    lines = [
        "طلا (GOLD) (بر اساس estjt.ir)",
        "واحد: میلیون تومان | ستون دوم: میزان حباب",
    ]

    if ounce is not None:
        ounce_text = f"{int(ounce):,}$" if absolute else f"{to_str(ounce)}$"
    else:
        ounce_text = "خطا"
    lines.append(f"[اونس طلا]({gold_ounce_link}): {ounce_text}")

    item_order = [
        "18_karat_gold",
        "new_coin",
        "old_coin",
        "half_coin",
        "quarter_coin",
    ]
    for key in item_order:
        value = table.get(key)
        price = _gold_number(_extract_price(value))
        if price is None:
            price_text = "خطا"
        elif absolute:
            price_text = _human_readable(price)
        else:
            price_text = to_str(price)

        bubble = bubbles.get(key)
        if isinstance(bubble, dict):
            bubble = bubble.get("bubble")
        if bubble in (None, "") or bubble == "خطا":
            bubble_text = "  | خطا"
        else:
            bubble_text = f"  | {to_str(bubble)}"

        name = gold_dict.get(key, key.replace("_", " "))
        lines.append(f"[{name}]({gold_link}): {price_text}{bubble_text}")

    silver = _gold_number(
        _extract_price(stocks.get("xagusd")) if isinstance(stocks, dict) else None
    )
    if silver is None:
        silver = _gold_number(
            _extract_price(table.get("silver_ounce"))
            or _extract_price(table.get("xagusd"))
        )
    silver_text = f"{int(silver):,}$" if silver is not None else "خطا"
    lines.append(f"[اونس نقره]({silver_ounce_link}): {silver_text}")

    return "\n".join(lines)


def _fees_section(crypto):
    if not isinstance(crypto, dict):
        return ""

    btc = _extract_price(crypto.get("btc_fee"))
    eth = _extract_price(crypto.get("eth_fee"))
    if not _is_missing(btc) or not _is_missing(eth):
        lines = ["Average Simple Transaction Fee"]
        if not _is_missing(btc):
            lines.append(f"[BTC](https://blockchair.com/bitcoin): ${to_str(btc)}")
        if not _is_missing(eth):
            lines.append(f"[ETH](https://etherscan.io/gastracker): ${to_str(eth)}")
        return "\n".join(lines)

    gas = crypto.get("eth_gas")
    if isinstance(gas, (list, tuple)) and gas:
        values = " | ".join(to_str(item) for item in gas)
        return (
            "Ethereum Gas\n" f"[Etherscan](https://etherscan.io/gastracker): {values}"
        )
    return ""


def _crypto_section(crypto, stocks):
    if not isinstance(crypto, dict):
        return ""

    skip = {"eth_gas", "btc_fee", "eth_fee"}
    coin_order = ["btc", "eth", "bnb", "pol", "ftm", "xmr"]
    keys = [key for key in coin_order if key in crypto]
    keys += [key for key in crypto if key not in coin_order and key not in skip]

    lines = []
    for key in keys:
        if key in skip:
            continue
        value = crypto.get(key)
        price = _extract_price(value)

        # Newer snapshots keep coin prices under "stocks" (btcusdt, ...).
        if _is_missing(price) and isinstance(stocks, dict):
            fallback = stocks.get(f"{key}usdt")
            price = _extract_price(fallback)

        if _is_missing(price):
            continue

        name = coin_dict.get(key, key.upper().replace("_", " "))
        line = f"{RLM}{_named(name, coin_link.get(key))}: {RLM}${to_str(price)}"
        lines.append(line)

    if not lines:
        return ""
    return "رمز ارز (Cryptocurrency)\n" + "\n".join(lines)


def _format_change(change):
    if _is_missing(change):
        return ""
    if isinstance(change, str):
        raw = change.strip().replace("%", "").replace("+", "")
        try:
            value = float(raw)
        except ValueError:
            return ""
    else:
        value = float(change)

    text = _plain(value)
    if value >= 0:
        return f" (+{text}%)"
    return f" ({text}%)"


def _stocks_section(stocks):
    if not isinstance(stocks, dict) or not stocks:
        return ""

    keys = [key for key in stock_dict if key in stocks]
    keys += [
        key for key in stocks if key not in stock_dict and key not in skip_stock_pairs
    ]

    lines = []
    for key in keys:
        if key in skip_stock_pairs or key in ("xauusd", "xagusd"):
            # Ounces are rendered in the gold section, not as XAU/XAG here.
            continue
        value = stocks.get(key)
        price = _extract_price(value)
        if _is_missing(price):
            continue
        if isinstance(price, str):
            price = price.replace("$", "").replace("€", "").replace("%", "").strip()
        if _is_missing(price):
            continue

        name, url, prefix, suffix = stock_meta.get(
            key, (stock_dict.get(key, key.upper().replace("_", " ")), None, "", "")
        )
        change = _extract_change(value)
        lines.append(
            f"{_named(name, url)}: {prefix}{_plain(price)}{suffix}"
            f"{_format_change(change)}"
        )

    if not lines:
        return ""

    header = [
        "War Consequences (اثرات جنگ)",
        f"{RTL_CHAR}درصد تغییرات نسبت به پیش از جنگ ( ۲۷ فبریه )",
    ]
    return "\n".join(header + lines)


def get_text(the_dict):
    if not isinstance(the_dict, dict):
        return ""

    currency = the_dict.get("currency_rates")
    currency = currency if isinstance(currency, dict) else {}
    crypto = the_dict.get("crypto")
    crypto = crypto if isinstance(crypto, dict) else {}
    stocks = the_dict.get("stocks")
    stocks = stocks if isinstance(stocks, dict) else {}

    sections = [
        _usd_section(currency.get("usd")),
        _usdt_section(currency.get("usdt")),
        _gold_section(the_dict.get("gold_prices"), stocks, currency.get("usdt")),
        _fees_section(crypto),
        _crypto_section(crypto, stocks),
        _stocks_section(stocks),
    ]
    return "\n\n\n".join(section for section in sections if section)


def get_usdt_section(usdt, median_price=None, emoji_map=None):
    """Render only the USDT block (used for price-correction messages)."""
    return _usdt_section(usdt, median_price=median_price, emoji_map=emoji_map)


def get_gold_section(gold_prices, stocks, usdt):
    """Render only the gold block (used for price-correction messages)."""
    return _gold_section(gold_prices, stocks, usdt)
