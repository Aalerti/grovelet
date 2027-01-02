from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, closing

from fastapi import APIRouter, Depends, FastAPI

from grovelet import __version__
from grovelet.api import (
    attachments,
    capture,
    cron_rules,
    daily,
    devices,
    events,
    notes,
    reminders,
    search,
    status,
    sync,
)
from grovelet.api.deps import Clock, Services, utc_now
from grovelet.attachments import AttachmentStore
from grovelet.auth import bearer_guard
from grovelet.config import Settings, load_settings
from grovelet.db import connect, init_db, rebuild_index, transaction
from grovelet.notifications import Channel
from grovelet.scheduler import Heartbeat
from grovelet.sync.log import reconcile_notes
from grovelet.telegram.channel import TelegramChannel
from grovelet.telegram.client import open_telegram
from grovelet.telegram.poller import Poller
from grovelet.vault import Vault

# Enough for the longest note; uploads raise the limit for their own route.
MAX_BODY_BYTES = 10 * 1024 * 1024


def create_app(settings: Settings | None = None, clock: Clock = utc_now) -> FastAPI:
    config = settings if settings is not None else load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Disk is touched here, not at import time.
        vault = Vault(config.vault_dir)
        with closing(connect(config.db_path)) as conn:
            init_db(conn)
            rebuild_index(conn, vault)
            with transaction(conn):
                reconcile_notes(conn)
        app.state.services = Services(
            settings=config,
            vault=vault,
            attachments=AttachmentStore(vault.root),
            clock=clock,
        )
        channels: dict[str, Channel] = {}
        telegram = open_telegram(config)
        if telegram is not None and config.telegram_chat_id is not None:
            channels["telegram"] = TelegramChannel(telegram, config.telegram_chat_id)
        heartbeat = Heartbeat(config, channels, clock)
        poller = Poller(config, vault, telegram, clock) if telegram else None
        if config.scheduler_enabled:
            heartbeat.start()
            if poller is not None:
                poller.start()
        try:
            yield
        finally:
            if config.scheduler_enabled:
                if poller is not None:
                    poller.stop()
                heartbeat.stop()
            if telegram is not None:
                telegram.close()

    app = FastAPI(
        title="Grovelet",
        version=__version__,
        lifespan=lifespan,
        max_body_size=MAX_BODY_BYTES,
    )

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    private = APIRouter(
        prefix="/api/v1", dependencies=[Depends(bearer_guard(config.api_token))]
    )
    for module in (
        status,
        events,
        reminders,
        cron_rules,
        devices,
        capture,
        daily,
        notes,
        attachments,
        search,
        sync,
    ):
        private.include_router(module.router)
    app.include_router(private)

    return app


app = create_app()
