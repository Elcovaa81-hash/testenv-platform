"""Подключение к базе данных и инициализация схемы."""
import time

from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import load_settings

settings = load_settings()

_connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args=_connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    """Базовый класс ORM-моделей."""


def get_db():
    """Зависимость FastAPI: сессия БД на время запроса."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def wait_for_db(retries: int = 30, delay: float = 2.0) -> None:
    """Ожидает готовности СУБД: в Swarm backend может стартовать раньше db."""
    for attempt in range(1, retries + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return
        except OperationalError:
            print(f"[db] СУБД недоступна, попытка {attempt}/{retries}", flush=True)
            time.sleep(delay)
    raise RuntimeError("СУБД недоступна: превышено число попыток подключения")


def init_db() -> None:
    """Создаёт таблицы. Для PostgreSQL используется advisory lock,
    чтобы несколько реплик backend не создавали схему одновременно."""
    from . import models  # noqa: F401  (регистрация моделей в metadata)

    with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            conn.execute(text("SELECT pg_advisory_xact_lock(727001)"))
        Base.metadata.create_all(bind=conn)
