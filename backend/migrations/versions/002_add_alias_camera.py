"""Add alias to locations/rooms, has_camera to rooms.

Revision ID: 002_add_alias_camera
Revises: 001_initial
Create Date: 2026-05-22

"""
from alembic import op
import sqlalchemy as sa

revision = "002_add_alias_camera"
down_revision = "001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("locations", sa.Column("alias", sa.String, nullable=True))
    op.add_column("rooms", sa.Column("alias", sa.String, nullable=True))
    op.add_column("rooms", sa.Column("has_camera", sa.Boolean, nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("rooms", "has_camera")
    op.drop_column("rooms", "alias")
    op.drop_column("locations", "alias")
