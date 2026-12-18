import logging
import os
import threading
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from fastapi import HTTPException
from sqlalchemy import DateTime, Integer, String, create_engine, func, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError, TimeoutError as SQLAlchemyTimeoutError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from logging_config import log_event


PROJECT_DIRECTORY = Path(__file__).resolve().parent
load_dotenv(PROJECT_DIRECTORY / ".env")


def _build_database_url():
    configured_url = os.getenv("DATABASE_URL")
    if configured_url:
        return configured_url

    database_name = os.getenv("DB_NAME")
    database_user = os.getenv("DB_USER")
    if not database_name or not database_user:
        return None

    return URL.create(
        "postgresql+pg8000",
        username=database_user,
        password=os.getenv("DB_PASSWORD") or None,
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=database_name,
    )


class Base(DeclarativeBase):
    pass


class ConnectionProbe(Base):
    __tablename__ = "connection_probes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "2"))
DB_MAX_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", "0"))
DB_POOL_TIMEOUT_SECONDS = float(os.getenv("DB_POOL_TIMEOUT_SECONDS", "0.5"))
if DB_POOL_SIZE < 1:
    raise ValueError("DB_POOL_SIZE must be at least 1")
if DB_MAX_OVERFLOW < 0:
    raise ValueError("DB_MAX_OVERFLOW cannot be negative")
if DB_POOL_TIMEOUT_SECONDS <= 0:
    raise ValueError("DB_POOL_TIMEOUT_SECONDS must be greater than zero")

DATABASE_URL = _build_database_url()

engine = None
SessionLocal = None
if DATABASE_URL:
    engine = create_engine(
        DATABASE_URL,
        pool_size=DB_POOL_SIZE,
        max_overflow=DB_MAX_OVERFLOW,
        pool_timeout=DB_POOL_TIMEOUT_SECONDS,
        pool_pre_ping=True,
    )
    SessionLocal = sessionmaker(
        bind=engine,
        class_=Session,
        autoflush=False,
        expire_on_commit=False,
    )

_schema_initialized = False
_schema_lock = threading.Lock()


def _pool_fields():
    if engine is None:
        return {
            "pool_size": DB_POOL_SIZE,
            "checked_out": 0,
            "max_overflow": DB_MAX_OVERFLOW,
            "overflow_in_use": 0,
        }
    return {
        "pool_size": engine.pool.size(),
        "checked_out": engine.pool.checkedout(),
        "max_overflow": DB_MAX_OVERFLOW,
        "overflow_in_use": max(engine.pool.overflow(), 0),
    }


def database_pool_status():
    return {
        **_pool_fields(),
        "timeout_seconds": DB_POOL_TIMEOUT_SECONDS,
    }


def _raise_pool_timeout(error):
    log_event(
        "database_pool_timeout",
        level=logging.ERROR,
        timeout_seconds=DB_POOL_TIMEOUT_SECONDS,
        **_pool_fields(),
    )
    raise HTTPException(
        status_code=503,
        detail="Database connection pool exhausted; retry after active queries finish.",
    ) from error


def _raise_database_error(error):
    log_event(
        "database_operation_failed",
        level=logging.ERROR,
        exc_info=True,
        **_pool_fields(),
    )
    raise HTTPException(
        status_code=503,
        detail="PostgreSQL is unavailable or the database operation failed.",
    ) from error


def initialize_database():
    global _schema_initialized

    if engine is None:
        raise HTTPException(
            status_code=503,
            detail="Database is not configured. Copy .env.example to .env and set local credentials.",
        )

    if _schema_initialized:
        return

    with _schema_lock:
        if _schema_initialized:
            return
        try:
            Base.metadata.create_all(engine)
        except SQLAlchemyTimeoutError as error:
            _raise_pool_timeout(error)
        except SQLAlchemyError as error:
            _raise_database_error(error)
        _schema_initialized = True


def get_db():
    initialize_database()
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except SQLAlchemyTimeoutError as error:
        session.rollback()
        _raise_pool_timeout(error)
    except SQLAlchemyError as error:
        session.rollback()
        _raise_database_error(error)
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def database_health(session: Session):
    return session.execute(text("SELECT 1")).scalar_one()


def run_slow_database_query(seconds: float):
    """Run a bounded PostgreSQL delay while holding one real pool connection."""
    initialize_database()
    session = SessionLocal()
    try:
        session.execute(text("SELECT pg_sleep(:seconds)"), {"seconds": seconds})
        session.commit()
    finally:
        session.close()
