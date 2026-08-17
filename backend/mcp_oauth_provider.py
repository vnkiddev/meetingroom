"""
OAuth 2.0 Authorization Server Provider for MCP HTTP transport.

Implements OAuthAuthorizationServerProvider using the existing JWT auth system.
Flow: Authorization Code Grant with PKCE (required by MCP spec).

Storage: in-memory (dict).  For production scale, replace with Redis.
"""
import hashlib
import logging
import secrets
import time
from typing import Any
from urllib.parse import urlencode

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    OAuthAuthorizationServerProvider,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

from auth import LocalAuthProvider, create_access_token, get_password_hash
from config import settings
from database import SessionLocal
from models import User

logger = logging.getLogger(__name__)

_auth_provider = LocalAuthProvider()

# ── In-memory stores (replace with Redis for multi-instance deployments) ──────
_clients: dict[str, OAuthClientInformationFull] = {}
_auth_codes: dict[str, dict[str, Any]] = {}   # code → {client_id, redirect_uri, user_id, pkce, exp}
_access_tokens: dict[str, dict[str, Any]] = {}  # token → {user_id, client_id, exp}

# ── Pre-registered internal client (for AI assistants like Claude Desktop) ────
_INTERNAL_CLIENT_ID = "mcp-internal"
_INTERNAL_CLIENT: OAuthClientInformationFull = OAuthClientInformationFull(
    client_id=_INTERNAL_CLIENT_ID,
    client_name="MCP Internal Client",
    # Broad localhost redirect — MCP clients (Claude Desktop, etc.) register their own
    # specific redirect URI via dynamic client registration at /oauth/register
    redirect_uris=["http://localhost:3000", "http://127.0.0.1:3000"],
    grant_types=["authorization_code"],
    response_types=["code"],
    token_endpoint_auth_method="none",  # public client (PKCE required)
)
_clients[_INTERNAL_CLIENT_ID] = _INTERNAL_CLIENT

CODE_TTL = 300    # 5 minutes
TOKEN_TTL = settings.JWT_EXPIRE_MINUTES * 60


class MRBAuthProvider(OAuthAuthorizationServerProvider):
    """
    OAuth 2.0 provider backed by the Meeting Room Booking auth system.

    - authorize()           → returns HTML login form URL (handled by /oauth/login)
    - exchange_authorization_code() → verifies code, returns JWT access token
    - load_access_token()   → validates existing JWT
    """

    # ── Client registry ──────────────────────────────────────────────────────

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        return _clients.get(client_id)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        logger.info("Registering OAuth client: %s (%s)", client_info.client_id, client_info.client_name)
        _clients[client_info.client_id] = client_info

    # ── Authorization code flow ───────────────────────────────────────────────

    async def authorize(
        self,
        client: OAuthClientInformationFull,
        params: AuthorizationParams,
    ) -> str:
        """
        Return the URL of our login page.  The login page will:
        1. Show email/password form
        2. On success, create an auth code and redirect to params.redirect_uri
        """
        # Stash params so /oauth/login can read them by state
        state = params.state or secrets.token_urlsafe(16)
        _auth_codes[f"__pending__{state}"] = {
            "client_id": client.client_id,
            "redirect_uri": str(params.redirect_uri) if params.redirect_uri else None,
            "code_challenge": params.code_challenge,
            "scopes": list(params.scopes) if params.scopes else [],
            "state": state,
        }
        # Return our login page URL; MCP SDK will redirect the user there
        return f"/oauth/login?state={state}"

    async def load_authorization_code(
        self,
        client: OAuthClientInformationFull,
        authorization_code: str,
    ) -> AuthorizationCode | None:
        entry = _auth_codes.get(authorization_code)
        if not entry:
            return None
        if entry.get("exp", 0) < time.time():
            del _auth_codes[authorization_code]
            return None
        if entry.get("client_id") != client.client_id:
            return None
        return AuthorizationCode(
            code=authorization_code,
            client_id=client.client_id,
            redirect_uri=entry.get("redirect_uri"),  # type: ignore[arg-type]
            redirect_uri_provided_explicitly=bool(entry.get("redirect_uri")),
            expires_at=entry["exp"],
            scopes=entry.get("scopes", []),
            code_challenge=entry.get("code_challenge"),
        )

    async def exchange_authorization_code(
        self,
        client: OAuthClientInformationFull,
        authorization_code: AuthorizationCode,
    ) -> OAuthToken:
        entry = _auth_codes.pop(authorization_code.code, None)
        if not entry:
            raise ValueError("Authorization code not found or already used")

        user_id = entry["user_id"]
        jwt = create_access_token(data={"sub": str(user_id)})
        exp = int(time.time()) + TOKEN_TTL
        _access_tokens[jwt] = {"user_id": user_id, "client_id": client.client_id, "exp": exp}

        return OAuthToken(
            access_token=jwt,
            token_type="bearer",
            expires_in=TOKEN_TTL,
            scope=" ".join(entry.get("scopes", ["mcp"])),
        )

    # ── Token validation ──────────────────────────────────────────────────────

    async def load_access_token(self, token: str) -> Any | None:
        from jose import JWTError, jwt as jose_jwt
        try:
            payload = jose_jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
            user_id = int(payload.get("sub", 0))
            if not user_id:
                return None
        except (JWTError, ValueError):
            return None

        # Extract expiry from JWT payload
        expires_at: int | None = None
        try:
            exp = payload.get("exp")
            if exp:
                expires_at = int(exp)
        except (TypeError, ValueError):
            pass

        db = SessionLocal()
        try:
            user = db.query(User).filter(User.id == user_id).first()
            if not user:
                return None
            return AccessToken(
                token=token,
                client_id=_INTERNAL_CLIENT_ID,
                scopes=["mcp"],
                expires_at=expires_at,
            )
        finally:
            db.close()

    # ── Refresh tokens (not implemented — short-lived JWTs are fine internally) ─

    async def load_refresh_token(self, client: OAuthClientInformationFull, refresh_token: str) -> None:
        return None

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: Any, scopes: list[str]
    ) -> OAuthToken:
        raise NotImplementedError("Refresh tokens not supported; please re-authenticate")

    async def revoke_token(self, token: Any) -> None:
        # For JWTs we can't truly revoke — log it and rely on expiry
        logger.info("Token revocation requested (JWT-based, expires naturally)")


# ── Helpers called by /oauth/login route ─────────────────────────────────────

def create_auth_code_for_user(state: str, user_id: int) -> tuple[str, str | None]:
    """
    After successful login, create an auth code linked to the pending state.
    Returns (code, redirect_uri_with_code).
    """
    pending_key = f"__pending__{state}"
    pending = _auth_codes.pop(pending_key, None)
    if not pending:
        raise ValueError("Invalid or expired state parameter")

    code = secrets.token_urlsafe(32)
    _auth_codes[code] = {
        **pending,
        "user_id": user_id,
        "exp": time.time() + CODE_TTL,
    }

    redirect_uri = pending.get("redirect_uri")
    if redirect_uri:
        params: dict[str, str] = {"code": code}
        if pending.get("state"):
            params["state"] = pending["state"]
        final_url = f"{redirect_uri}?{urlencode(params)}"
    else:
        final_url = None

    return code, final_url


def authenticate_user(email: str, password: str) -> User | None:
    """Validate email/password, return User or None."""
    db = SessionLocal()
    try:
        return _auth_provider.authenticate(email, password, db)
    finally:
        db.close()
