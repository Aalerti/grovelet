"""Input shared by REST and sync, so that both accept exactly the same data."""

from pydantic import AwareDatetime, BaseModel, Field

from grovelet.events import EventInput
from grovelet.reminders import ReminderInput

# A year; the reminder must stay inside what timedelta and a human can handle.
MAX_REMIND_MINUTES = 366 * 24 * 60
MAX_NOTE_CHARS = 2_000_000


class EventBody(BaseModel):
    title: str = Field(max_length=500)
    starts_at: AwareDatetime
    ends_at: AwareDatetime | None = None
    remind_minutes: int = Field(default=15, ge=0, le=MAX_REMIND_MINUTES)
    done: bool = False

    def to_input(self) -> EventInput:
        """Raises ValueError when the fields do not fit together."""
        return EventInput(**dict(self))


class ReminderBody(BaseModel):
    text: str = Field(max_length=1000)
    due_at: AwareDatetime
    done: bool = False

    def to_input(self) -> ReminderInput:
        return ReminderInput(**dict(self))


class NoteText(BaseModel):
    content: str = Field(max_length=MAX_NOTE_CHARS)
