"""Заполнение БД тестовыми данными (включается переменной SEED_DATA=true)."""
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import Task, User
from .security import hash_password

DEMO_USERS = {
    "demo": "demo12345",
    "tester": "tester12345",
}

DEMO_TASKS = [
    ("Настроить Dockerfile для backend", "Непривилегированный пользователь, healthcheck", "done"),
    ("Описать стек в docker-compose", "Сервисы db, backend, frontend, adminer", "done"),
    ("Подключить Traefik", "Маршрутизация по имени хоста", "in_progress"),
    ("Настроить CI на GitHub Actions", "Сборка, тесты, публикация образов", "in_progress"),
    ("Проверить откат при неудачном обновлении", "rollback_config в стеке Swarm", "todo"),
    ("Написать smoke-тест окружения", "Проверка health, логина и CRUD", "todo"),
    ("Удалить окружение после закрытия PR", "Скрипт env-destroy.sh", "todo"),
]


def seed(db: Session) -> None:
    """Идемпотентно создаёт демо-пользователей и задачи."""
    if db.scalar(select(func.count()).select_from(User)):
        return
    try:
        for username, password in DEMO_USERS.items():
            user = User(username=username, password_hash=hash_password(password))
            db.add(user)
            db.flush()
            for title, description, status in DEMO_TASKS:
                db.add(Task(title=title, description=description, status=status, owner_id=user.id))
        db.commit()
    except IntegrityError:
        # другая реплика уже выполнила заполнение
        db.rollback()
