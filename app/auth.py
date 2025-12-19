from __future__ import annotations

from fastapi import Request

from app.settings import ADMIN_PASSWORD, ADMIN_USERNAME


def is_admin(request: Request) -> bool:
    return bool(request.session.get("is_admin"))


def check_credentials(username: str, password: str) -> bool:
    return username == ADMIN_USERNAME and password == ADMIN_PASSWORD


