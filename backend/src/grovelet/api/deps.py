"""Objects that request handlers receive through FastAPI dependencies."""

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Request

from grovelet.attachments import AttachmentStore
from grovelet.config import Settings
from grovelet.db import connect
from grovelet.vault import Vault

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Services:
    """Process-wide objects, created once at startup."""

    settings: Settings
    vault: Vault
    attachments: AttachmentStore
    clock: Clock


def get_services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


ServicesDep = Annotated[Services, Depends(get_services)]


def get_conn(services: ServicesDep) -> Iterator[sqlite3.Connection]:
    with closing(connect(services.settings.db_path)) as conn:
        yield conn


ConnDep = Annotated[sqlite3.Connection, Depends(get_conn)]
