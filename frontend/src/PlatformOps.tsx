import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError } from './api';
import { OpsDiagnostics } from './OpsDiagnostics';
import type { RecoveryAttempts } from './OpsRecovery';
import { SupportAccess } from './SupportAccess';
import { opsApi, type IncidentSelection, type JobFaults, type OpsWorkspaceListItem, type QueueHealth, type WorkspaceHealth } from './ops-api';

type Phase = 'checking' | 'signed-out' | 'active' | 'denied' | 'handover' | 'unavailable';
const sessionRecheckMs = 10_000;
const denial = 'Доступ к диагностике закрыт. Требуется действующая сессия оператора.';
const sourceUnavailable = 'Источник диагностики PostgreSQL недоступен.';

function isAccessFailure(error: unknown): error is ApiError {
  return error instanceof ApiError && (error.status === 401 || error.status === 403);
}

function rememberWorkspace(id: string | null) {
  window.history.replaceState({ ...window.history.state, opsWorkspace: id }, '');
}

export function PlatformOps() {
  const [phase, setPhase] = useState<Phase>('checking');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [csrf, setCsrf] = useState<string | null>(null);
  const lastSession = useRef<string | null>(null);
  const pending = useRef<AbortController | null>(null);
  const readiness = useReadiness();

  const begin = useCallback(() => {
    pending.current?.abort();
    pending.current = new AbortController();
    return pending.current;
  }, []);

  const closeDetails = useCallback((failure: unknown) => {
    pending.current?.abort();
    rememberWorkspace(null);
    lastSession.current = null;
    setCsrf(null);
    if (isAccessFailure(failure)) {
      if (failure.status === 401) {
        setPhase('signed-out');
        setError('');
      } else {
        setPhase((current) => current === 'active' || current === 'handover' ? 'handover' : 'denied');
        setError(denial);
      }
    } else {
      setPhase('unavailable');
      setError(sourceUnavailable);
    }
    setBusy(false);
  }, []);

  const activate = useCallback((nextCsrf: string) => {
    if (lastSession.current !== null && lastSession.current !== nextCsrf) rememberWorkspace(null);
    lastSession.current = nextCsrf;
    setCsrf(nextCsrf);
    setPhase('active');
    setError('');
  }, []);

  const adoptChangedSession = useCallback((nextCsrf: string) => {
    pending.current?.abort();
    activate(nextCsrf);
  }, [activate]);

  const recheck = useCallback(async () => {
    const controller = begin();
    try {
      const session = await opsApi.session(controller.signal);
      if (!controller.signal.aborted) activate(session.csrf_token);
    } catch (failure) {
      if (!controller.signal.aborted) closeDetails(failure);
    }
  }, [activate, begin, closeDetails]);

  useEffect(() => {
    void recheck();
    return () => pending.current?.abort();
  }, [recheck]);

  useEffect(() => {
    if (phase !== 'active' || busy) return;
    const interval = window.setInterval(() => void recheck(), sessionRecheckMs);
    const onVisible = () => {
      if (document.visibilityState === 'visible') void recheck();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      window.clearInterval(interval);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [phase, busy, recheck]);

  async function signIn(login: string, password: string) {
    const controller = begin();
    setBusy(true);
    setError('');
    try {
      const challenge = await opsApi.bootstrap(controller.signal);
      if (controller.signal.aborted) return;
      if (challenge.authenticated) {
        setPhase('handover');
        return;
      }
      const session = await opsApi.login(login, password, challenge.csrf_token, controller.signal);
      if (!controller.signal.aborted) activate(session.csrf_token);
    } catch (failure) {
      if (controller.signal.aborted) return;
      if (failure instanceof ApiError && failure.code === 'INVALID_CREDENTIALS') {
        setError('Неверный логин или пароль.');
      } else if (failure instanceof ApiError && failure.code === 'RATE_LIMITED') {
        setError('Слишком много попыток. Повторите вход позже.');
      } else {
        closeDetails(failure);
      }
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  async function signOut() {
    const controller = begin();
    setBusy(true);
    setError('');
    setPhase('checking');
    rememberWorkspace(null);
    lastSession.current = null;
    setCsrf(null);
    try {
      // Read the current cookie's CSRF so a lost login response can still be followed by logout.
      const current = await opsApi.bootstrap(controller.signal);
      if (controller.signal.aborted) return;
      if (current.authenticated) await opsApi.logout(current.csrf_token, controller.signal);
      if (controller.signal.aborted) return;
      setPhase('signed-out');
    } catch (failure) {
      if (!controller.signal.aborted) closeDetails(failure);
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return <>
    <section className="panel ops-readiness" aria-label="Готовность базы данных">
      <strong>Готовность базы данных</strong>
      <span role="status">{readiness}</span>
    </section>
    {error && <p className="banner" role="alert">{error}</p>}
    {phase === 'checking' && <p role="status">Проверяем сессию оператора…</p>}
    {phase === 'active' && csrf && <>
      <button className="secondary" type="button" onClick={() => void signOut()}>Выйти из Platform Ops</button>
      <WorkspaceDiagnostics key={csrf} csrf={csrf} onAccessFailure={closeDetails} onSessionChange={adoptChangedSession} />
    </>}
    {phase === 'unavailable' && <button className="secondary" type="button" onClick={() => void recheck()}>Проверить сессию</button>}
    {phase !== 'active' && phase !== 'checking' && <>
      {phase === 'handover'
        ? <section className="panel ops-login" aria-labelledby="ops-handover">
          <h2 id="ops-handover">Смена оператора</h2>
          <p>Завершите прежнюю сессию, чтобы войти под другой учётной записью.</p>
          <button type="button" disabled={busy} onClick={() => void signOut()}>Завершить сессию оператора</button>
        </section>
        : <>
          <OperatorLogin onLogin={signIn} busy={busy} />
          {phase !== 'signed-out' && <button className="secondary" type="button" disabled={busy} onClick={() => void signOut()}>Завершить сессию оператора</button>}
        </>}
    </>}
  </>;
}

function OperatorLogin({ onLogin, busy }: { onLogin: (login: string, password: string) => Promise<void>; busy: boolean }) {
  const [login, setLogin] = useState('');
  const [password, setPassword] = useState('');
  return <section className="panel ops-login" aria-labelledby="ops-sign-in">
    <h2 id="ops-sign-in">Вход оператора</h2>
    <form className="form" onSubmit={(event) => {
      event.preventDefault();
      void onLogin(login, password);
      setPassword('');
    }}>
      <label htmlFor="ops-login">Логин</label>
      <input id="ops-login" value={login} onChange={(event) => setLogin(event.target.value)} autoComplete="username" required maxLength={72} />
      <label htmlFor="ops-password">Пароль</label>
      <input id="ops-password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="current-password" required maxLength={128} />
      <button disabled={busy} type="submit">Войти в Platform Ops</button>
    </form>
  </section>;
}

function useReadiness() {
  const [label, setLabel] = useState('Проверяем…');
  useEffect(() => {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => {
      setLabel('База данных недоступна');
      controller.abort();
    }, 5000);
    void fetch('/health/ready', { cache: 'no-store', signal: controller.signal }).then(async (response) => {
      const result = await response.json();
      if (!controller.signal.aborted) {
        setLabel(response.ok && result.status === 'ok' && result.component === 'database'
          ? 'Проверка готовности пройдена' : 'База данных недоступна');
      }
    }).catch(() => {
      if (!controller.signal.aborted) setLabel('База данных недоступна');
    }).finally(() => window.clearTimeout(timeout));
    return () => {
      window.clearTimeout(timeout);
      controller.abort();
    };
  }, []);
  return label;
}

function WorkspaceDiagnostics({ csrf, onAccessFailure, onSessionChange }: {
  csrf: string;
  onAccessFailure: (failure: unknown) => void;
  onSessionChange: (csrf: string) => void;
}) {
  const [input, setInput] = useState('');
  const [request, setRequest] = useState<{ query: string; after: string | null }>({ query: '', after: null });
  const [selected, setSelected] = useState<string | null>(() =>
    typeof window.history.state?.opsWorkspace === 'string' ? window.history.state.opsWorkspace : null);
  const [items, setItems] = useState<OpsWorkspaceListItem[]>([]);
  const [next, setNext] = useState<string | null>(null);
  const [listing, setListing] = useState(true);
  const [listError, setListError] = useState('');
  const [detail, setDetail] = useState<WorkspaceHealth | null>(null);
  const [detailError, setDetailError] = useState('');
  const [refresh, setRefresh] = useState(0);
  const [incident, setIncident] = useState<IncidentSelection | null>(null);
  const recoveryAttempts = useRef<RecoveryAttempts>(new Map());

  useEffect(() => {
    const controller = new AbortController();
    void opsApi.workspaces(request.query, request.after, controller.signal).then((result) => {
      if (controller.signal.aborted) return;
      setItems((previous) => request.after ? [...previous, ...result.items] : result.items);
      setNext(result.next_after);
    }).catch((failure) => {
      if (controller.signal.aborted) return;
      if (isAccessFailure(failure)) onAccessFailure(failure);
      else {
        setItems([]);
        setNext(null);
        setListError(sourceUnavailable);
      }
    }).finally(() => {
      if (!controller.signal.aborted) setListing(false);
    });
    return () => controller.abort();
  }, [request, onAccessFailure]);

  useEffect(() => {
    if (!selected) return;
    const controller = new AbortController();
    setDetail(null);
    setDetailError('');
    void opsApi.health(selected, controller.signal).then((result) => {
      if (!controller.signal.aborted) setDetail(result);
    }).catch((failure) => {
      if (controller.signal.aborted) return;
      if (isAccessFailure(failure)) onAccessFailure(failure);
      else setDetailError(failure instanceof ApiError && failure.status === 404
        ? 'Рабочее пространство недоступно.' : sourceUnavailable);
    });
    return () => controller.abort();
  }, [selected, refresh, onAccessFailure]);

  function search(query: string, after: string | null = null) {
    setListing(true);
    setListError('');
    if (!after) {
      setItems([]);
      setNext(null);
    }
    setRequest({ query: query.trim(), after });
  }

  function select(id: string) {
    setDetail(null);
    setDetailError('');
    if (id !== selected) setIncident(null);
    setSelected(id);
    setRefresh((value) => value + 1);
    rememberWorkspace(id);
  }

  function openJob(id: string) {
    setIncident({kind: 'job', id});
    document.getElementById('ops-incidents-heading')?.scrollIntoView?.({block: 'start'});
  }

  return <>
    <section className="panel" aria-labelledby="ops-workspaces">
      <h2 id="ops-workspaces">Рабочие пространства</h2>
      <form className="ops-search" onSubmit={(event) => { event.preventDefault(); search(input); }}>
        <label htmlFor="ops-search">Поиск по служебной метке или ID</label>
        <div>
          <input id="ops-search" type="search" value={input} onChange={(event) => setInput(event.target.value)} maxLength={80} />
          <button type="submit">Найти</button>
        </div>
      </form>
      {listError && <p role="alert">{listError}</p>}
      {listing && <p role="status">Загружаем список…</p>}
      {!listing && !listError && items.length === 0 && <p>Рабочие пространства не найдены.</p>}
      {items.length > 0 && <ul className="ops-list">
        {items.map((item) => <li key={item.id}>
          <button type="button" className="business" aria-pressed={selected === item.id} onClick={() => select(item.id)}>
            <span>{item.label}</span>
            {item.has_dead_jobs && <small className="error">Ошибка задания (DEAD)</small>}
            {item.status === 'ARCHIVED' && <small>Архив</small>}
          </button>
        </li>)}
      </ul>}
      {next && <button className="secondary" type="button" disabled={listing} onClick={() => search(request.query, next)}>Показать ещё</button>}
    </section>
    {selected && <section className="panel ops-detail" aria-label="Диагностика рабочего пространства">
      <button className="secondary" type="button" onClick={() => select(selected)}>Обновить диагностику</button>
      {detailError && <p role="alert">{detailError}</p>}
      {detail?.workspace.id === selected ? <HealthCard health={detail} onOpenJob={openJob} /> : !detailError && <p role="status">Загружаем диагностику…</p>}
    </section>}
    {selected && <OpsDiagnostics key={`incidents:${selected}`} workspace={selected} csrf={csrf}
      enabled={detail?.workspace.id === selected} selected={incident} attempts={recoveryAttempts.current}
      onSelect={setIncident} onSessionFailure={onAccessFailure} onSessionChange={onSessionChange} />}
    {selected && <SupportAccess key={selected} workspace={selected} onSessionFailure={onAccessFailure}/>}
  </>;
}

const serviceModes = { NORMAL: 'Обычный', GRACE: 'Льготный период', LIMITED: 'Ограничен', SUSPENDED: 'Приостановлен' };
const telegramStates = {
  AVAILABLE: 'Доступен', RIGHTS_MISSING: 'Недостаточно прав', DISABLED: 'Отключён',
  UNOBSERVED: 'Наблюдения ещё не было', STALE: 'Наблюдение устарело', UNAVAILABLE: 'Источник недоступен',
};
const reasons: Record<string, string> = {
  LEASE_EXPIRED: 'Истёк срок захвата задания', UNKNOWN_REASON: 'Причина неизвестна',
  NOT_ALLOWED: 'Операция запрещена', RETRY_EXHAUSTED: 'Исчерпаны попытки',
  DEPENDENCY_TIMEOUT: 'Истёк срок ожидания ответа', DEPENDENCY_UNAVAILABLE: 'Зависимость недоступна',
  UNKNOWN_EXTERNAL_RESULT: 'Исход внешней операции неизвестен', INVALID_INPUT: 'Некорректные данные',
  MESSAGE_ID_CONFLICT: 'Конфликт идентификатора сообщения',
  CONVERSATION_IDENTITY_CONFLICT: 'Конфликт привязки диалога', CONTEXT_INPUT_PENDING: 'Ожидание данных контекста',
};

function DiagnosticTime({ value }: { value: string }) {
  return <time dateTime={value}>{new Intl.DateTimeFormat('ru', {
    dateStyle: 'short', timeStyle: 'medium', timeZone: 'UTC',
  }).format(new Date(value))} UTC</time>;
}

function HealthCard({ health, onOpenJob }: { health: WorkspaceHealth; onOpenJob: (id: string) => void }) {
  return <>
    <h2>{health.workspace.label}</h2>
    <p className="mono">{health.workspace.id}</p>
    <p>Режим обслуживания: {health.service_mode ? serviceModes[health.service_mode] : 'Неизвестен'}</p>
    <p className="muted">Снимок на <DiagnosticTime value={health.as_of} /></p>
    <section aria-label="Состояние Telegram">
      <h3>Telegram</h3>
      <p className="muted mono">platform.telegram_connection_state</p>
      {health.telegram.length === 0 ? <p>Подключений нет.</p> : <ul className="ops-facts">
        {health.telegram.map((connection) => <li key={connection.connection_id}>
          <strong>{telegramStates[connection.state]}</strong>
          <span className="mono">{connection.connection_id}</span>
          {connection.observed_at && <span>Последнее наблюдение <DiagnosticTime value={connection.observed_at} /></span>}
          {connection.reason_code && <span>{reasons[connection.reason_code]} <code>{connection.reason_code}</code></span>}
        </li>)}
      </ul>}
    </section>
    <div className="ops-metrics">
      <Queue name="Inbox" queue={health.inbox} />
      <Queue name="Outbox" queue={health.outbox} />
    </div>
    <section aria-label="Задания">
      <h3>Задания</h3>
      <p className="muted mono">{health.jobs.source}</p>
      <JobGroup heading="Просроченные захваты" group={health.jobs.expired_leases} onOpenJob={onOpenJob} />
      <JobGroup heading="Завершились с ошибкой (DEAD)" group={health.jobs.dead} onOpenJob={onOpenJob} />
    </section>
  </>;
}

function Queue({ name, queue }: { name: string; queue: QueueHealth }) {
  const since = queue.oldest_age_seconds;
  const age = since === null ? null : since < 60 ? since + ' сек.' : Math.floor(since / 60) + ' мин.';
  return <section aria-label={name}>
    <h3>{name}</h3>
    <p className="muted mono">{queue.source}</p>
    <p>Ожидают: <strong>{queue.depth}</strong></p>
    {queue.oldest_pending_at && age && <>
      <p>Старейшая запись ждёт {age}</p>
      <DiagnosticTime value={queue.oldest_pending_at} />
    </>}
  </section>;
}

function JobGroup({ heading, group, onOpenJob }: { heading: string; group: JobFaults; onOpenJob: (id: string) => void }) {
  return <>
    <h4>{heading} · {group.count}</h4>
    {group.count > group.items.length && <p>Последние {group.items.length} из {group.count}</p>}
    <ul className="ops-facts">
      {group.items.map((item) => <li key={item.id}>
        <strong>{reasons[item.reason_code]} <code>{item.reason_code}</code></strong>
        <span className="mono">{item.kind} · {item.id}</span>
        <DiagnosticTime value={item.occurred_at} />
        <span className="mono">Корреляция {item.correlation_id}</span>
        <button type="button" className="secondary ops-open-job" onClick={() => onOpenJob(item.id)}>Открыть исходное задание</button>
      </li>)}
    </ul>
  </>;
}
