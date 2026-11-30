import {expect, test, vi} from 'vitest';
import {clientPaymentsApi, parsePaymentActivity, paymentAmountMinor} from './client-payments-api';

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

test('parses exact RUB input in kopecks, with the same bound as owner commands', () => {
  expect(['500', '500.01', '0,01', '1,2', '1000000000'].map(paymentAmountMinor)).toEqual([
    50000, 50001, 1, 120, 100_000_000_000,
  ]);
  expect(['500.001', '0', '-2', '1e3', '1000000000,01'].map(paymentAmountMinor)).toEqual([
    null, null, null, null, null,
  ]);
});

test('validates movement IDs, signed corrections and the source before displaying owner activity', () => {
  const receipt = {id: id(12), kind: 'PAYMENT', payment_id: null, source: 'MANUAL', method: 'CASH',
    amount_minor: 50000, actor_id: id(20), recorded_at: '2026-11-30T09:10:13Z', reason: 'Наличные',
    status: 'RECORDED', refunded_minor: 0, reserved_minor: 0, available_minor: 30000};
  const correction = {...receipt, id: id(13), kind: 'CORRECTION', payment_id: receipt.id, amount_minor: -20000,
    reason: 'Исправление', refunded_minor: null, reserved_minor: null, available_minor: null};
  const activity = (entries: unknown[]) => ({online_payment_uncertain: false, entries});
  expect(parsePaymentActivity(activity([receipt, correction]))).toEqual(activity([receipt, correction]));
  for (const entries of [[receipt, receipt], [receipt, {...correction, amount_minor: 20000}],
    [{...receipt, actor_id: null}], [{...receipt, amount_minor: 50000.1}], [{...receipt, reserved_minor: -1}]]) {
    expect(() => parsePaymentActivity(activity(entries))).toThrow('INVALID_RESPONSE');
  }
});
