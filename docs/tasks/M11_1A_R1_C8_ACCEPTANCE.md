# M11.1A-R1 · независимая проверка C8

11 декабря 2026 года · AI Service Manager · Draft PR #98

**R1 / `C8-M11.1A-01` — PASS.** После штатного Resume актуальный референс в каждом профиле автоматически прошёл Vision один раз. Первый запрос к разговорной модели содержал применённый анализ этого фото и опубликованные знания бизнеса. **M11.1A / A1 в Telegram `v9` — BLOCKED** на сохранении результата `prepare_service_request`. [Поручение C0](https://github.com/Elefesys/ai-service-manager/blob/9231d720d4a54129473d3b20b10f4c63e7eac4dd/docs/tasks/M11_HANDOFF.md#m11-1a-r1)

| Кандидат | Значение |
|---|---|
| Head | `485c8559b211b3644df4c4489eaf458b4fb78c99` |
| Дерево | `9a957452bb0568d9b62c8f6f32e251c0231c802e` |
| Стенд | Synthetic TEST, отдельная `asm_test`, PostgreSQL 18.6, Alembic `0056` |
| Настройки | UTF-8, `en_US.UTF-8`, UTC, `vector` 0.8.6, `btree_gist` 1.8, Python 3.13.5 |

Head и дерево сверены с GitHub и локальным checkout. Все 72 пути, изменённые поверх выданного C0 коммита, попадают в разрешённый список. На GitHub зафиксировано 12/12 успешных заданий CI, включая `m4-runtime-db`. Результаты ниже получены в отдельном прогоне C8. [PR #98](https://github.com/Elefesys/ai-service-manager/pull/98) · [Коммит](https://github.com/Elefesys/ai-service-manager/commit/485c8559b211b3644df4c4489eaf458b4fb78c99) · [CI](https://github.com/Elefesys/ai-service-manager/actions/runs/48778188126)

## После Resume и до первой генерации

В каждом прогоне владелец подтвердил контекст и выполнил Resume из `HUMAN`. Новое событие `100002` с сообщением Telegram `502` пришло в поколении управления `2`, уже в режиме `AI`. На старте в БД было 0 файлов, анализов и коммерческих объектов. Фото обработало штатное задание `PROCESS_TURN / AI_GENERATE`. Вызовов Vision по ручной команде владельца — 0. [Сценарий A1](https://github.com/Elefesys/ai-service-manager/blob/485c8559b211b3644df4c4489eaf458b4fb78c99/tests/m11_a1.py)

| Факт | Telegram `v9` | Контрольный `v7` |
|---|---:|---:|
| `getFile` / скачивание / сохранение фото | 1 / 1 / 1 | 1 / 1 / 1 |
| Vision до первого запроса к модели | 1 | 1 |
| Анализы `SUCCESS` с `applied_at` | 1 | 1 |
| Запросы к разговорной модели | 1 | 1 |
| Опубликованные фрагменты в первом запросе | 1 | 1 |
| Элементы портфолио из клиентского фото | 0 | 0 |
| Отправки `sendMessage` | 0 | 1 |
| Попытки `AI_GENERATE` | 1 | 1 |
| Результат `tests/m11_a1.py` | `1 failed`, exit 1 на строке 523 | `1 passed`, exit 0 |
| Состояние задания | `DEAD / DEPENDENCY_UNAVAILABLE` | `SUCCEEDED / OBSERVED` |

При входе в первый вызов модели адресная проверка считала из PostgreSQL уже применённый анализ. Совпали Workspace, Business, Client, Conversation, `message_id` и `message_version=1`, `file_id` и `file_version=2`. Модель получила `ANALYSED`, точный ID анализа, его наблюдение, хеш оригинала и хеш производного PNG. Хеш результата совпал между привязкой AIRun, OWNER API и сохранённым результатом. В том же запросе `business_knowledge_v3` содержал конфигурацию `PUBLISHED` с активацией `2` и фрагмент `OWNER_CONFIRMED_EXPLANATION` из закреплённых release и build. Цена 4 000 ₽, фиксированная предоплата 500 ₽ и длительность 65 минут пришли из опубликованной конфигурации. [Адресная проверка на PostgreSQL](https://github.com/Elefesys/ai-service-manager/blob/485c8559b211b3644df4c4489eaf458b4fb78c99/tests/test_m11_turn_vision_postgres.py#L175)

| Связь в прогоне A1 | `v9` | `v7` |
|---|---|---|
| Client | `01a265b4-5b00-7a9a-8238-d3852bb40847` | `01a265b4-8a36-7e45-b657-c40733920db7` |
| Conversation | `01a265b4-5b01-794e-ba46-1f459158422f` | `01a265b4-8a37-7f8c-bd19-89ce1dd58b23` |
| Resume receipt | `01a265b4-636f-74b0-b687-7122657d6398` | `01a265b4-9256-7200-902b-13926a5c6cbf` |
| AIRun | `01a265b4-6c25-7dde-94ea-cf062fe162ff` | `01a265b4-9b56-7430-ad2c-5edcc3c95a48` |
| AI_GENERATE | `01a265b4-6bee-7ace-aa18-d1c4e74e1379` | `01a265b4-9b0a-7de7-8db7-c7bacb42eca8` |
| Сообщение · версия 1 | `01a265b4-6396-7e29-85df-1273803f5a83` | `01a265b4-9282-736a-a9d2-c0d1deb7fbac` |
| Фото `READY` · версия 2 | `01a265b4-639a-744a-8816-4ab46d96e1b7` | `01a265b4-9285-79ff-acdd-afbead67da77` |
| Применённый анализ | `01a265b4-6c66-7466-9b3c-31f2d7e6119b` | `01a265b4-9bb2-71b4-afe7-3e22918ca6c1` |
| Release знаний | `01a265b4-5968-7f14-8b82-6db122e106a7` | `01a265b4-887b-7b17-b0ca-2c85061d3836` |
| Build знаний | `01a265b4-592e-7ece-bc2a-d0bbe19a3b0e` | `01a265b4-8841-7ea2-b8c4-6f13de16be61` |
| Фрагмент в запросе | `01a265b4-5912-7e61-acbf-f380c1876a3d` | `01a265b4-8820-7ea3-809d-39b91bffe969` |

| SHA-256 для обоих прогонов | Значение |
|---|---|
| Оригинал | `568f667300e8bb43664d8ad2367e27007cab512ca735181ffa866e73a3b0e5ad` |
| Производный PNG из запроса Vision | `21936a7ce369d395dc46468db6c36862dd14cfd624a9bd8dfce20cda6cdc2132` |
| Результат анализа | `44e5a4f11638e30bad308a390eeafccee62ed93f765b31c5466c9680e1f0fc0f` |

## Повторы и изменения во время анализа

Адресный набор прошёл **19/19**, в том числе 17 проверок с PostgreSQL. Чистая установка `0056` прошла. Отдельный сценарий перехода с заполненной `0055` сохранил исходный файл и ранее применённый анализ владельца. [Проверки R1](https://github.com/Elefesys/ai-service-manager/blob/485c8559b211b3644df4c4489eaf458b4fb78c99/tests/test_m11_turn_vision_postgres.py)

Дополнительный прогон C8 на тех же фикстурах PostgreSQL прошёл **8/8**. Проверил отзыв права во время Vision в обоих профилях, отзыв права до отправки и замену или удаление фото до и во время Vision в `v9`, а также `UNKNOWN` с повтором и рестартом в `v9`. Набор C8 задавал профиль для существующей `compose` и передавал сценарии в `test_source_and_authority_rechecked_at_dispatch_and_apply` и `test_unknown_is_charged_and_restart_cannot_send_again` из адресного набора.

| Сценарий | Фактический результат |
|---|---|
| Повтор события и запуск нового воркера после применения, `v7` и `v9` | Вход `DUPLICATE`. Vision 1 → 1, анализы 1 → 1, запросы к модели 1 → 1. Сохранён исходный ID анализа. |
| `UNKNOWN` после тайм-аута, затем повтор и рестарт, `v7` и `v9` | Vision 1 → 1, запись `UNKNOWN` 1 → 1, новых POST 0, применённых анализов и запросов к модели 0. Удержание 3,89 ₽ в анализе и AIRun. |
| Право ответа отозвано, файл заменён или удалён до отправки, оба профиля | Vision 0, модель 0, применённых анализов 0. Служебная запись анализа зафиксировала `ERROR`. |
| Право ответа отозвано, файл заменён или удалён во время запроса, оба профиля | Vision 1, модель 0, применённых анализов 0. Ответ сохранился как `SUCCESS` с `applied_at=NULL` и без ID анализа в привязке AIRun. |
| Takeover до отправки, смена поколения до и во время Vision | До отправки Vision 0. При смене поколения во время запроса Vision 1, применённых анализов и запросов к модели 0. |
| Текст без фото, фото в `HUMAN` до Resume, другой клиент | Vision 0, анализов 0 в каждом случае. |
| Недостаток бюджета AIRun или сеанса | При лимитах 0,30 ₽ на AIRun или 3,88 ₽ на сеанс Vision 0, анализов 0, вызовов модели 0. Успешный прогон использовал лимит AIRun 4,20 ₽. |

Во время обращений к имитатору Vision проверка `pg_stat_activity` показала 0 соединений `asm_runtime` в состоянии `idle in transaction`. Условие `COMMIT` для Telegram совпало между каталогами `0055` и `0056`. [Проверка каталога](https://github.com/Elefesys/ai-service-manager/blob/485c8559b211b3644df4c4489eaf458b4fb78c99/tests/test_m11_turn_vision.py#L17)

## Остановка `v9` на `prepare_service_request`

Первый запрос к модели уже содержал Vision и знания. Модель вернула `no_reply / REQUEST_PREPARATION` с одним допустимым намерением `prepare_service_request`, привязанным к актуальной версии исходного сообщения. При фиксации PostgreSQL вернул `P2001 / NOT_ALLOWED` из `platform.ai_runtime_command(uuid,uuid,text,jsonb)`, строка 173. На работающей схеме `0056` проверка для Telegram `v9` требует канонический результат `FINISH` в текущей транзакции календаря. Задание завершилось `DEAD / DEPENDENCY_UNAVAILABLE` с одной попыткой. [Проверка `COMMIT` в миграции `0050`](https://github.com/Elefesys/ai-service-manager/blob/485c8559b211b3644df4c4489eaf458b4fb78c99/migrations/versions/0050_scheduling_reminder_routes.py#L118)

В `v9` заявок, предложений, заказов, оплат, визитов, напоминаний и отправок клиенту — **0**. Последняя проверка сценария ждала `SUCCEEDED` и получила `DEAD`. Контрольный `v7` завершил предусмотренную проверку одним ответом. Сквозной A1 до визита остаётся `BLOCKED`. [Утверждение, на котором остановился `v9`](https://github.com/Elefesys/ai-service-manager/blob/485c8559b211b3644df4c4489eaf458b4fb78c99/tests/m11_a1.py#L523)

## Воспроизведение

Запуск из корня чистого checkout под `ASM_ENVIRONMENT=TEST` и `ASM_STORAGE_ENVIRONMENT=TEST`. Для подготовки отдельной базы применил `infra/postgres/bootstrap.sh` с тестовыми ролями и локальным подключением. Установка из lockfile и все прогоны выполнялись последовательно. Telegram, Vision, разговорная модель, embeddings и магазин работали через имитаторы. [Настройка тестовой БД](https://github.com/Elefesys/ai-service-manager/blob/485c8559b211b3644df4c4489eaf458b4fb78c99/docs/tasks/M11_1A_ACCEPTANCE.md#воспроизведение)

```bash
uv sync --locked --offline --no-install-project
source .venv/bin/activate
export PYTHONPATH="$PWD/backend/src:$PWD/tests:$PWD"
alembic upgrade 0056
env -u ASM_M11_A1_V7_CONTROL python -m pytest -c pyproject.toml -qs tests/m11_a1.py --tb=short
ASM_M11_A1_V7_CONTROL=1 python -m pytest -c pyproject.toml -qs tests/m11_a1.py --tb=short
python -m pytest -c pyproject.toml -vv tests/test_m11_turn_vision.py tests/test_m11_turn_vision_postgres.py --tb=short
```
