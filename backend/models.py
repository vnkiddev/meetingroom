from datetime import datetime
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import relationship
from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    full_name = Column(String, nullable=False)
    role = Column(String, default="user", nullable=False)  # "user" or "admin"
    location_preference = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    bookings = relationship("Booking", back_populates="user")
    audit_logs = relationship("AuditLog", back_populates="user")


class Location(Base):
    __tablename__ = "locations"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False)  # "HCM", "Quang Trung", "Trần Duy Hưng"
    alias = Column(String, nullable=True)               # e.g. "QT", "TDH"
    address = Column(String, nullable=False)

    rooms = relationship("Room", back_populates="location")


class Room(Base):
    __tablename__ = "rooms"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    alias = Column(String, nullable=True)               # e.g. "ws27", "ws28"
    capacity = Column(Integer, nullable=False)
    has_projector = Column(Boolean, default=False, nullable=False)
    has_camera = Column(Boolean, default=False, nullable=False)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    location = relationship("Location", back_populates="rooms")
    bookings = relationship("Booking", back_populates="room")


class Booking(Base):
    __tablename__ = "bookings"

    id = Column(Integer, primary_key=True, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String, nullable=False)
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)
    attendees = Column(String, nullable=True)  # comma-separated emails
    notes = Column(String, nullable=True)
    teams_meeting_url = Column(String, nullable=True)
    recurrence_rule = Column(String, nullable=True)  # RRULE string
    parent_booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    room = relationship("Room", back_populates="bookings")
    user = relationship("User", back_populates="bookings")
    parent_booking = relationship(
        "Booking",
        remote_side="Booking.id",
        back_populates="child_bookings",
        foreign_keys=[parent_booking_id],
    )
    child_bookings = relationship(
        "Booking",
        back_populates="parent_booking",
        foreign_keys=[parent_booking_id],
    )
    audit_logs = relationship("AuditLog", back_populates="booking")

    __table_args__ = (
        Index("ix_booking_room_time", "room_id", "start_time", "end_time"),
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    action = Column(String, nullable=False)  # "created", "updated", "cancelled"
    changes = Column(String, nullable=False)  # JSON string
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    booking = relationship("Booking", back_populates="audit_logs")
    user = relationship("User", back_populates="audit_logs")
