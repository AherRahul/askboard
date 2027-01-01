"""Option lists for General & regional (plan 3.22 and 7.1 step 23).

The lists (plan 00 section 9, unknown 2): every IANA zone,
every currency in circulation (labelled "<code> (<symbol> - <name>)") and the common number locales.
"""

from __future__ import annotations

from functools import lru_cache
from zoneinfo import available_timezones

from app.data.currencies import ORDERED

# Every active ISO 4217 currency (app/data/currencies.py), as (code, symbol, name) for the selects.
CURRENCIES: tuple[tuple[str, str, str], ...] = tuple((c, s, n) for c, s, n, _ in ORDERED)

LOCALES: tuple[tuple[str, str], ...] = (
    ("en-US", "English (United States)"),
    ("en-GB", "English (United Kingdom)"),
    ("en-IN", "English (India)"),
    ("en-AU", "English (Australia)"),
    ("en-CA", "English (Canada)"),
    ("en-SG", "English (Singapore)"),
    ("hi-IN", "Hindi (India)"),
    ("de-DE", "German (Germany)"),
    ("fr-FR", "French (France)"),
    ("es-ES", "Spanish (Spain)"),
    ("es-MX", "Spanish (Mexico)"),
    ("it-IT", "Italian (Italy)"),
    ("nl-NL", "Dutch (Netherlands)"),
    ("pt-BR", "Portuguese (Brazil)"),
    ("pt-PT", "Portuguese (Portugal)"),
    ("sv-SE", "Swedish (Sweden)"),
    ("pl-PL", "Polish (Poland)"),
    ("tr-TR", "Turkish (Turkey)"),
    ("ru-RU", "Russian (Russia)"),
    ("ar-AE", "Arabic (United Arab Emirates)"),
    ("ja-JP", "Japanese (Japan)"),
    ("zh-CN", "Chinese (China)"),
    ("ko-KR", "Korean (South Korea)"),
    ("id-ID", "Indonesian (Indonesia)"),
)

MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)  # fmt: skip
# Python's weekday numbering: week_start 0 is shown as "Monday".
WEEK_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

CURRENCY_CODES = frozenset(code for code, _, _ in CURRENCIES)
LOCALE_CODES = frozenset(code for code, _ in LOCALES)
DATASET_MODES = ("direct_query", "import")


@lru_cache
def timezones() -> tuple[str, ...]:
    zones = {z for z in available_timezones() if "/" in z or z == "UTC"}
    return ("UTC", *sorted(zones - {"UTC"}))


def currency_label(code: str, symbol: str, name: str) -> str:
    return f"{code} ({symbol} - {name})"
