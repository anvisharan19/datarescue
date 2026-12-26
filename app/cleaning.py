"""Turns messy cell text into one standard form, and says what is wrong when it can't."""

import re
from datetime import date, datetime

SHORT_DATE = re.compile(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})")
WRITTEN = ("%d %b %Y", "%d-%b-%Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y")


def clean_phone(text: str) -> tuple[str, str | None]:
    digits = re.sub(r"\D", "", text)
    if len(digits) > 10 and digits.startswith("0"):
        digits = digits.lstrip("0")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if not text.strip():
        return "", None
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        return digits, f"'{text}' is not a valid 10-digit Indian mobile number"
    return digits, None


def date_order(values: list[str]) -> tuple[bool, bool]:
    """(day comes first?, are we sure?) for a whole column. One value like 25/03 settles it."""
    parts = [(int(m[1]), int(m[2])) for v in values if (m := SHORT_DATE.fullmatch(v.strip()))]
    day_first = sum(a > 12 for a, _ in parts)
    month_first = sum(b > 12 for _, b in parts)
    sure = not parts or (day_first > 0) != (month_first > 0)
    return day_first >= month_first, sure


def clean_date(text: str, day_first: bool = True, today: date | None = None) -> tuple[str, str | None]:
    text = text.strip()
    if not text:
        return "", None
    found = None
    try:
        if m := SHORT_DATE.fullmatch(text):
            a, b, year = map(int, m.groups())
            found = date(year, b, a) if day_first else date(year, a, b)
        elif re.match(r"\d{4}-\d{2}-\d{2}", text):
            found = date.fromisoformat(text[:10])
    except ValueError:
        pass
    for f in WRITTEN if not found else ():
        try:
            found = datetime.strptime(text, f).date()
            break
        except ValueError:
            continue
    if not found:
        return "", f"'{text}' could not be read as a date"
    if not date(1900, 1, 1) <= found <= (today or date.today()):
        return "", f"'{text}' is not a possible birth date"
    return found.isoformat(), None


def clean_name(text: str) -> tuple[str, str | None]:
    name = re.sub(r"\s+", " ", text).strip()
    if not name:
        return "", "Name is missing"
    return (name.title() if name.isupper() or name.islower() else name), None


def clean_pincode(text: str) -> tuple[str, str | None]:
    pin = re.sub(r"\s", "", text)
    if pin and not re.fullmatch(r"[1-9]\d{5}", pin):
        return pin, f"'{text}' is not a 6-digit PIN code"
    return pin, None


def clean_email(text: str) -> tuple[str, str | None]:
    email = text.strip().lower()
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return email, f"'{text}' is not a valid email address"
    return email, None


def clean_text(text: str) -> tuple[str, str | None]:
    return re.sub(r"\s+", " ", text).strip(), None
