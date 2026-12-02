import base64
import hashlib
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool


logger = logging.getLogger("samray_license")
VALID_DURATIONS = {7, 15, 30}
MAX_AUDIO_BYTES = 8 * 1024 * 1024


class Base(DeclarativeBase):
    pass


class License(Base):
    __tablename__ = "licenses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    duration_days: Mapped[int] = mapped_column(Integer)
    monthly_requests: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    activated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    device_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class MonthlyUsage(Base):
    __tablename__ = "monthly_usage"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    license_id: Mapped[int] = mapped_column(ForeignKey("licenses.id"), index=True)
    month: Mapped[str] = mapped_column(String(7))
    requests: Mapped[int] = mapped_column(Integer, default=0)


class LicenseCredentials(BaseModel):
    license_key: str = Field(min_length=10, max_length=100)
    device_id: str = Field(min_length=8, max_length=100)


class ActivationRequest(LicenseCredentials):
    pass


class CreateLicenseRequest(BaseModel):
    days: int = Field(ge=7, le=30)
    monthly_requests: int = Field(ge=1, le=100_000)


class LicenseKeyRequest(BaseModel):
    license_key: str = Field(min_length=10, max_length=100)


class GenerateRequest(LicenseCredentials):
    model: str = Field(min_length=1, max_length=200)
    audio_b64: str = Field(min_length=1, max_length=12_000_000)
    system_prompt: str = Field(min_length=1, max_length=30_000)


def _normalize_database_url(url):
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def _hash_key(license_key):
    return hashlib.sha256(license_key.strip().upper().encode("utf-8")).hexdigest()


def _generate_key():
    raw = secrets.token_hex(16).upper()
    return "SR-" + "-".join(raw[index:index + 4] for index in range(0, len(raw), 4))


def _utc(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def create_app(
    database_url=None,
    gemini_api_key=None,
    admin_token=None,
    gemini_client_factory=None,
):
    default_database_url = f"sqlite:///{Path(__file__).resolve().with_name('licenses.db')}"
    database_url = _normalize_database_url(database_url or os.getenv("DATABASE_URL", default_database_url))
    engine_options = {"pool_pre_ping": True}
    if database_url.startswith("sqlite"):
        engine_options["connect_args"] = {"check_same_thread": False}
        if database_url in {"sqlite://", "sqlite:///:memory:"}:
            engine_options["poolclass"] = StaticPool
    engine = create_engine(database_url, **engine_options)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    Base.metadata.create_all(engine)

    app = FastAPI(title="Samray Reung License API", version="1.0.0")
    app.state.engine = engine
    app.state.session_factory = session_factory

    def get_db():
        with session_factory() as session:
            yield session

    def require_admin(authorization: Optional[str] = Header(default=None)):
        expected = admin_token or os.getenv("ADMIN_TOKEN", "")
        if not expected:
            raise HTTPException(
                status_code=503,
                detail={"code": "admin_not_configured", "message": "ADMIN_TOKEN មិនទាន់បានកំណត់។"},
            )
        scheme, _, supplied = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not secrets.compare_digest(supplied, expected):
            raise HTTPException(
                status_code=401,
                detail={"code": "admin_unauthorized", "message": "ត្រូវការសិទ្ធិអ្នកគ្រប់គ្រង។"},
            )

    def find_license(db, license_key, device_id, allow_first_activation=False):
        license_record = db.execute(
            select(License)
            .where(License.key_hash == _hash_key(license_key))
            .with_for_update()
        ).scalar_one_or_none()
        if license_record is None:
            raise HTTPException(
                status_code=404,
                detail={"code": "license_not_found", "message": "License Key មិនត្រឹមត្រូវទេ។"},
            )
        if license_record.revoked:
            raise HTTPException(
                status_code=403,
                detail={"code": "license_revoked", "message": "License Key នេះត្រូវបានបិទ។"},
            )

        now = datetime.now(timezone.utc)
        if license_record.activated_at is None:
            if not allow_first_activation:
                raise HTTPException(
                    status_code=403,
                    detail={"code": "license_not_activated", "message": "License Key មិនទាន់ Activate ទេ។"},
                )
            license_record.activated_at = now
            license_record.expires_at = now + timedelta(days=license_record.duration_days)
            license_record.device_id = device_id
        elif license_record.expires_at is None or now >= _utc(license_record.expires_at):
            raise HTTPException(
                status_code=403,
                detail={"code": "license_expired", "message": "License Key ផុតកំណត់ហើយ។"},
            )
        elif license_record.device_id is None:
            if not allow_first_activation:
                raise HTTPException(
                    status_code=409,
                    detail={"code": "device_unassigned", "message": "ត្រូវ Activate License Key លើម៉ាស៊ីននេះឡើងវិញ។"},
                )
            license_record.device_id = device_id
        elif not secrets.compare_digest(license_record.device_id, device_id):
            raise HTTPException(
                status_code=409,
                detail={"code": "device_mismatch", "message": "License Key នេះបាន Activate លើម៉ាស៊ីនផ្សេង។"},
            )
        return license_record

    def license_response(license_record, db):
        month = datetime.now(timezone.utc).strftime("%Y-%m")
        usage = db.execute(
            select(MonthlyUsage).where(
                MonthlyUsage.license_id == license_record.id,
                MonthlyUsage.month == month,
            )
        ).scalar_one_or_none()
        used = usage.requests if usage else 0
        return {
            "status": "active",
            "expires_at": _utc(license_record.expires_at).isoformat(),
            "duration_days": license_record.duration_days,
            "monthly_requests": license_record.monthly_requests,
            "requests_used": used,
            "requests_remaining": max(0, license_record.monthly_requests - used),
        }

    def reserve_request(license_key, device_id):
        month = datetime.now(timezone.utc).strftime("%Y-%m")
        with session_factory.begin() as db:
            license_record = find_license(db, license_key, device_id)
            usage = db.execute(
                select(MonthlyUsage)
                .where(
                    MonthlyUsage.license_id == license_record.id,
                    MonthlyUsage.month == month,
                )
                .with_for_update()
            ).scalar_one_or_none()
            if usage is None:
                usage = MonthlyUsage(license_id=license_record.id, month=month, requests=0)
                db.add(usage)
                db.flush()
            if usage.requests >= license_record.monthly_requests:
                raise HTTPException(
                    status_code=429,
                    detail={"code": "monthly_quota_exceeded", "message": "បានប្រើអស់ quota ប្រចាំខែរបស់ License Key នេះ។"},
                )
            usage.requests += 1
            license_id = license_record.id
        return license_id, month

    def release_request(license_id, month):
        with session_factory.begin() as db:
            usage = db.execute(
                select(MonthlyUsage)
                .where(MonthlyUsage.license_id == license_id, MonthlyUsage.month == month)
                .with_for_update()
            ).scalar_one_or_none()
            if usage is not None and usage.requests > 0:
                usage.requests -= 1

    def make_gemini_client(api_key):
        if gemini_client_factory is not None:
            return gemini_client_factory(api_key)
        from google import genai
        return genai.Client(api_key=api_key)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/v1/licenses/activate")
    def activate(payload: ActivationRequest, db=Depends(get_db)):
        with db.begin():
            license_record = find_license(
                db,
                payload.license_key,
                payload.device_id,
                allow_first_activation=True,
            )
            return license_response(license_record, db)

    @app.post("/v1/licenses/validate")
    def validate(payload: LicenseCredentials, db=Depends(get_db)):
        with db.begin():
            license_record = find_license(db, payload.license_key, payload.device_id)
            return license_response(license_record, db)

    @app.post("/v1/licenses/deactivate")
    def deactivate(payload: LicenseCredentials, db=Depends(get_db)):
        with db.begin():
            license_record = find_license(db, payload.license_key, payload.device_id)
            license_record.device_id = None
        return {"status": "deactivated"}

    @app.post("/v1/admin/licenses")
    def create_license(payload: CreateLicenseRequest, _=Depends(require_admin), db=Depends(get_db)):
        if payload.days not in VALID_DURATIONS:
            raise HTTPException(
                status_code=422,
                detail={"code": "invalid_duration", "message": "រយៈពេលអនុញ្ញាតមានតែ 7, 15 ឬ 30 ថ្ងៃ។"},
            )
        raw_key = _generate_key()
        license_record = License(
            key_hash=_hash_key(raw_key),
            duration_days=payload.days,
            monthly_requests=payload.monthly_requests,
            created_at=datetime.now(timezone.utc),
        )
        db.add(license_record)
        db.commit()
        return {
            "license_key": raw_key,
            "days": payload.days,
            "monthly_requests": payload.monthly_requests,
            "status": "unused",
        }

    @app.post("/v1/admin/licenses/revoke")
    def revoke_license(payload: LicenseKeyRequest, _=Depends(require_admin), db=Depends(get_db)):
        with db.begin():
            license_record = db.execute(
                select(License).where(License.key_hash == _hash_key(payload.license_key)).with_for_update()
            ).scalar_one_or_none()
            if license_record is None:
                raise HTTPException(
                    status_code=404,
                    detail={"code": "license_not_found", "message": "រកមិនឃើញ License Key នេះទេ។"},
                )
            license_record.revoked = True
        return {"status": "revoked"}

    @app.post("/v1/admin/licenses/reset-device")
    def reset_device(payload: LicenseKeyRequest, _=Depends(require_admin), db=Depends(get_db)):
        with db.begin():
            license_record = db.execute(
                select(License).where(License.key_hash == _hash_key(payload.license_key)).with_for_update()
            ).scalar_one_or_none()
            if license_record is None:
                raise HTTPException(
                    status_code=404,
                    detail={"code": "license_not_found", "message": "រកមិនឃើញ License Key នេះទេ។"},
                )
            license_record.device_id = None
        return {"status": "device_reset"}

    @app.post("/v1/gemini/models")
    def list_models(payload: LicenseCredentials, db=Depends(get_db)):
        with db.begin():
            find_license(db, payload.license_key, payload.device_id)
        api_key = gemini_api_key or os.getenv("GEMINI_API_KEY", "")
        if not api_key:
            raise HTTPException(
                status_code=503,
                detail={"code": "gemini_not_configured", "message": "GEMINI_API_KEY មិនទាន់បានកំណត់លើ server។"},
            )
        try:
            client = make_gemini_client(api_key)
            names = [getattr(model, "name", "") for model in client.models.list()]
            return {"models": [name for name in names if name]}
        except Exception as exc:
            logger.warning("Gemini model discovery failed (%s)", type(exc).__name__)
            raise HTTPException(
                status_code=502,
                detail={"code": "gemini_upstream_error", "message": "មិនអាចភ្ជាប់ទៅ Gemini ដើម្បីអានបញ្ជី model បានទេ។"},
            ) from exc

    @app.post("/v1/gemini/generate")
    def generate(payload: GenerateRequest):
        api_key = gemini_api_key or os.getenv("GEMINI_API_KEY", "")
        if not api_key:
            raise HTTPException(
                status_code=503,
                detail={"code": "gemini_not_configured", "message": "GEMINI_API_KEY មិនទាន់បានកំណត់លើ server។"},
            )
        try:
            audio_bytes = base64.b64decode(payload.audio_b64, validate=True)
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail={"code": "invalid_audio", "message": "ទិន្នន័យ audio មិនត្រឹមត្រូវ។"},
            ) from exc
        if not audio_bytes or len(audio_bytes) > MAX_AUDIO_BYTES:
            raise HTTPException(
                status_code=413,
                detail={"code": "audio_too_large", "message": "Audio chunk លើសកម្រិតទំហំអនុញ្ញាត។"},
            )

        license_id, month = reserve_request(payload.license_key, payload.device_id)
        try:
            from google.genai import types

            client = make_gemini_client(api_key)
            response = client.models.generate_content(
                model=payload.model,
                contents=[
                    types.Part.from_bytes(data=audio_bytes, mime_type="audio/mp3"),
                    payload.system_prompt,
                ],
                config=types.GenerateContentConfig(temperature=0.2),
            )
            return {"text": response.text or ""}
        except Exception as exc:
            release_request(license_id, month)
            provider_status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
            logger.warning(
                "Gemini generation failed (%s, upstream status %s)",
                type(exc).__name__,
                provider_status,
            )
            if provider_status in {400, 404}:
                status_code = int(provider_status)
                error_code = "gemini_model_error"
                error_message = "Gemini មិនអាចប្រើ model ដែលបានស្នើសុំបានទេ។"
            elif provider_status in {429, 503}:
                status_code = int(provider_status)
                error_code = "gemini_temporarily_unavailable"
                error_message = "Gemini កំពុងមមាញឹក សូមសាកល្បងម្ដងទៀត។"
            else:
                status_code = 502
                error_code = "gemini_upstream_error"
                error_message = "Gemini មិនអាចបង្កើតលទ្ធផលបានទេ។"
            raise HTTPException(
                status_code=status_code,
                detail={"code": error_code, "message": error_message},
            ) from exc

    return app


app = create_app()
