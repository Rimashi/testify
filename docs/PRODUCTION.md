# Production deployment checklist

## 1. Подготовить `.env.production`

```bash
cp .env.production.example .env.production
chmod 600 .env.production
```

Сгенерировать `SECRET_KEY`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

Для PostgreSQL удобно использовать URL-safe пароль:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

В production обязательно:

```env
APP_ENV=production
COOKIE_SECURE=true
SECRET_KEY=<случайный секрет минимум 32 байта>
BOOTSTRAP_ADMIN_PASSWORD=<сильный пароль>
```

Приложение специально **откажется стартовать**, если production-конфигурация небезопасна.

## 2. HTTPS обязателен

`COOKIE_SECURE=true` означает, что браузер не отправляет session-cookie по HTTP.
Production Testify должен открываться как:

```text
https://your-domain.example
```

Перед контейнером приложения нужен reverse proxy / ingress с TLS (например Caddy, nginx, Traefik). Не включайте HSTS на домене, пока HTTPS не работает корректно.

## 3. Yandex OAuth

В кабинете Yandex OAuth создайте приложение **«Для авторизации пользователей»**, тип **Web-сервис**.

Права:

```text
cloud_api:disk.read
cloud_api:disk.write
```

Redirect URI должен буквально совпадать с переменной:

```env
YANDEX_REDIRECT_URI=https://your-domain.example/api/yandex/callback
```

В настройках приложения Яндекса добавьте тот же URI:

```text
https://your-domain.example/api/yandex/callback
```

Для локального теста можно дополнительно зарегистрировать:

```text
http://localhost:8000/api/yandex/callback
```

Полученные `Client ID` и `Client secret` положите только в server env:

```env
YANDEX_CLIENT_ID=...
YANDEX_CLIENT_SECRET=...
```

Не добавляйте их в Git и frontend JavaScript.

## 4. Запуск

```bash
docker compose --env-file .env.production up -d --build
```

Контейнер приложения сначала выполняет:

```bash
alembic upgrade head
```

поэтому таблица `auth_sessions` будет создана автоматически.

## 5. Проверка

```bash
docker compose ps
docker compose logs -f app
```

Health check:

```text
GET /api/health
```

После первого входа администратора bootstrap-пароль из env больше не переписывает уже существующего пользователя.

## 6. Не хранить production secrets в репозитории

Не коммитить:

```text
.env
.env.production
backup БД
Yandex Client Secret
PostgreSQL password
bootstrap admin password
```
