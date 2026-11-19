import datetime
from datetime import datetime as dt, timedelta

import jdatetime
import pytz
from dateutil.relativedelta import relativedelta

tehran_tz = pytz.timezone("Asia/Tehran")


def english_to_persian(text):
    """Convert English numbers to Persian/Farsi"""
    persian_numbers = "۰۱۲۳۴۵۶۷۸۹"
    english_numbers = "0123456789"
    translation_table = str.maketrans(english_numbers, persian_numbers)
    return text.translate(translation_table)


def parse_date(date_str: str, allow_compact: bool = True) -> datetime.date:
    date_str = persian_to_english(str(date_str).strip())
    if not date_str:
        raise ValueError("❌ فرمت معتبر نیست.")

    # Spaces are valid separators between date components. Try them as
    # separators first ("1404 8 8" -> "1404/8/8") and then fall back to
    # removing them ("1404 0819" -> "14040819"). The compact fallback is
    # skipped when the string already contains explicit separators, so a
    # malformed time cannot be absorbed as a day.
    candidates = [date_str.replace(" ", "/")]
    if allow_compact and not any(s in date_str for s in ("/", "-", "−", ":")):
        candidates.append(date_str.replace(" ", ""))
    candidates = list(dict.fromkeys(c for c in candidates if c))

    last_error = None
    for candidate in candidates:
        try:
            return _parse_date_value(candidate)
        except ValueError as e:
            last_error = e
    if last_error is not None:
        raise last_error
    raise ValueError("❌ فرمت معتبر نیست.")


def _parse_date_value(date_str: str) -> datetime.date:
    year, month, day = None, None, None

    if date_str == "0" or date_str.upper() == "NOW":
        year, month, day = parse_relative_date(date_str)
    elif any(d in date_str for d in ("Y", "y", "M", "W", "w", "D", "d")):
        year, month, day = parse_relative_date(date_str)

    if not (year or month or day):
        sep = ["/", "-", "−"]
        is_digit = None
        for s in sep:
            if s in date_str:
                try:
                    year, month, day = map(int, date_str.split(s))
                except ValueError:
                    raise ValueError("❌ فرمت معتبر نیست.")
                is_digit = "N"
                break
        if is_digit is None:
            is_digit = "T" if date_str.isdigit() else "F"

        if is_digit == "F" or (is_digit == "T" and len(date_str) < 6):
            raise ValueError("❌ فرمت معتبر نیست.")
        elif is_digit == "T":
            year = int(date_str[:4])
            month, day = parse_month_day(date_str[4:])

    if year is None or month is None or day is None:
        raise ValueError("❌ فرمت معتبر نیست.")

    if 1394 < year < 1425 and 0 < month < 13 and 0 < day < 32:
        jdate = jdatetime.date(year, month, day).togregorian()
        return jdate
    elif 2014 < year < 2045 and 0 < month < 13 and 0 < day < 32:
        date_obj = dt(year, month, day).date()
        return date_obj
    else:
        raise ValueError("❌ تاریخ خارج از بازه مجاز است.")


def persian_to_english(text):
    """Convert Persian/Farsi numbers to English"""
    persian_numbers = "۰۱۲۳۴۵۶۷۸۹"
    english_numbers = "0123456789"
    translation_table = str.maketrans(persian_numbers, english_numbers)
    return text.translate(translation_table)


def parse_relative_date(s: str):
    """
    Parse a string like '15D2Y34M' or '39M-4Y2M' into (year, month, day) in Tehran timezone.
    Special cases:
      - '0' or 'NOW' => today's date
    Units:
      Y = years, M = months, D = days
    """
    tehran = pytz.timezone("Asia/Tehran")
    now = dt.now(tehran)
    if s == "0" or s.upper() == "NOW":
        return now.year, now.month, now.day
    years, months, days, weeks = get_date(s)
    if years != 0 or months != 0 or days != 0 or weeks != 0:
        days += 7 * weeks
        delta = relativedelta(years=years, months=months, days=days)
        target = now + delta
        return target.year, target.month, target.day
    else:
        raise ValueError("❌ فرمت معتبر نیست.")


def parse_month_day(month_day: str):
    """
    Parse a month+day string into integers.
    Supported formats:
      - MMDD (4 chars)
      - MDD or MMD (3 chars, but ambiguous → error if both valid)
      - MD (2 chars)
    """
    if len(month_day) == 4:  # MMDD
        month = int(month_day[:2])
        day = int(month_day[2:])
    elif len(month_day) == 3:
        # Could be MDD or MMD → ambiguous if both interpretations are valid
        m1, d1 = int(month_day[0]), int(month_day[1:])  # MDD
        m2, d2 = int(month_day[:2]), int(month_day[2:])  # MMD

        valid_m1 = 1 <= m1 <= 12
        valid_m2 = 1 <= m2 <= 12

        if valid_m1 and not valid_m2:
            month, day = m1, d1
        elif valid_m2 and not valid_m1:
            month, day = m2, d2
        else:
            raise ValueError(
                "❌ تاریخ ابهام دارد. لطفا از - یا / بین اجزای تاریخ اسفاده کنید."
            )
    elif len(month_day) == 2:  # MD
        month = int(month_day[0])
        day = int(month_day[1])
    else:
        raise ValueError("❌ فرمت معتبر نیست.")

    return month, day


def get_date(s: str):
    num = ""
    years = months = days = weeks = 0
    for ch in s:
        if ch in ["-", "+"]:
            num += ch
        elif ch.isdigit():
            num += ch
        else:
            if not num or num in ["-", "+"]:
                continue
            value = int(num)
            if ch == "Y" or ch == "y":
                years += value
            elif ch == "W" or ch == "w":
                weeks += value
            elif ch == "M":
                months += value
            elif ch == "D" or ch == "d":
                days += value
            num = ""  # reset
    return years, months, days, weeks


def parse_date_and_time(input_str: str) -> datetime.datetime:
    """
    Parse a string combining date and time into a datetime object.

    Supported formats:
      - Date formats: YYYYMMDD, YYYY/MM/DD, YYYY-MM-DD, YYYY MM DD, -XY-YM-ZD
      - Time formats: HH:MM, HHMM, HH MM, -Xh-Ym, -Xh -Ym
      - Combined: date followed by time, separated by space
      - Time only: just the time part (uses today's date)

    Examples:
      - "14040819 12:35"
      - "1404/08/19 -2h-10m"
      - "-1Y-2M-3D 12:35"
      - "12:35"
      - "-2h-10m"
    """
    input_str = persian_to_english(str(input_str).strip())
    if not input_str:
        raise ValueError("❌ فرمت معتبر نیست.")

    parts = input_str.split()

    # "0" / "now" -> current moment, shifted so the search window is centered on now
    if len(parts) == 1 and parts[0].upper() in ["0", "NOW"]:
        return dt.now(tehran_tz) - timedelta(minutes=2, seconds=30)

    # Time-only input (e.g. "12:35", "12 35", "-2h -10m")
    if is_time(input_str):
        return parse_time(input_str)

    # Date + time: try the shortest date prefix first so trailing tokens stay
    # as the time part ("1404 8 8 12 35" -> 1404/8/8 + 12:35).
    for k in range(1, len(parts)):
        date_part = " ".join(parts[:k])
        time_part = " ".join(parts[k:])
        try:
            date_obj = parse_date(date_part, allow_compact=False)
        except ValueError:
            continue
        try:
            time_obj = parse_time(time_part)
        except ValueError:
            continue
        return _combine_date_and_time(date_obj, time_obj, time_part)

    # Date only
    date_obj = parse_date(input_str)
    return tehran_tz.localize(dt.combine(date_obj, datetime.time(0, 0)))


def _combine_date_and_time(date_obj, time_obj, time_part):
    now = dt.now(tehran_tz)
    if is_relative_time(time_part):
        # Relative times are applied to the current clock time on the target date.
        result = dt.combine(date_obj, now.time()) + relativedelta(time_obj, now)
    else:
        result = dt.combine(date_obj, time_obj.time())
    return tehran_tz.localize(result)


def is_time(input_str: str) -> bool:
    compact = input_str.replace(" ", "")
    if not compact:
        return False

    # Absolute time: at most 4 digits and at most one colon
    # (e.g. "12:35", "1235", "12 35", "0 11").
    if compact.count(":") <= 1:
        digits = compact.replace(":", "")
        if digits.isdigit() and len(digits) <= 4:
            if ":" not in compact or all(compact.split(":")):
                return True

    # Relative time: must use the h/m units (e.g. "-2h-10m", "2h 10m").
    # Note: uppercase "M" belongs to dates (months), not minutes.
    if "h" not in compact and "m" not in compact:
        return False

    # When spaced, every token must be a relative-time chunk. This stops
    # "1404 8 8 -2h" (a date plus a time) from being treated as time-only.
    tokens = input_str.split()
    if len(tokens) > 1 and not all(_is_relative_time_token(t) for t in tokens):
        return False

    # Only digits, signs and the h/m units are allowed
    for ch in compact:
        if not ch.isalnum() and ch not in ["-", "+"]:
            return False
    for ch in compact:
        if ch.isalpha() and ch.lower() not in ("h", "m"):
            return False

    stripped = (
        compact.replace("h", "").replace("m", "").replace("+", "").replace("-", "")
    )
    return stripped.isdigit()


def _is_relative_time_token(token: str) -> bool:
    if not token or token[-1] not in ("h", "m"):
        return False
    return token[:-1].lstrip("+-").isdigit()


def parse_time(time_str: str) -> dt:
    """
    Parse time string and return datetime object.
    Supports formats:
      - HH:MM (e.g., "12:35")
      - HHMM (e.g., "1235")
      - HH MM (e.g., "12 35")
      - -Xh-Ym (relative time, e.g., "-2h-10m")
      - -Xh -Ym (relative time with space, e.g., "-2h -10m")
    """
    time_str = persian_to_english(str(time_str).strip())
    if not time_str:
        raise ValueError("❌ فرمت معتبر نیست.")

    if is_relative_time(time_str):
        return parse_relative_time(time_str)

    hours = minutes = None
    for s in [":", " "]:
        if s in time_str:
            parts = time_str.split(s)
            if len(parts) != 2:
                raise ValueError("❌ فرمت معتبر نیست.")
            try:
                hours, minutes = map(int, parts)
            except ValueError:
                raise ValueError("❌ فرمت معتبر نیست.")
            break
    else:
        if not time_str.isdigit() or len(time_str) > 5:
            raise ValueError("❌ فرمت معتبر نیست.")
        hours, minutes = parse_hour_minute(time_str)

    if (
        hours is not None
        and minutes is not None
        and 0 <= hours <= 23
        and 0 <= minutes <= 59
    ):
        return dt.now(tehran_tz).replace(
            hour=hours, minute=minutes, second=0, microsecond=0
        )
    raise ValueError("❌ فرمت معتبر نیست.")


def is_relative_time(time_str):
    relative_str = ["h", "m"]
    for d in relative_str:
        if d in time_str:
            parse_relative_time(time_str)
            return True
    return False


def parse_relative_time(s: str):
    """
    Parse a string like '-3h-5m' or '-3h+10m' into a datetime in Tehran timezone.
    Units:
      h = hours, m = minutes
    """
    hours, minutes = get_time(s)
    if hours != 0 or minutes != 0:
        # Get current time in Tehran timezone
        now = dt.now(tehran_tz)
        delta = relativedelta(hours=hours, minutes=minutes)
        target = now + delta
        return target
    else:
        raise ValueError("❌ فرمت معتبر نیست.")


def parse_hour_minute(time_str: str):
    if len(time_str) == 4:
        hour = int(time_str[:2])
        minute = int(time_str[2:])
    elif len(time_str) == 3:
        # Could be hhm or hmm → ambiguous if both interpretations are valid
        h1, m1 = int(time_str[:2]), int(time_str[2:])  # hhm
        h2, m2 = int(time_str[0]), int(time_str[1:])  # hmm

        valid_hhm = 0 <= h1 <= 23 and 0 <= m1 <= 59
        valid_hmm = 0 <= h2 <= 23 and 0 <= m2 <= 59

        if valid_hhm and not valid_hmm:
            hour, minute = h1, m1
        elif valid_hmm and not valid_hhm:
            hour, minute = h2, m2
        elif (h1, m1) == (h2, m2):
            hour, minute = h1, m1
        else:
            raise ValueError(
                "❌ ساعت ابهام دارد. لطفا از : بین اجزای تاریخ اسفاده کنید."
            )
    elif 0 <= int(time_str) <= 23:
        hour, minute = int(time_str), 0
    else:
        raise ValueError("❌ فرمت معتبر نیست.")
    return hour, minute


def get_time(s: str):
    s = s.replace(" ", "")
    hours = minutes = 0
    num = ""
    for ch in s:
        if ch in ["-", "+"]:
            num += ch
        elif ch.isdigit():
            num += ch
        else:
            if num and num not in ["-", "+"]:
                value = int(num)
                if ch == "h":
                    hours += value
                elif ch == "m":
                    minutes += value
            num = ""  # reset
    return hours, minutes
