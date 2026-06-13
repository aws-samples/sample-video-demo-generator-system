"""Authentication models."""

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    """Login request payload."""

    api_key: str = Field(min_length=1)


class LoginResponse(BaseModel):
    """Login response with session info."""

    authenticated: bool
    user_id: str = ""
    expires_at: str = ""


class AuthConfig(BaseModel):
    """Authentication configuration."""

    cookie_ttl_hours: int = 8
    api_rate_limit: int = 1000
    signed_cookie_key_id: str = ""
