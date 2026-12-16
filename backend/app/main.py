from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select

from .config import get_settings, validate_security_settings
from .db import get_engine, get_sessionmaker
from .error_middleware import UnhandledErrorMiddleware
from .logging_setup import setup_logging
from .models import HRUser, Organization, SystemAdmin
from .security import hash_password
from .security_controls import is_allowed_origin, origin_from_header
from .request_limits import RequestBodyLimitMiddleware
from .api.routes import auth, candidate, exams, hr_review, images, uploads, ops, question_bank, candidate_bank, question_author
from .services.storage import get_storage, run_storage

# Configure logging after uvicorn's dictConfig, including in --reload child processes.
setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    validate_security_settings(settings)
    await run_storage(get_storage().ensure_directories)
    engine = get_engine()
    # Schema creation and upgrades are handled by the one-off app.migrate command.
    async with get_sessionmaker()() as db:
        organization = await db.scalar(select(Organization).where(Organization.slug == "default"))
        if not organization:
            organization = Organization(name="سازمان پیش‌فرض", slug="default", is_active=True)
            db.add(organization)
            await db.flush()

        admin = await db.scalar(select(HRUser).where(HRUser.username == settings.ADMIN_USERNAME))
        if not admin:
            db.add(
                HRUser(
                    username=settings.ADMIN_USERNAME,
                    password_hash=hash_password(settings.ADMIN_PASSWORD),
                    name=settings.ADMIN_NAME,
                    is_active=True,
                    organization_id=organization.id,
                )
            )
            await db.commit()

        if settings.OPS_ADMIN_USERNAME and settings.OPS_ADMIN_PASSWORD:
            ops_admin = await db.scalar(
                select(SystemAdmin).where(SystemAdmin.username == settings.OPS_ADMIN_USERNAME)
            )
            if not ops_admin:
                db.add(
                    SystemAdmin(
                        username=settings.OPS_ADMIN_USERNAME,
                        password_hash=hash_password(settings.OPS_ADMIN_PASSWORD),
                        name=settings.OPS_ADMIN_NAME,
                        is_active=True,
                    )
                )
                await db.commit()
    yield
    await engine.dispose()


app = FastAPI(title="Okala Exam MVP API", version="0.2.0", lifespan=lifespan)
settings = get_settings()


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    if isinstance(exc.detail, dict) and "code" in exc.detail and "message" in exc.detail:
        return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})
    return JSONResponse(status_code=exc.status_code, content={"error": {"code": "HTTP_ERROR", "message": str(exc.detail)}})


# Bound incoming request bodies before FastAPI/Starlette parses multipart uploads.
app.add_middleware(RequestBodyLimitMiddleware)
# Error handling is registered before CORS so CORS wraps generated 500 responses.
app.add_middleware(UnhandledErrorMiddleware)


@app.middleware("http")
async def csrf_origin_guard(request: Request, call_next):
    if request.method.upper() in {"POST", "PUT", "PATCH", "DELETE"}:
        origin = origin_from_header(
            request.headers.get("origin"), request.headers.get("referer")
        )
        if not is_allowed_origin(origin, settings.ALLOWED_ORIGINS):
            return JSONResponse(
                status_code=403,
                content={"error": {"code": "CSRF_ORIGIN_REJECTED", "message": "Request origin is not allowed."}},
            )
    return await call_next(request)


# CORS is outermost: it also decorates CSRF and request-size rejection responses.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Expose the exported workbook filename to the HR frontend.
    expose_headers=["Content-Disposition"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    # Keep internal exception details out of API responses.
    return JSONResponse(status_code=500, content={"error": {"code": "INTERNAL_ERROR", "message": "Internal server error."}})


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(auth.router, prefix="/api/v1")
app.include_router(ops.router, prefix="/api/v1")
app.include_router(question_bank.router, prefix="/api/v1")
app.include_router(question_author.features_router, prefix="/api/v1")
app.include_router(question_author.router, prefix="/api/v1")
app.include_router(candidate_bank.router, prefix="/api/v1")
app.include_router(exams.router, prefix="/api/v1")
app.include_router(candidate.router, prefix="/api/v1")
app.include_router(hr_review.router, prefix="/api/v1")
app.include_router(images.router, prefix="/api/v1")
app.include_router(uploads.router)
