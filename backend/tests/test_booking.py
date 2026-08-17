"""
Tests for the booking system.

Test 1: Conflict detection (double-booking prevention)
Test 2: Permission checks for updating/cancelling bookings
Test 3: Recurring booking expansion and conflict handling
"""
from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException

from models import Booking, Room, User
from services.booking_service import (
    cancel_booking,
    check_overlap,
    create_booking,
    create_recurring_booking,
    update_booking,
)


# --------------------------------------------------------------------------- #
# Helper
# --------------------------------------------------------------------------- #

def make_dt(date_str: str, time_str: str) -> datetime:
    """Build a datetime from 'YYYY-MM-DD' and 'HH:MM'."""
    return datetime.fromisoformat(f"{date_str}T{time_str}:00")


# --------------------------------------------------------------------------- #
# Test 1: Double-booking / conflict detection
# --------------------------------------------------------------------------- #

class TestDoubleBookingConflict:
    def test_first_booking_succeeds(self, db):
        """A booking in an empty slot must succeed."""
        room = db.query(Room).first()
        user = db.query(User).filter(User.role == "user").first()

        booking = create_booking(
            db=db,
            room_id=room.id,
            user_id=user.id,
            title="Meeting 1",
            start_time=make_dt("2024-01-15", "09:00"),
            end_time=make_dt("2024-01-15", "10:00"),
        )
        assert booking.id is not None

    def test_overlapping_booking_raises_409(self, db):
        """An overlapping booking must raise HTTPException 409."""
        room = db.query(Room).first()
        user = db.query(User).filter(User.role == "user").first()

        # First booking: 09:00 – 10:00
        create_booking(
            db=db,
            room_id=room.id,
            user_id=user.id,
            title="Meeting 1",
            start_time=make_dt("2024-01-15", "09:00"),
            end_time=make_dt("2024-01-15", "10:00"),
        )

        # Overlapping: 09:30 – 10:30
        with pytest.raises(HTTPException) as exc_info:
            create_booking(
                db=db,
                room_id=room.id,
                user_id=user.id,
                title="Meeting 2 (overlap)",
                start_time=make_dt("2024-01-15", "09:30"),
                end_time=make_dt("2024-01-15", "10:30"),
            )
        assert exc_info.value.status_code == 409

    def test_adjacent_booking_succeeds(self, db):
        """A booking that starts exactly when another ends must NOT conflict."""
        room = db.query(Room).first()
        user = db.query(User).filter(User.role == "user").first()

        # First booking: 09:00 – 10:00
        create_booking(
            db=db,
            room_id=room.id,
            user_id=user.id,
            title="Meeting 1",
            start_time=make_dt("2024-01-15", "09:00"),
            end_time=make_dt("2024-01-15", "10:00"),
        )

        # Adjacent: 10:00 – 11:00 (no overlap – starts exactly when first ends)
        booking2 = create_booking(
            db=db,
            room_id=room.id,
            user_id=user.id,
            title="Meeting 2 (adjacent)",
            start_time=make_dt("2024-01-15", "10:00"),
            end_time=make_dt("2024-01-15", "11:00"),
        )
        assert booking2.id is not None

    def test_check_overlap_returns_conflicts(self, db):
        """check_overlap() must return existing conflicting bookings."""
        room = db.query(Room).first()
        user = db.query(User).filter(User.role == "user").first()

        create_booking(
            db=db,
            room_id=room.id,
            user_id=user.id,
            title="Existing",
            start_time=make_dt("2024-02-01", "14:00"),
            end_time=make_dt("2024-02-01", "15:00"),
        )

        conflicts = check_overlap(
            db,
            room.id,
            make_dt("2024-02-01", "14:30"),
            make_dt("2024-02-01", "15:30"),
        )
        assert len(conflicts) == 1
        assert conflicts[0].title == "Existing"

    def test_check_overlap_no_conflict(self, db):
        """check_overlap() must return empty list when no overlap."""
        room = db.query(Room).first()
        user = db.query(User).filter(User.role == "user").first()

        create_booking(
            db=db,
            room_id=room.id,
            user_id=user.id,
            title="Existing",
            start_time=make_dt("2024-02-01", "14:00"),
            end_time=make_dt("2024-02-01", "15:00"),
        )

        conflicts = check_overlap(
            db,
            room.id,
            make_dt("2024-02-01", "15:00"),
            make_dt("2024-02-01", "16:00"),
        )
        assert conflicts == []


# --------------------------------------------------------------------------- #
# Test 2: Permission checks for update / cancel
# --------------------------------------------------------------------------- #

class TestBookingPermission:
    def _create_user_booking(self, db, room, user):
        return create_booking(
            db=db,
            room_id=room.id,
            user_id=user.id,
            title="User's Meeting",
            start_time=make_dt("2024-03-10", "09:00"),
            end_time=make_dt("2024-03-10", "10:00"),
        )

    def test_other_user_cannot_update(self, db, client, user_token, admin_token):
        """A non-owner, non-admin user must receive 403 when patching a booking."""
        room = db.query(Room).first()

        # Admin creates a booking "owned" by admin
        admin = db.query(User).filter(User.role == "admin").first()
        booking = self._create_user_booking(db, room, admin)

        # Regular user tries to update admin's booking via API
        resp = client.patch(
            f"/api/bookings/{booking.id}",
            json={"title": "Hijacked"},
            headers={"Authorization": f"Bearer {user_token}"},
        )
        assert resp.status_code == 403

    def test_admin_can_update_any_booking(self, db, client, user_token, admin_token):
        """Admin must be able to update any booking, receiving 200."""
        room = db.query(Room).first()
        user = db.query(User).filter(User.role == "user").first()
        booking = self._create_user_booking(db, room, user)

        resp = client.patch(
            f"/api/bookings/{booking.id}",
            json={"title": "Admin Updated"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert resp.status_code == 200
        assert resp.json()["title"] == "Admin Updated"

    def test_owner_can_cancel_own_booking(self, db, client, user_token):
        """A user must be able to cancel their own booking, receiving 200."""
        room = db.query(Room).first()
        user = db.query(User).filter(User.role == "user").first()
        booking = self._create_user_booking(db, room, user)

        resp = client.delete(
            f"/api/bookings/{booking.id}",
            headers={"Authorization": f"Bearer {user_token}"},
        )
        assert resp.status_code == 200
        assert resp.json()["message"] == "Đã huỷ đặt phòng"

    def test_user_cannot_cancel_others_booking(self, db, client, user_token):
        """A regular user must not be able to cancel another user's booking."""
        room = db.query(Room).first()
        admin = db.query(User).filter(User.role == "admin").first()
        booking = self._create_user_booking(db, room, admin)

        resp = client.delete(
            f"/api/bookings/{booking.id}",
            headers={"Authorization": f"Bearer {user_token}"},
        )
        assert resp.status_code == 403

    def test_service_update_permission_check(self, db):
        """update_booking() service raises 403 when non-owner, non-admin calls it."""
        room = db.query(Room).first()
        admin = db.query(User).filter(User.role == "admin").first()
        user = db.query(User).filter(User.role == "user").first()

        booking = create_booking(
            db=db,
            room_id=room.id,
            user_id=admin.id,
            title="Admin's Meeting",
            start_time=make_dt("2024-04-01", "09:00"),
            end_time=make_dt("2024-04-01", "10:00"),
        )

        with pytest.raises(HTTPException) as exc_info:
            update_booking(
                db=db,
                booking_id=booking.id,
                user_id=user.id,
                is_admin=False,
                update_data={"title": "Hijacked"},
            )
        assert exc_info.value.status_code == 403


# --------------------------------------------------------------------------- #
# Test 3: Recurring booking expansion
# --------------------------------------------------------------------------- #

class TestRecurringBookingExpand:
    def test_weekly_recurring_creates_correct_count(self, db):
        """RRULE FREQ=WEEKLY;COUNT=4 must create exactly 4 Booking rows."""
        room = db.query(Room).first()
        user = db.query(User).filter(User.role == "admin").first()

        start = make_dt("2024-05-06", "10:00")  # Monday
        end = make_dt("2024-05-06", "11:00")
        rrule = "FREQ=WEEKLY;COUNT=4"

        created, conflicts = create_recurring_booking(
            db=db,
            user_id=user.id,
            room_id=room.id,
            title="Weekly Standup",
            start_time=start,
            end_time=end,
            rrule_str=rrule,
        )

        assert len(created) == 4
        assert conflicts == []

    def test_recurring_instances_share_parent_id(self, db):
        """All recurring instances (except first) must share parent_booking_id."""
        room = db.query(Room).first()
        user = db.query(User).filter(User.role == "admin").first()

        start = make_dt("2024-06-03", "14:00")
        end = make_dt("2024-06-03", "15:00")
        rrule = "FREQ=WEEKLY;COUNT=4"

        created, _ = create_recurring_booking(
            db=db,
            user_id=user.id,
            room_id=room.id,
            title="Parent Test",
            start_time=start,
            end_time=end,
            rrule_str=rrule,
        )

        # First instance is the parent; rest should reference it
        parent_id = created[0].id
        for booking in created[1:]:
            assert booking.parent_booking_id == parent_id

    def test_recurring_instances_are_7_days_apart(self, db):
        """Each weekly occurrence must be exactly 7 days after the previous."""
        room = db.query(Room).first()
        user = db.query(User).filter(User.role == "admin").first()

        start = make_dt("2024-07-01", "09:00")
        end = make_dt("2024-07-01", "10:00")
        rrule = "FREQ=WEEKLY;COUNT=4"

        created, _ = create_recurring_booking(
            db=db,
            user_id=user.id,
            room_id=room.id,
            title="Gap Test",
            start_time=start,
            end_time=end,
            rrule_str=rrule,
        )

        for i in range(1, len(created)):
            delta = created[i].start_time - created[i - 1].start_time
            assert delta == timedelta(days=7), (
                f"Expected 7-day gap between instances {i - 1} and {i}, got {delta}"
            )

    def test_recurring_conflict_raises_409(self, db):
        """
        If a blocking booking exists on any recurrence slot,
        create_recurring_booking must raise HTTPException 409.
        """
        room = db.query(Room).first()
        admin = db.query(User).filter(User.role == "admin").first()

        # Block week-2 slot: 2024-08-12 09:00–10:00
        create_booking(
            db=db,
            room_id=room.id,
            user_id=admin.id,
            title="Blocker",
            start_time=make_dt("2024-08-12", "09:00"),
            end_time=make_dt("2024-08-12", "10:00"),
        )

        # Try to create weekly recurring starting 2024-08-05 (week 1 ok, week 2 conflicts)
        with pytest.raises(HTTPException) as exc_info:
            create_recurring_booking(
                db=db,
                user_id=admin.id,
                room_id=room.id,
                title="Blocked Recurring",
                start_time=make_dt("2024-08-05", "09:00"),
                end_time=make_dt("2024-08-05", "10:00"),
                rrule_str="FREQ=WEEKLY;COUNT=4",
            )

        assert exc_info.value.status_code == 409
        detail = exc_info.value.detail
        # Detail should contain conflict information
        assert "conflicts" in detail or "conflict" in str(detail).lower()

    def test_recurring_db_row_count(self, db):
        """Verify DB row count matches returned list length."""
        room = db.query(Room).filter(Room.name == "Test Room B").first()
        user = db.query(User).filter(User.role == "admin").first()

        start = make_dt("2024-09-02", "11:00")
        end = make_dt("2024-09-02", "12:00")
        rrule = "FREQ=WEEKLY;COUNT=3"

        created, _ = create_recurring_booking(
            db=db,
            user_id=user.id,
            room_id=room.id,
            title="DB Count Test",
            start_time=start,
            end_time=end,
            rrule_str=rrule,
        )

        db_count = (
            db.query(Booking)
            .filter(Booking.title == "DB Count Test")
            .count()
        )
        assert db_count == len(created) == 3
