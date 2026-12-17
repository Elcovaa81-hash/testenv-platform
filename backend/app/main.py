"""Точка входа FastAPI: REST API трекера задач с аутентификацией по JWT."""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import load_settings
from .db import SessionLocal, get_db, init_db, wait_for_db
from .models import Task, User
from .schemas import Credentials, InfoOut, TaskIn, TaskOut, TokenOut, UserOut
from .security import create_token, current_user, find_user, hash_password, verify_password
from .seed import seed

settings = load_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    wait_for_db()
    init_db()
    if settings.seed_data:
        with SessionLocal() as db:
            seed(db)
    yield


app = FastAPI(title="Task Tracker", version=settings.app_version, lifespan=lifespan,
              docs_url="/api/docs", openapi_url="/api/openapi.json")


@app.get("/api/health")
def health(db: Session = Depends(get_db)) -> dict:
    """Проверка работоспособности (liveness/readiness): включает запрос к БД."""
    db.execute(select(1))
    return {"status": "ok"}


@app.get("/api/info", response_model=InfoOut)
def info() -> InfoOut:
    """Показывает, какое тестовое окружение обслуживает запрос."""
    return InfoOut(env_name=settings.env_name, version=settings.app_version, seed_data=settings.seed_data)


# ---- Аутентификация -------------------------------------------------------
@app.post("/api/auth/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(data: Credentials, db: Session = Depends(get_db)) -> User:
    if find_user(db, data.username):
        raise HTTPException(status.HTTP_409_CONFLICT, "Пользователь уже существует")
    user = User(username=data.username, password_hash=hash_password(data.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Пользователь уже существует")
    db.refresh(user)
    return user


@app.post("/api/auth/login", response_model=TokenOut)
def login(data: Credentials, db: Session = Depends(get_db)) -> TokenOut:
    user = find_user(db, data.username)
    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверное имя пользователя или пароль")
    return TokenOut(access_token=create_token(user))


@app.get("/api/auth/me", response_model=UserOut)
def me(user: User = Depends(current_user)) -> User:
    return user


# ---- CRUD задач -----------------------------------------------------------
def _own_task(db: Session, user: User, task_id: int) -> Task:
    task = db.get(Task, task_id)
    if task is None or task.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Задача не найдена")
    return task


@app.get("/api/tasks", response_model=list[TaskOut])
def list_tasks(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[Task]:
    return list(db.scalars(select(Task).where(Task.owner_id == user.id).order_by(Task.id)))


@app.post("/api/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(data: TaskIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> Task:
    task = Task(**data.model_dump(), owner_id=user.id)
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@app.get("/api/tasks/{task_id}", response_model=TaskOut)
def get_task(task_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> Task:
    return _own_task(db, user, task_id)


@app.put("/api/tasks/{task_id}", response_model=TaskOut)
def update_task(task_id: int, data: TaskIn, user: User = Depends(current_user),
                db: Session = Depends(get_db)) -> Task:
    task = _own_task(db, user, task_id)
    for field, value in data.model_dump().items():
        setattr(task, field, value)
    db.commit()
    db.refresh(task)
    return task


@app.delete("/api/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> Response:
    db.delete(_own_task(db, user, task_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
