"""JWT authentication, role checks, and small per-process API rate limiting."""

from __future__ import annotations

import json
import os
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from fastapi import Depends, HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


def auth_enabled() -> bool:
    return os.getenv("INCIDENTIQ_AUTH_ENABLED", "0").strip().casefold() in {"1", "true", "yes"}


def _users() -> dict[str, Any]:
    raw = os.getenv("INCIDENTIQ_USERS_JSON", "{}")
    try:
        users = json.loads(raw)
        return users if isinstance(users, dict) else {}
    except json.JSONDecodeError:
        return {}


def _secret() -> str:
    secret = os.getenv("INCIDENTIQ_JWT_SECRET", "")
    if auth_enabled() and len(secret) < 32:
        raise HTTPException(status_code=503, detail="Set INCIDENTIQ_JWT_SECRET to at least 32 characters before enabling authentication.")
    return secret or "local-development-only-secret-change-before-deploying"


def issue_token(username: str, role: str) -> str:
    try:
        import jwt
    except ImportError as error:
        raise HTTPException(status_code=503, detail="PyJWT is not installed.") from error
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": username, "role": role, "iat": now, "exp": now + timedelta(minutes=60)},
        _secret(),
        algorithm="HS256",
    )


def authenticate(username: str, password: str) -> dict[str, str] | None:
    if not auth_enabled():
        if username and password:
            return {"username": username[:120], "role": "admin"}
        return None
    user = _users().get(username)
    if not isinstance(user, dict) or not isinstance(user.get("password_hash"), str):
        return None
    try:
        from pwdlib import PasswordHash

        valid = PasswordHash.recommended().verify(password, user["password_hash"])
    except Exception:
        valid = False
    if not valid:
        return None
    role = user.get("role", "operator")
    if role not in {"operator", "oncall", "admin"}:
        return None
    return {"username": username, "role": role}


async def get_current_user(request: Request) -> dict[str, str]:
    if not auth_enabled():
        return {"username": "local-operator", "role": "admin"}
    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.casefold() != "bearer" or not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token required.", headers={"WWW-Authenticate": "Bearer"})
    try:
        import jwt

        payload = jwt.decode(token, _secret(), algorithms=["HS256"])
        username = str(payload.get("sub", ""))
        role = str(payload.get("role", "operator"))
        if not username or role not in {"operator", "oncall", "admin"}:
            raise ValueError("invalid claims")
        return {"username": username, "role": role}
    except Exception as error:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token is invalid or expired.", headers={"WWW-Authenticate": "Bearer"}) from error


def require_roles(*roles: str) -> Callable:
    async def dependency(user: dict[str, str] = Depends(get_current_user)):
        if user.get("role") not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your role cannot perform this action.")
        return user
    return dependency


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Small local limiter; use the optional Redis cache for shared deployment state."""

    def __init__(self, app, requests_per_minute: int = 120, login_per_minute: int = 10):
        super().__init__(app)
        self.requests_per_minute = requests_per_minute
        self.login_per_minute = login_per_minute
        self._requests: dict[str, deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path in {"/health", "/metrics", "/docs", "/openapi.json", "/redoc"}:
            return await call_next(request)
        identity = request.client.host if request.client else "unknown"
        key = f"{identity}:{'login' if path == '/auth/token' else 'api'}"
        max_requests = self.login_per_minute if path == "/auth/token" else self.requests_per_minute
        now = time.monotonic()
        bucket = self._requests[key]
        while bucket and now - bucket[0] >= 60:
            bucket.popleft()
        if len(bucket) >= max_requests:
            return JSONResponse({"detail": "Rate limit exceeded; retry in a minute."}, status_code=429, headers={"Retry-After": "60"})
        bucket.append(now)
        return await call_next(request)


class AuthenticationMiddleware(BaseHTTPMiddleware):
    """Require bearer auth for application APIs while keeping login and static UI public."""

    PUBLIC_PATHS = {"/", "/health", "/health/ready", "/metrics", "/docs", "/openapi.json", "/redoc", "/auth/token", "/favicon.ico"}

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path in self.PUBLIC_PATHS or path.startswith("/assets/"):
            return await call_next(request)
        try:
            await get_current_user(request)
        except HTTPException as error:
            return JSONResponse(
                {"detail": error.detail},
                status_code=error.status_code,
                headers=error.headers,
            )
        return await call_next(request)


if __name__ == "__main__":
    import getpass

    password = getpass.getpass("Password to hash: ")
    confirmation = getpass.getpass("Confirm password: ")
    if not password or password != confirmation:
        raise SystemExit("Passwords must be non-empty and match.")
    try:
        from pwdlib import PasswordHash

        print(PasswordHash.recommended().hash(password))
    except ImportError as error:
        raise SystemExit("Install requirements.txt first to use Argon2 password hashing.") from error
