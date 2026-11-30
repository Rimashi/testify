# Security hardening (v3.4)

Эта версия закрывает основные риски, найденные перед production-развёртыванием.

## Что изменено

1. **Публичные группы** — `GET /api/groups` возвращает только `id`, `name`, `subject`, `semester`. Сведения о преподавателях и Яндекс-ведомости публично не выдаются.
2. **Rate limit** — ограничены login, registration и синхронизация Яндекс Диска. Лимитер in-process и не создаёт дополнительную нагрузку на PostgreSQL/Redis.
3. **Security headers** — CSP, clickjacking protection, `nosniff`, referrer policy, permissions policy; в production также HSTS.
4. **Secure cookie** — production не стартует с `COOKIE_SECURE=false`, слабым/дефолтным `SECRET_KEY` или bootstrap-паролем.
5. **Excel Formula Injection** — ФИО, начинающиеся с `=`, `+`, `-`, `@`, записываются в XLSX как литеральный текст. Старые потенциально небезопасные ФИО исправляются при следующей синхронизации.
6. **Yandex OAuth** — signed `state` привязан к текущему пользователю Testify и к отдельной HttpOnly nonce-cookie браузера. После callback nonce удаляется.
7. **Revocable DB sessions** — JWT для авторизации пользователя больше не используется. В cookie хранится случайный opaque-token, а в БД только SHA-256 hash. Logout немедленно отзывает сессию.

## Нагрузка DB sessions

До изменения каждый авторизованный запрос делал чтение пользователя после проверки JWT.
Теперь запрос делает:

- поиск сессии по индексированному `token_hash`;
- чтение пользователя;
- `last_seen_at` обновляется не чаще одного раза в 15 минут на сессию.

Для учебного сервиса эта добавка невелика. Если приложение когда-нибудь станет очень большим, сессии можно вынести в Redis без изменения browser API.

## Rate limit и несколько контейнеров

Текущий limiter хранит счётчики в памяти процесса. Это подходит для текущего Docker deployment с одним Uvicorn process.

Если появятся несколько `app` replicas/workers, rate limit нужно перенести в Redis, Caddy/nginx/Traefik или другой общий слой, иначе каждый процесс будет иметь независимый счётчик.

## CSP

По умолчанию используется enforcing CSP. Inline JavaScript удалён. Inline CSS разрешён (`style-src 'unsafe-inline'`), потому что текущий frontend использует style attributes.

Для диагностики можно временно выставить:

```env
CSP_REPORT_ONLY=true
```

После проверки вернуть `false`.
