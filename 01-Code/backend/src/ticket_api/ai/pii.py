"""Masks email addresses and phone numbers before any text is sent to a model provider."""

import re
from dataclasses import dataclass

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# International or local numbers: optional +, then 7 to 15 digits that may be separated by
# spaces, dots, dashes or brackets. Dates (2026-12-02) and short numbers are not matched.
PHONE = re.compile(r"(?<![\w-])(?:\+|00)?(?:\(?\d[\d\s().-]{5,18}\d)(?![\w-])")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$|^\d{2}[./-]\d{2}[./-]\d{4}$")


@dataclass(frozen=True)
class Masked:
    text: str
    emails: int
    phones: int


def _phone(match: re.Match[str], found: list[int]) -> str:
    value = match.group(0)
    digits = sum(ch.isdigit() for ch in value)
    if digits < 7 or digits > 15 or DATE.match(value.strip()):
        return value
    found.append(1)
    return "[PHONE]"


def mask(text: str) -> Masked:
    text, emails = EMAIL.subn("[EMAIL]", text)
    found: list[int] = []
    text = PHONE.sub(lambda m: _phone(m, found), text)
    return Masked(text=text, emails=emails, phones=len(found))
