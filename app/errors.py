"""Errors the dashboard needs to tell apart."""

from __future__ import annotations

from fastapi import HTTPException


class CodedError(HTTPException):
    """An error with a stable code. `public_detail` is what a visitor sees instead."""

    def __init__(self, status_code: int, code: str, detail: str, public_detail: str | None = None, retry_after: int | None = None) -> None:
        super().__init__(status_code=status_code, detail=detail, headers={"Retry-After": str(retry_after)} if retry_after else None)
        self.code = code
        self.public_detail = public_detail or detail
        self.retry_after = retry_after
