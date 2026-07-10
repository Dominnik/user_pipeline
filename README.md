# Minimal LLM Service

Учебный проект минимального устойчивого LLM-сервиса на FastAPI.

## Текущий статус

На этом этапе создана базовая структура проекта, конфигурация через переменные окружения, инфраструктура JSON-логирования и endpoint `GET /health`.

Также реализованы:

- валидация `ChatRequest`;
- prompt builder для сценария краткой суммаризации;
- postprocessor для уже извлеченного текста ответа модели;
- in-memory TTL cache;
- стабильный SHA-256 cache key.
- асинхронный OpenAI-compatible LLM-клиент на `httpx.AsyncClient`;
- timeout, классификация HTTP/сетевых ошибок и ограниченный retry.
- полный backend pipeline `POST /chat`;
- request_id middleware и заголовок `X-Request-ID`;
- единый формат пользовательских ошибок;
- безопасные структурированные JSON-логи.

Ручная проверка с настроенным OpenAI-compatible провайдером успешно выполнена: подтверждены успешный ответ, cache miss, cache hit, валидация и fallback.

## Структура

```text
api/              HTTP-роуты и Pydantic-схемы
services/         бизнес-логика pipeline
llm/              prompt builder, LLM-клиент, postprocessor и ошибки
cache/            in-memory TTL cache
config/           настройки приложения
observability/    настройка структурированного логирования
tests/            pytest-тесты локальных компонентов
logs/             директория для файлов логов
main.py           точка входа приложения
```

## Подготовка виртуального окружения

```bash
python -m venv .venv
source .venv/bin/activate
```

## Установка зависимостей

```bash
pip install -r requirements.txt
```

Для работы строго внутри локального виртуального окружения:

```bash
.venv/bin/python -m pip install -r requirements.txt
```

## Настройка окружения

Создайте `.env` на основе `.env.example`:

```bash
cp .env.example .env
```

Заполните параметры LLM перед будущим использованием `/chat`.

Нельзя коммитить `.env` и реальные API-ключи.

## Pipeline

`POST /chat` выполняет этапы:

```text
HTTP request
→ валидация ChatRequest
→ ChatService
→ prompt builder
→ cache lookup
→ LLM client
→ postprocessor
→ cache write
→ HTTP response
```

При cache hit сервис возвращает сохраненный итоговый summary без повторного вызова LLM и postprocessor.

## LLM-клиент

Клиент использует OpenAI-compatible endpoint:

```text
POST {LLM_BASE_URL}/v1/chat/completions
```

Timeout задается через `LLM_TIMEOUT_SECONDS` и передается непосредственно в HTTP-запрос.

`LLM_MAX_ATTEMPTS` означает общее число попыток, включая первый запрос. При `LLM_MAX_ATTEMPTS=3` возможны один первый запрос и две повторные попытки.

Retry выполняется только для временных ошибок:

- timeout;
- connection/network error;
- HTTP 429;
- HTTP 5xx.

Retry не выполняется для ошибок конфигурации, HTTP 400/401/403/404, невалидного JSON, неправильной структуры ответа и пустого `content`.

Backoff рассчитывается как:

```text
LLM_BACKOFF_BASE_SECONDS * 2 ** retry_index
```

Реальные запросы к LLM в тестах не выполняются: HTTP-вызовы мокируются локально через `respx`.

## Cache

Кеш хранится в памяти текущего процесса и имеет TTL `CACHE_TTL_SECONDS`, по умолчанию 600 секунд.

Cache key учитывает:

- валидированный `message`;
- `LLM_MODEL`;
- `LLM_TEMPERATURE`;
- system prompt;
- `PROMPT_VERSION`.

Кеш не включает `request_id`, timestamp, случайные значения или API-ключ. Ограничение: in-memory cache не общий между несколькими процессами приложения.

## Request ID

Каждый HTTP-запрос получает UUID v4. Он доступен:

- в поле `request_id` успешного ответа `/chat`;
- в теле ошибок;
- в заголовке `X-Request-ID`;
- в структурированных логах.

`request_id` не используется как часть cache key.

## POST /chat

Запрос:

```json
{
  "message": "Текст для суммаризации"
}
```

Пример:

```bash
curl -X POST http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"Текст, который необходимо кратко суммаризировать"}'
```

Успешный ответ:

```json
{
  "summary": "Краткое резюме",
  "cached": false,
  "request_id": "uuid"
}
```

Ответ из кеша:

```json
{
  "summary": "Краткое резюме",
  "cached": true,
  "request_id": "uuid"
}
```

Ошибка валидации, HTTP 400:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Поле message не должно быть пустым"
  },
  "request_id": "uuid"
}
```

Fallback при недоступности LLM, HTTP 503:

```json
{
  "error": {
    "code": "llm_unavailable",
    "message": "Сервис временно недоступен. Попробуйте позже."
  },
  "request_id": "uuid"
}
```

Неожиданная внутренняя ошибка, HTTP 500:

```json
{
  "error": {
    "code": "internal_error",
    "message": "Произошла внутренняя ошибка. Попробуйте позже."
  },
  "request_id": "uuid"
}
```

## Логи

Логи пишутся как JSON-строки в консоль и файл `LOG_FILE`.

События включают HTTP-этапы, pipeline, prompt, cache hit/miss, LLM-этап, postprocessing и ошибки. Для пользовательского текста, prompt и ответа модели логируется безопасное описание: ограниченный preview, длина и SHA-256. API-ключи, заголовки авторизации, полный `.env` и объект настроек не логируются.

## Запуск

```bash
python main.py
```

Также приложение можно импортировать через:

```bash
uvicorn main:app
```

## Проверка health endpoint

```bash
curl http://127.0.0.1:8000/health
```

Ожидаемый ответ:

```json
{"status":"ok"}
```

## Запуск тестов

```bash
.venv/bin/python -m pytest -v
```

## Ручная проверка

Финальный ручной чек-лист находится в [manual_test_checklist.md](manual_test_checklist.md).

Реальные ответы модели могут отличаться между запусками и зависят от настроенного OpenAI-compatible провайдера. Не добавляйте `.env`, API-ключи или заголовки авторизации в скриншоты, отчеты и коммиты.
