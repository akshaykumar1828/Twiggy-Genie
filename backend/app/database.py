from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from backend.app.config import get_settings

settings = get_settings()

url = make_url(settings.database_url)
if url.drivername in {"postgres", "postgresql"}:
    url = url.set(drivername="postgresql+psycopg")
options = {"pool_size": 4, "max_overflow": 4} if url.get_backend_name() == "postgresql" else {}
engine = create_engine(url, pool_pre_ping=True, **options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
