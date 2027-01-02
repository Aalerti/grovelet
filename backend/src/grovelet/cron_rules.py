"""Recurring messages by cron rule: "every Monday at 9:00, review the week"."""

import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from apscheduler.triggers.cron import CronTrigger

from grovelet.events import as_utc, utc_text

_DAYS = ("sun", "mon", "tue", "wed", "thu", "fri", "sat")
_DAY_NUMBER = {name: number for number, name in enumerate(_DAYS)} | {
    str(number): number % 7 for number in range(8)
}
_DAY_ITEM = re.compile(r"(\*|\w+)(?:-(\w+))?(?:/(\d+))?")


class CronSchedule:
    """Five-field cron expression in the owner's home timezone."""

    def __init__(self, expression: str, home: ZoneInfo) -> None:
        fields = expression.split()
        if len(fields) != 5:
            raise ValueError(
                "a cron rule has five fields: minute hour day month weekday"
            )
        fields[4] = _weekdays(fields[4])
        self._trigger = CronTrigger.from_crontab(" ".join(fields), timezone=home)

    def next_after(self, moment: datetime) -> datetime | None:
        """The first run strictly later than the moment."""
        found: datetime | None = self._trigger.get_next_fire_time(
            None, moment + timedelta(microseconds=1)
        )
        return None if found is None else as_utc(found)


def _weekdays(field: str) -> str:
    """Rewrite weekdays by name: cron counts from Sunday, APScheduler from Monday."""
    days: set[int] = set()
    for item in field.lower().split(","):
        match = _DAY_ITEM.fullmatch(item)
        if match is None:
            raise ValueError(f"unknown weekday: {item}")
        first, last, step = match.group(1), match.group(2), int(match.group(3) or 1)
        if first == "*" and last is None:
            start, length = 0, 7
        elif first in _DAY_NUMBER and (last is None or last in _DAY_NUMBER):
            start = _DAY_NUMBER[first]
            # fri-mon wraps around the week; a single day with a step runs to Saturday.
            if last is not None:
                length = (_DAY_NUMBER[last] - start) % 7 + 1
                if length == 1 and first != last:
                    length = 7  # "0-7": both ends are Sunday
            else:
                length = 7 - start if match.group(3) else 1
        else:
            raise ValueError(f"unknown weekday: {item}")
        if step < 1:
            raise ValueError("a step must be positive")
        days.update((start + offset) % 7 for offset in range(0, length, step))
    return "*" if len(days) == 7 else ",".join(_DAYS[day] for day in sorted(days))


@dataclass(frozen=True)
class CronRuleInput:
    text: str
    cron: str
    enabled: bool = True


@dataclass(frozen=True)
class CronRule:
    id: int
    data: CronRuleInput
    created_at: datetime
    updated_at: datetime


def validate_rule(data: CronRuleInput, home: ZoneInfo, now: datetime) -> CronRuleInput:
    text, cron = data.text.strip(), " ".join(data.cron.split())
    if not text:
        raise ValueError("rule text is required")
    if CronSchedule(cron, home).next_after(now) is None:
        raise ValueError("this rule never runs")  # for example, February 30
    return CronRuleInput(text, cron, data.enabled)


_COLUMNS = "id, text, cron, enabled, created_at, updated_at"


def _from_row(row: sqlite3.Row) -> CronRule:
    return CronRule(
        id=int(row["id"]),
        data=CronRuleInput(str(row["text"]), str(row["cron"]), bool(row["enabled"])),
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


def create_rule(
    conn: sqlite3.Connection, data: CronRuleInput, now: datetime
) -> CronRule:
    stamp = utc_text(now)
    row = conn.execute(
        "INSERT INTO cron_rules (text, cron, enabled, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?) RETURNING " + _COLUMNS,  # noqa: S608
        (data.text, data.cron, data.enabled, stamp, stamp),
    ).fetchone()
    return _from_row(row)


def list_rules(conn: sqlite3.Connection) -> list[CronRule]:
    rows = conn.execute("SELECT " + _COLUMNS + " FROM cron_rules ORDER BY id")  # noqa: S608
    return [_from_row(row) for row in rows]


def update_rule(
    conn: sqlite3.Connection, rule_id: int, data: CronRuleInput, now: datetime
) -> CronRule | None:
    row = conn.execute(
        "UPDATE cron_rules SET text = ?, cron = ?, enabled = ?, updated_at = ? "
        "WHERE id = ? RETURNING " + _COLUMNS,  # noqa: S608
        (data.text, data.cron, data.enabled, utc_text(now), rule_id),
    ).fetchone()
    return None if row is None else _from_row(row)


def delete_rule(conn: sqlite3.Connection, rule_id: int) -> bool:
    return conn.execute("DELETE FROM cron_rules WHERE id = ?", (rule_id,)).rowcount == 1
