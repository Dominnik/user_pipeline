# Test Report

На текущем этапе добавлены unit-тесты для локальных компонентов, OpenAI-compatible LLM-клиента, `ChatService`, `POST /chat`, fallback-ответов и локальный интеграционный тест pipeline. Тесты не выполняют внешние LLM-запросы и не используют реальный API-ключ.

Фактически добавленные проверки:

- `ChatRequest`: корректное значение, strip пробелов по краям, пустая строка, строка из пробелов, отсутствие `message`, 1000 и 1001 символ;
- `build_prompt`: system/user messages, сохранение пользовательского текста, сохранение `prompt_version`, отсутствие секретов в системном prompt, детерминированность;
- `postprocess_response`: обычный текст, strip пробелов, лишние пробелы внутри, несколько пустых строк, пустой результат и неверный тип;
- `MemoryTTLCache`: set/get, hit до TTL, miss, истечение TTL, clear, len, отклонение невалидного TTL, перезапись ключа;
- `build_cache_key`: стабильность и изменение ключа при изменении каждого значимого параметра;
- `LLMClient`: успешный ответ, URL `/v1/chat/completions`, тело запроса, заголовок авторизации без попадания в логи, timeout, ошибки конфигурации без HTTP-запроса, невалидный JSON, неправильная структура ответа, пустой `content`, HTTP 400/401/403/404 без retry, HTTP 429/500/503 с retry, timeout/connect error, общее число попыток, sleep только между попытками, exponential backoff, отсутствие sleep при первом успехе, закрытие внутреннего клиента и сохранение внешнего клиента открытым;
- `ChatService`: cache miss вызывает LLM и postprocessor, успешный результат сохраняется, повторный запрос идет из кеша, изменение message/model/temperature/prompt version меняет cache key, LLM/postprocessor ошибки пробрасываются и не кешируются, ошибки cache.get/cache.set не ломают успешный ответ, cache hit/miss логируются, API-ключ не попадает в логи;
- `POST /chat`: успешный ответ, `cached=true/false`, UUID `request_id`, совпадение `X-Request-ID` и body, валидация 400, fallback 503 для LLM-ошибок, 500 для неожиданных ошибок, отсутствие внутренних exception text и API-ключей в ответах;
- интеграционный pipeline: настоящий `ChatService`, prompt builder, postprocessor и `MemoryTTLCache` с fake LLM; первый запрос `cached=false`, второй идентичный `cached=true`, LLM вызван один раз, в логах есть `cache_miss` и `cache_hit`;
- JSON-логи: сформированная строка является валидным JSON, чувствительные значения редактируются, payload preview ограничен.

Фактическая команда запуска:

```bash
.venv/bin/python -m pytest -v
```

Фактический результат:

```text
119 passed, 1 warning
```

Все HTTP-вызовы LLM-клиента в тестах мокировались через `respx`, а pipeline/API тесты использовали fake-сервисы. Внешние LLM-запросы не выполнялись.

Ручная проверка с настроенным OpenAI-compatible провайдером успешно выполнена: подтверждены успешный ответ, cache miss, cache hit, валидация и fallback.

## Ручные проверки

Дата проверки: 2026-07-10

| Сценарий | Команда или описание | Ожидаемый результат | Фактический HTTP-статус | Статус | Скриншот |
| --- | --- | --- | --- | --- | --- |
| Health check | `curl -i http://127.0.0.1:8000/health` | HTTP 200, `{"status":"ok"}`, `X-Request-ID` | 200 | PASSED | `docs/screenshots/health_check.png` |
| Validation: empty message | `POST /chat` с `{"message":""}` | HTTP 400, `code=validation_error` | 400 | PASSED | `docs/screenshots/validation_error.png` |
| Validation: missing message | `POST /chat` с `{}` | HTTP 400, `code=validation_error` | 400 | PASSED | `docs/screenshots/validation_error.png` |
| Live LLM request | `POST /chat` с нейтральным текстом | HTTP 200, непустой `summary`, `cached=false` | 200 | PASSED | `docs/screenshots/successful_request.png` |
| Cache hit live verification | Повтор live запроса без изменений | HTTP 200, `cached=true`, совпадающий `summary` | 200 | PASSED | `docs/screenshots/cache_hit.png` |
| Network fallback | Временный сервис на 8001 с недоступным локальным LLM endpoint | HTTP 503, `code=llm_unavailable` | 503 | PASSED | `docs/screenshots/fallback_503.png` |
| Timeout | Автоматические тесты `LLMClient` | Retry и контролируемая ошибка после попыток | N/A | AUTOMATED TEST ONLY | `docs/screenshots/pytest_result.png` |

Итоговые статусы:

- live LLM request: PASSED
- cache verification: PASSED
- validation verification: PASSED
- network fallback verification: PASSED
- timeout: AUTOMATED TEST ONLY

Live-проверка выполнена через настроенный OpenAI-compatible API. Первый запрос вернул HTTP 200, непустой `summary` и `cached=false`; второй идентичный запрос вернул HTTP 200 и `cached=true`. Пользовательские ответы не содержали stack trace, API-ключ или заголовок авторизации.
