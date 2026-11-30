# Архитектура с аналогиями Express.js

## Один запрос

Например, преподаватель нажимает «Опубликовать тест».

```text
POST /api/tests/42/publish
        |
        v
app/api/tests.py
        |
        v
app/controllers/test_controller.py
        |
        v
app/services/test_service.py
        |
        +--> TestRepository
        +--> ScoreRepository
        |
        v
PostgreSQL
```

В Express это обычно выглядело бы примерно как `router -> controller -> service -> repository`.

## FastAPI Depends ≈ middleware + DI

Express:

```js
router.post('/:id/publish', authTeacher, testController.publish)
```

FastAPI:

```python
@router.post('/{test_id}/publish')
def publish(
    test_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher_only),
):
    return test_controller.publish(db, actor, test_id)
```

`require_teacher_only` одновременно играет роль auth/role middleware и возвращает уже найденного пользователя.

## Pydantic ≈ Joi/Zod

В Express обычно приходится отдельно валидировать `req.body`. FastAPI сначала создаёт Pydantic-модель. Если payload не соответствует схеме, route handler вообще не вызывается и клиент получает `422`.

## SQLAlchemy ≈ Sequelize/TypeORM

- `app/models/entities.py` — описание таблиц и relationships;
- `app/db/*_repository.py` — `select`, `insert`/изменения и выборки;
- `Session` — unit of work на один HTTP request;
- `alembic/` — миграции.

## jQuery AJAX

Frontend остаётся обычным multi-page приложением. Jinja отдаёт HTML-каркас, а данные страницы загружаются через `$.ajax()` из `/api/...`.

Это специально не SPA: нет React/Vue, нет отдельного frontend build, а структура остаётся близкой к привычным HTML/CSS/JS проектам.
