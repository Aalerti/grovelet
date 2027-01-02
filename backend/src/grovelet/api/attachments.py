"""Images and files for notes. The ID is the SHA-256 of the bytes."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel

from grovelet.api.deps import ConnDep, ServicesDep
from grovelet.attachments import (
    DEFAULT_MEDIA_TYPE,
    Attachment,
    describe,
    save_attachment,
)
from grovelet.db import transaction

router = APIRouter(tags=["attachments"])

MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024


class AttachmentOut(BaseModel):
    id: str
    name: str
    media_type: str
    size: int


@router.post(
    "/attachments",
    status_code=status.HTTP_201_CREATED,
    max_body_size=MAX_ATTACHMENT_BYTES,
)
async def upload(
    request: Request,
    name: Annotated[str, Query(min_length=1, max_length=255)],
    services: ServicesDep,
    conn: ConnDep,
) -> AttachmentOut:
    """The request body is the file itself; Content-Type is its type."""
    data = await request.body()

    def store() -> Attachment:
        with transaction(conn):
            return save_attachment(
                conn,
                services.attachments,
                data,
                name=name,
                media_type=request.headers.get("content-type", DEFAULT_MEDIA_TYPE),
                now=services.clock(),
            )

    return AttachmentOut(**vars(await run_in_threadpool(store)))


@router.get("/attachments/{blob_id}", response_class=FileResponse)
def download(blob_id: str, services: ServicesDep, conn: ConnDep) -> FileResponse:
    try:
        path = services.attachments.find(blob_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    if path is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "attachment not found")
    # The file is the truth: without its description it is still served.
    info = describe(conn, blob_id)
    return FileResponse(
        path,
        media_type=info.media_type if info else DEFAULT_MEDIA_TYPE,
        filename=info.name if info else blob_id,
        headers={
            # Never let a browser run an uploaded file as a page of this site.
            "X-Content-Type-Options": "nosniff",
            # The ID is the hash of the bytes, so the content cannot change.
            "Cache-Control": "private, max-age=31536000, immutable",
        },
    )
