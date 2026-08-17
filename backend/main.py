from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from config import settings
from database import Base, engine
from routers.bookings_router import limiter
from routers import auth_router, admin_router, bookings_router, locations_router, rooms_router

app = FastAPI(title="Meeting Room Booking API")

# --------------------------------------------------------------------------- #
# Rate limiter
# --------------------------------------------------------------------------- #

app.state.limiter = limiter


async def _rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    return JSONResponse(
        status_code=429,
        content={"detail": f"Rate limit exceeded: {exc.detail}"},
    )


app.add_exception_handler(RateLimitExceeded, _rate_limit_handler)
app.add_middleware(SlowAPIMiddleware)

# --------------------------------------------------------------------------- #
# CORS
# --------------------------------------------------------------------------- #

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --------------------------------------------------------------------------- #
# Routers
# --------------------------------------------------------------------------- #

app.include_router(auth_router.router, prefix="/api")
app.include_router(rooms_router.router, prefix="/api")
app.include_router(bookings_router.router, prefix="/api")
app.include_router(locations_router.router, prefix="/api")
app.include_router(admin_router.router, prefix="/api")

# --------------------------------------------------------------------------- #
# Health check
# --------------------------------------------------------------------------- #


@app.get("/health", tags=["health"])
def health_check():
    return {"status": "ok"}


# --------------------------------------------------------------------------- #
# Startup
# --------------------------------------------------------------------------- #


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)
