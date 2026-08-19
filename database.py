"""
SupportFlow AI - Database engine & session management
Was made by Oleh Datsyk

Keeps all SQLAlchemy engine/session wiring in one place, separate from
route handlers and business logic. Works with SQLite out of the box and
with PostgreSQL simply by changing DATABASE_URL (no other code changes).
"""
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

import config

# SQLite needs check_same_thread=False because FastAPI can use different
# threads for different requests. This has no effect on PostgreSQL.
connect_args = {"check_same_thread": False} if config.DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(config.DATABASE_URL, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

Base = declarative_base()


def init_db() -> None:
    """Create all tables if they do not already exist."""
    import models  # noqa: F401  (ensures models are registered on Base)
    Base.metadata.create_all(bind=engine)


def get_db():
    """FastAPI dependency that yields a scoped session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope():
    """Context manager for use outside of FastAPI request handlers
    (e.g. inside the workflow engine or seed scripts)."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
