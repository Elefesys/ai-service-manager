import {useEffect, useId, useState} from 'react';
import {clientPaymentsApi, type PaymentReconciliationPage} from './client-payments-api';
import {priceAmount} from './configuration-api';
import {IntakeError} from './intake-api';
import type {BusinessScope} from './owner-calendar-api';

type Reading = PaymentReconciliationPage | {error: string};

const bookingIssueLabel = {
  HOLD_EXPIRED: 'Срок удержания истёк.',
  HOLD_RELEASED: 'Удержание больше не действует.',
  AGREEMENT_CHANGED: 'Согласованные условия изменились.',
  CALENDAR_CONFLICT: 'Время занято.',
};

function reviewAmount(amount: number, currency: string) {
  return currency === 'RUB' ? priceAmount(amount)
    : `${(amount / 100).toLocaleString('ru-RU', {maximumFractionDigits: 2})} ${currency}`;
}

export function PaymentReconciliationReview({scope: {workspace, business}, expired}: {
  scope: BusinessScope;
  expired: () => void;
}) {
  const title = useId();
  const [reading, setReading] = useState<Reading | null>(null);
  const [cursors, setCursors] = useState<string[]>([]);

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
  }, [workspace, business, cursors, expired]);

  function readPage(next: string[]) {
    setReading(null);
    setCursors(next);
  }

  const page = reading && 'items' in reading ? reading : null;
  const nextCursor = page?.next_cursor;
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
          </> : <>
            <strong>Получено {reviewAmount(item.amount_minor, item.currency)}</strong>
            {item.overpaid_minor > 0 && <span>Переплата {reviewAmount(item.overpaid_minor, item.currency)}</span>}
            <span>Оплата получена, визит не подтверждён</span>
            <span>{bookingIssueLabel[item.booking_issue]}</span>
            <time dateTime={item.visit_start}>{new Date(item.visit_start).toLocaleString('ru-RU', {
              timeZone: item.timezone, dateStyle: 'short', timeStyle: 'short',
            })} · {item.timezone}</time>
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
  </section>;
}
