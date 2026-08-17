from datetime import datetime, timedelta, timezone
from typing import List, Optional, Union

# DB stores naive local times (Vietnam UTC+7).
# FullCalendar sends UTC ISO strings (e.g. "2026-05-21T17:00:00.000Z" = VN midnight).
# We normalise incoming timezone-aware datetimes → naive Vietnam local time
# so SQLite string comparison works correctly.
_VN_TZ = timezone(timedelta(hours=7))

def _parse_dt(s: str) -> datetime:
    """Parse ISO datetime string → naive Vietnam local datetime."""
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if dt.tzinfo is not None:
        dt = dt.astimezone(_VN_TZ).replace(tzinfo=None)
    return dt


def _to_vn_naive(dt: datetime) -> datetime:
    """Convert any datetime (aware or naive) → naive Vietnam local (UTC+7)."""
    if dt.tzinfo is not None:
        dt = dt.astimezone(_VN_TZ).replace(tzinfo=None)
    return dt

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from auth import get_current_user, require_admin
from database import get_db
from models import User
from schemas import BookingCreate, BookingOut, BookingUpdate, RecurringBookingResult
from services.booking_service import (
    cancel_booking,
    cancel_series_bookings,
    create_booking,
    create_recurring_booking,
    get_bookings,
    update_booking,
)
from services.teams_notify import send_teams_notification
from services.teams_meeting import get_meeting_provider

limiter = Limiter(key_func=get_remote_address)

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.get("", response_model=List[BookingOut])
def list_bookings(
    room_id: Optional[int] = None,
    user_id: Optional[int] = None,
    from_dt: Optional[str] = None,
    to_dt: Optional[str] = None,
    location_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from_dt_parsed: Optional[datetime] = None
    to_dt_parsed: Optional[datetime] = None

    if from_dt:
        try:
            from_dt_parsed = _parse_dt(from_dt)
        except ValueError:
            raise HTTPException(status_code=400, detail="from_dt không đúng định dạng ISO datetime")
    if to_dt:
        try:
            to_dt_parsed = _parse_dt(to_dt)
        except ValueError:
            raise HTTPException(status_code=400, detail="to_dt không đúng định dạng ISO datetime")

    return get_bookings(
        db=db,
        room_id=room_id,
        user_id=user_id,
        from_dt=from_dt_parsed,
        to_dt=to_dt_parsed,
        location_id=location_id,
    )


@router.post("", response_model=Union[BookingOut, RecurringBookingResult], status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
def create_booking_endpoint(
    request: Request,
    body: BookingCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Normalize times: frontend sends UTC ISO → convert to naive VN local before storing
    start_vn = _to_vn_naive(body.start_time)
    end_vn = _to_vn_naive(body.end_time)

    if body.recurrence_rule:
        created_bookings, conflicts = create_recurring_booking(
            db=db,
            user_id=current_user.id,
            room_id=body.room_id,
            title=body.title,
            start_time=start_vn,
            end_time=end_vn,
            rrule_str=body.recurrence_rule,
            attendees=body.attendees,
            notes=body.notes,
        )
        # Send notification for first instance
        if created_bookings:
            first = created_bookings[0]
            attendee_list = first.attendees.split(",") if first.attendees else []
            background_tasks.add_task(
                send_teams_notification,
                action="created",
                booking_title=first.title,
                room_name=first.room.name if first.room else str(first.room_id),
                start_time=first.start_time,
                end_time=first.end_time,
                organizer=current_user.email,
                attendee_emails=attendee_list,
            )
        total = len(created_bookings) + len(conflicts)
        return RecurringBookingResult(
            created=[BookingOut.model_validate(b) for b in created_bookings],
            conflicts=[],
            message=(
                f"Đã tạo {len(created_bookings)}/{total} lịch định kỳ."
            ),
        )

    # Single booking
    booking = create_booking(
        db=db,
        room_id=body.room_id,
        user_id=current_user.id,
        title=body.title,
        start_time=start_vn,
        end_time=end_vn,
        attendees=body.attendees,
        notes=body.notes,
        teams_meeting_url=body.teams_meeting_url,
    )

    # Auto-create Teams meeting if enabled
    from config import settings
    if settings.ENABLE_AUTO_TEAMS_MEETING and not booking.teams_meeting_url:
        import asyncio

        async def _create_meeting():
            provider = get_meeting_provider()
            url = await provider.create_meeting(
                title=booking.title,
                start_time=booking.start_time,
                end_time=booking.end_time,
                organizer_email=current_user.email,
            )
            if url:
                from database import SessionLocal
                with SessionLocal() as s:
                    b = s.query(__import__("models").Booking).filter_by(id=booking.id).first()
                    if b:
                        b.teams_meeting_url = url
                        s.commit()

        background_tasks.add_task(asyncio.run, _create_meeting())

    attendee_list = booking.attendees.split(",") if booking.attendees else []
    background_tasks.add_task(
        send_teams_notification,
        action="created",
        booking_title=booking.title,
        room_name=booking.room.name if booking.room else str(booking.room_id),
        start_time=booking.start_time,
        end_time=booking.end_time,
        organizer=current_user.email,
        attendee_emails=attendee_list,
    )

    return booking


@router.patch("/{booking_id}", response_model=BookingOut)
def patch_booking(
    booking_id: int,
    body: BookingUpdate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    is_admin = current_user.role == "admin"
    update_data = body.model_dump(exclude_none=True)

    # Normalize any time fields sent as UTC-aware → naive VN local
    if "start_time" in update_data and update_data["start_time"]:
        update_data["start_time"] = _to_vn_naive(update_data["start_time"])
    if "end_time" in update_data and update_data["end_time"]:
        update_data["end_time"] = _to_vn_naive(update_data["end_time"])

    # Capture original owner before update for potential notification
    from models import Booking
    original = db.query(Booking).filter(Booking.id == booking_id).first()
    if original is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking không tồn tại")

    original_owner_id = original.user_id

    booking = update_booking(
        db=db,
        booking_id=booking_id,
        user_id=current_user.id,
        is_admin=is_admin,
        update_data=update_data,
    )

    attendee_list = booking.attendees.split(",") if booking.attendees else []
    background_tasks.add_task(
        send_teams_notification,
        action="updated",
        booking_title=booking.title,
        room_name=booking.room.name if booking.room else str(booking.room_id),
        start_time=booking.start_time,
        end_time=booking.end_time,
        organizer=current_user.email,
        attendee_emails=attendee_list,
    )

    # If admin updated someone else's booking, also notify original booker
    if is_admin and original_owner_id != current_user.id:
        from models import User as UserModel
        original_owner = db.query(UserModel).filter(UserModel.id == original_owner_id).first()
        if original_owner:
            background_tasks.add_task(
                send_teams_notification,
                action="updated",
                booking_title=booking.title,
                room_name=booking.room.name if booking.room else str(booking.room_id),
                start_time=booking.start_time,
                end_time=booking.end_time,
                organizer=current_user.email,
                attendee_emails=[original_owner.email],
            )

    return booking


@router.delete("/{booking_id}")
def delete_booking(
    booking_id: int,
    background_tasks: BackgroundTasks,
    cancel_series: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    is_admin = current_user.role == "admin"

    if cancel_series:
        booking, cancelled_count = cancel_series_bookings(
            db=db,
            booking_id=booking_id,
            user_id=current_user.id,
            is_admin=is_admin,
        )
        attendee_list = booking.attendees.split(",") if booking.attendees else []
        room_name = getattr(booking, "_room_name_snapshot", str(booking.room_id))
        background_tasks.add_task(
            send_teams_notification,
            action="cancelled",
            booking_title=f"[Chuỗi] {booking.title}",
            room_name=room_name,
            start_time=booking.start_time,
            end_time=booking.end_time,
            organizer=current_user.email,
            attendee_emails=attendee_list,
        )
        return {"message": f"Đã huỷ {cancelled_count} lịch trong chuỗi"}

    booking = cancel_booking(
        db=db,
        booking_id=booking_id,
        user_id=current_user.id,
        is_admin=is_admin,
    )

    attendee_list = booking.attendees.split(",") if booking.attendees else []
    room_name = getattr(booking, "_room_name_snapshot", str(booking.room_id))
    background_tasks.add_task(
        send_teams_notification,
        action="cancelled",
        booking_title=booking.title,
        room_name=room_name,
        start_time=booking.start_time,
        end_time=booking.end_time,
        organizer=current_user.email,
        attendee_emails=attendee_list,
    )

    return {"message": "Đã huỷ đặt phòng"}
