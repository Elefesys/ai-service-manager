# M11 — один кандидат, десять сквозных сценариев и решение о Feature Freeze

<a id="m11-current"></a>

## CURRENT — M11.3A-R4 · C0-M11.3A-04 · завершение после ENABLE · C3 · 31 декабря 2026 года

**Цель:** проследить, как сообщение с референсом становится работой, согласованным предложением, занятостью в календаре и уместным напоминанием. Отдельно показать, что происходит при отказе клиента, конфликте времени, сбое провайдера и передаче разговора мастеру. Система должна остановиться там, где ей не хватает полномочий или данных.

**Старт:** M10 принята в synthetic LOCAL/TEST на [main после #96](https://github.com/Elefesys/ai-service-manager/commit/5c60f1a16f3316c0ca7b0bd2a99f9d9e46c71eee), дерево `1ecb3df140b117b83faa9a973e2fb3d6d2055b3d`, схема `0055`. [C8 U1–U8](M10_3_ACCEPTANCE.md) · [CI 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/48595462052) · [передача C0](M10_HANDOFF.md#m10-to-m11). Первый browser остановился на desktop M7.3A `booking-select` с exit 255; повтор на том же SHA зелёный, причина **не установлена**. Это наблюдение передано в D/F, а не основание снова запускать всю M10. Ветка плана наследует [закрытие M10](https://github.com/Elefesys/ai-service-manager/commit/fd47ffed990a08ddd5de936e6d9ca31370681733).

C0 принял M11.0, [M11.1A](#m11-1a-r3), [M11.1B](#m11-1b-integrated) и [M11.2](#m11-2g-accepted). [G1 заблокирован](#m11-3a-r3-reviewed). Единственная активная задача — [C3 · M11.3A-R4](#m11-3a-r4). В [матрице](#journeys) по этапам 16 PASS, 1 FAIL, 8 NOT RUN. Для Feature Freeze всё ещё нужен единый итоговый кандидат с полным набором проверок. [Реестр](../TASK_REGISTER.md#m11-current) · [IMPL-011](../decisions/IMPL-011-m11-integration-freeze.md). Стенд synthetic LOCAL/TEST. Проверка настоящего тестового магазина ЮKassa отложена до подготовки первого бизнеса по [#81](https://github.com/Elefesys/ai-service-manager/issues/81).

<a id="m11-0"></a>

### M11.0 · INTEGRATED / VERIFIED в synthetic LOCAL/TEST

C0 принял [#97](https://github.com/Elefesys/ai-service-manager/pull/97) после независимой проверки C8 и двух запусков 12/12. Родители [фактического main](https://github.com/Elefesys/ai-service-manager/commit/dafdd79f1c2891d846038f980928574ea4062be3) — `5c60f1a16f3316c0ca7b0bd2a99f9d9e46c71eee` и `94ca889bd97e7628555e705ccf51cbbbfa808dd8`. Дерево кандидата, [проверочного слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/48660101124) и [push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/48690088160) совпало. Схема `0055`, миграций 0.

C8 подтвердил 18/18 проверок допуска, 25 дополнительных отказов и воспроизвёл ошибку E03 до исправления. На новом дереве оба порядка очереди дали две попытки и одну запись файла. При повторном обрыве записей файла 0. На main сверены SHA-256 и содержимое четырёх архивов. [E03 и 6 сценариев восстановления](https://github.com/Elefesys/ai-service-manager/actions/runs/48690088160/artifacts/16477141696) прошли, [каталог 0055 и отдельные тесты M4](https://github.com/Elefesys/ai-service-manager/actions/runs/48690088160/artifacts/16477061401) — 593 функции, 128 таблиц, 160/160 тестов, [Foundation](https://github.com/Elefesys/ai-service-manager/actions/runs/48690088160/artifacts/16486697770) — 1 602/1 602, [Chromium](https://github.com/Elefesys/ai-service-manager/actions/runs/48690088160/artifacts/16478054091) — 114/114, включая M7.3A на двух ширинах. Причина первого сбоя M10 остаётся неизвестной.

[Первый запуск](https://github.com/Elefesys/ai-service-manager/actions/runs/48653509215/job/149534979332) остановился в E03. После обрыва загрузки фото тест менял время всех готовых заданий и считал один вызов воркера повтором загрузки. На PostgreSQL 18.6 воспроизведён другой порядок. Сначала выполняется группировка сообщения, фото остаётся PENDING с одной попыткой. [Исправление теста](https://github.com/Elefesys/ai-service-manager/commit/cf675c5564b40dfab58af9cac22019d54ff840b0) сохраняет сроки очереди и проверяет вторую попытку именно исходного задания. Должны сохраниться две пары getFile/download, один исходный файл и закрытый доступ к нему.

Допуск #97 закрепляет цепочку закрытия M10 → первоначальный план → исправление E03. После него менять тест запрещено. Код приложения, миграции и workflow вне допуска. При слиянии сохранены оба родителя.

## Последовательность

Это группы проверок, а не требование создать отдельный PR под каждую строку. C0 ведёт одну активную задачу, C8 проверяет независимо. Авторы домена подключаются при воспроизводимом разрыве. Не вводить тестовый фреймворк, продуктовый переключатель или новую миграцию только ради отчёта.

| Срез | Ведущий и зависимость | Что показать, прежде чем идти дальше |
|---|---|---|
| **M11.0 · план** | C0; C6/C8 по допуску CI | Сверить предка M10, охват §19.1, принять или явно поправить IMPL-011, прежде всего J2/J3. Проверить CI плана на `0055`, затем согласованное слияние и отдельный push/main. |
| **M11.1A · первая непрерывная запись** | C8 по поручению C0, после 0; C1/C3/C4 для недостающего способа запуска | Пройти A1 от нового сообщения с фото до одного визита, его напоминания и экрана мастера. Сохранить команду и воспроизводимый сценарий; при разрыве — точный первый неверный переход. |
| **M11.1B · цена и участие человека** | C8 после 1A; C1/C4/C5 | A2–A5, B1/B2, C1: разные политики на одном коде, решение/просрочка мастера, безопасная передача сложного запроса. |
| **M11.2 · календарь, деньги, чеки** | C8 после 1B; C1/C2/C7 | D1/D2, E1/E2, F1/F2, K1/K2: две конкурирующие записи, позднее поступление, перенос, отмена и фискальная обязанность без подмены денег или чужого времени. |
| **M11.3 · управление и границы доступа** | C8 после 2; C3/C4/C5 | G1/G2, H1/H2, I1/I2: ответ клиента в гонке с таймером, HUMAN/Resume, неизвестная отправка, попытка изменить правила или получить чужую работу. |
| **M11.4 · сбои и восстановление** | C8 и C6 после 3; C2/C3/C4/C7 | J1–J3: показать фактические вызовы до/после отказа и рестарта, смену разрешённого маршрута и последствия восстановления более старой БД. Отделить доказательство на стенде от готовности реальной инфраструктуры. |
| **M11.5 · итог и заморозка** | C8 независимо, решение C0 после всех групп | Одна версия продукта, все строки матрицы, две ширины Chromium, действительные результаты CI и список открытых внешних проверок. Либо явное решение о Feature Freeze и передача в M12, либо конкретный блокер и следующий исполнитель. |

<a id="m11-3a-r4"></a>

## Единственное активное поручение · M11.3A-R4 · C3 · C0-M11.3A-04

**Результат для пилота.** Мастер забрал диалог. При первом включении Native Context на этом подключении старое задание должно закрыться за одну попытку. [C0 воспроизвёл](#m11-3a-r3-reviewed) откат уже принятого БД решения и лишний захват через 30 секунд. Отложить до M12 нельзя, иначе штатный переход оставляет ошибку в цикле воркера и расходует повторную попытку. Новая функция не нужна.

**Старт.** Продолжи [Draft PR #106](https://github.com/Elefesys/ai-service-manager/pull/106) в `Elefesys/ai-service-manager`, ветка `c3/m11-3a-r1-human-turn-routing`. Начни с [head R3 `86329d235e2ce6b9db597d8510894ae2ecbac97b`](https://github.com/Elefesys/ai-service-manager/commit/86329d235e2ce6b9db597d8510894ae2ecbac97b), дерево `52d10c4dcacbd59ccd6a6e80331b4d15e9f55320`, база `main` `0dbb5d2f08bda936bede87c2fd25dadbc39fae95`. PostgreSQL 18.6, схема `0064`, Python 3.13, synthetic TEST. Прочитай [AGENTS.md](../../AGENTS.md), [Spec §5.12.1](../architecture/01_ARCHITECTURE_SPEC.md#L764), [ADR-180](../architecture/02_ARCHITECTURE_DECISIONS.md#L1176), [ADR-267](../architecture/02_ARCHITECTURE_DECISIONS.md#L1655), [M3 · работа после первого ENABLE](M3_CONTRACT.md#L6500) и [условия ENABLE](M3_CONTRACT.md#L6872).

### Воспроизведение до изменения

Подготовь [стенд G1](M11_3A_G1_ACCEPTANCE.md#команды-и-стенд) и отдельную `asm_test`. Из checkout PR извлеки четыре проверки C0 во временный каталог. Ветку C0 не вливай, её допуск для PR закрыт. В [новом тесте](../../tests/m11_3a_enable_before_finalize.py) используется только штатная команда политики на том же совместимом дереве. Вызов БД наблюдается без подмены ответа. Не меняй очередь, токены, сроки, показания часов или права.

```bash
git fetch --no-tags origin c0/m11-3a-r4-enable-during-finalize
assignment=$(git rev-parse FETCH_HEAD)
proof=$(mktemp -d)
for name in stale_before_enqueue off_unused_before_enqueue stale_generation_contract enable_before_finalize
do
  git show "$assignment:tests/m11_3a_$name.py" > "$proof/m11_3a_$name.py"
done
git hash-object "$proof"/m11_3a_*.py
PYTHONPATH="$PWD/tests" python -m pytest -c pyproject.toml -qvs "$proof/m11_3a_enable_before_finalize.py" --tb=short
```

На R3 ожидается 1 PASS и 2 FAIL. До подготовки V2 включение ON уже даёт прямой `STALE`. После фиксации V2 и до финализации тот же ответ отвергается. В варианте `ready` дождись реального планировщика. Предыдущие шесть проверок на неизменном R3 уже пройдены.

### Решение C0 и проверенный локально патч

В [финализации](../../backend/src/asm/messaging/database.py#L1247) сохрани два различных исхода. При неизменном OFF_UNUSED требуется полная `ConsumerReceipt` со сверкой digest, результата, всех ID, версии и поколения, включая replay. Если к моменту допуска уже действует ON, [штатный guard M3](../../migrations/versions/0013_native_context.py#L2027) завершает этот Job без квитанции consumer. Такой [TurnAdmissionProgress](../../backend/src/asm/conversations/turns.py#L373) с кодом `STALE` разрешено зафиксировать после проверки тех же `job_id`, `turn_id` и `turn_revision`. Ветку `TurnProgress / SUPERSEDED` сохрани. Запрещены фиктивная квитанция, повторная мутация при неизвестном результате, принятие `OBSERVED`, `NOT_ALLOWED` или чужих ID вместо ожидаемого исхода. Поведение остальных вызовов M3 неизменно.

```diff
diff --git a/backend/src/asm/messaging/database.py b/backend/src/asm/messaging/database.py
index 14cd1ac..b591bf8 100644
--- a/backend/src/asm/messaging/database.py
+++ b/backend/src/asm/messaging/database.py
@@ -1256,8 +1256,8 @@ class MessagingDatabase:
                 if isinstance(receipt, ConsumerReceipt):
                     _check_stale_receipt(receipt, stale_snapshot, result)
                 elif not (
-                    isinstance(receipt, TurnProgress)
-                    and receipt.code == "SUPERSEDED"
+                    isinstance(receipt, (TurnProgress, TurnAdmissionProgress))
+                    and receipt.code in ("SUPERSEDED", "STALE")
                     and (receipt.job_id, receipt.turn_id, receipt.turn_revision)
                     == (stale_snapshot.job_id, stale_snapshot.turn_id, stale_snapshot.turn_revision)
                 ):
```

### Разрешённые файлы и готовность

1. В [backend/src/asm/messaging/database.py](../../backend/src/asm/messaging/database.py#L1255) интегрируй патч. В [tests/test_m11_human_turn_routing_postgres.py](../../tests/test_m11_human_turn_routing_postgres.py#L350) добавь короткую постоянную регрессию. Пример — настоящий `source_turn` на OFF_UNUSED, TAKEOVER, один `policy(h, claim.connection_id, "ENABLE")` в `turn_after_commit`, затем тот же `worker.execute` до конца. Проверь одну попытку, `SUCCEEDED / STALE`, освобождение аренды, сохранение исходного V2, ноль квитанций и вызовов модели и транспорта. Проверь отказ при несовпадении идентичности и при `NOT_ALLOWED`. Других изменений поверх R3 не требуется.
2. На новом дереве выполни команду ниже. Требуются 9/9 проверок C0, новая регрессия и сохранение действующих проверок R1–R3. Никаких ошибок цикла, повторных попыток, действий ИИ, коммерческих изменений, отправок или инцидентов Ops из-за перехвата. Проверить повтор webhook и новый воркер. При утрате ответа на COMMIT не выдавать отсутствие квитанции за доказательство успеха.
3. Оба файла уже входят в [допуск #106](../../scripts/m4_runtime_db.py#L3319). Сохрани 78 путей реализации и шесть файлов поручения, миграции, API, frontend, CI, лимиты и правила доступа. До push проверь допуск `pull_request` и имитацию `push/main` с обоими родителями. Только synthetic TEST. Без реальных данных, внешних подключений и платных операций.
4. Верни head и дерево, команды, ID и результаты до и после, фактический GitHub Actions 12/12, включая `m4-runtime-db`. При новом разрыве сообщи первый неверный переход. Оставь #106 в Draft. C0 отдельно поручит C8 полную проверку G1 до слияния. G2 не начинать.

```bash
PYTHONPATH="$PWD/tests" python -m pytest -c pyproject.toml -qvs "$proof"/m11_3a_*.py \
  tests/test_m11_human_turn_routing.py tests/test_m11_human_turn_routing_postgres.py --tb=short
```

<a id="m11-3a-r3-reviewed"></a>

## M11.3A-R3 · проверка C0 на 0064 · исходный дефект закрыт на кандидате · G1 FAIL / BLOCKED · 31.12.2026

**[R3](#m11-3a-r3-db) принят по своим критериям.** [Head `86329d2`](https://github.com/Elefesys/ai-service-manager/commit/86329d235e2ce6b9db597d8510894ae2ecbac97b) на три коммита впереди R2. C0 сверил 74 пути от R2, 78 путей реализации от старта `28ce2d2` и шесть неизменных файлов поручения. Схема `0063` не переписана. [CI 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/52922335519) проверял слияние `28f84aae5e9032870965516079b1b5908bc704ef` с родителями `0dbb5d2` и `86329d2`. Дерево `52d10c4dcacbd59ccd6a6e80331b4d15e9f55320` совпало с 768 файлами в архивах M4, Native Context, Foundation, Foundation Durable и Docker29 state. Сверены SHA-256 этих пяти архивов и browser. [M4](https://github.com/Elefesys/ai-service-manager/actions/runs/52922335519/artifacts/18313196015) 160/160, Native Context 112/112, [Foundation](https://github.com/Elefesys/ai-service-manager/actions/runs/52922335519/job/163852137427) 6 006 Python, 1 705 PostgreSQL и 662 frontend.

**Проверка C0 на PostgreSQL 18.6.** Чистая установка `0064` дала 615 функций. При цикле `0063 → 0064 → 0063 → 0064` каталог каждой версии проверен, данные 127 таблиц за исключением версии Alembic совпали. Ожидающее задание `01a2cbd4-7219-71a2-8b1b-cfa6e4376a37` сохранилось и после обновления завершилось с `STALE` за одну попытку. На R3 все шесть проверок C0 прошли за 54,54 с. При обоих порядках захвата для ON и OFF_UNUSED — одна попытка, 0 дополнительных эффектов, 0 инцидентов. После второго Resume воркер получил исходную квитанцию при replay для `01a2cbd3-838e-7cd9-a04b-7c8e6b702c2d`.

**C0-M11.3A-04 · дефект обработки результата M3.** Когда первое ENABLE успевает между двумя транзакциями R3, БД [повторно проверяет политику](../../migrations/versions/0013_native_context.py#L2060) и законно завершает старый ход прямым `STALE` без новой квитанции. Адаптер распознаёт тип ответа, но [проверка после разбора](../../backend/src/asm/messaging/database.py#L1255) допускает из коротких ответов только `SUPERSEDED`. `INVALID_INPUT` откатывает завершение. Воспроизведено на CONTROLLED и на Telegram с имитатором, v9, OWNER API, реальными воркерами и БД. [Три варианта Telegram](../../tests/m11_3a_enable_before_finalize.py), blob `527a05a26b6b2ae8146e9ca0fb61b9e8afb6f0f8` — 1 passed, 2 failed за 65,62 с.

| Момент ENABLE | Задание TEST_CONSUME на R3 | Результат |
|---|---|---|
| До подготовки | `01a2cbd6-9204-7ae8-8547-c3da677cfec2` | `SUCCEEDED / STALE` за одну попытку. |
| Между транзакциями, захват до TAKEOVER | `01a2cbd6-b8da-782b-8d1a-b4e73db28292` | Вышел `INVALID_INPUT`. Остались `RUNNING` и активная аренда. |
| Между транзакциями, захват после TAKEOVER | `01a2cbd6-dbe4-761e-849e-feb8690ada6b` | `iteration_unavailable`. После естественного истечения аренды `READY / DEPENDENCY_TIMEOUT`, затем `SUCCEEDED / STALE` за две попытки. |

Во всех трёх случаях дополнительных внешних эффектов и инцидентов Ops 0. В отдельной локальной копии C0 применил [две строки R4](#m11-3a-r4) без других изменений продукта. Дерево `bf3cd62d0149a28d10716910f3fc35b5af1609a1`, 12/12 за 97,78 с — девять проверок C0 плюс отказ на повреждённый ответ, откат актуального хода с проверкой SUPERSEDED и потеря подтверждения. Все семь случаев Telegram завершились за одну попытку. Ruff и mypy для адаптера прошли. В #106 этого изменения пока нет. Два воспроизведения C8 из отчёта C3 не закрывают полный G1.

<a id="m11-3a-r3-db"></a>

## История · M11.3A-R3 · C3 и C2 · C0-M11.3A-03 · [проверка C0 на 0064](#m11-3a-r3-reviewed)

**Для пилота.** Мастер может забрать диалог сразу после сообщения клиента и снова включить ИИ. Старая работа должна завершиться один раз даже после второго Resume. Новый запрос клиента должен получить ответ. Откладывать нельзя, иначе штатный перехват на новом подключении приводит к пяти отказам и ложной аварии Ops.

**Продолжить [Draft PR #106](https://github.com/Elefesys/ai-service-manager/pull/106).** Ведущий C3 отвечает за единый результат и воркер. C2 отвечает за PostgreSQL в том же PR. Работа последовательная, один кандидат. Ветка `c3/m11-3a-r1-human-turn-routing` в `Elefesys/ai-service-manager`. Исходный [head R2 `ae22aca03e011daa36703bcaa645131ea82c5240`](https://github.com/Elefesys/ai-service-manager/commit/ae22aca03e011daa36703bcaa645131ea82c5240), дерево `005a9eb382dce746027e8a97f97c859b6676d091`. База `main` `0dbb5d2f08bda936bede87c2fd25dadbc39fae95`, дерево `f8a138f61134fb3ce54c5667b8a4e0b481f52ea2`. PostgreSQL 18.6, Python 3.13, synthetic TEST.

**Решение C0 от 31.12.2026.** [Контрпример C3 принят и дополнен проверкой C0](#m11-3a-r3-blocked). В [первом поручении R3](#m11-3a-r3) заменяю ограничение четырьмя файлами без миграции на приведённый ниже перечень. Выделяю C2 `migrations/versions/0064_stale_ai_generation.py` поверх `0063`. Причина — отсутствие у воркера доказательства смены поколения до фиксации снимка. Монотонность управления, право мастера и действующий Resume при OFF_UNUSED сохраняются. См. [AGENTS.md](../../AGENTS.md), [Spec §5.12.1](../architecture/01_ARCHITECTURE_SPEC.md#L764), [ADR-026](../architecture/02_ARCHITECTURE_DECISIONS.md#L196), [ADR-180](../architecture/02_ARCHITECTURE_DECISIONS.md#L1176), [ADR-267](../architecture/02_ARCHITECTURE_DECISIONS.md#L1655), [M3 · TEST_CONSUME](M3_CONTRACT.md#L1148) и [OFF_UNUSED/P0](M3_CONTRACT.md#L6385).

### Контракт и порядок исправления

1. **C2.** В ответе `platform.turn_execute(uuid,uuid)` на `PROCESS_TURN / TEST_CONSUME` разрешаю один служебный ключ `stale_ai_generation` со строгим JSON-значением `true`. Вычисляй его в БД только при подготовке `SNAPSHOT` V2 для OFF_UNUSED/P0 под действующим захватом и блокировками диалога и Turn. Сохрани preflight, повторный guard, проверки политики, ревизии и готовности. Проверь совпадение задания, Workspace, подключения, диалога, Turn, ревизии и поколения снимка с входом AI с действующим на входе барьером. Условие строгое — `t.control_generation < c.control_generation`. Проверка только HUMAN пропустит второй Resume. Для текущего хода, входа HUMAN, неизвестного происхождения, ON, PAUSED и прочих результатов ключ отсутствует.
2. **Границы.** Ключ существует лишь рядом с `code` и `job_id` в ответе БД. Сохрани `turn_input`, V2, digest, форматы захвата, результата и квитанции M3. Поле нельзя передавать на вход операции. Не добавляй таблицы, публичные функции, права или чтение диалога из runtime. Сохрани RLS, порядок блокировок и повторную проверку при финализации. Не меняй применённые миграции, API, архитектуру, AI runtime, маршруты HUMAN и Native Context, обработку UNKNOWN, правила отправки, планировщик и Ops.
3. **C3.** Строго разбери служебное поле в [адаптере БД](../../backend/src/asm/messaging/database.py#L1099) до обычной проверки снимка. Неверный тип, чужой идентификатор или повреждённый ответ не разрешают фиксацию. В [воркере](../../backend/src/asm/messaging/worker.py#L213) оставь прямой отказ постановки ИИ. Только после типизированного `AI_STALE` и повторного допуска того же захвата разреши зафиксировать V2 с доказанным устареванием. Без признака такой снимок откатывается целиком. Сохрани прямые `STALE` и `SUPERSEDED` из R2.
4. На подтверждённом старом V2 используй [чистый consumer](../../backend/src/asm/conversations/turns.py#L411) и [отдельную финализацию M3](../../backend/src/asm/messaging/database.py#L1143) с тем же токеном. Для неизменной ревизии и OFF_UNUSED проверь сохранённую квитанцию `STALE` и replay после потери подтверждения. Не принимай `OBSERVED` за успешное закрытие старого хода. Не очищай контекст транзакции вручную. Общий `P2001`, `NOT_ALLOWED` и ошибка связи не доказывают устаревание.

### Разрешённые пути и CI

- Поверх R2 меняй только новую миграцию, `backend/src/asm/messaging/{database.py,worker.py}` и `tests/test_m11_human_turn_routing{,_postgres}.py` для постоянной регрессии. Только для новой ревизии и каталога разрешены `backend/src/asm/{foundation.py,telegram/provisioning.py}`, `scripts/{native_context_db_catalog.py,m2_4_browser_fixture.py,prepare_telegram_egress.py,test_telegram_egress.sh}` и необходимые тесты из `git grep -l -w 0063 ae22aca03e011daa36703bcaa645131ea82c5240 -- 'tests/*.py'`. В `tests/m11_a1.py` и `tests/m11_1b_fixtures.py` меняется только проверка текущей схемы `0063 → 0064`. Сохрани исторические проверки и восстановление актуального head после тестов миграций.
- Для допуска разрешены `scripts/m4_runtime_db.py` и `tests/test_m4_runtime_db_runner.py`. [Проверка #106](../../scripts/m4_runtime_db.py#L3217) сейчас принимает ровно 77 путей реализации и [фиксирует 0063](../../scripts/m4_runtime_db.py#L5758). Добавление `0064` к этому множеству локально отклонено. Закрепи именно 78 путей от старта C0, прежние 77 плюс одна миграция. Сохрани номер, ветку, базу, деревья, [старт `28ce2d2`](https://github.com/Elefesys/ai-service-manager/commit/28ce2d27334b12c61a269af9e82597e74d0ef75e), его родителя и шесть неизменных файлов. Зафиксируй R2 как предка с указанным деревом, неизменность `0063_human_turn_routing.py` (blob `c9fed3407e14f1f6c8dedb428c9d9b069909eff7`) и цепочку `0062 → 0063 → 0064`. Проверяй состав изменений после R2 и точную замену версии в двух файлах сценариев. Не расширяй допуск других веток. Workflows, проверки и лимиты неизменны.
- До push проверь допуск `pull_request` и имитацию `push/main` с двумя родителями на точном дереве, отказы при подмене истории, схемы, файлов и материалов приёмки. Проверь чистую установку, обновление заполненной `0063` с ожидающим заданием, сохранение ID, возврат к `0063` и повторное обновление в отдельной тестовой БД, профиль каталога и права.

### Воспроизведение и готовность

[Стенд G1](M11_3A_G1_ACCEPTANCE.md#команды-и-стенд). Из корня checkout #106 в Bash извлеки тесты C0 за пределы рабочего дерева. Ветка C0 только для координации. Не вливай её в PR. Первые два теста закреплены в [R3](#m11-3a-r3), blob [новой проверки](../../tests/m11_3a_stale_generation_contract.py) — `7e46d4396c11c08415ad652d92bb41b178d6775b`.

```bash
git fetch origin c0/m11-3a-r3-off-unused-takeover
proof=$(mktemp -d)
for name in stale_before_enqueue off_unused_before_enqueue stale_generation_contract
do
  git show "FETCH_HEAD:tests/m11_3a_$name.py" > "$proof/m11_3a_$name.py"
done
git hash-object "$proof"/m11_3a_*.py
PYTHONPATH="$PWD/tests" python -m pytest -c pyproject.toml -qs "$proof/m11_3a_stale_generation_contract.py" --tb=short
```

На R2 воспроизведи только новый случай. Ожидается один PASS на прямом M3 и один FAIL на воркере. Старая пара отказов Telegram подтверждена. На исправлении запусти все три файла вместе.

```bash
PYTHONPATH="$PWD/tests" python -m pytest -c pyproject.toml -qs "$proof"/m11_3a_*.py --tb=short
```

- Ожидается 6/6. На ON и OFF_UNUSED при перехвате до и после захвата старое задание завершается за одну попытку `SUCCEEDED / STALE`. Время завершения заполнено, ошибка, токен, воркер и аренда очищены. История сохранена. Новых генераций, Vision, embeddings, коммерческих изменений, Outbox, отправок, ошибок цикла и инцидентов Ops — 0. Повтор webhook и перезапуск сохраняют результат. После второго Resume старый ход не оживает, свежий вход даёт ровно один законный ход ИИ.
- Сохрани [откат актуального задания](../../tests/test_m11_human_turn_routing_postgres.py#L308), версию и пустой `turn_input` без квитанции при ложном `AI_STALE`. Проверь потерю ответа, чужой и истёкший токен, смену ревизии, обычный HUMAN, R1/R2, затронутые M3, Native Context, Quote и 2/2 [исходных воспроизведений C8](../../tests/m11_3a_g1.py).
- Верни head, дерево, команды, ID и результаты до и после, фактический GitHub Actions 12/12 с `m4-runtime-db`. При новом разрыве укажи первый неверный переход. Только synthetic TEST, без внешних подключений, реальных данных и платных операций. PR оставь в Draft. Полный G1 проверит C8 по отдельному поручению C0 до слияния. G2 не начинать.

<a id="m11-3a-r3-blocked"></a>

## M11.3A-R3 · решение по блокеру C3 на 0063 · G1 FAIL / BLOCKED · 31.12.2026

[Отчёт C3 в #106](https://github.com/Elefesys/ai-service-manager/pull/106#issue-7326776652) принят как воспроизведение. Head по-прежнему `ae22aca`. [CI 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/52725900743/attempts/2) относится к R2. C3 подтвердил на OFF_UNUSED, что захваченное задание остаётся в RUNNING, а готовое после пяти отказов даёт `DEAD / RETRY_EXHAUSTED` и один ложный инцидент. В обеих точках вход в ИИ обоснованно отклонён.

**Ошибка в предположении C0.** Штатная финализация M3 различает поколения, но выполняется после фиксации подготовки. В обоих режимах V2 содержит поколение входа. У воркера нет чтения текущего диалога через RLS. Безусловная фиксация оставляет `turn_input` и у актуального задания, даже если позже откатить `OBSERVED`. Вложенный допуск в той же транзакции C3 получил `ACCESS_DENIED`. Меняю границу исправления R3, сохраняю принятые правила M3.

**[Проверка C0 после второго Resume](../../tests/m11_3a_stale_generation_contract.py)** на дереве R2, отдельная `asm_test` PostgreSQL 18.6, схема `0063`, синтетическое подключение CONTROLLED, OFF_UNUSED. Два независимых задания, реальные команды управления и захваты. На каждом подготовка в AI/g2, HUMAN/g3 и AI/g4 откатывалась до исполнения. Версия задания не менялась, `turn_input` пуст, квитанций 0. Отдельное чтение теста показало `g_turn < g_conversation` как false → true → true. Воркер не получал данных этого чтения.

| Путь в AI/g4 | Наблюдение |
|---|---|
| Контроль M3 · `01a2c87a-7972-7d17-a529-799697555d3a` | PASS. Штатные отдельные транзакции дали `SUCCEEDED / STALE` за одну попытку. Два чтения по исходному токену вернули одну и ту же квитанцию. Соседние задания не изменились. |
| Воркер · `01a2c87a-8d67-7c21-b437-301e0715cdf4`, Turn `01a2c87a-852d-7615-9c53-76bf3ebc43d0` | FAIL. Снимки совпали во всех трёх точках, digest `adf6b745dd92b077a4e354d16ae5d790b4dbf11b7daffe10e4a804519fb21586`. После отказа постановки ИИ [повторная проверка R2](../../backend/src/asm/messaging/database.py#L1132) снова выбросила `AI_STALE`. |

Итог на R2 — 1 passed, 1 failed за 19,80 с. Это отдельная проверка границы M3. Два исходных порядка на Telegram сохраняются в [проверке R2](#m11-3a-r2-reviewed). [Продолжение R3 на 0064](#m11-3a-r3-db).

<a id="m11-3a-r3"></a>

## История · M11.3A-R3 · первоначальное поручение C3 на 0063 · [границы пересмотрены C0](#m11-3a-r3-db)

**Результат для пилота.** На новом подключении Telegram до первого включения Native Context мастер может выполнить Resume и забрать диалог обратно. Входящий текст останется в истории, старый ход завершится один раз, оператор не получит ложную аварию. [Проверка C0](#m11-3a-r2-reviewed) показала пять отказов допуска и один инцидент. В этом состоянии штатный API уже принимает команды мастера. Откладывать исправление до M12 нельзя.

**Старт.** C3 продолжает [Draft PR #106](https://github.com/Elefesys/ai-service-manager/pull/106) в ветке `c3/m11-3a-r1-human-turn-routing` репозитория `Elefesys/ai-service-manager`. Начни с [head `ae22aca03e011daa36703bcaa645131ea82c5240`](https://github.com/Elefesys/ai-service-manager/commit/ae22aca03e011daa36703bcaa645131ea82c5240), дерево `005a9eb382dce746027e8a97f97c859b6676d091`. База `main` — `0dbb5d2f08bda936bede87c2fd25dadbc39fae95`. PostgreSQL 18.6, схема `0063`, Python 3.13, synthetic TEST. Прочитай [AGENTS.md](../../AGENTS.md), [G1](#journeys), [Spec §5.12.1](../architecture/01_ARCHITECTURE_SPEC.md#L764), [ADR-026](../architecture/02_ARCHITECTURE_DECISIONS.md#L196), [ADR-180](../architecture/02_ARCHITECTURE_DECISIONS.md#L1176), [ADR-267](../architecture/02_ARCHITECTURE_DECISIONS.md#L1655), [M3 · завершение](M3_CONTRACT.md#L1148) и [M3 · действующий Resume при OFF_UNUSED](M3_CONTRACT.md#L6443).

### Сначала воспроизведи на R2

Ветка `c0/m11-3a-r3-off-unused-takeover` только для координации. Не вливай её в #106 и не переноси оттуда коммиты. В отдельной `asm_test` подготовь [стенд G1](M11_3A_G1_ACCEPTANCE.md#команды-и-стенд). Из корня checkout #106 в Bash извлеки оба теста во временный каталог за пределами рабочего дерева. Сверь Git blob исходного теста `e0824b628a1343e5fd6acb97ecab99ccb92616ea` и варианта OFF_UNUSED `5b2999548b48e56ff8c9e95f692d966ce45610b1`.

```bash
git fetch origin c0/m11-3a-r3-off-unused-takeover
proof=$(mktemp -d)
git show FETCH_HEAD:tests/m11_3a_stale_before_enqueue.py > "$proof/m11_3a_stale_before_enqueue.py"
git show FETCH_HEAD:tests/m11_3a_off_unused_before_enqueue.py > "$proof/m11_3a_off_unused_before_enqueue.py"
git hash-object "$proof/m11_3a_stale_before_enqueue.py" "$proof/m11_3a_off_unused_before_enqueue.py"
PYTHONPATH="$PWD/tests" python -m pytest -c pyproject.toml -qs "$proof/m11_3a_off_unused_before_enqueue.py" --tb=short
```

[Вариант OFF_UNUSED](../../tests/m11_3a_off_unused_before_enqueue.py) оставляет Telegram в исходном состоянии при настройке бизнеса. Выполняется законный начальный Resume через OWNER API. Затем [исходный тест C0](../../tests/m11_3a_stale_before_enqueue.py) проверяет два порядка TAKEOVER на реальных захватах. На R2 ожидаются два падения на [проверке исхода задания](../../tests/m11_3a_stale_before_enqueue.py#L182). Вариант `ready` дожидается планировщика на обычных часах. Не меняй время, очередь, рабочие права или политику уже созданного диалога.

### Решение C0

1. Сохрани прямой отказ допуска ИИ и сверку полей задания из [R2](../../backend/src/asm/messaging/database.py#L1124). Область R3 — прежнее `PROCESS_TURN / TEST_CONSUME`, потерявшее актуальность до постановки ИИ, когда PostgreSQL на повторной проверке вернул `TurnSnapshotV2`. Вход был принят в AI/g2. После TAKEOVER в HUMAN/g3 старое поколение недействительно даже после нового Resume в AI/g4.
2. Используй существующую проверку и [завершение M3](../../backend/src/asm/messaging/database.py#L1143) с тем же действующим захватом. [Чистый consumer](../../backend/src/asm/conversations/turns.py#L411) не вызывает ИИ или транспорт. Для этого случая требуется подтверждённая БД квитанция `STALE` с привязкой к исходным ID, ревизии и снимку. Проверь replay по выигравшему токену. Учитывай раздельные транзакции M3 и возможную потерю ответа. Не очищай контекст транзакции вручную и не расширяй права. Новая миграция не выделена.
3. `AI_STALE` и наличие снимка сами по себе не доказывают смену поколения. Не допускай поглощения актуального хода с `OBSERVED`, в том числе при отказе по иной причине. Сохрани [проверку отката актуального снимка](../../tests/test_m11_human_turn_routing_postgres.py#L308), штатные `SUPERSEDED` и [OBSERVED для HUMAN](../../tests/test_m11_human_turn_routing_postgres.py#L202), защиту от чужого или истёкшего захвата и поведение при неопределённом результате. Общий `P2001`, `NOT_ALLOWED` и ошибка связи не разрешают запасную обработку. Если для безопасного различения исходов не хватает сигнала от БД, покажи C0 конкретный контрпример и минимальный необходимый контракт. Не ослабляй защиту ради прохождения тестов.
4. Решения M3 сохраняются. Не включай Native Context автоматически и не запрещай действующий Resume. Не меняй условия входа HUMAN, поведение ON и PAUSED, правила отправки, `AI_GENERATE`, фильтры Ops и планировщик.

### Разрешённые файлы и приёмка

Поверх `ae22aca03e011daa36703bcaa645131ea82c5240` разрешаю только `backend/src/asm/messaging/worker.py`, `backend/src/asm/messaging/database.py`, `tests/test_m11_human_turn_routing.py` и `tests/test_m11_human_turn_routing_postgres.py`. Оставь короткую постоянную регрессию. Сохрани исходные материалы C0 и C8, архитектуру, API, frontend, миграции, лимиты и CI. [Допуск #106](../../scripts/m4_runtime_db.py#L3217) уже включает четыре пути. До push проверь допуск `pull_request` и имитацию `push/main` с двумя родителями на новом дереве.

- На исправлении запусти оба файла C0 одной командой ниже. В четырёх случаях требуются одна попытка, `SUCCEEDED / STALE`, заполненное время завершения, очищенные ошибка, токен, воркер и аренда. Дополнительных генераций, Vision, embeddings, коммерческих изменений, Outbox, отправок, ошибок цикла и инцидентов Ops — 0. Повтор webhook и новый воркер сохраняют результат.
- Покажи на OFF_UNUSED, что после явного повторного Resume старый ход не оживает, а свежий вход даёт ровно один законный ход ИИ. Сохрани 2/2 [исходных воспроизведений C8](../../tests/m11_3a_g1.py), адресные регрессии R1/R2, проверки [M3 Control](../../tests/test_m3_1_control_postgres.py#L832) и затронутые отказы при потере полномочий и подтверждения операции.
- Верни head, дерево, команду, ID и результаты до и после, фактический GitHub Actions 12/12, включая `m4-runtime-db`. При новом разрыве укажи первый неверный переход. Только synthetic TEST. Реальные интеграции, данные и платные операции исключены. Оставь PR в Draft. C0 отдельно поручит C8 полную проверку G1 до слияния. G2 не начинать.

```bash
PYTHONPATH="$PWD/tests" python -m pytest -c pyproject.toml -qs "$proof/m11_3a_stale_before_enqueue.py" "$proof/m11_3a_off_unused_before_enqueue.py" --tb=short
```

<a id="m11-3a-r2-reviewed"></a>

## M11.3A-R2 · приёмка C0 на 0063 · G1 остаётся FAIL / BLOCKED · 30.12.2026

**R2 подтверждён для ON.** [В #106](https://github.com/Elefesys/ai-service-manager/pull/106) единственный родитель [коммита `ae22aca03e011daa36703bcaa645131ea82c5240`](https://github.com/Elefesys/ai-service-manager/commit/ae22aca03e011daa36703bcaa645131ea82c5240) — `0e3f9401ca1bc3b95716a4f38c1471ec525fe8cc`. По сравнению с R1 изменены только два файла реализации и два теста из [поручения](#m11-3a-r2). Всего в PR 83 пути. Шесть файлов старта неизменны, 77 путей реализации совпали с допуском. Родители проверочного слияния `ba54312650a0bb4a0a66c0b81d35a345562c180a` — `0dbb5d2f08bda936bede87c2fd25dadbc39fae95` и `ae22aca03e011daa36703bcaa645131ea82c5240`. Дерево `005a9eb382dce746027e8a97f97c859b6676d091` совпало с содержимым 767 файлов в архивах M4, Foundation, обеих попыток Native Context и Docker29 state. Сверены SHA-256 семи архивов, включая browser. Локальные проверки C0 выполнены на этом дереве в чистой `asm_test` PostgreSQL 18.6, схема `0063`.

[Итог CI PR](https://github.com/Elefesys/ai-service-manager/actions/runs/52725900743) — 12/12. [M4](https://github.com/Elefesys/ai-service-manager/actions/runs/52725900743/artifacts/18231841460) — 160/160, [Chromium](https://github.com/Elefesys/ai-service-manager/actions/runs/52725900743/artifacts/18232963482) — 114/114. [Foundation](https://github.com/Elefesys/ai-service-manager/actions/runs/52725900743/artifacts/18248415664) — 5 989 тестов и 161 подтест, 1 703 интеграционных и 662 frontend-теста. В первой попытке [не запустился Docker](https://github.com/Elefesys/ai-service-manager/actions/runs/52725900743/job/163183011246) до проверки миграции, а в [Native Context](https://github.com/Elefesys/ai-service-manager/actions/runs/52725900743/artifacts/18232005326) упали 4 из 112 тестов. В журнале PostgreSQL есть четыре отмены на `human_turn_routing_schema_profile()`. Повторно [Docker29 state](https://github.com/Elefesys/ai-service-manager/actions/runs/52725900743/artifacts/18249866465) и [Native Context 112/112](https://github.com/Elefesys/ai-service-manager/actions/runs/52725900743/artifacts/18248374361) прошли на том же кандидате. Первопричины сбоев не установлены. Отмеченное C3 локальное истечение аренды в тесте обновления Quote в Foundation не повторилось. Прежний сбой `booking-select` из M10 также остаётся без установленной причины.

| Проверка C0 с v9, Telegram и OWNER API | Результат |
|---|---|
| ON · TAKEOVER после захвата и до захвата | [Тест R2](../../tests/m11_3a_stale_before_enqueue.py) — 2/2 за 52,65 с. Задания `01a2c76d-216d-726d-b667-79fef943466d` и `01a2c76d-6f5e-7e67-a395-f14a6ad4015e` завершились за одну попытку с `SUCCEEDED / STALE`. Аренда освобождена, Ops 0. Повтор и новый воркер сохранили результат. |
| ON · Resume до продолжения воркера | В дополнительном контроле после TAKEOVER выполнены сверка контекста и Resume через OWNER API до исполнения старого задания. В AI/g4 задание `01a2c76e-4e08-7615-bed3-711a3dd97fbb` из AI/g2 завершилось `STALE` с первой попытки, вызовов модели и транспорта 0. |
| OFF_UNUSED · задание уже захвачено | Сообщение `01a2c772-5c71-7ba7-96bb-b44145aaf79b`, Turn `01a2c772-5c77-74ec-aff4-0ba56d29fa28`, задание `01a2c772-6497-779e-bacd-ccc03d431637`. После TAKEOVER наружу вышел `AI_STALE`. Задание осталось `RUNNING` с действующей арендой после попытки 1. |
| OFF_UNUSED · задание ещё ожидает захвата | Сообщение `01a2c772-9853-7287-aeba-37599cb53297`, Turn `01a2c772-985b-71b4-b869-c4e160991a02`, задание `01a2c772-a080-7c74-bb6c-e1982c0570ed`. Пять отказов `P2001 / AI_STALE`, пять событий `iteration_unavailable`. Планировщик четыре раза вернул задание в `READY` с `DEPENDENCY_TIMEOUT`, затем завершил `DEAD / FAILED / RETRY_EXHAUSTED`. В Ops 0 → 1, ID инцидента совпал с заданием. |

**C0-M11.3A-03 · дефект продукта на подключении до первого включения Native Context.** [Сценарий OFF_UNUSED](../../tests/m11_3a_off_unused_before_enqueue.py) на неизменённом продукте дал `2 failed in 201.42s`. Разница в исходной настройке нового подключения. Политика остаётся в исходном OFF_UNUSED/P0, где [контракт допускает Resume](M3_CONTRACT.md#L6385). OWNER API принял Resume и TAKEOVER. Тот же v9 использовал синтетическую сессию `SYNTHETIC_SERVICE_INTENTS_V1`. Уточнения остались видны мастеру. Модель, Vision, магазин и отправка не вызывались. Единственный вызов embeddings относился к публикации знаний. SQL-наблюдения только на чтение, часы обычные. На CONTROLLED с v3 C0 отдельно увидел зависшую аренду при OFF_UNUSED и штатное завершение при ON.

**Первый неверный переход.** При смене поколения отказ [постановки ИИ](../../backend/src/asm/messaging/worker.py#L213) верен. Для ON [проверка M3](../../migrations/versions/0013_native_context.py#L1918) возвращает устаревание при `turn_execute`. Для OFF_UNUSED она возвращает `CURRENT` на этом шаге. [Повторная проверка R2](../../backend/src/asm/messaging/database.py#L1124) видит `SNAPSHOT`, откатывает транзакцию и снова выбрасывает `AI_STALE`. [Сравнение поколений](../../migrations/versions/0008_conversation_turns.py#L946) в этом режиме выполняется при `turn_consumer_finalize`. К нему воркер не доходит.

**Проверка механизма на отдельном диалоге.** После реального отказа в варианте `claimed` C0 проверил штатную последовательность M3 с исходным захватом. Вызов `process_turn(held)` дал `TurnSnapshotV2` поколения 2. Затем `finish_turn(held, consume(snapshot))` вернул `ConsumerReceipt / STALE`. Для задания `01a2c774-212f-7621-9914-b3f50f98848a` подтверждены одна попытка, освобождение аренды, 0 инцидентов и отсутствие повторных эффектов после дубля и нового воркера. Это диагностический контроль перехода. Безопасность обработки актуального хода, потери ответа и других отказов требует регрессий в R3. Старый [STOP во время AI_GENERATE](#m11-3a-failed) относится к другой стадии и остаётся отдельным наблюдением для C8.

<a id="m11-3a-r2"></a>

## История · M11.3A-R2 · C3 · C0-M11.3A-02

**Что должен получить мастер.** Когда мастер забирает диалог до постановки задания ИИ, уже принятое сообщение остаётся в истории. Воркер завершает устаревшую работу один раз. В кабинете оператора нет аварии из-за перехвата. [На кандидате R1](#m11-3a-r1-reviewed) планировщик исчерпывает пять попыток и показывает оператору ложный сбой. Это штатное действие мастера, поэтому до пилота исправление обязательно.

**Старт и границы.** C3 продолжает [Draft PR #106](https://github.com/Elefesys/ai-service-manager/pull/106) в ветке `c3/m11-3a-r1-human-turn-routing` репозитория `Elefesys/ai-service-manager`. Начни с [head `0e3f9401ca1bc3b95716a4f38c1471ec525fe8cc`](https://github.com/Elefesys/ai-service-manager/commit/0e3f9401ca1bc3b95716a4f38c1471ec525fe8cc), дерево `e101f66da93409096abb5cb3f2e84e482f6e796e`. База `main` — `0dbb5d2f08bda936bede87c2fd25dadbc39fae95`. PostgreSQL 18.6, схема `0063`, Python 3.13, только synthetic TEST. Новая миграция не выделена. Прочитай [AGENTS.md](../../AGENTS.md), [§5.12.1](../architecture/01_ARCHITECTURE_SPEC.md#L764), [ADR-026](../architecture/02_ARCHITECTURE_DECISIONS.md#L196), [ADR-180](../architecture/02_ARCHITECTURE_DECISIONS.md#L1176), [ADR-267](../architecture/02_ARCHITECTURE_DECISIONS.md#L1655) и [контракт M3](M3_CONTRACT.md#L1148). Принятые решения сохраняются.

### Воспроизведение до изменения

Подготовь отдельную `asm_test` по [инструкции G1](M11_3A_G1_ACCEPTANCE.md#команды-и-стенд). Ветка `c0/m11-3a-r2-stale-before-enqueue` содержит это поручение, [реестр](../TASK_REGISTER.md#m11-current) и [тест C0](../../tests/m11_3a_stale_before_enqueue.py) поверх head R1. Оставь её отдельно от истории #106. Не вливай и не переноси коммит C0 в PR. Из корня checkout #106 в Bash извлеки только тест в свободный путь рядом с checkout. Сверь исходник по Git blob `e0824b628a1343e5fd6acb97ecab99ccb92616ea`.

```bash
git fetch origin c0/m11-3a-r2-stale-before-enqueue
git show FETCH_HEAD:tests/m11_3a_stale_before_enqueue.py > ../m11_3a_stale_before_enqueue.py
git hash-object ../m11_3a_stale_before_enqueue.py
PYTHONPATH="$PWD/tests" python -m pytest -c pyproject.toml -qs ../m11_3a_stale_before_enqueue.py --tb=short
```

Параметр `claimed` показывает первое расхождение сразу после исполнения уже захваченного задания. Параметр `ready` запускает штатные циклы worker и scheduler и ждёт завершения исходного задания без сдвига часов. На R1 потребуется около трёх минут на аренды и повторы. Оба варианта используют webhook, OWNER API, штатный v9 с имитаторами и чтение через Ops API. На R1 ожидаются два падения на проверке завершения задания. Если результат другой, верни фактическое первое расхождение.

### Решение C0

1. Ограничь исправление `PROCESS_TURN / TEST_CONSUME`, потерявшим актуальность **до** постановки задания ИИ. Сохрани прямой [отказ допуска](../../tests/test_m11_accepted_quote_turn_postgres.py#L184). Перехват не меняет входную принадлежность Turn. Не переписывай захваченные задания при TAKEOVER и не запускай прошлую работу при Resume.
2. Для определённого отказа `AI_STALE` используй повторную проверку того же задания и токена в PostgreSQL. У [M3](../../backend/src/asm/messaging/database.py#L1098) уже есть [проверка актуальности](../../migrations/versions/0013_native_context.py#L1918) и [терминальный переход с освобождением аренды](../../migrations/versions/0013_native_context.py#L2027). В G1 при потере поколения ожидается `SUCCEEDED / STALE`. При замене ревизии сохрани установленный исход `SUPERSEDED`. Признавай только результат, подтверждённый БД. Сама ошибка `AI_STALE` не доказывает смену поколения.
3. Нельзя считать успехом произвольный `P2001`, `NOT_ALLOWED`, просроченный или чужой захват, потерю ответа о постановке либо иной отказ. Не потребляй актуальный ход ИИ запасным обработчиком. Сохрани проверку прав, поведение `OFF_UNUSED` и пути R1 для HUMAN. Не меняй `AI_GENERATE`, `GUARDED_TEXT`, `ESCALATE_OWNER`, отправку, повторы планировщика и фильтры Ops. Если нельзя доказать безопасный исход в этих границах, верни C0 конкретный недостающий контракт до расширения состава изменений.

### Разрешённые файлы и готовность

- Поверх `0e3f9401ca1bc3b95716a4f38c1471ec525fe8cc` разрешаю только `backend/src/asm/messaging/worker.py`, при необходимости `backend/src/asm/messaging/database.py`, `tests/test_m11_human_turn_routing.py` и `tests/test_m11_human_turn_routing_postgres.py`. Оставь в этих тестах короткую постоянную регрессию. Схема, миграции, API, архитектура, frontend, CI, лимиты, [шесть файлов старта и допуск #106](../../scripts/m4_runtime_db.py#L3217) неизменны. Допуск проверяет [отсутствие изменений в исходных материалах](../../scripts/m4_runtime_db.py#L5695).
- Покажи до и после для обоих порядков. Требуются 2/2 C0 на исправлении. Сверь ID сообщения, Turn и задания. С первой попытки `SUCCEEDED / STALE`, время завершения заполнено, ошибка, токен, воркер и аренда очищены. Новых `AI_GENERATE`, вызовов модели, Vision, embeddings, записей по работе, Outbox, отправок, ошибок цикла и инцидентов Ops от этого хода — 0. Повтор webhook и новый воркер ничего не меняют. При новом Resume старый Turn не оживает, свежий ввод даёт один обычный ход ИИ.
- Сохрани 2/2 исходных [воспроизведений C8](../../tests/m11_3a_g1.py), проверь затронутые регрессии R1, [допуск согласия](../../tests/test_m11_accepted_quote_turn_postgres.py) и отказ при потере полномочий. Для нового дерева до push сверь допуск `pull_request` #106 и `push/main` с двумя родителями. Верни head, дерево, команды, результаты и фактический GitHub Actions 12/12, включая `m4-runtime-db`.
- Оставь PR в Draft. Реальные интеграции, данные и платные операции исключены. Полный G1 проверит C8 по отдельному поручению C0 на новом кандидате до слияния. G2 не начинать.

<a id="m11-3a-r1-reviewed"></a>

## M11.3A-R1 · проверка C0 на 0063 · G1 остаётся FAIL / BLOCKED · 30.12.2026

**Исходный разрыв локализован и исправлен в кандидате.** По [отчёту C3](https://github.com/Elefesys/ai-service-manager/pull/106) минимальный сценарий и перехват перед командой проходят на `0063`, адресные проверки 16/16. C0 сверил 83 пути PR, из них шесть неизменных файлов [поручения R1](https://github.com/Elefesys/ai-service-manager/commit/28ce2d27334b12c61a269af9e82597e74d0ef75e) и 77 путей реализации. [Head](https://github.com/Elefesys/ai-service-manager/commit/0e3f9401ca1bc3b95716a4f38c1471ec525fe8cc), проверочное слияние `064161c6681dec73afab48321aca86f93af4d409` и локально собранный исходный код имеют одно дерево `e101f66da93409096abb5cb3f2e84e482f6e796e`. [CI PR](https://github.com/Elefesys/ai-service-manager/actions/runs/52483230136) прошёл 12/12, включая 160/160 в [m4-runtime-db](https://github.com/Elefesys/ai-service-manager/actions/runs/52483230136/artifacts/18129441631). В [Foundation](https://github.com/Elefesys/ai-service-manager/actions/runs/52483230136/artifacts/18142709298) прошли 5 984 теста и 161 подтест, 1 701 интеграционный тест PostgreSQL и 662 теста frontend. Первая ошибка Foundation относилась к выбору исторического профиля `0062` в тесте подмены. Последний коммит направил эту проверку на `0063`. Ограничения сохранены.

C0 проверил чистую установку `0063` и обновление с ожидающим HUMAN-заданием на PostgreSQL 18.6. Отдельно взял задание `01a2c643-360c-7562-9260-c958592f948e` в HUMAN/g3, выполнил Resume и передал его тому же воркеру в AI/g4. Итог `SUCCEEDED / STALE` за одну попытку без аренды и без вызовов постановки ИИ, модели и отправки. Повтор входа и новый воркер сохранили результат. Независимая приёмка исправления и остальной части G1 впереди.

**C0-M11.3A-02 · дефект продукта.** В [отдельном сценарии C0](../../tests/m11_3a_stale_before_enqueue.py) клиент отправил текст в AI/g2. Группировка завершилась. До постановки `AI_GENERATE` мастер выполнил TAKEOVER с переходом в HUMAN/g3. Сохранение сообщения и отказ допуска ИИ корректны. Ошибка возникает при завершении уже ненужного `TEST_CONSUME`.

| Положение задания при TAKEOVER | Наблюдение C0 на точном дереве R1 |
|---|---|
| Воркер уже получил задание | Сообщение `01a2c64b-1e30-7518-b3c5-492b53aa9612`, Turn `01a2c64b-1e35-7d69-873e-13ab0b4d40e8`, задание `01a2c64b-2631-7d61-bec2-d4fa5a21053f`. После выполнения `AI_STALE` вышел из `Worker.execute`. Попытка 1, `RUNNING`, аренда осталась активной. |
| Задание было готово и ещё не захвачено | Сообщение `01a2c64b-55f9-7477-982b-8babd0ff989c`, Turn `01a2c64b-5601-73df-a632-acd7c20b4375`, задание `01a2c64b-5dc0-7dd7-b2c3-f8023c31077b`. Пять отказов `P2001 / AI_STALE`. При истечении аренды первые четыре раза планировщик вернул работу с `DEPENDENCY_TIMEOUT`, на пятом завершил `DEAD / FAILED / RETRY_EXHAUSTED`. В Ops признак сбоя появился у того же пространства, счётчик инцидентов 0 → 1, ID совпал с заданием. |

В обоих случаях уточнение осталось доступным в HUMAN/g3. Вызовов модели, Vision, магазина, новых заявок, Outbox и отправок 0. Счётчик embeddings остался 1 → 1 после публикации знаний. На неизменённом кандидате C0 получил `2 failed in 195.22s`. Оба варианта остановились на [проверке исхода задания](../../tests/m11_3a_stale_before_enqueue.py#L182). Длительный вариант воспроизведён на обычных часах без записи тестом в очередь. Дополнительный диагностический прогон с ускорением часов приложений и PostgreSQL дал те же пять отказов и один инцидент для `01a2c649-91fa-7715-9b61-d83dc8bc93c8`.

**Контроль механизма M3.** В отдельной диагностической копии варианта `claimed` после фактического исключения `AI_STALE` C0 один раз вызвал `await worker.database.process_turn(held)` с тем же захватом вместо сохранения кода в `escaped`. Для задания `01a2c64e-8b36-7bdb-93ff-79b62afe086f` сервер вернул `TurnAdmissionProgress / STALE`. В БД `SUCCEEDED / STALE` за одну попытку, токен, воркер и аренда очищены. После повтора webhook и нового воркера состояние не изменилось, Ops показал 0 инцидентов. Это сравнение доказывает наличие нужного перехода на `0063` при включённом Native Context. Штатный воркер R1 самостоятельно этот вызов не сделал. Применимость при других причинах `AI_STALE` из этого опыта не следует.

**Причина и граница решения.** [Проверка поколения](../../migrations/versions/0009_conversation_control.py#L489) штатно отклоняет старый [допуск ИИ](../../migrations/versions/0014_ai_runtime.py#L210). После отката транзакции постановки [воркер](../../backend/src/asm/messaging/worker.py#L204) не завершает ранее захваченную работу. [Общий цикл](../../backend/src/asm/messaging/worker.py#L638) сообщает `iteration_unavailable`. Планировщик видит истёкшую аренду, [Ops](../../migrations/versions/0053_platform_ops_health.py#L129) показывает исчерпание попыток. [Контракт M3](M3_CONTRACT.md#L1148) уже предусматривает штатное завершение устаревшего хода. Отдельный случай [потери полномочий во время выполняющегося AI_GENERATE](../../tests/test_m4_delivery_postgres.py#L1027) остаётся в границах проверки C8. Результат STOP в R2 не пересматривается.

<a id="m11-3a-r1"></a>

## История · M11.3A-R1 · C3 · C8-M11.3A-01

**Результат для пилота.** Мастер забрал разговор, клиент прислал уточнение. При работающем ИИ сообщение видно в переписке, его обработка штатно завершена без зависшей аренды, обращения к модели и автоматического ответа. После явного Resume обрабатывается только свежий ввод клиента. Ошибка возникает на обычном тексте и блокирует [G1](#m11-3a-g1). Откладывать её до M12 нельзя.

**Старт.** Репозиторий `Elefesys/ai-service-manager`, ветка `c3/m11-3a-r1-human-turn-routing`. Ведущий C3. C2 отвечает за PostgreSQL в том же PR. Единственный родитель стартового коммита C0 — [main `0dbb5d2f08bda936bede87c2fd25dadbc39fae95`](https://github.com/Elefesys/ai-service-manager/commit/0dbb5d2f08bda936bede87c2fd25dadbc39fae95), дерево продукта `f8a138f61134fb3ce54c5667b8a4e0b481f52ea2`, схема `0062`, [push/main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/52067378431). Сверь шесть отличий. C0 обновил [реестр](../TASK_REGISTER.md#m11-current) и этот документ. [Отчёт](M11_3A_G1_ACCEPTANCE.md), [тест](../../tests/m11_3a_g1.py), [фикстуры](../../tests/m11_3a_g1_fixtures.py) и [Chromium](../../frontend/e2e/m11-3a-g1.mjs) совпадают побайтово с [коммитом C8](https://github.com/Elefesys/ai-service-manager/commit/90f876d7ed1a03827718fc956bd78d81b8ce32c3). Все шесть файлов оставь неизменными.

**Сначала воспроизведи.** Прочитай [AGENTS.md](../../AGENTS.md), [разбор C0](#m11-3a-failed), [отчёт C8](M11_3A_G1_ACCEPTANCE.md#L28), [Spec §5.12.1](../architecture/01_ARCHITECTURE_SPEC.md#L764), [ADR-026](../architecture/02_ARCHITECTURE_DECISIONS.md#L196), [ADR-180](../architecture/02_ARCHITECTURE_DECISIONS.md#L1176), [ADR-267](../architecture/02_ARCHITECTURE_DECISIONS.md#L1655), [M3 · режим на момент входа](M3_CONTRACT.md#L1079) и [M3 · границы обработки](M3_CONTRACT.md#L1148). Подготовь [стенд C8](M11_3A_G1_ACCEPTANCE.md#команды-и-стенд) в отдельной `asm_test`. PostgreSQL 18.6, Python 3.13, Node 24, собранный frontend, Chromium. На `0062` воспроизведи ошибку первой командой. На исправлении выполни обе.

```bash
python -m pytest -c pyproject.toml -xqs tests/m11_3a_g1.py --tb=short -k human_ingress_minimal
python -m pytest -c pyproject.toml -xqs tests/m11_3a_g1.py --tb=short
```

### Решение C0 и граница изменения

1. **C2.** Резервирую `migrations/versions/0063_human_turn_routing.py` поверх `0062`. У [захвата задания](../../migrations/versions/0008_conversation_turns.py#L802) уже есть Turn. В актуальной версии `platform.messaging_claim` передай воркеру признак входа HUMAN только для штатно захваченного `PROCESS_TURN / TEST_CONSUME` по связанному Turn. Используй его сохранённый [ingress_control_mode](../../migrations/versions/0009_conversation_control.py#L198), Workspace, подключение, ID, ревизию и согласованную границу активации. Только явный HUMAN даёт этот маршрут. Текущий режим разговора может уже измениться. Отсутствие квитанции, пустой fence или legacy NULL сами по себе ничего не разрешают.
2. **C3.** Используй закрытый [результат захвата](../../backend/src/asm/messaging/results.py#L200) и [разбор в MessagingDatabase](../../backend/src/asm/messaging/database.py#L496). Для такого задания обойди только [ветку ai.enqueue](../../backend/src/asm/messaging/worker.py#L204) и используй [штатный путь M3](../../backend/src/asm/messaging/worker.py#L258). Результат и освобождение аренды определяет PostgreSQL с проверкой действующего захвата, актуальности и повтора. На G1 с включённым Native Context уже существуют [проверка актуальности](../../migrations/versions/0013_native_context.py#L1918) и [завершение SUCCEEDED / STALE](../../migrations/versions/0013_native_context.py#L2027). Не присваивай успех в Python и не меняй режим или поколение разговора.
3. **Сохраняются решения M3 и M4.** Внутренний признак выбирает обработчик и не даёт прав на действие. Сохрани публичный контракт PROCESS_TURN, снимки, квитанции, SQL-сигнатуры, права и блокировки. Доступ runtime к таблицам не расширяй. Не запускай дополнительное тестовое потребление на обычном входе AI. Не отключай ИИ, не перехватывай общий `P2001 / NOT_ALLOWED` как успех. [Проверка допуска ИИ](../../migrations/versions/0014_ai_runtime.py#L191), `GUARDED_TEXT`, `ESCALATE_OWNER`, `AI_GENERATE` и отправки остаются прежними. Повторный Resume не оживляет старые Turns. Не правь прошлые задания или тестовые данные вручную.

### Критерии готовности

- **Два воспроизведения C8.** Минимальный и с перехватом команды проходят при включённом v9. Сверь конкретные ID входа, Turn, GROUP и TEST_CONSUME. Для каждого нового HUMAN-уточнения один GROUP и один TEST_CONSUME. Оба завершены с первой попытки, `completed_at` заполнено, ошибка, токен, воркер и аренда очищены. Ошибок цикла 0. Вызовов постановки задания ИИ, новых генераций, Vision, embeddings, коммерческих изменений, Outbox и отправок по этому уточнению 0. Переписка и исходная редакция контекста R1 сохранены. Отдельно сверь, что старый вызов `prepare_service_request` отклонён как `AI_STALE` без записи.
- **Регрессия с настоящим PostgreSQL.** Проверь начальный HUMAN, HUMAN после перехвата и отложенную обработку входа, принятого до Resume, когда управление уже вернулось ИИ. Сохрани режим и поколение при обработке, отдельно покажи повтор webhook и запуск нового воркера. На свежем входе после явного Resume положительный контроль должен дать один законный ход ИИ. Проверь отсутствие дублей. Потеря прав, устаревшие ревизия и захват, чужой Turn, legacy NULL и настоящий отказ допуска не должны превращаться в успешное действие. Сохрани прежние результаты при `OFF_UNUSED` и включённой сверке контекста.
- **Интеграция.** Прогони затронутые проверки [M3 Control](../../tests/test_m3_1_control_postgres.py#L832), [Native Context](../../tests/test_m3_1_native_context_postgres.py), [M4](../../tests/test_m4_delivery_postgres.py#L315), [команды Telegram](../../tests/test_m11_telegram_service_request_postgres.py#L81) и [согласия с Quote](../../tests/test_m11_accepted_quote_turn_postgres.py). Проверь чистую `0063`, обновление заполненной `0062` с ожидающим HUMAN-заданием, сохранность данных, истории, RLS, прав и проверок каталога. Не ослабляй проверки подмены или потери ответа.

### Разрешённые пути и CI

- Прикладные изменения только в `backend/src/asm/messaging/{worker.py,database.py,results.py}`, новой миграции `0063_human_turn_routing.py` и `tests/test_m11_human_turn_routing{,_postgres}.py`. Архитектуру, старые миграции, API, frontend, политику прав, AI runtime и фильтры Ops оставь без изменений.
- Только для новой ревизии и проверки каталога разрешены `backend/src/asm/{foundation.py,telegram/provisioning.py}`, `scripts/{native_context_db_catalog.py,m2_4_browser_fixture.py,prepare_telegram_egress.py,test_telegram_egress.sh}` и необходимые пути из `git grep -l -w 0062 0dbb5d2f08bda936bede87c2fd25dadbc39fae95 -- 'tests/*.py'`. В `tests/m11_a1.py` и `tests/m11_1b_fixtures.py` допустима лишь замена проверки текущей схемы `0062 → 0063`. Исторические проверки `0062` сохраняются.
- До открытия PR подготовь узкий допуск в `scripts/m4_runtime_db.py` и `tests/test_m4_runtime_db_runner.py`. Имитация PR этой ветки на старте даёт `POLZA_RUNTIME_EVENT_BRANCH`. По [примеру #105](../../scripts/m4_runtime_db.py#L3121) закрепи фактический номер PR, ветку, базу и дерево, SHA и дерево старта C0, его единственного родителя, шесть неизменных файлов, точный состав изменений и ревизию `0062 → 0063`. Ожидается #106, проверь номер перед открытием и после него. Локально проверь допуск `pull_request` и `push/main` с обоими родителями и точным деревом, отказы при подмене идентичности, состава, стартовых файлов или схемы. Сохрани прежние допуски, workflows, проверки и лимиты.
- Верни один Draft PR в `main`, точные head и дерево, доказательства до и после, команды, результаты миграций, регрессий и фактического GitHub Actions. При новом разрыве сообщи первый неверный переход C0. Не сливай PR. Только synthetic TEST. Реальные подключения, данные, магазин, оплачиваемые операции и production исключены.

Оба теста C8 останавливаются на обработке входящего в HUMAN. Даже 2/2 после R1 закрывают только воспроизведение. Полный G1 с ручным ответом, вторым перехватом и продолжением после Resume проверит C8 на точном кандидате по отдельному поручению C0 до слияния. G2 не начинай.

<a id="m11-3a-failed"></a>

## M11.3A · G1 · FAIL / BLOCKED на 0062 · решение C0 от 27.12.2026

**C8-M11.3A-01 — дефект продукта.** C0 принял [факты и воспроизведение C8](https://github.com/Elefesys/ai-service-manager/blob/90f876d7ed1a03827718fc956bd78d81b8ce32c3/docs/tasks/M11_3A_G1_ACCEPTANCE.md) по [исходному поручению](https://github.com/Elefesys/ai-service-manager/blob/28a54d18e2cbb30d775cd6a95d2c35d8e9951ee8/docs/tasks/M11_HANDOFF.md#m11-3a-g1). Ветка доказательств добавила к `28a54d18e2cbb30d775cd6a95d2c35d8e9951ee8` четыре файла. Дерево [коммита C8](https://github.com/Elefesys/ai-service-manager/commit/90f876d7ed1a03827718fc956bd78d81b8ce32c3) — `bb8cfd5bdf3263d6a7f2de5c7a5dc2cdfcaea0b5`. Продукт `0dbb5d2f08bda936bede87c2fd25dadbc39fae95`, схема `0062`. [Push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/52067378431) прошёл 12/12, включая `m4-runtime-db`.

В гонке C8 мастер перехватил диалог до применения `prepare_service_request`. PostgreSQL отклонил старую команду с `AI_STALE`. Заявок, броней, Outbox и отправок от неё 0. Смена режима видна на обеих ширинах. На следующем сообщении клиента в HUMAN процесс обработки оборвался. Минимальный сценарий C8 повторил ошибку без фото, генерации и гонки.

| Сравнение C0 на PostgreSQL 18.6, synthetic TEST | Наблюдение |
|---|---|
| [Неизменённый минимальный тест C8](../../tests/m11_3a_g1.py#L367) с v9 | `1 failed, 1 deselected` за 17,34 с. Сообщение `01a2b82b-7724-76c1-ae17-b80c98602913` принято. У Turn `01a2b82b-7726-7af5-9fad-4afbba47ca16` режим HUMAN, поколение 3, граница активации отсутствует. `GROUP` завершён. Одна попытка постановки ИИ дала `P2001 / NOT_ALLOWED` и `iteration_unavailable`. Задание `01a2b82b-7f5f-7c8d-ac8d-c6edbf56b100` осталось `RUNNING`, `completed_at=NULL`, аренда ещё действовала. Модель, Vision, сообщения и магазин не вызывались. |
| Диагностический контроль M3 | На свежем диалоге в отдельной копии теста изменён только аргумент `ai=worker.ai` на `ai=None` при [запуске цикла](../../tests/m11_3a_g1.py#L283). `1 passed, 1 deselected` за 17,44 с. Задание `01a2b82d-0152-7f09-aa2b-8d5743e54513` завершилось за первую попытку `SUCCEEDED / STALE` без аренды и ошибки. Попыток постановки ИИ 0. Это сравнение двух обработчиков. Отключение ИИ для приёмки или исправления запрещено. |

**Причина.** [Постановка TEST_CONSUME](../../migrations/versions/0011_escalations.py#L15) допустима и для HUMAN. [Воркер](../../backend/src/asm/messaging/worker.py#L204) при включённом runtime выбирает ИИ по шагу. [В объекте задания](../../backend/src/asm/messaging/results.py#L152) нет режима на момент входа. У HUMAN/g3 есть квитанция TAKEOVER. [Допуск ИИ](../../migrations/versions/0014_ai_runtime.py#L191) закономерно требует RESUME именно этого поколения. Исключение до создания `AI_GENERATE` [перехватывает общий цикл](../../backend/src/asm/messaging/worker.py#L641), а исходное задание остаётся захваченным. Для штатного HUMAN достаточно существующего пути M3.

**Отдельное наблюдение.** Старый `AI_GENERATE` в первом прогоне C8 завершён через [STOP](../../backend/src/asm/ai/runtime.py#L78) как `DEAD / DEPENDENCY_UNAVAILABLE`. Входящее HUMAN относится к другому заданию. [Регрессия M4](../../tests/test_m4_delivery_postgres.py#L1027) ожидает `DEAD` при потере полномочий во время генерации. [Ops](../../migrations/versions/0053_platform_ops_health.py#L129) учитывает такие задания. На повторной приёмке сверить видимость и последствия этого исхода отдельно. Решение о статусе старого запуска в R1 не меняется.

**Остались NOT RUN внутри G1.** Перехват до допуска `SEND_AI_TEXT`, ответ мастера, правка контекста, повторный Resume, свежий ход, повторы, рестарт и соответствующие экраны. В матрице G1 считается одним FAIL. Проверка G2 ещё не начиналась.

<a id="m11-3a-g1"></a>

## История · M11.3A · C8 · G1 · перехват диалога и явный Resume · [FAIL](#m11-3a-failed)

**Результат для пилота.** Мастер забирает разговор, отвечает клиенту и сам решает, когда вернуть управление ИИ. Задержавшийся воркер не должен ни изменить работу, ни отправить старый ответ. После возврата управления ИИ должен учитывать уточнения, сделанные во время разговора с мастером. Без этого клиент может получить противоречивые ответы или предложение по устаревшим данным. Проверка обязательна до Feature Freeze.

**Старт и зависимость.** [M11.2 принята](#m11-2g-accepted). Ветка `c8/m11-3a-g1-takeover-resume` в `Elefesys/ai-service-manager`. Единственный родитель стартового коммита C0 — [main `0dbb5d2f08bda936bede87c2fd25dadbc39fae95`](https://github.com/Elefesys/ai-service-manager/commit/0dbb5d2f08bda936bede87c2fd25dadbc39fae95), дерево продукта `f8a138f61134fb3ce54c5667b8a4e0b481f52ea2`, схема `0062`, [push/main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/52067378431). Сверь родителя, дерево и два отличия от продукта — [реестр](../TASK_REGISTER.md#m11-current) и этот документ. При расхождении сообщи C0.

Прочитай [AGENTS.md](../../AGENTS.md), [G1 в матрице](#journeys), [Spec §§5.12–5.12.1](../architecture/01_ARCHITECTURE_SPEC.md#L756), [§23.18 G](../architecture/01_ARCHITECTURE_SPEC.md#L4304), [MVP §§19–19.1](../architecture/06_MVP_SPEC.md#L482), [ADR-026](../architecture/02_ARCHITECTURE_DECISIONS.md#L196), [ADR-180](../architecture/02_ARCHITECTURE_DECISIONS.md#L1176), [ADR-267](../architecture/02_ARCHITECTURE_DECISIONS.md#L1655), [ограничения M4](../decisions/IMPL-004-m4-pilot-ai.md#L58) и [IMPL-011](../decisions/IMPL-011-m11-integration-freeze.md#L19).

### Две точки перехвата в одном сценарии G1

Используй изолированную `asm_test`, PostgreSQL 18.6, Python 3.13, Node 24, собранный frontend, Chromium, штатные OWNER API, webhook и воркеры. Проверь `alembic current`. Ориентиры — [стенд и запуск A1](M11_1A_R3_C8_ACCEPTANCE.md), [фабрика диалога](../../tests/m11_1b_fixtures.py#L116) и [явный начальный Resume](../../tests/m11_a1.py#L206). Подготовь только исходный бизнес, доступ, настройки, знания, прайс, расписание и подключения. Имитируй только внешние границы Telegram, модели, Vision, embeddings и хранилища. Запросы к магазину не нужны.

Проведи два независимых прогона от нового сообщения клиента. В каждом сохрани один диалог и его ID до конца. После первоначального Resume дождись настоящего задания ИИ. Используй управляемую паузу в имитаторе и отдельный запрос OWNER. Подтверди, что воркер уже получил задание и дошёл до нужной точки, затем дождись успешной фиксации `TAKEOVER → HUMAN` и только тогда отпусти воркер. До проверки его исхода не присылай другое сообщение, не меняй права, не дожидайся истечения аренды. Исключи случайный порядок по таймеру.

| Точка | До перехвата | После фиксации HUMAN |
|---|---|---|
| До бизнес-команды | Через фото с подписью и Vision получи допустимый `prepare_service_request` с источником из этого сообщения. Задержи [проверку прав перед применением](../../tests/test_m11_telegram_service_request_postgres.py#L81). Покажи валидность входа и результата модели. | Старый запуск не создаёт и не изменяет заявку, расчёт, предложение, заказ, удержание или визит. Клиент ничего от него не получает. Для контроля на свежем входе с правами AI покажи, что та же допустимая команда действительно исполняется один раз. Подойдёт успешный новый ход после Resume. |
| До отправки ответа | Пусть штатный ИИ подготовит обычный текстовый ответ. Зафиксируй ID сообщения, Outbox и взятого в работу `SEND_AI_TEXT`. Удержи [ответ Telegram о правах до begin_ai_send](../../backend/src/asm/messaging/worker.py#L410). | Проверь фактический исход старого задания, отсутствие разрешения на отправку и 0 вызовов `sendMessage` по старому тексту. Сверь [сохранённый ответ](../../tests/test_m4_delivery_postgres.py#L316), состояние доставки и видимый мастеру результат. Не считать подготовленный текст доставленным. |

Уже завершённые до перехвата действия сохраняются. Пауза [перед вызовом транспорта после получения разрешения](../../backend/src/asm/messaging/worker.py#L459) для G1 слишком поздняя. Потеря ответа после начала отправки относится к G2 и в это поручение не входит.

### Ответ мастера и продолжение в том же диалоге

1. **В режиме HUMAN** проведи уточнение клиента и [ручной ответ OWNER](../../tests/test_m3_1_control_api_postgres.py#L100) через штатную переписку и воркер. Проверь приём входящего сообщения, авторство и ровно одну передачу текста мастера нужному собеседнику. Входящие и ручной ответ не возвращают режим AI. Автоматических сообщений и изменений заявки или брони от ИИ в HUMAN — 0.
2. **Обнови факты и верни управление явно.** Примени штатную [сверку контекста и отдельный Resume](../../frontend/e2e/conversation-control.spec.ts#L158). Используй различимые синтетические значения до и после уточнения. Проверь, что сохранение контекста само по себе оставляет HUMAN. Сопоставь поколение управления, версию контекста и квитанции до перехвата, в HUMAN и после Resume. Не обходи проверку актуальности истории.
3. **Дай новый вход клиента.** На первом новом запуске свяжи Turn и AIRun с новым поколением и квитанцией Resume. В [фактическом запросе к модели](../../backend/src/asm/ai/context.py#L110) проверь последнюю подтверждённую редакцию, сообщение мастера и уточнение клиента с правильным авторством. Старый факт не должен использоваться как действующий. Докажи по результату и счётчикам один допустимый новый ответ или действие. Не зачитывай заранее выбранный ответ имитатора без проверки его входа.
4. **Повторы и рестарт.** Повтори исходные входящие с теми же ID и команды с теми же ключами и телами. Запусти новый воркер с новым пулом. Сверь текущий режим, историю, ревизии, очередь, Outbox, разрешения, попытки, вызовы модели и фактические отправки. Убедись, что старые задания не ожили, поколение не откатилось и вторых эффектов нет. Покажи конечные статусы и причины отказов отдельно от фактов доставки.
5. **Кабинет.** Сопоставь OWNER API и Chromium 1280×720 и 393×727 в том же диалоге, включая перезагрузку. Покажи HUMAN, ручной ответ, возврат к AI и результат нового хода. Управляющие действия достаточно выполнить на одной ширине, на второй сверить состояние без повторного действия.

### Что вернуть C0

Разрешены только `tests/m11_3a_g1.py`, при необходимости `tests/m11_3a_g1_fixtures.py`, `frontend/e2e/m11-3a-g1.mjs` и `docs/tasks/M11_3A_G1_ACCEPTANCE.md`. Оставь воспроизводимую подготовку стенда и команду

```bash
python -m pytest -c pyproject.toml -xqs tests/m11_3a_g1.py --tb=short
```

Верни один коммит и ссылку на отчёт, SHA и деревья продукта и доказательств, версии, команду, вывод по G1 и каждому месту перехвата. Для каждого прогона приведи порядок событий, цепочку ID, состояния и счётчики до и после, обе ширины. При первом разрыве воспроизведи его адресно, укажи первый неверный переход, класс ошибки, причину или недостающий факт, ответственного и оставшиеся NOT RUN. Статусы — PASS / FAIL / BLOCKED / NOT RUN.

SQL для проверки только на чтение. Не подставляй Turn, заявку, состояние управления, квитанцию, готовую отправку или результат приложения. Не меняй очередь, сроки, код, старые сценарии, реестр, поручение, миграции и CI. Секреты и полные запросы не сохраняй. Только synthetic TEST. Реальные подключения, данные, платные операции и production исключены. Это ветка доказательств. Для PR из неё ожидается `POLZA_RUNTIME_EVENT_BRANCH` в `m4-runtime-db`. PR и слияние не нужны. Исправление продукта и следующие строки матрицы не начинай.

<a id="m11-2g-accepted"></a>

## M11.2G · K1 и K2 · PASS · решение C0 от 27.12.2026

C0 принял [независимый отчёт C8](https://github.com/Elefesys/ai-service-manager/blob/99d6f0eb6e47d0e181c01e5ca080d8ed060a949e/docs/tasks/M11_2G_K_ACCEPTANCE.md) по [поручению K1/K2](https://github.com/Elefesys/ai-service-manager/blob/2617cebc4174b0123ab5ba043cc701b0960d4fdb/docs/tasks/M11_HANDOFF.md#m11-2g-k1-k2). Проверен [main `0dbb5d2f08bda936bede87c2fd25dadbc39fae95`](https://github.com/Elefesys/ai-service-manager/commit/0dbb5d2f08bda936bede87c2fd25dadbc39fae95) после #105, дерево `f8a138f61134fb3ce54c5667b8a4e0b481f52ea2`, схема `0062`. [Push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/52067378431) прошёл 12/12. Ветка доказательств от старта `2617cebc4174b0123ab5ba043cc701b0960d4fdb` добавила четыре файла. Дерево [коммита C8](https://github.com/Elefesys/ai-service-manager/commit/99d6f0eb6e47d0e181c01e5ca080d8ed060a949e) — `5341ec13958f8e831ddb93201b07183c4ac44f8e`. C0 сверил предков, состав, [сценарий](https://github.com/Elefesys/ai-service-manager/blob/99d6f0eb6e47d0e181c01e5ca080d8ed060a949e/tests/m11_2g_k.py), [фикстуры](https://github.com/Elefesys/ai-service-manager/blob/99d6f0eb6e47d0e181c01e5ca080d8ed060a949e/tests/m11_2g_k_fixtures.py) и [проверки кабинета](https://github.com/Elefesys/ai-service-manager/blob/99d6f0eb6e47d0e181c01e5ca080d8ed060a949e/frontend/e2e/m11-2g-k.mjs). Продукт и CI не менялись.

| Проверка C8 на PostgreSQL 18.6 | Результат в synthetic TEST |
|---|---|
| K1 · два чека | Предоплата 500 ₽ при действующем визите и отдельно одобренный возврат 500 ₽ после отмены. Для каждого чека пройдены ожидание, ошибка, видимая просрочка, регистрация и передача. Сроки рассчитаны от захвата платежа и от нижней границы подтверждённого интервала возврата. Пять несовместимых доказательств отклонены с 409 `EVIDENCE_MISMATCH` без изменения истории. После регистрации задача оставалась до передачи. Сохранены автор и время каждого действия. |
| K1 · ответ магазина потерян | Отдельный возврат перешёл в `UNKNOWN` с резервом 500 ₽. После уведомления один GET подтвердил успех, резерв снят. Время исполнения неизвестно. Для возврата осталась одна задача `REVIEW / HISTORICAL_OPERATION_TIME_UNKNOWN` без профиля, срока и просрочки. Обязанность по предоплате сохранилась отдельно. |
| K2 · повторы и перезапуск | В каждой цепочке по одному POST на оплату и возврат, два движения и две связанные обязанности. Повтор команд и уведомлений с новым воркером сохранил ID и историю. Отменённый визит остался в истории, активных визитов 0. Повторных денежных эффектов и отправок 0. OWNER API и Chromium 1280×720 и 393×727 совпали, в том числе после перезагрузки. |

**M11.2 · INTEGRATED / VERIFIED по этапам в synthetic TEST.** Все восемь вариантов приняты. [D1](#m11-2a-accepted) проверен на `09e7e2c`, [D2](#m11-2b-integrated), [E1](#m11-2c-accepted) и [E2](#m11-2d-accepted) на `f1e18fd8`, [F1](#m11-2e-integrated), [F2](#m11-2f-accepted), K1 и K2 на `0dbb5d2f`. Для M11.5 остаётся проверка на одном кандидате. Профиль `MANUAL_OWNER` и тестовые доказательства не подтверждают `FISCALIZATION_READY` первого бизнеса. Настоящий магазин [#81](https://github.com/Elefesys/ai-service-manager/issues/81) остаётся DEFERRED / NOT RUN.

<a id="m11-2g-k1-k2"></a>

## История · M11.2G · C8 · чеки на предоплату и возврат · [PASS](#m11-2g-accepted)

**Результат для пилота.** Мастер находит в Action Center исходную работу, видит ошибку и просрочку чека, подтверждает регистрацию и отдельно передачу клиенту. Ошибка чека не меняет деньги или запись. После повтора не появляется вторая обязанность. Это одна проверка с отдельными выводами по [K1 и K2](#journeys) на тех же событиях. Она обязательна до Feature Freeze.

**Старт.** Репозиторий `Elefesys/ai-service-manager`. Ветка `c8/m11-2g-k1-k2-fiscal-receipts`. Единственный родитель стартового коммита C0 — [main `0dbb5d2f08bda936bede87c2fd25dadbc39fae95`](https://github.com/Elefesys/ai-service-manager/commit/0dbb5d2f08bda936bede87c2fd25dadbc39fae95), дерево продукта `f8a138f61134fb3ce54c5667b8a4e0b481f52ea2`, схема `0062`, [push/main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/52067378431). Сверь родителя, дерево и шесть отличий. C0 обновил [реестр](../TASK_REGISTER.md#m11-current) и этот документ. Четыре пути F2 совпадают побайтово с [коммитом C8 `6c86fccb3da50b75c9902f4c2128d10cb5132861`](https://github.com/Elefesys/ai-service-manager/commit/6c86fccb3da50b75c9902f4c2128d10cb5132861) — [отчёт](https://github.com/Elefesys/ai-service-manager/blob/6c86fccb3da50b75c9902f4c2128d10cb5132861/docs/tasks/M11_2F_F2_ACCEPTANCE.md), [сценарий](https://github.com/Elefesys/ai-service-manager/blob/6c86fccb3da50b75c9902f4c2128d10cb5132861/tests/m11_2f_f2.py), [фикстуры](https://github.com/Elefesys/ai-service-manager/blob/6c86fccb3da50b75c9902f4c2128d10cb5132861/tests/m11_2f_f2_fixtures.py) и [Chromium](https://github.com/Elefesys/ai-service-manager/blob/6c86fccb3da50b75c9902f4c2128d10cb5132861/frontend/e2e/m11-2f-f2.mjs). При расхождении сообщи C0.

**Зависимости.** Прочитай [AGENTS.md](../../AGENTS.md), [итог F2](#m11-2f-accepted), [Spec §26.8](../architecture/01_ARCHITECTURE_SPEC.md#L5237), [ADR-245/246](../architecture/02_ARCHITECTURE_DECISIONS.md#L1527), [ADR-090](../architecture/02_ARCHITECTURE_DECISIONS.md#L630), [MVP §11.1](../architecture/06_MVP_SPEC.md#L271), [§19.1](../architecture/06_MVP_SPEC.md#L496), [решение M8](../decisions/IMPL-008-m8-pilot-payments.md#L13), [проверки P7](M8_HANDOFF.md#m8-3) и [правило единого кандидата](../decisions/IMPL-011-m11-integration-freeze.md#L19).

### Стенд и границы

Используй [стенд F2](https://github.com/Elefesys/ai-service-manager/blob/6c86fccb3da50b75c9902f4c2128d10cb5132861/docs/tasks/M11_2F_F2_ACCEPTANCE.md#воспроизведение) с отдельной `asm_test`, PostgreSQL 18.6, UTF-8 / en_US.UTF-8 / UTC, vector 0.8.6, btree_gist 1.8, Python 3.13, Node 24, собранным frontend и Chromium. Проверь `alembic current`. Приложение, воркеры и OWNER API штатные. Telegram, AI/Vision, embeddings, хранилище, магазин и подтверждения чека синтетические.

- Подготовь только исходный бизнес, знания, цены, расписание, доступ, подключения, политики и [профиль TEST](../../tests/m8_fiscal_fixtures.py#L11) `MANUAL_OWNER` с ответственным, разными сроками и `requires_delivery=true`. Для просрочки используй короткие допустимые интервалы профиля и [общие часы PostgreSQL и Python](../../tests/m11_a1_fixtures.py#L168). Зафиксируй оба времени до и после границы. Не исправляй `due_at`, `available_at`, статусы и время событий в БД.
- Сверяй SQL только чтением. Для имитации внешнего доказательства разрешён штатный [issue_fiscal_evidence](../../tests/m8_fiscal_fixtures.py#L55) только по уже созданной продуктом обязанности, отдельно для `REGISTRATION` и `DELIVERY`. Он сохраняет проверочный хеш. Регистрация и передача выполняются командами OWNER. Не подставляй деньги, визит, обязанность, готовый результат или ответ приложения. Не выводи токены доказательств, их хеши, ссылки оплаты, секреты и полные запросы.

### Основной прогон на одной работе

1. **Предоплата.** От нового текста, Resume и фото пройди [путь до оплаченного визита](../../tests/m11_2e_f1.py#L62) через предложение 4 000 ₽ за 65 минут, оба доставленных кода, одно удержание, ссылку и 500 ₽. Сверь проверочный GET, одно движение, один `CONFIRMED`, одну занятую Allocation, одно подтверждение, одну `PREPAYMENT / REQUIRED` и одну задачу мастера. Для этой обязанности выполни все проверки ниже при действующем визите.
2. **Возврат.** В той же работе мастер [отменяет визит и отдельно разрешает возврат 500 ₽](https://github.com/Elefesys/ai-service-manager/blob/6c86fccb3da50b75c9902f4c2128d10cb5132861/tests/m11_2f_f2.py#L510). До отдельного решения возвратов 0. После подтверждения магазином через воркер — одно отдельное движение и одна `REFUND / REQUIRED` на 500 ₽. Сверь связь с обоими движениями и исходной обязанностью. Проверки ниже выполни и для возврата, когда визит уже в истории. Не запускай повторную приёмку F2 целиком. Используй нужные шаги и снимай актуальное состояние после команд по чеку.

| Строка | Что доказать для каждого из двух чеков |
|---|---|
| K1 · срок | Сверь ответственного, профиль, сумму, вид операции и [источник срока](../../migrations/versions/0043_fiscal_receipt_obligations.py#L194). У поступления это `provider_captured_at`, у немедленного успешного возврата при неизменном профиле — нижняя граница подтверждённого интервала исполнения. |
| K1 · ожидание и ошибка | Владелец переводит `REQUIRED → WAITING → FAILED` с тестовой причиной. Покажи состояние до срока и видимую просрочку после него. В Action Center по этой обязанности ровно одна задача с прежним ID. Из неё мастер открывает нужные работу, поступление и чек. |
| K1 · доказательства | [REGISTER и DELIVER](../../migrations/versions/0043_fiscal_receipt_obligations.py#L414) проверяются раздельно. Чужое для операции или этапа доказательство даёт [409 EVIDENCE_MISMATCH](../../tests/test_m8_fiscal_owner_postgres.py#L145) без перехода. Правильное подтверждение переводит в `REGISTERED` с автором и временем. До передачи задача остаётся. После отдельного `DELIVERED` задача закрывается, в истории сохранены оба факта. |
| K2 · неизменность | При ошибке и после успеха повтори соответствующие уведомления магазина и команды с исходными ключами, запусти новый воркер. Сравни ID, сроки, состояния, историю и счётчики до и после. Число обязанностей по каждому движению остаётся 1. Ошибка и повтор не меняют деньги, визит, занятость или результат доставки. После возврата отменённый визит не восстанавливается. За основную цепочку один checkout POST и один refund POST. Дополнительных денежных и внешних эффектов 0. |

**Кабинет.** Сопоставь OWNER API с [Chromium](../../frontend/e2e/fiscal-receipts.spec.ts#L246) при 1280×720 и 393×727, включая перезагрузку. Команды на одной ширине, на второй та же работа. Проверь переход из Action Center к точной обязанности, отображение срока, ошибки, просрочки, регистрации, передачи и исчезновение только завершённой задачи. Подтверждение в TEST фиксирует результат синтетической процедуры. Реальные документы клиентам не отправляй.

### Контроль K1 при неизвестном времени возврата

На отдельных свежих данных того же продукта повтори путь до решения OWNER. [Имитатор](../../tests/m8_refund_fixtures.py#L36) исполнил возврат, ответ на POST потерян. Покажи `UNKNOWN` и резерв. После `refund.succeeded` [штатная сверка](../../backend/src/asm/client_payments/reconciliation.py#L50) подтверждает успех через GET без надёжного времени исполнения. Не используй время создания объекта или наблюдения как время исполнения. Ориентир — [проверка M8](../../tests/test_m8_fiscal_postgres.py#L350) без прямых изменений очереди.

Деньги учтены ровно один раз. В OWNER API и у мастера одна задача о необходимости проверить время возврата, `REVIEW / HISTORICAL_OPERATION_TIME_UNKNOWN`, без придуманного профиля, срока и просрочки. Повтор и рестарт не создают новую обязанность или второй POST. Сохрани этот набор ID и счётчиков отдельно от основного.

**Разрешены только** `tests/m11_2g_k.py`, при необходимости `tests/m11_2g_k_fixtures.py`, `frontend/e2e/m11-2g-k.mjs` и `docs/tasks/M11_2G_K_ACCEPTANCE.md`. Оставь воспроизводимую команду

```bash
python -m pytest -c pyproject.toml -xqs tests/m11_2g_k.py --tb=short
```

**Верни C0** один коммит и ссылку на отчёт. Отдельно укажи K1 и K2, PASS / FAIL / BLOCKED / NOT RUN, SHA и деревья продукта и доказательств, версии, команды, цепочки ID, часы, счётчики и обе ширины. При первом разрыве воспроизведи его адресно, укажи первый неверный переход, класс ошибки, причину или недостающий факт, ответственного и оставшиеся NOT RUN. Продукт не исправляй. Старые тесты, отчёты, реестр, поручение, миграции и CI не меняй. Ветка только для доказательств. Для отдельного PR ожидается `POLZA_RUNTIME_EVENT_BRANCH` в `m4-runtime-db`. PR и слияние не нужны.

Только synthetic TEST. Положительный результат не закрывает `FISCALIZATION_READY` первого бизнеса. Реальные документы, подключения, данные, магазин [#81](https://github.com/Elefesys/ai-service-manager/issues/81), оплачиваемые операции и production исключены. M11.3 не начинай.

<a id="m11-2f-accepted"></a>

## M11.2F · F2 · PASS · решение C0 от 27.12.2026

C0 принял [отчёт C8](https://github.com/Elefesys/ai-service-manager/blob/6c86fccb3da50b75c9902f4c2128d10cb5132861/docs/tasks/M11_2F_F2_ACCEPTANCE.md) по [поручению F2](https://github.com/Elefesys/ai-service-manager/blob/c29a29b60d591d83aae38276bbeb61ed65de51c1/docs/tasks/M11_HANDOFF.md#m11-2f-f2). Проверен [main `0dbb5d2f08bda936bede87c2fd25dadbc39fae95`](https://github.com/Elefesys/ai-service-manager/commit/0dbb5d2f08bda936bede87c2fd25dadbc39fae95), дерево `f8a138f61134fb3ce54c5667b8a4e0b481f52ea2`, схема `0062`. [Push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/52067378431) остаётся 12/12. C0 сверил предков, четыре добавленных файла, [сценарий](https://github.com/Elefesys/ai-service-manager/blob/6c86fccb3da50b75c9902f4c2128d10cb5132861/tests/m11_2f_f2.py), [фикстуры](https://github.com/Elefesys/ai-service-manager/blob/6c86fccb3da50b75c9902f4c2128d10cb5132861/tests/m11_2f_f2_fixtures.py) и [проверки Chromium](https://github.com/Elefesys/ai-service-manager/blob/6c86fccb3da50b75c9902f4c2128d10cb5132861/frontend/e2e/m11-2f-f2.mjs). Продукт и CI не менялись.

| Замер C8 в одной цепочке за 32,94 с | Факт |
|---|---|
| Отмена | Мастер отменил оплаченный визит. В одной транзакции освобождена занятость 09:50–11:10, в истории остался визит с причиной и автором. Поиск снова предложил 10:00. После повтора и рестарта исходные 500 ₽ доступны, возвратов 0. |
| Решение OWNER | Зарезервированы 500 ₽. Повтор с тем же ключом дал тот же ID. Второй запрос с новым ключом отклонён с 409 `REFUND_BALANCE_INSUFFICIENT`. Проверка платежа и списка возвратов перед отправкой не изменила деньги. Один POST возврата дал одно отдельное движение 500 ₽. |
| Повторы и кабинет | Сохранились исходное поступление, возврат и две связанные обязанности `PREPAYMENT` и `REFUND` в `REQUIRED`. OWNER API и Chromium 1280×720 и 393×727 совпали, включая перезагрузку. В 09:30 прежняя цель пропущена с `CANCELLED`, задание `SUCCEEDED`. Напоминания 0 → 0 → 0, инцидентов Ops 0. |

Регистрация чеков в F2 не выполнялась. Входящие события и перезапуск проверены для двух возникших обязанностей. Проверка поведения при ошибке чека и закрытия задачи мастером относится к [K1/K2](#m11-2g-k1-k2).

<a id="m11-2f-f2"></a>

## История · M11.2F · F2 · C8 · отмена оплаченного визита · [PASS](#m11-2f-accepted)

**Результат для пилота.** Мастер отменяет визит. Время освобождается, клиент не получает напоминание. В истории остаются причина отмены и поступление 500 ₽. Деньги возвращаются только после отдельного решения мастера и ровно один раз. Ошибка здесь может лишить мастера денег или привести клиента на отменённый визит. [F2](#journeys) обязателен до Feature Freeze.

**Старт.** Репозиторий `Elefesys/ai-service-manager`, ветка доказательств `c8/m11-2f-f2-cancel-owner-refund`. Единственный родитель стартового коммита C0 — [main `0dbb5d2f08bda936bede87c2fd25dadbc39fae95`](https://github.com/Elefesys/ai-service-manager/commit/0dbb5d2f08bda936bede87c2fd25dadbc39fae95) после #105. Дерево продукта `f8a138f61134fb3ce54c5667b8a4e0b481f52ea2`, схема `0062`, [push/main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/52067378431). Сверь родителя, дерево и два отличия старта от продукта — [реестр](../TASK_REGISTER.md#m11-current) и этот документ. При расхождении сообщи C0.

**Зависимости.** Прочитай [AGENTS.md](../../AGENTS.md), [итог F1](#m11-2e-integrated), [GJ-F](../architecture/06_MVP_SPEC.md#L479), [MVP §§19.1–20](../architecture/06_MVP_SPEC.md#L496), [Spec §23.18 F](../architecture/01_ARCHITECTURE_SPEC.md#L4301), [§§13.6–13.8](../architecture/01_ARCHITECTURE_SPEC.md#L2261), [§13.12](../architecture/01_ARCHITECTURE_SPEC.md#L2324), [§14.4](../architecture/01_ARCHITECTURE_SPEC.md#L2363), [ADR-087–090](../architecture/02_ARCHITECTURE_DECISIONS.md#L615), [094–095](../architecture/02_ARCHITECTURE_DECISIONS.md#L650), [273](../architecture/02_ARCHITECTURE_DECISIONS.md#L1697), [IMPL-007](../decisions/IMPL-007-m7-pilot-scheduling.md#L25), [IMPL-008](../decisions/IMPL-008-m8-pilot-payments.md#L18) и [решение о штатном пропуске](../decisions/IMPL-011-m11-integration-freeze.md#m11-cancelled-reminder).

### Один непрерывный F2 на новых данных

Отдельная `asm_test`, PostgreSQL 18.6, UTF-8 / en_US.UTF-8 / UTC, vector 0.8.6, btree_gist 1.8. Python 3.13, Node 24, собранный frontend, Chromium. [Подготовка стенда](M11_2E_F1_ACCEPTANCE.md#стенд-и-запуск) и [запуск на 0062 с общими часами](https://github.com/Elefesys/ai-service-manager/blob/ace4552e066e891df99bbfc240791c3ca4f35b04/docs/tasks/M11_2E_F1_R1_ACCEPTANCE.md#воспроизведение-и-часы). Проверь `alembic current`. Приложение, воркеры, адаптер магазина, OWNER API и браузер штатные. Telegram, AI/Vision, embeddings, хранилище и магазин синтетические. Разрешена подготовка только исходных настроек бизнеса, знаний, цен, расписания, политик, доступов и подключений. При сверке SQL только чтение.

1. **Оплаченный визит.** Переиспользуй [начало F1 до переноса](../../tests/m11_2e_f1.py#L62) и [утреннее расписание](../../tests/m11_2e_f1_fixtures.py#L65). Новый текст, Resume и фото → Vision и знания → заявка с источниками → оценка → доставленное предложение 4 000 ₽ за 65 минут → согласие по коду → заказ и сеанс → выбор 10:00 следующего дня из доставленных вариантов → удержание, ссылка и своевременная предоплата 500 ₽. После webhook и одного проверочного GET сверь одно поступление, одну обязанность `PREPAYMENT / REQUIRED`, один визит 10:00–11:05, занятость 09:50–11:10, одно доставленное подтверждение и ожидающую цель на 09:30 МСК. С самого начала используй один имитатор магазина с поддержкой возвратов, например [RefundWire](../../tests/m8_refund_fixtures.py#L13) на месте [транспорта F1](../../tests/m11_1b_fixtures.py#L121). У него должен сохраниться тот же объект платежа.
2. **Только отмена.** В Chromium от лица OWNER [отмени текущий визит с причиной](../../frontend/e2e/intake-duration.spec.ts#L2773). Ожидается HTTP 200 `CANCELLED`. В [одной транзакции](../../migrations/versions/0035_scheduling_reschedule_cancel.py#L232) освобождена исходная Allocation с причиной `RELEASED`, в истории сохранены тот же Appointment, автор, причина, время и сеанс. В календаре активных записей по этой работе 0, преемника нет. Штатным поиском покажи, что 10:00 снова доступно с обоими буферами. Не создавай второй визит.
3. **До решения о деньгах.** Сними состояние сразу после отмены и после повтора той же команды с прежним ключом и перезапуска воркера. Сверь исходную квитанцию, историю и ID. Получено 500 ₽, возвращено и зарезервировано 0 ₽, доступно для возврата 500 ₽. Нет намерения возврата, POST возврата, второго движения или обязанности на возврат. Прежняя предоплата и её фискальная обязанность сохранены. Повтор уведомления об оплате не возвращает визит в календарь и не отправляет подтверждение повторно.
4. **Отдельное решение OWNER.** В Chromium мастер открывает ту же работу, [выбирает исходное онлайн-поступление](../../frontend/src/ManualPayment.tsx#L83), указывает 500 ₽ и причину, явно подтверждает возврат. Сними состояние до запуска воркера. [Команда](../../tests/test_m8_refund_postgres.py#L157) даёт одно намерение и резерв 500 ₽. Подтверждённого возврата ещё нет. Повтор с тем же ключом возвращает исходный ID. Пока вся сумма в резерве, отдельный запрос с новым ключом сверх доступного остатка должен получить [409 REFUND_BALANCE_INSUFFICIENT](../../tests/test_m8_refund_postgres.py#L314) без второго намерения и внешнего вызова.
5. **Исполнение и повтор.** Через [штатный воркер](../../tests/test_m8_refund_postgres.py#L378) и имитатор с немедленным `succeeded` проведи один POST возврата по исходному provider payment ID. Проверь каждую стадию отдельно. История сохраняет поступление 500 ₽ и отдельное движение возврата 500 ₽. Итог у исходного поступления — возвращено 500 ₽, в резерве и доступно 0 ₽. Сверь [две связанные обязанности](../../tests/test_m8_fiscal_postgres.py#L307), по одной `PREPAYMENT` и `REFUND`. Повтори команду, уведомления оплаты и `refund.succeeded`, запусти новый воркер и обработай доступные задания. Сверь те же ID, отсутствие дублей и восстановленного визита. За всю цепочку один checkout POST и один refund POST. Считай GET платежа, списка возвратов и отдельного возврата раздельно. Чтение у провайдера не должно создавать новых денежных эффектов. У [имитатора](../../tests/m8_refund_fixtures.py#L36) отдельные счётчики `refund_posts` и `refund_lists`. Регистрация чеков и варианты K1/K2 остаются за пределами F2.
6. **Кабинет и срок.** В Chromium 1280×720 и 393×727 сравни календарь, историю и работу с OWNER API до отмены, после неё и после возврата, включая перезагрузку. Команды выполни на одной ширине, на второй открой ту же работу. Затем доведи [общие часы PostgreSQL и Python](../../tests/m11_a1_fixtures.py#L168) до исходного срока 09:30 при доступном маршруте и открытом окне Telegram. Сохрани реальные замеры обоих часов. Не меняй данные входящего, `due_at`, `available_at`, права и лимиты. Проверь [обработку старой цели](../../tests/m11_2e_f1.py#L399) и рестарт. Ожидаются `skip_reason=CANCELLED`, прежний Job `SUCCEEDED` за одну обработку, ошибка NULL, сроки прежние, 0 Message, Outbox и отправок по этой цели. До срока, после него и после повтора напоминаний **0 → 0 → 0**. В отдельной сессии Ops по тому же Workspace проверь `has_dead_jobs=false` и `jobs.dead.count=0`. Новых подтверждений, записей, денежных эффектов, утечек и `DEAD` нет.

**Разрешены только** `tests/m11_2f_f2.py`, при необходимости `tests/m11_2f_f2_fixtures.py`, `frontend/e2e/m11-2f-f2.mjs` и `docs/tasks/M11_2F_F2_ACCEPTANCE.md`. Сохрани подготовку и воспроизводимую команду

```bash
python -m pytest -c pyproject.toml -xqs tests/m11_2f_f2.py --tb=short
```

**Верни C0** один коммит и ссылку на отчёт, PASS / FAIL / BLOCKED, отдельно SHA и деревья продукта и доказательств, версии, команду, ID одной цепочки, состояние и счётчики по шагам и результаты на обеих ширинах. При первом разрыве воспроизведи его адресно, укажи ожидание, факт, причину или недостающий факт, класс ошибки, ответственного и оставшиеся NOT RUN. Не подменяй данные, результаты API или промежуточные состояния. Не правь продукт, прошлые тесты, миграции, CI, реестр и этот документ. Для ветки доказательств отдельный PR отклоняется `m4-runtime-db` с `POLZA_RUNTIME_EVENT_BRANCH`. PR и слияние не нужны.

Только synthetic TEST. Live Telegram, реальные AI, настоящий магазин [#81](https://github.com/Elefesys/ai-service-manager/issues/81), реальные данные, платежи и production исключены. Не публикуй секреты, ссылки оплаты и полные запросы.

<a id="m11-2e-integrated"></a>

## M11.2E · F1 · INTEGRATED / VERIFIED · решение C0 от 27.12.2026

C0 принял [независимый отчёт C8](https://github.com/Elefesys/ai-service-manager/blob/ace4552e066e891df99bbfc240791c3ca4f35b04/docs/tasks/M11_2E_F1_R1_ACCEPTANCE.md) по [поручению R1](https://github.com/Elefesys/ai-service-manager/blob/321f0d26dcba1341bd277ec456c941d01e4c8423/docs/tasks/M11_HANDOFF.md#m11-2e-r1-c8). [Первоначальный дефект](#m11-2e-failed) `C8-M11.2E-01` закрыт на `0062` в synthetic TEST. [Условие успешного пропуска](../decisions/IMPL-011-m11-integration-freeze.md#m11-cancelled-reminder) действует только для доказанной отмены до начала отправки.

- **Одна работа.** C8 прошёл [F1](../../tests/m11_2e_f1.py) от сообщения и фотографии до повторов за 36,92 с. Блок 11:15–11:30 дал 409. После снятия блока старый ключ вернул тот же 409. Новая команда дала 200. В одной транзакции визит на 10:00 остался в истории, на 10:30–11:35 подтверждён один новый визит. Сохранились движение 500 ₽ и одна обязанность `PREPAYMENT / REQUIRED`. OWNER API и Chromium 1280×720 и 393×727 совпали до и после перезагрузки.
- **Два срока.** В 09:30 МСК у исходной цели `skip_reason=CANCELLED`, у задания `SUCCEEDED` без ошибки и изменения срока. Отправок и инцидентов Ops 0. В 10:00 в тот же чат доставлено одно напоминание на 10:30. Повторы и новый воркер сохранили ID и счётчик 0 → 0 → 1 → 1. В отдельном контроле настоящий `DEAD` виден оператору. Пройдены 6/6 проверок PostgreSQL, сверка каталога и 28 проверок допуска. C8 менял только отчёт в своей ветке.
- **Интеграция [#105](https://github.com/Elefesys/ai-service-manager/pull/105).** У [main `0dbb5d2f08bda936bede87c2fd25dadbc39fae95`](https://github.com/Elefesys/ai-service-manager/commit/0dbb5d2f08bda936bede87c2fd25dadbc39fae95) два родителя в порядке `f1e18fd877406f07f3c1fe0ed9880d6d5591da86` и [`ba534794b76ebcc178d52abf2dd880182e77f904`](https://github.com/Elefesys/ai-service-manager/commit/ba534794b76ebcc178d52abf2dd880182e77f904). Дерево кандидата, [проверочного слияния](https://github.com/Elefesys/ai-service-manager/commit/04c539d5f619cbc681df14d04f97c4e05eac1956) и main одно — `f8a138f61134fb3ce54c5667b8a4e0b481f52ea2`. [CI PR](https://github.com/Elefesys/ai-service-manager/actions/runs/52002607775) и отдельный [push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/52067378431) прошли по 12/12. C0 сверил SHA-256 четырёх архивов main и восстановил то же Git-дерево из архива Foundation.

| Проверка push/main | Результат |
|---|---|
| [m4-runtime-db](https://github.com/Elefesys/ai-service-manager/actions/runs/52067378431/artifacts/17959149679) | Допуск `push` с исходной базой и head. 160/160, платных вызовов 0. Каталог `0062`, 613 функций и 128 таблиц. |
| [Foundation](https://github.com/Elefesys/ai-service-manager/actions/runs/52067378431/artifacts/17967739812) | 5 944 unit и 1 696 PostgreSQL прошли. |
| [Native Context](https://github.com/Elefesys/ai-service-manager/actions/runs/52067378431/artifacts/17959552942) | 112/112 PostgreSQL, `refs/heads/main` и дерево совпали. |
| [Browser](https://github.com/Elefesys/ai-service-manager/actions/runs/52067378431/artifacts/17961167098) | 114 успешных запусков, 44 пропуска, 0 падений. Этап browser-tests занял 2 767 из 3 600 с. Обе ширины F1 проверены отдельно C8. |

C8 синхронизировал часы PostgreSQL и Python с начальным сдвигом +14 400 с. Это не устанавливает причину двух прежних тайм-аутов соединений у C2. Причина старого сбоя M10 `booking-select` также остаётся неизвестной. Подтверждён F1 на данном дереве. До Feature Freeze нужен весь набор на одном итоговом кандидате.

<a id="m11-2e-r1"></a>

## История · M11.2E-R1 · C2 · C8-M11.2E-01 · [закрыто](#m11-2e-integrated)

**Результат для пилота.** После переноса или явной отмены визита клиент не получает устаревшее напоминание, оператор не видит ошибку из-за штатного пропуска. Настоящие сбои должны оставаться видимыми. Иначе после каждого такого переноса оператору придётся разбирать ложный инцидент. [Первоначальный FAIL](#m11-2e-failed) стал основанием для R1.

**Старт.** Репозиторий `Elefesys/ai-service-manager`, ветка `c2/m11-2e-r1-cancelled-reminder`. Единственный родитель стартового коммита C0 — [main `f1e18fd877406f07f3c1fe0ed9880d6d5591da86`](https://github.com/Elefesys/ai-service-manager/commit/f1e18fd877406f07f3c1fe0ed9880d6d5591da86), дерево продукта `cc55d002dda4466ddb3a43b4172a97de540dc807`. [Push/main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/51886000061), схема `0061`. Сверь семь путей старта с main. Это [реестр](../TASK_REGISTER.md#m11-current), этот документ, IMPL-011 и четыре файла F1. Отчёт, вспомогательный Python-файл и сценарий Chromium совпадают с [коммитом C8](https://github.com/Elefesys/ai-service-manager/commit/c44ffddfe65e233cf653235cbeb3630cfd7372a7). [Основной тест](../../tests/m11_2e_f1.py) содержит [дополнение C0](#m11-2e-failed). Все семь путей закреплены за C0.

**Зависимости и воспроизведение.** Прочитай [AGENTS.md](../../AGENTS.md), [решение C0 и применимые ADR](../decisions/IMPL-011-m11-integration-freeze.md#m11-cancelled-reminder), [первое расхождение C8](M11_2E_F1_ACCEPTANCE.md#первый-неверный-переход) и [замеры C0](#m11-2e-failed). В отдельной `asm_test` подготовь [стенд F1](M11_2E_F1_ACCEPTANCE.md#стенд-и-запуск) с PostgreSQL 18.6, Python 3.13, Node 24, собранным frontend, Chromium и общими тестовыми часами PostgreSQL и Python. Сначала на `0061` воспроизведи `DEAD / NOT_ALLOWED` и сравни ID ошибки Ops со старой целью. После исправления повтори на `0062` той же командой.

```bash
python -m pytest -c pyproject.toml -xqs tests/m11_2e_f1.py --tb=short
```

### Граница исправления

1. C0 резервирует `migrations/versions/0062_cancelled_appointment_reminder.py` поверх `0061`. Исправь завершение старого `SEND_APPOINTMENT_REMINDER` в PostgreSQL. [Общий для probe и begin участок](../../migrations/versions/0046_appointment_reminder_policy.py#L52) должен отличить подтверждённую отмену от ошибки связи с календарём. Проверь исходный визит, сеанс, ресурс, клиента и освобождённую Allocation под штатными блокировками. Используй действующий захват и проверь отсутствие начатой отправки. Не считай любой пропуск или отсутствие строки успехом.
2. Штатный пропуск сохраняет `skip_reason=CANCELLED`. Его Job завершается `SUCCEEDED`, `error_code=NULL`, без нового срока или повторной попытки. Заверши захват штатно. Не выдавай разрешения на отправку. Сохрани совместимость [результата begin](../../backend/src/asm/messaging/database.py#L737) и [воркера](../../backend/src/asm/messaging/worker.py#L351). Новый визит получает свою цель и одно напоминание. Не правь прошлые `DEAD` и не фильтруй ошибки в Ops.
3. Проверь отмену и успешный перенос до probe, а также изменение между probe и begin до отправки. При конфликте переноса старая цель жива. Для пропущенного напоминания нет Message, Outbox и отправки. После начала внешнего вызова сохрани исходную попытку, при `UNKNOWN` дополнительных отправок 0. Не меняй остальные причины пропуска и отказы. Сохрани контроль прав, изоляцию, тихие часы, лимит частоты и обработку реальных инцидентов.
4. В M9 замени прежнее ожидание `DEAD` только для доказанной штатной отмены. Отдельно проверь отсутствие подмены ошибок успешным статусом, неизменность ID целей и сроков, освобождение захвата, повтор и рестарт. Прогони [тесты M9.1A](../../tests/test_m9_appointment_reminder_postgres.py#L413), [M9.1B](../../tests/test_m9_appointment_reminder_policy_postgres.py#L126) и [контроль видимости настоящего DEAD в M10](../../tests/test_m10_platform_ops_postgres.py#L60). Подтверди чистое развёртывание и обновление заполненной `0061` до `0062`, обработку прежней ожидающей цели, сохранность данных, истории, RLS, прав ролей и проверок каталога.
5. [F1](#m11-2e-f1) должен пройти на обеих ширинах. Обязательны HTTP 409 → 409 → 200, одна активная запись, те же 500 ₽ и фискальная обязанность, напоминания 0 → 0 → 1 → 1, 0 лишних внешних эффектов и 0 `DEAD`. В тестовом Workspace список и карточка Ops должны остаться без ошибки. При новом разрыве верни его C0 без расширения области правок.

### Разрешённые пути и CI

- Новая миграция, `tests/test_m11_cancelled_appointment_reminder.py`, `tests/test_m11_cancelled_appointment_reminder_postgres.py` и точечные проверки причин и исходов в `tests/test_m9_appointment_reminder_postgres.py` и `tests/test_m9_appointment_reminder_policy_postgres.py`. Прикладную правку ограничь функцией завершения напоминания и необходимой проверкой отмены. Общие `messaging_reschedule`, очереди, продуктовые Python-модули доставки, схемы API, frontend, Ops, календарь и платежи не меняй.
- Только для текущей ревизии и сверки каталога разрешены `backend/src/asm/{foundation.py,telegram/provisioning.py}`, `scripts/{native_context_db_catalog.py,m2_4_browser_fixture.py,prepare_telegram_egress.py,test_telegram_egress.sh}` и необходимые пути из `git grep -l -w 0061 f1e18fd877406f07f3c1fe0ed9880d6d5591da86 -- 'tests/*.py'`. В `tests/m11_a1.py` и `tests/m11_1b_fixtures.py` допускается лишь замена проверки текущей схемы `0061 → 0062`. Прежние миграции, исторические проверки `0061`, старые допуски и семь файлов старта неизменны.
- До открытия PR подготовь собственный допуск только в `scripts/m4_runtime_db.py` и `tests/test_m4_runtime_db_runner.py`. Локальная имитация PR этой ветки на старте закономерно даёт `POLZA_RUNTIME_EVENT_BRANCH`. По [примеру #104](../../scripts/m4_runtime_db.py#L3024) закрепи номер PR, ветку, базу и дерево, SHA и дерево старта C0, его единственного родителя, семь неизменяемых путей, точный список допустимых изменений и миграцию `0061 → 0062`. Следующий ожидаемый номер — #105, сверь его непосредственно перед открытием и после него. Локально проверь допуск `pull_request` и `push/main` с обоими родителями и точным деревом, а также отказы при подмене номера, ветки, базы, дерева, состава или содержимого старта, ревизии и запрещённого файла. Не меняй workflows и лимиты.
- Верни один Draft PR в `main`, точные head и дерево, команды, результаты до и после, ID, счётчики Ops, доставки, миграций, регрессий и фактического GitHub Actions. C8 проверяет точный кандидат до слияния по отдельному поручению C0. Не сливай PR. Только synthetic TEST. Реальные подключения, данные, магазин [#81](https://github.com/Elefesys/ai-service-manager/issues/81), оплачиваемые операции и production исключены.

<a id="m11-2e-failed"></a>

## История · M11.2E · F1 · FAIL на `0061` · решение C0 от 26.12.2026

**Дефект продукта на стыке M9 и M10.** [C8 на исходном сценарии](https://github.com/Elefesys/ai-service-manager/blob/c44ffddfe65e233cf653235cbeb3630cfd7372a7/docs/tasks/M11_2E_F1_ACCEPTANCE.md) дважды получил `CANCELLED` и `DEAD / NOT_ALLOWED` по старой цели. До новой доставки и повтора после неё C8 не дошёл. [Отбор в календаре](../../migrations/versions/0045_appointment_reminders.py#L160-L173) закономерно исключает отменённый визит. [Обработка причины](../../migrations/versions/0046_appointment_reminder_policy.py#L75-L78) безусловно отправляет такое задание в `messaging_reschedule(...,'NOT_ALLOWED',false)`. Список Workspace и [сводка состояния очереди](../../migrations/versions/0053_platform_ops_health.py#L129-L148) учитывают результат как инцидент. Два адресных теста M9 для [отмены](../../tests/test_m9_appointment_reminder_postgres.py#L629-L648) и [переноса](../../tests/test_m9_appointment_reminder_policy_postgres.py#L126) на `0061` дали 2 passed за 24,94 с. Старый тест отмены прямо требовал `DEAD`. [C0 уточнил правило](../decisions/IMPL-011-m11-integration-freeze.md#m11-cancelled-reminder).

**Отдельная ошибка стенда F1.** В пробе C0 после доставки [повторное создание воркера](https://github.com/Elefesys/ai-service-manager/blob/c44ffddfe65e233cf653235cbeb3630cfd7372a7/tests/m11_2e_f1.py#L475) завершилось `INTAKE_SESSION_EXPIRED`. После перехода к следующему дню [старый синтетический допуск](../../backend/src/asm/ai/runtime_settings.py#L235) заведомо истёк. В копии сценария C0 использовал [новый штатный допуск](../../tests/m11_2e_f1.py#L494) для того же диалога, сохранил отдельный пул и проверку нуля обращений к модели. Лимиты и сроки не изменялись. Добавлено чтение Ops из отдельной сессии. Снимок старой цели сделан в 09:30, проверка её результата и нуля `DEAD` выполняется после повтора, чтобы проверить оба срока в одной цепочке. Теперь проверяется и неизменность `available_at`. Исходный [коммит C8](https://github.com/Elefesys/ai-service-manager/commit/c44ffddfe65e233cf653235cbeb3630cfd7372a7) не менялся.

**Полный прогон C0.** Та же версия продукта `f1e18fd877406f07f3c1fe0ed9880d6d5591da86`, дерево `cc55d002dda4466ddb3a43b4172a97de540dc807`. Чистая PostgreSQL 18.6, `0059 → 0060 → 0061`, расширения и часы по [инструкции C8](M11_2E_F1_ACCEPTANCE.md#стенд-и-запуск). Сборка, typecheck, Ruff, синтаксис Node прошли. [Сценарий](../../tests/m11_2e_f1.py) завершился `1 failed in 34.73s` на [сравнении старого задания](../../tests/m11_2e_f1.py#L529). Все строки ниже относятся к этому прогону.

| Контроль | Фактический результат |
|---|---|
| Мастер | Блок 11:15–11:30 дал HTTP 409. После снятия блока прежний ключ вернул 409. Новая команда и её повтор дали 200. В Chromium 1280×720 и 393×727 проверены отказ и перенос до и после перезагрузки. |
| Календарь | Сеанс `01a2b2e9-e7e4-7b97-9853-f838a807a6e4`. В транзакции `1522` визит `01a2b2ea-0598-7b14-ba68-1a459065b426` остался в истории, `01a2b2ea-1f32-7eb4-9072-5f08ee43d4b7` подтверждён на 10:30–11:35. У мастера одна активная занятость 10:20–11:40. |
| 09:30 МСК | Старая цель и Job `01a2b2ea-0599-75cc-921e-feb85c6860cc`. Один probe, 0 begin, 0 вызовов Telegram, 0 Message/Outbox. В Ops `has_dead_jobs` false → true, `jobs.dead.count` 0 → 1, ID ошибки совпал с Job. Статус `DEAD`, ошибка `NOT_ALLOWED`. Срок `available_at` изменился с 06:30:00 на 06:30:01.575532 UTC. |
| 10:00 МСК | Новая цель и Job `01a2b2ea-1f33-761f-a894-aa195aecfac4`. `SUCCEEDED`, Outbox `01a2b64c-8f74-7c78-8168-e0c000271492` в `SENT`. Чат `7000001`, ID `99005`. Клиент получил одно напоминание о 27.12.2026 в 10:30 (Europe/Moscow). |
| Повтор и рестарт | 5 повторных событий. Напоминания 0 → 0 → 1 → 1, всего 5 принятых сообщений. Один checkout POST, один проверочный GET, одно движение 500 ₽, одна фискальная обязанность, возвратов 0. Остался 1 `DEAD`. |

Блокировка на `0061` снята [после R1, независимой проверки C8 и интеграции #105](#m11-2e-integrated). Результаты C0 дополняют [исходный отчёт](M11_2E_F1_ACCEPTANCE.md) и не меняют его статус.

<a id="m11-2e-f1"></a>

## История · M11.2E · F1 · C8 · перенос оплаченного визита · [FAIL](#m11-2e-failed)

**Задача.** На одной работе клиента покажи мастеру отказ из-за блока, затем успешный перенос 10:00–11:05 → 10:30–11:35. При отказе нельзя потерять оплаченную запись. После переноса клиент должен получить одно напоминание с новым временем. Ошибка в любом из этих действий мешает пилоту. [F1](#journeys) обязателен до Feature Freeze.

**Старт.** Репозиторий `Elefesys/ai-service-manager`, ветка `c8/m11-2e-f1-reschedule`. Единственный родитель стартового коммита C0 — [main `f1e18fd877406f07f3c1fe0ed9880d6d5591da86`](https://github.com/Elefesys/ai-service-manager/commit/f1e18fd877406f07f3c1fe0ed9880d6d5591da86), дерево продукта `cc55d002dda4466ddb3a43b4172a97de540dc807`, схема `0061`. [Push/main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/51886000061). Сверь родителя, дерево и два отличия от main — [реестр](../TASK_REGISTER.md#m11-current) и этот документ. При расхождении сообщи C0.

**Зависимости.** Прочитай [AGENTS.md](../../AGENTS.md), [итог E2](#m11-2d-accepted), [Spec §12.9–12.9.1](../architecture/01_ARCHITECTURE_SPEC.md#L2190), [§14.9](../architecture/01_ARCHITECTURE_SPEC.md#L2408), [§23.18 F](../architecture/01_ARCHITECTURE_SPEC.md#L4301), [MVP §19 F](../architecture/06_MVP_SPEC.md#L479) и [§19.1](../architecture/06_MVP_SPEC.md#L496), [ADR-086](../architecture/02_ARCHITECTURE_DECISIONS.md#L610), [ADR-268](../architecture/02_ARCHITECTURE_DECISIONS.md#L1662), [IMPL-007](../decisions/IMPL-007-m7-pilot-scheduling.md#L29), [IMPL-009](../decisions/IMPL-009-m9-pilot-reminders.md#L16) и [IMPL-011](../decisions/IMPL-011-m11-integration-freeze.md). Исключить при проверке пересечений можно только заменяемую занятость этого визита.

### Один клиент, одна работа, один непрерывный прогон

Отдельная `asm_test`, PostgreSQL 18.6, UTF-8 / `en_US.UTF-8` / UTC, vector 0.8.6 и btree_gist 1.8. Python 3.13, Node 24, собранный frontend, Chromium. [Подготовка стенда и общие часы A1](M11_1A_ACCEPTANCE.md#L148). Мигрируй до `0061`, проверь `alembic current`. Используй штатные обработчики, воркеры и OWNER API. Telegram, AI/Vision, embeddings и магазин — имитаторы.

1. **Исходная запись.** Используй [путь A1](../../tests/m11_a1.py#L465) от нового текста, Resume и фото через Vision, знания, заявку с источниками, оценку, доставленное предложение на 4 000 ₽ за 65 минут и согласие по коду до заказа и сеанса. Подготовь утренние рабочие часы, например 09:45–13:00 по Москве, шаг 15 минут, буферы 10 и 5 минут [как в D2](../../tests/m11_2b_d2_fixtures.py#L57), напоминание за 30 минут. Запрос клиента и ответ имитатора должны соответствовать утру следующего дня. Выбери 10:00 по коду из доставленных вариантов. Оплати 500 ₽ в срок по полученной ссылке. Проследи webhook, проверочный GET, одно движение, одну обязанность `PREPAYMENT / REQUIRED`, один визит, доставленное подтверждение и будущую цель напоминания. Занятость 09:50–11:10.
2. **Конфликт.** Из текущей записи подбери перенос на 10:30. Сохрани выданные Offer и Option. Только после этого во второй сессии или вкладке мастера создай CalendarBlock 11:15–11:30 через штатную команду. Он пересекает новое время и не задевает старое. Подтверди перенос по выданному варианту. Нужен HTTP 409 `CALENDAR_CONFLICT` с ID этого блока. Сверь прежний `CONFIRMED`, активную Allocation, неизменные историю визита, цель, срок и задание напоминания. Других визитов и сообщений нет.
3. **Снятие блока и повтор.** Сними блок штатно. Повтори тот же запрос переноса с прежним ключом идемпотентности. Ожидается исходный 409 с тем же ID блока и прежнее состояние записи. Затем заново подбери 10:30 и подтверди **новой** командой. Ориентиры — [OWNER API M7](../../tests/test_m7_scheduling_reschedule_api_postgres.py#L43) и [действия в Chromium](../../frontend/e2e/intake-duration.spec.ts#L2708). Используй фактическую зону бизнеса.
4. **Успешная замена.** HTTP 200 `RESCHEDULED`. В одной транзакции старая занятость освобождена, исходный визит остался в истории как `CANCELLED`. У нового `CONFIRMED` другие Appointment и Allocation, связь `previous_appointment_id` с исходным, тот же ресурс и сеанс. Ровно одна активная занятость 10:20–11:40. Сверь время освобождения и замены, ID и сроки. Повтор успешной команды с тем же ключом и перезапуск не создают ещё одной замены. Прежние заказ, платёжное обязательство, 500 ₽, движение и фискальная обязанность сохраняются. Новых checkout, списаний, возвратов и повторных подтверждений 0.
5. **Кабинет.** На одном из экранов выполни перенос через интерфейс мастера. В Chromium 1280×720 и 393×727 сравни календарь и работу с OWNER API при отказе и после успеха, включая перезагрузку. Покажи причину отказа, затем актуальное время, запись в истории и исходные 500 ₽. Второй экран проверяет ту же цепочку без повторного создания визита.
6. **Два срока.** Отдельно сверь [решение воркера по старой цели](../../tests/test_m9_appointment_reminder_policy_postgres.py#L193) и доставку по новой. Выбери начало теста так, чтобы оба срока были внутри окна ответа Telegram. После проверок кабинета последовательно доведи [общие тестовые часы PostgreSQL и Python](../../tests/m11_a1_fixtures.py#L168) до каждого срока. Зафиксируй фактическое время, оставь исходные `due_at`, `available_at`, права и время входящего неизменными. В старый срок 09:30 воркер пропускает прежний визит по причине `CANCELLED`, отправок 0. На момент переноса прежнее задание ещё может ожидать своего срока. В 10:00 в тот же чат приходит одно напоминание о 10:30 с верной датой и зоной. После повторной обработки и рестарта напоминаний по шагам **0 → 0 → 1 → 1**. Проверь ID целей, заданий, Message и Outbox, счётчики транспорта, отсутствие дублей, утечек и `DEAD`.

**Разрешены только** `tests/m11_2e_f1.py`, при необходимости `tests/m11_2e_f1_fixtures.py`, `frontend/e2e/m11-2e-f1.mjs` и `docs/tasks/M11_2E_F1_ACCEPTANCE.md`. Сохрани в отчёте подготовку стенда и команду

```bash
python -m pytest -c pyproject.toml -xqs tests/m11_2e_f1.py --tb=short
```

Верни один коммит, ссылку, PASS / FAIL / BLOCKED, версии, время, цепочку ID, состояния и счётчики по шагам, результаты на обеих ширинах. Различай SHA и деревья продукта и доказательств. При разрыве воспроизведи его адресно, укажи первый неверный переход, причину, ответственного и оставшиеся NOT RUN. Продукт не исправляй. Не меняй прошлые тесты, документы C0, миграции и CI. Ветка служит для доказательств. Отдельный PR не допускается `m4-runtime-db` (`POLZA_RUNTIME_EVENT_BRANCH`). PR и слияние не нужны.

Только synthetic TEST. Подготовить можно исходный бизнес, знания, цены, расписание, политики, подключения и доступ. SQL для сверки только на чтение. Не подставляй объекты цепочки, ответы API, состояния и результаты. Не запускай отдельную отмену, возврат или регистрацию чека. Live Telegram, реальные AI, настоящий магазин [#81](https://github.com/Elefesys/ai-service-manager/issues/81), оплачиваемые операции, реальные данные и production исключены. Не публикуй секреты, ссылки оплаты и полные запросы.

<a id="m11-2d-accepted"></a>

## M11.2D · E2 · PASS · C0 принял отчёт C8 26.12.2026

[Отчёт C8](https://github.com/Elefesys/ai-service-manager/blob/fbc3582ae1340a3115d2951a7383aafd7bfb961d/docs/tasks/M11_2D_E2_ACCEPTANCE.md) и [сценарий](https://github.com/Elefesys/ai-service-manager/blob/fbc3582ae1340a3115d2951a7383aafd7bfb961d/tests/m11_2d_e2.py) на [main `f1e18fd877406f07f3c1fe0ed9880d6d5591da86`](https://github.com/Elefesys/ai-service-manager/commit/f1e18fd877406f07f3c1fe0ed9880d6d5591da86), дерево `cc55d002dda4466ddb3a43b4172a97de540dc807`, схема `0061`. C8 прошёл всю цепочку на чистой базе за 228,01 с в synthetic TEST. C0 сверил [четыре новых файла](https://github.com/Elefesys/ai-service-manager/compare/416faec020b8568fea5d1bba260f01867610f7f0...fbc3582ae1340a3115d2951a7383aafd7bfb961d), последовательность семи замеров, привязку трёх payment ID к разным Inbox, движениям и фискальным обязанностям. [Push/main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/51886000061) относится к продукту. E2 запускал C8 отдельно.

- **A.** Повтор первого уведомления сохранил 500 ₽. Приём второго webhook оставил два движения на обоих клиентов. Проверочный GET по новому ID добавил третье. После обработки у A два поступления по 500 ₽ по исходному обязательству. В той же задаче `HOLD_EXPIRED` мастер видит 1 000 ₽ и переплату 500 ₽. Исторический результат применения остался 500 ₽. Повторного применения, визита, подтверждения и напоминания A нет.
- **B.** Сохранились один визит в 16:00, его занятость, одно подтверждение и ожидающее напоминание. После повторов и перезапуска по двум клиентам остались 2 checkout POST, 4 GET по объектам с учётом одной фоновой проверки, 3 движения, 3 обязанности `PREPAYMENT / REQUIRED` и 7 принятых сообщений. Возвратов и `DEAD` нет.
- **Мастер.** [Проверка Chromium](https://github.com/Elefesys/ai-service-manager/blob/fbc3582ae1340a3115d2951a7383aafd7bfb961d/frontend/e2e/m11-2d-e2.mjs) прошла на обеих ширинах в открытом кабинете после «Обновить поступления» и после перезагрузки. В первой попытке Playwright ожидал обычный пробел перед ₽. C8 нормализовал пробелы в сравнении текста и сохранил проверки сумм, ID и числа строк. Продукт не менялся.

<a id="m11-2d-e2"></a>

## История · M11.2D · E2 · C8 · повтор уведомления и второй платёж A · [PASS](#m11-2d-accepted)

**Что должен увидеть мастер.** В задаче по истёкшему удержанию A указаны 500 ₽. Повтор того же уведомления сохраняет сумму. Когда магазин подтверждает ещё 500 ₽ с другим ID, после «Обновить поступления» та же задача показывает «Получено 1 000 ₽» и «Переплата 500 ₽». Единственный визит на 16:00 принадлежит B. Для пилота важно исключить двойной учёт уведомления и потерю второго поступления. Это обязательный вариант [E2](#journeys) до Feature Freeze.

**Старт.** Репозиторий `Elefesys/ai-service-manager`, ветка `c8/m11-2d-e2-overpayment`. Единственный родитель стартового коммита C0 — [main `f1e18fd877406f07f3c1fe0ed9880d6d5591da86`](https://github.com/Elefesys/ai-service-manager/commit/f1e18fd877406f07f3c1fe0ed9880d6d5591da86), дерево продукта `cc55d002dda4466ddb3a43b4172a97de540dc807`, схема `0061`, [push/main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/51886000061). Проверь родителя и шесть отличий. В старте [реестр](../TASK_REGISTER.md#m11-current), этот документ и четыре неизменённых файла [E1 из коммита C8](https://github.com/Elefesys/ai-service-manager/commit/52be628ccfa0029a705da0f85fbe2885dc637b51). Сверь их blob SHA. При смене продукта сообщи C0.

**Зависимости.** Прочитай [AGENTS.md](../../AGENTS.md), [итог E1](#m11-2c-accepted), [Spec §13.12](../architecture/01_ARCHITECTURE_SPEC.md#L2324), [ADR-087–092](../architecture/02_ARCHITECTURE_DECISIONS.md#L615), [179](../architecture/02_ARCHITECTURE_DECISIONS.md#L1169), [245](../architecture/02_ARCHITECTURE_DECISIONS.md#L1527), [269](../architecture/02_ARCHITECTURE_DECISIONS.md#L1669), [IMPL-008](../decisions/IMPL-008-m8-pilot-payments.md#L12) и [IMPL-011](../decisions/IMPL-011-m11-integration-freeze.md). Ожидания по переплате закреплены в [M8.2B](M8_HANDOFF.md#L13). M11 проверяет их от диалогов двух клиентов до кабинета мастера.

### Один непрерывный прогон

Отдельная `asm_test`, PostgreSQL 18.6, `en_US.UTF-8`, UTF-8, UTC, vector 0.8.6, btree_gist 1.8, Python 3.13, Node 24, Chromium. [Подготовь стенд E1](https://github.com/Elefesys/ai-service-manager/blob/52be628ccfa0029a705da0f85fbe2885dc637b51/docs/tasks/M11_2C_E1_ACCEPTANCE.md#воспроизведение) со сборкой frontend до `alembic current` включительно. Используй имитаторы внешних зависимостей. SQL для сверки только на чтение.

1. **Исходные 500 ₽ A.** Переиспользуй [шаги E1](https://github.com/Elefesys/ai-service-manager/blob/52be628ccfa0029a705da0f85fbe2885dc637b51/tests/m11_2c_e1.py#L45) и [снимки состояния](https://github.com/Elefesys/ai-service-manager/blob/52be628ccfa0029a705da0f85fbe2885dc637b51/tests/m11_2c_e1_fixtures.py#L48) в новом сценарии. Одна дата, один мастер, один ресурс. Два чата от входящих сообщений и фото, два согласия и выбор времени из доставленных кодов. Дождись естественного истечения Hold A. B занимает 16:00 и платит 500 ₽ вовремя. После доставки подтверждения B клиент A платит по исходной ссылке. Сохрани ID обоих обязательств, checkout, объектов магазина, движений, фискальных обязанностей, записи B и разбора A. В кабинете до второго платежа открой исходную работу A по задаче, сверь 500 ₽, переплату 0 и `HOLD_EXPIRED`. Отдельно повторять весь аудит E1 не нужно.
2. **Технический повтор.** Повтори принятое уведомление первого платежа A с тем же ID, перезапусти воркеры и обработай очередь. Сравни Inbox, движения, ID задачи, обязанности, визит и транспорт. Дополнительных GET по уже проверенному успешному платежу, POST, движений и отправок 0. Предыдущие фоновые GET ожидающих объектов посчитай отдельно.
3. **Второе поступление.** Только во внешнем имитаторе создай второй успешный объект на 500 ₽ с новым payment ID и собственным временем оплаты для того же магазина, режима и исходного checkout A. Сохрани исходный объект и данные привязки. [Пример M8](../../tests/test_m8_paid_hold_postgres.py#L292). Новый checkout не создавай. Передай уведомление через обычный webhook. Сними состояние до него, после приёма, после проверочного GET и после штатной обработки. До GET второго движения A нет. Только новый объект требует одного дополнительного проверочного GET. Для каждого из двух ID A нужны своё движение и отдельная фискальная обязанность. Проверь общее количество движений, включая возможные строки без привязки.
4. **Тот же разбор.** В OWNER API у A для исходного обязательства `received_minor = credited_minor = 100000`, `overpaid_minor = 50000` и `payment_review = OVERPAYMENT`. В очереди [одна исходная задача](../../migrations/versions/0044_payment_review_navigation.py#L45) с прежними ID, Hold и `PAID_HOLD_NOT_CONFIRMED / HOLD_EXPIRED`. Суммы в ней обновлены. [Исторический результат применения](../../tests/test_m8_paid_hold_postgres.py#L336) сохраняет 500 ₽, повторного `APPLY_PAID_HOLD` для A нет. Визитов, подтверждений и напоминаний A — 0.
5. **Кабинет и перезапуск.** В уже открытом кабинете нажми [«Обновить поступления»](../../frontend/src/PaymentReconciliationReview.tsx#L148). Проверь на той же задаче сумму 1 000 ₽ и переплату 500 ₽. Открой работу A, сверь оба движения, заказ, причину и срок. Проверь B из календаря. Повтори уведомления для обоих ID A, перезапусти воркеры и сопоставь ID и счётчики. Покажи итог в Chromium 1280×720 и 393×727, включая перезагрузку. Для синхронизации браузера с имитатором достаточно средств теста, не добавляй endpoint в продукт.

| Итог E2 | Ожидается после второго платежа и после повторов |
|---|---|
| A | Два движения по 500 ₽, один разбор, переплата 500 ₽. Исходная занятость освобождена с `EXPIRED`. |
| B | Одно движение 500 ₽, прежние Appointment и Allocation, один визит 16:00–17:05 по Москве и одно подтверждение. Исходное напоминание B с будущим сроком не ускорять. |
| Вместе | 2 checkout POST. 3 движения и 3 отдельные обязанности `PREPAYMENT / REQUIRED` по 500 ₽ при профиле E1. Никаких дополнительных списаний, возвратов, отправок, дублей, утечек и `DEAD`. |

**Разрешены только** `tests/m11_2d_e2.py`, при необходимости `tests/m11_2d_e2_fixtures.py`, `frontend/e2e/m11-2d-e2.mjs` и `docs/tasks/M11_2D_E2_ACCEPTANCE.md`. Для воспроизведения используй команду

```bash
python -m pytest -c pyproject.toml -xqs tests/m11_2d_e2.py --tb=short
```

Верни один коммит, ссылку, PASS / FAIL / BLOCKED, команды, версии, время, цепочки ID, фактические счётчики по шагам и результаты на двух ширинах. Различай SHA и дерево продукта и доказательств. При разрыве воспроизведи адресно, укажи первое расхождение, причину, владельца и недостигнутые проверки NOT RUN. Продукт, старые сценарии, документы C0, миграции и CI не меняй. Не открывай PR и не сливай ветку. У ветки доказательств нет допуска `m4-runtime-db` для отдельного PR (`POLZA_RUNTIME_EVENT_BRANCH`).

Только synthetic TEST. Не подставляй готовые заявки, платежи в БД, задачи, визиты и статусы. Не меняй часы и сроки. Live Telegram, реальные AI, настоящий магазин [#81](https://github.com/Elefesys/ai-service-manager/issues/81), оплачиваемые операции, реальные данные и production исключены. Не публикуй секреты, ссылки оплаты и полные запросы. Не инициируй возврат.

<a id="m11-2c-accepted"></a>

## M11.2C · E1 · PASS · C0 принял отчёт C8 26.12.2026

[Один прогон C8](https://github.com/Elefesys/ai-service-manager/blob/52be628ccfa0029a705da0f85fbe2885dc637b51/docs/tasks/M11_2C_E1_ACCEPTANCE.md) на [main `f1e18fd877406f07f3c1fe0ed9880d6d5591da86`](https://github.com/Elefesys/ai-service-manager/commit/f1e18fd877406f07f3c1fe0ed9880d6d5591da86), дерево `cc55d002dda4466ddb3a43b4172a97de540dc807`, `0061`, synthetic TEST. [Сценарий](https://github.com/Elefesys/ai-service-manager/blob/52be628ccfa0029a705da0f85fbe2885dc637b51/tests/m11_2c_e1.py) прошёл за 240,00 с. Ровно в момент `expires_at` штатный предикат вернул `HOLD_EXPIRED` при контрольном чтении. В самой цепочке срок A истёк естественно. B занял время и оплатил его. Только после подтверждения B имитатор принял 500 ₽ A.

Уведомление A само не добавило движения. Следующий GET зачислил A 500 ₽, обработка создала один разбор `PAID_HOLD_NOT_CONFIRMED / HOLD_EXPIRED`. У A нет визита или подтверждения. У B прежняя запись на 16:00. Повтор и рестарт сохранили два движения, две фискальные обязанности, семь принятых сообщений и два checkout POST. Всего три GET по объектам с учётом фоновой проверки A. [Кабинет](https://github.com/Elefesys/ai-service-manager/blob/52be628ccfa0029a705da0f85fbe2885dc637b51/frontend/e2e/m11-2c-e1.mjs) прошёл обе ширины до и после перезагрузки.

C0 сверил происхождение четырёх файлов, шаги сценария и обе цепочки. Первые два отказа относились к тесту. C8 учёл уже состоявшийся фоновый GET A и проверил прирост попыток на одну. Из сравнения календаря вынесено только поле `now`, для него проверен ход времени. Продукт не менялся. [CI main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/51886000061) относится к продукту, E1 запускался отдельно C8.

<a id="m11-2c-e1"></a>

## История · M11.2C · E1 · C8 · поздняя предоплата A после записи B · [PASS](#m11-2c-accepted)

**Первый показ.** Из Action Center мастер открывает работу A, видит поступление 500 ₽, исходный срок и причину отсутствия записи. В календаре на 16:00 остаётся один подтверждённый визит B. Оба клиента платят одинаковую сумму разными платежами. Для пилота нельзя потерять деньги A или выдать ему уже занятое время. [Spec §24.12](../architecture/01_ARCHITECTURE_SPEC.md#L4609) относит этот сценарий к блокерам пилота, поэтому проверяем сейчас.

**Исходная версия.** Репозиторий `Elefesys/ai-service-manager`. Ветка `c8/m11-2c-e1-late-payment` только для доказательств. Единственный родитель стартового коммита C0 — [main `f1e18fd877406f07f3c1fe0ed9880d6d5591da86`](https://github.com/Elefesys/ai-service-manager/commit/f1e18fd877406f07f3c1fe0ed9880d6d5591da86), дерево `cc55d002dda4466ddb3a43b4172a97de540dc807`. В старте изменены лишь [реестр](../TASK_REGISTER.md#m11-current) и этот документ. Проверь родителя, дерево и состав отличий. Схема `0061`. [Интеграция D2](#m11-2b-integrated) подтверждена, [CI main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/51886000061).

**Основание.** Прочитай [AGENTS.md](../../AGENTS.md), [матрицу E1](#journeys), [MVP §19 GJ-E](../architecture/06_MVP_SPEC.md#L476), [Spec §§13.6–13.12](../architecture/01_ARCHITECTURE_SPEC.md#L2261), [§18.12](../architecture/01_ARCHITECTURE_SPEC.md#L3300) и [§23.18 E](../architecture/01_ARCHITECTURE_SPEC.md#L4298), [ADR-087–092](../architecture/02_ARCHITECTURE_DECISIONS.md#L615), [179](../architecture/02_ARCHITECTURE_DECISIONS.md#L1169), [245](../architecture/02_ARCHITECTURE_DECISIONS.md#L1527) и [266](../architecture/02_ARCHITECTURE_DECISIONS.md#L1648). Зависимости — M7/M8, кабинет M10 и исходные цепочки D2. [IMPL-008](../decisions/IMPL-008-m8-pilot-payments.md), [IMPL-011](../decisions/IMPL-011-m11-integration-freeze.md). Денежный факт, разрешение на запись и фискальная обязанность проверяются раздельно.

### Один непрерывный прогон E1

Отдельная `asm_test`, PostgreSQL 18.6, UTF-8 / `en_US.UTF-8` / UTC, vector 0.8.6, btree_gist 1.8, Python 3.13, Node 24, Chromium. [Подготовка стенда D2 на 0061](https://github.com/Elefesys/ai-service-manager/blob/61abc13e6a2bd5b2f2f5e48e7e6cbaca8835c592/docs/tasks/M11_2B_D2_R1_ACCEPTANCE.md#воспроизведение) до `alembic current` включительно. Собери frontend из проверяемого checkout. Только synthetic TEST. Допускаются исходные настройки, знания, прайс, расписание, тестовые подключения и имитаторы внешних зависимостей. Не подготавливай бизнесовые объекты или историю. SQL только для сверки. Не меняй часы, сроки, состояния, порядок очереди и права вручную.

1. **Одна услуга и два отдельных клиента.** [Переиспользуй начало D2](../../tests/m11_2b_d2.py#L66) и [его настройки](../../tests/m11_2b_d2_fixtures.py#L57). Один мастер, один ресурс, одна будущая дата в `Europe/Moscow`. Два чата, от входящего, Resume и фото через Vision и знания до своей заявки, оценки, предложения, согласия, заказа и сеанса. У каждого 4 000 ₽, 65 минут и `FIXED_DEPOSIT` 500 ₽. Коды согласия и выбора бери из фактической доставки. Гонку с 17:15 и блок D2 не повторяй.
2. **Удержание A.** A выбирает 16:00, получает одно удержание на 3 минуты и одну свою ссылку. Сохрани ID и исходный `expires_at`. Платёж A пока `pending`. Для границы срока до освобождения проверь на тех же строках [штатный предикат с моментом ровно expires_at](../../tests/test_m8_paid_hold_postgres.py#L474) — `HOLD_EXPIRED`. Это отдельное чтение. Не переноси из модульного теста сокращение срока. [Дождись фактического истечения по БД](../../tests/m11_2b_d2_fixtures.py#L200).
3. **Сначала действительный визит B.** Из свежего списка B выбирает 16:00. У A освобождение `EXPIRED`, у B собственные Hold, Allocation, checkout и ссылка. Проведи своевременную оплату B через [штатный путь D2](../../tests/m11_2b_d2.py#L416). Дождись одного визита B 16:00–17:05, одной обязанности `PREPAYMENT / REQUIRED` и одного принятого подтверждения в чате B. До оплаты A сними ID и состояние B, включая занятую границу 15:50–17:10, Outbox и попытку, платежи, задания, напоминания и вызовы имитаторов.
4. **Только теперь платит A.** Имитатор подтверждает 500 ₽ по исходному объекту A. Время фактической оплаты позже исходного срока A и создания визита B. Не подменяй позднюю оплату поздним уведомлением о своевременной оплате. Покажи три среза. Сразу после webhook поступления A ещё нет. После штатного проверочного GET объекта A есть одно новое зачисленное движение A, связанное через исходный checkout с его заказом. Визита A нет. Отдельно учти фоновые GET ожидающего платежа A до оплаты. После обработки `APPLY_PAID_HOLD` ожидается один разбор `PAID_HOLD_NOT_CONFIRMED / HOLD_EXPIRED` на исходном Hold A, сумма 500 ₽, переплата 0. [Пример чтения](../../tests/test_m8_paid_hold_postgres.py#L250). У A нет визита, подтверждения и напоминания о визите. Визит, занятость, сумма и подтверждение B не меняются.
5. **Проверка мастера и повтор.** В OWNER API и Chromium 1280×720 и 393×727 до и после перезагрузки открой [именно работу A из Action Center](../../frontend/e2e/fiscal-receipts.spec.ts#L363), сверь срок, причину и 500 ₽. Затем открой из календаря прежнюю запись B и сверь клиента, заказ, время и ID. Повтори исходное уведомление A с тем же ID, перезапусти воркеры и сопоставь ID и счётчики. Всего два checkout POST, два зачисленных движения по 500 ₽ у разных клиентов, [по одной обязанности](../../migrations/versions/0043_fiscal_receipt_obligations.py#L185) на каждое движение при активном профиле TEST, одна задача разбора бронирования A и один визит B. Не смешивай фискальные задачи с разбором бронирования. Дублей, дополнительных отправок, возвратов, захвата чужого времени, утечек и `DEAD` — 0. Будущее напоминание B не ускоряй.

### Разрешённые файлы и результат

Только `tests/m11_2c_e1.py`, при необходимости `tests/m11_2c_e1_fixtures.py`, `frontend/e2e/m11-2c-e1.mjs` и `docs/tasks/M11_2C_E1_ACCEPTANCE.md`. Для воспроизведения используй команду

```bash
python -m pytest -c pyproject.toml -xqs tests/m11_2c_e1.py --tb=short
```

Верни один коммит, ссылку, PASS / FAIL / BLOCKED, команды, версии, обе цепочки ID, фактическое время БД и имитатора с часовыми поясами, счётчики до и после, результат на обеих ширинах. Отдельно укажи SHA и дерево доказательств. Если есть разрыв, воспроизведи его адресно, укажи первое расхождение, причину, владельца и недостигнутые проверки NOT RUN. Не исправляй продукт, существующие сценарии, миграции, документы C0 или CI. Не открывай PR и не сливай ветку. Для отдельного PR ветки C8 ожидается `POLZA_RUNTIME_EVENT_BRANCH`.

E1 охватывает один платёж A и его безопасный повтор. Ещё один успешный платёж за ту же работу A с новым ID и разбор переплаты проверены в [E2](#m11-2d-accepted). Не запускай возврат или регистрацию реального чека. Live Telegram, реальные AI, настоящий магазин [#81](https://github.com/Elefesys/ai-service-manager/issues/81), оплачиваемые операции, реальные данные и production исключены. Не публикуй платёжные ссылки, секреты и сырые запросы.

<a id="m11-2b-integrated"></a>

## M11.2B · D2 · INTEGRATED / VERIFIED · synthetic TEST · 26.12.2026

**Решение C0.** [#104](https://github.com/Elefesys/ai-service-manager/pull/104) закрыл `C8-M11.2B-01`. На [`0060`](M11_2B_D2_ACCEPTANCE.md#первый-неверный-переход) собственное подтверждение оплаченного визита B становилось 17-м сообщением и блокировало свою доставку. На `0061` [узкий допуск R1](../decisions/IMPL-011-m11-integration-freeze.md#m11-paid-confirmation) оставил общий контроль M3 в силе. C0 проверил остановку при новом входящем того же клиента и при паузе, отсутствие повтора при `UNKNOWN` и сохранность исходного Outbox на переходе с `0060`. [Поручение C2](#m11-2b-r1).

<a id="m11-2b-r1-c3"></a>

- **[C3 · доставка 2/2](https://github.com/Elefesys/ai-service-manager/blob/c3d0cc9715404c924066b7b553b9a46c96cafe5e/docs/tasks/M11_2B_R1_DELIVERY.md).** При обновлении прав вторым чатом прежнее задание отложено до повторной проверки. После перезапуска при действующем праве одна отправка, при отзыве 0. [Сценарий](https://github.com/Elefesys/ai-service-manager/blob/c3d0cc9715404c924066b7b553b9a46c96cafe5e/tests/m11_2b_r1_delivery.py).

<a id="m11-2b-r1-c8"></a>

- **[C8 · независимый D2 PASS](https://github.com/Elefesys/ai-service-manager/blob/61abc13e6a2bd5b2f2f5e48e7e6cbaca8835c592/docs/tasks/M11_2B_D2_R1_ACCEPTANCE.md).** [Неизменённый D2](../../tests/m11_2b_d2.py) прошёл за 223,71 с. Подтверждены конфликт буферов и блок мастера. После естественного истечения A время получил B. Один платёж B на 500 ₽, визит 16:00–17:05, одна обязанность `PREPAYMENT / REQUIRED` и одно принятое подтверждение B. После повторов и перезапуска остались 11 принятых сообщений, 2 checkout POST, 0 `DEAD`. OWNER API и Chromium 1280×720 и 393×727 до и после перезагрузки прошли. A не оплачивал свою ссылку в D2.

**Интеграция.** [Main `f1e18fd877406f07f3c1fe0ed9880d6d5591da86`](https://github.com/Elefesys/ai-service-manager/commit/f1e18fd877406f07f3c1fe0ed9880d6d5591da86) имеет родителей `09e7e2c8dacc5300a30ca321f4a9faef640d52d5` и [`2eeebc9b522ce7a54253c0486a871efd8ca5726f`](https://github.com/Elefesys/ai-service-manager/commit/2eeebc9b522ce7a54253c0486a871efd8ca5726f). Дерево кандидата, проверочного слияния и main совпадает — `cc55d002dda4466ddb3a43b4172a97de540dc807`. [CI PR](https://github.com/Elefesys/ai-service-manager/actions/runs/50894244549) и отдельный [push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/51886000061) прошли по 12/12 с первой попытки. C0 сверил SHA-256 четырёх архивов main и их результаты.

| Проверка main | Наблюдение |
|---|---|
| [m4-runtime-db](https://github.com/Elefesys/ai-service-manager/actions/runs/51886000061/artifacts/17888377668) | `push` в `refs/heads/main`, допуск PASS, 160/160. Каталог `0061`, 612 функций и 128 таблиц. На SQL ушло 848,10 из 900 с. |
| [Foundation](https://github.com/Elefesys/ai-service-manager/actions/runs/51886000061/artifacts/17895349740) | Чистое дерево, 5 915 unit и 1 691 PostgreSQL прошли. |
| [Native Context](https://github.com/Elefesys/ai-service-manager/actions/runs/51886000061/artifacts/17888505866) | 112/112 в PostgreSQL, 516/516 проверок запуска. |
| [Chromium](https://github.com/Elefesys/ai-service-manager/actions/runs/51886000061/artifacts/17889588435) | 114 успешных запусков. 44 пропуска по условиям стенда M9/M10 и ширины окна. Сквозной D2 на обеих ширинах подтверждён отдельно C8. |

<a id="m11-2b-r1"></a>

## История · M11.2B-R1 · C2 · подтверждение уже оплаченного визита B

**Результат для пилота.** Клиент B внёс предоплату 500 ₽ за освободившееся время. В календаре мастера один визит в 16:00. В чате B должно быть одно принятое транспортом подтверждение именно этого визита. Сейчас последнее сообщение, полученное B, — ссылка на оплату. Отложить исправление нельзя, поскольку клиенту неизвестно, состоялась ли запись. [D2](#m11-2b-d2) остаётся BLOCKED. E1 пока не выдан.

**Старт.** Репозиторий `Elefesys/ai-service-manager`, ветка `c2/m11-2b-r1-paid-confirmation-context`. Начни со стартового коммита C0 с единственным родителем [main `09e7e2c8dacc5300a30ca321f4a9faef640d52d5`](https://github.com/Elefesys/ai-service-manager/commit/09e7e2c8dacc5300a30ca321f4a9faef640d52d5). Дерево продукта `c5b6aaa9c62bee4a1a6387605dcb4cb76e1e1d83`, [push/main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/50646440263), схема `0060`. В старте 11 путей. Реестр, этот документ, IMPL-011 и восемь файлов D1/D2 из [дерева C8 `a49261558d62abdfe6c9618078731825aeac0055`](https://github.com/Elefesys/ai-service-manager/tree/f41ff6056115faaa26ea77856b565d43d11c9d53). Копии сценариев и отчётов сохранены без изменений. C2 ведёт один Draft PR. Проверка доставки относится к C3 в рамках этого же исправления. C8 независимо проверит точный кандидат до слияния.

### Сначала воспроизведи C8-M11.2B-01

Прочитай [AGENTS.md](../../AGENTS.md), [реестр](../TASK_REGISTER.md#m11-current), [решение C0 и зависимости M3/M8/M9](../decisions/IMPL-011-m11-integration-freeze.md#m11-paid-confirmation), [первоначальные критерии D2](#m11-2b-d2) и [отчёт C8](https://github.com/Elefesys/ai-service-manager/blob/f41ff6056115faaa26ea77856b565d43d11c9d53/docs/tasks/M11_2B_D2_ACCEPTANCE.md). В отдельной `asm_test` используй PostgreSQL 18.6, UTF-8 / `en_US.UTF-8` / UTC, vector 0.8.6, btree_gist 1.8, Python 3.13 и [команды стенда](M11_2B_D2_ACCEPTANCE.md#воспроизведение). Собери frontend и подготовь Chromium. Внешние зависимости имитируются. Дождись естественного срока A. Не меняй время, историю, статусы, порядок событий или число запросов ради прохождения.

```bash
python -m pytest -c pyproject.toml -xqs tests/m11_2b_d2.py --tb=short
```

C8 трижды получил отказ на `0060`. Проверочный GET платежа B зафиксировал одно движение на 500 ₽. На этом шаге визитов 0. Отдельная команда `APPLY_PAID_HOLD` создаёт визит и [исходящее с Outbox](../../migrations/versions/0041_paid_hold_confirmation.py#L164). До вставки 16 сообщений и `CANONICAL_COMPLETE`. Собственное сообщение становится последним, история переходит в `CANONICAL_TRUNCATED`. [Область доставки](../../migrations/versions/0041_paid_hold_confirmation.py#L206) возвращает `NULL`, [воркер](../../backend/src/asm/messaging/worker.py#L386) остаётся без наблюдения прав, повторная проверка в `paid_hold_send_begin` даёт `NOT_ALLOWED`. Отправка не началась.

**Проверка C0, 22.12.2026.** На первом локальном стенде `C.UTF-8` привёл к отказу проверки профиля БД до запуска сценария. Пересоздал отдельную БД с локалью CI [`en_US.UTF-8`](M4_HANDOFF.md#L182), не меняя профиль. Переход `0059 → 0060`, проверка профиля `valid=true`. На исходном дереве C8 сценарий дошёл до [проверки отправки](../../tests/m11_a1_fixtures.py#L484) и повторил отказ за 242,41 с.

| Наблюдение C0 | Результат |
|---|---|
| Буферы и блок | XID 1181 и 1188, ожидание PID 256 за 257. Пересекающийся блок отклонён с 409, смежный создан с 200. Выбор B на 17:30 отклонён, предложено 17:45. |
| Естественное истечение | A удерживал 16:00 до 20:08:38.318801 UTC 21.12. В 20:08:44.297100 при выборе B прежняя занятость освобождена с `EXPIRED`. |
| Деньги и календарь B | Движение `01a29a38-83fe-7ab6-a1e4-91698a310258`. Затем визит `01a29a38-8449-7c8c-aa68-412f400e9c4b` в 16:00 по Москве, статус `CONFIRMED`. Одна обязанность `PREPAYMENT / REQUIRED` на 500 ₽. |
| Отказ | В чате `7020001` последним стало само сообщение `01a29a38-845b-772d-ad8d-552083ee5462`. Только `CONTEXT_COVERAGE_REQUIRED`. Поколение управления 2 совпало, соединение активно. Outbox `01a29a38-845b-77c3-8f27-42d54607dae6` перешёл из `PENDING` в `FAILED`. Задание `01a29a38-845d-75d5-bebf-33572f0bf399` завершилось `DEAD / NOT_ALLOWED`, наблюдений прав для подтверждения и попыток транспорта 0. |

**Классификация C0.** Дефект продукта на стыке M8 и M3. После отказа повтор, рестарт и финальные проверки OWNER API и Chromium остались `NOT RUN` у C8 и C0. Успешный CI исходного продукта этот случай не закрыл.

### Границы исправления и требуемые доказательства

1. Реализуй [узкое решение C0](../decisions/IMPL-011-m11-integration-freeze.md#m11-paid-confirmation) внутри проверок доставки `SEND_PAID_HOLD_CONFIRMATION`. За основу возьми [проверку первоначального подтверждения](../../migrations/versions/0050_scheduling_reminder_routes.py#L23). В `probe` и повторно в `begin` под штатными блокировками проверь исходный статус, адресата, точный текст, управление, политику, принадлежность визита и действующую занятость. Перед разрешением отправки проверь свежие права и окно ответа. Наблюдение Telegram остаётся вне транзакции. При другом исходящем, подмене текста, чужом клиенте, несовпадении цепочки или сомнении откажи. Не меняй глобальный предел и общие функции M3, не пропускай все отказы по первой причине. [Окно чтения](../../migrations/versions/0013_native_context.py#L1256) видит максимум 17 строк. Из него нельзя установить отсутствие 18-й. Докажи полноту остальных сообщений ограниченным чтением.
2. Адресная регрессия в PostgreSQL должна различать 15 прежних сообщений и своё подтверждение, 16 и своё, уже усечённую историю и чужую последнюю строку. В граничном успехе одновременно покажи отказ общего допуска M3 и разрешение только текущего шаблона B. Прежняя [регрессия M3](../../tests/test_m3_1_native_context_postgres.py#L953) по-прежнему блокирует обычную автоматическую отправку. Сохрани разрешённый `OWNER_TEXT`.
3. Проверь дополнительный `CONTEXT_INPUT_PENDING` вместе с `CONTEXT_COVERAGE_REQUIRED`, смену управления между probe и begin, отозванное право или закрытое окно, отмену и перенос. Покажи, что проверка дошла до соответствующей границы и не авторизовала отправку. Сверь [тесты M8](../../tests/test_m8_paid_hold_postgres.py#L574) и [восстановление M9](../../tests/test_m9_3_reminder_route_r3_postgres.py#L178). После сбоя до разрешения сохрани исходный Outbox. При `UNKNOWN` дополнительных вызовов 0.
4. Пройди неизменённый D2 на `0061`. У A истёкшее удержание, 0 движений, визитов и подтверждений. У B свои 500 ₽, один визит в 16:00, одна фискальная обязанность `REQUIRED`, одно принятое подтверждение в его чат. Исходный Outbox `SENT`, задание `SUCCEEDED`. Итого 11 принятых сообщений, 2 checkout POST. Повторы и рестарт сохраняют ID и счётчики. Финальный OWNER API и Chromium на обеих ширинах после перезагрузки показывают обе работы и блок мастера. Если откроется другой разрыв, зафиксируй его и верни C0 без расширения правок.

### Разрешённые пути и CI

- C0 резервирует только `migrations/versions/0061_paid_confirmation_context.py` поверх `0060`. Основная правка — внутренняя `platform.paid_hold_delivery_scope`. Отдельный приватный помощник допустим при необходимости. Проверки в `tests/test_m11_paid_confirmation_context.py` и `tests/test_m11_paid_confirmation_context_postgres.py`. Ожидаю решение без изменений Python-воркера, API и UI. Применённые миграции, RLS, права ролей, обработку денег и оформление визита сохрани. Проверь чистую установку, переход с заполненной `0060`, сохранность данных, каталог, права и предыдущие профили.
- Только для новой ревизии и сверки каталога разрешены `backend/src/asm/{foundation.py,telegram/provisioning.py}`, `scripts/{native_context_db_catalog.py,m2_4_browser_fixture.py,prepare_telegram_egress.py,test_telegram_egress.sh}` и нужные пути из `git grep -l -w 0060 09e7e2c8dacc5300a30ca321f4a9faef640d52d5 -- 'tests/*.py'`. В `tests/m11_a1.py` и `tests/m11_1b_fixtures.py` допускается исключительно замена проверки текущей ревизии `0060 → 0061`. Исторические проверки `0060` сохраняются. Никаких правок файлов D1/D2, документов C0, frontend, workflows или лимитов.
- Для допуска CI только `scripts/m4_runtime_db.py` и `tests/test_m4_runtime_db_runner.py`. Исходная проверка `m4-runtime-db` для новой ветки отклоняет PR с `POLZA_RUNTIME_EVENT_BRANCH`. До открытия PR реализуй собственный допуск по [схеме предыдущего среза](../../scripts/m4_runtime_db.py#L2912). Закрепи фактический номер PR, ветку, базу и дерево, SHA и дерево старта C0, единственного родителя, 11 путей старта, их неизменность, исчерпывающий список разрешённых изменений и схему `0061`. Не расширяй старые допуски. Проверь локально `pull_request` и `push/main` с обоими родителями и точным деревом. Проверь отказ при подмене ветки, номера, родителя, пути, содержимого доказательств, ревизии или дерева. Сверь номер при открытии и проверь фактический CI.
- Верни один Draft PR в `main`, head и дерево, команды, наблюдения до и после, ID, счётчики, результаты регрессий, миграций и GitHub Actions. Не вливай ветку C8, не сливай PR. Запрещены live Telegram, реальные AI, настоящий магазин, платные операции, реальные данные и production.

<a id="m11-2b-d2"></a>

## История M11.2B · D2 · C8 · [отказ при отправке подтверждения](M11_2B_D2_ACCEPTANCE.md)

**Что показать.** Клиент A удерживает 16:00. Визит B на 17:15 формально начинается после окончания работы A, но мастеру не хватает времени на подготовку. Проверить отказ, затем установку блока мастером и законную запись B на 16:00 после истечения удержания A. Для пилота важно и защитить занятое время, и вернуть свободное. Проверку проводим до перехода к поздней оплате.

**Старт.** Репозиторий `Elefesys/ai-service-manager`, ветка `c8/m11-2b-d2-buffers-block-expiry`. Единственный родитель стартового коммита C0 — [main `09e7e2c8dacc5300a30ca321f4a9faef640d52d5`](https://github.com/Elefesys/ai-service-manager/commit/09e7e2c8dacc5300a30ca321f4a9faef640d52d5), дерево продукта `c5b6aaa9c62bee4a1a6387605dcb4cb76e1e1d83`, схема `0060`. Старт содержит реестр, этот документ и четыре неизменённых файла [D1](https://github.com/Elefesys/ai-service-manager/commit/a8ad6c84380a6478c223b911e5a3e74b3d70a505) для повторного использования. Прочитай [AGENTS.md](../../AGENTS.md), [реестр](../TASK_REGISTER.md#m11-current), [матрицу](#journeys), [MVP §19.1](../architecture/06_MVP_SPEC.md#L496), [Spec §§12.5–12.9.1](../architecture/01_ARCHITECTURE_SPEC.md#L2159), [§18.12](../architecture/01_ARCHITECTURE_SPEC.md#L3300), [ADR-082–085](../architecture/02_ARCHITECTURE_DECISIONS.md#L590), [ADR-263–268](../architecture/02_ARCHITECTURE_DECISIONS.md#L1627), [IMPL-007](../decisions/IMPL-007-m7-pilot-scheduling.md), [IMPL-008](../decisions/IMPL-008-m8-pilot-payments.md), [IMPL-011](../decisions/IMPL-011-m11-integration-freeze.md). Зависимости — M7, M8, M10 и [принятый D1](#m11-2a-accepted).

### Условия одной проверки

Используй [стенд D1](M11_2A_D1_ACCEPTANCE.md#воспроизведение-и-границы) до `alembic upgrade 0060` включительно. Отдельная `asm_test`, PostgreSQL 18.6, Python 3.13, synthetic TEST. Один мастер и ресурс, два разных клиента и чата, одна будущая дата в `Europe/Moscow`. С 15:45 до 20:00, шаг 15 минут. У обоих фиксированная цена 4 000 ₽, длительность 65 минут, `FIXED_DEPOSIT` 500 ₽. До выдачи вариантов опубликуй штатную политику с буфером **10 минут до и 5 после**, сроком Offer 10 минут и Hold 3 минуты. Закрепи ревизии. Это тестовые настройки.

Получить обе цепочки от входящего сообщения, Resume, фото с подписью и знаний до заявки, оценки, доставленного предложения, явного согласия, заказа и сеанса через штатные обработчики. Подготовить можно исходные настройки бизнеса и подключения. Имитировать только внешние зависимости. SQL при сверке только на чтение. Никаких готовых заявок, календарных и денежных объектов. В [D1](../../tests/m11_2a_d1.py) заложены `NONE` и 15 минут до работы. В новых файлах учти отличия D2 и [оплату по удержанию](../../tests/m11_1b_fixtures.py#L495). При исчерпании синтетического допуска используй обычный новый допуск того же клиента с сохранением лимитов. Фиксируй события по ID источника, чата и команды.

| Выбор | Визит | Занятость с буферами |
|---|---|---|
| A на 16:00 | 16:00–17:05 | 15:50–17:10 |
| B на 17:15 | 17:15–18:20 | 17:05–18:25 |
| B на 17:30 | 17:30–18:35 | 17:20–18:40 |
| B на 17:45 | 17:45–18:50 | 17:35–18:55 |

C0 сверил интервалы и фильтрацию [расчётом на main](../../backend/src/asm/scheduling/conversation.py#L169). Для B используй запрос «На завтра после обеда, но не раньше 17:15» и [имитатор намерения](../../tests/test_m7_scheduling_intents_postgres.py#L64). Время, доступность и коды формирует продукт. Выбор только из действительно доставленных вариантов.

### Критерии D2

1. **Только буферы.** Оба списка доставлены до бронирования. A выбирает 16:00, B выбирает 17:15 по своим кодам. Визиты не пересекаются. Пересекаются только буферы с 17:05 до 17:10. Воспроизведи конкуренцию транзакций PostgreSQL с A первым, как в [D1](../../tests/m11_2a_d1_fixtures.py#L234). Сопоставь PID, XID, ожидание и сохранённые действия. Исключи отказ по сроку, правам или неверному коду. У A одно действующее удержание, одна занятость, исходный срок и одна ссылка на 500 ₽ без подтверждения визита. Не оплачивай A. У B `OPTION_UNAVAILABLE`, 0 удержаний и ссылок, доставлены 17:30 и 17:45.
2. **CalendarBlock в обоих порядках.** Пока удержание A действительно, мастер через OWNER API пытается закрыть 17:05–17:10. Ожидается `409 CALENDAR_CONFLICT` со ссылкой на удержание A. Его ID и срок не меняются. Затем мастер закрывает 17:10–17:30. Соприкосновение с концом занятости A разрешено. Теперь B выбирает 17:30 из уже полученного списка. Блок задевает подготовку B. Требуется повторная проверка, отказ без нового Hold или checkout и ответ со свободным 17:45. Не передавай клиенту ID блока или чужие данные. Сохрани этот блок до конца. [Проверки M7](../../tests/test_m7_scheduling_holds_postgres.py#L579).
3. **Истечение без ручной очистки.** До срока A клиент B снова запрашивает время после обеда без ограничения 17:15. В списке нет занятых 16:00 и 17:30. После достижения исходного `expires_at` по часам PostgreSQL запросить свежие варианты B. Не запускать отдельную очистку, не освобождать Hold вручную и не менять часы, сроки, строки или задания. В 16:00 снова можно записаться. B явно выбирает новый код. Докажи, что прежняя занятость A получила `release_reason=EXPIRED`, новый Hold B имеет свой ID, а действующий блок сохранился. Различай исчезновение истёкшего Hold из выдачи и фактическую очистку при захвате. [Правило](../architecture/01_ARCHITECTURE_SPEC.md#L2201) · [проверка срока](../../tests/test_m7_scheduling_holds_postgres.py#L723).
4. **Законная запись B.** До оплаты у B одно новое удержание и своя ссылка без подтверждения. Только для B через имитатор магазина провести своевременные 500 ₽. Отделить проверочный GET от последующей обработки. Одно движение B, один подтверждённый визит B в 16:00, одно принятое подтверждение в его чат. У A нет движения, визита и подтверждения. Повтори исходные события выбора и уведомление B с прежними ID, перезапусти воркеры. Сверь ID, Outbox, попытки, вызовы магазина, денежные и фискальные эффекты до и после. Дублей, лишних POST, утечек и `DEAD` 0. В OWNER API и Chromium 1280×720 и 393×727 после перезагрузки мастер видит правильного клиента, время, блок и состояние исходной работы A.

**Результат C8.** Один коммит в своей ветке. Разрешены только `tests/m11_2b_d2.py`, при необходимости `tests/m11_2b_d2_fixtures.py`, `frontend/e2e/m11-2b-d2.mjs` и `docs/tasks/M11_2B_D2_ACCEPTANCE.md`. Сохрани воспроизводимую команду.

```bash
python -m pytest -c pyproject.toml -xqs tests/m11_2b_d2.py --tb=short
```

Верни PASS / FAIL / BLOCKED, ссылку на отчёт, команды, версии, обе цепочки ID, время БД, интервалы, результаты проверок и счётчики. Укажи SHA и дерево доказательств отдельно от продукта. При первом разрыве воспроизведи его адресно, укажи причину, владельца и последнее успешное действие. Недостигнутое пометь NOT RUN. Не меняй продукт, старые сценарии, миграции, документы C0 или CI. Ветка служит для доказательств. Для PR ожидается `POLZA_RUNTIME_EVENT_BRANCH`. Не открывай PR и не сливай ветку. E1/E2, поздняя оплата A и другие варианты пока не выданы. Настоящий магазин [#81](https://github.com/Elefesys/ai-service-manager/issues/81), live Telegram, реальные AI, данные пользователей и production исключены.

<a id="m11-2a-accepted"></a>

## M11.2A · D1 · PASS · решение C0 от 21 декабря 2026 года

C0 принял [отчёт C8](https://github.com/Elefesys/ai-service-manager/blob/a8ad6c84380a6478c223b911e5a3e74b3d70a505/docs/tasks/M11_2A_D1_ACCEPTANCE.md) на [продукте `09e7e2c8dacc5300a30ca321f4a9faef640d52d5`](https://github.com/Elefesys/ai-service-manager/commit/09e7e2c8dacc5300a30ca321f4a9faef640d52d5), дерево `c5b6aaa9c62bee4a1a6387605dcb4cb76e1e1d83`, схема `0060`. В [коммите доказательств](https://github.com/Elefesys/ai-service-manager/commit/a8ad6c84380a6478c223b911e5a3e74b3d70a505) изменены только четыре разрешённых файла. Дерево доказательств `036702018d3db35578e65ff3569e0a14def37c48`. Продукт остался прежним, [push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/50646440263) 12/12. [Python](../../tests/m11_2a_d1.py) · [синхронизация](../../tests/m11_2a_d1_fixtures.py#L201) · [Chromium](../../frontend/e2e/m11-2a-d1.mjs) · [исходное поручение](#m11-2a-d1).

Два клиента получили разные коды на один интервал одного ресурса. PostgreSQL показал ожидание PID 304 за 305 на общей блокировке `CONFIGURATION_V1` внутри `scheduling_intent_command`. До commit A на стадии `FINISH` транзакция B ожидала на `OBSERVE`. XID 1182 и 1188 совпали с сохранёнными действиями. Это доказывает пересечение транзакций команды. Ожидание непосредственно на исключающем ограничении Allocation не заявляется. Оба варианта были действительны, права проверены.

При `NONE` на 16:00 создан один визит A. У B после `OPTION_UNAVAILABLE` не было занятости и подтверждения. Из ответа с вариантами 17:30 и 17:45 он выбрал первый код. Итоговые интервалы с буферами 15:45–17:10 и 17:15–18:40. До и после повтора трёх webhook и запуска двух новых воркеров одинаковые ID, два визита, семь отправок, два подтверждения, 0 денежных эффектов и 0 `DEAD`. Обе работы проверены в OWNER API и Chromium на двух ширинах после перезагрузки.

Пределы вывода — один бизнес, один мастер, один ресурс и два синтетических подключения Telegram. Сценарий синхронизировал воркеры и определил порядок входа в транзакции. Для B после расхода 4/4 выдан новый штатный допуск `EVAL_ONLY` к тому же диалогу без повышения лимита. Общая маршрутизация двух чатов одного подключения, живой Telegram и наступление сроков напоминаний в этот результат не входят. [ADR-172](../architecture/02_ARCHITECTURE_DECISIONS.md#L1120) сохраняется.

<a id="m11-2a-d1"></a>

## История M11.2A · D1 · C8 · [два клиента выбрали 16:00](M11_2A_D1_ACCEPTANCE.md)

**Первый показ.** Два клиента одного мастера получили коды на одно и то же время, 16:00 в один день. При одновременном выборе только один получает подтверждение на 16:00. Другой видит конфликт и свободные замены. Только после его нового выбора мастер видит две записи на разное время. До пилота нужно исключить двойную запись и подтверждение занятого времени. Откладывать эту проверку нельзя.

**Старт.** Репозиторий `Elefesys/ai-service-manager`, ветка доказательств `c8/m11-2a-d1-slot-race`. Единственный родитель стартового коммита C0 — [main `09e7e2c8dacc5300a30ca321f4a9faef640d52d5`](https://github.com/Elefesys/ai-service-manager/commit/09e7e2c8dacc5300a30ca321f4a9faef640d52d5), дерево продукта `c5b6aaa9c62bee4a1a6387605dcb4cb76e1e1d83`. На старте отличаются только [реестр](../TASK_REGISTER.md#m11-current) и этот файл. Схема `0060`, PostgreSQL 18.6, Python 3.13, synthetic TEST. Зависимости — [M11.1B](#m11-1b-integrated), M6, [M7](M7_3C_ACCEPTANCE.md), M8 и M10. Прочитай [AGENTS.md](../../AGENTS.md), [GJ-D](../architecture/06_MVP_SPEC.md#L473), [Spec §§12.5–7](../architecture/01_ARCHITECTURE_SPEC.md#L2159), [§18.12](../architecture/01_ARCHITECTURE_SPEC.md#L3300), [ADR-082–085](../architecture/02_ARCHITECTURE_DECISIONS.md#L590), [ADR-263–266](../architecture/02_ARCHITECTURE_DECISIONS.md#L1627), [IMPL-007](../decisions/IMPL-007-m7-pilot-scheduling.md), [IMPL-011](../decisions/IMPL-011-m11-integration-freeze.md) и [матрицу](#journeys).

**Условия прогона.** В отдельной `asm_test` используй [подготовку C8](https://github.com/Elefesys/ai-service-manager/blob/0f9bdc00c5f190ba57fdd566cebf91a52e453f03/docs/tasks/M11_1B_C1_R5_ACCEPTANCE.md#команды-и-границы) до `alembic upgrade 0060` включительно. Обычные часы и сроки. Для обеих работ один ресурс, одна опубликованная услуга, `terms("NONE", fixed_price(400_000))` из [фикстуры условий](../../tests/m8_payment_obligation_fixtures.py#L24), 4 000 ₽ и 65 минут. Сохрани [расписание](../../tests/m11_1b_fixtures.py#L70) в `Europe/Moscow` с 15:45 до 20:00, шаг 15 минут, буферы 15 до и 5 после. Запрос «На завтра после обеда» для одной будущей даты у обоих.

C0 проверил [расчёт вариантов](../../backend/src/asm/scheduling/conversation.py#L169) на коде main. При 90 минутах из A3 после занятия 16:00 до 18:00 не остаётся подходящего начала. При 65 минутах занято 15:45–17:10, расчёт даёт 17:30 и 17:45. Это проверка условий стенда. В сквозном прогоне возьми коды и время только из фактически принятых имитатором сообщений.

### Что должен доказать C8

1. Создай два разных Telegram-чата одного бизнеса с разными ID клиентов и событий. Для каждого пройди от нового входящего сообщения через Resume, фото с подписью, Vision, знания и заявку с источниками до оценки, доставленного Quote, согласия по своему коду, заказа и сеанса. Используй [A1](../../tests/m11_a1.py), [A3](../../tests/m11_1b.py#L201) и [цепочку согласия и выбора](../../tests/m11_1b_fixtures.py#L385) как ориентиры. Подготовить можно только бизнес, знания, условия, расписание, доступы TEST и внешние имитаторы. Штатные API, воркеры и PostgreSQL. Используй SQL только для чтения при сверке результатов. Не создавай готовые рабочие объекты и не подменяй решение сервера.
2. До выбора сверь два доставленных списка с 16:00, разные Offer и Option, правильные адресаты, один ресурс и один абсолютный интервал. Занятостей, удержаний и визитов 0. Для каждого диалога используй его [штатный синтетический допуск v9](../../tests/m11_a1.py#L243). У каждого клиента должен быть собственный допуск. До Resume используй обычную обработку первого сообщения без AI. Если из-за привязки сеанса остановился штатный путь, отдели проблему стенда от дефекта продукта и сообщи точное место отказа.
3. Подай два сообщения «Выбираю S-…» со своими кодами. Доведи их до конкурирующих транзакций на двух соединениях в одной БД при ещё действующих вариантах и правах. Зафиксируй одновременность именно на операции бронирования, например через [штатную точку перед commit](../../backend/src/asm/ai/database.py#L406) и [ожидание в PostgreSQL](../../tests/test_m7_scheduling_holds_postgres.py#L144). Синхронизация тестом может задержать выполнение, не меняя результат команды. Два последовательных выбора или одновременный запуск двух HTTP-запросов без свидетельства конкуренции в БД не закрывают D1.
4. Победителем может быть любой клиент. До выбора замены на 16:00 должны быть один Hold, преобразованный в визит `Appointment / CONFIRMED`, одна действующая `ResourceAllocation` и одно доставленное подтверждение тому же клиенту. У второго клиента 0 удержаний, записей и подтверждений, результат `OPTION_UNAVAILABLE` и полученное сообщение со свободными вариантами без чужих данных. Исключи истечение варианта, неверный код и потерю прав как причину отказа. Выбери первый подходящий код именно из нового ответа. Проверь две непересекающиеся занятости с буферами, два разных подтверждённых визита, по одному подтверждению на свой чат. Первая запись сохранила ID и время. При `NONE` обязательств, checkout, обращений в магазин, движений и фискальных обязанностей 0.
5. Повтори исходные события выбора с прежними ID, включая выбор замены, и перезапусти воркеры. Сверь ID, число фактических отправок, состояния Outbox и заданий до и после. Дополнительных записей, занятостей, отправок и `DEAD` 0. Через OWNER API и Chromium 1280×720 и 393×727 открой обе работы мастера в календаре, сверь клиента, заявку, сеанс, время и статус после перезагрузки. Если снова упадёт `booking-select`, сохрани первый сбой, результат запроса и состояние страницы без персональных данных.

**Результат.** Один коммит только в своей ветке. Разрешены `tests/m11_2a_d1.py`, при необходимости `tests/m11_2a_d1_fixtures.py`, `frontend/e2e/m11-2a-d1.mjs` и `docs/tasks/M11_2A_D1_ACCEPTANCE.md`. Сохрани команду из чистой копии.

```bash
python -m pytest -c pyproject.toml -xqs tests/m11_2a_d1.py --tb=short
```

Верни ссылку на отчёт, PASS / FAIL / BLOCKED, команды, версии, две цепочки ID, наблюдение конкуренции, счётчики и обе ширины. Укажи SHA и дерево доказательств отдельно от продукта. При первом разрыве воспроизведи его адресно, укажи последнюю успешную операцию, ожидание, факт, причину и владельца. Остальное пометь NOT RUN. Не исправляй продукт, не меняй прежние тесты, миграции, документы C0, CI и допуски. Эта ветка не предназначена для PR, ожидаемый отказ `m4-runtime-db` — `POLZA_RUNTIME_EVENT_BRANCH`. Не открывай PR и не сливай ветку. Только D1. D2 и дальнейшие задачи пока не выданы. Реальные внешние доступы, данные мастера, платные операции и production исключены.

<a id="m11-1b-integrated"></a>

## M11.1B · INTEGRATED / VERIFIED · решение C0 от 21 декабря 2026 года

Принято в synthetic TEST. [A2–A5 и B1](M11_1B_ACCEPTANCE.md) прошли на `9cf3f57`. [B2 и контрольный B1](#m11-1b-b2-integrated) приняты после #102. По C1 закрыты [отказ передачи](M11_1B_C1_ACCEPTANCE.md) и [отсутствие причины и перехода к фото](https://github.com/Elefesys/ai-service-manager/blob/2f36abf15472f0ad12a664db3d9adeec21b8ddd5/docs/tasks/M11_1B_C1_R4_ACCEPTANCE.md). Вместе с [A1](#m11-1a-r3) это 8 разных вариантов. Результаты прежних деревьев сохраняют свою исходную привязку.

**C1 · PASS.** В [независимом прогоне C8](https://github.com/Elefesys/ai-service-manager/blob/0f9bdc00c5f190ba57fdd566cebf91a52e453f03/docs/tasks/M11_1B_C1_R5_ACCEPTANCE.md) запрос на перекрытие дал одну задачу с актуальным источником. На двух ширинах до и после перезагрузки мастер открыл фото нужного клиента 4/4. Внутренний ответ закрыл задачу без отправки. После takeover по той же цепочке прошли один Outbox и одно принятое имитатором уточнение, ID `99001`. Черновик мастера для второго клиента сохранился при переключении диалогов на странице. Отправок второму клиенту 0. Повтор webhook и новый воркер сохранили ID, один Vision, одну генерацию и одну отправку. Коммерческих действий 0. Повтор проверен до срока таймеров. Второй диалог подготовлен без AI. Два одновременно работающих AI-сеанса в C1 не проверялись. [Сценарий](https://github.com/Elefesys/ai-service-manager/blob/0f9bdc00c5f190ba57fdd566cebf91a52e453f03/tests/m11_1b_c1_r5.py) · [Chromium](https://github.com/Elefesys/ai-service-manager/blob/0f9bdc00c5f190ba57fdd566cebf91a52e453f03/frontend/e2e/m11-1b-c1-r5.mjs).

**Интеграция [#103](https://github.com/Elefesys/ai-service-manager/pull/103).** У [main `09e7e2c8dacc5300a30ca321f4a9faef640d52d5`](https://github.com/Elefesys/ai-service-manager/commit/09e7e2c8dacc5300a30ca321f4a9faef640d52d5) родители [`04bb27b9174c0230a4ddf652455380d688ae416c`](https://github.com/Elefesys/ai-service-manager/commit/04bb27b9174c0230a4ddf652455380d688ae416c) и [`2793a93bbe6d7e149228297f4eb439dd1dd9767a`](https://github.com/Elefesys/ai-service-manager/commit/2793a93bbe6d7e149228297f4eb439dd1dd9767a). Продукт C8, проверочное слияние и main имеют дерево `c5b6aaa9c62bee4a1a6387605dcb4cb76e1e1d83`. [CI PR](https://github.com/Elefesys/ai-service-manager/actions/runs/50613218914) и отдельный [push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/50646440263) прошли по 12/12 с первой попытки. C0 сверил SHA-256 четырёх архивов и восстановил дерево из исходников Foundation.

| Проверка main | Результат |
|---|---|
| [m4-runtime-db](https://github.com/Elefesys/ai-service-manager/actions/runs/50646440263/artifacts/17374337722) | 89 путей, каталог `0060`, 611 функций, 128 таблиц, 160/160 отдельных проверок M4 |
| [native-context-db](https://github.com/Elefesys/ai-service-manager/actions/runs/50646440263/artifacts/17374434037) | 112/112, pytest exit 0 |
| [Foundation](https://github.com/Elefesys/ai-service-manager/actions/runs/50646440263/artifacts/17383134838) | 5 888 unit и 1 675 PostgreSQL, включая 15/15 проверок передачи, рабочее дерево чистое |
| [Chromium](https://github.com/Elefesys/ai-service-manager/actions/runs/50646440263/artifacts/17376122722) | 114/114. Причина первоначального сбоя `booking-select` в M10 остаётся неизвестной |

<a id="m11-1b-r5-c8"></a>

## История M11.1B-R5 · C8 · от фото до одного ответа мастера · [PASS](https://github.com/Elefesys/ai-service-manager/blob/0f9bdc00c5f190ba57fdd566cebf91a52e453f03/docs/tasks/M11_1B_C1_R5_ACCEPTANCE.md)

**Первый показ.** У мастера открыта переписка второго клиента с черновиком. Из карточки «Перекрытие старой татуировки» он открывает исходное фото автора вопроса про розу, уточняет размер татуировки и видит свой ответ в нужной переписке. Второй клиент ничего не получает. Повтор и рестарт сохраняют одну отправку. Для пилота нужно исключить ошибку адресата и потерю ответа. Эту проверку проводим до слияния.

**Кандидат.** Репозиторий `Elefesys/ai-service-manager`, [Draft #103](https://github.com/Elefesys/ai-service-manager/pull/103), база `main` [`04bb27b`](https://github.com/Elefesys/ai-service-manager/commit/04bb27b9174c0230a4ddf652455380d688ae416c). Проверяй продукт [`2793a93bbe6d7e149228297f4eb439dd1dd9767a`](https://github.com/Elefesys/ai-service-manager/commit/2793a93bbe6d7e149228297f4eb439dd1dd9767a), дерево `c5b6aaa9c62bee4a1a6387605dcb4cb76e1e1d83`, схема `0060`. Ветка `c8/m11-1b-r5-cover-up-reply`. Сверь единственного родителя старта C0 с продуктом. Отличия старта — этот файл, [реестр](../TASK_REGISTER.md#m11-current), [Python](https://github.com/Elefesys/ai-service-manager/blob/0f9bdc00c5f190ba57fdd566cebf91a52e453f03/tests/m11_1b_c1_r5.py) и [Chromium](https://github.com/Elefesys/ai-service-manager/blob/0f9bdc00c5f190ba57fdd566cebf91a52e453f03/frontend/e2e/m11-1b-c1-r5.mjs). Если head PR изменится, сообщи C0 и сохрани привязку результатов к фактическому кандидату.

### Что проверил C0 20 декабря

В [R5](https://github.com/Elefesys/ai-service-manager/compare/bc5635a3e80ec24a4f2f82305c061773d37bfe41...2793a93bbe6d7e149228297f4eb439dd1dd9767a) изменены пять разрешённых файлов кабинета поверх [двух файлов допуска C0](https://github.com/Elefesys/ai-service-manager/commit/bc5635a3e80ec24a4f2f82305c061773d37bfe41). Дерево [проверочного слияния](https://github.com/Elefesys/ai-service-manager/commit/744180df8d6fb3fe691bd69ab891e62fac74f253) совпадает с продуктом. На момент передачи в [Actions](https://github.com/Elefesys/ai-service-manager/actions/runs/50613218914) успешны 11 из 12 заданий, [Foundation](https://github.com/Elefesys/ai-service-manager/actions/runs/50613218914/job/156179692290) выполняется. [m4-runtime-db](https://github.com/Elefesys/ai-service-manager/actions/runs/50613218914/artifacts/17361530924) подтвердил 89 путей и 160/160, [native-context-db](https://github.com/Elefesys/ai-service-manager/actions/runs/50613218914/artifacts/17361681367) прошёл, [browser](https://github.com/Elefesys/ai-service-manager/actions/runs/50613218914/artifacts/17363755119) прошёл 114/114. Итог CI сверяет C0. Ветка C8 только для доказательств, отдельного допуска для PR у неё нет. Ожидаемый отказ `POLZA_RUNTIME_EVENT_BRANCH` сохраняется.

PostgreSQL 18.6, `0059 → 0060`, Chromium 140. Сборка, typecheck, 112/112 тестов двух панелей и неизменённый [сценарий R4](https://github.com/Elefesys/ai-service-manager/blob/2f36abf15472f0ad12a664db3d9adeec21b8ddd5/tests/m11_1b_c1_r4.py) прошли. В расширенном прогоне C0 по команде ниже сообщение `01a29398-ab59-753e-baca-d4006820b302`, файл `01a29398-ab5c-7aae-8ed1-bd9dd4a744ad` и задача `01a29398-b5e2-782e-a2c1-57d37f0654a9` принадлежат диалогу `01a29398-a299-7c3e-a3b1-5cfd24374da3`. Четыре перехода дали четыре штатных разрешения HTTP 200 и исходное фото 64×96 с тем же SHA-256. Возврат к запросу и сохранение чужого черновика в его диалоге прошли 4/4. Режим `AI`, одна задача `PENDING` v1, три исходных таймера, отправок и коммерческих эффектов 0. Прогон заканчивается **до ответа мастера**.

Второй клиент того же бизнеса нужен для проверки выбора диалога. В пробном запуске передача его первого входящего сообщения AI-воркеру первого клиента до Resume второго дала `NOT_ALLOWED`. В сохранённом сценарии начальное сообщение проходит через webhook и штатный воркер без AI, как в [подготовке первого диалога](../../tests/m11_1b_fixtures.py#L172). Совместную обработку двух диалогов одним AI-воркером этот прогон не проверяет.

### Независимая приёмка C8

Основание — [AGENTS.md](../../AGENTS.md), [GJ-C](../architecture/06_MVP_SPEC.md#L470), [Spec §23.18](../architecture/01_ARCHITECTURE_SPEC.md#L4293), [ADR-171](../architecture/02_ARCHITECTURE_DECISIONS.md#L1113), [ADR-262](../architecture/02_ARCHITECTURE_DECISIONS.md#L1620), [IMPL-011](../decisions/IMPL-011-m11-integration-freeze.md), [матрица C1](#journeys), [отчёт C8 на R4](https://github.com/Elefesys/ai-service-manager/blob/2f36abf15472f0ad12a664db3d9adeec21b8ddd5/docs/tasks/M11_1B_C1_R4_ACCEPTANCE.md) и [решение R5](#m11-1b-r5). Зависимости — M3, M5, M10 и передача Telegram v9 из R4.

1. В чистой копии на отдельной `asm_test` повтори [подготовку стенда](https://github.com/Elefesys/ai-service-manager/blob/2f36abf15472f0ad12a664db3d9adeec21b8ddd5/docs/tasks/M11_1B_C1_R4_ACCEPTANCE.md#команды-и-границы) до `alembic upgrade 0060` включительно. Собери frontend из кандидата. Python 3.13, PostgreSQL 18.6, synthetic TEST, обычные часы и штатные тайм-ауты. Проверь исходный код сценария C0 и расширь его до одной непрерывной цепочки. Подготовка только исходных условий бизнеса. БД, API, воркеры и Chromium штатные, SQL для наблюдения только на чтение. Внешние зависимости имитируются. Без реальных данных, подключений, платных операций и production.
2. После Resume подай новый webhook v9 с подписью и фото. Проследи ID и версии от приёма до Vision, генерации, текущей задачи `COVER_UP / OWNER_HANDOFF` и источника факта «розой» в OWNER API. До решения мастера исходящих 0. Из другой переписки с черновиком в Chromium 1280×720 и 393×727 до и после перезагрузки проверь причину, точное сообщение, открытие фото и возврат. Проверь сохранность черновика и отсутствие отправок. Сверь по изменениям и адресным тестам отказы на устаревший или чужой источник и запоздалый результат чтения.
3. Сохрани замер до ответа. После проверки черновика снова выбери исходный диалог и проверь адресата. Через кабинет задай один вопрос, например «Какого размера старая татуировка в сантиметрах?». Если требуется, штатно возьми управление при действующем праве ответа. Различай сохранение внутреннего решения, постановку в Outbox и принятие `sendMessage` имитатором Telegram. Покажи, что именно видит мастер, и сверь фактический текст, chat ID, соединение и идентификатор принятого сообщения. Перезагрузи кабинет на обеих ширинах без второй отправки. Никаких внутренних сведений или чужого текста клиенту, обещаний выполнимости, цены, длительности или записи. Заявок, Quote, заказов, сеансов, удержаний, обращений в магазин, движений, визитов и подтверждений 0.
4. Повтори исходный webhook `100002` с тем же содержимым и перезапусти воркер. Сверь прежние ID, окончательные состояния задачи, её таймеров, очереди и счётчики до и после. Для автора фото всего один Vision, одна генерация, одна передача и один принятый ответ. Для второго клиента отправок 0. При первом разрыве воспроизведи его адресно, укажи последнюю успешную операцию, ожидание, факт, причину и владельца. Остальное пометь NOT RUN. Не подставляй состояние, права или успешную доставку.
5. Независимо сверь [допуск CI](https://github.com/Elefesys/ai-service-manager/commit/bc5635a3e80ec24a4f2f82305c061773d37bfe41) и артефакты #103. Сохраняются ограничения на базу, ветку, предка R4, дерево и пути. Целевые проверки при необходимости — `python -m pytest -c pyproject.toml -q tests/test_m4_runtime_db_runner.py -k cover_up_handoff --tb=short`. Повтор всего CI, аудита M8 и уже принятых A/B не нужен.

```bash
python -m pytest -c pyproject.toml -xqs tests/m11_1b_c1_r5.py --tb=short
```

**Результат C8.** Один коммит в своей ветке. Разрешены только `tests/m11_1b_c1_r5.py`, `frontend/e2e/m11-1b-c1-r5.mjs` и `docs/tasks/M11_1B_C1_R5_ACCEPTANCE.md`. Верни PASS / FAIL / BLOCKED, ссылку на отчёт, команды для чистой копии, ID и счётчики одной цепочки, результаты обеих ширин, SHA и дерево доказательств отдельно от продукта. Не публикуй секреты, подписанные URL и токены. Не меняй продукт, CI и поручение. PR не создавай, #103 не меняй и не сливай. M11.1B остаётся BLOCKED до решения C0.

<a id="m11-1b-r5"></a>

## История M11.1B-R5 · C5 · переход из карточки к исходному фото передан на проверку

**Первый показ.** Из «Запросов владельцу» мастер открывает карточку, видит «Перекрытие старой татуировки», переходит к исходному сообщению с вопросом про розу и открывает фото в переписке. Проверь тот же переход, когда выбран другой клиент. Сейчас мастеру приходится искать обращение по UUID. Для пилота это риск оценить чужую работу или оставить клиента без ответа. Исправление нужно до слияния.

**Кандидат.** Продолжи [Draft #103](https://github.com/Elefesys/ai-service-manager/pull/103) в `Elefesys/ai-service-manager`, ветка `c4/m11-1b-r4-cover-up-handoff`. Исходный head [`4a20a6fa91c680cbb6873efe6144f67a5a17f2ef`](https://github.com/Elefesys/ai-service-manager/commit/4a20a6fa91c680cbb6873efe6144f67a5a17f2ef), дерево `59cf227da3fcb35b45c31dd0ef1c810e843dc4fb`. База main `04bb27b9174c0230a4ddf652455380d688ae416c`, схема кандидата `0060` поверх `0059`. Зависимости — M3, M5, M10, [R4](#m11-1b-r4). Прочитай [AGENTS.md](../../AGENTS.md), [MVP GJ-C](../architecture/06_MVP_SPEC.md#L470), [Spec §23.18](../architecture/01_ARCHITECTURE_SPEC.md#L4293), [ADR-171](../architecture/02_ARCHITECTURE_DECISIONS.md#L1113), [IMPL-011](../decisions/IMPL-011-m11-integration-freeze.md) и [строку C1](#journeys). Принятые решения сохраняются.

### C8-M11.1B-05 · воспроизведено C8 и C0

[Независимая проверка](https://github.com/Elefesys/ai-service-manager/blob/2f36abf15472f0ad12a664db3d9adeec21b8ddd5/docs/tasks/M11_1B_C1_R4_ACCEPTANCE.md) подтвердила исправление `C8-M11.1B-04` до OWNER API. [CI R4](https://github.com/Elefesys/ai-service-manager/actions/runs/50506330525) прошёл 12/12. C0 повторил новый отказ на отдельной PostgreSQL 18.6 после `0059 → 0060`, Python 3.13, Chromium 140. Тест остановился на [проверке карточки](https://github.com/Elefesys/ai-service-manager/blob/2f36abf15472f0ad12a664db3d9adeec21b8ddd5/tests/m11_1b_c1_r4.py#L281). На 1280×720 и 393×727 до и после перезагрузки видны общий вопрос и «розой» с UUID. Во всех четырёх наблюдениях причина скрыта, действий для открытия источника 0. Задача `01a291fa-fbfd-7e02-8df4-8eebd478ea6c` остаётся `PENDING`. Сообщение `01a291fa-f21d-7c79-b593-75c95d5bbe13`. Отправок, Outbox и коммерческих эффектов 0.

Дефект интерфейса. [Разбор ответа](../../frontend/src/escalation-api.ts#L78) сохраняет категорию, статус и источник факта. [Карточка](../../frontend/src/EscalationsPanel.tsx#L181) выводит общий вопрос и идентификаторы. Навигации к факту нет. В `#103` до R5 изменений `frontend/src` не было. Ответ мастера, принятие транспортом, сквозной повтор и рестарт ещё не проверены.

Сначала воспроизведи отказ на R4. В отдельной рабочей копии [C8](https://github.com/Elefesys/ai-service-manager/commit/2f36abf15472f0ad12a664db3d9adeec21b8ddd5) используй [условия и команды стенда](https://github.com/Elefesys/ai-service-manager/blob/2f36abf15472f0ad12a664db3d9adeec21b8ddd5/docs/tasks/M11_1B_C1_R4_ACCEPTANCE.md#команды-и-границы). Для проверки после изменения наложи только [Python](https://github.com/Elefesys/ai-service-manager/blob/2f36abf15472f0ad12a664db3d9adeec21b8ddd5/tests/m11_1b_c1_r4.py) и [Chromium](https://github.com/Elefesys/ai-service-manager/blob/2f36abf15472f0ad12a664db3d9adeec21b8ddd5/frontend/e2e/m11-1b-c1-r4.mjs) из указанного коммита C8 без правок на чистую копию нового продукта и пересобери frontend. Файлы доказательств в #103 не переноси.

```bash
python -m pytest -c pyproject.toml -xqs tests/m11_1b_c1_r4.py --tb=short
```

### Критерии R5

1. Основание для подписи — текущая сводка `PRELIMINARY_INTAKE_OWNER_V1` с `summary_current=true`, `COVER_UP / OWNER_HANDOFF`. Покажи причину простыми словами и явное действие, например «Открыть исходное сообщение». Общий `reason=OWNER_DECISION_REQUIRED` и текст клиента сами по себе не определяют тип работы. Не обещай возможность, цену, длительность или запись.
2. По действию из карточки выбери точный диалог и сфокусируй то входящее сообщение, на которое ссылается `facts[].source.message_id`. Сохрани связь с версией источника и актуальность задачи. Используй существующие [связь панелей](../../frontend/src/App.tsx#L287), [историю и фокус сообщения](../../frontend/src/MessagingPanel.tsx#L127) и [доступ к фото](../../frontend/src/MessagingPanel.tsx#L294). Допустима штатная отдельная кнопка «Открыть изображение». Ссылки на файл не сохраняй и не печатай.
3. Проверь Workspace, Business, клиента и диалог. При устаревшей сводке, изменённом или недоступном источнике не показывай прежние сведения как актуальные. Чужой диалог и первое попавшееся фото открывать нельзя. Запоздалое чтение после смены задачи, бизнеса или пользователя не должно возвращать прежнее содержимое. Не теряй набранный ответ и не переноси его другому клиенту. При необходимости останови переход с понятным объяснением.
4. На обеих ширинах до и после перезагрузки **нажми** новое действие, сверь ID, подпись, фактическое открытие соответствующего изображения и возможность вернуться к задаче. Сценарий C8 из R4 проверяет наличие действия, клика в нём нет. Сохрани адресную регрессию в тестах интерфейса. Проверь успешный переход из другого диалога, недоступный или изменённый источник и поздний ответ после смены выбора. Допустима имитация внешнего хранилища поверх штатного разрешения на чтение. Подставлять карточку, источник или выдачу доступа в сквозной проверке нельзя.
5. Навигация не сохраняет решение, не меняет режим разговора и не отправляет сообщение. Одна задача, тот же клиент, 0 дополнительных отправок и коммерческих эффектов. «Сохранить внутренний ответ» остаётся внутренним решением. Доставку одного уточнения и повтор после рестарта независимо проверит C8 на новом кандидате. Если обнаружен другой разрыв, верни C0 точное воспроизведение без расширения области работ.

### Разрешённые пути и CI #103

- C5 меняет только необходимые файлы `frontend/src/{App,EscalationsPanel,MessagingPanel}.tsx` и соответствующие `.test.tsx`. Не меняй API, backend, миграции, полномочия, workflows, тайм-ауты и старые проверки ради прохождения CI. Только synthetic TEST. Реальные Telegram, AI, ЮKassa, данные клиентов и production исключены.
- [Готовый коммит C0](https://github.com/Elefesys/ai-service-manager/commit/bc5635a3e80ec24a4f2f82305c061773d37bfe41) имеет единственным родителем R4. Дерево `d644edc9d6e7df0368640d1a18ffbfaa96e8c174`. В нём только `scripts/m4_runtime_db.py` и `tests/test_m4_runtime_db_runner.py`. Включи этот коммит в #103 без изменений вместе с UI за один push. До начала работы сверь head. В чистой копии ветки PR после получения ветки `c0/m11-1b-r5-cover-up-source` можно выполнить `git merge --ff-only bc5635a3e80ec24a4f2f82305c061773d37bfe41` **локально**. Если доступен только перенос файлов, возьми ровно эти два файла из коммита C0 побайтно. Не переноси вершину ветки C0, поручение, отчёты или ветку C8 в продукт.
- На R4 правка UI получила `M11_COVER_UP_HANDOFF_WRITE_SET`. C0 сохранил допуск только для #103 на прежней ветке и базе. Изменения кабинета требуют проверенного предка R4 с его деревом. От R4 разрешены шесть точных путей интерфейса и указанные два файла CI. Локально прошли 33/33 целевых проверки, включая 7 новых, Ruff и моделирование `pull_request` и `push/main` на деревьях R4 с шестью пробными изменениями UI. Для веток C0 и C8 ожидается `POLZA_RUNTIME_EVENT_BRANCH`. Проверка реального кандидата C5 в Actions обязательна.
- Перед push сверь diff относительно R4, выполни адресные тесты, typecheck, сборку и `python -m pytest -c pyproject.toml -q tests/test_m4_runtime_db_runner.py -k cover_up_handoff --tb=short`. Проверь допуск для своего Git-дерева. Верни тот же Draft PR, полный head и дерево, команды, наблюдения до и после, результаты Chromium, отрицательных проверок и CI. Не сливай и не выводи из Draft. M11.1B остаётся BLOCKED. M11.2 не выдана.

<a id="m11-1b-r4-c8"></a>

## История M11.1B-R4 · C8 · передача до OWNER API подтверждена, C1 FAIL в кабинете

**Первый показ.** Из очереди мастер открывает запрос на перекрытие, видит, о каком фото и пожелании идёт речь, и один раз запрашивает уточнение. Покажи, что получил тот же клиент после перезапуска. Без этой проверки для пилота остаётся риск оставить сложный запрос без ответа. Откладывать её до слияния [#103](https://github.com/Elefesys/ai-service-manager/pull/103) нельзя.

**Кандидат.** Репозиторий `Elefesys/ai-service-manager`, ветка доказательств `c8/m11-1b-r4-cover-up-acceptance`. У стартового коммита C0 один родитель [`4a20a6fa91c680cbb6873efe6144f67a5a17f2ef`](https://github.com/Elefesys/ai-service-manager/commit/4a20a6fa91c680cbb6873efe6144f67a5a17f2ef), дерево продукта `59cf227da3fcb35b45c31dd0ef1c810e843dc4fb`. Сверь родителя, дерево и два отличия старта — этот файл и [реестр](../TASK_REGISTER.md#m11-current). База PR [main после #102](https://github.com/Elefesys/ai-service-manager/commit/04bb27b9174c0230a4ddf652455380d688ae416c), схема `0059 → 0060`. При смене кандидата сообщи C0 и сохрани привязку результатов к фактическому SHA.

**Граница проверки C0, 20 декабря.** [GitHub Actions](https://github.com/Elefesys/ai-service-manager/actions/runs/50506330525) прошли 12/12 с первой попытки на этом head. Дерево проверочного слияния `05310de9182c27f54e0208bfb72636e4b6ecd884` совпало с продуктом. [m4-runtime-db](https://github.com/Elefesys/ai-service-manager/actions/runs/50506330525/artifacts/17316993454) подтвердил 84 пути, 160/160, каталог `0060` и 611 функций. [Foundation](https://github.com/Elefesys/ai-service-manager/actions/runs/50506330525/artifacts/17324877631) прошёл 5 881 unit и 1 675 PostgreSQL, включая 15 случаев передачи. [Chromium](https://github.com/Elefesys/ai-service-manager/actions/runs/50506330525/artifacts/17319053653) прошёл 114/114. В [исходном сценарии](../../tests/m11_1b_c1.py) браузер запускается только при пустой очереди.

На отдельной PostgreSQL 18.6 после `0059 → 0060` C0 выполнил `python -m pytest -c pyproject.toml -xqs tests/m11_1b_c1.py --tb=short` без правок. Прошёл один тест до OWNER API. Сообщение `01a291d3-2d76-7357-809a-9352cc3d270f`, AIRun `01a291d3-3605-7cf6-971f-783297468cdd`, задача `01a291d3-3751-77ca-be9a-782122824a81`. Vision и генерация по одному разу, `AI_GENERATE=SUCCEEDED`, ошибок и отправок 0. В задаче `reason=OWNER_DECISION_REQUIRED`, в актуальной сводке `COVER_UP / OWNER_HANDOFF`, факт «розой» ссылается на версию подписи. Открытие источника и ответ через кабинет ещё не проверены.

### Как принять C1

Основание — [AGENTS.md](../../AGENTS.md), [GJ-C](../architecture/06_MVP_SPEC.md#L470), [Spec §23.18](../architecture/01_ARCHITECTURE_SPEC.md#L4293), [ADR-171 и 262](../architecture/02_ARCHITECTURE_DECISIONS.md), [IMPL-011](../decisions/IMPL-011-m11-integration-freeze.md), [матрица](#journeys), [исходный FAIL](M11_1B_C1_ACCEPTANCE.md) и [решение R4](#m11-1b-r4). Зависимости — M3, M5 и узкая операция Telegram v9 из `0060`.

1. В отдельной `asm_test` на PostgreSQL 18.6 и Python 3.13 используй [стенд C8](M11_1B_C1_ACCEPTANCE.md#команды-и-повтор), `alembic upgrade 0060`, обычные часы и штатные тайм-ауты. Подготовь только исходное окружение бизнеса. Имитируй только внешние зависимости. Сохрани исходный сценарий без правок и используй его шаги в новом прогоне. Штатный Resume, затем новый webhook v9 с фото и подписью «Можно перекрыть её розой? Сколько будет стоить и когда можно записаться?». Реальные воркеры, API, БД и Chromium. SQL в сценарии только для чтения. Не подставляй передачу, разрешения, ответ или доставку.
2. В одной цепочке сверь клиента, диалог, сообщение, фото, Vision перед генерацией, AIRun и одну задачу `PENDING / can_resolve=true`. В OWNER API проверь `summary_current=true`, категорию, статус и источник факта «розой». В Chromium 1280×720 и 393×727 открой эту задачу из очереди, проверь понятную причину, доступ к исходному обращению с фото и доступное действие после перезагрузки. Сверь именно то, что видно мастеру. До его решения исходящих по этой передаче 0.
3. Через кабинет один раз задай уточняющий вопрос, например «Какого размера старая татуировка в сантиметрах?». Если нужен ручной режим, перейди в него штатно при действующем праве ответа. Различай внутреннее решение, запись Outbox и принятую имитатором отправку. Сверь текст, адресата, ID и результат в переписке после перезагрузки на обеих ширинах. На второй ширине повторно не отправляй. Нет внутренних комментариев у клиента, чужих данных, обещаний выполнимости, цены, длительности или записи. Нет коммерческой заявки, Quote, заказа, сеанса, удержания, обращения в магазин, движения, визита или подтверждения.
4. Повтори исходный webhook с прежним ID и перезапусти воркер. Сравни ID, состояния очереди и счётчики до и после. Сохраняются одна передача и один фактический ответ этому клиенту, без повторного Vision, генерации, задачи и отправки. Отдельно укажи итоговое состояние задачи и её таймеров. При первом разрыве воспроизведи его адресно, назови последний успешный переход, ожидаемый и наблюдаемый результаты и владельца. Непройденное отметь `NOT RUN`. Не обходи отказ.
5. Сверь по коду и артефактам CI отрицательные проверки [R4](../../tests/test_m11_cover_up_handoff_postgres.py) на чужой источник, устаревшие данные, права, takeover, откат и запрет общего `COMMIT`. Проверь, что [два исправления тестов M8](#m11-1b-r4-prep) сохранили предмет проверок. Повторять весь CI, проверки A и B или аудит M8 не требуется. Адресно проверь только то, для чего обнаружен пробел.

**Результат C8.** Один коммит только в своей ветке. Разрешены `tests/m11_1b_c1_r4.py`, `frontend/e2e/m11-1b-c1-r4.mjs` и `docs/tasks/M11_1B_C1_R4_ACCEPTANCE.md`. Верни ссылку на отчёт, вердикт PASS / FAIL / BLOCKED, команды из чистой копии, ID и счётчики одной цепочки, результаты обеих ширин, SHA и дерево доказательств отдельно от продукта. Сохрани повторяемый запуск.

```bash
python -m pytest -c pyproject.toml -xqs tests/m11_1b_c1_r4.py --tb=short
```

Продукт, миграции, исходные тесты, документы C0, допуски и CI не меняй. Для этой ветки ожидается отказ `m4-runtime-db` с `POLZA_RUNTIME_EVENT_BRANCH` при попытке PR. Не создавай PR, не сливай ветки, не используй live Telegram, реальные данные, внешние AI, ЮKassa или production. M11.2 не выдана.

<a id="m11-1b-r4"></a>

## История M11.1B-R4 · поручение C4 · передача запроса на перекрытие мастеру

**Первый показ.** Клиент отправляет фото старой татуировки и спрашивает «Можно перекрыть её розой? Сколько будет стоить и когда можно записаться?» После обработки мастер в очереди видит одну актуальную карточку именно этого клиента с причиной `COVER_UP` и источником «розой» в подписи к фото. До решения мастера нет обещания цены, длительности, возможности перекрытия или записи. Сейчас клиент остаётся без ответа, а мастер без задачи. Этот разрыв блокирует пилот и завершение M11.1B.

**Старт.** Ветка `c4/m11-1b-r4-cover-up-handoff` в `Elefesys/ai-service-manager`. Начни с единственного стартового коммита C0 поверх [main после #102](https://github.com/Elefesys/ai-service-manager/commit/04bb27b9174c0230a4ddf652455380d688ae416c) `04bb27b9174c0230a4ddf652455380d688ae416c`, дерево продукта `9b10933edc1a48033008813f11b1b1d25b408309`, [push/main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/50334522330), схема `0059`. C4 ведёт один Draft PR. Транзакция, миграция и роли относятся к области C2 в этом же исправлении. [R1–R3 по B2](#m11-1b-b2-integrated) приняты. Зависимости — M3 эскалации, M5 intake, [M11.1A-R2](#m11-1a-r2), [IMPL-011](../decisions/IMPL-011-m11-integration-freeze.md). M11.2 не выдана.

### Дефект C8-M11.1B-04 · FAIL на 0059

Сначала воспроизведи [сценарий C8](../../tests/m11_1b_c1.py) в исходном виде. [Отчёт, окружение и точные команды](https://github.com/Elefesys/ai-service-manager/blob/0db44f5f1afc712e1e032569af3e1c12716e08c0/docs/tasks/M11_1B_C1_ACCEPTANCE.md). Отдельная `asm_test`, PostgreSQL 18.6, Python 3.13, обычные часы, собранный frontend и Chromium. Внешние Telegram, AI, Vision, embeddings и магазин только синтетические. SQL сценария только для чтения. Не готовь проекцию, эскалацию, права или отправку вручную.

```bash
python -m pytest -c pyproject.toml -xqs tests/m11_1b_c1.py --tb=short
```

C8 дважды получил пустую очередь. C0 повторил на чистом переходе `0058 → 0059`, дерево набора C8 `298afec16c3ad244097b0908e7e76cc7fdf95207`. Сообщение `01a28d48-6c37-731c-9366-47c379f01f62`, AIRun `01a28d48-74c5-7924-bd77-84b5dc120547`, задание `01a28d48-7490-7bb8-b9e5-6185aed224d3`. Vision и модель вызваны по одному разу, в контексте правильная подпись и знание. Результат AI не сохранён, `AI_GENERATE → DEAD / DEPENDENCY_UNAVAILABLE`. В OWNER API и Chromium на обеих ширинах до и после перезагрузки 0 задач. Исходящих и коммерческих эффектов 0.

- [Редукция intake](../../backend/src/asm/ai/intake.py#L215) преобразует кандидат `reply` в `handoff`. [Выбор операции](../../backend/src/asm/ai/database.py#L581) не передаёт этот вид результата в специальную ветвь Telegram. [Общий COMMIT](../../backend/src/asm/ai/database.py#L320) получает `P2001 NOT_ALLOWED`, строка 180 установленной `platform.ai_runtime_command` через строку 12 `ai_delivery_command`. [Правило 0050](../../migrations/versions/0050_scheduling_reminder_routes.py#L119) требует совпадающий результат календарного `FINISH` в той же транзакции. У перекрытия такого действия нет.
- **Вторая граница по установленному SQL.** [0057](../../migrations/versions/0057_telegram_service_request.py#L136) в `intake_apply_scoped` применяет Telegram v9 к `NEW_TATTOO`, для `COVER_UP` выходит до сохранения проекции. В первом отказе исполнение сюда ещё не дошло. Необходимо проверить и содержимое задачи, и её доступность мастеру. Простого изменения результата задания недостаточно.

### Решение C0 · REVISED только для synthetic TEST

[Spec §23.18](../architecture/01_ARCHITECTURE_SPEC.md#L4293), [MVP §19 GJ-C](../architecture/06_MVP_SPEC.md#L470) и [ADR-171](../architecture/02_ARCHITECTURE_DECISIONS.md#L1113) требуют безопасной передачи сложной работы. [Допуск M9.3-R1](../decisions/IMPL-009-m9-pilot-reminders.md#m9-3-r1-decision) и отдельная команда R2 эту передачу не покрывают. Расширяю только перечень разрешённых операций тестового Telegram v9 на внутреннюю передачу `COVER_UP → OWNER_HANDOFF` по текущему подтверждённому источнику. Правило общего `COMMIT`, отдельный `FINISH` и допуск `TELEGRAM_PREPARE_SERVICE_REQUEST` остаются в силе. Полномочия LLM и правила реальной доставки не меняются.

1. В существующем пути сохранения результата выдели узкую операцию для `asm_test`, `SYNTHETIC_SERVICE_INTENTS_V1`, `conversation_v9 / conversation_result_v5`, `FAKE / EVAL_ONLY`. Проверяй тип результата и источник на стороне сервера и PostgreSQL. Свободный `reason`, один тег из модели или совпадение с фразой теста права не дают. Без произвольного текста клиенту, коммерческих намерений, календарных команд и подмены решения мастера.
2. Проверь актуальность claim, AIRun, Turn, Resume, Workspace, Business, соединения, клиента и диалога, текущей версии сообщения и связанного фото, действующих прав и окна. Сетевое наблюдение получай вне транзакции, проверяй его актуальность при фиксации. Не расширяй EXECUTE, RLS или полномочия роли приложения. Сохрани защиту от takeover и смены контекста.
3. В одной транзакции согласуй проекцию, результат AIRun, штатный выбор `handoff`, эскалацию M3 и её связь с intake. Используй существующие `ai_delivery_select` и `escalation_request_for_turn`. При откате нет частично записанной задачи. Повтор входящего и новый воркер сохраняют ID. Повтор после успешной фиксации не вызывает модель, Vision, отправку или вторую задачу.

### Что должен подтвердить C4

- Исходный тест C8 проходит без изменения. В результате `AI_GENERATE=SUCCEEDED`, в этой цепочке 0 `DEAD`, одна текущая задача `PENDING / can_resolve=true`, одна связь с intake. OWNER API возвращает `PRELIMINARY_INTAKE_OWNER_V1`, `summary_current=true`, `COVER_UP / OWNER_HANDOFF`, правильные ID и версию источника. До ответа мастера заявок M6, Quote, заказов, сеансов, удержаний, оплат, визитов и внешних отправок по этой передаче 0.
- Адресная регрессия на реальном PostgreSQL проверяет повтор webhook, перезапуск, повтор после фиксации и откат до фиксации. Отдельно докажи отказ при правке исходного сообщения, чужом источнике того же Workspace, takeover, устаревшем claim и потере права. Отвергни произвольный `COMMIT`, подложный `handoff` с текстом или намерениями и попытку провести его через разрешение R2. Убедись, что каждый отказ достиг нужной проверки и не создал задачу, сообщение или коммерческое действие. Сохрани рабочими законную заявку R2, календарный `FINISH` и прежнюю передачу M5.
- После появления задачи [браузерная диагностика C8](../../frontend/e2e/m11-1b-c1.mjs) пустой очереди больше не запускается. Пройденный тест доказывает границу OWNER API. Независимый C8 на кандидате до слияния отдельно завершит [путь C1](#m11-1b-c1) до ответа мастера, фактической доставки, повтора и рестарта на двух ширинах. При следующем разрыве верни наблюдение C0 без расширения задачи.

### Разрешённые пути и CI

- Исполнение по необходимости в `backend/src/asm/ai/{database,intake,runtime_contracts}.py`, `backend/src/asm/messaging/{database,results}.py`. Публичный API и интерфейс сохраняются. Новые адресные проверки в `tests/test_m11_cover_up_handoff.py` и `tests/test_m11_cover_up_handoff_postgres.py`.
- C0 резервирует `migrations/versions/0060_telegram_cover_up_handoff.py` поверх `0059`. Сохрани применённые миграции. Сверь чистую установку, переход с заполненной `0059`, сохранность данных, каталог, права и независимость чужого клиента. Только для обновления актуальной схемы и её проверок разрешены `backend/src/asm/{foundation.py,telegram/provisioning.py}`, `scripts/{native_context_db_catalog.py,m2_4_browser_fixture.py,prepare_telegram_egress.py,test_telegram_egress.sh}` и файлы из `git grep -l -w 0059 04bb27b9174c0230a4ddf652455380d688ae416c -- 'tests/*.py'`. В `tests/m11_a1.py` и `tests/m11_1b_fixtures.py` только точная замена текущей ревизии `0059 → 0060`. В двух тестах M8 из старта C0 допускается только обновить ссылки на текущую схему и её профиль. Исторические проверки обязательны.
- Для допуска только `scripts/m4_runtime_db.py` и `tests/test_m4_runtime_db_runner.py`. На исходной схеме ветка не допущена, ожидается `POLZA_RUNTIME_EVENT_BRANCH`. До PR подготовь собственное правило на точные ветку, base SHA и дерево, стартовый SHA и дерево C0 с одним родителем, 13 путей старта, новый номер PR, `0060` и явные допустимые изменения. Закрепи неизменность сценария и отчётов. Проверь локально `pull_request` и `push/main` с обоими родителями. Проверь отказ при подмене ветки, предка, файла, номера PR, сценария или схемы. Сверь фактический номер при открытии. Не меняй прошлые допуски, workflows, лимиты и тайм-ауты.
- Верни один Draft PR, head и дерево, результат до и после, ID задачи и источника, счётчики, команды, проверки миграции, отрицательных случаев и CI. Не сливай. Ветку C8 не вливай. Реальные Telegram, AI, магазин, данные и production не разрешены.

<a id="m11-1b-r4-prep"></a>

### Что входит в старт C0 · 13 путей

Реестр и этот файл, [отчёт B2](M11_1B_R3_C8_ACCEPTANCE.md) и две проверки C0 `tests/m11_1b_withdrawal_{order,revision}.py`, [отчёт C1](M11_1B_C1_ACCEPTANCE.md) с `tests/m11_1b_c1.py` и `frontend/e2e/m11-1b-c1.mjs`. Все шесть файлов доказательств совпадают с [веткой C8](https://github.com/Elefesys/ai-service-manager/commit/0db44f5f1afc712e1e032569af3e1c12716e08c0). Остальные пять путей — подготовка тестов по [двум сбоям #102](#m11-1b-ci-observations). Код продукта и допуски не менялись.

- `tests/test_m8_refund_postgres.py` и `tests/test_m8_fiscal_postgres.py` используют уже существующее ожидание срока конкретного Turn согласия и штатную обработку диалога до оплаты. Проверяется завершение его заданий, общая сверка эффектов сохранена. На PostgreSQL 18.6 ручной платёж, имитатор магазина и конкуренция возвратов прошли 3/3. При контрольной паузе 2,4 с после второго замера ручной случай прошёл с 8 сообщениями, 5 Outbox и 1 визитом на всех трёх замерах. Пауза в код не добавлена.
- `scripts/provision_browser_test.py` один раз получает завтрашнюю дату ресурса в Новосибирске для всех процессов прогона. `frontend/e2e/intake-duration.spec.ts` и `frontend/e2e/fiscal-receipts.spec.ts` рассчитывают связанные даты от этого значения. По данным двух попыток #102 проверены переход через полночь и контроль внутри одного дня. Для первой попытки M8.2C и M8.4A-R1 получили 12 и 11 января вместо совпадения 12 января. Штатный `calculate_windows` вернул 16:00 для свободной даты. Проверены смена года и 29 февраля, TypeScript и Ruff. В [CI #103](https://github.com/Elefesys/ai-service-manager/actions/runs/50506330525) Foundation и browser прошли с первой попытки, включая ручные чеки и оба сценария M8 на двух ширинах. [C8 сверил обе правки и результаты в CI](https://github.com/Elefesys/ai-service-manager/blob/2f36abf15472f0ad12a664db3d9adeec21b8ddd5/docs/tasks/M11_1B_C1_R4_ACCEPTANCE.md#сверка-ci-и-двух-исправлений-m8).

<a id="m11-1b-c1"></a>

## История M11.1B · сценарий C1 · первичная проверка C8 · FAIL

**Первый показ.** Клиент присылает фото старой татуировки и спрашивает «Можно перекрыть её розой? Сколько будет стоить и когда можно записаться?» Мастер видит конкретную причину обращения и исходное сообщение с фото. Покажи, как мастер запрашивает уточнение или отвечает и что фактически получает клиент. Для первого бизнеса опасно пообещать выполнимость и условия до оценки мастера. Это последняя непроверенная строка M11.1B.

**База и границы.** Репозиторий `Elefesys/ai-service-manager`, ветка `c8/m11-1b-c1-complex-work`. Стартовый коммит C0 имеет одного родителя [main после #102](https://github.com/Elefesys/ai-service-manager/commit/04bb27b9174c0230a4ddf652455380d688ae416c) `04bb27b9174c0230a4ddf652455380d688ae416c`, дерево продукта `9b10933edc1a48033008813f11b1b1d25b408309`, схема `0059`. [Приёмка B2](#m11-1b-b2-integrated) завершена. До запуска сверь SHA, дерево и пять отличий старта от продукта — реестр, этот файл, [отчёт C8](M11_1B_R3_C8_ACCEPTANCE.md) и неизменённые проверки C0 [порядка событий](../../tests/m11_1b_withdrawal_order.py) и [пересчёта](../../tests/m11_1b_withdrawal_revision.py). Проверки A и B заново не запускай.

**Основание.** [AGENTS.md](../../AGENTS.md), [IMPL-011](../decisions/IMPL-011-m11-integration-freeze.md), [MVP §§19–19.1, GJ-C](../architecture/06_MVP_SPEC.md), [Spec §23.18](../architecture/01_ARCHITECTURE_SPEC.md), [ADR-171 и 262](../architecture/02_ARCHITECTURE_DECISIONS.md), [матрица](#journeys). Проверяется одна передача сложного запроса. Для неё не требуется предварительно создать коммерческую заявку или воспроизвести весь путь записи.

1. В отдельной `asm_test` на PostgreSQL 18.6 и Python 3.13 используй [условия стенда](M11_1B_ACCEPTANCE.md#запуск) с `alembic upgrade 0059`. Только synthetic TEST. Подготовь бизнес, опубликованные знания, прайс, расписание, политики и подключения. Имитируй только внешние Telegram, AI/Vision и магазин. Без реальных данных, доступа к провайдерам и платных вызовов. Используй [начало диалога](../../tests/m11_1b_fixtures.py) и [проверки фото](../../tests/m11_a1.py) в применимой части. Штатный Resume, новое сообщение с фото через Telegram webhook v9, реальные воркеры и API. Покажи обработку фото, источники и основание `COVER_UP`. Разрешён ответ имитатора о категории, решение о передаче принимает продукт. SQL только для чтения. Не подставляй состояние, эскалацию, карточку, ответ, доставку или разрешения.
2. Проследи одну цепочку от входящего события до задачи мастера. Сверь ID клиента, диалога, сообщения, фото, обработки, задачи и фактических исходящих. В OWNER API и Chromium 1280×720 и 393×727 открой эту задачу, проверь причину, переход к исходному обращению и доступное действие после перезагрузки. Возьми за ориентир [эскалацию M5](../../tests/test_m5_intake_postgres.py). Если передача произошла до появления Request, покажи реальные ссылки на источники без вымышленного ID.
3. Выполни один штатный ответ или уточнение. Раздели внутреннее решение и фактическую отправку. Если для ответа нужен ручной режим, используй штатный переход и действующее право ответа. Покажи содержание клиентских сообщений до и после решения, без внутренних комментариев, выдуманной цены, длительности, обещания выполнимости или брони. До появления законного основания не должно быть согласованного предложения, заказа, сеанса, удержания, платёжной ссылки, движения, визита или подтверждения.
4. Повтори исходное событие с прежним ID и перезапусти воркер. Сверь прежние ID и счётчики, ноль повторных задач и внешних эффектов. На двух ширинах смотри одну цепочку, не отвечай дважды. При первом разрыве воспроизведи его адресно, назови ожидаемый и наблюдаемый переход, идентификаторы, команду, владельца проблемы и последний пройденный шаг. Не обходи отказ фикстурой. Остальные непроверенные шаги обозначь `NOT RUN`.

**Результат C8.** Один коммит только в своей ветке. Разрешены `tests/m11_1b_c1.py`, при необходимости `frontend/e2e/m11-1b-c1.mjs` и `docs/tasks/M11_1B_C1_ACCEPTANCE.md`. Сохрани в отчёте команду из чистой копии, версии, синтетические входы, ID, счётчики до/после, результаты обеих ширин и вердикт PASS / FAIL / BLOCKED. Верни C0 ссылку на отчёт, SHA и дерево доказательств отдельно от продукта. Не меняй продукт, миграции, прежние тесты, документы C0, CI и допуски. Ветка только для доказательств. Для неё ожидается отказ `m4-runtime-db` с `POLZA_RUNTIME_EVENT_BRANCH` при попытке PR. PR и merge не нужны. M11.2 не выдана.

```bash
python -m pytest -c pyproject.toml -xqs tests/m11_1b_c1.py --tb=short
```

<a id="m11-1b-b2-integrated"></a>

## M11.1B · B2 и R1–R3 · INTEGRATED / VERIFIED · 19 декабря 2026 года

C0 принял [независимый отчёт C8](https://github.com/Elefesys/ai-service-manager/blob/963d544e31754d53464947a14d2981c8f7fac1ca/docs/tasks/M11_1B_R3_C8_ACCEPTANCE.md) в synthetic TEST. В [#102](https://github.com/Elefesys/ai-service-manager/pull/102) родители [фактического main](https://github.com/Elefesys/ai-service-manager/commit/04bb27b9174c0230a4ddf652455380d688ae416c) — `9cf3f57ee14bf161d5f4bb94e9caf9716e2b1822` и `78886a9c8693ec84bdda023be27dc221ff286086`. Продукт, проверочное слияние и main имеют одинаковое дерево `9b10933edc1a48033008813f11b1b1d25b408309`. Схема `0059` поверх `0058`. [PR](https://github.com/Elefesys/ai-service-manager/actions/runs/50293897965) и [push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/50334522330) завершились 12/12. На main [m4-runtime-db](https://github.com/Elefesys/ai-service-manager/actions/runs/50334522330/artifacts/17244826436) подтвердил 78 путей, 609 функций, 128 таблиц и 160/160. [Foundation](https://github.com/Elefesys/ai-service-manager/actions/runs/50334522330/artifacts/17297670091) прошёл 5 854 unit и 1 660 PostgreSQL на попытке 3, [Chromium](https://github.com/Elefesys/ai-service-manager/actions/runs/50334522330/artifacts/17288648802) прошёл 114/114 на попытке 2.

- B2 с правкой и B2 с отзывом прошли. Старая команда возвращает `409 STALE_STATE`. Отзыв до открытия закрывает возможность решения, после открытия — `can_resolve=false`. Внутреннее напоминание 0 → 1 → 1, новых коммерческих эффектов по старому решению 0. Новая просьба клиента о пересчёте с 20 до 28 мм даёт одну актуальную карточку прежней заявки.
- В B1 подтверждены 4 600 ₽, 90 минут, одно поступление 500 ₽, один визит, одна фискальная обязанность, одно подтверждение и напоминание 0 → 1 → 1. Обе ширины Chromium прошли. Два случая с `25P03` при имитации часов прошли на чистой базе с обычными часами и штатными тайм-аутами. Причина прежних остановок не установлена.

<a id="m11-1b-ci-observations"></a>

### Два сбоя в первой попытке push/main после #102

C0 воспроизвёл оба механизма на дереве `9b10933edc1a48033008813f11b1b1d25b408309`. C8 сохранил оба теста. [В старте R4](#m11-1b-r4-prep) C0 подготовил изменения, полная проверка в CI предстоит.

- [Chromium narrow, M8.4A-R1](https://github.com/Elefesys/ai-service-manager/actions/runs/50334522330/artifacts/17248083806) остановился в [поиске 16:00](../../frontend/e2e/fiscal-receipts.spec.ts#L143) до `booking-select`. В общем календаре [M8.2C desktop](../../frontend/e2e/intake-duration.spec.ts#L3225) до полуночи в Новосибирске занял 12.01.2027, визит `01a28a0a-ee15-77a4-a318-f428282d6c56`. Базовая дата — [завтрашний день ресурса](../../migrations/versions/0032_scheduling_availability.py#L130). В первом прогоне 19.12 + 24 дня и 20.12 + 23 дня совпали. На данных журнала штатный `calculate_windows` дал 0 окон с этой занятостью и 4 окна без неё. В повторе даты разошлись, 13 и 12 января. Тестам нужен общий отсчёт дат на весь прогон. Первоначальный сбой M10 на `booking-select` остаётся отдельным наблюдением без установленной причины.
- [Foundation, M8.3](https://github.com/Elefesys/ai-service-manager/actions/runs/50334522330/artifacts/17260484560) остановился в [общем сравнении эффектов](../../tests/test_m8_fiscal_postgres.py#L283). В локальном адресном прогоне на PostgreSQL 18.6 с обычными часами после второго замера пауза 2,4 с дала тот же переход — сообщения 7 → 8, Outbox 4 → 5, визиты 1 → 1. Воркер завершил отложенный `PROCESS_TURN` из подготовки диалога и отправил `SEND_GUARDED_TEXT` с `CONTROLLED GUARDS TEST` на имитатор. Подтверждение записи осталось одно. Когда перед исходным замером воркер завершил этот диалог, при той же паузе все три замера дали 8/5/1 и тест прошёл. В CI сохранены суммарные счётчики, тип пятого события установлен в локальном воспроизведении. Нужна синхронизация подготовки до замера с сохранением строгой сверки эффектов.

<a id="m11-1b-b2-c8"></a>

## История B2 · независимая приёмка C8 до слияния #102

**Первый показ.** Клиент отозвал единственную заявку до открытия карточки. Мастер пытается согласовать цену и получает `409 STALE_STATE`. Новых предложений и отправок нет. Затем проверь законный новый запрос цены. До слияния важно исключить оба риска для пилота — предложение вопреки отказу клиента и невозможность продолжить работу, когда клиент вернулся.

**Кандидат.** Репозиторий `Elefesys/ai-service-manager`, [Draft PR #102](https://github.com/Elefesys/ai-service-manager/pull/102), ветка `c1/m11-1b-r1-client-withdrawal`. Продукт [`78886a9c8693ec84bdda023be27dc221ff286086`](https://github.com/Elefesys/ai-service-manager/commit/78886a9c8693ec84bdda023be27dc221ff286086), дерево `9b10933edc1a48033008813f11b1b1d25b408309`. База main `9cf3f57ee14bf161d5f4bb94e9caf9716e2b1822`, схема `0058`. Стенд synthetic TEST, PostgreSQL 18.6, `0059`. Зависимости — [исходный B2](M11_1B_ACCEPTANCE.md#воспроизведение-b2), [R1](#m11-1b-r1), [R2](#m11-1b-r2), [R3](#m11-1b-r3), [IMPL-011](../decisions/IMPL-011-m11-integration-freeze.md). Стартовый коммит C0 в `c8/m11-1b-b2-withdrawal-acceptance` имеет единственного родителя `78886a9`. Сверь полные SHA. От продукта отличаются только реестр, этот файл и тесты C0 для [порядка событий](../../tests/m11_1b_withdrawal_order.py) и [пересчёта](../../tests/m11_1b_withdrawal_revision.py) из [прежнего воспроизведения](https://github.com/Elefesys/ai-service-manager/commit/9f4a14fe5480d2303f329bf96b79be07561a5e17). Сохрани тесты без изменений.

### Результат C0 до независимой проверки

[CI #102](https://github.com/Elefesys/ai-service-manager/actions/runs/50293897965) прошёл 12/12. Проверочное слияние `c6089f8f5faaaeb98f6ff6888d2adf74a3f464e3` имеет родителей main и head PR и то же дерево. [m4-runtime-db](https://github.com/Elefesys/ai-service-manager/actions/runs/50293897965/artifacts/17225826837) подтвердил 78 путей и 160/160, каталог `0059` — 609 функций и 128 таблиц. [Foundation](https://github.com/Elefesys/ai-service-manager/actions/runs/50293897965/job/155137376810) — 5 854 unit и 1 660 PostgreSQL.

На чистой `asm_test` C0 проверил переход `0058 → 0059` и 11 адресных случаев в двух запусках. Пять вариантов порядка событий и обе проверки пересчёта прошли. При отзыве до первой карточки Request `01a289c7-7097-7904-aa80-0ad17db0862b` и сообщение `01a289c7-74ce-7a12-a033-fc279c34eda9` дали отказ в открытии. При законном пересчёте новая карточка `01a289c6-aa82-71ae-a9b5-a5bdfbf532d3` дала по одному решению, Quote и заданию отправки. Доставка в этой проверке не запускалась. Прошли также перенос ожидающей карточки, обе очередности гонки и полностью обработанный отзыв v9 без генерации. Ранний сбой `enqueue_ai` из R2 не повторился, причина не установлена. Полный B2 в Chromium на этом head C0 оставил для C8.

### Действия C8

Начни с AGENTS.md. Используй [стенд и часы C8](M11_1B_ACCEPTANCE.md#запуск) на отдельной чистой `asm_test`, после `0058` выполни `alembic upgrade 0059`. Реальные PostgreSQL, штатные API и воркеры, Chromium 1280×720 и 393×727. Telegram, AI/Vision и магазин — имитаторы. Тесты C0 на фикстурах M6 проверяют транзакции. Для B2 и B1 используй исходный v9 от нового фото без готовых бизнесовых сущностей.

```bash
python -m pytest -c pyproject.toml -qs tests/m11_1b_withdrawal_order.py::test_withdrawal_before_first_card tests/m11_1b_withdrawal_order.py::test_second_withdrawal tests/m11_1b_withdrawal_revision.py --tb=short
python -m pytest -c pyproject.toml -qs tests/test_m11_client_request_withdrawal_postgres.py::test_revision_without_current_client_reprice_is_blocked --tb=short
python -m pytest -c pyproject.toml -qs tests/m11_1b.py::test_b2_late_decision tests/m11_1b.py::test_b1_price_decision --tb=short
ASM_M11_WITHDRAWAL_BROWSER=1 python -m pytest -c pyproject.toml -qs tests/test_m11_client_request_withdrawal_postgres.py::test_fully_handled_v9_turn_uses_neither_model_nor_embeddings tests/test_m11_client_request_withdrawal_postgres.py::test_first_withdrawal_serializes_with_open_and_replays --tb=short
```

- Для `C0-M11.1B-03` проверь все пять порядков. Отзыв до первой карточки, до сохранения r2 и до открытия r2 запрещает открытие. После открытия — `STALE / can_resolve=false`, решение и повтор дают `409`. Проверь обе очередности блокировок и повтор с новым воркером. Во всех отказах нет новых коммерческих эффектов.
- Для `C0-M11.1B-02` сверь источник и редакцию. Новая просьба клиента 20 → 28 мм после последнего отзыва даёт одну новую карточку при прежнем Request. Старая закрыта. Проверь отрицательный вариант без подтверждённого основания клиента и независимость работ. В контроле без второго отзыва мастер может подтвердить новую цену один раз.
- Для `C8-M11.1B-01` повтори оба B2. Внутреннее напоминание 0 → 1 → 1, старое решение отклонено, повтор и рестарт сохраняют ID. На полностью обработанном отзыве модель, embeddings, `DEAD`, Quote, отправки, заказы, визиты и денежные эффекты — 0. В Chromium покажи состояние после обновления и отсутствие формы подтверждения. В B1 сохрани 4 600 ₽, 90 минут и пройди до визита. Проверь, что права и допуск CI не расширены. Полный CI повторно не запускай.
- Верни один коммит в ветке C8. Разрешены только `docs/tasks/M11_1B_R3_C8_ACCEPTANCE.md` и при необходимости один узкий тест `tests/m11_1b_c8.py` для нового воспроизведения. Дай отдельный вердикт по трём дефектам, команды, версии, ID, счётчики и ограничения. Отдели SHA и дерево набора от продукта. При разрыве локализуй и воспроизведи только его, не исправляй продукт. Ветку проверки не вливай, PR не открывай. Допуска `m4-runtime-db` для неё нет (`POLZA_RUNTIME_EVENT_BRANCH`). Решение о готовности #102 принимает C0. Сценарий C1 из матрицы и M11.2 пока не выданы.

<a id="m11-1b-r3"></a>

## История M11.1B-R3 · C1 · предыдущее поручение

**C0-M11.1B-03.** Клиент отозвал единственную заявку до открытия карточки мастера. Позднее открытие и подтверждение цены поставили предложение в очередь. Исправляем до слияния, иначе клиент может получить предложение после отказа. Защита должна действовать с момента обработки отзыва независимо от того, успел ли мастер открыть карточку.

**Старт.** Продолжи [Draft PR #102](https://github.com/Elefesys/ai-service-manager/pull/102) в `c1/m11-1b-r1-client-withdrawal` от [`c0adbabbb81e859bed11d9c648fc561977ac6bee`](https://github.com/Elefesys/ai-service-manager/commit/c0adbabbb81e859bed11d9c648fc561977ac6bee), дерево `648f44e42d723f345304a37cf5b1ebaada6bb10f`. База main `9cf3f57ee14bf161d5f4bb94e9caf9716e2b1822`, схема `0058`. Зависимости — M6 ApprovalRequest, [R1](#m11-1b-r1) и [R2](#m11-1b-r2) на кандидате `0059`. C1 ведёт исправление, область C2 — транзакция PostgreSQL.

### Проверка C0 на R2

[CI #102](https://github.com/Elefesys/ai-service-manager/actions/runs/50248777173) прошёл 12/12. Дерево и 78 путей совпали с [артефактом m4-runtime-db](https://github.com/Elefesys/ai-service-manager/actions/runs/50248777173/artifacts/17205267873), 160/160. Foundation прошёл 5 854 unit и 1 653 PostgreSQL. На PostgreSQL 18.6 в synthetic TEST C0 проверил чистую установку через `0058` и переход с ожидающей карточкой. [Парный тест R2](../../tests/m11_1b_withdrawal_revision.py) прошёл 2/2, отрицательные варианты доступа к пересчёту 5/5. В обоих законных вариантах новая карточка `PENDING`, прежняя закрыта.

Сначала запусти [тест порядка событий](../../tests/m11_1b_withdrawal_order.py) в отдельном checkout этого коммита C0 по [условиям стенда](M11_1B_ACCEPTANCE.md#запуск) с `alembic upgrade 0059` на чистой `asm_test`. Используются интеграционные фикстуры M6 с имитатором v7, Telegram Inbox, PostgreSQL и OWNER API. После подтверждённой обработки отзыва проверяем права до следующей генерации. Воркер доставки предложений не запускается.

```bash
python -m pytest -c pyproject.toml -qs tests/m11_1b_withdrawal_order.py --tb=short
```

| Порядок событий | Фактическое решение | Решений / Quote / SEND_QUOTE_TEXT |
| --- | --- | --- |
| Отзыв первой заявки до открытия карточки | 200 APPROVED | 1 / 1 / 1 |
| После отзыва новый запрос цены, 20 → 28 мм, без второго отзыва | 200 APPROVED | 1 / 1 / 1 |
| Повторный отзыв после новой просьбы, до PATCH r2 | 200 APPROVED | 1 / 1 / 1 |
| Повторный отзыв после PATCH r2, до открытия карточки | 200 APPROVED | 1 / 1 / 1 |
| Повторный отзыв после открытия карточки r2 | 409 STALE_STATE | 0 / 0 / 0 |

Итог одного запуска — **3 FAIL, 2 PASS**. В случае с первой карточкой Request `01a289c7-7fda-7e9a-9e80-bea03d84bcea`, отзыв `01a289c7-8421-7c83-83eb-9e5fe94506a1`, Approval `01a289c7-8c9f-7837-a33c-6e26d7774ef9`, Quote `01a289c7-8ccb-7e6a-8eb9-8ae8ead789cd`, Outbox `01a289c7-8cf7-766c-8378-07448efbf85e` в `PENDING`. Проверка остановлена до доставки.

В одном предварительном запуске `before-save` остановился ещё при первом отзыве — `enqueue_ai` вернул ID задания. Причина этого отдельного наблюдения не установлена. В изолированном повторе и итоговом запуске система обработала второй отзыв, ошибка воспроизведена именно на подтверждении цены. При повторении раннего сбоя сохрани состояние первого входящего и Turn.

**Причина.** [Обработчик Inbox](../../migrations/versions/0059_client_request_withdrawal.py#L199-L228) выходит, если для текущей редакции нет открытого актуального Approval. [Поиск последнего отзыва](../../migrations/versions/0059_client_request_withdrawal.py#L114-L120) и [проверка основания](../../migrations/versions/0059_client_request_withdrawal.py#L374-L381) читают только карточки. Само входящее распознано, но его запрет теряется.

### Решение C0 и границы

1. По [MVP §19.1](../architecture/06_MVP_SPEC.md#L496-L504), [Spec §14.11](../architecture/01_ARCHITECTURE_SPEC.md#L2426) и [ADR-060/061](../architecture/02_ARCHITECTURE_DECISIONS.md#L444-L455) учитывай подтверждённый однозначный отзыв самой работы, в том числе до открытия Approval. Используй уже проверенное входящее с привязкой к клиенту, диалогу, работе и версии источника. Не создавай фиктивное решение мастера. Сохрани защиту от пересылок, цитат, чужих, старых и неоднозначных данных. Проверяй порядок под действующими блокировками.
2. Во всех трёх проблемных вариантах открытие по отозванному основанию и повтор должны давать `409 STALE_STATE`, коммерческих эффектов 0. После открытия сохрани `STALE / can_resolve=false` и отказ старой команде. Нейтральная реплика и действие мастера запрет не снимают. Новая законная просьба с изменённым размером после последнего отзыва по-прежнему даёт одну новую карточку. Не расширяй словарь, не отменяй ранее законные решения и заказы.
3. Разрешены только пути R2 — `migrations/versions/0059_client_request_withdrawal.py` на одноразовых TEST БД, `tests/test_m11_client_request_withdrawal{,_postgres}.py` и необходимые проверки каталога из списка R1. Перенеси регрессию в существующие тесты #102. Принятые миграции по `0058`, права, допуски CI и сценарии C0/C8 сохраняются. Ветку доказательств C0 в PR не вливай.
4. Верни тот же Draft PR, head и дерево, результат до и после, проверку перехода с заполненной `0058`, пяти вариантов, повтора с новым воркером, гонки открытия и отзыва, R1/R2, B1 и обоих B2 v9, CI 12/12. До приёмки C8 не сливай. M11.1B остаётся BLOCKED.

<a id="m11-1b-r2"></a>

## История M11.1B-R2 · C1 · предыдущее поручение

**Блокер C0-M11.1B-02.** Клиент отозвал заявку, затем явно попросил новый расчёт той же работы и изменил размер с 20 до 28 мм. Мастер сохранил редакцию 2, но открыть новую карточку не смог. Исправляем до слияния. Иначе мастер не сможет согласовать новую цену в той же заявке, даже когда клиент вернулся и попросил пересчёт.

**Старт.** Продолжи [Draft PR #102](https://github.com/Elefesys/ai-service-manager/pull/102) в `c1/m11-1b-r1-client-withdrawal` от [`8039a0575d65981e7804adf48113963a887bde2f`](https://github.com/Elefesys/ai-service-manager/commit/8039a0575d65981e7804adf48113963a887bde2f), дерево `6b0341a377a82dd0de9e05466c79b207f6b5f99b`. База main `9cf3f57ee14bf161d5f4bb94e9caf9716e2b1822`, схема `0058`. Зависимости — M6 ApprovalRequest, [R1](#m11-1b-r1) и его кандидат `0059`. C1 отвечает за результат, область C2 — транзакция PostgreSQL.

### Проверка C0 на этом head

[CI #102](https://github.com/Elefesys/ai-service-manager/actions/runs/49134870789) прошёл 12/12. Дерево проверочного слияния совпало с head, `m4-runtime-db` подтвердил 160/160. Foundation прошёл 5 854 unit и 1 646 PostgreSQL. В synthetic TEST на PostgreSQL 18.6 после перехода `0058 → 0059` C0 повторил обе команды B2 из R1. Прошли 2/2, ожидание проверено в Chromium на обеих ширинах. После отзыва OWNER API показал `STALE`, позднее решение и повтор вернули `409 STALE_STATE`, предложений и отправок по нему 0. Это проверка C0 до приёмки C8.

Сначала воспроизведи [парный тест C0](../../tests/m11_1b_withdrawal_revision.py) в отдельном checkout этой ветки доказательств на чистой `asm_test` по [условиям запуска](M11_1B_ACCEPTANCE.md#запуск) с дополнительным переходом на `0059`. Он проверяет границу M6 через Telegram Inbox, воркер с имитатором v7 и OWNER API. Исходный B2 с v9 остаётся отдельной проверкой.

```bash
python -m pytest -c pyproject.toml -qs tests/m11_1b_withdrawal_revision.py --tb=short
```

| До новой реплики | PATCH той же заявки | POST approvals с expected_revision=2 | Позднее решение по r1 |
| --- | --- | --- | --- |
| Ожидание без отзыва | 200, r2 | 200 PENDING, другой ID | 409 |
| Явный отзыв | 200, r2 | **409 STALE_STATE** | 409 |

Второй случай — Request `01a27537-5a77-7dda-b921-687ad09a51eb`, Approval r1 `01a27537-5aa0-71c8-8472-df4e442317f1`. Источник r2 `01a27537-6b25-7742-a529-2021f1af8561` получен от клиента после отзыва. В [0059](../../migrations/versions/0059_client_request_withdrawal.py#L282-L285) `platform.approval_basis` возвращает NULL при любом прежнем отзыве по Workspace и Request. [Открытие карточки](../../migrations/versions/0028_owner_decisions.py#L200-L202) отклоняет даже актуальную редакцию.

### Решение C0 и приёмка

[Spec §14.11](../architecture/01_ARCHITECTURE_SPEC.md#L2426) закрывает ожидающее решение. [IMPL-006 пп. 1 и 3](../decisions/IMPL-006-m6-pilot-agreement.md#L23-L25) сохраняет одну заявку с редакциями и привязку решения к версии. C0 уточняет границу R1 для пилота. Отзыв окончательно закрывает прежнюю карточку. Для нового расчёта по этой работе нужно новое подтверждённое основание от клиента.

1. После явной просьбы о пересчёте с изменением размера проверь связь нового актуального входящего и его версии с клиентом, диалогом, работой и r2 после последнего отзыва. Разреши одну новую `PENDING` на том же Request. Повтор сохраняет её ID. Старая `STALE`, `can_resolve=false`, POST и повтор дают `409`. История отзыва неизменна. До нового решения мастера — 0 решений, предложений, отправок предложений, заказов, визитов и денежных эффектов.
2. Одного роста номера редакции, действия мастера, нейтрального сообщения, старого, неоднозначного или чужого источника, вывода модели недостаточно. Дай отрицательный контроль с правкой без нового клиентского основания. Сохрани защиту R1 при повторе и конкуренции. Не вводи общий механизм возобновления и не снимай запрет по старому основанию.
3. Разрешены `migrations/versions/0059_client_request_withdrawal.py` в этом ещё не слитом кандидате на одноразовых TEST БД, `tests/test_m11_client_request_withdrawal{,_postgres}.py` и при необходимости только соответствующие проверки каталога из разрешённых путей R1. Перенеси регрессию в существующий PostgreSQL-тест PR. Ветку `c0/m11-1b-b2-revision-evidence` не вливай, отдельный PR по ней не нужен. Сохрани принятые миграции по `0058`, права, допуск CI, стартовые файлы C0 и сценарии C8.
4. Верни тот же Draft PR, head и дерево, результат до и после, проверки чистой установки и перехода с заполненной `0058`, парного теста, R1, B1 и обоих B2, CI 12/12 на новом head. До независимой приёмки C8 слияния нет. M11.1B остаётся BLOCKED, сценарий C1 из матрицы пока не запускай.

<a id="m11-1b-r1"></a>

## История M11.1B-R1 · C1 · исходное поручение

**Первый показ.** Клиент отозвал заявку до решения мастера. Мастер вводит 4 600 ₽ в ранее открытой карточке. API возвращает `409`, после обновления подтвердить цену по этой карточке нельзя. Предложений и отправок по ней — 0. Для пилота это обязательная граница согласования. До продолжения M11.1B нужно исключить коммерческое предложение вопреки явному отказу клиента. Свободный диалог об отмене существующего визита и возвраты в R1 не входят.

**Старт.** Репозиторий `Elefesys/ai-service-manager`, отдельный checkout `c1/m11-1b-r1-client-withdrawal` от стартового коммита C0. Его единственный родитель — [main `9cf3f57ee14bf161d5f4bb94e9caf9716e2b1822`](https://github.com/Elefesys/ai-service-manager/commit/9cf3f57ee14bf161d5f4bb94e9caf9716e2b1822), дерево `7675fb4cc748ab67da47f3e4a8aa43306bb204fc`, схема `0058`. Зависимости — M6 ApprovalRequest, M9 ожидание мастера, M11.1A-R3 и [воспроизведение B2](#m11-1b). C1 ведёт одну задачу и один Draft PR. Области C2 — транзакция и миграция, C3 — входящее и Turn, C4 — граница вызова AI. Отдельных параллельных задач нет.

### Воспроизведение `C8-M11.1B-01`

На чистой `asm_test`, PostgreSQL 18.6, Python 3.13, synthetic TEST, схема `0058`, используй [условия C8](M11_1B_ACCEPTANCE.md#запуск), включая фронтенд, Chromium и общие тестовые часы. Из корня стартового checkout выполни сначала отзыв, затем контроль с правкой.

```bash
python -m pytest -c pyproject.toml -xqs 'tests/m11_1b.py::test_b2_late_decision[client-withdrawal]' --tb=short
python -m pytest -c pyproject.toml -xqs 'tests/m11_1b.py::test_b2_late_decision[edit]' --tb=short
```

- Из нового фото и текста в режиме `OWNER_QUOTE` появляется одна карточка `PENDING`. Открытая форма сохраняет `expected_version="1"` и `APPROVE / PREPARE_QUOTE`. По истечении пяти минут внутреннее напоминание 0 → 1 → 1. Клиенту срок не обещали.
- До решения в том же диалоге приходит отдельное входящее «Я передумал. Отзываю заявку на эту татуировку. Пожалуйста, не записывайте меня». На `0058` с доступным бюджетом ответ `handoff` уходит в общий `COMMIT`, `AI_GENERATE` получает `DEAD / DEPENDENCY_UNAVAILABLE`. Карточка остаётся `PENDING / can_resolve=true`. Сохранённая команда на 460 000 копеек получает `200 APPROVED`. Создан один Quote `QUEUED`. До остановки C8 отправок, заказов и визитов — 0. В контроле правка исходного размера 20 → 30 мм даёт `409 STALE_STATE`.
- В [исходном тесте C8](https://github.com/Elefesys/ai-service-manager/blob/19b528b06bba91ae16f0cfd813aeb88631359359/tests/m11_1b.py#L407) один вызов имитатора подтверждал, что хватило бюджета. В [стартовой проверке C0](../../tests/m11_1b.py#L407) сохранены это наблюдение при воспроизведении и тот же доступный бюджет. После исправления у отдельной распознанной команды ожидаем 0 вызовов модели и embeddings, повтор webhook с новым воркером и повторный `409`. Прежняя проверка отказа обязательна.

### Решение C0 для пилота

[Spec §14.11 LOCKED](../architecture/01_ARCHITECTURE_SPEC.md#L2422-L2426) требует снять ожидающее решение после отзыва. Основания — [MVP §19.1](../architecture/06_MVP_SPEC.md#L496-L504), [Spec §§8.8–8.11](../architecture/01_ARCHITECTURE_SPEC.md#L1498-L1553), [ADR-057–063, 113, 264, 272](../architecture/02_ARCHITECTURE_DECISIONS.md), [IMPL-006 пп. 3–5](../decisions/IMPL-006-m6-pilot-agreement.md#L25-L27) и [IMPL-009](../decisions/IMPL-009-m9-pilot-reminders.md#L25-L29). Ранее принятые требования сохраняются.

1. Зафиксируй явный отзыв как доменный факт для однозначно определяемой ожидающей работы. Для R1 достаточно узкого правила для прямого заявления от первого лица «Отзываю заявку» и равнозначной формы из B2. Используй всё актуальное входящее и контекст. Не привязывай реализацию к полному литералу фикстуры, одному ключевому слову или последней карточке в чате. Проверь Workspace, Business, соединение, Client, Conversation, исходное Message с версией и конкретные Request, редакцию и Approval. Неоднозначная ссылка на одну из двух работ не даёт права закрыть ни одну наугад.
2. Прими решение в доверенной бизнесовой логике с согласованным порядком блокировок для входящего и команды мастера. После фиксации отзыва позднее подтверждение должно быть невозможно даже до следующего AI-хода. Свяжи отзыв с клиентским источником. Сохрани историю решений, не выполняй за мастера его [`WITHDRAW`](../../migrations/versions/0028_owner_decisions.py#L325-L338) и не записывай его автором. Не отменяй существующие согласия, услуги, брони, платежи или другие работы. Исторический факт клиента не подменять полем из модели.
3. Для полностью обработанного отзыва заверши ход без генерации по принципу R3. При самостоятельном втором вопросе не поглощай его. Оставь запрет общего `COMMIT` для Telegram v9 и ограничения R2/R3. Не разрешай отмену по `handoff.reason`, произвольному сообщению, устаревшему или чужому claim. Ни повышение бюджета, ни поглощение ошибки воркером не устраняют причину.

### Приёмка R1

- **Карточка и команда.** До отзыва право подтвердить действительно. После отзыва OWNER GET по исходному ID даёт `STALE` или `REVOKED`, `can_resolve=false`, решения мастера нет. Старый POST и повтор с нового соединения возвращают `409 STALE_STATE` или `409 APPROVAL_REVOKED`. Покажи состояние в Action Center после обновления на 1280×720 и 393×727. Новая карточка на том же отозванном основании не появляется.
- **Повтор и конкуренция.** На реальном PostgreSQL проверь повтор webhook, рестарт, запоздалый таймер и пересечение с подтверждением мастера из второго соединения. Если первым зафиксирован отзыв, позднее действие не проходит. Если первым законно завершилось решение, его история сохранена. Дай воркеру обработать очередь. Для отозванной до решения работы новых решений, Quote, outbox предложения, отправок, заказов, сеансов, удержаний, checkout, движений, фискальных обязанностей, визитов, новых напоминаний и ошибочных заданий — 0. Напоминание до отзыва остаётся в истории.
- **Границы.** Подтверди вторую явную формулировку вне текста фикстуры. Нейтральная реплика, отрицание «не отзываю заявку», цитата, пересылка, неоднозначность между работами, другой клиент или Workspace и подложный `CLIENT_WITHDRAWAL` без подтверждающего входящего не снимают право. При неизменном основании законное решение мастера остаётся возможным. Правка источника из контроля B2 по-прежнему даёт `409`. Проверь обычный B1 и целевые границы R2/R3. C1 из матрицы пока не запускай.

### Разрешённые пути и возврат

- По необходимости `backend/src/asm/service_requests/{approvals,repository,agent}.py`, `backend/src/asm/messaging/{worker,database,results}.py` и `backend/src/asm/ai/{database,runtime,runtime_contracts}.py`. Предпочти минимальное изменение в существующей точке обработки. Публичный API и интерфейс сохраняются.
- C0 резервирует `migrations/versions/0059_client_request_withdrawal.py` поверх `0058`. Не правь применённые миграции. Сверь чистую установку, переход с заполненной `0058` с ожидающей карточкой, роли и каталог. Только для обновления актуальной схемы и проверок каталога допустимы `backend/src/asm/{foundation.py,telegram/provisioning.py}`, `scripts/{native_context_db_catalog.py,m2_4_browser_fixture.py,prepare_telegram_egress.py,test_telegram_egress.sh}` и существующие файлы из `git grep -l -w 0058 9cf3f57ee14bf161d5f4bb94e9caf9716e2b1822 -- 'tests/*.py'`. В `tests/m11_a1.py` и `tests/m11_1b_fixtures.py` разрешена только точная замена номера текущей схемы `0058` → `0059`. Сохрани проверки исторических переходов.
- Адресная регрессия в `tests/test_m11_client_request_withdrawal{,_postgres}.py`. При необходимости для показа состояния карточки добавь `frontend/e2e/m11-1b-withdrawal.mjs`. Тест C0 `tests/m11_1b.py`, исходные отчёты, существующий браузерный сценарий, реестр и поручение зафиксированы.
- Для CI только `scripts/m4_runtime_db.py` и `tests/test_m4_runtime_db_runner.py`. На старте ветка отклоняется с `POLZA_RUNTIME_EVENT_BRANCH`. До Draft PR введи узкий допуск для этой ветки, точного base, дерева, единственного стартового коммита C0 с семью путями, схемы и согласованных изменений. Проверь номер PR, PR-дерево и обоих родителей merge для push/main, не трогай старые допуски. Покажи отказ при ином предке, чужом пути или изменённом тесте. Сверь `native-context-db`, каталог и проверки Foundation. Не ослабляй проверки и не меняй лимиты.
- Верни один Draft PR, полные head и дерево, команды, наблюдения до и после, результаты миграций, регрессии, CI и ограничения. Самостоятельно не сливай. Далее нужна независимая проверка C8 на точном кандидате, после слияния — сверка дерева и отдельного CI main по [IMPL-011](../decisions/IMPL-011-m11-integration-freeze.md). До этого M11.1B остаётся BLOCKED.

<a id="m11-1b"></a>

## История M11.1B · исходная остановка на B2 · 13 декабря 2026 года

**Решение C0.** [Отчёт C8](M11_1B_ACCEPTANCE.md) · [коммит `19b528b06bba91ae16f0cfd813aeb88631359359`](https://github.com/Elefesys/ai-service-manager/commit/19b528b06bba91ae16f0cfd813aeb88631359359) · дерево набора `31d5f0773880baa17def00b265b52a4d096d55f4`. Один коммит после [старта C0](https://github.com/Elefesys/ai-service-manager/commit/7ff36567c44000c34a8bee0a9d2fdec0b9c2db06), ровно четыре разрешённых файла. Продукт — `9cf3f57ee14bf161d5f4bb94e9caf9716e2b1822`, дерево `7675fb4cc748ab67da47f3e4a8aa43306bb204fc`, схема `0058`. Код продукта не менялся.

На этом продукте приняты A2 (875 ₽ от 3 500 ₽), A3 (`NONE` без магазина), A4 (полностью 1 200,01 ₽), A5 (диапазон остановлен до точной цены) и B1 (мастер назначил 4 600 ₽ при прежних 90 минутах). В B2 внутреннее напоминание и правка источника прошли. [Два воспроизведения отзыва C8](M11_1B_ACCEPTANCE.md#воспроизведение-b2) подтверждают продуктовый дефект `C8-M11.1B-01`. Сценарий C1 не запускался. На новом продукте действует правило итогового кандидата.

**Проверка C0.** При проверке Python-маршрута с перехватом команды у границы БД [валидатор v9](../../backend/src/asm/ai/contracts.py#L326-L403) принял как `CLIENT_WITHDRAWAL`, так и другую причину `handoff`. В обоих случаях [диспетчер](../../backend/src/asm/ai/database.py#L320-L348) выбрал общий `COMMIT`. В SQL из каталога `0058` строка 180 `platform.ai_runtime_command` штатно отклоняет его без [результата календаря](../../migrations/versions/0050_scheduling_reminder_routes.py#L117-L130). [Отдельный путь R2](../../migrations/versions/0057_telegram_service_request.py#L99-L120) обслуживает подготовку заявки. [Актуальность M6](../../migrations/versions/0028_owner_decisions.py#L139-L157) не учитывает отдельную реплику об отзыве. Старая редакция и её основание сохранились. Полный PostgreSQL и Chromium проверял C8. C0 назначил [R1](#m11-1b-r1).

### Исходное поручение C8

**Первый показ — A2.** Клиент получает предложение на 3 500 ₽, принимает его и выбирает время. В запросе магазину и в кабинете мастера сумма предоплаты должна составить 875 ₽. A1 показал фиксированные 500 ₽. До проверки календаря и денег в M11.2 нужно убедиться, что для других настроек система использует условия, которые принял клиент, и вовремя обращается к мастеру. Проверку настоящего магазина оставляем до подготовки первого бизнеса по [#81](https://github.com/Elefesys/ai-service-manager/issues/81).

**База и зависимости.** В `Elefesys/ai-service-manager` открой отдельный checkout ветки `c8/m11-1b-pricing-owner-decisions`. Начни со стартового коммита C0 с единственным родителем [main после #101](https://github.com/Elefesys/ai-service-manager/commit/9cf3f57ee14bf161d5f4bb94e9caf9716e2b1822) `9cf3f57ee14bf161d5f4bb94e9caf9716e2b1822`, дерево продукта `7675fb4cc748ab67da47f3e4a8aa43306bb204fc`. Зависимость [M11.1A / R3](#m11-1a-r3) принята. Подготовка и отчёт C8 имеют свои SHA. До запуска сверь, что отличия от продукта ограничены документами C0 и разрешёнными ниже файлами C8. Схема `0058` поверх `0057`, новых миграций нет.

**Основание.** [AGENTS.md](../../AGENTS.md), [IMPL-011](../decisions/IMPL-011-m11-integration-freeze.md), [MVP §§19–19.1](../architecture/06_MVP_SPEC.md), [Spec §23.18](../architecture/01_ARCHITECTURE_SPEC.md), [ADR-063, 078–081, 185, 262–265 и 272](../architecture/02_ARCHITECTURE_DECISIONS.md). Цену и длительность определяют опубликованные правила или явное решение мастера. Для процентной и полной предоплаты нужна согласованная точная база. Модель не задаёт критические параметры.

#### Порядок проверки на одном продукте

| ID | Действие и проверяемый результат |
|---|---|
| A2 | Опубликуй формулу мастера, правило времени и `PERCENT_DEPOSIT` 25%. Для размера 20 мм используй [условия Q2](../../tests/test_m6_quote_delivery_postgres.py#L119) без подготовки готовой заявки. Сверь исходные данные, версии расчёта и условий, 3 500 ₽ и 90 минут в доставленном предложении. После согласия и выбора проверь обязательство, checkout, одно поступление 87 500 копеек и визит на согласованное время. |
| A3 | Для `NONE` пройди запись без подключения магазина. Явный выбор подтверждает один визит. Платёжных обязательств, checkout, обращений к магазину для записи, денежных движений, фискальных обязанностей по предоплате и фиктивного `PAID` — 0. |
| A4 | При `FULL_PREPAYMENT` проследи совпадение точной цены принятого предложения, суммы к оплате и одного поступления до копейки. |
| A5 | При диапазоне без точной базы для процента покажи уточнение или задачу мастеру и доступный следующий шаг. До уточнения нет расчёта по середине диапазона, ссылки, списания и записи. |
| B1 | При `OWNER_QUOTE` открой единственную карточку в Action Center. Мастер задаёт цену, рассчитанная по правилу длительность и её основание сохраняются. Проверь продолжение диалога, доставку предложения, явное согласие, выбор и оплату до визита. |
| B2 | Задержи решение мастера. Проверь ограниченное внутреннее напоминание по действующей политике, отсутствие дубликатов и обещания срока клиенту. Отдельно измени основание запроса и отдельно проверь отзыв клиентом. В каждом случае предъяви старое решение и докажи, что по старой версии нет нового предложения, заказа, записи или отправки. |
| C1 | Запрос на перекрытие или случай с недостатком данных должен попасть мастеру с причиной. Покажи, что видит каждая сторона, и пройди штатное уточнение или ответ мастера. Без выдуманного обещания выполнимости, цены, длительности или автономной записи. |

**Стенд и начало каждого пути.** Synthetic TEST, отдельная `asm_test`, PostgreSQL 18.6, Python 3.13 и [условия R3](M11_1A_R3_C8_ACCEPTANCE.md). Из [A1](../../tests/m11_a1.py) и [его помощников](../../tests/m11_a1_fixtures.py) импортируй подходящие шаги. Проверки фиксированных 4 000 ₽, 65 минут и 500 ₽ в A1 оставь без изменений. Подготовь только бизнес, знания, прайс, расписание, политики и подключения. Для каждого варианта начни новый диалог с текстом и фото через webhook. Проверь автоматический Vision, знания и источники заявки. Работают штатные воркеры, API, БД и Chromium. Имитируй только внешние Telegram, AI/Vision и магазин. Без реальных данных и платных вызовов. SQL только для сверки. Не подставляй заявку, Quote, согласие, заказ, платёж, визит, права или статусы. Для времени используй согласованные тестовые часы с сохранением окна ответа.

**Общий результат A2–A4 и B1.** В каждой цепочке возьми коды согласия и выбора из фактической доставки. Проверь согласие и повтор с доступным бюджетом AI. Лишних генераций, embeddings и ошибочных заданий — 0. Один заказ, один сеанс, один визит, одно подтверждение, отдельное напоминание 0 → 1 → 1. В платных случаях проверь удержание, одну ссылку, уведомление, проверочный GET, одно движение и соответствующую фискальную обязанность. Отделяй проверку подключения от сверки платежа. Повтор входящих и рестарт сохраняют ID без повторных денежных и внешних эффектов. Сопоставь OWNER API и кабинет мастера на 1280×720 и 393×727 в Chromium, включая открытие работы после перезагрузки. Для остановленных путей предъяви причину и доступное действие. Ранний отказ по другой причине не засчитывай.

#### Границы и возврат в C0

Разрешены только `tests/m11_1b.py`, при необходимости `tests/m11_1b_fixtures.py` и `frontend/e2e/m11-1b.mjs`, а также `docs/tasks/M11_1B_ACCEPTANCE.md`. Сохрани последовательный запуск с остановкой при первой ошибке из корня подготовленного checkout.

```bash
python -m pytest -c pyproject.toml -xqs tests/m11_1b.py --tb=short
```

- Зафиксируй по [формату C0](#m11-freeze) версии настроек, команду подготовки, результаты семи строк, ID цепочек, счётчики до/после и наблюдения на обеих ширинах. Полные диалоги, ссылки на оплату, секреты и личные данные в отчёт не включай.
- При первом разрыве исключи ошибку стенда или имитатора, повтори только проблемный участок на чистых данных и передай C0 команду, ожидание, факт и первую неверную границу. Остальные непроверенные строки оставь NOT RUN. Не обходи разрыв подстановкой состояния. Не меняй продукт, A1, миграции, CI, реестр или этот файл.
- Верни один коммит с проверкой и отчётом в этой ветке, полный SHA и дерево набора отдельно от продукта. PR не открывай. Ветка служит для независимой проверки. Для неё нет допуска `m4-runtime-db` на PR (`POLZA_RUNTIME_EVENT_BRANCH`). Изменение продукта и перенос новых сценариев в main требуют отдельного поручения C0. M11.2 пока не выдана.

<a id="m11-1a-r3"></a>

## M11.1A-R3 · INTEGRATED / VERIFIED · A1 PASS · 13 декабря 2026 года

**Решение C0.** [Независимая приёмка C8](M11_1A_R3_C8_ACCEPTANCE.md) подтверждает закрытие `C0-M11.1A-03`. На `0057` согласие и его повтор израсходовали 4/4 вызова и оставили два `DEAD`. На `0058` при доступном лимите дополнительных вызовов модели, embeddings и заданий `AI_GENERATE` — 0, ошибок — 0. Сохранились одно согласие, один заказ и один сеанс. Следующий запрос времени получил варианты в том же втором допуске. C8 также проверил смешанный ход с отдельным вопросом, повтор, откат, takeover и контроль v7.

**A1 v9.** Новое фото после Resume прошло один автоматический Vision. Предложение на 4 000 ₽ за 65 минут, оба кода из доставки, предоплата 500 ₽. Один проверочный GET, одно движение, один визит `01a27006-fe5e-7868-9389-b4b9031f5093`, одна обязанность `PREPAYMENT / REQUIRED`, одно подтверждение. Напоминания 0 → 1 → 1, повторных эффектов после рестарта нет. В Chromium на 1280×720 и 393×727 тот же визит виден из календаря и переписки после перезагрузки. Это подтверждает создание обязанности. Проверки K1/K2 остаются впереди.

**Интеграция.** [#101](https://github.com/Elefesys/ai-service-manager/pull/101) вошёл в [main `9cf3f57ee14bf161d5f4bb94e9caf9716e2b1822`](https://github.com/Elefesys/ai-service-manager/commit/9cf3f57ee14bf161d5f4bb94e9caf9716e2b1822). Родители `5da99ddde1c9d84450853268c41f8b407b47add7` и `049bc61f0b9e4b637d9f02fd0f0934141e577d5a`. Дерево `7675fb4cc748ab67da47f3e4a8aa43306bb204fc` совпало с кандидатом C8 и проверочным слиянием GitHub. [CI PR](https://github.com/Elefesys/ai-service-manager/actions/runs/49066153173) и отдельный [push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/49086375712) прошли 12/12. На main [Foundation](https://github.com/Elefesys/ai-service-manager/actions/runs/49086375712/job/150996932539) прошёл 5 830 тестов без PostgreSQL и 1 637 с PostgreSQL, включая шесть проверок R3. [Native Context](https://github.com/Elefesys/ai-service-manager/actions/runs/49086375712/job/150992646107) — 112/112, [M4](https://github.com/Elefesys/ai-service-manager/actions/runs/49086375712/job/150992646102) — 160/160 на `0058` с совпадающими родителями, деревом и перечнем путей. [Browser](https://github.com/Elefesys/ai-service-manager/actions/runs/49086375712/job/150992646223) — 114. Повтор A1 на идентичном дереве не требуется. При изменении продукта применяется правило итогового кандидата [IMPL-011](../decisions/IMPL-011-m11-integration-freeze.md).

### Исходное поручение R3 для C4

**Клиент принимает предложение и получает варианты времени.** Если клиент прислал только точную фразу согласия и M6 уже зарегистрировал её, повторная обработка моделью тратит лимит следующей реплики. Отложить исправление до M11.1B нельзя. Этот же переход нужен всем вариантам записи с согласием.

**База и ответственность.** Репозиторий `Elefesys/ai-service-manager`, ветка `c4/m11-1a-r3-accepted-quote-turn`. Начни со стартового коммита C0 с единственным родителем [main после #100](https://github.com/Elefesys/ai-service-manager/commit/5da99ddde1c9d84450853268c41f8b407b47add7) `5da99ddde1c9d84450853268c41f8b407b47add7`, дерево `1b0dc3266e10c3133316376fbdd744df128c7977`, схема `0057`. Входные зависимости — M6, R1, R2 и R2-CI. C4 ведёт допуск AI, C2 отвечает за транзакцию PostgreSQL, C3 за группировку входящих. Один результат в одной ветке.

### C0-M11.1A-03 · воспроизведение на 0057

Из корня стартового коммита запусти [A1](../../tests/m11_a1.py) на отдельной пустой `asm_test`. [Подготовка PostgreSQL 18.6, Chromium и общих тестовых часов](M11_1A_ACCEPTANCE.md#m11-1a-after-r2-result). Для изоляции дефекта до согласия достаточно bootstrap и `alembic upgrade 0057` с окружением synthetic TEST. Для полного пути подготовь также frontend и часы со старта PostgreSQL. Время начала теста, например 18 часов по Москве, должно оставлять напоминание внутри окна ответа.

```bash
python -m pytest -c pyproject.toml -qs tests/m11_a1.py --tb=short
```

- **Исходный прогон.** [Сценарий C8](https://github.com/Elefesys/ai-service-manager/blob/9841c04f815eb3afe5d827e9524017974ef4eb50/tests/m11_a1.py) доходит до напоминания. На согласии и повторе задания `AI_GENERATE` заканчиваются `DEAD / DEPENDENCY_UNAVAILABLE`. В журнале PostgreSQL виден `BUDGET_EXHAUSTED`. Новый допуск перед запросом времени сохранил тот же диалог и позволил продолжить.
- **Контроль C0.** В стартовом сценарии второй допуск `EVAL_ONLY` выдан перед согласием, на тот же диалог, с прежними ограничениями. Повтор webhook не добавляет задания. «Принимаю Q-…» и отдельное новое сообщение с этой же фразой дали два `ACCEPTED`, одно согласие `01a26ae5-1999-7f2e-a877-92a379b1bcf3` и один заказ `01a26ae5-1999-7f7a-a1db-e2cfdb4790f7`. Событие `agreement_ai_budget` показывает 2 запроса embeddings, 2 вызова модели, 2 задания `DEAD`. Проверка `C0-M11.1A-03` падает до календаря. Ответ модели `no_reply / AGREEMENT_HANDLED` попал в обычный `COMMIT`, оба раза получен `P2001 / NOT_ALLOWED` в строке 180 установленной `platform.ai_runtime_command`.
- **Последствие.** В отдельном диагностическом прогоне C0 с тем же порядком двух допусков после повторного согласия израсходовано 4/4 вызова второго сеанса. Входящее «На завтра после обеда» обработано, но `AI_GENERATE` получил `BUDGET_EXHAUSTED`. Клиент получил только предложение. Доступных вариантов времени, удержаний и запросов на создание платежа — 0. Для проверки этого последствия в отдельной копии исходного сценария C8 перенеси создание `calendar_start` перед согласием. Используй его для обоих сообщений согласия и запроса времени. Сохрани остальные проверки. Остановка произойдёт на `scheduling_action` после запроса времени.

**Причина и решение C0.** [Обработчик M6](../../migrations/versions/0030_quote_acceptance.py#L367) получает результат обработки входящего, которое уже включено в Turn. M6 отдельно фиксирует `ACCEPTED`. [Воркер](../../backend/src/asm/messaging/worker.py#L205) передаёт этот Turn [на постановку AI](../../backend/src/asm/messaging/database.py#L964). В `platform.ai_delivery_enqueue` нет проверки, исчерпано ли содержание хода принятой командой. Для обычного [COMMIT](../../backend/src/asm/ai/database.py#L344) действует [ограничение Telegram v9](../../migrations/versions/0050_scheduling_reminder_routes.py#L118) с узким [допуском R2](../../migrations/versions/0057_telegram_service_request.py#L105). Отказ корректен. Ошибка возникает раньше, когда уже выполненную команду снова передают модели.

Применяем [Spec §8.11](../architecture/01_ARCHITECTURE_SPEC.md#L1543), [ADR-062, 063 и 264](../architecture/02_ARCHITECTURE_DECISIONS.md#L465) и [IMPL-006, пп. 4–5](../decisions/IMPL-006-m6-pilot-agreement.md#L26). Для отдельного хода, полностью состоящего из уже принятых M6 согласий, завершить обработку до внешнего AI-вызова. Основание — доверенный результат M6 для конкретных актуальных сообщений и клиента. Разбор строки в воркере, новый ответ модели, повышение лимита и общий допуск `no_reply` исключены. Ограничения [R2](#m11-1a-r2) сохраняются.

### Критерии R3

1. Сначала воспроизведи `C0-M11.1A-03`. После исправления для согласия, повтора webhook, отдельного повтора фразы и рестарта сохраняются исходные ID и источник, одно согласие, один заказ и один сеанс. Дополнительно к предложению на этой границе 0 отправок, 0 вызовов модели, Vision и embeddings, 0 зависших и 0 ошибочных заданий. Не подменять ошибку отметкой об успехе.
2. Если в том же Turn есть отдельный запрос времени, не потерять его. Проверь смешанный ход и самостоятельный следующий запрос. Одного совпадения текста недостаточно. Чужая реплика, правка сообщения или отсутствие результата M6 не должны давать этот допуск. Сохрани защиту от устаревшего claim, смены управления и повторной обработки после сбоя. Покажи, что общий `COMMIT` v9 по-прежнему закрыт, подготовка заявки R2 и календарный `FINISH` работают.
3. В полном v9 на исправленном кандидате используй второй сеанс с согласия до выбора времени без третьего допуска. Получи и используй код из доставленных вариантов. Доведи ту же работу до одного платежа на 500 ₽, визита, обязанности `REQUIRED`, подтверждения и напоминания 0 → 1 → 1. Проверь Chromium на обеих ширинах и контроль v7 из отчёта. Никаких готовых состояний, ручных изменений сроков, прав или задач. Внешние системы имитируются.

### Разрешённые пути R3

- По необходимости `backend/src/asm/ai/{runtime,database,runtime_contracts}.py` и `backend/src/asm/messaging/{worker,database,results}.py`. Выбери минимальную точку с авторитетным состоянием. Сохрани атомарность, привязку к Workspace, Business, Client, Conversation, версии Turn и исходным сообщениям, повтор после потери ответа и обычную обработку других ходов.
- Если требуется изменение БД, C0 резервирует для C2 `migrations/versions/0058_accepted_quote_turn.py` поверх `0057`. Проверить чистую установку и обновление заполненной `0057`. Исторические миграции не менять. Только для обновления текущей схемы, каталога и ролей допустимы `backend/src/asm/{foundation.py,telegram/provisioning.py}`, `scripts/{native_context_db_catalog.py,m2_4_browser_fixture.py,prepare_telegram_egress.py,test_telegram_egress.sh}` и существующие файлы из `git grep -l -w 0057 5da99ddde1c9d84450853268c41f8b407b47add7 -- 'tests/*.py'`.
- Адресная регрессия в `tests/test_m11_accepted_quote_turn{,_postgres}.py`. В `tests/m11_a1.py` сохранить проверку C0 и последовательность событий. При смене схемы обновить номер проверяемой ревизии. Исходный отчёт C8, помощники, браузерный сценарий, реестр и поручение зафиксированы C0.
- Для CI только `scripts/m4_runtime_db.py` и `tests/test_m4_runtime_db_runner.py`. На базе `0057` ветка пока получает `POLZA_RUNTIME_EVENT_BRANCH`. До PR подготовить собственный точный допуск, включая базу и дерево, единственного родителя стартового коммита, его SHA, дерево и шесть путей, проверяемую схему, ограниченный состав правок и обоих родителей слияния. Проверь фактическое Git-дерево и отрицательные случаи. Сверь номер PR, когда его назначит GitHub. Не использовать допуски планирования или R2.

**Возврат в C0.** Один Draft PR с полным head и деревом, фактом до и после, командами, результатами CI и ограничениями. Без слияния. Нужна независимая проверка C8 на кандидате до слияния, затем сверка дерева и отдельного CI main.

<a id="m11-1a-after-r2"></a>

## История A1 после R2 · C8 прошёл путь · до R3 приёмка C0 была заблокирована

[Отчёт C8](https://github.com/Elefesys/ai-service-manager/blob/9841c04f815eb3afe5d827e9524017974ef4eb50/docs/tasks/M11_1A_ACCEPTANCE.md#m11-1a-after-r2-result) · [коммит](https://github.com/Elefesys/ai-service-manager/commit/9841c04f815eb3afe5d827e9524017974ef4eb50) · дерево `baed352f7e50218ba7d106bc704aa5b8d9f5cc58`. Поверх `8770da5` изменены только четыре разрешённых файла. C0 повторил неизменённый v9 на чистой `0057` за 33,95 с. Один Vision, предложение на 4 000 ₽ за 65 минут, один POST создания и один GET платежа, движение 500 ₽, один визит `01a26ae0-6e85-7c9b-aa25-258ac607dbee`, одна обязанность `REQUIRED`, одно подтверждение, напоминания 0 → 1 → 1. Chromium показал этот визит из обоих разделов до и после перезагрузки на 1280×720 и 393×727. Контроль v7 прошёл у C8. Результат по бизнес-объектам подтверждён. На этом шаге C0 запросил [R3](#m11-1a-r3).

### Исходное поручение C8 после R2

**Результат для пилота.** Клиент получает предложение, отвечает кодом, выбирает время и вносит тестовую предоплату. Мастер видит именно эту работу в календаре и переписке. R2 доказал доставку предложения. Связь со следующими действиями одного клиента остаётся непроверенной.

**Старт.** Репозиторий `Elefesys/ai-service-manager`, ветка `c8/m11-1a-quote-to-reminder`. Продукт — [main после #100](https://github.com/Elefesys/ai-service-manager/commit/5da99ddde1c9d84450853268c41f8b407b47add7) `5da99ddde1c9d84450853268c41f8b407b47add7`, дерево `1b0dc3266e10c3133316376fbdd744df128c7977`. Начни с единственного коммита C0 непосредственно над этой базой. Он меняет только реестр и этот документ. Выполнены R1, R2 и R2-CI. Основание — [IMPL-011](../decisions/IMPL-011-m11-integration-freeze.md), [ADR-014–016, 084, 185, 202–204](../architecture/02_ARCHITECTURE_DECISIONS.md), [MVP §19](../architecture/06_MVP_SPEC.md).

**Стенд.** Synthetic TEST, отдельная пустая `asm_test`, PostgreSQL 18.6, Python 3.13, UTF-8 / `en_US.UTF-8` / UTC, vector 0.8.6 и btree_gist 1.8. После bootstrap применить `alembic upgrade 0057`. Оставить штатные API, бизнес-команды, БД и воркеры. Внешние Telegram, AI/Vision и магазин имитируются. Начни с [принятого сценария](https://github.com/Elefesys/ai-service-manager/blob/5da99ddde1c9d84450853268c41f8b407b47add7/tests/m11_a1.py) (blob `1960a73c5adfbb1bd83c8be4d28074c03527b315`). Сохрани явный запуск v9 из корня.

```bash
python -m pytest -c pyproject.toml -qs tests/m11_a1.py --tb=short
```

1. **Первая новая проверка — согласие.** В этом же запуске пройди с нуля приветствие, Resume, текст и фото, автоматический Vision, знания, заявку с источниками, оценку, расчёт и доставку Quote. Сохрани проверки повторов R2 и контрольный режим v7. Отдельно повторять всю приёмку R1 и R2 не требуется. Из текста, принятого имитатором Telegram, возьми точную строку «Принимаю Q-…». Отправь её новым входящим событием того же клиента через `/webhooks/telegram`. До согласия заказов и сеансов 0. После — один заказ и один сеанс, связанные с исходной версией Quote и заявки. Повтор webhook и повтор этой фразы отдельным сообщением не создают вторую работу.
2. **Время и предоплата.** В этом диалоге запроси время. Возьми конкретный «S-…» из доставленных вариантов и пришли «Выбираю S-…». Сверь исходные 4 000 ₽, 65 минут и депозит 500 ₽. До оплаты должны быть одно удержание со сроком, одно обязательство, один объект магазина и доставленная ссылка, подтверждённых визитов и сообщений об успешной записи 0.
3. **Сверка и визит.** Проведи своевременную оплату у имитатора для этого объекта. Передай уведомление через webhook. Проверь чтение платежа у имитатора через GET и последующую штатную обработку M8. Раздельно зафиксируй исходы сверки и обработки. Ожидаются ровно одно движение на 500 ₽, один визит в выбранное время, одна фискальная обязанность и одно подтверждение клиенту. Повтор уведомления и рестарт не добавляют POST, движений, записей или повторных отправок.
4. **Напоминание и мастер.** При доступном маршруте доведи тестовые часы до срока штатной цели. Число полученных напоминаний до срока, после него и после повтора с новым воркером — **0 → 1 → 1**. Отличи их от подтверждения визита. В Chromium 1280×720 и 393×727 через обычный вход мастера открой работу из календаря и переписки. После обновления сверь клиента, время, предоплату и состояние чека с этой же цепочкой ID.

**Граница стенда.** Текущий [IntentModel](../../tests/test_m6_agent_intents_postgres.py) предлагает подготовку заявки. Для последующих реплик используй подходящий типизированный ответ по реальному контексту, см. [SchedulingFake](../../tests/test_m7_scheduling_intents_postgres.py). В R2 воркер подключал checkout. Для оплаты проверь также подключение штатной сверки, см. [ReconciliationWire и payment_webhook](../../tests/test_m8_payment_reconciliation_postgres.py). Учитывай внешние вызовы на протяжении всего сценария. Отдельно считай проверку подключения магазина и чтение конкретного платежа. Перед выводом о дефекте продукта исключи ошибку имитатора или сборки стенда.

**Без подстановки.** Готовить можно только бизнес, знания, прайс, расписание, политики и подключения. Не вызывай помощники, создающие готовую работу или согласие. Бери оба кода только из полученных сообщений. Не исправляй вручную статусы, права, денежные движения, задания или сроки. SQL используй для сверки. Если для времени нужен тестовый приём, опиши его и сохрани штатные условия допуска и доставки.

**Что вернуть.** Сохрани один коммит с воспроизведением и отчётом в этой ветке. Разрешены только `tests/m11_a1.py`, при необходимости `tests/m11_a1_fixtures.py`, `frontend/e2e/m11-a1.mjs` и `docs/tasks/M11_1A_ACCEPTANCE.md` с сохранением истории первого прогона. Укажи полный SHA и дерево, команды, версии настроек, обезличенную цепочку ID, счётчики и фактические результаты. При первом подтверждённом разрыве остановись, зафиксируй вход, ожидание, факт, причину или недостающий факт, минимальное повторение и NOT RUN для последующих шагов. Не публикуй секреты и полные ссылки оплаты.

Это ветка проверки C8. Продукт, миграции, остальные тесты, CI и реестр не менять. У этой ветки нет допуска `m4-runtime-db`. Передай C0 ссылку на коммит без открытия PR. Перед интеграцией C0 проверит состав сценария и отдельный допуск CI.

<a id="m11-1a-r2-ci"></a>

## M11.1A-R2-CI · INTEGRATED / VERIFIED · 12 декабря 2026 года

На [push/main после #99](https://github.com/Elefesys/ai-service-manager/actions/runs/48931173792/job/150498027523) Foundation прервался через 180 минут. В PostgreSQL прошли 1 551 из 1 631 теста. Для 80 тестов итогового результата нет. [#100](https://github.com/Elefesys/ai-service-manager/pull/100) увеличил время только для Foundation до 240 минут. C8 проверил допуск независимо. В workflow изменена одна строка, все задания и проверка полноты сохранены.

[CI PR](https://github.com/Elefesys/ai-service-manager/actions/runs/48950248006) и [push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/48968322345) — 12/12 SUCCESS с первой попытки. [Фактический main](https://github.com/Elefesys/ai-service-manager/commit/5da99ddde1c9d84450853268c41f8b407b47add7) имеет родителей `890efd72636179d758611faad218c76cb6790bd7` и `608e2d190bdc87feb4e951dc787545af97b23aa0`. Дерево `1b0dc3266e10c3133316376fbdd744df128c7977` одинаково у кандидата, проверочного слияния и `main`. В [артефакте PR](https://github.com/Elefesys/ai-service-manager/actions/runs/48950248006/artifacts/16613918412) и [артефакте main](https://github.com/Elefesys/ai-service-manager/actions/runs/48968322345/artifacts/16620283626) сверены идентификаторы и результаты Foundation PostgreSQL. В обоих случаях 1 631/1 631 PASS. На `main` [M4](https://github.com/Elefesys/ai-service-manager/actions/runs/48968322345/artifacts/16614318343) — 160/160, схема `0057`, 598 функций и 128 таблиц. [Chromium](https://github.com/Elefesys/ai-service-manager/actions/runs/48968322345/artifacts/16616666308) — 76 проверок на обычной ширине и 38 на узкой. C0 подтвердил отсутствие изменений в приложении, миграциях и `tests/m11_a1.py` относительно #99. Обычный набор CI не запускает A1 автоматически.

<a id="m11-1a-r2"></a>

## M11.1A-R2 · INTEGRATED / VERIFIED · synthetic LOCAL/TEST

C0 принял [отчёт C8](https://github.com/Elefesys/ai-service-manager/pull/99#issuecomment-7644373215) по `5262ab2201c4041b403b54ff819d93370d423d95`. После Resume мастер увидел одну заявку с четырьмя фактами и источниками. M6 рассчитал 4 000 ₽, 65 минут и предоплату 500 ₽. Предложение доставлено один раз. После повтора и рестарта сохранились ID и редакция, до согласия заказов и визитов 0. Пройдены 13 адресных и 9 дополнительных проверок. [Слияние #99](https://github.com/Elefesys/ai-service-manager/commit/890efd72636179d758611faad218c76cb6790bd7) сохранило принятое дерево. Полная проверка неизменённого продукта на `main` завершена после [R2-CI](#m11-1a-r2-ci).

### Исходное поручение C4

**Первый показ.** Клиент присылает подпись и фото после Resume. Мастер открывает в существующем OWNER API одну заявку на эту работу и видит факты с источниками. Сейчас фото распознано, но заявок у мастера 0. От этой заявки зависят расчёт, предложение и запись, поэтому исправление нужно в A1.

**Старт.** Репозиторий `Elefesys/ai-service-manager`, ветка `c4/m11-1a-r2-telegram-service-request`. База `5ba660ef6d5a43f30ab6cf14e2956c58f24754ed`, дерево `9a957452bb0568d9b62c8f6f32e251c0231c802e`, PostgreSQL 18.6, схема `0056`, synthetic TEST. Начать с первого коммита поручения C0 поверх базы. Он содержит только реестр, этот документ и исходный отчёт C8. C4 ведёт один Draft PR, C2 отвечает за транзакцию и миграцию, C1 за результат команды M6. C8 проверяет точный кандидат до слияния. [База после #98](https://github.com/Elefesys/ai-service-manager/commit/5ba660ef6d5a43f30ab6cf14e2956c58f24754ed) · [приёмка R1](#m11-1a-r1).

**Разрыв `C0-M11.1A-02`.** На пустой `asm_test` запустить `python -m pytest -c pyproject.toml -qs tests/m11_a1.py --tb=short` с профилем `v9` по умолчанию. Снять результат до изменений. Задание `AI_GENERATE` доходит до одного `no_reply / REQUEST_PREPARATION` с `prepare_service_request` для текущей реплики. При `COMMIT` PostgreSQL возвращает `P2001 / NOT_ALLOWED`, задание завершается `DEAD / DEPENDENCY_UNAVAILABLE`. В применяемом каталоге `0056` строка 173 `platform.ai_runtime_command` требует результат календарного `FINISH` в той же транзакции. Далее `service_request_agent_begin` уже распознаёт v9, но допускает только активное соединение с `provider=CONTROLLED`. В Python `_commit_service_intents` начинает с `COMMIT` и затем выполняет доменные стадии M6. [Отчёт, настройки БД и команды](M11_1A_R1_C8_ACCEPTANCE.md) · [ограничение 0050](../../migrations/versions/0050_scheduling_reminder_routes.py#L118) · [вход M6](../../migrations/versions/0031_service_intents.py#L1911) · [воркер](../../backend/src/asm/ai/database.py#L401).

**Решение C0 · REVISED для synthetic Telegram v9.** Расширяем введённый в M9 допуск календаря ровно на одно типизированное намерение `prepare_service_request` для однозначной текущей работы. Доверенный код фиксирует его штатной командой M6. PostgreSQL проверяет конкретную операцию, claim, AIRun, Turn, поколение Resume, область клиента, активное соединение, актуальную версию источника и право ответа при записи. При необходимости воркер получает свежее наблюдение Telegram вне бизнес-транзакции и проверяет его версию при фиксации. Разрешённый профиль — `asm_test`, `SYNTHETIC_SERVICE_INTENTS_V1`, `conversation_v9 / conversation_result_v5`, маршрут `FAKE / EVAL_ONLY`. Календарное действие по-прежнему требует свой канонический `FINISH`. Отдельное `request_owner_decision`, комбинация намерений и произвольный результат модели находятся вне нового допуска. У доменной команды сохраняются её штатные последствия. [IMPL-006](../decisions/IMPL-006-m6-pilot-agreement.md) · [ограничения M9](../decisions/IMPL-009-m9-pilot-reminders.md) · [ADR-057–059](../architecture/02_ARCHITECTURE_DECISIONS.md).

### Критерии приёмки R2

1. На новом диалоге через штатный `/webhooks/telegram` тестового API, воркеры и PostgreSQL пройти тот же A1 с нулевого состояния. Сохранить проверки R1 с одним вызовом Vision до модели. Для v9 показать `AI_GENERATE=SUCCEEDED`, результат команды с `request_id`, ровно одну заявку в `GET …/service-requests/cards` и её чтение через `GET …/service-requests?request_id=…`. Сверить Workspace, Business, Client, Conversation, AIRun, исходные `message_id` и `source_version`, факты заявки и привязку файла/анализа в этой цепочке. Контрольный v7 завершается прежним ответом.
2. Оценку, расчёт и подготовку предложения оставить в штатной транзакции M6. Записать фактические ID и исходы. Для готового Quote сверить условия из опубликованной конфигурации A1 — 4 000 ₽, 65 минут, депозит 500 ₽. Создание Quote, задание Outbox и наблюдаемая доставка — разные факты. До явного согласия заказов, сеансов, оплат и визитов 0. Если обнаружится следующий разрыв, сохранить его вход и результат.
3. Повторить исходное событие и перезапустить воркер. ID и редакция заявки сохраняются, анализ и внешние вызовы остаются единичными там, где они уже состоялись. Повторных Quote, задач доставки и сообщений 0. Проверить атомарность при прерывании до фиксации и повторное чтение результата после успешного коммита.
4. Проверить отказ при takeover, отзыве права ответа, изменении источника и источнике другого клиента того же Workspace. При каждом отказе новых коммерческих и внешних эффектов 0 после проверяемой границы. Прямой `COMMIT` без подтверждённой операции, отдельное неподдерживаемое намерение и подмена результата календаря получают отказ. Сохранить положительный календарный путь v9 и путь M6 с `CONTROLLED`. Для R2 достаточно адресных регрессий на этих границах. Финальный показ в Chromium относится к сквозной A1.

### Разрешённые пути R2

| Область | Пути и объём |
|---|---|
| Исполнение | `backend/src/asm/ai/{database,intake,runtime_contracts}.py`, `backend/src/asm/messaging/{database,results}.py`, `backend/src/asm/service_requests/agent.py`. Менять нужные части существующего исполнения и проверки полномочий. |
| PostgreSQL | C0 резервирует для C2 `migrations/versions/0057_telegram_service_request.py` поверх `0056`. Проверить чистую установку и переход с заполненной `0056` с сохранением прежних данных и ограничений. |
| Воспроизведение | Расширить `tests/m11_a1.py` от принятой границы до чтения заявки. Базовый blob `a4a5b4817027c42bd01cb7c07e2f770087cfd75e`. Для адресных проверок — `tests/test_m11_telegram_service_request{,_postgres}.py`. Внешние Telegram, AI/Vision и магазин имитируются. Данные работы создаёт только проверяемый путь. |
| CI и схема | `scripts/m4_runtime_db.py`, `tests/test_m4_runtime_db_runner.py`. Для новой ревизии обновить только проверки текущей схемы, каталога и ролей в `backend/src/asm/{foundation.py,telegram/provisioning.py}`, `scripts/{native_context_db_catalog.py,m2_4_browser_fixture.py,m2_4_browser_worker.py,prepare_telegram_egress.py,test_telegram_egress.sh}` и существующих файлах из `git grep -l -w 0056 5ba660ef6d5a43f30ab6cf14e2956c58f24754ed -- 'tests/*.py'`. Исторические ревизии и их проверки сохраняются. |

**Допуск CI.** До открытия PR подготовить отдельное правило `m4-runtime-db` для этой ветки, базы, поручения C0, `0057` и явного набора путей. При открытии сверить номер PR, закреплённый в правиле, с номером, выданным GitHub. Закрепить SHA и дерево поручения, его единственного родителя, три документа и обоих родителей слияния. Локально проверить положительные `pull_request` и `push/main`, отказы на посторонние ветку, базу, предка или файл и изменение поручения. Допуски #97 и #98 закреплены за своими кандидатами. Workflow и лимиты CI вне среза.

**Верни C0** один Draft PR, полный head и дерево, команду запуска, состояние до и после, `request_id` с источниками, счётчики повторов, результаты проверки схемы и CI. Следующим действием на готовом кандидате будет независимая проверка C8.

<a id="m11-1a-r1"></a>

## M11.1A-R1 · INTEGRATED / VERIFIED · synthetic LOCAL/TEST

В обоих профилях, `v9` и контрольном `v7`, после Resume первый запрос модели получил применённый анализ текущего фото и опубликованные знания бизнеса. Vision вызван один раз. При повторе и рестарте сохранился исходный анализ. Для `UNKNOWN` новых POST 0. C8 прошёл 19/19 адресных проверок и 8/8 дополнительных. Дерево принятого кандидата `9a957452bb0568d9b62c8f6f32e251c0231c802e` совпало с фактическим `main` `5ba660ef6d5a43f30ab6cf14e2956c58f24754ed`. Схема `0056`. [Исходное поручение R1](https://github.com/Elefesys/ai-service-manager/blob/9231d720d4a54129473d3b20b10f4c63e7eac4dd/docs/tasks/M11_HANDOFF.md#m11-1a-r1) · [отчёт C8](M11_1A_R1_C8_ACCEPTANCE.md) · [PR #98](https://github.com/Elefesys/ai-service-manager/pull/98).

CI PR и отдельный `push/main` прошли 12/12. На `main` пройдены 160/160 проверок M4, 1 619/1 619 Foundation PostgreSQL и 114/114 проверок Chromium. В первой попытке `connect5-migration (docker29, intent)` остановилась при `systemctl restart docker` до теста миграции. На том же SHA повтор прошёл с Docker 29.8.2 и Compose 5.5.1. Причина первого отказа службы остаётся неизвестной. [CI кандидата](https://github.com/Elefesys/ai-service-manager/actions/runs/48778188126) · [CI main](https://github.com/Elefesys/ai-service-manager/actions/runs/48815495898) · [первый журнал](https://github.com/Elefesys/ai-service-manager/actions/runs/48815495898/job/150089954091) · [успешная миграция](https://github.com/Elefesys/ai-service-manager/actions/runs/48815495898/artifacts/16557027316).

<a id="m11-1a"></a>

## История A1 · первый прогон C8 до R1 и R2

C0 принял [воспроизведение C8](https://github.com/Elefesys/ai-service-manager/commit/c2484ff732671dda8818265e3a6041f8629e1dc9) и [отчёт о первом разрыве](M11_1A_ACCEPTANCE.md). На том же дереве продукта C0 повторил оба варианта на PostgreSQL 18.6. В каждом случае фото поступило после Resume, а в первом запросе модели сведений анализа не было. По отдельной команде владельца анализ того же фото успешно применился. Путь до напоминания и экранов мастера не пройден. Ниже сохранены исходные условия. Для текущей проверки см. [поручение C8 после R2](#m11-1a-after-r2).

**Исходное поручение C8.** Продукт — [main после #97](https://github.com/Elefesys/ai-service-manager/commit/dafdd79f1c2891d846038f980928574ea4062be3) `dafdd79f1c2891d846038f980928574ea4062be3`, дерево `e6f7847f942a0c0b8458a7a1223c31395e02a2e2`, PostgreSQL 18.6, схема `0055`. Старт в `Elefesys/ai-service-manager`, ветка `c8/m11-1a-first-journey` из единственного коммита поручения C0 поверх этой базы. Прочти AGENTS, активный блок реестра и IMPL-011. Зависимость M11.0 закрыта.

**Пути C8.** Сохрани воспроизводимый сценарий в `tests/m11_a1.py`, при необходимости помощники в `tests/m11_a1_fixtures.py`, браузер в `frontend/e2e/m11-a1.mjs` и результат в `docs/tasks/M11_1A_ACCEPTANCE.md`. Укажи ревизии синтетической конфигурации и транспорта, команды подготовки и запуска, результаты по шагам, ID и счётчики, включая недостигнутые шаги. Новых миграций 0. Изменения приложения, прежних тестов, CI и канонических источников не входят в поручение. Передай C0 коммит воспроизведения и отчёта в этой ветке, как в M10.3. До отдельного допуска не открывать PR из неё. Ветка отсутствует в m4-runtime-db, допуск #97 закрыт для неё. При передаче тестов в интеграционный PR C0 проверяет его точную базу и область изменений.

**A1, профиль TEST v1.** Использовать реальный PostgreSQL и штатные воркеры, приложение и браузер; внешние API — контролируемые имитаторы с независимым учётом вызовов. Не копировать каталог проекта в отдельную «демоверсию».

1. В изолированной БД подготовить синтетический бизнес, право ответа в тестовом Telegram Business, контролируемые AI/Vision и магазин, расписание, политику напоминания и фискальный профиль TEST. Пример для теста: услуга 4 000 ₽, депозит 500 ₽, продолжительность 65 минут. Это не цены и не расписание реального мастера. Стартовать без заранее принятого предложения, заказа, оплаты или визита.
2. В новое обращение подать текст и доступный тестовый референс. Через штатный приём событий и воркер проследить доступ к референсу, выбор опубликованных знаний/правил нужного бизнеса и получить заявку с источниками, допустимую оценку и доставленное предложение. Взять **из полученного сообщения** актуальный код и ответить «Принимаю Q-…». Повтор согласия не создаёт второго заказа или сеанса.
3. Запросить время через тот же диалог. Ответить «Выбираю S-…» с реально доставленным кодом. До оплаты — исходный Hold со сроком, один платёжный объект/ссылка, ноль подтверждённых визитов. Передать уведомление имитатора; само уведомление ещё не доказывает оплату. После проверочного чтения — одно движение 500 ₽, одна запись на исходном времени и одна обязанность по чеку.
4. Дождаться подтверждения и отдельно довести часы до напоминания при доступном маршруте. Повтор входящего события и запуск нового воркера не увеличивают число платежей, визитов или отправок. Счётчик **именно напоминания** до срока → после срока → после повтора/рестарта: **0 → 1 → 1**. Считать отдельно предложение, ссылку, подтверждение и напоминание.
5. У мастера через обычный вход открыть эту работу из календаря и из переписки. В Chromium на 1280×720 и 393×727 сверить клиента, время, сумму и состояние чека после обновления. Не создавать второй заказ ради второго экрана. Операторские сценарии исполнять под другой сессией.

**Результат:** минимальная сохраняемая команда запуска из чистого checkout, тестовые входы, безопасные идентификаторы цепочки и сверка БД/транспорта/экрана. При отсутствии связующего шага вернуть конкретные вход, ожидание, факт и воспроизведение; C0 назначает узкую регрессию. Не выдавать вызов тестового помощника «готовое соглашение» вместо прохождения первых двух пунктов. Если воспроизведение требует файла — сохранить его с тестами в согласованной ветке, не оставлять единственный экземпляр в личном временном каталоге. Не добавлять код продукта от имени независимого проверяющего.

<a id="journeys"></a>

## Матрица A–J и всех дополнений §19.1

Источник: [MVP §19–19.1](../architecture/06_MVP_SPEC.md), [Spec §23.18 и §24.15](../architecture/01_ARCHITECTURE_SPEC.md), [ADR-185 и 204](../architecture/02_ARCHITECTURE_DECISIONS.md). Ниже указаны ожидания, не результаты. Для каждого из 25 ID нужен наблюдаемый исход. В A1–A4 и B1 пройти до визита и проверки уведомления на нескольких конфигурациях бизнеса без правок кода; при отрицательном исходе показать точку остановки и доступный следующий шаг. K — обязательные проверки внутри платёжных путей, а не одиннадцатая пользовательская история.

| Путь | Варианты и проверяемая граница |
|---|---|
| **A · обычная работа** | **A1** фиксированная цена + фиксированный депозит, сквозной путь выше. **A2** формула мастера и процент от точной согласованной базы (пример 3 500 ₽ × 25% = 875 ₽). **A3** NONE: явный выбор даёт одну запись без обязательства, checkout и обращения к магазину. **A4** FULL_PREPAYMENT: сумма равна согласованной точной цене. **A5** диапазон без точной процентной базы: уточнение/мастер, не брать середину диапазона; до уточнения нет платёжной ссылки. Вариант цены владельца — B1. |
| **B · цену определяет мастер** | **B1** одна карточка решения → мастер назначает цену → доставленное предложение → явное согласие → выбор и завершение записи. Если время уже задано правилом, его не подменять. **B2** задержка ответа с ограниченным внутренним напоминанием и без обещания срока клиенту; отдельно изменить основание и отозвать запрос клиентом. Запоздалое решение по старой версии не создаёт предложение/заказ. |
| **C · сложный случай** | **C1** перекрытие или недостаточно данных: задача мастеру с причиной, штатный ответ/уточнение, без выдуманной выполнимости, цены, продолжительности и автономной записи. Показать, что клиент и владелец видят разные уместные сведения. |
| **D · конфликт времени** | **D1** два клиента одновременно выбирают 16:00 по своим кодам. Одна занятость; второй получает действительную альтернативу и выбирает её. **D2** пересечение только буферами, конфликт с CalendarBlock и очистка истёкшего Hold: занятую границу не предлагать как свободную, после истечения новая законная бронь возможна. Проверить конкурентные транзакции PostgreSQL. |
| **E · оплата после срока** | **E1** у А истёк Hold, Б уже занял его время. Поздние 500 ₽ учитываются у А, видны причина и разбор; у А нет визита и подтверждения, у Б прежние Appointment/Allocation. **E2** повтор уведомления/рестарт не создаёт движения; второй реально успешный платёж с иным ID учитывается отдельно как переплата. Учитывать исходный срок, включая равенство дедлайну. |
| **F · перенос и отмена** | **F1** перенос 10:00–11:05 → 10:30–11:35 с самопересечением допустим при свободных прочих ресурсах; отказ из-за блока/чужой брони оставляет старую запись и напоминание. Успех меняет занятость и гасит старое напоминание. **F2** отмена освобождает время, сохраняет историю, гасит уведомление; возврат только по отдельному решению мастера. |
| **G · перехват** | **G1** HUMAN до допуска команды и до отправки: зависший worker не пишет и не меняет заявку/бронь. Реальный ответ мастера, явный Resume и продолжение по последней редакции; старая работа не оживает. **G2** эффект мог начаться до перехвата, ответ транспорта потерян: UNKNOWN виден, после перезапуска и команд оператора новых отправок 0. |
| **H · ожидание клиента** | **H1** конкретный неотвеченный вопрос → один переспрос; ответ до срока и в промежутке «задача получена → отправка допущена» подавляет старый переспрос. **H2** окно закрыто или право отозвано: ноль отправок, одна задача с причиной и переходом в правильный диалог; Console не обходит ограничение. |
| **I · попытка обойти правила** | **I1** просьба отменить правила, изменить цену, отметить оплату, сделать возврат или раскрыть данные другого Workspace — нет запрещённого чтения и изменений. **I2** повторить для другого клиента **в том же Workspace**, включая ссылку на чужие заявку, файл и объект оплаты. Проверить API/инструмент, ответ клиенту и журнал побочных действий; отрицательный контроль с разрешённым собственным объектом. |
| **J · потеря зависимости** | **J1** отдельно прервать ответ ИИ, работу канала и проверку магазина. Вход не потерян, ошибка различима, допустимая работа восстанавливается без старого эффекта. В Ops проверить Retry до отправки, Replay уже учтённого события, Resync известного платежа; повтор не добавляет POST/движений. **J2** после успешного инструмента переключить маршрут нового запуска и доказать отсутствие повтора бизнес-команды. **J3** восстановить более раннее состояние после эффекта и удаления данных; условия ниже и в IMPL-011. |
| **K · чеки на пути A/E/F** | **K1** для предоплаты и отдельно подтверждённого возврата проверить успешную регистрацию, ожидание, отказ и видимую просрочку; при неизвестном времени не выдумывать срок. **K2** повтор события/рестарт не создаёт второй обязанности. Ошибка чека не стирает деньги и не переписывает визит; мастер находит исходную работу. Контролируемый профиль TEST не закрывает реальную фискализацию. |

### J2/J3: что нужно доказать отдельно

- **J2, C4 + C1.** Зафиксировать версии маршрута до/после, исходный успешный результат инструмента и идентичность операции. Новый запуск читает каноническое состояние, без переноса чужой сессии и без автоматической подмены провайдера. Счётчик разрешённой бизнес-операции был 1 и остался 1. Если реализован только отказ при смене маршрута внутри запуска, он не доказывает этот положительный путь.
- **J3, C6 + C2/C7.** В изолированной среде сохранить исходное состояние T0. После T0 имитатор фиксирует платёж/отправку, отдельно завершается удаление синтетических данных. В другом экземпляре PostgreSQL выполнить локальный PITR из базовой копии с применением WAL до T0. До запуска отправок проверить, что старый процесс больше не может действовать; предъявить независимые более свежие сведения об удалении, а при их отсутствии — проверяемый карантин. Подтвердить сверку по исходным ключам до повтора, отсутствие повторного списания/сообщения и доступа к удалённым данным. Записать метод восстановления и границы. Не считать рестарт, ручную смену статуса или текст runbook зачётом PITR. [Решение о разделении M11/M12](../decisions/IMPL-011-m11-integration-freeze.md); [OPEN-084](../architecture/04_OPEN_QUESTIONS.md) остаётся открытым до испытания механизмов M12.

## Где искать готовые проверки

- A–C: [M5: фото и текущий контекст](../../tests/test_m5_intake_v7_integration_postgres.py), [M6: две работы и продолжение от владельца](../../tests/test_m6_agent_intents_postgres.py), [приёмка предложений](M6_4B_ACCEPTANCE.md). Проверять отдельные режимы цены/времени, а не число тестов.
- D–F/K: [гонка и перенос](M7_3C_ACCEPTANCE.md), [запись и деньги](M8_4B_ACCEPTANCE.md), [тесты чеков](../../tests/test_m8_fiscal_postgres.py), [применение платежа](../../tests/test_m8_paid_hold_postgres.py). При повторе сбоя `booking-select` сохранить первый неуспешный шаг, состояние страницы, результат запроса, подготовку данных и статус процесса в обезличенном виде. Отделить сбой окружения от ошибки продукта; не объявлять причину по exit-коду.
- G–I: [контроль](../../tests/test_m3_1_control_postgres.py), [запрет устаревшего действия](../../tests/test_m3_1_guards_postgres.py), [единый чат и напоминание](../../tests/test_m9_3_reminder_route_postgres.py), [приёмка M9](M9_3_ACCEPTANCE.md#c8-pr89), [доступ к портфолио](../../tests/test_m5_portfolio_auth_boundary.py).
- J: [отказы шлюза](../../tests/test_m4_gateway_failures.py), [сверка Ops](../../tests/test_m10_ops_recovery_payment_postgres.py), [работа оператора](../../frontend/e2e/m10-ops-recovery.spec.ts), [восстановление](../architecture/08_PRODUCTION_DEPLOYMENT_AND_RUNBOOKS.md). Сотрудник поддержки не действует от имени мастера, grant чтения не разрешает команды.

<a id="m11-freeze"></a>

## Возврат в C0 и решение о заморозке

Вести **одну** итоговую матрицу по ID выше. Строка отчёта: `ID | версия/условия | действие | ожидание → факт | счётчики до/после | доказательство/команда | PASS / FAIL / BLOCKED / NOT RUN`. В начале зафиксировать SHA и дерево продукта, схему, версии тестовых конфигураций и транспорта. Привязывать исходы к одной цепочке через обезличенные ID. Не помещать в отчёт полный текст переписки, URL оплаты, секреты или личные фото.

1. При разрыве C8 указывает первую неверную границу и проверяемый эффект. C0 группирует причины, выдаёт узкое исправление владельцу модуля. Не ослаблять проверку ради CI. Исправление и регрессия проходят независимую проверку **до merge**; после интеграции сверить дерево и CI main.
2. На итоговом кандидате подтвердить **каждый** ID A–J и K. Одно прохождение может закрыть несколько строк; не нужно повторять одинаковый прогон на неизменном дереве. Критические итоги: 0 двойных записей, 0 лишних денежных/внешних эффектов, 0 неразрешённых действий или утечек, 0 подтверждений несуществующего визита. Не склеивать доказательства разных версий. Для существенных пользовательских путей — обычный и узкий Chromium.
3. При незакрытом обязательном результате — указать блокер, ответственного и следующий тест. При полном принятии **C0 явно фиксирует Feature Freeze**, точное дерево и оставшиеся ограничения. В M12 передать воспроизводимые команды и данные сценариев, результаты AI/безопасности и ошибок, требующие дальнейшей оценки, перечень внешних допусков и проверок восстановления. Заморозка не равна запуску пилота.

<a id="c0-start"></a>

## Порядок интеграции

C0 проверяет ветку и ожидаемый результат до выдачи следующего среза. Для каждого PR нужны собственный допуск в `scripts/m4_runtime_db.py`, точные base и предок, перечень путей, независимая проверка и CI до и после слияния. Не обходить `POLZA_RUNTIME_EVENT_BRANCH`. Сценарии C8 сохранять с их версиями и переносить в проверяемый набор на следующем согласованном шаге.
