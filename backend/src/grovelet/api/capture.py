"""Quick capture over HTTP."""

from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel, Field

from grovelet.api.deps import ConnDep, ServicesDep
from grovelet.api.events import EventOut
from grovelet.capture.service import Draft, capture_phrase, read_phrase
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


class PreviewOut(DraftOut):
    """`certain` is true when the phrase can be saved without asking."""

    certain: bool


@router.post("/capture/preview")
def preview(body: CaptureBody, services: ServicesDep) -> PreviewOut:
    """Show what a phrase means while it is being typed. Saves nothing.

    The client then creates the event itself, through its offline queue.
    """
    result = read_phrase(body.text, services.clock(), services.settings.tz)
    if isinstance(result, Draft):
        return PreviewOut(**vars(result), certain=False)
    return PreviewOut(
        title=result.title, starts_at=result.starts_at, reason="", certain=True
    )


@router.post("/capture")
def capture(body: CaptureBody, services: ServicesDep, conn: ConnDep) -> CaptureOut:
    """Create an event, or return a draft to confirm through POST /events."""
    with transaction(conn):
        result = capture_phrase(conn, body.text, services.clock(), services.settings.tz)
    if isinstance(result, Draft):
        return CaptureOut(draft=DraftOut(**vars(result)))
    return CaptureOut(event=EventOut.of(result))
