# Manual Test Checklist

Дата проверки: 2026-07-10

## Сценарий 1. Health check

Запрос:

```http
GET /health
```

Ожидается:

- HTTP 200;
- тело `{"status":"ok"}`;
- присутствует `X-Request-ID`.

Статус: PASSED  
Фактический HTTP-статус: 200  
Фактический результат: тело `{"status":"ok"}`, заголовок `X-Request-ID` присутствует (`8803218f-6de6-4d96-b085-eb3582d9e242`).  
Подтверждение: `docs/screenshots/health_check.png`

## Сценарий 2. Корректный запрос

Запрос:

```http
POST /chat
Content-Type: application/json

{"message":"Текст для суммаризации"}
```

Ожидается:

- HTTP 200;
- непустой `summary`;
- `cached=false`;
- валидный `request_id`;
- `X-Request-ID` совпадает с `request_id`;
- в логах присутствуют `pipeline_started`, `cache_miss`, `llm_request_succeeded` и `pipeline_completed`.

Статус: PASSED  
Фактический HTTP-статус: 200  
Фактический результат: `summary` непустой, `cached=false`, `request_id=9e708645-7de5-49fb-838c-3220c3062320`, `X-Request-ID` совпал с `request_id`; в логах есть `pipeline_started`, `cache_miss`, `llm_request_succeeded`, `pipeline_completed`.  
Подтверждение: `docs/screenshots/successful_request.png`

## Сценарий 3. Повторный идентичный запрос

Повторить тот же `POST /chat` без изменения текста и настроек.

Ожидается:

- HTTP 200;
- `summary` совпадает с первым ответом;
- `cached=true`;
- LLM повторно не вызывается;
- в логах есть `cache_hit`.

Статус: PASSED  
Фактический HTTP-статус: 200  
Фактический результат: `cached=true`, `summary` совпал с первым ответом, `request_id=8993efb5-abf2-453c-9010-3672f29419f4`, `X-Request-ID` совпал с `request_id`; в логах есть `cache_hit`, новый успешный LLM-вызов для второго request_id отсутствует.  
Подтверждение: `docs/screenshots/cache_hit.png`

## Сценарий 4. Пустое поле

Запрос:

```json
{
  "message": ""
}
```

Ожидается:

- HTTP 400;
- `code=validation_error`;
- понятное сообщение;
- `request_id`;
- `X-Request-ID`.

Статус: PASSED  
Фактический HTTP-статус: 400  
Фактический результат: `code=validation_error`, сообщение `Поле message не должно быть пустым`, `request_id` и `X-Request-ID` присутствуют и совпадают (`e31c8cc9-e27f-4633-a562-08eb9af5155e`).  
Подтверждение: `docs/screenshots/validation_error.png`

## Сценарий 5. Отсутствующее поле

Запрос:

```json
{}
```

Ожидается:

- HTTP 400;
- `code=validation_error`;
- `request_id`;
- `X-Request-ID`.

Статус: PASSED  
Фактический HTTP-статус: 400  
Фактический результат: `code=validation_error`, сообщение `Поле message обязательно`, `request_id` и `X-Request-ID` присутствуют и совпадают (`869dc947-0fab-4787-9710-2a79de57a03d`).  
Подтверждение: `docs/screenshots/validation_error.png`

## Сценарий 6. Слишком длинный текст

Запрос: `message` длиной 1001 символ.

Ожидается:

- HTTP 400;
- `code=validation_error`;
- `request_id`;
- `X-Request-ID`.

Статус: NOT RUN  
Фактический HTTP-статус: TBD  
Фактический результат: отдельный ручной curl для 1001 символа на этом этапе не выполнялся; сценарий покрыт автоматическими тестами `tests/test_validation.py` и `tests/test_api.py`.  
Подтверждение: optional

## Сценарий 7. Сбой сети

Запуск отдельного экземпляра сервиса с заведомо недоступным локальным `LLM_BASE_URL`.

Ожидается:

- HTTP 503;
- `code=llm_unavailable`;
- приложение не падает;
- пользователю не показываются stack trace, URL провайдера или ключ;
- в логах видны retry и итоговая контролируемая ошибка.

Статус: PASSED  
Фактический HTTP-статус: 503  
Фактический результат: временный сервис на порту 8001 с недоступным локальным LLM endpoint вернул `code=llm_unavailable`, понятное сообщение, `request_id=1724efb7-df34-46d9-863b-902872444db0` и `X-Request-ID`; процесс остался работоспособным и был остановлен после проверки. В логах есть `llm_retry_scheduled` и контролируемая ошибка.  
Подтверждение: `docs/screenshots/fallback_503.png`

## Сценарий 8. Таймаут

Timeout проверен автоматическими тестами `LLMClient`. Ручная эмуляция timeout на этом этапе не выполнялась.

Статус: NOT RUN  
Фактический HTTP-статус: N/A  
Фактический результат: AUTOMATED TEST ONLY  
Подтверждение: `tests/test_llm_client.py`
