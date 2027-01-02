"""Quick capture over HTTP."""

from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel, Field

from grovelet.api.deps import ConnDep, ServicesDep
from grovelet.api.events import EventOut
from grovelet.capture.service import Draft, capture_phrase
from grovelet.db import transaction

router = APIRouter(tags=["capture"])


class CaptureBody(BaseModel):
    text: str = Field(max_length=500)


class DraftOut(BaseModel):
    title: str
    starts_at: datetime | None
    reason: str


class CaptureOut(BaseModel):
    """Exactly one of the two is set."""

    event: EventOut | None = None
    draft: DraftOut | None = None


@router.post("/capture")
def capture(body: CaptureBody, services: ServicesDep, conn: ConnDep) -> CaptureOut:
    """Create an event, or return a draft to confirm through POST /events."""
    with transaction(conn):
        result = capture_phrase(conn, body.text, services.clock(), services.settings.tz)
    if isinstance(result, Draft):
        return CaptureOut(draft=DraftOut(**vars(result)))
    return CaptureOut(event=EventOut.of(result))
