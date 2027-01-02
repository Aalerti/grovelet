"""Background heartbeat: every few seconds collect due items and deliver them."""

from collections.abc import Callable, Mapping
from contextlib import closing
from datetime import UTC, datetime

from apscheduler.schedulers.background import BackgroundScheduler

from grovelet.config import Settings
from grovelet.db import connect, transaction
from grovelet.due import collect_due
from grovelet.notifications import Channel, deliver_pending

TICK_SECONDS = 20


class Heartbeat:
    def __init__(
        self,
        settings: Settings,
        channels: Mapping[str, Channel],
        clock: Callable[[], datetime],
    ) -> None:
        self._settings = settings
        self._channels = channels
        self._clock = clock
        self._scheduler = BackgroundScheduler(timezone=UTC)

    def tick(self) -> None:
        with closing(connect(self._settings.db_path)) as conn:
            now = self._clock()
            with transaction(conn):
                collect_due(conn, now, self._settings.tz)
            # The network is slow, so the write lock is already released here.
            deliver_pending(conn, self._channels, now)

    def start(self) -> None:
        self._scheduler.add_job(
            self.tick,
            "interval",
            seconds=TICK_SECONDS,
            next_run_time=datetime.now(UTC),
            max_instances=1,  # a slow run must not overlap with the next one
            coalesce=True,
            misfire_grace_time=None,
        )
        self._scheduler.start()

    def stop(self) -> None:
        self._scheduler.shutdown(wait=True)
