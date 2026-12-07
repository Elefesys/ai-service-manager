import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {afterEach, expect, test, vi} from 'vitest';
import {PaymentReconciliationReview} from './PaymentReconciliationReview';

afterEach(() => vi.unstubAllGlobals());

const id = '018f0000-0000-7000-8000-000000000001';
const review = {
  id, amount_minor: 50_000, overpaid_minor: 0, currency: 'RUB',
  reason: 'PAID_HOLD_NOT_CONFIRMED', booking_issue: 'HOLD_EXPIRED',
  hold_id: '018f0000-0000-7000-8000-000000000002',
  visit_start: '2026-11-30T09:00:00Z', timezone: 'Asia/Novosibirsk',
};
const scope = {workspace: '018f0000-0000-7000-8000-000000000003', business: '018f0000-0000-7000-8000-000000000004'};
const businessUrl = `/api/v1/workspaces/${scope.workspace}/businesses/${scope.business}`;
const holdPath = `${businessUrl}/scheduling/conflicts?hold_id=${review.hold_id}`;
const holdEntry = {
  kind: 'HOLD', work_label: 'Роза · предплечье',
  selection: {client_id: id, conversation_id: id, request_id: id, quote_id: id, order_id: id, session_id: id},
  booking: {outcome: 'EXPIRED', hold_id: review.hold_id, allocation_id: id, resource_id: id,
    date: '2026-11-30', timezone: 'Asia/Novosibirsk', expires_at: '2026-11-29T09:00:00Z',
    visit_start: '2026-11-30T16:00:00+07:00', visit_end: '2026-11-30T17:00:00+07:00',
    busy_start: '2026-11-30T15:50:00+07:00', busy_end: '2026-11-30T17:10:00+07:00'},
};

test('refreshes the received amount and overpayment on the same owner review', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json({items: [review], next_cursor: null}))
    .mockResolvedValueOnce(Response.json({entries: [holdEntry]}))
    .mockResolvedValueOnce(Response.json({
      items: [{...review, amount_minor: 100_000, overpaid_minor: 50_000}], next_cursor: null,
    }))
    .mockResolvedValueOnce(Response.json({entries: [holdEntry]}));
  vi.stubGlobal('fetch', fetch);
  render(<PaymentReconciliationReview scope={scope} expired={vi.fn()} csrf="csrf"/>);

  await screen.findByText('Получено 500 ₽');
  expect(screen.getByRole('listitem')).toHaveAttribute('data-review-id', id);
  expect(screen.getByRole('listitem')).toHaveTextContent(`Роза · предплечье · Клиент №${id}`);
  expect(screen.queryByText(/Срок удержания до/)).toBeNull();
  expect(screen.queryByText(/Переплата/)).toBeNull();

  await userEvent.click(screen.getByRole('button', {name: 'Обновить поступления'}));
  await screen.findByText('Получено 1 000 ₽');
  const row = screen.getByRole('listitem');
  expect(row).toHaveAttribute('data-review-id', id);
  expect(within(row).getByText('Переплата 500 ₽')).toBeVisible();
  expect(within(row).getByText('Срок удержания истёк.')).toBeVisible();
  expect(fetch.mock.calls.map(([path]) => path)).toEqual([
    `${businessUrl}/payment-reconciliation-reviews`, holdPath,
    `${businessUrl}/payment-reconciliation-reviews`, holdPath,
  ]);
});

test('looks up only the original hold and stops if access to its work was revoked', async () => {
  const unbound = {id: '018f0000-0000-7000-8000-000000000005', amount_minor: 50_000,
    currency: 'RUB', reason: 'UNBOUND_PAYMENT'};
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json({items: [unbound, review], next_cursor: null}))
    .mockResolvedValueOnce(Response.json({entries: [holdEntry]}))
    .mockResolvedValueOnce(Response.json({error: {code: 'ACCESS_DENIED'}}, {status: 403}));
  vi.stubGlobal('fetch', fetch);
  const accessDenied = vi.fn();
  render(<PaymentReconciliationReview scope={scope} expired={vi.fn()} accessDenied={accessDenied} csrf="csrf"/>);

  const unboundRow = await screen.findByText('Платёж получен, заказ не определён');
  expect(within(unboundRow.closest('[role="listitem"]')!).queryByRole('button')).toBeNull();
  await userEvent.click(screen.getByRole('button', {name: 'Открыть работу'}));
  expect(await screen.findByRole('alert')).toHaveTextContent('Исходное удержание недоступно.');
  expect(accessDenied).toHaveBeenCalledOnce();
  expect(fetch.mock.calls.map(([path]) => path)).toEqual([
    `${businessUrl}/payment-reconciliation-reviews`,
    holdPath, holdPath,
  ]);
});
