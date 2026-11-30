import {expect, test, vi} from 'vitest';
import {clientPaymentsApi} from './client-payments-api';

const id = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`;
const scope = {workspace: id(1), business: id(2)};
const payment = (n: number) => ({id: id(n), amount_minor: 50_000, currency: 'RUB', reason: 'UNBOUND_PAYMENT'});
const paidHold = {
  ...payment(3), reason: 'PAID_HOLD_NOT_CONFIRMED', booking_issue: 'HOLD_EXPIRED',
  hold_id: id(4), visit_start: '2026-11-30T09:00:00Z', timezone: 'Asia/Novosibirsk',
  amount_minor: 100_000, overpaid_minor: 50_000,
};

test('reads a scoped page and continues strictly before the last shown receipt', async () => {
  const items = Array.from({length: 50}, (_, index) => payment(80 - index));
  const next = items[49].id;
  const rest = [payment(30), payment(29)];
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json({items, next_cursor: next}))
    .mockResolvedValueOnce(Response.json({items: rest, next_cursor: null}));
  vi.stubGlobal('fetch', fetch);
  const {signal} = new AbortController();
  const path = `/api/v1/workspaces/${scope.workspace}/businesses/${scope.business}/payment-reconciliation-reviews`;

  await expect(clientPaymentsApi.reconciliationReviews(scope, null, signal)).resolves.toEqual({items, next_cursor: next});
  await expect(clientPaymentsApi.reconciliationReviews(scope, next, signal)).resolves.toEqual({items: rest, next_cursor: null});
  expect(fetch.mock.calls.map(([url]) => url)).toEqual([path, `${path}?cursor=${next}`]);
  expect(fetch.mock.calls.every(([, init]) => init.method === undefined && init.credentials === 'include' && init.cache === 'no-store')).toBe(true);
});

test.each([
  {items: [payment(3), payment(3)], next_cursor: null},
  {items: [{...payment(3), amount_minor: 50_000.5}], next_cursor: null},
  {items: [{...payment(3), amount_minor: 10_000_000_000_000}], next_cursor: null},
  {items: [{...payment(3), currency: 'rub'}], next_cursor: null},
  {items: [{...payment(3), reason: 'GET_UNAVAILABLE'}], next_cursor: null},
  {items: [{...payment(3), object_id: 'unexpected-private-field'}], next_cursor: null},
  {items: [{...paidHold, overpaid_minor: -1}], next_cursor: null},
  {items: [{...paidHold, overpaid_minor: 100_001}], next_cursor: null},
  {items: [{...paidHold, overpaid_minor: undefined}], next_cursor: null},
  {items: [payment(3)], next_cursor: id(2)},
])('rejects an invalid owner review response %#', async page => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(Response.json(page)));
  await expect(clientPaymentsApi.reconciliationReviews(scope, null, new AbortController().signal))
    .rejects.toMatchObject({status: 502, code: 'INVALID_RESPONSE'});
});
