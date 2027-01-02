"""What a client checks first: is the token right, which timezone is home."""

from fastapi import APIRouter
from pydantic import BaseModel

from grovelet import __version__
from grovelet.api.deps import ConnDep, ServicesDep

router = APIRouter(tags=["status"])


class StatusOut(BaseModel):
    version: str
    home_timezone: str
    notes: int


@router.get("/status")
def read_status(services: ServicesDep, conn: ConnDep) -> StatusOut:
    count = conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0]
    return StatusOut(
        version=__version__,
        home_timezone=services.settings.home_timezone,
        notes=count,
    )
