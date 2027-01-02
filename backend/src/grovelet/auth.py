"""Reusable authentication dependency for private API routers."""

from collections.abc import Callable
from secrets import compare_digest
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_bearer = HTTPBearer(auto_error=False)


def bearer_guard(token: str) -> Callable[..., None]:
    expected = token.encode("utf-8")

    def require_token(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    ) -> None:
        if not expected:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "Private API is not configured",
            )
        if credentials is None or not compare_digest(
            credentials.credentials.encode("utf-8"), expected
        ):
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED,
                "Invalid or missing bearer token",
                headers={"WWW-Authenticate": "Bearer"},
            )

    return require_token
