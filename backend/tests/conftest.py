"""
pytest fixtures for the Meeting Room Booking System test suite.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# ── Application imports ────────────────────────────────────────────────────── #
from sqlalchemy.pool import StaticPool

from auth import create_access_token, get_current_user, get_password_hash
from database import Base, get_db
from main import app
from models import Location, Room, User


# --------------------------------------------------------------------------- #
# In-memory SQLite engine & session factory
# --------------------------------------------------------------------------- #

TEST_DATABASE_URL = "sqlite:///:memory:"

# StaticPool ensures all connections (including those in worker threads) share
# the same underlying in-memory SQLite database so tables created in setup are
# visible to the HTTP test client.
test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


# --------------------------------------------------------------------------- #
# db fixture – creates tables, seeds test data, yields session
# --------------------------------------------------------------------------- #

@pytest.fixture(scope="function")
def db():
    """
    Create all tables in an in-memory SQLite DB, seed minimal test data,
    yield the session, then drop all tables after the test.
    """
    Base.metadata.create_all(bind=test_engine)
    session = TestingSessionLocal()

    try:
        # ── Seed data ─────────────────────────────────────────────────────── #
        admin = User(
            email="admin@test.com",
            hashed_password=get_password_hash("Admin@123"),
            full_name="Test Admin",
            role="admin",
        )
        regular_user = User(
            email="user@test.com",
            hashed_password=get_password_hash("User@123"),
            full_name="Test User",
            role="user",
        )
        session.add_all([admin, regular_user])
        session.flush()

        location = Location(name="Test Location", address="123 Test Street")
        session.add(location)
        session.flush()

        room1 = Room(
            name="Test Room A",
            capacity=10,
            has_projector=True,
            location_id=location.id,
            is_active=True,
        )
        room2 = Room(
            name="Test Room B",
            capacity=4,
            has_projector=False,
            location_id=location.id,
            is_active=True,
        )
        session.add_all([room1, room2])
        session.commit()

        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


# --------------------------------------------------------------------------- #
# client fixture – TestClient with get_db override
# --------------------------------------------------------------------------- #

@pytest.fixture(scope="function")
def client(db):
    """
    Return a FastAPI TestClient whose get_db dependency is overridden
    to use the in-memory SQLite session from the `db` fixture.
    """

    def override_get_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


# --------------------------------------------------------------------------- #
# Token fixtures
# --------------------------------------------------------------------------- #

@pytest.fixture(scope="function")
def admin_token(db) -> str:
    """JWT token for the seeded admin user."""
    admin = db.query(User).filter(User.email == "admin@test.com").first()
    return create_access_token(data={"sub": str(admin.id)})


@pytest.fixture(scope="function")
def user_token(db) -> str:
    """JWT token for the seeded regular user."""
    user = db.query(User).filter(User.email == "user@test.com").first()
    return create_access_token(data={"sub": str(user.id)})
