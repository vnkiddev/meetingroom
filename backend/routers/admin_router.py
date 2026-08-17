from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from auth import require_admin
from database import get_db
from models import User
from schemas import BookingOut, UserOut
from services.booking_service import get_bookings

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/bookings", response_model=List[BookingOut])
def admin_list_bookings(
    room_id: Optional[int] = None,
    user_id: Optional[int] = None,
    from_dt: Optional[str] = None,
    to_dt: Optional[str] = None,
    location_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    from_dt_parsed: Optional[datetime] = None
    to_dt_parsed: Optional[datetime] = None

    if from_dt:
        try:
            from_dt_parsed = datetime.fromisoformat(from_dt)
        except ValueError:
            raise HTTPException(status_code=400, detail="from_dt không đúng định dạng ISO datetime")
    if to_dt:
        try:
            to_dt_parsed = datetime.fromisoformat(to_dt)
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


@router.get("/users", response_model=List[UserOut])
def admin_list_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    return db.query(User).order_by(User.email).all()
