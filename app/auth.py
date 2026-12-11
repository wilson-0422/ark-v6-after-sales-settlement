"""Demo operator auth, local simulation only.

A single demo operator account. Login returns a static bearer token;
every protected endpoint checks for it. There is no real user data and
no real money anywhere in this simulation.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from .config import DEMO_PASSWORD, DEMO_TOKEN, DEMO_USERNAME

router = APIRouter(prefix="/api/auth", tags=["auth"])
_bearer = HTTPBearer(auto_error=False)


class LoginBody(BaseModel):
    username: str
    password: str


@router.post("/login")
def api_login(body: LoginBody):
    if body.username != DEMO_USERNAME or body.password != DEMO_PASSWORD:
        raise HTTPException(status_code=401, detail="invalid credentials")
    return {"access_token": DEMO_TOKEN, "token_type": "bearer"}


def require_operator(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> str:
    if creds is None or creds.credentials != DEMO_TOKEN:
        raise HTTPException(status_code=401, detail="missing or invalid token")
    return DEMO_USERNAME
