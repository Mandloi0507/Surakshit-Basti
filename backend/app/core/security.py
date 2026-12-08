"""
API-key security dependency for mutating administrative endpoints.
- In development/test (`APP_ENV != 'production'`): if `ADMIN_API_KEY` is unset, routes remain open for local dev convenience.
- In production (`APP_ENV == 'production'`): fails closed (503) if `ADMIN_API_KEY` is missing, and enforces `X-API-Key` via constant-time comparison.
"""
import secrets
from typing import Optional
from fastapi import Header, HTTPException

from backend.app.core.settings import get_settings


def require_admin_key(x_api_key: Optional[str] = Header(default=None)) -> None:
    settings = get_settings()
    configured_key = getattr(settings, "ADMIN_API_KEY", None)
    is_prod = str(getattr(settings, "APP_ENV", "development")).lower() == "production"

    if not configured_key:
        if is_prod:
            raise HTTPException(
                status_code=503,
                detail="Administrative endpoint disabled: ADMIN_API_KEY is not configured in production.",
            )
        return

    if not x_api_key or not secrets.compare_digest(x_api_key, configured_key):
        raise HTTPException(status_code=403, detail="Invalid or missing X-API-Key for administrative action")
