# M9.3 · Независимая приёмка напоминаний

**C8 · 6 декабря 2026 года · FAIL.** В двух свежих чатах клиент выбрал время из полученного списка и получил подтверждение. К сроку отдельное напоминание о визите не пришло ни при `NONE`, ни после предоплаты 500 ₽. После рестарта мастер видел запись в календаре и пустой список задач по напоминаниям. Пять критериев прошли. Расхождения относятся к N1, N6 и N8. [Поручение C0 и критерии](https://github.com/Elefesys/ai-service-manager/blob/93d122949e892f9d3a51567c655e9f7677a5335e/docs/tasks/M9_HANDOFF.md#m9-3)

| Критерий | Результат | Наблюдение |
|---|---|---|
| N1 · Визит | **FAIL** | Оба выбора по коду дали по одному подтверждению. В том же чате вызовов отправки напоминания **0 → 0 → 0**, ожидалось **0 → 1 → 1**. В отдельной проверке уже созданной записи через имитатор Telegram счётчик **0 → 1 → 1**. |
| N2 · Время | **PASS** | После отказа в переносе пришло одно напоминание на 10:00. После принятого переноса до допуска отправлено 0 на 10:00 и 1 на 12:00. Отмена до допуска дала 0. Перенос после отправки сохранил оба исхода. Рестарт добавил 0. |
| N3 · Вопрос клиенту | **PASS** | При молчании пришёл один переспрос о дате. Ответ «Завтра» до срока или после захвата задания дал 0 старых переспросов и один список окон. Отзыв, изменение источника, HUMAN и Resume дали 0 старых отправок. |
| N4 · Ожидание мастера | **PASS** | Мастер увидел предмет, ответственного и срок. Отметки на нужной работе **0 → 1 → 1**, у второй работы 0. Решение, отзыв или истечение останавливают напоминания. Клиенту из таймера отправлено 0 сообщений. |
| N5 · Деньги и удержание | **PASS** | Неоплаченная ссылка получила одно предупреждение со сроком исходного Hold. После 200 ₽ вручную, 500 ₽ онлайн до допуска, спорной оплаты, возврата или истечения — 0. Поздние 500 ₽ остались у A, 16:00 осталось у B. Таймер добавил 0 обращений к магазину. |
| N6 · Маршрут и политика | **FAIL** | Закрытое окно Telegram дало одну задачу и 0 `sendMessage` через воркер и Console. Для всё ещё актуального визита из чата M7 владелец получил 0 задач при сохранённом `ROUTE_UNAVAILABLE`. Границы окна, тишины и частоты прошли. |
| N7 · Надёжность и изоляция | **PASS** | До внешнего допуска восстановлена одна отправка. После потери ответа — `UNKNOWN`, один вызов с учётом дубля и рестарта. События другого клиента или Workspace не разрешили отправку. Истории двух клиентов не пересеклись. |
| N8 · Клиент и мастер | **FAIL** | GJ-H и переход к работе мастера воспроизведены. На обеих ширинах после выбора времени клиент видит исходное подтверждение, мастер видит правильную запись. Отдельного напоминания и задачи о недоступном маршруте в этом диалоге нет. |

## От выбора времени до таймера

В двух независимых БД с новыми заявками исходный чат тестового транспорта M7 назывался `ai-10000`. Клиент попросил «На завтра после обеда» и выбрал код из ответа. Визит в обоих случаях 7 декабря, 12:00–13:05, `Asia/Novosibirsk`. Счётчик ниже учитывает внешние вызовы напоминания до срока, после него и после повторного входящего события с новым экземпляром воркера. Конфигурация `TEST` включала политику до выбора времени, тихие часы выключены. Часы PostgreSQL дошли до 06.12.2026 09:41:00 UTC+7, последнее входящее было примерно 1 мин 43 с назад, цель оставалась полезной до 10:11. Срок проверен по часам БД, текст подтверждения взят из фактической доставки.

| Факт | Без предоплаты | Своевременные 500 ₽ |
|---|---|---|
| Выбор и клиент | `Выбираю S-ZUTUZR` · `01a24938-3b94-7bf4-bc7c-7fcc05bafccf` | `Выбираю S-Z4SUZA` · `01a24938-3bbf-76b5-bd71-ae85fca5440f` |
| Фактический текст в исходном чате | «flower» · Synthetic tattoo consultation. Визит подтверждён. 07.12.2026 12:00 +0700 — 07.12.2026 13:05 +0700 (Asia/Novosibirsk). | Запись подтверждена на 07.12.2026 12:00 (Asia/Novosibirsk). |
| Подтверждений и Outbox | 1 · `01a24938-5884-75b3-95ce-48c7dd246e5d` | 1 · `01a24938-5a07-70b7-8191-9518648912dc` |
| Напоминаний и их текст | **0 → 0 → 0** · сообщения нет | **0 → 0 → 0** · сообщения нет |
| Appointment | `01a24938-584d-729a-a077-d841319d4b95` | `01a24938-59fb-778b-8d6a-8b992b0ded41` |
| Allocation | `01a24938-584a-7d03-90e1-e43aeb5f37f9` | `01a24938-584e-7f3d-91e2-b3d6643b72b5` |
| Hold | `01a24938-584b-7735-8eec-6b5c22e47da4` | `01a24938-584f-7590-bc0a-53199c5c763f` |
| Цель M9 | `01a24938-584d-7ee6-9a6c-54a0938723da` | `01a24938-59fc-7312-b458-2d3c390c8dfd` |
| Магазин за весь путь | 0 ссылок, 0 обязательств, 0 запросов, 0 ₽ | 1 ссылка, 1 POST создания, 1 GET платежа, 2 служебных GET магазина, 1 движение на 500 ₽ |

**C8-M9.3-01.** Первый расходящийся шаг — обработка наступившего таймера на подтверждённой записи. Ожидался один исходящий текст с местной датой, временем и зоной. В обоих случаях задание завершилось `DEAD / ROUTE_UNAVAILABLE`, без Message, Outbox, проверки прав или отправки. Повтор выбора, повтор webhook для оплаченного заказа, восстановление очереди и новый воркер добавили 0 вызовов. У каждого клиента сохранились исходные Appointment, Allocation, деньги и одно подтверждение.

Маршруты расходятся на границе срезов. На `0049` команда диалога M7 принимает `CONTROLLED` в тестовой БД, а отправка напоминания о визите проверяет активный `TELEGRAM`. Дополнительный прогон через входящий Telegram Business update «На завтра после обеда» на новой заявке `NONE` в чате `10000` дал 0 предложений, 0 действий выбора и 0 исходящих ответов. [Команда M7](https://github.com/Elefesys/ai-service-manager/blob/d2171b351c9365220ddd5489ea8ba36de315fbba/migrations/versions/0037_scheduling_intents.py#L283-L295) · [Маршрут напоминания](https://github.com/Elefesys/ai-service-manager/blob/d2171b351c9365220ddd5489ea8ba36de315fbba/migrations/versions/0045_appointment_reminders.py#L142-L149)

**C8-M9.3-02.** Сразу после того же таймера `appointment_reminder_review` вернул исходный ID цели, `ROUTE_UNAVAILABLE`, Appointment, диалог и ответственного. Владелец прочёл `GET /api/v1/workspaces/{ws}/businesses/{biz}/reminder-tasks` внутри полезного интервала и получил `items: []`. В Chromium после перезагрузки видны «Задач по напоминаниям нет.» и прежняя подтверждённая запись 12:00–13:05. Ожидалась одна задача с переходом в правильный диалог. При построении списка владельца запрос отбирает подключения `TELEGRAM`. [Чтение для Action Center](https://github.com/Elefesys/ai-service-manager/blob/d2171b351c9365220ddd5489ea8ba36de315fbba/migrations/versions/0047_client_question_followups.py#L432-L451)

Для повторной приёмки C8 предлагает провести исходную реплику через имитатор разрешённого Telegram Business до подтверждения M7/M8 и таймера M9. Критерии — **0 → 1 → 1** на открытом маршруте и одна задача мастеру для актуального визита при недоступном маршруте. Допуск в Telegram определяется принятым IMPL-009. [IMPL-009](../decisions/IMPL-009-m9-pilot-reminders.md)

### Что доставил имитатор Telegram на отдельно подготовленной записи

| Получатель | Подтверждение | Отдельное напоминание | Вызовы и деньги после повтора и рестарта |
|---|---|---|---|
| Чат `10004`, `NONE` | Визит подтверждён. 07.12.2026 16:00 (Europe/Moscow). | Напоминание о визите: 07.12.2026 16:00 (Europe/Moscow). | **0 → 1 → 1**, `SENT`, 0 запросов к магазину |
| Чат `10008`, 500 ₽ | Запись подтверждена на 07.12.2026 16:00 (Asia/Novosibirsk). | Напоминание о визите: 07.12.2026 16:00 (Asia/Novosibirsk). | **0 → 1 → 1**, `SENT`, 1 движение на 500 ₽, 0 добавленных M9 запросов |

Таймер сработал в 15:30 местной зоны визита при открытом окне и свежих правах. Для `NONE` штатная тестовая фикстура вызывает команды `offer/pick` и передаёт модели заранее составленный из результата текст подтверждения. Для 500 ₽ проверены checkout, webhook, GET платежа и подтверждение M8. В истории получателей появились отдельные сообщения `SEND_APPOINTMENT_REMINDER`, Outbox `01a24937-3130-7a41-9d30-db3e46aba3a7` и `01a24937-657e-7aad-af34-804f540cbc35`. [Как создаётся подтверждение в тесте `NONE`](https://github.com/Elefesys/ai-service-manager/blob/d2171b351c9365220ddd5489ea8ba36de315fbba/tests/test_m9_appointment_reminder_postgres.py#L200-L225)

## Чей ответ ожидается

**GJ-H.** На «Когда можно на розу завтра или послезавтра после обеда?» клиент получил «На какую дату посмотреть варианты?». При молчании в 06.12.2026 02:44:40 UTC пришло одно «Подскажите, на какую дату посмотреть варианты?». В другом прогоне клиент ответил «Завтра» после захвата таймера 02:44:53 UTC, до разрешения отправки. M7 прислал окна на 06.12 в 12:00, 12:15, 12:30 и 12:45 UTC. Переспросов 0. Счётчики «вопрос / переспрос / ответ с окнами» составили `1/1/1` и `1/0/1`. Повтор и рестарт добавили 0. Исходные вопросы имели Outbox `01a24934-175b-7bf2-963d-d2eae445d0ee` и `01a24934-4a44-76c3-9f77-93c486659541`.

**Ожидание решения мастера.** На одной из двух работ в Action Center появилась отметка «Напоминание мастеру · Нужно определить цену и длительность». Она открывает исходное согласование `01a24934-ab1c-7ff8-bc08-579cbddfd921`, ответственный `00000000-0000-4000-8000-0000000003eb`, срок 07.12.2026 02:35:18 UTC. После явного решения, отзыва или истечения новых отметок 0. Связанная эскалация M3 использует существующие таймеры. Когда она истекла раньше согласования M6, в кабинете осталось доступно действующее согласование. Внутренний таймер добавил 0 сообщений клиенту и 0 обращений к магазину.

**Закрытое окно Telegram.** Для отдельно созданного вопроса о дате после рестарта сохранилась одна задача `01a24936-ef8c-71ad-992c-327de54ef190` с причиной `ROUTE_UNAVAILABLE / REPLY_WINDOW_EXPIRED`. Мастер прочёл «Окно ответа в Telegram закрыто. Дождитесь нового сообщения клиента.» и одним нажатием открыл диалог `01a24936-d829-7b78-b2c2-a12a96aa4e2e`. Воркер и ручная команда Console сделали по одной проверке прав и по 0 `sendMessage`.

## Деньги, замена ссылки и занятое время

| Событие | Результат для клиента и мастера |
|---|---|
| Удержание ещё не оплачено | В чат `10000` за 5 минут до исходного срока 06.12.2026 09:49:35 UTC+7 пришло «Сеанс удержан на 07.12.2026 в 16:00 (Asia/Novosibirsk). Если ещё не внесли предоплату 500 ₽, внесите её до 06.12.2026 09:49:35 (Asia/Novosibirsk) по ссылке для этого сеанса. Если ссылка недоступна, уточните её у мастера.» Всего 1 ссылка, 1 предупреждение, 0 подтверждений. Повтор и рестарт дали ещё 0. |
| Две ссылки в одном чате | Для 16:00 и 18:00 у клиента были сообщения `99001` и `99002`. Предупреждение на 16:00 сослалось на `99001` через `reply_parameters.message_id`. Количество **0 → 1 → 1**. |
| Замена ссылки в момент таймера | Сохранились Hold `01a24936-c421-7432-b198-92d5b1e15aaa`, цель `01a24936-c531-7844-b1aa-048843a53a55` и срок 09:52:35.646770 UTC+7. Пока ответ магазина или отправка новой ссылки ожидались — 0 предупреждений. После `SENT` одно предупреждение ответило на новую ссылку `99002`. Проверены оба порядка обработчиков. Оплата и истечение до допуска дали 0. При потере ответа на само предупреждение по новой ссылке — `UNKNOWN`, один вызов после рестарта. |
| Деньги поступили между захватом и разрешением | После 200 ₽ вручную видны фактические 200 ₽ при `UNPAID`, предупреждений 0. После проверенных онлайн 500 ₽ — одно движение, одно подтверждение и 0 предупреждений. Таймер добавил 0 POST и GET. |
| Неопределённость и возврат | Потерянный ответ на создание платежа оставил checkout `UNKNOWN`, ссылку `PENDING`, целей и отправок 0. По возврату `UNKNOWN` резерв 300 ₽ сохранился. После отдельного офлайн-возврата всех ручных 200 ₽ зачтено 0 ₽. Ни в одном случае предупреждение не пришло. |

**Таймер на естественных часах.** Для отдельного Hold `01a24945-b857-7d31-af93-f9841d86284f` с двухминутным сроком воркер сам выбрал предупреждение в 09:54:55 UTC+7, за минуту до истечения. `available_at` совпал с `due_at`. До срока, после него и после повтора checkout с новым воркером — **0 → 1 → 1**. Обращения к магазину до и после таймера совпали.

**Поздняя оплата A и запись B.** 6 декабря исходное удержание A `01a2493f-8c64-7ce5-bfde-7db20b58d3d5` истекло по часам БД в 09:49:11.202446 UTC+7. Затем B занял 7 декабря 16:00–17:05 по `NONE`. В 09:49:11.417391 UTC+7 имитатор подтвердил платёж A. После повторного webhook и нового воркера у A одно движение на 500 ₽, одна задача `01a24941-62f1-7bf0-95de-d842d9336884`, 0 предупреждений и 0 подтверждений. У B прежние Appointment `01a24941-6167-7d7b-b1a1-b5a18f5b7b3a` и Allocation `01a24941-6166-7b44-95f2-f156e6e5f974`. За весь прогон — 1 POST платежа, 1 GET по payment ID и 2 служебных GET. В этом сценарии новый воркер получил просроченную задачу через тестовый `run_due` уже после записи B.

Сравнение до и после обработки таймера дало 0 новых денежных движений, чеков, ссылок, записей или изменений исходного срока и занятости. POST и GET, связанные с созданием и сверкой оплаты, принадлежат M8.

## Перенос, политика и восстановление

- **Действующее время.** При успешном переносе 7 декабря с 10:00 на 12:00 `Europe/Moscow` старый Appointment `01a24935-7bf1-7cc8-a355-fe39de37fb8e` связан с новым `01a24935-84f3-707f-8f39-891d20e2628c`. Когда перенос успел до разрешения отправки, пришло одно напоминание на 12:00. Если первое сообщение уже отправлено, старая попытка сохранила `SENT`, новое время получило своё сообщение. Счётчики после рестарта соответственно 1 и 2.
- **Границы.** При возрасте входящего `23:59:59` отправка прошла, при `24:00:00` — 0 `sendMessage`. При утрате права к моменту допуска — 0 отправок. При устаревшей проверке возобновление работы потребовало свежих прав. При отдельном фактическом ответе Telegram `403` зафиксированы одна попытка, 0 принятых сообщений и задача `SEND_REFUSED`. Для бизнеса в `Pacific/Honolulu` срок 02:30 внутри тишины 22:00–02:40 перенесён на 02:40, если оставалось полезное время. При истёкшем сроке и после простоя отправок 0. Политика `Europe/Moscow` действовала независимо. Две конкурентные цели одному клиенту дали `SENT` и `FREQUENCY_LIMIT`, на границе минимального интервала 60 минут разрешена следующая отправка. При двукратном местном 02:30 во время перевода часов — один вызов.
- **Два воркера и неопределённый результат.** При остановке до разрешения Outbox отсутствовал, после восстановления — один вызов. При потере ответа после возможной отправки или остановке до записи результата `DISPATCHING` завершился `UNKNOWN`. Число вызовов после дубля и рестарта осталось 1 для визита, вопроса и предупреждения об оплате. У визита в чате `10011` сообщение `01a24937-a0bd-706c-9d88-810d9ccb5228` в истории прямо показывает неопределённый исход.
- **Изоляция.** Подмена клиента или Workspace дала 0 внешних отправок по чужой цели. Через HTTP владельца в двух историях разных клиентов одного бизнеса общих Message ID — 0. Переспрос `01a2493a-1561-7ba9-9f8c-d96ec95879cd` присутствует только в исходном диалоге. Чтение через чужой Workspace получило `403`.

## Передача M10 · что доступно мастеру

Chromium 140.0.7339.186, размеры **1280×720** и **393×727**. Проверял штатный вход владельца, переход и повторное чтение после перезагрузки.

| Экран | Запись, причина и действие на обеих ширинах |
|---|---|
| Календарь мастера | В обоих исходных чатах есть «Запись подтверждена», тот же клиент и сеанс, визит 12:00–13:05 UTC+7. Из записи доступна работа. |
| История сообщений | Для двух доставленных напоминаний Telegram после перезагрузки видны «Исходящее», местное время визита и «Канал принял». При потерянном ответе — «Результат неизвестен — повтора нет». Происхождение напоминаний сверено по виду операции в Outbox. В двух исходных чатах видны подтверждения визита, отдельной строки напоминания нет. |
| Action Center · ожидание решения | Отметка с причиной открывает нужное согласование или связанную эскалацию. Видны ответственный и срок. После решения или отзыва кабинет перечитывает актуальный исход. |
| Action Center · закрытый Telegram | У вопроса о дате и у предупреждения о предоплате свои причины и свои диалоги. В отдельном прогоне удержания задача `01a24934-0960-7e31-aaa9-78d80d6b1d0a` открывает диалог клиента, получившего ссылку. |
| Action Center · поздние 500 ₽ | Из «Поступления на разбор» мастер одним нажатием открыл заказ A с суммой и причиной «Визит по этому удержанию не подтверждён. Срок удержания истёк.». После перезагрузки у B в календаре по-прежнему 16:00–17:05. |
| Action Center · визит из исходного чата M7 | При `ROUTE_UNAVAILABLE` список пуст. Владелец не может из него открыть причину или связанный диалог. Воспроизведено до и после перезагрузки на обеих ширинах. |

## Версия и воспроизведение

Продукт `d2171b351c9365220ddd5489ea8ba36de315fbba`, дерево `0600ffec9fc97fd078393068b1f1cb1dcb03c60f`. PostgreSQL **18.6**, Alembic `0049_payment_hold_warnings.py` поверх `0048`, профиль `95af6e445ae780e3d6ab0136df91f99d2dd6460cff54bd02cfb843e44c11bd0f`. CI фактического `push/main` — **12/12**, попытка 2. Артефакт `m4-runtime-db` из первой попытки этого запуска содержит `source.json` с тем же SHA и деревом. Проверок **160/160**, пропущено 0. [Коммит продукта](https://github.com/Elefesys/ai-service-manager/commit/d2171b351c9365220ddd5489ea8ba36de315fbba) · [CI](https://github.com/Elefesys/ai-service-manager/actions/runs/47561305719/attempts/2) · [Артефакт PostgreSQL](https://github.com/Elefesys/ai-service-manager/actions/runs/47561305719/artifacts/15950736263)

Использованы штатные приложение, очередь, воркер, восстановление планировщика и API владельца. Транспорт Telegram Business и ЮKassa изолированы. Для пограничных сценариев штатные тесты управляют часами и состоянием тестового маршрута. В первом показе использованы естественные часы БД. Для браузера подняты Uvicorn на 8000 и Vite на 8080, проверен реальный интерфейс Playwright 1.55.1. Каждый независимый набор стартовал с чистой `asm_test` и свежих бизнес-объектов.

**Подготовка.** Из ветки отчёта задайте `export REPORT="$PWD/docs/tasks/M9_3_ACCEPTANCE.md"`. Выполните `git worktree add --detach ../m93-product d2171b351c9365220ddd5489ea8ba36de315fbba` и `cd ../m93-product`. Нужны Python 3.13, зависимости `uv.lock`, пакеты `frontend/package-lock.json`, Chromium для Playwright и тестовый PostgreSQL 18.6 на loopback с UTF-8, локалью `en_US.utf8`, расширениями `vector` и `btree_gist`. В пустой `asm_test` выполните `infra/postgres/bootstrap.sh` от администратора с `POSTGRES_USER`, `POSTGRES_DB=asm_test`, `ASM_RUNTIME_PASSWORD`, `ASM_MIGRATION_PASSWORD`. В окружении задайте `ASM_DATABASE_URL` роли `asm_runtime` и `ASM_MIGRATION_DATABASE_URL` роли `asm_migrator` в формате `postgresql+psycopg://…/asm_test`. Для набора M7 задайте `ASM_STORAGE_ENVIRONMENT=TEST`, `ASM_STORAGE_ENDPOINT=http://127.0.0.1:19099`, `ASM_STORAGE_BUCKET=asm-private-test` и разовые тестовые `ASM_STORAGE_ACCESS_KEY`, `ASM_STORAGE_SECRET_KEY` длиной от 16 символов. Затем из корня проверяемого продукта выполните команды ниже.

```bash
export ASM_ENVIRONMENT=TEST
export PYTHONPATH="$PWD/backend/src:$PWD/tests:$PWD"
python -m alembic upgrade 0049
python -m pytest -v -s -k 'not upgrade' \
  tests/test_m9_{appointment_reminder,appointment_reminder_policy,client_question_followup,owner_decision_wait,payment_hold_warning}_postgres.py
python tests/m9_owner_decision_wait_fixtures.py -v -s -k test_real_browser
python tests/m9_payment_hold_warning_fixtures.py -v -s
case_dir=$(mktemp -d)
awk '/^```python$/{p=1; next} p&&/^```$/{exit} p' "$REPORT" > "$case_dir/test_m93_selection.py"
export M93_BROWSER_SCRIPT="$case_dir/m93_console.cjs"
awk '/^```javascript$/{p=1; next} p&&/^```$/{exit} p' "$REPORT" > "$M93_BROWSER_SCRIPT"
python "$case_dir/test_m93_selection.py" -c pyproject.toml -v -s
```

На `0049` прошли **97/97** проверок поведения M9 — 28 по визиту и политике, 25 по вопросу, 16 по ожиданию мастера, 28 по предупреждению об оплате. Два браузерных набора из репозитория дали **6 + 1** прошедших тестов. Отдельно проверены история `SENT`/`UNKNOWN`, одиночная задача закрытого окна, исходный чат M7 и его календарь на обеих ширинах. Последняя команда проводит оба выбора времени, выводит ID записи и цели, счётчики транспорта, причину, Outbox и число задач. До окончания теста она открывает тот же календарь, историю и Action Center на обеих ширинах. На проверенном SHA оба варианта доходят до проверки результата и показывают `C8-M9.3-01` и `C8-M9.3-02`.

Live Telegram и настоящий тестовый магазин ЮKassa — **NOT RUN**. Настройки реального мастера и исключения HUMAN остаются **OPEN-082/083**. Проверка магазина относится к предпилотной #81, отдельный сбой теста M8 учтён в #88. Решение об итоговом статусе M9 принимает C0. [#81](https://github.com/Elefesys/ai-service-manager/issues/81) · [#88](https://github.com/Elefesys/ai-service-manager/issues/88)

<details>
<summary>Временная фикстура C8 для двух выборов и проверки экранов</summary>

```python
import asyncio
import json
import os
import sys
from contextlib import aclosing
from datetime import datetime, time, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest

# The console validates the UUID version. Use the same synthetic IDs as the repository's browser tests.
if __name__ == '__main__':
    import test_tenancy_postgres as tenancy
    for name in 'A B UA UB PROVIDER BA BB BA2 MEMBER_A MEMBER_B LA LB'.split():
        value = getattr(tenancy, name)
        setattr(tenancy, name, UUID(int=value.int | (4 << 76) | (8 << 60)))
    raise SystemExit(pytest.main([__file__, *sys.argv[1:]]))

from m9_owner_decision_wait_fixtures import process, ready_http
from test_auth_postgres import LOGIN
from test_tenancy_postgres import A, BA
from m7_scheduling_fixtures import ZONE
from m8_payment_checkout_fixtures import chat_choice, run_checkout
from m8_payment_obligation_fixtures import accept_terms, fixed_price
from test_m6_pricing_postgres import sign_in
from test_m7_scheduling_intents_postgres import configure_wide
from test_m8_paid_hold_postgres import job_and_outbox
from test_m8_payment_checkout_postgres import first
from test_m8_payment_reconciliation_postgres import ReconciliationWire, notify, worker_for
from test_m9_appointment_reminder_postgres import (
    TelegramWire, drain, enable_policy, facts, fresh_worker, reminder, service_job,
)
from test_m9_client_question_followup_postgres import TASKS
from test_m9_payment_hold_warning_postgres import (
    approval_pg, assessment_pg, auth, claim_job, db, intake_pg, owner_get, payment_webhook,
    portfolio_runtime_pg, pricing_pg, scalar, scheduling_pg, search_pg, seeded, service_request_pg,
)


async def check_console(auth, **case):
    root = Path.cwd()
    with TemporaryDirectory() as temp:
        wd = Path(temp)
        data = wd / 'case.json'
        data.touch(mode=0o600)
        data.write_text(json.dumps(dict(login=LOGIN, password=auth.password.get_secret_value(),
                                        workspace=A, business=BA, **case), default=str))
        env = os.environ | {'M93_CASE': str(data)}
        api = [sys.executable, '-m', 'uvicorn', 'asm.foundation:create_app', '--factory', '--port', '8000']
        async with process(api, cwd=root, log=wd/'api') as server:
            await ready_http(server, 'http://127.0.0.1:8000/health/ready')
            async with process(['node', 'node_modules/vite/bin/vite.js'], cwd=root/'frontend', log=wd/'web') as web:
                await ready_http(web, 'http://127.0.0.1:8080/')
                async with process(['node', env['M93_BROWSER_SCRIPT']], cwd=root/'frontend', log=wd/'browser', env=env) as browser:
                    code = await asyncio.wait_for(browser.wait(), 90)
                    print((wd/'browser').read_text())
                    assert code == 0


@pytest.mark.parametrize('paid', [False, True], ids=['NONE', '500-RUB'])
async def test_reminder_after_chat_selection(scheduling_pg, auth, payment_webhook, paid):
    h, zone = scheduling_pg, ZoneInfo(ZONE)
    store, telegram = ReconciliationWire(), TelegramWire()
    now = (await scalar(h, 'SELECT clock_timestamp()')).astimezone(zone)
    due = (now + timedelta(minutes=2)).replace(second=0, microsecond=0)
    visit = datetime.combine(now.date() + timedelta(days=1), time(12), zone)
    await enable_policy(h, zone=zone, lead=int((visit-due).total_seconds() // 60), late=30)

    if paid:
        _, work, chat, _, event, _, attempt, worker, adapter = await first(h, auth, store)
        async with aclosing(adapter):
            await run_checkout(h, worker, attempt)
            payment = store.paid()
            assert await notify(payment_webhook[0], payment['id']) == 200
            assert await (await worker_for(h, adapter)).reconciliation.run_once()
            job = await scalar(h, "SELECT id FROM platform.messaging_jobs WHERE kind='APPLY_PAID_HOLD'")
            await worker.execute(await claim_job(h, job))
            (confirmation,) = await job_and_outbox(h)
            await worker.execute(await claim_job(h, confirmation['job_id']))
            assert len(worker.adapter.delivered) == 2
            assert worker.adapter.delivered[-1].chat_id == chat.scope['chat_id']
            confirmation_text = worker.adapter.delivered[-1].text
            appt = await scalar(h, 'SELECT id FROM app.appointments WHERE hold_id=:id', id=attempt['hold_id'])
    else:
        token = await sign_in(auth)
        work = await accept_terms(h, auth, token, 'NONE', fixed_price(400000))
        await configure_wide(h, auth, token, work)
        chat, _, event, chosen = await chat_choice(h, work)
        assert chosen['result']['outcome'] == 'CONFIRMED' and chosen['delivery_status'] == 'SENT'
        confirmation_text = chat.wire.texts[-1]
        appt = UUID(chosen['result']['appointment_id'])

    print(confirmation_text)
    original = await facts(h, appt, paid=paid)
    target = await reminder(h, appt)
    assert target['due_at'] == due
    shop_calls = len(store.requests), len(store.verified_gets)
    async with fresh_worker(telegram, store) as worker:
        await drain(worker)
        counts = [worker.adapter.calls + len(telegram.reminders)]
        while (seconds := (due - (await scalar(h, 'SELECT clock_timestamp()'))).total_seconds()) > 0:
            await asyncio.sleep(min(seconds, 5))
        await service_job(h, worker, target['id'])
        previous_calls = worker.adapter.calls
        counts.append(previous_calls + len(telegram.reminders))
    assert (await chat.repeat_input(event)).code == 'DUPLICATE'
    if paid:
        assert await notify(payment_webhook[0], payment['id']) == 200
    async with fresh_worker(telegram, store) as restarted:
        await restarted.database.recover_expired()
        await drain(restarted)
        counts.append(previous_calls + restarted.adapter.calls + len(telegram.reminders))
    result = await reminder(h, appt)
    tasks = (await owner_get(auth, TASKS))['items']
    print(chat.scope['chat_id'], appt, target['id'], counts, result['skip_reason'], result['outbox_id'], len(tasks))
    assert await facts(h, appt, paid=paid) == original
    assert (len(store.requests), len(store.verified_gets)) == shop_calls
    if os.getenv('M93_BROWSER_SCRIPT'):
        await check_console(auth, conversation=work.selection.conversation_id, session=work.selection.session_id,
                            confirmation=confirmation_text, messages=int(result['message_id'] is not None),
                            tasks=len(tasks), day=visit.date(), appointment=appt)
    failures = []
    if counts != [0, 1, 1] or result['delivery'] != 'SENT':
        failures.append(f'C8-M9.3-01: sends={counts}, delivery={result["delivery"]}')
    if result['skip_reason'] == 'ROUTE_UNAVAILABLE' and not any(t['id'] == str(target['id']) for t in tasks):
        failures.append('C8-M9.3-02: no owner task for the active unavailable goal')
    assert not failures, '\n'.join(failures)
```

```javascript
const fs = require('node:fs');
const {chromium, expect} = require(`${process.cwd()}/node_modules/@playwright/test`);
const fixture = JSON.parse(fs.readFileSync(process.env.M93_CASE, 'utf8'));

(async () => {
  const browser = await chromium.launch();
  try {
    for (const viewport of [{width:1280, height:720}, {width:393, height:727}]) {
      const page = await browser.newPage({viewport});
      await page.goto('http://127.0.0.1:8080/');
      await page.getByLabel('Логин', {exact:true}).fill(fixture.login);
      await page.getByLabel('Пароль', {exact:true}).fill(fixture.password);
      await page.getByRole('button', {name:'Войти', exact:true}).click();
      for (const phase of ['initial', 'reload']) {
        if (phase === 'reload') await page.reload();
        const workspace = page.getByLabel('Workspace', {exact:true});
        await workspace.waitFor();
        if (await workspace.inputValue() !== fixture.workspace) await workspace.selectOption(fixture.workspace);
        await page.getByRole('button', {name:new RegExp(fixture.business)}).click();
        await page.getByTestId(`conversation-${fixture.conversation}`).click();
        const history = page.getByRole('region', {name:'История сообщений'});
        await expect(history.getByText(fixture.confirmation, {exact:true})).toBeVisible();
        await expect(history.getByText(/^Напоминание о визите:/)).toHaveCount(fixture.messages);
        const queue = page.getByRole('region', {name:'Напоминания в Action Center'});
        if (!fixture.tasks) await expect(queue.getByText('Задач по напоминаниям нет.')).toBeVisible();
        await expect(queue.getByRole('listitem')).toHaveCount(fixture.tasks);
        const calendar = page.getByRole('region', {name:'Календарь мастера'});
        await calendar.getByRole('button', {name:'Открыть календарь'}).click();
        await calendar.getByLabel('Дата календаря').fill(fixture.day);
        const entry = calendar.getByTestId(`calendar-entry-${fixture.appointment}`);
        await expect(entry).toHaveAttribute('data-session-id', fixture.session);
        await expect(entry).toHaveAttribute('data-status', 'CONFIRMED');
        console.log(viewport.width, phase, await entry.innerText(), await queue.innerText());
      }
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
```

</details>
