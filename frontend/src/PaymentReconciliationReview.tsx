import {useEffect, useId, useState} from 'react';
import {bookingIssueLabel, clientPaymentsApi, type LinkedPaymentReview, type PaidHoldReview, type PaymentReconciliationPage} from './client-payments-api';
import {priceAmount} from './configuration-api';
import {IntakeError} from './intake-api';
import {clientLabel, ownerCalendarApi, workScope} from './owner-calendar-api';
import type {BusinessScope} from './owner-calendar-api';
import {OwnerWork} from './OwnerWork';
import type {SchedulingScope} from './scheduling-api';
import type {PaymentBookingReview} from './SessionBooking';

type Reading = PaymentReconciliationPage | {error: string};

function reviewAmount(amount: number, currency: string) {
  return currency === 'RUB' ? priceAmount(amount)
    : `${(amount / 100).toLocaleString('ru-RU', {maximumFractionDigits: 2})} ${currency}`;
}

function PaidHoldWork({scope: {workspace, business}, review, csrf, expired, close}: {
  scope: BusinessScope; review: PaidHoldReview; csrf: string; expired: () => void; close: () => void;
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
        if (entry?.kind !== 'HOLD' || Date.parse(entry.booking.visit_start) !== Date.parse(review.visit_start) ||
            entry.booking.timezone !== review.timezone) {
          setError('Исходное удержание недоступно.');
          return;
        }
        setWork({scope: workScope(scope, entry), label: entry.work_label,
          review: {booking: entry.booking, issue: review.booking_issue}});
      } catch (cause) {
        if (signal.aborted) return;
        const status = cause instanceof IntakeError ? cause.status : null;
        if (status === 401) expired();
        setError(status === 403 || status === 404 ? 'Исходное удержание недоступно.' : 'Не удалось открыть эту работу.');
      }
    }
    void open();
    return () => controller.abort();
  }, [workspace, business, review, expired]);

  return work ? <OwnerWork scope={work.scope} label={work.label} paymentReview={work.review} csrf={csrf} expired={expired} close={close}/> :
    <section className="calendar-work" aria-label="Работа из поступления">
      {error ? <p role="alert">{error}</p> : <p role="status">Открываем работу…</p>}
      <button type="button" className="secondary" onClick={close}>Закрыть работу</button>
    </section>;
}

export function PaymentReconciliationReview({scope, expired, csrf}: {
  scope: BusinessScope;
  expired: () => void;
  csrf: string;
}) {
  const {workspace, business} = scope;
  const title = useId();
  const [reading, setReading] = useState<Reading | null>(null);
  const [cursors, setCursors] = useState<string[]>([]);
  const [opened, setOpened] = useState<PaidHoldReview | LinkedPaymentReview | null>(null);
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const {signal} = controller;
    async function load() {
      try {
        const page = await clientPaymentsApi.reconciliationReviews({workspace, business}, cursors.at(-1) ?? null, signal);
        if (!signal.aborted) setReading(page);
      } catch (cause) {
        if (signal.aborted) return;
        const status = cause instanceof IntakeError ? cause.status : null;
        if (status === 401 || status === 403 || status === 404) setOpened(null);
        if (status === 401) {
          expired();
          return;
        }
        setReading({error: status === 403 || status === 404
          ? 'Поступления этого бизнеса недоступны.' : 'Не удалось загрузить поступления.'});
      }
    }
    void load();
    return () => controller.abort();
  }, [workspace, business, cursors, expired, revision]);

  function readPage(next: string[]) {
    setReading(null);
    setCursors(next);
  }

  const page = reading && 'items' in reading ? reading : null;
  const nextCursor = page?.next_cursor;
  const selected = opened && ('scope' in opened
    ? opened.scope.workspace === workspace && opened.scope.business === business : true) ? opened : null;
  const close = () => setOpened(null);
  return <section className="panel" aria-labelledby={title} aria-busy={reading === null}>
    <div className="billing-heading">
      <h2 id={title}>Поступления на разбор</h2>
      <button type="button" disabled={reading === null}
        onClick={() => readPage([])}>Обновить поступления</button>
    </div>
    {reading === null && <p role="status">Загружаем поступления…</p>}
    {reading && 'error' in reading && <p role="alert">{reading.error}</p>}
    {page && <>
      {page.items.length > 0 ? <ul className="decisions" aria-label="Поступления">
        {page.items.map(item => <li key={item.id} data-review-id={item.id}>
          {item.reason === 'UNBOUND_PAYMENT' ? <>
            <strong>{reviewAmount(item.amount_minor, item.currency)}</strong>
            <span>Платёж получен, заказ не определён</span>
          </> : item.reason === 'PAID_HOLD_NOT_CONFIRMED' ? <>
            <strong>Получено {reviewAmount(item.amount_minor, item.currency)}</strong>
            {item.overpaid_minor > 0 && <span>Переплата {reviewAmount(item.overpaid_minor, item.currency)}</span>}
            <span>Оплата получена, визит не подтверждён</span>
            <span>{bookingIssueLabel[item.booking_issue]}</span>
            <time dateTime={item.visit_start}>{new Date(item.visit_start).toLocaleString('ru-RU', {
              timeZone: item.timezone, dateStyle: 'short', timeStyle: 'short',
            })} · {item.timezone}</time>
            <button type="button" className="secondary" onClick={() => setOpened(item)}>Открыть работу</button>
          </> : <>
            <strong>{item.reason === 'OVERPAYMENT' ? 'Получено' : 'Возврат'} {reviewAmount(item.amount_minor, item.currency)}</strong>
            <span>{item.reason === 'OVERPAYMENT' ? `Переплата ${priceAmount(item.overpaid_minor)}` : 'Результат возврата неизвестен'}</span>
            <span>{clientLabel(item.scope.client)}</span>
            <button type="button" className="secondary" onClick={() => setOpened(item)}>
              {item.reason === 'OVERPAYMENT' ? 'Открыть переплату' : 'Открыть возврат'}
            </button>
          </>}
        </li>)}
      </ul> : <p className="empty">Поступлений на разбор нет.</p>}
      {(cursors.length > 0 || nextCursor) && <div className="control-actions">
        {cursors.length > 0 && <button type="button"
          onClick={() => readPage(cursors.slice(0, -1))}>Предыдущая страница</button>}
        {nextCursor && <button type="button"
          onClick={() => readPage([...cursors, nextCursor])}>Следующая страница</button>}
      </div>}
    </>}
    {selected?.reason === 'PAID_HOLD_NOT_CONFIRMED' &&
      <PaidHoldWork key={selected.id} scope={scope} review={selected} csrf={csrf} expired={expired} close={close}/>}
    {selected && 'scope' in selected &&
      <OwnerWork key={selected.id} scope={selected.scope} csrf={csrf} expired={expired} close={close}
        paymentReview={{target: selected, changed: () => setRevision(value => value + 1)}}/>}
  </section>;
}
