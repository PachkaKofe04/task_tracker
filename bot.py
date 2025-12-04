import os
import logging
from typing import Optional, List

import requests
from aiogram import Bot, Dispatcher, Router, F
from aiogram.filters import CommandStart
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message,
    ReplyKeyboardMarkup,
    KeyboardButton,
)

from dotenv import load_dotenv

# ============================
# Настройки и инициализация
# ============================

load_dotenv()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")

if not BOT_TOKEN:
    raise RuntimeError("TELEGRAM_BOT_TOKEN не задан в .env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("task_bot")

bot = Bot(token=BOT_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)
router = Router()
dp.include_router(router)

# ============================
# Клавиатура
# ============================

main_kb = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="📋 Все задачи"),
            KeyboardButton(text="🟢 Выполненные"),
        ],
        [
            KeyboardButton(text="🔴 Невыполненные"),
            KeyboardButton(text="➕ Добавить задачу"),
        ],
        [
            KeyboardButton(text="🔁 Сменить статус"),
            KeyboardButton(text="🗑 Удалить задачу"),
        ],
        [
            KeyboardButton(text="🔍 Поиск"),
        ],
    ],
    resize_keyboard=True,
)


# ============================
# Состояния для FSM
# ============================

class AddTaskStates(StatesGroup):
    waiting_title = State()
    waiting_description = State()


class SearchStates(StatesGroup):
    waiting_query = State()


class EditStates(StatesGroup):
    waiting_toggle_id = State()
    waiting_delete_id = State()


# ============================
# Вспомогательные функции API
# ============================

def api_get_tasks(is_done: Optional[bool] = None,
                  query: Optional[str] = None) -> List[dict]:
    params = {}
    if is_done is not None:
        params["is_done"] = "true" if is_done else "false"
    if query:
        params["q"] = query

    resp = requests.get(f"{API_BASE_URL}/tasks", params=params, timeout=5)
    resp.raise_for_status()
    return resp.json()


def api_create_task(title: str, description: str) -> dict:
    payload = {
        "title": title,
        "description": description,
        "is_done": False,
    }
    resp = requests.post(f"{API_BASE_URL}/tasks", json=payload, timeout=5)
    resp.raise_for_status()
    return resp.json()


def api_get_task(task_id: int) -> dict:
    resp = requests.get(f"{API_BASE_URL}/tasks/{task_id}", timeout=5)
    if resp.status_code == 404:
        raise ValueError("TASK_NOT_FOUND")
    resp.raise_for_status()
    return resp.json()


def api_update_task_status(task_id: int, is_done: bool) -> dict:
    # сначала берём текущую задачу, чтобы не потерять title/description
    task = api_get_task(task_id)
    payload = {
        "title": task.get("title"),
        "description": task.get("description"),
        "is_done": is_done,
    }
    resp = requests.put(
        f"{API_BASE_URL}/tasks/{task_id}",
        json=payload,
        timeout=5,
    )
    if resp.status_code == 404:
        raise ValueError("TASK_NOT_FOUND")
    resp.raise_for_status()
    return resp.json()


def api_delete_task(task_id: int) -> None:
    resp = requests.delete(f"{API_BASE_URL}/tasks/{task_id}", timeout=5)
    if resp.status_code == 404:
        raise ValueError("TASK_NOT_FOUND")
    resp.raise_for_status()


# ============================
# Форматирование задач
# ============================

def format_tasks(tasks: List[dict]) -> str:
    if not tasks:
        return "Задач не найдено."

    lines = []
    for t in tasks:
        status = "✅" if t.get("is_done") else "🔴"
        tid = t.get("id")
        title = t.get("title") or "(без названия)"
        desc = t.get("description") or ""
        line = f"{status} #{tid}: *{title}*"
        if desc:
            line += f"\n   _{desc}_"
        lines.append(line)

    return "\n\n".join(lines)


# ============================
# Хендлеры
# ============================

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    text = (
        "Привет! Это простой Task Tracker ✅\n\n"
        "Я умею:\n"
        "• добавлять задачи\n"
        "• показывать все / выполненные / невыполненные\n"
        "• искать задачи по тексту\n"
        "• менять статус задачи\n"
        "• удалять задачу\n\n"
        "Выбирай действие на клавиатуре ниже 👇"
    )
    await message.answer(text, reply_markup=main_kb)


# ----- списки задач -----

@router.message(F.text == "📋 Все задачи")
async def handle_all_tasks(message: Message, state: FSMContext) -> None:
    await state.clear()
    try:
        tasks = api_get_tasks()
        text = "📋 *Все задачи:*\n\n" + format_tasks(tasks)
    except Exception as e:
        log.exception("Ошибка при получении всех задач")
        text = f"Не удалось получить список задач.\nОшибка: {e}"
    await message.answer(text, reply_markup=main_kb, parse_mode="Markdown")


@router.message(F.text == "🟢 Выполненные")
async def handle_done_tasks(message: Message, state: FSMContext) -> None:
    await state.clear()
    try:
        tasks = api_get_tasks(is_done=True)
        text = "🟢 *Выполненные задачи:*\n\n" + format_tasks(tasks)
    except Exception as e:
        log.exception("Ошибка при получении выполненных задач")
        text = f"Не удалось получить выполненные задачи.\nОшибка: {e}"
    await message.answer(text, reply_markup=main_kb, parse_mode="Markdown")


@router.message(F.text == "🔴 Невыполненные")
async def handle_not_done_tasks(message: Message, state: FSMContext) -> None:
    await state.clear()
    try:
        tasks = api_get_tasks(is_done=False)
        text = "🔴 *Невыполненные задачи:*\n\n" + format_tasks(tasks)
    except Exception as e:
        log.exception("Ошибка при получении невыполненных задач")
        text = f"Не удалось получить невыполненные задачи.\nОшибка: {e}"
    await message.answer(text, reply_markup=main_kb, parse_mode="Markdown")


# ----- добавление -----

@router.message(F.text == "➕ Добавить задачу")
async def handle_add_task_start(message: Message, state: FSMContext) -> None:
    await state.set_state(AddTaskStates.waiting_title)
    await message.answer("Введи заголовок задачи:", reply_markup=main_kb)


@router.message(AddTaskStates.waiting_title)
async def handle_add_task_title(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if not title:
        await message.answer("Заголовок не может быть пустым. Введи заголовок:")
        return

    await state.update_data(title=title)
    await state.set_state(AddTaskStates.waiting_description)
    await message.answer("Теперь введи описание задачи:")


@router.message(AddTaskStates.waiting_description)
async def handle_add_task_description(message: Message, state: FSMContext) -> None:
    description = (message.text or "").strip()
    data = await state.get_data()
    title = data.get("title", "")

    try:
        created = api_create_task(title=title, description=description)
        text = (
            "✅ Задача создана!\n\n"
            f"#{created.get('id')}: *{created.get('title')}*\n"
            f"_{created.get('description') or ''}_"
        )
    except Exception as e:
        log.exception("Ошибка при создании задачи")
        text = f"Не удалось создать задачу.\nОшибка: {e}"

    await state.clear()
    await message.answer(text, reply_markup=main_kb, parse_mode="Markdown")


# ----- поиск -----

@router.message(F.text == "🔍 Поиск")
async def handle_search_start(message: Message, state: FSMContext) -> None:
    await state.set_state(SearchStates.waiting_query)
    await message.answer("Введи текст для поиска по названию и описанию:")


@router.message(SearchStates.waiting_query)
async def handle_search_query(message: Message, state: FSMContext) -> None:
    query = (message.text or "").strip()
    if not query:
        await message.answer("Строка поиска не может быть пустой. Введи текст:")
        return

    try:
        tasks = api_get_tasks(query=query)
        text = f"🔍 *Результаты поиска по* «{query}»:\n\n" + format_tasks(tasks)
    except Exception as e:
        log.exception("Ошибка при поиске задач")
        text = f"Не удалось выполнить поиск.\nОшибка: {e}"

    await state.clear()
    await message.answer(text, reply_markup=main_kb, parse_mode="Markdown")


# ----- смена статуса -----

@router.message(F.text == "🔁 Сменить статус")
async def handle_toggle_start(message: Message, state: FSMContext) -> None:
    await state.set_state(EditStates.waiting_toggle_id)
    await message.answer("Введи ID задачи, у которой нужно переключить статус:")


@router.message(EditStates.waiting_toggle_id)
async def handle_toggle_id(message: Message, state: FSMContext) -> None:
    text_id = (message.text or "").strip()
    if not text_id.isdigit():
        await message.answer("Нужно число — ID задачи. Попробуй ещё раз:")
        return

    task_id = int(text_id)

    try:
        task = api_get_task(task_id)
        new_status = not task.get("is_done", False)
        updated = api_update_task_status(task_id, new_status)
        status_str = "✅ выполненной" if updated.get("is_done") else "🔴 невыполненной"
        text = (
            f"Статус задачи #{task_id} переключён.\n"
            f"Теперь она {status_str}."
        )
    except ValueError:
        text = f"Задача с ID {task_id} не найдена."
    except Exception as e:
        log.exception("Ошибка при смене статуса")
        text = f"Не удалось изменить статус.\nОшибка: {e}"

    await state.clear()
    await message.answer(text, reply_markup=main_kb)


# ----- удаление -----

@router.message(F.text == "🗑 Удалить задачу")
async def handle_delete_start(message: Message, state: FSMContext) -> None:
    await state.set_state(EditStates.waiting_delete_id)
    await message.answer("Введи ID задачи, которую нужно удалить:")


@router.message(EditStates.waiting_delete_id)
async def handle_delete_id(message: Message, state: FSMContext) -> None:
    text_id = (message.text or "").strip()
    if not text_id.isdigit():
        await message.answer("Нужно число — ID задачи. Попробуй ещё раз:")
        return

    task_id = int(text_id)

    try:
        api_delete_task(task_id)
        text = f"🗑 Задача #{task_id} удалена."
    except ValueError:
        text = f"Задача с ID {task_id} не найдена."
    except Exception as e:
        log.exception("Ошибка при удалении задачи")
        text = f"Не удалось удалить задачу.\nОшибка: {e}"

    await state.clear()
    await message.answer(text, reply_markup=main_kb)


# ============================
# Точка входа
# ============================

async def main() -> None:
    log.info("Бот запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
