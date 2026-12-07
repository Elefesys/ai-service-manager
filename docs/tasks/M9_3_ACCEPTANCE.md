# M9.3 · Независимая приёмка напоминаний

**7 декабря 2026 года — [C8 принял N1–N8 до слияния #89](#c8-pr89).** [Исходный отчёт от 6 декабря](https://github.com/Elefesys/ai-service-manager/blob/e2405dbd66e9d3701cdc1a1c1e95581b3126c995/docs/tasks/M9_3_ACCEPTANCE.md)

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

---

<a id="c8-pr89"></a>
## 7 декабря 2026 года · независимая приёмка C8 перед слиянием PR #89

**PASS по N1–N8 в synthetic TEST. Оба исходных замечания C8-M9.3-01 и C8-M9.3-02 закрыты на кандидате.** Проверен кандидат `55def7f48fa7dee1848d0c3ca92d596a4cd353bd`, дерево `057502dc051c98154ed088b9c36a9f997a4796d5`, база PR `d2171b351c9365220ddd5489ea8ba36de315fbba`. В чистых базах `asm_test` PostgreSQL 18.6 работало штатное приложение на схеме `0050_scheduling_reminder_routes.py` поверх `0049`. Входящие события, имитаторы Telegram Business и ЮKassa и тестовый профиль модели были синтетическими. Результат относится к этому SHA до слияния. [Кандидат](https://github.com/Elefesys/ai-service-manager/commit/55def7f48fa7dee1848d0c3ca92d596a4cd353bd) · [Критерии N1–N8](M9_HANDOFF.md#m9-n1-n8) · [Решение IMPL-009](../decisions/IMPL-009-m9-pilot-reminders.md#m9-3-r1-decision)

| Критерий | Итог | Что увидели клиент и мастер |
|---|---|---|
| N1 · Визит | **PASS** | Для `NONE` и своевременных 500 ₽ клиент выбрал второй код из доставленного списка. В его же чате одно подтверждение и одно отдельное напоминание на 16:15. Вызовов напоминания до срока, после него и после повтора с новым воркером **0 → 1 → 1** на каждом пути. |
| N2 · Актуальность времени | **PASS** | После отказа в переносе напоминаний на 10:00/12:00 было **1/0**, после принятого переноса до допуска **0/1**, после отмены **0/0**. При принятом переносе после начала первой отправки старая и новая записи сохранили свои исходы **1/1**. Новый воркер добавил 0. |
| N3 · Кто отвечает | **PASS** | В GJ-H молчание дало один переспрос о дате. «Завтра» в принятом Inbox после захвата задания и до разрешения отправки дало ноль переспросов и четыре окна нужной работы. Ответ до срока, отзыв, изменение источника, HUMAN и Resume подавили старый переспрос. |
| N4 · Ожидание мастера | **PASS** | На одной карточке видны предмет, ответственный и срок. У цветка внутренних отметок **0 → 1 → 1**, у соседней птицы **0**. После решения, отзыва или истечения новых отметок 0. Клиентских сообщений от таймера 0. |
| N5 · Деньги и Hold | **PASS** | На активную неоплаченную ссылку пришло одно предупреждение с исходным сроком. 200 ₽ вручную и своевременные 500 ₽ до допуска дали по **0** предупреждений. Поздние 500 ₽ зачислились А после того, как Б занял те же 16:00 по `NONE`. Время, ID записи и занятости Б совпали до и после. |
| N6 · Маршрут и политика | **PASS** | С открытым окном отправка прошла. Закрытое окно, отзыв `can_reply` и прежний `CONTROLLED` дали по одной задаче по актуальному визиту, с его причиной и диалогом. Воркер и Console отправили 0. Проверены две политики бизнеса, локальная полночь, повтор часа, лимит и конец полезного срока. |
| N7 · Надёжность и изоляция | **PASS** | После сбоя до разрешения восстановилась одна отправка. После принятия вызова имитатором и потери ответа состояние `UNKNOWN` пережило повтор события, конкуренцию и перезапуск, вызов остался один. В другом чате исходящего сообщения нет, запрос другого Workspace получил 403. Восстановление исходного подтверждения проверено также при нескольких обновлениях прав и длительном простое. |
| N8 · Результат для людей | **PASS** | Реальный Chromium на **1280×720** и **393×727** показал в истории выбор и два разных исходящих сообщения, в календаре действующее время и работу, в Action Center причину и переход в нужный диалог. После перезагрузки сохранились статус отправки или `UNKNOWN` и принадлежность сообщения. Пройдены GJ-H и M7→M8→M9. |

### Два выбора из сообщения клиента

В двух свежих согласованных работах C8 отправил «На завтра после обеда» через `TelegramIngress.ingest_update`. Из тела `sendMessage` взят **второй** из четырёх кодов. Исходящее подтверждение сверено с отдельной строкой Outbox. Для этого показа тестовая политика назначала срок на целую минуту через 1–2 минуты после подготовки. Срок наступил на обычных часах PostgreSQL, без изменения времени БД, истории входящего или `available_at`. Два воркера прочитали очередь. После повтора исходного Telegram update и повторного webhook у оплаченной работы новый воркер восстановил очередь. В обоих диалогах все отправки имели исходные `chat_id` и `business_connection_id = opaque-business-connection:+é`.

| Наблюдение | Без предоплаты (`NONE`) | Своевременные 500 ₽ |
|---|---|---|
| Фактический выбор, адресат | `Выбираю S-HKNFBB`, чат `10000` | `Выбираю S-ENX9VR`, чат `10005` |
| Подключение | `01a24e64-0764-71e2-9904-cce6748abc94` | `01a24e65-e3ca-7860-bbb2-b5fc2ef7763a` |
| Conversation | `01a24e64-13a0-765c-b16e-cff1a59cfe0c` | `01a24e65-ef20-77ce-bb68-b19f14328e6c` |
| Session | `01a24e64-2375-7ef6-9f95-360d0b7f0e66` | `01a24e65-fea0-736b-8b18-2d6dca047984` |
| Appointment | `01a24e64-3787-74bf-9734-cd1f1153cf3b` | `01a24e66-147a-7e80-858b-1fbf70744b4f` |
| Allocation | `01a24e64-3785-70ef-a320-e5a82de7b74c` | `01a24e66-125b-7915-918a-7daeda920008` |
| Hold и сохранённый срок | `01a24e64-3785-7967-a1a1-153f4b5d1bec`, 07.12 03:00:20.386854 UTC | `01a24e66-125c-7669-8da1-7d384a887511`, 07.12 03:02:21.943675 UTC |
| Outbox доставленного списка | `01a24e64-2db1-7112-9582-2f9ed8e0483d` | `01a24e66-08ac-7f87-a64c-0ce8ddbc0bb2` |
| Outbox подтверждения | `01a24e64-37e4-75a9-899a-c76b0028bb56` | `01a24e66-148c-7f4c-a08c-160d747fd483` |
| Цель M9 | `01a24e64-3787-7ef0-ae78-7d34c3be73dd` | `01a24e66-147b-799b-8a25-87184da4f8b2` |
| Outbox напоминания | `01a24e65-bd26-713d-8001-1c28b7a75e4b` | `01a24e67-920d-7761-ae15-4994834f2078` |
| Наступление срока M9 | 07.12 02:47 UTC | 07.12 02:49 UTC |
| Подтверждение в чате | `«flower» · Synthetic tattoo consultation. Визит подтверждён. 08.12.2026 16:15 +0300 — 08.12.2026 17:20 +0300 (Europe/Moscow).` | «Запись подтверждена на 08.12.2026 16:15 (Europe/Moscow).» |
| Отдельное напоминание | «Напоминание о визите: 08.12.2026 16:15 (Europe/Moscow).» | «Напоминание о визите: 08.12.2026 16:15 (Europe/Moscow).» |
| Магазин до и после M9, GET магазина / GET платежа / POST | `0/0/0 → 0/0/0`, движений 0 | `2/1/1 → 2/1/1`, одно зачисление 50 000 коп. |

Владелец на обеих ширинах до и после reload увидел `Запись подтверждена`, `Визит 16:15–17:20 · UTC+03:00`, `Занятость 16:00–17:25 · UTC+03:00`. Выбор помечен «Входящее», оба ответа «Исходящее» и «Канал принял». Сверка всех строк Hold, Allocation, Appointment, обязательств, онлайн- и ручных движений, возвратов и обязательств по чекам до и после M9 дала полное совпадение. В отдельном репозиторном прогоне первый код на 16:00 прошёл оба пути и потерю ответа транспорта.

### Перенос, GJ-H и карточка решения

В репозиторном сценарии принятого переноса до разрешения отправки старый Appointment `01a24e63-c955-7775-b23f-6f5ce8c80c5f` остался в истории. Новый `01a24e63-d2bf-7bf0-8bd7-f397df9d543e` указал его в `previous_appointment_id`. Старая цель `01a24e63-c956-7552-8cd7-32919a0e6750` дала `CANCELLED`, новая `01a24e63-d2c0-713b-8272-83b1a485f321` дала одну отправку на 12:00. При отказе прежний визит получил напоминание на 10:00. При переносе после начала вызова первоначальный `SENT` сохранился.

В собственной проверке Telegram получил «Когда можно на розу завтра или послезавтра после обеда?». Ответ был «На какую дату посмотреть варианты?». При молчании пришло «Подскажите, на какую дату посмотреть варианты?», затем на «Завтра» вернулся один список на **08.12.2026, 16:00, 16:15, 16:30, 16:45 Europe/Moscow**. Outbox вопроса `01a24e66-88c0-7144-82cc-d511470dfd88`, переспроса `01a24e66-8963-7ddc-b631-68d5e000cfe3`. В другом чате «Завтра» уже лежало в Inbox при захваченном таймере. Цель `01a24e66-b748-73cd-a4b5-59d10a838059` получила `REPLIED`, Outbox переспроса отсутствовал, Outbox списка `01a24e66-c1b5-799a-aa0e-5464a4340fb2`. Счётчики вопрос / переспрос / список после повтора и рестарта **1/1/1** и **1/0/1**. Репозиторный диалог с двумя согласованными работами «роза» и «ласточка» дополнительно проверил ответ через локальную полночь, до срока и при захваченном задании. Изменение вопроса или его источника, отзыв, HUMAN и Resume оставили 0 старых отправок.

В Chromium мастер открыл карточку `01a24e63-4f71-72f3-9f0e-47367a6d3992` с причиной «Нужно определить цену и длительность», ответственным `00000000-0000-4000-8000-0000000003eb` и сроком **08.12.2026 02:44:20.977005 UTC**. После обновления сохранились источник, одна внутренняя отметка и решение **3 950,01 ₽ / 75 минут**. У соседней работы оставалось собственное ожидание. Утверждение/отзыв во время захвата, истечение, утрата прав и смена ревизии проверены отдельно. При более раннем истечении связанной эскалации M3 сохранились нужная история и срок M6. От таймера владельца клиентских сообщений и Outbox 0.

### Предоплата, две ссылки и поздний платёж

Неоплаченный Hold получил текст «Сеанс удержан на 08.12.2026 в 16:00 (Asia/Novosibirsk). Если ещё не внесли предоплату 500 ₽, внесите её до 07.12.2026 09:57:49 (Asia/Novosibirsk) по ссылке для этого сеанса. Если ссылка недоступна, уточните её у мастера.» До допуска, после и после перезапуска отправок было **0 → 1 → 1**. В одном диалоге имитатор принял две ссылки с ID `99001` и `99002`. Предупреждение по первому сеансу ссылалось на `reply_parameters.message_id=99001`. При замене ссылки по одному Hold сохранились цель и исходный срок, отправка подождала `SENT` замены. `PENDING`, `FAILED` или `UNKNOWN` у исходной ссылки не открыли отправку. При потере ответа уже на предупреждение остались `UNKNOWN` и один вызов. Частичные 200 ₽ и своевременные 500 ₽ между взятием задания и разрешением дали 0 предупреждений. `CHECKING`, `REVIEW`, корректировка/возврат, истечение и освобождение Hold также дали 0.

**Отдельная проверка А и Б.** Мастер задал удержание на две минуты через действующий API расписания. А и Б выбрали собственный код в отдельных Telegram-чатах. Срок А прошёл на обычных часах PostgreSQL. До включения позднего платежа Б уже получил подтверждение на освободившиеся **08.12.2026 16:00–17:05 Europe/Moscow**. Воркер после срока не разослал предупреждение, исход `INACTIVE`. Затем пришли webhook и авторитетная сверка ЮKassa. Повтор webhook, дубликаты Telegram и новый воркер сохранили результат.

| Что сверено | Клиент А | Клиент Б |
|---|---|---|
| Код из отправленного сообщения, чат | `S-F39LP7`, `10000` | `S-LZCJRF`, `10003` |
| Клиент | `01a24e68-51ef-7a43-8793-5ff1e0b06f47` | `01a24e68-618d-788d-a565-89d0558351e8` |
| Деньги | Одно проведённое движение `01a24e6a-6c8e-7c9a-b9f8-c418bf7a704b`, **50 000 коп. RUB**. Через попытку checkout связано с сеансом А `01a24e68-60d8-7a88-9f04-7bc8d423b26b` и его Hold. | `NONE`, обязательств и попыток checkout **0**. |
| Время и результат | Hold `01a24e68-822e-7dca-bcbc-0267ea969c2b`, исходный и конечный срок **07.12.2026 02:52:01.642549 UTC**. `EXPIRED`, записей 0, разбор `01a24e6a-6c9f-72a3-ba6a-4d7d514ff7fb` с `HOLD_EXPIRED`. | До платежа, после него и после рестарта совпали Appointment `01a24e6a-6a82-7a6c-8d09-09dabefdc402`, Allocation `01a24e6a-6a80-7e4c-8e6d-8fe42213a1f9` и время 16:00–17:05. |

Цель предупреждения А `01a24e68-83e5-77c3-8ab6-db2b7cc20372` не создала Outbox. GET магазина / GET платежа / POST у M8 до поздней оплаты были `1/0/1`, после сверки `2/1/1`. От обработки таймера и рестарта добавилось `0/0/0`. В независимом от этой пробы репозиторном сценарии время Б также сохранилось на 16:00 в своей зоне `Asia/Novosibirsk`.

### Закрытый маршрут, полномочия и перезапуск

На границе **86 399 с** после сообщения клиента разрешённый маршрут дал один `sendMessage`. В **86 400 с**, в 25 часов и при отозванном `can_reply` попытка отправить была запрещена. Там, где требовалось обновить права, имитатор получил `getBusinessConnection`, а воркер и ручная команда Console дали по **0 `sendMessage`**. Следующие задачи мастер открыл одним нажатием из Action Center на двух ширинах до и после обновления.

| Условие | ID задачи / ID Appointment в этом браузерном прогоне | Причина на экране |
|---|---|---|
| Закрытое окно | `01a24e61-fc74-787c-84a5-7e460d89465a` / `01a24e61-fc73-7bab-bb45-5024c3b3149f` | «Окно ответа в Telegram закрыто. Дождитесь нового сообщения клиента.» |
| Отозвано `can_reply` | `01a24e62-5d6c-7537-8512-54eb23cb4e59` / `01a24e62-5d6b-7afe-be72-c1c3f4dbe0a8` | «У бизнес-подключения Telegram нет права ответа. Проверьте разрешение на ответы в настройках подключения.» |
| Актуальный `CONTROLLED` из `0049` | `01a24e62-b967-703f-a9c8-5e5e8d52d2dd` / `01a24e62-b966-70cc-901c-7a88f6fc459e` | «Для этого диалога нет доступного маршрута отправки в Telegram.» |

При обновлении заполненной `0049` до `0050` отдельный API-прогон сохранил цель `01a24e63-04a0-78da-ba5c-61e5666d13e9`, визит `01a24e63-049f-7f09-9679-011da9d265d8` и диалог `01a24e62-dfd4-7cd0-a406-2d67c3a8e2cd`. До обновления задач **0**, после — **1**, затем по истечении полезного срока или отмене — **0**. Чтение, повтор события и перезапуск дали 0 отправок. Подмена клиента того же бизнеса дала `RECIPIENT_MISMATCH`, 0 проверок прав и 0 отправок. Для другого бизнеса владельца список пуст, для владельца чужого Workspace запрос закрыт с 403. Старый профиль `conversation_v8` и некалендарная команда прошли свои проверки допуска.

В `Pacific/Honolulu` при тишине **22:00–02:40** отправок до 02:40 было 0, в 02:40 пришло одно ещё полезное напоминание. Если срок уже истёк, отправок 0. На повторном часе **02:30 +02:00 / 02:30 +01:00** был один вызов. При конкурентных целях одного адресата результаты `FREQUENCY_LIMIT` и `SENT`, за точной границей интервала допустимы обе отправки в соответствующие моменты. Два бизнеса `Europe/Moscow` и `Pacific/Honolulu` получили по одному разрешённому вызову, во время тишины второго бизнеса — 0. Поздний запуск вернул `EXPIRED`.

После потери ответа имитатора на отдельное напоминание C8 наблюдал **0 → 1 → 1** с двумя воркерами и дублем события, без `provider_message_id`. В истории А в чате `10000` сохранился Outbox `01a24e68-9382-78bb-94f1-3fb724789488` / Message `01a24e68-9382-7900-8f7d-9ce335cf8f89` с текстом «Результат неизвестен — повтора нет · UNKNOWN_EXTERNAL_RESULT». На обеих ширинах после reload переход в чат Б `10003` показал его собственное подтверждение и 0 сообщений по обоим проверенным ID А. В репозиторном случае падение до выдачи разрешения восстановило одну отправку.

Репозиторные сценарии R3 проверили 16 минут простоя при `NONE` и при оплате, **пять** изменений прав, истёкшую аренду, отмену, перенос, HUMAN, отзыв прав и закрытое окно. Предмет и полномочия проверены повторно перед отправкой. В самостоятельной комбинации C8 провёл **шесть** изменений прав на одном подключении через запросы Б и сдвинул часы очереди на **17 минут**. В каждом раунде имитатор видел три чтения прав. До восстановления А имел прежние Message/Outbox/Job без внешней попытки. Затем два конкурирующих воркера дали А и Б по одному подтверждению, у А напоминания **0 → 1 → 1**, у Б в этот срок **0**. Подтверждение А `01a24e69-066a-77da-b0c6-2d41623ccb25`, Job `01a24e69-066a-7e84-8475-f7e1d9db57f0` и цель `01a24e69-062c-7035-83ef-c632a6dbb7b1` сохранились. 16 и 17 минут здесь заданы временем очереди. При потерянном ответе на уже начатое подтверждение `NONE` и оплаченного визита итогом стал `UNKNOWN / UNKNOWN_EXTERNAL_RESULT`, по одному вызову на чат. На `429` по истечении бюджета сохранился `FAILED / RETRY_EXHAUSTED`, номер попытки остался прежним. Просроченный неотправленный список окон также остался `FAILED / RETRY_EXHAUSTED`.

После настоящего Telegram-вопроса о розе C8 отдельно воспроизвёл недоступный маршрут. При синтетически состаренной последней входящей реплике (25 часов) и естественном истечении минутного срока первичный вопрос уже имел Outbox `01a24e6b-2f12-79b1-8e13-d1362c19e78d`. Мастер получил одну задачу `DATE_QUESTION / REPLY_WINDOW_EXPIRED` с ID `01a24e6b-2f43-7b2c-b7ed-91e39eb25779`. На обеих ширинах до и после reload ссылка открыла диалог `01a24e6b-1595-7c01-a68b-b2153f66aeec` и исходный вопрос. От воркера и ручной команды Console было по 0 отправок, после дубликата и рестарта задача осталась одна.

### Что подтверждено и как повторить

Репозиторные PostgreSQL-наборы дали **153/153** (32 визит и политика, 28 вопрос клиенту, 23 ожидание мастера, 29 предоплата, 41 проверки маршрута R1/R2/R3). Три репозиторных запуска Chromium дали **3 + 6 + 1 прошедших тестов Python**. Самостоятельные пробы C8 дали **8/8** (два выбора второго кода, два GJ-H, закрытый GJ-H с кабинетом, поздняя оплата А/Б, UNKNOWN с историей двух клиентов, шесть изменений прав вместе с 17 минутами простоя). Отдельные размеры экрана и повтор после reload в эти числа не добавлены. В готовых сценариях был выбран первый доставленный код и проверены пограничные условия. Собственные сценарии заново задали ожидаемые адресаты, сообщения, время или итоговые счётчики и использовали прикладные точки входа того же продукта. Наборы запускались на независимых локальных `asm_test`, для каждого сценария создавались свежие бизнес-объекты. Мигратор, воркер с ролью `asm_runtime`, ASGI API, Vite и Chromium исполняли код точного кандидата. Для воспроизведения гонок репозиторные сценарии управляют тестовыми часами, состоянием канала и точкой остановки обработки. Календарные и денежные команды исполнялись в PostgreSQL. У самостоятельных путей с выбором кода, двумя платежными режимами и поздней оплатой Hold/Appointment и деньги создал продукт.

При отладке своих проб C8 исправил четыре ожидания. Для списка окон проверены четыре строки доставленного текста вместо придуманного внутреннего значения `OFFERED` (приложение возвращает `LIST`). У статуса UNKNOWN интерфейс выводит и пояснение, и `UNKNOWN_EXTERNAL_RESULT`. Подготовка второго соглашения через тестовую фикстуру `claim_exact` отодвигала чужую цель в очереди на час, поэтому обе работы подготовлены до Hold А и исходное `available_at` сверено с `due_at`. При шестом обновлении прав внутренний счётчик очереди остался 5. Независимый критерий проверял все шесть реально состоявшихся изменений, отсутствие внешней попытки до разрешения и единственное исходное подтверждение после восстановления. Отдельно один запуск закончился до тестов из-за неверного имени временного файла. В первой браузерной пробе GJ-H сервис запускался при подменённой SQL-функции тестовых часов и завершился до `/health/ready`; полностью пройденный вариант использовал обычные часы и минутную политику. Эти диагностические запуски не включены в приведённые числа. Готовые продуктовые наборы на кандидате прошли с первого локального запуска. Браузерные адаптеры pytest выдали предупреждения об уже импортированных плагинах. [Предыдущий отчёт от 6 декабря](https://github.com/Elefesys/ai-service-manager/blob/e2405dbd66e9d3701cdc1a1c1e95581b3126c995/docs/tasks/M9_3_ACCEPTANCE.md)

Для M10 на кандидате проверены дневной календарь, история нужного диалога, карточка решения по работе и причина недоступности маршрута с переходом из Action Center. Сохранены исходы `SENT`, `UNKNOWN` и причина запрета. Политика конкретного мастера и исключения HUMAN остаются OPEN-082/083. Live Telegram и настоящий тестовый магазин ЮKassa — **NOT RUN**. #81 относится к предпилотной проверке магазина, #88 — к отдельному сценарию M8. Подтверждение C0 по фактическому `main` и его CI относится к этапу после слияния. [CI кандидата, 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/47688828848) · [Артефакт PostgreSQL этого запуска](https://github.com/Elefesys/ai-service-manager/actions/runs/47688828848/artifacts/16003494878) · [#81](https://github.com/Elefesys/ai-service-manager/issues/81) · [#88](https://github.com/Elefesys/ai-service-manager/issues/88)

<details>
<summary>Воспроизведение на точном продукте и исходный текст самостоятельных проб C8</summary>

Создайте пустой каталог под проверку и сохраните туда путь к этой версии отчёта в `REPORT`. Команды рассчитаны на Linux с Python 3.13, Node.js, `uv`, PostgreSQL 18.6, локалью `en_US.utf8`, расширениями `vector` 0.8.6 и `btree_gist` 1.8. `initdb` запускайте от обычного пользователя. Для Chromium нужен его пакет системных библиотек. Ниже переносимый вариант локального запуска. В проверке C8 использованы Python 3.13.5, Node.js 24.22.3 и Playwright 1.55.1 из lock-файлов. Браузерные наборы используют 8000 и 8080 по очереди.

```bash
# REPORT — абсолютный путь к опубликованному docs/tasks/M9_3_ACCEPTANCE.md.
git clone --no-checkout https://github.com/Elefesys/ai-service-manager.git candidate
git -C candidate fetch origin refs/pull/89/head
git -C candidate checkout --detach 55def7f48fa7dee1848d0c3ca92d596a4cd353bd
test "$(git -C candidate rev-parse HEAD^{tree})" = 057502dc051c98154ed088b9c36a9f997a4796d5
(cd candidate && uv sync --frozen --group dev)
export PLAYWRIGHT_BROWSERS_PATH="$PWD/browsers"
(cd candidate/frontend && npm ci && npx playwright install chromium)
export PATH="$(pg_config --bindir):$PATH"
mkdir -p probes
python3 - "$REPORT" <<'PY'
import re, sys
from pathlib import Path
content = Path(sys.argv[1]).read_text()
blocks = re.findall(r'^<!-- c8-file ([a-z0-9_.-]+) -->\n```(?:python|javascript|bash)\n(.*?)^```$', content, re.M | re.S)
assert len(blocks) == 8
for name, source in blocks:
    path = Path(name) if name == 'run-c8.sh' else Path('probes') / name
    path.write_text(source)
PY
```

Каждая строка ниже создаёт новую БД на своём порту. Сначала идут пять семейств PostgreSQL, далее три браузерных набора репозитория и шесть файлов сценариев C8. Порт 57009 проверяет обе предоплаты, 57012 проверяет оба ответа GJ-H. Номера портов можно заменить на свободные локальные. Для сравнения динамических ID используются значения из вывода одного прогона.

```bash
bash run-c8.sh 57000 -m pytest -v -s tests/test_m9_appointment_reminder_postgres.py tests/test_m9_appointment_reminder_policy_postgres.py
bash run-c8.sh 57001 -m pytest -v -s tests/test_m9_client_question_followup_postgres.py
bash run-c8.sh 57002 -m pytest -v -s tests/test_m9_owner_decision_wait_postgres.py
bash run-c8.sh 57003 -m pytest -v -s tests/test_m9_payment_hold_warning_postgres.py
bash run-c8.sh 57004 -m pytest -v -s tests/test_m9_3_reminder_route_postgres.py tests/test_m9_3_reminder_route_r2_postgres.py tests/test_m9_3_reminder_route_r3_postgres.py
ASM_BROWSER_RUN_M9_REMINDER_ROUTE=1 bash run-c8.sh 57005 tests/test_m9_3_reminder_route_browser.py -v -s
bash run-c8.sh 57006 tests/m9_owner_decision_wait_fixtures.py -v -s -k test_real_browser
bash run-c8.sh 57007 tests/m9_payment_hold_warning_fixtures.py -v -s
bash run-c8.sh 57009 ../probes/test_c8_liveclock.py -c pyproject.toml -v -s
bash run-c8.sh 57012 -m pytest -c pyproject.toml -v -s ../probes/test_c8_gjh.py
bash run-c8.sh 57015 ../probes/test_c8_unknown.py -c pyproject.toml -v -s
bash run-c8.sh 57016 -m pytest -c pyproject.toml -v -s ../probes/test_c8_late.py
bash run-c8.sh 57017 -m pytest -c pyproject.toml -v -s ../probes/test_c8_many_rights.py
bash run-c8.sh 57019 ../probes/test_c8_gjh_screen.py -c pyproject.toml -v -s
```

`run-c8.sh`

<!-- c8-file run-c8.sh -->
```bash
#!/usr/bin/env bash
set -euo pipefail
proof_root=$(cd -- "$(dirname -- "$0")" && pwd)
proof_port=$1
shift
export PGHOST=127.0.0.1 PGPORT="$proof_port" PGUSER=asm_admin
export ASM_ENVIRONMENT=TEST ASM_STORAGE_ENVIRONMENT=TEST
export ASM_MIGRATION_DATABASE_URL="postgresql+psycopg://asm_migrator@127.0.0.1:$PGPORT/asm_test"
export ASM_DATABASE_URL="postgresql+psycopg://asm_runtime@127.0.0.1:$PGPORT/asm_test"
export ASM_STORAGE_ENDPOINT=http://127.0.0.1:19099 ASM_STORAGE_BUCKET=asm-private-test
export ASM_STORAGE_ACCESS_KEY="$(openssl rand -hex 16)" ASM_STORAGE_SECRET_KEY="$(openssl rand -hex 20)"
export PYTHONPATH="$proof_root/candidate/backend/src:$proof_root/candidate/tests:$proof_root/candidate:$proof_root/probes"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$proof_root/browsers}"
export ASM_BROWSER_REPORT_DIR="$proof_root/evidence-$PGPORT"
export NO_PROXY=127.0.0.1,localhost,::1 no_proxy=127.0.0.1,localhost,::1
proof_python=${C8_PYTHON:-$proof_root/candidate/.venv/bin/python}
proof_data=$(mktemp -d "$proof_root/pg-$PGPORT-XXXXXX")
mkdir -p "$ASM_BROWSER_REPORT_DIR"
cd "$proof_root/candidate"
initdb -L "${C8_PG_SHARE:-$(pg_config --sharedir)}" -U asm_admin -A trust --encoding=UTF8 --locale=en_US.utf8 -D "$proof_data" >/dev/null
pg_ctl -D "$proof_data" -o "-h 127.0.0.1 -p $PGPORT -c unix_socket_directories='' -c fsync=off -c synchronous_commit=off -c shared_buffers=48MB" -l "$proof_data/server.log" -w start
trap 'pg_ctl -D "$proof_data" -m fast -w stop >/dev/null' EXIT
createdb asm_test
POSTGRES_USER=asm_admin POSTGRES_DB=asm_test ASM_RUNTIME_PASSWORD="$(openssl rand -hex 18)" ASM_MIGRATION_PASSWORD="$(openssl rand -hex 18)" sh infra/postgres/bootstrap.sh >/dev/null
"$proof_python" -m alembic upgrade 0050
psql -d asm_test -Atc "SELECT version_num, current_setting('server_version') FROM platform.alembic_version"
"$proof_python" "$@"
```

`test_c8_liveclock.py`

<!-- c8-file test_c8_liveclock.py -->
```python
import asyncio
import fcntl
import json
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

import pytest

if __name__ == '__main__':
    import test_tenancy_postgres as tenancy
    for name in 'A B UA UB PROVIDER BA BB BA2 MEMBER_A MEMBER_B LA LB'.split():
        value = getattr(tenancy, name)
        setattr(tenancy, name, UUID(int=value.int | (4 << 76) | (8 << 60)))
    raise SystemExit(pytest.main([__file__, *sys.argv[1:]]))

from test_m9_3_reminder_route_postgres import (approval_pg, assessment_pg, auth, db, intake_pg,
    payment_webhook, portfolio_runtime_pg, pricing_pg, scheduling_pg, search_pg, seeded, service_request_pg)
from m9_3_reminder_route_fixtures import new_chat, shop
from m8_payment_checkout_fixtures import run_checkout
from m9_owner_decision_wait_fixtures import process,ready_http
from test_auth_postgres import LOGIN
from test_tenancy_postgres import A, BA
from test_m3_1_native_context_postgres import claim_job, scalar
from test_m8_paid_hold_postgres import job_and_outbox
from test_m8_payment_checkout_postgres import attempts
from test_m8_payment_reconciliation_postgres import movements, notify, worker_for, card
from test_m9_appointment_reminder_postgres import ZONE, drain, enable_policy, facts, fresh_worker, reminder
from test_m9_payment_hold_warning_postgres import domain
from test_m7_scheduling_reschedule_postgres import owner_booking
from test_m9_3_reminder_route_r2_postgres import outbox

PROOF = Path(__file__).resolve().parents[1]

def record(label, data):
    print(label, json.dumps(data, ensure_ascii=False, default=str), flush=True)

async def screen(auth, evidence):
    root = Path.cwd()
    with (PROOF/'browser.lock').open('a') as lock, TemporaryDirectory() as temp:
        await asyncio.to_thread(fcntl.flock, lock, fcntl.LOCK_EX)
        wd=Path(temp)
        data=wd/'case.json'
        data.touch(mode=0o600)
        data.write_text(json.dumps({**evidence,'login':LOGIN,'password':auth.password.get_secret_value()}, default=str))
        env=os.environ | {'C8_CASE':str(data)}
        async with process([sys.executable,'-m','uvicorn','asm.foundation:create_app','--factory','--port','8000'],cwd=root,log=wd/'api') as api:
            await ready_http(api,'http://127.0.0.1:8000/health/ready')
            async with process(['node','node_modules/vite/bin/vite.js'],cwd=root/'frontend',log=wd/'vite') as vite:
                await ready_http(vite,'http://127.0.0.1:8080/')
                async with process(['node',str(PROOF/'probes/open_console.cjs')],cwd=root/'frontend',log=wd/'screen',env=env) as browser:
                    rc=await asyncio.wait_for(browser.wait(),110)
                    print((wd/'screen').read_text(), flush=True)
                    assert rc==0

@pytest.mark.parametrize('paid',[False,True],ids=['none-second','paid-second'])
async def test_second_code_open_route(scheduling_pg, auth, payment_webhook, paid):
    h=scheduling_pg
    async with new_chat(h,auth,paid=paid,policy=False) as case:
        chat,wire=case.chat,case.wire
        _,_,listing=await chat.say('На завтра после обеда')
        outbound=wire.sent[-1]
        options=re.findall(r'^(S-[A-Z0-9]{6}) · (\d{2}\.\d{2}\.\d{4} \d{2}:\d{2}) ([+-]\d{4})',outbound['text'],re.M)
        assert len(options)==4
        code,shown,offset=options[1]
        when=datetime.strptime(shown+' '+offset,'%d.%m.%Y %H:%M %z')
        assert when.astimezone(ZONE).strftime('%H:%M')=='16:15'
        now=await scalar(h,'SELECT clock_timestamp()')
        due=(now+timedelta(minutes=2)).replace(second=0,microsecond=0)
        await enable_policy(h,lead=int((when-due).total_seconds() // 60),late=30)
        choice=f'Выбираю {code}'
        inbound,_,chosen=await chat.say(choice)
        result=chosen['result']
        if paid:
            assert result['outcome']=='HELD' and chosen['outbox_id'] is None
            (attempt,)=await attempts(h)
            assert attempt['amount_minor']==50_000 and str(attempt['hold_id'])==result['hold_id']
            await run_checkout(h,case.worker,attempt)
            external=case.provider.paid()['id']
            assert await notify(payment_webhook[0],external)==200
            recon=await worker_for(h,case.adapter)
            assert await recon.reconciliation.run_once()
            job=await scalar(h,"SELECT id FROM platform.messaging_jobs WHERE kind='APPLY_PAID_HOLD'")
            await case.worker.execute(await claim_job(h,job))
            (pending,)=await job_and_outbox(h)
            await case.worker.execute(await claim_job(h,pending['job_id']))
            conf=pending['outbox_id']
        else:
            assert result['outcome']=='CONFIRMED'
            conf=chosen['outbox_id']
        booking=(await owner_booking(auth,case.work))['booking']
        assert booking['outcome']=='CONFIRMED' and datetime.fromisoformat(booking['visit_start'])==when
        appt=UUID(booking['appointment_id'])
        confirmation=wire.sent[-1]['text']
        crow=await outbox(h,conf)
        assert crow['status']=='SENT' and crow['text']==confirmation and '16:15' in confirmation
        goal=dict(await reminder(h,appt))
        assert goal['due_at']==due and goal['message_id'] is None
        original=await facts(h,appt,paid=paid)
        initial_domain=await domain(h)
        initial_money=await movements(h)
        payment=await card(auth,case.work,result['hold_id'])
        if paid:
            assert [r['amount_minor'] for r in initial_money]==[50000]
            assert payment['obligation']['received_minor']==50000
            assert original['hold_expires_at']==datetime.fromisoformat(result['expires_at'])
        else:
            assert initial_money==[] and payment['obligation'] is None
        merchant=shop(case.provider)
        if not paid: assert sum(merchant.values())==0
        expected=f'Напоминание о визите: {shown} (Europe/Moscow).'
        def count(): return sum(b.get('text')==expected for b in wire.sent)
        async with fresh_worker(wire,case.provider) as w1, fresh_worker(wire,case.provider) as w2:
            await asyncio.gather(drain(w1),drain(w2))
            assert await scalar(h,'SELECT clock_timestamp()')<due
            counts=[count()]
            while (remaining:=(due-(await scalar(h,'SELECT clock_timestamp()'))).total_seconds())>0:
                await asyncio.sleep(min(remaining,4))
            await asyncio.gather(drain(w1),drain(w2))
            counts.append(count())
        assert (await chat.repeat_input(inbound)).code=='DUPLICATE'
        if paid:
            assert await notify(payment_webhook[0],external)==200
            assert not await recon.reconciliation.run_once()
        async with fresh_worker(wire,case.provider) as restart:
            await restart.database.recover_expired()
            await drain(restart)
        counts.append(count())
        final=dict(await reminder(h,appt))
        assert counts==[0,1,1] and final['delivery']=='SENT' and final['text']==expected
        assert final['id']==goal['id'] and conf!=final['outbox_id'] and crow['message_id']!=final['message_id']
        assert all((m['chat_id'],m['business_connection_id'])==(outbound['chat_id'],outbound['business_connection_id']) for m in wire.sent)
        assert sum(b['text']==confirmation for b in wire.sent)==1
        assert await domain(h)==initial_domain and await facts(h,appt,paid=paid)==original and await movements(h)==initial_money
        assert (await owner_booking(auth,case.work))['booking']==booking and shop(case.provider)==merchant
        connection=await scalar(h,'SELECT connection_id FROM app.conversations WHERE id=:id',id=chat.conversation)
        observed={'mode':'500 RUB' if paid else 'NONE','connection':connection,'conversation':chat.conversation,'chat':outbound['chat_id'],'external_connection':outbound['business_connection_id'],'session':case.work.selection.session_id,'choice':choice,'selected_option':shown,'request':case.work.selection.request_id,'list_outbox':listing['outbox_id'],'confirm_outbox':conf,'confirm_message':crow['message_id'],'confirmation':confirmation,'goal':goal['id'],'reminder_outbox':final['outbox_id'],'reminder_message':final['message_id'],'reminder':expected,'counts':counts,'merchant_before_after':merchant,'money_minor':[r['amount_minor'] for r in initial_money],'before_after':original,'due':due,'confirmed':1,'same_domain_tables':list(initial_domain)}
        record('C8_OPEN',observed)
        await screen(auth,{'workspace':A,'business':BA,'conversation':chat.conversation,'session':case.work.selection.session_id,'source':chosen['source_message_id'],'choice':choice,'appointment':appt,'day':when.date(),'confirm':crow['message_id'],'confirmation':confirmation,'message':final['message_id'],'reminder':expected})
```

`open_console.cjs`

<!-- c8-file open_console.cjs -->
```javascript
const fs = require('node:fs');
const { chromium, expect } = require(`${process.cwd()}/node_modules/@playwright/test`);
const c = JSON.parse(fs.readFileSync(process.env.C8_CASE, 'utf8'));
(async () => {
  const browser = await chromium.launch();
  try {
    for (const viewport of [{width:1280,height:720},{width:393,height:727}]) {
      const page = await browser.newPage({viewport});
      await page.goto('http://127.0.0.1:8080/');
      await page.getByLabel('Логин', {exact:true}).fill(c.login);
      await page.getByLabel('Пароль', {exact:true}).fill(c.password);
      await page.getByRole('button',{name:'Войти',exact:true}).click();
      for (const phase of ['initial','reload']) {
        if (phase === 'reload') await page.reload();
        const workspace = page.getByLabel('Workspace',{exact:true});
        await workspace.waitFor();
        if (await workspace.inputValue() !== c.workspace) await workspace.selectOption(c.workspace);
        await page.getByRole('button',{name:new RegExp(c.business)}).click();
        await page.getByTestId(`conversation-${c.conversation}`).click();
        const history = page.getByRole('region',{name:'История сообщений'});
        const read = async (id, value, direction) => {
          const li = history.getByTestId(`message-${id}`);
          await expect(li.getByText(value,{exact:true})).toBeVisible();
          await expect(li.getByText(direction,{exact:true})).toBeVisible();
          if (direction === 'Исходящее') await expect(li.getByRole('status')).toHaveText(id === c.message && c.receipt ? c.receipt : 'Канал принял');
        };
        await read(c.source,c.choice,'Входящее');
        await read(c.confirm,c.confirmation,'Исходящее');
        await read(c.message,c.reminder,'Исходящее');
        await expect(history.getByText(/^Напоминание о визите:/)).toHaveCount(1);
        const queue=page.getByRole('region',{name:'Напоминания в Action Center'});
        await expect(queue.getByText('Задач по напоминаниям нет.')).toBeVisible();
        const calendar=page.getByRole('region',{name:'Календарь мастера'});
        await calendar.getByRole('button',{name:'Открыть календарь'}).click();
        await calendar.getByLabel('Дата календаря').fill(c.day);
        const entry=calendar.getByTestId(`calendar-entry-${c.appointment}`);
        await expect(entry).toHaveAttribute('data-session-id',c.session);
        await expect(entry).toHaveAttribute('data-status','CONFIRMED');
        await expect(entry).toContainText('16:15');
        await expect(entry).toContainText('17:20');
        if (c.foreign) {
          await page.getByTestId(`conversation-${c.foreign.conversation}`).click();
          await expect(history.getByTestId(`message-${c.foreign.confirm}`).getByText(c.foreign.text,{exact:true})).toBeVisible();
          await expect(history.getByTestId(`message-${c.message}`)).toHaveCount(0);
          await expect(history.getByTestId(`message-${c.confirm}`)).toHaveCount(0);
        }
        console.log('C8_SCREEN '+JSON.stringify({phase,viewport,appointment:c.appointment,calendar:await entry.innerText(),queue:await queue.innerText(),choice:c.choice,confirmation:c.confirm,reminder:c.message,delivery:c.receipt || 'Канал принял',foreign:c.foreign ? c.foreign.conversation : null}));
      }
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(err=>{console.error(err);process.exitCode=1;});
```

`test_c8_gjh.py`

<!-- c8-file test_c8_gjh.py -->
```python
import asyncio
import json
import re
from datetime import timedelta
from uuid import UUID
import pytest
from asm.messaging.adapter import ControlledAdapter
from asm.messaging.database import MessagingDatabase
from asm.messaging.worker import Worker
from m9_3_reminder_route_fixtures import new_chat, shop
from m9_client_question_followup_fixtures import enable, goal, reach
from test_m3_1_native_context_postgres import claim_job, scalar
from test_m9_appointment_reminder_postgres import ZONE, drain, fresh_worker
from test_m9_3_reminder_route_postgres import (approval_pg, assessment_pg, auth, db, intake_pg,
    portfolio_runtime_pg, pricing_pg, scheduling_pg, search_pg, seeded, service_request_pg)
from test_m9_payment_hold_warning_postgres import domain

@pytest.mark.parametrize('reply_during_claim',[False,True],ids=['silent','already-in-inbox'])
async def test_gjh_on_real_calendar_ingress(scheduling_pg,auth,reply_during_claim):
    h=scheduling_pg
    async with new_chat(h,auth,policy=False) as case:
        await enable(h,zone=ZONE.key)
        chat,wire=case.chat,case.wire
        source='Когда можно на розу завтра или послезавтра после обеда?'
        prompt='На какую дату посмотреть варианты?'
        follow='Подскажите, на какую дату посмотреть варианты?'
        original,_,first=await chat.say(source)
        assert len(wire.sent)==1 and wire.sent[0]['text']==prompt
        target=await goal(h,first['outbox_id'])
        assert str(target['request_id'])==case.work.selection.request_id and target['source_message_id']==first['source_message_id']
        assert target['due_at']-target['sent_at']==timedelta(minutes=10)
        before=await domain(h)
        paused,release=asyncio.Event(),asyncio.Event()
        async def barrier(stage):
            if stage=='client_question_before_permit':
                paused.set()
                await release.wait()
        worker=Worker(MessagingDatabase(h.runtime.engine,environment='TEST',barrier=barrier if reply_during_claim else None),ControlledAdapter(environment='TEST'),telegram=case.transport)
        async with reach(h,target),asyncio.timeout(20):
            claim=await claim_job(h,target['id'])
            if reply_during_claim:
                async with asyncio.TaskGroup() as group:
                    group.create_task(worker.execute(claim))
                    try:
                        await paused.wait()
                        incoming,receipt=await chat.enqueue('Завтра')
                        assert await scalar(h,'SELECT status FROM platform.inbox_events WHERE id=:id',id=receipt.inbox_id)=='PENDING'
                    finally:
                        release.set()
                assert [v['text'] for v in wire.sent]==[prompt]
            else:
                await worker.execute(claim)
                assert [v['text'] for v in wire.sent]==[prompt,follow]
                incoming,receipt=await chat.enqueue('Завтра')
        _,_,answer=await chat.respond(incoming,receipt)
        assert str(answer['selection']['session_id'])==case.work.selection.session_id
        rows=re.findall(r'^S-[A-Z0-9]{6} · (\d{2}\.\d{2}\.\d{4}) (\d{2}:\d{2}) ',wire.sent[-1]['text'],re.M)
        tomorrow=((await scalar(h,'SELECT clock_timestamp()')).astimezone(ZONE).date()+timedelta(days=1)).strftime('%d.%m.%Y')
        assert rows==[(tomorrow,t) for t in ('16:00','16:15','16:30','16:45')]
        if reply_during_claim:
            async with reach(h,target):
                await worker.execute(await claim_job(h,target['id']))
        assert (await chat.repeat_input(original)).code=='DUPLICATE'
        async with fresh_worker(wire,case.provider) as fresh:
            await fresh.database.recover_expired()
            await drain(fresh)
        final=await goal(h,first['outbox_id'])
        texts=[v['text'] for v in wire.sent]
        assert texts==[prompt,*([] if reply_during_claim else [follow]),answer['text']]
        assert all(m['chat_id']==chat.scope['chat_id'] for m in wire.sent) and texts[-1].count(' · ')>=4
        assert final['id']==target['id'] and final['delivery']==(None if reply_during_claim else 'SENT')
        assert final['skip_reason']==('REPLIED' if reply_during_claim else None)
        assert await domain(h)==before and sum(shop(case.provider).values())==0
        print('C8_GJH',json.dumps({'reply_during_claim':reply_during_claim,'inbound':source,'chat':chat.scope['chat_id'],'conversation':chat.conversation,'request':target['request_id'],'session':target['session_id'],'question_outbox':first['outbox_id'],'goal':target['id'],'followup_outbox':final['outbox_id'],'answer_outbox':answer['outbox_id'],'texts':texts,'counts':[1,texts.count(follow),1],'reason':final['skip_reason'],'sent':target['sent_at'],'due':target['due_at']},default=str,ensure_ascii=False),flush=True)
```

`test_c8_late.py`

<!-- c8-file test_c8_late.py -->
```python
import asyncio
import json
import re
from datetime import datetime
from uuid import UUID

from m8_payment_checkout_fixtures import accept_telegram_agreement, run_checkout
from m7_scheduling_fixtures import booking_contract, POLICY
from m9_3_reminder_route_fixtures import new_chat, shop
from test_m3_1_native_context_postgres import claim_job, scalar
from test_m6_owner_decisions_postgres import owner_get, owner_post
from test_m6_pricing_postgres import publish
from test_m7_scheduling_intents_postgres import SchedulingChat, scope_for, query
from test_m7_scheduling_reschedule_postgres import owner_booking
from test_m8_payment_checkout_postgres import attempts
from test_m8_paid_hold_postgres import reviews
from test_m8_payment_reconciliation_postgres import card, notify, worker_for
from test_m9_appointment_reminder_postgres import ZONE, drain, execute, facts, fresh_worker
from test_m9_3_reminder_route_postgres import (approval_pg, assessment_pg, auth, db, intake_pg,
    payment_webhook, portfolio_runtime_pg, pricing_pg, scheduling_pg, search_pg, seeded, service_request_pg)
from test_m9_payment_hold_warning_postgres import enable, goal, domain
from test_tenancy_postgres import BA

async def choose_1600(chat,wire):
    await chat.say('На завтра после обеда')
    listing=wire.sent[-1]
    assert listing['chat_id']==chat.scope['chat_id']
    code=re.search(r'^(S-[A-Z0-9]{6}) · \d{2}\.\d{2}\.\d{4} 16:00 ',listing['text'],re.M)[1]
    message,_,chosen=await chat.say(f'Выбираю {code}')
    return code,message,chosen['result']

async def test_two_real_chats_late_payment(scheduling_pg,auth,payment_webhook):
    h=scheduling_pg
    async with new_chat(h,auth,paid=True,policy=False) as a:
        await enable(h)
        # Synthetic business policy only. The production M7 API below sets the real Hold deadline.
        assert await execute(h,'UPDATE platform.payment_hold_warning_policies SET lead_minutes=1 WHERE business_id=:b',b=BA)==1
        preview=await owner_get(auth,a.work.preview_url())
        await owner_post(auth,a.work.preview_url(),a.token,POLICY|{'buffer_before_minutes':15,'hold_ttl_minutes':2,'expected_version':preview['schedule_version']})
        await publish(h,booking_contract('NONE'))
        work_b=await accept_telegram_agreement(h,auth,a.token)
        conv_b=UUID(work_b.selection.conversation_id)
        b=SchedulingChat(h,conv_b,await scope_for(h,conv_b),telegram=a.transport)
        assert a.chat.scope['chat_id']!=b.scope['chat_id'] and a.work.selection.client_id!=work_b.selection.client_id
        code_a,msg_a,selected_a=await choose_1600(a.chat,a.wire)
        assert selected_a['outcome']=='HELD'
        deadline=datetime.fromisoformat(selected_a['expires_at'])
        (attempt,)=await attempts(h)
        assert str(attempt['hold_id'])==selected_a['hold_id'] and attempt['amount_minor']==50000
        await run_checkout(h,a.worker,attempt)
        async with fresh_worker(a.wire,a.provider) as planner:
            await drain(planner)
        planned=await goal(h,attempt['hold_id'])
        assert planned['expires_at']==deadline and planned['job_status']=='READY' and planned['delivery'] is None
        assert (deadline-planned['due_at']).total_seconds()==60
        while (remaining:=(deadline-(await scalar(h,'SELECT clock_timestamp()'))).total_seconds())>0:
            await asyncio.sleep(min(remaining,4))
        code_b,msg_b,selected_b=await choose_1600(b,a.wire)
        assert selected_b['outcome']=='CONFIRMED'
        b_before=(await owner_booking(auth,work_b))['booking']
        assert b_before['appointment_id']==selected_b['appointment_id'] and b_before['allocation_id']==selected_b['allocation_id']
        assert datetime.fromisoformat(b_before['visit_start']).astimezone(ZONE).strftime('%H:%M')=='16:00'
        assert (await card(auth,a.work,selected_a['hold_id']))['obligation']['received_minor']==0
        before_money_shop=shop(a.provider)
        before_money=await domain(h)
        assert (await goal(h,attempt['hold_id']))['available_at']==planned['due_at']
        async with fresh_worker(a.wire,a.provider) as timer:
            await timer.execute(await claim_job(h,planned['id']))
        terminal=await goal(h,attempt['hold_id'])
        assert terminal['id']==planned['id'] and terminal['skip_reason'] in {'EXPIRED','INACTIVE'} and terminal['outbox_id'] is None
        assert before_money==await domain(h) and shop(a.provider)==before_money_shop
        ext=a.provider.paid()['id']
        assert await notify(payment_webhook[0],ext)==200
        reconciler=await worker_for(h,a.adapter)
        assert await reconciler.reconciliation.run_once()
        apply=await scalar(h,"SELECT id FROM platform.messaging_jobs WHERE kind='APPLY_PAID_HOLD'")
        await a.worker.execute(await claim_job(h,apply))
        a_card=await card(auth,a.work,selected_a['hold_id'])
        b_card=await card(auth,work_b,selected_b['hold_id'])
        (review,)=(await reviews(auth,a.work))['items']
        assert a_card['hold_status']=='EXPIRED' and datetime.fromisoformat(a_card['expires_at'])==deadline
        assert a_card['obligation']['received_minor']==50000 and b_card['obligation'] is None
        assert review['hold_id']==selected_a['hold_id'] and review['booking_issue']=='HOLD_EXPIRED'
        (entry,)=await query(h,'''SELECT m.id,m.amount_minor,m.currency,m.credited,c.client_id,c.hold_id,o.session_id
            FROM app.payment_movements m JOIN app.payment_checkout_attempts c ON (m.workspace_id,m.business_id,m.attempt_id)=(c.workspace_id,c.business_id,c.id)
            JOIN app.payment_obligations o ON (o.workspace_id,o.business_id,o.id)=(c.workspace_id,c.business_id,c.obligation_id)''')
        assert (str(entry['client_id']),str(entry['session_id']),str(entry['hold_id']),entry['amount_minor'],entry['currency'],entry['credited'])==(a.work.selection.client_id,a.work.selection.session_id,selected_a['hold_id'],50000,'RUB',True)
        assert await scalar(h,'SELECT count(*) FROM app.appointments WHERE hold_id=:hold',hold=attempt['hold_id'])==0
        assert await scalar(h,'SELECT count(*) FROM app.payment_checkout_attempts WHERE client_id=:client',client=UUID(work_b.selection.client_id))==0
        after_payment=await domain(h)
        payment_shop=shop(a.provider)
        assert await notify(payment_webhook[0],ext)==200 and not await reconciler.reconciliation.run_once()
        assert (await a.chat.repeat_input(msg_a)).code==(await b.repeat_input(msg_b)).code=='DUPLICATE'
        async with fresh_worker(a.wire,a.provider) as fresh:
            await fresh.database.recover_expired()
            await drain(fresh)
        assert await domain(h)==after_payment and shop(a.provider)==payment_shop
        assert (await owner_booking(auth,work_b))['booking']==b_before
        assert not any(m['text'].startswith('Сеанс удержан на ') for m in a.wire.sent)
        print('C8_LATE',json.dumps({'A':a.work.selection.client_id,'A_chat':a.chat.scope['chat_id'],'A_code':code_a,'A_session':a.work.selection.session_id,'A_hold':selected_a['hold_id'],'A_deadline_before_after':deadline,'A_movement':dict(entry),'A_review':review['id'],'A_appointment':None,'B':work_b.selection.client_id,'B_chat':b.scope['chat_id'],'B_code':code_b,'B_before_after':{k:b_before[k] for k in ('appointment_id','allocation_id','visit_start','visit_end')},'B_obligation':None,'warning_goal':planned['id'],'warning':terminal['skip_reason'],'warning_sends':0,'merchant_before_late_receipt':before_money_shop,'merchant_after_late_receipt':payment_shop,'M9_merchant_delta':0},default=str,ensure_ascii=False),flush=True)
```

`test_c8_unknown.py`

<!-- c8-file test_c8_unknown.py -->
```python
import asyncio
import json
import re
import sys
from uuid import UUID
import pytest
if __name__=='__main__':
    import test_tenancy_postgres as tenancy
    for name in 'A B UA UB PROVIDER BA BB BA2 MEMBER_A MEMBER_B LA LB'.split():
        value=getattr(tenancy,name)
        setattr(tenancy,name,UUID(int=value.int | (4<<76) | (8<<60)))
    raise SystemExit(pytest.main([__file__, *sys.argv[1:]]))

from test_c8_liveclock import screen
from test_tenancy_postgres import A, BA
from test_m9_3_reminder_route_postgres import (approval_pg, assessment_pg, auth, db, intake_pg,
    portfolio_runtime_pg, pricing_pg, scheduling_pg, search_pg, seeded, service_request_pg)
from test_m9_3_reminder_route_r2_postgres import clients, outbox
from test_m9_appointment_reminder_postgres import reminder, fresh_worker, drain, reach_due, ZONE
from test_m9_appointment_reminder_policy_postgres import set_open_window
from test_m9_payment_hold_warning_postgres import domain
from m9_3_reminder_route_fixtures import shop

async def test_unknown_history_and_other_client(scheduling_pg, auth):
    h=scheduling_pg
    async with clients(h,auth) as (scenario,a,b):
        wire=scenario.wire
        def codes(client):
            (listing,)=[m['text'] for m in wire.sent if m['chat_id']==client.recipient]
            return re.findall(r'^(S-[A-Z0-9]{6}) ·',listing,re.M)
        choice_a='Выбираю '+codes(a)[1]
        choice_b='Выбираю '+codes(b)[0]
        a_source,_,selected_a=await a.chat.say(choice_a)
        _,_,selected_b=await b.chat.say(choice_b)
        conf_a=await outbox(h,selected_a['outbox_id'])
        conf_b=await outbox(h,selected_b['outbox_id'])
        assert conf_a['status']==conf_b['status']=='SENT'
        appt=UUID(selected_a['result']['appointment_id'])
        target=await reminder(h,appt)
        await set_open_window(h,a.work,target['due_at'])
        business=await domain(h)
        wire.lost_ack=True
        counts=[len(wire.reminders)]
        async with reach_due(h,target):
            async with fresh_worker(wire,scenario.provider) as w1, fresh_worker(wire,scenario.provider) as w2:
                await asyncio.gather(drain(w1),drain(w2))
            counts.append(len(wire.reminders))
            assert (await a.chat.repeat_input(a_source)).code=='DUPLICATE'
            async with fresh_worker(wire,scenario.provider) as restarted:
                await restarted.database.recover_expired()
                await drain(restarted)
            counts.append(len(wire.reminders))
        final=await reminder(h,appt)
        assert counts==[0,1,1] and final['delivery']=='UNKNOWN' and final['provider_message_id'] is None
        assert [msg['chat_id'] for msg in wire.reminders]==[a.recipient]
        assert wire.reminders[0]['text']==final['text']
        assert await domain(h)==business and sum(shop(scenario.provider).values())==0
        evidence={'workspace':A,'business':BA,'conversation':a.chat.conversation,'session':a.work.selection.session_id,'source':selected_a['source_message_id'],'choice':choice_a,'appointment':appt,'day':target['expires_at'].astimezone(ZONE).date(),'confirm':conf_a['message_id'],'confirmation':conf_a['text'],'message':final['message_id'],'reminder':final['text'],'receipt':'Результат неизвестен — повтора нет · UNKNOWN_EXTERNAL_RESULT','foreign':{'conversation':b.chat.conversation,'confirm':conf_b['message_id'],'text':conf_b['text']}}
        print('C8_UNKNOWN',json.dumps({'A_chat':a.recipient,'B_chat':b.recipient,'A_appointment':appt,'B_appointment':selected_b['result']['appointment_id'],'goal':final['id'],'outbox':final['outbox_id'],'message':final['message_id'],'destination':wire.reminders[0]['chat_id'],'status':final['delivery'],'counts':counts},default=str,ensure_ascii=False),flush=True)
        await screen(auth,evidence)
```

`test_c8_many_rights.py`

<!-- c8-file test_c8_many_rights.py -->
```python
import asyncio
import json
from datetime import timedelta
from uuid import UUID
from m9_3_reminder_route_fixtures import shop
from test_m3_1_native_context_postgres import claim_job
from test_m9_3_reminder_route_postgres import (approval_pg, assessment_pg, auth, db, intake_pg,
    portfolio_runtime_pg, pricing_pg, scheduling_pg, search_pg, seeded, service_request_pg)
from test_m9_3_reminder_route_r2_postgres import clients, confirmations, list_choice, outbox, reminders
from test_m9_3_reminder_route_r3_postgres import age_queue, booked, confirmation_worker
from test_m9_appointment_reminder_postgres import drain, facts, fresh_worker, reminder, reach_due
from test_m9_appointment_reminder_policy_postgres import set_open_window
from test_m9_payment_hold_warning_postgres import domain

async def test_rights_and_downtime_together(scheduling_pg,auth):
    h=scheduling_pg
    async with clients(h,auth) as (scenario,a,b):
        wire=scenario.wire
        picked=await a.chat.say(a.command,send=False)
        origin=await booked(h,a,picked)
        baseline=origin.confirmation
        common=['id','message_id','job_id','provider_chat_id','text']
        async def change_connection():
            nonlocal b
            b=await list_choice(b.work,b.chat,wire,'На послезавтра после обеда')
        rounds=[]
        external_reads=[]
        for k in range(1,7):
            initial_reads=wire.probes
            wire.before_probe=change_connection
            await a.chat.worker.execute(await claim_job(h,baseline['job_id']))
            row=await outbox(h,baseline['id'])
            assert all(row[field]==baseline[field] for field in common)
            assert row['attempt_id'] is None and (row['status'],row['job_status'])==('PENDING','READY')
            assert not confirmations(wire,a) and wire.probes>initial_reads
            rounds.append(row['attempt_count'])
            external_reads.append(wire.probes-initial_reads)
        b_input,_,choice_b=await b.chat.say(b.command)
        assert len(confirmations(wire,b))==1 and not confirmations(wire,a)
        persistent=await domain(h)
        await age_queue(h,origin,elapsed=timedelta(minutes=17))
        async with confirmation_worker(scenario) as first, confirmation_worker(scenario) as second:
            await first.database.recover_expired()
            await asyncio.gather(drain(first),drain(second))
        sent=await outbox(h,baseline['id'])
        assert all(sent[k]==baseline[k] for k in common)
        assert sent['status']=='SENT' and sent['attempt_id'] is not None
        assert confirmations(wire,a)==[baseline['text']] and len(confirmations(wire,b))==1
        goal=await reminder(h,origin.calendar['id'])
        counts=[len(reminders(wire,a))]
        await set_open_window(h,a.work,goal['due_at'])
        async with reach_due(h,goal):
            async with fresh_worker(wire,scenario.provider) as x, fresh_worker(wire,scenario.provider) as y:
                await asyncio.gather(drain(x),drain(y))
            counts.append(len(reminders(wire,a)))
            assert (await a.chat.repeat_input(picked[0])).code=='DUPLICATE'
            assert (await b.chat.repeat_input(b_input)).code=='DUPLICATE'
            async with fresh_worker(wire,scenario.provider) as fresh:
                await fresh.database.recover_expired()
                await drain(fresh)
            counts.append(len(reminders(wire,a)))
        assert counts==[0,1,1] and reminders(wire,b)==[] and await domain(h)==persistent
        assert await facts(h,origin.calendar['id'])==origin.calendar and sum(shop(scenario.provider).values())==0
        print('C8_COMBINED',json.dumps({'A_chat':a.recipient,'B_chat':b.recipient,'A_appointment':origin.calendar['id'],'B_appointment':choice_b['result']['appointment_id'],'A_confirmation':sent['id'],'A_confirmation_message':sent['message_id'],'A_job':sent['job_id'],'original_A_goal':goal['id'],'A_confirmation_sends':len(confirmations(wire,a)),'B_confirmation_sends':len(confirmations(wire,b)),'queue_attempts_after_each_authority_change':rounds,'wire_rights_reads_each_round':external_reads,'simulated_downtime_minutes':17,'A_confirmation_attempt':sent['attempt_id'],'A_reminders':counts,'B_reminders':0,'merchant':shop(scenario.provider)},default=str,ensure_ascii=False),flush=True)
```

`test_c8_gjh_screen.py`

<!-- c8-file test_c8_gjh_screen.py -->
```python
import asyncio
import fcntl
import json
import os
import sys
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID
import pytest
if __name__=='__main__':
    import test_tenancy_postgres as tenancy
    for name in 'A B UA UB PROVIDER BA BB BA2 MEMBER_A MEMBER_B LA LB'.split():
        value=getattr(tenancy,name)
        setattr(tenancy,name,UUID(int=value.int | (4<<76) | (8<<60)))
    raise SystemExit(pytest.main([__file__, *sys.argv[1:]]))

from asm.messaging.errors import Code, MessagingError
from asm.messaging.http_service import OwnerMessagingService
from asm.telegram.adapter import TelegramRefresher
from m9_3_reminder_route_fixtures import new_chat
from m9_client_question_followup_fixtures import enable, goal
from m9_owner_decision_wait_fixtures import process, ready_http
from test_auth_postgres import LOGIN,cookie
from test_tenancy_postgres import A, BA
from test_m3_1_native_context_postgres import claim_job, scalar
from test_m6_owner_decisions_postgres import owner_get
from test_m9_appointment_reminder_postgres import ZONE, drain, execute, fresh_worker
from test_m9_appointment_reminder_policy_postgres import set_open_window
from test_m9_client_question_followup_postgres import TASKS
from test_m9_3_reminder_route_postgres import (approval_pg, assessment_pg, auth, db, intake_pg,
    portfolio_runtime_pg, pricing_pg, scheduling_pg, search_pg, seeded, service_request_pg)

async def test_real_question_unavailable_in_owner_console(scheduling_pg,auth):
    h=scheduling_pg
    async with new_chat(h,auth,policy=False) as case:
        await enable(h,zone=ZONE.key)
        assert await execute(h,'UPDATE platform.client_question_followup_policies SET delay_minutes=1 WHERE business_id=:b',b=BA)==1
        source,_,answer=await case.chat.say('Когда можно на розу завтра или послезавтра после обеда?')
        target=await goal(h,answer['outbox_id'])
        wire=case.wire
        assert [x['text'] for x in wire.sent]==['На какую дату посмотреть варианты?']
        await set_open_window(h,case.work,await scalar(h,'SELECT clock_timestamp()'),age=timedelta(hours=25))
        assert target['due_at']-target['sent_at']==timedelta(minutes=1)
        while (pause:=(target['due_at']-(await scalar(h,'SELECT clock_timestamp()'))).total_seconds())>0:
            await asyncio.sleep(min(pause,4))
        async with fresh_worker(wire,case.provider) as worker:
            await worker.execute(await claim_job(h,target['id']))
            (task,)=(await owner_get(auth,TASKS))['items']
            assert (task['id'],task['kind'],task['reason'],task['route_detail'])==(str(target['id']),'DATE_QUESTION','ROUTE_UNAVAILABLE','REPLY_WINDOW_EXPIRED')
            assert task['question_outbox_id']==str(answer['outbox_id']) and task['conversation_id']==str(case.chat.conversation)
            service=OwnerMessagingService(auth.service,'TEST',TelegramRefresher(case.transport))
            with pytest.raises(MessagingError) as denied:
                await service.send(cookie(auth),A,case.chat.conversation,'Проверка окна','c8-date-window')
            assert denied.value.code==Code.NOT_ALLOWED
            root=Path.cwd()
            with (root.parent/'browser.lock').open('a') as lock,TemporaryDirectory() as td:
                await asyncio.to_thread(fcntl.flock,lock,fcntl.LOCK_EX)
                folder=Path(td)
                data=folder/'case.json'; data.write_text(json.dumps({'login':LOGIN,'workspace':str(A),'business':str(BA),'tasks':[task],'scenario':'c8-real-question'}))
                pw=folder/'password'; pw.touch(mode=0o600); pw.write_text(auth.password.get_secret_value())
                env=os.environ|{'ASM_BROWSER_BASE_URL':'http://127.0.0.1:8080','ASM_BROWSER_M9_FIXTURE_FILE':str(data),'ASM_BROWSER_PASSWORD_FILE':str(pw)}
                async with process([sys.executable,'-m','uvicorn','asm.foundation:create_app','--factory','--port','8000'],cwd=root,log=folder/'api') as api:
                    await ready_http(api,'http://127.0.0.1:8000/health/ready')
                    async with process(['node','node_modules/vite/bin/vite.js'],cwd=root/'frontend',log=folder/'vite') as vite:
                        await ready_http(vite,'http://127.0.0.1:8080/')
                        cmd=['node','node_modules/@playwright/test/cli.js','test','m9-client-question-followup','--project','chromium-desktop','--project','chromium-narrow','--workers=1']
                        async with process(cmd,cwd=root/'frontend',log=folder/'screen',env=env) as browser:
                            rc=await asyncio.wait_for(browser.wait(),110)
                            print((folder/'screen').read_text(),flush=True)
                            assert rc==0
            assert (await case.chat.repeat_input(source)).code=='DUPLICATE'
            async with fresh_worker(wire,case.provider) as fresh:
                await fresh.database.recover_expired(); await drain(fresh)
            assert (await owner_get(auth,TASKS))['items']==[task] and len(wire.sent)==1
            print('C8_CLOSED_GJH',json.dumps({'task':task,'source':source['update_id'],'original_question':answer['outbox_id'],'question_sends':1,'worker_followups':0,'console_sends':0},default=str,ensure_ascii=False),flush=True)
```

</details>
