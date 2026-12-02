import {useEffect, useRef, useState} from 'react';
import type {FormEvent} from 'react';
import {
  clientPaymentsApi, maxPaymentMinor, maxPaymentReason, paymentAmountMinor, paymentAmountText,
} from './client-payments-api';
import type {PaymentActivity, PaymentCommand, PaymentEntry, PaymentMethod, PaymentReceipt} from './client-payments-api';
import {IntakeError} from './intake-api';
import {deadlineText} from './scheduling-api';
import type {SchedulingScope} from './scheduling-api';

type Action =
  | {kind: 'receipt'}
  | {kind: 'correction' | 'refund'; paymentId: string};
type FormAction =
  | {kind: 'receipt'; suggestedMinor: number | null; uncertain: boolean}
  | {kind: 'correction' | 'refund'; payment: PaymentReceipt};
type Attempt = {key: string; command: PaymentCommand};

const methods = {CASH: 'Наличные', TRANSFER: 'Перевод'} as const;
const entryLabels = {PAYMENT: 'Поступление', CORRECTION: 'Исправление', REFUND: 'Возврат'} as const;
const refundStatuses = {
  RECORDED: 'Возврат учтён', PENDING: 'Возврат в ожидании', UNKNOWN: 'Нужна сверка',
  SUCCEEDED: 'Возврат подтверждён', REJECTED: 'Возврат отклонён',
} as const;
const actionLabels = {
  receipt: {title: 'Ручная оплата', submit: 'Сохранить оплату', saved: 'Оплата отмечена.'},
  correction: {title: 'Исправление оплаты', submit: 'Сохранить исправление', saved: 'Исправление сохранено.'},
  refund: {title: 'Возврат', submit: 'Подтвердить возврат', saved: 'Решение о возврате сохранено.'},
} as const;
const conflictMessages: Record<string, string> = {
  ONLINE_PAYMENT_UNCERTAIN: 'Подтвердите риск двойного получения оплаты.',
  REFUND_BALANCE_INSUFFICIENT: 'Доступного остатка недостаточно. Проверьте поступления и сумму.',
  REFUND_CONFIRMATION_REQUIRED: 'Подтвердите фактический возврат денег клиенту.',
  FISCAL_REQUISITE_REQUIRED: 'Для возврата через магазин не хватает реквизитов чека.',
  FISCAL_PROFILE_ERROR: 'Тестовый профиль чека требует проверки.',
  IDEMPOTENCY_KEY_CONFLICT: 'Команда уже сохранена с другими данными. Проверьте поступления.',
  STALE_STATE: 'Состояние предоплаты изменилось. Проверьте поступления.',
};

function entryMethod(entry: PaymentEntry) {
  if (entry.source === 'YOOKASSA') return 'ЮKassa';
  return entry.method ? methods[entry.method] : '';
}

function hasPendingRefund(entries: PaymentEntry[]) {
  const unknownByPayment = new Map<string, number>();
  for (const entry of entries) {
    if (entry.kind !== 'REFUND') continue;
    if (entry.status === 'PENDING') return true;
    if (entry.status === 'UNKNOWN') {
      unknownByPayment.set(entry.payment_id, (unknownByPayment.get(entry.payment_id) ?? 0) + entry.amount_minor);
    }
  }
  // A verified shop refund can reserve a balance before there is a refund movement.
  return entries.some(entry => entry.kind === 'PAYMENT' && entry.reserved_minor > (unknownByPayment.get(entry.id) ?? 0));
}

function PaymentEntryLine({entry, parent, locked, onlineRefundBlocked, focused, open}: {
  entry: PaymentEntry;
  parent: PaymentReceipt | undefined;
  locked: boolean;
  onlineRefundBlocked: boolean;
  focused: boolean;
  open: (action: Action) => void;
}) {
  const amount = `${paymentAmountText(entry.amount_minor)} ₽`;
  return <li data-testid={`payment-entry-${entry.id}`} data-payment-entry-kind={entry.kind} data-payment-entry-status={entry.status}
    tabIndex={focused ? -1 : undefined} ref={focused ? focusRefundEntry : undefined}>
    <p><strong>{entryLabels[entry.kind]} {amount}</strong> · {entryMethod(entry)}</p>
    {entry.kind === 'REFUND' && <p role="status">{refundStatuses[entry.status]}</p>}
    <dl className="billing-facts">
      {focused && parent && <RefundBalance payment={parent}/>}
      <dt>Время</dt><dd><time dateTime={entry.recorded_at}>{deadlineText(entry.recorded_at)}</time></dd>
      {entry.actor_id && <><dt>Автор</dt><dd className="mono">{entry.actor_id}</dd></>}
      {entry.reason && <><dt>Основание</dt><dd>{entry.reason}</dd></>}
      {parent && <><dt>Исходное поступление</dt><dd>{paymentAmountText(parent.amount_minor)} ₽ · {entryMethod(parent)} · {deadlineText(parent.recorded_at)}</dd></>}
      {entry.kind === 'PAYMENT' && <RefundBalance payment={entry}/>}
    </dl>
    {entry.kind === 'PAYMENT' && entry.available_minor > 0 && <div className="actions">
      {entry.source === 'MANUAL' && <button type="button" className="secondary" disabled={locked}
        onClick={() => open({kind: 'correction', paymentId: entry.id})}>Исправить оплату</button>}
      <button type="button" className="secondary" disabled={locked || entry.source === 'YOOKASSA' && onlineRefundBlocked}
        onClick={() => open({kind: 'refund', paymentId: entry.id})}>Вернуть деньги</button>
    </div>}
  </li>;
}

function focusRefundEntry(node: HTMLLIElement | null) {
  node?.focus({preventScroll: true});
  node?.scrollIntoView({block: 'start'});
}

function RefundBalance({payment}: {payment: PaymentReceipt}) {
  return <>
    <dt>Возвращено</dt><dd>{paymentAmountText(payment.refunded_minor)} ₽</dd>
    <dt>В резерве</dt><dd>{paymentAmountText(payment.reserved_minor)} ₽</dd>
    <dt>Доступно</dt><dd>{paymentAmountText(payment.available_minor)} ₽</dd>
  </>;
}

function PaymentActionForm({action, disabled, locked, send, close}: {
  action: FormAction;
  disabled: boolean;
  locked: boolean;
  send: (command: PaymentCommand) => void;
  close: () => void;
}) {
  const receipt = action.kind === 'receipt';
  const offlineRefund = action.kind === 'refund' && action.payment.source === 'MANUAL';
  const limit = receipt ? maxPaymentMinor : Math.min(action.payment.available_minor, maxPaymentMinor);
  const preset = receipt ? action.suggestedMinor : action.kind === 'refund' ? limit : null;
  const [amount, setAmount] = useState(() => preset ? (preset / 100).toFixed(2).replace('.', ',') : '');
  const [method, setMethod] = useState<PaymentMethod>('CASH');
  const [reason, setReason] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const uncertain = receipt && action.uncertain;
  const needsConfirmation = uncertain || offlineRefund;
  const label = actionLabels[action.kind];
  const amountMinor = paymentAmountMinor(amount);
  const reasonLength = Array.from(reason.trim()).length;
  const usable = amountMinor !== null && amountMinor <= limit && reasonLength > 0 && reasonLength <= maxPaymentReason &&
    (!needsConfirmation || confirmed);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!usable || amountMinor === null || disabled) return;
    const facts = {amount_minor: amountMinor, reason: reason.trim()};
    if (action.kind === 'receipt') {
      send({kind: 'receipt', ...facts, method, acknowledge_online_risk: action.uncertain && confirmed});
    } else if (action.kind === 'correction') {
      send({kind: 'correction', ...facts, payment_id: action.payment.id});
    } else {
      send({kind: 'refund', ...facts, payment_id: action.payment.id, confirm_offline: offlineRefund && confirmed});
    }
  }

  return <form aria-label={label.title} onSubmit={submit}>
    <fieldset className="form" disabled={disabled} style={{minWidth: 0}}>
      <legend>{label.title}</legend>
      {!receipt && <p>Поступление {paymentAmountText(action.payment.amount_minor)} ₽ · {entryMethod(action.payment)}.</p>}
      {receipt && <label>Способ оплаты
        <select value={method} onChange={event => setMethod(event.target.value === 'TRANSFER' ? 'TRANSFER' : 'CASH')}>
          <option value="CASH">{methods.CASH}</option><option value="TRANSFER">{methods.TRANSFER}</option>
        </select>
      </label>}
      <label>{action.kind === 'correction' ? 'Уменьшение, ₽' : 'Сумма, ₽'}
        <input inputMode="decimal" autoComplete="off" maxLength={14} value={amount}
          onChange={event => setAmount(event.target.value)} required/>
      </label>
      {amount.trim() && amountMinor === null && <p className="error">Введите сумму в рублях и копейках.</p>}
      {amountMinor !== null && amountMinor > limit && <p className="error">Доступно {paymentAmountText(limit)} ₽.</p>}
      <label>Основание<input autoComplete="off" value={reason} maxLength={maxPaymentReason * 2}
        onChange={event => setReason(event.target.value)} required/></label>
      {reasonLength > maxPaymentReason && <p className="error">Основание должно быть не длиннее {maxPaymentReason} символов.</p>}
      {needsConfirmation && <label>
        <input type="checkbox" checked={confirmed} style={{width: 'auto', marginInlineEnd: 8}}
          onChange={event => setConfirmed(event.target.checked)} required/>
        {uncertain ? 'Подтверждаю риск двойного получения' : action.kind === 'refund' && action.payment.method === 'CASH'
          ? 'Подтверждаю выдачу наличных клиенту' : 'Подтверждаю перевод клиенту'}
      </label>}
      <button type="submit" disabled={!usable}>{label.submit}</button>
    </fieldset>
    <button type="button" className="secondary" disabled={locked} onClick={close}>Закрыть форму</button>
  </form>;
}

export function ManualPayment({scope: {workspace, business, conversation, client, request, quote, order, session},
  holdId, allocationId, suggestedMinor, csrf, expired, changed, focusRefund, onlineRefundBlocked = false}: {
  scope: SchedulingScope;
  holdId: string;
  allocationId: string;
  suggestedMinor: number | null;
  csrf: string;
  expired: () => void;
  changed: () => void;
  focusRefund?: string;
  onlineRefundBlocked?: boolean;
}) {
  const [activity, setActivity] = useState<PaymentActivity | null>(null);
  const [readError, setReadError] = useState('');
  const [revision, setRevision] = useState(0);
  const [form, setForm] = useState<Action | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [retry, setRetry] = useState<Attempt | null>(null);
  const pending = useRef<AbortController | null>(null);
  const callbacks = useRef({expired, changed});
  callbacks.current = {expired, changed};

  useEffect(() => () => pending.current?.abort(), []);

  useEffect(() => {
    const controller = new AbortController();
    const {signal} = controller;
    const scope = {workspace, business, conversation, client, request, quote, order, session};
    let timer: ReturnType<typeof setTimeout> | undefined;
    let previous: PaymentActivity | null = null;
    async function load() {
      try {
        const result = await clientPaymentsApi.activity(scope, {hold_id: holdId, allocation_id: allocationId}, signal);
        if (signal.aborted) return;
        setActivity(result);
        setReadError('');
        const reviewingUnknown = focusRefund !== undefined &&
          result.entries.some(entry => entry.id === focusRefund && entry.status === 'UNKNOWN');
        if (previous ? previous.online_payment_uncertain !== result.online_payment_uncertain ||
            previous.entries.length !== result.entries.length || previous.entries.some((entry, index) =>
              entry.id !== result.entries[index].id || entry.status !== result.entries[index].status ||
              entry.refunded_minor !== result.entries[index].refunded_minor || entry.reserved_minor !== result.entries[index].reserved_minor ||
              entry.available_minor !== result.entries[index].available_minor)
            : focusRefund && !reviewingUnknown) {
          callbacks.current.changed();
        }
        previous = result;
        if (reviewingUnknown || result.online_payment_uncertain || hasPendingRefund(result.entries)) {
          timer = setTimeout(() => void load(), 2000);
        }
      } catch (cause) {
        if (signal.aborted) return;
        const status = cause instanceof IntakeError ? cause.status : null;
        if (status === 401) callbacks.current.expired();
        if (status === 401 || status === 403 || status === 404) setActivity(null);
        setReadError(status === 403 || status === 404 ? 'Поступления по этому удержанию недоступны.' : 'Не удалось загрузить поступления.');
      }
    }
    void load();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [workspace, business, conversation, client, request, quote, order, session, holdId, allocationId, revision, focusRefund]);

  function refresh() {
    setRevision(value => value + 1);
    callbacks.current.changed();
  }

  async function send(attempt: Attempt) {
    if (pending.current) return;
    const current = new AbortController();
    const {signal} = current;
    const scope = {workspace, business, conversation, client, request, quote, order, session};
    pending.current = current;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await clientPaymentsApi.command(scope, {hold_id: holdId, allocation_id: allocationId}, attempt.command, attempt.key, csrf, signal);
      if (signal.aborted) return;
      setRetry(null);
      setForm(null);
      setNotice(actionLabels[attempt.command.kind].saved);
    } catch (cause) {
      if (signal.aborted) return;
      if (cause instanceof IntakeError && cause.status < 500) {
        setRetry(null);
        if (cause.status === 401) callbacks.current.expired();
        setError(conflictMessages[cause.code] ?? (cause.status === 400 || cause.status === 422
          ? 'Проверьте сумму и основание.' : 'Действие недоступно. Откройте карточку заново.'));
      } else {
        setRetry(attempt);
        setError('Ответ на команду не получен. Можно повторить ту же команду.');
      }
    } finally {
      if (pending.current === current) pending.current = null;
      if (!signal.aborted) {
        setBusy(false);
        refresh();
      }
    }
  }

  function open(action: Action) {
    setForm(action);
    setNotice('');
    setError('');
  }

  const paymentById = new Map((activity?.entries ?? []).filter(entry => entry.kind === 'PAYMENT').map(entry => [entry.id, entry]));
  const target = form && form.kind !== 'receipt' ? paymentById.get(form.paymentId) : undefined;
  const action: FormAction | null = form === null ? null : form.kind === 'receipt'
    ? {kind: 'receipt', suggestedMinor, uncertain: activity?.online_payment_uncertain ?? false}
    : target ? {kind: form.kind, payment: target} : null;
  const locked = busy || retry !== null;
  const unavailable = activity === null || Boolean(readError);
  const refundUnavailable = onlineRefundBlocked && action?.kind === 'refund' && action.payment.source === 'YOOKASSA';
  return <section className="conversation-control" aria-label="Поступления и возвраты" aria-busy={activity === null && !readError}>
    <h6>Поступления и возвраты</h6>
    <div className="actions">
      <button type="button" className="secondary" disabled={locked || unavailable} onClick={() => open({kind: 'receipt'})}>Отметить оплату</button>
      <button type="button" className="secondary" disabled={busy} onClick={refresh}>Обновить поступления</button>
    </div>
    {activity?.online_payment_uncertain && <p className="banner" role="status">
      Онлайн-оплата ещё проверяется. Если магазин подтвердит её после ручного учёта, будет два поступления.
    </p>}
    {activity === null && !readError && <p role="status">Загружаем поступления…</p>}
    {readError && <p role="alert" className="error">{readError}</p>}
    {action && <PaymentActionForm key={form?.kind === 'receipt' ? 'receipt' : `${form?.kind}/${target?.id}`}
      action={action} disabled={locked || unavailable || refundUnavailable} locked={locked}
      send={command => void send({key: crypto.randomUUID(), command})} close={() => {setForm(null); setError('');}}/>}
    {notice && <p role="status">{notice}</p>}
    {error && <p role="alert" className="error">{error}</p>}
    {retry && <button type="button" className="secondary" disabled={busy} onClick={() => void send(retry)}>Повторить ту же команду</button>}
    {activity && (activity.entries.length > 0 ? <ul aria-label="Движения по предоплате">
      {activity.entries.map(entry => <PaymentEntryLine key={entry.id} entry={entry}
        parent={entry.payment_id === null ? undefined : paymentById.get(entry.payment_id)}
        focused={entry.kind === 'REFUND' && entry.id === focusRefund}
        locked={locked || unavailable} onlineRefundBlocked={onlineRefundBlocked} open={open}/>)}
    </ul> : <p className="empty">Поступлений пока нет.</p>)}
  </section>;
}
