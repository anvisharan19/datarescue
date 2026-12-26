"""Guesses what each spreadsheet column holds, with a confidence the user can check."""

import re

from app.cleaning import clean_date, clean_email, clean_phone, clean_pincode
from app.similarity import jaro_winkler

FIELDS = {
    "name": ["name", "full name", "student name", "customer name", "contact name", "member name"],
    "first_name": ["first name", "given name", "fname"],
    "last_name": ["last name", "surname", "lname", "family name"],
    "phone": ["phone", "mobile", "phone number", "mobile no", "contact no", "contact number", "whatsapp", "cell"],
    "email": ["email", "e mail", "email id", "mail id", "email address"],
    "date_of_birth": ["date of birth", "dob", "birth date", "birthday"],
    "address": ["address", "street", "street address", "address line 1"],
    "locality": ["locality", "area", "city", "town", "suburb"],
    "pincode": ["pincode", "pin code", "pin", "postal code", "postcode", "zip"],
}
CHECKS = {
    "phone": lambda v: clean_phone(v)[1] is None,
    "email": lambda v: clean_email(v)[1] is None,
    "pincode": lambda v: clean_pincode(v)[1] is None,
    "date_of_birth": lambda v: clean_date(v)[1] is None or clean_date(v, day_first=False)[1] is None,
}


def suggest(headers: list[str], sample: list[list[str]]) -> dict[str, dict]:
    options = []
    for col, header in enumerate(headers):
        title = re.sub(r"[^a-z0-9]+", " ", header.lower()).strip()
        values = [r[col] for r in sample if col < len(r) and r[col].strip()]
        for field, names in FIELDS.items():
            by_title = max(jaro_winkler(title, n) for n in names)
            by_title = by_title if by_title >= 0.88 else 0.0
            if field in CHECKS and values:
                valid = sum(map(CHECKS[field], values)) / len(values)
                score = 0.5 * by_title + 0.5 * valid if by_title else 0.7 * valid
            else:
                score = by_title
            if score >= 0.5:
                options.append((score, col, field))
    out, used = {}, set()
    for score, col, field in sorted(options, key=lambda o: (-o[0], o[1])):
        if col not in used and field not in out:
            out[field] = {"column": headers[col], "confidence": round(score, 2)}
            used.add(col)
    if "name" in out:  # a full-name column makes separate parts redundant
        out.pop("first_name", None)
        out.pop("last_name", None)
    return out


def problems(mapping: dict[str, str], headers: list[str]) -> list[str]:
    out = [f"Unknown field '{f}'" for f in mapping if f not in FIELDS]
    out += [f"No column called '{c}'" for c in mapping.values() if c not in headers]
    if len(set(mapping.values())) < len(mapping):
        out.append("The same column is used twice")
    if "name" not in mapping and "first_name" not in mapping:
        out.append("Choose a column for the name")
    return out
