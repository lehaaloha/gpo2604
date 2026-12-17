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

Если PostgreSQL запущен на другом порту или с другими реквизитами, задайте `DATABASE_URL` в окружении.
Миграции, `seed.py` и приложение используют эту переменную для подключения к одной базе.

После изменения моделей в `app/models/`:
```
alembic revision --autogenerate -m "что изменилось"
alembic upgrade head
```
Сгенерированный файл в `alembic/versions/` нужно закоммитить.

## Оценивание открытых ответов

У текстового вопроса эталон хранится в `question_bank.reference_answer`. `python seed.py` заполняет
эталон для демонстрационного вопроса в тестировании «React и JavaScript», в том числе в существующей
демо-базе с пустым полем эталона.

При завершении теста API сохраняет статус, балл и детали оценки в `ai_assessments`. Кандидату
`GET /api/tests/{session_id}/result` возвращает `text_assessments` с баллами от 0 до 100 по каждому
отправленному открытому ответу. Поля `score` и `max_score` описывают вопросы с выбором. При конфликте
или неоднозначности критерий остаётся в знаменателе и не даёт баллов. Остальные подтверждённые
критерии учитываются. Если расчёт невозможен, сервер выставляет 0 и сохраняет причину в статусе
проверки. Новые завершённые попытки получают статус `checked`. Ранее завершённые попытки сохраняют
свои результаты, в том числе исторический статус `in_review`.

### Проверка из консоли и подключение фронтенда

Из папки `backend` можно передать эталон и ответ прямо в модуль.

```sh
python -m app.answer_evaluation.cli --reference "Цикл повторяет команды. Цикл проверяет условие." --student "Цикл повторяет команды. Он не проверяет условие."
```

Для запуска с готовыми локальными весами доступны параметры `--model-path`, `--nli-model-path` и `--offline`.
Команда выведет балл и результат проверки каждого утверждения.

Форма передаёт ответ в `PUT /api/tests/{session_id}/answers/{question_id}` с телом `{"text":"Ответ кандидата"}`.
`POST /api/tests/{session_id}/finish` запускает оценивание сохранённых ответов. API берёт эталон из
PostgreSQL, а интерфейс получает оценку через `GET /api/tests/{session_id}/result`.

Модели SBERT и NLI загружаются при первой проверке открытого ответа и переиспользуются в процессе
бэкенда. Для развёртывания без скачивания задайте `GPO_SBERT_MODEL_PATH` и `GPO_NLI_MODEL_PATH` с
путями к готовым каталогам моделей. Для загрузки в отдельный каталог задайте `HF_HOME` перед запуском
сервера. Для предварительной загрузки можно из `backend` вызвать
`python -c "from app.services.assessment import _evaluator; _evaluator().warmup()"` с теми же настройками.

Проверки модуля запускаются командой `python -B -m unittest discover -s tests`. Для проверок с локальными
весами моделей задайте `GPO_RUN_MODEL_TESTS=1` и запустите ту же команду.

## Датасет SberQuAD

Чтобы добавить кандидату тест «Понимание ИТ-текстов (SberQuAD)», из `backend` выполните:

```sh
alembic upgrade head
python seed.py --sberquad
```

Импорт использует проверенный список ИТ-вопросов из фиксированной версии `train`. В банк вопросов
сохраняются формулировки, контексты, исходные идентификаторы и эталоны. Из этого списка для демотеста
отбираются пять вопросов с разными контекстами. Повторный запуск сохраняет уже сформированный тест.
Пропущенные вопросы получают статус `unanswered`.

Активные ИТ-вопросы доступны через представление `it_question_bank`. Для выборки по категориям можно
выполнить `SELECT * FROM it_question_bank ORDER BY category, id`. Миграция архивирует старый тест
SberQuAD на общие темы. Незавершённые попытки, которые уже начались, можно закончить, а сохранённые
результаты остаются доступны.

В `POST /api/tests/{session_id}/start` фронтенд получает `questions[].text` и `questions[].context`.
Для оценки бэкенд передаёт модулю эталон из той же записи банка вопросов. При сравнении с размеченным
ответом нормализуются регистр, пробелы и конечная пунктуация. Совпавший ответ получает 100 баллов,
остальные формулировки проверяет существующий оценщик. Результаты доступны в `text_assessments`.

`load_sberquad()` возвращает `pandas.DataFrame` со столбцами `question` и `context`. По умолчанию
загружается `train`. Для других выборок передайте `split="validation"` или `split="test"`.
Исходные файлы скачиваются по запросу и кешируются Hugging Face.
[SberQuAD на Hugging Face](https://huggingface.co/datasets/kuznetsoffandrey/sberquad)

```python
from app.answer_evaluation.sberquad import load_sberquad

df = load_sberquad()
```

Команда из папки `backend` сохраняет эти два столбца в локальный Parquet.

```sh
python -m app.answer_evaluation.sberquad data/sberquad/train.parquet
```

## Настройки (необязательно)
Переменные окружения, пример в `.env.example`: `DATABASE_URL`, `CORS_ORIGINS`, `SECRET_KEY`.
