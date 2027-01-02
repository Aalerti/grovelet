"""Deterministic quick-phrase parser (Russian + English), decision C3.

Pure logic: text -> calendar event draft. No I/O, no LLM. Uncertain parses are
flagged for confirmation instead of silently guessing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import cache
from typing import Literal

_DAY_WORDS: list[tuple[re.Pattern[str], int]] = [
    (re.compile(r"\b(?:послезавтра|day after tomorrow)\b", re.IGNORECASE), 2),
    (re.compile(r"\b(?:завтра|tomorrow)\b", re.IGNORECASE), 1),
    (re.compile(r"\b(?:сегодня|today)\b", re.IGNORECASE), 0),
]

_WEEKDAYS: dict[str, int] = {
    "понедельник": 0,
    "вторник": 1,
    "среда": 2,
    "среду": 2,
    "четверг": 3,
    "пятница": 4,
    "пятницу": 4,
    "суббота": 5,
    "субботу": 5,
    "воскресенье": 6,
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
    "пн": 0,
    "вт": 1,
    "ср": 2,
    "чт": 3,
    "пт": 4,
    "сб": 5,
    "вс": 6,
    "tues": 1,
    "thur": 3,
    "thurs": 3,
    "mon": 0,
    "tue": 1,
    "wed": 2,
    "thu": 3,
    "fri": 4,
    "sat": 5,
    "sun": 6,
}
_WEEKDAY_NAMES = "|".join(_WEEKDAYS)
_WEEKDAY_RE = re.compile(
    rf"\b(?:(?:next|следующий|следующую)\s+)?(?:в\s+|on\s+)?({_WEEKDAY_NAMES})\b",
    re.IGNORECASE,
)

_RELATIVE_RE = re.compile(
    r"\b(?:через|in)\s+(\d+)\s*"
    r"(минуту|минуты|минут|мин|час|часа|часов|hours?|minutes?|mins?|h)\b",
    re.IGNORECASE,
)

_TIME_PATTERN = r"\b(?:в|at)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b"
_TIME_RE = re.compile(_TIME_PATTERN, re.IGNORECASE)

_FUZZY_DAYS = {
    "послезавтра": 2,
    "day after tomorrow": 2,
    "завтра": 1,
    "tomorrow": 1,
    "сегодня": 0,
    "today": 0,
}
_FUZZY_WEEKDAYS = {word: day for word, day in _WEEKDAYS.items() if len(word) >= 5}
_FUZZY_UNITS = {
    **dict.fromkeys(("час", "часа", "часов", "hour", "hours"), 60),
    **dict.fromkeys(("минута", "минуту", "минуты", "минут", "minute", "minutes"), 1),
}
_LETTER = r"[^\W\d_]"
_WORD = rf"{_LETTER}+"
_FUZZY_DAY_RE = re.compile(rf"\b(?:{_WORD}\s+{_WORD}\s+{_WORD}|{_WORD})\b")
_FUZZY_WEEKDAY_RE = re.compile(
    rf"\b(?:(?:next|следующий|следующую)\s+)?(?:в\s+|on\s+)?({_WORD})\b",
    re.IGNORECASE,
)
_FUZZY_RELATIVE_RE = re.compile(rf"\b(?:через|in)\s+(\d+)\s*({_WORD})\b", re.IGNORECASE)

DEFAULT_HOUR = 9


@cache
def _single_letter_pattern(expected: str) -> re.Pattern[str]:
    """Build one regex alternative for each letter that may be mistyped."""
    alternatives = []
    for i, letter in enumerate(expected):
        if not letter.isalpha():
            continue
        before = re.escape(expected[:i])
        after = re.escape(expected[i + 1 :])
        optional = f"{re.escape(letter)}?"
        alternatives.append(f"{before}(?:{optional}|{_LETTER}){after}")
    return re.compile("|".join(alternatives) or r"(?!)")


def _one_letter_off(actual: str, expected: str) -> bool:
    # Each alternative has only one flexible position. The optional
    # original letter may match intact, so exclude the exact spelling here.
    pattern = _single_letter_pattern(expected)
    return actual != expected and pattern.fullmatch(actual) is not None


def _approximate_value(text: str, options: dict[str, int]) -> int | None:
    text = text.lower()
    if text in options:
        return options[text]
    matches = {value for word, value in options.items() if _one_letter_off(text, word)}
    return matches.pop() if len(matches) == 1 else None


@dataclass(frozen=True)
class Capture:
    kind: Literal["event", "unknown"]
    title: str
    starts_at: datetime | None
    needs_confirmation: bool
    reason: str = ""


def parse_phrase(text: str, now: datetime) -> Capture:
    cleaned = " ".join(text.split())
    if not cleaned:
        return Capture("unknown", "", None, True, "empty phrase")

    spans: list[tuple[int, int]] = []
    day_offset: int | None = None
    weekday: int | None = None
    time_parts: tuple[int, int] | None = None
    delta: timedelta | None = None

    for pattern, offset in _DAY_WORDS:
        match = pattern.search(cleaned)
        if match:
            day_offset = offset
            spans.append(match.span())
            break

    match = _WEEKDAY_RE.search(cleaned)
    if match:
        weekday = _WEEKDAYS[match.group(1).lower()]
        spans.append(match.span())

    match = _RELATIVE_RE.search(cleaned)
    if match:
        amount = int(match.group(1))
        unit = match.group(2).lower()
        minutes = amount * (60 if unit.startswith(("час", "hour", "h")) else 1)
        delta = timedelta(minutes=minutes)
        spans.append(match.span())

    approximate = False
    if day_offset is None and weekday is None and delta is None:
        match = _FUZZY_RELATIVE_RE.search(cleaned)
        if match:
            factor = _approximate_value(match.group(2), _FUZZY_UNITS)
            if factor is not None:
                delta = timedelta(minutes=int(match.group(1)) * factor)
                spans.append(match.span())
                approximate = True

        if delta is None:
            # Search overlapping word windows, so a preceding title does not
            # consume the beginning of "day after tomorrow".
            for first in re.finditer(rf"\b{_WORD}\b", cleaned):
                candidate = _FUZZY_DAY_RE.match(cleaned, first.start())
                if candidate is None:
                    continue
                for text_candidate in (candidate.group(), first.group()):
                    day_offset = _approximate_value(text_candidate, _FUZZY_DAYS)
                    if day_offset is not None:
                        start = first.start()
                        spans.append((start, start + len(text_candidate)))
                        approximate = True
                        break
                if approximate:
                    break

        if delta is None and day_offset is None:
            for match in _FUZZY_WEEKDAY_RE.finditer(cleaned):
                weekday = _approximate_value(match.group(1), _FUZZY_WEEKDAYS)
                if weekday is not None:
                    spans.append(match.span())
                    approximate = True
                    break

    match = _TIME_RE.search(cleaned)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2) or 0)
        meridiem = (match.group(3) or "").lower()
        if meridiem == "pm" and hour < 12:
            hour += 12
        if meridiem == "am" and hour == 12:
            hour = 0
        if hour <= 23 and minute <= 59:
            time_parts = (hour, minute)
            spans.append(match.span())

    title = _strip_spans(cleaned, spans)

    date_reason = "possible typo in date or interval" if approximate else ""
    if delta is not None:
        # Via UTC: "in 2 hours" means elapsed time even when the clocks change.
        moment = now + delta
        if now.tzinfo is not None:
            moment = (now.astimezone(UTC) + delta).astimezone(now.tzinfo)
        return Capture("event", title, moment, approximate, date_reason)

    if day_offset is None and weekday is None and time_parts is None:
        return Capture("unknown", title, None, True, "no date or time found")

    if weekday is not None:
        ahead = (weekday - now.weekday()) % 7 or 7
        base = now + timedelta(days=ahead)
    else:
        base = now + timedelta(days=day_offset or 0)

    if time_parts is None:
        starts = base.replace(hour=DEFAULT_HOUR, minute=0, second=0, microsecond=0)
        reason = "no time given, defaulted to 09:00"
        if approximate:
            reason = f"{date_reason}; {reason}"
        return Capture("event", title, starts, True, reason)

    hour, minute = time_parts
    starts = base.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if day_offset is None and weekday is None and starts <= now:
        return Capture("event", title, starts, True, "time already passed today")
    return Capture("event", title, starts, approximate, date_reason)


def _strip_spans(text: str, spans: list[tuple[int, int]]) -> str:
    for start, end in sorted(spans, reverse=True):
        text = text[:start] + " " + text[end:]
    return " ".join(text.split()).strip(" ,.-—:")
