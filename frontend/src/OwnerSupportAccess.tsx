import { useEffect, useRef, useState } from 'react';
import { ApiError } from './api';
import { accessTime, ownerSupportApi } from './support-access-api';
import type { OwnerSupportGrant, SupportCommand, SupportStaff, SupportSubject } from './support-access-api';

type Props = {subject: SupportSubject; csrf: string; expired: () => void};
const grantStatus: Record<OwnerSupportGrant['status'], string> = {
  ACTIVE: 'Действует', EXPIRED: 'Истёк', REVOKED: 'Отозван', ROLE_INACTIVE: 'Доступ сотрудника прекращён',
};

export function OwnerSupportAccess(props: Props) {
  const [expanded, setExpanded] = useState(false);
  return <section className="support-access" aria-label="Доступ поддержки">
    <button type="button" className="secondary" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
      Доступ поддержки
    </button>
    {expanded && <OwnerGrantForm {...props}/>}
  </section>;
}

function OwnerGrantForm({subject, csrf, expired}: Props) {
  const [items, setItems] = useState<OwnerSupportGrant[]>([]);
  const [login, setLogin] = useState('');
  const [staff, setStaff] = useState<SupportStaff | null>(null);
  const [reason, setReason] = useState('');
  const [minutes, setMinutes] = useState('15');
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');
  const [pending, setPending] = useState<{key: string; command: SupportCommand} | null>(null);
  const active = useRef<AbortController | null>(null);
  const {workspace, business, request} = subject;

  useEffect(() => {
    const controller = new AbortController();
    active.current = controller;
    void ownerSupportApi.grants({workspace, business, request}, controller.signal).then(value => {
      if (!controller.signal.aborted) setItems(value);
    }).catch(failure => {
      if (controller.signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 401) expired();
      setError('Не удалось прочитать разрешения.');
    }).finally(() => {
      if (!controller.signal.aborted) setBusy(false);
    });
    return () => active.current?.abort();
  }, [workspace, business, request, expired]);

  async function act(work: (signal: AbortSignal) => Promise<void>, failureText: string) {
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;
    setBusy(true);
    setError('');
    try {
      await work(controller.signal);
    } catch (failure) {
      if (controller.signal.aborted) return;
      if (failure instanceof ApiError) {
        if (failure.status === 401) expired();
        if ([403, 404, 409, 422].includes(failure.status)) setPending(null);
      }
      setError(failureText);
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  function storeGrant(grant: OwnerSupportGrant) {
    setItems(previous => previous.some(item => item.id === grant.id)
      ? previous.map(item => item.id === grant.id ? grant : item)
      : [grant, ...previous]);
  }

  function findStaff() {
    setStaff(null);
    void act(async signal => {
      const found = await ownerSupportApi.staff(subject, login, signal);
      if (signal.aborted) return;
      setStaff(found);
      if (!found) setError('Действующий сотрудник с таким логином не найден.');
    }, 'Не удалось проверить логин сотрудника.');
  }

  function issue() {
    if (!staff) return;
    const attempt = pending ?? {key: crypto.randomUUID(), command: {
      operator_id: staff.id, scope: 'REQUEST_REVISION_READ' as const, reason: reason.trim(), ttl_minutes: Number(minutes),
    }};
    setPending(attempt);
    void act(async signal => {
      const grant = await ownerSupportApi.issue(subject, attempt.command, attempt.key, csrf, signal);
      if (signal.aborted) return;
      storeGrant(grant);
      setPending(null);
      setStaff(null);
      setLogin('');
      setReason('');
    }, 'Не удалось подтвердить доступ. При необходимости повторите подтверждение.');
  }

  return <div className="support-controls">
    <ul className="support-grants" aria-label="Выданные разрешения">
      {items.map(grant => <li key={grant.id}>
        <strong>{grant.operator_login ?? grant.operator_id}</strong>
        <span>До <time dateTime={grant.expires_at}>{accessTime(grant.expires_at)}</time> · {grantStatus[grant.status]}</span>
        <span>Причина · {grant.reason}</span>
        {(grant.status === 'ACTIVE' || grant.status === 'ROLE_INACTIVE') &&
          <button type="button" className="secondary" disabled={busy || pending !== null}
          onClick={() => void act(async signal => {
            const updated = await ownerSupportApi.revoke(subject, grant.id, csrf, signal);
            if (!signal.aborted) storeGrant(updated);
          }, 'Не удалось отозвать доступ. Повторите отзыв.')}>Отозвать доступ</button>}
      </li>)}
    </ul>
    <form className="support-form" onSubmit={event => {event.preventDefault(); findStaff();}}>
      <label>Логин сотрудника
        <input value={login} onChange={event => {setLogin(event.target.value); setStaff(null);}}
          autoComplete="off" minLength={3} maxLength={72} required disabled={busy || pending !== null}/>
      </label>
      <button type="submit" className="secondary" disabled={busy || pending !== null}>Найти сотрудника</button>
    </form>
    {staff && <form className="support-form" onSubmit={event => {event.preventDefault(); issue();}}>
      <p>Сотрудник <strong>{staff.login}</strong> сможет проверить состояние и редакцию этой заявки.</p>
      <label>Причина доступа
        <input value={reason} onChange={event => setReason(event.target.value)} maxLength={240}
          required disabled={busy || pending !== null}/>
      </label>
      <label>Срок доступа, минут
        <input type="number" value={minutes} onChange={event => setMinutes(event.target.value)}
          min={1} max={60} step={1} required disabled={busy || pending !== null}/>
      </label>
      <button type="submit" disabled={busy || !reason.trim()}>
        {pending ? 'Повторить подтверждение' : 'Подтвердить доступ'}
      </button>
    </form>}
    {busy && <p role="status">Проверяем доступ поддержки…</p>}
    {error && <p role="alert" className="error">{error}</p>}
  </div>;
}
