from typing import Optional, List

from fastapi import FastAPI, HTTPException, Query

from sqlmodel import SQLModel, Field, Session, select
from sqlalchemy import create_engine, or_, func

from datetime import datetime




# =========================
# МОДЕЛЬ ДАННЫХ (ТАБЛИЦА)
# =========================

class Task(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    title: str
    description: str
    is_done: bool = False

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    # новое поле для поиска без учета регистра
    search_text: str = Field(default="", index=True)

# =========================
# НАСТРОЙКА БАЗЫ
# =========================

DATABASE_URL = "sqlite:///./task_tracker.db"
# sqlite:///./file.db  -> БД в файле рядом с main.py

engine = create_engine(
    DATABASE_URL,
    echo=True,  # echo=True -> печатает SQL-запросы в консоль (для обучения это полезно)
)


def create_db_and_tables() -> None:
    """
    Создаёт таблицы в БД, если их ещё нет.
    Берёт все классы, унаследованные от SQLModel (у нас это Task),
    и делает под них таблицы.
    """
    SQLModel.metadata.create_all(engine)


# =========================
# FASTAPI ПРИЛОЖЕНИЕ
# =========================

app = FastAPI(title="Task Tracker API")


@app.on_event("startup")
def on_startup() -> None:
    """
    Хук, который запускается один раз при старте приложения.
    Здесь мы создаём таблицы.
    """
    create_db_and_tables()


# =========================
# ЭНДПОИНТЫ
# =========================

@app.get("/tasks", response_model=list[Task])
def get_tasks(
    is_done: Optional[bool] = Query(None),
    q: Optional[str] = Query(
        None,
        description="Поиск по названию (title) и описанию (description)",
    ),
):
    """
    Получить список задач.
    ?is_done=true/false — фильтр по статусу.
    ?q=... — поиск по названию и описанию (без учёта регистра).
    """
    with Session(engine) as session:
        statement = select(Task)

        # Фильтр по статусу
        if is_done is not None:
            statement = statement.where(Task.is_done == is_done)

        # Поиск по тексту (без учёта регистра)
        if q:
            q_norm = f"%{q.lower()}%"
            statement = statement.where(
                or_(
                    func.lower(Task.title).like(q_norm),
                    func.lower(Task.description).like(q_norm),
                )
            )

        result = session.execute(statement)
        tasks = result.scalars().all()
        return tasks




@app.post("/tasks", response_model=Task)
def create_task(task: Task):
    """
    Создаёт новую задачу.
    """
    with Session(engine) as session:
        # Без id — ORM понимает, что это новая запись
        db_task = Task(
            title=task.title,
            description=task.description,
            is_done=task.is_done,
        )
        # нормализуем текст для поиска
        text = (db_task.title or "") + " " + (db_task.description or "")
        db_task.search_text = text.lower()

        session.add(db_task)   # добавили в сессию
        session.commit()       # зафиксировали изменения (INSERT)
        session.refresh(db_task)  # ORM обновил объект (получили id)
        return db_task


@app.put("/tasks/{task_id}", response_model=Task)
def update_task(task_id: int, updated: Task):
    """
    Обновить задачу по ID.
    """
    with Session(engine) as session:
        db_task = session.get(Task, task_id)
        if not db_task:
            raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

        # Обновляем поля
        db_task.title = updated.title
        db_task.description = updated.description
        db_task.is_done = updated.is_done
        db_task.updated_at = datetime.utcnow()

        # Обновляем поле для поиска (lower-case title + description)
        text = (db_task.title or "") + " " + (db_task.description or "")
        db_task.search_text = text.lower()

        session.add(db_task)
        session.commit()
        session.refresh(db_task)

        return db_task




@app.delete("/tasks/{task_id}")
def delete_task(task_id: int):
    """
    Удаляет задачу по ID.
    """
    with Session(engine) as session:
        task = session.get(Task, task_id)
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")

        session.delete(task)   # пометили объект на удаление
        session.commit()       # физически выполнили DELETE в БД

        return {"detail": f"Task {task_id} deleted"}


@app.get("/tasks/{task_id}", response_model=Task)
def get_task(task_id: int):
    """
    Возвращает одну задачу по ID.
    """
    with Session(engine) as session:
        db_task = session.get(Task, task_id)
        if not db_task:
            raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
        return db_task
