"""Initial schema – create all tables.

Revision ID: 001_initial
Revises:
Create Date: 2024-01-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ---------------------------------------------------------------------- #
    # users
    # ---------------------------------------------------------------------- #
    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True, index=True),
        sa.Column("email", sa.String, nullable=False, unique=True, index=True),
        sa.Column("hashed_password", sa.String, nullable=False),
        sa.Column("full_name", sa.String, nullable=False),
        sa.Column("role", sa.String, nullable=False, server_default="user"),
        sa.Column("location_preference", sa.String, nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
    )

    # ---------------------------------------------------------------------- #
    # locations
    # ---------------------------------------------------------------------- #
    op.create_table(
        "locations",
        sa.Column("id", sa.Integer, primary_key=True, index=True),
        sa.Column("name", sa.String, nullable=False, unique=True),
        sa.Column("address", sa.String, nullable=False),
    )

    # ---------------------------------------------------------------------- #
    # rooms
    # ---------------------------------------------------------------------- #
    op.create_table(
        "rooms",
        sa.Column("id", sa.Integer, primary_key=True, index=True),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("capacity", sa.Integer, nullable=False),
        sa.Column("has_projector", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column(
            "location_id",
            sa.Integer,
            sa.ForeignKey("locations.id"),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
    )

    # ---------------------------------------------------------------------- #
    # bookings
    # ---------------------------------------------------------------------- #
    op.create_table(
        "bookings",
        sa.Column("id", sa.Integer, primary_key=True, index=True),
        sa.Column("room_id", sa.Integer, sa.ForeignKey("rooms.id"), nullable=False),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("title", sa.String, nullable=False),
        sa.Column("start_time", sa.DateTime, nullable=False),
        sa.Column("end_time", sa.DateTime, nullable=False),
        sa.Column("attendees", sa.String, nullable=True),
        sa.Column("notes", sa.String, nullable=True),
        sa.Column("teams_meeting_url", sa.String, nullable=True),
        sa.Column("recurrence_rule", sa.String, nullable=True),
        sa.Column(
            "parent_booking_id",
            sa.Integer,
            sa.ForeignKey("bookings.id"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
    )

    # Composite index to speed up overlap queries
    op.create_index(
        "ix_booking_room_time",
        "bookings",
        ["room_id", "start_time", "end_time"],
    )

    # ---------------------------------------------------------------------- #
    # audit_logs
    # ---------------------------------------------------------------------- #
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer, primary_key=True, index=True),
        sa.Column(
            "booking_id",
            sa.Integer,
            sa.ForeignKey("bookings.id"),
            nullable=True,
        ),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("action", sa.String, nullable=False),
        sa.Column("changes", sa.String, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_index("ix_booking_room_time", table_name="bookings")
    op.drop_table("bookings")
    op.drop_table("rooms")
    op.drop_table("locations")
    op.drop_table("users")
