"""FastAPI application entrypoint for OfferTrust."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.auth import router as auth_router
from app.database import Base, SessionLocal, engine
from app.routers import candidate, fraud, hr, verification
from app.seed import seed_demo_data

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Initialize database schema and seed demo data on application startup."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo_data(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="OfferTrust",
    description="Transparent and Verified Recruitment Offer Portal",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Attach hardening headers to every HTTP response."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    return response


app.include_router(auth_router)
app.include_router(candidate.router)
app.include_router(hr.router)
app.include_router(verification.router)
app.include_router(fraud.router)

app.mount("/static", StaticFiles(directory=STATIC_DIR, check_dir=False), name="static")


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Return service health status for Cloud Run and Render readiness checks."""
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def serve_frontend() -> Response:
    """Serve the single-page frontend application."""
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        return JSONResponse(
            status_code=404,
            content={"detail": "Frontend index.html not found in app/static/"},
        )
    return FileResponse(index_path)
