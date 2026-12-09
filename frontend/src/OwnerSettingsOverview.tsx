import { FormEvent, useEffect, useState } from 'react';
import type { Business } from './api';
import { BillingError, billingApi } from './billing-api';
import type { Billing } from './billing-api';
import { PublishedDuration } from './ConfigurationPanel';
import type { ActiveProjection, KnowledgeState } from './configuration-api';
import { connectionState, MessagingError, messagingApi } from './messaging-api';
import type { Connection } from './messaging-api';
import { OwnerSettingsReadError, readOwnerUsage } from './owner-settings-api';
import type { OwnerUsage, UsagePeriod } from './owner-settings-api';
import type { OwnerState } from './portfolio-api';

export type PublishedSettings = { active: ActiveProjection; knowledge: KnowledgeState; portfolio: OwnerState };
type Props = {
  workspace: string;
  business: Business;
  published: PublishedSettings | null;
  loadingSettings: boolean;
  refreshSettings: () => void;
  openSources?: () => void;
  expired: () => void;
  accessDenied: () => void;
};

// undefined is a live read, null is an unavailable result, and a successful
// empty response retains its own meaning.
type Read<T> = T | null | undefined;
const utc = new Intl.DateTimeFormat('ru-RU', { dateStyle: 'medium', timeStyle: 'medium', timeZone: 'UTC' });
const quantities = new Intl.NumberFormat('ru-RU');
const usageLabels = { DIALOGUE: 'Диалоги', VISION: 'Анализ изображений', EMBEDDING: 'Эмбеддинги' };
const entitlements: Record<string, string> = { 'messaging.manual_send': 'Ручные ответы в переписке' };

function UtcTime({ value }: { value: string }) {
  return <time dateTime={value}>{utc.format(new Date(value))} UTC</time>;
}

function defaultPeriod(): UsagePeriod {
  const to = new Date();
  to.setUTCMinutes(0, 0, 0);
  to.setUTCHours(to.getUTCHours() + 1);
  const from = new Date(to);
  from.setUTCDate(from.getUTCDate() - 7);
  return { from: from.toISOString(), to: to.toISOString() };
}

async function telegramForBusiness(workspace: string, business: string, signal: AbortSignal) {
  const connections = new Map<string, Connection>();
  const cursors = new Set<string>();
  let cursor: string | null = null;
  do {
    const page = await messagingApi.connections(workspace, cursor, signal);
    for (const connection of page.items) {
      if (connection.business_id === business && connection.provider === 'TELEGRAM') connections.set(connection.connection_id, connection);
    }
    cursor = page.next_cursor;
    if (cursor && cursors.has(cursor)) throw new MessagingError(502, 'INVALID_RESPONSE');
    if (cursor) cursors.add(cursor);
  } while (cursor && !signal.aborted);
  return Array.from(connections.values());
}

function Publication({ settings }: { settings: PublishedSettings }) {
  const { active, knowledge, portfolio } = settings;
  if (!active.bundle || !active.published_at) return <p>Публикации ещё нет.</p>;
  const sources = knowledge.builds.find(build => build.build_id === knowledge.active_build_id);
  const works = portfolio.builds.find(build => build.build_id === portfolio.active_portfolio_build_id);
  return <>
    <dl className="owner-settings-facts">
      <dt>Редакция</dt><dd className="mono">{active.release_id}</dd>
      <dt>Активация</dt><dd>{active.activation_version}</dd>
      <dt>Опубликовано</dt><dd><UtcTime value={active.published_at}/></dd>
    </dl>
    {active.bundle.services.length ? <ul className="owner-settings-list">
      {active.bundle.services.map(service => <li key={service.id}>
        <strong>{service.name}</strong>{!service.active && <span className="muted"> · Неактивна</span>}
        <div><PublishedDuration policy={service.duration}/></div>
      </li>)}
    </ul> : <p>В редакции нет услуг.</p>}
    <p>Правил в редакции — {active.bundle.rules.length}</p>
    <p>{sources ? `Ревизий в опубликованном наборе — ${sources.revision_ids.length}`
      : knowledge.active_build_id ? 'Сведения об опубликованном наборе источников недоступны.' : 'У редакции нет набора источников.'}</p>
    <p>{works ? `Работ в опубликованном наборе — ${works.manifest.length}`
      : portfolio.active_portfolio_build_id ? 'Сведения об опубликованных работах недоступны.' : 'У редакции нет набора работ.'}</p>
  </>;
}

function WorkspacePlan({ billing }: { billing: Read<Billing> }) {
  if (billing === undefined) return <p role="status">Загружаем план…</p>;
  if (billing === null) return <p role="alert">Сведения о плане недоступны.</p>;
  return <>
    {billing.subscription ? <p><strong>{billing.subscription.plan.code}</strong> · редакция {billing.subscription.plan.revision}</p>
      : <p>Действующей подписки нет.</p>}
    {!!billing.decisions.length && <ul className="owner-settings-list">
      {billing.decisions.map(decision => <li key={decision.key}>
        {entitlements[decision.key] ?? decision.key} · {decision.type === 'LIMIT' ? `Лимит ${decision.limit}`
          : decision.type === 'ENABLED' ? 'Доступно' : 'Недоступно'}
      </li>)}
    </ul>}
  </>;
}

function UsageResult({ usage }: { usage: Read<OwnerUsage> }) {
  if (usage === undefined) return <p role="status">Загружаем использование ИИ…</p>;
  if (usage === null) return <p role="alert">Сведения об использовании ИИ недоступны.</p>;
  return <>
    <p>С <UtcTime value={usage.period.from}/> до <UtcTime value={usage.period.to}/>. Конец периода исключён.</p>
    <p className="muted">Источник — PostgreSQL. Сформировано <UtcTime value={usage.generated_at}/>.</p>
    {usage.observed_calls === 0 && <p>За этот период подтверждённых вызовов нет.</p>}
    <dl className="owner-settings-facts usage-counts">
      <dt>Подтверждённые вызовы</dt><dd>{quantities.format(usage.observed_calls)}</dd>
      <dt>С неизвестной стоимостью</dt><dd>{quantities.format(usage.unknown_cost_calls)}</dd>
      <dt>Резервы незавершённых попыток</dt><dd>{quantities.format(usage.pending_reservations)}</dd>
      <dt>Попытки без подтверждения вызова</dt><dd>{quantities.format(usage.unverified_attempts)}</dd>
    </dl>
    {!!usage.costs.length && <ul className="owner-settings-list" aria-label="Стоимость вызовов">
      {usage.costs.map(cost => <li key={`${cost.status}/${cost.currency}`}>
        <strong>{cost.amount.replace('.', ',')} {cost.currency}</strong> · {cost.status === 'CONFIRMED' ? 'Подтверждено' : 'Оценка'} · вызовов {quantities.format(cost.calls)}
      </li>)}
    </ul>}
    <details>
      <summary>Покрытие сводки</summary>
      <p>Сводка учитывает вызовы, подтверждённые сохранёнными сведениями об ответе или успешным исходом. Сохранённые счётчики токенов могут подтвердить ответ при неизвестной цене. Попытки без подтверждения и резервы показаны отдельно.</p>
      <ul className="owner-settings-list">
        {usage.coverage.map(item => <li key={item.kind}>
          {usageLabels[item.kind]} · вызовов {quantities.format(item.observed_calls)} · без известной стоимости {quantities.format(item.unknown_cost_calls)}
          {' · '}резервов {quantities.format(item.pending_reservations)} · без подтверждения {quantities.format(item.unverified_attempts)}
        </li>)}
      </ul>
    </details>
  </>;
}

export function OwnerSettingsOverview({ workspace, business, published, loadingSettings, refreshSettings, openSources, expired, accessDenied }: Props) {
  const [period, setPeriod] = useState(defaultPeriod);
  const [from, setFrom] = useState(() => period.from.slice(0, 16));
  const [to, setTo] = useState(() => period.to.slice(0, 16));
  const [periodError, setPeriodError] = useState('');
  const [refresh, setRefresh] = useState(0);
  const [telegram, setTelegram] = useState<Read<Connection[]>>();
  const [billing, setBilling] = useState<Read<Billing>>();
  const [usage, setUsage] = useState<Read<OwnerUsage>>();
  const businessId = business.id;

  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;
    function failure(error: unknown, unavailable: () => void) {
      if (signal.aborted) return;
      if ((error instanceof MessagingError || error instanceof BillingError) && error.status === 401) expired();
      else if ((error instanceof MessagingError || error instanceof BillingError) && error.status === 403 && error.code === 'ACCESS_DENIED') accessDenied();
      else unavailable();
    }
    void telegramForBusiness(workspace, businessId, signal).then(result => {
      if (!signal.aborted) setTelegram(result);
    }).catch(error => failure(error, () => setTelegram(null)));
    void billingApi.read(workspace, signal, 'plan').then(result => {
      if (!signal.aborted) setBilling(result);
    }).catch(error => failure(error, () => setBilling(null)));
    return () => controller.abort();
  }, [workspace, businessId, refresh, expired, accessDenied]);

  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;
    void readOwnerUsage(workspace, businessId, period, signal).then(result => {
      if (!signal.aborted) setUsage(result);
    }).catch((error: unknown) => {
      if (signal.aborted) return;
      if (error instanceof OwnerSettingsReadError && error.status === 401) expired();
      else if (error instanceof OwnerSettingsReadError && error.status === 403) accessDenied();
      else setUsage(null);
    });
    return () => controller.abort();
  }, [workspace, businessId, period, refresh, expired, accessDenied]);

  function choosePeriod(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const first = new Date(`${from}Z`), last = new Date(`${to}Z`);
    if (!Number.isFinite(first.valueOf()) || !Number.isFinite(last.valueOf()) || first >= last) {
      setPeriodError('Конец периода должен быть позже начала.');
      return;
    }
    setPeriodError('');
    setUsage(undefined);
    setPeriod({ from: first.toISOString(), to: last.toISOString() });
  }

  function refreshOverview() {
    setTelegram(undefined);
    setBilling(undefined);
    setUsage(undefined);
    setRefresh(value => value + 1);
    refreshSettings();
  }

  return <section className="panel owner-settings-overview" id="owner-settings" tabIndex={-1} aria-label="Обзор бизнеса">
    <div className="billing-heading"><h2>Обзор бизнеса · {business.name}</h2>
      <button type="button" className="secondary" onClick={refreshOverview}>Обновить обзор</button>
    </div>
    <div className="owner-settings-grid">
      <section aria-label="Опубликованные настройки">
        <h3>Опубликованные настройки</h3>
        {loadingSettings ? <p role="status">Загружаем редакцию…</p> : published ? <Publication settings={published}/>
          : <p role="alert">Сведения об опубликованных настройках недоступны.</p>}
        <div className="owner-settings-links">
          <a href="#owner-configuration">Открыть редактор настроек</a>
          <button type="button" className="secondary" onClick={openSources} disabled={!openSources || !published}>Открыть источники</button>
          {published && <a href="#owner-portfolio">Открыть портфолио</a>}
        </div>
      </section>
      <section aria-label="Telegram">
        <h3>Telegram</h3>
        {telegram === undefined ? <p role="status">Загружаем состояние связи…</p>
          : telegram === null ? <p role="alert">Сведения о связи недоступны.</p>
          : telegram.length === 0 ? <p>У бизнеса нет подключения Telegram.</p>
          : <ul className="owner-settings-list">{telegram.map(connection => <li key={connection.connection_id}>
            <strong>{connectionState[connection.state]}</strong>
            <div>{connection.observed_at ? <>Последняя проверка <UtcTime value={connection.observed_at}/></> : 'Наблюдений ещё не было'}</div>
            {connection.state === 'UNVERIFIED' && connection.observed_at && <small>Права требуют повторной проверки.</small>}
          </li>)}</ul>}
      </section>
      <section aria-label="План Workspace">
        <h3>План Workspace</h3>
        <p>План ASM общий для Workspace. Предоплата клиента учитывается в его заказе.</p>
        <WorkspacePlan billing={billing}/>
        <a href="#owner-billing">Подписка и возможности</a>
      </section>
    </div>
    <section className="owner-settings-usage" aria-label="Использование ИИ">
      <h3>Использование ИИ</h3>
      <form className="owner-settings-period" onSubmit={choosePeriod}>
        <label>Начало периода (UTC)<input type="datetime-local" required value={from} onChange={event => setFrom(event.target.value)}/></label>
        <label>Конец периода (UTC)<input type="datetime-local" required value={to} onChange={event => setTo(event.target.value)}/></label>
        <button type="submit" className="secondary">Показать использование</button>
      </form>
      {periodError && <p role="alert">{periodError}</p>}
      <UsageResult usage={usage}/>
    </section>
  </section>;
}
