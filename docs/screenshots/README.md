# Screenshots Checklist

Эта директория предназначена для скриншотов ручной сдачи. Изображения пока не созданы.

Сделайте следующие скриншоты:

1. `health_check.png` — участок терминала с командой `curl -i http://127.0.0.1:8000/health`, HTTP 200, телом `{"status":"ok"}` и заголовком `X-Request-ID`.
2. `successful_request.png` — участок терминала с успешным `POST /chat`, HTTP 200, непустым `summary`, `cached=false`, `request_id` и `X-Request-ID`.
3. `validation_error.png` — участок терминала с `POST /chat` и пустым или отсутствующим `message`, HTTP 400 и `code=validation_error`.
4. `cache_hit.png` — участок терминала со вторым идентичным `POST /chat`, HTTP 200, тем же `summary`, `cached=true` и новым `request_id`.
5. `fallback_503.png` — участок терминала с временным сервисом на порту 8001, HTTP 503 и `code=llm_unavailable`.
6. `pytest_result.png` — участок терминала с итогом `.venv/bin/python -m pytest -q`.
7. `cache_logs.png` — участок терминала или просмотрщик логов с событиями `cache_miss` и `cache_hit`, без API-ключей и заголовков авторизации.

Не включайте в скриншоты содержимое `.env`, API-ключи или заголовки авторизации.
