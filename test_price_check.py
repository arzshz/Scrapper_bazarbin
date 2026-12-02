"""Regression tests for forwarded-post price corrections.

Run with:  python test_price_check.py
"""

import copy
import re
from datetime import datetime

from parsers import parse_date_and_time, tehran_tz
from modify.db_data import get_data
from get_text_from_db import get_usdt_section
import price_check

GOLD_ROWS = (
    "اونس طلا",
    "طلای 18 عیار",
    "سکه جدید",
    "سکه قدیم",
    "نیم سکه",
    "ربع سکه",
    "اونس نقره",
)

DB_DOC = {
    "currency_rates": {
        "usdt": {
            "median": {"price": 200000},
            "nobitex": {"ask": 201000, "bid": 199000},
            "wallex": {"ask": 202000, "bid": 200000},
            "bitpin": {"ask": 203000, "bid": 201000},
        }
    },
    "gold_prices": {
        "tala.ir": {
            "18_karat_gold": {"price": 20000000},
            "new_coin": {"price": 200000000},
            "old_coin": {"price": 195000000},
            "half_coin": {"price": 100000000},
            "quarter_coin": {"price": 55000000},
            "ounce": {"price": 4000},
        }
    },
    "stocks": {"xauusd": {"price": 4000}, "xagusd": {"price": 50}},
}


def channel_post(gold_errors=True, omit_half=False):
    gold_lines = []
    if gold_errors:
        gold_lines = [
            "[اونس طلا](https://www.tradingview.com/symbols/OANDA:XAUUSD/): 4,000$",
            "[طلای 18 عیار](https://www.estjt.ir/): خطا  | خطا",
            "[سکه جدید](https://www.estjt.ir/): خطا  | خطا",
            "[سکه قدیم](https://www.estjt.ir/): خطا  | خطا",
            "[نیم سکه](https://www.estjt.ir/): خطا  | خطا",
            "[ربع سکه](https://www.estjt.ir/): خطا  | خطا",
            "[اونس نقره](https://www.tradingview.com/symbols/OANDA:XAGUSD/): 50$",
        ]
    else:
        gold_lines = [
            "[اونس طلا](https://www.tradingview.com/symbols/OANDA:XAUUSD/): 4,000$",
            "[طلای 18 عیار](https://www.estjt.ir/): 20.0  | 0.1",
            "[سکه جدید](https://www.estjt.ir/): 200.0  | 0.1",
            "[سکه قدیم](https://www.estjt.ir/): 195.0  | 0.1",
            "[نیم سکه](https://www.estjt.ir/): 100.0  | 0.1",
            "[ربع سکه](https://www.estjt.ir/): 55.0  | 0.1",
            "[اونس نقره](https://www.tradingview.com/symbols/OANDA:XAGUSD/): 50$",
        ]
    if omit_half:
        gold_lines = [line for line in gold_lines if "نیم سکه" not in line]

    return "\n".join(
        [
            "USDT (تتر): 200,000",
            "[Nobitex](https://nobitex.ir/panel/exchange/usdt-irt/): 201,000 | 199,000",
            "[Wallex](https://wallex.ir/app/trade/USDTTMN?trade-type=spot&trade-history=spot): 202,000 | 200,000",
            "[Bitpin](https://bitpin.ir/trade/USDT_IRT?side=buy&tab=spot): 203,000 | 201,000",
            "",
            "",
            "طلا (GOLD) (بر اساس estjt.ir)",
            "واحد: میلیون تومان | ستون دوم: میزان حباب",
            *gold_lines,
        ]
    )


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    print(f"PASS  {name}")


def main():
    # Input used to report the bug.
    expected = tehran_tz.localize(datetime(2026, 7, 2, 12, 0))
    check("parse 1405 4 11 12", parse_date_and_time("1405 4 11 12") == expected)

    # A post with USDT but no gold section used to lose all USDT values.
    usdt_only = get_data(
        "USDT (تتر)\n" "[Nobitex](https://nobitex.ir/): 201,000 | 199,000\n"
    )
    check(
        "USDT section closes without a gold header",
        usdt_only["currency_rates"]["usdt"]["nobitex"]["ask"] == 201000,
    )

    # The real bug: channel lists gold as "خطا", database has correct values.
    broken = channel_post(gold_errors=True)
    post = price_check._parse_post(broken)
    check("gold error rows are detected", price_check.compare_gold(DB_DOC, post) == 5)
    correction = price_check.build_correction(DB_DOC, broken)
    check("gold correction is sent", correction.startswith("طلا (GOLD)"))
    check("gold correction has no USDT block", "USDT (تتر)" not in correction)
    check("gold correction has every row", all(row in correction for row in GOLD_ROWS))

    # A row that the channel never listed must not trigger a correction.
    omitted = channel_post(gold_errors=False, omit_half=True)
    omitted_post = price_check._parse_post(omitted)
    check(
        "omitted gold row is ignored",
        price_check.compare_gold(DB_DOC, omitted_post) == 0,
    )

    # A correct post must produce no correction.
    correct = channel_post(gold_errors=False)
    check(
        "correct post has no correction",
        price_check.build_correction(DB_DOC, correct) == "",
    )

    # USDT threshold: more than 3 wrong prices.
    for count in (3, 4):
        db = copy.deepcopy(DB_DOC)
        changes = [
            ("nobitex", "ask"),
            ("nobitex", "bid"),
            ("wallex", "ask"),
            ("wallex", "bid"),
        ][:count]
        for venue, field in changes:
            db["currency_rates"]["usdt"][venue][field] += 7
        post_doc = price_check._parse_post(correct)
        bad = price_check.compare_usdt(
            db["currency_rates"]["usdt"], post_doc["currency_rates"]["usdt"]
        )
        check(f"{count} wrong USDT values counted", bad == count)
        has_usdt = "USDT (تتر)" in price_check.build_correction(db, correct)
        check(
            f"{count} wrong USDT values -> correction={count > 3}",
            has_usdt == (count > 3),
        )

    # Gold coins above 1000 million toman must still compare correctly.
    big_coin = copy.deepcopy(DB_DOC)
    big_coin["gold_prices"]["tala.ir"]["new_coin"]["price"] = 1815000000
    big_post = channel_post(gold_errors=False).replace("200.0  |", "1815.0  |")
    check(
        "gold coin above 1000 million matches",
        price_check.compare_gold(big_coin, price_check._parse_post(big_post)) == 0,
    )

    # A stored zero is "unknown" and must not be treated as a wrong price.
    zero_coin = copy.deepcopy(DB_DOC)
    zero_coin["gold_prices"]["tala.ir"]["new_coin"]["price"] = 0
    zero_post = channel_post(gold_errors=False).replace("200.0  |", "خطا  |")
    check(
        "zero stored gold price is ignored",
        price_check.compare_gold(zero_coin, price_check._parse_post(zero_post)) == 0,
    )

    # Column order must never count as a correction, on either side.
    check(
        "post bid>ask is not a mismatch",
        price_check.compare_usdt(
            {"v": {"ask": 100, "bid": 200}}, {"v": {"ask": 100, "bid": 200}}
        )
        == 0,
    )
    check(
        "ask/bid order is ignored",
        price_check.compare_usdt(
            {"v": {"ask": 200, "bid": 100}}, {"v": {"ask": 100, "bid": 200}}
        )
        == 0,
    )
    check(
        "one wrong USDT value counted",
        price_check.compare_usdt(
            {"v": {"ask": 100, "bid": 200}}, {"v": {"ask": 100, "bid": 300}}
        )
        == 1,
    )

    # The correction must keep the channel's row order and exact labels.
    ordered = {
        "nobitex_150": {"ask": 100, "bid": 99},
        "nobitex_5000": {"ask": 101, "bid": 100},
        "wallex": {"ask": 102, "bid": 101},
        "bitpin": {"ask": 103, "bid": 102},
        "ramzinex": {"ask": 104, "bid": 103},
    }
    lines = get_usdt_section(ordered).splitlines()
    labels = [re.match(r"\[([^\]]+)\]", line).group(1) for line in lines[1:]]
    check(
        "USDT order and labels match the channel",
        labels == ["Nobitex_150", "Nobitex_5000", "Wallex", "Bitpin", "Ramzinex"],
    )

    # Legacy documents stored the channel columns swapped; render them back.
    legacy_order = {
        key: {"ask": value["bid"], "bid": value["ask"]}
        for key, value in ordered.items()
    }
    lines = get_usdt_section(legacy_order).splitlines()
    check("legacy rows are swapped back", "100 | 99" in lines[1])

    # A genuine crossed quote (bid > ask) in a current document is not swapped.
    crossed = {
        "nobitex": {"ask": 101, "bid": 100},
        "tabdeal": {"ask": 99, "bid": 100},
    }
    lines = get_usdt_section(crossed).splitlines()
    check("crossed quote is rendered as stored", "99 | 100" in lines[2])

    # Extrema use the rendered orientation, so a legacy document marks the
    # same venue the channel marked, not the venue with the raw stored low ask.
    legacy_marks = price_check.usdt_extrema(
        {"a": {"ask": 98, "bid": 100}, "b": {"ask": 97, "bid": 101}}
    )
    check(
        "legacy extrema use displayed prices",
        legacy_marks == {"a": {"before": "✴️", "after": "❇️"}},
    )

    # Emoji markers are recalculated from the corrected prices.
    emoji_post = channel_post(gold_errors=False).replace(
        "[Wallex](https://wallex.ir/app/trade/USDTTMN?trade-type=spot&trade-history=spot): 202,000 | 200,000",
        "[Wallex](https://wallex.ir/app/trade/USDTTMN?trade-type=spot&trade-history=spot): ✴️ 202,000 | 200,000 ❇️",
    )
    wrong_db = copy.deepcopy(DB_DOC)
    for venue, field in (
        ("nobitex", "ask"),
        ("nobitex", "bid"),
        ("wallex", "ask"),
        ("wallex", "bid"),
    ):
        wrong_db["currency_rates"]["usdt"][venue][field] += 7
    emoji_corr = price_check.build_correction(wrong_db, emoji_post)
    check("lowest ask gets ✴️", "✴️ 201,007 | 199,007" in emoji_corr)
    check("highest bid gets ❇️", "203,000 | 201,000 ❇️" in emoji_corr)
    check("stale post emoji is ignored", "✴️ 202,007 | 200,007" not in emoji_corr)

    # Both marks can land on the same row.
    marks = price_check.usdt_extrema({"only": {"ask": 200, "bid": 100}})
    check(
        "both marks on one row",
        marks == {"only": {"before": "✴️", "after": "❇️"}},
    )
    single = get_usdt_section(
        {"only": {"ask": 200, "bid": 100}}, emoji_map=marks
    ).splitlines()
    check("both marks render", "✴️ 200 | 100 ❇️" in single[1])

    # The correction recomputes the median from all ask and bid values.
    expected_median = price_check.usdt_median(wrong_db["currency_rates"]["usdt"])
    check(
        "correction median is calculated",
        f"USDT (تتر): {expected_median:,}" in emoji_corr,
    )
    check("stored median is ignored", "USDT (تتر): 200,000" not in emoji_corr)
    check(
        "median rounds half up",
        price_check.usdt_median({"v": {"ask": 100, "bid": 101}}) == 101,
    )

    # Legacy databases stored ask and bid in the opposite order.
    legacy = copy.deepcopy(DB_DOC)
    for entry in legacy["currency_rates"]["usdt"].values():
        if isinstance(entry, dict) and "ask" in entry:
            entry["ask"], entry["bid"] = entry["bid"], entry["ask"]
    legacy_post = price_check._parse_post(correct)
    check(
        "legacy ask/bid swap is not a mismatch",
        price_check.compare_usdt(
            legacy["currency_rates"]["usdt"], legacy_post["currency_rates"]["usdt"]
        )
        == 0,
    )

    print("\nAll price-check tests passed.")


if __name__ == "__main__":
    main()
