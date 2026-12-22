"""Optional shared-password gate for the API."""

from __future__ import annotations

import hmac

from fastapi import Header, HTTPException

from .config import settings


async def require_password(authorization: str = Header(default="")) -> None:
    if not settings.app_password:
        return
    scheme, _, supplied = authorization.partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(
        supplied.encode(), settings.app_password.encode()
    ):
        raise HTTPException(status_code=401, detail="Password required")
