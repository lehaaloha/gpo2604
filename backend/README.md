# Backend (FastAPI + PostgreSQL)

## Первый запуск

1. **База данных** (нужен Docker Desktop):
   ```
   docker run --name pg-dev -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=hr_system -p 5432:5432 -v pgdata:/var/lib/postgresql/data -d postgres:16
   ```
   В следующие разы достаточно `docker start pg-dev`.
2. **Зависимости** (из папки `backend`): `pip install -r requirements.txt`
3. **Таблицы**: `alembic upgrade head`
4. **Демо-данные**: `python seed.py`
5. **Сервер**: `python -m uvicorn app.main:app --reload` — документация API: http://localhost:8000/docs

## Демо-аккаунты (пароль у всех `123456`)
`candidate@test.ru`, `hr@test.ru`, `manager@test.ru`, `admin@test.ru`

Чтобы пройти тесты заново: `python seed.py --reset-sessions`

## Миграции
После изменения моделей в `app/models/`:
```
alembic revision --autogenerate -m "что изменилось"
alembic upgrade head
```
Сгенерированный файл в `alembic/versions/` нужно закоммитить.

## Настройки (необязательно)
Переменные окружения, пример в `.env.example`: `DATABASE_URL`, `CORS_ORIGINS`, `SECRET_KEY`.
