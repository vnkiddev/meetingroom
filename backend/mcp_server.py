"""
MCP server for Meeting Room Booking System.
Exposes 4 tools: list_rooms, check_availability, create_booking, list_my_bookings.
Run with: python mcp_server.py
"""
import asyncio
import json
from datetime import datetime
from typing import Any, Optional

import mcp.types as types
from mcp.server import NotificationOptions, Server
from mcp.server.models import InitializationOptions
from mcp.server.stdio import stdio_server

from database import SessionLocal
from models import Location, Room, User
from services.booking_service import (
    check_overlap,
    create_booking,
    get_bookings,
    get_rooms,
)

server = Server("meeting-room-booking")


# --------------------------------------------------------------------------- #
# Tool definitions
# --------------------------------------------------------------------------- #


@server.list_tools()
async def handle_list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="list_rooms",
            description=(
                "List available meeting rooms with optional filters. "
                "Location aliases: HCM, QT (Quang Trung), TDH (Trần Duy Hưng). "
                "Room aliases: ws27 (Wallstreet 27), ws28 (Wallstreet 28)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "location": {
                        "type": ["string", "null"],
                        "description": "Location name or alias (e.g. 'HCM', 'QT', 'TDH', 'Quang Trung')",
                    },
                    "min_capacity": {
                        "type": ["integer", "null"],
                        "description": "Minimum seating capacity required",
                    },
                    "needs_projector": {
                        "type": ["boolean", "null"],
                        "description": "Whether a projector is required",
                    },
                    "needs_camera": {
                        "type": ["boolean", "null"],
                        "description": "Whether a camera is required",
                    },
                },
            },
        ),
        types.Tool(
            name="check_availability",
            description="Check if a room is available for a given time slot.",
            inputSchema={
                "type": "object",
                "properties": {
                    "room_id": {"type": "integer", "description": "Room ID"},
                    "start_time": {"type": "string", "description": "ISO 8601 start datetime"},
                    "end_time": {"type": "string", "description": "ISO 8601 end datetime"},
                },
                "required": ["room_id", "start_time", "end_time"],
            },
        ),
        types.Tool(
            name="create_booking",
            description="Create a room booking for a user identified by email.",
            inputSchema={
                "type": "object",
                "properties": {
                    "room_id": {"type": "integer", "description": "Room ID to book"},
                    "start_time": {"type": "string", "description": "ISO 8601 start datetime"},
                    "end_time": {"type": "string", "description": "ISO 8601 end datetime"},
                    "title": {"type": "string", "description": "Meeting title"},
                    "user_email": {"type": "string", "description": "Email of the user creating the booking"},
                    "attendees": {
                        "type": ["array", "null"],
                        "items": {"type": "string"},
                        "description": "List of attendee email addresses",
                    },
                },
                "required": ["room_id", "start_time", "end_time", "title", "user_email"],
            },
        ),
        types.Tool(
            name="list_my_bookings",
            description="List bookings for a user identified by email.",
            inputSchema={
                "type": "object",
                "properties": {
                    "user_email": {"type": "string", "description": "Email of the user"},
                    "from_date": {
                        "type": ["string", "null"],
                        "description": "ISO 8601 start of date range (optional)",
                    },
                    "to_date": {
                        "type": ["string", "null"],
                        "description": "ISO 8601 end of date range (optional)",
                    },
                },
                "required": ["user_email"],
            },
        ),
    ]


# --------------------------------------------------------------------------- #
# Tool handlers
# --------------------------------------------------------------------------- #


def _dt(iso_str: str) -> datetime:
    return datetime.fromisoformat(iso_str)


def _room_to_dict(room: Room) -> dict:
    loc = room.location
    return {
        "id": room.id,
        "name": room.name,
        "alias": room.alias,
        "capacity": room.capacity,
        "has_projector": room.has_projector,
        "has_camera": room.has_camera,
        "location_id": room.location_id,
        "location": loc.name if loc else None,
        "location_alias": loc.alias if loc else None,
        "is_active": room.is_active,
    }


def _booking_to_dict(booking: Any) -> dict:
    return {
        "id": booking.id,
        "room_id": booking.room_id,
        "room": booking.room.name if booking.room else None,
        "user_id": booking.user_id,
        "title": booking.title,
        "start": booking.start_time.isoformat(),
        "end": booking.end_time.isoformat(),
        "attendees": booking.attendees,
        "notes": booking.notes,
        "teams_meeting_url": booking.teams_meeting_url,
    }


@server.call_tool()
async def handle_call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    try:
        result = await _dispatch(name, arguments)
    except Exception as exc:
        result = {"error": str(exc)}

    return [types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False, default=str))]


async def _dispatch(name: str, arguments: dict) -> Any:
    if name == "list_rooms":
        return await _list_rooms(
            location=arguments.get("location"),
            min_capacity=arguments.get("min_capacity"),
            needs_projector=arguments.get("needs_projector"),
            needs_camera=arguments.get("needs_camera"),
        )
    elif name == "check_availability":
        return await _check_availability(
            room_id=arguments["room_id"],
            start_time=arguments["start_time"],
            end_time=arguments["end_time"],
        )
    elif name == "create_booking":
        return await _create_booking(
            room_id=arguments["room_id"],
            start_time=arguments["start_time"],
            end_time=arguments["end_time"],
            title=arguments["title"],
            user_email=arguments["user_email"],
            attendees=arguments.get("attendees"),
        )
    elif name == "list_my_bookings":
        return await _list_my_bookings(
            user_email=arguments["user_email"],
            from_date=arguments.get("from_date"),
            to_date=arguments.get("to_date"),
        )
    else:
        raise ValueError(f"Unknown tool: {name}")


async def _list_rooms(
    location: Optional[str],
    min_capacity: Optional[int],
    needs_projector: Optional[bool],
    needs_camera: Optional[bool] = None,
) -> list:
    db = SessionLocal()
    try:
        location_id: Optional[int] = None
        if location:
            # Match by full name OR alias (e.g. "QT" → Quang Trung, "TDH" → Trần Duy Hưng)
            loc = (
                db.query(Location)
                .filter(
                    (Location.name == location) | (Location.alias == location)
                )
                .first()
            )
            if loc:
                location_id = loc.id

        rooms = get_rooms(
            db=db,
            location_id=location_id,
            min_capacity=min_capacity,
            needs_projector=needs_projector,
            needs_camera=needs_camera,
        )
        return [_room_to_dict(r) for r in rooms]
    finally:
        db.close()


async def _check_availability(room_id: int, start_time: str, end_time: str) -> dict:
    db = SessionLocal()
    try:
        start = _dt(start_time)
        end = _dt(end_time)
        conflicts = check_overlap(db, room_id, start, end)
        return {
            "available": len(conflicts) == 0,
            "conflicts": [
                {
                    "booking_id": c.id,
                    "title": c.title,
                    "start": c.start_time.isoformat(),
                    "end": c.end_time.isoformat(),
                }
                for c in conflicts
            ],
        }
    finally:
        db.close()


async def _create_booking(
    room_id: int,
    start_time: str,
    end_time: str,
    title: str,
    user_email: str,
    attendees: Optional[list] = None,
) -> dict:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == user_email).first()
        if user is None:
            return {"error": f"Người dùng '{user_email}' không tồn tại"}

        attendees_str = ",".join(attendees) if attendees else None

        booking = create_booking(
            db=db,
            room_id=room_id,
            user_id=user.id,
            title=title,
            start_time=_dt(start_time),
            end_time=_dt(end_time),
            attendees=attendees_str,
        )

        return {
            "booking_id": booking.id,
            "room": booking.room.name if booking.room else str(booking.room_id),
            "start": booking.start_time.isoformat(),
            "end": booking.end_time.isoformat(),
        }
    finally:
        db.close()


async def _list_my_bookings(
    user_email: str,
    from_date: Optional[str],
    to_date: Optional[str],
) -> list:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == user_email).first()
        if user is None:
            return []

        from_dt = _dt(from_date) if from_date else None
        to_dt = _dt(to_date) if to_date else None

        bookings = get_bookings(db=db, user_id=user.id, from_dt=from_dt, to_dt=to_dt)
        return [_booking_to_dict(b) for b in bookings]
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name="meeting-room-booking",
                server_version="1.0.0",
                capabilities=server.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                ),
            ),
        )


if __name__ == "__main__":
    asyncio.run(main())
