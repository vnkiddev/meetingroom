from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from auth import get_current_user, require_admin
from database import get_db
from models import Room, User
from schemas import RoomCreate, RoomOut

router = APIRouter(prefix="/rooms", tags=["rooms"])


@router.get("", response_model=List[RoomOut])
def list_rooms(
    location_id: Optional[int] = None,
    min_capacity: Optional[int] = None,
    has_projector: Optional[bool] = None,
    has_camera: Optional[bool] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from sqlalchemy.orm import joinedload
    query = db.query(Room).options(joinedload(Room.location)).filter(Room.is_active == True)

    if location_id is not None:
        query = query.filter(Room.location_id == location_id)
    if min_capacity is not None:
        query = query.filter(Room.capacity >= min_capacity)
    if has_projector is not None:
        query = query.filter(Room.has_projector == has_projector)
    if has_camera is not None:
        query = query.filter(Room.has_camera == has_camera)

    return query.order_by(Room.location_id, Room.name).all()


@router.get("/{room_id}", response_model=RoomOut)
def get_room(
    room_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    room = db.query(Room).filter(Room.id == room_id).first()
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Phòng {room_id} không tồn tại",
        )
    return room


@router.post("", response_model=RoomOut, status_code=status.HTTP_201_CREATED)
def create_room(
    body: RoomCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    room = Room(**body.model_dump())
    db.add(room)
    db.commit()
    db.refresh(room)
    return room


@router.put("/{room_id}", response_model=RoomOut)
def update_room(
    room_id: int,
    body: RoomCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    room = db.query(Room).filter(Room.id == room_id).first()
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Phòng {room_id} không tồn tại",
        )
    for field, value in body.model_dump().items():
        setattr(room, field, value)
    db.commit()
    db.refresh(room)
    return room
