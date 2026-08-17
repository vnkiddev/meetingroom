"""
Seed script – run with `python seed.py` from the backend directory.
Creates locations, rooms, and users if they don't already exist (idempotent).
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import SessionLocal, engine, Base
from models import Location, Room, User
from auth import get_password_hash


def seed():
    # Create tables if they don't exist yet
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        _seed_locations(db)
        _seed_users(db)
    finally:
        db.close()

    print("Seed hoàn tất.")


# --------------------------------------------------------------------------- #
# Locations + Rooms
# --------------------------------------------------------------------------- #

LOCATION_DATA = [
    {
        "name": "HCM",
        "alias": "HCM",
        "address": "268 Lý Thường Kiệt, Q.10",
        "rooms": [
            {"name": "HCM 1", "alias": None,    "capacity": 12, "has_projector": True,  "has_camera": True},
            {"name": "HCM 2", "alias": None,    "capacity": 12, "has_projector": True,  "has_camera": True},
            {"name": "HCM 3", "alias": None,    "capacity": 12, "has_projector": True,  "has_camera": True},
        ],
    },
    {
        "name": "Quang Trung",
        "alias": "QT",
        "address": "Quang Trung Software City",
        "rooms": [
            {"name": "Paris 21",    "alias": None,    "capacity": 6,  "has_projector": True,  "has_camera": False},
            {"name": "Toronto 21",  "alias": None,    "capacity": 12, "has_projector": True,  "has_camera": False},
            {"name": "Vancouver 21","alias": None,    "capacity": 12, "has_projector": True,  "has_camera": False},
            {"name": "Focus 21",    "alias": None,    "capacity": 4,  "has_projector": False, "has_camera": False},
            {"name": "London 21",   "alias": None,    "capacity": 10, "has_projector": True,  "has_camera": True},
            {"name": "London 20",   "alias": None,    "capacity": 10, "has_projector": True,  "has_camera": True},
            {"name": "Vancouver 20","alias": None,    "capacity": 12, "has_projector": True,  "has_camera": False},
        ],
    },
    {
        "name": "Trần Duy Hưng",
        "alias": "TDH",
        "address": "54 Trần Duy Hưng, Hà Nội",
        "rooms": [
            {"name": "Wallstreet 27", "alias": "ws27", "capacity": 20, "has_projector": True,  "has_camera": True},
            {"name": "Wallstreet 28", "alias": "ws28", "capacity": 20, "has_projector": True,  "has_camera": True},
            {"name": "London 27",     "alias": None,   "capacity": 6,  "has_projector": False, "has_camera": False},
            {"name": "London 28",     "alias": None,   "capacity": 6,  "has_projector": False, "has_camera": False},
        ],
    },
]


def _seed_locations(db):
    for loc_data in LOCATION_DATA:
        location = db.query(Location).filter(Location.name == loc_data["name"]).first()
        if location is None:
            location = Location(
                name=loc_data["name"],
                alias=loc_data.get("alias"),
                address=loc_data["address"],
            )
            db.add(location)
            db.flush()
            print(f"  Tạo địa điểm: {location.name} (alias: {location.alias})")
        else:
            # Update alias if changed
            if location.alias != loc_data.get("alias"):
                location.alias = loc_data.get("alias")
            print(f"  Địa điểm đã tồn tại: {location.name}")

        for room_data in loc_data["rooms"]:
            existing_room = (
                db.query(Room)
                .filter(Room.name == room_data["name"], Room.location_id == location.id)
                .first()
            )
            if existing_room is None:
                room = Room(
                    name=room_data["name"],
                    alias=room_data.get("alias"),
                    capacity=room_data["capacity"],
                    has_projector=room_data["has_projector"],
                    has_camera=room_data["has_camera"],
                    location_id=location.id,
                    is_active=True,
                )
                db.add(room)
                flags = []
                if room_data["has_projector"]: flags.append("máy chiếu")
                if room_data["has_camera"]:    flags.append("camera")
                alias_str = f", alias={room_data['alias']}" if room_data.get("alias") else ""
                print(f"    Tạo phòng: {room.name}{alias_str} (sức chứa {room.capacity}"
                      + (f", {', '.join(flags)}" if flags else "") + ")")
            else:
                # Update attributes in case they changed
                existing_room.alias = room_data.get("alias")
                existing_room.has_camera = room_data["has_camera"]
                existing_room.has_projector = room_data["has_projector"]
                existing_room.capacity = room_data["capacity"]
                print(f"    Cập nhật phòng: {existing_room.name}")

    db.commit()


# --------------------------------------------------------------------------- #
# Users
# --------------------------------------------------------------------------- #

USER_DATA = [
    {
        "email": "admin@tcbs.com.vn",
        "password": "123",
        "full_name": "Admin",
        "role": "admin",
    },
    {
        "email": "user@tcbs.com.vn",
        "password": "123",
        "full_name": "Nguyễn Văn A",
        "role": "user",
    },
    {
        "email": "huett3@tcbs.com.vn",
        "password": "123",
        "full_name": "Hue TT",
        "role": "user",
    },
    {
        "email": "hangbtt2@tcbs.com.vn",
        "password": "123",
        "full_name": "Hang BTT2",
        "role": "user",
    },
]


def _seed_users(db):
    for user_data in USER_DATA:
        existing = db.query(User).filter(User.email == user_data["email"]).first()
        if existing is None:
            user = User(
                email=user_data["email"],
                hashed_password=get_password_hash(user_data["password"]),
                full_name=user_data["full_name"],
                role=user_data["role"],
            )
            db.add(user)
            print(f"  Tạo người dùng: {user.email} (role={user.role})")
        else:
            print(f"  Người dùng đã tồn tại: {existing.email}")
    db.commit()


if __name__ == "__main__":
    seed()
