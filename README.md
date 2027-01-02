# Grovelet

**Маленькая роща знаний и времени.** Единое приложение: древовидная база знаний
в markdown (как Obsidian, но без плагинных джунглей) + календарь с cron-push
уведомлениями, быстрые фразы → события, ручное создание заметок в GUI, Telegram-бот с проактивными
сценариями, лёгкий ИИ для саммари дня.


## Архитектура (ADR-0001)

Центральный Python-backend на VPS — единственный источник истины
(markdown-vault на диске сервера + SQLite-индекс). Flutter-клиенты
(Windows/Linux/macOS/Android) — полный offline-first: локальный SQLite-кэш +
персистентная очередь операций. Зеркало папки на desktop и обязательный
three-way merge (diff3) — отдельные этапы плана.

## Структура

```
backend/   Python: API, sync, планировщик, Telegram-бот, ИИ (ревью владельца)
app/       Flutter-клиенты (генерируется ассистентом, ревью — CI)
docs/      QUESTIONS.md (решения), ROADMAP.md (этапы 0–10), adr/
```

## Разработка

```bash
cd backend
uv sync            # зависимости + dev-инструменты
uv run pytest      # тесты
uv run ruff check . && uv run ruff format --check .
uv run mypy src tests
uv run uvicorn grovelet.main:app --reload   # локальный запуск API
```

### Локальный хук mypy

Из корня репозитория один раз установи хук:

```bash
uv tool install pre-commit
pre-commit install
pre-commit run --all-files  # проверить вручную
```

При коммите изменений в исходниках или конфигурации backend хук запускает
mypy в строгом режиме для всего `backend/src`. В CI проверяются и исходники,
и тесты.

### Настройки

Читаются из переменных окружения или `backend/.env` (файл не коммитится).

| Переменная | По умолчанию | Смысл |
|---|---|---|
| `GROVELET_API_TOKEN` | пусто | токен API; без него закрытые маршруты отвечают 503 |
| `GROVELET_VAULT_DIR` | `data/vault` | папка с заметками — источник истины |
| `GROVELET_DB_PATH` | `data/grovelet.db` | SQLite: события, напоминания, индекс заметок |
| `GROVELET_HOME_TIMEZONE` | `Europe/Moscow` | пояс для фраз, саммари и cron |
| `GROVELET_SUMMARY_TIME` | `08:00` | саммари дня |
| `GROVELET_MORNING_PLAN_TIME` | `08:05` | вопрос о приоритетах |
| `GROVELET_EVENING_REVIEW_TIME` | `21:00` | вечерний разбор |
| `GROVELET_TELEGRAM_TOKEN` | пусто | токен от @BotFather; без него бот выключен |
| `GROVELET_TELEGRAM_CHAT_ID` | нет | единственный собеседник бота |
| `GROVELET_SCHEDULER_ENABLED` | `true` | напоминания и бот |
| `GROVELET_HTTP_PROXY` | нет | прокси для запросов к Telegram |

Чтобы узнать свой `chat_id`, запусти сервис с токеном бота и напиши боту:
номер появится в логе.

Сервис рассчитан на один процесс. Второй с той же базой запускай с
`GROVELET_SCHEDULER_ENABLED=false`, иначе напоминания придут дважды.

### API

Закрытые маршруты начинаются с `/api/v1` и требуют заголовок
`Authorization: Bearer <токен>`. Полное описание — на `/docs` запущенного сервиса.
Протокол синхронизации — [ADR-0002](docs/adr/ADR-0002-sync-protocol.md).

## Процесс

Монорепо, trunk-based: `main` + короткоживущие feature-ветки, conventional
commits. Python-PR мержит только владелец после ревью; Flutter-PR — ассистент
после зелёного CI. Секреты и личные данные никогда не попадают в репозиторий.

## Статус

Готов код этапов 1–3: API, планировщик, Telegram-бот, синхронизация. От этапа 0
остался сам VPS (I8). Следующий этап — 4, Flutter desktop: сначала согласуем
внешний вид, затем пишем код. План — [docs/ROADMAP.md](docs/ROADMAP.md).

## Лицензия

MIT — см. [LICENSE](LICENSE).

