from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select

from .config import get_settings
from .db import Base, get_engine, get_sessionmaker
from .models import HRUser
from .security import hash_password
from .api.routes import auth, candidate, exams, hr_review


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    Path(settings.RECORDINGS_DIR).mkdir(parents=True, exist_ok=True)
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with get_sessionmaker()() as db:
        admin = await db.scalar(select(HRUser).where(HRUser.username == settings.ADMIN_USERNAME))
        if not admin:
            db.add(
                HRUser(
                    username=settings.ADMIN_USERNAME,
                    password_hash=hash_password(settings.ADMIN_PASSWORD),
                    name=settings.ADMIN_NAME,
                    is_active=True,
                )
            )
            await db.commit()
    yield
    await engine.dispose()


app = FastAPI(title="Okala Exam MVP API", version="0.2.0", lifespan=lifespan)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    if isinstance(exc.detail, dict) and "code" in exc.detail and "message" in exc.detail:
        return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})
    return JSONResponse(status_code=exc.status_code, content={"error": {"code": "HTTP_ERROR", "message": str(exc.detail)}})

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    # Keep internal exception details out of API responses.
    return JSONResponse(status_code=500, content={"error": {"code": "INTERNAL_ERROR", "message": "Internal server error."}})


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(auth.router, prefix="/api/v1")
app.include_router(exams.router, prefix="/api/v1")
app.include_router(candidate.router, prefix="/api/v1")
app.include_router(hr_review.router, prefix="/api/v1")
