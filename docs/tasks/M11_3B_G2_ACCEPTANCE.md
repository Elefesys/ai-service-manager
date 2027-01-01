# M11.3B / G2 · Независимая приёмка C8

2 января 2027 г. · Synthetic TEST · PostgreSQL 18.6 · `0064 (head)`.

**PASS.** Имитатор Telegram принял один `sendMessage` и зарегистрировал один эффект до перехвата. После потери ответа исходный Outbox сохранил `UNKNOWN`, а `SEND_AI_TEXT` завершился как `DEAD / UNKNOWN_EXTERNAL_RESULT` с одной попыткой. Два запуска нового воркера, повтор webhook и TAKEOVER, Retry и Replay с повтором в новой сессии добавили **0 отправок, 0 эффектов, 0 генераций**. Оба кабинета прошли Chromium 1280×720 и 393×727 с перезагрузкой.

| Идентификатор | Значение |
|---|---|
| Ветка доказательств | `c8/m11-3b-g2-inflight-unknown` |
| Старт C0 | `75cad4960cda4f4f53aebea2f11c51a17707a3ad` |
| Дерево старта | `36c31485fcc19185266ef544e8f3441cce81e579` |
| Продукт и единственный родитель старта | `9db8709cb3882f047508317ad80c565f457bbe1f` |
| Дерево продукта | `40f8c9f99772807ce66e682bb62135f719a15f49` |

От продукта в старте восемь файлов доказательств G1 и два документа координации. От принятого результата G1 отличаются ровно два документа координации. Для указанного SHA сверены 12/12 успешных заданий `push/main`. [Поручение C0](M11_HANDOFF.md#m11-3b-g2) · [Продукт](https://github.com/Elefesys/ai-service-manager/commit/9db8709cb3882f047508317ad80c565f457bbe1f) · [Результат G1](https://github.com/Elefesys/ai-service-manager/commit/ed8d1972c393e9503b10a6e5343f92eb2066749f) · [CI main](https://github.com/Elefesys/ai-service-manager/actions/runs/53143824647)

## Перехват после начала отправки

После явного Resume в `AI/g2` новый Telegram webhook создал исходные Inbox и Message. Штатный воркер сгруппировал реплику в Turn редакции 2 и обработал `AI_GENERATE`. Фактический запрос к синтетической модели на `SYNTHETIC_INTAKE_V1`, `conversation_v7 / conversation_result_v3`, `FAKE / EVAL_ONLY` использовал тот же источник и подтверждённый Native Context. Один вызов дал выбранный `reply`. В OWNER API исходящий текст первоначально был `PENDING`. PostgreSQL сохранил один Outbox и один `SEND_AI_TEXT` с нулём попыток.

Воркер получил действующий захват и прошёл проверку прав. Штатный `ai_delivery_begin` зафиксировал начало отправки. Имитатор проверил HTTP POST `sendMessage`, текст, чат и Business Connection и зарегистрировал эффект до удержания ответа. Независимое чтение PostgreSQL подтвердило `RUNNING / DISPATCHING`, сохранённые `dispatch_started_at` и `attempt_id`, попытку 1 и действующую аренду. Внешний запрос выполнялся вне транзакции воркера. TAKEOVER отдельным запросом OWNER вернул HTTP 200. Независимый GET подтвердил `HUMAN/g3` до снятия паузы. Запись отправки в этот момент ещё была `DISPATCHING` с тем же ID попытки.

| Событие | 02.01.2027, Новосибирск (UTC+7) |
|---|---|
| PostgreSQL зафиксировал `dispatch_started_at` | `00:51:12.275886` |
| Имитатор зарегистрировал единственный эффект POST | `00:51:12.277825` |
| Независимое чтение подтвердило `RUNNING / DISPATCHING` | `00:51:12.279270` |
| Принят TAKEOVER | `00:51:12.285379` |
| Независимый GET подтвердил HUMAN, ответ ещё удерживался | `00:51:12.306721` |
| Имитатор завершил ожидание с `httpx.ReadTimeout` | `00:51:12.308042` |
| Воркер завершил исходное задание | `00:51:12.311348` |
| Исходная граница аренды задания | `00:51:42.246093` |

В штатный `messaging_finish_send` пришли исходные Job и `attempt_id`, `UNKNOWN` и `UNKNOWN_EXTERNAL_RESULT`. Outbox перешёл из `DISPATCHING` в `UNKNOWN`. `provider_message_id` и `last_provider_message_id` остались пустыми. Исходный `SEND_AI_TEXT` завершился `DEAD`, сохранил тот же ID попытки в `last_attempt_id` и освободил аренду. Сработала управляемая потеря ответа имитатора. Отмен по рабочему таймеру было 0. [Проверка прав и отправка](../../backend/src/asm/messaging/worker.py#L426) · [Транспорт](../../backend/src/asm/telegram/client.py#L372) · [Контракт перехвата](../architecture/01_ARCHITECTURE_SPEC.md#L764)

## Мастер, оператор и восстановление

OWNER API сохранил исходящий текст и `UNKNOWN / UNKNOWN_EXTERNAL_RESULT` в том же диалоге `HUMAN/g3`. В истории мастер увидел «Результат неизвестен — повтора нет» и код причины. Команды повтора этой строки нет. В Ops API одна строка `SEND_AI_TEXT` с состоянием и доставкой `UNKNOWN`, исходными Job, Outbox, AIRun, корреляцией и точным временем начала. В health один `DEAD` и 0 просроченных аренд. В карточке «Команда недоступна» и нет кнопки Retry. Для этого вида задания поля `action` и `blocked_reason` в API пустые. В ответах Ops и карточке проверено отсутствие текста переписки. Внешний идентификатор Business Connection, идентификатор чата и секреты доступа в ответах диагностики отсутствовали.

Оператор работал в отдельной учётной записи с `retry` и `replay` в исходном Workspace. Прямой Retry по исходному `SEND_AI_TEXT` с актуальной версией 3 вернул HTTP 200 и квитанцию `DENIED / UNKNOWN_EXTERNAL_RESULT`. Replay на исходном Inbox с версией 2 выполнен в Chromium и вернул HTTP 200, `COMPLETED / ALREADY_APPLIED`, `event_result=PROCESSED`, исходные Inbox, `PROCESS_INBOX`, Message и диалог. Корреляция обработки совпала с исходной. В новой сессии того же оператора повтор обеих команд с теми же ключами, основаниями и версиями вернул те же ответы. В БД ровно две квитанции и две строки аудита этих команд. [Порядок проверок Retry](../../migrations/versions/0055_platform_ops_recovery.py#L341) · [Восстановление уже применённого входящего](../../migrations/versions/0055_platform_ops_recovery.py#L458)

Оба запуска нового воркера использовали новые пулы. Штатное восстановление подняло 0 заданий. Повтор того же webhook сохранил квитанцию Telegram и исходный Inbox, а повтор TAKEOVER вернул `REPLAY` с исходной квитанцией. Проверка после каждого шага сравнила ID, поколение, историю, статусы, Outbox, попытки, вызовы модели и транспорта. Осталось 8 Jobs, 3 Message, из них один исходящий, и 1 Outbox. Заявок, предложений, заказов, удержаний, визитов и денежных эффектов — 0. Vision — 0, embeddings — 2 с учётом публикации, наблюдений прав — 2. Счётчики после восстановления совпали с первым `UNKNOWN`.

| Шаг | Вызовы модели | Разрешённые попытки | HTTP POST `sendMessage` | Эффекты имитатора | Подтверждённые системой доставки |
|---|---:|---:|---:|---:|---:|
| Ответ подготовлен, Outbox `PENDING` | 1 | 0 | 0 | 0 | 0 |
| Имитатор удерживает ответ после POST | 1 | 1 | 1 | 1 | 0 |
| После таймаута и записи `UNKNOWN` | 1 | 1 | 1 | 1 | 0 |
| После первого запуска нового воркера | 1 | 1 | 1 | 1 | 0 |
| После повтора webhook и TAKEOVER | 1 | 1 | 1 | 1 | 0 |
| После Retry | 1 | 1 | 1 | 1 | 0 |
| После Replay | 1 | 1 | 1 | 1 | 0 |
| После повторов команд и второго запуска нового воркера | 1 | 1 | 1 | 1 | 0 |

В каждом кабинете прошло 8 наблюдений. На каждой ширине прочитан тот же исход сразу после `UNKNOWN` и после команд восстановления, в обеих точках также после перезагрузки. Chromium сопоставил диалог, исходящий Message, статус и отсутствие повтора в OWNER, а также Job, Outbox, корреляцию, время и запрет Retry в Ops.

## Идентификаторы цепочки

| Объект | ID или значение |
|---|---|
| Клиент | `01a2d260-753f-7146-b9eb-04f6a6cde8fa` |
| Диалог | `01a2d260-7541-7412-9e14-5b63d8925738` |
| Подключение | `01a2d260-69bb-7e75-a406-d2fb07e854a0` |
| Исходный Resume | `01a2d260-7db0-7295-b0e0-8f78a9b6f5e2` |
| Native Context | `01a2d260-7d8a-73d0-85a3-0340c4c247fb` |
| Telegram Update / квитанция | `100002` / `01a2d260-8214-77ae-b217-dd9870864f6c` |
| Inbox | `01a2d260-8213-785b-bf7a-6c8b8b640f31` |
| `PROCESS_INBOX` | `01a2d260-8213-7f37-956b-f1446e48226f` |
| Исходное входящее Message | `01a2d260-8221-7647-8180-db3935cc9819` |
| Turn, редакция 2 | `01a2d260-8224-7549-90ff-20d9494d9a5d` |
| AIRun | `01a2d260-8a4b-7938-be80-a67bfd2ee206` |
| `AI_GENERATE` | `01a2d260-8a20-78d9-a650-919d9ed24c29` |
| Исходящее Message | `01a2d260-8b2d-7d54-a7b7-03ca796b2243` |
| Outbox | `01a2d260-8b2f-7ec1-9470-b96f30f37963` |
| `SEND_AI_TEXT` | `01a2d260-8b30-78cf-b847-fac05faddb89` |
| Попытка отправки | `c93d9b55-2cf9-46ac-b66d-f21ceadfcabf` |
| Корреляция входящего и задания отправки | `938533ca-57f7-43e7-b16d-ee849531aac2` |
| TAKEOVER / аудит | `01a2d260-8b9d-7617-bebd-15efbf9e4cfc` / `01a2d260-8b9d-7e39-8946-d7f1b59edb2a` |
| Retry / аудит | `01a2d260-9b40-7b79-9816-fd4964332c71` / `01a2d260-9b43-7204-be7b-bae0bfc8befa` |
| Replay / аудит | `01a2d260-9c22-76a3-abb1-33baec522333` / `01a2d260-9c25-7fbe-a414-fbcd6563161e` |

Версия источника в запросе модели `d9abb735d4df392241295c4089f1890991ae164e95c9f80889f0598aa377543f`.

## Воспроизведение

Выделенная чистая `asm_test` на loopback. PostgreSQL 18.6, UTF8, `en_US.UTF-8`, UTC, `vector` 0.8.6 и `btree_gist` 1.8. Python 3.13.5, pytest 9.1.1, Node 24.24.0, npm 11.21.3, Playwright 1.55.1 и Chromium 140.0.7339.186. Настоящие PostgreSQL, webhook, API, воркеры и собранный frontend. Синтетические границы Telegram, модели, embeddings и хранилища. SQL проверяемой цепочки только на чтение. Часы и сроки штатные. Внешних вызовов и обращений к магазину — 0. [Стенд G1](M11_3A_G1_R4_ACCEPTANCE.md#стенд-и-запуск) · [Сценарий](../../tests/m11_3b_g2.py) · [Фикстуры](../../tests/m11_3b_g2_fixtures.py) · [Chromium](../../frontend/e2e/m11-3b-g2.mjs)

Запуск из корня checkout. Для `bootstrap.sh` нужны отдельная чистая БД `asm_test` и данные локального администратора PostgreSQL. Задать `ASM_ENVIRONMENT=TEST`, `ASM_STORAGE_ENVIRONMENT=TEST`, синтетическое хранилище, `ASM_MIGRATION_DATABASE_URL`, `ASM_DATABASE_URL` и пароли обеих ролей. Chromium должен быть доступен Playwright.

```bash
uv sync --locked --no-install-project --link-mode=copy --python /usr/bin/python3.13
source .venv/bin/activate
npm ci --prefer-offline --prefix frontend --no-audit --no-fund
npm --prefix frontend run build
npm --prefix frontend run typecheck
sh infra/postgres/bootstrap.sh
alembic upgrade 0059
alembic upgrade 0060
alembic upgrade 0061
alembic upgrade 0062
alembic upgrade 0063
alembic upgrade 0064
alembic current
python -m pytest -c pyproject.toml -xqs tests/m11_3b_g2.py --tb=short
```

`alembic current` подтвердил `0064 (head)`. Сборка, typecheck, Ruff и проверка синтаксиса Node прошли. В первом запуске тест сравнивал `domain_ids` Replay со словарём, где отсутствовали необязательные поля. API вернул правильный диалог и четыре пустых коммерческих ID. Проверка уточнена в сценарии. Итоговый запуск на новой БД дал **`1 passed in 18.17s`**, код 0. Все ID, время и счётчики в отчёте взяты из этого запуска. Результат ограничен synthetic TEST.
