"""SQLAlchemy engine, session factory and declarative base.

We use synchronous SQLAlchemy: it is simpler to read and debug. FastAPI runs
plain `def` routes in a thread pool, so DB calls do not block the event loop.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import get_settings

settings = get_settings()

engine = create_engine(settings.database_url, pool_pre_ping=True)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass
