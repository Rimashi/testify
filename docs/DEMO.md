# Быстрая демонстрация проекта

Если сдавать нужно прямо сейчас, самый короткий сценарий такой.

## 1. Запуск

```bash
cp .env.example .env
docker compose up --build
```

Открыть `http://localhost:8000/login`.

Администратор по умолчанию:

```text
admin@ballplus.ru
admin12345
```

Можно сразу наполнить систему демонстрационными данными:

```bash
docker compose exec app python scripts/seed_demo.py
```

## 2. Что показать

1. Войти студентом `student@example.ru / student123`.
2. Показать mobile-first главную, доступный тест и историю.
3. Пройти демо-тест: ответы сохраняются AJAX-запросами по мере выбора.
4. Показать автоматический процент и начисление 0–3 баллов.
5. Войти автором `author@example.ru / author123`: у него уже есть +5 за авторство, но собственный опубликованный тест пройти нельзя.
6. Войти преподавателем `teacher@example.ru / teacher123`: показать группу, список студентов, суммы баллов, тесты и индивидуальное открытие теста.
7. Войти администратором: показать поиск пользователей, изменение ролей и назначение преподавателя группе.
8. При наличии Yandex OAuth credentials выдать пользователю роль teacher, привязать Яндекс, вставить в группе обычную публичную ссылку на XLSX и нажать синхронизацию. Ведомость имеет вид `ФИО | дата | дата | ... | Итого`.

## 3. Если Docker недоступен

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python scripts/seed_demo.py
uvicorn app.main:app --reload
```

В таком режиме автоматически используется SQLite. Для сдачи логика приложения та же; рабочая PostgreSQL-конфигурация лежит в `docker-compose.yml`.

## 4. Если спросят про архитектуру

HTTP-маршрут ничего не считает сам:

```text
api route -> controller -> service -> repository -> SQLAlchemy -> PostgreSQL
```

- `api` — URL, HTTP method, Depends;
- `controller` — тонкий переход от HTTP к use-case;
- `service` — бизнес-правила;
- `repository` — запросы к БД;
- `models` — SQLAlchemy entities;
- `schemas` — Pydantic validation.

## 5. Если спросят про безопасность

JWT хранится не в localStorage, а в `HttpOnly` cookie. Пароли хешируются Argon2. Права преподавателя и администратора проверяются на backend через FastAPI dependencies; скрытая кнопка на frontend не считается защитой.

Для production в README отдельно перечислены следующие шаги: CSRF, rate limit, audit log, восстановление пароля и более полноценные sessions/refresh tokens.
