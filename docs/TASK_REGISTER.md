# AI Service Manager — единый task register

Ответственный: C0. Канон: v0.28; стек: `docs/decisions/IMPL-001-stack.md`. Это единственный реестр исполнения. LOCKED/OPEN/DEFERRED/REVISED относятся к архитектуре; состояния задач: TODO → IN_PROGRESS → REVIEW → INTEGRATED → VERIFIED, BLOCKED требует причины.

<a id="m11-current"></a>

## CURRENT — M11.3C · H1 · REVIEW · C8 · 02.01.2027

- **Единственное активное поручение — [C8 · M11.3C · H1 после R1](tasks/M11_HANDOFF.md#m11-3c-h1-r1).** Ветка `c8/m11-3c-h1-followup-acceptance` от [head #107 `5e3eb98d2800b98aca8605d03bad8589e3fec70d`](https://github.com/Elefesys/ai-service-manager/commit/5e3eb98d2800b98aca8605d03bad8589e3fec70d), дерево продукта `bea475057b825f178fdcc4470eaf1882d2c03ba3`. PostgreSQL 18.6, схема `0065`, synthetic TEST. До слияния доказать один переспрос при молчании и отсутствие запоздалой отправки и ложного инцидента при ответе до срока или после захвата задания. [PR #107](https://github.com/Elefesys/ai-service-manager/pull/107) остаётся в Draft.
- **[Решение C0 по R1 · допуск к независимой проверке](tasks/M11_HANDOFF.md#m11-3c-r1-reviewed).** На кандидате C0 подтвердил [исправление](decisions/IMPL-011-m11-integration-freeze.md#m11-replied-followup) и переход с заполненной `0064`. Проверки C0 2/2. Клиенту доставлены четыре варианта, `REPLIED / SUCCEEDED`, переспросов и инцидентов 0. [CI PR 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/53250325021), Foundation PostgreSQL 1 717/1 717, m4-runtime-db 160/160. Решение по H1 остаётся за C0 после отчёта C8.
- **[H1 · исходный FAIL на 0064](tasks/M11_HANDOFF.md#m11-3c-failed).** C0 дважды подтвердил на `0064` [ответ до срока](../tests/m11_3c_replied_before_due.py). Клиент получил четыре варианта времени. Переспросов 0. Таймер сохранил `REPLIED`, завершился `DEAD / NOT_ALLOWED` и добавил один инцидент. Нужна независимая проверка H1 на исправленном кандидате до слияния.
- **[M11.3B · G2 · PASS на main](tasks/M11_HANDOFF.md#m11-3b-accepted).** C0 принял [отчёт C8](https://github.com/Elefesys/ai-service-manager/blob/d31b81282321b43edd9e7739950705d9cc66aa21/docs/tasks/M11_3B_G2_ACCEPTANCE.md). Один эффект у имитатора Telegram до TAKEOVER, потеря ответа после HUMAN, `UNKNOWN` в обоих кабинетах на двух ширинах. Retry отклонён, Replay вернул исходное событие. После повторов и двух запусков нового воркера дополнительных отправок и генераций 0. [CI main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/53143824647).
- **[M11.3A · G1 · INTEGRATED / VERIFIED](tasks/M11_HANDOFF.md#m11-3a-integrated).** После [#106](https://github.com/Elefesys/ai-service-manager/pull/106) main совпал с кандидатом [C8](tasks/M11_3A_G1_R4_ACCEPTANCE.md). G1 4/4, адресные проверки 15/15, [push/main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/53143824647). Оба старых действия остановлены до допуска, после явного Resume подтверждено продолжение с размером 45 мм.
- **[Решение C0 · R4 принят на кандидате](tasks/M11_HANDOFF.md#m11-3a-r4-reviewed).** После первого ENABLE между транзакциями оба порядка захвата дали `SUCCEEDED / STALE` за одну попытку. Проверки C0 15/15. [CI PR 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/52961594331/attempts/3) после двух повторов Foundation и browser. Причина нестабильности остаётся открытой. База main `0dbb5d2f08bda936bede87c2fd25dadbc39fae95`.
- **[M11.3A-R3 · решение C0 · G1 FAIL / BLOCKED](tasks/M11_HANDOFF.md#m11-3a-r3-reviewed).** [CI 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/52922335519), C0 6/6 и обновление с ожидающим заданием прошли. [Новые проверки C0](../tests/m11_3a_enable_before_finalize.py) дали 1 PASS и 2 FAIL. При смене политики воркер откатил STALE и вернул INVALID_INPUT. Планировщик восстановил задание со второй попытки, инцидентов и отправок 0. Локальный патч C0 прошёл 12/12 адресных проверок. В PR остаётся R3. До слияния нужен независимый G1 от C8.
- **[C0 принял блокер C3 на R2 · G1 FAIL / BLOCKED](tasks/M11_HANDOFF.md#m11-3a-r3-blocked).** [Проверка C0 после второго Resume](../tests/m11_3a_stale_generation_contract.py) дала `STALE` с replay через M3 и `AI_STALE` из воркера. Снимок V2 совпадает при AI/g2, HUMAN/g3 и AI/g4. C0 разрешил признак смены поколения только в ответе БД. [Первое поручение R3](tasks/M11_HANDOFF.md#m11-3a-r3) заменено в части границ изменения. G2 не начат.
- **[M11.3A-R2 · решение C0 · G1 FAIL / BLOCKED](tasks/M11_HANDOFF.md#m11-3a-r2-reviewed).** [CI #106 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/52725900743) после повтора двух заданий. C0 подтвердил исправление при ON в обоих порядках. На новом подключении OFF_UNUSED старое задание после пяти отказов `AI_STALE` завершилось `DEAD / RETRY_EXHAUSTED` и дало один ложный инцидент. Вызовов модели и отправок 0. Полная независимая проверка G1 за C8 до слияния.
- **[M11.3A-R1 · проверка C0 на 0e3f940](tasks/M11_HANDOFF.md#m11-3a-r1-reviewed).** [CI #106 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/52483230136). Проверки входа HUMAN проходят. C0 воспроизвёл `C0-M11.3A-02` на входе AI до TAKEOVER. Пять отказов `AI_STALE` завершились `DEAD / RETRY_EXHAUSTED` и одним ложным инцидентом Ops. Вызовов модели и отправок 0. Полный G1 остаётся за C8 до слияния.
- **[M11.3A · G1 · исходный FAIL на 0062](tasks/M11_HANDOFF.md#m11-3a-failed) · [отчёт C8](https://github.com/Elefesys/ai-service-manager/blob/90f876d7ed1a03827718fc956bd78d81b8ce32c3/docs/tasks/M11_3A_G1_ACCEPTANCE.md).** C0 воспроизвёл `C8-M11.3A-01`. Перехват остановил запись заявки. Новое уточнение сохранилось, но `TEST_CONSUME` вызвал постановку задания ИИ и после отказа `NOT_ALLOWED` остался в `RUNNING` с арендой. [CI main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/52067378431). Полная проверка G1 на исправленном кандидате остаётся за C8. G2 не начат.
- **[M11.2 · INTEGRATED / VERIFIED по этапам · 8/8](tasks/M11_HANDOFF.md#m11-2g-accepted) · M11.2G · K1 и K2 PASS.** C0 принял [отчёт C8](https://github.com/Elefesys/ai-service-manager/blob/99d6f0eb6e47d0e181c01e5ca080d8ed060a949e/docs/tasks/M11_2G_K_ACCEPTANCE.md). Задача по каждому чеку закрылась после отдельного подтверждения передачи. При неизвестном времени возврата сохранилась одна задача без срока. Повторы и перезапуск сохранили два движения, две обязанности и отменённый визит без повторной отправки. [CI main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/52067378431). Реальная фискализация остаётся за рамками TEST.
- **[M11.2F · F2](tasks/M11_HANDOFF.md#m11-2f-accepted) · PASS · C0 принял [отчёт C8](https://github.com/Elefesys/ai-service-manager/blob/6c86fccb3da50b75c9902f4c2128d10cb5132861/docs/tasks/M11_2F_F2_ACCEPTANCE.md).** После отмены мастер снова видит свободные 10:00. Автоматических возвратов 0. Отдельное решение OWNER дало один возврат 500 ₽. Новый запрос сверх остатка получил 409. Два движения и две связанные обязанности, напоминания 0 → 0 → 0, инцидентов Ops 0. [CI main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/52067378431). Продукт не менялся.
- **[M11.2E · F1](tasks/M11_HANDOFF.md#m11-2e-integrated) · INTEGRATED / VERIFIED · [#105](https://github.com/Elefesys/ai-service-manager/pull/105).** C0 принял [независимый отчёт C8](https://github.com/Elefesys/ai-service-manager/blob/ace4552e066e891df99bbfc240791c3ca4f35b04/docs/tasks/M11_2E_F1_R1_ACCEPTANCE.md) и закрыл `C8-M11.2E-01`. Перенос 10:00 → 10:30 сохранил 500 ₽ и одну активную запись. Прежняя цель пропущена без инцидента Ops. Напоминания 0 → 0 → 1 → 1. Дерево `f8a138f6` совпало у кандидата, проверочного слияния и main. [CI PR](https://github.com/Elefesys/ai-service-manager/actions/runs/52002607775) и [push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/52067378431) прошли по 12/12.
- **[M11.2D · E2](tasks/M11_HANDOFF.md#m11-2d-accepted) · PASS · C0 принял [отчёт C8](https://github.com/Elefesys/ai-service-manager/blob/fbc3582ae1340a3115d2951a7383aafd7bfb961d/docs/tasks/M11_2D_E2_ACCEPTANCE.md).** Повтор уведомления A сохранил 500 ₽. Второй платёж с отдельным ID дал в той же задаче 1 000 ₽ поступлений и переплату 500 ₽. Визит на 16:00 и единственное подтверждение сохранились у B. [CI main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/51886000061). Продукт не менялся.
- **[M11.2C · E1](tasks/M11_HANDOFF.md#m11-2c-accepted) · PASS · C0 принял [отчёт C8](https://github.com/Elefesys/ai-service-manager/blob/52be628ccfa0029a705da0f85fbe2885dc637b51/docs/tasks/M11_2C_E1_ACCEPTANCE.md).** После записи B запоздалые 500 ₽ A поступили на исходный заказ A. У A один разбор и 0 визитов. После повтора и рестарта у B остались один визит в 16:00 и одно подтверждение. [CI main 12/12](https://github.com/Elefesys/ai-service-manager/actions/runs/51886000061). Продукт не менялся.
- **[M11.2B · D2](tasks/M11_HANDOFF.md#m11-2b-integrated) · INTEGRATED / VERIFIED · [#104](https://github.com/Elefesys/ai-service-manager/pull/104).** Дефект `C8-M11.2B-01` закрыт. [C3 · 2/2](https://github.com/Elefesys/ai-service-manager/blob/c3d0cc9715404c924066b7b553b9a46c96cafe5e/docs/tasks/M11_2B_R1_DELIVERY.md) и [независимый D2 C8](https://github.com/Elefesys/ai-service-manager/blob/61abc13e6a2bd5b2f2f5e48e7e6cbaca8835c592/docs/tasks/M11_2B_D2_R1_ACCEPTANCE.md) приняты. У A истекло удержание, у B один визит в 16:00 и одно подтверждение. [CI PR](https://github.com/Elefesys/ai-service-manager/actions/runs/50894244549) и [push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/51886000061) прошли по 12/12 на одном дереве `cc55d002`.
- **[M11.2A · D1 · PASS](tasks/M11_HANDOFF.md#m11-2a-accepted) · C0 принял [отчёт C8](https://github.com/Elefesys/ai-service-manager/blob/a8ad6c84380a6478c223b911e5a3e74b3d70a505/docs/tasks/M11_2A_D1_ACCEPTANCE.md).** Два клиента одного мастера выбрали 16:00. Подтверждение на 16:00 получил только A, B выбрал 17:30 из доставленных замен. Повтор и рестарт сохранили два визита и семь отправок. [CI main](https://github.com/Elefesys/ai-service-manager/actions/runs/50646440263) прошёл 12/12. Продукт не менялся.
- **[M11.1B · INTEGRATED / VERIFIED](tasks/M11_HANDOFF.md#m11-1b-integrated) · C1 PASS.** [#103](https://github.com/Elefesys/ai-service-manager/pull/103) закрыл `C8-M11.1B-04` и `C8-M11.1B-05`. [C8](https://github.com/Elefesys/ai-service-manager/blob/0f9bdc00c5f190ba57fdd566cebf91a52e453f03/docs/tasks/M11_1B_C1_R5_ACCEPTANCE.md) подтвердил правильное фото и одно уточнение автору, второму клиенту сообщений 0. Повтор и рестарт сохранили ID. Продукт `2793a93` и main `09e7e2c` имеют одно дерево. [CI PR](https://github.com/Elefesys/ai-service-manager/actions/runs/50613218914) и [push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/50646440263) по 12/12 с первой попытки.
- **[M11.1B-R1–R3 · B2](tasks/M11_HANDOFF.md#m11-1b-b2-integrated) · INTEGRATED / VERIFIED · synthetic TEST.** [C8](tasks/M11_1B_R3_C8_ACCEPTANCE.md) подтвердил отзыв до и после открытия карточки, правку, законный пересчёт и B1. [#102](https://github.com/Elefesys/ai-service-manager/pull/102) и main имеют одно дерево `9b10933edc1a48033008813f11b1b1d25b408309`. [CI PR](https://github.com/Elefesys/ai-service-manager/actions/runs/50293897965) и [push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/50334522330) по 12/12. На main понадобились повторы. [Два сбоя тестов M8](tasks/M11_HANDOFF.md#m11-1b-ci-observations) воспроизведены C0. [Исправленные тесты](tasks/M11_HANDOFF.md#m11-1b-r4-prep) прошли в CI #103. [C8 сверил условия и результаты обеих проверок](https://github.com/Elefesys/ai-service-manager/blob/2f36abf15472f0ad12a664db3d9adeec21b8ddd5/docs/tasks/M11_1B_C1_R4_ACCEPTANCE.md#сверка-ci-и-двух-исправлений-m8).
- **[Покрытие M11 по этапам](tasks/M11_HANDOFF.md#journeys) · 18/25 PASS, 1 FAIL, 6 NOT RUN.** A1–A5 и B1 приняты на `9cf3f57`, B2 и контрольный B1 на `04bb27b`, C1 и D1 на коде `09e7e2c`, D2, E1 и E2 на дереве `cc55d002` из `main` `f1e18fd8`, F1, F2, K1 и K2 на дереве `f8a138f6` из `main` `0dbb5d2f`. G1 и G2 приняты на дереве `40f8c9f9` из `main` `9db8709c`. H1 на этом main дал FAIL. Кандидат #107 на независимой проверке. Для Feature Freeze нужна полная проверка единого итогового кандидата.
- **M11.1A-R3 · INTEGRATED / VERIFIED · A1 PASS.** [C8](tasks/M11_1A_R3_C8_ACCEPTANCE.md) подтвердил закрытие `C0-M11.1A-03` и всю цепочку до напоминания. [#101](https://github.com/Elefesys/ai-service-manager/pull/101) вошёл в main с тем же деревом `7675fb4cc748ab67da47f3e4a8aa43306bb204fc`. [CI PR](https://github.com/Elefesys/ai-service-manager/actions/runs/49066153173) и [push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/49086375712) прошли 12/12. [Решение C0](tasks/M11_HANDOFF.md#m11-1a-r3).
- **M11.1A-R2-CI · INTEGRATED / VERIFIED.** [#100](https://github.com/Elefesys/ai-service-manager/pull/100) увеличил лимит только для Foundation до 240 минут. [CI PR](https://github.com/Elefesys/ai-service-manager/actions/runs/48950248006) и [push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/48968322345) прошли 12/12. Foundation PostgreSQL в обоих запусках — 1 631/1 631. [Итог C0](tasks/M11_HANDOFF.md#m11-1a-r2-ci).
- **M11.1A-R2 · INTEGRATED / VERIFIED.** [C8 принял #99](https://github.com/Elefesys/ai-service-manager/pull/99#issuecomment-7644373215) до согласия клиента. Одна заявка с источниками, одно доставленное предложение. После прерывания CI на #99 проверка полностью прошла на #100. Продукт и схема `0057` не изменились. [Граница проверки](tasks/M11_HANDOFF.md#m11-1a-r2).
- **M11.1A-R1 · INTEGRATED / VERIFIED.** C8 подтвердил исправление `C8-M11.1A-01` на дереве `9a95745`. Дерево `main` совпало, CI PR и `push/main` прошли 12/12. [Итог C0](tasks/M11_HANDOFF.md#m11-1a-r1) · [слияние #98](https://github.com/Elefesys/ai-service-manager/commit/5ba660ef6d5a43f30ab6cf14e2956c58f24754ed) · [CI main](https://github.com/Elefesys/ai-service-manager/actions/runs/48815495898).
- **M11.0 · INTEGRATED / VERIFIED.** [#97](https://github.com/Elefesys/ai-service-manager/pull/97) вошёл в [main `dafdd79`](https://github.com/Elefesys/ai-service-manager/commit/dafdd79f1c2891d846038f980928574ea4062be3). [CI кандидата](https://github.com/Elefesys/ai-service-manager/actions/runs/48660101124) и [push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/48690088160) прошли 12/12. [Решение C0, независимая проверка и подтверждение дерева](tasks/M11_HANDOFF.md#m11-0). [IMPL-011 принят](decisions/IMPL-011-m11-integration-freeze.md).
- Feature Freeze не объявлен. Live Telegram, реальные AI, production MFA и настоящий TEST-магазин ЮKassa ([#81](https://github.com/Elefesys/ai-service-manager/issues/81)) остаются за рамками текущего стенда.

<a id="m10-current"></a>

<a id="m10-integrated"></a>

## История — M10 INTEGRATED / VERIFIED · кабинеты мастера и оператора · 11.12.2026

**C0 закрыл M10 и M10.3 в synthetic LOCAL/TEST.** Продукт — [main после #96](https://github.com/Elefesys/ai-service-manager/commit/5c60f1a16f3316c0ca7b0bd2a99f9d9e46c71eee) `5c60f1a16f3316c0ca7b0bd2a99f9d9e46c71eee`, дерево `1ecb3df140b117b83faa9a973e2fb3d6d2055b3d`, схема `0055`. [Независимая приёмка C8](https://github.com/Elefesys/ai-service-manager/blob/a0977a59c0fa16231ca997764b3cc7a9c7d76e57/docs/tasks/M10_3_ACCEPTANCE.md) — **8/8**, обе сквозные проверки выполнены на 1280×720 и 393×727. Коммит отчёта `a0977a59c0fa16231ca997764b3cc7a9c7d76e57` содержит только добавление отчёта к поручению C0.

Мастер за один переход открыл диалог А и отдельно разобрал поздние 500 ₽ Б. В 16:00 осталась запись А. Оператор продолжил одну прерванную работу. Для `UNKNOWN` новых отправок 0. Сверка одного платежа дала 1 GET и 0 новых POST. Мастеру и оператору не понадобились SQL, SSH или ручное изменение данных.

[Фактический push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/48595462052) — **12/12** после повтора `browser`. На PostgreSQL 18.6 прошли [1 602/1 602 проверок foundation](https://github.com/Elefesys/ai-service-manager/actions/runs/48595462052/artifacts/16445732932) и [160/160 в m4-runtime-db](https://github.com/Elefesys/ai-service-manager/actions/runs/48595462052/artifacts/16429384631). [Итог C0](tasks/M10_HANDOFF.md#m10-final) · [Передача сценариев и ограничений в M11](tasks/M10_HANDOFF.md#m10-to-m11). Готовность к реальному пилоту и Feature Freeze на этом этапе не объявлены.

<a id="m10-2c-integrated"></a>

## История — M10.2C, R1 и R2 INTEGRATED / VERIFIED · U6/U7 в synthetic LOCAL/TEST

[PR #96](https://github.com/Elefesys/ai-service-manager/pull/96) вошёл в [main](https://github.com/Elefesys/ai-service-manager/commit/5c60f1a16f3316c0ca7b0bd2a99f9d9e46c71eee) коммитом `5c60f1a16f3316c0ca7b0bd2a99f9d9e46c71eee`. Родители — `2e6c2670042696477133bf353209ffe313d0d32a` и `4ef60760422a8c6cdc3c6468d732b22bcd3b9e06`. Дерево `1ecb3df140b117b83faa9a973e2fb3d6d2055b3d` совпало у финального кандидата, тестового слияния `57602b21864646b942a5a9f94e6456a0f8dc555c`, фактического слияния и артефакта БД.

Оператор открывает исходное задание даже за пределами 20 последних строк. Retry продолжил тот же Job и Outbox с одной отправкой. Для `UNKNOWN` новых вызовов 0. Replay сохранил исходные ID. Resync одного платежа на 500 ₽ дал 1 GET, 0 новых POST и одно движение. После истечения сессии во время ожидания роли первый 401 закрыл данные без фонового запроса. [C8 проверил U6/U7, R1 и R2](https://github.com/Elefesys/ai-service-manager/pull/96#pullrequestreview-6278220837) на `a81e1ab17e31498471e1c50c09463cdeeb0a45e5` на двух ширинах Chromium. [Финальный PASS C8](https://github.com/Elefesys/ai-service-manager/pull/96#pullrequestreview-6284087036) подтвердил применимость результата после единственного изменения сравнения Outbox в тесте M9. [C0 на финальном SHA](https://github.com/Elefesys/ai-service-manager/pull/96#pullrequestreview-6284021656) повторил 7/7 проверок M9, 22/22 PostgreSQL/API и 10/10 Chromium.

[CI кандидата](https://github.com/Elefesys/ai-service-manager/actions/runs/48555836450) и [отдельный push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/48595462052) завершились **12/12**. На main [foundation](https://github.com/Elefesys/ai-service-manager/actions/runs/48595462052/job/149453304583) прошёл 1 602/1 602 интеграционных проверок. [Артефакт БД](https://github.com/Elefesys/ai-service-manager/actions/runs/48595462052/artifacts/16429384631) подтвердил 160/160 на PostgreSQL 18.6, 593 функции и 128 таблиц. В [первой попытке browser](https://github.com/Elefesys/ai-service-manager/actions/runs/48595462052/artifacts/16432073164) прервался M7.3A на desktop при `booking-select` (`exit=255`, `diagnostic=UNAVAILABLE`, `timeout=false`). Причина выхода не установлена. [Повтор browser](https://github.com/Elefesys/ai-service-manager/actions/runs/48595462052/job/149453298798) на том же коммите прошёл, включая обе ширины M7.3A.

<a id="m10-2b-integrated"></a>

## История — M10.2B, R1 и R2 INTEGRATED / VERIFIED · U5 в synthetic LOCAL/TEST

PR #95 слит в `main` коммитом `2e6c2670042696477133bf353209ffe313d0d32a` с родителями `0bc919871f1102417a3542c34781beadb13f10f3` и `062a90d898519f03b6c3a9801ab4b48bc039b21b`. Дерево `120f93605f16e2d8e65b5caf43475351b5c69c1b` совпало у финального кандидата, тестового слияния `55a0133c22894046b5e494f873370a818851569a`, фактического слияния и артефакта PostgreSQL. CI кандидата и отдельный `push/main` прошли **12/12**. Артефакт `main` подтвердил **160/160** на PostgreSQL 18.6, схему `0054`, 575 функций и 125 таблиц. [PR #95](https://github.com/Elefesys/ai-service-manager/pull/95) · [CI кандидата](https://github.com/Elefesys/ai-service-manager/actions/runs/48442387583) · [Слияние](https://github.com/Elefesys/ai-service-manager/commit/2e6c2670042696477133bf353209ffe313d0d32a) · [CI main](https://github.com/Elefesys/ai-service-manager/actions/runs/48465874747) · [Артефакт БД](https://github.com/Elefesys/ai-service-manager/actions/runs/48465874747/artifacts/16364795109).

Владелец дал конкретному сотруднику доступ к редакции 2 заявки А на 15 минут. Заявка Б осталась закрытой. После отзыва, истечения или потери роли следующий запрос сотрудника вернул 403 и очистил карточку. Откат `0054` сохраняет действующие разрешения и историю чтения. C8 проверил U5 и оба исправления R1 на `7bc65f6327bef94eda22b88a29b92a4d81fc0e54` в Chromium 1280×720 и 393×727. R2 исправил фикстуру очистки и допуск её файла в CI. На финальном SHA C8 повторил 18/18 PostgreSQL/API, 4/4 Chromium и 1/1 контракт. Все пять откатов сохранили выдачу и аудит. После M1.3 в первой общей БД осталось семь тестовых Workspace. Изолированный повтор U4 на чистой asm_test прошёл. [Первый PASS C8](https://github.com/Elefesys/ai-service-manager/pull/95#pullrequestreview-6271728364) · [Финальная независимая проверка](https://github.com/Elefesys/ai-service-manager/pull/95#pullrequestreview-6272449555).

<a id="m10-2a-integrated"></a>

## История — M10.2A и R1 INTEGRATED / VERIFIED · U4 в synthetic LOCAL/TEST

PR #94 вошёл в `main` коммитом `0bc919871f1102417a3542c34781beadb13f10f3`. Его родители — `a8412716eea3e2355e3026556350e119e1c9a4ed` и принятый C8 кандидат `f938226d392a90f996c8fb4d8cc4d45c47fa0687`. Дерево `d70eec5aeb8d6093cda83b12bc71f906d51e1d2b` совпало у кандидата, тестового слияния, фактического `main` и в `source.json`. Отдельный `push/main` прошёл **12/12 с первой попытки**. В `foundation` прошли 1 576 интеграционных тестов. Артефакт `m4-runtime-db` подтвердил **160/160** на PostgreSQL 18.6 и каталог `0053` из 566 функций и 123 таблиц. [Слияние](https://github.com/Elefesys/ai-service-manager/commit/0bc919871f1102417a3542c34781beadb13f10f3) · [CI main](https://github.com/Elefesys/ai-service-manager/actions/runs/48356101421) · [Артефакт БД](https://github.com/Elefesys/ai-service-manager/actions/runs/48356101421/artifacts/16312076763).

При зелёной готовности БД оператор находил нужный Workspace по отметке `DEAD` до первого открытия карточки. После перестановки сбоя между двумя Workspace при тех же метках и порядке отметка переходила вместе с ним. После отзыва роли следующий GET вернул 403 и очистил карточку. Другой сотрудник вошёл в той же вкладке. Счётчики Outbox остались 2 → 2, членств — 1 → 1, прирост отправок и денежных движений — 0. Независимый показ в Chromium 1280×720 и 393×727 прошёл на `4654b951eeb6c404f7f264b34d4ac87864e1f41f`. После него изменились только ожидания двух тестов схемы. C8 сверил изменения и подтвердил PASS на финальном SHA. [Браузер и API](https://github.com/Elefesys/ai-service-manager/pull/94#pullrequestreview-6259727072) · [Финальный PASS C8](https://github.com/Elefesys/ai-service-manager/pull/94#pullrequestreview-6265162018).

<a id="m10-1c-integrated"></a>

## История — M10.1C, R1 и R2 INTEGRATED / VERIFIED · U3 в synthetic LOCAL/TEST

#93 вошёл в `main` коммитом `a8412716eea3e2355e3026556350e119e1c9a4ed`. Его родители — `153b064f47174537ecc1b324575d2a988847ef9a` и принятый C8 head `1c0f8389d8742e1e87d6612d30f3641e750c711e`. Дерево `cf70e8ab8c5d3f801201d70b91517eec989c5737` совпало у C8, слияния и артефакта БД. Отдельный `push/main` прошёл **12/12 с первой попытки**. На PostgreSQL 18.6 прошли **160/160**, каталог `0052` совпал с ожидаемым (560 функций, 122 таблицы). В Chromium прошёл и прежний сбойный сценарий M6.3C на обеих ширинах. [Слияние](https://github.com/Elefesys/ai-service-manager/commit/a8412716eea3e2355e3026556350e119e1c9a4ed) · [Решение C0](https://github.com/Elefesys/ai-service-manager/pull/93#pullrequestreview-6255827735) · [CI main](https://github.com/Elefesys/ai-service-manager/actions/runs/48252338095) · [Артефакт БД](https://github.com/Elefesys/ai-service-manager/actions/runs/48252338095/artifacts/16259848858).

До публикации у бизнеса А действовали 45 минут, после неё — 60. У Б остались 90 минут и прежняя редакция. В OWNER API и Chromium валидные сведения Vision и Embedding без цены дали два подтверждённых вызова с неизвестной стоимостью. При отклонённых сведениях без цены видны две попытки, подтверждённых вызовов — 0. Повторный просмотр оставил счётчик транспорта 7 → 7. [Независимая проверка U3](https://github.com/Elefesys/ai-service-manager/pull/93#pullrequestreview-6253178660) · [Независимый PASS R2](https://github.com/Elefesys/ai-service-manager/pull/93#pullrequestreview-6253867743).

<a id="m10-1b-integrated"></a>

## История — M10.1B, R1 и R2 INTEGRATED / VERIFIED · U2 в synthetic LOCAL/TEST

PR #92 вошёл в `main` коммитом `153b064f47174537ecc1b324575d2a988847ef9a`. Его родители — `ff5f8a68aaa97314409c75140bb92402717ba36b` и принятый C8 head `607fd747e7c2065a2a8f4afcdca874be42809d49`. Дерево `1d6b29cf3a86b38717cd5a368b2a65050f4991ba` совпало с деревом этого кандидата. Фактический `push/main` прошёл 12/12 с первой попытки. В `m4-runtime-db` прошли 160/160 сценариев на PostgreSQL 18.6, каталог схемы `0051` прошёл проверку (558 функций, 122 таблицы). [Слияние](https://github.com/Elefesys/ai-service-manager/commit/153b064f47174537ecc1b324575d2a988847ef9a) · [Решение C0](https://github.com/Elefesys/ai-service-manager/pull/92#pullrequestreview-6237741127) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/48031531995) · [Артефакт БД](https://github.com/Elefesys/ai-service-manager/actions/runs/48031531995/artifacts/16154587806).

Мастер различает две одноимённые работы. У А открывается его визит на 16:00, у Б — исходное удержание с поздней предоплатой 500 ₽ и отдельная задача по чеку. Когда в открытом диалоге появилась вторая заявка, каждое из двух обновлений на обеих ширинах Chromium прочитало список один раз. До явного выбора было 0 запросов деталей. После выбора открылась только вторая заявка, её ID сохранился после перезагрузки. Прирост отправок, вызовов магазина, денежных движений, чеков и визитов при просмотре — 0. [Проверка U2 и R1](https://github.com/Elefesys/ai-service-manager/pull/92#pullrequestreview-6234708955) · [Независимая перепроверка R2](https://github.com/Elefesys/ai-service-manager/pull/92#pullrequestreview-6237530590).

<a id="m10-1a-integrated"></a>

## История — M10.1A и R1 INTEGRATED / VERIFIED · U1 в synthetic LOCAL/TEST

PR #91 вошёл в `main` коммитом `ff5f8a68aaa97314409c75140bb92402717ba36b`. Родители — `a12c4392dc1a4daf65f5d0000a02b51e48894ecf` и принятый C8 head `1728dc2a9479c0a5ad2d55f6dde188b79a47e157`. Дерево `6a74c4061f9ca7c5065863c03f1ecc5cf51ff3dd` совпадает с кандидатом. Фактический `push/main` прошёл 12/12 с первой попытки. В `m4-runtime-db` прошли 160/160 сценариев на PostgreSQL 18.6 и проверка каталога `0051` (558 функций, 122 таблицы). [Слияние](https://github.com/Elefesys/ai-service-manager/commit/ff5f8a68aaa97314409c75140bb92402717ba36b) · [Ревью C8](https://github.com/Elefesys/ai-service-manager/pull/91#pullrequestreview-6224251705) · [Решение C0](https://github.com/Elefesys/ai-service-manager/pull/91#pullrequestreview-6224288033) · [CI](https://github.com/Elefesys/ai-service-manager/actions/runs/47856259666) · [Артефакт БД](https://github.com/Elefesys/ai-service-manager/actions/runs/47856259666/artifacts/16077791832)

Мастер открывает исходный диалог или работу одним нажатием. На данных C8 у визита в 20:00 GMT+7 строка напоминания исчезла при чтении ровно в 19:34 GMT+7, а работа другого клиента сохранила поздние 500 ₽ и причину `HOLD_EXPIRED`. На обеих ширинах Chromium проверены смена бизнеса, отзыв OWNER, задержанные ответы и нулевой прирост внешних эффектов. [Проверка C8](https://github.com/Elefesys/ai-service-manager/pull/91#pullrequestreview-6224251705). Live Telegram и настоящий магазин ЮKassa остаются `NOT RUN`. [Предпилотная проверка #81](https://github.com/Elefesys/ai-service-manager/issues/81).

## История — M10.0 · принят план кабинетов

C0 принял M10.0 и IMPL-010 для synthetic LOCAL/TEST. Фактический [merge #90](https://github.com/Elefesys/ai-service-manager/commit/a12c4392dc1a4daf65f5d0000a02b51e48894ecf) имеет родителей `b903cab26459ef41d76f0ced7f12e08e49b275ef` и `82d13ab5762b2fd6b0e501677bcdc44f5b75066a` в этом порядке. Дерево `643e6a79e5f34c91e05291e709e9acf879770175` совпадает с кандидатом [независимого PASS C8 и решения C0](https://github.com/Elefesys/ai-service-manager/pull/90#pullrequestreview-6218270939). [Фактический push/main — 12/12, попытка 1](https://github.com/Elefesys/ai-service-manager/actions/runs/47786339420) · [m4-runtime-db — 160/160](https://github.com/Elefesys/ai-service-manager/actions/runs/47786339420/job/146517385104) · [артефакт каталога 0050](https://github.com/Elefesys/ai-service-manager/actions/runs/47786339420/artifacts/16045528750), 556 функций и 122 таблицы, PASS.

<a id="m9-final"></a>

## История — M9 INTEGRATED / VERIFIED · напоминания и ожидание ответа · 07.12.2026

#89 интегрирован на `b903cab26459ef41d76f0ced7f12e08e49b275ef`, схема `0050`. Дерево `057502dc051c98154ed088b9c36a9f997a4796d5` совпало с проверенным C8 head `55def7f48fa7dee1848d0c3ca92d596a4cd353bd`. Независимая M9.3 — **PASS 8/8**. На фактическом `push/main` прошли **12/12** с первой попытки, `m4-runtime-db` — **160/160** на PostgreSQL 18.6. [Слияние](https://github.com/Elefesys/ai-service-manager/commit/b903cab26459ef41d76f0ced7f12e08e49b275ef) · [Отчёт C8](https://github.com/Elefesys/ai-service-manager/blob/662dbdfbad89fa85ddf4b11c4129b595745104d9/docs/tasks/M9_3_ACCEPTANCE.md#c8-pr89) · [CI](https://github.com/Elefesys/ai-service-manager/actions/runs/47739311121) · [Артефакт БД](https://github.com/Elefesys/ai-service-manager/actions/runs/47739311121/artifacts/16025696539)

При `NONE` и 500 ₽ клиент получил одно напоминание о выбранном визите на 16:15, счётчик **0 → 1 → 1**. При недоступном маршруте мастер увидел причину и открыл нужный диалог. `UNKNOWN` сохранил один внешний вызов. Для M10 переданы календарь, история и задачи Action Center. Live Telegram и настоящий тестовый магазин ЮKassa — `NOT RUN`. [Итог C0 и передача в M10](tasks/M9_HANDOFF.md#m9-final) · [Задача перед пилотом #81](https://github.com/Elefesys/ai-service-manager/issues/81)

## История — M9.3-R1 · выбор кода и напоминание в одном чате · 2026-12-06

C1 исправляет `C8-M9.3-01` и `C8-M9.3-02` в одном PR. База продукта `d2171b351c9365220ddd5489ea8ba36de315fbba`, дерево `0600ffec9fc97fd078393068b1f1cb1dcb03c60f`, ветка `c1/m9-3-r1-scheduling-reminder-route`. C3 ведёт доставку через имитатор Telegram Business, C2 — миграцию `0050_scheduling_reminder_routes.py` поверх `0049`, C5 — проверку Action Center. [Поручение и критерии](tasks/M9_HANDOFF.md#m9-3-r1) · [Допустимые пути](tasks/M9_HANDOFF.md#m9-3-r1-paths) · [Решение C0](decisions/IMPL-009-m9-pilot-reminders.md#m9-3-r1-decision).

## История — M9.3 BLOCKED · независимая приёмка на `d2171b35` · 2026-12-06

C0 принял отчёт C8 `e2405dbd66e9d3701cdc1a1c1e95581b3126c995`. N2, N3, N4, N5, N7 — **PASS**. N1, N6, N8 — **FAIL**. При `NONE` и при предоплате 500 ₽ клиент выбрал код и получил одно подтверждение. Отдельных напоминаний в том же тестовом чате было **0 → 0 → 0**. Для действующего визита сохранился `ROUTE_UNAVAILABLE`, но владелец получил 0 задач. C0 повторил оба пути на PostgreSQL 18.6 и просмотрел кабинет для `NONE` после обновления на 1280×720 и 393×727. В отдельном Telegram-прогоне `PREPARE` для `conversation_v9` вернул `P2001 / NOT_ALLOWED` до команды календаря. Штатный CI проверенного `main` — 12/12. Для закрытия M9 требуется независимый результат N1–N8 и CI нового интегрированного SHA. [Отчёт с воспроизведением](https://github.com/Elefesys/ai-service-manager/blob/e2405dbd66e9d3701cdc1a1c1e95581b3126c995/docs/tasks/M9_3_ACCEPTANCE.md) · [CI базы](https://github.com/Elefesys/ai-service-manager/actions/runs/47561305719/attempts/2) · [Артефакт PostgreSQL](https://github.com/Elefesys/ai-service-manager/actions/runs/47561305719/artifacts/15950736263).

## История — M9.2C INTEGRATED · предупреждение о предоплате до конца удержания · 2026-12-06

#87 вошёл в `main` на `d2171b351c9365220ddd5489ea8ba36de315fbba`. Родители — `7db435c5aa4b05c75e1fee53cb45b697b2638ee7` и принятый head `d9caa2c2e81a97d237320632acfc7ae3d4641e11`. Дерево `0600ffec9fc97fd078393068b1f1cb1dcb03c60f` совпало с кандидатом. Клиент с двумя сеансами в одном чате получил предупреждение по ссылке своего сеанса. При замене ссылки по тому же Hold отправок до доставки, после неё и после рестарта было **0 → 1 → 1**. После ручных 200 ₽ или своевременных 500 ₽ предупреждений было **0**. [Ревью C0](https://github.com/Elefesys/ai-service-manager/pull/87#pullrequestreview-6205516993) · [Решение по ссылке](decisions/IMPL-009-m9-pilot-reminders.md#m9-2c-decision).

На фактическом `push/main` CI завершился **12/12** во второй попытке. В первой упало одно задание `connect5-migration (docker29, intent)` при установке Engine/Compose. Команда `sudo systemctl restart docker` завершилась с `Job for docker.service failed.` и кодом 1 до теста миграции. Во второй попытке повторно исполнялось только это задание. `m4-runtime-db` прошёл с первой попытки, **160/160**, включая успешные фазы `schema-0049`, `catalog-0049` и `readiness`. Во всех девяти `source.json` указан проверенный коммит слияния. [Первый отказ](https://github.com/Elefesys/ai-service-manager/actions/runs/47561305719/job/145802974733) · [Итог CI](https://github.com/Elefesys/ai-service-manager/actions/runs/47561305719/attempts/2) · [Артефакт PostgreSQL](https://github.com/Elefesys/ai-service-manager/actions/runs/47561305719/artifacts/15950736263).

Отдельный прогон M8/M9 в #87 дал **239/240**. Зависимость теста ручных чеков от таймера тестового диалога воспроизведена на прежней `0048` и на `0049`. На кандидате целей предупреждения в этом случае было 0. [Задача #88](https://github.com/Elefesys/ai-service-manager/issues/88).

## История — M9.2B INTEGRATED · ожидание решения мастера · 2026-12-05

[#86](https://github.com/Elefesys/ai-service-manager/pull/86) вошёл в `main` на `7db435c5aa4b05c75e1fee53cb45b697b2638ee7`. Родители — `b8be105d4ff112430d9792be36fed5216d74b9ee` и принятый head `ddaf3d48cda870a1263c7149e1ad8819a565b2ba`. Дерево `f1768ccbc9f420bc4d3aa4f94a3fdb60ced8dcee` совпало с кандидатом. Отдельный `push/main` прошёл 12/12 с первой попытки. В `m4-runtime-db` прошли 160/160 проверок и фазы `schema-0048`, `catalog-0048`, `readiness`. Во всех девяти `source.json` указан этот merge-коммит. [Ревью C0](https://github.com/Elefesys/ai-service-manager/pull/86#pullrequestreview-6202551797) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/47512161090) · [Артефакт PostgreSQL](https://github.com/Elefesys/ai-service-manager/actions/runs/47512161090/artifacts/15929511686).

Мастер открывает напоминание по цветку и после перезагрузки видит своё решение на 3 950,01 ₽ и 75 минут. Птица сохраняет отдельное ожидание. При обновлении с `0047` решение, уточнение и отказ сохранили одну отметку после повтора и рестарта. Когда M3 истёк раньше, сохранились обе отметки и исходный срок M6. Клиентских отправок от таймера — 0. [Сценарии M9.2B](tasks/M9_HANDOFF.md#m9-2b).

## История — M9.2A INTEGRATED · переспрос клиенту и задача мастеру · 2026-12-05

[#85](https://github.com/Elefesys/ai-service-manager/pull/85) вошёл в `main` на `b8be105d4ff112430d9792be36fed5216d74b9ee`. Родители — `0fa6c5db8cd231f7a6334df193c18715ac9f2bed` и принятый head `06ffc223df75b4db037bd514a006108aacbe06e9`, дерево `0355ff7cd1013493979c55e860a86094572f2c2b` совпало с проверенным кандидатом. Отдельный `push/main` прошёл 12/12 с первой попытки. В `m4-runtime-db` фазы `schema-0047`, `catalog-0047`, `readiness` завершились с кодом 0. В `foundation` прошли 1 473 интеграционные проверки. [Ревью C0](https://github.com/Elefesys/ai-service-manager/pull/85#pullrequestreview-6193260490) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/47383884954) · [Артефакт PostgreSQL](https://github.com/Elefesys/ai-service-manager/actions/runs/47383884954/artifacts/15868990676).

После молчания клиент получил один переспрос. Входящий ответ до разрешения отправки дал ноль переспросов. При потере ответа транспорта остались `UNKNOWN` и один вызов. Для визита и вопроса мастер открывает нужное основание после перезагрузки. В кабинете различаются истёкшее окно, отозванное право ответа и окончательный отказ Telegram. [Сценарии M9.2A](tasks/M9_HANDOFF.md#m9-2a).

## История — M9.1B INTEGRATED · напоминание после переноса и отмены · 2026-12-04

[#84](https://github.com/Elefesys/ai-service-manager/pull/84) вошёл в `main` на `0fa6c5db8cd231f7a6334df193c18715ac9f2bed` с родителями `7163d8f82b27a1aea3012a89970c5de5b163c3ab` и `b99b6ab1ff9419e460b6ef3f0119aec71219c023`. Дерево `524641fdcb5f35d89877fafff79030671e060e64` совпало с принятым кандидатом. Отдельный `push/main` прошёл 12/12. В `m4-runtime-db` прошли 160/160, каталог `0046` сверён по 522 функциям и 116 таблицам. [Ревью C0](https://github.com/Elefesys/ai-service-manager/pull/84#pullrequestreview-6185470206) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/47294248000) · [Артефакт PostgreSQL](https://github.com/Elefesys/ai-service-manager/actions/runs/47294248000/artifacts/15821473172).

Отказ в переносе, принятый перенос до отправки и отмена дали соответственно 1/0, 0/1 и 0/0 напоминаний на 10:00/12:00. После устаревшей проверки прав повтор на том же ID пережил простой до `expires_at`. При закрытом окне появилась одна задача, при потере ответа сохранился `UNKNOWN` без повторной отправки. [Сценарии M9.1B](tasks/M9_HANDOFF.md#m9-1b).

## История — M9.1A INTEGRATED · одно напоминание о подтверждённом визите · 2026-12-04

В [#83](https://github.com/Elefesys/ai-service-manager/pull/83) принят head `2e3075524a6bd9968809a4cce00932f5f80e67e4`. Фактический merge-коммит `7163d8f82b27a1aea3012a89970c5de5b163c3ab` имеет родителями `cdaf96c5403bbe59309d632a4c3f5c8226e28995` и принятый head. Дерево `27dc55c99617dee2515b968dee200aa7c86f7720` совпадает с проверенным кандидатом. Отдельный `push/main` прошёл 12/12 с первой попытки, включая схему, каталог и готовность на `0045`. В `foundation` прошли 1 424 интеграционных теста, в том числе все 11 сценариев M9.1A. [Ревью C0](https://github.com/Elefesys/ai-service-manager/pull/83#pullrequestreview-6174770479) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/47160893072) · [Артефакт PostgreSQL](https://github.com/Elefesys/ai-service-manager/actions/runs/47160893072/artifacts/15752844950).

В тестовом чате при `NONE` клиент получил подтверждение и в 15:30 МСК одно отдельное напоминание о визите на 16:00. Дубль и рестарт сохранили одну отправку. При отмене, HUMAN, чужом получателе и при закрытии окна ровно в 24 часа отправок напоминания 0. Для актуального визита с закрытым окном мастеру доступна одна задача. При потере ответа транспорта сохранился `UNKNOWN` с одной попыткой. Первый показ начинался с канонической записи, текст подтверждения задавала фикстура. Полный путь от реплики клиента и N1–N8 проверяет C8 в M9.3. [Приёмка M9.1A](https://github.com/Elefesys/ai-service-manager/pull/83#pullrequestreview-6174770479).

## История — M9.0 INTEGRATED / VERIFIED · план пилота · 2026-12-03

PR #82 слит обычным merge-коммитом `cdaf96c5403bbe59309d632a4c3f5c8226e28995`. Его родители — прежний `main` `611494a7617bc347469afa89e471ccdbb7800d77` и принятый head `cc25bad2682f4986818f8f748647d9365b695bab`. Дерево `8007178e6d3f007eb52631ecaf4b208ce11d75c8` совпало с деревом кандидата. Собственный `push/main` прошёл 12/12 с первой попытки. В `m4-runtime-db` прошли схема и каталог `0044`, готовность приложения и семь запусков `runtime-command`. [Решение C0](https://github.com/Elefesys/ai-service-manager/pull/82#pullrequestreview-6165116705) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/47055563821) · [PostgreSQL](https://github.com/Elefesys/ai-service-manager/actions/runs/47055563821/artifacts/15695309510).

[IMPL-009](decisions/IMPL-009-m9-pilot-reminders.md) принят для synthetic LOCAL/TEST. Проверка реального тестового магазина ЮKassa остаётся **DEFERRED / NOT RUN** до подготовки первого бизнеса с онлайн-предоплатой. [Открытая #81](https://github.com/Elefesys/ai-service-manager/issues/81).

## История — M8.4B VERIFIED в synthetic LOCAL/TEST · 2026-12-03

По [отчёту C8, принятому C0](tasks/M8_4B_ACCEPTANCE.md), на `611494a7617bc347469afa89e471ccdbb7800d77` прошли 3/3 пути. Своевременные 500 ₽ дали один визит, поздние 500 ₽ у A сохранили бронь B, при `NONE` создан один визит без обращения в магазин. Зафиксированы повтор, перезапуск воркера и обе ширины Chromium. [Передача состояний в M9](tasks/M8_4B_ACCEPTANCE.md#передача-m9).

**Перед пилотом — настоящий TEST-магазин ЮKassa.** 03.12.2026 владелец перенёс внешний прогон с завершения M8.4B на подготовку первого бизнеса к пилоту с онлайн-предоплатой. Решение — `DEFERRED`, фактическое исполнение — `NOT RUN`. C0 возвращается к задаче до включения реальных платежей. Признак `SANDBOX VERIFIED` требует результатов оплаты, webhook, проверочного GET и возврата в тестовом магазине. Допуск `FISCALIZATION_READY` для реального бизнеса закрыт. [Задача перед пилотом #81](https://github.com/Elefesys/ai-service-manager/issues/81).

## История — M8.4A INTEGRATED / VERIFIED · synthetic LOCAL/TEST · 2026-12-03

Владелец слил #80 в `main` на `611494a7617bc347469afa89e471ccdbb7800d77`. Дерево `cd894eb75226a8270681d3d46f9a0694986bb9cf` совпало с принятым C8 кандидатом `346a49315ce3ecfede4242c3c5f94a3d6ddfaa30`. В отдельном `push/main` прошли 12/12 заданий в попытке 2. В первой попытке загрузка образа MinIO из GHCR прервалась с `EOF`. Артефакты этой попытки на том же SHA подтверждают каталог схемы `0044`, 160/160 проверок БД и 4/4 P8 в Chromium. [Ревью C8](https://github.com/Elefesys/ai-service-manager/pull/80#pullrequestreview-6156022293) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/46935146140/attempts/2) · [БД](https://github.com/Elefesys/ai-service-manager/actions/runs/46935146140/artifacts/15636664628) · [Chromium](https://github.com/Elefesys/ai-service-manager/actions/runs/46935146140/artifacts/15640511810).

## История — M8.3 INTEGRATED / VERIFIED · synthetic LOCAL/TEST · 2026-12-02

PR #79 слит в `main` на `b0bb919b46ad13a410b1184e93f90b9cdc4abe7e`. Дерево `b8a4915685e4d254f747e00b75e07243f5f5835b` совпало с принятым C8 кандидатом `976c6995bfe4d56c26461c6e9fba885b821a384d`. После поздней сверки возврата 300 ₽ из предоплаты 500 ₽ мастер видит одну задачу «нужно проверить время возврата» без назначенного срока, 200 ₽ доступно к возврату, исходный визит сохранён. Отдельный `push/main` прошёл 12/12 в попытке 3. Артефакт БД попытки 1 подтверждает 160/160 на том же merge SHA и схеме `0043`. Настоящий тестовый магазин ЮKassa — `NOT RUN`, допуск `FISCALIZATION_READY` закрыт. [Ревью C8](https://github.com/Elefesys/ai-service-manager/pull/79#pullrequestreview-6143801084) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/46795959859/attempts/3) · [Артефакт БД](https://github.com/Elefesys/ai-service-manager/actions/runs/46795959859/artifacts/15564676603).

## История — M8.2C INTEGRATED / VERIFIED · synthetic LOCAL/TEST · 2026-12-01

В #77 C8 принял ручной учёт и возврат на `2545a1124db84fc0be506cedf1abbf05299d8785`. После слияния на `99dd12f7b636f2b83eac0dbc673776c4d61f8187` в двух сценариях R2 отложенная тестовая реплика меняла счётчик сообщений. #78 исправил подготовку диалога. На фактическом merge-коммите `dda0f88e125a4cfd4b803161b3ff04bb0e6338dc` дерево совпало с проверенным `c47049ef7c7a3b0777eb48746189a4e2034e1382`. Отдельный `push/main` прошёл 12/12 с первой попытки, включая 1 394 интеграционных теста в `foundation` и `m4-runtime-db` на `0042`. Настоящий тестовый магазин ЮKassa — `NOT RUN`. [Ревью C8 по P6](https://github.com/Elefesys/ai-service-manager/pull/77#pullrequestreview-6123617060) · [Исправление #78](https://github.com/Elefesys/ai-service-manager/pull/78) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/46589216178) · [Артефакт PostgreSQL](https://github.com/Elefesys/ai-service-manager/actions/runs/46589216178/artifacts/15459546306).

## История — M8.2B INTEGRATED / VERIFIED · synthetic LOCAL/TEST · 2026-11-30

PR #76 слит в `main` на `8626e6ac8f0b37faff04f1fb8ef8a34ae0b65389`. Родители — `4f2fc6d83fffa64d940413c193eec997ca8f6447` и принятый `9e3a6b06a8b3f32b9ed61be1b8e7e3a13e0f971c`. Дерево `146adafa2139d44d4c3c10f955635757a1359feb` совпало с деревом кандидата. Отдельный `push/main` прошёл 12/12 с первой попытки. `m4-runtime-db` — 160/160 на `0041`, проверены 488 функций и 107 таблиц. По своевременной предоплате создана одна запись на исходной Allocation. После двух поздних поступлений по 500 ₽ та же задача мастера показала 1 000 ₽ и переплату 500 ₽. У A нет записи, у B сохранился визит на 16:00. Замечание `C0-M8.2B-01` закрыто. Настоящий тестовый магазин ЮKassa — `NOT RUN`. [Ревью C8](https://github.com/Elefesys/ai-service-manager/pull/76#pullrequestreview-6107144126) · [Решение C0](https://github.com/Elefesys/ai-service-manager/blob/421215219e85df8b74be48aefda9c11bcfb8bbd7/docs/tasks/M8_HANDOFF.md#m8-2b-merge) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/46358093272) · [Артефакт PostgreSQL](https://github.com/Elefesys/ai-service-manager/actions/runs/46358093272/artifacts/15349352695).

## История — M8.2A INTEGRATED / VERIFIED · synthetic LOCAL/TEST · 2026-11-29

PR #75 слит на `4f2fc6d83fffa64d940413c193eec997ca8f6447`. Родители — `9f0529737d5f6924f00c1697af2d0683b26ba586` и принятый `69a7fa3db3f515d0ee46a8589e9a58dcb0389758`. Дерево `d4dbd7b607da35476044c1831c586e73feb36423` совпало с кандидатом. Отдельный `push/main` прошёл 12/12 с первой попытки, `m4-runtime-db` — 160/160 на `0040`. C8 закрыл `C8-M8.2A-01`. После 25 часов простоя и двух ответов 503 при старте два воркера выполнили один GET по ID. Мастер увидел одно поступление на 500 ₽ по истёкшему Hold. Настоящий тестовый магазин ЮKassa — `NOT RUN`. [Ревью C8](https://github.com/Elefesys/ai-service-manager/pull/75#pullrequestreview-6103194189) · [Решение C0](https://github.com/Elefesys/ai-service-manager/blob/9bfd84b2c3829139e3d98a5d961ed4f4b71cc832/docs/tasks/M8_HANDOFF.md#m8-2a-merge) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/46270985425) · [Артефакт PostgreSQL](https://github.com/Elefesys/ai-service-manager/actions/runs/46270985425/artifacts/15314467497).

## История — M8.1B INTEGRATED / VERIFIED · synthetic LOCAL/TEST · 2026-11-29

PR #74 слит на `9f0529737d5f6924f00c1697af2d0683b26ba586`. Родители — `e35e99a4df570d47b2af7b99ddf96e2f75eb849f` и принятый `044b92475fc9d685ec3950c44fa7911443ef3508`. Дерево `b12838d55099a91fb6a096e96b42c98d67ba0c7e` совпало с кандидатом. Отдельный `push/main` прошёл 12/12 с первой попытки. В `foundation` прошли все 6 сценариев R2. В `m4-runtime-db` проверены каталог и готовность `0039`. C8 закрыл `C8-M8.1B-01`. В двух чатах доставлено по одной ссылке на 500 ₽ со своим сроком удержания. Настоящий тестовый магазин ЮKassa — `NOT RUN`. [Ревью C8](https://github.com/Elefesys/ai-service-manager/pull/74#pullrequestreview-6100749834) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/46208233416) · [Артефакт PostgreSQL](https://github.com/Elefesys/ai-service-manager/actions/runs/46208233416/artifacts/15289026487).

## История — M8.1A INTEGRATED / VERIFIED · synthetic LOCAL/TEST · 2026-11-28

PR #73 слит на `e35e99a4df570d47b2af7b99ddf96e2f75eb849f`, родители `5ea3a1dabf108652c8e9f5891ca1719a8617a115` и принятый `cf01c3f6fa1e1d8559e060c94353953e0dcbb807`. Дерево `a89a66d0c56596837b4f04989f2fb451dea235ce` совпало с проверенным кандидатом. Отдельный `push/main` прошёл 12/12 с первой попытки, в `foundation` прошёл 21 из 21 сценария P1. `m4-runtime-db` проверил каталог `0038` и готовность приложения. На удержании мастер видит согласованные 500 ₽ от цены 4 000 ₽, основание и «оплата ещё не получена». Повтор сохраняет ID, при `NONE` денежных строк ноль. C8 закрыл `C8-M8.1A-01`. [Ревью C8](https://github.com/Elefesys/ai-service-manager/pull/73#pullrequestreview-6096066071) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/46113927951) · [P1](https://github.com/Elefesys/ai-service-manager/actions/runs/46113927951/job/140886866033) · [Схема и источник](https://github.com/Elefesys/ai-service-manager/actions/runs/46113927951/artifacts/15250343877).

## История — M8.0 INTEGRATED / VERIFIED · приёмка плана

Владелец слил [PR #72](https://github.com/Elefesys/ai-service-manager/pull/72) в `main` `5ea3a1dabf108652c8e9f5891ca1719a8617a115`. Родители — прежний `main` `c698025b866746455b5873575431f12315a28ec2` и принятый `c72ccd5aaef194cef8a278e2baebb61c3fcbc474`. Дерево `da4e77b39c741e75802203aa2b777807b201e791` совпало с кандидатом. Отдельный `push/main` прошёл 12/12 с первой попытки. Для схемы `0037` прошли каталог и готовность, а регрессионный набор runtime выполнил 160/160 проверок. Приняты [решения IMPL-008](decisions/IMPL-008-m8-pilot-payments.md). [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/45960485133) · [Артефакт PostgreSQL](https://github.com/Elefesys/ai-service-manager/actions/runs/45960485133/artifacts/15181127743).

## История — M7 INTEGRATED / VERIFIED · synthetic LOCAL/TEST · 2026-11-27

C0 закрыл M7 на `main` `c698025b866746455b5873575431f12315a28ec2` после слияния PR #71. Дерево совпало с принятым кандидатом `318880b571d55a72895d60f2fc4ee91065f71e02`. Отдельный `push/main` прошёл 12/12 с первой попытки. Схема `0037`, каталог и готовность прошли, runtime 160/160. [Финальная запись C0](tasks/M7_HANDOFF.md#m7-final) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/45928316460).

Приняты GJ-D, GJ-F и S1–S8. Мастер управляет рабочим временем одного ресурса своего бизнеса. При споре за пересекающееся время один клиент сохраняет удержание, второй может выбрать новое окно из ответа. Конфликт переноса сохраняет прежний визит. В M8 переданы цепочки согласия и сеанса, занятость, сроки и исходы для `NONE` и обязательной предоплаты. [Матрица](https://github.com/Elefesys/ai-service-manager/blob/c698025b866746455b5873575431f12315a28ec2/docs/tasks/M7_3C_ACCEPTANCE.md#L42) · [Передача M8](tasks/M7_HANDOFF.md#m7-to-m8).

## История — M7.3B INTEGRATED / VERIFIED · synthetic LOCAL/TEST · 2026-11-27

PR #70 слит в `main` `60b1162e15f5d31cfa09d4a2976417aa833e82b4` с родителями `fa12eb8e10b92607ceba9d9b71d86f0f74a7ced7` и `894ab0b8c83655f0c1e5e381a20c97e38db34c38`. Дерево `3cd104b3da8199b7a9c845244cbfb163a5e08f2d` совпало с проверенным кандидатом. Отдельный `push/main` прошёл 12/12 после повтора `foundation`, который в первой попытке исчерпал 90 минут. Приняты S8, R1 и R2, каталог и готовность `0037`, 160/160 регрессионных проверок runtime. [Заключение C8](https://github.com/Elefesys/ai-service-manager/pull/70#pullrequestreview-6076027154) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/45842370126/attempts/2).

## История — M7.3A INTEGRATED / VERIFIED · synthetic LOCAL/TEST · 2026-11-26

[PR #69](https://github.com/Elefesys/ai-service-manager/pull/69) слит в `main` `fa12eb8e10b92607ceba9d9b71d86f0f74a7ced7` с родителями `bfb831c3132b2af79d2970f2ffe16b7beedc0857` и `a27bceeaebd6d65d031aebafc7d7f384054cb83a`. Дерево `48047c951acde749da5f80e342c6e003f6770e42` совпало с принятым C8 кандидатом. [CI фактического main](https://github.com/Elefesys/ai-service-manager/actions/runs/45736967007) прошёл 12/12, попытка 1. Chromium 104/104, foundation 1 266 интеграционных тестов, каталог и readiness на `0036`, регрессионные группы runtime 160/160. Мастер закрывает пустую дату, различает две одноимённые работы и видит фактическое время после конфликта, переноса и истечения. [Заключение C8](https://github.com/Elefesys/ai-service-manager/pull/69#pullrequestreview-6067356891) · [Итог C0 перед слиянием](https://github.com/Elefesys/ai-service-manager/blob/5e43a19e9cfc43e0a32613df162311453dd83179/docs/tasks/M7_HANDOFF.md#m73a-merge).

## История — M7.2B INTEGRATED / VERIFIED · synthetic LOCAL/TEST · 2026-11-25

PR #68 слит в `main` `bfb831c3132b2af79d2970f2ffe16b7beedc0857`. Первый родитель — прежний `main`, второй — принятый C8 head `1044251c7173eb228d35a8f3677c769dc2ae05dc`. Дерево слияния совпало с деревом кандидата. Отдельный `push/main` прошёл 12/12 с первой попытки. На `0035` прошли 160/160 runtime-проверок PostgreSQL, 9 сценариев S6 и тест R1 в foundation, 100 сценариев Chromium. `C0-M7.2B-01` закрыт. [Заключение C8](https://github.com/Elefesys/ai-service-manager/pull/68#pullrequestreview-6056918888) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/45607514786) · [PR #68](https://github.com/Elefesys/ai-service-manager/pull/68).

## История — M7.2A INTEGRATED / VERIFIED · synthetic LOCAL/TEST · 2026-11-25

Владелец слил PR #67 в `main` `eb8d43e038fc5935a19771193c35ce275d517fac`. Родители совпали с прежним `main` `daf0e97920ff73cde9c3b5f137c26761cf246fe1` и кандидатом C8 `78b1d7049096f399e46aadf54b556da2cf484da6`. Дерево `e74210828ac3d9d6f83b79dfb2d49ba30930c4ac` совпало с принятым кандидатом. Отдельный CI этого слияния прошёл 12/12 с первой попытки. На схеме `0034` приняты 160/160 проверок PostgreSQL, каталог и готовность. В `foundation` прошли 10/10 сценариев M7.2A, в Chromium — 99 сценариев. [PR #67](https://github.com/Elefesys/ai-service-manager/pull/67) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/45546642847) · [PostgreSQL](https://github.com/Elefesys/ai-service-manager/actions/runs/45546642847/artifacts/14992331751).

Вторая вкладка получила исходную запись на 10:15, другая работа могла занять 11:45. При обязательной предоплате роза и ласточка получили два отдельных удержания. Закрыты `C0-M7.2A-01` и `C0-M7.2A-02`. [Заключение C8](https://github.com/Elefesys/ai-service-manager/pull/67#pullrequestreview-6051797740) · [Приёмка C0 до слияния](https://github.com/Elefesys/ai-service-manager/blob/be6c9740c5f83c192ebaeb59af97f36f82d8e51a/docs/tasks/M7_HANDOFF.md#L9).

## История — M7.1B INTEGRATED / VERIFIED · synthetic LOCAL/TEST · 2026-11-25

Владелец слил PR #66. Фактический `main` — `daf0e97920ff73cde9c3b5f137c26761cf246fe1`, родители — прежний `main` `0574c8c033d6508341fb34cbdc2c572c7de91633` и кандидат C8 `51a7e2488e1edd79ba9830de06dfa4157f8f4c01`. Дерево `8f1c2a7a2e69075a7170d15dcceb973be271fc23` совпало с принятым кандидатом. Отдельный `push/main` прошёл 12/12 с первой попытки. На PostgreSQL 18.6 схема `0033` прошла 160/160 проверок, каталог и готовность. В `foundation` прошли девять сценариев S3–S4 и R1. [PR #66](https://github.com/Elefesys/ai-service-manager/pull/66) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/45449621080) · [PostgreSQL](https://github.com/Elefesys/ai-service-manager/actions/runs/45449621080/artifacts/14949215432) · [Журнал foundation](https://github.com/Elefesys/ai-service-manager/actions/runs/45449621080/artifacts/14955371040).

При пересечении даже одних буферов окно досталось одному клиенту. Другой выбрал 12:15 по ID из ответа. На границе срока место освободилось без scheduler, поздний повтор сохранил новое удержание. При повторе пустой выдачи вернулся исходный результат. C0-M7.1B-01 и C0-M7.1B-02 закрыты. [C8 PASS](https://github.com/Elefesys/ai-service-manager/pull/66#pullrequestreview-6044008174) · [Приёмка C0 до слияния](https://github.com/Elefesys/ai-service-manager/blob/3165d5fd6b61087c9d98bd4f0eb4ed0427e55c2d/docs/tasks/M7_HANDOFF.md#L9).

## История — M7.1A INTEGRATED / VERIFIED · synthetic LOCAL/TEST · 2026-11-24

Владелец слил PR #65. Фактический `main` — `0574c8c033d6508341fb34cbdc2c572c7de91633`, родители — прежний `main` `ac30da7897cbf088cd8c9fb9262a52d67a278582` и принятый C8 кандидат `a8a4f31029c7d53ebc06bf99a61532b5e96985d8`. Дерево `831defe72edb756f05554d5a415b98c1b92cb3a5` совпало с кандидатом. Отдельный `push/main` прошёл 12/12 с первой попытки. На схеме `0032` PostgreSQL прошёл 160/160 проверок, каталог и готовность, Chromium — 98/98. [PR #65](https://github.com/Elefesys/ai-service-manager/pull/65) · [CI слияния](https://github.com/Elefesys/ai-service-manager/actions/runs/45371049883) · [PostgreSQL](https://github.com/Elefesys/ai-service-manager/actions/runs/45371049883/artifacts/14910705595) · [Chromium](https://github.com/Elefesys/ai-service-manager/actions/runs/45371049883/artifacts/14909629017).

По S1–S2 две работы одного клиента открыли свои сеансы. После сохранения выходного и повторного открытия карточки число окон сократилось с трёх до нуля, на соседней рабочей дате осталось три. Попытка перезаписать выходной из устаревшей формы вернула 409, после повторного чтения мастер увидел сохранённое исключение. Предпросмотр создал ноль отправок, удержаний и записей. [C8 PASS](https://github.com/Elefesys/ai-service-manager/pull/65#pullrequestreview-6037121737) · [Приёмка C0 после R1 и R2](https://github.com/Elefesys/ai-service-manager/commit/f7908a62fbbac2e6c597d6a4879f85ac66d21a12).

## История — M7.0 INTEGRATED / VERIFIED · 2026-11-24

[PR #64](https://github.com/Elefesys/ai-service-manager/pull/64) слит обычным merge-коммитом `ac30da7897cbf088cd8c9fb9262a52d67a278582`. Оба родителя совпали с принятой базой и кандидатом `33f4df0e01c4a300e3c0c49bffe26bd545e09182`, дерево `a6d1536ed6974e994a59b4fd790eb4dd85de481e` совпало с деревом кандидата. Штатный `push/main` прошёл 12/12 с первой попытки. Артефакт PostgreSQL подтверждает событие push, этот SHA, схему `0031` и 160/160 проверок. [CI main](https://github.com/Elefesys/ai-service-manager/actions/runs/45304834026) · [Артефакт PostgreSQL](https://github.com/Elefesys/ai-service-manager/actions/runs/45304834026/artifacts/14881470620) · [Принятый IMPL-007](decisions/IMPL-007-m7-pilot-scheduling.md).

## История — M6 INTEGRATED / VERIFIED · synthetic LOCAL/TEST · 2026-11-24

C0 принял M6.4B и M6 целиком на фактическом `main` `6fdd7d8347e8f8970c2a406dfb7a0e24bc588cf7` после слияния PR #63. Дерево `169c8928c206f01e2892a6e02172dbeb8aad8147` совпало с принятым C8 кандидатом `b1b9647cfa47f69fe1e9dccf90b7cd57dcf2f872`. Q1–Q8 приняты, `C8-M6.4B-01` закрыто. [PR #63](https://github.com/Elefesys/ai-service-manager/pull/63) · [Заключение C8](https://github.com/Elefesys/ai-service-manager/pull/63#pullrequestreview-6026123124).

Штатный CI — 12/12. PostgreSQL 18.6 прошёл 160/160 на схеме `0031`. В первой попытке браузерное задание достигло лимита времени после 92 тестов. Повторили только это задание, Chromium прошёл 98/98. В двух согласованных заказах зафиксированы принятые версии предложений и по одному сеансу `PLANNED` без даты. Сложная работа передана мастеру. [CI на main](https://github.com/Elefesys/ai-service-manager/actions/runs/45227433232/attempts/2) · [Итог и данные для M7](tasks/M6_HANDOFF.md#передача-в-m7).

## История — поручение на приёмку M6.4B · 2026-11-23

Ведущий C8, приёмка C0. Ветка `c8/m6-4b-acceptance` от проверенного `main` `5d4b773c977eadcf9ccaa002c3c41aa213b097fa`, схема `0031`. В synthetic LOCAL/TEST проверить GJ-A с автоматическим предложением, GJ-B с решением мастера и явным согласием и GJ-C с передачей сложной работы. Сопоставить Q1–Q8 с доказательствами на одном кандидате и подготовить данные согласованного заказа для M7. [Поручение C0](https://github.com/Elefesys/ai-service-manager/blob/16f44e57816bd53386f0e578042e559790d3c87d/docs/tasks/M6_HANDOFF.md#L3) · [Принятая выборка Q1–Q8](https://github.com/Elefesys/ai-service-manager/blob/5d4b773c977eadcf9ccaa002c3c41aa213b097fa/docs/tasks/M6_HANDOFF.md#L269).

## История — M6.4A INTEGRATED / VERIFIED · 2026-11-23

PR #62 слит в `main` на `5d4b773c977eadcf9ccaa002c3c41aa213b097fa`, родители `202816a5b0a9dc30e9161a94184813eb9f1c06fd` и `5b4983a1b4c67703195c56c61c07de0096d673d1`, дерево `3690ac13e799237affdf973399fe075f71eb494e` совпало с принятым кандидатом. C8 дал PASS в synthetic LOCAL/TEST. Отдельный CI `push/main` на этом SHA прошёл 12/12. В первой попытке `foundation` получил `cancelled`, во второй повторилось только это задание. [PR #62](https://github.com/Elefesys/ai-service-manager/pull/62) · [Заключение C8](https://github.com/Elefesys/ai-service-manager/pull/62#pullrequestreview-6017107339) · [CI фактического main](https://github.com/Elefesys/ai-service-manager/actions/runs/45120922120/attempts/2).

## История — M6.3C INTEGRATED / VERIFIED · 2026-11-22

PR #61 слит в `main` на `202816a5b0a9dc30e9161a94184813eb9f1c06fd`, родители `3fa9af54225c7f0806aa0eb199441a0aa225b2d5` и `63108151c1d8d8c8e5b20082b20691e9c40de497`. Дерево `8de3c811f872cbd921260b684e655e998505d972` совпало с принятым кандидатом. Штатный `push/main` CI прошёл 12/12 с первой попытки. Q6/Q7 приняты в synthetic LOCAL/TEST, C8 закрыл `C8-M6.3C-01`. [PR #61](https://github.com/Elefesys/ai-service-manager/pull/61) · [Заключение C8](https://github.com/Elefesys/ai-service-manager/pull/61#pullrequestreview-6012039242) · [CI фактического main](https://github.com/Elefesys/ai-service-manager/actions/runs/45019345047).

## История — M6.3B INTEGRATED / VERIFIED · 2026-11-22

Владелец слил PR #60. Фактический `main` `3fa9af54225c7f0806aa0eb199441a0aa225b2d5`, родители `248dd3a8ecfc2fb372b12f22f60585235b9e244e` и `63288f68061822be2f901a88578c32368be57744`, дерево `c5b76ef1cd2636f53680f5e4e029892bf3b1a985` совпало с принятым кандидатом. Штатный `push/main` CI прошёл 12/12 с первой попытки. Q4/Q5 приняты в synthetic LOCAL/TEST. C8 подтвердил обновление открытой карточки после истечения аренды и ноль повторных отправок после рестарта. [PR #60](https://github.com/Elefesys/ai-service-manager/pull/60) · [итоговое заключение C8](https://github.com/Elefesys/ai-service-manager/pull/60#pullrequestreview-6009290595) · [CI фактического main](https://github.com/Elefesys/ai-service-manager/actions/runs/44969996162).

## История — M6.3A INTEGRATED / VERIFIED · 2026-11-21

Владелец слил PR #59 на `248dd3a8ecfc2fb372b12f22f60585235b9e244e`. Родители — `f8d05b5befe33a5f4081a3f749f458336180678d` и `0ca9688ab211793b4d631bdfc9c4550ef284188e`, дерево `3785de58180475a8efaa29386928fc697ebb1e55` совпало с принятым C8 кандидатом. Схема `0028`. Оба замечания R1 закрыты. Штатный `push/main` CI прошёл 12/12 с первой попытки. [PR #59](https://github.com/Elefesys/ai-service-manager/pull/59) · [заключение C8](https://github.com/Elefesys/ai-service-manager/pull/59#pullrequestreview-6004274198) · [CI фактического main](https://github.com/Elefesys/ai-service-manager/actions/runs/44887581143).

## История — M6.2 INTEGRATED / VERIFIED · 2026-11-21

Владелец слил PR #58 на `f8d05b5befe33a5f4081a3f749f458336180678d`. Родители — `82044525485266dfba645c0ed50b681373a8643f` и `0682659023e3689a358ddd83aa876756c93a9f13`, дерево `6a7628e381c8639f93a37e72fcb63db8b392df36` совпало с принятым C8 кандидатом. Схема `0027`. C8 принял цену выбранной работы и закрыл `C0-M6.2-01/02`. `push/main` — 12/12 SUCCESS во второй попытке, в первой `browser` был отменён. [PR #58](https://github.com/Elefesys/ai-service-manager/pull/58) · [заключение C8](https://github.com/Elefesys/ai-service-manager/pull/58#pullrequestreview-5995284550) · [CI фактического main](https://github.com/Elefesys/ai-service-manager/actions/runs/44766815215/attempts/2).

## История — M6.1B INTEGRATED / VERIFIED · 2026-11-20

Владелец слил PR #57 на `82044525485266dfba645c0ed50b681373a8643f`. Родители — `54350ddb3a8fc00076f7e065acb19c733e4f29a8` и `c0ce417b35eae7ac4bfe6481897ec8ba77337ab3`, дерево `c1f4f5f793eef2ba0a3b93b60735be38f3689412` совпало с принятым кандидатом. Схема `0026`. C8 закрыл `C8-M6.1B-01`. Текущая оценка и последняя предшествующая утверждённая длительность остаются привязаны к выбранной заявке, в том числе при пересчёте в той же ревизии. `push/main` — 12/12 SUCCESS с первой попытки. [PR #57](https://github.com/Elefesys/ai-service-manager/pull/57) · [заключение C8](https://github.com/Elefesys/ai-service-manager/pull/57#pullrequestreview-5989621482) · [CI фактического main](https://github.com/Elefesys/ai-service-manager/actions/runs/44703705495).

## История — M6.1A INTEGRATED / VERIFIED · 2026-11-20

Q1 принят на фактическом `main` `54350ddb3a8fc00076f7e065acb19c733e4f29a8`, дерево `3b993281f8864022ddba461beb94285ee145dda1`, схема 0025. Число заявок, ревизии и источники двух работ проверены на PostgreSQL и в Chromium. `push/main` — 12/12 SUCCESS. Одиннадцать jobs прошли с первой попытки, `connect5-migration (normal, state)` прошёл во второй. [PR #56](https://github.com/Elefesys/ai-service-manager/pull/56) · [C8 PASS](https://github.com/Elefesys/ai-service-manager/pull/56#pullrequestreview-5977981196) · [первая попытка](https://github.com/Elefesys/ai-service-manager/actions/runs/44555989757/job/135672050094) · [прошедший повтор](https://github.com/Elefesys/ai-service-manager/actions/runs/44555989757/job/135724630606) · [CI фактического main](https://github.com/Elefesys/ai-service-manager/actions/runs/44555989757).

## История — M6.0 INTEGRATED / VERIFIED · 2026-11-19

M6.0 INTEGRATED / VERIFIED. Владелец слил [PR #55](https://github.com/Elefesys/ai-service-manager/pull/55) в `main` на `67129e43a5947f6eadea88b268b603fec5f22949`. Его родители — прежний `main` `aee17b90ca2283688904da0d07992d9504f4dc33` и принятый кандидат `af8cd8424cb9f20ec0e73d738b061f393ba81060`. Дерево `2c235f6551524450a27bb7cd01959228ec06ac3c` совпало с деревом кандидата. [Push/main CI](https://github.com/Elefesys/ai-service-manager/actions/runs/44460213131) — 12/12 SUCCESS, attempt 1. Принято [решение IMPL-006](decisions/IMPL-006-m6-pilot-agreement.md) для synthetic LOCAL/TEST.

## История — M5 INTEGRATED / VERIFIED · передача к M6 · 2026-11-19

**M5 завершён в synthetic LOCAL/TEST.** Владелец слил PR #54, C0 принял фактический `main` `aee17b90ca2283688904da0d07992d9504f4dc33`, tree `cf2710c69fdd3823ed0a8b12b89d139b509ea13f`. Родители слияния — `c0641147fb9bf703afb69ecd6a7ce6bb6e7c5cba` и проверенный head `7e5cbc1f5caeaafa507de0c4cfd7dee7c4ee6455`. Последняя принятая миграция — 0024. Все 12 jobs `push/main` прошли с первой попытки. [PR #54](https://github.com/Elefesys/ai-service-manager/pull/54) · [CI 44436805054](https://github.com/Elefesys/ai-service-manager/actions/runs/44436805054).

C8 подтвердил K01–K12. Все пять замечаний закрыты. На фактическом слиянии подтверждены приёмка исходников, восемь целевых PostgreSQL-сценариев и установленная схема. IMPL-005 ACCEPTED / LOCKED. M5.2A сохраняет ранее принятую область ASSISTED_SYNTHETIC. Границы receiver ACK/fence, полного live HUMAN/Resume, платных вызовов и реальных данных сохранены. [Заключение C8](https://github.com/Elefesys/ai-service-manager/blob/06d77019ca3d4a59e3a3b25787a98bab0a37f22d/docs/tasks/M5_HANDOFF.md#L27) · [итог и ограничения](tasks/M5_HANDOFF.md).

Поручения M5 закрыты. Для отдельного планирования M6 переданы контракты конфигурации, знаний, портфолио, intake и Action Center. Первый предлагаемый результат — один черновой ServiceRequest из актуального intake с источниками и идемпотентным повтором. [Передача к M6](tasks/M5_HANDOFF.md#7-передача-m6).

## История — итог M4 и пауза до нового поручения M5 / 2026-11-12

C0 подтверждает слияние PR #44 владельцем.
Accepted main: `c9d42878ebfaf6def59d24cf7f95b1f74646eb83`;
tree `19c7a2fe16ab40c88b71980b44d16e6582d2aa92` совпадает с reviewed candidate
`869427002af32c07f35a6fde8cbe6754256ad3cf`.
Merge parents: main29dc1608 + candidate86942700.
[Штатный post-merge CI43157266312](https://github.com/Elefesys/ai-service-manager/actions/runs/43157266312),
push/main, attempt1: **12/12 jobs SUCCESS**, все completed, failed steps отсутствуют.
Исходный [C0 review](https://github.com/Elefesys/ai-service-manager/pull/44#pullrequestreview-5869272638)
и проверка source/CI предыдущего candidate сохраняются.

C3-M4-PRECOMMIT-RIGHTS-R1 — **INTEGRATED / VERIFIED в LOCAL/TEST**.
Проверенные pre-commit rights, additive0017 и public receiver/diagnostics входят
в main. Merge не является обновлением ВМ или новым live/paid тестом.

**По прямому указанию владельца M5 пока не начинать:** владелец готовит отдельный
промпт в другом чате. Новых выдач C1/C4/C5 нет; все исполнители HOLD.
Технические зависимости для начала разработки M5.1 выполнены; обязательной
дополнительной code-задачи перед ней нет. Это готовность к следующему этапу,
а не выдача задания или изменение его scope.

Общий M4 VERIFIED не объявлен. C6 receiver ACK/fence остаётся OPEN_OPERATIONAL;
до reuse исторического receiver нужен отдельный разбор, UNKNOWN/holds сохраняются.
Полная живая цепочка AI → HUMAN → owner context → Resume → актуальный reply
остаётся открытым критерием приёмки; доказательства отдельных частей не
выдаются за единый live-прогон. Это не блокирует разработку M5.1.
Автономная сеть DEFERRED по владельцу. Новая paid demo сейчас не назначается.

## История — приёмка code review / C3-M4-PRECOMMIT-RIGHTS-R1 / REVIEW — C0 PASS / 2026-11-12

**C0 принимает code review; PR #44 готов к слиянию.** Блокирующих замечаний нет.
[PR #44](https://github.com/Elefesys/ai-service-manager/pull/44):
head `869427002af32c07f35a6fde8cbe6754256ad3cf`,
tree `19c7a2fe16ab40c88b71980b44d16e6582d2aa92`.
[CI43148600762](https://github.com/Elefesys/ai-service-manager/actions/runs/43148600762)
attempt1:12/12 SUCCESS; tested merge `dcaf4ca8b983327f8e0e050889f9886994e31e9d`
имеет тот же tree и parents main29dc1608 + candidate86942700.

C0 проверил source diff, claim/run-bound probe → HTTP вне transaction →
observation CAS/currentness + canonical COMMIT; TTL30, final-send admission,
deadline, replay/no-resend и cost/reservation сохранены.
Additive0017 принята в рамках задания;0001–0016 не менялись.
Совместимость provisioning/catalog/fixtures и format-only receiver test приняты;
dependencies/workflow/frontend/каноническая архитектура не менялись.

C0 повторно разобрал исходные CI artifacts:1088actualPG (860generic +105native
+123M4), все setup/call/teardown PASS; ещё7native source cases PASS.
В123M4 входят25rights и32provider cases.3597unit +161subtests,
frontend398, Ruff/mypy/OpenAPI PASS по CI.6durable lifecycles/12assertions PASS.
Проверены SHA256/CRC четырёх artifacts (M4/foundation/native/durable);
их source archives соответствуют355Git blobs текущего candidate.
Отдельный локальный source replay подтвердил194functions/49tables/708columns,
две новые runtime EXECUTE capability и только две замены current dispatcher.
Нового полного CI, actualPG запуска C0 или live/paid теста не было.

Статус задачи остаётся REVIEW до фактического merge; INTEGRATED/VERIFIED
будут записаны после проверки merge и штатного push/main CI.
Следующий шаг: merge PR44 обычным merge commit без изменения tested head;
затем C0 проверяет main и выдаёт C1 M5.1 (Service/Rule/Workflow/Draft/Validation/Release).
C3 больше не требуется готовить новый отчёт или повторять CI.
C6 ACK/fence остаётся OPEN_OPERATIONAL, старые UNKNOWN/holds сохраняются;
автономная сеть DEFERRED. Новая paid demo не нужна. Общий M4 VERIFIED
и deployment этим review не объявляются; остальные роли HOLD до выдачи.

## История — возврат C3 / C3-M4-PRECOMMIT-RIGHTS-R1 / REVIEW / 2026-11-12

Code source: `869427002af32c07f35a6fde8cbe6754256ad3cf`.
Tree: `19c7a2fe16ab40c88b71980b44d16e6582d2aa92`.
Tested PR merge: `dcaf4ca8b983327f8e0e050889f9886994e31e9d`.
[Draft PR #44](https://github.com/Elefesys/ai-service-manager/pull/44) → main;
[финальный CI43148600762, attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/43148600762): **12/12 PASS**.
12original ZIP SHA/size/CRC PASS;11source archives ×355Git blobs/modes exact.
Main29dc1608; review/интеграция остаются у C0. Runtime source branch сохранена
на tested code SHA; этот возврат меняет только3coordination docs, не новый app build.

**1088/1088actualPG, strict setup/call/teardown PASS** (860generic +105native +123M4);123M4 +105native +860generic, 3597unit +161subtests PASS; frontend398 PASS; Ruff/mypy/OpenAPI PASS.
Closed0017/profile194functions/49tables/708columns и6M4cleanup groups PASS.
ПервыйCI43145427952 FAIL по full pin/local C; исправлен по actualCI en_US,
SQL/grants/RLS/verifier body сохранены.37paths/compatibility — в PR44.
[Полный возврат и матрица](tasks/M4_HANDOFF.md).

| Критерий M4 | Статус после возврата C3 |
|---|---|
| Первый AI reply клиенту | C0 FUNCTIONAL_E2E_CONFIRMED / ASSISTED_SYNTHETIC_TEST, owner-reported, принят ранее |
| Штатный pre-commit rights path | Реализован, synthetic/actualPG evidence; REVIEW у C0 |
| Final-send/currentness/claim/tenant/cost | Сохранены, covered negative/race/replay/deadline/cancel tests |
| Receiver ACK/fence и R4 return | OPEN_OPERATIONAL; return не выполнен, receiver не reuse/reset/replay |
| Старые UNKNOWN/holds | Сохранить; code-fix их не снимает |
| Автономная сеть | DEFERRED по владельцу; development transport через ПК допустим |
| Общее M4 VERIFIED | Не объявляется; code-fix не объясняет историческийHTTP400 и не исправляет ACK |
| Следующая выдача | M5.1 C1 configuration domain после C0 review/интеграции |

C3 — REVIEW. C6 live STOP/HOLD, остальные HOLD до новых выдач C0.
Новая paid demo, запуск owner VM или автономная сеть не требуются для этого
code completion. Этот возврат не является fresh VM attestation или deployment.


## История — выдача C0 C3-M4-PRECOMMIT-RIGHTS-R1 / 2026-11-12

C3 source candidate реализован: fresh claim-bound Telegram observation перед
canonical Reply COMMIT, HTTP вне transaction; additive0017/current profile,
без изменения applied0001–0016, TTL30 или final-send admission.
Local actualPG123PASS (35runtime/22delivery/9schema/32provider/25rights),
red/green reproducer подтверждён; runner unit123PASS, Ruff/mypy/OpenAPI PASS.
Один полный CI финального Draft PR — следующий gate; результат фиксируется
в C3 receipt. Только code/test: VM/deploy/paid/Telegram API не выполнялись.
[Подробности и пределы результата](tasks/M4_HANDOFF.md#результат-реализации-c3--source-candidate).

CI первого candidate4b265b5e/run43145427952 выявил APPLICATION_FULL_CATALOG_PIN:
все194function bodies/security/roles/nonfunction PASS, declared=independent,
но локальная БД была C, а pinned CI PG18.6 — en_US.utf8. Порядок functions в
full catalog отличается. Current full pin исправлен по независимому actual CI
каталогу b01e35c20cf91788c863ddebd78de8c1c54ac19896f6f16388e2295eba5c3538;
SQL, grants, RLS и verifier body не меняются. Сначала local en_US проверка,
затем финальный fullCI исправленного child. Неизменённого rerun нет.

Дополнительная current0017 совместимость общих PG fixtures: точный native/AI
function inventory в tenancy, Telegram codec fixture, native policy profile
selector и full current snapshots при отказах historical0007/0010/0011 downgrade.
Проверены103generic actualPG cases PASS;7current-native actualPG PASS;
229targeted unit PASS после pin correction. Historical guards не ослаблены.

C0 принимает FUNCTIONAL_E2E_CONFIRMED / ASSISTED_SYNTHETIC_TEST:
AI reply дошёл до клиента через текущий PC transport. Evidence owner-reported;
private report не публикуется. Общий M4 VERIFIED не объявлен.
C6-M4-LIVE-PREP-R1: REVIEW / функциональный результат принят,
C6-M4-ACK-01: OPEN_OPERATIONAL (inbound ACK/fence; исторический return не выполнен).
Старые UNKNOWN/holds сохраняются; новый model/send для повторной демонстрации не нужен.

Единственная активная code выдача C3: обновить реальные права Telegram перед
canonical reply COMMIT, сохранив TTL30/final-send/currentness/claim/tenant guards.
Source defect: commit требует свежесть до создания SEND_AI_TEXT, а refresh сейчас
только внутри send handler. [Точный HANDOFF](tasks/M4_HANDOFF.md).
C0 резервировал additive0017_ai_reply_rights/down_revision0016; старые миграции
immutable. Prepared branch c3/m4-precommit-rights-r1; start=commit HANDOFF,
parentb5c3490841811b3c0b4270af0dfa6109273c0df4; app accepted29dc1608.
Targeted realPG/unit → один fullCI → Draft PR/main. VM/paid/live не нужны.
C6 private helper не становится production кодом и целиком в Git не переносится.

Автономный transport DEFERRED по владельцу, путь через ПК допустим для разработки.
После source fix/integration следующая продуктовая выдача M5.1 configuration
domain; ACK ограничивает reuse исторического receiver, не synthetic domain work.
C3 IN_PROGRESS; остальные HOLD, включая C6 live. Main29dc1608 неизменён.


## История — C6-M4-LIVE-PREP-R1 / IN_PROGRESS, FOLLOWUP-01 live continuation / 2026-11-08

C0 принял offline этап по private owner-reported receipt; public VM dump отсутствует.
[Решение FOLLOWUP-01](decisions/IMPL-004-m4-pilot-ai.md) явно разрешает один
child window≤600s для нового synthetic TEXT/run≤2POST/1READ/1reply.
[CURRENT HANDOFF](tasks/M4_HANDOFF.md) содержит точный порядок исполнения C6.

Existing intent, old terminal UNKNOWN и hold сохраняются. Child UUID создаётся
один раз, parent/root ledger остаётся общим; max_calls2/max_rub2*reservation
только внутри остатков прежних10/150RUB и общего4calls.
Existing one UNKNOWN допускается лишь как exact immutable operator-watch
baseline без result/outbox/send; новый/изменённый/лишний UNKNOWN→STOP.
No replay/reset/re-enable старой session. Cap assumption явно перенесена
только на этот child; фактическое provider списание не гарантируется.

C6: private runner/targeted checks → exact Polza9d7f50 overlay в worker →
штатные fresh guards/enable → один TEXT → SENT/ACK либо конкретная ошибка →
disable/fence/stop/save. Без нового промежуточного C0 approval/docs-only круга.
Прежний drain/return не меняется: при old UNKNOWN restore не объявлять,
старые writers не запускать. Поддержка исключена.
C0 source/DDL/VM/paid/send изменений0;4docs only; прежние430tests исторические.
C6 IN_PROGRESS/execute,остальные HOLD,M4/live открыт; main29dc1608 сохранён.


## История — C6-M4-LIVE-PREP-R1 / IN_PROGRESS, offline AI request check / 2026-11-07

C0 добавил bounded Polza failure log и исполняемый offline inspector первого
сохранённого запроса. Source-only change; private VM receipt/docs.patch не
публикуются. Команда, scope и write-set — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).

C6: existing config + точный READ ONLY PreparedRun export + original reserved_at
→ network-none local assembly → конкретный stage/detail или OFFLINE_WIRE_VALID.
Не собирать новый snapshot, не вызывать PREPARE, не запускать consumer/HTTP,
не переписывать UNKNOWN/hold/window. Успех локальной сборки не доказывает provider
acceptance; исходная утраченная причина не восстановлена новым logging.
Следующий live continuation сохраняет старую попытку/резерв; offline helper
сам не разрешает новое execution window.

430 controlled tests PASS/0skips,Python3.13.17,httpx0.28.1,locked deps;
ruff PASS,mypy polza.py PASS. No actualPG/VM/paid/send; fullCI/build NOT_RUN.
Public delta: polza.py + offline script/test +3docs.
Private C6: exact overlay/read-only export/one offline check; повторный review
до этой проверки не нужен. Parent2a1369c8; app29dc1608/R4/transport repair прежние.
Owner цель/допуск/cap assumption сохраняются; поддержку не ждать.
C6 IN_PROGRESS/offline,остальные HOLD,M4/live открыт.


## История — C6-M4-LIVE-PREP-R1 / IN_PROGRESS, receiver TLS repair → один AI reply / 2026-11-07

Owner требует один Telegram→ИИ→ответ клиенту; ожидание поддержки исключено.
Допуск680b0e0a/10RUB experimental сохраняется. Прежний запрет transport
изменений снят для конкретного исправления, новый owner/C0 approval не нужен.

Последний C6 owner observer:7polls/AI OFF→raw ssl.SSLError в accepted Wire.api.
C0 воспроизвёл необработанное исключение и исправил receiver: импорт ssl и
catch SSL вместе с HTTPX→существующий PROVIDER_UNAVAILABLE/backoff.
22tests PASS/0skips (18existing+4new); old source даёт8ожидаемых TLS errors
в3causal tests. Python3.12.14/httpx0.28.1,MockTransport,не actual VM/E2E.

Exact script/test/hash и bounded deployment — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).
C6: сохранить R4/app source и state → explicit transport-only repair/pins
при same intent/UUID → целевые проверки в3.13 → fresh normal receiver poll →
сразу existing configure/enable → один вопрос/один run → disable/verified return.
Разрешена необходимая узкая адаптация private common/receiver_control/operator/
compose pins; без framework,пересборки приложения или нового C0 review круга.
Unknown HostConfig fields из observer разобрать по existing snapshots;
TLS/cert verification,ACK/no-resend и business guards не отключать.

127.0.0.1:18080 — configured SSH Console/auth origin; TLS failure произошёл
в Telegram receiver,не в browser→Console. Домен менять не назначено.
C0 изменяет receiver/tests/AGENTS+3docs; C6 public receipt3docs,private repair.
Main/build29dc1608/treeb70eb034 unchanged; current instruction child680b0e0a.
Main integration/fullCI repair отдельно после этой изолированной пробы.
C0 VM/Polza/Telegram calls0. C6 IN_PROGRESS/execute, остальные HOLD,M4/live открыт.
Один run≤2POST/1READ; existing session600s/4POST/10RUB/8historyGET/4replies;
balance150/обычный тариф/ledger/UNKNOWN/volumes сохранены,cap assumption прежняя.


## История — C6-M4-LIVE-PREP-R1 / IN_PROGRESS, owner разрешил experimental TEST smoke / 2026-11-07

**C0-M4-OWNER-EXPERIMENT-20261107: владелец явно отказался от ожидания поддержки и
поручил проверить ИИ сейчас. Повторный допуск не требуется.**
C0 разрешил configure/enable текущего одного synthetic TEST session.
C0-M4-ROUTE-CAP-01 NOT_PROVEN / WAIVED_FOR_THIS_OWNER_SESSION; он больше не
blocker этой пробы. В [IMPL-004](decisions/IMPL-004-m4-pilot-ai.md) зафиксировано
узкое REVISED условие допуска; provider contract не объявлен доказанным.

Existing RuntimeRoute используется без изменения source: true — явно
admitted working hypothesis, output_cap_evidence=OWNER_ACCEPTED_EXPERIMENTAL_ASSUMPTION/
NOT_PROVEN, billing=CONDITIONAL_ESTIMATE. Private admission receipt связывает
owner decision/intent/session/review hashes; raw scope metadata не выдавать за
VERIFIED. Вне этого единственного сеанса прежние gates действуют.

C6: fresh штатные scope/Resume/transport/window → exact saved catalog≤24h
(только при expiry один price-only-compatible refresh) → local RuntimeRoute
validation → сразу R4 configure/enable → один synthetic вопрос/один run
≤2POST/1READ → один reply/known cost либо STOP → ранний disable/verified return.
Готовые evidence поля и полный порядок — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).
Не ждать очередного C0 docs review, не писать support, не повторять standalone
quality/prepare/cutover/receive, не менять код/DDL/CI и не строить новый helper framework.

Owner balance150RUB/обычный тариф сохранены. Existing session upper limits
600s/4POST/10RUB,8historyGET/4replies; operational scope один вопрос/ранний stop.
10RUB — conditional admission,не proven external billing ceiling.
Reserve0.471974416/call,×4=1.887897664; price-only refresh пересчитывается.
Ledger confirmed0.37505230,holds7.585505548,remaining142.039442152;
reported0.00743079 UNSETTLED. No reset UUID/holds/new150.

Те же TEST0016/R4/source29dc1608/treeb70eb034; обе группы volumes/receipts,
tenant/native/rights/schema/metering/no-fallback/no-resend/ACK guards сохранены.
C0 actual VM/model/Telegram NOT_RUN; C6 возвращает observed E2E/cost/cleanup.
Branch c6/m4-live-prep-r1, instruction child8bf747b1c60527478ec667a064df3abe8e32659b;
C0 изменяет4docs включая IMPL-004, C6 receipt только прежние3docs.
C6 IN_PROGRESS/execute,остальные HOLD; C0-M4-LIVE-OP-01 CLOSED,M4/live открыт.


## История — C6-M4-LIVE-PREP-R1 / BLOCKED, public evidence принято; нужен ответ Polza / 2026-11-07

**C0 принял final receipt04da14ce; C6-M4-PUBLIC-CONTRACT-R1 завершён,
NOT_PROVEN подтверждён. C0-M4-ROUTE-CAP-01 OPEN; configure/enable BLOCKED.**
Независимо: exact outer/inner ZIP CRC/size/SHA, body399936bytes,
attempt/result URL/UTC PASS;19request schemas/18refs,11nodes,
все106descriptions сверены с raw OpenAPI — PASS. C0 новых provider/Telegram/
VM/PG/runtime действий не выполнял. Это не proof нарушения лимита Polza.

Источник исчерпан; дальнейший поиск/повтор GET/metadata/paid probe не назначены.
Следующий минимальный шаг — ответ поддержки Polza про max_tokens512 как
общий visible+hidden-reasoning cap на openai/gpt-6-luna/openai/flex.
Готовый вопрос владельцу и критерии review — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).
Сообщение не отправлено; C6 не поручено писать support. После ответа решение
принимает C0. Validator true/код/лимиты/selector/SyntheticRoute не изменять.

Баланс150RUB и обычный тариф OWNER_REPORTED уже приняты. Owner99fb865a/
10мин/4POST/10RUB внутри150,2POST/1READ/run,8historyGET/4replies остаются.
Partial route review/TEXT/no fallback сохранены; conditional reserve
0.471974416/call,×4=1.887897664 не стал proven ceiling.
Ledger confirmed0.37505230,holds7.585505548,remaining142.039442152;
reported0.00743079 UNSETTLED;UUID/holds без reset.

Последний TEST0016/AI OFF/old-writer-fence snapshot не выдается за fresh check;
обе группы volumes/R4/private inputs/receipts сохранить. Completed helpers
не повторять; return только verified ACK/drain. После contract review —
fresh scope/transport/window/catalog≤24h,без фиктивного checked_at.

Branch c6/m4-live-prep-r1; instruction sole child04da14cee64bf0cb6998aa72a5ec275929637c7c.
Main/build29dc1608/treeb70eb034 неизменны,только3docs;нет нового PR/CI/
product/DDL/dependency/architecture changes. C0-M4-LIVE-OP-01 CLOSED.
C6-M4-LIVE-PREP-R1 BLOCKED; C6/остальные HOLD до решения C0, M4/live открыт.


## История — C6-M4-LIVE-PREP-R1 / REVIEW, public contract NOT_PROVEN; enable BLOCKED / 2026-11-07

**C6-M4-PUBLIC-CONTRACT-R1=NOT_PROVEN; C0-M4-ROUTE-CAP-01 OPEN.**
Разрешённый OpenAPI источник получен OWNER_PC: HTTP200/complete399936bytes,
UTC07.11.2026 12:26:32.2291123Z–12:26:34.1107431Z.
Exact SHA/UTC/URL/size/CRC проверены,19request schemas/internal refs просмотрены.
В контракте нет необходимого mapping Polza max_tokens=N→общий
visible+hidden-reasoning capN для openai/gpt-6-luna/openai/flex.
Это недостаточность evidence, не утверждение о нарушении cap провайдером.

[Final receipt,точные schema paths и raw evidence](tasks/M4_HANDOFF.md).
Этот источник завершён; повторный GET/поиск/metadata preflight не нужен.
Следующий ограниченный вариант определяет C0; configure/enable BLOCKED,
reviewed true/RuntimeRoute не создавались. Новых owner facts/ключа/сообщений
или paid approval для прежнего scope не запрашивается.

C0 partial route review/owner balance150RUB и обычный тариф сохраняются.
Catalog aef50578…ff2a,original timestamp/freshness≤24h не обновлены;
route/model/selector/no fallback/TEXT/input guards неизменны.
Conditional reserve0.471974416/call,×4=1.887897664RUB не стал proven ceiling.
Owner10мин/4POST/10RUB внутри150,2POST/1READ/run,8historyGET/4replies прежние.
Ledger confirmed0.37505230,UNKNOWN holds7.585505548,remaining142.039442152;
reported0.00743079 UNSETTLED;UUID/holds не сбрасывались.

C6 actions:local ZIP/schema review и3docs; new provider/model/Telegram calls0,
VM/configure/enable0. Last accepted snapshot TEST0016/AI OFF/old writers fenced,
R4/private inputs/обе группы volumes сохранены; fresh VM state не перечитывалось.
Source/main29dc1608/treeb70eb034; product/DDL/dependencies/CI/architecture unchanged.
Receipt sole child3be03cf75da0b1a26842cecc74b0ca62df6d2179,descendant7e92fc98,
branch c6/m4-live-prep-r1,expected-sha/force=false. History preserved;
новый PR/full CI/runtime tests не нужны и не запускались.
C6 REVIEW — final evidence ожидает решения C0; остальные HOLD; M4/live открыт.


## История — C6-M4-LIVE-PREP-R1 / IN_PROGRESS, actual scope/metadata PASS; route review перед enable / 2026-11-07

Owner provider preflight завершён: FACTS_COLLECTED_REVIEW_REQUIRED_AI_OFF,
blockers=[],SSH exit0. Actual accepted scope подтвердил current owner Resume,
TEST0016/provider_sessions0. Receiver RUNNING/polls89/durable1/confirmed1/
ack_pending=false/age85.2s; это snapshot,не постоянный transport/drain proof.
Catalog exact openai/gpt-6-luna/openai/flex, tools/schema/image supported,
key authenticated/limit allows10RUB. Original inputs/R4/journal/runtime
UNCHANGED. CatalogGET1/keyGET1,model/history/Telegram API helpercalls0.
Private receipts/provider-preflight-r1 сохранён, повторять helper не нужно.

Следующий gate — fresh C0-reviewed RuntimeRoute,предусмотренный R4 README.
Конкретный candidate/rates/primary sources и unresolved output-cap mapping —
[CURRENT HANDOFF](tasks/M4_HANDOFF.md). Current catalog exposes max_tokens;
exact total visible+reasoning cap не объявлен доказанным только по support.
Не подставлять output_cap_includes_reasoning=true автоматически,не обходить
validator/не менять пределы. Это route review,не повторный owner paid допуск.
От владельца нужны current available balance≥10RUB и стандартный tariff факт.
Key limit не доказывает эти факты.

Conditional reserve при принятом total cap и search exclusion:
0.471974416/call,1.887897664/4calls;Decimal calculation,не actual charge.
AI OFF/configure/enable/model smoke NOT_RUN;private RuntimeRoute ещё не создан.
После review — same intent configure/finite smoke/disable/verified drain/return.
Completed prepare/repair/receive не повторять. ВМ/PC tunnel сохранить.
Old writers fenced,обе группы данных/volumes/UUID/holds/R4/source сохранены;
cold-start template IPAM и PC dependency остаются открытыми.

Owner99fb865a/C0 instruction963baf72;10мин/4POST/10RUB внутри150,
2POST/1READ/run,8historyGET/4replies,один route/no fallback,synthetic TEXT.
Source29dc1608/treeb70eb034. Ledger/architecture/product/DDL/dependencies/CI
не менялись. Sole child2144dabe9b71d1e63ce06fabeb2d71f83486fcd3,branch c6/m4-live-prep-r1,
только3docs,новый PR/hosted CI не запускались. C0-M4-LIVE-OP-01 CLOSED,
C6 IN_PROGRESS/route review ожидается;остальные HOLD;M4/live открыт.


## История — C6-M4-LIVE-PREP-R1 / IN_PROGRESS, R4 принят C0; продолжить TEST resume / 2026-11-07

**PACKAGE_REVIEW_ACCEPTED — R4 host_scan.** C0 подтвердил receipt a0763b65,
sole parent 9eafae98 / три docs, ZIP CRC / 27 hashes / exact manifest.
Независимый повтор: 17 controls PASS / 76 negative subcases / 0 skips,
17 Python AST PASS на 3.12.14. Включены все 10 R3 controls + 7 новых.
21 из 23 R3 files byte-identical; operator/cleanup/consumer fences неизменны.
[C0 evidence](https://chatgpt.com/library?file_id=libfile_b271fdd4718c81918bff22915f73d7dd&account_id=personal), 91712 bytes,
SHA256 6a9e64dc1113c58941a890a888e465d09621895f62ae9acb54f9ac3766452243.
Accepted R4 manifest:
`422d7d66eb0954f7d3ea34cde497229839622c75148015e719fb017d137a8d38`.
Прежние 40 R2 controls NOT_RERUN; actual R4 VM identity/PG/live C0 NOT_RUN.

C6: одна полная read-only проверка обеих system identities/остальных relevant
processes/read errors/checkpoint/window/old containers+receiver → отдельно
pinned R4 continuation → прежний TEST/AI OFF/cutover/smoke/disable/return.
При других blockers вернуть все известные причины одним проходом до эффектов;
не обходить guard и не расширять исключения по имени. R2/R3/flags/receipts
сохранены; первый UUID только после guards, существующий не заменять.
Owner допуск 99fb865a сохраняется, повтор не требуется.
Полный scope/limits/evidence — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).

Ветка c6/m4-live-prep-r1; instruction child a0763b65, следующий receipt child
этого instruction. Build29dc1608/treeb70eb034 прежние. Один сеанс
10мин/4POST/10RUB внутри150,2POST/1READ/run,8historyGET/4replies; synthetic
TEXT-only/no fallback/OFF-EVAL_ONLY/UNKNOWN/ACK-drain fences прежние.
Product/DDL/dependencies/CI/архитектура/ledger не меняются; новый PR/CI не нужны.
C6 IN_PROGRESS, остальные HOLD; C0-M4-LIVE-OP-01 CLOSED, M4/live открыт.

## История — C6-M4-LIVE-PREP-R1 / REVIEW, networkd host guard R4 candidate / 2026-11-07

R3 resume stopped до эффектов:
`READ_ONLY_R3_PROCESS_AND_CHECKPOINT / ACTUAL_HOST_PROCESS_IDENTITY_UNPROVEN`.
User-run read-only diagnostic: PRISTINE, unverified1, verified waiter1,
read_errors_or_omitted0. PID739 fully passes R3; оставшийся PID646 root/PPID1
принадлежит networkd-dispatcher.service. Его exact argv/flag/script trust
NOT_PROVEN: старые script-trust booleans относятся к unattended script.
R3 placement/poller stop/setup archive/remove/capture NOT_REACHED.
Нового UUID/TEST/0016/cutover/provider effects нет в этой попытке.

[R4 REVIEW ZIP](https://chatgpt.com/library?file_id=libfile_69ec61a7b1488191a3596cb8f444d78a&account_id=personal),84621bytes/28entries/27files.
SHA256 10d02d0ea4b5f652aa7f303e358961e6646df874175d2a10b57742fc4803ebe4;
manifest422d7d66eb0954f7d3ea34cde497229839622c75148015e719fb017d137a8d38.
21из23R3files unchanged; README+host_scan changed. Добавлена одна static
networkd identity со всеми R3 trust/namespace/argv/PID guards, без исключения
по root/PID/unit name. R2/R3 immutable; product/operator/DB/cleanup/fences прежние.
17targeted controls PASS/76negative subcases/0skips,17Python AST/CRC/hashes PASS
на Python3.12.14, fake /proc; прежние40R2controls NOT_RERUN. Actual R4 VM/PG/live
NOT_RUN. Полный receipt/точные helper hashes — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).

Next: C0 review R4, затем exact fresh read-only identities/checkpoints/window и
отдельно pinned continuation. Owner допуск99fb865a сохраняется; нового запроса
нет. R3 acceptance не переносится автоматически на новый manifest. Не отключать
Ubuntu service, не обходить UNKNOWN/ACK/drain guards, не повторять старый helper.
Прежний TEST/AI OFF/cutover/synthetic smoke/disable/return scope и limits неизменны.
Ветка c6/m4-live-prep-r1, receipt sole child9eafae98356fa7f04e0b44566a5fbd154396bf3c;
build29dc1608/treeb70eb034, только три docs. Product/DDL/CI/dependencies/
архитектура/ledger без изменений; новый PR/hosted CI не нужны.
C6 REVIEW, остальные HOLD; C0-M4-LIVE-OP-01 CLOSED, actual M4/live открыт.


## История — C6-M4-LIVE-PREP-R1 / IN_PROGRESS, R3 принят C0; продолжить exact resume / 2026-11-07

**PACKAGE_REVIEW_ACCEPTED — host_scan R3.** C0 подтвердил sole-parent99fb865a/
three-docs delta receipt ea1572eba и exact R3 ZIP/CRC/23file hashes/manifest.
Повтор C0:10controls PASS/39negative subcases/0skips,15Python files AST PASS,
Python3.12.14.15из17R2files byte-identical; operator/cleanup/fence не менялись.
Прежние40controls NOT_RERUN; actual VM identity/R3/Docker/PG/live C0 NOT_RUN.
[C0 evidence](https://chatgpt.com/library?file_id=libfile_5df24a89e9c081918ff5b1760b8c92d0&account_id=personal),83973bytes,
SHA256 c3482d34261f166e47246e9ef284fed37b87367d8847acb4b917faf9b77ffc28.

Accepted R3 manifest30955f6ac41d2b82e8629270e0699a89497de9879d51a726365f6a82ed2f2116;
archive/metadata остаются неизменны, новый review зафиксирован внешне.
Owner допуск99fb865a сохраняется; повтор на тот же scope не нужен.
C6: exact read-only VM identity/checkpoints/window → отдельно pinned R3 resume,
сохраняя R2/private inputs/receipts → прежние TEST/AI OFF/cutover/synthetic
smoke/disable/verified return. Нулевой snapshot/exit0 старого poller не заменяет
ACK/drain proof; partial/UNKNOWN не повторять. Новый intent только после guards.
Полный порядок/limits/write-set — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).

Ветка c6/m4-live-prep-r1; instruction child ea1572eba, следующий receipt child
нового instruction. Build29dc1608/treeb70eb034 прежние.10мин/4POST/10RUB внутри150,
2POST/1READ/run,8historyGET/4replies; no fallback, synthetic TEXT-only,
AI OFF/EVAL_ONLY, ledger/UNKNOWN/fences сохранены. Product/DDL/CI/dependencies/
архитектура без изменений; новый PR/hosted CI не нужны. C6 IN_PROGRESS,
остальные HOLD. C0-M4-LIVE-OP-01 CLOSED; M4/live остаётся открыт.

## История — C6-M4-LIVE-PREP-R1 / REVIEW, host-process guard R3 candidate / 2026-11-07

Owner допуск99fb865a остаётся; выполнение остановлено до нового intent/TEST/
cutover/provider effects. R2 принят и сохранён. На ВМ последовательные guards
выявили два завершённых setup containers, отдельный old polling receiver,
затем непроверенный host process. Последний STOP:
`VERIFY_OLD_RECEIVER_ZERO_ACTIVITY / UNVERIFIED_HOST_WRITER_OR_RECEIVER`.
Poller stop/archive/remove/capture этим запуском не достигнуты.
PID739/root/PPID1/unattended-upgr — вероятный системный waiter; exact VM
identity ещё не доказана. Не отключать службу Ubuntu ради guard PASS.

C6 подготовил [R3 REVIEW](https://chatgpt.com/library?file_id=libfile_dc8c25e380588191809a41da1f394f2e&account_id=personal):
76170bytes/24entries/23manifest files, ZIP SHA256
b7be391f8595a9c697bc84cbb4e9174e2a36033498a48e197db09a49be7f3678.
Единственная runtime дельта host_scan: узкая exception по exact argv, root UID,
PPID1, systemd cgroup, namespaces, interpreter/script/parent trust и stable PID.
Посторонний Python остаётся blocker. R2/cleanup/evidence/source29dc1608/treeb70e
не переписаны. 10 targeted controls PASS/39negative subcases/0skips,
syntax15files/manifest/CRC PASS; fake /proc, actual VM/R3/PG/live NOT_RUN.
Прежние40controls не повторялись. Новый manifest ещё не C0 reviewed.

Следующее: C0 review дельты и hashes; затем exact read-only process identity,
checkpoint/window recheck и отдельно pinned продолжение. Не менять accepted
R2/approval задним числом и не повторять старый helper вслепую. Повторный owner
допуск на тот же scope не нужен. Лимиты/UNKNOWN/UUID/consumer fence неизменны.
Полный receipt и next step — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).
Этот docs receipt — child99fb865a; только три разрешённых docs. Product/DDL/CI/
архитектура/dependencies/ledger без изменений; new PR/hosted CI не нужны.
C6 REVIEW, остальные HOLD. Actual live остаётся открыт.

## История — C6-M4-LIVE-PREP-R1 / IN_PROGRESS, owner допуск получен; TEST cutover + smoke / 2026-11-07

**PACKAGE_REVIEW_ACCEPTED; C0-M4-LIVE-OP-01 CLOSED.**
Приёмка уже выполнена в C0/M3; новый C0 сверил сохранённое evidence с receipt
fd37004c и точными bytes R2, затем перенёс результат в единый реестр.
[C0 acceptance](https://chatgpt.com/library?file_id=libfile_53702f51eba88191bc8914097bb5fceb&account_id=personal):
64193bytes, SHA256 ecc6398ebdd14da502260318ddfb109e9e8d251e29bf1cfec345561137c65c86.
Сохранённый независимый прогон17/17 PASS/22subcases и syntax12files принят;
он не выдаётся за повторный прогон в новом чате. Исходные23controls остаются
evidence C6. Архивы/manifest digests и совпадение принятого R2 проверены.

Accepted application29dc16084f0ee0d01e5f96e7226995480e189a22,
treeb70eb0348577c812f4f587d995c724e3c0e989e4; actual main/CI42168468085
push attempt1/12jobs SUCCESS подтверждены без нового CI. Docs source отличается
от build source; product/DDL/CI/dependencies/архитектура/ledger неизменны.

**OWNER_CUTOVER_AND_SMOKE_APPROVED — 07.11.2026.** Владелец ответил
«разрешаю» на единый запрос C0; повторного разрешения на согласованные steps
не требуется. C6 продолжает принятую последовательность R2:
отдельный persistent TEST/asm_test/0016 с AI OFF → точный consumer cutover →
synthetic TEXT/owner reconciliation+Resume → fresh route/key review →
10мин/4POST/10RUB внутри150,2POST/1READ заrun,8historyGET/4replies →
disable/verified drain/return с сохранением обеих сред.
Полный scope/ограничения — [CURRENT HANDOFF](tasks/M4_HANDOFF.md), commands —
[принятый R2](https://chatgpt.com/library?file_id=libfile_17bbc3cc501c8191b7fc84bceb0654e2&account_id=personal).
Coordination base4d15b8d3459d907f9a0246cc4331afe257b2f776; ветка
`c6/m4-live-prep-r1`, build/source29dc1608 неизменен. Допуск привязать к
проверенным private intent/manifest в approval.json по README R2; старые
pending-approval фразы для этого одного TEST-сеанса больше не блокируют stages.
Свежий route/key/account review≤24h, synthetic TEXT-only и все runtime/fence/
UNKNOWN guards обязательны.10RUB учитываются внутри прежнего150 с prior spend/
holds, без замены UUID/обнуления бюджета. Write-set — прежние три docs и private R2 state/
receipts; новый PR/hosted CI не нужны. Вернуть actual stage/usage/cost/cleanup/
return evidence на review C0. C6 IN_PROGRESS, остальные HOLD. До фактического
исполнения actual PG/VM/Windows/Happ/live NOT_RUN; M4/live открыт.

## История — C6-M4-LIVE-PREP-R1 / REVIEW, enable cleanup R2 / 2026-11-06

C6 исправил C0-M4-LIVE-OP-01 по instruction e17e5ebc: private
M4_TEST_OPERATOR_R2 возвращён на review C0; live/cutover HOLD.
Same-session disable и verified-ID stop новых worker/receiver выполняются
независимо для session/worker/watch errors и обработанных прерываний.
Primary/cleanup outcomes раздельные; stop подтверждается либо UNKNOWN.
Сохраняются UUID/бюджет/holds/ACK records; повтор enable и automatic old restore
не допускаются. SIGKILL/host loss и уже допущенный HTTP не объявлены отменёнными.

[R2 ZIP](https://chatgpt.com/library?file_id=libfile_17bbc3cc501c8191b7fc84bceb0654e2&account_id=personal):60610bytes,18entries,17manifest files.
SHA256 121fe08290f43bd532afa5b9eea3e9034b5a7c3201d8c2fdc496e13ed70b8ba3.
R1/C0 evidence неизменны; все три original faults повторены, R2 regressions PASS.
40 controls/0skips (23 прежних+17 новых), actual Compose parser и syntax PASS.
Реальный enable control flow, fake DB/Docker; это не actual PG/VM proof.
Полный receipt, manifest hash/commands/limitations — [HANDOFF](tasks/M4_HANDOFF.md).

Write-set — прежние3docs/private package. Accepted29dc1608/treeb70eb034,
product/DDL/CI/dependencies/архитектура unchanged. Live/VM/paid/Telegram/PR/CI=0;
owner generic preflight не повторялся. C6 REVIEW, остальные HOLD.
Следующий шаг review C0, затем owner exact cutover+finite smoke; сейчас владельцу
пакет не запускать. M4/live открыт, AI OFF/EVAL_ONLY и ledger/holds прежние.

## История — C6-M4-LIVE-PREP-R1 / IN_PROGRESS, enable cleanup repair / 2026-11-06

C0 review receipt 2aba15ab завершён: private M4_TEST_OPERATOR_R1 требует
ограниченной правки **C0-M4-LIVE-OP-01 / P1**; live/cutover HOLD.
C6 продолжает c6/m4-live-prep-r1. Missing operator path реализован; текущий
недостаток — неполное аварийное завершение enable, не новая задача приложения.

C0 проверил исходный ZIP/CRC/size/SHA256, все 15 manifest digests, docs-only
delta и границы accepted source. Повторены 18 доступных helper controls: PASS;
три fault injections на исходном enable подтвердили дефект. Полный frozen
runtime/Compose/PowerShell/PG/VM C0 не повторял; ограничения явно сохранены.

Session/worker stages находятся вне cleanup; при lost ACK disable/stop
пропускаются. Ошибка disable внутри watch cleanup также пропускает stop и
скрывает primary failure. C6 исправляет общий cleanup, независимые попытки
закрытия сессии/остановки новых worker+receiver, сохранение UNKNOWN и отдельные
primary/cleanup результаты. Нужны regressions трёх faults, interruption,
normal expiry и concurrent explicit disable. Полная выдача — CURRENT HANDOFF.

[C0 evidence](https://chatgpt.com/library?file_id=libfile_c575ba8ae9b0819191f84334a51da495&account_id=personal),
SHA256 f864ccb344aa6b4a67fd02c6ecd79a8e70c781ec693b6500fe7965be560de85a.
Исходный R1 не менять задним числом; новый private bundle с новыми digests.
Repo write-set: HANDOFF / TASK_REGISTER / M4_RUNTIME_PILOT; accepted
29dc16084f0ee0d01e5f96e7226995480e189a22 / tree b70eb0348577c812f4f587d995c724e3c0e989e4
и product/DDL/CI/dependencies/архитектура frozen. Новый PR/общий CI не нужны.
C6 IN_PROGRESS, остальные HOLD; live действия и расход на эту правку = 0.
Будущий finite smoke и ledger/holds прежние; M4/live ещё открыт.

## История — C6-M4-LIVE-PREP-R1 / REVIEW, private operator package / 2026-11-06

C6 реализовал M4_TEST_OPERATOR_R1 по instruction015af6d9; private executable
package готов для review C0, прежний missing-operator-path закрыт реализацией.
Accepted code29dc16084f0ee0d01e5f96e7226995480e189a22/treeb70eb0348577c812f4f587d995c724e3c0e989e4
не изменён. Repository delta — только M4_RUNTIME_PILOT/HANDOFF/TASK_REGISTER;
branch c6/m4-live-prep-r1. Product/DDL/CI/dependencies/архитектура frozen.

[Private operator ZIP](https://chatgpt.com/library?file_id=libfile_680ff1db569c819199fe65be1d2929d9&account_id=personal):50981bytes,16entries;
SHA256 bbebbf134935b7f5046cbe64ae07aab0f87d6bfb23d7f6a13724f9b23c0c9e4c.
Manifest/CRC PASS; actual bindings/secrets не включены. Полный receipt и
files/commands/limits — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).

Реализованы отдельный persistent TEST Compose, plan/check и mutating stages,
PC/Happ/SSH adapter, MATERIAL/current0016 native paths, один receiver/fence,
finite session/disable/return. Исторические helpers и принятый receiver/opaque
relay сохранены; новые adapters имеют отдельные hashes. UNKNOWN не вызывает
автоматический old-consumer restart, новый session/budget или resend.

23 bounded controls/0skips, actual Compose2.39.4 effective-model parser,
PowerShell7.5.4 parser, Python3.13 syntax/import/CLI, accepted native profile,
source/hash/UID/private-file и positive/negative return tests PASS.
NOT_RUN: actual Docker engine/PG/build/deploy/migrate/policy/session SQL,
Windows SSH/Happ/VM/live smoke и fresh account/route review. Fake executor не
является actual evidence. Direct SSH/live/provider/Telegram/PR/hostedCI=0.
Owner inventory принят ранее, generic preflight не повторялся.

C6 **REVIEW**, остальные HOLD. Следующий шаг — review C0, затем один owner
допуск на конкретный cutover+finite smoke. Владельцу пока не запускать mutating
команды из ZIP. Fresh private route/key/TEST inputs подставляются близко к
запуску;10мин/4POST/10RUB внутри150,2POST1READ/8historyGET/4replies прежние.
AI OFF/EVAL_ONLY, ledger/UNKNOWN holds и старые volumes/receipts сохраняются.
M4/live остаётся открыт; INTEGRATED/VERIFIED по live не заявлены.

## История — C0 уточнение scope, executable operator package / 2026-11-06

C0 принял [receipt7f7a3142](https://github.com/Elefesys/ai-service-manager/blob/7f7a3142d401886a65228a6304ec5d71ce4bd239/docs/tasks/M4_HANDOFF.md):
basic owner inventory gap CLOSED.2ZIP/CRC/size/SHA256,10manifest files и
16owner records независимо сверены C0; C0 SSH=0.
LOCAL/asm_local/0013/API200/MATERIAL/nativeON/nontext и нулевые current product
windows подтверждены supplied evidence. Telegram TIMEOUT observed; cause UNKNOWN.
Новый TEST scope/consumer/source-image pairing пока не доказаны.

**C6 продолжает ту же задачу и ветку c6/m4-live-prep-r1.**
Scope расширен с docs до одного private executable M4_TEST_OPERATOR_R1 package:
TEST compose override, bounded wrapper/PC-session/target/policy adapters,
launcher, manifest и offline validation. Необходимые companion files внутри
этого scope допускаются без нового согласования размещения.
Repo write-set остаётся M4_RUNTIME_PILOT/HANDOFF/TASK_REGISTER.
Product/DDL/CI/dependencies/accepted build source не меняются.

Accepted code29dc16084f0ee0d01e5f96e7226995480e189a22/treeb70eb0348577c812f4f587d995c724e3c0e989e4
и PR43 LOCAL/TEST INTEGRATED/VERIFIED сохраняются. Новый instruction commit —
sole child7f7a3142; docs/operator artifacts не build source.
Исторические helpers/receipts и старые volumes неизменны; новые target adapters
имеют собственные digests. Сохранить MATERIAL/native/ACK/UNKNOWN guards,
проверить effective Compose и единственный consumer/return fence.
Полная выдача и критерии — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).

C6 IN_PROGRESS; остальные роли HOLD. Нового PR/общего CI/повторного VM preflight
не требуется. Подготовить конкретный проверенный пакет до одного owner допуска.
Текущая выдача не исполняет live deploy/migrate/seed/policy/enable/model/send.
Future10мин/4POST/10RUB внутри150 и прежний ledger/holds сохраняются.
M4/live ещё открыт; старый LOCAL не чинить стиранием истории или ослаблением guards.


## История — C6-M4-LIVE-PREP-R1 / BLOCKED, owner preflight received / 2026-11-06

Accepted PR43 runtime остаётся INTEGRATED/VERIFIED LOCAL/TEST:
code29dc16084f0ee0d01e5f96e7226995480e189a22/treeb70eb0348577c812f4f587d995c724e3c0e989e4.
Instructions a170da0975bcd0d73b0f3372fb8ec4a9cecc0956; ветка c6/m4-live-prep-r1;
только3разрешённых docs. Предыдущий receipt8fca2c70; product/architecture frozen.

**C6 BLOCKED: TEST_OPERATOR_ADAPTATION_REQUIRED; basic VM inventory gap CLOSED.**
Owner preflight06.11.2026 13:25:26UTC,SSH0:8containers running/API200,
LOCAL/asm_local/schema0013; current windows0/0; один binding/один nontext dialog;
MATERIAL1/nativeON1; API/worker Telegram TIMEOUT. Checkout clean5c074beb,
image/source pairing NOT_PROVEN; Compose receiver0 не доказывает отсутствие
host/webhook consumer. Fresh TEST binding/account/route review NOT_RUN.

[Owner evidence](https://chatgpt.com/library?file_id=libfile_c713f00b60048191991da601d6e841fb&account_id=personal)
—5511bytes,SHA2569b4626752db1fe6b968a1e0f3e1670e3670f07e7e0c8e391a6d3230c3b9dcb78;
16records/4entries/CRC/manifest PASS. Это supplied result, не прямой SSH C6.
[Предыдущий preflight package](https://chatgpt.com/library?file_id=libfile_7a9662c704e48191b4507a58b2aec3ea&account_id=personal)
и его offline evidence сохранены; actual0016/live готовность не объявлена.

C0 получает предусмотренный выдачей concrete missing-operator-path receipt:
private persistent TEST compose override и узкая PC/polling/MATERIAL/native
адаптация старых helpers с fresh intent/source/image proof и одним consumer.
Нового product API/migration/grant/framework не требуется. Wrapper ещё не готов.
Точные files/дельта/границы — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).
Общий повтор preflight не нужен; после executable package — fresh account/route
review и одно exact cutover+smoke согласование через C0, не approval неполного плана.

Future smoke10мин/4POST/10RUB внутри150, clean TEXT, owner context/Resume,
disable/UNKNOWN/history preservation и single-consumer rollback — в runbook.
Owner read-only preflight1; C6 directSSH0. Deploy/migrate/DBwrites/services/policy/
enable/catalog/key-metadata/model/history/send/PR/hostedCI=0.
AI OFF/EVAL_ONLY; ledger/holds без изменений. Остальные роли HOLD; M4/live открыт.

## История — PR43 INTEGRATED / VERIFIED LOCAL/TEST; C6-M4-LIVE-PREP-R1 / 2026-11-06

C0 подтвердил owner merge PR43:
main **29dc16084f0ee0d01e5f96e7226995480e189a22**,
tree **b70eb0348577c812f4f587d995c724e3c0e989e4** exact accepted candidate;
parents3cb3764c+5372e4dc.
[Push/main CI42168468085](https://github.com/Elefesys/ai-service-manager/actions/runs/42168468085),
attempt1:12SUCCESS,unit3569+155subtests,generic860,partition1059PG
(860generic+105native+94M4),foundation/durable complete-evidence gates PASS.
Current source и весь provider bridge **INTEGRATED/VERIFIED LOCAL/TEST**.
M4/live pilot открыт. Post-merge ZIP payloads повторно не аудировались;
independent1059phase audit принят на exact same tree до merge.
[Post-merge evidence](https://chatgpt.com/library?file_id=libfile_4d93ab8879a08191916c6d9ebd84c591&account_id=personal)
—101104bytes,SHA256 b6f805245acb85822462b21ad654c16c7b545cec610bf6a4b33fcefeef03dd45.

**Следующая задача C6-M4-LIVE-PREP-R1 — TODO/ASSIGNED C6.**
Подготовить минимальный исполнимый TEST cutover и Telegram→Polza→reply smoke.
C3 работу завершил; остальные роли HOLD. Source/build base29dc1608/treeb70eb034;
старт инструкций — immutable CURRENT commit, ветка c6/m4-live-prep-r1.
Write-set: M4_RUNTIME_PILOT.md,HANDOFF,TASK_REGISTER; private evidence вне Git.
Нового PR/CI,product/DDL/infra изменения в подготовке нет.

Критичные факты: прежний live M3 был LOCAL/asm_local/schema0013; provider требует
TEST/asm_test/schema0016 и чистый TEXT-only scope. C6 готовит отдельный TEST
путь с сохранением старых данных/receipts и одним активным bot consumer.
Read-only VM preflight и по необходимости1catalogGET+1key-metadataGET разрешены;
model/history/send,deploy/migrate/seed/enable/изменение сервисов пока0.
Предлагаемый будущий smoke10мин/4POST/10RUB входит в общий150; это план,
не новый paid допуск. Подготовить команды и возврат, затем один конкретный
owner допуск на TEST cutover+smoke. Полное задание — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).

Main/historical refs и ledger/UNKNOWN holds неизменны после owner merge.
AI defaultOFF/EVAL_ONLY; архитектура и IMPL-004 не пересматриваются.

## История — C0 ACCEPTED FOR OWNER MERGE / PR43 / 2026-11-06

**C0 принимает source5372e4dc: fixture lifetime repair и всю продуктовую
реализацию Polza runtime в LOCAL/TEST. PR43 готов к owner merge;
статус REVIEW / C0 ACCEPTED. INTEGRATED и post-merge VERIFIED ещё ожидаются.**

Принят source **5372e4dc395a32e649a84e0eea7b4992b9940126**,
tree **b70eb0348577c812f4f587d995c724e3c0e989e4**.
Tested merge **117957d36031153759dcb7f4fda1224ab254d8f0** — same tree.
Main **3cb3764cdd75d4b6de50be9795d079cc2eead9ba**.
[C3 receipt b18d8500](https://github.com/Elefesys/ai-service-manager/blob/b18d85009409a015c1e0bd1aa66f2e69a3433a41/docs/tasks/M4_HANDOFF.md);
[PR43](https://github.com/Elefesys/ai-service-manager/pull/43).
C0 receipt docs-only; execution head и main не изменены.

[CI42157829822](https://github.com/Elefesys/ai-service-manager/actions/runs/42157829822)
attempt1:12SUCCESS. C0 независимо проверил1059actualPG
(860generic+105native+94M4), все setup/call/teardown, complete disjoint partition,
foundation full tail/primary0/cleanup0, native cleanup и5empty M4 inventories.
Hosted unit3569+155subtests,frontend398/browser54 PASS.
Source review: explicit provider composition, finite durable admission/holds,
tuple/currentness/rights/native/send guards,0016/down0015,private operator sources
и defaultOFF/EVAL_ONLY. Blockers нет. Fixture cleanup и concurrency приняты;
historical timeout attribution по-прежнему UNKNOWN.

C0 завершил недостающую независимую проверку foundation ZIP/source/phase journal.
[Acceptance evidence](https://chatgpt.com/library?file_id=libfile_2af3135c1034819199a29d288346abe6&account_id=personal)
—12487361bytes,SHA256 efa88e8fbaece6bbfb96a6751b47654de1a52a2047b52783065bf41703016756.
21manifest files/22entries;3original ZIP. Остальные9ZIP/отдельные C3 files
сохраняются по ссылкам b18d8500. Сборка единого65-file C3 archive не требуется;
не заявляется, что C0 её выполнил. C0 local app rerun NOT_RUN:
Python3.13 недоступен offline. Новых CI/paid/live вызовов нет.

**Дальше:** владелец переводит PR43 из Draft и выполняет Create a merge commit
принятого head; C0 проверяет actual main и штатный post-merge CI.
C3 новых заданий не получает, остальные роли HOLD. Затем — подготовка
ограниченного живого TEST-сценария и отдельный owner допуск.
M4/live остаётся открыт; текущая source-приёмка не разрешает live/paid/VM/deploy.
Полный review и пределы evidence — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).
Ledger150/unknown holds неизменны; main/historical refs не изменены C0.

## История — C3-M4.3-POLZA-RUNTIME-R1 / REVIEW, fixture lifetime repair / 2026-11-06

**Repair source готов к review C0: closed-fixture retention устранён по control,
CI42157829822 attempt1 —12SUCCESS/1059actualPG PASS.**
Source **5372e4dc395a32e649a84e0eea7b4992b9940126**,
tree **b70eb0348577c812f4f587d995c724e3c0e989e4**,
sole parent assignment **6ceb44f28bef38ef42a6203920fc74e4b5f93df3**.
Tested merge **117957d36031153759dcb7f4fda1224ab254d8f0** — same tree.
[PR43](https://github.com/Elefesys/ai-service-manager/pull/43) OPEN/DRAFT,
existing branch FF с17f94c16; post-CI source changes/retries=0.
Этот receipt — docs-only child source; execution head не двигается.

Пять разрешённых paths,292+/343−: browser finally очищает три pinned
FastAPI classifiers после client/lifespan/resource cleanup, включая error/
cancellation/partial setup. Отдельные bounded offline controls:
после12closed instances до repair app0/DB12/runtime12/auth12, после **0/0/0/0**.
GC collect(2) только в reachability controls; обычная fixture/timed case,
production lifecycle, dependencies/maxsize и GC policy прежние.
Heavy tracing удалён; finite timestamps/PID/outcome/GC durations сохранены.
Все6schema fixes, exact business oracles, literal1059PG order,
observer2s/lock3s/statement3500ms/auth4s и runner anchors прежние.

Offline120PASS=8lifecycle+36foundation+58admission+18schema/consumer;
Ruff/format/diff/AST PASS; localPG NOT_RUN_LOCAL.
Hosted unit3569+155subtests,frontend398,browser54 PASS.
ActualPG1059=860generic+105native+94M4,все phases:
native/M4 проверены в artifacts; generic raw log860unique PASSED и
FOUNDATION_COMPLETE_EVIDENCE_PASS. Проверенный hosted gate требует
exact setup/call/teardown,0skip/xfail/missing call,full tail и primary0/cleanup0.
Все3concurrency cases:2real HTTP requests/2observed blocked backends,
200/200 либо200/409 и version2/receipt1/audit2 PASS.
Both-blocked0.046954/0.060719/0.046760s; GC gen0/1/0 durations
0.000391/0.013298/0.000381s в ограниченных окнах. Historical timeout UNKNOWN.
Normal-durable0016 и Docker29:6lifecycles/12assertions каждый PASS;
native cleanup PASS,5M4 inventories пусты.

**Ограничение evidence: execution environment стала unavailable в конце CI.**
11original ZIP проверены SHA256/size/CRC,10source snapshots exact350blobs/modes.
Финальный foundation ZIP сохранён, hosted gate/full job log проверены через
GitHub; независимая локальная распаковка/phase audit и единый manifest ZIP
не завершены. Сохранены65files, в том числе12original CI ZIP и11full logs.
[Offline proof](https://chatgpt.com/library?file_id=libfile_3e71b9535940819181cbce0b14b22b9c&account_id=personal),
[foundation ZIP](https://chatgpt.com/library?file_id=libfile_11bcd2d56efc8191b6a0bbe9dd0d3937&account_id=personal);
полные ссылки/digests/границы проверки — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).
Оставшаяся упаковка/evidence audit BLOCKED инфраструктурой; source edit
или повтор CI для неё не нужны. Прежние C3/C0 archives сохранены.

**Статус C3:REVIEW; общая source-приёмка provider runtime остаётся за C0.**
INTEGRATED/VERIFIED и закрытие M4/live не объявляются; остальные роли HOLD.
Main3cb3764c,42historical C3/24C2refs и product/migrations/pins/consumer/
workflows/dependencies/architecture frozen; defaultOFF/EVAL_ONLY.
Paid/model/catalog/history/Telegram/VM/deploy/merge=0.
Ledger150:confirmed0.37505230/58knownPOST;4unknown held7.585505548;
62totalPOST;remaining142.039442152;reported0.00743079 UNSETTLED.

## История — C0 fixture lifetime repair assignment 6ceb44f2 / 2026-11-05

C0 подтвердил receipt **2c0c47911691131539b01063cf5f463ab9fc40af**,
source **17f94c16122ddb9abcd46a6b054103cc27d55c7f**,
tree **fe05a182321f4f185645471da7e8e6b7dddc84b3**.
**CI42053991898:12SUCCESS/1059actualPG PASS**, все phases/fullfoundation/cleanup.
Текущая ранняя пауза — GC generation2,1.700075s wall/1.699791s CPU;
historical failed-run attribution остаётся UNKNOWN.

C0 отдельно доказал bounded retention закрытых factory DB/engine objects
тремя FastAPI callable-classification LRU caches. Offline12/160-instance
controls освобождают объекты после fixture-level cleanup caches.
Это не actualPG и не воспроизведение всей1.7s hosted паузы.
[C0 evidence](https://chatgpt.com/library?file_id=libfile_bbf19b7482f88191a81614588a6611d0&account_id=personal)
содержит scripts/commands/results/limits; новый CI C0 не запускал.

**C3 продолжает тот же PR43** от immutable этой выдачи, parent2c0c4791;
execution branch c3/m4-3-polza-runtime-r1, expected old head17f94c16.
Разрешена небольшая test-only cleanup правка browser fixture, связанный
lifetime control/admission и сокращение временной диагностики.
Точные write-set/границы — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).
Обычные fixtures/timed tests не меняют GC policy или deadlines; production
caches/SQLAlchemy registry/dependencies не меняются.
После targeted checks — один штатный fullCI repair source, без отдельного
diagnostic прогона ради7counters и без unchanged retries.

Критерий: closed-fixture retention устранён по control, semantics сохранены,
12SUCCESS/1059actualPG/fullfoundation/cleanup. Историческую неизвестность
не выдавать за доказанный fix. Общая provider source-приёмка открыта.
PR43 DRAFT; main3cb3764c/historical refs frozen; остальные роли HOLD.
Paid/live/Telegram/VM/deploy/merge=0,defaultOFF/EVAL_ONLY,ledger150/holds прежние;
M4/live не закрыт.

## История — C3 early-request receipt 2c0c4791 / 2026-11-05

Выдача05460962 выполнена: один test path339+/14−, конечная ранняя диагностика.
Source **17f94c16122ddb9abcd46a6b054103cc27d55c7f**, tree **fe05a182321f4f185645471da7e8e6b7dddc84b3**,
sole child assignment05460962; tested merge **2a035e0762bb5535e66075391465d3e8fd2c975e**,same tree.
[PR43](https://github.com/Elefesys/ai-service-manager/pull/43) OPEN/DRAFT;
existing branch FF с4025b9d4; source clean,post-CI changes/retries/второй CI=0.

[CI42053991898](https://github.com/Elefesys/ai-service-manager/actions/runs/42053991898) attempt1: **12SUCCESS/1059actualPG PASS**
(860generic+105native+94M4),все setup/call/teardown,0skip/xfail/missing call.
1031 прежних literal nodes+28Polza;13 affected nodes/все6schema failures PASS.
Offline73PASS +9component checks; hosted unit3558+155subtests,frontend398,browser54.
Full foundation tail и cleanup PASS; normal-durable0016/6lifecycles/12assertions PASS;
native cleanup PASS,M4 все5 remaining-resource inventories пусты.
Core primary0/cleanup0; отдельный zero-resource inventory не экспортирован.

**different_keys: ранняя GC generation2 pause1.700075s wall/1.699791s CPU**
между ASGI0.002942s и auth transaction1.715970s; wrapper1 старт1.716328s.
Во время collection снят stack SQLAlchemy _collection_gced:104 над Pydantic chain.
Два blocked backends1.752027s;200/409 STALE_STATE и exact counts PASS.
Все3cases/observer cleanup PASS; пределы наблюдений и missing watchdog interval —
[CURRENT HANDOFF](tasks/M4_HANDOFF.md).
Механизм текущей паузы установлен, но ownership/стоимость GC и причина прежнего
timeout UNKNOWN; fixture/dependency defect и verified repair не доказаны.
Минимальный7-line numeric diagnostic proposal в evidence **NOT_APPLIED**;
source/deadlines/oracles прежние. По steps3/5 серия fullCI остановлена.

[Evidence](https://chatgpt.com/library?file_id=libfile_fe9e5cfd353081919b50ac7074cb2b26&account_id=personal),184260402bytes,
SHA256 **ccd207f6f95f535f13e1d4c59c697eb214e83a9dfc4fe16e7eb83516909c521d**;
490manifest/491ZIP,12original CI ZIPs+12logs; предыдущий evidence сохранён.
Receipt docs-only child tested source; PR head остаётся17f94c16.
Main3cb3764c,42historical C3/24C2refs/product/migrations/pins/consumer/workflows/
dependencies/architecture frozen; paid/live/Telegram/VM/deploy/merge=0,
defaultOFF/EVAL_ONLY,ledger150/holds unchanged.
**C0 REVIEW / C3 HOLD**: current CI зелёный; causal acceptance timeout открыта.
INTEGRATED/VERIFIED и закрытие M4/live не объявляются; остальные роли HOLD.

## История — C0 early-request diagnosis assignment 05460962 / 2026-11-05

C0 проверил receipt **8bae8ab615fba0e43ba2327c0d0a848f5c41fd1a**,
source **4025b9d4f8f3a6d2b800cc209dd497743951e0c8**,
tree **fa84ee09d9ae31106aceeb5cf73b61576edfbe1c**, CI42031358620 attempt1.
**11SUCCESS/1FAILURE; actualPG1058PASS/1FAIL**. Source diff, raw foundation log,
generic/affected phase records и490manifest files evidence сверены C0.
Две schema-причины/все6падений закрыты actualPG с сохранением assertions.

Один blocker: different_keys timeout до billing_contact; wrapper starts
0.000942/2.068101s,0PIDs/0observer polls. **Root cause UNKNOWN**.
C0 направляет C3 исследовать ранний HTTP/auth/tenancy путь и scheduling pause,
с ограниченными timings/stack observations, сохраняя real concurrency,
deadlines, business outcomes и cleanup. Диагностика не равна доказанному fix.

Продолжать от immutable этой выдачи, parent8bae8ab6, в существующем PR43/
c3/m4-3-polza-runtime-r1; expected old head4025b9d4.
Точные write-set и условия — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).
Основной path test_m1_3_api_postgres; связанные test fixtures/admission/tests
разрешены при доказанной необходимости, без согласования каждой строки.
Один изменённый диагностический fullCI при отсутствии localPG; затем итоговый
CI только при доказанном repair. Неизменённые и бесконечные прогоны запрещены.

Приёмка:12SUCCESS/1059actualPG/fullfoundation/cleanup и обоснованный repair.
PR43 DRAFT; provider runtime ещё не INTEGRATED/VERIFIED, M4/live открыт.
Product/migrations/pins/consumer/workflows/dependencies/architecture unchanged;
main3cb3764c/historical refs frozen; остальные роли HOLD.
Paid/live/Telegram/VM/deploy/merge=0,defaultOFF/EVAL_ONLY,ledger150/holds прежние.

## История — C3 foundation repair receipt 8bae8ab6 / 2026-11-05

C3 выполнил выдачу d43cbd31 в5разрешённых paths/135+/27−.
Source **4025b9d4f8f3a6d2b800cc209dd497743951e0c8**, tree **fa84ee09d9ae31106aceeb5cf73b61576edfbe1c**,
sole child assignment d43cbd31; [PR43](https://github.com/Elefesys/ai-service-manager/pull/43)
OPEN/DRAFT, existing branch FF с1afad91c. Source clean, один run/attempt,
post-CI source edits/unchanged retries/new PR/branch/carrier=0.

Offline **73PASS=55admission+18schema/consumer**,syntax/AST/Ruff/format/diff PASS.
[CI42031358620](https://github.com/Elefesys/ai-service-manager/actions/runs/42031358620): **11SUCCESS/1FAILURE/0SKIPPED**;
actualPG **1058PASS/1FAIL=859/1generic+105native+94M4**.
Все1059 setup/call/teardown записаны; setup/teardown PASS,1callFAIL,
0skip/xfail/missing call;1031прежнихliteral nodeids +28Polza сохранены.
Hosted unit3558PASS+155subtests;frontend398/browser54PASS.

Обе schema-причины закрыты:5initializer negatives+related positive paths и
exact inventory/roles PASS; actual0016/49tables/190functions/708columns/pins совпали.
same_intent/same_key_conflict PASS с наблюдением обоих blocked backends.
different_keys снова TimeoutError: wrapper starts0.000942/2.068101s при2sdeadline;
до billing_contact markers не дошли,0PIDs/0observer polls,обе tasks PENDING.
Ранние auth/tenant transaction этапы не измерены; uow_entered — имя метки
входа в billing_contact, не транзакции. **Root cause UNKNOWN**,
конкретный harness repair/product defect не доказан; факты возвращены C0 по steps3/5.

Normal-durable0016/6lifecycles PASS; core primary1/cleanup0.
7backend+5host foundation tail phases и failed-case business outcomes NOT_REACHED;
точный список и все3case observations — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).
Native cleanup PASS;M4 5zero-resource cleanups PASS.
[Evidence](https://chatgpt.com/library?file_id=libfile_43c018ac27e4819184ea7ddad4a99fac&account_id=personal),188247195bytes,
SHA256 **7e0a150a4edd6f77360118975f7b18c11dbc9a3cd846560ab6864d82d9fef509**;
490manifest/491ZIP entries,12original CI ZIPs+12logs.

Receipt docs-only sole child source; execution head остаётся tested4025b9d4.
Main3cb3764c,42historical C3/24C2refs,product/migrations/pins/consumer/workflows/
dependencies/architecture прежние. Paid/live/Telegram/VM/deploy/merge=0,
defaultOFF/EVAL_ONLY,ledger150/holds unchanged.
**C0 REVIEW / C3 HOLD**; acceptance12SUCCESS/1059PASS/fullfoundation ещё не достигнута;
source не INTEGRATED/VERIFIED, M4/live не закрыт.

## История — C0 foundation repair assignment d43cbd31 / 2026-11-05

C0 рассмотрел receipt **f638d8462ceae5926e03b6330462ab8e1eb69973** и CI
**42013215782** на source **1afad91ca079f384dfae65a6a780615ec604d5b5**,
tree **748f3364115b751945d943e0f87f1430dd25bd4b**.
Старый revision blocker закрыт: foundation-durable SUCCESS.
Полный CI11SUCCESS/1FAILURE; actualPG1052PASS/7FAIL.
C0 проверил source/logs/generic phase records и492manifest entries evidence ZIP;
повторного запуска тестов или общей приёмки provider source не было.

**C3 продолжает в том же PR43**, от immutable этой выдачи, parent f638d846;
execution branch c3/m4-3-polza-runtime-r1, expected old head1afad91c.
Разрешён целиком bounded repair всех3групп:
5initializer failures — explicit TRUNCATE closure +ai_provider_sessions;
1inventory failure — exact list +ai_provider_sessions;
1concurrency timeout — ограниченная test-only диагностика и исправление
доказанной harness причины без ослабления deadlines/конкуренции/CAS.
Причина timeout пока UNKNOWN; один следующий PASS её не устанавливает.

Точные write-set/условия/порядок — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).
Согласованы три затронутых test modules, finite runner admissions/tests
и при доказанной необходимости связанные auth/tenancy test fixtures.
Отдельное согласование каждой связанной строки не требуется.
После offline checks при отсутствии localPG разрешён штатный CI изменённого
schema+diagnostic source; unchanged rerun/новый carrier/новый PR не нужны.
Все3группы вернуть C0 с фактическим evidence и оставшимися UNKNOWN.

Приёмка:12SUCCESS/1059actualPG, все phases/fullfoundation/cleanup,
прежние literal nodeids и бизнесовые assertions сохранены.
До общей приёмки PR43 DRAFT; source ещё не INTEGRATED/VERIFIED.
Product/migrations/pins/consumer/workflows/dependencies/architecture unchanged;
main3cb3764c и historical refs frozen; остальные роли HOLD.
Paid/live/Telegram/VM/deploy/merge=0,defaultOFF/EVAL_ONLY,ledger150/holds прежние.
M4/live не закрыт.

## История — C3 foundation repair receipt f638d846 / 2026-11-05

Revision repair выполнен; full CI BLOCKED. Source **1afad91ca079f384dfae65a6a780615ec604d5b5**,
tree **748f3364115b751945d943e0f87f1430dd25bd4b**, sole child assignment d87ccd5e.
Существующий [PR43](https://github.com/Elefesys/ai-service-manager/pull/43)
OPEN/DRAFT, FF с9a7c186b; новый PR/ветка/carrier/unchanged retry не создавались.

Дельта от assignment — одна строка current oracle0015→0016;
совокупный repair от dff2e89a —4source paths/27+/3−.
Targeted69PASS,syntax/Ruff/format/diff PASS.
[CI42013215782](https://github.com/Elefesys/ai-service-manager/actions/runs/42013215782) attempt1: **11SUCCESS/1FAILURE/0SKIPPED**;
actualPG **1052PASS/7FAIL=853+7generic/105native/94M4**.
Все1059 setup/call/teardown записаны:setup/teardown PASS,7callFAIL,
0skip/xfail/missing call;1031 прежних literal nodeids сохранены.
Normal-durable0016/6lifecycles PASS; foundation primary1/cleanup0.
Hosted unit3554PASS+155subtests; frontend398/browser54 PASS.

Все7FAIL:5initializer cases (TRUNCATE closure без ai_provider_sessions),
1exact current table inventory без той же таблицы,1different_keys concurrency
TimeoutError в2s observation. Root cause timeout UNKNOWN, бизнесовый CAS
не проверен. Intended initializer conflict assertions также NOT_REACHED.
Foundation NOT_REACHED:7backend phases (downgrade/reupgrade/contracts/wheels)
и5host phases (storage versions/services/http/images); точный перечень в HANDOFF.
Предложенный schema fixture/inventory patch3paths/4insertions с2finite admissions
NOT_APPLIED/apply--checkPASS; он не исправляет independent concurrency blocker.
Нового candidate/CI retry после этого результата нет; C0 получает все факты
по CURRENT step5, а не очередной запрос согласовать literal revision строку.

[Evidence](https://chatgpt.com/library?file_id=libfile_92b2e8599598819185bf93e477e17edf&account_id=personal),183822345bytes,
SHA256 **8cec31834917766417d319654cc1044b7b0034ff43c59ed3ccaa3dd0a3244489**;12original CI ZIPs+phase evidence.
Source/tree/diff/commands/cleanup/pins — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).
Receipt docs-only sole child source; PR head остаётся на tested source.
Main,42oldC3/24C2refs,product/migrations/pins/consumer/workflows/dependencies/
architecture прежние. Paid/live/Telegram/VM/deploy/merge=0,
defaultOFF/EVAL_ONLY и ledger150/holds unchanged.
**C0 review / C3 HOLD**; provider runtime ещё не принят целиком,
INTEGRATED/VERIFIED и M4/live этим receipt не объявляются.

## История — C0 current-schema repair assignment d87ccd5e / 2026-11-05

C0 сверил candidate **fd6318344f9a03c9855aa7e470ffb5c34da0e150**,
tree **eee502ca3c896c3415ed00e12779d57f00f438ee**: три дельты соответствуют
выдаче. Подтверждён stale assertion в tests/test_telegram_egress.py:1938:
producer/consumer0016, unit oracle0015. Для candidate нового hosted CI нет.

C3 продолжает от immutable этой выдачи, parent receipt
**98d36d6c9dfda2ea85fef0c1ed2a0ae21c4e7d36** (sole child candidate).
Разрешены четвёртый путь tests/test_telegram_egress.py и однозначные связанные
test-only current0015→0016 исправления из исходного R1 scope.
Повторного согласования каждой строки не требуется; historical assertions,
product guards/pins/миграции/consumer не менять.
Точные пределы — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).

После целевых PASS — FF того же PR43/c3/m4-3-polza-runtime-r1,
expected old head **9a7c186b183f075578e7a3449d34fe7857eb3d82**,
затем штатный fullCI12SUCCESS/1059actualPG/fullfoundation.
Новый PR/unchanged rerun не нужны. Все результаты вернуть C0; целиком
provider runtime ещё не принят. Main/historical refs,live HOLD и ledger прежние.

## История — C3-M4.3-POLZA-RUNTIME-R1 / BLOCKED, bounded repair receipt C3 / 2026-11-05

C3 подготовил3разрешённых source paths /26+/2−:
current producer0015→0016, finite runner admission, positive/forbidden tests.
Source **fd6318344f9a03c9855aa7e470ffb5c34da0e150**,
tree **eee502ca3c896c3415ed00e12779d57f00f438ee**, sole child
assignment **dff2e89abb4a53d7ed113367648eba2b7021cc91**; ancestry сохранена.
[PR43](https://github.com/Elefesys/ai-service-manager/pull/43) OPEN/DRAFT
по-прежнему head9a7c186b: FF/нового branch/PR/CI нет.

Shell syntax/Ruff PASS;51admission+5consumer cases PASS.
**1FAIL**: tests/test_telegram_egress.py:1938 по-прежнему требует
expected_revision0015 при исправленном current producer0016.
Нужная однострочная assertion0015→0016 находится вне текущего3file write-set;
patch готов/apply--checkPASS, **НЕ ПРИМЕНЁН**. Historical0012/0007 checks прежние.

Для нового fd631834 hosted runs0; fullCI/1059actualPG/fullfoundation **NOT_RUN**.
Предыдущий CI41994209024 и original evidence сохранены; их результаты
не объявляются проверкой нового candidate. Consumer/pins/migrations/product/
workflows/dependencies/architecture прежние;33immutable inputs проверены.

[Evidence](https://chatgpt.com/library?file_id=libfile_d3503d5ba488819184f4d412056041de&account_id=personal),3348096bytes,
SHA256 **8e35506ede95b7d03dba53b985c90ed9b50696b992c6edce09249a01c512c165**;
25manifest/26ZIP entries,350sourceblobs exact.
Полный короткий receipt и commands — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).
Receipt — docs-only child candidate, PR head frozen. C3/остальные роли HOLD
до C0 по четвёртому пути tests/test_telegram_egress.py; затем targeted/FF/штатныйCI.
Paid/live/Telegram/VM/deploy/merge=0,defaultOFF/EVAL_ONLY,ledger неизменён.
M4/live и полная приёмка ещё не закрыты.

## История — C0 bounded repair assignment / 2026-11-05

**C0 разрешил продолжить тот же [PR43](https://github.com/Elefesys/ai-service-manager/pull/43).**
Причина CI41994209024 подтверждена по свежим logs/source: current evidence
producer пишет0015, consumer требует0016. Foundation-durable FAILURE,
dependent foundation SKIPPED; итог10SUCCESS/1FAILURE/1SKIPPED.
C3 сохранил код и receipt, работа не потеряна.

Repair source **9a7c186b183f075578e7a3449d34fe7857eb3d82**,
tree **9eaa2e35742c273bcfb1337296f24e2fb15efa26**; receipt
**a300eadfb9fde442fd6c3d0542936b338d3b77fd** — sole child source.
Начать от immutable C0 repair assignment, затем FF той же
`c3/m4-3-polza-runtime-r1` с проверкой expected old head9a7c186b.
Main/исторические refs не менять; нового PR нет.

Добавлен ровно один ранее пропущенный C0 path:
`scripts/test_telegram_egress.sh` (producer0015→0016).
Сопутствующие уже разрешённые пути: `scripts/m4_runtime_db.py`
(finite allowlist) и `tests/test_m4_runtime_db_runner.py`
(positive admission + сохранённый forbidden-path test).
Точные пределы и acceptance — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).
Consumer/verifier/pins/миграции/прочий product code не менять.

Сначала целевые checks, затем штатный полный CI изменённого кандидата.
Требуются12SUCCESS,1059actualPG/all phases и полный foundation;
generic860 пока NOT_REACHED. Эта запись разрешает repair, не принимает
всю provider реализацию. После результата — receipt для C0.
Остальные роли HOLD; paid/live/Telegram/VM/deploy/merge=0,
defaultOFF/EVAL_ONLY и ledger неизменны.

## История — C3-M4.3-POLZA-RUNTIME-R1 / BLOCKED, source REVIEW для C0 / 2026-11-05

C3 реализовал provider runtime в одном [PR43](https://github.com/Elefesys/ai-service-manager/pull/43),
OPEN/DRAFT. Source **9a7c186b183f075578e7a3449d34fe7857eb3d82**,
tree **9eaa2e35742c273bcfb1337296f24e2fb15efa26**; tested merge
**a03a51284eb2bf4451025adf7b63d040429f10d9**, identical tree.
Assignment1332e573/source basedbb2334a/main3cb3764c сохранены в ancestry;
main/42старыхC3/24C2refs неизменны.40source paths,33immutable inputs byte-exact.

Offline **3553PASS+155subtests**,Ruff202/mypy78. Actual hosted stock PG18.6:
**199/199 all-phasesPASS=94M4(66old+28new)+105native**; ещё7nativeoffline PASS.
Все1031старыхliteralPGnodes сохранены, disjoint inventory1059.
Browser54/frontend398PASS; M4SQL414.064/600s,5zero-resource cleanups.
Local PG **NOT_RUN_LOCAL** (Docker/psql/postgres отсутствуют).

[CI41994209024](https://github.com/Elefesys/ai-service-manager/actions/runs/41994209024),
attempt1: **10SUCCESS/1FAILURE/1SKIPPED**. Foundation-durable primary0/cleanup0,
6lifecycles/12assertionsPASS, но consistency gate отвергает producer revision0015
при требуемой0016. **860generic и full foundation core/tail NOT_REACHED**;
INTEGRATED/VERIFIED/fullPG PASS не заявляются.

Нужен один дополнительный C0 path **scripts/test_telegram_egress.sh:517**
(expected_revision0015→0016) и сопряжённый finite runner admission/negative test
в двух уже разрешённых файлах. Точный3hunk patch подготовлен, apply--checkPASS,
**НЕ ПРИМЕНЁН**. Причина остановки — явный write-set C0. Source frozen,
C3/остальные роли HOLD до решения C0; после него repair в том же PR.

Only additive0016/down0015;190functions/49tables/708columns,actual3pins PASS.
0001–0015/architecture/dependencies/workflows immutable. DefaultOFF/EVAL_ONLY,
2POST1READ,finite session,reserves/UNKNOWN/native/no-regeneration/no-resend
сохранены. Старый exact0015 binary требует drain/migrate/start cutover.

[Evidence](https://chatgpt.com/library?file_id=libfile_d54ece1e49e8819187e4c687959677e7&account_id=personal):
**254083145bytes**,SHA256 **77ae068284cc45cba60767c020bc5e89a46153df49f41131b4a134aad0c5a838**;
975manifest/976ZIP entries verified,11latest originalZIP,10×350sourceblobs,
26originalZIP с прежними failures. Full receipt/write-set/results/pins в
[CURRENT HANDOFF](tasks/M4_HANDOFF.md). Receipt отдельный docs-only sole child
source; PR head/ref не передвинут, повторный CI не запускался.

Runbook содержит будущий **10min/4POST/10RUB** synthetic test и plan/enable/disable;
real IDs/review/private secrets и live admission — отдельно.
**Paid/model/catalog/history/Telegram/VM/deploy/merge=0**, ledger unchanged:
confirmed0.37505230/58knownPOST;4unknown held7.585505548;62totalPOST;
remaining142.039442152;reported0.00743079UNSETTLED. M4/live не закрыты.

## История — C0 assignment C3-M4.3-POLZA-RUNTIME-R1 / 2026-11-05

**C3 готовит Polza/GPT-v2 → durable runtime → guarded Telegram в одном новом
PR.** PR42/main3cb3764c уже INTEGRATED/VERIFIED для synthetic LOCAL/TEST;
новая выдача завершает предусмотренный IMPL-004 рабочий путь. Остальные роли HOLD.

Source base **dbb2334a4e9d158cf101fe7e39467928e446b85c**,
tree **1a264d50ef29b82cd85a100c32d2053735edb8cb**; начинать от immutable
C0 assignment commit, содержащего этот CURRENT. Ветка
`c3/m4-3-polza-runtime-r1`; repairs в том же PR. Единственная новая migration
`0016_polza_runtime.py`, revision0016/down0015;0001–0015 неизменяемы.

Точный write-set, критерии и границы — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).
Использовать существующий PolzaAdapter с закрытыми HTTP-транспортами в тестах,
проверить реальную PostgreSQL и согласованный current0016 catalog/readiness.
Сохранить1031 прежних PG case и12 CIjobs; новые кейсы добавить явно.
Не подменять provider/fake, не обходить admission/Outbox; default OFF,
EVAL_ONLY,2calls1READ,UNKNOWN/no-regeneration/no-resend и native control прежние.

Результат: source+CI REVIEW для C0 и короткая процедура plan/enable/disable
для будущего ограниченного теста. Эта выдача не запускает API, Telegram,
ПК/ВМ, deploy или реальные данные. Ledger150/holds без изменений.
На данном шаге пользователь только передаёт immutable HANDOFF в C3.

## История — C3-M4.3-RUNTIME-INTEGRATION-R11 / INTEGRATED, VERIFIED (LOCAL/TEST) / 2026-11-05

**PR42 слит и проверен C0 на main.** C2 durable DB layer и C3 synthetic
application/delivery интегрированы; foundation blocker закрыт. Полный M4/live
pilot не закрыт, все исполнители HOLD до следующей конкретной выдачи.

Accepted main **3cb3764cdd75d4b6de50be9795d079cc2eead9ba**,
tree **52f4e7c5e644e08f32e396bcdfc59d1636ed49e1** — exact R11 candidate.
Ordered merge parents main586240e8 + source3f68b262 подтверждены.
[Post-merge CI41971790237](https://github.com/Elefesys/ai-service-manager/actions/runs/41971790237),
push/main,attempt1: **12/12 SUCCESS**. Unit3529+155subtests,frontend398,browser54.
**1031actualPG PASS =860generic+105native+66M4**, все setup/call/teardown,
без skips/xfails/NOT_REACHED. Полный foundation lifecycle/contracts/wheels/
cleanup PASS; primary0/cleanup0,14backend/10host phases. M4SQL287.669/600s,
4zero cleanups,native105resets. Foundation final zero inventory не экспортирует.

C0 независимо проверил4originalZIP/fresh digest/size/CRC,203extracted files,
4300generic records и3×342sourceblobs. [Evidence](https://chatgpt.com/library?file_id=libfile_61e10b8383f88191a0c89f6dd393b005&account_id=personal);
полные identities/ограничения в [CURRENT HANDOFF](tasks/M4_HANDOFF.md).
Предыдущая приёмка R11 остаётся действующей; новый CI C0 не запускал.
PR41 также отмечен GitHub merged: его head — предок PR42. Отдельного merge
PR41 в main нет; C0 main/исторические execution refs не изменял.

Следующий предусмотренный результат — реальный Polza/GPT-v2 runtime и guarded
Telegram path с отдельной процедурой enable/disable. Это TODO, source write-set
ещё не выдан: сейчас runtime принимает FakeAdapter/FAKE, probe отдельно от worker.
DefaultOFF/2calls1READ,paid/live/Telegram/VM/deploy/realdata HOLD,ledger прежний.
На ПК/ВМ ничего запускать не нужно; эта запись закрывает только LOCAL/TEST scope.

## История — C3-M4.3-RUNTIME-INTEGRATION-R11 / REVIEW, READY_FOR_OWNER_MERGE / 2026-11-05

**C0 acceptance: PR42 готов к merge владельцем.** Foundation blocker закрыт;
synthetic runtime принят в SOURCE+FULL-CI scope. INTEGRATED/VERIFIED — после
фактического merge и штатного push/main CI. M4/live pilot ещё не закрыт.

Принят source **3f68b262bdcd2c7b24c1278158cca1deb7f8fc6f**,
tree **52f4e7c5e644e08f32e396bcdfc59d1636ed49e1**;
receipt19a1d0d0 sole child source/2docs. Tested merge
**b21adb564dc06c6b2282d38e0d30727e79c6dbe4**, тот же tree; parents main
**586240e88c825aa67593af5d72e0bdbb251ed3bb** + source.

[CI41964354651](https://github.com/Elefesys/ai-service-manager/actions/runs/41964354651)
**12/12 SUCCESS**, attempt1. Unit3529+155subtests,frontend398,browser54 PASS.
ActualPG **1031/1031 =860generic+105native+66M4**, все setup/call/teardown.
C0 сверил4300generic records, полные phases,12originalZIP/375files,
11×342sourceblobs,472manifest entries и local XML21/23/674. Полный foundation
lifecycle/contracts/wheels/cleanup PASS; отдельного final zero-resource inventory
в этой lane нет. Все6R10groups закрыты, включая245actual call PASS.

7source paths/140+/62− приняты; product/migrations/pins/guards/architecture прежние.
C0 подтверждает исправление своего имени ai_results→ai_deliveries в test oracles.
Полные основания и границы — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).

Владелец сливает только [PR42](https://github.com/Elefesys/ai-service-manager/pull/42)
через Create a merge commit, сохраняя ancestry; head/main должны совпадать выше.
PR41 не сливать. C3/остальные роли HOLD; docs acceptance не меняет PR42 source.
После merge C0 проверяет main/parents/tree и штатный CI; повторного PR CI нет.
На ПК/ВМ ничего не запускать. DefaultOFF/FAKE/EVAL_ONLY2calls1READ,
paid/live/Telegram/deploy/realdata и ledger unchanged; M4 live task отдельно.

## История — C3-M4.3-RUNTIME-INTEGRATION-R11 / REVIEW, C3 HOLD / 2026-11-05

C3 receipt до C0 review. [PR42](https://github.com/Elefesys/ai-service-manager/pull/42)
OPEN/DRAFT. Один [full CI41964354651](https://github.com/Elefesys/ai-service-manager/actions/runs/41964354651),
synchronize/attempt1: **{'success': 12}**. INTEGRATED/VERIFIED только после
C0 acceptance; owner ничего не запускает, merge выполняет владелец после review.

Base **d18d2c599e19227adcc4f580763a9b4cef83c058**,
tree **3b3f67027ee4efbe2d7b890c38053cae3f59bfe8**.
Source **3f68b262bdcd2c7b24c1278158cca1deb7f8fc6f**,
tree **52f4e7c5e644e08f32e396bcdfc59d1636ed49e1**, sole child assignment.
Tested merge **b21adb564dc06c6b2282d38e0d30727e79c6dbe4**,
то же дерево; parents frozen main586240e8+source.

Ровно7 source paths/140+/62−: optional observe_wait dispatch; explicit3AI-table
TRUNCATE closure; exact table oracle; bounded finally cancel/join в2provenance
functions; readonly10-predicate precondition перед прежним migration lifecycle;
runner/admission identities/write-set. В assignment ai_results — неточное имя:
immutable schema содержит ai_deliveries, оно и использовано. Cleanup уже имел
child→parent order и не менялся;245 consumers/fixedIDs сохранены. Product,
migrations0001–0015,pins/constraints,C2/catalog runners,workflows/infra/архитектура
неизменны;11canonical attachments byte-exact. НовыхPGnodes нет.

До публикации21observer/readiness,23R9/R10causal,4offline task-fault probes PASS;
674testcase+130subtests PASS по completeXML/exit0 (consoleprogress неполон).
Ruff/format195/mypy76 PASS. Development projection11COPY/222files exact.
Local stock PG недоступен: по явному решению C0 этот один fullCI — первый
actualPGrepairvalidation; нового standalone72/capture/targeted нет.
Один expected-SHA FF PR42 из2c35f9c6,force=false. Source frozen с публикации;
после неё repair/pytest/PG/collection/CI reruns не выполнялись.

Full unit **3529PASS+155subtests**, frontend398/browser54.
Generic860: **860call reached/860all-phasesPASS**,
0failed phase records. Full disjoint inventory
860+105+66=1031: **1031actual all-phasesPASS**,
0callNOT_REACHED. Прежние245setup failures:
all calls reached=True, all phases PASS=True.
Сопоставлены все6R10groups; полные facts/ошибки/ограничения в
[CURRENT HANDOFF](tasks/M4_HANDOFF.md) и ci/execution-audit.json.

M4 66/66PASS,SQL234.242964/600s;waiting-AI control и4zero
cleanups PASS. Native105PG+7source/105resets/cleanup PASS. Catalog0015 183functions/
48tables/embedded182/all3pins/security и pinned nonrootPG18.6 подтверждены.
Durable6lifecycles/12assertions,Docker29/6migration shards проверены.
Foundation primary/cleanup **{'cleanup_exit': 0, 'primary_exit': 0}**;
backendNOT_REACHED **[]**, hostNOT_REACHED **[]**.
Отдельный final zero-resource inventory foundation lane не экспортирует.

Этот receipt — sole child source только на R11prep, ровно HANDOFF/TASK_REGISTER.
PR42source3f68b262 frozen;main586240e8,PR41OPEN/DRAFThead9b05e5dd,
40прочихстарыхC3/24C2refs unchanged;prep runs0,newtargeted0,oneCIattempt1.
[M4_C3_R11_evidence_3f68b262.zip](https://chatgpt.com/library?file_id=libfile_0ff56e4501308191bed2b795902a2ae6&account_id=personal):
**171040346bytes**,SHA256 **dcc46fc0b878d84eb5a08f43d706006b66089c3c29898d18f39461e09263c199**;
manifest472/472,ZIP473verified,
12originalZIP/375extractedfiles/11×342sourceblobs/12joblogs.

C3/остальные роли HOLD до C0. DefaultOFF/FAKE/EVAL_ONLY2calls1READ;
paid/live/Telegram/VM/deploy/realdata HOLD. Ledger150 unchanged:
confirmed0.37505230/58knownPOST;4unknownheld7.585505548;62totalPOST;
remaining142.039442152;reported0.00743079UNSETTLED. LOCKED/ADR132/216/217 прежние.

## История — C0 assignment C3-M4.3-RUNTIME-INTEGRATION-R11 / 2026-11-05

Whole-runtime **BLOCKED**; один исполнитель C3, тот же PR42. C0 принял R10 controls:
source2c35f9c6/receipt1f7f3594;targeted72/72,unit3529,M466/66,native105PG+7source,
browser54 PASS. [CI41872808265](https://github.com/Elefesys/ai-service-manager/actions/runs/41872808265)
11 SUCCESS,1 FAIL; source/tested merge a15edee1 exact tree53071670.
Catalog183/48/frozen pins и cleanup independently checked.
Архив967/967,13 original ZIP/519 extracted files,12×342 source blobs проверены C0.

Foundation впервые дошёл до generic860:546PASS,69callFAIL,245setupERROR,
ещё1teardownERROR у уже failed case;315 phase records/314 unique nonpassing cases.
Full1031 disjoint items:717PASS/69callFAIL/245setupERROR,245 bodies NOT_REACHED.
Группы:62 missing optional observer.record;5 TRUNCATE с пропущенными M4 FK children;
provenance task/cleanup failure→245 duplicate-account setups;старый exact table
inventory;0012 material-history downgrade refusal. Точное время task/cleanup и
конкретные history rows не сохранены; полная цепь остаётся гипотезой.
Foundation tail/contracts/wheels NOT_REACHED; evidence guard не ослаблять.

[R11 assignment](tasks/M4_HANDOFF.md): до8 source paths, только test helper/
schema oracle/task lifetime/scoped cleanup/preconditions +runner admission.
Product/migrations/pins/constraints/C2 runner/workflows/architecture immutable.
Не менять245 consumers, fixed IDs или FK ради PASS; preserve task/PID proof,
rollback, material history guard и полный migration lifecycle.

Exact base — SHA текущего C0 assignment, sole child1f7f3594; prep
c3/m4-3-runtime-integration-r11. После causal/offline source checks один FF
существующего PR42 с expected_sha2c35f9c6,force=false, один полный CI.
Новый standalone72/capture/hosted carrier не создаётся: при отсутствии local
stock PG этот CI является первым actual PG repair validation. Это явное решение C0.
Требуются12/12 и actual1031PG с полным foundation tail; при FAIL receipt/C0,
без unchanged rerun. Main586240e8/PR41/старые refs/C2 frozen, остальные роли HOLD.
Default OFF/fake-only2calls1READ;paid/live/VM/real data/ledger прежние.
Owner ничего не запускает; merge только после C0 acceptance.

## История — C3-M4.3-RUNTIME-INTEGRATION-R10 / BLOCKED, C3 HOLD / 2026-11-04

C3 receipt, до C0 review. [PR42](https://github.com/Elefesys/ai-service-manager/pull/42)
OPEN/DRAFT, не слит. Единственный [full CI41872808265](https://github.com/Elefesys/ai-service-manager/actions/runs/41872808265),
synchronize/attempt1: **11 SUCCESS,1 FAIL**. Обе назначенные R10 проверки PASS;
whole-runtime BLOCKED из-за generic PG, не INTEGRATED/VERIFIED. Source frozen
с targeted outcome; после FAIL repair/pytest/PG/collection/CI reruns не делались.

Base **b2106d77d56d1c4384b2a6e4d786891abe9cd481** /
tree **534cb2d2806d8d1059ccdb0ef56ac6f9070e0666**.
Source **2c35f9c613fa4870d957cbf9c5164c2e8adcb933** /
tree **5307167023008cb6eb7e034a30c2986db0c1fbf7**, sole child assignment,
ровно6 allowed paths,329+/71−. Deadline test сохраняет все6 boundaries,
real Agent/Gateway/reservation/finite timeout; expiry после observed blocked
entry, exact DEADLINE/candidateNone/calls0/1/1/2/1/1/reads0/0/1/1/1/0,
реальная cancellation и task cleanup. Waiting-AI использует real ingest,
единственный worker consumer, finite persisted receipt/job/message/conversation
correlation, manual SENT при blocked model, unset-stop cancel/join,one-call,
DEAD/restart-none/no-AI-Outbox. Остальные4 paths — только admission/transition/
trigger. R9 private inputs/14driver cases,product/migrations/pins/архитектура
сохранены;11canonical attachments byte-exact,PG nodes не добавлены.

До publication: **23causal PASS**(6deadline+17R9),11.84s, exact development
filesystem projection11COPY/222files без host pins/.git,hashes/modes unchanged.
Final offline674testcase+130subtests PASS,108.21s;Ruff/format195/mypy76 PASS.
Projection — filesystem proof; hosted unit исполнялся в actual container.
Индивидуальные6deadline stage-time records сохранены local; immutable hosted
unit command не экспортирует JUnit properties.

[Targeted41871574537](https://github.com/Elefesys/ai-service-manager/actions/runs/41871574537),
push/attempt1: **72PASS=35retained+22delivery+9schema+6current-native**,
SQL273.963485354/600s,job334/1500s,all phases/cleanup5zero.
Новый targeted ref создан на assignment без запуска, затем один expected-SHA
FF на source,force=false. Только после PASS — один expected-SHA FF того же
PR42 из42bea690,force=false; нового PR нет.

Tested merge **a15edee1c4e480a225db8fd0eca68c16938ae4fe**,
tree exact source; ordered parents main586240e8+source.
Full unit **3529PASS,155subtestsPASS**,1031deselected,516.08s. M4 **66/66PASS**,
SQL281.057595442/600s,все phases/cleanup4zero. В targeted и CI waiting-AI
receipt/manual SENT/cancellation/terminal facts полностью достигнуты.
Current0015 catalog183functions/48tables/embedded182,all3frozen pins/security/
readiness PASS. Native112PASS(105PG+7source),105resets/cleanup;browser54,
frontend398;foundation-durable6lifecycles/12assertions,Docker29/6migration
shards SUCCESS. Historical migration executor pairing сохранён.

**Foundation generic:**69FAILED,546PASSED,246ERRORS,1010.32s.
860/860items start/case-end;615call reached,245call NOT_REACHED из-за setup.
69callFAIL +245setupERROR +1teardownERROR (overlaps failed call) =315 failed
phase records,314unique cases. Collection/item union860+105+66=1031 exact,
но actual bodies reached786; **717PASS,69callFAIL,245setup-blocked**.
Полный успешный execution union не доказан. Targeted72 не добавляется к CI1031.

Все failures/NOT_REACHED классифицированы в [CURRENT HANDOFF](tasks/M4_HANDOFF.md):

- 62call: optional observer вызывает отсутствующий m4_pg_observation.record;
  timeout/cancellation в2 chains замаскированы тем же AttributeError.
- 5call: transactional TRUNCATE не включает ai_runs→conversation_control_receipts,
  SQLSTATE0A000.
- 1teardown у provenance barrier[connection]:3RestrictViolation в одной
  ExceptionGroup; далее245setup duplicate user_accounts_pkey/23505.
- 1call: старый M0–M3 table allowlist не учитывает3M4 tables.
- 1call: initial migration downgrade отказал по material-history guard0012/55000.

Порядок observerFAIL→cleanupFAIL→duplicate setups подтверждён. Точный момент
завершения pending material task и конкретные retained rows для downgrade
не сохранены; полная причинная связь — гипотеза. R9 generic не достигался,
эти failures впервые наблюдались здесь, не доказаны как regression R10.
NOT_APPLIED C0 proposals: observer contract; explicit schema oracle/isolation;
bounded cancel/join до child→parent cleanup; migration fixture preconditions,
без ослабления material-history guard. Все соответствующие paths вне R10 scope.

Foundation unit/upgrade/repeat-upgrade PASS; generic FAIL; backend downgrade/
reupgrade/contracts/wheel-one/two/compare/hash **NOT_REACHED**;host storage-version/
storage-admin-version/services/http/images **NOT_REACHED**. Secondary
FOUNDATION_EVIDENCE_REFUSED;primary1/cleanup0,source clean. Cleanup removals
logged; независимого final zero-inventory foundation нет.

Этот2-doc receipt — sole child source только на R10 prep;
PR42/targeted source2c35f9c6 frozen. Main586240e8/PR41head9b05e5dd,
38otheroldC3/24C2 refs unchanged;one targeted+one CI,attempt1;prep runs0.
[M4_C3_R10_evidence_2c35f9c6.zip](https://chatgpt.com/library?file_id=libfile_e6d9eb6298c88191a5dff100704df1f7&account_id=personal):
**179502339bytes**,SHA256 **1d6b1780dc5e7a8ea7ab74f69d82abac5602832c99b40744d164d6ff16c9b69d**,
ZIP968/manifest967verified;13originalZIP/519extractedfiles,
12hostedsourcearchives×342Gitblobs/modes;13fulljoblogs,all315failures,
phase/case matrix/localchecks/audits/report. Archive saved before receipt.

C3/other roles HOLD;owner ничего не запускает,merge только после C0 acceptance.
DefaultOFF/FAKE/EVAL_ONLY2calls1READ;paid/live/Telegram/VM/deploy/realdata HOLD.
Ledger150 unchanged:confirmed0.37505230/58knownPOST;4unknownheld7.585505548;
62totalPOST;remaining142.039442152;reported0.00743079UNSETTLED.
LOCKED/ADR132/216/217 сохранены.

## История — C0 assignment C3-M4.3-RUNTIME-INTEGRATION-R10 / 2026-11-04

Whole-runtime **BLOCKED**, единственный исполнитель C3. R9 source42bea690 /
receiptcca60b7c проверены C0; прежние15 R8 unit failures устранены.
[CI41855233147](https://github.com/Elefesys/ai-service-manager/actions/runs/41855233147):
10 SUCCESS,2 FAIL. Foundation3528PASS/1FAIL (Agent model_call requests0 вместо1);
M465PASS/1FAIL (waiting-AI ingress helper claim не совпал). Exact timeout stage
и actual ingress claim неизвестны; scheduling/race hypotheses не доказаны.
Generic860 и foundation tail NOT_REACHED; actual PG170PASS/1FAIL из1031.
Catalog183/48/frozen pins/readiness PASS; M4 cleanup4zero.
C0 сверил manifest803/803,12 original ZIP/374 extracted files,11 source archives,
fresh failed logs, source/receipt/tested merge и полный collection union.

[R10 assignment](tasks/M4_HANDOFF.md) разрешает только test controls: real finite
deadline после observed boundary во всех6 cases и ingress через один работающий
worker с сохранением manual/cancellation/terminal assertions. Product/migrations/
pins/общие native fixtures immutable; новый scope/PG nodes не добавляются.
Exact base — SHA текущего C0 assignment, sole child cca60b7c; prep
c3/m4-3-runtime-integration-r10. Source write-set6paths +2receipt docs в HANDOFF.

После6+17 causal/offline checks — один72-case targeted stock-PG validation
изменяемого PG test; без нового capture. После PASS — один expected-sha
fast-forward **существующего PR42** с head42bea690,force=false и один full CI.
Новый PR не создавать. Требуются12/12 gates и actual1031PG/full foundation tail
на одном tested merge. Unexpected FAIL→receipt/C0, без unchanged rerun.
Main586240e8/PR41/старые R1–R9 prep/execution/C2 refs frozen, остальные роли HOLD.
Default OFF/fake-only2calls1READ; paid/live/Telegram/VM/real data HOLD.
Owner ничего не запускает; merge после C0 acceptance. Ledger150 unchanged.

## История — C3-M4.3-RUNTIME-INTEGRATION-R9 / BLOCKED, C3 HOLD / 2026-11-04

C3 receipt, до C0 review. [PR42](https://github.com/Elefesys/ai-service-manager/pull/42)
OPEN/DRAFT,не слит;[единственный full CI41855233147](https://github.com/Elefesys/ai-service-manager/actions/runs/41855233147)
synchronize/attempt1: **10 SUCCESS,2 FAIL**. Whole-runtime не INTEGRATED/VERIFIED.
После первого FAIL source frozen;repair/pytest/PG/collection/CI reruns не делались.

Base **bd4cf70a255d65c1f327ef0ded17e4e6940fa4e7**/treea2937894;
source **42bea6905b6f67ebbdba6a0a8c69d8b8fdba8bce**/
tree **a0a1c2e9f94e44f008fdba3157d5f7a33f084223**,sole child assignment,
ровно3 allowed paths(2 unit test modules+runner identity/write-set),166+/38−.
Private synthetic driver inputs/Git/cwd сохраняют14cases/outcome assertions;
real in-call timeout истекает после reservation+entry,cancellation/completion
UNKNOWN-CANCELLED/STOP once/tasks checked. Pre-call/UNKNOWN output сохранены.
Все backend/worker/migrations/pins/PG modules/catalog/workflows/infra/arch immutable.

До publication: **causal17 PASS** в exact development filesystem projection
11COPY/222files без host pins/.git;inventory unchanged;private fixture inputs.
Final offline546cases+130subtests/Ruff/format195/mypy76 PASS. Projection только
filesystem proof;hosted unit в actual development container. Прежние15 R8
unit failures отсутствуют. Два новых offline admission negatives,PG nodes0new.
C0-authorized one expected-sha FF того же PR42;accepted R8 targeted72 не повторялся,
новых standalone PG/capture/targeted refs нет.

Tested merge **ca3d5a90a7657f07a9643ae679d7f12d364cd794**,tree exact source,
ordered parents frozen main586240e8+source. M4 **65PASS/1FAIL**,все66cases
setup/call/teardown complete;SQL312.414719649/600s;cleanup4zero;catalog183/48/embedded182/all3pins/
readiness PASS. Failed waiting-AI/manual-progress PG case:incoming→claim_job
assertion CLAIMED/exact id;actual response/status/claimant unknown. Worker/helper
claim competition — hypothesis. Manual command/SENT/post-finally terminal
assertions NOT_REACHED;setup/teardown and finally join/cancellation completed.

Foundation unit **3528PASS/1FAIL**,155subtestsPASS,1031deselected,437.81s.
Only fail:`test_m4_agent.py::test_one_deadline_covers_authority_read_model_and_candidate[model_call]`:
requests0 instead1;reason in DEADLINE/TIMEOUT,candidate=None assertion PASS;
exact reason/stage/time/reservation unknown,100ms pre-entry expiry hypothesis.
Ruff/format/mypy PASS. Secondary FOUNDATION_EVIDENCE_REFUSED;journals primary1/
cleanup0. Generic860,upgrade/repeat/downgrade/reupgrade/contracts/wheels and
foundation host storage/services/http/images tail NOT_REACHED. Source clean;
cleanup exit0/removals logged,no independent final zero-resource inventory.

Native112PASS(105PG retained0013+7source),105reset/cleanup;browser54;
foundation-durable/Docker29/6migration shards SUCCESS;frontend398PASS.
Collection union860+105+66=1031 exact/disjoint. Actual PG completed171,
**PASS170/FAIL1/NOT_REACHED860**,complete execution union not proven.
Все nodeids/frames/unknowns/NOT_REACHED и2 NOT_APPLIED proposals C0 —
[CURRENT HANDOFF](tasks/M4_HANDOFF.md). Оба failed test modules вне R9 write-set;
новая правка только по следующей выдаче C0.

Этот2-doc receipt — sole child source только R9 prep;PR-source frozen.
Main/PR41/37other oldC3/24C2 unchanged;R8 targeted/prep frozen;one CI attempt1,
prep runs0. [Evidence804files](https://chatgpt.com/library?file_id=libfile_5937f7d972bc8191b2d6b3da5bab6a56&account_id=personal):
169487524bytes/SHA256 **90594b41c559f3c54921851279c18e63f9673de4c9767d708a212375a3881471**,manifest803/803.
12originalZIP/freshdigests/CRC/extracted exact;11sourcearchives×342Gitblobs/modes;
12fulljoblogs,local17/offlineproofs,all audits/report saved. C3/other roles HOLD;
owner nothing to run,merge only after C0 acceptance. DefaultOFF/FAKE/EVAL_ONLY
2calls1READ;paid/live/Telegram/VM/deploy/realdata HOLD;shared150ledger unchanged;
LOCKED/ADR132/216/217 preserved.

## История — C0 assignment C3-M4.3-RUNTIME-INTEGRATION-R9 / 2026-11-04

C0 проверил source **45f46da00d59cadf90fe2590548e5e3b3cb20f53** / treea0726c53,
receipt **8544097fbf73e3300f0faf3df79e3f77e78d0a9f** / tree03451a17.
R8 targeted41836791831: **72 PASS**,0FAIL/ERROR/SKIP; schema fixture/matrix/
named old-CHECK23514/rollback приняты в SOURCE+TARGETED scope. Catalog183/48,
frozen pins/readiness/rights/replay/native6/cleanup5zero подтверждены C0.

PR42/full CI41838277597,attempt1: **11 SUCCESS,1 FAIL**. Tested mergee037e458
с source-exact tree; runtime66/native112/browser54 PASS. Foundation unit3512 PASS/
15 FAIL:14 missing infra/images.lock.env в двух test families и1 in-call timeout
без observed entry. Точная старая timeout причина UNKNOWN; 0.05s race — гипотеза.
FOUNDATION_EVIDENCE_REFUSED — secondary; generic860 и tail NOT_REACHED.
Collection860+105+66=1031 exact/disjoint; actual full-CI PG PASS171/1031.
Whole-runtime **BLOCKED**, не INTEGRATED/VERIFIED.

C0 сверил archive971 entries,12 CI ZIP/fresh digests/extracted bytes,
targeted ZIP,11 source archives×342 Git blobs и fresh foundation log.
Единственный исполнитель C3 исправляет только isolated test inputs и управляемый
in-call timeout; backend/migrations/pins/PG tests/workflows/infra immutable.
Exact base — SHA этого C0 assignment, sole child receipt8544097f/5 docs;
branch **c0/m4-3-runtime-integration-r9**,prep **c3/m4-3-runtime-integration-r9**.
Write-set/17-case development-filesystem check/критерии — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).

R8 targeted72 принят; нового standalone PG/capture нет. После causal/offline PASS
C0 разрешает один expected-sha fast-forward **того же PR42** из source45f46da0,
без force; один full CI12gates с actual complete PG union1031.
Это явное исключение прежнего PR-source HOLD; остальные R1–R8/C2 refs frozen.
FAIL→receipt/C0 без unchanged rerun; main586240e8/PR41 frozen.
PR42 не сливать до C0 acceptance. Default OFF/fake-only2calls1READ;
paid/live/Telegram/VM/deploy/real data HOLD, ledger прежний. Owner ничего не запускает.

## История — C3-M4.3-RUNTIME-INTEGRATION-R8 / BLOCKED, C3 HOLD / 2026-11-04

C3 receipt, до C0 review. Targeted **72 PASS,0FAIL/ERROR/SKIP**;
[новый Draft PR42](https://github.com/Elefesys/ai-service-manager/pull/42),
[full CI41838277597](https://github.com/Elefesys/ai-service-manager/actions/runs/41838277597)
**11 SUCCESS,1 FAIL**,attempt1. Whole-runtime не INTEGRATED/VERIFIED.
После FAIL source/execution/PR-source frozen;repair/rerun не выполнялись.

Base **c7ee300ae4182152eb9c8636d2f958da087113f2**/treea978f014;
source **45f46da00d59cadf90fe2590548e5e3b3cb20f53**/
tree **a0726c53ca12fa228002a70a1d8c37372708de9f**,sole child base,5 allowed paths.
R8 исправляет только schema guarded fixture и exact admission/transition/trigger;
реальный legacy TEST worker ai=None,accepted receipt/send/Outbox/no-AI-enrollment.
Positive AI worker/72nodes/negative matrix unchanged;migrations/backend/pins frozen.
Final offline544testcase+130subtests/causal13/Ruff/format195/mypy76 PASS.

[Targeted41836791831](https://github.com/Elefesys/ai-service-manager/actions/runs/41836791831),
push/attempt1/job126597664677:retained35+delivery22+schema9+native6 PASS;
все phases reached,missing/unknown/invalid/overflow0. Matrix4×8,generation/version
0/-1,exact old-CHECK23514/named constraint,rollback snapshot PASS. Оба Telegram
rights outcomes/replay,UNKNOWN/downgrade/native6 PASS. Catalog183/48/frozenpins/
valid=true/readiness PASS;actual bytes exactR7. SQL344.977861991/600s,job411/1500s;
cleanup5/5 zero owned resources. Targeted evidence accepted только после C0 review.

PR42 head=source;tested merge **e037e458fc9dafc2f31a7b1fce8851e3035af7ba**,
same tree,parents main586240e8+source. CI M4 runtime66PASS/cleanup4zero;
native112PASS(105PG retained0013+7source)/105reset/cleanup;browser54PASS;
frontend398PASS;durable/Docker29/6migration shards SUCCESS.
Foundation unit3512PASS,15FAIL,155subtestsPASS,1031deselected,488.21s:
**14 missing infra/images.lock.env**(9wrapper+5constructed,development image
omits input;intended assertions NOT_REACHED);**1 in_call_timeout entered=False**
(commit absent/STOP once;actual early STOP cause/timing/reservation unknown,
0.05s timing sensitivity только hypothesis). Evidence step FOUNDATION_EVIDENCE_REFUSED;
cleanup exit0,но final zero-inventory не записан. Все15nodeids/causes/missingfacts
и NOT_APPLIED proposals C0 — [CURRENT HANDOFF](tasks/M4_HANDOFF.md)/REPORT.
Generic860,upgrade/repeat/downgrade/reupgrade/contracts/wheels и foundation
storage-version/services/http/images tail NOT_REACHED. Collection union complete
и disjoint860+105+66=1031;actual PG union171PASS/1031,complete execution не доказан.

Этот2-doc receipt — sole child source только prep;execution/PR-source frozen.
Main586240e8,PR41 OPEN/DRAFT/head9b05e5dd,35priorC3/24C2 refs unchanged;
1targeted+1newDraftPR/fullCI/attempt1,prep runs0. [Evidence972files](https://chatgpt.com/library?file_id=libfile_04ece47ad364819183ec44842b2df348&account_id=personal):
203237133bytes/SHA256c99d810f8d79ca7c2c722914346a9a11259dafdd843d26543aa4fa398889cb04,
manifest971/971;targeted original13326003032/4020373bytes/manifest142/142;
12originalCI ZIP/logs/digests/342source blobs+modes verified. C3/другие роли HOLD,
новая правка требует следующей выдачи C0;merge владелец после acceptance.
Default OFF/FAKE/EVAL_ONLY2calls1READ;paid/live/Telegram/VM/deploy/realdata HOLD;
owner ничего не запускает;shared150 ledger unchanged;LOCKED/ADR132/216/217 preserved.

## История — C0 assignment C3-M4.3-RUNTIME-INTEGRATION-R8 / 2026-11-04

C0 независимо проверил R7 source **05c2e52ffcd7349f502f864d6d863dfde50fca22** /
treefea51e60 и receipt **e32263e925ea646a670c2267aa7ce324f40f7647** / treebb249385.
[Run41828733275](https://github.com/Elefesys/ai-service-manager/actions/runs/41828733275),
attempt1: **71 PASS,1 FAIL**,0ERROR/SKIP; все прежние70 PASS, все72 call phases
достигнуты. Catalog183/48/current pins/valid=true/readiness и cleanup5/5 PASS.
C0 сверил manifests535/142,342 Git blobs/modes, fresh log и actual catalog;
final offline539testcase+130subtests/causal9/Ruff/format/mypy PASS.

Reversible CHECK и Telegram outcomes приняты в SOURCE+TARGETED scope:
rights true observe1/send1→SENT, false observe1/send0→FAILED; model1, один intent,
restart/replay0 новых calls/sends. Native6, UNKNOWN reserve/timeout, stale/foreign
guards и downgrade/re-upgrade PASS. Whole-runtime **BLOCKED**, full CI NOT_REACHED.

Единственный FAIL — подготовка нового schema test: AI-enabled worker направляет
GUARDED_TEXT в ai.enqueue, SEND_GUARDED_TEXT lookup пуст. Actual старый enqueue
result неизвестен; PG matrix/old CHECK control NOT_REACHED. R8 исправляет только
эту fixture через существующий TEST worker без AI и проверяет receipt/Outbox.
AI positive путь,72 nodeids,negative assertions, migrations/backend/pins immutable.

Exact base — SHA этого C0 assignment, sole child receipt e32263e9/5 docs;
branch **c0/m4-3-runtime-integration-r8**. Единственный исполнитель C3; exact
write-set/refs/критерии — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).
После offline checks один targeted preflight+72 scenarios,≤600s SQL/tests/
≤25min job; после PASS один новый Draft PR/full CI12gates. FAIL→freeze/receipt/C0,
без unchanged rerun. Main586240e8,PR41 OPEN/DRAFT/head9b05e5dd,R1–R7/C2 refs frozen.
Остальные роли HOLD; default OFF/fake-only2calls1READ; paid/live/Telegram/VM/
deploy/real data HOLD; ledger прежний. Owner ничего не запускает.

## История — C3-M4.3-RUNTIME-INTEGRATION-R7 / BLOCKED, C3 HOLD / 2026-11-04

C3 receipt, до C0 review. Один targeted
[run41828733275](https://github.com/Elefesys/ai-service-manager/actions/runs/41828733275),
push/attempt1/job126570094374: **71 PASS,1 FAIL,0 ERROR,0 SKIP**. Все прежние70
scenarios PASS; retained35,delivery22,schema8/9,native6. Все72 call phases reached,
missing/unknown inventory=0; complete=true означает coverage, whole-runtime BLOCKED.

Base **21e8b4b61ceabb9c26688907ba27a974a7694eb5**/tree943013d2;
source **05c2e52ffcd7349f502f864d6d863dfde50fca22**/
tree **fea51e60e16bf1e09fe54844f92d485952d581bd**,sole child base,10 allowed paths.
Один reversible unmerged0015 probe CHECK/current pins,R7 evidence/inventory и2new
PG nodes.0001–0014/остальные182 functions/worker/architecture/infra/C2 unchanged;
только fresh disposable TEST DB по C0 exception,retained/applied DB не менялись.
Final offline539 testcase PASS+130subtests;Ruff/format195/mypy76 PASS;causal9 PASS.

Stock0015 catalog183/48,actual pins/valid=true/readiness PASS; prediction bytes exact.
Оба Telegram rights outcomes PASS:True observe1/send1→SENT,False observe1/send0→FAILED;
model1,one intent,restart/replay fresh adapter0calls/HTTP counts unchanged. Synthetic
transport only. Новый stale/foreign probe guard case,UNKNOWN metering,in-call timeout,
cancellation/manual progress,native6/reset6/identity6 PASS. Unused downgrade restores
old3 probe CHECKs/re-upgrade exact;durable downgrade guard/drift6 PASS.

Единственный FAIL — новая schema fixture `test_probe_check_shape_and_old_ai_rejection_on_real_jobs`:
NoResultFound line169 при SEND_GUARDED_TEXT lookup после найденного GUARDED_TEXT job.
Static cause: C3 использовал AI-enabled worker,который перехватывает этот step в
ai.enqueue до legacy consumer. Enqueue result/final source status не записаны.
CHECK matrix/positive generation-version controls/old CHECK exact23514/rollback
NOT_REACHED. Предложение NOT_APPLIED: AI-disabled TEST worker только для guarded
fixture,assert receipt/send job до matrix;остальной source/72nodes/pins сохранить.
Новая bounded выдача — решение C0;после FAIL source repair/pytest/PG/CI/collection нет.

SQL/tests326.571089357/600s,job393/1500s;cleanup5/5 PASS,zero owned resources.
Этот2-doc receipt — sole child source только prep;execution frozen source,PR-source
остаётся base. New PR head/tested merge/12 CI gates NOT_REACHED. Main586240e8,
PR41 OPEN/DRAFT/head9b05e5dd,32 prior C3/24 C2 refs unchanged;нового PR/merge нет.
[Evidence536files](https://chatgpt.com/library?file_id=libfile_12ca72142ed48191b81f229caea67c37&account_id=personal):
37961117bytes/SHA256ab9db2b0450acee1534b4d9440069514f56d6a440db691ad29431914e09df1d7,
manifest535/535;original artifact13322891091/4015970bytes/manifest142/142;
342source blobs/modes verified. Exact source/write-set/pins/failure/missing facts —
[CURRENT HANDOFF](tasks/M4_HANDOFF.md). C3/другие роли HOLD;default OFF/fake-only
2calls1READ;paid/live/Telegram/VM/deploy/real data HOLD;shared150 ledger unchanged.
На ПК owner ничего не запускается;whole-runtime не INTEGRATED/VERIFIED.

## История — C0 assignment C3-M4.3-RUNTIME-INTEGRATION-R7 / 2026-11-04

C0 проверил R6 source **d2f8f9f5cc19508405d4b482e6d0cb7485fd621c**/tree4270844d
и receipt **15bfbd76e9866aca18e3586f1ee129ceacaad3f5**/tree7c97f5a6.
Run41819113103/attempt1:68 PASS,2 FAIL,0ERROR/SKIP; все70 business call phases
достигнуты. Native6, UNKNOWN metering/reserve/replay, in-call timeout и прежние
cancellation/manual progress приняты в SOURCE+TARGETED scope. Whole-runtime
**BLOCKED**. Catalog183/48/valid=true/pins/readiness и cleanup5/5 PASS.
C0 сверил manifests523/142,342source blobs, fresh log, final535testcase+130subtests
и causal16 PASS; самостоятельно пересчитал actual catalog.

Оба Telegram rights cases выбрали reply/Outbox, затем упали23514. Source/catalog
доказывают конфликт: telegram_worker_probe принимает SEND_AI_TEXT, CHECK разрешает
non-NULL probe только SEND_MANUAL_TEXT. Actual constraint name/HTTP count не
сохранены; прежний23514 не переименован в доказанный named constraint failure.

**R7:** C0 явно разрешил один reversible CHECK repair unmerged0015 только в fresh
owned disposable TEST DB;0001–0014/retained DB immutable. All-null/all-present,
manual/guarded/currentness/tenant/send guards сохраняются. Обновить только current
verifier/nonfunction/body/full pins; C0 candidate derivation NOT_PG_TESTED приведена
в [CURRENT HANDOFF](tasks/M4_HANDOFF.md). Единственный исполнитель C3; другие HOLD.

Exact base — SHA этого C0 assignment, sole child receipt15bfbd76/5 docs;
branch **c0/m4-3-runtime-integration-r7**. Write-set/refs/проверки — CURRENT HANDOFF.
После causal offline checks один targeted preflight+70 прежних scenarios и≤2
необходимых новых CHECK cases,≤600s SQL/tests/≤25min job. После PASS один новый
Draft PR/full CI12gates. Unexpected FAIL → freeze/receipt/C0, без unchanged rerun.
Main586240e8,PR41 OPEN/DRAFT/head9b05e5dd,R1–R6/C2 refs frozen. AI default OFF,
fake-only2calls1READ; paid/live/Telegram/VM/deploy/real data HOLD, ledger unchanged.
На ПК owner ничего не запускается; merge только после C0 acceptance.

## История — C3 R6 receipt / BLOCKED, C3 HOLD / 2026-11-04

C3 receipt, до C0 review. Один targeted
[run41819113103](https://github.com/Elefesys/ai-service-manager/actions/runs/41819113103),
push/attempt1/job126537463640 **FAIL:68 PASS,2 FAIL,0 ERROR,0 SKIP**.
Retained35 PASS; delivery19/21 PASS; schema8 PASS; current-native6 business PASS.
Все70 call phases reached; missing/not_reached/missing_call_phases=0;
complete=true относится к coverage, whole-runtime не INTEGRATED/VERIFIED.

Base **1e5dc3cfbbaac00af23bec84df64da8a6041be93**/tree22be2116;
source **d2f8f9f5cc19508405d4b482e6d0cb7485fd621c**/
tree **4270844dfc8c92cf6906d8ca4c09f61b78420cea**, sole child base,6 allowed paths.
Fresh trusted observation, UNKNOWN-metering/in-call-timeout oracles, read-only
native identity/binding/source proof, bounded operands/missing-call accounting.
Backend/migrations/pins/architecture/retained-schema-native PG modules unchanged.
Offline causal16 PASS; final535 testcase PASS+130subtests; Ruff/format195/mypy76 PASS.

Stock0015 catalog183functions/48tables/valid=true/pins/readiness PASS;
native6 reset guards +6 identity-at-use proofs и actual business assertions PASS.
UNKNOWN metering/result/reserve/replay и real in-call deadline/no-result/replay PASS.
Expired-observation negative пройден до последующего FAIL содержащего True case.
SQL/tests304.897408928/600s,job394/1500s;cleanup5/5 PASS/zero owned resources.

Оба Telegram rights cases: reply/1call/SUCCEEDED/Outbox подтверждены; затем
IntegrityError/23514. Installed probe допускает SEND_AI_TEXT, table CHECK
`messaging_jobs_telegram_probe_check` допускает non-NULL probe только manual.
Конфликт catalog/source доказан; named constraint actual exception не сохранён,
атрибуция23514 — static inference. SEND/request sequence/SENT-or-FAILED
assertions NOT_REACHED; actual HTTP count неизвестен. Нужен bounded C0/C2 DDL
scope/migration strategy с согласованными catalog/pins; **не применено** в R6.

Source/execution frozen; этот2-doc receipt — sole child source только prep.
PR-source остаётся base; new PR head/tested merge/all12 CI gates NOT_REACHED.
Main586240e8,PR41 OPEN/DRAFT/head9b05e5dd,R1–R5/C2 refs unchanged,нового PR нет.
[Evidence524files](https://chatgpt.com/library?file_id=libfile_6abc471924c881919dd36da111861831&account_id=personal):
37064460bytes/SHA25632461a24312de3fec06f8d8e007f3520d48db5995a23d14b44374b5a2e5ea208,
manifest523/523;original artifact13315798489/4001876bytes/manifest142/142,
342source blobs/modes verified. Exact failures/missing/proposal/pins —
[CURRENT HANDOFF](tasks/M4_HANDOFF.md). C3/другие роли HOLD;default OFF/fake-only
2calls1READ;paid/live/Telegram/VM/deploy/real data HOLD;shared150 ledger unchanged.
Owner ничего не запускает. Следующее решение — C0; LOCKED решения сохранены.

## История — C0 assignment C3 R6 / IN_PROGRESS / 2026-11-04

C0 проверил R5 source **1bca972cebbffbf226a62f63c7c58001b46fbc70**/treece030705
и receipt **34ecabaf00b6cb76134673d79c8b65cc8d4bff31**/tree675ef855.
Run41811079733/attempt1:60 PASS,4 FAIL,6 setup ERROR. Corrected stock0015/catalog
183functions/48tables/valid=true/pins/readiness **VERIFIED в targeted PG scope**;
actual cancellation и inbound/manual progress PASS. Whole-runtime **BLOCKED**.
Source/admission/cleanup5/5 PASS; C0 сверил manifests560/141,342 blobs, fresh log,
independent catalog и final offline643 testcase PASS+130subtests.

R6 — одна узкая задача C3: fresh Telegram observation в fixture; corrected oracle
для valid OUTPUT/UNKNOWN metering с held reserve и без regeneration; causal
in-call timeout вместо недоказанного0.2s pre-call ожидания; read-only exact source
identity в guarded M4 current-native carrier. Git historical cause неизвестна.
Никакого изменения product/SQL/guards; original native6 business phases ещё
NOT_REACHED. Missing call phases и отдельные assertion operands сохраняются.

Exact base — SHA этого C0 assignment, sole child receipt34ecabaf/5 docs;
branch **c0/m4-3-runtime-integration-r6**. Prep/PR/execution refs, write-set и
подробные критерии — [CURRENT HANDOFF](tasks/M4_HANDOFF.md). После causal offline
PASS один targeted stock preflight+64 M4+6 native,≤600s SQL/tests/≤25min job.
Только после targeted PASS один новый Draft PR/full CI12gates; при FAIL freeze,
receipt и возврат C0, без source repair/unchanged rerun после outcome.
Main586240e8, PR41 OPEN/DRAFT/head9b05e5dd,R1–R5/C2 refs frozen; другие роли HOLD.
Default OFF/fake-only2calls1READ; paid/live/Telegram/VM/deploy/real data HOLD,
ledger unchanged; owner ничего не запускает, LOCKED решения сохранены.

## История — C3 R5 receipt / BLOCKED, C3 HOLD / 2026-11-04

C3 receipt, до C0 review. Один targeted
[run41811079733](https://github.com/Elefesys/ai-service-manager/actions/runs/41811079733),
push/attempt1/job126510186471 **FAIL**:70 collected,60 PASS,4 FAIL,6 setup ERROR,
0SKIP. Retained35 PASS; delivery17/21 PASS; schema8 PASS; current-native6 setup
errors, все6 business call phases NOT_REACHED. Whole-runtime не INTEGRATED/VERIFIED.

Base **d0d1ff7643f1b2a02ab69c845da08ec99b77f9b2**/tree3ab2a3cd;
source **1bca972cebbffbf226a62f63c7c58001b46fbc70**/
tree **ce030705ff7ee2964c693d3aea23927b8832cf26**, sole child base,6 allowed paths.
Разведены phase/payload files, полная planned/actual/missing accounting,
bounded failure location и browser recursive export. Product/PG cases/pins/
architecture не менялись. Final offline643 PASS+130subtests; Ruff/format/mypy
PASS; реальные phase/subprocess regression и9 wrapper smokes сохранены.

Corrected stock0015 PG18.6: independent catalog183functions/48tables,
embedded182others/48columns, declared valid=true, exact body/full pins и
RuntimeDatabase.check **PASS**. Source/event admission/cleanliness PASS;
SQL/tests292.583837021/600s,job359/1500s; cleanup5/5 PASS/zero owned resources.
Actual cancellation/inbound/manual progress, reply/handoff/no_reply,
selected-commit replay и DISPATCHING recovery PASS.

Отказы:2 Telegram cases line438 selected_kind!=reply;2 unknown_cost/timeout
cases line520 conjunction selected_kind/call-count failed, operand неизвестен;
6 native setup CalledProcessError в `git read-tree HEAD` line62. Git stderr/
returncode и internal delivery causes отсутствуют; точная причина не выдумана.
Все6 before-reset source/server guards PASS, но native0015/business checks
не достигнуты. Original missing=0 относится к lifecycle, complete=false;
derived audit отдельно указывает6 missing call phases и later assertions.

По STOP правилу source/execution frozen; только этот docs-only sole-child
receipt на prep c3/m4-3-runtime-integration-r5. PR-source остаётся на base.
Source repair/rerun/new capture/new Draft PR/full CI/merge после FAIL нет;
new PR head/tested merge/all12 CI gates NOT_REACHED. Main586240e8,
PR41 OPEN/DRAFT/head9b05e5dd, R1–R4/C2 refs unchanged. Далее bounded решение C0.

[Evidence561files](https://chatgpt.com/library?file_id=libfile_d589ef0f7aac81918f9a80591ce0cfb7&account_id=personal):
36943258bytes/SHA256a21819f6f55e79109c20ae19cc5120b82ba2152e0fc33b486c0254a7644368a7,
manifest560/560; original artifact13313285236/3989475bytes/manifest141/141,
342source blobs/modes verified. Exact pins/all failures/missing/proposed next
scope — [CURRENT HANDOFF](tasks/M4_HANDOFF.md). C3/другие роли HOLD;
default OFF/fake-only2calls1READ; paid/live/Telegram/VM/deploy/real data HOLD;
shared150 ledger unchanged, owner ничего не запускает, LOCKED решения сохранены.

## История — C0 assignment C3 R5 / 2026-11-04

C0 проверил R4 source **cbc2b2bb044f5eb8d84c4215c5e04bb9806bd139**/tree16282307
и receipt **3963fabf9ad9e2be91bfb01624fd7dcec5869a79**/treebadaf21b.
Exact verifier-row/pins repair принят в SOURCE scope; corrected PG ещё NOT_TESTED.
Run41803776341/attempt1: admission/build/collection PASS, phase report перезаписал
native inventory, KeyError до PG. Source clean/owned cleanup PASS. C0 сверил
fresh metadata/log, ZIP/manifests63/22/source342 и final694 PASS+130subtests.
Original summary потерял6 native cases; всего70 NOT_REACHED. Аналогичные
owner/readiness collisions подтверждены только статически. Whole-runtime BLOCKED.

**Одна задача C3 R5:** исправить разделение phase/payload paths, полную missing
accounting и bounded failure location; доказать repair через настоящий phase/
subprocess/consumer offline. Учесть browser export при смене layout. После
offline PASS один targeted PG run: corrected stock/readiness,64 M4 +6 native;
после targeted PASS один новый Draft PR/full CI12gates. Никакого отдельного capture.

Exact base — полный SHA этого C0 assignment, sole child receipt3963fabf,
branch **c0/m4-3-runtime-integration-r5**. Prep/PR/execution refs, узкий write-set,
≤600s SQL/tests /≤25min job и STOP/receipt правила — в
[CURRENT HANDOFF](tasks/M4_HANDOFF.md). Migrations/foundation/business runtime
и PG cases в R5 immutable; accepted main586240e8, PR41/R1–R4/C2 refs frozen.
PR41 OPEN/DRAFT, не сливать. Другие роли HOLD; default OFF/fake-only;
paid/live/VM/deploy/real data HOLD, ledger unchanged, owner ничего не запускает.

## История — C3 R4 receipt / BLOCKED, C3 HOLD / 2026-11-04

C3 receipt, до C0 review. Единственный targeted run
[41803776341](https://github.com/Elefesys/ai-service-manager/actions/runs/41803776341),
push/attempt1/job126485682131 **FAIL** до PostgreSQL: phase report перезаписал
current-native inventory JSON; следующий lookup дал KeyError/OPERATION_FAILED.
Это ошибка C3 runner. По STOP правилу нет source repair после outcome/rerun,
нового capture/Draft PR/full CI; whole-runtime не INTEGRATED/VERIFIED.

Base **c8f85533f8dee96ea7ef0e8f0831ae9e5f3a3783**/tree37d9f197;
source **cbc2b2bb044f5eb8d84c4215c5e04bb9806bd139**/
tree **162823070a847eacc5602cb3010b16369a3ea018**, sole child base,12 allowed paths.
Этот docs-only receipt — sole child source на prep c3/m4-3-runtime-integration-r4;
execution frozen на source; PR-source остаётся на assignment. Main586240e8,
R1–R3/C2 refs и OPEN DRAFT PR41/head9b05e5dd unchanged; merge не выполнялся.

Исправлена ровно expected-row signature0015, historical hash/self-security
сохранены; source invariant182other/48columns PASS, body/full pins согласованы
с C0 stock derivation, но оба **CANDIDATE_NOT_PG_TESTED**. Final-source offline
**694 PASS +130 subtests**, Ruff/format/mypy PASS; ранние2 harness failures и
их pre-publication исправление отдельно сохранены, не скрыты final результатом.
Event/source admission PASS, exact before/sole parent=base; actual base_ref str
refs/heads/c3/m4-3-runtime-integration-r4. Build/64M4+6native collection exit0;
SQL/tests0.0/600s, actual PG0. Cleanup PASS/zero owned resources/source clean.

Все70 PG cases, corrected catalog/readiness, lifecycle/cancel/manual/recovery,
current-native6 guards и12 new full-CI gates NOT_REACHED. Original summary
считает лишь64:6native не добавлены после раннего отказа. Audit сохраняет
original и отдельно перечисляет70. Та же output collision найдена статически
у native-owner/readiness, эти этапы не запускались. Unit driver подменял phase
и не проверял producer/report запись. Минимальное предложение C0: разделить
phase/payload paths, проверить настоящую wrapper/subprocess границу offline
и полную missing accounting; **не применено**, требуется новая выдача C0.

[Evidence64files](https://chatgpt.com/library?file_id=libfile_38a3fa4b59e08191b1bf5668dc1ad3d0&account_id=personal):
6559275bytes/SHA2564f32b9d7dae252d916f4380fd83ca890ecc477ed70907ee7b354d79b349b538b,
manifest63/63; original artifact13308188793/3222947bytes/manifest22/22,
342 source blobs/modes/bytes/SHA256 verified. Полные факты/ограничения/next delta —
[CURRENT HANDOFF](tasks/M4_HANDOFF.md). Другие роли HOLD, default OFF/fake-only;
paid/live/VM/deploy/real data HOLD, shared150 ledger unchanged, owner ничего не запускает.

## История — C0 assignment C3 R4 / 2026-11-01

C0 проверил R3 source9545db92/receipt **ad6f1b732d0158ad64f58e7097e0bc8c38de05ab**.
Admission repair VERIFIED SOURCE+HOSTED; run41226933313 получил stock0013/0015.
Current verifier valid=false: одна embedded expected-row содержит self signature
с hash historical human verifier. Остальные181 rows совпали; human отсутствует.
Независимая замена signature восстанавливает182/182 other-functions match;
candidate body/full pins ещё требуют actual PG. Whole-runtime BLOCKED.

Fresh metadata/log/ZIP/manifests73/47/source342 проверены C0; final474 PASS+
130subtests, включая44 admission/15 cancellation; owned cleanup/source PASS.
Actual64 M4/current-native6/runtime lifecycle и full CI ещё не выполнены.

**Одна задача C3 R4:** точечный verifier/pins repair, один targeted run с corrected
stock preflight и оставшимися PG сценариями, затем после PASS новый Draft PR/
full CI12gates. Отдельного capture нет. Exact base — SHA этого C0 assignment,
sole child ad6f1b73; branch **c0/m4-3-runtime-integration-r4**. Prep/PR/execution
refs, write-set и ≤600s/≤25min лимиты — в [CURRENT HANDOFF](tasks/M4_HANDOFF.md).
Main586240e8 unchanged; PR41/R1–R3/C2 refs frozen, не merge/rerun.
Другие роли HOLD, default OFF/fake-only; paid/live/VM/real data HOLD;
ledger unchanged, owner ничего не запускает.

## История — C3 R3 receipt / BLOCKED, до C0 review / 2026-11-01

**C3 HOLD.** Admission repair пройден; единственный stock capture остановлен
на новом **CATALOG_DECLARED_PROFILE**: verifier0015 valid=false. Ошибочная
expected-functions строка ai_delivery_schema_profile несёт hash historical
human_context_schema_profile; должна указывать human verifier, а не self.
Это отдельный failure, помимо ожидаемого full-pin mismatch. По STOP правилу
нет повторов, дальнейшего source repair, targeted/new Draft PR/full CI.

Base **fa2469deea75c11ca5901de77fc3e46304c1e9ae**/tree5ab7c1b9;
frozen source **9545db92e6a03b27179ed7d23ad5f524bf6c2530**/
tree **01c1e31657237740cc77d070aeb4f53d656f184e**, sole child base,4 allowed files.
Этот docs-only receipt — sole child source на prep c3/m4-3-runtime-integration-r3.
Capture ref frozen; PR-source на assignment, targeted ref не создан.
Main586240e8/R1/R2 refs/OPEN DRAFT PR41 unchanged; прочие роли HOLD.

[Run41226933313](https://github.com/Elefesys/ai-service-manager/actions/runs/41226933313),
push/attempt1/job124612927644 **FAIL**. Event/source admission PASS, before/sole
parent=base; created/deleted/forced=false; actual base_ref str
refs/heads/c3/m4-3-runtime-integration-r3. Stock PG18.6/vector0.8.6:
0013 PASS;0015 independent183functions/48tables/bodies/security/roles/nonfunction
PASS, declared hash=independent aec3c9c6…, но declared valid=false.
Старый e716dad0… full pin отличается только порядком функций. Cleanup PASS,
zero owned resources/source clean. Initial event failure R2 не повторился.

Final-source offline **474 PASS +130 subtests**, Ruff/format/mypy PASS.
PG tests не выполнялись: full64 M4/current-native6/readiness/lifecycle и12 CI
gates NOT_REACHED; whole-runtime не INTEGRATED/VERIFIED. C0 — review exact
одной profile-row поправки, source invariant и новых pins/конечного допуска.
Полные hashes, event operands, diagnostic-label конфликт, ограничения и
NOT_APPLIED_NOT_PG_TESTED derivation — [CURRENT HANDOFF](tasks/M4_HANDOFF.md).

[Evidence74files](https://chatgpt.com/library?file_id=libfile_bd0c89d20d1481919c1b9eba7fd95405&account_id=personal)
9017673bytes/SHA2566eb26358da31888ec0fe8f46633fe5693f6f22e941f794ecafe4e81f0b28e2b0,
manifest73/73; original artifact13051854895/4422165bytes/manifest47/47,
342 source blobs/modes/SHA256 verified. Default OFF/fake-only;
paid/live/VM/real data HOLD, shared150 ledger unchanged, owner ничего не запускает.

## История — C0 assignment C3 R3 / 2026-11-01

C0 подтвердил R2 receipt **d1959bca073b3562d9381a4fb34f84c9c62052d9**,
source **e8300919ea0431388b7358f168ee8cac77089613**/tree93fc9c88:
capture41223501373/job124602743716 отказал EVENT_PUSH_BASE_REF до Docker/PG.
Fresh metadata/log, original1025bytes/manifest1 и saved archive3224261bytes/
manifest25,342 source blobs/modes/SHA256 независимо сверены.
Final JUnit80 PASS включает15 cancellation cases; PG acceptance отсутствует.
Whole-runtime BLOCKED, PR41 не сливать; R1/R2/C2 execution refs frozen.

**Одна задача C3 R3:** исправить null-only предположение push base_ref и связать
запуск с exact before→source/sole parent, затем завершить R2 stock/targeted/CI.
Actual base_ref старого payload не восстановлен; source reproduction constructed.
Exact base — SHA нового C0 assignment, sole child d1959bca; branch
**c0/m4-3-runtime-integration-r3**. Prep **c3/m4-3-runtime-integration-r3**;
PR **c3/m4-3-runtime-integration-pr-r3**. Closed execution refs и процедура
precreate→expected_sha fast-forward — в [CURRENT HANDOFF](tasks/M4_HANDOFF.md).

Сначала offline admission positives/negatives, затем один новый stock capture,
один targeted validation; после PASS один новый Draft PR/full CI12gates.
Неиспользованные R2 этапы перенесены, старый run не повторяется. Write-set,
≤600s/≤25min limits, partial evidence и STOP правила — в HANDOFF.
Accepted main586240e8 unchanged. Другие роли HOLD; fake-only/default OFF,
paid/live/VM/real data HOLD; ledger unchanged. Owner ничего не запускает.

## История — C3 R2 receipt / BLOCKED, до C0 review / 2026-10-31

**C3 HOLD.** Base `4f989a09c38c112111819878319df0c9b09db00d` /
tree `8a5e6f1f6fa0a6b8a36eff4c561794db001b42f7`; frozen source
**e8300919ea0431388b7358f168ee8cac77089613** /
tree **93fc9c88c3cd2cd063012cab6f108b6d3dc18785**, sole child base,10 allowed paths.
Этот receipt — docs-only sole child source на preparation
`c3/m4-3-runtime-integration-r2`; execution `c3/m4-3-runtime-catalog-run-r2` frozen.
R2 PR-source остался на assignment; targeted ref/run, новый PR/full CI не созданы.

Единственный stock capture
[41223501373/attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/41223501373)
**FAIL**, job124602743716: **EVENT_PUSH_BASE_REF** до Docker/PG.
Source/repo/ref/tree совпали; payload `base_ref` присутствовал, его actual значение
не сохранено. Null-only predicate был унаследован при добавлении новых refs.
Это failure допуска, не ожидаемый catalog-pin mismatch. Owned DB/resources не
создавались; finalization/upload SUCCESS не являются PG cleanup evidence.
Original artifact13050034741:1025bytes, SHA25699d008dc3a9ea15eb51a8500e7138bc3778e31ebb308c7bce06af85e83ffdacb,
manifest1/1 verified. [Evidence26files](https://chatgpt.com/library?file_id=libfile_3871af6517a48191966cf2e9c71363b4&account_id=personal)
3224261bytes/SHA256682c8be7279931a496db34961e7f24dbd2ae1d354bad334acdcd052c3d287bcc,
manifest25/25; original ZIP/log/metadata, local JUnit и exact source342files.

Исправлены cancellation propagation и bounded bookkeeping, active/missing
checkpoints, safe schema-refusal stages. Pre-final offline478+130subtests PASS;
после последней дельты final-source80 PASS, включая15 causal cancel cases,
Ruff/format/mypy PASS. Actual PG cancellation/manual/recovery ещё не проверены.
Stock0015/pin repair, full64PG/current native6/readiness/migration lifecycle,
browser54/generic860/all12 full-CI gates **NOT_REACHED**. Полная дельта,
локальные ограничения и минимальный следующий admission repair —
[CURRENT M4_HANDOFF](tasks/M4_HANDOFF.md). Один capture использован; без rerun.

C0 review/новая конечная выдача для отсутствующего push operand и stock capture.
Whole-runtime не INTEGRATED/VERIFIED. Main586240e8/R1PR41/C2 refs unchanged.
Остальные роли HOLD; default OFF/fake-only; no paid/live/VM/real data;
shared150 ledger unchanged, owner ничего не запускает.

## История — C0 assignment C3 R2 / 2026-10-31

C0 проверил R1 source9b05e5dd/receipt **e58163ae6b31dfbb243b71bda47b875b33344705**:
PR41 DRAFT/не слит, CI41216402482 **6 SUCCESS/5 FAIL/1 SKIPPED**.
Whole-runtime BLOCKED. Независимо пересчитаны M4 **45/64 PASS,19 missing**,
native106 PASS/6 FAIL/336 phases и partition1029=860+105+64.
ZIP/manifests/original10artifacts/source341files проверены с fresh metadata.
Уточнение:398 frontend tests/14files PASS внутри browser build; browser54 и
foundation ordinary/generic suite NOT_REACHED. R1 refs/PR41 frozen, не сливать.

**Одна выдача C3 R2:** stock0015 catalog/pins, propagation external cancellation
после bounded terminalization, честная active/missing evidence. Exact base —
SHA нового C0 assignment из immutable URL, sole child e58163ae; branch
**c0/m4-3-runtime-integration-r2**. Prep **c3/m4-3-runtime-integration-r2**;
PR source **c3/m4-3-runtime-integration-pr-r2**. Write-set и критерии — в
[CURRENT M4_HANDOFF](tasks/M4_HANDOFF.md).

Разрешены максимум один stock capture и один targeted validation; при отсутствии
локального stock PG новые exact push refs **c3/m4-3-runtime-catalog-run-r2** и
**c3/m4-3-runtime-targeted-run-r2**, затем после causal PASS один новый Draft PR/
полный CI со всеми12 gates. Не повторять старый CI. Диагностический mismatch
не является приёмкой; новый failure возвращается C0 с полным evidence.
0001–0014/locks/pins/R4 immutable; узкое исключение C0 для unmerged0015 profile
только на disposable TEST state описано в HANDOFF. Нет reset retained data.

Accepted main586240e88c825aa67593af5d72e0bdbb251ed3bb unchanged;
C2 DB-only SOURCE+TARGETED PG VERIFIED, whole integration ещё не принята.
C1/C2/C4–C8 HOLD. AI default OFF, fake-only; paid/live/VM/real data HOLD.
Shared150 ledger unchanged; owner ничего не запускает.

## История — C3 R1 receipt / BLOCKED, до C0 review / 2026-10-31

C3 вернул frozen source **9b05e5ddf8d00c0bab4f4f5e0fbf966a60915de2** /
tree **abbe24977ca00d6fa880767cc78dcdd62a4bd1cd**, sole parent exact assignment
**ce82dc2f3d053e135cb4dffdbfaaf0ee7fd8dea3**,35 allowed paths.
[PR41](https://github.com/Elefesys/ai-service-manager/pull/41) OPEN/DRAFT/NOT MERGED;
tested merge **e28af5bfdc26be4788b4258def779e83b19659c2**, тот же tree.
[CI41216402482/attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/41216402482)
pull_request: **6 SUCCESS/5 FAIL/1 SKIPPED**. Единственный run, source frozen.

M4:35 retained PG +10 delivery PASS/135 phases;11 delivery cases без completed
result после timeout, schema8 NOT_REACHED (общий600s budget). Все3 cleanup PASS.
Native:386 unit+130subtests PASS;106/112 carrier PASS,6 current0015 host failures
POLICY_PREREQUISITE_FAILED; historical0013 catalog и partition1029=860+105+64 PASS,
cleanup/source PASS. Browser/foundation-durable/Docker29 — API startup exit3;
foundation зависимо SKIPPED; ordinary/generic860/frontend/browser scope
NOT_REACHED. Все6 migration jobs SUCCESS относятся к historical source lanes.

Блокеры: current full catalog hash ошибочно рассчитан по WASM ordering;
application runtime не сохраняет propagation cancellation после agent terminal
result. Startup traceback/active-case stack отсутствуют, конкретный hosted
predicate/await требует целевой диагностики. Все failures/NOT_REACHED и границы
partial PASS — в [C3 receipt](https://github.com/Elefesys/ai-service-manager/blob/e58163ae6b31dfbb243b71bda47b875b33344705/docs/tasks/M4_HANDOFF.md).
Local Ruff/format/mypy PASS;3387 offline cases+155subtests покрыты passing runs,
не единым полным зелёным запуском.0015/down0014;0001–0014/locks/pins/R4 immutable.

Evidence **libfile_f4fa8256268881918e0d053d99221f18**,78539747bytes/71files,
SHA256 **35b5ce7c9b0891a2f688ce06de360907b2828cbc0c4a10e9c7f11a8be9e1decd**,
manifest70/70;10 original CI ZIP и11 job logs проверены/сохранены.
Docs-only receipt sole child source только на prep c3/m4-3-runtime-integration-r1;
PR source c3/m4-3-runtime-integration-pr-r1 frozen. Accepted main586240e8 unchanged.
**BLOCKED / C0 review, C3 HOLD**; не INTEGRATED/VERIFIED. Следующий repair/CI/merge
не назначен. C1/C2/C4–C8 HOLD, R1–R4 execution frozen; live/paid/VM/real data нет,
shared150 ledger unchanged. Owner ничего не запускает на ПК/ВМ.

## История — выдача C3 R1 и приёмка C2 DB layer C0 / 2026-10-31

PR40 merged; accepted main **586240e88c825aa67593af5d72e0bdbb251ed3bb**,
tree **84f6b04d738f7b981e359af877cace931c1386df**, exact-equal tested PR candidate.
[Push CI41178689536/attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/41178689536):
**11/11 SUCCESS**,3289+155 subtests/860 PG/398 frontend/browser54 PASS;
native/durable/Docker29/6 migrations, clean-source и completeness gates PASS.
C0 verified main; прежний observer gate закрыт. Source/tests/CI не повторялись.

**C0 review C2 R4 — VERIFIED SOURCE + TARGETED PG, ещё не INTEGRATED.**
Source3f79119e38f16f2230d3754aa171b887f170e71e/treea927eebb;
receipt337ec81feb8625756e1cdf067f5df74f9c7a3c11/tree4657805e — sole child source.
Run41206327012/attempt1:104 PASS (28 source+41 Python+35 PG),312 phases PASS.
C0 проверил весь production delta0014/AI database/contracts/messaging bridge,
fresh refs/run/job/artifact/upload, original/saved ZIP и manifests24/47,
source/base/tree/lock, AST retention, inventory104/retained82 и cases/JUnit.
READ call rows/snapshot/effects теперь фактически PASS;39 seal transitions,
cleanup/source PASS. Неизменённые pytest/PG/full CI повторно не запускались.

**C3-M4.3-RUNTIME-INTEGRATION-R1 — IN_PROGRESS / выдано C3.**
Результат: один synthetic application Turn→Agent→result→Outbox/escalation path,
default OFF; fake model/transport, без paid/live egress. Exact base — полный SHA
нового C0 assignment из immutable URL, sole child337ec81; C0 branch
c0/m4-3-runtime-integration-r1. Prep c3/m4-3-runtime-integration-r1;
PR source c3/m4-3-runtime-integration-pr-r1. Migration0015/down0014 назначена;
0001–0014 immutable. Write-set/критерии/one Draft PR/full CI — в
[активной выдаче](tasks/M4_HANDOFF.md#c3-m43-runtime-integration-r1--один-synthetic-путь-через-приложение).
Application/provisioning/catalog переводятся вместе, historical checks не
ослабляются; отдельный owned M4 PG carrier сохраняет full inventory и11 старых
CI gates. Обычный30s claim согласовать с AI deadline≤120s, manual/inbound не
блокируются. Durable result/action atomic; historical replay не send permit.
После первого hosted outcome — receipt/C0 review без automatic retry; source PR
ref frozen, docs-only receipt на prep. Merge owner после приёмки. C1/C2/C4–C8 HOLD;
C2 R1–R4 refs frozen. Owner ничего не запускает, shared150 ledger прежний.

**История C2-M4.3-PG-RUNTIME-R1 — BLOCKED на момент запуска.** Source391667c0/tree710c727a,
sole parent exact basefe8381f7,13 paths. [Run41185701200](https://github.com/Elefesys/ai-service-manager/actions/runs/41185701200),
job124492071269/attempt1: SCHEMA_FAILED. JSON DEFAULT в0014 ошибочно создаёт
SQLAlchemy bind `null`. Второй source defect, masked/not hosted: PG fixture
ожидает .git внутри checks image; использовать executor source.json.
Hosted55 cases/все phases NOT_RUN. Build/DB start/cleanup PASS, source clean;
local253 PASS + финальные23 PASS, Ruff/format/compile/mypy/collection PASS.
Original artifact13036992460:14466bytes/SHA2567ba2b0956d1ea8c4030b8a04ebfe791de4ae83dd32e70db47c4a43c51f43d094.
Full evidence libfile_c3a28d54bd708191896177c4788822c7:92324bytes/32files,
SHA2560ced8323a8f0c4536fb3e21f71db69a46a3fa42b6fa5e9317a54311ccb956dc5.
Execution frozen; docs-only receipt на preparation. Main/old refs unchanged.
На момент R1 application0013 gates сохранены; actual0014/runtime/app-refusal PG proof ещё нет.
C0 независимо проверил receiptca47ea21, fresh run/job/artifact/upload metadata,
original ZIP и сохранённый bundle/manifests31/15, source.patch/binding/collection.
Обе причины подтверждены; нового compiler/pytest/PG run от C0 нет.

**История C2-M4.3-PG-RUNTIME-R2 — runtime BLOCKED; repair/schema/roles subset VERIFIED C0.** Source
**13ab3f1130775f8350666998b0fd028e710efe45**, tree
**9032167ee8158b8d213b510c8f23bac74e53b7ee**, sole child exact base
**ce4a4669e2e36848f09784e166d33124bff73eb2** / treebe171deb;7 paths.
Prep c2/m4-3-pg-runtime-r2; execution c2/m4-3-pg-runtime-run-r2: оба созданы
на base, один execution FF expected-base/force=false. [Run41192732940](https://github.com/Elefesys/ai-service-manager/actions/runs/41192732940),
job124512644330/push/source/attempt1: **49 PASS,30 FAIL**,79 cases/237 phases,
no errors/skips/xfails, complete=true/result=FAIL. Inventory79/hash83c7ab55,
55 R1 nodeids/order/test AST сохранены;24 cause regressions PASS. Local47 PASS,
33 upgrade/14 downgrade compiler, Ruff/format/compile PASS.

Actual fresh/repeat/previous upgrade0014, unused downgrade0013, retained M3,
PG18.6 roles/RLS/private DDL и application/native0014 refusal PASS.
Два R1 preparation blockers устранены. 29 cases: NoResultFound в intent():215 —
source использует pre-seal revision для TEST_CONSUME, хотя seal увеличивает её.
Used downgrade case: AssertionError на ai_runs>0 до Alembic, вследствие отсутствия
созданных runs. Durable runtime/tenant behavior/crash/concurrency/READ/authority
await и used-data refusal NOT_REACHED; всех30 target assertions это не заменяет.
Следующая дельта: post-seal revision и самостоятельная durable prerequisite;
назначена C2 в R3 ниже. Полный разбор групп — [receipt](tasks/M4_HANDOFF.md).

Cleanup/source PASS; command74.859139s, pytest73.470s, build15.340953s отдельно.
Artifact13039557259:28018bytes/25files, SHA256
**aa5448861eab7b014ab6b86e15bc2b1da861d71dec9e429918557225a29e872d**;
manifest24/24, original ZIP/logs/JUnit/source/collection/command+summary сохранены.
Full evidence **libfile_751773061d5c8191b5d1773cf0d3edef**:90541bytes/47files,
SHA256 **63c3feef658bce47736fac2cc6d12350ce0542e95fa07613c7230caf6d536422**.
Execution frozen на source; docs-only receipt sole child source на preparation.
Main/old refs неизменны; application0013/runtime semantics прежние.
C0 сверил fresh metadata/refs/logs, source.patch, manifests24/46 и25 original files,
binding/pins/lock/inventory, retained55 и28 прежних test AST. Cases/JUnit/summary
дают49 PASS/30 FAIL,237 phases;29 intent NoResultFound и1 dependent precondition.
Offline source identity2 checks PASS; нового compiler/pytest/PG run от C0 нет.
Два исправления R1 и PG schema/roles subset приняты; runtime target behavior
не принято. Receipt **0317152f2e9f2d31c7c12d30be96ad7f026ceb6f** — repair parent.

**История C2-M4.3-PG-RUNTIME-R3 — fixture repair VERIFIED C0; общий PG gate тогда BLOCKED.** Source
**9c161d0adb50adbc461e1e01ec31bddb55794a0a**, tree
**ad028ff9a754258d113209130bcd6ab5c62c4994**, sole child exact base
**3b5252a58b7730da6e0ff99f49a5e46b05dc2c5c** / tree5141f997;5 paths.
Prep c2/m4-3-pg-runtime-r3; execution c2/m4-3-pg-runtime-run-r3: оба созданы
на base, один expected-base/force=false execution FF. [Run41203810232](https://github.com/Elefesys/ai-service-manager/actions/runs/41203810232),
job124544720807/push/source/attempt1: **81 PASS (47 non-PG +34 PG),1 FAIL**.
82 cases/246 phases, errors/skips/xfails/overflow/invalid_fields0;
cases/JUnit/summary совпали:complete=true/result=FAIL. Retained79/order/assertions
сохранены +3 actual-PG PASS; inventory82/SHA256
**ec64c4acebaee16f21de49b7e407fb7a2b2f7fd34032df46892be66ad36dd4ef**.
Local47 PASS, Ruff/format/compile/collection PASS.

39 real post-seal transitions и current/stale identity подтверждены;
CONTROLLED/native/synthetic Telegram regressions PASS. Used downgrade — собственный
trusted run, actual AI_RUNTIME_DURABLE_DATA, data/schema/object preservation PASS.
Из прежних30 failures теперь29 PASS: tenant/claims/FK, replay/concurrency/crash,
authority races/no held transaction, config/consumer/retry;1 case дошёл до READ/result.
Migration/roles/RLS/application0014 refusal также PASS.

Единственный FAIL — test_two_calls_one_read_original_snapshot_and_bounded_audit:510:
substring `text` обнаруживается в обязательном metadata key `context_version`.
Counterexample воспроизведён offline; production defect/утечка этим не доказаны.
До сбоя RuntimeReceipt/2 calls/1 READ/cost0.2/exact audit keys PASS; provider-call
row count, final snapshot/effects assertions в этом case NOT_REACHED.
Минимальная следующая дельта C0 — structural audit/native metadata check + raw-text
negative, отдельный call-count assert; production и target meaning сохранить.
После первого outcome функциональных правок/retry нет. [Полный receipt](tasks/M4_HANDOFF.md).

Cleanup/source PASS; command121.526381s, pytest119.300s, build16.010615s отдельно.
Artifact13043214980:31073bytes/25files, SHA256
**35c664a9635940c256aeb9c28d678c47ff19c8ffd4ade9564203bd783e6df813**; manifest24/24.
Full evidence **libfile_5030f47eabc88191996abe70d64b217d**:97581bytes/49files,
SHA256 **cac2050e055075a23d789f85dfd92fc089a0b3a6b596bb93f40932e373130bf8**.
Execution frozen на source; docs-only receipt sole child source на preparation.
Main/old refs/production/миграции0001–0014/application0013 gates неизменны.
C0 проверил fresh metadata/refs/upload log, source.patch/binding/pins/lock,
manifests24/48 и25 original files, retained79/order/33 test bodies и target
assertions. Cases/JUnit/summary дают81 PASS/1 FAIL,246 phases;39 seal transitions,
3 stale rejections и own-downgrade premise подтверждены. Противоречивый substring
check воспроизведён C0 offline; нового pytest/PG run нет. Общий gate остаётся
BLOCKED до actual call-row count/snapshot/effects в этом case и source review.

**C2-M4.3-PG-RUNTIME-R4 — VERIFIED C0 SOURCE + TARGETED PG; C2 HOLD.** Source
**3f79119e38f16f2230d3754aa171b887f170e71e**, tree
**a927eebbc459139348b608d381960af33c35f892**, sole child exact base
**a58e1612113158b39301947b8150ddb1fb0dfd29** / tree891bc03c;6 paths.
Prep c2/m4-3-pg-runtime-r4; execution c2/m4-3-pg-runtime-run-r4: оба созданы
на base, один expected-base/force=false execution FF. [Run41206327012](https://github.com/Elefesys/ai-service-manager/actions/runs/41206327012),
job124552019385/push/source/attempt1: **SUCCESS,104 PASS/0 FAIL**
(28 migration/source +41 Python boundary +35 actual PG),312 phases PASS.
Errors/skips/xfails/overflow/invalid_fields0; JUnit/cases/summary совпали,
complete=true/result=PASS. Retained82/order сохранены +22 audit regressions;
inventory104/hash73df7bb8. Local69 PASS/0.72s, Ruff/format/compile/collection PASS.

Один shared checker доказывает exact audit/native keys/types/expected binding
values и zoned time; old substring false positive воспроизведён, raw text и
metadata substitutions отвергнуты. В том же READ case actual **provider-call
rows==2, original snapshot, effects=[0,0,0] теперь выполнены и PASS**; прежние
RuntimeReceipt/2 adapter requests/calls2/READ1/cost0.2 сохранены. R3 fixtures и
прочие test bodies unchanged. Все35 PG cases PASS, включая used downgrade,
tenant/claims/authority/replay/crash и application/native0014 refusal.
39 matched post-seal transitions1/COLLECTING→2/READY. [Полный receipt](tasks/M4_HANDOFF.md).

Cleanup/source PASS; build15.606337s отдельно, command131.802957s/pytest129.469s.
Original artifact13044890227:31551bytes/25files, SHA256
**d9e77c15f70b6951278e24e6b02df18574bb785588c62b0c07e80f7fbd7db97a**;
manifest24/24 verified. Full evidence **libfile_00c77817355c8191a833378c9b3106bf**:
93831bytes/48files, SHA256
**f74a9f776bd23ca25e81ba4662cde52c8c78c2d1c0e8987054272a6ed29c0079**;
manifest47/47 verified, original ZIP/logs/JUnit/source/collection/command+summary сохранены.
Execution frozen; этот docs-only receipt sole child source на preparation.
Main/old refs/production/миграции0001–0014/roles/pins/limits/readiness0013 unchanged.
C0 whole-source+PG review завершён выше. Application/worker/Outbox integration
назначена C3; full CI нового candidate/live/paid/VM/Telegram/real data ещё не запускались.

| Task | Status / ближайший результат |
|---|---|
| M4-PLAN / M4.1-CONTRACT | INTEGRATED / VERIFIED docs и contract/fake scope; PR37/38 |
| C5-M4.1-CI-RECOVERY-R1 | INTEGRATED / VERIFIED; C5 HOLD |
| M4.2-PROBE | REVIEW overall; GPT technical/quality subset VERIFIED, GPT/v2 выбран; comparison75 не завершено |
| M4.2-GEMINI-DIAGNOSTIC-R1 | VERIFIED diagnostic scope; SIGNATURE_EXTRA_MISSING, charge UNKNOWN, consumed |
| M4.2-GEMINI-COMPATIBILITY | BLOCKED; compatibility DEFERRED |
| M4.2-DEEPSEEK-EVAL-R1 | BLOCKED; READ_ROUND_TRIP, handoff «С»; consumed |
| M4.2-DEEPSEEK-TOOL-COMPAT-R1 | BLOCKED; INVALID_PROVIDER_RESPONSE/charge UNKNOWN; consumed/DEFERRED |
| M4.2-GPT-QUALITY-R1 | Исторический partial:7 retained PASS/2 READ,1 technical STOP,17 NOT_RUN; consumed |
| C0-M4.2-GPT-QUALITY-HISTORY-R1 | VERIFIED metadata only: attempts2/reported0.00743079; UNSETTLED |
| M4.2-GPT-QUALITY-R2 | VERIFIED owner synthetic + C0 manual18/18; составной25 PASS/27 confirmed POST/2 READ/2 images; consumed |
| M4.3-CONTEXT-R1 | INTEGRATED / VERIFIED source/local + PR40/main CI scope; real durable/runtime work ниже |
| C0-M4-CI-OBSERVATION-01 | INTEGRATED / VERIFIED R4 + PR40/main CI; closed, historical trigger UNKNOWN |
| C2-M4-CI-OBSERVATION-R1 | Исторический BLOCKED local PG; SOURCE/SAVED-EVIDENCE audit принят. Заменён конкретной R2 выдачей |
| C6-M4-PG-EXECUTOR-R1 | VERIFIED SOURCE + ACTUAL PG OBSERVATION C0: one run41082835484/attempt1, PG18.6,12 PASS/cleanup PASS. Matrix aggregate overwritten; raw completeness independently recovered. C6 HOLD/ref frozen |
| C2-M4-CI-OBSERVATION-R2 | Исторический 253 PASS/1 FAIL; evidence и recorder fix приняты. Lifecycle defect исправлен/проверен в R3; ref frozen |
| C2-M4-CI-OBSERVATION-R3 | VERIFIED C0 SOURCE + TARGETED PG: 258 PASS, cleanup PASS; original222/R2 254 сохранены, foreign и observer fault checks PASS. C2 HOLD/ref frozen |
| C0-M4-INTEGRATION-R1 | INTEGRATED PR39; последующий repair PR40/main VERIFIED, прежний failed run сохранён |
| C2-M4-CI-OBSERVATION-R4 | VERIFIED C0 SOURCE + TARGETED PG; source249b3611, run41124252930:278 PASS/834 phases, cleanup/source PASS; C2 HOLD/ref frozen |
| C0-M4-CI-REPAIR-INTEGRATION-R1 | INTEGRATED / VERIFIED PR40 + exact main586240e8/CI41178689536:11/11 SUCCESS |
| C2-M4.3-PG-RUNTIME-R1 | Исторический BLOCKED / run41185701200 SCHEMA_FAILED;2 known source defects, hosted55 NOT_RUN; receiptca47ea21/evidence проверены C0, execution frozen |
| C2-M4.3-PG-RUNTIME-R2 | Runtime BLOCKED; SOURCE REPAIR + PG PREPARATION/SCHEMA/ROLES VERIFIED C0;49 PASS/30 FAIL, execution frozen |
| C2-M4.3-PG-RUNTIME-R3 | История: fixture repair SOURCE+ACTUAL PG VERIFIED;81 PASS/1 contradictory assertion, устранена R4; execution frozen |
| C2-M4.3-PG-RUNTIME-R4 | VERIFIED C0 SOURCE + TARGETED PG104 PASS/312 phases, whole production delta reviewed; C2 HOLD/execution frozen |
| C3-M4.3-RUNTIME-INTEGRATION-R1 | IN_PROGRESS / sole active; synthetic application/worker/result→Outbox/escalation, schema0015, one Draft PR/full CI |
| M4.3-RUNTIME / M4.3-QUALITY | DB-only layer VERIFIED; application integration IN_PROGRESS; live AI→Telegram/quality TODO |
| M4-ACCEPTANCE | TODO; A01–A08, actual main CI, bounded TEST smoke и передача M5 |


## История M4 до приёмки PR40/main

История возврата C2 (принят C0 выше): source **249b36112adb72fb763207893eb50ab31c06eff7**, tree
**5adefdd2eab41c564c7b5d967f071fd0895f0921**, direct child exact base3e1ccf85.
[Targeted run41124252930](https://github.com/Elefesys/ai-service-manager/actions/runs/41124252930),
job124298527733/attempt1:278 PASS/834 phases, все258 R3 retained +20new.
Original12 и auth-delay12 подтверждают opposite frozen/post-lock policy и
held-lock edge; unchanged1.1s/1.5s/<2s, original effects/replay. Local35 PASS,
final readiness8 PASS; static/collection/source guards PASS. Cleanup/source PASS.
Artifact13010446713:54105bytes, SHA2564992ed6357b730e9627903700466bc16bb0e38249ecef5510b81fb93e17e7296.
Saved evidence libfile_a6be250149f48191a6622ece88ad61bf,3557409bytes/58files,
SHA25693673bc1df2f6d5540c749214a9de2aaeb0413e7e9fb5edb1a67d2e4c9815ea3.
Execution frozen; docs receipt sole child source/preparation. Historical main
trigger UNKNOWN; targeted/PR40/main CI приняты C0 выше; live runtime HOLD. [Receipt](tasks/M4_HANDOFF.md).

[Приёмка C0 R3 и integration task](tasks/M4_HANDOFF.md),
[операторский итог](runbooks/M4_POLZA_PROBE.md), [решение C0](decisions/IMPL-004-m4-pilot-ai.md).

C0 принял source **db46d06c3ee12b34f6a0630415454a56a128c9d9** /
tree **d5e69122916cb66c4502060a7c50421da6b02e59**, sole parent
**3123fab2d9ac99e66161c0358e8b572783581d5e**; 5 allowed paths.
Receipt **ea10472de268ceb9d656a0d5ddc11f093b653cd3** /
tree **591d84a53c04790571cc687f125f66391bbc4f91**, sole parent=source; 2 docs.
[Run41096329059](https://github.com/Elefesys/ai-service-manager/actions/runs/41096329059),
job124202940822, exact source/attempt1: **258 PASS /0 FAIL**, 774 phases,
PG18.6/asm_test/schema0013, cleanup PASS/source clean. Original222, R2 254,
foreign and observer faults PASS. Both report files intact/complete/PASS.
Source+actual assertions подтверждают held blocker до explicit release и effects;
подробные timings только matrix12, historical cause UNKNOWN.

C0 metadata/ref/digest/log/source.patch/manifests30/24 и byte-exact analysis PASS.
Artifact12995389146:47103 bytes, SHA256
**e720b7d41711938004a918ea9687b20959a88cb87d9b2c2ae98d57d2aa0b4f04**.
Saved102359 bytes, SHA256
**5db8ffce62c2e1afe5d5b567861cc5f30b77e3cff0ae565870426087c8e39bee**,
Library libfile_563484deac3c8191aed3a4d1cc5b339a.
Independent offline C0:27 PASS/5.69s, static/compile5 PASS; collected258,
malformed5 refused, original79 business functions/9 callers/509 assertions
сохранены. Controlled R2->R3 reproduction PASS, нового targeted PG run нет.

Main foundation job124251519960:3289 ordinary+155 subtests PASS,
839 PG PASS/1 FAIL в resume-activation-subscription,1223.00s.
Timeout1.5s на sleep(0)/active query=None; target phase до cleanup UNKNOWN.
Остальные11 matrix cases/foreign/observer faults PASS. Второй failed step
FOUNDATION_EVIDENCE_REFUSED — ожидаемое следствие primary failure.
Artifact13005201473:3345961 bytes/17 files, SHA256
**746ec76aa30afa14c49893d3203e513cf5e50d1d1b95ac35232d21f189a6811c**;
C0 actual ZIP/source/binding/report сверены. complete840/840,pytest_exit1,
evidence_failed=false,2520 phases, issues пуст, cleanup_exit0/source clean.

[C2 R4 handoff](tasks/M4_HANDOFF.md): prep c2/m4-ci-observation-r4,
exact base — published C0 assignment commit, sole parent actual main997d2bf8.
Только6 paths: два test modules, existing runner/observation workflow identity,
HANDOFF/CURRENT. Сначала объяснённое source repair и controlled regression,
затем один targeted4-module PG run<=600s/job<=25min; full CI только C0 после review.
R1/R2/R3 refs frozen, старые runs не повторять; main/merged PR39 не менять.
C1/C3–C8 HOLD; runtime/VM/live/paid действий нет.

GPT/v2 EVAL_ONLY/runtime=false; shared150 confirmed **0.37505230 RUB /58 known**,
unknown4/held **7.585505548**, всего62 POST; committed7.960557848,
remaining **142.039442152 RUB**. Capacity не account balance; прежние holds и
reported0.00743079 UNSETTLED сохранены. Сравнение75 не завершено, Gemini/DeepSeek
DEFERRED. C4 context/agent принят локально; durable/runtime/Telegram gates OPEN.

## Accepted — M3 INTEGRATED / VERIFIED LOCAL/TEST; PR36 merged / 2026-10-28

Accepted actual main **d2f25673f6d2698d3c3dae2d7b2d709e134358f4**, tree
**141d0a6b2b2be0efe1fcb1c3f851796e9f4cb427**. Tree exact-equal reviewed PR36
head **5d828a1ece2840b57fb2fd7d890d3e3fd47da388**.
[Post-merge CI 40681691046](https://github.com/Elefesys/ai-service-manager/actions/runs/40681691046), push/main attempt1:
**11/11 SUCCESS**. [M3 final acceptance / handoff](tasks/M3_HANDOFF.md).

| Scope / task | Текущий результат |
|---|---|
| Whole M3 / A01–A12 | **INTEGRATED / VERIFIED LOCAL/TEST, CLOSED by C0.** C8 witnesses, exact current main CI, C6 host/policy evidence и bounded owner smoke приняты. Scope/ограничения явно зафиксированы в HANDOFF; production readiness и actual LLM не заявлены. |
| PR36 / C6-M3-TELEGRAM-POLLING-01 | **INTEGRATED / VERIFIED**: MERGED into main d2f25673f6d2698d3c3dae2d7b2d709e134358f4; candidate/main tree equality, current11/11 CI и user-observed text/photo/manual reply. PC helper вне PR; merge не deployment. |
| Main verification | 804 PG;2197 ordinary+155 subtests;54 browser/API/PG;398 frontend PASS. Native/catalog/cleanup, durable, Docker29 и6 migration shards PASS. Все11 exact checkouts/source gates подтверждены;10 artifact ID/digest совпали с upload logs, payload заново не аудировался. |
| C6-M3-TEST-POLICY-ENABLE-R2 | VERIFIED / LIVE PASS по переданному отчёту revision4; LOCAL / asm_local, тот же accepted binding; MATERIAL=true / COMMITTED, native ON/P1 / ACCEPTED/current. Source/images/schema/binding/identity и оба окна PASS на момент проверки. C6 HOLD. |
| M3-OWNER-SMOKE-R1 | VERIFIED / USER-OBSERVED LIVE PASS: HUMAN/reload, native text/edit/delete, canonical inbound delete, сохранение owner context с HUMAN, отдельный Resume/reload без наблюдаемых resend, photo replacement с MEDIA_REPLACED_UNAVAILABLE. |
| A08/P-A03-09/P-05 limits | Наблюдённый bounded scope принят; own-bot echo markers/native photo/offline/other-bot/unsupported/delayed account variants остаются NOT OBSERVED. C0 принял этот предел live-покрытия; автоматические guards сохраняются. Общий collector не нужен для принятого scope. |
| Development limits | Маршрут ПК/Happ/SSH принят для разработки; автономность к пилоту. Новое вложение после замены фото не загружается/не анализируется. Текущее состояние PC-сессии и VM после smoke не проверялось C0; нет нового runtime deployment. |
| Передача M4 | Первоначальная передача C0 уточнена [M4_HANDOFF](tasks/M4_HANDOFF.md) и IMPL-004. Актуальные задачи — в CURRENT выше; реализация не начата. |
| Другие чаты / CI optimization | C1/C2/C3/C4/C5/C6/C8 HOLD. Общая оптимизация CI остаётся DEFERRED и не запускается автоматически вслед за M3. |

Новых code/DDL/provider/VM/test/CI действий для этой приёмки не выполнялось:
C0 прочитал существующее evidence и интегрировал main в координационную ветку,
обновив только два документа сверх принятого runtime tree.

---

## History — C6 polling до итоговой приёмки / 2026-10-26

Исторический возврат PR36; его pending/REVIEW статусы заменены CURRENT выше.

| Task | Status and scope |
|---|---|
| C6-M3-TELEGRAM-POLLING-01 | REVIEW; user approved outbound getUpdates after repeated fresh webhook timeouts. Base 5c074beb4a47521b8c11a820f580673ec1c2cce2; branch c6/telegram-polling-recovery. Receiver, bounded TEST deployment/rollback, focused tests and IMPL-003; no DDL, billing, conversation policy, UI or existing transport changes. |

The recovered Selectel TEST has an enabled binding, working manual replies and
successful processing of earlier text/photo events. Six later events remain at
Telegram. [IMPL-003](decisions/IMPL-003-telegram-polling-test.md) records the approved
receive-mode revision and acceptance criteria. No polling deployment or new live
success is claimed before the user's VM receipt; M3 remains IN_PROGRESS.
Write-set: scripts/telegram_polling_receiver.py, scripts/telegram_polling_recovery.py,
tests/polling/, tests/test_telegram_polling_postgres.py, IMPL-003 and this register.
Local evidence: 30 focused unit/model tests and Ruff pass; accepted activation
receipt/runtime fixture passes. Full CI and live VM acceptance remain pending.



## History — native context: согласованное исправление / 2026-10-21

Пользователь подтвердил прежний OWNER reconciliation + observation barrier.
Упрощённый вариант не принят. Правила объяснения пользы до реализации, приоритета
пилота, пересмотра архитектуры и остановки бесконечной диагностики — в AGENTS.md.

| Task / finding | Current status |
|---|---|
| C2-M3.1-NATIVE-CONTEXT-GENERIC-PG-REPAIR-R1 | TODO / ASSIGNED: все88 F1–F9,12 negative controls, CI-11 и полный generic802; точный write-set в HANDOFF |
| C6-M3.1-NATIVE-CONTEXT-STATE-REPAIR-R1 | TODO / ASSIGNED: исправление CI-12; минимальная диагностика внутри задачи, конкретный предел/вариант пересмотра вместо следующего общего отчёта |
| C2-M3.1-NATIVE-CONTEXT-GENERIC-PG-RECONCILE-R1 | HOLD / отдельная report-only выдача заменена REPAIR-R1; готовый анализ используется в исправлении; опубликованный возврат не получен |
| C6-M3.1-NATIVE-CONTEXT-STATE-BUDGET-DIAG-R1 | INTEGRATED как неизменённый отчёт0973cd2… / вход для repair; новая независимая runtime/evidence verification не заявляется |
| C0-NC-CI-06/07/11/12 | OPEN; никакая находка не закрыта данной координацией |
| C0-NC-CI-08/09/10 | Прежние CLOSED dispositions сохранены |
| C1/C3/C5/C8, новые функции, production/merge | HOLD; C2 отдельно разрешены перечисленные C1/C3 test-fixture paths |

Точная общая база — C0 coordination commit/tree из новой выдачи PR34, sole parent
0973cd2bb5376060bb7ebcdd4bf73a3ae5eabf8a. Полные задачи и критерии:
[HANDOFF CURRENT](tasks/M3_HANDOFF.md#current--продолжение-native-context-исправления-вместо-отдельного-цикла-отчётов--2026-10-21).
Последний выполненный RUN6:9SUCCESS/2FAILURE, generic714PASS/88FAIL; PR35 остаётся
OPEN Draft/BLOCKED наfaceef49dc719d1b3c2b7945116794f6737d7b32. Main/stock неизменны.
Новый CI не выполнен. M3 IN_PROGRESS; merge остаётся за пользователем.

---

## History — RUN6 reviewed; diagnostics complete; C2/C6 report scopes / 2026-10-20 UTC

[RUN6 / 39457359784](https://github.com/Elefesys/ai-service-manager/actions/runs/39457359784),attempt1, completed2026-10-20T17:17:04Z:
**9SUCCESS, 2FAILURE**. Approval6295749140 CONSUMED ONCE; one expected-head/force=false
FF, no retry/rerun/dispatch/cancel/source mutation. Tested PR35 headfaceef49dc719d1b3c2b7945116794f6737d7b32,
tree341112cfd977f25441d9f617a2db8580a87dbc42, actual merge6e12ce98f0436c8c33b8b75c62b52ce911eb0068, ordered parents[e205e22051bc06295758b504d84699652b176c15,faceef49dc719d1b3c2b7945116794f6737d7b32].

| Task / finding | Current status |
|---|---|
| C0-M3.1-NATIVE-CONTEXT-CI-RUN6 | COMPLETED/FAILURE; all saved evidence reviewed; diagnostic objective met |
| C6-M3.1-NATIVE-CONTEXT-FAILURE-EVIDENCE-R1 | INTEGRATED / VERIFIED SOURCE+LOCAL UNIT+actual RUN6 recorder; COMPLETE/HOLD |
| C0-NC-CI-10/P2 | CLOSED with actual RUN6 confirmation: every failed phase recorded, no sink issue |
| C0-NC-CI-06/P2 | OPEN: generic802=714PASSED, 88FAILED;0UNKNOWN |
| C0-NC-CI-07/P2 | OPEN:2failed jobs; full generic/tail and all11SUCCESS unmet |
| C0-NC-CI-11/P2 | OPEN: earlier PROVIDER image-helper wrong-job claim remains unrepaired |
| C0-NC-CI-12/P2 | OPEN: Docker29 frozen P material image probe exhausts shared preparation budget |
| C0-NC-CI-08/09/P2 | Prior CLOSED LOCAL states retained; ordinary cleanup/units confirmed |
| C2-M3.1-NATIVE-CONTEXT-GENERIC-PG-RECONCILE-R1 | TODO/ASSIGNED; SOURCE+SAVED EVIDENCE report only, exact one-path scope |
| C6-M3.1-NATIVE-CONTEXT-STATE-BUDGET-DIAG-R1 | TODO/ASSIGNED; SOURCE+SAVED EVIDENCE report only, disjoint one-path scope |
| C1/C3/C5/C8 and all implementation/repair/runtime scopes | HOLD |

Ordinary units: **2144 passed, 907 deselected, 5 warnings, 130 subtests passed in 421.95s (0:07:01)**. Native runner386+130subtests also PASS.
Generic802 has2406 phases/88 bounded diagnostics;
0missing/0issues,evidence_failed=false,original exit1 and strict gates retained.
Prior88={"FAILED": 88};
prior47UNKNOWN={"PASSED": 47}.
All12 potentially vacuous negative cases keep observed PASS; intended-origin
controls remain missing. Complete diagnostic capture does not prove all report
section8 discriminating facts or authorize a generic helper/ten-path repair.
CI-11 comparison and exact failure families: [current HANDOFF](tasks/M3_HANDOFF.md).

Native112/336/105 and167/45/635, browser398+54, durable6/12, Docker29compat6/12,
four image/intent shards and normal state20pairings PASS. Docker29 state fails
at frozen P preparation with10.632304912s remaining, final image probe timeout
0.144769160s; C/G/E and owned cleanup PASS, P tail/later C negatives NOT_RUN.
Source and caps unchanged from RUN5; no Docker29-specific root cause is proven.
Core primary1/cleanup0, full post-generic tailNOT_RUN. All10 artifact hashes,
294current leaves/modes and historical sources verified. Nine explicit ordinary
clean-source gates PASS; Docker29 state's gate SKIPPED after failure, but its
always-run saved clean status/equal source independently verified; native clean PASS.
Original11/manifest remain exact; earlier upload limitation resolved.

Two independent report-only branches start at the exact C0 post-run commit/tree
published in the disposition; full scopes/allowed paths/criteria in HANDOFF.
Neither report grants PG/Docker/Actions, test/code/DDL/CI changes, ref movement,
retry, merge or live work. Return then HOLD for C0. User owns merge.

Only preparation c0/m3-1-native-context-ci-r6 advances with this two-document
coordination. PR35 stays OPEN Draft/BLOCKED atfaceef49dc719d1b3c2b7945116794f6737d7b32; maine205e22051bc06295758b504d84699652b176c15/schema0012
and stockaf7482dede085bc033e3fee34f9a2425124351ee freeze. This coordination is not the tested source.
M3 IN_PROGRESS; D1/D2/D3/prior closures/caps retained, enforcement UNVERIFIED,
IMPL-05 DEFERRED. Historical run outcomes remain unchanged.

---

## History — CI-10 CLOSED LOCAL; C6 accepted; RUN6 prepared, not authorized / 2026-10-20 UTC

C0 accepts [C6 return6294851327](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6294851327)
at **ad89819de5778df32146dff245937e9a205e8265**, treec3e3eee324fe6c1f0fb2856be5dbddbe5aa6f4ab, sole parent
49363b1eed1950446fd242fd9ef7ad32ee5eee58. Two permitted paths,+273/-3;
other292 leaves/all modes exact. Correct actual source DDL record consumption;
unchanged producer/gates/privacy/cleanup and all old assertions.

| Task / finding | Current status |
|---|---|
| C6-M3.1-NATIVE-CONTEXT-FAILURE-EVIDENCE-R1 | INTEGRATED / VERIFIED SOURCE + ISOLATED LOCAL UNIT; COMPLETE/HOLD |
| C0-NC-CI-10/P2 | CLOSED LOCAL; actual new recorder CI confirmation pending; RUN5 diagnostic loss retained |
| C0-M3.1-NATIVE-CONTEXT-CI-RUN6 | PROPOSED/PREPARED, NOT AUTHORIZED, NOT RUN; exact one-use proposal in HANDOFF/comment |
| C0-M3.1-NATIVE-CONTEXT-CI-RUN5 | COMPLETED/FAILURE:10SUCCESS/1FAILURE; approval6292650855 CONSUMED ONCE |
| C0-NC-CI-06/P2 | OPEN: latest actual generic802=713PASS/89FAIL,0UNKNOWN; those failures unfixed |
| C0-NC-CI-07/P2 | OPEN: complete generic/tail and all11SUCCESS unmet |
| C0-NC-CI-11/P2 | OPEN: PROCESS_TURN claimed during PROVIDER image preparation; no repair/authorization-bug inference |
| C0-NC-CI-08/09/P2 | Prior CLOSED LOCAL states retained with RUN5 ordinary cleanup/unit confirmation |
| C1/C2/C3/C5/C8/all implementation and generic repair scopes | HOLD |

Independent C0 RED old formatter20FAIL/3PASS versus corrected23PASS.
Full runner: **386 passed, 2 warnings, 130 subtests passed in 118.01s (0:01:58)**.
Full ordinary: **2144 passed, 907 deselected, 5 warnings, 130 subtests passed in 340.30s (0:05:40)**.
All363 old runner/2121 old ordinary IDs/parameters/order and130subtests retained;
23 additions, no failure/error/skip in complete final JUnit. Ruff/format/compile/diff
PASS. Separate frozen Python3.13.12/uv0.10.0 environment; all58 distributions locked
and imports/editable mapping point to C0 checkout. All182 C6 evidence-manifest
entries, full294-leaf tar, final XML/commands/logs and constructed journals verified.

Own actual nested pytest path persists3 bounded failure records with19case rows,
11phases and unchanged exit1. Failed setup/call/teardown, original nonzero7,
identity/order, descriptor/privacy/frame bounds and actual write/fsync faults are
covered. All6 sink-failure variants keep evidence_failed=true/failed gate;
successfully recorded failed tests still fail execution. Constructed local units
are not PostgreSQL/runtime evidence. Details/hashes: [current HANDOFF](tasks/M3_HANDOFF.md).

Collection only preserves generic802/native112(7source+105PG)/disjoint907/all4
carrier modules. Pure4component pairing167functions/45tables/635columns PASS;
workflow/input hashes and original11/full contract/accepted reports unchanged.

New C0 preparation c0/m3-1-native-context-ci-r6 changes only HANDOFF/register
with sole parent accepted C6; exact final commit/tree appear in the acceptance
proposal. No existing ref moves. PR35 remains OPEN Draft/BLOCKED at
efc1c8af12dfe8b0c4098c2bf6b6d085e1b35f0b; main
e205e22051bc06295758b504d84699652b176c15/schema0012 and stock
af7482dede085bc033e3fee34f9a2425124351ee frozen. RUN5 stays713PASS/89FAIL,
empty failure journal/evidence_failed=true/full tail NOT_RUN; historical outcomes
are not relabeled. C0 prepares one ordinary diagnostic RUN6 to capture those
failures after separate explicit source-specific approval. Existing11 jobs and
all budgets remain; prior RUN5 approval cannot authorize it. No rerun/retry,
execution-ref move, PG/Docker/Actions, repair, merge or live action in this review.
M3 IN_PROGRESS; user owns merge. D1/D2/D3 and previous closures retained;
enforcement UNVERIFIED, IMPL-05 DEFERRED.

---

## History — RUN5 reviewed; CI-10/11 OPEN; C6 recorder correction assigned / 2026-10-20 UTC

[RUN5 / 39435478971](https://github.com/Elefesys/ai-service-manager/actions/runs/39435478971), attempt1, completed2026-10-20T14:50:37Z:
**10SUCCESS, 1FAILURE**. User-confirmed one-use approval6292650855 CONSUMED ONCE;
exactly one expected-head/force=false FF, no rerun/retry/dispatch/cancel.
Tested PR35 head efc1c8af12dfe8b0c4098c2bf6b6d085e1b35f0b, tree 27bf2b804d6e3cf32cb548fd61ac349209b2b0c1, actual merge
f747ca7570a39c4867e145263c4234b8e9504ee8; ordered parents
[e205e22051bc06295758b504d84699652b176c15,efc1c8af12dfe8b0c4098c2bf6b6d085e1b35f0b].

| Task / finding | Current status |
|---|---|
| C0-M3.1-NATIVE-CONTEXT-CI-RUN5 | COMPLETED/FAILURE: 10SUCCESS, 1FAILURE; full saved evidence reviewed |
| C6-M3.1-NATIVE-CONTEXT-UNIT-CLOCK-R1 | INTEGRATED / VERIFIED SOURCE+LOCAL UNIT; ordinary RUN5 unit confirmation; COMPLETE/HOLD |
| C0-NC-CI-09/P2 | CLOSED LOCAL, now also confirmed by actual ordinary RUN5 units |
| C0-NC-CI-08/P2 | CLOSED LOCAL; ordinary RUN4/RUN5 cleanup PASS; journal-loss probe remains local |
| C0-NC-CI-06/P2 | OPEN: generic802 terminal, 713PASSED, 89FAILED; 0 UNKNOWN |
| C0-NC-CI-07/P2 | OPEN: full generic/tail and all11 SUCCESS still unmet |
| C0-NC-CI-10/P2 | OPEN: formatter joins actual DDL dictionaries as strings;89 detailed failure records lost |
| C0-NC-CI-11/P2 | OPEN: PROVIDER generic case claims PROCESS_TURN during image preparation, before HTTP authorization checks |
| C6-M3.1-NATIVE-CONTEXT-FAILURE-EVIDENCE-R1 | TODO/ASSIGNED; SOURCE + ISOLATED LOCAL UNIT only; exact runner + test paths |
| C1/C2/C3/C5/C8/all other implementation and generic repair scopes | HOLD; no generic ten-path/helper repair or new runtime authorization |

Actual ordinary units: **2121 passed, 907 deselected, 4 warnings, 130 subtests passed in 397.72s (0:06:37)**. Generic802 ordered inventory unchanged;
907 integration partition=802+105 remains exact. Prior88 outcomes:
{"FAILED": 88}; prior47 UNKNOWN outcomes:
{"PASSED": 47}. New failed IDs count:
1. Detailed origin/phase limits are in
[current HANDOFF](tasks/M3_HANDOFF.md); complete terminal outcomes do not establish complete failure diagnostics or a
green gate. Full tail=NOT_RUN;
foundation execution={"cleanup_exit": 0, "primary_exit": 1},
issues7498bytes, clean-source PASS.

All802 case outcomes/2406 phases survive, but failures.jsonl is empty and89
EVIDENCE_WRITE_FAILED markers make evidence_failed=true. C0's exact pure
source_catalog -> foundation_failure reproduction gives TypeError at line2416:
717 actual index/revision/sql dictionaries were joined as strings; the unit
fixture had mocked a string list. CI-10 is an independently reproduced recorder
defect. CI-11's saved traceback is ready/image setup before role mutation or
authorization assertions; no product authorization defect is inferred. Both
remain OPEN. All47 previous UNKNOWN and all12 potentially vacuous negatives
have observed PASS; the12 still need intended-origin/positive-control evidence.

Native112/336/105 and167functions/45tables/635columns, runner363+130,
browser398+54, entire durable, Docker29 compatibility and all6 migration shards
PASS. All10 GitHub archive sizes/digests and exact294-file current trees checked;
historical archives, source/schema pairing and owned cleanup verified.

All11 original attachments now available; all17 copies including duplicates
match manifest and docs/architecture byte-for-byte. Prior missing-six limitation
resolved. Originals stay the baseline; task/decision/HANDOFF/status docs evolve.

C6 receives only the two-path recorder correction in HANDOFF and the C0
assignment comment at its exact post-run base/tree. Preserve actual catalog
shape, privacy/frame/record limits, existing nonzero/fault/cleanup behavior,
all363 runner and2121 ordinary cases+130subtests and unchanged inventories.
Require real producer-to-formatter/journal RED-to-GREEN and complete locked
local units. No PG/Docker/Actions or generic/production changes; return then
HOLD. C2 saved-log reconciliation and CI-11 diagnosis are later scopes.

This coordination commit changes only HANDOFF/register on preparation
c0/m3-1-native-context-ci-r5; it is not the tested PR35 source. PR35 remains
OPEN Draft/BLOCKED at efc1c8af12dfe8b0c4098c2bf6b6d085e1b35f0b; main e205e220/schema0012 and
stock af7482dede085bc033e3fee34f9a2425124351ee unchanged. M3 IN_PROGRESS;
user owns merge. D1/D2/D3/prior closures/caps retained, enforcement UNVERIFIED,
IMPL-05 DEFERRED. Later M3/M4 and live/account/deployment scopes remain separate.

---

## History — CI-09 CLOSED LOCAL; C6 accepted; diagnostic RUN5 prepared / 2026-10-20 UTC

C0 accepts [C6 UNIT-CLOCK-R1 return6291541015](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6291541015)
as INTEGRATED / VERIFIED SOURCE + ISOLATED LOCAL UNIT only. Exact accepted commit
1a3295a43434142a0642f473bf5b12b6f0197b2a,tree0b86b377f1fae3812cfb2d6f40c8742abdfaab98,
sole parent86c62f6876b093fc9e0d9306630981e569223810. One test file,+147/-13;
293 other leaves/modes exact. C0's prepared c0/m3-1-native-context-ci-r5 adds only
HANDOFF/register with sole parent accepted C6; exact final commit/tree are in
the C0 acceptance/proposal comment. No execution branch moved by preparation.

| Task / finding | Current status |
|---|---|
| C6-M3.1-NATIVE-CONTEXT-UNIT-CLOCK-R1 | INTEGRATED / VERIFIED SOURCE+LOCAL UNIT; COMPLETE/HOLD |
| C0-NC-CI-09/P2 | CLOSED LOCAL: synthetic unit clocks independent of host epoch; operational guards unchanged |
| C0-M3.1-NATIVE-CONTEXT-CI-RUN5 | PROPOSED/PREPARED; NOT AUTHORIZED / NOT RUN |
| C0-M3.1-NATIVE-CONTEXT-CI-RUN4 | Historical COMPLETED/FAILED:10SUCCESS, foundation unit FAILURE before generic |
| C0-NC-CI-06/P2 | OPEN: RUN3 latest generic667PASS+88FAIL/47UNKNOWN; RUN4 generic NOT_RUN |
| C0-NC-CI-07/P2 | OPEN: full generic/tail and all11 actual SUCCESS not established |
| C0-NC-CI-08/P2 | CLOSED LOCAL; ordinary RUN4 owned cleanup also PASS; journal-loss probe local |
| C2 generic repair; C1/C2/C3/C5/C6/C8 and other implementation tasks | HOLD; no generic repair scope issued |

C0 independent full ordinary unit selector: **2121 PASS +130 subtests PASS,
907 integration deselected,4 warnings,368.71s,exit0** on exact C6 source.
All2103 prior unit IDs preserved in order,+18 additions,runner363 included;
no failed/error/skipped/xfail cases. Independent base RED at0/490.452973924 and
corrected GREEN confirm the same original nodes. C6 complete2121+130/385.07s,
32/32 corrected epoch matrix,144 evidence hashes and exact294-file archive checked.
All171 unrelated definitions, original asserts/decorators/imports/globals,
operational consumers/controllers/clocks/caps unchanged; specific refusal origins
and905.198142485 control preserved. Ruff/format/diff checks PASS.

Generic802/native112 inventories unchanged; constructed source pairing verifies
all4 components/167functions/45tables/635columns. No new Docker/PG/Actions evidence.
Only five originals available this turn were checked as attachments; six failed
to load and are explicitly unverified as attachments. All11 accepted Git copies
match the manifest. [Current HANDOFF](tasks/M3_HANDOFF.md) records exact scope,
commands/results/hashes, missing-attachment limitation and next-run conditions.

RUN5 proposes one expected-head/force=false FF of Draft PR35 execution branch
c0/m3-1-native-context-ci-r1 fromcf9d037dbf605ec01bc81306a546cac54a3f7f91 to the
exact prepared candidate, first automatic synchronize run/attempt1 only, after
new explicit approval and fresh candidate/main/no-active-run checks. RUN4 approval
6290230660 is CONSUMED. No rerun/retry/dispatch/cancel or source change in-run.
Purpose is complete unmodified generic802 diagnostics, including47 UNKNOWN;
88 prior failures are unfixed. All11 jobs and individual caps unchanged:
durable25 then foundation45, native20/payload1080, state/browser/compat25,
S600/P720/fixed120/+480/supervisor1200/cleanup90. No generic repair assignment.

PR35 remains Draft/BLOCKED atcf9d037; main e205e22051bc06295758b504d84699652b176c15/
schema0012 and stockaf7482dede085bc033e3fee34f9a2425124351ee unchanged.
M3 IN_PROGRESS; user owns merge. D1/D2/D3/prior closures retained, enforcement
UNVERIFIED, IMPL-05 DEFERRED; account/live/deploy and later M3/M4 scopes separate.

---

## History — RUN4 FAILED before generic; CI-09 unit clock OPEN / 2026-10-20 UTC

[C0 RUN4](https://github.com/Elefesys/ai-service-manager/actions/runs/39418189410),
attempt1: **10 SUCCESS / 1 FAILURE**, completed12:19:24 UTC. One-use approval
[6290230660](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6290230660)
CONSUMED; no rerun/dispatch/retry/cancel. Tested PR35 head
cf9d037dbf605ec01bc81306a546cac54a3f7f91, merge
9e9e4d617cbbcbab84d8dfbec7698c1a9defb5ef, tree
9dc0f1e70a1b6a29ce9667ebae662a58ad07e11b; ordered parents
[e205e22051bc06295758b504d84699652b176c15,cf9d037dbf605ec01bc81306a546cac54a3f7f91].
Main/stock unchanged; PR35 Draft/BLOCKED; M3 IN_PROGRESS; user owns merge.

| Task / finding | Current status |
|---|---|
| C0-M3.1-NATIVE-CONTEXT-CI-RUN4 | COMPLETED/FAILED:10SUCCESS, foundation FAILURE before generic |
| C6-M3.1-NATIVE-CONTEXT-FOUNDATION-CI-R4 | INTEGRATED/VERIFIED SOURCE+LOCAL; actual durable25min and ordinary failure cleanup pass; complete foundation still blocked |
| C0-NC-CI-08/P2 | CLOSED LOCAL; ordinary actual owned cleanup also PASS, journal-loss probe remains explicitly local |
| C0-NC-CI-09/P2 | OPEN: unit fixture now-601 becomes negative on fresh low-epoch runner |
| C6-M3.1-NATIVE-CONTEXT-UNIT-CLOCK-R1 | TODO/ASSIGNED; sole new source+isolated LOCAL unit scope, one test file; HOLD after return |
| C0-NC-CI-06/P2 | OPEN: RUN4 generic802 NOT_RUN; RUN3 latest755 terminal=667PASS+88FAIL,47UNKNOWN |
| C0-NC-CI-07/P2 | OPEN: executed journals retained, but full generic/tail and all11 SUCCESS not established |
| C2 generic diagnostic / proposed repair | Accepted SOURCE+SAVED DATA; generic ten-test-path+helper write-set remains unassigned/HOLD |
| C1/C2/C3/C5/C8 and other tasks | HOLD |

Foundation unit2102PASS/1FAIL/130subtestsPASS/406.85s. Sole failure is
`test_control_budget_exhaustion_and_file_guards`: expected EXHAUSTED, actual
CONTROL_BUDGET_CLOCK, started_at=-110.54702607600001. C0 exact-source constructed
local probes reproduce the low-epoch defect and separately establish related
now-30/now-430 fixture assumptions. Do not relax operational clock/budget guards.
Full host/backend executed-prefix records persist; primary1/cleanup0,
issues empty, clean-source PASS. All generic sinks empty because generic was
never entered; no new generic verdicts. Native112/336/105/catalog167/45/635,
runner363+130, browser398+54, Docker29 compatibility and all6 migration shards PASS.

[Current HANDOFF](tasks/M3_HANDOFF.md) contains exact job/artifact hashes,
independent source/evidence checks, CI-09 diagnosis and complete C6 scope.
C6 branch c6/m3-1-native-context-unit-clock-r1 starts from the exact C0 docs
commit/tree in its task comment (sole parent cf9 above). Only unit clock fixtures
and directly related tests in tests/test_telegram_egress_migration.py may change;
operational consumers/controllers/clocks/caps, generic/native inventories and
all production/CI files remain fixed. Full locked non-integration validation
preserves2103 old cases+130subtests and inventories additions. No Docker/PG/CI,
execution-ref movement, new PR, merge or external/live action. Later ordinary
CI needs new exact source review and one-use approval; RUN4 grants no retry.

This C0 post-run docs commit is not the tested PR35 source. Earlier closures,
D1/D2/D3, all caps, IMPL-05 DEFERRED and enforcement UNVERIFIED retained.

---

## History — C6 foundation CI-R4 accepted; CI-08 CLOSED LOCAL; diagnostic RUN4 proposed / 2026-10-20 UTC

C0 accepts [C6 CI-08 return6289282472](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6289282472)
and its parent foundation CI-R4 implementation as **INTEGRATED / VERIFIED
SOURCE + ISOLATED LOCAL CHECKS only**. **CI-08/P2 (C0-NC-CI-08) CLOSED LOCAL**:
the exact previous failure is independently reproduced GREEN with actual shell/
runner and inert commands. Real Docker cleanup/runtime behavior remains a later
gate. C6 is COMPLETE/HOLD; C1/C2/C3/C5/C8 and all other implementation tasks HOLD.
CI-06 and CI-07 remain OPEN; whole native integration/PR35 BLOCKED; M3 IN_PROGRESS.

| Binding | Exact value |
|---|---|
| Accepted correction | cbbfce1fb492b164220d5d9d064037216e28e0e1 |
| Correction tree / sole parent | c7bdbb4793c4128492acd1e308fc2c120b29f392 / b02a421bee23f53affb03b310cb8078393b68592 |
| Initial implementation / tree | b02a421bee23f53affb03b310cb8078393b68592 / fd373b323e819b1c3c95dfae466d08c9cd4c6b01 |
| Initial implementation parent | 427bcd4259c35e3c775a40afadf9a97fab9507ec |
| C0 integration ordered parents | accepted C6 cbbfce1 above; prior C0 coordination2280b694915bf7a50cbeb3e9eb12603dd7c52c68 |
| Prepared integration ref | c0/m3-1-native-context-ci-r4; exact final commit/tree in C0 PR34 acceptance/proposal |
| Frozen PR35 / execution branch | 59c9fce52bdaae54f50cdb847a378d47f75c642b / c0/m3-1-native-context-ci-r1 |
| Frozen main / stock | e205e22051bc06295758b504d84699652b176c15 / af7482dede085bc033e3fee34f9a2425124351ee |

### Independent correction evidence

C0 checked the exact three-path +445/-15 correction and all294 remote bytes/modes;
other291 leaves match the parent. Initial259 runner cases were preserved in338;
all338 prior identities and every preexisting test definition/assertion remain
unchanged in363. Only foundation_step/foundation_cli existing runner definitions
change; the other64 existing definitions and existing globals/caps remain exact.
The full generic selection/partition/native/event/source guards remain unchanged.
Workflow/check_backend and all3 CI input hash bindings are byte-exact to b02a421.
Original11 attachments/manifest/repo, full contract and both accepted reports are
unchanged. All58 C6 evidence-manifest entries were independently hash-checked.

C0's independent full runner execution: **363 PASS +130 subtests PASS,106.35s**,
Python3.13.12/all58 installed distributions match uv.lock, source imports from a
separate C0 checkout. Bytecode caches remain outside the checkout. Two existing
pytest configuration/deprecation warnings; no skips/xfails/failures. Ruff check,
format, compileall, shell syntax and diff-check exit0. Constructed clean source
pairing passes all4 roles and167functions/45tables/635columns; no installed DB,
runtime approval or actual catalog claim follows from that source proof.

| Independent actual shell/runner probe | Checks | Actual down | Final exit | execution.json |
|---|---:|---:|---:|---|
| Prior b02a421, delete cases.jsonl during checks | 1 | 0 | 17 | empty; historical RED |
| Corrected cbbfce1 control | 1 | 1 | 17 | primary17/cleanup0 |
| Corrected cbbfce1, same deletion | 1 | 1 | 17 | primary17/cleanup0/evidence_failed=true |

Both corrected commands target exactly their own admitted checks project. The
full suite additionally exercises journal replacement, mode/symlink/binding/
directory faults, success-with-evidence-failure, primary17, direct shell-PID
TERM/INT, invalid initial ownership, absent inherited descriptor, fixed command
scope and90s timeout. Initial admission remains fail closed. After admission,
parent shell memory carries the pinned cleanup authority through FD4; later
diagnostic files cannot grant new authority. Available original sinks retain
their inode/UID/mode checks; missing or foreign files are never recreated.

| C0 evidence | SHA256 |
|---|---|
| Independent JUnit | f8e0686e9d72fdc720b6f198ad87c0167f68e81f5e96369a7416091e39fb53ae |
| Independent unit log | 59524a160f1d34c021b0be6a788ea0258a2318175908f9549176b9bb4fd19072 |
| Independent cleanup control/fault JSON | 101478aec7fb79eb55a7cedb4f5157cb25d686a875c2874b8a6e5a3628e0e102 |
| Independent cleanup probe summary log | 87ed04f20977c9a5755b1cc575f81569d70711787aadf6c2c37ae79b8f6a1a2a |

Integration preserves every accepted C6 file verbatim and changes only C0
HANDOFF/register relative to cbbfce1; prior coordination history is retained.
Final294 leaves,292 protected leaves, exact tree/ordered parents, clean checkout
and constructed source pairing must be verified before the C0 ref advances.

### Concrete next proposal — one unmodified full-inventory diagnostic CI

**C0-M3.1-NATIVE-CONTEXT-CI-RUN4 is PROPOSED/PREPARED, NOT AUTHORIZED and NOT RUN.**
The previous RUN3 one-use approval6267864984 is consumed. Current C6 assignment
6288734136 authorized source/local checks only. No PR35/execution ref movement
or actual PG/Docker/Actions execution is authorized by this acceptance document.

Proposed action after separate explicit approval: one expected-head/force=false
fast-forward of the existing Draft PR35 execution branch from59c9fce to the exact
prepared C0 candidate, causing only its first automatic pull_request/synchronize
run/attempt1. Verify main remains e205e220 and no active PR35 run would be
cancelled; otherwise stop. Record the actual merge SHA, exactly ordered parents
[main,candidate], equal candidate tree, event/run/attempt/jobs/artifact identities.
No manual dispatch/rerun/retry/cancel, second source mutation, new PR, main/stock
movement, repository settings, merge, deployed host or account action is proposed.

Purpose: obtain actual immediate failure/phase evidence for the unmodified
generic802 and terminal outcomes for the47 previously UNKNOWN cases, while
exercising the accepted evidence/job boundary. Use the existing complete entrypoints;
do not build a new diagnostic selector or hide cases to produce a green result.
The88 previous failures have not been fixed; this is a diagnostic run, not a
claim that the full gate will pass. No source patch occurs during execution.

This proposes the already accepted11 expanded jobs: whole normal durable25min,
then dependent foundation45min with fresh resources/full units/generic802/full
tail; other9 jobs unchanged. Serial job allocation is at most25+45min excluding
queue time, not an increased individual cap or a guaranteed completion estimate.
Native20min/payload1080s, state/browser/compat25min, originalS600/P720/fixed120/
+480/supervisor1200/cleanup90 and all individual limits remain unchanged.
Disposable Actions LOCAL/TEST only, no production/account/VM/provider/S3/Telegram/
LLM/deployment. No PostgreSQL/Docker/Actions execution occurred during preparation.

C0/C2 must review the actual failure location/SQLSTATE/constraint and phase records
against the accepted nine-family taxonomy before finalizing owner repair scopes.
This initial unmodified full-inventory capture does not automatically supply every
C2 report section8 fact: valid-V2 controls, intended failure origins, per-case
schema/role/profile and historical phase teardown may still require separately
scoped probes. All12 potentially vacuous negative cases retain their observed
status until intended-origin controls exist. No blanket stale-test classification.

CI-06 cannot close without complete current0013/OFF generic802 with retained
historical phases/assertions. CI-07 cannot close on partial journals or skipped
tail: all11 actual SUCCESS at one exact source, each foundation independently,
full native112/336/105/catalog167/45/635, full tail, clean/cleanup/evidence gates
remain required. A failed durable prerequisite plus skipped foundation is failure.
Administrative branch enforcement remains UNVERIFIED (prior403/rulesets[]);
no protection settings changed. IMPL-05 remains DEFERRED.

Both accepted source diagnostic reports and RUN3 historical9 SUCCESS/foundation
CANCELLED remain. Generic755 terminal outcomes=667PASS+88FAIL,47UNKNOWN is still
the latest actual ordinary PG evidence. Prior native/runtime/UI/CI closures,
D1/D2/D3 and all clocks retained. C2 ten-test-path+helper repair remains unassigned.
A08/P01/P05/renewal/collector/account/A12/M4 later. User owns merge.

---


## History — C6 CI-R4 initial review and CI-08 correction / 2026-10-20 UTC

C0 reviewed [C6 return6288482681](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6288482681).
[C0 disposition and exact correction6288734136](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6288734136):
**CHANGES REQUESTED, one reproduced cleanup defect CI-08/P2 (C0-NC-CI-08).**
Returned implementation remains REVIEW, not INTEGRATED or runtime VERIFIED.
**C6-M3.1-NATIVE-CONTEXT-FOUNDATION-CI-R4 is IN_PROGRESS for this correction only.**
C2/C1/C3/C5/C8 and all other tasks HOLD. CI-06/07 remain OPEN; whole native
integration and Draft PR35 BLOCKED; M3 IN_PROGRESS.

| Source binding | Exact value |
|---|---|
| Reviewed C6 commit | b02a421bee23f53affb03b310cb8078393b68592 |
| Tree / sole parent | fd373b323e819b1c3c95dfae466d08c9cd4c6b01 / 427bcd4259c35e3c775a40afadf9a97fab9507ec |
| C6 correction branch | c6/m3-1-native-context-foundation-ci-r4; exact start b02a421 above |
| C0 coordination branch | c0/m3-1-native-context-ci-r4; this update changes only HANDOFF/register from427bcd42 and does not integrate the five C6 files |
| Frozen PR35 / main / stock | 59c9fce52bdaae54f50cdb847a378d47f75c642b / e205e22051bc06295758b504d84699652b176c15 / af7482dede085bc033e3fee34f9a2425124351ee |

### Independent source/local verification

C0 reconstructed a separate clean checkout, checked all294 remote bytes/modes,
the exact five-path +2262/-32 scope and all289 protected leaves. Original11,
full M3_CONTRACT, both accepted diagnostic reports and C0 documents are unchanged
by C6. All24 entries in C6's evidence manifest hash correctly. Exact CI hashes
and constructed native_host_source pairing pass for all4 components and the
167function/45table/635column catalog. This is source verification, not a new
installed PostgreSQL catalog or runtime approval.

C0 independently ran the runner suite using frozen Python3.13.12, all58 installed
distributions matching uv.lock and imports from C0's own checkout: **338 PASS,
130 subtests PASS,131.66s**, all259 baseline cases retained. Two pytest
configuration/deprecation warnings; no failures. Ruff check/format, compileall,
shell syntax and git diff-check exit0. The additional focused C0 process probe
uses only temporary Git repositories and inert command stubs; no real Docker,
PostgreSQL, build, browser, service, Actions or live endpoint was executed.

| C0 evidence | SHA256 |
|---|---|
| Independent JUnit | 6064ab7874155e08175ef63fabb30d4b8b3016821796992ed567bd0f8b3c27aa |
| Runner log | 44c9c0f253f3a7467e8e86a2e6bcdacf17ce26baf8b8b07aa3618546c2efb704 |
| Cleanup control/fault JSON | 58f1dbf88ecc654adb49ef4710541aecb1f9396e71613834ac9158fc23af7789 |
| Cleanup probe summary log | d1d381bc1d4ce001ccc4332e568696f8a30d3555019ac33cb950ece62759a1fb |

### CI-08/P2 — post-admission diagnostic loss blocks owned cleanup

foundation_step constructs foundation_store before its reporting-error handler
and child command. FoundationEvidence opens/pins every evidence file. The ci.sh
EXIT trap routes cleanup through that same step. If cases.jsonl disappears after
valid admission and checks starts, the cleanup wrapper refuses before invoking
docker compose down. This violates preserved bounded owned cleanup; reporting
failure must fail acceptance without disabling cleanup of already-owned resources.

C0's actual unchanged ci.sh --foundation-core/runner with inert commands:

| Probe | checks | cleanup wrapper | compose-down stub | Exit | execution.json |
|---|---:|---:|---:|---:|---|
| Control: checks returns17 | 1 | 1 | 1 | 17 | primary17/cleanup0 |
| Same checks removes only cases.jsonl, returns17 | 1 | 1 | 0 | 17 | empty |

Reproduction and exact insertion into the existing foundation_commands fixture
are in C0 comment6288734136. Counting only the wrapper would miss the defect.
The existing append-error test supplies an already constructed store and does
not cover this constructor failure. The primary17 is preserved correctly.
This finding is a local source/process result, not evidence of a real resource leak.

### Sole active correction and acceptance boundary

C6 continues its own returned candidate b02a421 in a separate clean checkout;
only scripts/ci.sh, scripts/native_context_db_catalog.py and
tests/test_native_context_db_runner.py may change. The workflow/check_backend
and their current bindings remain byte-exact. Other291 leaves, original sources,
reports/contracts/production/fixtures/locks/C0 documents are frozen. Use the
exact comment6288734136 for scope; do not merge coordination changes into the
three-file correction or start dependent implementation from this unaccepted code.

Preserve initial source/evidence/foreign-UID/path/inode/symlink/digest refusal
before resources. Establish cleanup authority before resources and keep it
independent of later diagnostic journal health: loss/replacement/reopen failure
must still attempt exactly the trusted already-owned cleanup, bounded90s. Do not
derive authority from an untrusted replacement binding, adopt resources, broaden
the cleanup target or add retries/prune/bypasses. Preserve primary failure and
cancellation; otherwise-successful work with missing evidence must fail.

Required regression: control and post-admission journal loss/replacement invoke
the same owned down once, primary17/cancellation remain, success plus evidence
failure stays nonzero, and foreign evidence still refuses before resource work.
Retain338 cases/130subtests and all original assertions; add only focused inert
regressions. Allowed work is frozen local source/static/runner/stub checks only.
Return exact corrected commit/tree/sole parentb02a421, three-path subset/protected
leaf proof, clean source pairing, actual commands/counts/hashes and RED-to-GREEN
proof on PR34, then HOLD. C0 integrates only after corrected source acceptance.

The accepted policy remains11 required expanded jobs: whole normal durable25min
then dependent foundation45min, fresh resources, full generic802 and full tail;
other9 unchanged. No-argument ci.sh remains the complete gate. This design is in
the unaccepted C6 candidate; frozen PR35 still has10 jobs. All existing caps and
native20min/payload1080s/S600/P720/fixed120/+480/supervisor1200/cleanup90 remain.
All11 actual SUCCESS at the exact later source, each foundation job independently,
full clean/cleanup/evidence gates are still required; dependent SKIPPED is not PASS.
Administrative protection remains unverified (prior GET403/rulesets[]); no settings
changed. IMPL-05 remains DEFERRED.

Both earlier diagnostic reports remain accepted SOURCE+SAVED-DATA only. RUN3
39256948310/attempt1 retains9 SUCCESS/foundation CANCELLED at45min; generic802
has755 terminal outcomes=667PASS+88FAIL and47UNKNOWN, no recovered original error
chains. Nine families remain source hypotheses. After corrected source acceptance,
separately authorize C2 section8 bounded actual LOCAL/TEST diagnosis, then scoped
owner fixes and full generic802/native112/336/105/catalog/full-tail/all11 gates.
C2's ten-test-path+helper proposal remains unassigned. No hidden0012 substitution.

PR35/main/stock refs unchanged. No dispatch/rerun/cancel/new PR/merge/deployment
or real Docker/PG/services/build/browser/VM/provider/Telegram/S3/LLM is authorized
by this review/correction. Prior one-use approvals remain consumed; D1/D2/D3 and
earlier closures retained. A08/P01/P05/renewal/collector/account/A12/M4 later.
User owns merge.

---


## History — diagnostic acceptance and initial C6 CI-R4 assignment / 2026-10-20 UTC

C0 accepts [C2 diagnostic return6269738186](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6269738186)
and [C6 budget/evidence return6269543868](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6269543868)
as **INTEGRATED / VERIFIED SOURCE+SAVED-DATA only**. Their diagnostic tasks are
complete; C2 is HOLD. **C6-M3.1-NATIVE-CONTEXT-FOUNDATION-CI-R4 is the sole ACTIVE
task, source implementation/local isolated verification only.** C1/C3/C5/C8 and
all other implementation tasks remain HOLD. CI-06/P2 and CI-07/P2 remain OPEN;
whole native integration/PR35 stays BLOCKED and M3 IN_PROGRESS.

### Accepted report/source evidence

| Return | Exact source / sole parent / scope |
|---|---|
| C2 | aca4f9e5ad8bb8888f580dfa8102e065b2950de7; tree bca69e7c1341f31869d22dc7eac3702c24cf95c1; parent 9ec5508e13a60962a4b2fded1d8a582cd1e6346b; only docs/tasks/M3_NATIVE_CONTEXT_GENERIC_PG_DIAG.md, +789/-0 |
| C6 | e1f5cc77659bc73f82a473bd1543cf8f2200b99d; tree 7ca0266aa5fd45dc95715fd0b3ea004a7d5e103e; same parent; only docs/tasks/M3_NATIVE_CONTEXT_FOUNDATION_BUDGET_DIAG.md, +499/-0 |

C0 reconstructed both exact report trees and commits, proved every preexisting292
leaf unchanged, verified both report SHA256 values and all11 canonical attachments
against SOURCE_MANIFEST/repository. Full M3_CONTRACT remains byte-exact
fe2eb4ef2469ccb14b7147017c3c81066cde1b8a6ad60acbf73922a15e3ace5f.
C0 downloaded and hash-checked RUN3 foundation12191528180 and native12188761326;
both source archives independently rebuild candidate tree
c5941d30aba59fe68f07b86f96c1cd8ae9c55c9a from292 bytes/modes. Actual foundation
job log hash8791be4f230d35a6a2ebba3d1d767af7ef1ac7c98a1138effee381428af4f79a
matches C6. Both log representations match all ordered755 outcomes and full802
inventory. All88 failed IDs/definition lines/family assignments and all47 UNKNOWN
IDs were independently checked; first FAIL13:26:51.337Z, last terminal13:48:49.259Z.

Nine source-supported families account for88 FAIL as5+1+56+3+6+1+7+1+8.
These remain hypotheses about actual first exceptions, not recovered traces or
proof that all failures are stale tests. C0 independently reconstructed the
TRUNCATE FK closure22→31 (nine missing relations), confirmed fresh ingress only
converts codec2 on0012, and checked current0013 readiness versus historical0012
positive assumptions. Three write-fault and nine malformed-input PASSED cases
may fail before their intended target; retain their observed statuses and require
positive/control/error-origin proof in later validation. All47 tenancy/security/
transaction outcomes remain UNKNOWN; no speculative test_tenancy_* edits.

Pure current source_catalog equals the saved native expected catalog. Its saved
function/OID/catalog/profile comparison passes167functions/45tables/635columns,
profile c045a59f86201a244ed0d43fbe22aa8cd72fddd346d770706c6ab3b92ee9a411.
Saved112 native cases/336 phases/105 resets were rechecked. This is reanalysis of
RUN3, not new PostgreSQL or runtime evidence. C0 ran no product tests, fixtures,
Docker, browser, service, Actions, VM, Telegram, S3, LLM or deployment.

### C0 decision: narrow execution-boundary change, explicitly accepted

The whole normal durable visible envelope is1005.260s; it precedes an incomplete
backend prefix1659.763s with47 generic outcomes and the complete post-PG tail
still unknown. C0 accepts C6's whole-lane separation, **10→11 expanded required
jobs**, as a bounded CI-07 repair. This revises only the current orchestration
count/boundary; historical nine/ten-job receipts remain historical. It does not
reopen IMPL-05 or general CI optimization, reduce coverage, reset a clock or
increase an existing per-job/inner cap. No claim of a complete45min fit is made.

| Required job | Responsibility / accepted policy |
|---|---|
| New foundation-durable,25min | Fresh source/resources; entire normal durable gate, all wire checks and six complete lifecycles, owned cleanup, source/evidence/archive |
| Existing foundation,45min | needs: [foundation-durable]; fresh source/resources; complete units, exact generic802, migration/base→head/contracts/two wheels/storage/service/HTTP tail, cleanup/source/evidence/archive |
| Other existing9 jobs | Unchanged browser, Docker29 compatibility, all6 normal/Docker29 image/intent/state matrix jobs and unconditional same-commit native reusable job |

Foundation must not start resources after failed/cancelled durable. A skipped
dependent foundation is not acceptance. C0's later candidate/main acceptance
requires **all11 actual SUCCESS at one exact tested source**, including each of
foundation-durable and foundation independently, clean-source gates and owned
cleanup. Repository rulesets GET returned[]; main branch-protection read returned
403 Resource not accessible by integration. Administrative enforcement therefore
is UNVERIFIED, not absent or configured. No repository protection setting is
changed by this decision; it does not block source implementation or waive the
manual all11 gate/user-owned merge. Verify administrative enforcement separately
at premerge if needed; never claim it follows from workflow YAML or needs.

No-argument scripts/ci.sh remains the full combined gate for storage-images.yml
and bootstrap callers. Only closed --normal-durable and --foundation-core routes
are added; no environment bypass, arbitrary selectors, resume offsets, resource
sharing/adoption, caching, sharding, retries or lifecycle splitting. Native20min/
payload1080s, state/browser/compat25min, foundation45min, original S/600/P720/
fixed120/+480/supervisorS+1200/cleanup90 and every individual cap remain exact.
The new serial25+45 allocation is explicit; request clocks never cross the job
boundary because the whole durable lane moves intact.

### Sole next task and later sequence

C6-M3.1-NATIVE-CONTEXT-FOUNDATION-CI-R4; branch
c6/m3-1-native-context-foundation-ci-r4. Exact base/tree are this combined C0
preparation, published in the canonical task comment on PR34 before work starts.
Preparation contains both report blobs unchanged and updates only HANDOFF/register;
all290 other original leaves remain exact,294 total. C0 integration ref is
c0/m3-1-native-context-ci-r4. C6 may modify only these five existing paths:

1. .github/workflows/ci.yml
2. scripts/ci.sh
3. scripts/check_backend.sh
4. scripts/native_context_db_catalog.py
5. tests/test_native_context_db_runner.py

Implement the accepted complete routing and immediate bounded sanitized generic
phase/failure evidence from C6 report sections4–7. Retain exact collection/order,
three complete native exclusions, partition proof, original pytest exit and
cancellation. Persist existing inventories before fixtures, then start and actual
setup/call/teardown records; missing terminal phases stay INCOMPLETE. Evidence
must survive container removal while runner/always steps remain available, with
private host-owned validated files, flush/fsync and no arbitrary exception text,
SQL/DSN/parameters/locals/env/stdout/payload dumps in the new structured record.
Preserve primary failure when reporting/cleanup fails; successful execution with
missing required evidence fails a separate completeness gate. Source/cleanup and
archive success never convert failure/cancellation into PASS.

Update the exact changed CI_INPUT_SHA256 entries atomically with their inputs;
native-context-db.yml and its hash remain exact. Preserve all existing guard
negatives/event identity/parent checks and259 existing runner tests/130 subtests;
add only meaningful routing/signal/status/evidence/redaction/hostile-path tests.
No Dockerfile/Compose/lock/image/product/SQL/migration/test fixture changes.
Full C6 scope/validation is the canonical PR34 task, which does not authorize an
actual DB/CI run. Local frozen-environment static/isolated unit tests and stubbed
shell routing/cancellation checks are allowed; no real Docker/PG/service/build/
browser/Actions/VM/provider execution. Return REVIEW, then HOLD.

After C0 accepts C6's exact implementation, separately authorize bounded actual
LOCAL/TEST diagnostic execution to obtain C2 section8 facts at unchanged test
source. C2's ten-test-path+one-helper proposal is **not yet an implementation
assignment**. Then issue small owner-specific fixes and validate target-origin
negatives, full current0013/OFF coverage and strict paired historical phases.
Preserve every existing802 generic ID; no historical-only generic substitution,
no relaxing readiness/profile/grants, no deleting usage to downgrade and no
production/migration change without a distinct finding and C0 scope.

PR35/execution remains59c9fce52bdaae54f50cdb847a378d47f75c642b; main remains
e205e22051bc06295758b504d84699652b176c15/schema0012; stock remains
af7482dede085bc033e3fee34f9a2425124351ee. RUN3 approval6267864984 consumed once.
No rerun/dispatch/retry/cancel/new PR/merge/deployment is authorized in this step.
D1/D2/D3/prior closures retained; account/A08/P01/P05/renewal/collector/A12/M4
remain later. User owns merge.

---


## History — RUN3 diagnostic issuance / 2026-10-19 UTC

[C0 final RUN3 disposition6268965488](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6268965488).
**RUN3 completed9 SUCCESS/foundation CANCELLED; PR35 Draft/BLOCKED.
CI-03/04/05 CLOSED LOCAL/TEST. CI-06 generic PG and CI-07 foundation budget OPEN.
C2 generic-PG and C6 foundation diagnostic tasks ACTIVE/source-only.
C1/C3/C5/C8 and prior implementation tasks HOLD. M3 IN_PROGRESS.**

Frozen PR35 candidate59c9fce52bdaae54f50cdb847a378d47f75c642b,
treec5941d30aba59fe68f07b86f96c1cd8ae9c55c9a. Actual RUN3 tested merge
b6cf7fb41297c18ad72da0e22f9694083f76737a,ordered parents
[e205e22051bc06295758b504d84699652b176c15,59c9fce52bdaae54f50cdb847a378d47f75c642b].
Run39256948310/attempt1;approval6267864984 CONSUMED ONCE. No next run
authorized. Main e205e220/schema0012 and stockaf7482d unchanged.

C0 verified all10 actual checkout logs,9 ZIP hashes/sizes,9 current source
archives/all292 bytes+modes and2 frozen-P archives/all275 bytes+modes.
All9 successful clean-source gates PASS. Foundation clean step SKIPPED,
although its archived worktree status is empty and source bytes/modes exact.

Native118074514069 SUCCESS: actual stale advisory89aef741 from original event,
actual HEAD/GITHUB_SHA=b6cf7fb and parents [main,candidate] exact. All4
entrypoint diagnostics PASS,payload digest
8d834a1867f756f010f7b475282cddd78b2dbd427e565abc25656cbb3f79a99d.
This confirms RUN3 admission; missing RUN2 webhook is still not reconstructed.
Full112/112,336 phases,105 reset proofs,259runner+130subtests,full catalog
167/45/635/roles/ACL/body verifier and owned cleanup/source clean PASS.
Carrier596.031864702s,receipt652.391312361s,within unchanged caps.
C6 CI-R3 INTEGRATED/VERIFIED LOCAL/TEST for its bounded corrections.

Foundation real development image:1999unit PASS+130subtests,907deselected,
215.35s;real Git fixtures/strict25-route auth inventory pass. Ruff160/mypy64
PASS. CI-04 actual git prerequisite and CI-05 inventory correction verified.
Browser398frontend/14files+54Playwright45desktop+9narrow PASS; all4 image/
intent shards PASS. Both current durable lanes full6 lifecycles/45-table
before=after/UNKNOWN/wire1/Console/source images PASS. Both complete state
lanes retainedH/T/C/G/E/frozenP0012/T2/lateC3/owned cleanup PASS;P preparation
668.224612098s normal and703.116810121s Docker29 under unchanged720.
CI-01/02 closures retained.

Foundation118074513375 runs13:03:39→13:48:55Z;main step cancelled13:48:51Z
at the45min boundary. Build/durable ends near13:21:05Z;checks13:21:11Z;
units finish13:24:59Z;partition13:25:31Z;generic802 selected13:25:39Z.
First FAIL13:26:51Z. Actual ordered prefix755=667PASS+88FAIL across14modules;
47 remain without terminal outcome. No completed generic summary/JUnit/
tracebacks survived. Migration/base→head/contracts/wheels/service/HTTP
tail NOT REACHED. This is not a passing suite stopped only after completion.

| Finding/task | Disposition |
|---|---|
| CI-03/04/05 | CLOSED / VERIFIED LOCAL/TEST bounded corrections |
| CI-06/P2 | OPEN: generic802 current compatibility;88 observed FAIL,47 UNKNOWN |
| CI-07/P2 | OPEN: foundation45min budget and lost interruption diagnostics |
| C2-M3.1-NATIVE-CONTEXT-GENERIC-PG-DIAG-R1 | ACTIVE source-only report/proposal; no code fix |
| C6-M3.1-NATIVE-CONTEXT-FOUNDATION-DIAG-R1 | ACTIVE source-only report/proposal; no workflow fix |
| Whole native integration/PR35/M3 | BLOCKED pending full gates; no merge |

Source observations:check_backend upgrades0013;old ingress helper converts
codec2 only for0012;old exact42-table/Audit/TRUNCATE inventories and strict
0012 historical profile/reverse helpers need careful successor pairing.
These are source evidence/hypotheses,not missing actual exception traces.
Do not attribute all88 to one cause or alter production authority to satisfy
stale fixtures. All802 current/historical coverage must remain.

Foundation artifact12191528180/SHA256
e651e1120877459883c1e282b45036f95da748b8cbac6947dabd95ec58c37cf2;
native12188761326/SHA256
ffcff8403820e12694d1027ce31cad907deb6cae6aeedd11a4e578f0c9142961.
Full failed-module counts/actual88 IDs recoverable from ci.log; exact802
ordered inventory is in native partition-generic-pg.json. The47 are UNKNOWN.

New preparation changes only HANDOFF/register,sole parent59c9fce;290
protected leaves exact. Exact preparation SHA/tree in task comments.
New branches c0/m3-1-native-context-ci-r4,
c2/m3-1-native-context-generic-pg-diag-r1 and
c6/m3-1-native-context-foundation-diag-r1 start from this same base.
PR35/execution and prior C0-CI-R3 stay59c9fce;accepted owner refs stay fixed.

Only two new diagnostic reports may be produced. C0 independently accepts
proposed write sets and issues future bounded implementation/runtime scopes.
No new PG/Docker/browser/Actions,cap increase,blanket0012 rerouting,
skips/retries,source gate weakening or new PR. All clocks/caps/D1/D2/D3
unchanged;IMPL-05 broad optimization DEFERRED;account/A08/P01/P05/
renewal/collector/A12/M4 later. User owns merge.

Полные exact scopes/verification: M3_HANDOFF§0.1(C2),§0.2(C6).


## История — Текущий статус — C6 CI-R3/C1 CI-R1 INTEGRATED; C0 RUN3 / 2026-10-19 UTC

[C0 review6267813855](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6267813855)
accepts [C6 return6267631802](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6267631802)
and [C1 return6267256061](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6267256061).
**Both corrections INTEGRATED source; C1 bounded inventory VERIFIED LOCAL/TEST.
C0 prepares ordinary PR35 CI RUN3. C1/C2/C3/C5/C6/C8 HOLD. M3 IN_PROGRESS.**

| Binding | Exact value |
|---|---|
| Common preparation / parent of both returns | a85d7aaa03d0a28b06c02197072c4c22ed413820 |
| C6 CI-R3 / tree | 88e9919298dfd6ffd4fd5ac7083371e79ff8b90c / b7c682dd43a305b7dc5be957d77712327d9a04c0 |
| C1 CI-R1 / tree | f7bff2d61f5d49e2d0a7fd9a11883f9a192bb3b8 / 485a17e7aa727891528e8eb0fd2b43348840a969 |
| Combined implementation | 972e838c9f132ee1f4da0c66ec50bed5db179c22 |
| Combined tree | 044c4b775d93cb008acca01b4b0a8064c58caf52 |
| Ordered combined parents | C6 88e9919298dfd6ffd4fd5ac7083371e79ff8b90c, C1 f7bff2d61f5d49e2d0a7fd9a11883f9a192bb3b8 |
| Existing Draft PR35 execution branch | c0/m3-1-native-context-ci-r1 |
| Old PR35 head / future FF lease | 45253120875ba8107035c1eb27427cdc6f30364e |
| Frozen main / MATERIAL P | e205e22051bc06295758b504d84699652b176c15 / schema0012 |
| Frozen stock execution ref | af7482dede085bc033e3fee34f9a2425124351ee |

This preparation changes only HANDOFF/register as a sole child of the combined
implementation. Exact prepared SHA/tree and leased execution binding follow in
the canonical C0 RUN3 comment. C0 preparation ref c0/m3-1-native-context-ci-r3;
owner C6/C1 refs remain at the accepted returns. The existing PR35 is retained.

C0 independently verified all292 remote bytes/modes for each owner return and
combined source; clean exact commits/trees/parents, original11=manifest=repo,
full unchanged M3_CONTRACT. C6 exactly3 paths,+736/-87,289 protected leaves;
C1 exactly1 path,+7/-0,291 protected leaves; combined4 paths,+743/-87,288
protected leaves. All combined changed blobs equal their accepted owner bytes.
C6 evidence manifest60 entries/source archive and C1 published5 evidence hashes
match. All134 old runner IDs and130 subtests retained;125 additional cases.

CI-03 correction keeps actual HEAD==GITHUB_SHA/full clean bytes/modes/tree,
raw commit-header exact2 ordered parents=original event base/head, same repo
name/numeric ID/nonfork/open unmerged PR-to-main/ref/action/run/attempt.
Optional missing/null/current/well-formed stale merge_commit_sha is advisory;
malformed values refuse. No REST refresh/substitution/retry/head-only trust.
PASS/refusal diagnostics contain bounded validated operands, payload digest
and closed predicate reason; no arbitrary malformed values/event/secret dumps.
Refused secondary entrypoints never adopt/read retained lease; diagnostic
write failure retains primary refusal or fails before resource authority.
Constructed stale-advisory RED/GREEN does not recover the missing RUN2 webhook.

CI-04 correction adds only3 development-stage Dockerfile lines for minimal
real git install and apt-list cleanup. Runtime/shared toolchain/pins/locks
and every pre-existing development line exact. Shell syntax PASS; image
installation/runtime proof still requires actual RUN3, not source checking.

CI-05 correction adds exactly3 explicit accepted native owner-route literals
to existing exact sorted equality,25 routes total. Removing only assignment/
concatenation restores whole old AST. Auth7/schema0003/down0002/all existing
auth assertions/offline DB refusal/full generated OpenAPI byte equality exact.

Independent C0 combined verification: Python3.13.12/58 exact locked packages,
runner259 +9 real-Git host fixtures +24 auth =292 PASS,130 subtests PASS/8.15s,
0skip/xfail/failure/error. Ruff/check-format/compile3 paths and read-only
export_contracts --check PASS. Pure clean published source pairing all4
api/worker/scheduler/console and167 functions/45 tables/635 columns PASS.
Production collect-only907=802+105,112=7source+105PG; complete ordered IDs and
fixture guards equal unchanged base; no fixture execution. Ordered SHA256:
allPG8a39f48de61c848c697b394e45d24eba42c86990ea35146bd5d4205e64e04031;
genericbde64cc7fbfd35daa02e8141adcaec0723427ed6c2cfeef4b5e15402e8b1d283;
native7b3ae663595966409f0291fe9836753bf303a37b76c529c36df7dd0957a2cf0d.

| Task / finding / gate | Current disposition |
|---|---|
| C6-M3.1-NATIVE-CONTEXT-CI-R3 | INTEGRATED source; actual CI validation pending |
| C1-M3.1-NATIVE-CONTEXT-CI-R1 | INTEGRATED / VERIFIED LOCAL/TEST bounded inventory |
| C0-NC-CI-03/P2 | Source correction accepted; actual event/runtime closure PENDING RUN3 |
| C0-NC-CI-04/P2 | Source correction accepted; development-image closure PENDING RUN3 |
| C0-NC-CI-05/P2 | CLOSED LOCAL/TEST for strict route inventory; whole foundation pending |
| C0-NC-CI-01/02 | CLOSED in RUN2; retained exact historical proof |
| C0-M3.1-NATIVE-CONTEXT-CI-RUN2 | Historical FAILED8SUCCESS/2FAILURE; approval6266348523 consumed |
| C0-M3.1-NATIVE-CONTEXT-CI-RUN3 | PREPARED; separate exact one-use C0 execution comment follows |
| Full ordinary CI / whole native integration | PENDING; PR35 Draft, no merge |

RUN3 must use one leased FF of existing PR35 execution head and automatic
pull_request/synchronize attempt1. Actual GitHub merge ordered parents must
equal [frozen main,prepared candidate], tree equal candidate. No reuse of
RUN1/RUN2 approvals, manual dispatch/rerun/retry/cancel or source movement
during execution. No user merge or deployment is included.

Required all10 ordinary jobs/clean-source gates on one actual merge: complete
current durable6 lifecycles/45 tables in both lanes; full retained H/T/C/G/E
plus unchanged frozen P0012 MATERIAL replay and T2+lateC3 negatives in both
state lanes; full unfiltered foundation units/generic802PG/migration/contracts/
wheels/service/HTTP smoke; native259runner+130subtests/full112carrier/336phases/
105reset/catalog167/45/635/owned cleanup; frontend and54 real Playwright
45desktop+9narrow plus all4 image/intent shards. Counts describe complete
inventories, not caps or permission to filter mandatory work.

All clocks unchanged: native20min/payload1080s,foundation45/browser25/state25;
originalS/retained600/P720/fixed120/supervisorS+1200/cleanup90. Actual disposable
Actions LOCAL/TEST fixtures only. No shared lab/VM/account/Telegram/provider/
S3/LLM/renewal/deployment. D1/D2/D3 and prior closures retained; IMPL-05/broad
optimization DEFERRED; account/A08/P01/P05/renewal/collector/A12/M4 later.
Whole M3 IN_PROGRESS; user owns merge.


## История — Текущий статус — RUN2 FAILED; C6 CI-R3/C1 CI-R1 / 2026-10-19 UTC

[C0 final RUN2 disposition6266843739](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6266843739).
**PR35 Draft/BLOCKED; RUN2 completed8 SUCCESS/2 FAILURE.
C6 CI-R3 and C1 CI-R1 ACTIVE/source-only; C2/C3/C5/C8 HOLD. M3 IN_PROGRESS.**

Frozen PR35 candidate45253120875ba8107035c1eb27427cdc6f30364e,
treec250ae01ad5b41f387f1a624dd6a93f51716e4a5; actual tested merge
89aef741a79cf1285d7321666dfa9e0d22ec3a0e, ordered parents
[e205e22051bc06295758b504d84699652b176c15,45253120875ba8107035c1eb27427cdc6f30364e].
Run39246355268/attempt1 automatic synchronize; all10 checkout logs exact.
Approval6266348523 CONSUMED ONCE. No retry/rerun/dispatch/cancel/merge.

| Task / finding / gate | Current disposition |
|---|---|
| C6-M3.1-NATIVE-CONTEXT-CI-R2 | INTEGRATED and VERIFIED LOCAL/TEST for its bounded pairing corrections |
| C0-NC-CI-01/P2 | CLOSED: current0013 durable route; all6 lifecycles in foundation+Docker29 |
| C0-NC-CI-02/P2 | CLOSED: complete frozen P0012 MATERIAL replay in both state lanes |
| C0-M3.1-NATIVE-CONTEXT-CI-RUN2 | FAILED8SUCCESS/2FAILURE; full integration BLOCKED |
| C0-NC-CI-03/P2 | OPEN: native PR admission refuses before resources; actual webhook operands missing |
| C0-NC-CI-04/P2 | OPEN: development/checks image has no git |
| C0-NC-CI-05/P2 | OPEN: exact auth owner-route test omits3 accepted native endpoints |
| C6-M3.1-NATIVE-CONTEXT-CI-R3 | IN_PROGRESS/source-only;3 files; CI-03/04 |
| C1-M3.1-NATIVE-CONTEXT-CI-R1 | IN_PROGRESS/source-only;1 file; CI-05 |
| Current native112/336/105/catalog | NOT RUN in RUN2; prior RUN1 proof retained on its own merge |
| Generic802 PG/contracts/reproducibility/service smoke | NOT REACHED after failing full units |

C0 verified all9 ZIP digests,8 current archives/all292 bytes+modes and2 frozen-P
archives/all275 bytes+modes. Both actual MATERIAL reports pass the new reader:
correct current coordinator versus exact P, images/diagnostics/ACK-loss/recovery/
callers/owners/cleanup/clock. Full H/T/C/G/E/P and T2+lateC3 complete.
Preparation normal712.921579s(7.078421s remaining),Docker29697.971276s
(22.028724s remaining),within unchanged720;cleanup PASS. Both durable lanes
complete all6 lifecycles/full45-table before=after hashes,UNKNOWN/wire1/Console,
4 source image proofs each. Browser398 frontend/14files+54 Playwright45desktop+
9narrow and all4 image/intent shards PASS. Eight successful clean-source steps PASS.

Foundation full units:1858passed/7failed/9errors,907deselected,130subtests PASS.
Six SourceGuards failures+nine host Git fixture setup errors are FileNotFoundError
for git in development image. One other failure is tests/test_auth_contract.py:62:
actual25 owner routes versus22 expected; exact missing3 human-context routes.
C0 reproduced that RED offline; full generated OpenAPI already equals snapshot.
Frozen auth.v1 remains7 endpoints/schema0003. Foundation clean step was skipped;
its archived worktree status is empty and all source bytes/modes verified.

Native fails event_identity before commands/resources; cleanup entrypoint repeats
the refusal. Receipt REFUSED/NOT_RUN,carrier+catalog null,cleanup NOT_ATTEMPTED.
Actual Git merge parents/tree are correct. Source-only9-case matrix reproduces
the refusal by changing only an optional merge_commit_sha snapshot to the previous
merge; exact failed webhook operand is UNKNOWN because diagnostics omitted it.
Preserve actual event base/head/parents/ref/repository/HEAD authority; add safe
per-predicate evidence. Never substitute a later REST response for the event.

This preparation changes only HANDOFF/register,sole parent45253120;290 other
leaves exact. Exact prepared SHA/tree in canonical task comments. New isolated
C0 c0/m3-1-native-context-ci-r3, C6 c6/m3-1-native-context-ci-r3 and
C1 c1/m3-1-native-context-ci-r1 all start from that exact preparation.
PR35/c0-CI-R1 and c0-CI-R2 stay45253120;C6-CI-R2 stays62a85024.
No source implementation fix or next runtime execution is included in preparation.
C0 independently reviews both disjoint returns before combining and issuing a
fresh exact next CI binding. User owns merge; keep one existing Draft PR.

Main e205e220/schema0012,stockaf7482d and previous closures/D1/D2/D3/all caps
unchanged. No broad optimization/IMPL-05; account/A08/P01/P05/renewal/collector/
A12/M4 later. Exact task scopes follow; no other chats or agents activated.

Полные выдачи и критерии: M3_HANDOFF§0.1(C6),§0.2(C1).

## История — Текущий статус — CI-R2 INTEGRATED source; C0 ordinary CI RUN2 / 2026-10-19 UTC

[C6 return6266094297](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6266094297)
accepted by [C0 review6266253490](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6266253490).
**C6 CI-R2 INTEGRATED source; C0 prepares ordinary CI RUN2.
C1/C2/C3/C5/C6/C8 HOLD. M3 IN_PROGRESS.**

Accepted source62a85024fbebe53b8e0b5b86dc876dcbf538154f,
treea8572e8fe2ee7646f85922f7f186e298632e6018,
sole parentdac24364ca2daea082a05d6e92d4809e2ab9725c.
Exactly4 allowed test/launcher paths,+977/-74;288 protected leaves exact.
Both CI findings are corrected in source; their actual runtime closure awaits RUN2.

C0 verified all292 remote bytes/modes, original11/manifest/contract,
54 evidence-manifest entries/12 published hashes and exact source archive.
Independent two-module units798/798 PASS/62.59s; all745 previous IDs retained,
53 additions,0skip/xfail/failure/error. Python3.13.12/58 locked distributions;
Ruff/check-format/compile/launcher shell+heredoc PASS. All4 current durable
calls now use separate exact0013/45-table fingerprints; held-state functions
differ only in those4 call targets. Historical canonical_fingerprint is exact.
Coordinator differs only in MATERIAL dispatch; accepted P runs from exact
commit/tree/parents/275-byte+mode-checked checkout. Frozen phase/budget/recovery/
ownership/cleanup/workspace bodies retained. Same clock S/caps/error discipline.

C0 additionally validated the new report reader against authentic accepted P
main run38960113060/artifact12072813317. ZIP/source archives275 files and P
identity verified; current source-derived image proofs accepted the real report.
This is offline historical-evidence checking, not new runtime execution.
Generated P header imports real0012 without revision override; expected image
source inventories78runtime/168development. Current pure source pairing all4
components/167 functions/45 tables/635 columns PASS. Production collect-only
907=802+105,112=7source+105PG/105 guarded consumers; every ordered ID equals
C6 and actual RUN1 inventories. Three files byte-equal C6; no fixture executed.

| Task / finding / gate | Current disposition |
|---|---|
| C6-M3.1-NATIVE-CONTEXT-CI-R2 | INTEGRATED source |
| C0-NC-CI-01/P2 | Fixed in source; actual durable closure PENDING RUN2 |
| C0-NC-CI-02/P2 | Fixed in source; actual complete state closure PENDING RUN2 |
| C0-M3.1-NATIVE-CONTEXT-CI-RUN1 | Historical FAILURE6SUCCESS/4FAILURE; approval consumed |
| C0-M3.1-NATIVE-CONTEXT-CI-RUN2 | PREPARED; separate exact one-use execution comment follows |
| Actual corrected full CI | NOT RUN at preparation; acceptance PENDING |
| Prior native/browser slices and other closures | Retained on their exact tested sources |

Preparation is a docs-only child of62a85024; exact SHA/tree in C0 execution
comment. Only HANDOFF/register change;290 other leaves exact. C0 prepares on
c0/m3-1-native-context-ci-r2; C6 return branch stays62a85024.
PR35 currently uses c0/m3-1-native-context-ci-r1 atd5e0fe586179dfc22084c80562abec0796e88cbe.
Moving that PR head requires the new exact execution binding and triggers
one pull_request/synchronize run. Keep one existing Draft PR; no new PR.
Main e205e22051bc06295758b504d84699652b176c15/schema0012 and stock execution
af7482dede085bc033e3fee34f9a2425124351ee stay unchanged.
User owns merge; D1/D2/D3/all caps/previous closures retained.
IMPL-05 DEFERRED; account/A08/P01/P05/renewal/collector/A12/M4 later.

Exact execution boundaries: M3_HANDOFF§0.1; all implementation chats HOLD.

## История — Текущий статус — ordinary CI FAILED; C6 CI-R2 / 2026-10-19 UTC

[C0 failure disposition6265446311](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6265446311).
**PR35 Draft/BLOCKED; run39235044613/attempt1 completed:6 SUCCESS,4 FAILURE.
C6 CI-R2 ACTIVE/source-only; C1/C2/C3/C5/C8 HOLD. M3 IN_PROGRESS.**

Frozen PR35 head d5e0fe586179dfc22084c80562abec0796e88cbe, tested merge
bb8a30324e9e4f40bb64784dd5774d899e4fcebb, tree2f7123c22b4685173c9c5faa8f5dcdc99f7b3231,
ordered parents[e205e22051bc06295758b504d84699652b176c15,d5e0fe586179dfc22084c80562abec0796e88cbe].
All10 checkout logs bind to this merge. Approval6264718588 CONSUMED ONCE.

| Task / finding / gate | Current disposition |
|---|---|
| C6-M3.1-NATIVE-CONTEXT-CI-R1 | INTEGRATED source |
| C0-M3.1-NATIVE-CONTEXT-CI-RUN1 | FAILED; full integration BLOCKED |
| C0-NC-CI-01/P2 | OPEN: current durable0013 invokes historical0012 fingerprint |
| C0-NC-CI-02/P2 | OPEN: MATERIAL0011→0012 uses current0013 candidate as P |
| C6-M3.1-NATIVE-CONTEXT-CI-R2 | IN_PROGRESS/source-only; exact4-path task in M3_HANDOFF§0.1 |
| Actual PR native/browser slices | VERIFIED LOCAL/TEST on tested mergebb8a3032 |
| Foundation generic802 PG/contracts/reproducibility/smoke | NOT VERIFIED; stopped before compose run checks |
| Historical closures/main/M3 | Retained / unchanged / IN_PROGRESS |

Failed: foundation118001968950 and docker29-compatibility118001968862 at
durable_fresh, tests/test_telegram_egress_postgres.py:949→801,0013!=0012.
Both state jobs normal118001969077/docker29118001968958 stop at
MATERIAL probe_bb8a3032_False; generated header asserts current runtime is0012.
C0 source-only reproductions confirm both mismatches. Actual state logs suppress
inner stderr; no later unexecuted stage is claimed PASS. Both failure reports
retain owned cleanup PASS and complete diagnostics. Preparation705.048s(normal)/
521.814s(Docker29) stayed below720; observed failure is schema probing.

C0 checked5 ZIP digests,7 current-source archives/all292 bytes+modes, native
manifest and archived clean status in4 failed jobs. Native actual112=7source+56DB+
12API+37runtime,336 phases,105 guarded resets,134 runner+130subtests PASS.
Rechecked installed167 typed functions/OIDs/bodies/ACL,45 tables/635 columns,
profilec045a59f86201a244ed0d43fbe22aa8cd72fddd346d770706c6ab3b92ee9a411,
owned cleanup/final clean PASS. Carrier588.778s/whole648.299s under20min.
Browser actual398 frontend/14 files and54 Playwright=45desktop+9narrow PASS;
clean-source SUCCESS. Four image/intent jobs SUCCESS. Whole CI remains FAILED.

This C0 preparation is a docs-only child of frozen d5e0fe58, on new isolated
c0/m3-1-native-context-ci-r2 and c6/m3-1-native-context-ci-r2 branches.
Exact SHA/tree in canonical C6 task comment; only HANDOFF/register differ,
290 other leaves remain exact. Do not move PR35 head for status-only docs:
that would trigger a new run. Source correction and next execution are separate.
Main e205e22051bc06295758b504d84699652b176c15/schema0012 and stock ref
af7482dede085bc033e3fee34f9a2425124351ee remain unchanged; user owns merge.
D1/D2/D3/caps/previous closures retained; IMPL-05 DEFERRED. Account/A08/P01/P05/
renewal/collector/A12/M4 remain later gates.

Exact correction scope and verification: M3_HANDOFF§0.1 and canonical C6 task comment. No new CI execution permission.

## История — Текущий статус — CI-R1 INTEGRATED source; C0 ordinary CI gate / 2026-10-19 UTC

[C6 return6264502649](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6264502649)
accepted by [C0 review6264669308](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6264669308).
**C6 CI-R1 INTEGRATED source; C0 prepares first ordinary PR/CI gate.
C1/C2/C3/C5/C6/C8 HOLD. M3 IN_PROGRESS.**

Accepted CI implementation1fa070b99ae559923b29b361e51feb3e2fa2ba06, tree
aeee18671729617209da3ff23fec0337e7b95660, sole parent1b6571fa2251b8cba052382bb04ac5f8479d5a62.
Six allowed paths,+968/-29;286 other leaves exact. New mandatory reusable
native job retains all9 ordinary jobs, caps, pins and actual merge/main source.
Generic PG routes only the3 complete native modules away from shared Compose;
development COPY adds only2 actual workflow inputs. No product scope change.

C0 verified all292 remote bytes/modes, original11/manifest/contract, all11 C6
evidence hashes and292-file source archive. Independent development projection:
9 COPY inputs/182 exact files;134 runner cases+130 subtests PASS, Python3.13.12,
58 frozen versions. Production collect-only preflight:907=802 generic+105 native
PG, disjoint/full union/order;112 carrier=7source+56DB+12API+37runtime,105 actual
guarded consumers, historic105 prefix exact. All3 inventory hashes match C6.
Existing51 tests/assertions and ownership/catalog/reset/carrier AST retained;
83 additions. YAML/20 shell blocks/pins/caps/changed-Python Ruff/format PASS.
Pure source pairing4 components/167functions/45tables/635columns PASS.

| Task / gate | Current disposition |
|---|---|
| C6-M3.1-NATIVE-CONTEXT-CI-R1 | INTEGRATED source; source/unit blocker resolved |
| C0-M3.1-NATIVE-CONTEXT-CI-RUN1 | PREPARED; exact one-use PR/CI approval follows |
| Actual ordinary CI/browser/PG on current candidate | NOT RUN; no runtime acceptance yet |
| Accepted stock112 on af7482d; C8-NC-HOST-01 | Retained VERIFIED LOCAL/TEST / CLOSED |
| M3/account/A08/P01/P05/renewal/collector/A12 | IN_PROGRESS / later gates OPEN; M4 out |

C0 preparation is a docs-only child of1fa070b; exact SHA/tree/PR binding in the
canonical C0 execution comment. Only HANDOFF/register change;290 other leaves
remain exact to accepted source. C0 branch c0/m3-1-native-context-ci-r1;
C6 return branch stays1fa070b. Main e205e22051bc06295758b504d84699652b176c15/schema0012
and stock execution refaf7482dede085bc033e3fee34f9a2425124351ee unchanged.
Approval6262637585 CONSUMED; old stock evidence is not current ordinary CI proof.
Full integration requires real10-job execution, including native and browser.
User owns merge. D1/D2/D3/caps/previous closures retained; IMPL-05 DEFERRED.

Exact C0 execution boundaries: M3_HANDOFF§0.1; all implementation chats HOLD.

## История — native host stock112 PASS; C6 CI-R1 / 2026-10-19 UTC

[C0 acceptance6262637585](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6262637585);
[C0 stock acceptance6262882269](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6262882269).
**C6 CI-R1 ACTIVE/source-only; C1/C2/C3/C5/C8 HOLD. M3 IN_PROGRESS.**
Текущая работа — подключение уже написанных проверок к обычному CI.
Product scope не меняется; broad CI optimization/IMPL-05 остаётся DEFERRED.

| Task / finding | Current disposition |
|---|---|
| C8-NC-HOST-01/P2 | CLOSED LOCAL/TEST; exact existing command-key contract restored |
| C6 HOST-R2 | INTEGRATED source; C0 independent278/278 unit PASS |
| Native DB/API/runtime/operator carrier | VERIFIED LOCAL/TEST on af7482d;112/112 actual PASS |
| C8 independent source review | COMPLETE/HOLD; only actionable finding closed |
| C6-M3.1-NATIVE-CONTEXT-CI-R1 | IN_PROGRESS/source-only; same task, six-path scope including development workflow input |
| Unified browser/full ordinary CI/deployed host | NOT VERIFIED; next exact C0 execution after CI-R1 review |
| Account/A08/P01/P05/renewal/collector/A12 | Later gates OPEN; M4 out |

Accepted implementation af7482dede085bc033e3fee34f9a2425124351ee, tree
212f753f0cfc21ea53fab103349bb8e4d36971c6, sole parent0d3d089727fe6652b80c2695ab4d394044460a08.
C0 checked all 292 remote bytes/modes, two-path+154/-3,290 protected leaves,
old setup-test prefix, original11/manifest/full contract unchanged. Actual C0
Python 3.13.12 setup+egress278 PASS/8.44s,128 ASCII/66 valid/0 mismatch, pure source
pairing: 4 components/167functions/45tables/635columns. All 10 C6 evidence hashes
and 19 old-pattern RED failures/33passes checked. Unchanged C8/frontend evidence
remains tied to2b1d3cac; it is not fresh af7482d frontend/browser execution.

Actual [run39220536676/attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/39220536676),
job117954530143, exact af7482d/tree above:112/112=7source +56DB+12API+37runtime,
all 336 phases PASS,105 guarded reset proofs;51 runner tests+130subtests PASS.
Independent installed 167 typed functions/45tables/635columns, roles/ACL/private
verifier, full source archive and owned cleanup/final clean source all PASS.
Native carrier 687.740s; whole receipt
720.597s within unchanged20 min.
Profile c045a59f86201a244ed0d43fbe22aa8cd72fddd346d770706c6ab3b92ee9a411 retained.
Approval6262637585 CONSUMED ONCE; execution ref now af7482d. No rerun/ref permission.

Integration wiring blocker confirmed from source and collection, not a full-CI
failure claim: check_backend.sh selects907 PG cases=802 ordinary+105 owned-native;
Compose checks has neither native reset opt-in nor owned-host administrator URL.
The native workflow currently triggers only on the special C0 stock ref. CI-R1
must route these 105 complete cases through a mandatory owned native job and
retain all 802 ordinary cases and all 9 existing jobs. No reset bypass or skips.

[C6 blocker6263355900](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6263355900)
accepted by [C0 scope disposition6263490094](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6263490094).
C6 returned unchanged75182546af178c5749d46fc6bb0c67befc665f0c/tree
7eec2f17159ede4f252c78fa23cb6b7c5b9a070d: CI implementation not yet written.
Development checks image lacks workflow source read by two retained unit tests.
C0 independently rebuilt8 COPY inputs/180 exact files: both tests FAIL with
FileNotFoundError; adding only two actual workflow files/182 files gives2 PASS.
C0 checked9 C6 evidence hashes; C6 baseline51 cases+130 subtests PASS retained.
This is source/unit projection evidence, not Docker or ordinary full-CI execution.
Same CI-R1 scope extends to6 paths: only one development-stage COPY is added to
infra/Dockerfile.backend; runtime/toolchain/pins/locks/Compose stay frozen.
The final complete runner suite must also pass against final development inputs.

Continuation C0 preparation is docs-only with sole parent
75182546af178c5749d46fc6bb0c67befc665f0c; exact SHA/tree in the canonical task
comment. Only HANDOFF/register differ;290 other leaves equal accepted af7482d.
Branches c0/m3-1-native-context-ci-r1 and c6/m3-1-native-context-ci-r1.
Main e205e22051bc06295758b504d84699652b176c15/schema0012 and closed/merged PR34
remain unchanged. Prior stock105/5d98651 and approvals retained as history only.
Contract9/Q01/MATERIAL11, all prior closures/D1/D2/D3/caps retained. User owns merge.

Exact C6 six-path continuation and limits: M3_HANDOFF§0.1; same task and branches.

## История — Текущий статус — C8 review принято; C6 исправляет command-key validation / 2026-10-19 UTC

[C8 review6260761693](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6260761693);
[C0 disposition6260873892](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6260873892).
**C6 HOST-R2 ACTIVE/source-only; C1/C2/C3/C5/C8 HOLD. M3 IN_PROGRESS.**
Один дефект соответствия уже принятому контракту, без нового product scope.

| Task / finding | Current status |
|---|---|
| C8-M3.1-NATIVE-CONTEXT-HOST-CONSOLE-R1 | Review COMPLETE; CHANGES REQUESTED, one confirmed P2; C8 HOLD |
| C8-NC-HOST-01/P2 | OPEN; host policy key grammar narrower than existing command contract; owner C6 |
| C6-M3.1-NATIVE-CONTEXT-HOST-R2 | IN_PROGRESS/source-only; exact two-path task in HANDOFF§0.2 |
| C5 CONSOLE-R1/R2; C6 HOST-R1 | Prior INTEGRATED source retained |
| C0-NC-UI-01/02 | CLOSED LOCAL/TEST retained |
| Native stock5d98651 and prior carrier/runtime closures | INTEGRATED / VERIFIED LOCAL/TEST for that source retained |
| Actual unified host/PG/browser/full integration | NOT VERIFIED / separate C0 gate after correction |
| M3/account/A08/renewal/collector/A12 | IN_PROGRESS / later gates OPEN |

C8 reviewed exact2b1d3cac2c453e1d35242c2c682442625aeefdd9/tree
663277ba89db5aaa743cfd653227dab502fb0593; ordered parents C5
208dd68959d9ee15e4ba9a746cac38d0f1806935 then C6
9bd76b30069617ceadf5e35de046505255600cca. C0 verified all292 bytes/modes/parents/
tree and clean source, then independently reproduced the key defect with3.13.12:
4/9 vector mismatches;66 valid single-ASCII keys versus26 accepted by host DTO.
Probe SHA256dbf890293c791f864a6541f9df6762fb6a54ee21a764c6224dc8c1b064402291.
No DB/CLI called. Saved-request recovery impact is source trace, not actual replay.

C0 checked8 C8 evidence hashes/XML/logs/collection:345 Python PASS(36+82+144+83),
359 frontend PASS/10files, typecheck/build PASS, full Playwright list54=45+9,
compile/Ruff/format13 and mypy64 PASS; native112/host20 collection only.
Pure paired source167functions/45tables/635columns/all4 components PASS.
These are C8 suite executions, not new C0 reruns; actual PG/browser/rollout NOT RUN.
C8 review found one actionable new P2; other reviewed areas and prior closures retained.

New docs-only preparation has sole parent2b1d3cac; only HANDOFF/register,
290 other leaves exact/292 total. Full new SHA/tree in canonical C0 task;
c0/m3-1-native-context-host-r2 and c6/m3-1-native-context-host-r2.
C6 may change only provisioning.py NativePolicyRequest key validation/import and
tests/test_m2_3_setup.py regressions. Shared billing/messaging/SQL/API/frontend/
contracts/locks/CI/runner frozen. Strict key bytes/repr/redaction and recovery
semantics retained. Required local two-unit-module baseline226+new cases,
two-file static checks/mypy64, native112/host20 collection, clean pure source pairing.
Unchanged C8 suites are retained at reviewed source; no repeated unrelated suites.

Old stock105/run39160997284 applies only to5d98651d2c34314724a12283d1741e73594e16b8.
Approval6254432619 consumed once; execution5d98651 unchanged.
Main e205e22051bc06295758b504d84699652b176c15/schema0012; PR34 closed/merged.
No actual PG/services/browser/Actions/full CI/new PR/VM/live/deploy/renewal.
Contract9/Q01/MATERIAL11/D1/D2/D3/allcaps retained; M4 out.
Next: C6 correction→C0 review/closure→separately authorized actual paired gate.
User owns merge.

## История — Текущий статус — C5+C6 INTEGRATED source; C8 independent review / 2026-10-19 UTC

[C0 acceptance6260443971](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6260443971).
**C8 ACTIVE/read-only source review; C1/C2/C3/C5/C6 HOLD. M3 IN_PROGRESS.**
Независимая проверка общего source checkpoint; новых требований к продукту нет.

| Task / finding | Current status |
|---|---|
| Native DB/API/runtime stock5d98651 | Prior INTEGRATED / VERIFIED LOCAL/TEST retained for that source |
| C0-NC-CARRIER-01/02; C3-NC-RUNTIME-01 | CLOSED LOCAL/TEST retained |
| C0-NC-UI-01/P2 | CLOSED LOCAL/TEST: proper Response/APIResponse type; browser JS exact |
| C0-NC-UI-02/P2 | CLOSED LOCAL/TEST: connected double submit, one frozen intent/request, full replacement/current-read proof |
| C5 CONSOLE-R1/R2 | INTEGRATED source; C0 required frontend checks PASS; C5 HOLD |
| C6 HOST-R1 | INTEGRATED source; reviewed source/evidence; C6 HOLD pending actual paired gate |
| C8-M3.1-NATIVE-CONTEXT-HOST-CONSOLE-R1 | IN_PROGRESS/read-only; exact source/evidence/local verification task in HANDOFF§0.2 |
| Actual unified host/PG/browser/full integration | NOT VERIFIED / separate C0 gate after C8 |
| M3/account/A08/renewal/collector/A12 | IN_PROGRESS / later gates OPEN |

Combined source ordered parents C5 208dd68959d9ee15e4ba9a746cac38d0f1806935/tree
b436c1bcb11e0e22c4ca0553dd8527dfc26a0b88 then C6
9bd76b30069617ceadf5e35de046505255600cca/tree8124ef7664434a2e999502daff4b1f5d856bab0f.
All24 C5/12 C6 implementation/test/runbook blobs exact; only2 C0 docs updated.
292 leaves;36 implementation/test/runbook paths+2 coordination docs versus common8d1ba99,
254 old leaves unchanged. Original11/contract/SQL/API/locks/CI frozen.
Full final SHA/tree in canonical C0 task binding; branches
c0/m3-1-native-context-host-console-r2 and c8/m3-1-native-context-host-console-r1.

C5 R2 sole parentc5605521b8b730a3bd1c20b6160e4fb4afe8d204; exactly2files,+31/−5,
290 other leaves retained. C0 verified all292 bytes/modes, independently repeated
typecheck PASS,359Vitest/10files PASS/6.24s, build PASS40modules, full list54=
45desktop+9narrow PASS. Node24.19.0/npm11.9.0 frozen167packages; no lock changes.
Historical R1 typecheck2errors/Vitest358PASS1FAIL retained.
C6 checked report863unit/112nativecollection/20hostcollection is not a new
combined execution; old105 ordered IDs/assertions retained. Actual host/operator/
new runtime readiness and real browser integration NOT RUN.

C8 may perform exact source/profile review, frozen Node checks and four affected
Python unit modules345expected,13changed-Python static checks, native112/host20
collection only. No repository source writes or actual PG/Docker/services/browser/
API/Actions/execution-ref/full CI/new PR/main/live/VM/deploy/renewal/agents.
Pure unified source/component pairing is not activation or deployed-process proof.

Prior actual run39160997284/attempt1 on5d98651d2c34314724a12283d1741e73594e16b8:
105/105/all315phases/51runner+130subtests/98resets/catalog/cleanup/clean PASS.
Approval6254432619 consumed once; execution stays5d98651, no next run/ref permission.
Main e205e22051bc06295758b504d84699652b176c15/schema0012; PR34 closed/merged unchanged.
Contract9/Q01/MATERIAL11/D1/D2/D3/allcaps retained; M4 out.
Next: C8 return→C0 disposition→separately authorized actual paired gates.
User owns merge.

## История — Текущий статус — C5 исправляет два frontend-теста; C6 HOLD / 2026-10-19 UTC

[C0 review6260097657](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6260097657).
**C5 CONSOLE-R2 ACTIVE/source-only; C6/C1/C2/C3/C8 HOLD. M3 IN_PROGRESS.**
Нового product scope нет: два test-only blockers ранее выданной Console-задачи.

| Task / finding | Current status |
|---|---|
| Native DB/API/runtime and prior C2/C3/runner acceptance | INTEGRATED / VERIFIED LOCAL/TEST on accepted stock5d98651 only |
| C0-NC-CARRIER-01/02; C3-NC-RUNTIME-01 | CLOSED LOCAL/TEST retained |
| C6-M3.1-NATIVE-CONTEXT-HOST-R1 | REVIEW/HOLD; C0 source review complete, no new finding; actual paired PG/host verification pending |
| C5-M3.1-NATIVE-CONTEXT-CONSOLE-R1 | REVIEW; required frontend gates FAIL |
| C0-NC-UI-01/P2 | OPEN: browser Response/APIResponse helper mismatch, two TS2345 |
| C0-NC-UI-02/P2 | OPEN: second save() queries a form button removed during pending submission |
| C5-M3.1-NATIVE-CONTEXT-CONSOLE-R2 | IN_PROGRESS/source-only; exactly two test files, current HANDOFF§0.2 |
| Whole host/Console/C8/full integration | NOT VERIFIED; follows corrected source review/consolidation |
| Whole M3/account/A08/renewal/collector/A12 | IN_PROGRESS / later gates OPEN |

C6 source9bd76b30069617ceadf5e35de046505255600cca/tree8124ef7664434a2e999502daff4b1f5d856bab0f;
C5 sourcee9a5dcbf16fd9d3d7824a2c3d3b3628074d3cc79/tree723869324be6f5627a3d1348d32a55c36e7a2dae.
Common parent8d1ba99c820b42c590408d98043e6963743f77a0.
C0 all288/292 blobs/modes and disjoint12/24paths verified; original11,
contracts/SQL/API/locks/CI source frozen. Review combined indexd460c942752983b127c16309e6486916110e6a68
was not published/accepted. Entire frontend exact C5.

C0 actual Node24.19.0/npm11.9.0 restored exact167 locked packages, no source/lock
change: typecheck FAIL2; complete10 Vitest files358PASS/1FAIL/359; build PASS;
full Playwright list54=45desktop+9narrow PASS after supplying private inert
collection inputs. No browser/PG execution. C6 final XML/log digests checked:
863 unit PASS,0fail/error/skip;112 native collection and20host collection,
all old105 IDs/order retained. These are verified C6 report files; C0 Python
recheck NOT RUN because retained3.13 interpreter targets were unavailable.

New preparation: sole parent C5 e9a5dcb, only HANDOFF/register,
290 other leaves exact/292 total; C6 not included. Reviewed repair base only,
not whole-source acceptance. Full SHA/tree supplied by canonical C0 task.
Branches c0/m3-1-native-context-console-r2 and c5/m3-1-native-context-console-r2.
R2 allows npm ci from frozen lock and exact typecheck/10Vitest/build/full list,
only conversation-control.spec.ts and HumanContextPanel.test.tsx edits.
No product change or weakening/skips/retries/budget increases.

Prior run39160997284/attempt1/job117774086948 SUCCESS105/105/all315phases,
51runner+130subtests/98guardedresets/catalog/ownedcleanup/clean retained for
source5d98651d2c34314724a12283d1741e73594e16b8/treea1989f20284c201bfd58bafe12c174544f1eb3c1.
Approval6254432619 consumed once; execution stays5d98651, no rerun/ref permission.
Main e205e22051bc06295758b504d84699652b176c15/schema0012; PR34 closed/merged.
Contract9/Q01/MATERIAL11/D1/D2/D3/allcaps retained; M4 out.
No PG/Docker/services/browser/Actions/full CI/new PR/VM/live/deploy/renewal.
C0 consolidates corrected source then assigns C8/actual gates; user owns merge.

## История — Текущий статус — stock105 PASS; C6 host/operator и C5 Console source-only / 2026-10-18 UTC

[C0 acceptance6254556203](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6254556203).
**C6/C5 ACTIVE; C1/C2/C3/C8 HOLD.** Existing planned contract§16.7/16.9 work;
no new product requirement. M3 IN_PROGRESS.

| Task / finding | Current status |
|---|---|
| Native DB/API/runtime, C2 DB-R3/R4, C3 runtime R1/PG-R2/R3 | INTEGRATED / VERIFIED LOCAL/TEST on full dedicated stock carrier |
| C0-NC-CARRIER-01/P2 | CLOSED: Audit observer and11 formerly blocked runtime cases PASS |
| C0-NC-CARRIER-02/P2 | CLOSED: actual distinct ordinary/marker Turn routes; both timezone cases PASS |
| C3-NC-RUNTIME-01/P2 | CLOSED LOCAL/TEST: five-status UTC6/all-shape strict interoperability PASS |
| C6 runner-R3 | INTEGRATED / VERIFIED scoped runner/catalog/cleanup retained |
| C6-M3.1-NATIVE-CONTEXT-HOST-R1 | IN_PROGRESS/source-only; exact0013 host profile/readiness and policy operator; no activation |
| C5-M3.1-NATIVE-CONTEXT-CONSOLE-R1 | IN_PROGRESS/source-only; accepted owner context/Resume flow and paired TS readers |
| Whole host/Console integration, C8/full CI | NOT VERIFIED / separate next gate after both returns |
| Whole M3/account/renewal/collector/A12 | IN_PROGRESS / later gates OPEN |

Run39160997284/attempt1/job117774086948 SUCCESS/all13 steps SUCCESS.
Exact5d98651d2c34314724a12283d1741e73594e16b8/treea1989f20284c201bfd58bafe12c174544f1eb3c1:
105/105 (7+56+12+30),315 phase reports PASS,0skip/xfail/deselection;
51 runner+130subtests PASS/5.130s; native549.027s/receipt579.043s within20m.
C0 independently checked288 source bytes/modes, all105 ordered IDs/98 guarded
resets/actual LOGIN roles, fresh167 functions/45 tables/635 columns/ACL, cleanup/
finalclean. Full profile c045a59f86201a244ed0d43fbe22aa8cd72fddd346d770706c6ab3b92ee9a411.
Artifact12149291601,38 files,3034275 bytes,expires2026-10-25;
ZIP SHA25606553fcec3c0b6408c9061bcf4305b03721c0fad80ee5823a389523c0879f6a8.
Historical39154853068 FAIL92/105 retained. Approval6254432619 consumed once;
execution stays5d98651, no further ref/run permission. Current foundation0012
refusal on actual0013 is retained historical evidence, not new-host acceptance.

New docs-only preparation sole parent5d98651; only HANDOFF/register,
286 other leaves unchanged. Full exact tasks/allowlists are current HANDOFF§0.2/§0.3.
Branches c0/m3-1-native-context-host-console-r1,
c6/m3-1-native-context-host-r1, c5/m3-1-native-context-console-r1 use the same
new exact prepared SHA/tree supplied in canonical comments; no moving sibling base.
C6 explicitly owns the two named readiness-test exceptions plus appended host
cases; all other current native cases/assertions frozen. C5 owns TS/UI/browser
fixture source only. Both retain old behavior and report actual local verification;
source-only cannot be reported as actual PG/browser/host rollout PASS.

Main e205e22051bc06295758b504d84699652b176c15/schema0012, PR34 closed/merged unchanged.
No services/PG/browser/Actions/execution ref/full CI/new PR/VM/provider/S3/LLM/
live/deploy/renewal/other agents in these tasks. No0014/applied migration changes.
C0 combines/reviews then assigns C8/real gates; user owns merge.
Contract9/Q01/MATERIAL11/prior closures/D1/D2/D3 and caps preserved; M4 out.

## История — Текущий статус — исправления тестов объединены; полный stock gate впереди / 2026-10-18 UTC

[C0 source acceptance6254398312](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6254398312).
C2 DB-R4 d694e24638ae133fe9412b3f7cde73acb0089be3 и C3 PG-R3
e4ac5afa12174317b39097de042f131f5820cb74 INTEGRATED source.
**C1/C2/C3/C5/C6/C8 HOLD. M3 IN_PROGRESS; native application/runtime NOT VERIFIED.**
No new product scope: two PG files,+43/−3; only assigned two C2 definitions
and one C3 Audit key. Complete old prefixes/AST/assertions/105 node IDs retained.
C0 merge ordered parents C2 then C3; exact final SHA/tree is in canonical approval.
Only accepted source plus HANDOFF/register;284 other leaves unchanged,288 total.

| Finding / gate | Current status |
|---|---|
| C0-NC-CARRIER-01/P2 | OPEN/source-addressed: Audit order key corrected |
| C0-NC-CARRIER-02/P2 | OPEN/source-addressed: distinct ordinary/marker Turns |
| C3-NC-RUNTIME-01/P2 | OPEN: full corrected UTC6 actual matrix pending |
| C6 runner-R3 | Prior INTEGRATED/VERIFIED scoped runner/catalog/cleanup retained |
| Corrected whole stock | NOT RUN; separate exact one-use C0 approval required |
| Host/schema/operator/C5/C8 | HOLD; foundation deliberately remains0012 |
| Whole M3 / account/renewal/collector/A12 | IN_PROGRESS / later gates OPEN |

C0 source audit:288 remote blobs/modes per return,287 other leaves unchanged;
original11/contract769072/57 frozen distributions/current imports exact.
Compile/Ruff/format2/whitespace PASS.105 collect-only in3.65s =7+56+12+30;
all98 actual PG fixture consumers guarded; ordered LF inventorySHA256
9881ab5a77aca51a7d6c66737c352055cd4f037acf156e55f265cedeabb24b1a unchanged.
Fresh source catalog identical to accepted167 functions/45 tables/635 columns,
all10 observer table/key pairs checked; no local PG/service or full-suite recount.

Next: one separately approved full existing stock workflow from execution
2fc3f1491321456e280c01852c7747e0ffdf9139; old approval6253600648 consumed.
Full105 cases/all phases and51 runner+130subtests, fresh independent catalog,
actual LOGIN roles/reset/ownership, cleanup/clean source required;20m cap retained.
Historical39154853068 FAIL92/105 and artifact12146143735 remain historical facts.
Expected unchanged SQL full profile c045a59f86201a244ed0d43fbe22aa8cd72fddd346d770706c6ab3b92ee9a411
must be measured again. No automatic closure from source checks.

Main e205e22051bc06295758b504d84699652b176c15/schema0012 and PR34 closed/merged
unchanged; no0014/applied migration edit, full CI/new PR/VM/live/deploy/renewal.
All prior closures/Contract9/Q01/MATERIAL11/D1/D2/D3/budgets retained.
Exact scope in current HANDOFF§0. User owns merge.

## История — Текущий статус — stock FAIL; два адресных исправления тестов / 2026-10-18 UTC

[C0 disposition6253741115](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6253741115).
**C2/C3 ACTIVE по source-only corrections; C1/C5/C6/C8 HOLD.**
Новых требований к функции нет; это две ошибки test setup/observer.
M3 IN_PROGRESS; native application/runtime NOT VERIFIED.

| Task / finding | Current status |
|---|---|
| C3 runtime R1 / C2 DB-R3 / C3 PG-R2 | INTEGRATED source; actual combined evidence incomplete |
| C6 runner-R3 | INTEGRATED / VERIFIED scoped runner/catalog/cleanup; C6 HOLD |
| C0-NC-CARRIER-01/P2 | OPEN; wrong Audit ordering column blocks11 C3 cases |
| C0-NC-CARRIER-02/P2 | OPEN; escalation-marker fixture requests missing guarded Job;2 C2 cases |
| C3-NC-RUNTIME-01/P2 | OPEN/source-addressed; positive UTC6 wrapper+vectors PASS, full matrix blocked |
| C2-M3.1-NATIVE-CONTEXT-DB-R4 | IN_PROGRESS; one PG file, only manual-history helper and timezone test |
| C3-M3.1-NATIVE-CONTEXT-RUNTIME-PG-R3 | IN_PROGRESS; one runtime PG file, only runtime_effects Audit map value |
| Corrected full stock retry | NOT AUTHORIZED; requires both returns, C0 review/consolidation and exact new approval |
| Host/schema/operator/C5/C8 | HOLD; readiness remains0012 |
| Whole M3 | IN_PROGRESS; A08/P01/P05/account/renewal/collector/A12 OPEN |

Actual run39154853068/attempt1/job117755853170 on
2fc3f1491321456e280c01852c7747e0ffdf9139/tree127e40091cf40cf8602c89eaf72833bae84d6044:
**FAIL92/105** =source7PASS, DB54PASS/2FAIL, API12PASS, runtime19PASS/11FAIL.
All105 called,105 setup+105 teardown PASS;0skip/xfail/deselection.
Runner51 tests+130subtests PASS. Native542.983s,receipt573.957s within20m.
Exact source, actual LOGIN roles/98 guarded resets, independent catalog,
foundation0013 refusal, owned cleanup and clean source PASS; whole-run FAIL retained.
Strict UTC6 wrapper, two UTC6 vector cases and three new JSONB/Unicode cases PASS
do not stand in for the13 blocked scenarios.

C0 artifact12146143735:39 files/3238146 bytes, ZIP SHA256
0dddf0eae3fd9837ca56c1e745cba4c89f99c4917b2c4ebbe2f0d927918e2a05.
All288 bytes/modes and source/manifest hashes exact. Fresh independent167 typed
function/OID/45 table/635 column/security/ACL comparison PASS.
Corrected installed full profile
c045a59f86201a244ed0d43fbe22aa8cd72fddd346d770706c6ab3b92ee9a411;
nonfunction57e03fe369be4bd03116ce380e37a9b447a2bc1a72e3bbf2a70c7ac08d69e370.
C0 source review missed the two test fixture mistakes; no production change is
authorized to work around them.

New C0 docs-only preparation sole parent2fc3f14; only HANDOFF/register,
286 other blobs/modes unchanged. Exact SHA/tree in the canonical tasks.
Branches: c0/m3-1-native-context-stock-followup-r1;
c2/m3-1-native-context-db-r4; c3/m3-1-native-context-runtime-pg-r3.
Full exact scopes are in current HANDOFF§0.3/§0.4. Retain all105 node IDs,
C2 old121779-byte prefix and C3 old12965-byte prefix, all assertions and other ASTs.
All production/SQL/contract/runner/workflow/lock/original11 files remain frozen.
No PG/services/lab/Actions/execution ref/full CI/new PR/main/VM/live/renewal in tasks.

Execution remains2fc3f14; approval6253600648 consumed, no retry.
Main e205e22051bc06295758b504d84699652b176c15/schema0012; PR34 closed/merged.
C1-NC-DB-01/02 and C0-NC-RUNNER-01 prior closures retained; Contract9/Q01,
MATERIAL11, D1/D2/D3 and caps unchanged. M4 out, IMPL-05 deferred; user owns merge.


## История — Текущий статус — native source объединён; один stock gate впереди / 2026-10-18 UTC

[C0 source acceptance6253565474](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6253565474).
**C1/C2/C3/C5/C6/C8 HOLD. C0 готовит отдельное точное разрешение одного stock-прогона.**
M3 IN_PROGRESS; actual corrected PG/interop NOT RUN at preparation.
Native application/runtime NOT VERIFIED; C3-NC-RUNTIME-01/P2 remains OPEN.

| Task / gate | Current state |
|---|---|
| C3-M3.1-NATIVE-CONTEXT-RUNTIME-PG-R2 | INTEGRATED source;14 appended PG cases, old16 runtime cases untouched; C3 HOLD |
| C6-M3.1-NATIVE-CONTEXT-DB-STOCK-RUNNER-R3 | INTEGRATED source; four full modules, complete phase evidence and shared reset guard; C6 HOLD |
| C3 runtime R1 / C2 DB-R3 | INTEGRATED source; actual combined PG/interop pending |
| C3-NC-RUNTIME-01/P2 | OPEN / addressed in source; actual UTC6/strict Python acceptance required |
| Combined local evidence | 58 PASS+130 subtests; Ruff/format3/compile/whitespace PASS |
| Final complete collection | 105 only =7 source+56 DB PG+12 API PG+30 runtime PG; all91 prior nodes retained |
| Corrected stock run | NOT RUN; requires separate exact one-use C0 approval |
| C1-NC-DB-01/02; C0-NC-RUNNER-01 | CLOSED; historical scoped evidence retained |
| Host/schema pairing, operator/C5/C8 | HOLD / later gate; foundation readiness remains0012 |
| Whole M3 | IN_PROGRESS; A08/P01/P05/account/renewal/collector/A12 OPEN |

C3 accepted33146375886f99f6eeff7db4ab92f0e162e6520e,
tree43156c62b869d674de5a201d2a3a2dee32d4e025: one path+783/−0,
12965-byte original prefix and all32 original AST nodes exact.
C6 accepted397389b77f331ef78c5cafe37feffe42959e136f,
tree4748746ffc95fc1f6b932ac4c8a5bee4d9c54a24: two paths+371/−8,
40 old runner tests/78 subtests retained;11 tests/52 subtests added.
Both sole parents64e6a13f52904507368f88f981947d5d41250c08.
C0 merge ordered parents C3 then C6;3 source paths+1154/−8 plus2 C0 docs,
283 other blobs/modes unchanged,288 total. Exact commit/tree in canonical approval.

C0 local58 PASS+130 subtests/7.62s;105 collected/5.77s, not PG execution.
Actual collected98 PG FixtureDefs share one guarded native fixture/reset.
Node-list SHA256 (LF terminated)9881ab5a77aca51a7d6c66737c352055cd4f037acf156e55f265cedeabb24b1a.
Python3.13.14,57 frozen external distributions, current imports, all11 originals verified.
No new product scope or confirmed production finding; only assigned evidence preparation.

The future run must use one unchanged20m stock job, all105 final cases and full51
runner tests, independent167-function/45-table fresh catalog and owned cleanup.
Execution branch staysbde0c48af74f23cd6430fc669ea4635e21aa68c6 until exact approval;
historical39141370282 SUCCESS57/57 verifies onlybde0c48, approval6251780231 consumed.
Corrected full installed profile unknown. Full contract769072 bytes SHA256
fe2eb4ef2469ccb14b7147017c3c81066cde1b8a6ad60acbf73922a15e3ace5f unchanged.
No service/lab reuse, source amendment, selected retry, full CI/new PR/main/VM/
provider/send/deploy/renewal or readiness expansion is authorized by this register.
Main e205e22051bc06295758b504d84699652b176c15/schema0012; PR34 closed/merged.
Contract9/Q01, MATERIAL11, D1/D2/D3 and caps retained; M4 out, IMPL-05 deferred.
User owns merge. Later material scope or owner workflow changes must be explained
explicitly; test/run counts are evidence and do not define product scope.


## История — Текущий статус — C1/C2 приняты; C3 PG tests и C6 runner R3 ACTIVE / 2026-10-18 UTC

[C0 disposition6253081736](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6253081736) принимает
[C1 scoped review](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6252871772) и
[C2 UTC6 source correction](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6252983496).
**C3/C6 ACTIVE только по новым source-only задачам; C1/C2/C5/C8 HOLD.**
**Один C3-NC-RUNTIME-01/P2 OPEN / addressed in source. Actual corrected PG NOT RUN.**
M3 IN_PROGRESS; native application/runtime NOT VERIFIED.

| Task / finding | Current state |
|---|---|
| C1-M3.1-NATIVE-CONTEXT-RUNTIME-REVIEW-R1 | COMPLETE / scoped source PASS accepted; no additional confirmed finding; C1 HOLD |
| C3-M3.1-NATIVE-CONTEXT-RUNTIME-R1 | INTEGRATED in consolidated C0 source checkpoint; actual runtime verification pending |
| C2-M3.1-NATIVE-CONTEXT-DB-R3 | INTEGRATED in consolidated C0 source checkpoint; correction source accepted, actual PG pending; C2 HOLD |
| C3-NC-RUNTIME-01/P2 | OPEN / addressed in source; closes only after actual corrected PG/interop accepted by C0 |
| C3-M3.1-NATIVE-CONTEXT-RUNTIME-PG-R2 | IN_PROGRESS; append-only one runtime PG test file for three C1 evidence gaps |
| C6-M3.1-NATIVE-CONTEXT-DB-STOCK-RUNNER-R3 | IN_PROGRESS; two runner/test paths, complete four-module coverage and retained guards |
| Current new PG evidence | 91 collected only =7 source+56 DB PG+12 API PG+16 runtime PG; actual corrected execution NOT RUN |
| C1-NC-DB-01/02; C0-NC-RUNNER-01 | CLOSED; prior accepted source/stock evidence retained |
| C5/C8 and C6 host/schema/operator work | HOLD / later gates after consolidated reviewed source and actual stock evidence |
| Contract R2 / MATERIAL | Contract9 CLOSED/Q01 RESOLVED; MATERIAL11 INTEGRATED/VERIFIED LOCAL/TEST |
| Whole M3 | IN_PROGRESS; A08/P01/P05/account/renewal/collector/A12 OPEN |

Accepted C2 head **15a8ea7a12f01644250315e26d3d6c5cc487b59e**,
tree **3fc15bdb8c9d475c94c94e5e12cce2b059fedfc6**, sole parent
**73eaeed87cb8c9caf7a6256ba8c246f25e059621** /tree4a02292219cb9219a56772a7a7c7be0ece7e0039.
C1 reviewed immutable **225879990011f2e41f4c38e46308ffdd976a7393** /
tree57009c4990345768badb912c1c3ff0818edb4650, not the later C2 correction.

C0 independently verified4 paths,+564/−5, all288 bytes/modes/commit/tree,
284 unchanged blobs, clean/diff PASS. Source tar SHA256
**cad5d1705b2754abc7ddfa59fdeafc712653609bd9fd228b679746d28452bb32**.
Actual local **47 PASS+78 subtests /4.35s** (7 source/codec+40 runner),
Ruff/format3 PASS; **91 collected only /4.73s**. Python3.13.14/57 frozen external
distributions and actual import path verified. C2's222 and C1's38 targeted cases/
10 literal vectors remain separately attributed source evidence, not PG.

Only UTC6 projection + paired nested validator + generated profile bodies changed;
164 other functions and all signatures/metadata/ACL/nonfunction DDL/columns unchanged.
955 commands/167 functions/45 tables;0013=198 batches/53 final definitions,
35 additions/18 replacements. Source body hashes:
projection8d38da64c526acb61365aa06eb293d117e1d8af93b598b5a507da3a23bc17b51;
validator21492e85adeaf186bce6bbfdde7b89c8e70762c56f8ec28c6da54b3a5327f49c;
verifier527fce5681d5345369cd88b555a302df6d305ef8566cf12a666198eb64a6f4ac.
Nonfunction57e03fe369be4bd03116ce380e37a9b447a2bc1a72e3bbf2a70c7ac08d69e370
retained; new installed full profile unknown pending actual comparison.

Original11/19 ORIGINAL/applied0001–0012 retained. Contract old756397-byte prefix exact,
new full769072 bytes/SHA256
**fe2eb4ef2469ccb14b7147017c3c81066cde1b8a6ad60acbf73922a15e3ace5f** frozen.
Old121779-byte native PG prefix and all28 C3 cases unchanged. New C3 task explicitly
authorizes only append to runtime PG file, preserving12965-byte prefix/SHA256
30fc57c7a69521130faedc48da7d8d90766d7e9deb940a691fc4ce03da746a1f.

C2 lab attempts stopped before asm_test/bootstrap/roles/reset/migrations/pytest
at ownership checks; normal cleanup not attested. No PG/stock/cleanup PASS claimed.
New tasks do not authorize further lab startup/reuse/repair/cleanup or guard bypass.

C3 fills three concrete actual-evidence gaps: remaining boundary HOLD/exhaustion,
committed send-begin ACK loss/work-replay miss/conservative UNKNOWN, and actual
SQL→Python JSONB/digest including Unicode/material/File. No new product defect ID.
C6 extends existing two-module runner to all four complete modules and proves
guarded shared reset/failure propagation; workflow, image, deps,20m cap unchanged.
Starting91 must grow with appended C3 cases; no fixed ceiling or selected subset.
Full exact scope in current HANDOFF§0 and canonical PR34 tasks.

| Branch | Purpose / exact base |
|---|---|
| c0/m3-1-native-context-pg-prep-r1 | C0 docs-only descendant of15a8ea7a; full preparation SHA/tree in canonical tasks |
| c3/m3-1-native-context-runtime-pg-r2 | Same prepared SHA/tree; one append-only test path |
| c6/m3-1-native-context-db-stock-runner-r3 | Same prepared SHA/tree; two existing runner/test paths |
| c2/m3-1-native-context-db-r3 | Returned15a8ea7a; HOLD |
| c1/m3-1-native-context-runtime-review-r1 | Reviewed2258799; HOLD |

C0 preparation changes ONLY HANDOFF/REGISTER,286 other blobs/modes exact.
C0 consolidates both returns before separate actual stock execution approval.
Main **e205e22051bc06295758b504d84699652b176c15/schema0012**, execution
**bde0c48af74f23cd6430fc669ea4635e21aa68c6** unchanged; PR34 closed/merged.
No current Actions/ref movement/service startup/full CI/new PR/VM/provider/live/deploy.

Historical run39141370282 SUCCESS57/57,40 runner+78 subtests/catalog/roles/reset/
cleanup/source PASS stays scoped to bde0c48; old39136349844 remains FAIL.
C6 later host/source/schema/operator pairing, C5 TS/UI, C8/full CI/user merge pending;
foundation0012 refusal retained. D1/D2/D3/caps retained, M4 out/IMPL-05 DEFERRED.
No0014 or in-place reapplication to used0013 DB. Earlier blocks are historical.

<a id="текущий-статус--c3-review-c1-review-и-c2-utc6-r3-active--2026-10-18-utc"></a>

## История — C3 REVIEW; C1 review и C2 UTC6 R3 ACTIVE / 2026-10-18 UTC

[C0 disposition6252562993](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6252562993)
по [C3 return6252466443](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6252466443).
**C3 source/scope ACCEPTED FOR REVIEW. Один новый C3-NC-RUNTIME-01/P2 OPEN.**
C1 и C2 ACTIVE по отдельным canonical tasks; C3/C5/C6/C8 HOLD.
M3 IN_PROGRESS; native application/runtime NOT VERIFIED; actual new PG NOT RUN.

| Task / finding | Current state |
|---|---|
| C3-M3.1-NATIVE-CONTEXT-RUNTIME-R1 | REVIEW; exact source accepted for independent review, no application integration/verification; C3 HOLD |
| C3-NC-RUNTIME-01/P2 | OPEN: raw SQL recent.delivery.completed_at fails strict UTC6 DTO; producer + paired nested validator correction assigned to C2 |
| C2-M3.1-NATIVE-CONTEXT-DB-R3 | IN_PROGRESS; exactly four existing paths; two semantic SQL bodies + generated verifier, focused regressions, append-only contract receipt |
| C1-M3.1-NATIVE-CONTEXT-RUNTIME-REVIEW-R1 | IN_PROGRESS; independent read-only review of exact C3 SHA, no repository write paths |
| C1-NC-DB-01/P2; C1-NC-DB-02/P2 | CLOSED; retained Resume priority/mapping correction and stock evidence |
| C0-NC-RUNNER-01/P2 | CLOSED; explicit TEST child, real Settings checks and actual foundation refusal PASS |
| C2 DB-R2 / C6 runner R2 | Retained INTEGRATED/VERIFIED scoped DB/runner checkpoint bde0c48…; corrected SQL will require new evidence |
| New API/runtime PG carriers | 28 collected only (12 API + 16 runtime); actual execution NOT RUN, C3 environment BLOCKED |
| C5/C6/C8 | HOLD; coherent host/schema/operator, TS/UI and final integration gates need later exact assignments |
| Contract R2 / MATERIAL | Contract 9 CLOSED, Q01 RESOLVED; MATERIAL 11 INTEGRATED/VERIFIED LOCAL/TEST |
| Whole M3 / native application | IN_PROGRESS / NOT VERIFIED; A08/P01/P05/account/renewal/collector/A12 OPEN |

C3 source **225879990011f2e41f4c38e46308ffdd976a7393**,
tree **57009c4990345768badb912c1c3ff0818edb4650**, sole parent
**ad1e28fc69179398a9dc6ca31ee91c32cdf512d3**.
22 paths, 16 existing + 6 authorized NEW, +6162/−1092; 288 blobs, 266 unchanged.
C0 reconstructed all bytes/modes and exact commit/tree; clean/diff --check PASS.
Source tar SHA256 **6c53901982fe6836534efe603f0608754afc8048eb3b3c9c00a2bec36bd71af2**.
C0 local **222 PASS / 10.62s**, no skip/xfail; Mypy 64/Ruff+format 69/current-source
OpenAPI --check PASS. PG **28 collected only / 7.60s**. An initial C0 export used an
old editable package; verified current PYTHONPATH fixed comparison, no product defect.

One P2 combines new native projection raw b.completed_at and its overly broad nested
V3 SQL validator. C0 verified PostgreSQL REL_18_6 serialization source and strict
re-signed Python regression; no actual PG observation is claimed. Reachable completed
manual delivery → recent tail → R/Resume/new Turn rejects V3 before consume/send.
Existing strict real-wrapper UTC6 regression remains unmodified/collected.

C0 explicitly authorizes correction inside **unmerged0013←0012**, no0014.
C2 write paths ONLY migrations/versions/0013_native_context.py,
tests/test_m3_1_native_context_migrations.py, tests/test_m3_1_native_context_postgres.py,
docs/tasks/M3_CONTRACT.md append-only§16.19+. Preserve contract756397-byte prefix
SHA256 **e7f3796fcff8640ffca203266ecf7b5988f7ab1bd24850b12e923122abf5d281**.
Only human_context_projection and nested completed_at validation in
human_context_snapshot_valid may change semantically, plus deterministic
human_context_schema_profile generation. 167 functions/45 tables/955 commands,
35 additions/18 replacements, nonfunction
**57e03fe369be4bd03116ce380e37a9b447a2bc1a72e3bbf2a70c7ac08d69e370**
and all other bodies/DDL/ACL/roles/RLS frozen. Preserve original 57 cases and C3 28 files;
append meaningful regressions; no shared parser widening or source-freeze weakening.
Applied0001–0012 and ORIGINAL bodies frozen. No in-place change of a used0013 DB;
fresh owned LOCAL/TEST only. P2 remains OPEN pending C0 source + actual corrected
PG/interop acceptance. Full task detail in current HANDOFF§0 and canonical PR34 tasks.

C0 preparation has sole parent225879990011f2e41f4c38e46308ffdd976a7393;
ONLY HANDOFF/REGISTER change, 286 other blobs/modes exact. Full preparation SHA/tree
and published task links are in canonical C0 PR34 comments after creation.

| Branch | Exact purpose / start |
|---|---|
| c0/m3-1-native-context-runtime-followup-r1 | Current docs-only instruction snapshot |
| c2/m3-1-native-context-db-r3 | Same prepared start; correction owner C2 |
| c1/m3-1-native-context-runtime-review-r1 | Code target225879990011f2e41f4c38e46308ffdd976a7393/tree57009c4990345768badb912c1c3ff0818edb4650; read current instructions separately |
| c3/m3-1-native-context-runtime-r1 | Returned2258799; C3 HOLD |

[Retained stock acceptance](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6251867599):
source **bde0c48af74f23cd6430fc669ea4635e21aa68c6** /
tree **f2be86c21f754e7997aa4a04ee07d0952fefe940**;
[run39141370282/attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/39141370282)
SUCCESS57/57 native (5 source + 52 PG), 40 runner + 78 subtests, full catalog/roles/
reset/cleanup/clean and actual foundation0013 refusal PASS. Historical first run
39136349844 remains FAIL56/57. This checkpoint does not prove new wrappers or future
corrected SQL; consumed approval grants no repeated execution.

Main **e205e22051bc06295758b504d84699652b176c15/schema0012** unchanged;
execution ref remainsbde0c48…; PR34 closed/merged. Foundation delta only two route
wiring lines; readiness0012/Settings/serve unchanged. Original 11, frontend,
runner/workflow/operator, dependencies/locks and all fixed caps preserved.

C0 first consolidates C1+C2 returns, then separately assigns complete native + new
API/runtime stock execution and independent changed catalog. C6 host/schema/operator,
C5 TS/UI, C8/full CI/user merge remain later. D1/D2/D3 limits retained; M4 outside scope,
IMPL-05 DEFERRED. No Actions/ref movement/full CI/new PR/VM/provider/live/deploy/renewal
or other chat/agent launch. Earlier sections are history, not active assignments.

<a id="текущий-статус--stock-db-verified-c3-native-runtime-r1--2026-10-18-utc"></a>

## История — stock DB VERIFIED; C3 native runtime R1 / 2026-10-18 UTC

[C0 disposition](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6251867599) и [source approval](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6251780231).
**Все три текущих DB/runner P2 CLOSED; C3 implementation ACTIVE по canonical task.**
M3 IN_PROGRESS; native application/runtime NOT VERIFIED. DB checkpoint evidence
не является acceptance Python/API/worker/host/Console или разрешением merge/deploy.

| Task / finding | Current state |
|---|---|
| C1-NC-DB-01/P2; C1-NC-DB-02/P2 | CLOSED; corrected priority/Resume mapping confirmed again by all5 stock regressions |
| C0-NC-RUNNER-01/P2 | CLOSED: explicit TEST child +real Settings tests +actual foundation0013 refusal PASS |
| C2-M3.1-NATIVE-CONTEXT-DB-R2 | INTEGRATED in C0 checkpoint; VERIFIED scoped stock DB; C2 HOLD |
| C6-M3.1-NATIVE-CONTEXT-DB-STOCK-RUNNER-R2 | INTEGRATED/VERIFIED scoped; COMPLETE/HOLD |
| C6 runner R1 / first run39136349844 | Historical source superseded; actual FAIL56/57 remains FAIL |
| Corrected run39141370282/attempt1 | SUCCESS:57/57 native,40runner+78subtests,167functions/45tables/cleanup/clean PASS |
| C3-M3.1-NATIVE-CONTEXT-RUNTIME-R1 | IN_PROGRESS; Python/API/V3/worker/Audit, exact37-path allowlist in HANDOFF§0/canonical task |
| C1/C2/C5/C6/C8 | HOLD; C1 source review,C6 host/operator,C5 TS/UI,C8/full CI later exact assignments |
| Contract R2 / MATERIAL | Contract9 CLOSED/Q01 RESOLVED; MATERIAL11 INTEGRATED/VERIFIED LOCAL/TEST |
| Whole M3 / native application | IN_PROGRESS / NOT VERIFIED; A08/P01/P05/account/renewal/collector/A12 OPEN |

Executed source **bde0c48af74f23cd6430fc669ea4635e21aa68c6**,
tree **f2be86c21f754e7997aa4a04ee07d0952fefe940**, sole parente7c2730… .
[Run39141370282](https://github.com/Elefesys/ai-service-manager/actions/runs/39141370282),
job117716323052: all13 steps SUCCESS;57native=5source+52actualPG,0skip/xfail/deselection.
Runner40 testcases+78subtests (JUnit tests118 includes subtests),2.50s.
Payload329.164s; receipt358.535s within unchanged20m. Actual Settings TEST and
RuntimeDatabase.check schema0013 refusal reached/PASS; first run remains FAIL.

Pinned stock PG18.6/vector0.8.6/btree_gist1.8; Python3.13.16/uv0.10.0/frozen lock.
Actual logins/roles/52reset proofs/independent167 unique functions+45tables/catalog/
owned cleanup/clean source PASS. All282 archived bytes/modes matched C0-approved source.
Full profilec8a335b808f11b0c6f3d784731ddc95bf1023e6f1881aff5448659388f927a7a,
nonfunction57e03fe369be4bd03116ce380e37a9b447a2bc1a72e3bbf2a70c7ac08d69e370,
verifier bodyd485135ecccf986a2b16e71dd451f95508847bb455f8fbf987cf5092ec5de8a6.

[Artifact12142480040](https://github.com/Elefesys/ai-service-manager/actions/runs/39141370282/artifacts/12142480040),
2932595bytes/37files,expires2026-10-25; ZIP SHA256
a1177528f52e11d26e769a4d1da865944415018277d0ce6e2ad898a76d7e1406.
Source tarc1031b8dcd64372047dafce60c069b60f0e89e2d825cd9b3132e6f72daa4bbb2;
manifest315a8f29df3a9ec3b12a6f949ae9f43f6d36224d88c8fcfc3c60c8e8284bc6ba.
Full evidence/scope:[HANDOFF§0](tasks/M3_HANDOFF.md#0-текущая-выдача-c0--native-runtime-r1-после-stock-db-pass--2026-10-18-utc).

C0 preparation sole parentbde0c48…; ONLY HANDOFF/REGISTER changed,280 source blobs
unchanged. Full prepared start SHA/tree in canonical PR34 task. Branches:
c0/m3-1-native-context-runtime-prep-r1 and c3/m3-1-native-context-runtime-r1.
C3 exact31 existing+6NEW paths, including three native modules and separate
unit/API/runtime PG carriers. Existing native57/SQL/runner/workflow unchanged.
Shared foundation.py authorized ONLY route wiring; schema0012/Settings/readiness
remain unchanged until separate C6 coherent host/schema pairing. OpenAPI generated;
TS/UI still later/unpaired. Source checkpoint is not application rollout.

Main e205e22051bc06295758b504d84699652b176c15/schema0012 unchanged;
execution and C6R2=bde0c48… frozen; old candidatebbc3d42…/deliveries historical.
No0014/applied migration edits; full contract756397bytes/SHA256
e7f3796fcff8640ffca203266ecf7b5988f7ab1bd24850b12e923122abf5d281/original11 frozen.
C3 return REVIEW→HOLD; C0 review then separately scoped C1/C6/C5, C8/full CI/user merge.
No Actions/new PR/full CI/VM/provider/send/deploy/renewal/other agent launches.
D1/D2/D3 limits and all caps retained;M4out,IMPL-05DEFERRED. Earlier blocks are history.

<a id="текущий-статус--stock-db-fail-c6-runner-r2--2026-10-18-utc"></a>

## История — stock DB FAIL; C6 runner R2 / 2026-10-18 UTC

[C0 source approval](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6251106119),
[actual run disposition](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6251192609).
**Два C1 DB P2 CLOSED. Один C0-NC-RUNNER-01/P2 OPEN; C6 correction ACTIVE.**
M3 IN_PROGRESS; native runtime NOT VERIFIED. Stock environment gap воспроизведения
снят, но complete carrier/foundation gate остаётся BLOCKED из-за child configuration.

| Task / finding | Current state |
|---|---|
| C1-NC-DB-01/P2 | CLOSED: C0 source review +3 stock PG priority/no-write cases |
| C1-NC-DB-02/P2 | CLOSED: Resume mapping +worker permanent HOLD stock PG cases |
| C2-M3.1-NATIVE-CONTEXT-DB-R2 | INTEGRATED in C0 test candidate bbc3d42…; corrections verified scoped; C2 HOLD |
| C6-M3.1-NATIVE-CONTEXT-DB-STOCK-RUNNER-R1 | REVIEW/CHANGES_REQUESTED after actual stock run; old task COMPLETE/HOLD |
| C0-NC-RUNNER-01/P2 | OPEN: isolated child lacks ASM_ENVIRONMENT=TEST; foundation check not reached |
| C6-M3.1-NATIVE-CONTEXT-DB-STOCK-RUNNER-R2 | IN_PROGRESS; exactly2 runner/test paths; source-only correction |
| Stock run39136349844/attempt1 | FAIL:56/57 native PASS;38 runner tests+76 subtests PASS; independent167/45 catalog PASS |
| Corrected stock run | TODO/HOLD until C0 reviews exact C6 R2; no automatic retry |
| C1/C2/C3/C5/C8; C6 host/operator | HOLD; next backend/API/UI/source-schema work not issued |
| Contract R2 / MATERIAL | Contract9 CLOSED/Q01 RESOLVED; MATERIAL11 INTEGRATED/VERIFIED LOCAL/TEST |
| Whole M3 / native runtime | IN_PROGRESS / NOT VERIFIED; A08/P01/P05/renewal/collector/account/A12 OPEN |

Combined tested **bbc3d42a5cd13736928a6a57f02e299a9c92a0a4**,
tree**f34ac327244a323697a602ea5fdab752f213fdb3**, parents C2
861bdf4f77f907768b073eab1daa24cce59f9d3a and C6
4ccbb40a69b74dca0bef730d82ac425309ee7554; exact union of their8 paths.
All282 source blobs/modes, archive and manifest verified. Candidate/execution branches
remain bbc3d42…; main e205e22051bc06295758b504d84699652b176c15/schema0012 unchanged.

Actual stock PG18.6/vector0.8.6/btree_gist1.8,Python3.13.16/uv0.10.0/frozen deps.
Run39136349844 job117701524374: carrier232.906s/exit1, catalog exit0, owned cleanup/
clean source PASS, receipt260.532s within20m. All5 new C2 PG cases PASS. Only failure:
test_fresh_catalog_exact_security_and_foundation_fail_closed at Settings() missing
environment; intended schema0013 RuntimeDatabase.check refusal NOT REACHED.
C0 non-DB reproduction confirms exact child omission; explicit TEST validates.
No SQL defect inferred from this configuration failure;56/57 is not aggregate PASS.

Artifact12140326093,2935013 bytes, SHA256
d043652088e71f026198022f80c3f53b0068e8510f9364481efd21a2263519d6;
[run and artifact](https://github.com/Elefesys/ai-service-manager/actions/runs/39136349844),
retention2026-10-25. Full corrected installed profile
c8a335b808f11b0c6f3d784731ddc95bf1023e6f1881aff5448659388f927a7a;
nonfunction57e03fe369be4bd03116ce380e37a9b447a2bc1a72e3bbf2a70c7ac08d69e370.
Full artifact/source/OID/role/failure evidence and scope are in
[HANDOFF§0](tasks/M3_HANDOFF.md#0-текущая-выдача-c0--stock-runner-r2-после-одного-fail--2026-10-18-utc).

New C0 preparation has sole parentbbc3d42… and only HANDOFF/REGISTER delta;
canonical task supplies full start SHA/tree. Branches:
c0/m3-1-native-context-db-stock-followup-r1 and
c6/m3-1-native-context-db-stock-runner-r2, same start.
C6 write allowlist ONLY scripts/native_context_db_catalog.py and
tests/test_native_context_db_runner.py. Explicit TEST child +real Settings config
regression; preserve reset/secret exclusion and all ownership/source guards.
Native57 cases/SQL/foundation/contracts/workflow/locks/pins/applied12/original11 frozen.
Current full contract756397 bytes SHA256
e7f3796fcff8640ffca203266ecf7b5988f7ab1bd24850b12e923122abf5d281 unchanged.

C6 returns REVIEW then HOLD; C0 separately reviews and authorizes one corrected
full stock run with unchanged20m cap. No Actions/full CI/new PR/VM/provider/live/
renewal/deploy in this source task. C8/full CI/user merge still later gates.
M4 out, IMPL-05 DEFERRED; no other limits changed. Prior assignments below are history.

<a id="текущий-статус--db-r2-correction-и-stock-runner-preparation--2026-10-18-utc"></a>

## История — DB-R2 correction и stock runner preparation / 2026-10-18 UTC

[C0 disposition](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6250016242) принял
[C1 CHANGES_REQUESTED](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6249871164)
и [C6 BLOCKED/PG NOT RUN](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6249901315).
**Два implementation P2 OPEN; stock evidence OPEN.** Source-only/catalog-definition
PASS не является installed PG или runtime acceptance.

| Task / finding | Current state |
|---|---|
| C1-NC-DB-01/P2 | OPEN: semantic priority HUMAN_REQUIRED, filtered ordinality неверна |
| C1-NC-DB-02/P2 | OPEN: Resume-only NEW_OBSERVATION→CONTEXT_CONFIRMATION_REQUIRED; worker reason сохраняется |
| C1-M3.1-NATIVE-CONTEXT-DB-REVIEW-R1 | Review COMPLETE/CHANGES_REQUESTED accepted; C1 HOLD |
| C6-M3.1-NATIVE-CONTEXT-DB-REPRO-R1 | BLOCKED environment/PG NOT RUN; source scope принят; old task C6 HOLD |
| C2-M3.1-NATIVE-CONTEXT-DB-R2 | IN_PROGRESS по exact task; четыре scoped paths, findings пока OPEN |
| C6-M3.1-NATIVE-CONTEXT-DB-STOCK-RUNNER-R1 | IN_PROGRESS по exact task; четыре NEW runner/workflow/test paths, execution NOT RUN |
| Stock run on combined corrected source | TODO/HOLD до C0 review обоих source returns; один future job20min |
| C3/C5/C8; C6 paired host/readiness implementation | HOLD; backend/API/V3/Audit/Console/operator не выданы |
| Contract R2 / MATERIAL | Все9 contract findings CLOSED/Q01 RESOLVED; MATERIAL all11 INTEGRATED/VERIFIED LOCAL/TEST |
| Whole M3 / native runtime | IN_PROGRESS / NOT VERIFIED; P-01/A08/P-05/renewal/collector/account/A12 OPEN |

Общий task start — C0 preparation с sole parent6a244ceed01388d85ecdd47fd373c6547fd34654,
treeb97e1c8964cc493b81976ddb349dba3ec03266c4. Preparation меняет только HANDOFF/REGISTER;
полные SHA/tree в canonical C0 tasks. Ветка c0/m3-1-native-context-db-followup-r1.
Новые task branches c2/m3-1-native-context-db-r2 и c6/m3-1-native-context-db-stock-runner-r1
созданы на этом start; отдельные checkouts, normal FF/expected-head. Старые reviewed
0268331 DB source и6a244ce instructions refs frozen. Код start соответствует0268331,
runtime main e205e22051bc06295758b504d84699652b176c15/schema0012 unchanged.

[Полные scopes/criteria](tasks/M3_HANDOFF.md#0-текущая-выдача-c0--native-context-db-r2-и-stock-runner--2026-10-18-utc).
C2 allowlist:0013_native_context.py, два native test modules, append contract§16.17+.
C6 allowlist:NEW .github/workflows/native-context-db.yml,
scripts/test_native_context_db.sh,scripts/native_context_db_catalog.py,
tests/test_native_context_db_runner.py. Disjoint paths; ни один исполнитель не
меняет HANDOFF/REGISTER, applied12/original11/deps/locks/ci.yml/ci.sh/runtime gates.

Contract full745994-byte prefix/SHA256
4c0187790c2e00a64a343173663072e4e51765a2aa922bc480681473dcef8886 frozen.
0013←0012 — исправляемый unmerged/unreleased successor, не новая0014.
R1 full profile11e26c… исторический; после body correction independently derive
corrected expected/installed profile. Nonfunction57e03f… должен сохраниться.

C6 source submission не запускает Actions: workflow push filter только future
c0/m3-1-native-context-db-stock-r1. C6 execution branch не создаёт.
C0 после двух returns/rereview объединяет deltas, фиксирует exact combined SHA/tree,
проверяет runner и запускает один isolated hosted stock job20min.
Fresh own DB/reset ownership/real LOGIN/full167+catalog/clean-source/artifacts/
owned cleanup обязательны. Нет повторного patched-root build, shared DB или
подмены PG NOT RUN. Full CI/C8/user merge не отменены.

C2/C6 возвращают REVIEW source → HOLD; addressed findings не CLOSED.
Existing budgets/caps unchanged, IMPL-05 DEFERRED/M4 вне scope.
Ниже historical R1 review assignment; его ACTIVE C1/C6 не current.

<a id="текущий-статус--native-context-db-r1-review-c1c6-independent-checks--2026-10-18-utc"></a>

## История — NATIVE-CONTEXT DB-R1 REVIEW; C1/C6 independent checks / 2026-10-18 UTC

[C0 intake](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6249640362),
[C2 return](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6248340477).
**Source identity/scope PASS; DB implementation REVIEW, runtime NOT VERIFIED.**
C2 reported51 PG/source cases на lab PG с изменёнными startup root checks:
stock pinned reproduction ещё OPEN. Это disclosed evidence limit, не установленный
SQL bug. C04 source-only assertions/AST/predecessor checks не являются PG run.

| Task | Status / authority |
|---|---|
| C2-M3.1-NATIVE-CONTEXT-DB-R1 | REVIEW / C2 HOLD; frozen0268331e5b57f87e7f51f3973610cb83477662e8 |
| C1-M3.1-NATIVE-CONTEXT-DB-REVIEW-R1 | IN_PROGRESS по exact C0 task; read-only SQL/contract/ABI review |
| C6-M3.1-NATIVE-CONTEXT-DB-REPRO-R1 | IN_PROGRESS по exact C0 task; independent catalog + stock focused reproduction |
| C3 backend/API/worker/Audit-V3, C6 host/readiness implementation, C5 Console | TODO/HOLD до C0 disposition двух reviews; не начинать по этому source intake |
| C8/CI/native integration/account | TODO/HOLD; checkpoint не merge-ready/deployable |
| Accepted contract R2 | ACCEPTED design; все9 CLOSED/Q01 RESOLVED сохраняются, implementation evidence отдельно |
| MATERIAL/main | INTEGRATED/VERIFIED LOCAL/TEST/all11 CLOSED; e205e22051bc06295758b504d84699652b176c15/schema0012 |
| Whole M3 | IN_PROGRESS; native runtime/P-01/A08/P-05/renewal/collector/account/A12 OPEN |

[Полные две выдачи и критерии](tasks/M3_HANDOFF.md#0-текущая-выдача-c0--независимая-проверка-native-context-db-r1--2026-10-18-utc).
Review/test target0268331e5b57f87e7f51f3973610cb83477662e8,
tree3f2f8416f6d286cca7e826b1272f450c0e5a0907,
sole parent9cebc175959eba565dcd7b979a91d04423fa94fa.
C0 coordination preparation sole parent0268331 меняет только HANDOFF/REGISTER;
ветка c0/m3-1-native-context-db-review-r1, exact preparation identity в C0 tasks.
**Preparation с инструкциями не заменяет review/test target.**
c2/m3-1-native-context-db frozen; C1/C6 отдельные local review branches/checkouts,
write allowlist EMPTY, no remote branches/commits/PR; после каждого return reviewer HOLD.

Delivery5 paths,+7624/−0,278 blobs/273 unchanged, applied0001–0012/original11 frozen.
0013←0012 reservation сохранена. Full R2 prefix714947/SHA256
d032a4b699767f58f60288fbe17808b69bf98627d8c11acb8df2c9a439ae8346 exact;
append§16.11–16.16 не меняет accepted semantics. Full delivery contract745994 bytes
заморожен на время reviews. Права на исправление C2 выдаст C0 отдельно по findings.

C6 разрешены own disposable stock pinned DB/frozen Python3.13 и focused51 carrier,
не whole stack/full CI/Actions/VM/live/API/browser/sends. DROP/RESET только созданной
для этой проверки asm_test после проверки владения host/port/process/volume.
No root-check patch/role spoof/source or gate edits. Если stock setup недоступен,
BLOCKED/PG NOT RUN + actual blocker/minimal proposal; required proof остаётся OPEN.
Independent167 definitions including profile body + exact nonfunction catalog;
DB valid=true не доказывает trusted source/drain/process readiness.

Следующее C0 решение: correction либо paired C3/C6 → C5 → C8/CI/integration.
Main не менять; no deploy/merge implication. Все budgets/caps unchanged,
IMPL-05 DEFERRED; M4 вне scope. Историческая DB выдача ниже завершена возвратом,
её ACTIVE/IN_PROGRESS не текущий статус.

<a id="текущий-статус--native-context-contract-accepted-c2-db-r1--2026-10-18-utc"></a>

## История — NATIVE-CONTEXT contract ACCEPTED; C2 DB-R1 выдача / 2026-10-18 UTC

[C0 acceptance](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6246954666),
[C1 PASS](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6246639567),
[C2 PASS](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6246768008).
**Все9 distinct contract findings CLOSED; C2-NC-Q01 RESOLVED.**
C0-NC-CONTEXT-01=C1-NC-01=C2-NC-01 — один coverage finding.
C1-NC-02/03/04,C2-NC-02/03/04/05 и C0-NC-DOC-01 закрыты в contract scope.
Future implementation assertions не выполнены этим решением.

| Task / boundary | Current status / owner |
|---|---|
| C3-M3.1-NATIVE-CONTEXT-CONTRACT-R2 | ACCEPTED contract/design; C3 HOLD |
| C1/C2 CONTRACT-REVIEW-R2 | COMPLETE/PASS accepted; C1 HOLD, C2 получает отдельную DB выдачу |
| C2-M3.1-NATIVE-CONTEXT-DB-R1 | IN_PROGRESS после exact C0 task; единственный implementation author, [действующий scope](tasks/M3_HANDOFF.md#0-текущая-выдача-c0--c2-m31-native-context-db-r1--2026-10-18-utc) |
| Native backend/API/worker, source/schema host integration, Console | TODO/HOLD; отдельные C3/C6/C5 scopes после C0 DB intake |
| Native C8/CI/integration/account | TODO/HOLD; DB checkpoint не merge-ready/deployable; mandatory gates не отменены |
| MATERIAL/runtime main | INTEGRATED/VERIFIED LOCAL/TEST/all11 CLOSED; e205e22051bc06295758b504d84699652b176c15/schema0012 unchanged |
| Whole M3 | IN_PROGRESS; P-01/A08/P-05 renewal/collector/account/A12 OPEN; native runtime NOT VERIFIED/account NOT OBSERVED |

Reviewed contract0cdd66cc135c8797224e8dc0e87bc3280ad446c1,
tree11335a808d4468c78af17501849c52202b811ff7.
C0 preparation sole parent — этот R2; только HANDOFF и этот реестр меняются.
Actual full continuation SHA/tree — в canonical C0 PR34 assignment.
Branch **c2/m3-1-native-context-db**, отдельный checkout/normal FF; C3 branch frozen.
Migration reservation **0013_native_context.py /0013←0012**; applied0001–0012 frozen,
renewal не назначать competing0013. При drift/conflict — C0 до публикации.

Exact write permission **5 paths**, полное содержание/проверки в handoff§0:
migrations/versions/0013_native_context.py (new),
tests/test_m3_1_native_context_migrations.py (new),
tests/test_m3_1_native_context_postgres.py (new),
tests/test_tenancy_postgres.py (native inventory/security delta only),
docs/tasks/M3_CONTRACT.md (append§16.11+ with substantive implementation only).
C0 owns HANDOFF/REGISTER/AGENTS; backend/API/OpenAPI/UI/readiness/scripts/workflows/
dependencies/original11/applied migrations вне scope.
R2 contract **714947 bytes/SHA256d032a4b699767f58f60288fbe17808b69bf98627d8c11acb8df2c9a439ae8346**
побайтно frozen; PROPOSED/OPEN/unassigned ниже — исторический reviewed state,
текущая C0 выдача заменяет статусы, не technical semantics.

D4 choices accepted: private3 tables, same-Job token/result markers, stable snapshot
projection и1024-gap/probe1025 fail-closed bound. Обязательны indexable source→old mark
для duplicates, early supersede/terminal marker cleanup, один first Escalation cancel
(Takeover уже может его выполнить), actual callee/policy snapshot discipline.
D1/D2/D3 limits/latest canonical-state obligation сохранены; no M4 summary/native vision.
Huge/unrepresentable context → manual/UNRESOLVED, no deletion/cap increase bypass.

Current foundation/source всё ещё0012; DB0013 checkpoint **не включать** с неподходящим
runtime и не ослаблять readiness. C2 разрешены focused source/unit/realPG18 synthetic
disposable checks и publication task branch; no CI/new PR/HTTP/browser/host operator/
account/VM/working DB-S3/sends/deploy/renewal. Следующий coherent source и PR/gates
назначает C0; никакого implied merge/deployment. Budget/worker caps unchanged,
IMPL-05 DEFERRED; M4 не выдан. Return REVIEW/DB checkpoint→C2 HOLD.

Historical R2 review/current-status snapshot ниже сохранён;9 OPEN в нём не current.

<a id="текущий-статус--c3-native-context-r2-review--2026-10-18-utc"></a>

## История — C3 NATIVE-CONTEXT R2 REVIEW / 2026-10-18 UTC

**C3-M3.1-NATIVE-CONTEXT-CONTRACT-R2 — REVIEW / docs proposal → HOLD после return.**
[C0 assignment](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6245868587),
[C0 dispositions/design choices](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6245858507),
[C1 return](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6245768491),
[C2 return](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6245810317),
[contract§16](tasks/M3_CONTRACT.md#16-native-context--proposed).
C1/C2 COMPLETE/CHANGES_REQUESTED accepted→HOLD; C5/C6/C8 HOLD.

| Binding / task | Current disposition |
|---|---|
| Correction parent/tree | `315c42e2ef03ace056279fe019efef5100665c7c` / `348519b752e05aae7d410f4a97ac7685ac77e8e0`, reviewed proposal baseline |
| Branch/publication | `c3/m3-1-native-context-contract-r1`, one ordinary fast-forward commit; sole parent above; exact published identity/statistics in canonical PR34 return. No amend/rebase/force/new PR |
| Write scope | Exactly `docs/tasks/M3_CONTRACT.md` proposed§16, `docs/tasks/M3_HANDOFF.md`, this register; history preserved. No code/tests/OpenAPI/migration/source-original edits |
| Accepted runtime | MATERIAL INTEGRATED/VERIFIED LOCAL/TEST/all11 CLOSED; main `e205e22051bc06295758b504d84699652b176c15`, tree `85206b9c66ac151f3847aa39f46fb75663a18b91`; CI38960113060 attempt1 push/main9+clean9 SUCCESS unchanged |
| R2 concrete choices | Mandatory coverage guard/tail eviction hold; STABLE same-snapshot classification/own-write separation; same-Job bounded pending recheck; closed policy/read/errors/body/cursor; Escalation hold+pre-C connection lock; replayable LOCAL/TEST policy receipt; explicit pre-C/NULL bootstrap |
| Minimal data delta proposed | Two context evidence tables + one immediate policy command receipt; C/connection/control links and Job wait marker. Exact full FK/RLS/ACL/signature/typed Audit obligations; no generic framework |
| Status limit | Native contract PROPOSED/NOT ACCEPTED; implementation NOT VERIFIED. Nine findings and one clarification below OPEN despite addressed proposal |

| Finding / full alias / severity | Current disposition / R2 correction |
|---|---|
| C0-NC-CONTEXT-01 = C1-NC-01 = C2-NC-01 / P1 | OPEN;§16.4/16.5 coverage_ok every admission, full handoff/replacement; NC01/02/08/20 |
| C1-NC-02 / P2 | OPEN;§16.5.1 closed matrix/precedence/legacy NULL variant; NC10/16/19 |
| C1-NC-03 / P2 | OPEN;§16.4 exact4096 total body/Unicode/cursor/preview/wire; NC06/10/11/20 |
| C1-NC-04 / P2 | OPEN;§16.6.3 Escalation context_hold/read/list/strict UI; NC14/19 |
| C2-NC-02 / P1 | OPEN;§16.6.1 post-wait one snapshot/terminal retry/own writes; NC12/13 |
| C2-NC-03 / P2 | OPEN;§16.6.2 durable WAIT/reclaim/visible exhaustion; NC14/15/18 |
| C2-NC-04 / P2 | OPEN;§16.6.3 RESOLVE connection before C/retained terminal priority; NC11/14/19 |
| C2-NC-05 / P2 | OPEN;§16.7.1 trusted policy command+receipt/CAS/hash/Audit/replay; NC15/19 |
| C0-NC-DOC-01 / P3 | OPEN pending C0 intake; EOF corrected, actual R2 git diff --check and three-doc integrity in return |
| C2-NC-Q01 / clarification | OPEN;§16.6.1 MATERIAL no-C queue/defer, failed/unsequenced bootstrap; NC09/13/19/20 |

C0 D1/D2/D3 accepted limited design choices, не acceptance всего контракта.
Next minimal scope — C0 intake + targeted C1/C2 rereview of concrete R2; D4 schema/
wire/recovery/1024-gap-bound/policy-carrier review перед отдельным runtime assignment.
Applied0001–0012 frozen; successor revision/predecessor/reservation unassigned.
Frozen through§15.18 exact603955 bytes, SHA256
`9643365fa8b534d6cf37a181c7c03ed76bd16b9d559016794b377b9a1eb1064b`.

Source-backed inspection/manual finite traces only; original11/manifest/supplied
originals rechecked; actual R2 `git diff --check` **EXIT0**; prefix/3-path/links PASS,
69 future paths=57 existing+12 proposed new. Full verification/identity in canonical
return. Historical R1 C3 NOT RUN (exec outage) и C0 EOF EXIT2
remain historical facts. Product pytest/PG/Docker/Playwright/build/services/install/
CI actions/operator commands/account/VM/Telegram API/working DB/S3/sends/renewal/
deploy/expenses NOT RUN. No new PR/main/old PR34 branch mutation.

Whole M3 IN_PROGRESS; P-01/latest-human-context/A08, P-05 renewal/collector,
P-A03-09 account и M3-ACCEPTANCE/A12 OPEN. Gate OFF; merge не deployment.
Budgets S/600/P720/fixed120/+480/S+1200/cleanup90/state25/browser25/foundation45/
3s/60s/10s и worker caps unchanged; IMPL-05 DEFERRED, M4 вне scope.

<a id="текущий-статус--material-принят-c3-native-context-review--2026-10-17-utc"></a>

## История — C3 NATIVE-CONTEXT R1 REVIEW / 2026-10-17 UTC

**MATERIAL INTEGRATED/VERIFIED LOCAL/TEST; whole M3 IN_PROGRESS.**
[C0 postmerge receipt](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6228792048),
[C3 docs assignment](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6228802023),
[contract§16](tasks/M3_CONTRACT.md#16-native-context--proposed).

| Task / binding | Current disposition |
|---|---|
| PR34 / accepted main | MERGED. `e205e22051bc06295758b504d84699652b176c15`; tree `85206b9c66ac151f3847aa39f46fb75663a18b91`; migration0012 integrated, applied0001–0012 frozen |
| Actual CI / independent review | [CI38960113060 attempt1 push/main](https://github.com/Elefesys/ai-service-manager/actions/runs/38960113060),9 jobs +9 clean SUCCESS; [C8 PASS](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6223489359) on same candidate/tested tree |
| MATERIAL findings | All11 CLOSED by C0. Historical OPEN3/NOT RUN/Draft blocks below are source history, not current gates |
| C3-M3.1-NATIVE-CONTEXT-CONTRACT-R1 | **REVIEW / proposal**, then **C3 HOLD**. Separate `c3/m3-1-native-context-contract-r1`, exact sole parent accepted main; one substantive docs commit, full identity/numstat in canonical return |
| Authorized diff | Exactly `docs/tasks/M3_CONTRACT.md` append§16, `docs/tasks/M3_HANDOFF.md` current block, `docs/TASK_REGISTER.md` current block/history labels. No code/tests/generated API/migrations/workflows/originals edits |
| Mechanism proposed | Explicit live OWNER reconciliation in HUMAN, immutable R/Audit/V+1, then existing Resume selects R with CAS and G/F atom. New provider observation N causes conservative review hold without native HUMAN guess; source missing cannot be inferred complete |
| Data/API/reader | Two private evidence tables; C pointer/N, connection policy/P, nullable Resume relation; new context read/observations/reconcile routes. V3 current R+bounded canonical tail, honest TEXT_ONLY/media unavailable; no Message/Outbox/File/send fabrication |
| Security/recovery | Live auth/CSRF/tenant+Client relations, DB hash/key/CAS including ingress checkpoint; pending/failed gaps; exact replay never overwrites newer HUMAN/R or bumps again; retained UNKNOWN/in-flight |
| Compatibility | V1/V2 hashes/receipts/snapshots retained, old IGNORED never backfilled/replayed; bootstrap H/AI, PAUSED/reenable P+1, used downgrade fail before DDL; revision/predecessor not assigned |
| Evidence / limitation | Source/manifest/originals/accepted bindings inspected; NC01–NC20 manual traces only. Final prefix/tree/path/read-back/whitespace/link checks in receipt. Exec-server outage blocks final local `git diff --check` (NOT RUN); separate whitespace check, no runtime tests |
| C0 decisions | D1 assurance/LOCKED/A08 scope; D2 conservative hold availability; D3 TEXT_ONLY media limit; D4 C1 API/security + C2 FK/RLS/serialization/V3 reviews, then exact owner scopes/revision |
| Still OPEN | P-01/latest-human-context/A08, P-05 renewal/collector, P-A03-09 account evidence, M3-ACCEPTANCE/A12. Native design not accepted/integrated/verified by this source |
| Other owners / next step | C1/C2/C5/C6/C8 HOLD pending separate C0 tasks. Next minimal work decision/reviews, C3 contract R2 only if needed; no new PR/runtime/probe/renewal/deploy |

Contract prefix through§15.18 exact603955 bytes, SHA256
`9643365fa8b534d6cf37a181c7c03ed76bd16b9d559016794b377b9a1eb1064b`.
Merged MATERIAL is not VM deployment; gate OFF. No runtime/PG/browser/build/services/
install/Actions operations, sends/account/VM/S3/expenses. Budgets S/600/P720/fixed120/
+480/S+1200/cleanup90/state25/browser25/foundation45 and3s/60s/10s unchanged.
IMPL-05/broad optimization DEFERRED. Existing source evidence is preserved below.

<a id="текущий-статус--c2-m31-material-sent-lock-r5--2026-10-16-utc"></a>

## История — C2-M3.1-MATERIAL-SENT-LOCK-R5 / 2026-10-16 UTC

**MATERIAL/M3 IN_PROGRESS; PR34 Draft/BLOCKED; three distinct findings OPEN.**
[C0 source task](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6220709356),
[C0 R4 disposition](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6220674632),
[§15.18](tasks/M3_CONTRACT.md#1518-c2-m31-material-sent-lock-r5--single-targetcontext-updates-and-typed-tenancy-identity--2026-10-16-utc).

| Task / binding | Current source result / actual gate |
|---|---|
| C2-M3.1-MATERIAL-SENT-LOCK-R5 | REVIEW on return, then HOLD. Separate branch c2/m3-1-material-sent-lock-r5, exact base/sole parent36240388fa580e563699c4dec3fd989cc2dd09f6/tree cb5c38e78a145184d8792f53702e102275fbb785; one focused descendant, full head/tree/numstat in receipt |
| Main / PR34 | Main/frozen E933ddd284ff5b77fb1aa88a4270ab0032bc499c9/0011; OPEN/Draft PR34 c6/m3-1-material-compat stays36240388; no advancement |
| Source cause / correction | Actual55P03/material_apply frame, exact FK UNKNOWN. Pinned PG18 current-XID RI path supports repeated target and C updates as connection lock edges. One target bind+final-current UPDATE; one shared changed-SENT C+2 UPDATE, ordinary/default C+1 and no-op/unmatched/UNKNOWN behavior preserved |
| Private typed identities | Apply adds previous jsonb, context adds delivery boolean DEFAULT false; no new overload/capability.132 functions/23 additions/2 runtime/21 private/7 invoker/16 SECDEF, same owner/search_path/grants. Tenancy resolves closed full regprocedure signatures to unique OIDs and compares exact sets/profiles |
| Regression source | Original single finish_send/3s/held connection FOR UPDATE/arguments/same-call diagnostic preserved; exact post-success SENT/current/version/Audit/effect/history readbacks. Neighbor no-op SENT plus Message/C overflow arms with intended22003 and41 data+actual metadata whole-atom rollback; PG NOT RUN locally |
| Local checks | Existing online-DDL test1 PASS/69 deselected/0.84s; cached Ruff0.16.7 check/format3 modules, compile/diff/AST/source audits PASS.3.12.14, packaged3.13 absent;131 statements/42 tables/132 functions,127 other profiles and53 other test definitions exact; no install/bootstrap/services/runtime run |
| Actual baseline | CI38926368179/attempt1, tested merge d3c39fa8977d86aa25f6ab9cc713a0c7f55d2f22:8 SUCCESS/1 FAILURE, clean8 SUCCESS/1 SKIPPED;1444 units PASS, PG797 PASS/2 FAIL. Browser308 Vitest/44 Playwright and both complete state lanes/clean PASS. Historical browser cause UNKNOWN |
| CLOSED8 by C0 | C1-R2-02 (C1-R3-01 alias), C2-MAT-02, C1-R3-03, C0-R3-01/02/04/05, C5-R3-01. Earlier scoped closures/regression bridge remain |
| OPEN3 | C1-MAT-01/P1 (C1-R3-02 alias), C0-R3-03/P2, C2-MAT-01/P1. No source self-closure or INTEGRATED/VERIFIED |
| Remaining actual gates | C0 source intake then same PR normal automatic CI, full9+clean9, full foundation post-PG tail, dedicated tenancy profile/ACL/SENT atomicity and both complete state lanes again, remaining owners then independent C8. C1/C3/C5/C6/C8 HOLD |

Contract prefix through§15.17 is exact592048 bytes/SHA256
ad5697568bcd71639c06fbf827c97481c9e1149879a538518599866a72fb3604.
Six changed paths inside eight allowed; applied0001–0011/ORIGINAL17/OLD_CHECK4,
original11/product/DTO/Worker/mapper/frozen/runtime/scripts/workflows/Compose/pins/
locks/frontend exact. Physical schema and0012←0011 unchanged. Foundation tail and
clean gate were not reached after PG failure; other green jobs do not replace them.
Gate OFF; normal P prep719.560822218s left0.439177782s, foundation43:11 is not full45min
acceptance or optimization authority. S/600/P720/fixed120/+480/S+1200/cleanup90/state25/
browser25/foundation45 and3s/60s/10s unchanged. No clock reset/subtraction/retry/budget
increase/Actions operations/PR-head move/new PR/merge/live/VM/working DB/S3/sends/
deploy/native/A08/P-A03-09/renewal/collector/M4. IMPL-05/broad optimization DEFERRED.
Earlier sections retain their historical statements.

## История — C2-M3.1-MATERIAL-CURRENT-PROFILE-R4 / 2026-10-16 UTC

**MATERIAL/M3 IN_PROGRESS; PR34 Draft/BLOCKED; eleven distinct findings OPEN.**
[C0 source task](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6218233521),
[C0 R3 disposition](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6218176738),
[§15.17](tasks/M3_CONTRACT.md#1517-c2-m31-material-current-profile-r4--test-boundaries-and-same-call-sent-diagnostics--2026-10-16-utc).

| Task / binding | Current result / actual gate |
|---|---|
| C2-M3.1-MATERIAL-CURRENT-PROFILE-R4 | REVIEW on return, then HOLD. Separate c2/m3-1-material-current-profile-r4, exact base/sole parent89f9e157ddfc328ba4564fc003b047f517352cdf/tree9be95d45e6a70bf76adf146c1035e571d52205af; one focused descendant, final identity/numstat in canonical receipt |
| Main / PR34 | Main/frozen E933ddd284ff5b77fb1aa88a4270ab0032bc499c9/0011; PR34 OPEN/Draft c6/m3-1-material-compat stays89f9e15; no advancement |
| Source | Nine named test modules + three documents only. Wire dates, V2 held ingress/lifecycle, exact current/23-signature profiles, actual-stage0011 seed, UTC caller; complementary R3 metadata gives41+1. Existing assertions and product/migrations/frozen sources unchanged |
| SENT | Single original finish_send/3s/held FOR UPDATE with bounded closed metadata only; primary exception survives diagnostic/cleanup failures. No runtime fix; primary cause UNKNOWN |
| Local checks | Ruff0.16.7 check/format9 files, compile/diff/AST/prefix/source audits PASS;235 other function bodies/decorators byte-exact.6 new pure pytest PASS/64 deselected/0.86s on3.12.14 plus DTO/V2/fingerprint/UTC probes; not packaged3.13 or PG. Initial6 PG-harness import failures led to pure helper placement; no installs/environment bootstrap |
| Actual baseline | CI38909147338/attempt1, merge d0fd7e5da7c29b1e065e72a7bfcc11519bdd39d6:5 SUCCESS/4 FAILURE, clean5 SUCCESS/4 SKIPPED;1438 units PASS, PG785 PASS/14 FAIL, browser43 PASS/1 FAIL, both state stop at fresh DTO after saved-V1 reader |
| CLOSED by C0 | C0-DIAG-02 (C1-R2-01 alias), C1-MAT-02, C2-MAT-03. C5-MATERIAL-01/C0-DIAG-01 retain scoped closures; full gates remain blocked |
| Eleven OPEN | C1-MAT-01/P1 (C1-R3-02 alias), C1-R2-02/P2 (C1-R3-01 alias), C2-MAT-01/P1, C2-MAT-02/P2, C1-R3-03/P2, C0-R3-01/P2, C0-R3-02/P2, C0-R3-03/P2, C0-R3-04/P2, C0-R3-05/P2, C5-R3-01/P2 |
| Independent work | C5-ESCALATION-RECOVERY-DIAG-R3 separately ACTIVE only frontend/e2e/messaging.spec.ts from89; no branch absorbed. C1/C3/C6/C8 HOLD; C2 HOLD after source receipt |
| Remaining actual gates | C0 accepts/combines both returns before same PR normal automatic CI;9+clean9, full PG/fresh DTO+tenant/wrong-Client/SENT/EXPIRED/ingress/catalog/ACL/populated reverse/R3 raw42/both full P-state/used recovery/cutover/restart/retained full120/export/all3 late-C negatives/owned cleanup, C1/C2/applicable C5 then independent C8 |

This source closes no actual finding. Historical R3 “all42” is corrected to41 data
tables; new scoped metadata read is future raw42 evidence, not an executed proof.
The entire§15.16 contract prefix582717 bytes/SHA2566f68bd44… and original11 remain
exact. No skip/xfail/marker/selector weakening or broader unrelated reruns.
Gate OFF; not INTEGRATED/VERIFIED. Original S/retained600/P720/remaining+480/
nominal S+1200/cleanup90/state25/browser25/foundation45 and individual limits unchanged.
No installs/new services/Docker/PG/browser runtime/Actions operations/PR-head/new PR/
merge/live/VM/working DB/S3/sends/deploy/native/A08/P-A03-09/renewal/collector/M4.
IMPL-05/broad optimization DEFERRED; earlier sections retain their historical status.

## История — C6-M3.1-MATERIAL-HARNESS-R5 / 2026-10-16 UTC

**MATERIAL/M3 IN_PROGRESS; PR34 Draft/BLOCKED; seven distinct findings OPEN.**
[C0 task](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6211450459),
[C0 disposition](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6211420811),
[§15.16](tasks/M3_CONTRACT.md#1516-c6-m31-material-harness-r5--packaged-inputs-and-saved-v1-reader--2026-10-16-utc).

| Task / binding | Current source result / actual gate |
|---|---|
| C6-M3.1-MATERIAL-HARNESS-R5 | REVIEW on return then HOLD. Branch c6/m3-1-material-harness-r5, exact base/sole parent d7cea5a2e9da7b384aeaf11dd41df3e1e4abcbff/tree a471c98e16343cf9d17d4d184df88ed491184544; one focused descendant, final identity/numstat in receipt |
| Main / PR34 | Main/frozen E933ddd284ff5b77fb1aa88a4270ab0032bc499c9/0011; PR34 OPEN/Draft c6/m3-1-material-compat/d7cea5a… unchanged |
| Unit inputs | Explicit verified frozen-H pins dependency before ROOT substitution; all11 real-entrypoint preparation cases/assertions preserved; no uncopied infra or Git dependency |
| Saved V1 | Complete non-NULL Job inventory; closed ordinary/guarded reader, actual Job-id response envelope only in memory; stored JSON/all fields/digest/no schema preserved, no Escalation form or product changes |
| Before / after | Exact d7 COPY baseline preparation[pass]:1 expected FAIL/0 subprocesses. Old controller block synthetic raw-input mismatch reproduced. Corrected110 PASS (78 fixture/32 helper cases), existing91 PASS;15 overlap/186 distinct;0 skip/xfail, restricted168-file layout |
| Preserved | Six-path scope;306538-byte runtime/shell/frozen fixture and decoder/original11/C3/product/migrations/ORIGINAL17/OLD_CHECK4/Inbox/current-T/PHOTO/observer/ACK/privacy/budgets exact; full§15.15 prefix576446 bytes/SHA25676ed7dd2… unchanged |
| CLOSED by C0 | C5-MATERIAL-01 and C0-DIAG-01, scoped actual d7/merge58542ff evidence; applicable regression bridge remains required |
| Seven OPEN | C2-MAT-01/02/03,C1-MAT-01/02,C0-DIAG-02 (C1-R2-01 packaging alias),C1-R2-02. R5 units do not close findings |
| Actual gates | CI38868575912/attempt1:6 SUCCESS/3 FAILURE,clean6 SUCCESS/3 SKIPPED. Prep623.690022374s/688.934643093s PASS720, not600/full-state. Full product PG/both complete P-state/used55000/recovery/cutover/restart/retained/full120/export/all3 late-C/9+clean9 pending |

C0 intake before C0 advances same Draft PR34 for normal automatic CI; remaining
C1/C2 acceptance, applicable C5 bridge, later independent C8. C6 HOLD after return;
C3/C1/C2/C5/C8 HOLD. Source/unit evidence only; no new Docker/PG/browser/Actions/
install/services/PR-head/new PR/merge/live operations. Gate OFF; not INTEGRATED/
VERIFIED. Original S/retained600/P720/+480/S+1200/cleanup90/individual/state25/browser25/
foundation45 unchanged. Native/A08/renewal/collector/M4 unissued; IMPL-05/broad
optimization DEFERRED. VM/working DB/S3/sends/deploy unissued; history below preserved.

## История — C6-M3.1-MATERIAL-CI-DIAG-R4 / 2026-10-16 UTC

**MATERIAL/M3 IN_PROGRESS; PR34 Draft/BLOCKED; all eight findings OPEN.**
[C0 R4](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6210115890),
[R3 intake/new packaging finding](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6210103047),
[§15.15](tasks/M3_CONTRACT.md#1515-c6-m31-material-ci-diag-r4--diagnostic-unit-image-inputs--2026-10-16-utc).

| Task / binding | Current source result / actual gate |
|---|---|
| C6-M3.1-MATERIAL-CI-DIAG-R4 | REVIEW on return, then HOLD. Branch c6/m3-1-material-ci-diag-r4; exact base/sole parent9cb1467c1705827a4e782421754850f5dee762ce, tree e0c1e5231cddfd25e44071990031371aaa16c482. One focused descendant; final head/tree/numstat in receipt |
| R3 / DIAG-01 | Host correction source/unit accepted by C0; complete306538-byte pre-pytest prefix and entire shell byte-exact. Actual state/CI acceptance pending |
| Main / PR34 | E933ddd284ff5b77fb1aa88a4270ab0032bc499c9/0011; PR34 OPEN/Draft c6/m3-1-material-compat/d810dde939f727085af15f7614eeddd36f4909b8 unchanged |
| Unit inputs | One pinned test-only JSON, four exact H objects/231153 decoded bytes; fixed paths/lengths/blob checks, bounded decode. No Git/runtime history. Host uses finite external Git-command/H doubles with actual copied blobs and explicitly synthetic identities; real loader/binding/observer unchanged |
| Observed before/after | Unchanged9cb source-only export:2 setup ERROR in1.35s, show/clone exit128. Corrected168-file development COPY layout without .git/usable Git:91 PASS/510 deselected in10.00s, JUnit0 failure/error/skip, no xfail; includes15 host+60 earlier invocation cases |
| Restrictions / control | Empty inherited environment; PATH only sh/python3, Git lookup None, audit blocks Git;0 Git subprocess attempts. Cached locked deps only. Revised loader still detects exact a9 missing-pytest defect:6 FAIL/9 PASS. No skip/marker/collection filtering changes |
| Preservation | Exact five-path scope; runtime prefix/SHA2563b1b9e4d… and shell7d1e08e… unchanged;168 other definitions/all host assertions/cases exact. Full§15.14 prefix569463 bytes/SHA256bd6f9cb9… preserved. Original11/C3/product/PG/migrations/Inbox-Job-inventories/frozen H-T-C-G-E/observer-P/privacy-ACK/limits/workflows/locks/budgets unchanged |
| OPEN findings | C2-MAT-01/P1, C2-MAT-02/P2, C2-MAT-03/P1, C1-MAT-01/P1, C1-MAT-02/P2, C5-MATERIAL-01/P2, C0-DIAG-01/P1, C0-DIAG-02/P1. DIAG-01 source-fixed; no actual acceptance claimed |
| Actual gates | Historical38850821014 remains4 SUCCESS/5 FAILURE, clean4 SUCCESS/5 SKIPPED; H cause UNKNOWN, Docker29 prep499.951432356s partial. C0 packaging intake before same Draft PR34 automatic CI; actual9+clean9/both complete state-P/retained-late-C/0012-PG/current-T→T2/PHOTO-browser then C1/C2/C5/later C8 required |

C6 HOLD after canonical return; C3/C1/C2/C5/C8 HOLD. Packaging/unit evidence only;
no install/services/Docker/build/PG/browser/Actions execution. No implementation
INTEGRATED/VERIFIED; gate OFF. S/600/P720/remaining+480/S+1200/cleanup90/individual
bounds/state25/browser25/foundation45/9+clean9 unchanged. No PR-head update/new PR/
merge/dispatch/rerun/cancel/live operation. Native/A08/renewal/collector/VM/working
DB/S3/sends/deploy/M4 unissued; IMPL-05/broad optimization DEFERRED. Earlier sections
below preserve their historical statuses/receipts.

## История — C6-M3.1-MATERIAL-CI-DIAG-R3 / 2026-10-16 UTC

**MATERIAL/M3 IN_PROGRESS; PR34 Draft/BLOCKED; all seven findings OPEN.**
[C0 assignment](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6209721060),
[C0-DIAG-01/P1 disposition](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6209702274),
[R2 return](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6209600353),
[§15.14](tasks/M3_CONTRACT.md#1514-c6-m31-material-ci-diag-r3--stdlib-h-host-boundary--2026-10-16-utc).

| Task / binding | Current source result / actual gate |
|---|---|
| C6-M3.1-MATERIAL-CI-DIAG-R3 | REVIEW on source return, then HOLD. Branch c6/m3-1-material-ci-diag-r3; exact correction base/sole parent a9f58a1364b98b5331b83fa17893363abb7d5dae, tree4c938731b25a4b0424f8e86d33bcf779f6f1fe8b. One focused descendant; final head/tree/numstat in canonical receipt |
| R2 disposition | CHANGES REQUIRED, correction base only. Historical60/196 PASS tied to a9; missing real stdlib-loader coverage found by C0. No PR advancement accepted |
| Main / PR34 | E933ddd284ff5b77fb1aa88a4270ab0032bc499c9/0011; PR34 OPEN/Draft, c6/m3-1-material-compat / d810dde939f727085af15f7614eeddd36f4909b8 unchanged |
| Host correction | Early stdlib dispatch before pytest; unchanged observer executes with runpy module alive. Result/summary or exact executor exception transferred; started marker prevents repeat H. Setup/load finite INVALID; image/intent direct; cleanup/gates/observer protocol/P unchanged |
| Observed regression | External test containing only the two new nodes on clean exact a9:6 FAIL/9 PASS in6.10s, actual pytest import attempt and INVALID-load path. Corrected affected selection91 PASS/510 deselected in14.80s, includes15 new real-loader python -S cases and60 existing invocation cases |
| Evidence limits | Only external H execution doubled, synthetic empty report/ACK; real runpy/full module, no namespace stub. No dependency/service/Docker/PG/browser/Actions execution. Source/unit proof, no actual state/product acceptance |
| Preservation | Exactly five allowed paths; full§15.13 prefix563611 bytes/SHA2562aee6573…;168 existing definitions byte-exact, related seam assertions intact;274 unchanged baseline blobs verified. Original11/C3/product/PG/applied migrations/0012/inventories/Inbox pair/five NULL Job fields/frozen H/T/C/G/E/launcher/HMAC/ACK/privacy/workflows/locks unchanged |
| OPEN findings | C2-MAT-01/P1, C2-MAT-02/P2, C2-MAT-03/P1, C1-MAT-01/P1, C1-MAT-02/P2, C5-MATERIAL-01/P2, C0-DIAG-01/P1. Source/unit evidence closes none |
| Actual evidence / next gate | Historical38850821014:4 SUCCESS/5 FAILURE, clean4 SUCCESS/5 SKIPPED; H cause UNKNOWN, Docker29 prep499.951432356s partial. C0 source intake before PR update; actual9+clean9/both state-P/retained-late-C/0012-PG-current-T→T2/PHOTO-browser, C1/C2/C5 and later C8 still required |

C6 HOLD after canonical return; C3/C1/C2/C5/C8 HOLD. No implementation
INTEGRATED/VERIFIED, gate OFF. Original S/retained600/P720/remaining+480/S+1200/
cleanup90/individual bounds/state25/browser25/foundation45/9 jobs+clean9 unchanged.
No PR-head update/new PR/merge/dispatch/rerun/cancel/live operation. Native/A08/
renewal/collector/VM/working DB/S3/sends/deploy/M4 unissued; IMPL-05/broad optimization
DEFERRED. Earlier sections below are historical, including their then-current six findings.

## История — C6-M3.1-MATERIAL-CI-DIAG-R2 / 2026-10-16 UTC

**MATERIAL/M3 IN_PROGRESS; PR34 Draft/BLOCKED; all six findings OPEN.**
[C0 task](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6208852583),
[accepted C3 checkpoint](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6208831490),
[diagnosis](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6208328996),
[§15.13](tasks/M3_CONTRACT.md#1513-c6-m31-material-ci-diag-r2--bounded-original-invocation-diagnostics--2026-10-16-utc).

| Task / binding | Current source result / actual gate |
|---|---|
| C6-M3.1-MATERIAL-CI-DIAG-R2 | REVIEW on return, then HOLD. Branch c6/m3-1-material-ci-diag-r2; accepted base f0c111ac0b74695cc12444ccdf077314d06d2a9b, tree ca3f638b206b232a7a6cd8f1920e31580991b58b. Two focused source commits; final immediate parent711934148b3921047501ff3e3c3b6e6ff34c74a4. Final head/tree/combined numstat in canonical receipt |
| C3 accepted source | R2 seven-space correction/two original-string regression nodes preserved; C0 source/client intake accepted, actual0012 acceptance pending |
| Main / PR34 | E933ddd…/0011; PR34 remains OPEN/Draft, c6/m3-1-material-compat / d810dde939f727085af15f7614eeddd36f4909b8. No head update/new PR/merge or CI execution here |
| H observation | State-only private startup launcher executes original immutable H stdin. Original command/build objects, actual target/exit/timeout, separate observer/executor identities; no retry/probe/source rewrite. H cause still UNKNOWN |
| P ordinary migration | Original e.command frame observation, closed source/tree/direction/revision; client vs server/explicit SQLSTATE distinction,30s and ACK86 unchanged |
| Private evidence |0700/0600; authenticated closed report≤64KiB/16 records; classify≤16KiB per captured stream; no raw outputs/SQL/argv/env/credentials. H requires independent64-byte final ACK; invalid diagnostics cannot replace original executor failure |
| Scoped evidence |60 new invocation cases PASS; combined196 PASS/390 deselected includes those60. Ruff/format/shell/embedded code/diff/source audit PASS. Synthetic doubles, no actual H/P/PG/Docker/browser gates |
| Preservation | Full§15.12 prefix551663 bytes/SHA2560be54876…;134 existing definitions exact, P/outer AST exact after removing diagnostics. Original11, applied0001–0011/ORIGINAL17/OLD_CHECK4/0012←0011,10 columns/6 old/4 new/42 total/132 signatures, Inbox winning pair/five NULL delivery fields, frozen T/C/G/E/workflows/locks unchanged |
| Historical CI |38850821014/attempt1 tested merge51fca8…/tree fb06ad7…, not this source:4 SUCCESS/5 FAILURE; clean4 SUCCESS/5 SKIPPED. H build before S/P opaque; Docker29 prep499.951432356s partial, full P and3 late C negatives not reached |
| OPEN findings | C2-MAT-01/P1, C1-MAT-01/P1, C1-MAT-02/P2, C5-MATERIAL-01/P2, C2-MAT-02/P2, C2-MAT-03/P1. Source/unit evidence closes none |
| Next gate | C0 combined intake → one update of same Draft PR34 → automatic CI9/9+clean9/9, both full state/P/retained/late-C cleanup, actual0012/raw42/catalog/security/recovery/replay/current-T→T2/paired PHOTO/browser → C1/C2/C5, later C8 |

C6 HOLD after canonical source return; C3/C1/C2/C5/C8 HOLD. No implementation
INTEGRATED/VERIFIED. Original S/retained600/P720/remaining+480/S+1200/cleanup90,
individual bounds/state25/browser25/foundation45 and9 jobs/clean9 remain fixed.
Gate OFF; native/A08/renewal/collector/live/VM/working DB/S3/sends/deploy/M4 unissued;
broad CI optimization/IMPL-05 DEFERRED. No installs/services/dispatch/rerun/cancel.

## История — C3-M3.1-MATERIAL-R2 source correction / 2026-10-16 UTC

**MATERIAL/M3 IN_PROGRESS; PR34 Draft/BLOCKED; all six findings OPEN.**
[C0 R2](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6208530769),
[binding disposition](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6208519238),
[evidence§15.12](tasks/M3_CONTRACT.md#1512-c3-m31-material-r2--online-sql-parameter-correction--2026-10-16-utc).

| Task / finding | Current source result / actual gate |
|---|---|
| C3-M3.1-MATERIAL-R2 | REVIEW on return, then HOLD. Branch c3/m3-1-material-r2; exact base/sole parent d810dde939f727085af15f7614eeddd36f4909b8, tree fb06ad7bf5cf4d821e880328888c9bbf25eea3b7, base parent e7f5547…; main/E933ddd…/0011 and existing PR34 head unchanged. Final head/tree/numstat in canonical receipt |
| C2-MAT-03/P1 OPEN | Six0012 literal spaces + one actual forged-basis setup space; equal JSON. Two actual-string online TextClause/psycopg regressions: base2 FAIL with required-null InvalidRequestError → candidate2 PASS. All131 expanded operations accept empty parameters; actual migration still required |
| C2-MAT-01/P1 OPEN | Earlier three CASE source corrections accepted; actual complete0012 lifecycle/catalog/reverse/refusal remains required |
| C1-MAT-01/P1 OPEN | Private immutable Inbox winning pair/five NULL Job delivery fields source PASS; actual terminal/replay/rollback/reclaim/ACK-loss and precise R3 negative+positive required |
| C1-MAT-02/P2 OPEN | Known T→fresh T2/current-version refusal source PASS; actual maintenance/late File/Resume and positive neighbor required |
| C5-MATERIAL-01/P2 OPEN | Four normal-Worker PHOTO/private-grant journeys source PASS; actual paired browser not reached; no additional product fix requested |
| C2-MAT-02/P2 OPEN | Original-S terminal720 source accepted. Docker29 preparation499.951432356s PARTIAL; neither full state lane passed. Retained600/individual/supervisor/cleanup bounds and3 late C negatives unchanged |
| Separate H-build blocker | Normal state failed before T/P; target/numeric exit/stderr and root cause UNKNOWN. Not attributed to MAT-03; C6 diagnostics require a separate exact-base issuance |
| Final historical CI | Run38850821014/attempt1, tested merge51fca8a26bb19fa511040592a8b04613ddf0eb96/tree fb06ad7…:4 SUCCESS/5 FAILURE; clean4 SUCCESS/5 SKIPPED. No retained migrate traceback/DDL/SQLSTATE; source counterexample is not an observed CI exception |
| R2 local evidence | New regression2 PASS; scoped67 PASS/98 deselected (includes those2); Ruff/format3, diff/allowlist/original11/applied0001–0011/ORIGINAL17/OLD_CHECK4/prefix/source inventory PASS. Cached locked environment; no installs/services/actual PG/Docker/browser/Actions execution |
| Preserved contracts | Entire§15.11 prefix546352 bytes/SHA25679f920fd…;10 columns/6 old tables,4 new/42 total,132 signatures; C6/frozen H/T/C/G/E bytes, V1 replay/hash/decoder, no-refetch, current Turn and initial-suppression proofs |
| Sequential next route | C0 source intake → C6 diagnostics-only task on accepted C3 descendant → combined intake → same PR34 automatic CI → C1/C2/C5 actual/source disposition → later C8. No intermediate head update/new PR/merge/dispatch/rerun |

All actual0012 fresh/populated/repeat/unused reverse/used55000-before-DDL/raw42/catalog/
security/recovery/replay, known-T/current-version and paired PHOTO/browser gates remain;
require both complete state lanes and9/9+clean9/9 on the actual tested SHA/tree.
Source success closes no finding. C3 HOLD after canonical return; C1/C2/C5/C6/C8 HOLD.
Implementation not INTEGRATED/VERIFIED. Gate OFF; native/A08/renewal/collector/live/VM/
working DB/S3/sends/deploy/M4 unissued; broad CI optimization/IMPL-05 DEFERRED.

## История — C6-M3.1-MATERIAL-COMPAT-R2 source checkpoint / 2026-10-16 UTC

**MATERIAL/M3 IN_PROGRESS; PR34 Draft/BLOCKED; all five findings OPEN pending final
source reviews and actual acceptance. C6 REVIEW on return, then HOLD.**
[C0 intake/explicit terminal720 decision](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6207691746),
[C6 five-path task](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6207709114),
[contract/evidence map§15.11](tasks/M3_CONTRACT.md#1511-c0--terminal-material-preparation720-exception--2026-10-16-utc).

| Task / binding | Current source result / remaining gate |
|---|---|
| C6 branch/base | `c6/m3-1-material-compat-r2` from accepted C3 R1 `e7f554772ad4dd697d38c88f4f6423b3d3895499`; tree `0242e71790e0fe441ebc55a6311c80f5681b218f`; parent ef7b52… |
| Main / existing PR34 | Frozen E933ddd…/0011; old PR34 head ef7b52… unchanged by C6. Final C6 head/tree/parent/numstat in one canonical PR34 receipt. No new PR/dispatch/rerun |
| C2-MAT-02 | Explicit exception implemented: retained S+600 and P-only S+720 from original S; all preceding elapsed costs charged. Closed version2 private single-use handoff binds P owner and completed E source/report/hash/cleanup; final preparation charge<720. Finding remains OPEN pending both actual state lanes |
| Bounds / preservation | P remaining+480 → nominal S+1200; shared cleanup90, individual commands, state25/browser25/foundation45,9 jobs/clean9 unchanged. Full T positives/120-timeout/export negatives, C/G/E frozen bodies/requests/ownership, source/image proofs and all3 late C cleanup negatives preserved |
| R1 source companions | Read-only10-column/6-existing-table/42-table/132-signature inventory, private Inbox token, full P_COLUMNS/no-backfill/raw42 used55000-before-DDL/unused exact reverse/ORIGINAL17/OLD_CHECK4 |
| Local evidence | Reused frozen/offline scoped egress+migration units:625 PASS. Targeted protocol/current coordinator/material entrypoint and executed shell gates cover refusal/no runtime, elapsed720 endpoints and primary/secondary/owned cleanup. Static/prefix/frozen checks and exact commands/results in canonical receipt |
| Actual gates | PG/Docker/image builds/paired PHOTO/browser/CI NOT RUN here.720 sufficiency/minimality not established; no additional increase or retry authorized |
| Next C0 route | Source intake → move combined descendant into same Draft PR34 → normal automatic CI9/9+clean9/9 on exact SHA/tree; both P prep<720 and retained negatives/cleanup within state25; actual product PG/PHOTO/browser; C1/C2/C5 re-review then C8 |

Only assigned five paths changed with the substantive protocol correction;
§15.11 appended after the complete immutable§15.10.4 prefix. Earlier evidence below
remains bound to its historical sources. No implementation INTEGRATED/VERIFIED
claim; C3/C1/C2/C5/C8 HOLD, C6 HOLD after canonical return. Gate OFF; no live/VM/
working DB/S3/sends/deploy/native/renewal/collector/M4. IMPL-05 remains DEFERRED.

## История — C3-M3.1-MATERIAL-R1 source correction / 2026-10-16 UTC

**MATERIAL/M3 IN_PROGRESS; PR34 Draft/BLOCKED; findings OPEN pending C0 and actual
acceptance. C3 HOLD after canonical return.**
[C0 R1](https://github.com/Elefesys/ai-service-manager/pull/34#issuecomment-6201238585),
[source and assertion map](tasks/M3_CONTRACT.md#15104-c3-m31-material-r1-correction--2026-10-16-utc).

| Binding / correction | Current result |
|---|---|
| R1 branch / exact parent | `c3/m3-1-material-r1` / `ef7b52d2d862e3d3e656ba56ccac8781e1d0a374`, tree `e4317cc6478b2c40669d96242c3adb89079ab46c` |
| C2-MAT-01 / C1-MAT-01 | Three CASE fixes; immutable Inbox material_result/material_claim_token pair, exact winning replay; all Job delivery fields NULL. Only0012;10 columns/6 old tables,4 new/42 total,132 function signatures |
| C1-MAT-02 / R3-T4 | Fresh input in old quiet window→T2; current-version sticky refusal after GROUP/MEDIA/late File/Resume; Telegram and CONTROLLED GUARDS/Escalation arms. Exact negative SQLSTATE/constraint/reason plus positive neighbor |
| C5-MATERIAL-01 | Four finite PHOTO/private-S3 browser journeys with ordinary Worker mutation; loaded image, caption positive, replacement/type/delete, grant404, real delayed old HTTP response. Source proof written; actual paired execution NOT RUN |
| Local evidence | Ruff/format9,79 targeted Python,68 browser-harness Python, typecheck,32 MessagingPanel tests PASS.121 PG cases collected only. No actual PG/Docker/browser/migration/race/catalog PASS |
| Next gate | C0 source intake→assigned C6 descendant→same PR34 automatic CI and C1/C2/C5 review; C2-MAT-02 budget stays OPEN with C6 |
| Boundaries | Gate OFF; no new PR/dispatch/rerun/PR34-branch push, native/renewal/live/VM/sends/deploy/M4 |

Final SHA/tree/parents/changed paths/numstat are in the single canonical PR34 R1
receipt. Frozen originals/0001–0011/normative§15.2–15.9 unchanged. Historical evidence
below remains attached to its old checkpoint, not to this R1 implementation.

## История — C3-M3.1-MATERIAL source checkpoint / 2026-10-15 UTC

**MATERIAL/M3 IN_PROGRESS; C3 HOLD после source return. A03 NOT VERIFIED.**
[C0 implementation](https://github.com/Elefesys/ai-service-manager/pull/33#issuecomment-6195028336),
[C0 continuation](https://github.com/Elefesys/ai-service-manager/pull/33#issuecomment-6195754984),
[handoff](tasks/M3_HANDOFF.md), [source/evidence§15.10](tasks/M3_CONTRACT.md#1510-material-implementation-source-checkpoint--2026-10-15-utc).

| Задача / факт | Статус и граница evidence |
|---|---|
| Design PR33 | [INTEGRATED по C0](https://github.com/Elefesys/ai-service-manager/pull/33#issuecomment-6194957626); C1-PROV-01…05/C2-PROV-01…04 CLOSED design по [C2 R3](https://github.com/Elefesys/ai-service-manager/pull/33#issuecomment-6193806982)/[C0 acceptance](https://github.com/Elefesys/ai-service-manager/pull/33#issuecomment-6193890730) |
| Implementation base | `933ddd284ff5b77fb1aa88a4270ab0032bc499c9`, tree `d0759acb9f83ec3f3e10d9c5d1325c937c343ee7`, schema0011 |
| C3 source | `c3/m3-1-material`, assigned0012←0011, allowlist57; closed V2 ingress/material/shared bodies and paired API/OpenAPI/TS/UI; executable PG/migration/race/security/browser cases written |
| Local evidence | Ruff149/mypy61/export/typecheck/build PASS; scoped284 unit and93 Vitest PASS.103 PG cases collected only; no actual PostgreSQL execution |
| C6 handoff | Source inventory4 tables/9 columns/23 new+17 replaced functions/17 frozen bodies/used blockers/source-schema pairs§15.10; actual catalog NOT RUN. Reserved6 unchanged, C6 HOLD until separate C0 issuance |
| PG/migrations/races/RLS/API/browser | **NOT RUN — deferred to штатный final candidate CI**; local unavailable services do not block source return under continuation; acceptance remains blocked on actual execution |
| Final candidate | C0 intake→sequential C6 compatibility→one Draft PR assigned by C0→9 automatic jobs+clean-source checks. No PR/dispatch/rerun from C3 source checkpoint |
| M3-A03/P-02/P-03/P-04 | Design accepted, implementation IN_PROGRESS; no runtime/DTO/grant/UI acceptance or activation. Final SHA/tree/parents/paths/numstat in canonical PR33 source receipt |
| C1/C2/C5/C6/C8 | HOLD pending C0 candidate/review assignments |
| Native/A08/P-01/renewal/P-05/collector/P-A03-09/live/VM | Existing OPEN/NOT VERIFIED and TEST interval boundaries preserved; no credentials/VM/sends/deploy issued |
| M3-ACCEPTANCE/M4/IMPL-05/CI optimization | M3 acceptance pending; later work not opened |

Applied0001–0011, original11/manifest, accepted prefix345960 and normative§15
unchanged; no workflows/Compose/dependencies changes. Source evidence is not actual
PG/catalog/browser/account PASS. Historical rows/receipts below remain snapshots,
not current assignments. No status-only commit is required.

## История — C3-M3.1-PROVENANCE-CONTRACT-R3 / 2026-10-15 UTC

**R3 — REVIEW при передаче diff, затем C3 HOLD. M3 — IN_PROGRESS.**
[Поручение C0](https://github.com/Elefesys/ai-service-manager/pull/33#issuecomment-6191877569),
[активный handoff](tasks/M3_HANDOFF.md),
[proposal§15](tasks/M3_CONTRACT.md#15-native-provenance-и-material-editdelete--proposal).

| Задача / факт | Текущий статус и граница evidence |
|---|---|
| Accepted main/base / schema | `bae25093bafb9534af68de5c586763667b896e70` /0011; applied0001–0011 immutable; следующий revision/order не назначены |
| R3 start / sole parent / tree | `165dd09b0138c66216a8a7d8240af95663165769` / tree `f619c5ebad814141d0db0f9cbafccc6cd2089200` |
| C3 R2 delivery/intake | [C3 receipt](https://github.com/Elefesys/ai-service-manager/pull/33#issuecomment-6190608696), [C0 intake](https://github.com/Elefesys/ai-service-manager/pull/33#issuecomment-6191327158), сохранены |
| C1 R2 | [PASS revised design](https://github.com/Elefesys/ai-service-manager/pull/33#issuecomment-6191616132); C1-PROV-01…05 CLOSED, без implementation acceptance |
| C2 R2 | [CHANGES_REQUESTED](https://github.com/Elefesys/ai-service-manager/pull/33#issuecomment-6191712300); C2-PROV-01…03 CLOSED revised design, единственный обязательный C2-PROV-04/P2 OPEN |
| C3 R3 | REVIEW: один commit поверх R2, тот же Draft PR33/branch→main, ровно3 docs. INITIAL_FOLD_SUPPRESSED member/evidence и общие grouping/seal/snapshot/readiness; R3-01…04→§15.4/7/9, traces R3-T1–T5. Finding не закрывается C3 до C0 acceptance |
| C1/C2/C5/C6/C8 | HOLD. После intake C0 выдаст только адресный C2 re-review C2-PROV-04/shared bodies/locks; полный C1 review не нужен при неизменном API/current DTO |
| R2 CI | [38724672096/attempt2](https://github.com/Elefesys/ai-service-manager/actions/runs/38724672096), aggregate9/9+clean9/9 SUCCESS по C0; не evidence нового R3 head и не future V2 PG PASS |
| TURNS/CONTROL/GUARDS/Escalation/Console | Прежняя INTEGRATED/VERIFIED LOCAL/TEST приёмка сохранена; accepted0011/runtime не переоткрыт |
| M3-A03 / P-02 / P-03 | Revised design остаётся REVIEW из-за C2-PROV-04; согласованные R2 ordering/codec/current DTO и выбранная no-refetch policy сохранены. Implementation/UI/grant/final acceptance NOT VERIFIED |
| M3-A08 / P-01 | OPEN/NOT VERIFIED: native/latest-state не закрыт. Console canonical reply — поддержанный resumable path; native-only HUMAN до принятого reconciliation; actual0011 не содержит новой Resume block |
| P-04/P-05 / TEST / VM | OPEN; implementation/renewal/probe не выданы. Старый TEST interval истёк, оба новых окна не подтверждены; VM UNKNOWN/live BLOCKED_TEST_INTERVAL |
| M3-ACCEPTANCE / M4 / CI optimization / IMPL-05 | M3 acceptance впереди; M4/optimization/IMPL-05 не открываются |

Scope/prefix345960 bytes/original11/manifest/history/link/diff checks и manual traces
достаточны. Новый canonical R3 receipt содержит final SHA/parent/tree/numstat и actual
automatic CI; old R2 green не переносится, status-only commit не нужен. Product suites/
Docker/Actions dispatch/rerun/VM/live/DB/S3/sends/deploy не запускаются. Future allowlist
остаётся proposal, PR Draft; merge пользователем после приёмки. Старые receipts и
historical tails ниже сохранены, их прежние active формулировки не новые поручения.


## История — C3-M3.1-PROVENANCE-CONTRACT-R2 / 2026-10-15 UTC

**R2 — REVIEW при передаче diff; затем C3 HOLD. M3 — IN_PROGRESS.**
[Выдача R2](https://github.com/Elefesys/ai-service-manager/pull/33#issuecomment-6189981613),
[решение C0](https://github.com/Elefesys/ai-service-manager/pull/33#issuecomment-6189999448),
[активный handoff](tasks/M3_HANDOFF.md),
[исправленный proposal§15](tasks/M3_CONTRACT.md#15-native-provenance-и-material-editdelete--proposal).

| Задача / факт | Статус и граница evidence |
|---|---|
| Accepted main/base | `bae25093bafb9534af68de5c586763667b896e70`, schema0011; applied0001–0011 immutable |
| R2 start / sole parent / tree | `f5e71ff47f000ee55a5509cae4ec22487ca8b6c2` / tree `9b91c33724e4f847c8febfbeb24bcf42188e4713` |
| C3-M3.1-PROVENANCE-CONTRACT, initial | [C3 receipt](https://github.com/Elefesys/ai-service-manager/pull/33#issuecomment-6188075575) сохранён; [C0 intake](https://github.com/Elefesys/ai-service-manager/pull/33#issuecomment-6188855331), initial CI38707131575/attempt1 9/9 SUCCESS+clean9/9 по C0 |
| C1 / C2 read-only reviews | Завершены [C1 CHANGES_REQUESTED](https://github.com/Elefesys/ai-service-manager/pull/33#issuecomment-6189743405) / [C2 CHANGES_REQUESTED](https://github.com/Elefesys/ai-service-manager/pull/33#issuecomment-6189782680); C0 подтвердил findings. C1/C2 HOLD, повторный review только по новому поручению |
| C3 R2 | Тот же Draft PR33/branch→main, один содержательный commit, ровно3 docs: existing§15 по месту + handoff/register. R2-01…08 и все C1/C2 findings→§15.9. REVIEW, затем HOLD; implementation NOT VERIFIED |
| C5/C6/C8 | HOLD; новой UI/infra/probe/test задачи нет |
| TURNS/CONTROL/GUARDS/Escalation/Console PR32 | Прежняя INTEGRATED/VERIFIED LOCAL/TEST приёмка сохранена; initial review не findings против accepted runtime |
| M3-A03 / P-02 | C0 сохранил per-target/deferred/sticky suppression policy; revised undated ordering/unions/constraints и implementation ждут адресной приёмки/evidence |
| M3-A03 / P-03 | C0 выбрал no-refetch ограниченного material slice: MEDIA_REPLACED_UNAVAILABLE, PARTIAL, новое фото не открывается/не анализируется. Current DTO/grant/UI/full M3 ещё NOT VERIFIED |
| M3-A08 / P-01 | OPEN/NOT VERIFIED: candidate-only не canonical human context. Console-only canonical reply — resumable path; native-only HUMAN до принятого reconciliation, без duplicate send. Actual0011 не блокирует Resume по полноте transcript |
| P-04 / P-05 | OPEN: отдельные revisions/order/source/allowlists; выбран future append subscription+CAS current NORMAL/PROVISIONED_LOCAL mode, immutable before/after/Audit/replay исходных дат. Команда/renewal/collector/live не выданы |
| TEST / VM | Старый interval истёк2026-10-09T00:00Z, оба новых окна не подтверждены; VM UNKNOWN, live BLOCKED_TEST_INTERVAL. Collector-only не требует A03, но требует exact actual schema/interval |
| M3-A10 / M3-ACCEPTANCE / M3-A12 | Прежняя UI/control приёмка сохранена; новый material current view вне неё. Финальная M3 acceptance после A03/A08 и применимого TEST/account evidence |
| CI optimization / IMPL-05 / M4 | DEFERRED/не открыты; budgets/jobs/clean guards прежние |

Chosen policy, revised-contract acceptance, implementation и account evidence не
смешиваются. Static checks/traces достаточны для docs; final SHA/tree/numstat и actual
automatic PR CI будут в одном **новом** canonical R2 receipt. Initial-head green не R2
PASS. Status-only commit после CI не нужен; старые C3/C1/C2 comments не изменяются.
Product suites/Docker/Actions dispatch/rerun/VM/live/DB/S3/sends/deploy не выполняются.
C0 назначает адресный повторный review; PR остаётся Draft, merge только после приёмки.
Ниже сохранена история; её старые active/status формулировки не разрешают новую работу.


## История — C3-M3.1-PROVENANCE-CONTRACT / 2026-10-15 UTC

**C3 — IN_PROGRESS. M3 — IN_PROGRESS.** Единственный автор design slice;
C1/C2/C5/C6/C8 HOLD до адресного поручения C0.
[Выдача C0](https://github.com/Elefesys/ai-service-manager/pull/32#issuecomment-6185468957),
[активный handoff](tasks/M3_HANDOFF.md), [proposal§15](tasks/M3_CONTRACT.md#15-native-provenance-и-material-editdelete--proposal).

| Принятый факт / задача | Статус и evidence |
|---|---|
| C5-M3.2-CONSOLE-ESCALATIONS, PR32 | **INTEGRATED / VERIFIED LOCAL/TEST** по [C0 receipt](https://github.com/Elefesys/ai-service-manager/pull/32#issuecomment-6184721998); [C8 UI-E01–07 PASS](https://github.com/Elefesys/ai-service-manager/pull/32#issuecomment-6180763886), findings нет |
| Actual main / exact C3 base | `bae25093bafb9534af68de5c586763667b896e70` |
| Tree / ordered parents | `ad857f156e6ff7ebb23a18c4b127256e774dd7bd`; `ab06bc135f45c88203e434eacefd107412a8eb15` + `ad161ce0e04f6271890458cbec56681199846df8` |
| Actual main CI | [38684447412/attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/38684447412),9/9 SUCCESS+clean9/9; checkout exact main по C0 |
| Accepted baseline |1153 unit/680 PG/79 Escalation PG/294 frontend/39 browser PASS; schema0011 |
| TURNS/CONTROL/GUARDS/Escalation backend/API и оба Console среза | Прежние **INTEGRATED / VERIFIED LOCAL/TEST** границы; не переоткрывать без конкретного противоречия |
| C3-M3.1-PROVENANCE-CONTRACT | **IN_PROGRESS**; `c3/m3-1-provenance` от exact base; только append§15+две coordination docs, новый Draft PR→main |
| M3-A03 | Новый proposal material edit/delete; runtime не выдан. P-02 increments/ordering/Turn и P-03 replaced-photo limitation требуют решения C0 |
| M3-A08 | Native provenance/account observability **NOT VERIFIED**. P-01 strict post-Resume causality не обеспечивается Bot API; explicit Console/manual alternative на решение C0 |
| M3-A10 | Owner control/in-flight и Escalation UI приняты в границах PR30/PR32; новый material view не входит в прошлую приёмку |
| M3-ACCEPTANCE / M3-A12 | Впереди после решения A03/A08 и применимого TEST/live evidence; весь M3 не VERIFIED |
| TEST/account probe | Только finite plan§15.8; прежний interval истёк2026-10-09T00:00Z; поддержанный renewal/collector и actual runtime требуют отдельной выдачи |
| CI optimization / IMPL-05 fix | **DEFERRED**; budgets/jobs/clean guards прежние |
| M4/LLM/production rollout | Не открыты этой выдачей |

P01–P06 и фактические OPEN P-01–05 описаны в§15. Existing V1 hashes/receipts/original11
immutable, ignored history не переигрывается. Native и material activation независимы.
Design static checks достаточны; final source/actual automatic PR CI фиксируются
в одном canonical C3 receipt без status-only commit после CI. Старый main GREEN не
новый-head evidence. Product tests/Docker/dispatch/rerun/VM/live/sends не выполняются.
Возврат REVIEW/BLOCKED, затем HOLD; C0 назначает C1/C2/C6 после конкретного решения.


## История — C5-M3.2-CONSOLE-ESCALATIONS / 2026-10-14 UTC

**C5 — IN_PROGRESS. M3 — IN_PROGRESS.** Единственный автор нового owner-wait UI;
C1/C2/C3/C6/C8 HOLD до следующего конкретного gate.
[Выдача C0](https://github.com/Elefesys/ai-service-manager/pull/31#issuecomment-6172495208)
и [C0 main acceptance](https://github.com/Elefesys/ai-service-manager/pull/31#issuecomment-6170928749).

| Принятый факт / задача | Статус и evidence |
|---|---|
| C3-M3.2-ESCALATION backend/API, PR31 | **INTEGRATED / VERIFIED LOCAL/TEST** по C0;0011/down0010 |
| Accepted main / C5 base | `ab06bc135f45c88203e434eacefd107412a8eb15` |
| Tree / ordered parents | `3c97459793bd200dfe9720b37ea0895b4189a8bb`; `c502d5fd258aef15bb5549e1529df8d038a4fb9b` + `09d92a141ae5b2f000b9de27e562c1d7a3fd791f` |
| Actual main CI | [38584344077/attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/38584344077),9/9 SUCCESS + clean9/9; checkout actual main |
| Accepted baseline |1133 unit/680 PG,79 Escalation (61+9+9),194 frontend/33 browser PASS; foundation115922197802/browser115922197945 |
| Findings | C8-M3-ESC-01/P2 CLOSED; C6-ESC-COMPAT-01 CLOSED по C0 |
| C5-M3.2-CONSOLE-ESCALATIONS | IN_PROGRESS, отдельный checkout/`c5/m3-2-console-escalations` от exact base; новый Draft PR→main |
| M3-A10 | CONTROL/in-flight принят ранее; owner-wait UI в этой задаче, UI-E01–07 |
| M3-A03/A08 native/edit-delete provenance и M3-ACCEPTANCE | Следующие отдельные задачи; весь M3 не VERIFIED |
| CI optimization / IMPL-05 fix | DEFERRED; budgets/jobs/clean guards неизменны |

Реализация: queue/detail, строгие четыре routes, internal answer/cancel,
memory-only same-key recovery, shared owner deny и canonical context notice.
[Активный handoff](tasks/M3_HANDOFF.md) и [UI rules/evidence map](tasks/M3_CONSOLE_ESCALATIONS.md).
Docs входят вместе с содержательным UI diff, без coordination-only/SHA-only commits.
Local Docker отсутствует: actual HTTP/PG/browser evidence нужен из final-source
штатного PR CI9/9+clean9/9. Итоговый head/parent/tree/tested merge/jobs/results
будут в одном canonical C5 PR receipt; pre-CI snapshot ниже не заменяет этот receipt.
Возврат REVIEW или конкретный BLOCKED, затем HOLD → C0 intake → scoped C8 → C0.
Draft/merge/production/live/VM не выданы. M4/LLM/Approval/Notifications вне scope.

## История — C6-M3-FOUNDATION-TIME-BUDGET / 2026-10-14 UTC

**C6 — IN_PROGRESS. PAGE-R1 acceptance — BLOCKED незавершённым CI.
C3 HOLD; C8 HOLD. C8-M3-ESC-01/P2 OPEN. Весь M3 — IN_PROGRESS.**
[Выдача C0](https://github.com/Elefesys/ai-service-manager/pull/31#issuecomment-6168070726)
разрешает только foundation40→45 и три coordination docs одним содержательным
commit. Scope/проверки — [M3_HANDOFF§0](tasks/M3_HANDOFF.md), текущий override
и неизменные границы — [M3_CONTRACT§14.17](tasks/M3_CONTRACT.md).

| Факт / gate | Значение |
|---|---|
| Exact C6 base | `0dd8a3490cfccf7fb613c169f3bd5116373827fd` |
| Sole parent / tree | `c413a6f80b30fbdd12717af3f12642a5b5f785f4` / `c21d936d22b85fe849296f06650f800ff459b6b1` |
| Accepted main / frozen G | `c502d5fd258aef15bb5549e1529df8d038a4fb9b`,0010 |
| Previous tested merge | `f5409011ccf81223b6bc1f1286766c866779da85`; ordered parents main+base, tree=base tree |
| Previous final-source CI |38549789284/attempt2:8 SUCCESS/1 CANCELLED; clean8 SUCCESS/1 SKIPPED; BLOCKED |
| Foundation attempt1 / attempt2 |115804663667:40m21s /115821443996:40m19s; основной step40m13s в обеих попытках при лимите40 |
| Actual PAGE-R1 tests |1133 non-integration/680 PG PASS;79 Escalation=61 domain+9 API+9 migration; HTTP/reverse-proxy smoke не завершён |
| Cancellation evidence |`The operation was canceled.`; отдельная административная причина не подтверждена, test failure в прочитанных C0 логах не обнаружен |
| Current budget |Только foundation job40→45; остальные workflow bytes и budgets сохранены |
| New final-source evidence |PENDING: один новый штатный PR CI9/9+clean9/9 без SKIPPED и actual smoke/source records; старые8 SUCCESS не переносятся |
| Next owner gate |C0 source/CI intake, затем только C8-M3-ESC-01 и затронутые ESC-C02/07; finding OPEN до решения C0 |
| C6-ESC-COMPAT-01 |CLOSED; повторный controller review/fault matrix не назначен |

После canonical C6 receipt — HOLD. При новом cancelled/failed вернуть точный
BLOCKED; без rerun/нового повышения45 и без status/SHA-only commits после CI.
C3/C8 authored receipts и вся история сохранены. C5 owner-wait/native/provenance/
M3 acceptance впереди; IMPL-05 fix и CI optimization DEFERRED. VM/live Telegram/
рабочие DB-S3/deploy/merge не выданы.

<details>
<summary>История PAGE-R1 и предыдущих статусов; текущий статус C6 приведён выше</summary>

## Текущий статус — C3-M3.2-ESCALATION-PAGE-R1 / 2026-10-14 UTC

**PAGE-R1 — IN_PROGRESS. C8-M3-ESC-01/P2 OPEN. Весь M3 — IN_PROGRESS.**
[Выдача C0](https://github.com/Elefesys/ai-service-manager/pull/31#issuecomment-6164474811)
снимает C3 HOLD только для required page observed_at по принятому§14.5.
Scope9 paths и критерии — [M3_HANDOFF§0](tasks/M3_HANDOFF.md); correction/evidence
append — [M3_CONTRACT§14.16](tasks/M3_CONTRACT.md). Один Draft PR31/прежняя ветка.

| Принятый факт / gate | Значение |
|---|---|
| Continuation base | `c413a6f80b30fbdd12717af3f12642a5b5f785f4` |
| Base tree / sole parent | `1a87601835bd9646e40f62e399f0b71304e28abc` / `9d65a69c47d26ceacdb5f3093d14720c5d40e779` |
| Main/frozen G | `c502d5fd258aef15bb5549e1529df8d038a4fb9b`,0010 |
| Reviewed base execution |38525189666/attempt1,9/9 SUCCESS+clean9/9;1122 non-integration/679 PG,78 Escalation,194 frontend/33 browser |
| Reviewed tested merge | `1b4dcd13a482a2efe0cc148499078711c468928d`; main+base, tree=base |
| C8 implementation review | CHANGES_REQUESTED: один page wire defect; остальные ESC-C01/03/04/05/06 и проверенная часть02/07 PASS |
| PAGE-R1 local regression | До fix24 PASS/7 FAIL; после31 PASS/9 integration deselected; Ruff/mypy/contracts/original11 PASS |
| Local actual HTTP/PG | NOT RUN: Docker отсутствует; new raw page case только collected |
| New source gates | CI9+clean9/actual PG79/E compatibility ещё PENDING; base GREEN не переносится |
| Finding disposition | OPEN до проверки C0/scoped C8; C3 после evidence возвращает REVIEW/HOLD |
| C6-ESC-COMPAT-01 | CLOSED, новый controller review не назначен |

Correction касается только list SQL envelope→service→page/schema; business lifecycle
не меняется. Все78 прежних PG cases сохранены, добавлен1 page regression. Бюджеты,
controller/pins/dependencies/workflows/Compose/frontend и0001–0010 неизменны.
Единственный [C3 receipt](https://github.com/Elefesys/ai-service-manager/pull/31#issuecomment-6152762197)
содержит final source/results и сохраняет reviewed checkpoint/history; docs после
CI отдельным status-only commit не обновляются. M3 acceptance/C5 owner-wait/native
provenance впереди, M4/LLM/Approval/Notifications вне scope, IMPL-05 fix и CI
optimization DEFERRED. VM/live/рабочие DB-S3/deploy/merge не выданы.

<details>
<summary>История implementation до PAGE-R1; не активный статус</summary>

## Текущий статус — Escalation implementation продолжена после C6 review

**C3-M3.2-ESCALATION-IMPLEMENTATION — IN_PROGRESS. Весь M3 — IN_PROGRESS.**
[Выдача C0](https://github.com/Elefesys/ai-service-manager/pull/31#issuecomment-6151237330) заменяет contract-only HOLD.
[Решение C0 о продолжении](https://github.com/Elefesys/ai-service-manager/pull/31#issuecomment-6161454304)
сняло scope HOLD: corrected C6 replacement и дополнительный route path разрешены.
Один Draft PR31, `c3/m3-2-escalation`, отдельный checkout, без reset/rebase/merge.
Полные разрешённые paths и критерии — [активный M3_HANDOFF§0](tasks/M3_HANDOFF.md).

| Принятый факт | Exact value / статус |
|---|---|
| Accepted main / frozen G / schema | `c502d5fd258aef15bb5549e1529df8d038a4fb9b` /0010 |
| Implementation start / tree | `65454012c0e5a2c9643bf1401d86773a5a4df29a` / `de09e1bf435d15929059f4e7691bd1fa17c0f2a4` |
| Start CI | [38430231534/attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/38430231534), SUCCESS9/9 + clean9/9 |
| Actual tested start merge | `2650c69c48c0e882317e6ca6a68cda18f26918ed`; parents main+start, tree=start |
| R2 contract | Принят C0;331348bytes/blob `3d2f88ddedf0ab9944db3181040abe16a7034e81` |
| Три design findings | CLOSED по verdict C0; legacy-overload claim NOT CONFIRMED |
| C3 refresh / C6 observer diagnostics | Оба приняты; исторические причины UNKNOWN; расследование прекращено |
| Migration queue | `0011_escalations.py`, revision0011/down0010 назначена C0; applied0001–0010 immutable |
| Start CI blockers | Нет; E runtime ещё не VERIFIED |

| Задача / решение | Статус | Следующий шаг |
|---|---|---|
| M0/M1/M2, M3.1-TURNS/CONTROL/GUARDS | Прежние INTEGRATED / VERIFIED LOCAL/TEST границы | Не переоткрывать без конкретного дефекта |
| C5-M3.2-CONSOLE-CONTROL | INTEGRATED / VERIFIED LOCAL/TEST, PR30 | M3-A10 только принятый control/in-flight scope |
| C3-M3.2-ESCALATION-CONTRACT | Принят C0 | Baseline§14 сохранить, evidence отдельно после14.11 |
| C3-M3.2-ESCALATION-IMPLEMENTATION | IN_PROGRESS | Подготовленный domain/API/0011/tests; runtime gates ещё не пройдены |
| E compatibility checkpoint | C6 review завершён; exact corrected replacement APPROVED C0 и применён |41783bytes/hash`2c63dc567c151c8c6be0be342f98f19eb947b6f355ad43a202bd76367140b0f8`; actual G→E и время ещё требуют CI |
| C6-ESC-COMPAT-01/P2 | Исправление принято C0, source integration предъявляется | G export сохраняет primary/secondary/private evidence; verdict фактического diff за C0 |
| Route inventory scope blocker | Закрыт решением C0; exact diff применён |1268bytes/hash`501b68c29f740cf57490b2129b5633db694ecde8e70e23c023773390bd060a3e`; максимум43 paths; четыре routes добавлены в closed equality,7 auth assertions прежние |
| C8 scoped implementation review | TODO | C0 выдаёт после готового candidate |
| C5 owner-wait/Escalation UI | TODO | После принятого backend/API SHA |
| Native-owner/edit-delete provenance; M3-ACCEPTANCE | TODO / NOT VERIFIED | Прежние отдельные gates/evidence |
| IMPL-05 | OPEN; fix DEFERRED | Не включать в эту задачу |
| C6-CI-FOUNDATION-SPLIT / CI optimization | BLOCKED / DEFERRED до завершения M3 | PR29 закрыт без merge; C6-CI-SPLIT-01 CLOSED только experimental4dc2c32, -02 OPEN |

Исторический checkpoint373aeaf: local1113 PASS/1 FAIL из-за старого total route
inventory; CI38448949685/attempt1 FAILURE5 SUCCESS/4 FAILURE, clean5/4 SKIPPED.
Исходный controller proposal hash78762113… отклонён: export мог заменить
primary failure. Этот checkpoint сохранён непосредственным parent продолжения;
неполный старый source повторно не запускается. Accepted contract prefix прежний.

Текущий candidate не является REVIEW готового runtime. Docker локально недоступен;
actual PG/S3/relay/browser/Docker29 и final CI9/9+clean9/9 требуются на final source.
Точные commands/results/head/tree/parent, archives, matrix и ограничения — один
обновляемый [C3 receipt](https://github.com/Elefesys/ai-service-manager/pull/31#issuecomment-6152762197),
без документационных SHA commits. Затем C0/scoped C8 и actual main gates.
C3 сам роли не назначает. OPEN082/083/085, M4/LLM/RAG, Approval/M6, Notification
Engine/M9 и client follow-ups прежние. VM/live/рабочие DB-S3/deploy/merge не выданы.

Матрица§14.9 дополнена21 PG case в двух разрешённых новых test modules: всего78
collected, не local actual PG. Полный local non-integration1122 PASS/0 FAIL.
Controller/dependency/pins/budgets и production source остаются прежними;
source-bound runtime результаты и оставшиеся gates ведутся в canonical receipt.
Первый actual CI нового controller:8 jobs SUCCESS/1 foundation FAILURE,
clean8 SUCCESS/1 SKIPPED;650 PG PASS/8 FAIL. Исправляются семь новых fixture
assumptions об ordinary TEST_CONSUME и старый exact function inventory;
полные assertions/grants сохранены. Новый source требует всех final gates заново.

Второй actual CI:675 PG PASS/4 FAIL,8 jobs SUCCESS/1 FAILURE и clean8/1 SKIPPED.
Прежние8 failures устранены; четыре новых — SELECT `id` вместо Guard `job_id`
и display-ожидание schema prefix в pg_get_constraintdef. Test-query corrections
сохраняют exact target OID/SQLSTATE/rollback и все78 cases;§14.15 фиксирует причины.
Production/controller/DDL/pins неизменны; final-source CI и scoped C8 ещё OPEN.


</details>

<details>
<summary>История выдачи ESCALATION-CONTRACT; заменена implementation выдачей C0</summary>

## Текущий статус — CONTROL UI закрыт; Escalation contract выдан / 2026-10-13 UTC

**M3.1-TURNS/CONTROL/GUARDS и C5-M3.2-CONSOLE-CONTROL —
INTEGRATED / VERIFIED в принятых LOCAL/TEST границах. Весь M3 — IN_PROGRESS.**

Accepted main после PR30: `c502d5fd258aef15bb5549e1529df8d038a4fb9b`,
tree `9ed2c0cd679d1577b93998c5a429c90e4b810588`, schema0010.
[C0 post-merge receipt](https://github.com/Elefesys/ai-service-manager/pull/30#issuecomment-6142120541)
и [main CI38374030362](https://github.com/Elefesys/ai-service-manager/actions/runs/38374030362),
attempt1: **9/9 SUCCESS + clean9/9;1089 unit/597 PG/192 frontend/33 browser**.
Actual merge tree совпадает с принятым candidate; checkout main подтверждён
во всех9 job logs. [C8 PASS](https://github.com/Elefesys/ai-service-manager/pull/30#issuecomment-6141996856)
и UI-C01–07 приняты. Новые прогоны C0 не запускались.

### Активная выдача

**C3-M3.2-ESCALATION-CONTRACT — IN_PROGRESS.**
Ветка `c3/m3-2-escalation`, отдельный checkout от C0 preparation,
sole parent=accepted main. Точный start/head/tree — в GitHub выдаче.
Подготовка меняет только этот реестр и [M3_HANDOFF](tasks/M3_HANDOFF.md).

Единственный разрешённый сейчас path C3 — `docs/tasks/M3_CONTRACT.md`:
добавить минимальный §14 в конец, сохранив полный прежний prefix238882bytes,
blob `1763a5379926e4ae3e47483faf91b006e5bc4f30`.
Два C0 docs C3 не редактирует; runtime/DDL/API/UI ещё не выданы.
Полная задача — **M3_HANDOFF§0**: separate owner wait lifecycle, origin/authority,
dedupe/resolve/cancel/expiry/reminders, minimal owner API/DB proposal,
relevance/CONTROL compatibility и будущий конкретный implementation scope.

Это начало следующего backend/API-среза исходного M3.2. Один Draft PR после
содержательного contract diff; после согласования реализация продолжится в нём.
Coordination-only PR/CI и status-only commits не создавать.
C0 intake → адресные C1/C2 reviews → C0 revision/allowlist → implementation C3
→ independent C8 → merge пользователем → actual main CI.
C6 нужен только при обоснованной дельте CI/migration controller.
Сейчас один исполнитель C3; C5/C1/C2/C6/C8 новой параллельной задачи не получили.

### Очередь и решения

| Задача / решение | Статус | Следующий шаг |
|---|---|---|
| M0/M1/M2 | Принятые VERIFIED границы сохранены | Не переоткрывать без конкретного дефекта |
| M3.1-TURNS/CONTROL/GUARDS | INTEGRATED / VERIFIED LOCAL/TEST | Принятые PR26/27/28 |
| C5-M3.2-CONSOLE-CONTROL | INTEGRATED / VERIFIED LOCAL/TEST | PR30/main, UI-C01–07; M3-A10 только control/in-flight |
| C3-M3.2-ESCALATION-CONTRACT | IN_PROGRESS | Один §14; proposal для C0/C1/C2 |
| M3.2-ESCALATION backend/API | IN_PROGRESS на стадии контракта; код ещё не разрешён | После принятого proposal точная выдача C3 в том же PR |
| M3.2-CONSOLE, owner-wait/Escalation | TODO | C5 после принятого backend/API SHA |
| Native-owner/edit-delete provenance | TODO / NOT VERIFIED | Отдельные account evidence и решение C0 |
| M3-ACCEPTANCE | TODO | Оставшиеся M3-A01–12, scoped C8/main/operator evidence |
| C6-CI-FOUNDATION-SPLIT | BLOCKED; решение DEFERRED до завершения M3 | PR29 закрыт без merge; ветка/evidence сохранены |
| C6-CI-SPLIT-01 | CLOSED только на experimental head4dc2c32 | В main не интегрирован |
| C6-CI-SPLIT-02 | OPEN; investigation/fix DEFERRED | Вернуться после всего M3 |
| IMPL-05 | OPEN; fix DEFERRED | Прежний nonblocking P3 только LOCAL/TEST |

**Migration queue:** schema0010 применена и immutable. Новая revision не назначена;
C3 предлагает минимальную дельту, C0/C2 принимают её до кода.
Applied0001–0010, canon, existing CONTROL/manual/auth contracts не менять.
Прежние9 CI jobs, foundation40/browser25 и остальные budgets/pins сохранены;
PR29/clock fixtures не переносить. OPEN-082/083/085 остаются в принятых границах.

В следующем handoff исправлено ошибочное фактическое описание прежнего C0:
`manual_delivery` flags actual0010 фильтруют SEND_MANUAL_TEXT по принятому
M3_CONTRACT§13.5, все OUTBOUND statuses видны в истории. Это исправление описания,
код/архитектура не пересматриваются; см.PR30 receipt.

Escalation resolve/cancel/expiry не снимают HUMAN; роли/Client/relevance и typed
domain state остаются авторитетными. Нет внешних notifications, client follow-ups,
Approval/M4/LLM или придуманного production SLA. VM/live/deploy/merge не выданы.
Фактические PR/head/CI/verdict обновляются в GitHub receipts; следующий substantive
handoff актуализирует этот реестр без самоссылочных SHA commits.

</details>

<details>
<summary>История выдачи CONSOLE-CONTROL; завершена PR30</summary>

## Текущий статус — GUARDS принят; CONSOLE-CONTROL выдан / 2026-10-13 UTC

**M3.1-TURNS/CONTROL/GUARDS — INTEGRATED / VERIFIED в принятых LOCAL/TEST
границах. Весь M3 — IN_PROGRESS.** Пользователь поручил продолжить реализацию;
C0 выдаёт C5 первый UI-срез M3.2 на существующем CONTROL API.

Accepted main: `4b63d9ad59fee3631b4314211aaae40884488c98`, tree
`0db9939107435dec730c8963af5e686fa0f818ce`, schema0010.
[GUARDS post-merge C0](https://github.com/Elefesys/ai-service-manager/pull/28#issuecomment-6137086496);
[main CI38338767227](https://github.com/Elefesys/ai-service-manager/actions/runs/38338767227)
**9/9 SUCCESS + clean9/9; 1082 unit/597 PG/114 frontend/27 browser**.
C1/C2/C6/C8 GUARDS reviews завершены и приняты; их findings не переоткрываются.

### Активное поручение

**C5-M3.2-CONSOLE-CONTROL — IN_PROGRESS, implementation разрешена.**
Ветка `c5/m3-2-console-control`, отдельный checkout. Точный старт — C0
preparation commit с sole parent=accepted main, меняющий только этот реестр и
[M3_HANDOFF](tasks/M3_HANDOFF.md). Полный SHA/tree — в GitHub выдаче C0.
C5 продолжает подготовленную ветку и открывает новый Draft PR после реального
UI diff; отдельного contract-only/coordination-only PR не требуется.

Полная выдача — **[M3_HANDOFF §0](tasks/M3_HANDOFF.md)**:
mode/Takeover/Resume, current-state read, pending intent/replay, in-flight/UNKNOWN
и сохранённый manual flow. Exact scope **14 paths** плюс два C0 preparation docs
в full PR; C5 не редактирует эти два coordination docs. Backend/API/schema,
applied migrations0001–0010, M3_CONTRACT и весь canon frozen.
Contract238882bytes/blob `1763a5379926e4ae3e47483faf91b006e5bc4f30` неизменен.

C0 уточняет порядок внутри M3.2: UI принятого CONTROL можно реализовать сейчас,
поскольку его API уже проверен; Escalation пока не имеет своего API.
**CONSOLE-CONTROL → ESCALATION backend/API → Console ожидания/Escalation →
оставшиеся native/provenance gates и M3-ACCEPTANCE.**
Это небольшие срезы прежних milestones, не новые этапы. Один implementation
writer/PR за раз; C3 и остальные роли сейчас не получают параллельной выдачи.
M3-A10 по этой задаче — только control/in-flight; owner-wait UI остаётся TODO.

### Очередь и решения

| Задача / решение | Статус | Следующий шаг |
|---|---|---|
| M0/M1/M2 и прежние LOCAL/TEST verdicts | Принятые VERIFIED границы сохранены | Не переоткрывать без конкретного дефекта |
| M3.1-CONTRACT | VERIFIED в принятом TURNS/CONTROL/GUARDS scope | Escalation design относится к следующей выдаче |
| M3.1-TURNS | INTEGRATED / VERIFIED LOCAL/TEST | PR26/T |
| M3.1-CONTROL | INTEGRATED / VERIFIED LOCAL/TEST | PR27/C |
| M3.1-GUARDS | INTEGRATED / VERIFIED LOCAL/TEST | PR28/main0010, ссылка выше |
| C5-M3.2-CONSOLE-CONTROL | IN_PROGRESS | C5 реализация от C0 start; UI-C01–07 |
| M3.2-ESCALATION | TODO | Следующий backend/API-срез C3 после control UI |
| M3.2-CONSOLE, owner-wait/Escalation часть | TODO | После принятого Escalation API |
| Native-owner/edit-delete provenance | TODO / NOT VERIFIED | Отдельное account evidence и решение C0 до соответствующего кода/приёмки |
| M3-ACCEPTANCE | TODO | Все применимые M3-A01–12, scoped C8 и main evidence |
| C6-CI-FOUNDATION-SPLIT | BLOCKED; решение DEFERRED до завершения M3 | PR29 закрыт без merge, ветка/evidence сохранены |
| C6-CI-SPLIT-01 | CLOSED только на experimental head4dc2c32 | В main не интегрирован |
| C6-CI-SPLIT-02 | OPEN; investigation/fix DEFERRED | Вернуться к оптимизации после всего M3 |
| IMPL-05 | OPEN; fix DEFERRED | Прежний nonblocking P3 только LOCAL/TEST по C0 |

[Решение по оптимизации](https://github.com/Elefesys/ai-service-manager/pull/29#issuecomment-6139376486):
обе попытки не дали полного successful CI,17:13 не является доказанным ускорением.
Из experimental branch в эту реализацию ничего не переносить. Прежние 9 jobs,
foundation40/browser25 и остальные budgets/pins сохранены; новых CI экспериментов нет.

Migration queue: **0010 уже применена и immutable. Новая revision сейчас
не резервируется и не разрешается.** Для будущей Escalation схему/API/DDL queue
назначит C0 отдельной выдачей после проверки потребности.
GUARDS-POLICY-01/02, GUARDS-DB-01/COMPAT-01 приняты; IMPL-01/02/03/04 CLOSED.
Исторический P2 verdict IMPL-05 не переписан; fix не выдан за выполненный.

### Приёмка текущего среза

C5 возвращает один exact-source candidate/receipt: REVIEW либо конкретный BLOCKED.
Нужны сохранённые старые frontend/browser scenarios, адресные UI-C01–07 и actual
full CI9/9 + clean9/9. C0 intake → независимый C8 по новому UI → решение C0 →
merge пользователем → main CI. Новый общий backend/DB/security audit не требуется.
Финальные SHA/run/status публикуются в receipt и C0 metadata; status-only commits
не создавать. Следующая содержательная выдача обновит этот реестр.

Native/live/production, M4/LLM, внешние owner notifications и клиентские follow-ups
не включаются. Цель — работающий MVP и корректные owner/tenant/Client/idempotency
границы без нового framework. VM/рабочие DB-S3/deploy/merge не выдаются C5.

</details>

<details>
<summary>История завершённых выдач до CONSOLE-CONTROL; активный статус выше</summary>

## Текущий статус — GUARDS contract принят; реализация выдана / 2026-10-12 UTC

**M3.1-CONTROL — INTEGRATED / VERIFIED LOCAL/TEST. M3.1-GUARDS и M3 —
IN_PROGRESS.** Пользователь слил PR27; accepted main/frozen C
`c6a55b6b17d1c1ab286ce97dfa4bd27197141fe5`, tree
`d7f0dbd35a637877b57d721cbb6a39c6ef59eae4`, schema0009.
[Main CI38209943421](https://github.com/Elefesys/ai-service-manager/actions/runs/38209943421)
9/9 SUCCESS + clean9/9; [C0 post-merge receipt](https://github.com/Elefesys/ai-service-manager/pull/27#issuecomment-6118563610).
TURNS/CONTROL evidence и прежние границы не переоткрываются.

### Принятый GUARDS design

[C0 R1 acceptance](https://github.com/Elefesys/ai-service-manager/pull/28#issuecomment-6121868191):
head `9645c99d49c0a27ea9f4fd95de676771df0a135d`, sole parent
`d4f9bdec7ec801e61165e142b16e98f6d2322e0b`, tree
`c29c13a6a67c0d8349ddb5f73f0d5a1ffe10febd`.
[C6 COMPAT design PASS](https://github.com/Elefesys/ai-service-manager/pull/28#issuecomment-6122758140)
принят C0: новых findings нет; один retained H/T/C chain + новый C/0009→G
phase при прежних budgets. Это design acceptance, не actual G runtime/timing PASS.

| Решение / finding | Текущий статус C0 |
|---|---|
| GUARDS-POLICY-01 | LOCKED: LOCAL/TEST + CONTROLLED, fresh Resume profile/live Resume OWNER; automated Telegram не выдан |
| GUARDS-POLICY-02 | LOCKED: deterministic TEST consumer, один accepted intent на Turn; stale pending без automatic replacement |
| GUARDS-DB-01 | LOCKED в design: одна receipt table, typed relations,6 SQL profiles и legacy Turn routing по R1 |
| GUARDS-COMPAT-01 | LOCKED в design: C6 direct frozen C selector/shared600/source plan; actual G assertions/timings pending |
| C1-M3-GUARDS-01 / P3 | CLOSED в contract scope решением C0 на R1; actual history-label regression предстоит |
| C2-M3-GUARDS-01 / P2 | CLOSED в contract scope решением C0 на R1; actual legacy-route negative предстоит |

[R1 CI38229073360 attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/38229073360)
9/9 SUCCESS + clean9/9, tested merge
`750e4432e1e9e3636b9e810530ff253e0726fe47` (ordered parents main+R1; tree=R1).
Это docs-only head/runtime0009; preparation и implementation требуют своего
source binding. Исторические OPEN/proposal/no-authorization строки contract§13
и прежних receipts заменены этой активной выдачей, техническая semantics принята.

### Активная выдача и migration queue

**C3-M3.1-GUARDS — IN_PROGRESS, implementation разрешена.**
Полная выдача: [M3_HANDOFF §0](tasks/M3_HANDOFF.md). C3 — единственный автор
реализации; C0 владеет реестром/handoff, migration queue и приёмкой.
Продолжить `c3/m3-1-guards` в том же [Draft PR28](https://github.com/Elefesys/ai-service-manager/pull/28).
Старт — C0 continuation commit с sole parent=R1 выше, меняющий только этот
реестр и handoff; полный SHA/tree указан в поручении C0. Новый PR не нужен.

C0 **резервирует и разрешает revision0010/down_revision0009**:
`migrations/versions/0010_conversation_guards.py`, writer C3, dependency accepted
CONTROL0009. Применённые0001–0009 immutable; иных новых revision/DDL writers нет.

Exact write scope — **31 path:26 existing+5 new**, полный список handoff§0.3.
Он включает одну migration, narrow guards module, normal worker/DB/results,
exact readiness/TEST provisioning, три GUARDS suites, необходимые existing
fixtures/inventories, два frontend history-label paths, семь C6 compat paths,
contract append и runbook. Это максимум, не требование менять каждый файл.
Другие paths/semantic changes требуют конкретного diff и решения C0 до записи.
AGENTS/register/handoff/applied migrations/HTTP-OpenAPI/deps/Compose/workflows
не входят в scope C3.

Полный принятый contract226090bytes сохраняется как byte-prefix
(blob `3a16de4c4336e70af53143e08b8858fc2452d7a9`, SHA256
`8b3df3bf404857fe182323a1238bbac4862c860d7c5c5c7e9f1f3ae2abda6cab`);
append§13.11 связывает implementation/test evidence с принятым design.
14 scenarios§13.8, actual normal producer/worker/PG/process evidence и
C6§0.5 source/schema/recovery/timing остаются implementation gates.
Не расширять прежние600/cleanup90/state25min/foundation35min или9 CI jobs.

| Задача | Статус | Evidence / следующий шаг |
|---|---|---|
| M0/M1; M2/ENV04 | Прежние VERIFIED / LOCAL-TEST границы сохранены | Старые receipts не переоткрываются |
| M3.1-CONTRACT | VERIFIED в принятом TURNS/CONTROL/GUARDS design scope | GUARDS R1+C0+C6; actual GUARDS ещё предстоит |
| M3.1-TURNS | INTEGRATED / VERIFIED LOCAL/TEST | PR26, accepted T |
| M3.1-CONTROL | INTEGRATED / VERIFIED LOCAL/TEST | PR27/main C/CI38209943421 |
| M3.1-GUARDS | IN_PROGRESS, implementation | C3,0010,31 paths; единый receipt PR28 |
| Native account/provenance | TODO / NOT VERIFIED evidence | Отдельная выдача C0 |
| M3.2-ESCALATION | TODO | После control/guards |
| M3.2-CONSOLE | TODO | C5 пока не выдан; neutral history label не закрывает Console |
| M3-ACCEPTANCE | TODO | Полный milestone ещё не закрыт |

Возврат: final head/parent/tree/changed paths, all9+clean9 и exact-source actual
evidence → C0 intake → адресные C1/C2/C6 implementation reviews → C8 по выдаче
C0 → решение C0 → merge пользователем → main CI. Содержательная выдача записана
здесь; дальнейший текущий source/CI — PR/comment metadata без status-only commits.

### Сохранённые ограничения

IMPL-01/02/03/04 CLOSED. **IMPL-05 OPEN; fix DEFERRED, неблокирующий P3 только
для текущего LOCAL/TEST по C0.** Исходный C6 P2/CHANGES_REQUESTED не переписан.
[Решение C0](https://github.com/Elefesys/ai-service-manager/pull/27#issuecomment-6118079467):
обычный STOP run неуспешен; automatic resume/reuse восстановленного failed journal
не поддержан, новый run получает новый workspace. Вернуться до расширения recovery
либо при доказанном normal-path impact. GUARDS этот fix/новый fault framework
не включает. Цель — рабочий MVP с базовыми auth/tenant/Client/data/idempotency
protections и принятой extensibility; новые security/chaos программы не выдаются.

Native-owner/edit-delete provenance, production AI/Telegram, LLM/M4,
Escalation/Console и весь M3 не объявлены VERIFIED. VM/live/working DB/S3/
credentials/ACK/binding/renewal/deploy/merge не входят в текущую выдачу.

<details>
<summary>История GUARDS-CONTRACT до выдачи implementation; активное решение выше</summary>

## Текущий статус — CONTROL закрыт; GUARDS-CONTRACT выдан / 2026-10-12 UTC

**M3.1-CONTROL — INTEGRATED / VERIFIED в принятом LOCAL/TEST scope. M3 — IN_PROGRESS.**
Пользователь слил [PR27](https://github.com/Elefesys/ai-service-manager/pull/27)
2026-10-12T05:53:30Z. Accepted main:
**`c6a55b6b17d1c1ab286ce97dfa4bd27197141fe5`**, tree
`d7f0dbd35a637877b57d721cbb6a39c6ef59eae4`.
Ordered parents: T `ea1ae98ce9e5e26d5d0d14f3e6d278ecb9efbbad` +
reviewed head `634ea9b3b1af91124abd1b60873cc6fa723b5361`;
tree равен reviewed head и tested merge `040eb6ccf6ebc8f6563a0e69bc098590014fe8cf`.

[Push/main CI38209943421 attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/38209943421)
завершён 2026-10-12T06:22:09Z: **9/9 SUCCESS + clean-source9/9**.
C0 прочитал foundation114681644478/browser114681644109 logs: actual main,
1056 non-integration/555 PostgreSQL integration/113 frontend/27 browser PASS,
Ruff/mypy/E01–E05/wheel reproducibility/HTTP smoke.
[Post-merge receipt C0](https://github.com/Elefesys/ai-service-manager/pull/27#issuecomment-6118563610)
сводит [C8 PASS](https://github.com/Elefesys/ai-service-manager/pull/27#issuecomment-6118524230),
сохранённые C1/C2 PASS и C6 findings. Новых local runtime tests C0 не запускал.

| Finding | Решение C0 |
|---|---|
| C6-M3-CONTROL-IMPL-01/02/03/04 | CLOSED: исходные defects исправлены и подтверждены в принятой границе |
| C6-M3-CONTROL-IMPL-05 | OPEN; исправление DEFERRED, неблокирующий P3 только для текущего LOCAL/TEST по решению C0 |

IMPL-05 — реальное ограничение fresh collection восстановленного private journal,
если перед этим не удалась публикация STOP. Это не выполненный fix; C6 P2 и
CHANGES_REQUESTED по прежнему расширенному gate сохранены в его review.
[Решение C0](https://github.com/Elefesys/ai-service-manager/pull/27#issuecomment-6118079467):
штатный STOP run остаётся неуспешным, automatic resume/reuse его journal не поддержан.
Вернуться к finding до такого расширения, применения harness как эксплуатационного
recovery либо при доказанном влиянии на обычный CI/product path. GUARDS не включает
его исправление и не расширяет отдельный протокол журналирования.

CONTROL принимает A07 и согласованные context/fence/A11 части. Native intervention
по-прежнему NOT VERIFIED; GUARDS/action-send admission/in-flight, Escalation,
Console CONTROL UI и M4 этим merge не выполнены. Deployment/VM/live не выполнялись.

### Активная выдача

**C3-M3.1-GUARDS-CONTRACT — IN_PROGRESS**, начальная фаза M3.1-GUARDS.
Полное поручение: [M3_HANDOFF §0](tasks/M3_HANDOFF.md). Ветка `c3/m3-1-guards`,
отдельный checkout; C3 — единственный автор дополнения. C0 preparation commit
имеет единственный parent = accepted main выше, меняет ровно этот реестр и handoff;
его полный SHA опубликован в поручении C0. C3 начинает от подготовленного head.
До содержательного contract candidate PR не открывается: C3 откроет один Draft PR
после завершения дополнения; тот же PR затем используется для согласованной реализации.

**Сейчас разрешён один write path: `docs/tasks/M3_CONTRACT.md`.**
Append §13 после неизменных170371 bytes; blob принятого полного prefix
`aa3729960a43cf09d729a3514671d44c0b9685a4`, SHA256
`12cfeb72a4c101c557a710522d0e553dbada06d2ade307649187086e85b6a3df`.
Runtime/DDL/tests/guards/budgets и applied0001–0009 сейчас не меняются.
Номер новой миграции не выдан; сначала обоснование минимальной дельты.

Цель: конкретный минимальный контракт admission автоматического результата/действия/
send, который сериализуется с Takeover, отвергает устаревший worker и сохраняет
правдивый результат уже начатой отправки. Опора на existing Jobs/Outbox/CONTROL;
M4 executor/provider и будущие business domains не проектируются здесь целиком.
Проверки соразмерны обычным product/recovery сценариям; новая chaos/security
программа и IMPL-05 follow-up не являются условием этой фазы.

| Задача | Статус | Evidence / следующий шаг |
|---|---|---|
| M0/M1; M2/ENV04 | Прежние VERIFIED / LOCAL-TEST границы сохранены | Старые receipts не переоткрываются |
| M3.1-CONTRACT | VERIFIED в TURNS/CONTROL document scope | Новое GUARDS дополнение ещё не принято |
| M3.1-TURNS | INTEGRATED / VERIFIED LOCAL/TEST | PR26; main T/CI38062653562 |
| M3.1-CONTROL | INTEGRATED / VERIFIED LOCAL/TEST | PR27; main c6a55b6/CI38209943421 |
| M3.1-GUARDS | IN_PROGRESS, только CONTRACT | C3; handoff§0, затем адресный C1/C2 review и решение C0 до кода |
| Native account/provenance | TODO / NOT VERIFIED evidence | Отдельный scope C0 до account probe/реализации |
| M3.2-ESCALATION | TODO | После control/guards |
| M3.2-CONSOLE | TODO | Принятые API предыдущих частей; C5 пока не выдан |
| M3-ACCEPTANCE | TODO | Полный milestone ещё не закрыт |

Реестр и handoff обновлены вместе с новой содержательной выдачей; текущий source/CI
указываются в PR/comment metadata без цепочки status-only commits.
Merge сохраняется за пользователем после приёмки C0. Canon/LOCKED решения, базовые
auth/tenancy/data protections и существующие CI gates не ослабляются.

</details>

<details>
<summary>История CONTROL до post-merge приёмки; текущий статус и выдача выше</summary>

## Текущий статус — CONTROL-контракт принят; реализация выдана / 2026-10-10 UTC

**M3.1-TURNS — INTEGRATED / VERIFIED в LOCAL/TEST scope. M3 — IN_PROGRESS.**
[PR26](https://github.com/Elefesys/ai-service-manager/pull/26) слит пользователем
2026-10-10T15:12:11Z. Actual accepted main:
**`ea1ae98ce9e5e26d5d0d14f3e6d278ecb9efbbad`**, tree
`11ad506a859db155973f965bcdd0cebc7bc0d5ed`.
Ordered parents: accepted H `754f1c883e5a94a7fc9e729af2605424f949ba33` +
reviewed head `cd277b195396e76d914364903f42e1e52f21e1ff`;
tree точно равен reviewed head/tested I
`9694adf33e6fa0d5342083ac7fd26f9e25c1e6f5`.

[Push/main CI38062653562 attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/38062653562)
— **9/9 SUCCESS и9/9 clean-source gates SUCCESS**; завершён15:34:05Z.
C0 прочитал foundation114243888408 и browser114243888385 logs:
actual main checkout,937 unit/462 integration/111 frontend/27 browser PASS,
full migration cycle/contracts/wheel cmp/HTTP smoke. Wheel SHA256
`ea9159a98d39b5d65baf1cedd1b50abef869c5392e58278f4f055975484c687d`.
Собственных новых PG/Docker/live запусков C0 на post-merge этапе нет.

Основания: [C0 acceptance](https://github.com/Elefesys/ai-service-manager/pull/26#issuecomment-6098927722),
[C8 PASS](https://github.com/Elefesys/ai-service-manager/pull/26#issuecomment-6098859899),
[C2 R1 PASS](https://github.com/Elefesys/ai-service-manager/pull/26#issuecomment-6098377195),
[C6 R1 PASS](https://github.com/Elefesys/ai-service-manager/pull/26#issuecomment-6098346591).
C1 PASS6097008758 — b301 в его scope; Python/API/material rules неизменны,
R1 SQL ordinary/capability delta проверена C2/C8 на final head.
Приняты A01/A02/context-часть A03/A11. Полные CONTROL/GUARDS/native/UI/M3 acceptance
этим evidence не покрыты. Независимый C8 не нашёл новых findings.

| Finding | Статус C0 / evidence |
|---|---|
| C2-M3-TURNS-01 / P2 | CLOSED: final maintenance NOWAIT/age horizon,3 actual PG cases, обычные wrappers/limits сохранены |
| C2-M3-TURNS-02 / P2 | CLOSED:4 open-outer-tx/savepoint cases, PREPARED upload, recovery101/cutoff/restart |
| C2-M3-TURNS-03 / P2 | CLOSED: strict canonical E05 gate и5 actual PG negatives, C2 PASS |
| C6-M3-TURNS-02 / P2 | CLOSED: тот же E05 fix, отдельный C6 direct LOCAL/default PASS |
| C6-M3-TURNS-01 / P2 | CLOSED: оба state shards committed0008/exit86/fresh read/exact I recovery и retention |
| C2-M3-CONTRACT-01–04 / P2 | CLOSED в document scope; соответствующие TURNS implementation gates теперь приняты отдельно |

Contract R2 и неизменный TURNS prefix:
blob `5e87375852331523491a47926b9c5bd49946c157`.
Applied0001–0008 immutable. **C0 выдал0009_conversation_control.py**,
revision0009/predecessor0008, только для следующей LOCAL/TEST implementation.

**CONTROL-CONTRACT R1 принят C0; M3.1-CONTROL — IN_PROGRESS, фаза IMPLEMENTATION.**
Текущая полная выдача: **[C3-M3.1-CONTROL, M3_HANDOFF§0](tasks/M3_HANDOFF.md)**,
в том же Draft [PR27](https://github.com/Elefesys/ai-service-manager/pull/27),
ветка `c3/m3-1-control`. C3 — единственный implementation автор; новой ветки/PR нет.

Принятый exact R1: `ffc0a66e2916f300e9f2f779084322a6a9b5447d`, parent
`cf043901186f7f5178332e64a056d336cce0dc0f`, tree
`8cfc7edd0778c0d1ec053c70a24596f32281c0ad`. Contract blob
`aa3729960a43cf09d729a3514671d44c0b9685a4`,170371bytes, SHA256
`12cfeb72a4c101c557a710522d0e553dbada06d2ade307649187086e85b6a3df`.
Старый77343-byte prefix/§§1–11 сохранён. Основания:
[C0 R1 intake](https://github.com/Elefesys/ai-service-manager/pull/27#issuecomment-6100794824),
[C1 R1 PASS](https://github.com/Elefesys/ai-service-manager/pull/27#issuecomment-6101167262),
[C2 R1 PASS](https://github.com/Elefesys/ai-service-manager/pull/27#issuecomment-6101177021).
Оба review на exactR1 без остаточных/new findings. Прежний
[C6 design PASS на cf043901](https://github.com/Elefesys/ai-service-manager/pull/27#issuecomment-6100099472)
сохранён; actual timing/runtime приёмка ещё впереди.

| Finding / решение | Статус C0 и обязательство реализации |
|---|---|
| C1-M3-CONTROL-01 / P2 | CLOSED, contract scope: single-clock/full post-lock snapshot и final callers; actual expiry+activation barriers для Resume/обоих public manual providers и frozen R4 regression обязательны |
| C1-M3-CONTROL-02 / P2 | CLOSED, contract scope: exact8 security profiles и tenancy inventory path; полный pg_proc union/privilege negatives обязательны |
| C2-M3-CONTROL-01 / P2 | CLOSED, contract scope: saved actor/context в seven-column receipt→Audit FK; два независимых valid-fixture named-FK negatives, positive/replay/rollback обязательны |
| CONTROL-POLICY-01 | ACCEPTED/CLOSED в design scope по C1 R1; существующий messaging.manual_send — availability Resume, не AI send capability; реализация clock/policy ещё не проверена |
| CONTROL-DB-01 | ACCEPTED/CLOSED в design scope по C2 R1; receipt/locks/origin/migration приняты как контракт, будущие0009 PG assertions не PASS |
| CONTROL-AUDIT-01 | ACCEPTED/CLOSED в прежнем C1 API/DTO/UI compatibility design scope; actual mixed Audit и FK evidence ещё требуются |
| CONTROL-COMPAT-01 | ACCEPTED/CLOSED в C6 design scope; frozenH→retainedT→newC, whole-T/remaining600 и failure retention приняты, actual wall time/0009 recovery не проверены |

[R1 CI38073531311 attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/38073531311)
—9/9 jobs и9/9 clean-source SUCCESS, завершён2026-10-10T18:22:38Z.
Tested merge `13f67b02f9ec67353f308f4f82f6002d06df734c`, ordered parents T+R1,
tree=R1; foundation/browser logs:937 unit/462 integration/111 frontend/27 browser PASS.
Это документ/retained0008 runtime; CONTROL/0009/22 scenarios/новые timings
**NOT EXECUTED на момент выдачи**, не VERIFIED. Runtime приёмка будет на новом SHA.

C0 preparation от R1 меняет только этот реестр и handoff; contract/runtime и все
другие blobs/modes сохраняются. Full continuation SHA/tree — в поручении/metadata
PR27. C3 начинает от него и проверяет parent=R1, затем реализует exact36-path scope
(28 existing+8new)§0.3: commands/API/Audit, atomic manual, ingress fence,0009 и gates.
Согласованы additive entrypoint/generated OpenAPI и narrow frontend Audit parsing/
labels; CONTROL UI не выдан. Неизменные0001–0008/канон/tenancy.v1/pins/CI budgets
и TURNS/M2 assertions сохраняются. Других параллельных авторов нет.

Текущий handoff/решение C0 сменяет исторические proposal/OPEN/contract-only
формулировки§12; технические правила R1 приняты, их status-only редактура не нужна.
После finished candidate — адресные implementation C1/C2/C6, независимый C8,
приёмка C0, только затем пользовательский merge и actual main CI.

Native account observability — **NOT VERIFIED**; automatic native takeover и
material edit/delete/provenance не выданы. Явный Console Takeover API и atomic manual
остаются основанием CONTROL. GUARDS/full action-send admission/in-flight,
Escalation, Console UI и M4 — следующие задачи; M3 в целом IN_PROGRESS.

| Задача | Статус | Evidence / следующий шаг |
|---|---|---|
| M0/M1 | VERIFIED в прежнем scope | Не переоткрываются |
| M2 / ENV04 | INTEGRATED / VERIFIED LOCAL/TEST | [Final receipt6066209663](https://github.com/Elefesys/ai-service-manager/pull/24#issuecomment-6066209663), main ca64f98b / CI37863489865; прежний owner evidence сохранён |
| M3.1-CONTRACT | VERIFIED, TURNS и CONTROL document scope | TURNS R2 и CONTROL R1 приняты C0; runtime приёмка отдельна |
| C6-M3-SCHEMA-SOURCE-PAIRING (TURNS) | VERIFIED в выданном scope | Frozen historical0007 и actual candidate0008 gates реализованы/проверены |
| M3.1-TURNS | INTEGRATED / VERIFIED LOCAL/TEST | Actual PR26 merge + push/main CI; A01/A02/contextA03/A11 |
| M3.1-CONTROL | IN_PROGRESS, IMPLEMENTATION выдана C3 | PR27, handoff§0, exact36 paths/0009; implementation ещё не принята |
| M3.1-GUARDS | TODO | После принятого CONTROL: actual action/send admission, stale worker/in-flight |
| Native account/provenance gate (часть M3/A08) | TODO / NOT VERIFIED evidence | Отдельная выдача C0 до account probe/native implementation |
| M3.2-ESCALATION | TODO | После control/guards; owner-wait lifecycle |
| M3.2-CONSOLE | TODO | После принятого owner/control API; C5 сейчас не выдан |
| M3-ACCEPTANCE | TODO | ПолныеA04–A10/A12 и остальные части milestone ещё впереди |

Необходимые actual DB/API/privateS3/Docker тесты разрешены только в disposable
LOCAL/TEST штатного harness. M2 live evidence сохраняется в принятом receipt;
это не новое подтверждение0008/0009 на VM. VM/SSH/live Telegram/рабочие DB-S3/
binding/ACK/activation/TEST продление/deploy/merge не выданы. Production rollout
остаётся Expand/Migrate/Contract, ADR217; git merge не обновляет VM.

История failed PR runs, включая docs-only38019736763 с неустановленной причиной,
сохранена в PR26; новые PASS её не переписывают. Текущий implementation head/CI
фиксируется в PR27 metadata, не цепочкой SHA-only commits. История ниже не является
очередью действующих операторских задач.

<details>
<summary>История выдачи TURNS до реализации; актуальные статусы находятся выше</summary>

## История — CONTRACT принят и TURNS выдан / 2026-10-10

**M2 — INTEGRATED / VERIFIED в принятом LOCAL/TEST scope.**
Это перенос уже опубликованного решения C0, не новая приёмка от автора плана.
[PR #24](https://github.com/Elefesys/ai-service-manager/pull/24) MERGED;
main `ca64f98b0c8d12d4de922ed0ed7d34e48822ac00`,
tree `5aa2b7764797919758a1d89a01c34fb94788540e`.
[Push/main CI 37863489865](https://github.com/Elefesys/ai-service-manager/actions/runs/37863489865)
SUCCESS: 9/9 jobs, все clean-source gates.
[Финальный receipt C0](https://github.com/Elefesys/ai-service-manager/pull/24#issuecomment-6066209663)
содержит фактическую приёмку owner migration/activation/webhook и live A09/A11:
text/photo в Console, ручной ответ, отдельное подтверждение Client о ровно одной копии.
Это owner-operated evidence; дополнительные live observations/DB counters не выдумываются.

C0 закрыл прежние client01/02/03, C8-MIG-01, C0-MIG-OWNER-01/02 и
C0-CI-AUDIT-01 в указанном receipt scope. Старые REVIEW/OPEN/BLOCKED ниже —
история. M0/M1 и принятые части M2 не переоткрываются.
[M2_HANDOFF](tasks/M2_HANDOFF.md) закрыт. Текущий следующий handoff:
[M3_HANDOFF](tasks/M3_HANDOFF.md).

**M3 — IN_PROGRESS. M3.1-CONTRACT — VERIFIED в scope согласования документа;
C3-M3.1-TURNS — IN_PROGRESS, implementation-поручение выдано.**
Статус CONTRACT не означает реализацию M3, merge PR или проверенный0008 DDL.

План принят в [PR25](https://github.com/Elefesys/ai-service-manager/pull/25).
Accepted main/implementation base:
`754f1c883e5a94a7fc9e729af2605424f949ba33`;
[push/main CI37965195898](https://github.com/Elefesys/ai-service-manager/actions/runs/37965195898)
—9/9 SUCCESS. Main и принятый M2 остаются прежними; [PR26](https://github.com/Elefesys/ai-service-manager/pull/26)
открыт как Draft, merge ещё не разрешён.

**C0 принимает CONTRACT-R2** [C3](https://github.com/Elefesys/ai-service-manager/pull/26#issuecomment-6094572773)
на exact `4f9d32e9d67308da8062dc12aeb4839e06c850cb`,
tree `25c4bf9f4039141f4ce8c03c1edfb18196deb790`,
contract blob `5e87375852331523491a47926b9c5bd49946c157`;
parent `b99e119757d52ee8bd00a51093f63bada5f95823`.
[C1 R2 PASS](https://github.com/Elefesys/ai-service-manager/pull/26#issuecomment-6094967481)
подтверждает affected versions/commands/API/callers.
[C2 R2 PASS](https://github.com/Elefesys/ai-service-manager/pull/26#issuecomment-6095018013)
подтверждает CONTRACT/DB; остаточных/new findings в дельте нет.
C0 принимает оба заключения в их scope; приёмка реализации ещё впереди.

| Finding | Важность / статус C0 | Основание закрытия и сохраняемый implementation gate |
|---|---|---|
| C2-M3-CONTRACT-01 | P2 / CLOSED, contract-review | R2 §§2/5.3/8/11 + C2 PASS: origin barrier обоих producers, post-lock snapshot и FK-safe Inbox writers; реальные concurrency assertions обязательны |
| C2-M3-CONTRACT-02 | P2 / CLOSED, contract-review | R2 §§5/6/11 + C2/C1 PASS: single-candidate transactions, NOWAIT rollback/scan continuation, полный terminal/lock protocol; B-progress/material-once ещё проверяются в коде |
| C2-M3-CONTRACT-03 | P2 / CLOSED, contract-review | R2 §§4/5.4/11 + C2/C1 PASS: immutable job/winning-claim binding и private terminal replay; ACK-loss/privilege/race assertions остаются gate |
| C2-M3-CONTRACT-04 | P2 / CLOSED, contract-review | Принятый C0/C6 design включён в R2 §§7/10/11, C2/C1 PASS: historical0007/candidate0008/LOCAL upgrade разделены; actual source/image/schema execution ещё требуется |

[CI38030244030 attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/38030244030)
на R2 —9/9 SUCCESS и9/9 clean-source gates.
C0 прочитал foundation checkout `5403d868ffbcefa9489d83bcc8d674da394b2984`:
parents accepted main + R2, tree точно совпадает с candidate.
Ранее проверены точные path/parent/tree/blob, unchanged §§6/9, только barrier delta §8
и exact31 unique names. Эти static/CI evidence принимают документ и прежний runtime,
не доказывают будущие M3 SQL/worker/upgrade механизмы.
Первичный docs-only failure38019736763/attempt1 сохранён в PR; root cause неизвестна,
finding04 не объявляется её причиной. Дополнительного rerun при этой приёмке нет.

Текущая полная выдача — **[M3_HANDOFF §0: C3-M3.1-TURNS](tasks/M3_HANDOFF.md)**.
C3 продолжает PR26 после fast-forward к полному C0 continuation SHA из PR metadata;
C0 commit поверх R2 меняет только этот реестр и handoff. Reviewed contract bytes
сохранены: его вступление — snapshot до данного verdict; прежний запрет кода
заменён явной ограниченной выдачей §0, без изменения принятой семантики.

Разрешены26 exact paths, один законченный TURNS candidate с новой
`0008_conversation_turns.py` (revision0008/predecessor0007), три таблицы,
durable PROCESS_TURN/TEST receipt и необходимая source/schema совместимость.
C2 резерв подтвердил; C0 теперь разрешает C3 написать и проверять этот DDL
в disposable LOCAL/TEST. Applied0001–0007 immutable; runtime/DDL acceptance
после фактического evidence и профильных reviews.
D2/G10/M15/N32/cap25с, HUMAN/gen1, пять M2 API, manual/UNKNOWN/receipt invariants
сохраняются. CONTROL/GUARDS/ESCALATION/CONSOLE/M4 не выданы.

[C6 read-only предложение](https://github.com/Elefesys/ai-service-manager/pull/26#issuecomment-6093950520)
и [решение C0](https://github.com/Elefesys/ai-service-manager/pull/26#issuecomment-6094458702)
приняты как часть CONTRACT: frozen P/O/H0007, actual I0008 и отдельный LOCAL
schema phase с drain API/worker/scheduler/pools. Future I ещё не существует;
H PASS не заменяет I coverage. Existing workflows/Compose/pins/budgets не меняются.

| Задача | Статус | Evidence / следующий шаг |
|---|---|---|
| M0/M1 | VERIFIED в прежнем scope | Сохранённая приёмка; без повторного старта |
| M2 / ENV04 / live A09–A11 | INTEGRATED / VERIFIED LOCAL/TEST | PR24 + отдельный main CI + финальный C0 receipt выше |
| M3.1-CONTRACT | VERIFIED, contract-only | Exact R2, scoped C1/C2 PASS, C0 acceptance; implementation evidence не заявляется |
| C6-M3-SCHEMA-SOURCE-PAIRING (часть CONTRACT) | VERIFIED, read-only design scope | Вариант принят C0 и включён в R2; реализация assigned C3 в TURNS |
| M3.1-TURNS | IN_PROGRESS, выдано C3 | Handoff §0:26 paths,0008, реальные PG/worker/S3/schema assertions; готового implementation candidate пока нет |
| M3.1-CONTROL | TODO | После интегрированного TURNS: takeover/resume, generation, owner/API/native semantics |
| M3.1-GUARDS | TODO | После CONTROL: admission/stale worker/in-flight через рабочие DB/worker paths |
| M3.2-ESCALATION | TODO | Отдельный owner wait lifecycle на существующих durable jobs |
| M3.2-CONSOLE | TODO | После принятого API: mode/actions/wait/in-flight UI и browser journeys |
| M3-ACCEPTANCE | TODO | Scoped C8, применимый owner smoke, final actual main CI; затем отдельная выдача M4 |

TEST/COMPED на существующем стенде завершился 2026-10-09T00:00Z.
VM/SSH/Telegram, реальные DB/S3, binding/ACK/deploy/activation/sends/продление
этим поручением не разрешаются. LOCAL/TEST разработка и synthetic проверки
не требуют действий владельца. Production expand/migrate/contract остаётся каноном.
Git merge не обновляет VM; закрытые owner receipts/fingerprints не переисполняются.

После готового TURNS C0 выдаёт scoped C2/C1, при необходимости C6, и независимый
C8 по actual implementation, затем решает приёмку/merge. CONTROL — от принятого
интегрированного SHA после actual main CI. Полный M3 остаётся IN_PROGRESS.

Текущий continuation/head/CI фиксируются в PR metadata; отдельного commit только
ради собственного SHA/статуса нет. История ниже сохранена целиком для provenance,
но не является очередью текущих операторских действий.

</details>

## История M0–M2 — прежние snapshots и поручения

<details>
<summary>Архив прежнего реестра до закрытия M2; текущий статус находится выше</summary>

## Текущий статус — historical operator принят; Audit pagination / REVIEW — 2026-10-08 UTC

C0 принимает [C8 scoped PASS](https://github.com/Elefesys/ai-service-manager/pull/24#issuecomment-6066209663)
на exact head **8be37ca97a7ac5d8dfe095e191c7799caaa2043d** / tree
**c6655b3310cb4f2f4fe302997452162a7cf683d4**. **C0-MIG-OWNER-02/P2 CLOSED**
в проверенном code/CI scope. [C6 receipt6065993676](https://github.com/Elefesys/ai-service-manager/pull/24#issuecomment-6065993676):
CI37817339030 attempt1 —9/9 jobs и9 unchanged-source gates SUCCESS;
900 unit,393 integration,111 frontend,27 browser. C8 самостоятельно выполнил
286 scoped tests и19 provenance probes, сверил8 ZIP/source228 blobs+modes,
6 migration и2 relay reports. Local Docker/DB observations C8 — fixtures;
actual Docker/PG evidence — прочитанный CI. Owner execution этим не подтверждён.

C5 patch от31eb (reported local commit d204f38794844a83d4d24a9178edd39c89890beb)
меняет только `frontend/e2e/billing.spec.ts`: server cursor ведёт пагинацию;
следующий шаг ждёт rows/render/loading/конец истории. Управляемая задержка
обрабатывает настоящий HTTP response; sleeps/retries/skip/budgets не добавлены.
C0 сверил patch SHA256 `70f9a48cac54646abe51e014f234d58b3279786cae0b5d1611a8488bdb2a506f`,
reconstructed C5 tree `ba718b0ceb540e355985f3ba07f9901bd6b0430e` и final test blob
`b275fd38aa055fc5e175b3441c3e62d080498f95`; exact patch применён к8be без конфликтов.
Собственный `npm run typecheck` C0 — PASS. C5 сообщил HTTP-fixture probes2/2+4/4
и30 component tests; архив этих probes C0 не получен и их execution не присваивается.
Actual browser/API/PostgreSQL проверка нового теста требуется на общем candidate.

| Задача / finding | Статус | Следующее действие |
|---|---|---|
| C6-M2-HISTORICAL-OPERATOR-COMPAT / scoped C8 | VERIFIED в проверенном scope | Принято C0 на8be; повторный полный review не нужен |
| C0-MIG-OWNER-02/P2 | CLOSED | Explicit historical operator provenance подтверждена |
| C0-MIG-OWNER-01; C8-MIG-01; client01/02/03 | CLOSED | Новых признаков регрессии нет |
| C5-M2-AUDIT-PAGINATION / C0-CI-AUDIT-01/P3 | REVIEW / OPEN до actual CI | Один итоговый candidate и штатный browser gate |
| Owner migration execution | BLOCKED до отдельной выдачи C0 | После final CI — actual owner attestation с сохранённым pin |
| M2 / ENV04 | IN_PROGRESS / REVIEW | PR24 Draft/open; main не меняется |

Owner operational source/recovery остаётся exact0b7. Accepted root
`asm-telegram-tls-budget-fixed-owner2-0b7e24ee.json`, SHA256
`5b11de6166045065c02d070d8822eb0487f86860ab223b21222ab84164ae1e46`, DAG15.
Offline capture2026-10-08T16:18:33.831044+00:00 подтвердил historical80e operator:
128/128 copied Git bytes, no drift. Actual owner31-table migration fingerprint
ещё не пройден; image layers/dependencies отдельно не аттестованы.
VM/SSH/live Telegram/queue/ACK/activation/setWebhook/sends/binding/billing/merge
не выполнялись. ACK NOT_ATTEMPTED; TEST interval до2026-10-09T00:00Z не продлён.

Текущий этап и границы: [M2_HANDOFF](tasks/M2_HANDOFF.md).

<details>
<summary>История — завершённое OWNER-RECEIPT-COMPAT и статус до C0 closure</summary>

## Текущий статус — C8-MIG-01 CLOSED; совместимость owner receipt DAG / 2026-10-07 UTC

**C0 принимает независимый C8 PASS и закрывает C8-MIG-01/P2 на R2.**
Exact implementation **f1c7aca724778e41671f2754bb85885507c4f14d**, tree
**4f28480ef1458141422a14514473c05f49193fe6**, sole parent/base
**34835c260f737abbbe02a689f842b28fad50f323**. Helper blob
**00c347cde45e3c1a683330c6ee196815ef0a1e36**, client blob
**525381357de76ea1c570fd864f8df5e9781a87e2**. C6-R2 и targeted C8 завершены;
их проверенный scope VERIFIED. Прежние client findings01/02/03 CLOSED.

Независимый C8 сообщает отдельный чистый checkout,154 migration tests PASS,
три исходных repro без изменения assertions PASS и50 дополнительных probes PASS.
Файловые guards настоящие, Docker/DB/runtime observations — fixture. Это execution
C8, не повторный execution C0. Названный C8 evidence ZIP в этой передаче не
предоставлен как доступный файл; C0 принимает переданный verdict с указанными
границами и своим прежним5-probe/source/CI evidence. CI37629816347 — все9 jobs и
clean-source SUCCESS; C0 ранее независимо сверил8 ZIP digests/228 blobs+modes,
6 schema2 migration reports и2 relay reports. Эти results относятся exact R2.

**Новый отдельный finding C0-MIG-OWNER-01/P2 — OPEN.** При подготовке owner
attestation C0 сопоставил reader с ранее выданным owner script. В сохранённой
цепочке предусмотрен `asm-telegram-ack-old-lifecycle-owner2-0b7e24ee.intent.json`.
Обе проверки basename в `migration_receipts` (R2 lines1956 и1977) допускают
только `[a-z0-9-]+\.json` и отклоняют этот законный исторический узел с
`EGRESS_MIGRATION_RECEIPT_PATH`. Обычный `.json` control принимается; вариант
с exact issued `.intent.json` отклоняется при тех же остальных условиях и
правильных hashes. C0 воспроизвёл это на exact helper с настоящими private files,
Python3.12.14, без Docker/DB/SSH/network и без изменения fixture files reader-ом.
Это STOP до runtime effects, не потеря данных и не повтор Telegram send.
Actual содержимое owner VM и images по-прежнему не наблюдалось.

Finding не переоткрывает исправленный cross-direction audit. Требуется узкая
совместимость имён сохранённого DAG, без переименования/перезаписи старых receipts,
исключения intent из inventory или переснятия hashes. Exact полный basename,
same-parent, no-symlink, private mode/owner, byte hashes и independent root pin
сохраняются. Поручение C6 и воспроизводимый probe — M2_HANDOFF/runbook§0.6.30.

**Отдельный CI incident:** docs-only head
**dcf32ca02c4222e3267ed4e794c817345ae71357** / tree
**499342f9a26a74640b079d2fa277767d89f65834**, parent exact R2, изменил только4 docs;
остальные224/228 blobs+modes прежние. CI37640492805 attempt1:8 jobs SUCCESS,
browser26 PASS/1 FAIL на `frontend/e2e/billing.spec.ts:57` (пагинация Audit,
ожидание enabled для исчезнувшей кнопки последней страницы). C0 запросил ровно
один rerun browser job112857823029. Job112868124234:27 PASS/clean-source SUCCESS;
attempt2 completed SUCCESS, все9 jobs/clean-source SUCCESS. Исторический failure
не удалён. Лог и статический код согласуются с гонкой между response headers,
завершением render и проверкой count/enabled; детерминированный UI repro ещё
не выполнялся. **C0-CI-AUDIT-01/P3 OPEN, C5 TODO (не выдано)** — разобрать
синхронизацию теста до merge. Ни тест, ни timeout/assertions не изменены.

| Задача / finding | Статус | Следующее действие |
|---|---|---|
| C6-M2-CONNECT5-MIGRATION-R2 / targeted C8-R2 | VERIFIED в проверенном scope | Завершено, полный review не повторять |
| C8-MIG-01/P2 | CLOSED | Cross-direction audit подтверждён C0+C8 |
| C0-MIG-OWNER-01/P2 | OPEN | Совместимость существующего `.intent.json` receipt |
| C6-M2-OWNER-RECEIPT-COMPAT | TODO, выдано | Единственное активное implementation поручение |
| C0-CI-AUDIT-01/P3 | OPEN, C5 TODO | Отдельный browser test incident, не scope C6 |
| Owner migration execution | BLOCKED | Receipt compatibility, затем actual image/DAG attestation |
| M2 / ENV04 | IN_PROGRESS / REVIEW | Actual owner migration и A09/A11 впереди |

Последнее owner evidence остаётся exact0b7e24ee/recovery-v2/connect2/TG disabled-empty,
binding committed, ACK NOT_ATTEMPTED. Independent last-receipt SHA pin и соответствие
cached images predecessor ещё не получены. CI images строились заново и не являются
owner attestation. Fixed TEST interval2026-10-02T00Z→2026-10-09T00Z не меняется;
source-key revocation не подтверждена. PR24 Draft/open, main прежний.
Новый C0 coordination меняет только4 документа; его CI учитывается отдельно от
двух указанных green runs. VM/SSH/live Telegram/queue/ACK/activation/setWebhook/
sends/billing mutation/main merge в этой передаче не выполнялись и не выданы.

Единственное активное implementation поручение — [C6-M2-OWNER-RECEIPT-COMPAT](tasks/M2_HANDOFF.md).
Reproducer, источники и неизменённый предыдущий receipt prefix — runbook§0.6.30.

</details>

<details>
<summary>История — C0 R2 PASS и завершённое поручение targeted C8</summary>

## Текущий статус — C6-R2 завершён; C0 review PASS, targeted C8 / 2026-10-07 UTC

**C0 scoped R2 review — PASS; новых blockers не выявлено.** C6 передал готовый
результат; ожидание статуса REVIEW является передачей на приёмку, не незавершённой
реализацией. **C8-MIG-01/P2 остаётся OPEN до targeted C8/C0 verdict.** Migration
остаётся REVIEW; прежние client findings01/02/03 CLOSED. Owner execution не выдана.

R2 implementation head **f1c7aca724778e41671f2754bb85885507c4f14d**, tree
**4f28480ef1458141422a14514473c05f49193fe6**, sole parent coordination/base
**34835c260f737abbbe02a689f842b28fad50f323**. Это единственный fix commit.
Helper blob **00c347cde45e3c1a683330c6ee196815ef0a1e36**; client blob
**525381357de76ea1c570fd864f8df5e9781a87e2** прежний. Изменены четыре разрешённых
файла: helper, migration tests, contract§10.12.1, runbook§0.6.28. Workflow/runners/
Compose/locks/domain/DB schema/180s и600s bounds не изменены; ancestry сохранена.

Исправление проверяет оба направления audit, done→result и исторические
completion source/state/database/intent bindings. Immutable rollback-intent schema2
закрепляет exact forward inventory/byte hashes и проверенный historical runtime.
Resume/retry не переснимают pin; missing/changed/additional evidence и старый
unbound rollback intent дают STOP. Historical forward IDs не приравниваются
к новым rollback IDs; допустимые partial/result-done/state-completion gaps сохранены.

**Собственная проверка C0:** source/contract/test delta; прежние три repro на R2
теперь дают ожидаемый отказ без новых effects: COMPLETED_DRIFT,
SERVICE_RESULT_REQUIRED, INVALID_JSON. Ещё два controls PASS: valid partial
rollback (один нужный recreate) и CANONICAL_DATA_DRIFT до effects. Итого5 targeted
PASS, Python3.12.14, exact helper blob; реальные файловые guards/private I/O,
Docker/DB/prepared observations заменены repository fixture. C0 не запускал
новые локальные Docker/PG/browser/full suites; исходный extracted source сверён
по blobs/modes, это не заявление о новом полном Git checkout.

[Final CI37629816347](https://github.com/Elefesys/ai-service-manager/actions/runs/37629816347)
— все9 jobs и clean-source gates SUCCESS; logs768 unit/393 integration/111 frontend/
27 browser PASS. Tested merge **ebf1ec21f59eb8f887c779c3e55bf878eb15add5**, тот же
tree; ordered parents main **22993f558c5e7e933c65e9c999933bd2e3ab41c4** +R2 head.
C0 скачал все8 ZIP, сверил GitHub digests и228 Git blobs/modes каждого source
archive, tested commit/PAX и пустой worktree status. Общий source.tar.gz SHA256
`e78b0a27ea62bcd6e574e43de8e9ae73dee67ef2f077169d826a86664765b394`.
Все6 migration reports: schema2,7 закреплённых forward hashes равны final receipts,
rollback-intent hash совпадает, unchanged-after-resume/retry true. Fingerprints31
таблицы/private original200/403/Console/UNKNOWN/wire1/28 original files сохранены;
held104.530–168.047s≤180s. Оба прежних6+6 reports PASS, readonly TIMEOUT/False5.005s.
Полные job/artifact IDs и hashes сохранены в C6 receipt archive runbook§0.6.29.

C6-reported local251 scoped PASS и исходные5 failing regressions сохраняются как
author evidence; собственный дополнительный execution C0 описан отдельно выше.
Предыдущий docs CI37626628260 на34835 CANCELLED; final R2 all9 SUCCESS относится
к новому полному code candidate. Текущий C0 coordination меняет только четыре
документа, остальные224/228 blobs/modes exact R2; его CI учитывается отдельно.
Targeted C8 проверяет exact **f1c7aca724778e41671f2754bb85885507c4f14d**.

| Задача | Статус | Следующее действие |
|---|---|---|
| C6-M2-CONNECT5-MIGRATION-R2 | REVIEW | Исполнение завершено, C0 source/CI PASS |
| C8-MIG-01 | OPEN | Targeted C8 R2, затем closure C0 |
| C8-M2-CONNECT5-MIGRATION-R2 | TODO, выдано | Единственное активное поручение |
| M2 / ENV04 | IN_PROGRESS / REVIEW | Owner migration и actual A09/A11 впереди |

Состояние owner VM здесь не проверялось: последнее exact0b7e24ee/recovery-v2/
connect2/TG disabled-empty, binding committed, ACK NOT_ATTEMPTED. Cached owner
images и independently pinned receipt DAG ещё требуют отдельной аттестации;
disposable CI не подтверждает их соответствие. Fixed TEST interval
2026-10-02T00Z→2026-10-09T00Z не пересчитывается. PR24 Draft/open; main прежний.
VM/SSH/live Telegram/queue/ACK/activation/setWebhook/sends/billing/merge не выданы.

Единственное активное поручение — [targeted C8 R2](tasks/M2_HANDOFF.md).
Подробное evidence и сохранённый C6 receipt — runbook§0.6.29 и единый PR24 receipt.

</details>

<details>
<summary>История — C8-MIG-01 и завершённое поручение C6-R2</summary>

## Текущий статус — C8-MIG-01 OPEN; ограниченная доработка C6 / 2026-10-07 UTC

**C8-M2-CONNECT5-MIGRATION — CHANGES_REQUESTED. C0 принимает C8-MIG-01/P2.**
Migration остаётся REVIEW; owner migration не выдаётся до исправления, final CI
и targeted C8. Прежний C0 source/CI PASS дополнен новым подтверждённым blocker:
успешные CI scenarios остаются действительным evidence, но не закрывают audit drift.
Connect5 client findings01/02/03 и прежняя recovery acceptance не переоткрываются.

Проверенный code head **3f65be7a60a1271247d04f23cbe0b151f82d65a1**, tree
**5e4d0c741a2dcf9967c9c1502bc97ca6a78c9797**, diff base
**fbe13a24c8407ab94c1c4a997d4a3b50d7e41f00**. Текущий до этой coordination
docs-only head **e332989485dccba52c090c855f93a536b462c91b**, tree
**424edb39f7f2cbd183269f4c7dee924fb4ddb90d**; остальные224/228 blobs/modes равны
reviewed implementation. Helper blob **c5d91d930eb164d116b25564592f038ae425b83d**.

| Finding | Причина и наблюдаемый результат | Исправление / gate |
|---|---|---|
| C8-MIG-01 / P2 / OPEN | migration_results выбирает только текущее направление (lines2810–2818); migration_switch проверяет completion только выбранного направления (2890–2912). Изменённый forward-complete.database_sha256 допускает rollback двух images и новый preservation:PASS. После rollback удалённый/повреждённый forward-api-result не мешает повторному success. | Проверять существующий forward audit до первого rollback effect, закреплять inventory/hashes в immutable rollback intent, проверять на resume/retry; каждый done требует сохранённый result независимо от направления. Valid partial rollback сохраняется. |

**Собственный C0 reproducer:** Python3.12.14, exact helper blob выше; настоящие
migration_switch/migration_results/migration_manifest/migration_stage и private
file I/O. Docker/DB/prepared observations заменены repository fixture, без network.
Все три дефектных варианта воспроизведены: первый допускает2 simulated recreates,
оба completed retry возвращают success/0 new effects при нарушенном forward audit.
Два control cases: valid partial forward→rollback PASS/один rollback recreate;
actual-database observation drift → EGRESS_MIGRATION_CANONICAL_DATA_DRIFT до effects.
Это не actual Docker/PG execution и не доказательство потери БД или Telegram resend.
Проблема — ложное подтверждение целостности журнала и ненадёжное основание recovery.

По переданному владельцем C8 report:144 repository scoped PASS; дополнительные
22 PASS/3 FAIL воспроизводят один finding. C8 проверил чистый exact checkout и
самостоятельно сверил9 jobs,8 archives/228 blobs/modes,6 migration и2 relay reports.
Это C8-reported execution; C0 не заявляет прочтение отдельного C8 evidence.zip.
C0 собственный reproducer изложен в runbook§0.6.27.

Implementation CI37607152590 остаётся SUCCESS; отдельный docs CI37621480704 наe332
теперь также **all9 jobs/clean-source SUCCESS**, что C0 проверил свежим API read.
Ни один из них не содержит новых audit-tamper regressions и не закрывает C8-MIG-01.
Новый coordination commit меняет только четыре документа; его CI учитывается
отдельно. После code fix нужен actual final-head CI и targeted C8 по finding.

| Задача | Статус | Следующее действие |
|---|---|---|
| C8-MIG-01 | OPEN | Ограниченное исправление C6, затем targeted C8/C0 closure |
| M2-ENV-04-CONNECT5-MIGRATION | REVIEW | CHANGES_REQUESTED по одному P2 |
| C6-M2-CONNECT5-MIGRATION-R2 | TODO, выдано | Единственное active поручение в M2_HANDOFF |
| C8-M2-CONNECT5-MIGRATION | REVIEW | Первый review завершён; повтор после исправления |
| C3 client scope / findings01/02/03 | VERIFIED / CLOSED | Без новой code delta и без переоткрытия |
| M2 / ENV04 | IN_PROGRESS / REVIEW | Actual owner migration/A09/A11 ещё впереди |

Последняя подтверждённая VM остаётся exact0b7e24ee/recovery-v2/connect2,
TG disabled/empty, binding committed, ACK NOT_ATTEMPTED. Никакой automatic replay.
Соответствие cached owner images exact predecessor и independently pinned receipt
DAG ещё не аттестовано; CI построил disposable old images заново. Этот отдельный
owner prerequisite не закрывается исправлением C8-MIG-01. Fixed TEST interval
2026-10-02T00Z→2026-10-09T00Z и committed request не изменяются.
PR24 Draft/open; VM/SSH/live Telegram/queue/ACK/activation/setWebhook/sends/billing/
main merge/production/M3 этим поручением не выданы.

Единственное активное поручение C6-R2 — [M2_HANDOFF](tasks/M2_HANDOFF.md).
Finding/reproducer и точные пределы evidence — runbook§0.6.27 и единый PR24 receipt.

</details>

<details>
<summary>История — C0 source/CI PASS и завершённая выдача C8 migration review</summary>

## Текущий статус — C0 migration review PASS; независимый C8 выдан / 2026-10-07 UTC

**C0-M2-ENV-04-CONNECT5-MIGRATION — PASS в repository/CI scope.**
Новых блокирующих findings при source/evidence review не обнаружено. Это допуск
к независимому C8; migration task остаётся REVIEW до его verdict. Findings01/02/03
по connect5 client остаются CLOSED; новый migration path прежним C8 не покрыт.

Проверенный implementation head **3f65be7a60a1271247d04f23cbe0b151f82d65a1**,
tree **5e4d0c741a2dcf9967c9c1502bc97ca6a78c9797**, sole parent
**374bee801baaf8a70955750be57577d5875b82bf**. Accepted base
**14f794b650c935c47ab1e78474fda0d1df0a7277**; coordination
**fbe13a24c8407ab94c1c4a997d4a3b50d7e41f00** сохранён sole parent первого
implementation commit **5ea00119ddcee8508435246116a8a2d4b8970b0b**.
История линейная. Client blob **525381357de76ea1c570fd864f8df5e9781a87e2** прежний.
От coordination изменены ровно восемь разрешённых C6 файлов; domain/client/locks/
Compose/canonical originals и три прежних CI jobs не изменены.

[CI37607152590](https://github.com/Elefesys/ai-service-manager/actions/runs/37607152590)
— все **9 jobs и clean-source gates SUCCESS**. Tested merge
**88656774720f22a778b5421abc2ae820e4a9d285** имеет тот же tree; ordered parents:
main **22993f558c5e7e933c65e9c999933bd2e3ab41c4**, затем implementation head.
Logs подтверждают 661 unit, 393 integration, 111 frontend и 27 browser PASS.
Прежние 6 relay +6 lifecycle cases прошли на обоих Docker runners; шесть новых
migration shards покрывают intent/image/state interruption в обоих направлениях.

**Собственная проверка C0:** прочитаны code/contract/runbook delta; свежие refs,
jobs/logs; скачаны все восемь ZIP, проверены их SHA256 против GitHub digests.
В каждом архиве 228 Git blobs/modes, PAX source commit, tested-commit и пустой
worktree-status сверены с exact tree. Общий source.tar.gz SHA256
`03b4283d916f8a1d73a7417b4b9919ddbf0195a84a0f294542a6365bd3bfe8f9`.
C0 отдельно разобрал все шесть migration JSON: равные fingerprints31 таблицы и
DB identity, UNKNOWN/wire1, Console session, private original HTTPS200/anonymous403,
28 сохранённых файлов, before/after image maps, неизменный unrelated runtime,
SIGKILL/resume/explicit rollback и completed retry без recreate. Held durations
90.163–175.735s, все ≤180s. Оба прежних relay reports: TIMEOUT/False за5.005/5.006s,
все12 assertions PASS. Это независимая сверка actual CI evidence; новые локальные
Docker/PG/S3/browser/unit suites C0 не запускал и отдельный C8 не подменял.

Текущий C0 coordination меняет только четыре документа. Его code/test/workflow
bytes равны проверенному implementation; новый SHA не является tested target
CI37607152590. C8 проверяет exact **3f65be7a60a1271247d04f23cbe0b151f82d65a1**;
актуальное поручение читает из этого документационного descendant. Новый
coordination CI учитывается отдельно и не заменяет уже проверенное evidence.

| Задача | Статус | Следующий результат |
|---|---|---|
| C3-M2-ENV04-05 / C8-M2-CONNECT-BUDGET-R3 | VERIFIED | Принятый client scope, findings01/02/03 CLOSED |
| M2-ENV-04-CONNECT5-MIGRATION | REVIEW | C0 source/CI PASS; требуется независимый C8 |
| C8-M2-CONNECT5-MIGRATION | TODO, выдано | Scoped verdict на exact3f65be7a |
| M2 / ENV04 | IN_PROGRESS / REVIEW | Owner migration и actual A09/A11 ещё не выполнены |

**Owner applicability не подтверждена этим CI.** Последний owner receipt:
exact0b7e24ee425ebb429bf87dfe382cbd3fab883028/tree14a4033b849c736235653a5a85ec9e5112bfe727,
completed recovery-v2, cached connect2 images, TG disabled/empty, binding committed,
ACK NOT_ATTEMPTED. После C8 C0 выдаёт сначала read-only attestation реальной
receipt DAG и старых image bytes. Несовпадение cached operator с exact predecessor
— STOP для C0, без rebuild, правки старого receipt или нового baseline.
Независимый pin последнего owner receipt и реальные image IDs ещё нужны.
Fixed TEST interval2026-10-02T00Z→2026-10-09T00Z и committed request не меняются;
source-key revocation asm-telegram-test-env04 пока не подтверждён.

PR24 Draft/open, main прежний. Owner VM/SSH, live Telegram/queue/ACK/activation/
setWebhook/sends/billing mutation/merge не выданы этим review. После scoped C8:
отдельная owner выдача, migration/preflight, свежий readonly network/connection/
queue review и только затем actual A09/A11. Старый queue snapshot не актуализирован.

Единственное активное поручение — [C8-M2-CONNECT5-MIGRATION](tasks/M2_HANDOFF.md).
Полные job/artifact IDs и сохранённый C6 receipt — runbook§0.6.26 и единый PR24 receipt.

</details>

<details>
<summary>История — C3/C8 acceptance и завершённое поручение C6 migration</summary>

## Текущий статус — C3/C8 VERIFIED; C6 migration preparation / 2026-10-07 UTC

### Приёмка C0 после независимого C8

Accepted implementation head **14f794b650c935c47ab1e78474fda0d1df0a7277**, tree
**72b824d85091076a025998a71e564deab805b1cf**, parent **f6ba33a37b8f35070c2a2471f9e1b386297c049f**.
C3 R3 **3f0453904cefc8bd33b8fedd2095eb8c1a6089d8** и ancestry R1/R2 сохранены;
общий implementation base **9e165dd09f87663665e3dabae4f155e99e2639a6**.
Client blob **525381357de76ea1c570fd864f8df5e9781a87e2**.

C0 принимает переданный владельцем независимый отчёт **C8-M2-CONNECT-BUDGET-R3 — PASS**:
122 scoped tests PASS/77.49s и две отдельные пробы штатного AutoBackend PASS;
checkout до/после чистый. C8 проверил cancellation/repeated cancellation,
закрытие socket без GC, parallel isolation/client reuse, budgets/TLS/classification
и strict source/image pin. Новых findings нет; 01/02/03 не переоткрываются.
Это собственные проверки C8 по его отчёту, а не дополнительные запуски C0.
Docker/PG/S3/browser C8 локально не запускал; соответствующее evidence — final CI.

[CI37531243359](https://github.com/Elefesys/ai-service-manager/actions/runs/37531243359)
на этом head — все три jobs и workflow clean-source gates SUCCESS:
foundation112500874202 — 614 unit +393 integration PASS, smoke PASS;
browser112500873790 — 27 journeys PASS;
docker29-compatibility112500874064 — exact Engine29.8.2/8af9fe3, Compose5.5.1.
Оба runner исполнили 6 relay +6 lifecycle cases. Actual tested merge
**e0735be7e3bde206dee35d813f53f6c4b6a17179** имеет тот же tree и ordered parents
main **22993f558c5e7e933c65e9c999933bd2e3ab41c4** + accepted head.
C0 ранее сверил оба source archives/digests/226 file blobs/modes/status;
C8 независимо повторил эту сверку. В обоих relay reports TIMEOUT/False за5.006s;
все шесть before/after fingerprints31 таблицы равны, UNKNOWN/Console/receipts/wire1
и real interruption/legacy/drift guards сохранены.
Artifacts: foundation11445453916 SHA256
`eec9f1f5a005378467a03afb9004336b4185e878b97ad145d261e01bca35d198`;
Docker29 11445178285 SHA256
`5effc5734732747f92f27e55876c14f2b84eec84835c8eb9a81c4daa71106329`.
Единственная дополнительная workflow-правка C0 — foundation25→35;
остальные job limits, commands/assertions, product deadlines и recovery180s прежние.

**C3-M2-ENV04-05 — VERIFIED в code/runner scope, включён в integration branch PR24.**
C0 findings01/02/03 CLOSED; C8 task и C0 runner verification — VERIFIED.
Это приёмка проверенного implementation, без main merge или live acceptance.
Coordination commit этого поручения изменяет только четыре документа;
его production/test/workflow bytes совпадают с accepted head. Его собственный CI
фиксируется отдельно: SUCCESS37531243359 относится только к accepted head.

| Задача/этап | Статус | Scope / следующий результат |
|---|---|---|
| C3-M2-ENV04-05 | VERIFIED | Accepted connect5 implementation в PR24; rollout не исполнен |
| C0 runner verification | VERIFIED | CI37531243359, все3 jobs/source artifacts/clean-source |
| C8-M2-CONNECT-BUDGET-R3 | VERIFIED | Независимый PASS;122 cases +2 AutoBackend probes; новых findings нет |
| M2-ENV-04-CONNECT5-MIGRATION | IN_PROGRESS | Выдана C6 подготовка/реализация/disposable CI; возврат REVIEW |
| M2 / ENV04 | IN_PROGRESS / REVIEW | Owner migration и actual A09/A11 ещё впереди |

Единственное активное поручение C6, разрешённые файлы/CI extension и критерии —
[M2_HANDOFF](tasks/M2_HANDOFF.md). C0 coordination commit меняет только документы;
C6 сохраняет его parent и начинает от byte-identical accepted implementation.
### Состояние owner VM и граница этапа

Последний owner receipt: VM source **0b7e24ee425ebb429bf87dfe382cbd3fab883028**,
tree **14a4033b849c736235653a5a85ec9e5112bfe727**, завершённый `recovery-v2`,
прежние cached images/connect2, Telegram disabled и TG runtime fields empty.
Это последняя подтверждённая запись, не новая проверка VM.
Original deployment-before и recovery-v1 audit/recovery receipts сохраняются.
Binding уже committed2026-10-06T15:23:30.786130Z; повторное billing/setup не выдано.
ACK NOT_ATTEMPTED; прежняя попытка оборвалась на getWebhookInfo до ACK.
Автоматический replay не разрешён; после будущей миграции нужен свежий queue audit,
а не предположение о сохранности прежних четырёх событий.

Fixed TEST interval **2026-10-02T00:00:00Z → 2026-10-09T00:00:00Z** и committed
request не пересчитывать. Если интервал истёк до live-продолжения — STOP и отдельное
решение C0 о новом тестовом доступе, без изменения уже committed request.
Source-key revocation `asm-telegram-test-env04` не подтверждён; read-only source
access/его отзыв проверяются при будущем owner issuance, приватные ключи не передавать.

**M2 IN_PROGRESS; ENV04 REVIEW до actual A09/A11; PR24 Draft/open.**
Этим поручением выданы repository implementation и disposable CI проверки.
SSH/VM fetch/build/deploy/restart, real Telegram HTTP/queue/ACK, activation,
setWebhook, sends, billing/binding mutation, main merge, production и M3 не выданы.
Старые owner-command blocks не запускать. После migration REVIEW: C0 review,
actual final CI и scoped C8 изменённого migration path; затем отдельная выдача
owner migration, fresh readonly readiness/queue review и live A09/A11.

[Единый receipt](https://github.com/Elefesys/ai-service-manager/pull/24#issuecomment-6002169006).

</details>

<details>
<summary>История — завершённый этап R3 review / actual CI / C8 issuance</summary>

## История — R3 review и CI до завершения независимого C8

**C0 scoped R3 verdict: PASS; C0-M2-ENV04-05-03 CLOSED на R3.**
Findings01/02 остаются CLOSED на R2. C3-M2-ENV04-05 остаётся **REVIEW** до
actual final integration CI и независимого scoped C8; rollout не принят.

R3 **3f0453904cefc8bd33b8fedd2095eb8c1a6089d8**, tree
**bd72edd3a9b01bb5053478f96d5089289e8f2b38**, единственный parent
**41f74346b56009bda53fa637ed5adeb3fbb7c507**. Три разрешённых файла:
два tests и runbook. Production client/helper/pins/контракт/dependencies/locks
byte-exact R2; client blob **525381357de76ea1c570fd864f8df5e9781a87e2**.
R1/R2/R3 ancestry и failed candidate/CI37523378682 сохраняются.

Исправленная offline assertion проверяет ровно две согласованные пары:
DEPENDENCY_TIMEOUT/False либо DEPENDENCY_UNAVAILABLE/True; elapsed≤6s,
один application call, до/после REQUEST count1, SEND_EFFECT отсутствует.
Mapping обоих семейств/no fallback, CA/hostname, auth/DB/private S3 и readonly
после recreate сохранены. Ошибка не классифицируется по знанию fixture или ledger.
Новый real TCP refusal удерживает bound loopback port без listen на весь вызов,
проходит factory/injected production wrapper и проверяет один connect attempt,
точную UNAVAILABLE/True, elapsed<5s, отсутствие stream/pool connections.

C0 отдельно повторил `uv run --frozen --offline pytest -q -s --tb=short
tests/test_telegram_connect_budget.py -k 'real_tcp_refusal or stalled_readonly'`:
**6 PASS,19 deselected,21.39s**, refusal0.001s в обоих factory paths.
Неизменённые4 stalled TLS/response cases подтвердили TIMEOUT/False,
bounded5s и peer EOF/FD=-1 до teardown. Все non-doc tracked blobs локального
staging сверены с R3; четыре docs отличаются, полного R3 Git checkout/clean-source
C0 этим запуском не заявляет. Это real local TCP/TLS, не actual relay/PG/Docker.
C3-reported final614 PASS/0 FAIL,393 deselected и static/source/clean checks
сохраняются как author evidence до actual runner.

### C0 CI capacity correction — actual run37527283930 / 2026-10-06 UTC

Первый R3 integration candidate **f6ba33a37b8f35070c2a2471f9e1b386297c049f**,
tree **5a92a9fd51d001fe4fe9ef81b996dbafc7b689b2**, tested merge
**ecfacbb77fe490cd33ec12237197cdd6809160da**: browser112487381755 SUCCESS/27 cases,
Docker29 112487380957 SUCCESS/6 relay +6 lifecycle cases/clean-source.
Foundation112487381312 CANCELLED примерно на25-minute job limit: start20:33:01Z,
cancellation20:58:16Z. До остановки actual normal runner выполнил все6 relay cases
и6 lifecycle cases, static checks и **614 non-integration PASS** за90.26s.
Обычный393-case PG/S3/direct-wire suite начат, не завершён; final smoke/clean-source
gate не выполнены. Failure assertion в доступном логе не зафиксирована; полный CI
SUCCESS не заявляется. Это не новый C3 code finding и не разрешение C8/rollout.

Оба relay reports: все12 assertions PASS, одинаковые before/after fingerprints31
таблицы во всех6 циклах, UNKNOWN/session/receipts/wire1 сохранены. Actual offline:
normal Docker28.0.4/Compose2.38.2 — TIMEOUT/False за5.005s;
exact Docker29.8.2/8af9fe3/Compose5.5.1 — TIMEOUT/False за5.006s.
Artifacts11443883177/11443418323, ZIP hashes/226 source files/modes, tested merge
и пустой recorded worktree status проверены C0. Foundation workflow clean-source
SKIPPED; это не заменяется отдельной проверкой status. Полные digests — receipt.

**C0 разрешает и вносит одну инфраструктурную строку:**
`.github/workflows/ci.yml`, только `jobs.foundation.timeout-minutes:25→35`.
Measured normal relay stage завершился20:54:17Z, unit stage20:56:08Z: лимит25min
оставлял менее2min15s для393 PG/S3/direct-wire cases и final smoke. Запас35min
позволяет исполнить полный последовательный gate. Browser/Docker29 budgets прежние.
Ни одна command/assertion/collector/dependency не меняется; clean-source и artifact
steps сохраняются, continue-on-error/skip/xfail не добавляются. Product deadlines
5/10/20s, phase limits и recovery operation bound180s неизменны.
Это C0 integration/CI capacity scope, не расширение production R3 или C6 VM scope.

Новый final candidate — один commit поверхf6ba33a3; production/test blobs exact R3.
Выполняется новый полный трёх-job CI на этом SHA; прежние PASS не переносятся
на новый head как его результаты. Только после всех actual gates — C8 по выданному
scoped handoff. Findings01/02/03 CLOSED; C3 REVIEW, M2 IN_PROGRESS/ENV04 REVIEW.

| Задача/этап | Статус | Следующее evidence |
|---|---|---|
| C3-M2-ENV04-05 | REVIEW | C0 scoped PASS; actual final-head CI, затем C8 |
| C0 runner verification | IN_PROGRESS | Exact final candidate, все3 jobs и artifacts/clean-source |
| C8-M2-CONNECT-BUDGET-R3 | TODO | Начинать только после C0-подтверждённого final CI SUCCESS |
| M2 / ENV04 | IN_PROGRESS / REVIEW | Actual A09/A11; VM migration ещё не выдана |

Один активный этап и conditional C8 scope — [M2_HANDOFF](tasks/M2_HANDOFF.md).

VM сохраняется на **0b7e24ee425ebb429bf87dfe382cbd3fab883028** /
tree **14a4033b849c736235653a5a85ec9e5112bfe727**, прежние cached images,
connect2, Telegram disabled/empty. Binding committed; ACK NOT_ATTEMPTED/replay-blocked.
Private receipts/inputs/runtime и fixed TEST interval2026-10-02→2026-10-09 UTC
сохраняются. Source/image/recovery migration — отдельное последующее поручение C6
после CI/C8; старые owner blocks не запускать. Сейчас нет VM fetch/rebuild/deploy,
ACK/setWebhook/activation/sends. M2 IN_PROGRESS, ENV04 REVIEW до actual A09/A11;
PR24 Draft/open, main merge/production/M3 не выданы. Source-key revocation не подтверждён.
[Единый receipt](https://github.com/Elefesys/ai-service-manager/pull/24#issuecomment-6002169006).

</details>

<details>
<summary>История — finding03 OPEN и R3 IN_PROGRESS до R3 review</summary>

## История — R2 actual CI failure и выдача R3

**C0 verdict: CHANGES_REQUESTED по новому C0-M2-ENV04-05-03 / P2 (OPEN).**
C3-M2-ENV04-05 возвращена в **IN_PROGRESS** на ограниченную R3.
Findings01/02 остаются CLOSED на R2: actual runner failure не относится к cleanup
или exact source pin. Независимый C8 пока не выдаётся; rollout не принят.

R2 **41f74346b56009bda53fa637ed5adeb3fbb7c507** сохранена в integration candidate
**ad724e68614c2942b73eaae41e6d8802d1663b84**, tree
**50f13bafc84b48c3e941764b5297fa9bdb13a273**; ordered parents
**e4f018af92d344429df4beb224262d0c87e985b3**,
**41f74346b56009bda53fa637ed5adeb3fbb7c507**.
PR tested merge **f6c2bd6f574831ced9996c042818240b668f9175** имеет тот же tree и
ordered parents main22993f558c5e7e933c65e9c999933bd2e3ab41c4 +candidatead724e68.
Сборка candidate не была merge PR/main или rollout.

[Actual CI37523378682](https://github.com/Elefesys/ai-service-manager/actions/runs/37523378682):
foundation112474140017 **FAIL**, exact Docker29 112474139579 **FAIL**.
В обоих одна ошибка:
`tests/test_telegram_egress_postgres.py::TelegramEgressPostgresChecks::test_readonly_tls_mapping_and_auth_db_s3_survive_relay_failure`,
R2/integration line446: `assert offline.value.definitely_unsent`.
Actual `TelegramError(DEPENDENCY_TIMEOUT), definitely_unsent=False`.
Каждая real relay/PG lane: **5 PASS/1 FAIL** (32.47s /37.70s).
Browser112474140023 **SUCCESS:27 journeys PASS**, его workflow clean-source PASS.
Docker29 actual Engine29.8.2/8af9fe3, Compose5.5.1 подтверждены; old mapped-host
failure воспроизведён. Source/image prepare прошёл; полный relay/recovery receipt
не создан из-за failure на postgres_wire.

C0 проверил оба ZIP SHA256 и все226 archive file blobs/modes: exact candidate tree,
recorded tested commit совпадает, recorded worktree-status пуст. Artifact IDs
foundation11440544000 /Docker29 11441466330. Их workflow clean-source steps
**SKIPPED**, не PASS: отдельная C0 проверка пустого status не заменяет execution gate.
Остальные полные backend/PG/direct-wire gates не завершились после ранней relay
ошибки. Итог browser/run и точные artifact digests — в едином PR receipt.

Диагноз по source control flow: прежняя assertion предполагала connect2 < readonly5.
Теперь connect5 включён в тот же outer readonly5; в наблюдённой stopped-relay
попытке общий deadline не даёт доказательства wire phase. Консервативный
DEPENDENCY_TIMEOUT/false соответствует принятому контракту. Сетевой fast refusal
может дать доказанный ConnectError раньше deadline; нельзя закреплять результат
всех offline requests одним флагом. Причина конкретного сетевого молчания/hop не
устанавливалась и не нужна для исправления ошибочного ожидания теста.

| Finding | Статус C0 | Решение |
|---|---|---|
| C0-M2-ENV04-05-01 / P2 | CLOSED | R2 cleanup,32 адресных C0 cases PASS |
| C0-M2-ENV04-05-02 / P2 | CLOSED | Exact final pin/old-tampered guards PASS; runner prepare прошёл |
| C0-M2-ENV04-05-03 / P2 | OPEN | Relay offline readonly assertion требует proven-unsent даже после общего deadline; R3 уточняет contract-aware test, без изменения production semantics |

**Единственная активная задача C3-M2-ENV04-05 / IN_PROGRESS:** R3 test-only correction.
Полный scope/criteria — [M2_HANDOFF](tasks/M2_HANDOFF.md). C8 и VM migration не выданы.

VM сохраняется на **0b7e24ee425ebb429bf87dfe382cbd3fab883028** /
tree **14a4033b849c736235653a5a85ec9e5112bfe727**, прежние cached images,
connect2, Telegram disabled/empty. Binding committed; ACK NOT_ATTEMPTED/replay-blocked.
Private receipts/inputs/runtime и fixed TEST interval2026-10-02→2026-10-09 UTC
не изменяются. До отдельного C0 поручения после CI/C8 нет owner commands,
source fetch/rebuild/deploy, ACK/setWebhook/activation/sends.
M2 IN_PROGRESS, ENV04 REVIEW до actual A09/A11; PR24 Draft/open.
Merge main/production/M3 не выданы; source-key revocation не подтверждён.
[Единый receipt](https://github.com/Elefesys/ai-service-manager/pull/24#issuecomment-6002169006).

</details>

<details>
<summary>История — R2 scoped verdict и runner issuance; actual failure выше</summary>

## История — C0 R2 scoped PASS до actual CI failure

**C0 scoped verdict: PASS; C0-M2-ENV04-05-01/02 CLOSED.**
C3-M2-ENV04-05 остаётся **REVIEW** до actual final integration CI и независимого C8.
Закрытие двух конкретных defects не заменяет эти gates и не разрешает rollout.

R2: **41f74346b56009bda53fa637ed5adeb3fbb7c507**, tree
**9200aed964f22fc073341f2d448a5d82598d39cc**, единственный parent
**c009c8540146d0a16d44fccf662d6e4d50fc53b1**; исходный base
**9e165dd09f87663665e3dabae4f155e99e2639a6** сохранён. R2 меняет6 разрешённых
файлов, cumulative R1+R2 —8. Client blob **525381357de76ea1c570fd864f8df5e9781a87e2**;
helper меняет только одну строку SOURCE/client pin. Config/IMAGE/dependencies/locks,
остальные guards и утверждённые budgets/classifications прежние.

C0 повторил **32 адресных case:32 PASS,76.57 s** на Python3.13.15,
httpx0.28.1/httpcore1.0.9/anyio4.15.1. Cold TLS3.008s, строгий readonly3.012s<5,
одна попытка. Проверены factory и injected transport, GC-off peer EOF/FD=-1 до
teardown, outer timeout, explicit/repeated cancellation с исходной отменой,
изоляция параллельного запроса и повторное использование client, phase/trickle/
cert/redirect/pool cases, final/old/tampered source и generated cached-image probe.
Четыре соответствующих code/test blobs сверены с R2 byte-exact; staging основан
на ранее принятом source. Это scoped local loopback TCP/TLS evidence, не полный
R2 checkout/full-suite rerun, actual image/Docker/PG/relay или независимый C8.
Git subprocess и Docker boundary в source/image unit cases substituted;
сам hash probe исполнялся по реальным bytes.

C3 сообщил на final R2:612 non-integration PASS/0 FAIL,393 deselected,
Ruff/format/mypy/contracts и source_check(final_SHA) PASS. Эти полные результаты
пока C3-reported; C0 проверяет actual runner отдельно. Locked private seams wrapper
допустимы в выданном asyncio scope; при обновлении зависимостей нужны повторные
regressions. В C0 scoped review новых blocking findings не найдено.

| Finding | Статус C0 | Основание |
|---|---|---|
| C0-M2-ENV04-05-01 / P2 | CLOSED на R2 | Только незавершённый TLS TCP transport abort, без await/tasks/GC; исходная отмена, соседний запрос и client сохранены;32-case subset PASS |
| C0-M2-ENV04-05-02 / P2 | CLOSED на R2 | Exact final blob закреплён одной строкой; final bytes PASS, base/R1/tampered/CRLF и несовместимый image-probe FAIL как требуется; guards сохранены |

| Задача/этап | Статус | Следующее evidence |
|---|---|---|
| C3-M2-ENV04-05 | REVIEW | R2 reviewed C0; actual integration CI и независимый scoped C8 |
| C0 runner verification | IN_PROGRESS | Final candidate/head/tree;3 workflow jobs, artifacts/checkout/clean-source |
| M2 / ENV04 | IN_PROGRESS / REVIEW | Actual A09/A11; VM migration ещё не выдана |

Одно активное поручение и его scope — [M2_HANDOFF](tasks/M2_HANDOFF.md).

VM сохраняется на **0b7e24ee425ebb429bf87dfe382cbd3fab883028** /
tree **14a4033b849c736235653a5a85ec9e5112bfe727**, прежние cached images,
connect2, Telegram disabled/empty. Binding committed; ACK NOT_ATTEMPTED/replay-blocked.
Private receipts/inputs/runtime и fixed TEST interval2026-10-02→2026-10-09 UTC
не изменяются. До отдельного C0 поручения после CI/C8 нет owner commands,
source fetch/rebuild/deploy, ACK/setWebhook/activation/sends.
M2 IN_PROGRESS, ENV04 REVIEW до actual A09/A11; PR24 Draft/open.
Merge main/production/M3 не выданы; source-key revocation не подтверждён.
[Единый receipt](https://github.com/Elefesys/ai-service-manager/pull/24#issuecomment-6002169006).

</details>

<details>
<summary>История — R1 review и R2 IN_PROGRESS; заменено R2 REVIEW</summary>

## История — C0 R1 verdict и разрешение R2

**C0 verdict: CHANGES_REQUESTED. Кандидат не принят к интеграции/rollout.**
C3-M2-ENV04-05 возвращена в **IN_PROGRESS** на одну ограниченную доработку R2.
Это продолжение той же задачи, не новый parallel handoff.

Проверен опубликованный candidate **c009c8540146d0a16d44fccf662d6e4d50fc53b1**,
tree **5ae67b29d020b186a19330531d990f09e3455692**, единственный parent
**9e165dd09f87663665e3dabae4f155e99e2639a6**. Ровно6 разрешённых файлов;
production delta пока ровно connect2→5 в TelegramClient. Branch
`c3/m2-telegram-connect-budget` указывает на этот candidate; PR24 остаётся Draft/open.

C3 сообщил final local593 PASS/3 FAIL,393 integration deselected; Ruff/format/strict
mypy/contracts PASS. Docker scripts не исполнены: отсутствует Docker, relay script
остановлен штатным non-root guard. Actual PG/S3/relay/Docker29, workflow gates и C8
не подтверждены. Привязанных PR workflow runs connector не вернул; CI PASS не заявляется.

C0 отдельно повторил4 адресных case на Python3.13.15 и locked
httpx0.28.1/httpcore1.0.9/anyio4.15.1: **1 PASS,3 FAIL,14.27 s**.
Cold TLS3.017 s, strict readonly3.030 s<5, один TCP/HTTP attempt — PASS.
Оба stalled-TLS cleanup case повторили `TCP_PEER_STILL_OPEN accepted=1 closed=0`
при пустом pool; source-guard unit test повторил `EGRESS_APP_SOURCE_CHANGED`.
Четыре candidate code/test blobs сверены byte-exact с GitHub; остальной local staging
взят из прежнего принятого source. Это адресное local loopback TCP/TLS evidence,
не полный candidate tree/clean checkout, не повтор всего suite и не Docker/PG/live.
В source-guard unit test git subprocess substituted; сам guard читает реальные bytes.

| Finding | Статус | Решение C0 |
|---|---|---|
| C0-M2-ENV04-05-01 / P2 | OPEN | TCP leak при outer timeout/explicit cancellation во время TLS. Разрешён узкий cancellation-safe cleanup в TelegramClient с сохранением исходной отмены и классификации |
| C0-M2-ENV04-05-02 / P2 | OPEN | Новый client не совпадает со strict SOURCE pin. Guard работает правильно; разрешена замена только client blob после окончательного cleanup, без ослабления проверки |

У locked httpcore1.0.9 `AnyIOStream.start_tls` закрывает stream в
`except Exception`; внешний asyncio.CancelledError туда не попадает, а
`AsyncHTTPConnection._connection` назначается только после TLS. C0 сверил этот
control flow с installed locked source и upstream tag. Он согласуется с воспроизведённым
дефектом; одного client.aclose()/пустого pool недостаточно для доказательства cleanup.

**Одна активная задача C3-M2-ENV04-05 / IN_PROGRESS:** R2 cleanup + final strict pin. Полное
разрешение paths/границы/criteria — [M2_HANDOFF](tasks/M2_HANDOFF.md). Новая VM-команда не выдана.

### Сохранённая owner boundary

Последний actual owner TLS receipt18:10:05.409401Z — TLSv1.3/2523 ms, одна попытка,
14 prior receipts/private inputs/images/runtime preserved; HTTP/queue/DB/ACK не было.
VM по-прежнему **0b7e24ee425ebb429bf87dfe382cbd3fab883028** /
tree14a4033b849c736235653a5a85ec9e5112bfe727, connect2, cached images, TG disabled/empty.
Binding committed; ACK NOT_ATTEMPTED/replay-blocked; frozen COMPED dates
2026-10-02→2026-10-09 UTC неизменны. До C0/C8 acceptance — никаких owner commands,
VM rebuild/deploy/source fetch, ACK/setWebhook/activation/sends. C6 migration source/images
и recovery state получит отдельную задачу после принятого кода.
Implementation CI37385698548 SUCCESS остаётся evidence только прежнего implementation.
**M2 IN_PROGRESS; ENV04 REVIEW до actual A09/A11; PR24 Draft/open.**
Прежние closures не расширяются. Merge/production/M3 не выданы; source-key revocation
не подтверждён. [Единый receipt](https://github.com/Elefesys/ai-service-manager/pull/24#issuecomment-6002169006).

</details>

<details>
<summary>История — выдача connect budget до C3 candidate; заменена R2</summary>

## Текущий статус — verified TLS выше connect budget / 2026-10-06

**Actual owner receipt 2026-10-06T18:10:05.409401+00:00, SSH_EXIT=0.**
Исправленный одноразовый token-free probe: DNS AF_UNSPEC/INET/INET6 PASS (7/0/0 ms),
TCP caller→relay IPv4 PASS (0 ms), ровно один verified TLS handshake PASS:
**TLSv1.3, 2523 ms, TLS_PASS_OVER_2S**. Лимит диагностического handshake был15 s;
в пределах2 s он не завершился, в пределах5 s завершился. Private inputs, все14
предшествующих receipts, images и существующий disabled runtime сохранены.

Это доказывает работоспособность TLS через выбранный маршрут в данной попытке и
наблюдённую задержку выше принятого connect=2 s. Не доказывает причину каждой прежней
ошибки, постоянную доступность Bot API или прохождение HTTP в общем5 s бюджете.
В этом probe не было HTTP, queue, DB или ACK. Прежний ACK остаётся NOT_ATTEMPTED,
его intent/result неизменны; retained=false означал неисполненную проверку.
Binding ранее committed (15:23:30Z), queue audit (15:44:48Z) увидел1 current +3
unmapped lifecycle events; свежая очередь после него не подтверждена.

Предыдущий probe17:58:12Z не выполнял DNS/TCP/TLS: C0 потерял @contextmanager при
сборке deadline, получил TypeError до resolver; это C0 artifact defect, не DNS
failure evidence. Исправленный embedded operator отличается ровно восстановленным
декоратором. Artifact111424 bytes, SHA256
`1cd0c50ecdc134778f912a4644b41f159f3d53df865df09759c64be6835049f0`.
Его once-only receipt сохранён; повторять исправленный или прежние scripts нельзя.
Подробные actual markers, ограничения local substituted tests и вся цепочка —
[единый receipt](https://github.com/Elefesys/ai-service-manager/pull/24#issuecomment-6002169006).

### Решение C0: узкая правка connect budget для code review

Наблюдаемое противоречие: доступный TLS путь занял2.523 s, тогда как M2_CONTRACT§10.6
и ENV04 runbook фиксируют connect≤2 s. C0 выдаёт **C3-M2-ENV04-05**: предложить и
проверить минимальную правку **connect2→5 s** в общем TelegramClient, без нового
env knob и без отдельного operator-only клиента. Это scope для изменения исходников
и review; текущий принятый контракт/VM остаются на2 s до приёмки новой реализации.

Pool2 s, read/write5 s, readonly5 s / send10 s / FETCH20 s wall deadlines,
lease30 s, pool≤4, TLS/hostname/SNI verification, fixed official origin,
trust_env=false, redirects/retries0 и UNKNOWN/no-resend semantics сохраняются.
Connect5 s не добавляется к общему deadline; общий deadline по-прежнему отменяет
операцию. При его срабатывании без доказанной wire phase нельзя объявлять send
definitely_unsent. Наблюдение2523 ms не обосновывает диагностические15 s в продукте.
Если целевые tests не проходят в этих границах, вернуть C0 evidence и предложение,
не повышать общие budgets и не менять маршрут самостоятельно.

Новая VM-команда сейчас не выдана. После reviewed patch и final-head CI требуется
независимый scoped C8; лишь затем C0 отдельно выдаёт C6 план перехода source/images
с сохранением recovery/binding/receipts, и owner получает готовый блок. Успех этой
диагностики не разрешает ACK replay, setWebhook, включение Telegram или live sends.

| Задача | Статус | Следующий результат |
|---|---|---|
| C3-M2-ENV04-05 | TODO | Reviewable connect2→5 patch с неизменными wall deadlines и transport/PG evidence |

Scope, base SHA, allowed paths и gates — [активный M2_HANDOFF](tasks/M2_HANDOFF.md).

VM остаётся на **0b7e24ee425ebb429bf87dfe382cbd3fab883028** /
tree **14a4033b849c736235653a5a85ec9e5112bfe727**, cached images, Telegram disabled/empty.
Implementation CI37385698548 all3 SUCCESS относится к этому implementation.
Новая docs-only координация не является новым implementation/CI/live PASS.
**M2 IN_PROGRESS; ENV04 REVIEW до actual A09/A11; PR24 Draft/open.**
Прежние C0/C8 closures сохраняют свой scope. Merge/production/M3 не выданы.
Source deploy-key revocation остаётся неподтверждённым. Fixed COMPED TEST interval
2026-10-02T00Z→2026-10-09T00Z и committed request не пересчитываются.


</details>

<details>
<summary>История — Owner ID correction; завершена, старую выдачу не выполнять</summary>

## Текущий статус — Business Owner ID correction / 2026-10-06

**Owner подтвердил перепутанные роли двух Telegram аккаунтов / 2026-10-06 20:02 +07.**
Первый аккаунт — владелец bot в BotFather; его можно использовать как test Client.
Второй — Business Owner,
к которому подключён @saasaimanagerbot. В staged expected Owner оказался numeric ID
первого аккаунта. Независимый ID второго предоставлен владельцем C0; значение остаётся
в private operator artifact/config, в публичных docs не публикуется. Скриншот второго
аккаунта показывает нужный bot, только выбранный test chat, включённые чтение/ответы;
это UI observation, не actual getBusinessConnection rights receipt.

Actual discovery на **0b7e24ee425ebb429bf87dfe382cbd3fab883028** завершился
`TELEGRAM_SETUP_DISCOVERY_UNRESOLVED`, `SSH_EXIT=1`, при PASS всех source/recovery,
operator-only override, TEST interval и runtime/private preservation guards.
По source control flow успешно выполнены getWebhookInfo/getMe и один getUpdates через
permanent TEST route; distinct candidates для прежнего expected Owner не равно1.
Смена confirmed expected Owner исправляет известное input mismatch; наличие свежего
lifecycle события и actual connection rights ещё предстоит проверить.

Recovery/preflight PASS от2026-10-06T07:58:54.204446+00:00 остаётся действующим;
C0-M2-ENV04-04 CLOSED, C8-01/02/03/04/05 CLOSED в принятом scope. Original before/audit,
cached images и runtime Telegram disabled/empty сохраняются. **M2 IN_PROGRESS;
ENV04 REVIEW до live acceptance; PR24 Draft/open, main22993f55 unchanged.**
VM использует exact source0b7e24ee/tree14a4033b849c736235653a5a85ec9e5112bfe727;
новые docs commits на VM не переносить.

Implementation CI37385698548 all3 SUCCESS и его независимая C0 приёмка сохраняются.
Предыдущий docs-only7eb6250de53a2c1bcf61f852911aa10eecb66cb8:
[CI37434755147](https://github.com/Elefesys/ai-service-manager/actions/runs/37434755147)
browser112173734971 и docker29-compatibility112173735337 SUCCESS,
foundation112173735207 CANCELLED; all3 SUCCESS этому docs head не приписывается.
Merge/production/M3 не выданы. Отзыв временного source deploy key остаётся неподтверждённым.

Следующее owner действие подробно в активном M2_HANDOFF и runbook§0.6.17.


</details>

<details>
<summary>История — recovery принят, первый discovery выдан до уточнения Owner</summary>

## Текущий статус — owner recovery PASS; discovery next / 2026-10-06

**Owner recovery + preflight PASS; C0-M2-ENV04-04 CLOSED по фактическому owner receipt.**
Владелец вернул `RECOVERY_RECEIPT_UTC=2026-10-06T07:58:54.204446+00:00`,
`RECOVERY_COMPLETE_PREFLIGHT_ONLY`, `SSH_EXIT=0`. Source exact
**0b7e24ee425ebb429bf87dfe382cbd3fab883028**, tree
**14a4033b849c736235653a5a85ec9e5112bfe727**. `TELEGRAM_EGRESS_RECOVER_PASS` и
`TELEGRAM_EGRESS_PREFLIGHT_PASS`; исходный baseline, private inputs/TLS и cached images
сохранены, Telegram runtime disabled с пустыми TG fields. Это owner execution;
прямого VM доступа у C0 нет. Mapping/recovery finding закрыт, live Telegram ещё не проверен.

Независимый C0 verdict на implementation остаётся PASS; C8-M2-ENV04-01/02/03/04/05
CLOSED в принятом scope. [Implementation CI37385698548](https://github.com/Elefesys/ai-service-manager/actions/runs/37385698548)
all3 SUCCESS; подробная проверка source/logs/artifacts — runbook§0.6.15 и единый receipt.
Documentation head e36a2c75d8ebb7071a6d1f88dab6fb20dfd7d297 также завершил
[CI37416231966](https://github.com/Elefesys/ai-service-manager/actions/runs/37416231966)
all3 SUCCESS: foundation112115338673, browser112115338704, docker29-compatibility112115338839.
Это не основание переводить VM с принятого implementation на новые docs commits.

**M2 IN_PROGRESS; ENV04 REVIEW до live acceptance; PR24 Draft/open, main unchanged.**
Единственный следующий owner шаг — однократный discovery через восстановленный TEST
egress, описанный ниже/в runbook§0.6.16. Setup/billing/binding/setWebhook, включение
api/worker и live A09/A11 выполняются отдельными шагами после его receipt. Успешные
recovery/preflight и implementation CI не повторять. Merge/production/M3 не выданы.
Временный GitHub deploy key `asm-telegram-test-env04` требуется отозвать после
успешного fetch; это отдельный source key, не SSH key входа на VM. Отзыв ещё не подтверждён.


</details>

<details>
<summary>История — независимая приёмка C0 и выдача recovery до owner receipt</summary>

## Текущий статус — C0 accepts recovery/resume; owner step / 2026-10-06

**Независимая приёмка C0 — PASS; C8-M2-ENV04-04/05 CLOSED на указанном implementation.**
Проверку выполнил C0 отдельно от автора C6: source review, CI logs/artifacts и17
дополнительных локальных fault/retry/drift cases. Отдельный новый агент/чат C8 не
запускался; это независимый C0 verdict, не заявка на отдельный C8 execution.
Прежние C8-01/02/03 остаются CLOSED. M2 IN_PROGRESS, ENV04 REVIEW до owner recovery
и live acceptance; PR24 Draft, main не меняется, merge/production/M3 не выполнялись.

Accepted implementation **0b7e24ee425ebb429bf87dfe382cbd3fab883028**, tree
**14a4033b849c736235653a5a85ec9e5112bfe727**. Base/main
**22993f558c5e7e933c65e9c999933bd2e3ab41c4**. CI
[37385698548 attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/37385698548)
SUCCESS: foundation112018306287, browser112018306004, docker29-compatibility112018306249.
Actual checkout всех трёх logs **fdfbe35974fa548b722622132aa0edb3a30c9bf5**;
ordered parents base → accepted implementation, tree равен implementation.
Оба штатных scripts и clean-source gates выполнены; дополнительный Docker29 gate PASS.
581 unit,390 PG/S3,111 frontend,27 browser; на каждом Docker runner6 transport +6
lifecycles. Новый documentation coordination не заменяет этот tested implementation.

C0 самостоятельно скачал оба ZIP11379768145/11379612211: digest совпал с Actions;
в каждом source archive225 blobs/modes/inventory совпали с GitHub tree, tested-commit
совпадает с checkout, worktree-status пуст. Штатный Engine28.0.4/Compose2.38.2;
exact Engine29.8.2/server8af9fe3/Compose5.5.1. Все fresh/recovery/recover-stopped/
recover-missing/legacy-disable/legacy-stop выполнены. Before/after durable receipts
равны целиком,31 tables, actual api/worker DB identity во всех трёх фазах совпадает;
Secure Console session, UNKNOWN/receipt и wire counter1 сохранены. Held timeout180s
не повышен. Fixture sequencing исправлено до создания следующего held baseline.

| Finding | Основание закрытия |
|---|---|
| C8-04 / P2 / E05 | Immutable exact original/disabled dotenv intent и stage receipts; own disable write не меняет архивируемый baseline/hash. Real legacy-disable/legacy-stop interruptions/retries PASS на двух runners. C0 проверил retry после env/callers/remove/stop/pre-receipt, completed retry без recreate и byte-exact before/audit/staged. |
| C8-05 / P2 / E05 | Caller/DB preservation отделена от running relay. Stopped relay проходит строгую identity/config/network проверку; missing требует exact generation/stop intent. Real stopped/missing recovery PASS на двух runners; C0 также проверил explicit schema2 rollback из обоих gaps. Foreign relay/config и прочий drift остаются STOP. |

17 C0 checks:9 legacy interruption/retry variants (отсутствующий/preexisting false
ключ),4 stopped/missing × recover/explicit rollback,4 input/baseline/intent negatives.
Исполнялся неизменённый helper с настоящими private files/locks/atomic writes;
Docker/DB/source boundaries в этих17 checks — substitutes, не local Docker evidence.
Реальная Docker/PG evidence — проверенный Actions run выше. New VM execution нет.

Current operator source **c29aabd36f4e81ee2d4b835bd921fa2de1ae5b14**, schema1,
original deployment-before PRESENT, after/rollback ABSENT по последнему owner receipt.
C0-M2-ENV04-04 operational finding остаётся OPEN до успешного owner recover/preflight.
Следующий шаг: filled checksum-guarded wrapper переводит только clean existing
checkout на accepted implementation и вызывает штатные recover + preflight.
Проверить private inputs/TLS/images/disabled-emptyTG/unrelated runtime и original
before до/после; before не переснимать. Новых app build/migrations/init/reset/down-v,
prepare/deploy/snapshot, manual hosts, global DNS/IPv6/downgrade или автоматического
rollback нет. При interruption продолжать только те же refs и guarded helper;
при unexpected drift STOP. Telegram activation/discovery/setup/webhook/send не входят.

Для source fetch используется прежний отдельный read-only GitHub deploy key, только
если он ещё разрешён или владелец временно вновь разрешит его. После fetch — отозвать.
Это не SSH key входа на VM. Credentials/keys/profile не публиковать. Новых платных
ресурсов нет. Условный CI-resume завершён; успешный implementation CI не повторять.


</details>

<details>
<summary>История — C6 REVIEW до независимой приёмки C0</summary>

## Текущий статус — C6 REVIEW: interruption/retry correction / 2026-10-06

CI37367018261 attempt2 после восстановления Actions реально исполнил exact Docker29:
6 transport, fresh/recovery, recover-stopped/recover-missing и legacy-disable PASS.
Следующий legacy-stop остановился до своего held-state baseline: test controller
ожидал dual-family relay, но предыдущий legacy rollback оставил stopped IPv4-only
container. Узкая коррекция harness перед каждым независимым fixture восстанавливает
только disposable seed relay из fresh model и проверяет оба private endpoints до
создания UNKNOWN/session. Original before/audit предыдущих cases и DB rows не
перезаписываются; sealed-catalog guard,180s и все assertions сохранены.
Это fixture sequencing defect, не runner incident; legacy-stop PASS и полный
final-head CI после коррекции ещё ожидаются в едином PR24 receipt.


**M2 — IN_PROGRESS. M2-ENV-04-TELEGRAM-EGRESS — REVIEW, C6.**
Независимый targeted C8 новой Docker29 mapping/recovery boundary: **CHANGES_REQUESTED**.
Открыты ровно **C8-M2-ENV04-04 и C8-M2-ENV04-05, P2 / E05**; прежние01/02/03
остаются CLOSED. Единственный активный handoff — M2_HANDOFF, bounded task
**M2-ENV-04-RECOVERY-RESUME**. Реализованы exact disable-first intent/stage retry и
attested stopped/missing relay continuation. Runbook§0.6.14 содержит assertions и
готовую процедуру; actual final-head execution — единый PR24 receipt. C8-04/05
не закрываются авторским REVIEW. Owner VM не изменялась; новые команды не выдаются.

Reviewed C6 head **94a402f3cf7c9d5ad9cd5837cd3d91d738fcf684**, tree
**2a1b4952514e3ce6c56207478ed330ab0d507a7a**. Accepted main/base
**22993f558c5e7e933c65e9c999933bd2e3ab41c4** прежний. Tested merge
**cd3e2f7255ec5815385397264c135a75ab850a97**: ordered parents base + reviewed head,
same tree. [CI37358453152](https://github.com/Elefesys/ai-service-manager/actions/runs/37358453152)
SUCCESS: три jobs, оба штатных scripts и clean-source gates;551 unit,390 PG/S3,
111 frontend,27 browser,6+2 transport/E05. Full C6 receipt:
[PR24 comment6001161023](https://github.com/Elefesys/ai-service-manager/pull/24#issuecomment-6001161023).
C0 проверил refs,12 allowed paths и225 source blobs/modes. PR24 Draft/open/not merged.

Native private IPv6/all-callers/flags0 mapping, exact Docker29 reproduction,
fresh lifecycle и выполненные recovery/transport cases подтверждены.
Эти результаты сохраняются; новый отказ относится к невыполненным interruption
boundaries. Для C0-M2-ENV04-04 подтверждено исправление IPv6 mapping; operational finding
остаётся OPEN до закрытия двух E05 findings и приёмки полного owner recovery.

| Finding | Фактическая причина и ограниченная доработка |
|---|---|
| C8-M2-ENV04-04 / P2 / E05 | Schema1 rollback архивирует исходный runtime env, затем сам добавляет enabled=false. При interruption после этой записи или первого recreate повтор останавливается EGRESS_BUNDLE_CHANGED до runtime calls. Нужен guarded retry разрешённого disable-first transition без ослабления остальных hashes и без перезаписи original audit/before. |
| C8-M2-ENV04-05 / P2 / E05 | После schema2 manifest interruption внутри relay recreate может оставить relay stopped/missing. Повтор recover проходит через legacy attestation и безусловный after['telegram-egress']; KeyError/STOP возникает до repair. Такая же предпосылка блокирует legacy rollback при stopped relay и после его stop до receipt. Нужно проверяемое продолжение ожидаемого промежуточного состояния своего relay. |

C8 воспроизвёл actual unchanged Python helper paths с bounded synthetic Docker/DB/
source boundaries; это не новый Docker/VM execution. Real CI проверял SIGKILL после
manifest и успешные command boundaries, а не оба найденных случая. ZIP-byte/all-archive
verification остаётся отдельным C6 receipt; C0/C8 не выдают его за собственную загрузку.
Полное disposition, exact lines и scope correction — runbook§0.6.13.

Сохранить schema1/c29 owner state, original deployment-before, private inputs, images,
HTTPS/emptyTG, DB/S3/Console/UNKNOWN. Не повторять prepare/deploy/snapshot, не стирать
audit/state, не выполнять rollback/activation автоматически. Temporary GitHub key
asm-telegram-test-env04 подлежит отзыву после confirmed fetch; SSH key входа прежний.
После bounded correction — final-head full CI и targeted C8 только04/05/затронутых
инвариантов; затем C0 owner step. Live A09/A11, owner merge и push/main CI впереди.
Production/M3 не выдаются. Coordination меняет только четыре документа; его exact
refs/CI в PR receipt, без SHA-only commit.


</details>

<details>
<summary>История — C6 Docker29 correction REVIEW до targeted C8</summary>

## История — ENV04: Docker29 mapping и partial-deploy recovery / 2026-10-05

**M2 — IN_PROGRESS. M2-ENV-04-TELEGRAM-EGRESS — REVIEW, C6.**
Новое ограниченное поручение **M2-ENV-04-DOCKER29-MAPPING** закрывает наблюдаемую
на owner VM находку **C0-M2-ENV04-04, P2 / E02 и E05**. Это C0 operational finding,
не новый вердикт C8. Прежние C8-M2-ENV04-01/02/03 остаются CLOSED; их exact-source
CI/review evidence сохраняется. Единственный активный handoff — верхний M2_HANDOFF;
новый VM receipt и причина — runbook§0.6.11. Владелец пока не выполняет новые команды.

Repository **Elefesys/ai-service-manager**, PR24 **Draft / OPEN / NOT MERGED**,
branch **c6/m2-telegram-live → main**. Accepted main/base
**22993f558c5e7e933c65e9c999933bd2e3ab41c4** неизменён. Исследованный PR/VM checkout
**c29aabd36f4e81ee2d4b835bd921fa2de1ae5b14**, tree
**2994f5f259321f1a13639107a28dbcac52e1c403**; implementation d57ae07f10cd603910876068da444829b326bdab.
[CI37300041270](https://github.com/Elefesys/ai-service-manager/actions/runs/37300041270)
SUCCESS; tested merge d286d72cf9b6b0ee1089283ba4bbe4aeab230fe8, same tree.
Последующий coordination меняет только четыре документа; его head/tree/CI — PR receipt.
Сохранить всю историю, не создавать SHA-only commit и не обновлять VM вслед за docs.

**Owner evidence:** source fetch/exact checkout и prepare/verify PASS. Deployment
частично выполнен: relay running, api/worker пересозданы с теми же images,
Telegram=false/четыре TG fields пустые. deployment-before.json PRESENT;
deployment-after.json и rollback.json ABSENT. Штатное сравнение original baseline
с actual snapshot PASS: env/process/images/mounts/default gateway, actual SQL DB
identity и unrelated containers сохранены. Диагностика не изменила private files
или runtime. Это не проверка всех business rows или новый Console login.

**Отказ:** у api И worker Compose/HostConfig имеют IPv4 + mapped IPv6, но
/etc/hosts — две IPv4-записи и ни одной mapped. AF_UNSPEC/AF_INET дают relay;
AF_INET6 с исходными flags=0 даёт один посторонний native IPv6. Только отдельная
диагностическая проба AI_V4MAPPED даёт mapped relay — она не заменяет preflight.
Engine29.8.2/API1.56, server commit8af9fe3; Compose5.5.1; Python3.13.15/glibc2.36;
host/container IPv6 не отключён. Exact Engine source подтверждает Unmap() для
extra_hosts перед передачей в sandbox; полные refs и доказательства — §0.6.11.

C6 исправляет воспроизводимый opt-in mapping трёх callers без public/DNS fallback
и готовит guarded helper recovery от этого partial state с неизменным первоначальным
deployment-before. Нельзя просто повторить deploy/snapshot, очистить state, вручную
патчить hosts или заменить AF_INET6 проверку диагностическим AI_V4MAPPED. Actual
Docker29 regression, прежние E01–E06/full CI и targeted C8 по новой boundary — до
возобновления owner deployment. App/source pins, env/HTTPS/TG split, DB/S3/Console,
UNKNOWN/no-resend и отсутствие app build/migrations/reset на VM обязательны.

**C6 correction / REVIEW:** native ULA endpoint того же relay, отдельный internal
IPv6-only bridge с bounded /64 IPAM; flags=0 сохранены. Явный `recover` принимает
только partial schema1/c29aabd36, сохраняет original before и старые generated bytes,
атомарно публикует новую generation и повторяет guards после interruption. Deploy/
snapshot отказываются заменять existing before. Explicit rollback остаётся disable-first.
Фактический старый отказ всех трёх callers воспроизведён до исправления на exact
Engine29.8.2/8af9fe3 + Compose5.5.1: CI37351449973, compatibility111903261317 SUCCESS.
Новая обязательная lane повторяет reproduction и corrected Docker/PG/S3 lifecycle;
оба прежних jobs/scripts/gates неизменны. Exact final head/tree/merge/parents/run/jobs
и результаты находятся в едином C6 receipt PR24, без SHA-only commits. Подробные
assertions и подготовленные recovery/rollback команды — runbook§0.6.12.
CI37355302621 подтвердил native mapping, шесть transport cases и fresh lifecycle
на Docker29 и штатном runner; browser PASS. Следующий E05 case остановился на
empty-DB guard: первый case законно оставляет SEALED billing catalog. Fixture теперь
сохраняет неизменный исходный empty guard для fresh, затем требует exact fingerprint
всех31 таблицы после scoped cleanup и перед recovery. Три созданные catalog rows
сохраняются byte-for-byte; другие domain/auth rows обязаны отсутствовать. Catalog
не удаляется, trigger не отключается, тайм-аут180s и durable assertions прежние.

CI37356534441: foundation111920229766 и browser111920229503 SUCCESS;551 unit,
390 PG/S3,111 frontend,27 browser,6 transport + fresh/recovery E05, оба штатных
scripts/clean gates прошли. Recovery SIGKILL/resume/drift/rollback PASS в157s при180s.
Compatibility остановился на startup старой DNS fixture; она не резервировала static
DNS address от dynamic IPAM. Добавлены reservation/assertion и bounded diagnostics;
исторический stderr не сохранён, точный прежний Docker response не заявляется.
Полный final-head CI после этого изменения — в итоговом PR24 receipt.

Это авторская передача, не C0 acceptance/C8 PASS и не owner deployment.

Temporary GitHub deploy key asm-telegram-test-env04 подлежит отзыву после уже
подтверждённого fetch; напоминание выдано, отдельного owner подтверждения отзыва пока
нет. SSH key входа не менять. Не повторять Console provisioning/secret entry или
temporary getMe. Discovery/setup/webhook/activation/send ещё не выполнены; billing
interval проверить перед первой setup-попыткой, затем сохранять те же IDs/dates.
M2 закрывается только после actual route/live A09/A11, owner merge и отдельного
successful push/main CI. Production/M3 и новый бюджет не выдаются.

</details>

<details>
<summary>История — приёмка code и source access до фактического deployment</summary>

## История — TEST egress code принят; далее owner deployment / 2026-10-05

**M2 — IN_PROGRESS. M2-ENV-04-TELEGRAM-EGRESS — REVIEW: code принят C0/C8,
owner deployment и интеграция ещё не выполнены.** Нового implementation задания C6
нет. Единственный следующий шаг — C0/владелец: временный read-only GitHub source
access, затем точный checkout и accepted disabled deploy/preflight. Верхний
M2_HANDOFF и runbook§0.6.10 — текущие инструкции; прежние findings/задачи ниже — история.

Accepted implementation head **d57ae07f10cd603910876068da444829b326bdab**,
tree **bc8b10fe8be27c237e0b62665068c0ef9e14ece5**. Tested virtual merge
**91720ac87671166e3a066b9301fe29a6762b05fb**: ordered parents accepted base
**22993f558c5e7e933c65e9c999933bd2e3ab41c4** + implementation head; tree совпадает.
[CI37297119410, attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/37297119410)
**SUCCESS**:531 unit,390 PostgreSQL/S3,111 frontend,27 browser,6+1 relay/E05;
оба штатных scripts и clean-source gates. Foundation111720865066 и browser111720864815
checkout exact tested merge. [C6 full receipt](https://github.com/Elefesys/ai-service-manager/pull/24#issuecomment-5992911966).

**C0 ACCEPTED / независимый targeted C8 PASS. Все C8-M2-ENV04-01/02/03 CLOSED.**
Последний review выполнен по01 и изменённым runtime-overlay/baseline/HTTPS/rollback
boundaries, не по всему будущему продукту. C8 независимо сверил26 Git blobs,
оба execution logs и выполнил local substituted boundary checks. HTTPS/empty TG
сохраняются; изменения9 runtime fields, двух operational inputs и runtime.json
отвергаются прежними guards.11 AST boundaries подтверждают сохранение закрытых
02/03 и E02–E04. C0 сверил fresh GitHub refs/девять paths/CI и принял результат.

Real Docker baseline использует прежний двухфайловый recipe до prepare, затем
stage TG без recreate. Exact CLI сохраняет два HTTPS values, disabled/empty TG,
private input bytes и ту же actual БД callers. Secure Console session, UNKNOWN/
receipt, fingerprints31 таблицы и persistent counter1 проходят deploy/rollback.
Guard обходов и ослабления TLS/timeouts/UNKNOWN нет; приложение/root Compose/
workflows/pins/dependencies/migrations неизменны. Zip verification остаётся receipt
C6: C0/C8 ZIP bytes повторно не скачивали. Local C8 substitutes не называются Docker
execution; реальная Docker/PG/S3/TLS проверка исполнена GitHub runner.

Repository **Elefesys/ai-service-manager**, **c6/m2-telegram-live → main**, PR24
остаётся Draft/open/not merged. Main22993f558c5e7e933c65e9c999933bd2e3ab41c4 не менялся.
История/первый coordinatione58c4a1a731ad238ccf9a79e6c478969642cd088 сохранены. Точный
последующий docs-only coordination head/tree/CI — PR receipt, без SHA-only commits.
Для VM C0 выдаёт полный принятый SHA отдельно; документационная версия не считается
уже развёрнутой. Runtime на VM80e51c43e31541940f1ccf18b8281adf1a061748,
tree88ed308b4c56114aa977dcf91204964d9b7348e5; Telegram disabled, private inputs прежние.

Source key ранее отозван в GitHub: разрешён только временный read-only deploy key
для этого repository, без PAT/write access. SSH key входа на VM не заменяется.
Далее guarded exact fetch/checkout с umask022 только для tracked source, preserve
private env/profile/TLS/image IDs/volumes, accepted prepare/verify/deploy/preflight.
По получении source key снова отозвать. Одна operator инструкция за шаг; при
расхождении bounded STOP, без reset/reclone/down-v или ручного исправления secrets.

Не выполнены actual persistent route на VM, discovery/binding/billing/webhook и
Client text+image → Console → manual reply → Client receipt. Owner provisioning,
secret staging и temporary getMe уже PASS, не повторять. До первого setup проверить
актуальность TEST billing interval; после попытки сохранить точные IDs/dates.
ENV04/M2 не объявлены INTEGRATED/VERIFIED; нужны owner evidence, merge владельцем
и отдельный actual main CI. ADR239/LOCAL-TEST и прежний бюджет сохраняются; M3 не выдан.

</details>

<details>
<summary>История — C6 REVIEW перед финальной приёмкой01 / 2026-10-05</summary>

## История — передача C6 до финального targeted review — TEST egress: остаток C8-01 передан на REVIEW / 2026-10-05

**M2 — IN_PROGRESS. M2-ENV-04-TELEGRAM-EGRESS — REVIEW, C6.** Исправлен только
остаток C8-M2-ENV04-01/P2/E05. Закрытые независимым targeted C8 находки02/03
сохраняются; новый targeted C8 по01 и затронутой boundary организует C0. Этот
implementation receipt не является C8 PASS или VERIFIED. PR24 остаётся Draft.

Repository **Elefesys/ai-service-manager**, branch **c6/m2-telegram-live → main**,
[PR24](https://github.com/Elefesys/ai-service-manager/pull/24). Accepted base
**22993f558c5e7e933c65e9c999933bd2e3ab41c4**. Старт correction после C0:
**6296f26f76c944b18a53feaba46a2b975eca247a**, tree
**3e1cbecb95d9220bfcc4ade5fb0907737eb1cedc**, CI37292611679 SUCCESS.
Первый coordinatione58c4a1a731ad238ccf9a79e6c478969642cd088 и вся история сохранены.
Final head/tree/tested merge, ordered parents и результат полного runner CI
публикуются одним receipt в PR24; отдельный SHA-only commit не создаётся.

Причина01 воспроизведена regression: `.env` с PG/S3 credentials, `.env.telegram`
с действующими HTTPS origin/endpoint и staged TG; actual callers уже HTTPS,
disabled/empty TG. Reviewed code отказал EGRESS_RUNNING_ENVIRONMENT_DRIFT.
Теперь prepare читает accepted inputs через Compose config без source/eval,
сохраняет ровно ASM_AUTH_ORIGINS/ASM_STORAGE_ENDPOINT в private runtime.json
вне checkout. API/worker получают эти два значения, staged TG не импортируются.
Hash/re-derivation overlay и прежний полный actual-environment guard обязательны;
неожиданный drift HTTPS/TG/DB/S3 по-прежнему отклоняется. Исходные files не меняются,
кроме прежнего enabled=false при rollback; ручной перенос owner не требуется.

39 targeted unit checks, Ruff и actual Compose config resolution локально PASS.
Локального Docker нет: real lane исполняется обычным GitHub runner. Новый Docker
baseline создаётся по прежнему двухфайловому recipe до generator. Exact CLI
prepare/deploy/preflight/rollback проверяет HTTPS/disabled/empty TG/staged bytes,
actual DB identity, прежние UNKNOWN/receipt/31 table fingerprints/counter1 и ту же
Console session через verified TLS/Secure cookie. Необходимый HTTPS fixture
использует существующий WEB_IMAGE pin, без host ports; шесть E02–E04 cases сохраняют
прежние HTTP TEST defaults и все transport assertions. Полные scripts/clean gates
и source artifact проверяются на итоговом head; результаты — PR receipt/§0.6.9.

Изменены только пять разрешённых code/test paths и четыре текущих документа.
Application, root Compose/workflows, pins/dependencies, migrations, TLS/deadlines,
UNKNOWN/no-resend и закрытые DB/path guards сохраняются. Owner VM/live не тронуты.
Процедура §0.6.9 подготовлена для отдельной выдачи C0 после targeted C8; activation,
discovery/setup/webhook/send, merge, VERIFIED и M3 в эту работу не входят.

</details>

<details>
<summary>История — C0 targeted verdict и выдача остатка01 / 2026-10-05</summary>

## История — решение C0 после targeted C8 — TEST egress: одна доработка после targeted C8 / 2026-10-05

**M2 — IN_PROGRESS. M2-ENV-04-TELEGRAM-EGRESS — IN_PROGRESS, C6.**
Независимый targeted C8 реально выполнен: **CHANGES_REQUESTED** только по остатку
C8-M2-ENV04-01; 02/03 закрыты. Это review готовой коррекции, не повторный plan review.
Единственное текущее поручение — верхний активный M2_HANDOFF; receipt — runbook§0.6.8.
Предыдущие REVIEW/«три fixes» ниже сохранены как история, не текущие инструкции.

Repository **Elefesys/ai-service-manager**, существующий [Draft PR24](https://github.com/Elefesys/ai-service-manager/pull/24),
branch **c6/m2-telegram-live → main**. Accepted base/main
**22993f558c5e7e933c65e9c999933bd2e3ab41c4**, tree
**c30415b48a08dabac6a59f1294843a0bd25ff353**, push/main CI37016012805 SUCCESS.
Первый coordinatione58c4a1a731ad238ccf9a79e6c478969642cd088 и вся история сохранены.
Продолжить от final coordination head в PR receipt/C0 сообщении; его source bytes
тождественны reviewed implementation. Без дополнительного коммита ради собственного SHA.

Проверен implementation head **2536a1aa2b41792fff381c4d222906e2ff9ad23c**,
tree **2efe2c9df60dd9118b24adbfa6e8b76cd98bfebd**. Tested merge
**8bb3f34e2ee122b033102a40eb53b2696a9bb70e** имеет ordered parents
**22993f558c5e7e933c65e9c999933bd2e3ab41c4** + указанный implementation head,
его tree совпадает. [CI37289340867, attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/37289340867)
SUCCESS: оба штатных scripts и clean-source gates, 530 unit, 390 PostgreSQL/S3,
111 frontend, 27 browser и 6+1 relay cases. Foundation job111695793211 и browser
job111695792866 действительно checkout этот tested merge.

| Finding | Targeted C0/C8 disposition |
|---|---|
| C8-M2-ENV04-01 / P2 / E05 | **OPEN, одна оставшаяся доработка.** Staged TG fields больше не входят в disabled runtime, но исключён весь .env.telegram, содержащий также действующие HTTPS ASM_AUTH_ORIGINS и ASM_STORAGE_ENDPOINT. Принятый pre-live recipe сохраняет их именно там; .env из init_local.py содержит только PG/S3 credentials. Поэтому model возвращается к localhost/http defaults, snapshot отказывает EGRESS_RUNNING_ENVIRONMENT_DRIFT до up. |
| C8-M2-ENV04-02 / E05 | **CLOSED на reviewed head.** Реальные API/worker SQL identities совпадают с isolated postgres/asm_local harness до/после exact deploy/preflight/rollback; отдельная asm_test отвергается. UNKNOWN, command receipt, та же HTTP Console session, fingerprints 31 таблицы и wire counter=1 сохранены. |
| C8-M2-ENV04-03 / E01 | **CLOSED на reviewed head.** Canonical destination проверяется до calls/mkdir/write; direct checkout и .. aliases отклоняются без effects. Symlink/.. не скрывается resolve; approved outside path проходит. Owner/mode/no-symlink guards сохранены. |

C0 проверил fresh GitHub metadata, scope и оба job logs; C8 сверил 26 exact blobs,
выполнил targeted source review и локальное воспроизведение: только две non-TG
HTTPS настройки отличаются, TG fields уже корректно пусты, отказ происходит до up.
Это воспроизведение принятой процедуры, не новая проверка private bytes owner .env
или VM execution. ZIP bytes C0/C8 повторно не сверяли; receipt C6 сохраняется отдельно.

Решение C0: сохранить принятые HTTPS origin/endpoint в private runtime model,
изолировать staged TG inputs, оставить строгий drift guard. Условие «только .env»
в первой коррекции было неполным и явно уточняется; private files владелец вручную
не переносит. Закрытые DB/path fixes и E02–E04/TLS/UNKNOWN сохраняются.

VM и live Telegram не менялись: runtime80e51c43e31541940f1ccf18b8281adf1a061748,
tree88ed308b4c56114aa977dcf91204964d9b7348e5, Telegram disabled. Console provisioning,
private inputs и single temporary getMe уже PASS; повторять их не нужно. Owner
deployment, discovery/binding/billing/webhook, Client text+photo → Console → manual
reply → Client receipt ещё не выполнены. После fix/final CI/targeted C8 C0 выдаст
один готовый operator шаг. PR остаётся Draft, merge и VERIFIED не объявляются.
M2 завершается только с real A09/A11, merge владельцем и отдельным actual main CI.
ADR239/LOCAL-TEST границы, запрет reset/down-v и прежний бюджет сохраняются.

</details>

<details>
<summary>История — C6 correction receipt до targeted C8 / 2026-10-05</summary>

## История: передача C6 до targeted C8 — TEST egress: исправления C8 переданы на REVIEW / 2026-10-05

**M2 остаётся IN_PROGRESS.** M1 и код M2.1–M2.4 приняты в прежнем LOCAL/TEST scope;
реальная переписка A09/A11 ещё не завершена. Единственная ближайшая implementation
задача — **M2-ENV-04-TELEGRAM-EGRESS — REVIEW**, C6; исправлены три P2 предыдущего
C0/C8 **CHANGES_REQUESTED**. Это передача на targeted C8, не его PASS.
Это ограниченное устранение подтверждённого сетевого blocker существующего TEST,
не новый Telegram adapter, production VPN или M3.

Repository **Elefesys/ai-service-manager**, существующий [Draft PR24](https://github.com/Elefesys/ai-service-manager/pull/24),
branch **c6/m2-telegram-live → main**. Accepted base/main:
**22993f558c5e7e933c65e9c999933bd2e3ab41c4**, tree
**c30415b48a08dabac6a59f1294843a0bd25ff353**;
[push/main37016012805](https://github.com/Elefesys/ai-service-manager/actions/runs/37016012805)
SUCCESS. Сохранить первый coordination commit
**e58c4a1a731ad238ccf9a79e6c478969642cd088** сохранён. Старт реализации:
**dbfba47a3d92bcee258f5ab490384f496e16a217**, tree
**8a0ac1988f8479f72d882bca53ed53c1ea63c216**, CI37270554509 SUCCESS.
Final head/tree/tested merge и final CI фиксируются в PR receipt без SHA-only commits.
VM checkout и application image остаются от **80e51c43e31541940f1ccf18b8281adf1a061748**,
tree **88ed308b4c56114aa977dcf91204964d9b7348e5**. Документационный head не выдавать
за фактически развёрнутое приложение.

Фактический progress, предоставленный владельцем:

- Console Owner/Workspace/Business созданы, login работает. Независимый Telegram
  Owner ID и Business/Secretary UI connection подготовлены; private config сохранён.
- Прямой VM/container TCP443 до Telegram timeout; поддержка FS471775 сообщила о
  воспроизведении и внешней фильтрации. Точный hop самостоятельно не установлен.
- 2026-10-05 token-free profile probe: verified TLS, HTTP302/CONNECT200/curl0,
  cleanup PASS. Это evidence конкретного тестового маршрута, не ремонта direct egress.
- **2026-10-05 12:50 Asia/Novosibirsk:** исправленная процедура
  **cc799386a922eaca78376a7acc0a2687a8465f2e32a8558643b7de5421174ba1** прошла на VM:
  exact source/runtime-off, fixed relay config, token-free TLS, отказ при выключенном
  relay с тем же hosts mapping, **один actual getMe со строгой bot identity**, unchanged
  application/private inputs, cleanup и SSH_EXIT0. Временные ресурсы удалены.

Предыдущая версия процедуры остановилась до HTTP/getMe: C0 ошибочно вычислил reference
hashes по локальным копиям с лишним trailing LF. Ошибка проверочного artifact исправлена
по canonical Git blobs, без нормализации/ослабления проверки. Targeted C3 review фикса
PASS; exact VM исполнение затем PASS. Это не C8. Полные refs и границы — runbook§0.6.

**Решение C0 по scope:** разрешено подготовить opt-in TEST Compose overlay, приватный
генератор config, отдельный официальный Xray pin и необходимые проверки новой сети;
точный allowlist и критерии E01–E06 — единственный активный M2_HANDOFF. Прежние app,
миграции, grants, storage pins, contracts и защитные assertions сохраняются. API/worker/
operator route должен сохранить TLS, official origin, deadlines и UNKNOWN/no-resend.
Scheduler route не нужен по проверенному текущему коду. ADR239 остаётся принят:
этот временный synthetic TEST путь не разрешает production Client traffic.

Проверен implementation head **3fffdda5d5e3f866cf2f25c30bc9e619091de081**,
tree **6ffff63ac85097ab63e53538213bde9cde70edc6**. Tested merge
**160a9f41de201308e92121fc05f996006af92894** имеет ordered parents
accepted base22993f558c5e7e933c65e9c999933bd2e3ab41c4 + указанный implementation head;
его tree совпадает. [CI37281699500](https://github.com/Elefesys/ai-service-manager/actions/runs/37281699500)
SUCCESS: оба штатных scripts и clean-source gates,526 unit/390 PostgreSQL-S3/
111 frontend/27 browser и6+1 relay cases. Это фактический successful run,
но его E05 fixture не доказывает сохранность БД пересоздаваемых callers.

Независимый scoped C8 реально прочитал готовый diff/CI и выполнил локальные synthetic
reproductions. C0 также воспроизвёл EGRESS_RUNNING_ENVIRONMENT_DRIFT по текущему
VM staged-vs-running состоянию. **Три P2 findings**: C8-M2-ENV04-01 — disabled
deployment не принимает подготовленные отдельно секреты; -02 — E05 проверяет
другую БД; -03 — lexical path guard допускает private state внутрь checkout через .. .
Полный receipt/границы — runbook§0.6.6; один точный fix task — активный handoff.
E02–E04 transport/TLS/media/UNKNOWN evidence сохраняется. VM не менялась; C0 не
выдаёт deployment до fix/final CI и targeted C8. Это существующие E01/E05,
без расширения M2 или пересмотра ADR239. ZIP bytes C0/C8 повторно не сверяли;
отдельная проверка ZIP C6 сохранена как его receipt.

Ограниченная доработка начинается от coordination **7a9eca3d2e1509b029d1ef0ba2f2c0d2d590ce7c**,
tree **1da0e2da06269457e91de1752fe224f93681b8ba**, CI37285033299 SUCCESS; история
сохранена. C8-01: runtime Compose использует текущий `.env`; staged `.env.telegram`
доступен только явно выданному one-shot operator, deploy его не применяет. Rollback
выключает runtime в `.env`, сохраняет остальные bytes и staged inputs целиком.
C8-02: E05 удерживает реальные UNKNOWN/receipt/Console session в fresh isolated
`postgres/asm_local`, общей с пересоздаваемыми api/worker; SQL identity обоих callers,
OID/address/postmaster start и полный fingerprint сверяются до/после exact CLI.
Старая отдельная `asm_test` отвергается identity assertion. C8-03: canonical private
state boundary и symlink spelling проверяются до любых команд/mkdir/write.
Два исходных дефекта воспроизведены failing regressions; локально38 unit cases PASS.
Real Docker E05 и полные final-head scripts/clean gates обязательны; фактические
head/tree/tested SHA, CI и artifact receipts фиксируются в том же PR24 без SHA-only
commits. Procedure/assertions/ограничения — runbook§0.6.7. Старый §0.6.4 исторический.
Новых dependencies/migrations/pins нет; E02–E04 и frozen source bytes сохранены.
Первый correction CI37288745538 прошёл шесть transport cases и остановил E05 setup:
PostgreSQL inet::text вернул host address с /32. Narrow fixture parser теперь принимает
этот фактический формат, требуя private IP и полную host mask; exact SQL identity
comparison сохранён. Это test defect, не повод менять application/тайм-ауты/assertions.

Пока **не выполнены** owner deployment подготовленного route, external connection discovery,
atomic billing/binding, webhook и реальный Client text+photo → Console/private image →
manual reply → Client receipt. ENV04 требует real Docker/PG boundary evidence,
полного CI и независимого scoped C8 до инструкции владельцу по deployment. GetMe
не доказывает Business rights или окно ответа. Не повторять provisioning/secret entry.

После ENV04 приёмки C0 выдаёт следующий один operator шаг и сохраняет exact IDs/dates
при setup recovery. До первого setup проверить актуальность конечного TEST billing
interval; после попытки его молча не менять. M2 VERIFIED — только после оставшихся
live критериев, merge владельцем и отдельного actual main CI. PR24 пока Draft, merge
не выполнять. Старые задания ниже — история.

Host ограничения неизменны: boot auto_delete=true, backup/restore PASS отсутствует,
delete/reset/down-v запрещены. Принятый бюджет4735,81₽/30суток и review2026-11-01 не
являются spending cap. Новые платные ресурсы и production/M3 не выдаются.


</details>

<details>
<summary>История — выдача первых live шагов / 2026-10-02</summary>

## Исторический статус — TEST host интегрирован; live A09/A11 / 2026-10-02

**M2-ENV-03-TEST-HOST — INTEGRATED / VERIFIED в принятом pre-live TEST scope.**
Владелец слил [PR23](https://github.com/Elefesys/ai-service-manager/pull/23), actual
main **22993f558c5e7e933c65e9c999933bd2e3ab41c4**, tree
**c30415b48a08dabac6a59f1294843a0bd25ff353**. Ordered parents:
**80e51c43e31541940f1ccf18b8281adf1a061748** +
**902e9f1d51235f1441ce4378a4d3a909adefea74**. Tree совпадает с принятым PR tree.
[Push/main CI37016012805, attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/37016012805)
**SUCCESS**: оба job checkout actual merge;492 unit/390 PostgreSQL-S3/111 frontend/
27 browser, оба scripts и clean-source gates PASS. Scoped C8-M2-ENV-03-HOST реально
выполнен и PASS до merge; новых bytes для повторного того же review нет.

Единственная следующая задача **M2-LIVE-A09-A11 — IN_PROGRESS**, C6 с участием C3,
ветка **c6/m2-telegram-live → main**, Draft PR receipt содержит точные coordination
head/tree/CI. Accepted task base — actual main22993f558c5e7e933c65e9c999933bd2e3ab41c4.
Сохраняется существующий host checkout/runtime **80e51c43e31541940f1ccf18b8281adf1a061748**,
tree **88ed308b4c56114aa977dcf91204964d9b7348e5**: Git comparison до нового main
показал только три docs. Runtime нельзя ошибочно называть22993f5; fetch/redeploy/
новый deploy key ради docs не нужны. App/pins/CI/assertions/миграции не меняются.

Первый выданный оператору шаг — [runbook §0.5.1](runbooks/M2_TELEGRAM_LOCAL_TEST.md#051-первый-шаг--владелец-console-без-telegram):
однократная сборка существующего telegram-operator target и fresh Console Owner/
Workspace/Business через неизменённый provision_local_auth.py. Скрытый terminal
password; вернуть только три UUID и CONSOLE_OWNER_PROVISIONED_PASS. TG остаётся
false, secrets/billing/binding/webhook/sends пока не создаются. Фактическое исполнение
этого шага ещё не подтверждено; static C6/C0 review не является host или C8 evidence.

Конечный остаток: Console identity/login → независимо подтверждённые Telegram
Owner/bot IDs → private secrets/официальное подключение → discovery и сохранённый
external connection ID → atomic setup/webhook → Client text+photo → Console/private
image → один ручной ответ → фактическое получение Client. Полное ограниченное
поручение — единственный активный M2_HANDOFF; оператор получает шаги последовательно.
UNKNOWN не resend, потерянный setup ACK не означает rollback. C8 назначается по
конкретному новому риску/изменению, не для повторного аудита неизменённых частей.

Host ограничения сохранены: **boot auto_delete=true**, отдельной VM protection нет;
удаление VM удалит DB/files. Текущий synthetic TEST принят с этим явным риском,
без объявления backup/restore PASS и без разрешения delete/reset/down-v. IP protection
отдельно подтверждён. Бюджет4735,81₽/30суток, контроль2026-11-01, не spending cap;
snapshot schedule INACTIVE, прежние snapshots отдельно не проверены. Production
managed DB/storage/restore решения сохраняются. Подробный host receipt — §0.4.9.

**M2 IN_PROGRESS; live A09/A11 ещё не PASS.** M1/M2 code LOCAL/TEST не переделывать;
M3 не выдан. Секреты не присылать в чат/PR. Новых платных ресурсов не требуется.

</details>

## Задачи — актуальная таблица

| ID | Цель | Зависимости | Ведущий | Статус | Evidence / результат | Следующий шаг |
|---|---|---|---|---|---|---|
| M0.ACCESS | Repository и доступ | — | C0 | VERIFIED | PR #1/#2 merged, доступ подтверждён | Проверять refs перед каждой задачей |
| M0.BASELINE | Spec/ADR/baseline/plan | ACCESS | C0 | VERIFIED | 11 канонических оригиналов и IMPL-001 | Не менять канон молча |
| M0.SOURCE | Точный импорт | BASELINE | C0 | VERIFIED | 11/11 SHA-256 и byte comparison | CI проверяет SOURCE_MANIFEST |
| M0.STACK | Зафиксированный стек | BASELINE | C0 | VERIFIED | IMPL-001, locks/digests и CI | Только обоснованные reviewed изменения |
| M0.BACKEND | API/Worker/Scheduler shell | STACK | C0 | VERIFIED | Types/health/env/shutdown tests | Auth — M1.2 |
| M0.FRONTEND | Console/Ops shells | STACK | C0 | VERIFIED | 3 frontend tests/build/reproducibility | Login UI — C5 в M1.2 |
| M0.DB | PostgreSQL/vector/roles/migrations | STACK | C0 | VERIFIED | Real PostgreSQL и migration cycles | 0002 уже реализована в M1.1 |
| M0.LOCAL | Docker/local smoke | BACKEND/FRONTEND/DB/LOCK | C0 | VERIFIED | GitHub Linux/amd64 runner | Пользовательский ПК не проверен |
| M0.TEST | Существенные PostgreSQL tests | DB | C0 | VERIFIED | 7 первоначальных DB cases сохранены | Tenant/auth regression развивается |
| M0.LOCK | Locks/digests/build repeatability | STACK | C0 | VERIFIED | uv/npm locks, image digests, wheel/assets | Bootstrap при обычном checkout не нужен |
| M0.CI | Общий pipeline | LOCAL/LOCK | C0 | VERIFIED | Main runs 34970531911 и 34972872410 | Read-only CI, source/drift gates |
| M0.FIXTURES | Synthetic A–D | STACK | C0 | VERIFIED | UUID/money/modes/environment guards | Не production defaults |
| M0.HANDOFF | Правила, реестр и очередь | BASELINE/STACK | C0 | VERIFIED | AGENTS и M1_HANDOFF | Передача по точному SHA |
| M0.ACCEPT | Приёмка foundation | M0 gates | C0 | VERIFIED | C0 review + exact import + main CI | История M0 сохранена ниже |
| M1.1 | Tenant schema/context/RLS | VERIFIED M0 | C2; C0/C8 review | VERIFIED | PR #3 merged; C8 PASS; main run 35015308300; 89 tests PASS | Auth consumer C1; не весь M1 |
| M1.2 | Auth/session/membership/login UI | Интегрированный M1.1; принятый backend API | C1+C5; C0/C8 review | VERIFIED | PR #8 MERGED; actual main `28c289ce6f77e33676cfa416585cc0e20c0be4e3`; push/main 35368244266 SUCCESS, 246 tests; UI-01/02/04/05 CLOSED | Полная приёмка: docs/reviews/M1_2_C0_ACCEPTANCE.md; не production |
| M1.3 | Local Plan/Subscription/Entitlements/Audit | M1.1 и принятая M1.2 | C1 backend; C2 DB; C5 UI; C0/C8 review | VERIFIED | DB/API/UI приняты; PR #15 + документы PR #16 в main; push/main 35513585580 SUCCESS, 415 cases; итоговый receipt | Закрыто в R4 LOCAL/TEST scope; сохранять принятые механизмы |
| M2.1 | Normalized channel events и durable Inbox/Outbox/Jobs | VERIFIED M1; принятый контракт M2.1 | C3+C2; C0/C8 review | VERIFIED | PR #18 MERGED; actual main d3c849d4792f7af60f43eea0f0551659ee3cee5d; push/main 35596593891 SUCCESS; C8 PASS | Сохранять принятый kernel при additive Telegram extension |
| M2.1-KERNEL | Controlled event → Message → owner command → durable send/recovery | M2_CONTRACT §§1–8 | C3; C2 DB/migration | VERIFIED | 0005→0004; post-merge C0 acceptance; 259 PostgreSQL и 15 прежних browser PASS | Сохранять SEND UNKNOWN/worker/RLS/Audit при расширениях |
| M2.2 | Private ObjectStorage/FileObject и авторизация изображений | Принятый actual main M2.1 | C6+C3; C2 DB/migration; C0/C8 review | VERIFIED | PR #19 MERGED; actual main a321bdd58856fb41bccb5749b4212349832e623c; push/main 35611528733 SUCCESS; C8 PASS | Принято controlled LOCAL/TEST; настоящий provider/API — M2.3 |
| M2.2-PRIVATE-IMAGES | Image reference → private file → owner signed GET | M2_CONTRACT §9 | C6; C3 media/fix; C2 migration | VERIFIED | 0006→0005; 305 PostgreSQL/S3; privacy/recovery/late-PUT/WebP guards; C8-M2.2-01 CLOSED; post-merge receipt | Сохранить private grant/fencing/cleanup; не объявлять весь M2 готовым |
| M2.3 | Telegram adapter, test connection, capabilities, UNKNOWN и owner API | VERIFIED M2.1/M2.2 | C3; C1/C2/C6; C0/C8 | INTEGRATED | PR #20 merged, main ffc437f125aa6af4dcf1c61a035a0d5df517e062; push/main 35649907678 SUCCESS; code/API VERIFIED LOCAL/TEST | Code/UI уже интегрированы; фактический live A09/A11 остаётся отдельным gate в M2-LIVE-A09-A11 |
| M2.3-TELEGRAM-API | Official Telegram → durable kernel/private images → five owner API routes | M2_CONTRACT §10 | C3; C2/C1/C6; C0/C8 | VERIFIED | Accepted main ffc437f125aa6af4dcf1c61a035a0d5df517e062; code/API LOCAL/TEST, C8-M2.3-01 CLOSED; actual main CI SUCCESS | Сохранять API/0007/time guards/UNKNOWN; live evidence отдельно |
| M2.4 | Console Inbox, manual reply и E2E | Интегрированный API M2.3 + main CI | C5; C3/C6; C0/C8 | INTEGRATED | PR21 merged; main96d9f09dd16d8b6ab019ac76a9c72ce910d81191; push/main35706123814 SUCCESS; code/UI VERIFIED LOCAL/TEST | Реальный A11 остаётся внешним gate M2-LIVE-A09-A11 |
| M2.4-CONSOLE | Owner panel + private image + exact manual intention/recovery + browser | M2_CONTRACT §§10–11 | C5; C3/C6 TEST harness; C0/C8 | VERIFIED | Actual main96d9f09dd16d8b6ab019ac76a9c72ce910d81191, separate main CI SUCCESS; C8-M2.4-01/02/03 CLOSED, code/UI LOCAL/TEST | Сохранять принятые механизмы; это не live Telegram acceptance |
| M2-LIVE-A09-A11 | Реальная ручная Telegram переписка | Accepted base22993f5; VERIFIED TEST host; ENV04 | C6/C3; C0 acceptance | IN_PROGRESS | Console/secret staging и actual single getMe через temporary relay PASS2026-10-05; runtime disabled; discovery/binding/webhook/переписка ещё не исполнены | Сначала M2-ENV-04, затем последовательные operator шаги; не повторять provisioning |
| M2-ENV-01-REGISTRY | Восстановить storage provisioning и полный CI | M2.4; pull failure PR22 | C6; C0/C8 | VERIFIED | PR22 merged80e51c4; scoped C8 PASS; отдельный push/main36825583134 SUCCESS, оба scripts/source gates и реальные PG/S3/browser | Сохранять проверенные GHCR pins; registry blocker CLOSED |
| M2-ENV-02-STORAGE-IMAGES | Два exact official binary в project-owned images | Решение C0 о новой упаковке | C6; C0/C8 | VERIFIED | Build36734267078; anonymous full OCI bytes; scoped C8; final PR36824246755 и actual main36825583134 SUCCESS | Не пересобирать и не менять visibility/pins без причины |
| M2-ENV-03-TEST-HOST | Один TEST host/.com DNS/HTTPS до Telegram connection | Actual main80e51c4 + host evidence | C6; C0; independent C8 | VERIFIED | PR23 merged22993f5; main37016012805 SUCCESS; C8-HOST PASS; operator host/HTTPS/private403/renewal receipt; известные TEST ограничения сохранены | Закрыто только pre-live host; продолжить M2-LIVE-A09-A11 |
| M2-ENV-04-TELEGRAM-EGRESS | Opt-in постоянный synthetic TEST route для Telegram callers | ENV03; prior C8-01–03 CLOSED; actual partial VM deployment | C6: M2-ENV-04-RECOVERY-RESUME | REVIEW | C8-04/05 P2/E05: disable-first retry и stopped/missing relay interruption; mapping/CI evidence сохранено, runbook§0.6.13 | Bounded correction → final-head three-job CI → targeted C8 → отдельный C0 owner step; live A09/A11/merge/main CI впереди |

Таблица M0 перечисляет фактического исполнителя C0, а не подразумевает отдельно запущенных C1–C8. Review M0 был C0 self/second-pass; M1.1 имеет отдельные отчёты C8. Назначения областей остаются в AGENTS/Implementation Plan.

## История — прежние решения и evidence

Всё ниже — записи прежних snapshots. Их статусы и команды не переопределяют
текущий блок, таблицу выше и M2_HANDOFF. Не выполнять старые поручения повторно.


<details>
<summary>История — host receipt до merge PR23 / 2026-10-02</summary>

## Исторический статус — TEST host исполнен, приёмка PR #23 / 2026-10-02

**M2-ENV-03-TEST-HOST — REVIEW.** Владелец фактически подготовил один принятый
Yandex TEST host, DNS, trusted HTTPS и renewal; Telegram остаётся выключенным без
TG secrets. C0 проверил его очищенные выводы и screenshots. Это operator evidence,
не заявление о прямом SSH/cloud доступе агента. Полный receipt, границы и исправления
процедуры — [runbook §0.4.9](runbooks/M2_TELEGRAM_LOCAL_TEST.md#049-фактическое-исполнение-и-решения-c0--2026-10-02).

Единственный [PR #23](https://github.com/Elefesys/ai-service-manager/pull/23), ветка
**c6/m2-test-host → main**; сохранён первый coordination
**1f42a617ed64bc6fd4dd573cd5c721d22a7bf256**. Accepted main/runtime
**80e51c43e31541940f1ccf18b8281adf1a061748**, tree
**88ed308b4c56114aa977dcf91204964d9b7348e5**; source на VM повторно clean после renewal.
[Push/main CI36825583134](https://github.com/Elefesys/ai-service-manager/actions/runs/36825583134)
SUCCESS на принятом runtime. M2-ENV-01/02 закрыты; public GHCR refs сохранены.
PR23 меняет только этот реестр, активный M2_HANDOFF и прежний TEST runbook.
App/Compose/pins/workflows/tests/contracts/миграции0001–0007 не меняются.
Итоговый C8 и CI **последнего** documentation head записываются в PR receipt;
до их PASS PR остаётся Draft, merge самостоятельно не выполнять.

Фактические результаты: migrate/storage-init exit0, private bootstrap PASS,
все семь сервисов running/OOM=false, TG-disabled webhook503/no-store, unknown webhook404;
HTTPS health200, точные SAN/доверенная цепочка/unknown-SNI rejection, anonymous bucket403;
Certbot dry-run/deploy reload и повторный HTTPS PASS. Из сети владельца доступны22/443,
5432/8000/8080/9000/9001 недоступны; sole SG разрешает22 только31.135.48.89/32.
Browser login page виден с trusted TLS. Authenticated Console, signed image и live
Telegram этим **не проверены**; deny22 с другого IP отдельно не исполнялся.

Явное решение C0: у существующей VM **boot auto_delete=true**, защиты удаления
отдельной Compute Instance в проверенных интерфейсах нет. Прежние инструкции C0/C6
об этих переключателях были ошибочны. Безопасного изменения boot flag на месте не
подтверждено; пересоздавать рабочий TEST host ради этого нельзя. Для данного
синтетического TEST это известное ограничение, не disk-protection PASS и не backup.
При удалении VM её DB/files потеряются; никакое удаление VM/диска/volumes сейчас не
разрешено. Будущая замена требует отдельного плана сохранения и сверки durable state;
после потери state не включать sends до reconciliation. IP deletion protection
подтверждён отдельно. Production managed storage/backup/restore решения не изменены.

VM создана **2026-10-02T04:57:26Z**, one standard-v3/2vCPU100%/8GiB/60GiB network-ssd,
ru-central1-a, Ubuntu24.04 amd64, static89.169.141.53. Оценка в Console
**4735,81 ₽/30 суток**, ранее принятый бюджет. Контроль дальнейших расходов —
**2026-11-01**; это дата решения, не настроенный spending cap или auto-delete.
IP зарезервирован раньше VM; фактический счёт может отличаться от оценки30суток.
Snapshot schedule INACTIVE по owner receipt; наличие/стоимость прежних snapshots
отдельно не проверены. Платные дополнения не подключались в этом продолжении.

**Весь M2 IN_PROGRESS.** Инфраструктурная причина отсутствия DNS/TLS устранена,
но live A09/A11 ещё **BLOCKED приёмкой/интеграцией host и неисполненным подключением**.
Конечный остаток: C8/final-head CI PR23 → обычный merge владельцем → actual main CI
→ одно ограниченное C3/C6 live поручение → Client text+image → Owner Console/private
image → manual reply → подтверждение Client. Сейчас TG secrets, Owner/billing,
binding/setWebhook/sends не создавать. M1/M2.1–M2.4 code не переделывать; M3 не выдан.

</details>

<details>
<summary>История — подготовленная процедура до исполнения host / 2026-10-01</summary>

## Исторический статус — PR #22 интегрирован; следующий шаг C6 TEST host / 2026-10-01

**M2-ENV-01-REGISTRY и M2-ENV-02-STORAGE-IMAGES — VERIFIED после интеграции.**
Пользователь слил [PR #22](https://github.com/Elefesys/ai-service-manager/pull/22)
обычным merge commit **80e51c43e31541940f1ccf18b8281adf1a061748**,
tree **88ed308b4c56114aa977dcf91204964d9b7348e5**. Ordered parents:
**96d9f09dd16d8b6ab019ac76a9c72ce910d81191** +
**925952086b8ec83f2648b84094f546ec458cfde4**. Tree совпадает с принятым final PR tree.
[Отдельный push/main CI36825583134, attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/36825583134)
**SUCCESS** на этом actual merge: foundation110250425002 и browser110250424676
checkout именно 80e51c4; 492 unit,390 PostgreSQL/S3,111 frontend,27 browser PASS.
Оба штатных scripts, clean-source gates, canonical/migrations/contracts/
reproducibility/HTTP smoke PASS. Независимый scoped C8 packaging/pins уже PASS;
actual merge не меняет проверенные bytes и не требует повторного того же review.
Public GHCR refs и vendor releases сохранены; недоступные Quay artifacts не возвращать.

**Следующая единственная задача — M2-ENV-03-TEST-HOST, C6, IN_PROGRESS (подготовка).**
Repository Elefesys/ai-service-manager, отдельная ветка **c6/m2-test-host → main**,
accepted base — actual main **80e51c43e31541940f1ccf18b8281adf1a061748**.
Точный coordination head и Draft PR указываются в PR receipt, без SHA-only commits.
Scope: один ранее согласованный Yandex RU TEST host, SSH/network, два .com DNS имени,
бесплатный TLS/renewal и готовность существующего Compose при **Telegram disabled**.
Разрешены только TASK_REGISTER, активный M2_HANDOFF и существующий TEST runbook;
cloud/host настройки исполняются по точной процедуре C6, когда есть доступ владельца.
App/Compose/pins/workflows/tests/миграции не меняются. Полное поручение и критерии —
в единственном [активном handoff](tasks/M2_HANDOFF.md); команды — в одном
[runbook](runbooks/M2_TELEGRAM_LOCAL_TEST.md). Это продолжение подготовки A09/A11,
не новая продуктовая часть или production rollout.

Public DNS проверен 2026-10-01 через Google DNS-over-HTTPS: .com NS — четыре Timeweb
servers; A для console.telegram-test.clientmanagerai.com и
files.telegram-test.clientmanagerai.com ещё NXDOMAIN. .ru NS — NXDOMAIN у этого
resolver; это не вывод о внутреннем статусе ЕСИА/регистратора. Для .com smoke ждать
.ru не нужно. **2026-10-01 владелец подтвердил: billing активен, каталог
asm-telegram-test создан.** Это owner receipt; агент не входил в его аккаунт.
VM/DNS records/TLS/SSH пока не созданы и не проверены. C6 подготовил единый порядок
настройки в runbook §0.4: локальный SSH key → ограниченная сеть/одна VM → точный
source → DNS/TLS → pre-live readiness. Публичный IP VM и результаты возвращаются после
фактического исполнения; ключи/токены и платёжные данные в чат и PR не передавать.

**C8-M2-ENV-03-PROCEDURE — независимый scoped PASS** для точных команд runbook;
C0 принял ограниченные исправления environment precedence и HTTPS/TLS probes.
11 Bash blocks/hook и 6 Python heredocs syntax PASS, PowerShell static review.
Actual Yandex/Windows/VM/DNS/TLS execution не заявляется; процедура не закрывает
приёмку host или живой A09/A11. Hash/scope — активный handoff; итоговый CI — PR receipt.

Бюджет **4735,81 ₽/30 суток runtime** сохранён; cloud rates перепроверены 2026-10-01.
Одна VM standard-v3/2vCPU100%/8GiB/60GiB network-ssd/staticIPv4, ru-central1-a,
Ubuntu24.04 amd64. Покупка доменов повторно не требуется. Bot/Owner/Client и два
Telegram секрета уже подготовлены. TG включается только следующим live шагом после
приёмки стенда; внешние отправки сейчас не выполнялись.

Весь **M2 IN_PROGRESS**; live A09/A11 **BLOCKED внешним runtime/DNS/TLS**.
M1 и M2.1–M2.4 code LOCAL/TEST не выполнять заново; M3 не выдан. Конечный остаток:
готовый TEST host → C3/C6 connection/rights → реальный Client text+photo → правильный
Workspace/Owner Console/private image → ручной ответ → подтверждённое получение Client.

</details>

<details>
<summary>История — приёмка PR #22 до actual merge / 2026-10-01</summary>

## Исторический статус — storage registry восстановлен в PR; приёмка до merge / 2026-10-01

**M2-ENV-01-REGISTRY и M2-ENV-02-STORAGE-IMAGES — REVIEW, приняты C0 и независимым
scoped C8 в LOCAL/TEST scope.** [обычный CI 36823298856, attempt 1](https://github.com/Elefesys/ai-service-manager/actions/runs/36823298856) SUCCESS после переключения двух storage pins:
492 unit, 390 PostgreSQL/S3, 111 frontend, 27 browser; оба штатных scripts и оба
clean-source gates PASS. Это результат ветки PR; интеграция в main ещё впереди.
Весь **M2 IN_PROGRESS**. M2.4 code/UI VERIFIED только LOCAL/TEST; live A09/A11
**BLOCKED: runtime/DNS/TLS**. M3 не выдан; M1 и M2.1–M2.4 повторно не выполнять.

Единственный [PR #22](https://github.com/Elefesys/ai-service-manager/pull/22), ветка **c6/m2-live-smoke → main**. Actual accepted main остаётся
**96d9f09dd16d8b6ab019ac76a9c72ce910d81191**, tree
**28de72ca6737cbe18bb4856a1636f70fae1131ee**; исторический push/main CI35706123814
SUCCESS. Первый coordination **914e2894f98330d62e1cc57ca5da5c62662d6960** сохранён.
Проверенный implementation head **809d44c77b45d86b54750969db5b4a3ec411e0e3**, tree **42a17e82cae204a1f4a8d3f3bc3dcd798fc03cc8**.
Последующее согласованное изменение только трёх документов фиксирует эту приёмку.
Exact final head/tree/tested checkout и CI после последнего изменения — в receipt
PR #22. **Merge допускается только при SUCCESS CI именно актуального head.**
SHA собственного документационного коммита в документах не дублируется.

Владелец открыл два packages Public 2026-10-01. C6 полностью скачал manifest,
config и все layers без пользовательских credentials/cache: 95 747 170 bytes,
exact hashes/sizes/diffIDs и семь добавленных файлов каждого образа совпали с
подписанными vendor inputs и build/publish receipt. C0 и C8 независимо пересчитали
сохранённые bytes. Это anonymous OCI download; реальный Docker pull/runtime
подтверждён отдельно обычным CI на свежих hosted runners. C0 явно согласовал такой
порядок из-за отсутствия локального Docker; обязательный runtime gate сохранён.
Receipt SHA-256 **07992f7085ad9826503870ed0984ad469ebbe9d761fb13134ae553f5c1eba211**.

Образы из build source **f74c240febd963c79408e80600c29d7739e08867** не пересобирались:
MinIO RELEASE.2025-09-07T16-13-09Z и mc RELEASE.2025-02-15T10-36-16Z сохранены.
Новые OCI artifacts явно приняты вместо недоступных старых Quay artifacts;
byte identity со старыми images не заявляется. Изменены только девять разрешённых
paths: четыре packaging файла, две storage refs/pins и три документа. Приложение,
миграции 0001–0007, основной CI, Compose/bootstrap, tests/assertions и прочие pins
сохранены. Состав, exact refs и concrete assertions — в единственном активном
[M2_HANDOFF](tasks/M2_HANDOFF.md) и [runbook §0.3](runbooks/M2_TELEGRAM_LOCAL_TEST.md#03-принятые-storage-artifacts-и-воспроизведение--2026-10-01).

Следующий шаг: пользователь выполняет **обычный merge commit PR #22** после
подтверждения C0 final-head CI; C0 проверяет actual merge и отдельный push/main CI.
Затем выдаётся ограниченное продолжение M2-LIVE-A09-A11: принятый Yandex RU TEST host,
**console.telegram-test.clientmanagerai.com** и **files.telegram-test.clientmanagerai.com**,
DNS/TLS и Client text+photo → Console/private image → manual reply → получение Client.
Бюджет **4735,81 ₽/30 суток runtime** и **1760 ₽ за первый год пары доменов** принят;
платная VM ещё не создана. .com зарегистрирован по сообщению владельца/Timeweb,
.ru ждёт проверки администратора; публичная DNS/TLS-готовность пока не проверена.
.ru остаётся предпочтительным будущим основным доменом. Bot/Owner/Client и два
Telegram секрета подготовлены; повторный ввод в чат/PR не нужен.

</details>

<details>
<summary>История — private artifacts и public access gate до 2026-10-01</summary>

## Исторический статус — private storage artifacts готовы; public access gate / 2026-09-30

**M2.4-CONSOLE INTEGRATED / VERIFIED только в LOCAL/TEST code/UI scope.**
M2.4 — INTEGRATED с оставшимся live E2E; M2.3 live-проверка также не закрыта.
Весь M2 **IN_PROGRESS**. A09/A11 внешнего Telegram **BLOCKED: runtime/DNS/TLS**.
M3 не выдан; M1 и принятые M2.1–M2.3 code/API receipts сохранены.

[PR #21](https://github.com/Elefesys/ai-service-manager/pull/21) фактически merged.
Actual main / base следующей задачи **96d9f09dd16d8b6ab019ac76a9c72ce910d81191**,
tree **28de72ca6737cbe18bb4856a1636f70fae1131ee**. Ordered parents:
**ffc437f125aa6af4dcf1c61a035a0d5df517e062** +
**770e7db905732b3ed2a25a1d9a2c31bcd89a161b**; tree равен принятому final PR tree.
Первый coordination сохранён. C8-M2.4-01/02/03 CLOSED, независимый scoped/targeted
PASS из pre-merge receipt относится к тем же implementation bytes.

Отдельный [push/main CI35706123814, attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/35706123814)
**SUCCESS**: foundation106675369660 и browser106675369293. C0 прочитал оба checkout
logs: исполнен именно actual merge SHA выше, не виртуальный PR merge.
**492 unit,390 PostgreSQL/S3,111 frontend,27 browser PASS**; оба штатных scripts и
clean-source gates, canonical/migrations/contracts/reproducibility/smoke PASS.
Все213 исходных blobs/modes соответствуют принятому дереву; ZIP bytes не проверены.

Ближайшая выданная задача — **M2-ENV-02-STORAGE-IMAGES**, C6; приёмка C0 и новый
scoped C8. Статус **IN_PROGRESS**. Это ограниченная упаковка exact official MinIO/mc
binaries для устранения **M2-ENV-01-REGISTRY**, который пока **BLOCKED**.
Существующие **c6/m2-live-smoke / Draft PR #22** продолжаются; первый coordination
**914e2894f98330d62e1cc57ca5da5c62662d6960** и вся история сохраняются.
Один активный [M2_HANDOFF](tasks/M2_HANDOFF.md) содержит точный scope девяти paths.

**Решение C0 2026-09-30:** диагностика C6 принята. Прежнее условие восстановления
только identical OCI bytes явно заменено разрешением новой упаковки двух exact
release binaries; MinIO/mc releases и application contracts сохраняются. C0 сверил
binary hashes/sizes с official release API; полный download/hash — evidence C6.
Новые OCI bytes не объявляются идентичными недоступным старым; их приёмка новая.
Два Dockerfile, input lock и отдельный build/verify/publish workflow разрешены.
Основной CI/Compose/bootstrap/application/tests неизменны, исключение для lock —
только две storage refs/pins. Новая упаковка реализована и проверена на runner;
C0/C8 acceptance и anonymous public pull/final CI ещё не завершены.

C0 проверил [final CI C6 36717840363, attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/36717840363):
оба jobs FAILURE при MinIO pull; checkout **349b84b9a942d21e0d4db92f84b2cd2e15d21b20**,
ordered parents accepted main + **6159a64cfb08c853dac4ff51c415e32c083e735f**,
tree **bf1ae81a65c7b1695a6f413f92a2c0cd49399593** совпадает с head tree.
Canonical/frontend111/Compose PASS; PostgreSQL/S3/browser/UNKNOWN не исполнились;
оба clean-source gates SKIPPED. Полный CI не восстановлен. Quay/Hub anonymous grant
отсутствует, mirror404 — evidence C6; policy причина не установлена. История
диагностики и исходные hashes/refs сохранены свёрнуто в handoff.

**Результат C6:** [Storage CI36734267078, attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/36734267078)
SUCCESS; tested source **f74c240febd963c79408e80600c29d7739e08867**, tree
**3e742d07440bcd2e4516922d5698ed1aee735db0**. Две независимые no-cache сборки,
полные binary hashes/minisig/tamper negative, config/layers/полные archives,
in-image hashes/CA/shell/private policy/volume restart PASS. На новых local images
неизменный ci.sh: **492 unit,390 real PostgreSQL/S3,111 frontend PASS** и source
gate PASS. Browser/оба обычных gates и anonymous pull пока не подтверждены.

Оба final packages опубликованы **private**:
[asm-minio](https://github.com/users/Elefesys/packages/container/package/asm-minio),
ID15482993, manifest sha256:c6c3b418f4b7bbea2f07c4095fc6e59d38ed538a33486f19bb9450a63a6a2efa;
[asm-mc](https://github.com/users/Elefesys/packages/container/package/asm-mc),
ID15484077, manifest sha256:4da81d17279b9fcdaeee8967c0de4f5d9c7fd589f8022b66e2766b9ac4fe5ce4.
Exact inputs/config/archive/registry binding, receipt ZIP hashes и конкретные
assertions приведены в активном handoff. Только publish job имеет временный
GITHUB_TOKEN packages:write; private source/app/docs/env/secrets в images не входят.
Publisher учитывает фактический API: repository metadata отсутствует; identity
закреплена проверенными package IDs, exact name/type/owner и source label.
Это исправление нового guard, а не основание требовать PAT/Connect repository.

**Следующий внешний шаг:** C0 проверяет состав и организует владельцу public
visibility двух готовых packages; private repository не открывать. C6 эту операцию
не выполнял. До fresh anonymous pull storage pins/refs сохранены без изменений.
Обычный CI36734280555 на том же source остаётся FAILURE на старом Quay unauthorized;
PG/S3/browser в нём не дошли до исполнения, оба gates SKIPPED. Полный registry
recovery не объявлен. Семь разрешённых paths изменены; остальные inputs и assertions
сохранены. Final documentation head/tree ведутся в PR22 receipt без SHA-only commit.

Конечный gate: оба public immutable refs скачаны без credentials/cache, прежние
scripts и source gates полностью SUCCESS на итоговом head, реальные S3/PG/browser
и UNKNOWN/no-resend исполнены, новый scoped C8 фактически выполнен. До этого
PR Draft, merge запрещён. Head/tree/CI coordination ведутся в PR receipt; не создавать
коммит только ради SHA предыдущего документационного коммита.

**Решение владельца 2026-09-30:** внешний smoke проводить на **.com**, когда его
работоспособность подтверждена. Плановые адреса:
`console.telegram-test.clientmanagerai.com` и `files.telegram-test.clientmanagerai.com`.
Это явное изменение прежнего плана smoke на .ru; .ru остаётся предпочтительным
основным доменом будущего продукта. Вторую Console, общий cookie domain или второй
регион не вводим. Перенос на .ru после smoke не выполняется автоматически.

По сообщению владельца и процитированному ответу Timeweb: **clientmanagerai.com
зарегистрирован, NS Timeweb установлены**; публичная DNS/HTTPS-работоспособность C0
не проверена. **clientmanagerai.ru ожидает проверки администратора/ЕСИА**. Это
сообщённый статус провайдера, не independent registry/DNS evidence. Личные данные,
логины, переписка с паспортными данными и secrets в репозиторий не переносятся.
Повторная регистрация/покупка пары не требуется; владелец продолжает существующий тикет.

Бюджет и Yandex RU test host приняты: ориентир **4735,81 ₽/30 суток runtime**,
**1760 ₽ первый год пары**, итого **6495,81 ₽**, по расчёту/корзине 24–27 сентября.
Точные условия сохранены в [runbook §0.1](runbooks/M2_TELEGRAM_LOCAL_TEST.md#01-предложение-стенда-с-нуля--2026-09-24).
Повторного согласования того же бюджета не нужно. **До восстановления CI платную VM
не создавать.** Текущая задача C6 не включает ресурсы/аккаунты/DNS/TLS/webhook/live sends.
Bot/Owner/Client и два Telegram секрета уже подготовлены. LOCAL Compose/MinIO/asm_local
и принятый production managed PostgreSQL/private storage ADR сохраняются.

Live DoD: Client text+photo → правильный Workspace/Owner Console/private image →
ручной ответ → реальное получение Client, плюс фактические connection/rights A09.
CONTROLLED и SENT это не заменяют. Реальных Telegram sends или настройки внешней
инфраструктуры в данном coordination update не выполнялось.

</details>

## История — M2.4-CONSOLE принята C0/C8; ожидает merge / 2026-09-22

**M2.4-CONSOLE и M2.4 остаются REVIEW до пользовательского merge и отдельного
push/main CI. C0 и независимый scoped C8 приняли исправленный LOCAL/TEST code/UI.
Весь M2 IN_PROGRESS; live A09/A11 BLOCKED внешними runtime/DNS/TLS. M3 не выдан.**

Единственный PR — [#21](https://github.com/Elefesys/ai-service-manager/pull/21),
ветка **c5/m2-4-console**. Accepted base/main
**ffc437f125aa6af4dcf1c61a035a0d5df517e062** и первый coordination
**76d44a7e0559f470b3de07c97a4b61581e7e00a8** сохранены. M1 и принятые M2.1–M2.3
LOCAL/TEST receipts не отменены.

C0 проверил C5 head **1323648d4cd889bc35dcfcf9291fb918412c8d86**, его213 Git blobs/modes,
ordered merge parents/tree и оба job logs CI35695869235. Реальный независимый C8
проверил recovery/isolation, strict consumer/private images и TEST harness/evidence.
Три P2 замечания исправлены в этом же PR; targeted C8 **PASS / CLOSED**:

- **C8-M2.4-01:** pagination во время pending POST больше не поглощает fresh GET
  после202; только чтение, начатое с подтверждённым intent, завершает recovery.
- **C8-M2.4-02:** live OWNER denial из любой owner-панели скрывает обе панели и
  private grant до session recovery; frozen body/key и late-response guards сохранены.
- **C8-M2.4-03:** private image browser checks используют безопасные boolean/number
  probes; signed URL не включается в failure diagnostics, visibility/width/headers
  assertions сохранены.

Исправленный implementation head **842b9ee3300fcea06fbb1394c13a01faae21493b**, parent
**1323648d4cd889bc35dcfcf9291fb918412c8d86**, tree
**f1dd4f5c9442febd192f3a81061634117aa3d7fe**.
[Полный CI35703839157](https://github.com/Elefesys/ai-service-manager/actions/runs/35703839157):
SUCCESS:492 unit,390 PostgreSQL/S3,111 frontend,27 browser; оба штатных scripts и clean-source gates, canonical/migrations/contracts/reproducibility/smoke PASS. Tested merge **17713ebd43c69273f12ee2961fed8c1d8dd79c6b**,
parents accepted base + implementation, equal tree. Локально typecheck и111 frontend
PASS; C8 независимо выполнил11 targeted component и7 privacy failure-path probes.
PG/S3/browser execution — GitHub runner; ZIP bytes отдельно не проверены.

C0 явно разрешил дополнительный **frontend/src/BillingPanel.tsx** только для callback
общего OWNER denial. Всего24 changed paths относительно base. Backend/API, migrations
0001–0007, grants/R4/tenancy/OpenAPI/base Compose/workflows/locks/pins/canonical sources
не изменены. Прежние15 M1 browser journeys и их исходные файлы сохранены.

Этот единый acceptance update согласует register, active [M2_HANDOFF](tasks/M2_HANDOFF.md)
и [M2_CONTRACT §11.9](tasks/M2_CONTRACT.md#119-c0c8--ограниченная-коррекция-и-приёмка).
**Окончательный docs head/tree/tested SHA и его полный CI указываются в верхнем PR
receipt после исполнения.** Коммит только ради записи SHA этого документа не нужен.
Ready/merge допустимы после SUCCESS именно последнего head; C0 самостоятельно не сливает.

Осталось: пользователь делает обычный merge commit PR21; C0 проверяет actual merge/main
CI и фиксирует только code/UI LOCAL/TEST. Затем разрешённый live A09/A11 по готовому
runbook: Client text+photo → Owner Console/private image → manual reply → Client receipt.
Bot/Owner/Client и секреты готовы, ещё нужны Linux/Docker host, два DNS имени и TLS.
Секреты вводятся непосредственно в private runtime env/secret store; расходов/внешних
sends не было. CONTROLLED и SENT не доказывают live Client receipt и завершение M2.

## История — передача C5 M2.4-CONSOLE REVIEW в Draft PR #21 / 2026-09-22

**M1.1–M1.3 и принятый M2.1–M2.3 code/API сохраняют VERIFIED LOCAL/TEST receipts.
M2.4-CONSOLE и M2.4 REVIEW; весь M2 IN_PROGRESS. Live A09/A11 BLOCKED внешними
runtime/DNS/TLS. M3 не выдан. C5 не объявляет UI или M2 VERIFIED.**

Accepted main/base **ffc437f125aa6af4dcf1c61a035a0d5df517e062**, tree
**0ed75735d6c9d9b7d35fac13dbfb6cc3b6ede814**: PR #20 merged; отдельный
[push/main CI35649907678](https://github.com/Elefesys/ai-service-manager/actions/runs/35649907678)
SUCCESS, C8-M2.3-01 CLOSED. Его parents, scoped acceptance и полная прежняя история
сохранены ниже. M2.4 продолжает тот же [Draft/open/not merged PR #21](https://github.com/Elefesys/ai-service-manager/pull/21),
ветка **c5/m2-4-console**. Coordination **76d44a7e0559f470b3de07c97a4b61581e7e00a8**
сохранён как первый commit после base; tree **f416c7f8a3230d7b4bb5b8edfa9ec53cc6ff8139**.

C5 реализовал одну Console messaging panel/strict consumer; C3 — finite TEST
provisioning/runtime Worker/FetchTransfer/counters, C6 — private MinIO Compose/guards
и existing live runbook. Shared edits интегрированы последовательно. OWNER role,
exact frozen intention,202/GET-only recovery, UNKNOWN/no-resend, private grants,
late-response isolation и прежние M1 mechanisms покрыты component и real browser
API/PostgreSQL/S3 journeys. Backend/API/0001–0007/grants/OpenAPI/base Compose/workflows/
dependencies/canonical sources не менялись; новых endpoints нет.

Implementation **cd2cce43acf2556d49e865e198a717acdc67dc96**, parent coordination,
tree **de2b4b708791f3c55f815d947b00fa13e4888a64**;
[CI35694903440, attempt1](https://github.com/Elefesys/ai-service-manager/actions/runs/35694903440)
SUCCESS: **492 unit,390 PostgreSQL/S3,107 frontend,27 browser**, оба штатных scripts,
source gates, migrations/contracts/reproducibility/smoke PASS. Оба jobs реально
checkout **05344240fffd5d67340db1db292fd3fb00fb3f29**, parents accepted base +
implementation, equal tree. Это implementation evidence; final docs update имеет
собственный head/tree/tested SHA и повторный полный CI в итоговом PR receipt.
SHA-only documentary chain не создаётся. Локального Docker нет; real evidence —
GitHub runner. ZIP byte verification не заявляется.

Единственный active return — [M2_HANDOFF](tasks/M2_HANDOFF.md), mapping assertions
к прежним A01–A12 и причины test/fixture changes там же; consumer semantics сохранены
в [M2_CONTRACT §11](tasks/M2_CONTRACT.md#11-m24-console--текущий-ограниченный-uibrowser-контракт).
C1 ранее выполнил CONTRACT PASS. C0 и независимый scoped C8 теперь проверяют новый UI;
соавторская проверка C3/C6 не заменяет C8. Затем user merge и отдельный actual main CI.

Конкретных implementation blockers вне scope нет. Bot/accounts/secrets готовы,
но host/DNS/TLS отсутствуют: только live A09/A11 BLOCKED. CONTROLLED не Telegram,
SENT не Client receipt. Runbook дополнен сценарием Client text+photo→Owner Console→
manual reply→Client receipt; внешние sends/расходы не выполнялись. Весь M2 остаётся
IN_PROGRESS до полной приёмки и фактического live A11.

## История — M2.3 integrated и первоначальная выдача M2.4 / 2026-09-21

**M1.1–M1.3, M2.1/M2.2 VERIFIED LOCAL/TEST. M2.3 code/API INTEGRATED / VERIFIED
в LOCAL/TEST. Живое подключение A09/A11 BLOCKED: внешнее runtime/DNS/TLS.
M2.4 IN_PROGRESS — подготовлена одна задача C5, UI ещё не реализован.
Весь M2 IN_PROGRESS; M3 и последующие этапы не выданы.**

[PR #20](https://github.com/Elefesys/ai-service-manager/pull/20) фактически merged.
Accepted main/base **`ffc437f125aa6af4dcf1c61a035a0d5df517e062`**, tree
**`0ed75735d6c9d9b7d35fac13dbfb6cc3b6ede814`**. Merge parents: прежний base
`a321bdd58856fb41bccb5749b4212349832e623c` + принятый PR head
`2aece2df399a722ba6d978977527c3b92eb0adf6`; tree совпадает с final PR tree.
[Отдельный push/main CI 35649907678](https://github.com/Elefesys/ai-service-manager/actions/runs/35649907678)
**SUCCESS**:421 unit,390 real PostgreSQL/S3,60 frontend,15 прежних browser, оба
scripts/clean-source gates PASS. Оба checkout logs проверены на actual merge SHA.
C8-M2.3-01 CLOSED: независимые DB/API targeted PASS; transport scoped PASS.
Подробности review и assertions сохранены в историческом receipt M2.3.

Единственное текущее поручение — [M2_HANDOFF](tasks/M2_HANDOFF.md), ID
**M2.4-CONSOLE**, ведущий C5; C3 TEST worker/provider harness, C6 TEST Compose/runbook,
C1 consumer compatibility. Ветка **c5/m2-4-console** → main, один подготовленный
Draft PR от exact base выше; номер/start head/tree/CI находятся в PR receipt и
сообщении C0. Первый coordination commit сохранить; отдельный docs merge не нужен.
Принятый consumer scope — [M2_CONTRACT §11](tasks/M2_CONTRACT.md#11-m24-console--текущий-ограниченный-uibrowser-контракт).

Нужны одна панель переписки, private image, manual text/exact recovery, состояния
connection/delivery и реальные API/PG/S3 browser journeys. Ручное обновление достаточно.
Backend wire/schema, применённые0001–0007, frozen M1/R4 и kernel не перепроектируются;
необходимые browser-only scripts/Compose/guards заранее включены в разрешённые paths.
C1 read-only consumer CONTRACT PASS выполнен; backend-дельта не требуется.
Это выдача задачи, не evidence выполненного UI и не независимый C8 нового среза.

Bot/accounts/secrets пользователя готовы; внешний host/DNS/TLS пока отсутствует.
Это блокирует только live A09/A11. M2 завершается после четырёх принятых частей,
успешного actual main CI и реального Client text+photo→Console→manual reply→Client.
C5 возвращает REVIEW; C0/C8 приёмка, пользовательский merge и отдельный main CI впереди.


## История — приёмка M2.3 до merge, snapshot 2026-09-21

### Прежний статус — M2.3 code/API принят C0/C8 до merge / 2026-09-21

**M1.1–M1.3, M2.1 и M2.2 VERIFIED в принятых LOCAL/TEST границах.
M2.3 REVIEW: code/API прошёл C0 и независимый scoped C8 после ограниченного
исправления C8-M2.3-01. Merge и отдельный actual main CI ещё требуются.
Live Telegram BLOCKED: внешнее runtime/DNS/TLS. M2.4 TODO; весь M2 IN_PROGRESS.**

Единственные текущие инструкции — [M2_HANDOFF](tasks/M2_HANDOFF.md); технические
решения — [M2_CONTRACT §10](tasks/M2_CONTRACT.md#10-m23-telegram-api--принято-c0c2c3c1-2026-09-21).
Принятый base/main **`a321bdd58856fb41bccb5749b4212349832e623c`**; ветка
**`c3/m2-3-telegram-api`**, тот же [PR #20](https://github.com/Elefesys/ai-service-manager/pull/20).
Coordination **`5347e3de498752be2834573eadfb39d59dc51bcb`** сохранён.

C0 сверил все52 paths с разрешённым scope,204 source blobs/modes, канон и CI.
Сохранены 0001–0006, M1/R4/tenancy/auth wire contracts, прежние OpenAPI paths/schemas,
private validation/fencing/cleanup, frontend, workflows и source gates. Httpx0.28.1
перенесён в runtime без обновления package versions/hashes. Реализованы только
принятый Telegram business adapter, пять owner routes,0007 и TEST setup/runbook.

Первоначальный implementation head439eb3228a681dd1558ab98ebe232d4a266d9874 и
[CI35632000530](https://github.com/Elefesys/ai-service-manager/actions/runs/35632000530)
SUCCESS не покрывали истечение temporal permission во время billing lock wait.
Независимые C8 DB/API нашли один P2 blocker **C8-M2.3-01**; transport/webhook/media/setup
получил scoped PASS. C2 исправил только0007 и добавил6 PostgreSQL barrier cases.

Исправление **`0ffd9e2146fe5fda1db22152b6feaa1737fc9151`**, tree
`90079c2c8874b6456b1710aef2538467513f018a`, прошло
[CI35647402496](https://github.com/Elefesys/ai-service-manager/actions/runs/35647402496)
**SUCCESS**:421 unit,390 real PostgreSQL/S3,60 frontend,15 прежних browser;
оба scripts/source gates и штатные проверки PASS. **Targeted C8-M2.3-01 PASS,
blocker CLOSED** после source review и runner evidence. Ранние отказы, replay,
structural precedence, R4 snapshot, lock_timeout2s и lease30s сохранены.
Подробные assertions и границы review — в активном handoff.

Это единое обновление документов приёмки. Его собственные final head/tree/tested SHA
и итоговый CI находятся в PR receipt; дополнительный SHA-only commit не нужен.
C0 снимает Draft только после SUCCESS обоих checks именно final head. Пользователь
выполняет обычный merge commit; затем C0 проверяет actual merge/main CI и выдаёт
одну задачу C5 M2.4 от принятой версии. До этого C5 не стартует.

Принят **code/API LOCAL/TEST**, а не проверка пользовательского Telegram подключения.
Live getMe/getBusinessConnection/getWebhookInfo, права Owner/Client, HTTPS/private
signed GET и получение ответа Client ещё не подтверждены. Подготовленные bot/accounts/
secrets остаются у пользователя; внешних отправок и платной инфраструктуры не было.
Весь M2 требует реального Client text+photo→Console→manual reply→Client A11.


## История — первоначальная передача M2.3 от C3 в REVIEW / 2026-09-21

**M1.1–M1.3, M2.1 и M2.2 VERIFIED в принятых LOCAL/TEST границах.
M2.3 REVIEW: реализация Telegram/owner API передана в Draft PR #20; приёмка C0
и независимый scoped C8 ещё впереди. M2.4 TODO; весь M2 IN_PROGRESS.** Единственные текущие инструкции —
[M2_HANDOFF](tasks/M2_HANDOFF.md), единый технический контракт —
[M2_CONTRACT §10](tasks/M2_CONTRACT.md#10-m23-telegram-api--принято-c0c2c3c1-2026-09-21).
M1/R4 и закрытые kernel/storage срезы не переоткрывать.

[PR #19](https://github.com/Elefesys/ai-service-manager/pull/19) MERGED пользователем.
C0 подтвердил actual merge/main **`a321bdd58856fb41bccb5749b4212349832e623c`**,
parents `d3c849d4792f7af60f43eea0f0551659ee3cee5d` + принятый final head
`1e460ea58c7d9ceb48152cdd49a651b66ad625b7`; tree
**`8221b88b481378d49a185e29e95e3d20ea119c0c`** совпадает с accepted final tree.
[Отдельный push/main CI 35611528733](https://github.com/Elefesys/ai-service-manager/actions/runs/35611528733)
**SUCCESS** на actual merge: 288 unit, **305 real PostgreSQL/S3**, 60 frontend,
15 прежних M1 browser; оба scripts/clean-source gates, canonical import, migrations,
contracts/reproducibility/smoke PASS. Checkout SHA в обоих jobs совпадает с merge.
Artifact digest указан по GitHub metadata; побайтная проверка ZIP не заявляется.
Независимый scoped C8 и targeted closure **C8-M2.2-01 PASS** относятся к тому же коду.
Приняты только private images и внутренний owner grant, применимые A07/A08 и
A02/A04/A06/A12; настоящий Telegram/API/UI и полный A11 ещё не приняты.

Текущее единственное поручение — **M2.3-TELEGRAM-API**, ведущий **C3**,
C2 — DB/0007, C1 — API/product policy, C6 — ограниченная TEST setup/runbook помощь.
Accepted implementation base — actual main выше. Ветка
**`c3/m2-3-telegram-api`** → main; тот же [Draft PR #20](https://github.com/Elefesys/ai-service-manager/pull/20).
Первый coordination commit `5347e3de498752be2834573eadfb39d59dc51bcb` сохранён.
Final head/tree, tested virtual merge/parents, CI/gates и изменённые paths публикуются
в PR receipt без цепочки документальных коммитов только ради SHA.

C0 прочитал код и канон; C2/C3 и C1 реально выполнили read-only CONTRACT review §10.
Согласованы: verified operator binding, durable Telegram receipt/Inbox/ACK, opaque
и numeric IDs, явные ignored outcomes, photo-only, observed rights generation/version
CAS, 24h conservative window, 429 delay и UNKNOWN/no-resend. Пять owner routes,
строгие DTO/cursor/auth/idempotency, отдельный messaging.manual_send BOOLEAN/ESSENTIAL
через настоящий EntitlementService; старые TEST catalog/keys/GET billing сохранены.
Новый test_messaging plan используется только явно для fresh LOCAL/TEST Workspace,
без перепривязки прежних subscriptions. **0007_telegram_api.py, 0007→0006** назначена
C0/C2 и реализована; применённые 0001–0006 не изменены. Это не C8 review реализации.

Реализация включает durable verified webhook, trusted binding/CAS, Telegram TEXT/photo,
private S3, ровно пять owner routes и fresh-only product provisioning. Фактическая
матрица tests/assertions находится в активном handoff; точные runs — в PR receipt.
Следующий gate — C0 + независимый scoped C8 по новым Telegram/API risks →
ручной merge пользователя → actual main CI. C5 не стартует
до принятого интегрированного API. Нет новых AI/M3/цен/платежей или платной infra.
Подготовленные пользователем bot/Owner/Client/secrets учтены; runtime injection,
HTTPS/browser-reachable private S3, binding/rights и живой Telegram ещё требуют
проверки. External access блокирует только соответствующий live check; весь M2
не VERIFIED до настоящего Console A11.


## История — M2.2 pre-merge приёмка C0 / 2026-09-21

**M1.1–M1.3 и M2.1 VERIFIED в принятых LOCAL/TEST границах. M2.2 REVIEW;
не INTEGRATED/VERIFIED. M2.3/M2.4 TODO; весь M2 IN_PROGRESS.** Единственные
активные инструкции — [M2_HANDOFF](tasks/M2_HANDOFF.md), технические решения —
[M2_CONTRACT](tasks/M2_CONTRACT.md). M1/R4 и закрытое ядро M2.1 не переоткрываются.

Принятый actual main/base — **`d3c849d4792f7af60f43eea0f0551659ee3cee5d`**,
merge PR #18; tree `f12aa90a3c3fb7fdfda84290315a3fd820816b4b`.
[Push/main CI 35596593891](https://github.com/Elefesys/ai-service-manager/actions/runs/35596593891)
SUCCESS: 192 non-integration, 259 PostgreSQL, 60 frontend, 15 прежних M1 browser;
оба clean-source gates и штатные проверки PASS. Это принятый M2.1 controlled kernel.

Продолжен [PR #19](https://github.com/Elefesys/ai-service-manager/pull/19), ветка
**`c6/m2-2-private-images`**; coordination commit
`c4ad360e482f47a30e6f0756a13e6ce1cf68def4` сохранён. C0 проверил все 37 changed paths,
принятый §9 и сохранность старых механизмов на исходном implementation head
`5d72557a1058906e0040d5f410968f769986f2e8`.
[CI 35605713463](https://github.com/Elefesys/ai-service-manager/actions/runs/35605713463)
SUCCESS: 220 unit, 303 PostgreSQL/S3, 60 frontend, 15 прежних browser; оба scripts,
clean-source gates, migrations/contracts/reproducibility/smoke PASS. Git blobs/tree
и tested virtual merge проверены. ZIP download дал 403: побайтная проверка ZIP
не заявлена. Это исходное evidence, не проверка последующего WebP fix.

Независимый C8 нашёл единственный blocker **C8-M2.2-01 (P2)**: pinned WebP decoder
выделял native canvas внутри Image.open, до проверки размеров. C3 внёс ограниченный
preflight RIFF/VP8/VP8L/VP8X и regression tests в три существующих файла. Прежние
форматы, лимиты, original bytes и полный decode сохранены. Локально Python 3.13.15 /
Pillow 12.3.0: 288 non-integration, Ruff/format/strict mypy PASS. Два новых PostgreSQL
cases должны пройти в обязательном итоговом CI; local unit run их не заменяет.
**Независимый targeted C8-M2.2-01 PASS: blocker закрыт по reviewed source.**
C0 code/scope review PASS; готовность к merge требует итогового полного CI.
Точные assertions и границы review — в активном handoff.

C0 явно принял упрощение §9.4: bounded RAM buffer оригинала вместо temporary disk
file. 10 MiB — лимит input, не всей памяти decoder. Канонические bytes остаются
в private S3; это не уменьшает обязательность WebP preflight. Миграция 0006→0005,
прежние 0001–0005, auth/tenancy/R4, OpenAPI/frontend и старые dependencies/image pins
сохранены. Новых возможностей за пределами private-images scope нет.

Этот согласованный fix/receipt update не записывает свой будущий SHA. Единственный
final receipt в PR #19 содержит точные final head/tree/tested SHA, результат
обязательных checks именно этого head и C8. C0 снимает Draft только после их PASS;
пользователь выполняет обычный merge commit, C0 затем проверяет actual merge и
отдельный push/main CI. Только после этого M2.2 может стать INTEGRATED/VERIFIED
и выдаётся M2.3 от принятого main. Telegram/API/UI и A11 этим срезом не закрываются.


## История — передача M2.2 от C6/C2/C3 до C0 review / 2026-09-21

**M1.1–M1.3 и M2.1 VERIFIED в принятых LOCAL/TEST границах.
M2.2 REVIEW: реализация C6/C2/C3 и execution evidence переданы; C0/C8 ещё не приняли.
M2.3/M2.4 TODO; весь M2 IN_PROGRESS.** Один активный
[M2_HANDOFF](tasks/M2_HANDOFF.md), один инкрементальный
[M2_CONTRACT](tasks/M2_CONTRACT.md). M1_HANDOFF закрыт; M1/R4 не переоткрывать.

[PR #18](https://github.com/Elefesys/ai-service-manager/pull/18) MERGED пользователем.
C0 проверил actual merge/main **`d3c849d4792f7af60f43eea0f0551659ee3cee5d`**,
parents accepted base + `e9d5b748f19bb7d9d67b014947de3fb29ffc481f`,
tree **`f12aa90a3c3fb7fdfda84290315a3fd820816b4b`** = accepted final PR tree.
[Отдельный push/main CI 35596593891](https://github.com/Elefesys/ai-service-manager/actions/runs/35596593891)
**SUCCESS** на actual merge: 192 non-integration, 259 real PostgreSQL, 60 frontend,
15 прежних M1 browser journeys; migration/contracts/reproducibility/smoke и оба
clean-source gates PASS. Artifact digest/source tree/recorded SHA/status проверены.
C0 post-merge receipt в PR #18 и активном handoff; независимый scoped
**C8-M2.1-KERNEL PASS** уже выполнен и относится только к reviewed kernel рискам.
M2.1 **INTEGRATED / VERIFIED** — controlled LOCAL/TEST, не Telegram/storage/API/UI.

Реализовано единственное поручение **M2.2-PRIVATE-IMAGES**, ведущий **C6**, участие
C3 (provider/media/worker) и C2 (миграция/DB). Base — actual main выше; ветка
**`c6/m2-2-private-images`**, [Draft PR #19](https://github.com/Elefesys/ai-service-manager/pull/19).
Первый coordination commit `c4ad360e482f47a30e6f0756a13e6ce1cf68def4` сохранён.
Принятый §9 реализован: atomic FileObject/FETCH и backfill, validated original bytes
в private S3, 60 s live OWNER signed GET, fenced per-attempt keys и durable cleanup.
Миграция **0006_private_images.py, 0006 → 0005**; применённые 0001–0005 неизменны.

[Implementation CI 35604791065](https://github.com/Elefesys/ai-service-manager/actions/runs/35604791065)
**SUCCESS**: 220 backend non-integration, **303 real PostgreSQL/S3**, 60 frontend,
15 прежних M1 browser cases; оба штатных scripts/clean-source gates, migration cycles,
contracts, reproducibility и smoke PASS. Новые 28 unit + 44 PostgreSQL/S3 cases
покрывают A07/A08 и применимые A02/A04/A06/A12; конкретные tests/assertions и объяснения
исправленных двух новых test defects — в активном handoff. Runbook добавлен;
SDK/decoder и два новых storage images pinned, прежние package lock blocks/image
pins сохранены. Final head/tree/tested SHA/CI/artifact — в PR receipt после проверки
итогового documentation/narrow-lock commit, без SHA-only цепочки.

M2.2 **REVIEW**, не INTEGRATED/VERIFIED. Следующий gate — C0 и независимый scoped
C8 review новых private-files/recovery рисков → ручной merge пользователем → actual
main CI. PR остаётся Draft. До этих gates M2.3 не выдавать. Telegram/owner messaging
API — M2.3, UI — M2.4; полное M2 требует A11. Tokens в password manager, binding/
rights, runtime secrets, HTTPS и live smoke ещё не проверены; M2.2 их не использует.


## История — M2.1 pre-merge приёмка C0 / 2026-09-21

**M1.1–M1.3 VERIFIED в принятых LOCAL/TEST границах. M2.1 REVIEW:
C0 PASS, независимый scoped C8 PASS; M2.2–M2.4 TODO.**
Единственный активный handoff — [M2_HANDOFF](tasks/M2_HANDOFF.md), единый
технический контракт — [M2_CONTRACT](tasks/M2_CONTRACT.md). M1_HANDOFF закрыт;
R4/D-01…D-13 и ранее принятые механизмы M1 не переоткрываются.

[PR #18](https://github.com/Elefesys/ai-service-manager/pull/18), ветка
`c3/m2-1-messaging-kernel`, продолжен без переписывания coordination commit
`587531e71380a9a83549cba25c1b5c71c01d223c`. Принятый actual main/base остаётся
**`8e5f125d424c0ce613ed9e0c787392f11a49aeae`**;
[push/main CI 35522542861](https://github.com/Elefesys/ai-service-manager/actions/runs/35522542861)
SUCCESS относится к принятому плану PR #17, не к ещё не слитому kernel.
Миграция `0005 → 0004`; `0001`–`0004` неизменны.

C0 проверил исходный head `2c7ada9b8b9b13956a56bd13e0a4f9f5b4cb33ae` и девять
failures run 35593328892. Четыре запрошенные совместимые правки **согласованы и
применены** в `e772c2a92bb38cb0af869ef77ed36b2df9fcaf59`:
точный current revision в двух provisioning scripts, закрытый inventory десяти
messaging tables/реальные controlled Jobs и одна добавленная receipt table в
существующем TRUNCATE. Assertions, FK, rollback, роли и shutdown guards сохранены.
Это исправление совместимости принятого M2.1; новый функциональный scope не выдан.

[CI 35594839363](https://github.com/Elefesys/ai-service-manager/actions/runs/35594839363)
**SUCCESS** на этом implementation head: 192 non-integration, 259 PostgreSQL,
60 frontend и 15 browser cases PASS; оба штатных scripts и clean-source gates PASS.
C0 сверил head/tested merge/tree, digest и 162 файла архива. Полные migration cycles,
contracts, reproducibility и HTTP smoke пройдены. C8 независимо проверил новые
routing/RLS/worker/atomicity/side-effect риски и четыре совместимые правки;
**C8-M2.1-KERNEL PASS** относится только к этой проверенной области LOCAL/TEST.
Подробные assertions, receipt и границы — в активном handoff.

Этот согласованный update меняет только register/handoff. Финальные head/tree,
tested SHA и CI именно итогового документационного head C0 фиксирует в PR receipt
после исполнения; отдельный коммит ради SHA предыдущего документа не создаётся.
Ready for review и пользовательский merge допустимы только при SUCCESS этого head.
Следующий шаг: пользователь делает обычный merge commit PR #18; C0 проверяет
actual merge и отдельный push/main CI, затем принимает только M2.1 и выдаёт M2.2.
До этого M2.1 не INTEGRATED/VERIFIED; весь M2 не завершён.

Telegram подготовлен со слов пользователя: bot/Business mode и тестовые Owner/Client
accounts, секреты в менеджере паролей. Binding/rights, runtime injection, HTTPS
webhook и живой M2-A11 ещё не проверены; это не блокирует приёмку kernel.
Реальные Telegram/storage, messaging API/UI и M3 этим PR не реализованы.

## История — C3 handoff до согласования C0 / 2026-09-21

**M1.1–M1.3 VERIFIED в принятых LOCAL/TEST границах. M2.1 BLOCKED;
M2.2–M2.4 TODO.** Kernel реализован в Draft PR #18; полные regression gates
требуют узкой scope exception C0, приёмка ещё не выполнена.
Единственный активный handoff — [M2_HANDOFF](tasks/M2_HANDOFF.md), единственный
инкрементальный технический контракт — [M2_CONTRACT](tasks/M2_CONTRACT.md).
M1_HANDOFF закрыт; R4/D-01…D-13 и инварианты M1 не переоткрываются.

[PR #17](https://github.com/Elefesys/ai-service-manager/pull/17) MERGED пользователем.
Принятый actual main/base: **`8e5f125d424c0ce613ed9e0c787392f11a49aeae`**;
tree `3e2a2519c949461856c9f3c5ca1d1ec33a180953` совпадает с reviewed PR tree.
[Отдельный push/main CI 35522542861](https://github.com/Elefesys/ai-service-manager/actions/runs/35522542861)
SUCCESS; actual head/tested SHA, оба jobs/clean-source gates и artifact проверены C0.
Это приёмка интеграции плана, не реализации M2; post-merge receipt записан в PR #17.

Текущее единственное implementation поручение — **M2.1-KERNEL**, ведущий C3 с C2,
ветка `c3/m2-1-messaging-kernel`, подготовленный Draft PR → main.
Продолжить первый coordination commit с контрактом/поручением; номер PR и точный
стартовый head/CI фиксируются в PR metadata и сообщении C0 без SHA-only commits.
Миграция этой задачи: `0005`, predecessor `0004`; `0001`–`0004` неизменны.
C0/C2/C3 согласовали routing/IDs, typed worker admission, Inbox/Outbox/Jobs,
atomicity/UNKNOWN и ограниченную Audit compatibility. C2 подготовил migration/DB
capabilities, C3 — Python kernel/worker/Audit compatibility и tests.
Первый runner [35592297034](https://github.com/Elefesys/ai-service-manager/actions/runs/35592297034):
192 non-integration PASS, 241 PostgreSQL PASS / 10 FAIL, 61 frontend PASS; browser
setup FAIL, оба clean-source gates skipped. Один новый test-context defect исправлен;
9 старых failures требуют scope exception. Итоговый повторный run и exact SHA/tree
в PR receipt; independent C8 ещё не выполнен.

Единственное содержательное дополнение существующих consumers — strict
MESSAGE_SEND_REQUESTED в общем Audit: typed FK/DTO/generated OpenAPI и frontend
parser/label. Оно сохраняет прежние billing events и предотвращает их consumer
failure после новой send-команды. UI переписки/owner messaging API этим не выданы.

Подготовка Telegram со слов пользователя: test bot и Business/Secretary Mode,
Owner/Client accounts готовы; TG_BOT_TOKEN/TG_WEBHOOK_SECRET сохранены в менеджере
паролей. Секреты не получены. Binding/rights, runtime secret injection, HTTPS webhook
и живой сценарий ещё не проверены; M2.1 от этих внешних проверок не зависит.

Scope blocker: два provisioning scripts требуют `0004`; `test_postgres.py`
не допускает новый table inventory/реальные Jobs; `test_m1_3_c0_acceptance.py`
не включает новую receipt→Audit FK в TRUNCATE. Четыре точные совместимые дельты
предложены в активном M2_HANDOFF, но не применены без C0. Guards/CI не ослаблены.

Следующий шаг: C0 разрешает четыре совместимые дельты; C3 завершает оба штатных
scripts/clean-source gates. Затем C0 выполняет приёмку и scoped C8 review новых рисков. M2.2 выдаётся после merge
ядра и отдельного main CI. M2 VERIFIED только после всех четырёх частей и M2-A11.

## Историческая исходная запись подготовки PR #17 / 2026-09-20

Следующий snapshot сохранён как история подготовки; его TODO/запрос review
заменены текущим решением выше. Актуальная таблица находится выше.

**M1.1, M1.2, M1.3 — VERIFIED в принятых границах LOCAL/TEST.**
Сохранено итоговое решение C0: обязательные DB/API/UI работы M1.3 завершены,
production readiness не объявляется. Исторические IN_PROGRESS/BLOCKED и
поручения повторного merge ниже не являются текущими задачами.

[PR #16](https://github.com/Elefesys/ai-service-manager/pull/16) с документами
финальной приёмки уже MERGED. Проверенная исходная точка этого плана:
`38bbb975c189ed445dc4b825ca189f3a80de9814`;
[push/main CI 35513585580](https://github.com/Elefesys/ai-service-manager/actions/runs/35513585580)
SUCCESS, foundation/browser и оба clean-source gate PASS.
415 cases и границы приёмки зафиксированы C0.
Подробности: [итоговый receipt M1.3](reviews/M1_3_UI_C0_ACCEPTANCE.md),
[DB receipt](reviews/M1_3_DB_C0_ACCEPTANCE.md),
[API receipt](reviews/M1_3_API_C0_ACCEPTANCE.md). R4/D-01…D-13 не переоткрываются.

**M2.1–M2.4 — TODO.** По запросу пользователя подготовлен последовательный план,
не реализация и не новая приёмка C0. Единственная точка передачи:
[M2_HANDOFF](tasks/M2_HANDOFF.md). C0 рассматривает этот план, проверяет
актуальный main и выдаёт одну первую задачу M2.1 с конкретным scope/base.
[M1_HANDOFF](tasks/M1_HANDOFF.md) закрыт; активных заданий M1 в нём нет.

Документационный PR не разрешает merge других PR и не подтверждает Telegram,
storage или production. После его интеграции достаточно post-merge проверки
C0 и ссылки на evidence в PR; отдельный SHA-only docs commit не требуется.


## История — UI pre-merge review / 2026-09-20


**DB и backend/API M1.3 — INTEGRATED / VERIFIED. UI-срез — REVIEW: C0 PASS,
targeted C8 PASS для UI-01. M1.3 milestone — IN_PROGRESS. M2 не выдан.**
UI готов к обычному merge commit после SUCCESS именно итогового опубликованного
head. PR #15 пока Draft / open / not merged; интеграция и отдельный main CI впереди.

Принятый base/main `43f22b5e28a93e269eccc25bf73653e47fd01426` и первый coordination
commit `2274667f06ddd72b1a02c57fb555456e948f2c50` сохранены. C0 проверил весь PR,
исходный C5 head `398dc723fed339f8a3e660a114fb231e924c8e31`, CI 35510912219 SUCCESS
(411 cases), ZIP digest/tested SHA/tree/clean-source и 11 canonical originals.

Один конкретный P2 **C8-M1.3-UI-01 CLOSED**: STALE_STATE после auth recovery терял
исходный draft; retry GET после ошибки мог заменить его серверным contact.
Ограниченный fix `7630032d29dc3f79f48a9089b60492b2520384c5`, tree
`203fdd8c7da809a17866df8feb77dbfa90218139`, меняет только BillingPanel и четыре
новых regression cases. Три исходных воспроизведения RED; после fix все четыре
новых cases и 20 focused tests PASS. Независимый targeted C8 PASS относится только
к этой дельте, не ко всей M1.3. Backend/DB/R4/contracts/locks/CI неизменны.
[Полный CI исправления 35511904393](https://github.com/Elefesys/ai-service-manager/actions/runs/35511904393)
SUCCESS: 153 non-integration + 189 PostgreSQL + 58 frontend + 15 browser = 415 cases;
оба clean-source gates PASS. Матрица и пределы evidence —
[UI C0 receipt](reviews/M1_3_UI_C0_ACCEPTANCE.md).

Этот согласованный docs update обновляет реестр, верхний активный handoff,
UI receipt и историческую формулировку API receipt. Итоговые SHA/tree/tested SHA
и CI публикуются в PR и ответе C0 после проверки; следующего SHA-only docs commit нет.

Конечный остаток M1.3:

1. После green final-head CI пользователь в PR #15 выбирает **Ready for review →
   Create a merge commit → Confirm merge**, без squash/rebase/обхода checks.
2. C0 проверяет actual merge commit, его parents/tree и отдельный `push/main` CI.
3. C0 фиксирует общую приёмку M1.3 на этом фактическом evidence. До этого milestone
   IN_PROGRESS. Новых implementation задач при неизменном проверенном snapshot нет.

Упрощения уже приняты и реализованы: существующая Console, один owner panel,
одна contact форма, Audit limit10/Load more, memory-only recovery. R4/D-01…D-13
не отменены. Новые editors, provider billing, Jobs, production и M2 не выданы.
Текущие инструкции — этот блок, актуальная таблица и верхний M1_HANDOFF;
следующие разделы сохраняют историю, а не конкурирующие поручения.

## История — исполнение C5 до C0 review / 2026-09-20


Owner UI/browser implementation подготовлена поверх стартового coordination
`2274667f06ddd72b1a02c57fb555456e948f2c50` и accepted implementation base
`43f22b5e28a93e269eccc25bf73653e47fd01426`. Первый coordination commit сохранён;
ветка `c5/m1-3-owner-ui`, target main, PR Draft / без merge.

Добавлены owner panel, строгий R4 adapter, memory-only frozen contact intention,
ограниченный явный auth/CSRF recovery, Audit limit10 и component/browser journeys.
Команды, поведение, TEST-only fixtures и границы evidence описаны в
[M1_3_UI_RUNBOOK](tasks/M1_3_UI_RUNBOOK.md). Backend/DDL/grants/contracts/dependencies
и прежние browser assertions неизменны. Локально typecheck/build и54frontend
(30прежних +24новых) PASS; Docker отсутствует. Обязательные штатные Docker/realPG/
browser gates выполняются опубликованным GitHub snapshot, не заменяются mocks.
Их final SHA/tree/run evidence возвращается в PR и C0 без SHA-only docs chain.

Это запись исполнения, не приёмка. **UI не VERIFIED; M1.3 IN_PROGRESS.** После
зелёного final-head CI требуются C0 review, ручной merge и отдельный actual main CI.

## История — API принят и выдан owner UI C5 / 2026-09-20

**DB и backend/API M1.3 — INTEGRATED / VERIFIED. M1.3 milestone — IN_PROGRESS.**
Полная M1.2 сохраняет VERIFIED. C0 выдаёт только конечный UI/browser-срез C5;
реализация и приёмка UI M1.3 ещё не выполнены. M2 не выдан.

[PR #14](https://github.com/Elefesys/ai-service-manager/pull/14) MERGED обычным merge
commit **`43f22b5e28a93e269eccc25bf73653e47fd01426`**. Parents:
`2bd339ee9bb4638588e5f07b63723caaf717c619` + `817e9b472dab896d4afeca5eaf2d4f5313b9a686`.
Tree `a6051034784d30e1ecb4af4c28caf4a596dafdab` совпадает с принятым final PR tree.
Отдельный [push/main CI 35508232378](https://github.com/Elefesys/ai-service-manager/actions/runs/35508232378)
SUCCESS: 153 non-integration + 189 PostgreSQL + 30 frontend + 6 прежних M1.2 browser
= 378 cases; foundation/browser и оба clean-source gates PASS. C0 проверил exact
actual tested SHA, ZIP digest, clean worktree, reconstructed tree и 11 canonical originals.

Полный C0 API review, 18-критериальная матрица, ограниченные исправления API-01/02
и targeted C8 PASS сохраняются в [API receipt](reviews/M1_3_API_C0_ACCEPTANCE.md).
Принятый DB receipt/DB-A01…32 и R4/D-01…D-13 не переоткрываются.
Это приёмка только backend/API, не всего milestone и не production.

Единственное готовое поручение C5 — верхний [M1_HANDOFF](tasks/M1_HANDOFF.md).
Repository `Elefesys/ai-service-manager`, accepted implementation base
`43f22b5e28a93e269eccc25bf73653e47fd01426`, task branch **`c5/m1-3-owner-ui`** → `main`.
Продолжать подготовленный Draft PR этой ветки; не продолжать закрытый PR #14.
Первый C0 coordination commit фиксирует только post-merge API receipt, реестр,
активный handoff и историческую границу DB receipt. Сохранить его. Полные published
head/PR/CI переданы в сообщении и PR, без следующего SHA-only docs commit.

Конечный остаток M1.3:

1. C5: один минимальный owner screen; subscription/entitlements; contact edit с
   recovery того же intention/body/key; Audit; component tests и реальные browser
   journeys через принятый API и PostgreSQL. Перепроектирование auth/DB/API не выдано.
2. C0 review UI и его evidence; targeted C8 только по конкретным рискам/незакрытым
   критериям; ручной merge UI PR после green final-head CI, затем отдельный main CI.
3. Итоговое решение C0 по всей M1.3. До этого milestone IN_PROGRESS и M2 не выдан.

Упрощения: существующая Console и auth recovery, один owner panel, одна contact
форма и фиксированный Audit page size10 с «Загрузить ещё»; без editors каталога,
подписки/mode, универсального Audit UI, новых routes/dependencies, providers и Jobs.
Это реализация принятой границы, не новая архитектура и не отмена R4.
Текущие инструкции — этот блок, актуальная таблица и верхний handoff; всё ниже — история.

## История — API pre-merge review


**DB-срез INTEGRATED / VERIFIED. Backend/API-срез REVIEW: C0 PASS, targeted C8
PASS; готов к обычному merge commit после SUCCESS итогового опубликованного head.
API ещё не интегрирован. M1.3 milestone IN_PROGRESS; C5 и M2 не выданы.**

Продолжается [PR #14](https://github.com/Elefesys/ai-service-manager/pull/14),
`c1/m1-3-billing-api` → `main`. Принятый base остаётся actual merge PR #13
`2bd339ee9bb4638588e5f07b63723caaf717c619`, tree
`5bf0a4fc429cc11b1b1b2da03147fad6ab088ad8`, отдельный
[push/main CI 35503584157](https://github.com/Elefesys/ai-service-manager/actions/runs/35503584157)
SUCCESS. Первый coordination commit `4c167e2ea1e2cb3e9721a7cefe5da72372eca0ad` сохранён.

C0 проверил весь C1 diff и исходный head `26ca3db6f5dd6c6e784583e02d3026edfa321954`
с CI 35506227688 SUCCESS (377 cases). Два конкретных P2 targeted C8 закрыты
ограниченным исправлением `a6d44560f035a4a288ab62abbac1ad2bde3651ad`, tree
`2a587356a9591c6a997ab245a2c0c9403930222b`: входная OpenAPI-схема после U+0020 trim;
согласованные deadlines и завершение фоновых HTTP tasks в concurrency tests.
Runtime normalization, auth/DB semantics, migrations/grants, R4, frozen contracts,
frontend, dependencies и CI неизменны. [CI исправления 35507439390](https://github.com/Elefesys/ai-service-manager/actions/runs/35507439390)
SUCCESS: 153 non-integration + 189 real PostgreSQL + 30 frontend + 6 прежних browser = 378 cases; оба clean-source gates PASS. Полная матрица, проверенные snapshots и пределы evidence —
[API C0 receipt](reviews/M1_3_API_C0_ACCEPTANCE.md); DB receipt сохраняет прежнюю приёмку.

Единственный активный handoff — верхний блок [M1_HANDOFF](tasks/M1_HANDOFF.md).
Этот согласованный docs update фиксирует решение; SHA и CI его итогового head
публикуются в PR и ответе C0, без следующего SHA-only docs commit.
До ручного merge C0 проверяет SUCCESS именно итогового head и неизменный base.

Конечный остаток M1.3:

1. Пользователь переводит PR #14 из Draft через Ready for review и выполняет
   **Create a merge commit**; C0 затем проверяет actual merge commit/tree и отдельный
   `push/main` CI. Только после этого API становится INTEGRATED / VERIFIED.
2. C0 выдаёт C5 одно готовое задание от подтверждённого API base: один минимальный
   owner screen, subscription/entitlements, contact edit с сохранением intention/body/key
   и auth/CSRF recovery, Audit; component tests и реальные M1.3 browser journeys.
3. После review/интеграции C5 и общего main CI C0 принимает всю M1.3. M2 до этого не выдавать.

Сохраняются R4 и D-01…D-13. Упрощения уже соответствуют принятой границе: существующий
auth/UOW, одна DB command, три routes и один owner screen. Дополнительные editors,
generic billing/Audit framework, payments/providers, Jobs и production не требуются.
Нового архитектурного решения нет. История ниже не является текущим поручением.

## История — выдача C1 и implementation candidate


**DB-срез M1.3 — INTEGRATED / VERIFIED. M1.3 milestone — IN_PROGRESS.** M0/M1.1/полная M1.2 сохраняют VERIFIED. Backend/API C1 реализован в продолжаемом Draft PR #14 и передаётся на CI/C0 review; приёмка и интеграция API не выполнены. C5 и M2 не выданы.

PR #13 MERGED обычным merge commit `2bd339ee9bb4638588e5f07b63723caaf717c619`; parents `552e74c7b542b81ee523d1eccfa0fffe7de06a5b` и `0df55aa577b49b6bc863c2f8b76d1851eea01457`; tree `5bf0a4fc429cc11b1b1b2da03147fad6ab088ad8` совпадает с принятым PR snapshot. Отдельный [push/main CI 35503584157](https://github.com/Elefesys/ai-service-manager/actions/runs/35503584157) SUCCESS: foundation/browser и оба clean-source gates, 106 non-integration + 146 PostgreSQL + 30 frontend + 6 прежних M1.2 browser = 288 cases. C0 проверил actual tested SHA, ZIP digest, clean worktree, reconstructed tree и 11/11 canonical originals.

Receipt с полной матрицей и post-merge evidence: [M1_3_DB_C0_ACCEPTANCE](reviews/M1_3_DB_C0_ACCEPTANCE.md). Историческая 1–48 не найдена; новая DB-A01…32 явно не является восстановленным оригиналом. Принятый R4 SHA-256 `0d33a26aa13fb3eda34b0a5c07a4a11dc263b1ee37ce9e3fda126f53e0c0282a` неизменен; старые PROPOSED/PENDING внутри snapshot не переоткрывают принятие контракта.

**Следующее поручение C1:** единственный активный блок [M1_HANDOFF](tasks/M1_HANDOFF.md). Repository `Elefesys/ai-service-manager`; accepted implementation base — actual main `2bd339ee9bb4638588e5f07b63723caaf717c619`; task branch `c1/m1-3-billing-api`, target `main`. Первый C0 docs commit только фиксирует post-merge DB acceptance и выдачу C1; это не новый implementation base и не повод создавать отдельный docs merge gate. C1 продолжает подготовленную ветку/её единственный Draft PR. Полный SHA опубликованного coordination head фиксируется в PR и передаваемом сообщении, не новым SHA-only commit.

Разрешённый C1 scope: billing repository и настоящий EntitlementService, ровно три R4 routes, отдельные OWNER billing/audit permissions, exact DTO/errors/cursor, существующие auth admission/tenant UOW/CSRF/idempotency, additive CORS, generated OpenAPI и существенные API/PostgreSQL tests. 0001…0004 не редактировать, новый revision не выдавался. Устаревшие pre-DDL/DB-only запреты ниже — история; текущая выдача относится только к C1 backend/API.

Конечный остаток M1.3:

1. C1 implementation → C0 review (targeted C8 по конкретным рискам/обязательным критериям) → ручная интеграция и отдельный main CI → приёмка API.
2. Только затем C0 выдаёт C5: один минимальный owner screen, subscription/entitlements, contact edit/recovery, Audit, component tests и настоящие M1.3 browser journeys.
3. После review/интеграции C5 и общей проверки C0 — решение по milestone M1.3. До этого не объявлять M1.3 завершённой и не выдавать M2.

Переиспользовать принятый auth/UOW и DB command; R4 не сокращается. Новые provider payments, catalog/subscription/mode editors, Jobs/Outbox, общий billing framework, production и дополнительные endpoints не входят. Новые архитектурные предложения отделяются от исправлений и не считаются принятыми автоматически.

Текущие инструкции — только этот блок, актуальная таблица задач и верхний M1_HANDOFF. Датированные записи ниже сохранены как история.

### C1 implementation candidate / 2026-09-20

Продолжен [Draft PR #14](https://github.com/Elefesys/ai-service-manager/pull/14),
с сохранением coordination commit `4c167e2ea1e2cb3e9721a7cefe5da72372eca0ad`
над принятым base `2bd339ee9bb4638588e5f07b63723caaf717c619`.
Реализованы один DB-time SQL snapshot/EntitlementService, отдельные live OWNER
permissions, три точных R4 routes, guarded tenant adapters, единственная contact
SQL command, строгие DTO/errors/cursor и additive CORS. OpenAPI сгенерирован;
семь прежних routes и все прежние OpenAPI schemas сохранены семантически точно.
R4, migrations/grants, frozen auth/tenancy contracts, frontend, dependencies и CI
не менялись. Consumer/recovery сведения находятся в `contracts/README.md` рядом
с generated OpenAPI; нового нормативного контракта нет.

Локальный Python 3.13.15 / `uv sync --frozen --offline --python 3.13`: Ruff,
format, strict mypy, 152 non-integration tests, generated OpenAPI check и 11/11
canonical checksums PASS. Добавлены 43 real API/PostgreSQL cases; их collection
не является исполнением. `sh scripts/ci.sh` и `sh scripts/test_browser.sh` здесь
завершились `docker: not found`; полное исполнение — в неизменённом GitHub runner.
Конечные head/tree, CI URL, фактически tested SHA/tree и результаты публикуются
C1 в этом PR и едином возврате C0 после последнего commit, без SHA-only docs chain.
Эта запись не заменяет CI evidence и не объявляет API INTEGRATED/VERIFIED.

## История — DB pre-merge решение

### История — DB pre-merge приёмка M1.3 / 2026-09-20

M0/M1.1 и полная M1.2 сохраняют **VERIFIED**. M1.3 остаётся **IN_PROGRESS**. DB-срез PR #13 находится в **REVIEW**: C0 DB review PASS, targeted C8 PASS; до ручного merge обязателен SUCCESS итогового head. Actual merge и отдельный push/main CI ещё не выполнены. Backend/API и UI M1.3 не приняты и не выданы.

- PR: https://github.com/Elefesys/ai-service-manager/pull/13, ветка `codex/-m1.3-db-only-0004`.
- Проверенный base main: `552e74c7b542b81ee523d1eccfa0fffe7de06a5b`.
- Implementation snapshot: `cc172d12e3d48f47d294d862a0c73b6ea126320d`, tree `f32ec3b726d5c008476530625b56ce32c31fe1e3`; execution/review evidence — в едином [DB receipt](reviews/M1_3_DB_C0_ACCEPTANCE.md).
- Accepted R4 неизменен: `docs/tasks/M1_3_CONTRACT.md`, SHA-256 `0d33a26aa13fb3eda34b0a5c07a4a11dc263b1ee37ce9e3fda126f53e0c0282a`. Старые PROPOSED/PENDING в самом историческом contract snapshot закрыты последующей приёмкой контракта, не являются текущим поручением перепроектировать его.
- Историческая матрица 1–48 не найдена. Новая C0 DB-матрица в receipt явно отделена от оригинала и не вводит новых требований.
- C8-M1.3-DB-01 имеет прежний targeted PASS. Новые C0-M1.3-DB-02…05 воспроизведены на PostgreSQL и исправлены в существующем PR; targeted C8 **PASS** на `fa83d612… → cc172d12…`, implementation CI [35502644158](https://github.com/Elefesys/ai-service-manager/actions/runs/35502644158) **SUCCESS** (288 cases, в том числе 146 PostgreSQL). Оставшихся DB implementation blockers не выявлено; результат final-head gate фиксируется в PR и ответе C0.

Единственный активный handoff — верхний блок [M1_HANDOFF](tasks/M1_HANDOFF.md). Текущие инструкции находятся только здесь, в актуальной таблице задач и в верхнем handoff; остальные датированные решения ниже — история, а не параллельные задания.

Конечный остаток M1.3:

1. Final-head CI и обычный merge commit PR #13 пользователем; C0 затем проверяет actual merge SHA и отдельный `push/main` CI. Только после этого DB-срез становится INTEGRATED / VERIFIED.
2. C1 от подтверждённого main: billing repository + настоящий EntitlementService; три R4 routes; permissions/DTO/errors/cursor; сохранение auth/CSRF/idempotency; additive CORS; generated contracts и существенные API/PostgreSQL tests. Затем review и интеграция C1 с main CI.
3. C5 только от принятого API: один owner screen, subscription/entitlements, contact edit/recovery, Audit, component tests и реальные browser journeys M1.3. Затем review, интеграция и итоговая приёмка milestone C0.

M2 и production не выданы. Упрощения: использовать принятую инфраструктуру auth/tenant UOW и один экран; не добавлять общий billing framework, новые routes, редакторы каталога/подписки/mode, provider payments или универсальный Audit UI. Это реализация уже принятой границы, не отмена R4 и не новые архитектурные решения. Повторный review требуется только при конкретном риске/изменении или незакрытом обязательном критерии.

## История решений до DB-приёмки

Все последующие датированные выдачи/запреты сохраняются как история. Актуальная таблица задач отдельно обозначена ниже.

### История — M1.3 DB prerequisite PASS; migration 0004 RESERVED / 2026-09-20

M0/M1.1 и полная M1.2 сохраняют VERIFIED. M1.3 pre-DDL contract интегрирован в actual main `ce585d67168489083e9b94e4be4f5669b16a8552`, tree `ace73cdf8163428eb74872c35ce9e920d5e9066c`; PR #9 MERGED, push/main run `35460116356` SUCCESS. Canonical `docs/tasks/M1_3_CONTRACT.md` SHA-256 остаётся `0d33a26aa13fb3eda34b0a5c07a4a11dc263b1ee37ce9e3fda126f53e0c0282a`. M1.3 milestone остаётся **IN_PROGRESS**.

C2 prerequisite в исходном Codex sandbox вернул fail-closed CHANGES_REQUESTED только из-за container restriction `unshare: operation not permitted`; несовместимость PostgreSQL/`btree_gist` не была установлена. C0 разрешил одноразовый test-only GitHub-hosted probe в Draft PR #11 без права merge. Первоначальный workflow был SKIPPED из-за branch-name guard; C0 исправил только guard в probe branch.

**DB prerequisite — PASS.** Exact test-only PR #11 base: main `ce585d67168489083e9b94e4be4f5669b16a8552`; final probe head `fca70041c86a859fd1aa8fcb06c95d2a0a830681`; GitHub PR virtual merge/tested commit `e1e327162297a556a99d8873a741f775a13aacf2`, tree `44dc6a2c85cc95045c8001812c78c47941f7998d`. Permanent PR delta — только `.github/workflows/m1_3_btree_gist_preflight.yml`. PR #11 CLOSED / NOT MERGED; probe workflow не входит в main.

Special preflight run `35463399932` SUCCESS. Artifact `10589963101`, SHA-256 `180ff8829976ff3d457ea186c4142d32a434ab71bb38afe2b6bfc1027e42ff87`. C0 проверил artifact и live evidence:
- exact RepoDigest `pgvector/pgvector@sha256:2ba9ca5f2e7daa0f0e7723cba1ee9167bab54efd3640516a44ac1a928dd67e7a`;
- PostgreSQL `18.6`, `server_version_num=180006`; vector `0.8.6` в schema `extensions`;
- `btree_gist` default/installed `1.8`, trusted=true, relocatable=true, installed namespace `extensions`;
- default UUID GiST opclass `extensions.gist_uuid_ops`, family `gist_uuid_ops`, equality strategy 3 / `uuid = uuid`;
- exact exclusion probe: adjacent half-open intervals same Workspace accepted; overlap another Workspace accepted; overlap same Workspace rejected;
- `asm_migrator`: no SUPERUSER/BYPASSRLS/CREATEDB/CREATEROLE, no DB CREATE, `USAGE extensions=true`, `CREATE extensions=false`; no privilege broadening needed;
- repeated admin preflight leaves version/namespace unchanged;
- intentional prerequisite mismatch aborts before sentinel domain DDL; sentinel absent;
- final probe worktree clean.

Обычный regression run на том же PR snapshot `35463399929` SUCCESS; artifact `10591045912`, SHA-256 `beddda7af582007be61160443921a6cfcf5de5b606d877ce032dd328ead1b17f`; tested commit `e1e327162297a556a99d8873a741f775a13aacf2`, empty worktree, reconstructed tree `44dc6a2c85cc95045c8001812c78c47941f7998d`.

**C0 резервирует migration successor:** file `migrations/versions/0004_billing_entitlements_audit.py`, revision `0004`, down_revision `0003`. Reservation принадлежит M1.3 DB slice C2; параллельных DDL writers нет. 0001/0002/0003 не изменять. Reservation не означает implementation PASS/REVIEW/INTEGRATED.

Первый разрешённый implementation slice после интеграции этой coordination записи — C2 DB-only по exact accepted R4: admin/bootstrap prerequisite для `btree_gist`, migration 0004, exact eight-table schema/RLS/grants/functions/constraints и real PostgreSQL acceptance. Backend/API/CORS/frontend остаются отдельными последующими slices C1/C5 и сейчас не выдаются.

Receipt: `docs/reviews/M1_3_BTREE_GIST_C0_ACCEPTANCE.md`.

## Предыдущее решение C0 — R2 (история)

**M0 — VERIFIED. M1.1 — VERIFIED. Полная M1.2 — INTEGRATED / VERIFIED.** Actual main `28c289ce6f77e33676cfa416585cc0e20c0be4e3`, tree `0df4c1b9a2e6922f742ebe459e46dd93d2c2959f`; PR #8 MERGED, push/main CI 35368244266 SUCCESS: foundation + browser + оба clean-source gates, 246 cases. Backend и UI приняты; UI-01/02/04/05 CLOSED в границах reviewed snapshots. **M1.3 — IN_PROGRESS: C2 verdict CHANGES_REQUESTED; C1 выдана только редакция R2 pre-DDL контракта по решениям C0.** Runtime/DDL M1.3 ещё не разрешены до C0/C2 review контракта. Полный M1/M2/production не приняты.

Принятый implementation merge M1.1: `b480d864a246cb0573b40fa5211f66625a71de91`.
Проверенный C2 head: `fa98e714d78485f8d07108294263c89d90a6e7f0`.
Исходный base задачи/M0: `7eaa9aa63b3f27215f6eb970fb9eb857fd291f62`.
Implementation tree: `66b87d3797bff856df449c878347766e147c5c01` (74 файла).

Следующий разрешённый scope: **M1.3 — C1, единая contract-correction R2 местных Plan/Subscription/Entitlements и Audit**, продолжение PR #9 от reviewed proposal `f4fb513de79c2a9b93c746db17b3395d5233dfdf`. Исходный accepted task base остаётся `28c289ce6f77e33676cfa416585cc0e20c0be4e3`. Зависимости M1.1/M1.2 удовлетворены; DDL/runtime ещё не выданы. Решения для R2: `docs/reviews/M1_3_C0_C2_DISPOSITION.md`; после исправления необходимы C0/C2 review и отдельная выдача implementation/revision. Канон и предыдущие ADR не отменены; billing provider, client payments и future Jobs не входят в этап.

Выданный C0 исходный base M1.3: `28c289ce6f77e33676cfa416585cc0e20c0be4e3`, actual accepted main. Moving main, PR test-merge и локальный SHA исполнителя не заменяют его. Последующий механический docs commit сохраняет этот base и фиксируется отдельно; не создавать бесконечную цепочку коммитов ради записи собственного SHA.

### M1.3 — C0: C2 CHANGES_REQUESTED; единая редакция R2 / 2026-09-19

C2 проверил published proposal `f4fb513de79c2a9b93c746db17b3395d5233dfdf`, tree `529e8bcb5de4be04fb0a56f4737327052b22d131`, contract SHA-256 `cab7c014eb0c264377f2a160825cdb984195ee4fcf165965bc3deb7838558c2b`. История и ровно четыре исходных docs paths подтверждены. **CHANGES_REQUESTED** относится к proposal, не к M1.3 runtime: его ещё нет. G-01…G-07 и OPEN-01…07 требуют согласованной R2 и повторного C0/C2 review; автоматически закрытыми не считаются.

Решения C0 D-01…D-13 для R2 изложены в `docs/reviews/M1_3_C0_C2_DISPOSITION.md`. Выбран exact восьмитабличный inventory (SaaS billing в platform, Audit в app; Workspace isolation независимо от schema), sealed entitlement set, декларативный non-overlap с отдельно подготовленным btree_gist, immutable narrow command receipt, один typed contact-command/Audit write path, один источник criticality/DB snapshot и один body expected_version. Контакт ограничен display name. Это направления редакции и будущие proof obligations, не уже LOCKED архитектурный ADR/разрешение DDL. Runtime, grants, migration successor и generated contracts не выданы. Production retention и доступность production infrastructure остаются OPEN.

C1 разово разрешён точный механический перенос этого решения в реестр и C0 receipt, затем изменение только `docs/tasks/M1_3_CONTRACT.md`. Не переисполнять старые transfers M1.2, не менять acceptance M1.2, не cherry-pick-ить maintenance patch в контракт. Статус R2: PROPOSED / AWAITING C0-C2 REVIEW. C2 исходный report и C0 решения различаются; отклонения от рекомендаций явно описаны в receipt. Старый seven-table proposal сохраняется в Git history, но не остаётся конкурирующим нормативным вариантом в R2.

### M1.2 maintenance — C0-M1.2-E2E-01 / 2026-09-19

Исторический docs-only run PR #9 `35373643918`: foundation SUCCESS (240), browser 5 PASS/1 FAIL на desktop keyboard, browser clean-source SKIPPED. Этот результат не стирается и не становится зелёным от чужого PR.

C0 принял исправление **на snapshot** PR #10 `f05abe2f64bfe81f2db57b450440133306410a60`, tree `721b205f2cdc8ba8405ef47d001f2e4e82e286f9`: только 6 вставленных строк `frontend/e2e/auth.spec.ts`, остальные 108 файлов/modes сохранены. Run `35421203125`, attempt 1: foundation `105839129341` и browser `105839129444` SUCCESS, оба clean-source PASS; 105 Python + 105 PostgreSQL + 30 frontend + 6 Playwright = 246 cases. ZIP SHA-256 `63b701bd1eae3fc11fef7b354b644c30ab1d59f8c78057570f78abc9d8f6a385`. CI checkout `489160ca5e7ae43ae292139eef4df7c5ef621192` — virtual merge, не actual main. C0 проверил архив/tree/originals, не выполнял новый локальный Playwright/PostgreSQL run.

**Maintenance — REVIEW: исправление принято C0, интеграция ещё не подтверждена.** Разрешён обычный пользовательский merge exact PR #10 при прежнем base `28c289ce…`, зелёных gates и соблюдении protections; отдельный C8 для шестистрочного test-only изменения не требуется. Actual merge/main SHA и post-merge CI не назначаются заранее и здесь не утверждаются. После интеграции нужен собственный actual main run. PR #9 остаётся Draft/NOT MERGED; новый CI его актуального head/base проверяется отдельно. Приёмка M1.2 на `28c289ce…` сохраняется; не обещается отсутствие любых flakes. Два reported moderate npm audit findings не исследованы до конкретных advisory и не являются основанием менять зависимости в текущей test/docs задаче.

### M1.2 — C0: actual main принят; M1.3 pre-DDL выдан / 2026-09-18

C0 принял **полную M1.2 INTEGRATED / VERIFIED** после фактического слияния PR #8 в `28c289ce6f77e33676cfa416585cc0e20c0be4e3` и отдельного push/main run `35368244266`. Foundation `105675787590` и browser `105675787266` SUCCESS: 105 Python + 105 PostgreSQL + 30 frontend + 6 Playwright = 246 cases; оба clean-source gates SUCCESS. Receipt: `docs/reviews/M1_2_C0_ACCEPTANCE.md`.

ZIP `10557427976`, SHA-256 `d71f362404280dea321c3bc1a9cc21edb5cae10469d17886c013eea29e008ef9`: проверены actual tested SHA, empty worktree, 109-file tree/modes `0df4c1b9a2e6922f742ebe459e46dd93d2c2959f`, 11 оригиналов и точные четыре docs postimages. Остальной source совпадает с C8-reviewed UI tree. Предшествующий documentation head `11bb299379833f470c62f98dd343fb769bb86c87` имеет SUCCESS run `35367688000`; его green не подменяет новый main run.

C8 UI-01/02/04/05 и прежние C0/backend dispositions остаются CLOSED. Accepted browser/RTL limitations и история flaky run сохранены в receipt. C0 не заявляет собственный новый локальный DB/Vitest/Playwright run, live production/платежи или Architecture Freeze.

**M1.3 IN_PROGRESS, первый этап — C1 pre-DDL contract.** Scope: Workspace billing boundary, local WorkspaceBillingAccount, versioned SaaSPlanRevision/PlanEntitlements, Subscription TRIALING либо ACTIVE+COMPED, separate WorkspaceServiceMode, EntitlementService и Audit атомарно с выбранной domain mutation. Точная schema/table/grant/API/permission shape пока требует предложения и C0/C2 review; нет скрытого bypass или `if plan == ...`. Entitlements не заменяют security permissions. Новая реализация, DDL, миграционный revision и UI C5 в этом этапе не выданы. M2/production не запускать.

C1 разово разрешён точный перенос этого post-merge решения и двух сопутствующих документов первым отдельным commit, затем создание одного `docs/tasks/M1_3_CONTRACT.md`. Это единственный реестр; receipt/contract не создают параллельных task statuses. Приёмка контракта и дальнейшая выдача implementation остаются за C0; новый PR без merge.

### M1.2 — история C0: UI-review завершено, pre-merge integration / 2026-09-18

C0 принимает переданный пользователем полный targeted C8 PASS по UI-05 для published head `7821aae54834de7107244090f76a1c7f327af897`, tree `0bcbf5bf0dd9ca937a56af5ef723697cbcfd8ef4`. PR #8 `codex/-ui-business-console` → `main` остаётся OPEN / DRAFT / NOT MERGED. Backend base `aa7e792555c19d798eafa0cae17d29b73ca12376` сохраняет INTEGRATED / VERIFIED; общая **M1.2 — REVIEW**, не INTEGRATED/VERIFIED. Полный receipt: `docs/reviews/M1_2_UI_C0_PREMERGE.md`.

Последовательность dispositions C0: **C8-M1.2-UI-01/02 CLOSED** на `b74da6662c23a5a1affb7157016eb8a36a338007` по targeted C8; **C8-M1.2-UI-04 CLOSED** на `c1e1e480f7ef61447c6b802fe142399a8a328fcf` после четырёх успешных адресных C8 regressions; **C8-M1.2-UI-05 CLOSED** на текущем `7821aae…` после независимой проверки барьеров readiness/start/completion. Новых блокеров C8 не сообщил. Прежние C0 dispositions по Bootstrap DTO/UUIDv7/fault-A/safe diagnostics сохранены; одинаковые цифровые номера C0 и C8 не объединяются в одну находку.

Последний C8 лично проверил exact object/tree/ancestry, one-file test-only delta, Node 24.8.0/npm 11.6.0 и subprocess path; locked install/typecheck, 3 targeted processes (каждый 2 passed / 21 filtered), 1 full frontend process (30 passed), build и clean source/index. Новый DB/Playwright прогон C8 не выполнял. Серия C5 10+3 — received report; raw logs не проверены C0. Исторический C8 29 passed / 1 failed на `c1e1e…` не стирается; конечная зелёная серия не гарантирует отсутствие всех будущих flakes. White-box listener barrier принят для ограниченного test-only review.

CI `35358909227`, attempt 1, pull_request — SUCCESS: foundation `105645004565`, browser `105645004072`, clean-source в обоих jobs. 105 Python non-integration + 105 PostgreSQL + 30 frontend + 6 Playwright = **246 cases** без повторного подсчёта frontend при browser build. Checkout `fcab2583010bb6cece456d8daaba239217bc78ef` — virtual test-merge с тем же tree, не интеграция в main. Artifact `10553656868`, ZIP SHA-256 `93ef3671f2e5e86242857f8b5c998910c1a759a53c0ec7ceefd06204603b1de0`; C0 проверил архив, 108-file tree/modes, tested SHA, clean worktree и 11 оригиналов. При оформлении повторно прочитаны refs/run/jobs и сохранённые source bytes; новых локальных Vitest/DB/Playwright прогонов C0 не заявляет.

C8-M1.2-UI-03 (P3) остаётся принятым ограничением evidence, не доказательством authenticated A→B browser isolation. Fault A означает delivered replacement cookie + lost body, не loss of Set-Cookie. Новые auth/busy гонки проверяются RTL, не расширением шести browser journeys. Production/реальные данные/Architecture Freeze/M1.3 не включаются.

Ранее неисполненный UI-04 transfer оставил этот реестр на точном preimage `c3b8cd680e160e2722d2c81bee7e5c5a3f71e6c549a61d132ad258804feb326a`; расхождение исполнения не диагностировано до конкретной причины. Новый единый pre-merge пакет заменяет только прежнее НЕВЫПОЛНЕННОЕ поручение на перенос, сохраняя решения C0. Отдельно старый transfer не запускать. Исторические OPEN/CHANGES_REQUESTED ниже описывают прежние snapshots и не отменяют этот текущий disposition.

Разрешён только точный механический перенос четырёх документов: реестр, M1_HANDOFF, интеграционные metadata IMPL-002 и UI C0 pre-merge receipt. Реализация, тесты, migrations, contracts, locks, CI/Compose и canonical originals неизменны. После scope-check, SUCCESS обоих jobs последнего опубликованного docs head и неизменного base main C0 разрешает пользователю **Create a merge commit PR #8**, без squash/rebase/force-push/auto-merge/обхода protections. При неожиданной delta/base — остановка и C0. Затем обязателен отдельный actual main CI с foundation/browser; только после его проверки C0 фиксирует полную M1.2 INTEGRATED/VERIFIED. Дополнительный C8 review этой точной docs-only delta не нужен; M1.3 остаётся TODO / не выдана.

### M1.2 — C0: независимое UI-review C8, ограниченная доработка / 2026-09-18

Проверенный UI snapshot: `8f3cb8067d671122c31368ad45614f87a6b14cd6`, tree `b3ef79f919ce3bd90be1f33e89caa12b7447cfd8`, PR #8 `codex/-ui-business-console` → `main`, OPEN / DRAFT / NOT MERGED. Backend base `aa7e792555c19d798eafa0cae17d29b73ca12376` сохраняет INTEGRATED / VERIFIED; M0/M1.1 — VERIFIED. Общая M1.2 — IN_PROGRESS, UI возвращён C5 на ограниченную доработку. **CHANGES_REQUESTED — вердикт review, не новый статус задачи или архитектуры.** Merge не разрешён, M1.3/production не выданы.

C0 принимает вывод C8: **C8-M1.2-UI-01 — P1 / OPEN** (pending logout intent после второй неоднозначной logout-попытки не учитывается явным session recheck) и **C8-M1.2-UI-02 — P1 / OPEN** (устаревший session response может заменить более новое auth-состояние из-за отсутствия request ownership на success path). C8 воспроизвёл UI-01 временным синтетическим Vitest probe; UI-02 обоснована code review, отдельный выполненный probe для неё в отчёте не заявлен. C0 сверил опубликованные App.tsx и UI-контракт; нового локального Vitest/Playwright/PostgreSQL-прогона C0 не выполнял. Конкретная эксплуатация, обход backend authorization/RLS или утечка production-данных не установлены.

C0-M1.2-UI-03/04 — CLOSED на reviewed snapshot (Bootstrap DTO и UUIDv7). C0-M1.2-UI-05 — CLOSED для описанного fault-A recovery-теста. C0-M1.2-UI-06 — CLOSED на проверенном пути безопасной диагностики, не общая гарантия отсутствия любых утечек в любых логах. C8-M1.2-UI-03 — P3, принято как ограничение evidence: tampered Workspace проверяется anonymous-запросом после неверного пароля, не authenticated cross-Workspace browser-тестом. Fault A охватывает delivered replacement cookie + lost response body, не потерю Set-Cookie. Эти ограничения не назначены новыми блокерами.

Существующий CI `35341271140`: foundation `105587472030` и browser `105587471804` — SUCCESS; 105 Python non-integration + 105 real PostgreSQL + 19 frontend + 6 Playwright = 235 tests. Checkout `0941d59e173d931f0cb1c556403e4c4f66b0540f` — виртуальный PR merge, не интеграция. Green CI не отменяется, но отсутствующие repeated-logout/out-of-order regressions не считаются покрытыми. C8 использовал received C0 evidence и локальный Node 20, не выдавал это за собственный Node 24/DB/browser run.

Разрешена одна доработка C5: logout-intent transitions + auth request ownership и deterministic RTL regressions, без изменения принятого backend/API/DDL/зависимостей или расширения milestones. Нужен новый полный CI обоих jobs для исправленного head, затем targeted C8 re-review изменённой UI state-machine delta. Повторный полный backend review и произвольные повторения прежнего green run не требуются. Закрытие новых P1 и интеграция остаются решениями C0 после evidence.

Этот текст — решение C0; C5 разово разрешён его точный механический перенос и две согласованные замены текущего summary/строки M1.2. Прочие строки реестра и история неизменны. Исполнитель не получает права объявлять P1 CLOSED, UI VERIFIED или сливать PR.

### M1.2 — C0: backend принят, выдан UI C5 / 2026-09-18

**Backend-срез M1.2 — INTEGRATED / VERIFIED** на `aa7e792555c19d798eafa0cae17d29b73ca12376`, tree `77ddd22af30ef07afa89f61e96e1066ba4be8692`. PR #7 фактически слит, push/main run `35321610083`, job `105525139486` — SUCCESS; 91 non-integration + 105 real PostgreSQL + 3 frontend = 199 passed. C0 проверил ZIP SHA-256 `548b8824dfda4c0c80e0ea4819a460ef9a2042c20e58d192101069ffed6341bb`, tested actual merge, 94-file tree/modes, clean worktree, 11 оригиналов и точную документационную дельту. Receipt: `docs/reviews/M1_2_BACKEND_C0_ACCEPTANCE.md`.

C0 явно выдаёт **C5: login/logout/session-expired/recovery UI и реальный browser journey** от указанного полного API SHA. Общая **M1.2 — IN_PROGRESS**: переход от REVIEW завершённого backend к исполнению оставшейся UI-части, не отмена backend-приёмки и не новый milestone. Целевая ветка нового UI PR — main; предпочтительное имя c5/m1-2-login, допустима автоматически созданная Codex ветка с зафиксированным фактическим ref. PR #7/#6 не открывать заново. M1.3 — TODO/не выдана, production не включать.

C8-M1.2-01/C0-M1.2-04 и C0-M1.2-01/02/03 CLOSED для принятого snapshot. C8-M1.2-02 учтено контрактом; UI обязан восстановить фактическую сессию после неоднозначного HTTP-ответа без ложного logout success/слепого replay. C8 в re-review не скачивал private artifact и не запускал PostgreSQL; C0 отдельно проверил предоставленное evidence и новый actual main run.

Детальный C5 scope фиксируется выданным заданием C0 и docs/tasks/M1_2_UI_CONTRACT.md: responsive Business Console, защищённое чтение Business, typed API consumer, CSRF только в памяти страницы, отказ от прямой БД/подмены permissions, отдельная непубличная по данным Ops shell. Frontend tests + Playwright/Chromium browser gate через реальный API/PG; узкие тестовые CI/Compose/fixture изменения разрешены, runtime backend/DDL/security contract неизменны. Закреплённые frontend runtime dependencies не обновлять массово. Локальный Docker на компьютере пользователя не требуется.

Этот раздел и точные сопровождающие документы сформулированы C0; C5 разово разрешён механический перенос первым отдельным documentation commit своего нового PR, затем UI-реализация. Отдельный предварительный docs PR/merge перед началом C5 не требуется. Реестр не объявляет UI/всю M1.2 VERIFIED заранее. Последующие статусы — решение C0 по фактическому evidence.

### M1.2 — история решения C0 перед интеграцией / 2026-09-18

Backend review: **PASS; разрешено оформление и интеграция** проверенного head `194ea3cfa3f0aa9b8f271590a26ca3857ade3e54`, tree `799f271cbfc1c8815136828da35f9a32ef58b16e` (93 файла до этого документационного изменения). Единственный implementation PR — **#7**, `codex/-m1.2-r2` → `main`; исходный принятый base — `5c7188915fa219d9d6906569e2341632e4969651`. PR #6 — история контрактов и переноса, не вторая реализация и не отдельный кандидат на merge.

Статус задачи **M1.2 — REVIEW**, не INTEGRATED/VERIFIED. Backend ещё ожидает фактического merge и проверки push/main; C5 пока не выдан. Это части одной M1.2, не новые milestones. M0/M1.1 остаются VERIFIED; M1.3 — TODO, не выдана.

C0 принимает переданное пользователем заключение targeted C8 PASS для точного head/tree выше: новых блокеров нет. **C8-M1.2-01 и C0-M1.2-04 — CLOSED на этом snapshot. C8-M1.2-02 — учтено контрактом, неблокирующее; recovery UX остаётся требованием к C5.** C0-M1.2-01/02/03 также закрыты по опубликованным исправлениям и привязанному CI. Закрытие находок не означает уже выполненную интеграцию или завершение UI.

CI `35248449942`, job `105294503581`, event `pull_request`: SUCCESS; **91 non-integration + 105 real PostgreSQL + 3 frontend = 199 passed**. Tested checkout `c99d9cc7e781fd9acf20ae7276761336e38b99d1` — виртуальный test-merge, не actual main merge. Его tree совпал с implementation tree. Artifact `10508471245`, ZIP SHA-256 `b80c4c000e1aefe47ea6f2303b49d58d9f6cdb5c2355c3beea046903f4121c22`. C0 проверил архив, tested SHA, пустой worktree, tree/modes и 11 неизменённых оригиналов; новый локальный PostgreSQL run C0 не заявляется.

C8 самостоятельно проверял код и локальные targeted/non-integration suites, но не скачивал private artifact и не запускал новый PostgreSQL в re-review. DB/ZIP evidence передано C0. Это не второй независимый DB run и не формальное GitHub APPROVED от другого аккаунта. Отдельный C2 review не заявляется; C0 проверил DDL/grants, C8 — их security scope.

C0 подготовил только четыре документационных изменения: этот реестр, M1_HANDOFF, статус IMPL-002 и `docs/reviews/M1_2_BACKEND_C0_PREMERGE.md`. Исполнитель Codex вправе перенести только точный подготовленный текст. Код, тесты, migrations 0001/0002/0003, contracts JSON, lockfiles, workflows и архитектурные оригиналы не меняются. Повторный C8 review не требуется для этой точной документальной дельты; новый полный CI её опубликованного head обязателен.

После проверки точной docs-only дельты и зелёного CI текущего опубликованного head C0 разрешает **обычный merge commit PR #7**, без squash/rebase/force-push/обхода защит. Разрешение не распространяется на неожиданные изменения кода или новый base main. Далее C0 проверяет actual merge SHA, дерево и отдельный push/main CI. Только затем выдаётся C5 точный принятый API SHA. Нельзя выдавать за него текущий PR head или виртуальный test-merge.

Предыдущие разделы M1.2 ниже — история решения на прежних snapshots. Их BLOCKED/CHANGES_REQUESTED и требования доработки заменены данным решением для указанного head; история не удалена. Подробное решение и границы: `docs/reviews/M1_2_BACKEND_C0_PREMERGE.md`.

## Исторические evidence и решения (не текущие инструкции)

### Evidence приёмки M1.1

PR: https://github.com/Elefesys/ai-service-manager/pull/3
Actual merge/head CI: `b480d864a246cb0573b40fa5211f66625a71de91`.
Main run: https://github.com/Elefesys/ai-service-manager/actions/runs/35015308300
Event `push`, branch `main`, job `104537130545` (`foundation`), все шаги SUCCESS.
Artifact `10415043854`, name `m0-verification-35015308300`.
ZIP SHA-256: `b0b23c7b795f7084201a804a9285ad7634106627c9f5366c284d0b2f77287cc0`.

C0 скачал artifact и подтвердил SHA-256, tested-commit actual merge, пустой worktree-status, Git tree всех 74 файлов с modes и 11/11 архитектурных оригиналов против исходных вложений. Дерево совпало с C8-reviewed head. Новый main CI — отдельный выполненный run интеграции, не прежний виртуальный PR merge.

Результат: **24 non-integration + 62 real PostgreSQL + 3 frontend = 89 passed**. 62 = 48 прежних DB cases + 8 неизменённых C8 + 6 guard cases. Полный lint/format/mypy/types, fresh/M0 upgrade/replay/disposable downgrade/re-upgrade, readiness 0002, OpenAPI, wheel/static assets reproducibility, Docker/HTTP/proxy smoke и clean-source gates прошли. Повторные прогоны не суммируются в число tests.

Документ приёмки: `docs/reviews/M1_1_C0_ACCEPTANCE.md`. Ограниченный контракт C1: `docs/tasks/M1_1_CONTRACT.md`, `contracts/tenancy.v1.json`. Новые docs не меняют код/DDL/guards и не создают M1.2 реализацию.

## История C8-M1.1-01 — закрыта, не текущий блокер

Первоначальный C8 review: CHANGES_REQUESTED на `84d94b2187787c654928ac11b7e4d411970b2b0c`; P2 AUTOCOMMIT публиковал Python context без общей физической транзакции. Это не доказанная cross-tenant утечка. Собственный C8 PostgreSQL run `34987895881`, job `104444620955`: 55 integration passed, 1 failed; исходные 48 DB cases и 7 новых C8 прошли. Artifact `10403814298`, SHA-256 `2b4afb189a0724a8346e4941d006613e8020c808145ba3b6569a46ca0ce0afd7`. Последующие pipeline gates после failure не считались выполненными.

C0 coordination `0474594532aaada1368b4cdd11834bdd6e53b74d` записал ограниченное исправление в этот реестр. C2 fix `61c5f81c7ea9905a71c3d93ea13fe284d0e2545b` добавил actual-driver AUTOCOMMIT rejection до публикации, same-connection Workspace/XID/fence/INTRANS check, все 8 C8 cases и 6 новых tests. Первый correction run `34993878294` выявил ошибку настройки одного нового recovery test; `fa98e714d78485f8d07108294263c89d90a6e7f0` исправил только источник normal engine, не assertions или production guard.

Полный green C2 run `34994578775`, job `104467480316`, artifact `10406734324`, SHA-256 `c89dbba840903f8e8e935c0d367a1af0077a9fa76112c40078ebc371356910ef`: 89 tests и все gates. Его tested PR merge `05326998fc070aad35cc64307d678e10fc13d86d` не был main integration.

Отчёт C8 targeted re-review от 16 сентября 2026: **PASS**, устранено на fa98e714…, новых блокеров нет. SHA-256 исходного пользовательского файла отчёта: `4fcdd7ff1a44d0979cfea7d7967409a96737962ba3fbbbaa73c34a50268dbd57`. C8 независимо проверил код, тесты и existing CI/tree, но **не запускал новый PostgreSQL run в re-review**. C0 принял закрытие (PR review `5214994803`), сверил текущие refs/код/evidence, затем выполнил expected-head integration и проверил отдельный main run выше. Прежние CHANGES_REQUESTED и запрет merge относились к неисправленному snapshot, теперь заменены этим решением. Ошибки в истории не переименованы в успешные прогоны.

C8 test-only PR #4 закрыт без merge; отдельная ветка не является текущим кодом. Исходный файл 8 tests перенесён без изменения, SHA-256 `114f67314af6997aa11064cc786bea0da196f87abf6698b2ae38c281857d0737`. Повторный cherry-pick не нужен. Ни одна принятая миграция/архитектурная версия не переписана.

## История M0

Исходный README-only main: `c74db484b483fccaef7b4124b418a91979cb4be6`. PR #1 merge `1d7bb4fa0567bdd263d7910492ecf217696642de`, head `8639812ce71f5cce8f2b2ed051ff01fea67d5157`. Main run `34970531911`, job `104385439116`, artifact `10396772645`, ZIP SHA-256 `e1702634f918fb92c1a361ee5ac49a762ed58dc6b125ee85c75dd35efd2f1755`: 20 unit/fixture/import + 7 DB + 3 frontend = 30 passed, все gates. Приёмка C0, не независимый C8 review. PR #2 documentation-only merge `7eaa9aa63b3f27215f6eb970fb9eb857fd291f62`, main run `34972872410` SUCCESS; это исходный base M1.1.

11 оригиналов импортированы в `395b760175871a3d6cde10b8e01e1f9364e3bd57`, import run `34968001558`, artifact `10395434061`, SHA-256 `fd89f2dc453e0848341b55e93565779393e772ec682a607836af267407726751`. Оригиналы/manifest сохраняются; опечатка import SHA исправлялась только в review-документе. Bootstrap `34889055896` сформировал locks в `76fd251d2b323986306731505ce59773886e5ca7`, затем mypy/BaseSettings fix `c89b839c56d14c184650423a18ec35d1fc22de41` без отключения strict typing. Ранние runs `34889375796`/`34889853771` с 25 tests относятся к старым snapshots; промежуточные source failures остаются историей. Подробные предыдущие версии этого же реестра сохранены в Git, не в другом активном реестре.

## История — ограничения и очередь migration на этапе M1.2

App пока LOCAL/TEST. M1.1 — tenant foundation; backend M1.2 с auth adapter уже принят в main `aa7e792555c19d798eafa0cae17d29b73ca12376`; UI PR #8 ожидает интеграции и отдельного main CI. AuthenticatedAccount создаётся только после проверки server session; UUID не аутентификация. Same-Workspace/different-Client authorization не пройдена: Client tables ещё нет. Runtime credentials/arbitrary Python/SQL compromise не покрываются одной RLS; application authorization обязательна.

Миграция `0003_auth_sessions.py`, revision `0003`, down_revision `0002`, уже интегрирована и проверена с backend M1.2 на `aa7e792555c19d798eafa0cae17d29b73ca12376`. IMPL-002 принят C0 для ограниченной LOCAL/TEST реализации, не как новый domain ADR или production policy. 0001/0002/0003 не изменяются при оформлении. Следующая migration пока не резервируется: C5 работает с уже принятым API, не создаёт DDL.

M1.3 local entitlements/Audit, M2 Inbox/Outbox/Jobs и остальные capabilities не реализованы. Нет live provider calls, Object Storage, production backup/restore, полной vulnerability/security certification, MFA или production telemetry. Architecture Freeze v1.0 pending. M1.1 verification не означает весь M1/Pilot готов.

Запуск на ПК пользователя не выполнялся; новые full runs выполнены GitHub Linux/amd64 Docker runner. Reproducibility подтверждает locked inputs и wheel/assets bytes, не идентичность OCI metadata между CPU/builders. Старые deprecation/Docker warnings остаются сопровождением C6, не скрытыми блокерами. Реальные данные мастера, секреты провайдеров и расходы для следующего auth-среза не требуются.

## M1.2 — C0: частичный handoff и блокеры / 2026-09-16

M1.2 — **BLOCKED**, не REVIEW готового backend и не INTEGRATED/VERIFIED. M0/M1.1 остаются VERIFIED. C5 и M1.3 не запускать. C0 проверил PR #6, main, полный diff трёх опубликованных документов, AGENTS/M1_HANDOFF и применимые Spec/ADR. Явной смены канона в предложенных документах не установлено; auth protocol/library/TTL/grants остаются предложением, не принятой реализацией или security approval.

Проверенный исходный base/main: `5c7188915fa219d9d6906569e2341632e4969651`. Pre-DDL/current contract head до этой записи C0: `7527154650b99958b5cfc0f4bfdd9ea135f7fa21`, tree `d0f785b96eea45b451d09dd71864322e2591af2c`. PR #6 открыт, DRAFT, NOT MERGED; его исходный diff содержит только M1_2_AUTH_CONTRACT.md, IMPL-002-auth.md и auth.v1.json. Эта запись C0 меняет только существующий реестр на ветке c1/m1-2-auth. Результирующий coordination commit не является implementation head; исходный base задачи не меняется.

По отчёту C1, публикация implementation через create_tree остановлена сообщением: «Этот вызов инструмента был заблокирован OpenAI, поскольку мы не смогли определить статус безопасности запроса». C0 не воспроизводил этот вызов, не установил внутреннюю причину и не публиковал заблокированный payload иным путём. Не трактовать это как подтверждённый GitHub 403, нехватку repository permissions или доказанный дефект auth-кода. Сохранить исходную диагностику; дальнейшая публикация требует разрешения блокировки штатным порядком, без обхода защитного решения.

Второй блокер: C1 сообщает `sh scripts/ci.sh` → exit 127 / `docker: not found` до DB/tests. Локальные compileall/import/uv lock --check --offline по отчёту не являются pytest/mypy/установкой зависимостей или проверкой PostgreSQL. C0 подтвердил существующий remote CI run `35020860138`, pull_request на контрактном head, SUCCESS. Это evidence опубликованных контрактов и старого runtime, не неопубликованной миграции 0003/auth patch. Отсутствие локального Docker не доказывает недоступность штатного GitHub Actions runner. Новый implementation CI/tested SHA отсутствует.

В этой передаче C0 получил отчёт, не сам архив C1_M1_2_UNVERIFIED_HANDOFF.zip или M1_2_UNVERIFIED_IMPLEMENTATION.patch. Заявленный C1 patch SHA-256 `c9affad410bc9df12579d11cc10f2260f2b80263b16fbcef4ec397edcc0984f6` не перепроверен C0; код/DDL/lockfile/secret scanning не выполнены. Запросить существующие сохранённые артефакты для чтения/review и диагностики, не как разрешение опубликовать заблокированный код. Не реконструировать отсутствующий patch по prose.

Пункт C0 для проверки совместимости: принятый tests/test_postgres.py, test_real_postgres_capabilities_and_roles, содержит точное равенство семи таблицам M0/M1.1; файл не перечислен среди 23 путей в отчёте C1. При сохранении этого assertion и добавлении auth_credentials/auth_sessions тест не пройдёт. Это статический вывод из base + отчётного перечня, не запущенный auth regression и не подтверждённая проверка самого patch. Проверить реальный diff. Разрешена узкая адаптация этого expected table set к двум заявленным auth-таблицам, с сохранением точного контроля отсутствия лишних таблиц и всех role/RLS/pgvector assertions. Не удалять или skip/xfail старые тесты. Generated OpenAPI, по отчёту C1, также ещё не обновлён.

Возобновление: сохранить тот же PR/ветку и эту запись; дополнить безопасную диагностику блокировки и передать существующие файлы для read-only review. После штатного разрешения публикации и готовности исполняемой LOCAL/TEST среды нужен опубликованный implementation commit, generated OpenAPI, полные old+new real-PostgreSQL/API/session/security tests и успешный scripts/ci.sh. Только затем C0/C2/C8 review и отдельный принятый API SHA для C5. Архитектура, миграции 0001/0002 и M1.1 guards не меняются; новая рабочая ветка/PR, новый milestone или переход к UI не требуются.

## M1.2 — C0: решение по независимому review C8 / 2026-09-17

Текущий статус backend-кандидата: **REVIEW**, результат **CHANGES_REQUESTED**. Единственный активный implementation PR — #7 (`codex/-m1.2-r2` → `main`), OPEN / DRAFT / NOT MERGED. PR #6 и `c1/m1-2-auth` сохраняются как история контрактов/переноса; их не сливать и не продолжать как вторую реализацию. Исходный base: `5c7188915fa219d9d6906569e2341632e4969651`. Проверенный head: `7012bf586166d35ad82919087c0f68a6f3eb92ee`, tree `687b548f05ef45be8ad4dbb52960d523efee45b5`. Coordination `7bf818bdfd8b156620c840d5d7211087113d9fb5` сохранён в истории.

Ранее записанные отсутствие публикации и отсутствие полного auth CI больше не являются текущими блокерами этого head. Реализация опубликована через интерфейс Codex; run `35234140772` (workflow_dispatch, job `105245591311`) успешно выполнил 60 non-integration + 105 real PostgreSQL + 3 frontend = 168 tests и все обязательные gates. C0 ранее проверил artifact `10503061021`, ZIP SHA-256 `0506590fdc66ccf69f8e5f35977bb5b137af49d0ffa4ef7f17b35eac0f8bdffa`, tested commit/tree и clean worktree. Старые разделы BLOCKED — история, а не основание повторно переносить R1/R2 или обходить защитные ограничения.

C0 принимает находку **C8-M1.2-01, P2**: auth_hosts и AuthBoundary сравнивают только hostname, теряя port. C8 независимо воспроизвёл допуск `Host: localhost:9999` при единственном origin `http://localhost:8000`: внутреннее ASGI-приложение вернуло 204 вместо boundary 403 ORIGIN_DENIED. C0 подтвердил причину по текущему коду. Это не подтверждённый обход Origin/CSRF, authentication или RLS и не доказанная cross-tenant утечка. Исправление — точный allowlist нормализованных authorities, явный Compose upstream `api:8000`, отрицательные и положительные regression tests; без новых DDL/зависимостей или изменения канонических ADR.

**C8-M1.2-02, P3 — неблокирующее замечание:** после DB commit возможна потеря HTTP response/Set-Cookie. Добавить в контракт для C5 восстановление после неопределённого результата; не обещать rollback по transport error или атомарную/ровно однократную доставку cookie. Не переносить cookie до commit и не менять session/rotation/expiry semantics ради этого пункта. Frontend здесь не реализуется.

C8 лично повторил importer, OpenAPI check, lint/types, 60 non-integration tests и Host probe на точном snapshot. Новый PostgreSQL run и скачивание private CI artifact reviewer не выполнял; использовал переданные сведения C0. C0 в этой проверке не запускал новые PostgreSQL/pytest tests. Его действия: read-only сверка PR/head/tree, config/http, канона и сохранённого CI source archive. Сохранность фактических migrations/versions/0001_foundation.py и 0002_tenant_foundation.py отдельно проверена по bytes принятого base.

Разрешённый следующий шаг — ограниченная доработка C1 в той же опубликованной ветке, полный CI нового head через GitHub Actions и targeted C8 re-review. Старый SUCCESS не переносится на будущий commit. M0/M1.1 остаются VERIFIED; M1.2 не INTEGRATED/VERIFIED, вся задача требует также C5. M1.3, C5 и production не запускать.

Эта запись сформулирована C0. Исполнителю Codex разово разрешён только её механический перенос и указанная замена строки M1.2; решения о дальнейших статусах остаются за C0. Запись не закрывает C8-M1.2-01 и не является разрешением merge.

## M1.2 — C0: CI Host-fix и остаточный parser case / 2026-09-17

Backend остаётся **REVIEW / CHANGES_REQUESTED**, не INTEGRATED/VERIFIED. Проверен новый published head `e7e3d43fe8874ec4d87eaea1489cf0ba42955eea`, tree `ad4c9684c954834d243c0c9b5c0ef9977f3f3e66`; PR #7 DRAFT/OPEN/NOT MERGED. Run `35244842457`, job `105282274085`, event pull_request — SUCCESS: 75 non-integration + 105 PostgreSQL + 3 frontend = 183 tests, все gates. CI checkout `1365994e2099223bb5cae9416388dfee204c0044` — виртуальный test-merge, не main integration. Artifact `10507325963`, ZIP SHA-256 `bd455803d033d6059edf3f8fdd9b2c47c39988e52c131114e6cf205843013288`; C0 проверил архив, 93-file tree/modes, tested commit, чистый worktree и 11 оригиналов. Предыдущая coordination delta перенесена строго без самовольного закрытия находок.

Портовая часть C8-M1.2-01 исправлена; C8-M1.2-02 дополнена в контракте C5 (recovery после неоднозначного HTTP response без обещания rollback/exactly-once). Однако C0 нашёл **C0-M1.2-04, P2 — неполная fail-closed проверка malformed Host**: normalize_authority принимает `localhost:8000?`/`localhost:8000#` и `api:8000?`/`api:8000#`. Пустые query/fragment маскируют присутствие URL-разделителя; вся исходная строка не сверяется с authority. Изолированный вызов неизменённых boundary definitions пропустил их в marker app (204/inner_calls=1), правильные negative ports отказали (403/inner_calls=0). Это не демонстрация обхода authentication/CSRF/RLS, утечки или эксплуатации всей HTTP server/proxy связки. Нового locked pytest/PostgreSQL запуска C0 не делал; probe выполнен на Python 3.13.5/local dependencies и отдельно оговорённом AST-only boundary, не full app.

Следующий шаг C1: подтвердить regression штатными импортами на exact head, запретить discarded query/fragment delimiters и прочие остатки вне authority до нормализации, сохранить 183 прежних cases и добавить отрицательные raw-header regressions, затем новый полный CI на том же PR. Точечный scope — config.py, auth tests, при необходимости точное уточнение auth contract; DDL/dependencies/tenancy/session semantics неизменны. После исправления — targeted C8, затем решение C0 об интеграции. C5/M1.3/production не запускать, PR #6 не продолжать как вторую реализацию. Эта запись — решение C0, механический перенос разрешён; права самостоятельно закрывать находки/принимать M1.2 исполнителю не передаются.


## C0 — PR #10 post-merge и восстановление передачи R2 (2026-09-19)

C0 проверил фактический merge PR #10: `049b212f135f09c025d2f81badc810fa7c2c9d13`, tree `721b205f2cdc8ba8405ef47d001f2e4e82e286f9`, push/main run `35422383973`, attempt 1, SUCCESS. Foundation job `105842308563`: 105 Python + 105 PostgreSQL + 30 frontend; browser job `105842308489`: 6 passed. Оба clean-source gates PASS. ZIP artifact `10578235228`, SHA-256 `69b5d0ceb07d709a2121c38c1a3c09c022b5c8a9ce7a012571514194501e8307`; 109 файлов/modes точно совпали с ранее принятым maintenance tree. Это проверенное C0 GitHub CI evidence, не новый локальный application run.

`C0-M1.2-E2E-01` — CLOSED / INTEGRATED / VERIFIED в границах этого исправления. M1.2 сохраняет приёмку; исторический исходный base M1.3 остаётся `28c289ce6f77e33676cfa416585cc0e20c0be4e3`. Новый main не является разрешением DDL или доказательством M1.3.

R2 C1 ещё не получена. Сообщение Codex «не удалось создать продолжение» не доказывает контекстный лимит, исчерпание quota или safety block. C0 заменяет способ передачи: новая cloud-задача с PR #9 как контекстом; один временный текстовый файл `docs/tasks/C1_M1_3_R2_RESUME.txt` допускается только для переноса полного поручения и удаляется из итогового tracked tree. Архитектурные решения D-01…D-13 не меняются; итоговая дельта от reviewed `f4fb513…` — только реестр, C0 disposition и контракт R2. Без merge/rebase/force-push, нового конкурирующего PR или изменения кода. Runtime M1.3 остаётся NOT AUTHORIZED; контракт R2 ждёт C0/C2 review.

</details>

</details>

</details>

</details>
