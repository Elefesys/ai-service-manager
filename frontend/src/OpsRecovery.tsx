import { useEffect, useRef, useState } from 'react';
import { ApiError } from './api';
import { opsApi, type OpsIncident, type RecoveryAction, type RecoveryCommand, type RecoveryReceipt } from './ops-api';

const actionLabel: Record<RecoveryAction, string> = { retry: 'Retry', replay: 'Replay', resync: 'Resync' };
const statusLabel: Record<RecoveryReceipt['status'], string> = {
  ACCEPTED: 'Команда принята', COMPLETED: 'Команда завершена', DENIED: 'Команда отклонена',
  UNKNOWN: 'Результат команды неизвестен', IN_PROGRESS: 'Команда выполняется',
};
const reasonLabel: Record<string, string> = {
  UNKNOWN_EXTERNAL_RESULT: 'Исход внешней операции неизвестен',
  EXTERNAL_CALL_STARTED: 'Внешняя операция уже началась',
  LEASE_EXPIRED: 'Истёк срок захвата задания',
  DEPENDENCY_TIMEOUT: 'Истёк срок ожидания ответа',
  DEPENDENCY_UNAVAILABLE: 'Зависимость недоступна',
  RETRY_EXHAUSTED: 'Исчерпаны попытки',
  JOB_NOT_RETRYABLE: 'Задание недоступно для повтора',
  RETRY_SCHEDULED: 'Исходное задание продолжит обычный обработчик',
  REPLAY_SCHEDULED: 'Исходное событие получит обычный обработчик',
  ALREADY_APPLIED: 'Событие уже обработано. Сохранён прежний результат',
  EVENT_FAILED: 'Обработка события завершилась с ошибкой',
  EVENT_NOT_REPLAYABLE: 'Событие недоступно для обработки',
  ACCESS_DENIED: 'Команда недоступна с текущими правами',
  STALE_TARGET: 'Состояние изменилось. Обновите инциденты',
  TARGET_NOT_FOUND: 'Предмет команды недоступен',
  OWNER_RIGHTS_REQUIRED: 'Недостаточно прав владельца',
  ROUTE_UNAVAILABLE: 'Маршрут внешней операции недоступен',
  PAYMENT_NOT_READY: 'Платёж недоступен для сверки',
  PAYMENT_UNVERIFIED: 'Результат платежа не подтверждён',
  PAYMENT_CONFIRMED: 'Платёж подтверждён',
  PAYMENT_CANCELED: 'Платёж отменён',
  GET_UNAVAILABLE: 'Наблюдение платежа недоступно',
  UNCONFIRMED_PAYMENT: 'Результат платежа не подтверждён',
  OBSERVING: 'Запрошено наблюдение платежа',
};
const utcDate = new Intl.DateTimeFormat('ru', { dateStyle: 'short', timeStyle: 'medium', timeZone: 'UTC' });

export function OpsTime({ value }: { value: string }) {
  return <time dateTime={value}>{utcDate.format(new Date(value))} UTC</time>;
}

export function OpsReason({ code }: { code: string }) {
  return <>{reasonLabel[code] && <>{reasonLabel[code]} </>}<code>{code}</code></>;
}

type Attempt = {
  action: RecoveryAction;
  key: string;
  command: RecoveryCommand;
  receipt: RecoveryReceipt | null;
  error: 'scope' | 'conflict' | 'invalid' | 'unconfirmed' | null;
};
export type RecoveryAttempts = Map<string, Attempt>;
const errorText: Record<NonNullable<Attempt['error']>, string> = {
  scope: 'Команда недоступна с текущими правами.',
  conflict: 'Сохранённый запрос отличается. Обновите инциденты.',
  invalid: 'Не удалось принять команду. Обновите инциденты.',
  unconfirmed: 'Ответ не получен. Проверьте результат этой команды.',
};

type Props = {
  workspace: string;
  csrf: string;
  item: OpsIncident;
  permissions: RecoveryAction[];
  attempts: RecoveryAttempts;
  onSessionFailure: (failure: unknown) => void;
  onSessionChange: (csrf: string) => void;
  onScopeChange: () => void;
};

export function OpsRecovery({ workspace, csrf, item, permissions, attempts, onSessionFailure, onSessionChange, onScopeChange }: Props) {
  const slot = `${workspace}/${item.kind}/${item.id}`;
  const [attempt, setAttempt] = useState(() => attempts.get(slot));
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const active = useRef<AbortController | null>(null);
  const action = item.action;
  const allowed = action !== null && permissions.includes(action);
  const isDispatchFenced = item.kind === 'job' && (item.external_started_at !== null ||
    item.state === 'UNKNOWN' || item.state === 'DISPATCHING' ||
    item.delivery_status === 'UNKNOWN' || item.delivery_status === 'DISPATCHING' || item.delivery_status === 'SENT');
  const blocked = item.blocked_reason ?? (isDispatchFenced
    ? (item.state === 'UNKNOWN' || item.delivery_status === 'UNKNOWN' ? 'UNKNOWN_EXTERNAL_RESULT' : 'EXTERNAL_CALL_STARTED')
    : null);
  const canPrepare = allowed && !blocked && (!attempt ||
    ((attempt.receipt || attempt.error === 'conflict' || attempt.error === 'invalid') &&
      attempt.receipt?.status !== 'IN_PROGRESS' && attempt.command.version !== item.version));

  useEffect(() => () => active.current?.abort(), []);

  function remember(value: Attempt) {
    attempts.set(slot, value);
    setAttempt(value);
  }

  async function send(previous: Attempt) {
    if (active.current !== null || !permissions.includes(previous.action)) return;
    const controller = new AbortController();
    active.current = controller;
    remember({ ...previous, error: null });
    setBusy(true);
    try {
      const receipt = await opsApi.recover(workspace, previous.action, item.id, previous.command,
        previous.key, csrf, controller.signal);
      if (!controller.signal.aborted) remember({ ...previous, receipt, error: null });
    } catch (failure) {
      if (controller.signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 401) {
        onSessionFailure(failure);
      } else if (failure instanceof ApiError && failure.status === 403) {
        try {
          const session = await opsApi.session(controller.signal);
          if (controller.signal.aborted) return;
          if (session.csrf_token !== csrf) onSessionChange(session.csrf_token);
          else {
            remember({ ...previous, error: 'scope' });
            onScopeChange();
          }
        } catch (sessionFailure) {
          if (!controller.signal.aborted) onSessionFailure(sessionFailure);
        }
      } else {
        const error = failure instanceof ApiError && failure.status === 409 ? 'conflict'
          : failure instanceof ApiError && [400, 404, 422].includes(failure.status) ? 'invalid' : 'unconfirmed';
        remember({ ...previous, error });
      }
    } finally {
      if (active.current === controller) active.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  function prepare() {
    const current = attempts.get(slot);
    if (!canPrepare || action === null || active.current !== null || current !== attempt) return;
    const rationale = reason.trim();
    if (!rationale || rationale.length > 240) return;
    const command = { reason: rationale, version: item.version };
    void send({ key: crypto.randomUUID(), action, command, receipt: null, error: null });
  }

  return <>
    {blocked && <p className="notice">Команда недоступна{blocked !== item.reason_code && <> · <OpsReason code={blocked} /></>}</p>}
    {!blocked && action && !allowed && <p>Команда {actionLabel[action]} недоступна с текущими правами.</p>}
    {canPrepare && action && <form className="ops-recovery-form" onSubmit={event => {event.preventDefault(); prepare();}}>
      <label>Основание
        <textarea rows={2} required maxLength={240} value={reason} disabled={busy} onChange={event => setReason(event.target.value)} />
      </label>
      <button type="submit" disabled={busy || !reason.trim()}>Подтвердить {actionLabel[action]}</button>
    </form>}
    {busy && <p role="status">Проверяем команду…</p>}
    {attempt?.error && <p className="error" role="alert">{errorText[attempt.error]}</p>}
    {attempt?.receipt && <Receipt receipt={attempt.receipt} />}
    {attempt && !attempt.receipt && !attempt.error && !busy &&
      <p role="status">Результат команды пока не подтверждён.</p>}
    {attempt && permissions.includes(attempt.action) && attempt.error !== 'conflict' && attempt.error !== 'invalid' &&
      <button type="button" className="secondary" disabled={busy} onClick={() => void send(attempt)}>Проверить результат</button>}
  </>;
}

const domainLabel: Record<keyof RecoveryReceipt['domain_ids'], string> = {
  conversation_id: 'Диалог', quote_id: 'Предложение', acceptance_id: 'Согласие', order_id: 'Заказ', session_id: 'Сеанс',
};

function Receipt({ receipt }: { receipt: RecoveryReceipt }) {
  const resultIds: [string, string | null][] = [
    ['Команда', receipt.id], ['Задание', receipt.job_id],
    ['Исходящая запись', receipt.outbox_id], ['Входящее событие', receipt.inbox_id], ['Сообщение', receipt.message_id],
    ['Корреляция обработки', receipt.domain_correlation_id],
  ];
  if (receipt.result_id && !resultIds.some(([, id]) => id === receipt.result_id)) resultIds.push(['Результат', receipt.result_id]);
  return <section className="ops-command-result" aria-label="Результат команды">
    <p role="status"><strong>{statusLabel[receipt.status]}</strong> · <OpsReason code={receipt.reason_code} /></p>
    <dl className="summary">
      <div><dt>Отправлена</dt><dd><OpsTime value={receipt.submitted_at} /></dd></div>
      <div><dt>Корреляция команды</dt><dd className="mono">{receipt.correlation_id}</dd></div>
      {receipt.event_result && <div><dt>Обработка события</dt><dd><code>{receipt.event_result}</code></dd></div>}
      {resultIds.map(([label, id]) => id && <div key={label}><dt>{label}</dt><dd className="mono">{id}</dd></div>)}
      {(Object.keys(domainLabel) as (keyof typeof domainLabel)[]).map(key => receipt.domain_ids[key] &&
        <div key={key}><dt>{domainLabel[key]}</dt><dd className="mono">{receipt.domain_ids[key]}</dd></div>)}
    </dl>
  </section>;
}
