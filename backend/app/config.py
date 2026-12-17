"""Конфигурация приложения.

Все параметры читаются из переменных окружения (принцип 12-factor).
Секреты (пароль БД, ключ JWT) могут передаваться либо напрямую
(переменная NAME), либо через файл Docker secret (переменная NAME_FILE).
"""
import os
from dataclasses import dataclass


def _read_secret(name: str, default: str = "") -> str:
    """Возвращает значение секрета: сначала из файла NAME_FILE, затем из NAME."""
    file_path = os.getenv(f"{name}_FILE")
    if file_path and os.path.exists(file_path):
        with open(file_path, encoding="utf-8") as fh:
            return fh.read().strip()
    return os.getenv(name, default)


def _as_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    env_name: str
    app_version: str
    seed_data: bool
    database_url: str
    jwt_secret: str
    jwt_ttl_minutes: int


def load_settings() -> Settings:
    """Формирует настройки; DATABASE_URL имеет приоритет (используется в тестах)."""
    database_url = os.getenv("DATABASE_URL", "")
    if not database_url:
        host = os.getenv("DB_HOST", "db")
        port = os.getenv("DB_PORT", "5432")
        name = os.getenv("DB_NAME", "app")
        user = os.getenv("DB_USER", "app")
        password = _read_secret("DB_PASSWORD", "app")
        database_url = f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{name}"

    return Settings(
        env_name=os.getenv("ENV_NAME", "local"),
        app_version=os.getenv("APP_VERSION", "dev"),
        seed_data=_as_bool(os.getenv("SEED_DATA", "false")),
        database_url=database_url,
        jwt_secret=_read_secret("JWT_SECRET", "dev-only-secret-change-me"),
        jwt_ttl_minutes=int(os.getenv("JWT_TTL_MINUTES", "60")),
    )
