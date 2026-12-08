import {useEffect, useId, useRef, useState} from 'react';
import {bookingIssueLabel, clientPaymentsApi, type LinkedPaymentReview, type PaidHoldReview, type PaymentReconciliationPage} from './client-payments-api';
import {priceAmount} from './configuration-api';
import {IntakeError} from './intake-api';
import {clientLabel, ownerCalendarApi, workScope} from './owner-calendar-api';
import type {BusinessScope, CalendarEntry, WorkEntry} from './owner-calendar-api';
import {OwnerWork} from './OwnerWork';
import type {SchedulingScope} from './scheduling-api';
import type {PaymentBookingReview} from './SessionBooking';

type HoldEntry = Extract<WorkEntry, {kind: 'HOLD'}>;
type Reading = (PaymentReconciliationPage & {holds: Map<string, HoldEntry>}) | {error: string};

function reviewAmount(amount: number, currency: string) {
  return currency === 'RUB' ? priceAmount(amount)
    : `${(amount / 100).toLocaleString('ru-RU', {maximumFractionDigits: 2})} ${currency}`;
}

function reviewTime(instant: string, timeZone: string) {
  return new Date(instant).toLocaleString('ru-RU', {timeZone, dateStyle: 'short', timeStyle: 'short'});
}

function originalHold(review: PaidHoldReview, entry?: CalendarEntry): entry is HoldEntry {
  return entry?.kind === 'HOLD' && entry.booking.hold_id === review.hold_id &&
    Date.parse(entry.booking.visit_start) === Date.parse(review.visit_start) &&
    entry.booking.timezone === review.timezone;
}

async function reviewHolds(scope: BusinessScope, items: PaymentReconciliationPage['items'], signal: AbortSignal) {
  const ids = [...new Set(items.flatMap(item => item.reason === 'PAID_HOLD_NOT_CONFIRMED' ? [item.hold_id] : []))];
  const holds = new Map<string, HoldEntry>();
  const batchSize = 32; // Limit of the existing calendar lookup.
  for (let start = 0; start < ids.length && !signal.aborted; start += batchSize) {
    const batch = ids.slice(start, start + batchSize).map(id => ({kind: 'HOLD' as const, id}));
    const entries = await ownerCalendarApi.conflictEntries(scope, batch, signal).catch(error => {
      if (signal.aborted || error instanceof IntakeError && (error.status === 401 || error.status === 403)) throw error;
      return [];
    });
    for (const entry of entries) {
      if (entry.kind === 'HOLD') holds.set(entry.booking.hold_id, entry);
    }
  }
  return holds;
}

function PaidHoldWork({scope: {workspace, business}, review, csrf, expired, accessDenied, close}: {
  scope: BusinessScope; review: PaidHoldReview; csrf: string; expired: () => void;
  accessDenied?: () => void; close: () => void;
}) {
  const [work, setWork] = useState<{scope: SchedulingScope; label: string; review: PaymentBookingReview} | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    const {signal} = controller;
    const scope = {workspace, business};
    async function open() {
      try {
        const [entry] = await ownerCalendarApi.conflictEntries(scope, [{kind: 'HOLD', id: review.hold_id}], signal);
        if (signal.aborted) return;
        if (!originalHold(review, entry)) {
          setError('Исходное удержание недоступно.');
          return;
        }
        setWork({scope: workScope(scope, entry), label: entry.work_label,
          review: {booking: entry.booking, issue: review.booking_issue}});
      } catch (cause) {
        if (signal.aborted) return;
        const status = cause instanceof IntakeError ? cause.status : null;
        if (status === 401) expired();
        if (status === 403) accessDenied?.();
        setError(status === 403 || status === 404 ? 'Исходное удержание недоступно.' : 'Не удалось открыть эту работу.');
      }
    }
    void open();
    return () => controller.abort();
  }, [workspace, business, review, expired, accessDenied]);

  return work ? <OwnerWork scope={work.scope} label={work.label} paymentReview={work.review} csrf={csrf} expired={expired} accessDenied={accessDenied} close={close}/> :
    <section className="calendar-work" aria-label="Работа из поступления">
      {error ? <p role="alert">{error}</p> : <p role="status">Открываем работу…</p>}
      <button type="button" className="secondary" onClick={close}>Закрыть работу</button>
    </section>;
}

export function PaymentReconciliationReview({scope, expired, accessDenied, csrf}: {
  scope: BusinessScope;
  expired: () => void;
  accessDenied?: () => void;
  csrf: string;
}) {
  const {workspace, business} = scope;
  const title = useId();
  const [reading, setReading] = useState<Reading | null>(null);
  const [cursors, setCursors] = useState<string[]>([]);
  const [opened, setOpened] = useState<PaidHoldReview | LinkedPaymentReview | null>(null);
  const [revision, setRevision] = useState(0);
  const opener = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const {signal} = controller;
    async function load() {
      try {
        const scope = {workspace, business};
        const page = await clientPaymentsApi.reconciliationReviews(scope, cursors.at(-1) ?? null, signal);
        if (signal.aborted) return;
        const holds = await reviewHolds(scope, page.items, signal);
        if (!signal.aborted) setReading({...page, holds});
      } catch (cause) {
        if (signal.aborted) return;
        const status = cause instanceof IntakeError ? cause.status : null;
        if (status === 401 || status === 403 || status === 404) setOpened(null);
        if (status === 401) {
          expired();
          return;
        }
        if (status === 403) accessDenied?.();
        setReading({error: status === 403 || status === 404
          ? 'Поступления этого бизнеса недоступны.' : 'Не удалось загрузить поступления.'});
      }
    }
    void load();
    return () => controller.abort();
  }, [workspace, business, cursors, expired, accessDenied, revision]);

  function readPage(next: string[]) {
    setReading(null);
    setCursors(next);
  }

  const page = reading && 'items' in reading ? reading : null;
  const nextCursor = page?.next_cursor;
  const selected = opened && ('scope' in opened
    ? opened.scope.workspace === workspace && opened.scope.business === business : true) ? opened : null;
  function open(item: PaidHoldReview | LinkedPaymentReview, button: HTMLButtonElement) {
    opener.current = button;
    setOpened(item);
  }
  function close() {
    setOpened(null);
    opener.current?.focus();
  }
  return <section aria-labelledby={title} aria-busy={reading === null}>
    <div className="billing-heading">
      <h3 id={title}>Поступления на разбор</h3>
      <button type="button" className="secondary" disabled={reading === null}
        onClick={() => readPage([])}>Обновить поступления</button>
    </div>
    {reading === null && <p role="status">Загружаем поступления…</p>}
    {reading && 'error' in reading && <p role="alert">{reading.error}</p>}
    {page && <>
      {page.items.length > 0 ? <div role="group" className="calendar-entries">
        {page.items.map(item => {
          const entry = item.reason === 'PAID_HOLD_NOT_CONFIRMED' ? page.holds.get(item.hold_id) : undefined;
          const hold = item.reason === 'PAID_HOLD_NOT_CONFIRMED' && originalHold(item, entry) ? entry : null;
          return <div role="listitem" className="calendar-row" key={`${item.reason}/${item.id}`} data-review-id={item.id}>
            {item.reason === 'UNBOUND_PAYMENT' ? <div>
              <strong>{reviewAmount(item.amount_minor, item.currency)}</strong>
              <p>Платёж получен, заказ не определён</p>
            </div> : item.reason === 'PAID_HOLD_NOT_CONFIRMED' ? <>
              <div>
                <strong>Получено {reviewAmount(item.amount_minor, item.currency)}</strong>
                {item.overpaid_minor > 0 && <p>Переплата {reviewAmount(item.overpaid_minor, item.currency)}</p>}
                {hold ? <p className="muted">{hold.work_label} · {clientLabel(hold.selection.client_id)}</p>
                  : <p className="muted">Сведения о работе пока недоступны.</p>}
                <p>Оплата получена, визит не подтверждён</p>
                <p>{bookingIssueLabel[item.booking_issue]}</p>
                <p>Время визита <time dateTime={item.visit_start}>{reviewTime(item.visit_start, item.timezone)} · {item.timezone}</time></p>
                {hold?.booking.outcome === 'HELD' && <p>Срок удержания до <time dateTime={hold.booking.expires_at}>
                  {reviewTime(hold.booking.expires_at, item.timezone)} · {item.timezone}
                </time></p>}
              </div>
              <button type="button" className="secondary" onClick={event => open(item, event.currentTarget)}>Открыть работу</button>
            </> : <>
              <div>
                <strong>{item.reason === 'OVERPAYMENT' ? 'Получено' : 'Возврат'} {reviewAmount(item.amount_minor, item.currency)}</strong>
                <p>{item.reason === 'OVERPAYMENT' ? `Переплата ${priceAmount(item.overpaid_minor)}` : 'Результат возврата неизвестен'}</p>
                <p>{clientLabel(item.scope.client)}</p>
              </div>
              <button type="button" className="secondary" onClick={event => open(item, event.currentTarget)}>
                {item.reason === 'OVERPAYMENT' ? 'Открыть переплату' : 'Открыть возврат'}
              </button>
            </>}
          </div>;
        })}
      </div> : <p className="empty">Поступлений на разбор нет.</p>}
      {(cursors.length > 0 || nextCursor) && <div className="control-actions">
        {cursors.length > 0 && <button type="button"
          onClick={() => readPage(cursors.slice(0, -1))}>Предыдущая страница</button>}
        {nextCursor && <button type="button"
          onClick={() => readPage([...cursors, nextCursor])}>Следующая страница</button>}
      </div>}
    </>}
    {selected?.reason === 'PAID_HOLD_NOT_CONFIRMED' &&
      <PaidHoldWork key={selected.id} scope={scope} review={selected} csrf={csrf} expired={expired}
        accessDenied={accessDenied} close={close}/>}
    {selected && 'scope' in selected &&
      <OwnerWork key={selected.id} scope={selected.scope} csrf={csrf} expired={expired} accessDenied={accessDenied} close={close}
        paymentReview={{target: selected, changed: () => setRevision(value => value + 1)}}/>}
  </section>;
}
