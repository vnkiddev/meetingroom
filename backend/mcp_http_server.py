"""
MCP HTTP Server — Streamable HTTP transport with OAuth 2.0.

Deploy independently:
    uvicorn mcp_http_server:app --host 0.0.0.0 --port 8002

Or mount into the main FastAPI app via main.py (see MCP_MOUNT_PATH env var).

MCP endpoint:  POST /mcp   (Streamable HTTP)
OAuth endpoints (auto-registered by FastMCP):
    GET  /.well-known/oauth-authorization-server
    GET  /oauth/authorize
    POST /oauth/token
    POST /oauth/register   (dynamic client registration)
Custom login page (this codebase):
    GET/POST /oauth/login
"""
import logging
import sys
import os
from datetime import datetime
from typing import Optional

from mcp.server.fastmcp import FastMCP
from starlette.applications import Starlette
from starlette.routing import Mount

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import settings
from database import SessionLocal
from models import Location, Room, User
from mcp_oauth_provider import MRBAuthProvider
from services.booking_service import (
    check_overlap,
    create_booking,
    get_bookings,
    get_rooms,
)
from routers.oauth_router import router as oauth_login_router

logger = logging.getLogger(__name__)

# ── OAuth / AuthSettings ──────────────────────────────────────────────────────
_mcp_public_url = os.getenv("MCP_PUBLIC_URL", "http://localhost:8002").rstrip("/")

from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions

_auth_settings = AuthSettings(
    issuer_url=_mcp_public_url,           # type: ignore[arg-type]
    resource_server_url=_mcp_public_url,  # type: ignore[arg-type]
    client_registration_options=ClientRegistrationOptions(
        enabled=True,                      # allow dynamic client registration
        valid_scopes=["mcp"],
        default_scopes=["mcp"],
    ),
)

# ── FastMCP with OAuth provider ───────────────────────────────────────────────
mcp = FastMCP(
    name="Meeting Room Booking",
    instructions=(
        "Book meeting rooms across 3 company offices: HCM, Quang Trung (QT), Trần Duy Hưng (TDH). "
        "Use list_rooms to find available rooms, check_availability before booking, "
        "create_booking to reserve, and list_my_bookings to view existing reservations."
    ),
    auth_server_provider=MRBAuthProvider(),
    auth=_auth_settings,
    port=int(os.getenv("MCP_PORT", "8002")),
    host=os.getenv("MCP_HOST", "0.0.0.0"),
)


# ── Helper ────────────────────────────────────────────────────────────────────

def _fmt(dt: datetime) -> str:
    return dt.strftime("%d/%m/%Y %H:%M")


# ── Tool: list_rooms ──────────────────────────────────────────────────────────

@mcp.tool()
def list_rooms(
    location: Optional[str] = None,
    min_capacity: Optional[int] = None,
    needs_projector: Optional[bool] = None,
    needs_camera: Optional[bool] = None,
) -> list[dict]:
    """
    List available meeting rooms with optional filters.

    Args:
        location: Location name or alias — "HCM", "QT" / "Quang Trung", "TDH" / "Trần Duy Hưng"
        min_capacity: Minimum number of seats required
        needs_projector: True to show only rooms with a projector
        needs_camera: True to show only rooms with a camera (video conferencing)

    Returns:
        List of rooms with id, name, alias, capacity, has_projector, has_camera, location info.
    """
    db = SessionLocal()
    try:
        location_id: Optional[int] = None
        if location:
            loc = (
                db.query(Location)
                .filter((Location.name == location) | (Location.alias == location))
                .first()
            )
            if loc:
                location_id = loc.id
            else:
                return [{"error": f"Không tìm thấy chi nhánh '{location}'. Dùng: HCM, QT, TDH"}]

        rooms = get_rooms(
            db=db,
            location_id=location_id,
            min_capacity=min_capacity,
            needs_projector=needs_projector,
            needs_camera=needs_camera,
        )
        return [
            {
                "id": r.id,
                "name": r.name,
                "alias": r.alias,
                "capacity": r.capacity,
                "has_projector": r.has_projector,
                "has_camera": r.has_camera,
                "location": r.location.name if r.location else None,
                "location_alias": r.location.alias if r.location else None,
            }
            for r in rooms
        ]
    finally:
        db.close()


# ── Tool: check_availability ──────────────────────────────────────────────────

@mcp.tool()
def check_availability(
    room_id: int,
    start_time: str,
    end_time: str,
) -> dict:
    """
    Check if a room is free during a time slot.

    Args:
        room_id: Room ID (from list_rooms)
        start_time: ISO 8601 datetime, e.g. "2026-06-15T09:00:00"
        end_time:   ISO 8601 datetime, e.g. "2026-06-15T10:00:00"

    Returns:
        {"available": bool, "conflicts": [...]} — conflicts list only populated when not available.
    """
    db = SessionLocal()
    try:
        start = datetime.fromisoformat(start_time)
        end = datetime.fromisoformat(end_time)
        if end <= start:
            return {"available": False, "conflicts": [], "error": "end_time phải sau start_time"}

        conflicts = check_overlap(db, room_id, start, end)
        return {
            "available": len(conflicts) == 0,
            "conflicts": [
                {
                    "booking_id": c.id,
                    "title": c.title,
                    "start": _fmt(c.start_time),
                    "end": _fmt(c.end_time),
                }
                for c in conflicts
            ],
        }
    finally:
        db.close()


# ── Tool: create_booking ──────────────────────────────────────────────────────

@mcp.tool()
def create_booking_tool(
    room_id: int,
    title: str,
    start_time: str,
    end_time: str,
    user_email: str,
    attendees: Optional[list[str]] = None,
    notes: Optional[str] = None,
) -> dict:
    """
    Create a room booking.

    Args:
        room_id:    Room ID (from list_rooms)
        title:      Meeting title
        start_time: ISO 8601, e.g. "2026-06-15T09:00:00"
        end_time:   ISO 8601, e.g. "2026-06-15T10:00:00"
        user_email: Email of the person making the booking
        attendees:  Optional list of attendee emails
        notes:      Optional meeting notes

    Returns:
        Booking details or error message.
    """
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == user_email).first()
        if not user:
            return {"error": f"Người dùng '{user_email}' không tồn tại"}

        start = datetime.fromisoformat(start_time)
        end = datetime.fromisoformat(end_time)
        if end <= start:
            return {"error": "end_time phải sau start_time"}

        attendees_str = ",".join(attendees) if attendees else None

        from fastapi import HTTPException
        try:
            booking = create_booking(
                db=db,
                room_id=room_id,
                user_id=user.id,
                title=title,
                start_time=start,
                end_time=end,
                attendees=attendees_str,
                notes=notes,
            )
        except HTTPException as e:
            return {"error": e.detail}

        room = db.query(Room).filter(Room.id == room_id).first()
        return {
            "booking_id": booking.id,
            "title": booking.title,
            "room": room.name if room else str(room_id),
            "start": _fmt(booking.start_time),
            "end": _fmt(booking.end_time),
            "organizer": user_email,
        }
    finally:
        db.close()


# ── Tool: list_my_bookings ────────────────────────────────────────────────────

@mcp.tool()
def list_my_bookings(
    user_email: str,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
) -> list[dict]:
    """
    List upcoming bookings for a user.

    Args:
        user_email: User's email address
        from_date:  ISO date/datetime to filter from (defaults to today)
        to_date:    ISO date/datetime to filter until

    Returns:
        List of bookings sorted by start time.
    """
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == user_email).first()
        if not user:
            return [{"error": f"Người dùng '{user_email}' không tồn tại"}]

        from_dt = datetime.fromisoformat(from_date) if from_date else datetime.utcnow()
        to_dt = datetime.fromisoformat(to_date) if to_date else None

        bookings = get_bookings(db=db, user_id=user.id, from_dt=from_dt, to_dt=to_dt)
        return [
            {
                "booking_id": b.id,
                "title": b.title,
                "room": b.room.name if b.room else str(b.room_id),
                "location": b.room.location.name if (b.room and b.room.location) else None,
                "start": _fmt(b.start_time),
                "end": _fmt(b.end_time),
                "attendees": b.attendees,
                "notes": b.notes,
                "teams_link": b.teams_meeting_url,
                "recurring": bool(b.recurrence_rule),
            }
            for b in bookings
        ]
    finally:
        db.close()


# ── ASGI app assembly ─────────────────────────────────────────────────────────
# Combine FastMCP's Starlette app with our OAuth login router.

def build_app() -> Starlette:
    """
    Returns a fully assembled ASGI app:
    - /mcp           → MCP Streamable HTTP endpoint
    - /oauth/...     → OAuth 2.0 endpoints (SDK auto-registers authorize, token, register)
    - /oauth/login   → our custom login page
    - /.well-known/  → OAuth metadata (SDK)
    """
    from contextlib import asynccontextmanager
    from fastapi import FastAPI

    # Initialize FastMCP's Starlette app — this also creates session_manager (lazy init)
    mcp_starlette: Starlette = mcp.streamable_http_app()

    # Forward the MCP session_manager lifespan into our FastAPI wrapper.
    # Without this, Starlette mount() does NOT propagate lifespan to sub-apps,
    # so session_manager.run() never starts and every /mcp request crashes with
    # "Task group is not initialized".
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with mcp.session_manager.run():
            yield

    wrapper = FastAPI(title="MCP Meeting Room Booking", lifespan=lifespan)
    wrapper.include_router(oauth_login_router)

    # Mount the MCP Starlette app at root (it handles its own paths)
    wrapper.mount("/", mcp_starlette)  # type: ignore[arg-type]

    return wrapper  # type: ignore[return-value]


app = build_app()


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("MCP_PORT", "8002"))
    host = os.getenv("MCP_HOST", "0.0.0.0")
    print(f"MCP HTTP server starting on http://{host}:{port}/mcp")
    print(f"OAuth metadata: http://{host}:{port}/.well-known/oauth-authorization-server")
    uvicorn.run("mcp_http_server:app", host=host, port=port, reload=False)
