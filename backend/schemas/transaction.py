from __future__ import annotations

from pydantic import BaseModel


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    role: str


class Page(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[dict]
