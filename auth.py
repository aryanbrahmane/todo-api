"""
Supabase Auth client initialization and authentication helpers (Week 2 / Assignment A4).
"""

from dataclasses import dataclass
from datetime import datetime
import logging
import os
from typing import Any, Dict, Optional

from dotenv import load_dotenv
from fastapi import Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase import Client, ClientOptions, create_client
from supabase_auth.errors import AuthApiError, AuthError

load_dotenv()

logger = logging.getLogger("todo_api.auth")

_supabase_client: Optional[Client] = None


class AuthServiceError(Exception):
    """Domain error for auth endpoints, serialized as JSON {'error': message}."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def is_supabase_configured() -> bool:
    """Returns True when non-placeholder SUPABASE_URL and SUPABASE_KEY are set."""
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_KEY", "").strip()
    if not url or not key:
        return False
    if "your-project-ref" in url or "your-supabase-anon-key" in key:
        return False
    return True


def init_supabase() -> Optional[Client]:
    """Initializes the stateless Supabase client from environment variables."""
    global _supabase_client
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_KEY", "").strip()
    if not is_supabase_configured():
        _supabase_client = None
        logger.warning(
            "Supabase credentials not configured; set SUPABASE_URL and SUPABASE_KEY in .env to enable auth endpoints."
        )
        return None

    # Disable client-side session persistence so one backend instance never shares sessions across users.
    options = ClientOptions(auto_refresh_token=False, persist_session=False)
    _supabase_client = create_client(url, key, options=options)
    logger.info("Server running and connected to Supabase (%s)", url)
    return _supabase_client


def get_supabase_client() -> Client:
    """Returns the initialized Supabase client or raises AuthServiceError if unconfigured."""
    if _supabase_client is None:
        client = init_supabase()
        if client is None:
            raise AuthServiceError(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "Supabase Auth is not configured. Set SUPABASE_URL and SUPABASE_KEY in .env.",
            )
    return _supabase_client


def serialize_user(user: Any) -> Optional[Dict[str, Any]]:
    """Extracts safe public metadata from a Supabase User object."""
    if user is None:
        return None
    if isinstance(user, dict):
        return {
            "id": user.get("id"),
            "email": user.get("email"),
            "role": user.get("role"),
            "created_at": user.get("created_at"),
            "app_metadata": user.get("app_metadata") or {},
        }
    created_at = getattr(user, "created_at", None)
    if isinstance(created_at, datetime):
        created_at = created_at.isoformat()
    return {
        "id": str(getattr(user, "id", "")),
        "email": getattr(user, "email", None),
        "role": getattr(user, "role", None),
        "created_at": created_at,
        "app_metadata": getattr(user, "app_metadata", None) or {},
    }


def signup_user(email: str, password: str) -> Dict[str, Any]:
    """Registers a new user via Supabase Auth without hashing or storing passwords locally."""
    client = get_supabase_client()
    try:
        response = client.auth.sign_up({"email": email, "password": password})
    except AuthApiError as exc:
        raise AuthServiceError(status.HTTP_400_BAD_REQUEST, exc.message) from exc
    except AuthError as exc:
        raise AuthServiceError(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    if response.user is None:
        raise AuthServiceError(status.HTTP_400_BAD_REQUEST, "Sign up failed")

    return {"user": serialize_user(response.user)}


def login_user(email: str, password: str) -> Dict[str, Any]:
    """Authenticates credentials via Supabase Auth and returns JWT access + refresh tokens."""
    client = get_supabase_client()
    try:
        response = client.auth.sign_in_with_password({"email": email, "password": password})
    except (AuthApiError, AuthError) as exc:
        raise AuthServiceError(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid login credentials",
        ) from exc

    if response.session is None or not getattr(response.session, "access_token", None):
        raise AuthServiceError(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid login credentials",
        )

    return {
        "access_token": response.session.access_token,
        "refresh_token": response.session.refresh_token,
        "token_type": getattr(response.session, "token_type", None) or "bearer",
        "expires_in": getattr(response.session, "expires_in", None),
        "user": serialize_user(response.user),
    }


def verify_access_token(token: str) -> Dict[str, Any]:
    """Verifies a Supabase JWT via network call and returns safe user metadata."""
    client = get_supabase_client()
    try:
        response = client.auth.get_user(token)
    except (AuthApiError, AuthError) as exc:
        raise AuthServiceError(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid or expired token",
        ) from exc

    user = getattr(response, "user", None) if response is not None else None
    if user is None:
        raise AuthServiceError(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid or expired token",
        )

    return serialize_user(user)


@dataclass(frozen=True)
class AuthContext:
    """Verified user metadata and bearer token injected into protected routes."""

    user: Dict[str, Any]
    token: str


bearer_scheme = HTTPBearer(
    scheme_name="HTTPBearer",
    bearerFormat="JWT",
    description="Paste the access_token returned by POST /auth/login.",
    auto_error=False,
)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(bearer_scheme),
) -> AuthContext:
    """Reusable FastAPI dependency that extracts and verifies the caller's Bearer JWT."""
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        raise AuthServiceError(status.HTTP_401_UNAUTHORIZED, "Access token required")
    token = credentials.credentials.strip()
    user = verify_access_token(token)
    return AuthContext(user=user, token=token)


def logout_user(token: str) -> None:
    """Ends the user's Supabase Auth session using their verified access token."""
    client = get_supabase_client()
    try:
        client.auth.admin.sign_out(token, "global")
    except (AuthApiError, AuthError) as exc:
        raise AuthServiceError(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid or expired token",
        ) from exc
