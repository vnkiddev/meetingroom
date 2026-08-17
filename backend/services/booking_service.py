import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from dateutil.rrule import rrulestr
from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload

from sqlalchemy import or_
from models import AuditLog, Booking, Room

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
# Internal helpers
# --------------------------------------------------------------------------- #

def _write_audit(
    db: Session,
    booking_id: Optional[int],
    user_id: int,
    action: str,
    changes: dict,
) -> None:
    log = AuditLog(
        booking_id=booking_id,
        user_id=user_id,
        action=action,
        changes=json.dumps(changes, default=str),
    )
    db.add(log)
    # Caller is responsible for committing.


# --------------------------------------------------------------------------- #
# Public service functions
# --------------------------------------------------------------------------- #

def check_overlap(
    db: Session,
    room_id: int,
    start_time: datetime,
    end_time: datetime,
    exclude_booking_id: Optional[int] = None,
) -> List[Booking]:
    """
    Return bookings that overlap with the requested [start_time, end_time) window.
    Overlap condition: existing.start_time < end_time AND existing.end_time > start_time
    For SQLite: plain SELECT.  For PostgreSQL: adds WITH FOR UPDATE to prevent races.
    """
    from config import settings  # local import to avoid circular at module load

    query = db.query(Booking).filter(
        Booking.room_id == room_id,
        Booking.start_time < end_time,
        Booking.end_time > start_time,
    )

    if exclude_booking_id is not None:
        query = query.filter(Booking.id != exclude_booking_id)

    if not settings.DATABASE_URL.startswith("sqlite"):
        query = query.with_for_update()

    return query.all()


def create_booking(
    db: Session,
    room_id: int,
    user_id: int,
    title: str,
    start_time: datetime,
    end_time: datetime,
    attendees: Optional[str] = None,
    notes: Optional[str] = None,
    teams_meeting_url: Optional[str] = None,
    parent_booking_id: Optional[int] = None,
    recurrence_rule: Optional[str] = None,
) -> Booking:
    """
    Create a single booking after checking for conflicts.
    Raises HTTPException 409 if a conflicting booking exists.
    """
    conflicts = check_overlap(db, room_id, start_time, end_time)
    if conflicts:
        conflict_ids = [c.id for c in conflicts]
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "Time slot is already booked",
                "conflicting_booking_ids": conflict_ids,
            },
        )

    booking = Booking(
        room_id=room_id,
        user_id=user_id,
        title=title,
        start_time=start_time,
        end_time=end_time,
        attendees=attendees,
        notes=notes,
        teams_meeting_url=teams_meeting_url,
        parent_booking_id=parent_booking_id,
        recurrence_rule=recurrence_rule,
    )
    db.add(booking)
    db.flush()  # get booking.id before audit log

    _write_audit(
        db,
        booking_id=booking.id,
        user_id=user_id,
        action="created",
        changes={
            "room_id": room_id,
            "title": title,
            "start_time": start_time,
            "end_time": end_time,
        },
    )

    db.commit()
    db.refresh(booking)
    return booking


def create_recurring_booking(
    db: Session,
    user_id: int,
    room_id: int,
    title: str,
    start_time: datetime,
    end_time: datetime,
    rrule_str: str,
    attendees: Optional[str] = None,
    notes: Optional[str] = None,
) -> Tuple[List[Booking], List[dict]]:
    """
    Expand an RRULE into individual instances up to 6 months from start_time.
    If ANY instance has a conflict, raise HTTPException 409 with all conflict details.
    If no conflicts, create all instances and return them.
    """
    duration = end_time - start_time
    cutoff = start_time + timedelta(days=183)  # ~6 months

    try:
        rule = rrulestr(rrule_str, dtstart=start_time)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid RRULE string: {exc}",
        )

    instances: List[Tuple[datetime, datetime]] = []
    for dt in rule:
        if dt > cutoff:
            break
        inst_start = dt
        inst_end = dt + duration
        instances.append((inst_start, inst_end))

    if not instances:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="RRULE produced no occurrences within the allowed 6-month window.",
        )

    # --- Phase 1: check ALL instances for conflicts before creating anything ---
    all_conflicts: List[dict] = []
    for inst_start, inst_end in instances:
        overlapping = check_overlap(db, room_id, inst_start, inst_end)
        for c in overlapping:
            all_conflicts.append(
                {
                    "instance_start": inst_start.isoformat(),
                    "instance_end": inst_end.isoformat(),
                    "conflicting_booking_id": c.id,
                }
            )

    if all_conflicts:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"message": "One or more recurrences conflict with existing bookings", "conflicts": all_conflicts},
        )

    # --- Phase 2: create all instances ---
    created_bookings: List[Booking] = []
    parent_id: Optional[int] = None

    for idx, (inst_start, inst_end) in enumerate(instances):
        booking = Booking(
            room_id=room_id,
            user_id=user_id,
            title=title,
            start_time=inst_start,
            end_time=inst_end,
            attendees=attendees,
            notes=notes,
            recurrence_rule=rrule_str,
            parent_booking_id=parent_id,
        )
        db.add(booking)
        db.flush()  # populate booking.id

        if idx == 0:
            parent_id = booking.id

        _write_audit(
            db,
            booking_id=booking.id,
            user_id=user_id,
            action="created",
            changes={
                "room_id": room_id,
                "title": title,
                "start_time": inst_start,
                "end_time": inst_end,
                "recurrence_rule": rrule_str,
                "parent_booking_id": parent_id if idx > 0 else None,
            },
        )

        created_bookings.append(booking)

    db.commit()
    for b in created_bookings:
        db.refresh(b)

    return created_bookings, []


def update_booking(
    db: Session,
    booking_id: int,
    user_id: int,
    is_admin: bool,
    update_data: dict,
) -> Booking:
    """
    Update a booking's fields.
    Raises 404 if not found, 403 if caller is not owner/admin,
    and 409 if the new time slot conflicts with another booking.
    """
    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")

    if not is_admin and booking.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed to update this booking")

    new_start = update_data.get("start_time", booking.start_time)
    new_end = update_data.get("end_time", booking.end_time)

    time_changed = (
        "start_time" in update_data or "end_time" in update_data
    )
    if time_changed:
        conflicts = check_overlap(db, booking.room_id, new_start, new_end, exclude_booking_id=booking_id)
        if conflicts:
            conflict_ids = [c.id for c in conflicts]
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "message": "Updated time slot conflicts with existing bookings",
                    "conflicting_booking_ids": conflict_ids,
                },
            )

    # Track what changed for the audit log
    changes: Dict[str, dict] = {}
    allowed_fields = {"title", "start_time", "end_time", "attendees", "notes", "teams_meeting_url"}
    for field, new_value in update_data.items():
        if field not in allowed_fields:
            continue
        old_value = getattr(booking, field, None)
        if old_value != new_value:
            changes[field] = {"old": old_value, "new": new_value}
            setattr(booking, field, new_value)

    booking.updated_at = datetime.utcnow()
    db.flush()

    _write_audit(
        db,
        booking_id=booking.id,
        user_id=user_id,
        action="updated",
        changes=changes,
    )

    db.commit()
    db.refresh(booking)
    return booking


def cancel_booking(
    db: Session,
    booking_id: int,
    user_id: int,
    is_admin: bool,
) -> Booking:
    """
    Hard-delete a booking.
    Raises 404 if not found, 403 if caller is not owner/admin.
    Returns the booking snapshot before deletion.
    """
    booking = db.query(Booking).options(
        joinedload(Booking.room), joinedload(Booking.user)
    ).filter(Booking.id == booking_id).first()
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")

    if not is_admin and booking.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed to cancel this booking")

    # Capture all data before deletion so caller can use after commit
    room_name = booking.room.name if booking.room else str(booking.room_id)
    booking._room_name_snapshot = room_name  # stash for router use

    # Capture snapshot for audit before deletion
    snapshot = {
        "room_id": booking.room_id,
        "title": booking.title,
        "start_time": booking.start_time,
        "end_time": booking.end_time,
    }

    # Write audit BEFORE delete so FK constraint on booking_id is satisfied (nullable)
    _write_audit(
        db,
        booking_id=booking.id,
        user_id=user_id,
        action="cancelled",
        changes=snapshot,
    )

    db.delete(booking)
    db.commit()

    return booking


def cancel_series_bookings(
    db: Session,
    booking_id: int,
    user_id: int,
    is_admin: bool,
) -> Tuple[Booking, int]:
    """
    Cancel all bookings in the same recurring series.
    Returns (snapshot_booking, cancelled_count).
    """
    booking = db.query(Booking).options(
        joinedload(Booking.room), joinedload(Booking.user)
    ).filter(Booking.id == booking_id).first()

    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking không tồn tại")
    if not is_admin and booking.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Không có quyền huỷ loạt lịch này")

    # Resolve series parent id
    parent_id = booking.parent_booking_id if booking.parent_booking_id else booking.id

    series = db.query(Booking).filter(
        or_(Booking.id == parent_id, Booking.parent_booking_id == parent_id)
    ).all()

    # Snapshot first for notification
    snapshot = series[0] if series else booking
    room_name = snapshot.room.name if snapshot.room else str(snapshot.room_id)
    snapshot._room_name_snapshot = room_name  # type: ignore[attr-defined]

    for b in series:
        _write_audit(
            db,
            booking_id=b.id,
            user_id=user_id,
            action="cancelled",
            changes={"room_id": b.room_id, "title": b.title, "start_time": b.start_time, "end_time": b.end_time},
        )
        db.delete(b)

    db.commit()
    return snapshot, len(series)


def get_bookings(
    db: Session,
    room_id: Optional[int] = None,
    user_id: Optional[int] = None,
    from_dt: Optional[datetime] = None,
    to_dt: Optional[datetime] = None,
    location_id: Optional[int] = None,
) -> List[Booking]:
    """
    Retrieve bookings with optional filters. Eagerly loads room (with location) and user.
    """
    query = db.query(Booking).options(
        joinedload(Booking.room).joinedload(Room.location),
        joinedload(Booking.user),
    )

    if room_id is not None:
        query = query.filter(Booking.room_id == room_id)
    if user_id is not None:
        query = query.filter(Booking.user_id == user_id)
    if from_dt is not None:
        query = query.filter(Booking.end_time > from_dt)
    if to_dt is not None:
        query = query.filter(Booking.start_time < to_dt)
    if location_id is not None:
        query = query.join(Booking.room).filter(Room.location_id == location_id)

    return query.order_by(Booking.start_time).all()


def get_rooms(
    db: Session,
    location_id: Optional[int] = None,
    min_capacity: Optional[int] = None,
    needs_projector: Optional[bool] = None,
    needs_camera: Optional[bool] = None,
    active_only: bool = True,
) -> List[Room]:
    """
    Retrieve rooms with optional filters. Eagerly loads location.
    """
    query = db.query(Room).options(joinedload(Room.location))

    if active_only:
        query = query.filter(Room.is_active == True)
    if location_id is not None:
        query = query.filter(Room.location_id == location_id)
    if min_capacity is not None:
        query = query.filter(Room.capacity >= min_capacity)
    if needs_projector is not None:
        query = query.filter(Room.has_projector == needs_projector)
    if needs_camera is not None:
        query = query.filter(Room.has_camera == needs_camera)

    return query.order_by(Room.location_id, Room.name).all()
