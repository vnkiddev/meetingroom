from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr


# --------------------------------------------------------------------------- #
# Auth
# --------------------------------------------------------------------------- #

class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    email: str
    role: str
    full_name: str


# --------------------------------------------------------------------------- #
# User
# --------------------------------------------------------------------------- #

class UserCreate(BaseModel):
    email: str
    password: str
    full_name: str
    role: str = "user"
    location_preference: Optional[str] = None


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    location_preference: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- #
# Location
# --------------------------------------------------------------------------- #

class LocationOut(BaseModel):
    id: int
    name: str
    alias: Optional[str] = None
    address: str

    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- #
# Room
# --------------------------------------------------------------------------- #

class RoomCreate(BaseModel):
    name: str
    alias: Optional[str] = None
    capacity: int
    has_projector: bool = False
    has_camera: bool = False
    location_id: int
    is_active: bool = True


class RoomOut(BaseModel):
    id: int
    name: str
    alias: Optional[str] = None
    capacity: int
    has_projector: bool
    has_camera: bool
    location_id: int
    is_active: bool
    location: Optional[LocationOut] = None

    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- #
# Booking
# --------------------------------------------------------------------------- #

class BookingCreate(BaseModel):
    room_id: int
    title: str
    start_time: datetime
    end_time: datetime
    attendees: Optional[str] = None
    notes: Optional[str] = None
    teams_meeting_url: Optional[str] = None
    recurrence_rule: Optional[str] = None


class BookingUpdate(BaseModel):
    title: Optional[str] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    attendees: Optional[str] = None
    notes: Optional[str] = None
    teams_meeting_url: Optional[str] = None


class BookingOut(BaseModel):
    id: int
    room_id: int
    user_id: int
    title: str
    start_time: datetime
    end_time: datetime
    attendees: Optional[str] = None
    notes: Optional[str] = None
    teams_meeting_url: Optional[str] = None
    recurrence_rule: Optional[str] = None
    parent_booking_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    room: Optional[RoomOut] = None
    user: Optional[UserOut] = None

    model_config = ConfigDict(from_attributes=True)


class BookingConflict(BaseModel):
    instance_start: datetime
    instance_end: datetime
    conflicting_booking_id: int


class RecurringBookingResult(BaseModel):
    created: List[BookingOut]
    conflicts: List[BookingConflict]
    message: str
