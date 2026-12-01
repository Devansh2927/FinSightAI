from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from backend.api.deps import get_current_user, get_db
from backend.core.config import get_settings
from backend.core.security import create_access_token, hash_password, verify_password
from backend.schemas.transaction import Token

router = APIRouter(prefix="/auth", tags=["Authentication"])

# Verified against when the username is unknown, so response time does not reveal valid names.
_DUMMY_HASH = hash_password("not-a-real-password")


@router.post("/login", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends(), db=Depends(get_db)):
    user = db.fetch_one("SELECT username, password_hash, role FROM users WHERE username = :u",
                        {"u": form.username})
    valid = verify_password(form.password, user["password_hash"] if user else _DUMMY_HASH)
    if not user or not valid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect username or password",
                            headers={"WWW-Authenticate": "Bearer"})
    token = create_access_token(user["username"], user["role"], get_settings())
    return Token(access_token=token, username=user["username"], role=user["role"])


@router.get("/me")
def me(user: dict = Depends(get_current_user)):
    return user
