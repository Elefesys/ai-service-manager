import {act, render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {afterEach, expect, test, vi} from 'vitest';
import {ManualPayment} from './ManualPayment';
import type {PaymentEntry, PaymentReceipt} from './client-payments-api';
import type {SchedulingScope} from './scheduling-api';

const id = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`;
const scope: SchedulingScope = {
  workspace: id(1), business: id(2), conversation: id(3), client: id(4),
  request: id(5), quote: id(6), order: id(7), session: id(8),
};
const receipt: PaymentReceipt = {
  id: id(11), kind: 'PAYMENT', payment_id: null, source: 'MANUAL', method: 'CASH',
  actor_id: id(20), recorded_at: '2026-11-30T09:15:17+07:00', reason: 'Наличные перед визитом',
  amount_minor: 50000, refunded_minor: 0, reserved_minor: 0, available_minor: 50000, status: 'RECORDED',
};

function view(onlinePaymentUncertain: boolean, entries: PaymentEntry[]) {
  return Response.json({online_payment_uncertain: onlinePaymentUncertain, entries});
}

function show() {
  const changed = vi.fn();
  const {unmount} = render(<ManualPayment scope={scope} holdId={id(9)} allocationId={id(10)} suggestedMinor={50000}
    csrf="owner-csrf" expired={vi.fn()} changed={changed}/>);
  return {user: userEvent.setup(), changed, unmount};
}

afterEach(() => vi.unstubAllGlobals());

test('explicitly acknowledges a possible second payment and records a transfer in exact kopecks', async () => {
  let committed = false;
  const fetch = vi.fn(async (_url: string, init: RequestInit) => {
    if (init.method !== 'POST') return committed ? view(false, [{...receipt, method: 'TRANSFER', amount_minor: 50001,
      available_minor: 50001, reason: 'Перевод перед визитом'}]) : view(true, []);
    committed = true;
    return Response.json({id: receipt.id});
  });
  vi.stubGlobal('fetch', fetch);
  const {user, changed} = show();
  const warning = await screen.findByText(/будет два поступления/);
  expect(warning).toBeVisible();
  await user.click(screen.getByRole('button', {name: 'Отметить оплату'}));
  await user.selectOptions(screen.getByLabelText('Способ оплаты'), 'TRANSFER');
  const amount = screen.getByLabelText('Сумма, ₽');
  expect(amount).toHaveValue('500,00');
  await user.clear(amount);
  await user.type(amount, '500,01');
  await user.type(screen.getByLabelText('Основание'), ' Перевод перед визитом ');
  const save = screen.getByRole('button', {name: 'Сохранить оплату'});
  expect(save).toBeDisabled();
  expect(fetch.mock.calls.filter(([, init]) => init.method === 'POST')).toHaveLength(0);
  await user.click(screen.getByRole('checkbox', {name: 'Подтверждаю риск двойного получения'}));
  await user.click(save);

  const entry = await screen.findByTestId(`payment-entry-${receipt.id}`);
  expect(entry).toHaveTextContent('Поступление 500,01 ₽ · Перевод');
  expect(entry).toHaveTextContent(receipt.actor_id!);
  expect(entry).toHaveTextContent('Перевод перед визитом');
  expect(entry.querySelector('time')).toHaveAttribute('datetime', receipt.recorded_at);
  expect(changed).toHaveBeenCalled();
  const [[url, request]] = fetch.mock.calls.filter(([, init]) => init.method === 'POST');
  expect(url).toMatch(/\/payment-receipts$/);
  expect(request.headers).toMatchObject({'X-CSRF-Token': 'owner-csrf', 'Idempotency-Key': expect.any(String)});
  expect(JSON.parse(String(request.body))).toEqual({client_id: scope.client, quote_id: scope.quote, order_id: scope.order,
    hold_id: id(9), amount_minor: 50001, method: 'TRANSFER', reason: 'Перевод перед визитом', acknowledge_online_risk: true});
});

test('retries the exact payment after a lost response and locks edits until the outcome is known', async () => {
  let postCount = 0;
  const fetch = vi.fn(async (_url: string, init: RequestInit) => {
    if (init.method !== 'POST') return view(false, postCount === 2 ? [receipt] : []);
    postCount += 1;
    if (postCount === 1) throw new TypeError('lost response');
    return Response.json({id: receipt.id});
  });
  vi.stubGlobal('fetch', fetch);
  const {user} = show();
  await screen.findByText('Поступлений пока нет.');
  await user.click(screen.getByRole('button', {name: 'Отметить оплату'}));
  await user.type(screen.getByLabelText('Основание'), receipt.reason!);
  await user.click(screen.getByRole('button', {name: 'Сохранить оплату'}));
  const repeat = await screen.findByRole('button', {name: 'Повторить ту же команду'});
  expect(screen.getByLabelText('Сумма, ₽')).toBeDisabled();
  expect(screen.getByRole('button', {name: 'Отметить оплату'})).toBeDisabled();
  await user.click(repeat);
  await screen.findByTestId(`payment-entry-${receipt.id}`);
  const requests = fetch.mock.calls.filter(([, init]) => init.method === 'POST');
  expect(requests).toHaveLength(2);
  expect(requests[0][0]).toBe(requests[1][0]);
  expect(requests[0][1].headers).toEqual(requests[1][1].headers);
  expect(requests[0][1].body).toBe(requests[1][1].body);
});

test('records a correction and requires an explicit confirmation of returned cash', async () => {
  const related = {...receipt, payment_id: receipt.id, refunded_minor: null, reserved_minor: null, available_minor: null};
  const correction = {...related, id: id(12), kind: 'CORRECTION', amount_minor: -20000, reason: 'Указал лишние 200 ₽'} as const;
  const refund = {...related, id: id(13), kind: 'REFUND', amount_minor: 10000, reason: 'Возврат части оплаты'} as const;
  let entries: PaymentEntry[] = [receipt];
  const fetch = vi.fn(async (url: string, init: RequestInit) => {
    if (init.method !== 'POST') return view(false, entries);
    if (url.endsWith('/payment-corrections')) {
      entries = [{...receipt, available_minor: 30000}, correction];
      return Response.json({id: correction.id});
    }
    entries = [{...receipt, refunded_minor: 10000, available_minor: 20000}, correction, refund];
    return Response.json({id: refund.id});
  });
  vi.stubGlobal('fetch', fetch);
  const {user} = show();
  const original = await screen.findByTestId(`payment-entry-${receipt.id}`);
  await user.click(within(original).getByRole('button', {name: 'Исправить оплату'}));
  await user.type(screen.getByLabelText('Уменьшение, ₽'), '200');
  await user.type(screen.getByLabelText('Основание'), correction.reason);
  await user.click(screen.getByRole('button', {name: 'Сохранить исправление'}));
  expect(await screen.findByTestId(`payment-entry-${correction.id}`)).toHaveTextContent('Исправление −200 ₽');
  expect(original).toHaveTextContent('Поступление 500 ₽');
  expect(original).toHaveTextContent('Доступно300 ₽');

  await user.click(within(original).getByRole('button', {name: 'Вернуть деньги'}));
  const amount = screen.getByLabelText('Сумма, ₽');
  expect(amount).toHaveValue('300,00');
  await user.clear(amount);
  await user.type(amount, '100');
  await user.type(screen.getByLabelText('Основание'), refund.reason);
  const save = screen.getByRole('button', {name: 'Подтвердить возврат'});
  expect(save).toBeDisabled();
  await user.click(screen.getByRole('checkbox', {name: 'Подтверждаю выдачу наличных клиенту'}));
  await user.click(save);
  expect(await screen.findByTestId(`payment-entry-${refund.id}`)).toHaveTextContent('Возврат 100 ₽');
  expect(original).toHaveTextContent('Доступно200 ₽');
  const requests = fetch.mock.calls.filter(([, init]) => init.method === 'POST');
  expect(JSON.parse(String(requests[0][1].body))).toMatchObject({payment_id: receipt.id, amount_minor: 20000});
  expect(JSON.parse(String(requests[1][1].body))).toMatchObject({payment_id: receipt.id, amount_minor: 10000, confirm_offline: true});
});

test('shows the reserved amount and remaining balance while an online refund needs reconciliation', async () => {
  const online: PaymentReceipt = {...receipt, id: id(15), source: 'YOOKASSA', method: null, actor_id: null, reason: null,
    status: 'SUCCEEDED', reserved_minor: 30000, available_minor: 20000};
  const operation: PaymentEntry = {...online, id: id(16), kind: 'REFUND', payment_id: online.id, actor_id: receipt.actor_id,
    reason: 'Частичный возврат', amount_minor: 30000, status: 'UNKNOWN', refunded_minor: null, reserved_minor: null, available_minor: null};
  vi.stubGlobal('fetch', vi.fn(async () => view(false, [online, operation])));
  show();
  const original = await screen.findByTestId(`payment-entry-${online.id}`);
  expect(original).toHaveTextContent('В резерве300 ₽');
  expect(original).toHaveTextContent('Доступно200 ₽');
  expect(within(original).queryByRole('button', {name: 'Исправить оплату'})).not.toBeInTheDocument();
  expect(screen.getByTestId(`payment-entry-${operation.id}`)).toHaveTextContent('Нужна сверка');
});

const onlineReceipt: PaymentReceipt = {...receipt, id: id(15), source: 'YOOKASSA', method: null,
  actor_id: null, reason: null, status: 'RECORDED'};
const onlineRefund: PaymentEntry = {...onlineReceipt, id: id(16), kind: 'REFUND', payment_id: onlineReceipt.id,
  amount_minor: 30000, refunded_minor: null, reserved_minor: null, available_minor: null};

test.each(['succeeded', 'canceled'])('restores a shop reserve after reload and refreshes the %s result', async result => {
  const pending = {...onlineReceipt, reserved_minor: 30000, available_minor: 20000};
  let entries: PaymentEntry[] = [pending];
  const fetch = vi.fn(async (_url: string, _init: RequestInit) => view(false, entries));
  vi.stubGlobal('fetch', fetch);
  const first = show();
  expect(await screen.findByTestId(`payment-entry-${pending.id}`)).toHaveTextContent('В резерве300 ₽');
  first.unmount();

  const {user} = show();
  const original = await screen.findByTestId(`payment-entry-${pending.id}`);
  expect(original).toHaveTextContent('Поступление 500 ₽');
  expect(original).toHaveTextContent('В резерве300 ₽');
  expect(original).toHaveTextContent('Доступно200 ₽');
  expect(screen.queryByTestId(`payment-entry-${onlineRefund.id}`)).not.toBeInTheDocument();
  await user.click(within(original).getByRole('button', {name: 'Вернуть деньги'}));
  const amount = screen.getByLabelText('Сумма, ₽');
  expect(amount).toHaveValue('200,00');
  await user.clear(amount);
  await user.type(amount, '300');
  await user.type(screen.getByLabelText('Основание'), 'Частичный возврат');
  expect(screen.getByText('Доступно 200 ₽.')).toBeVisible();
  expect(screen.getByRole('button', {name: 'Подтвердить возврат'})).toBeDisabled();

  const refresh = screen.getByRole('button', {name: 'Обновить поступления'});
  if (result === 'succeeded') {
    const local: PaymentEntry = {...onlineRefund, id: id(17), amount_minor: 20000,
      actor_id: receipt.actor_id, reason: 'Остаток', status: 'SUCCEEDED'};
    entries = [{...pending, refunded_minor: 20000, available_minor: 0}, local];
    await user.click(refresh);
    expect(await screen.findByTestId(`payment-entry-${local.id}`)).toBeVisible();
    expect(original).toHaveTextContent('В резерве300 ₽');
    expect(original).toHaveTextContent('Доступно0 ₽');
    entries = [{...onlineReceipt, refunded_minor: 50000, available_minor: 0}, local, onlineRefund];
    await user.click(refresh);
    expect(await screen.findByTestId(`payment-entry-${onlineRefund.id}`)).toHaveTextContent('Возврат 300 ₽');
    expect(original).toHaveTextContent('Возвращено500 ₽');
    expect(original).toHaveTextContent('Доступно0 ₽');
  } else {
    entries = [onlineReceipt];
    await user.click(refresh);
    expect(await screen.findByText('500 ₽', {selector: 'dd'})).toBeVisible();
    expect(original).toHaveTextContent('Возвращено0 ₽');
    expect(original).toHaveTextContent('Доступно500 ₽');
    expect(screen.getByRole('button', {name: 'Подтвердить возврат'})).toBeEnabled();
  }
  expect(original).toHaveTextContent('В резерве0 ₽');
  expect(fetch.mock.calls.every(([, init]) => init.method !== 'POST')).toBe(true);
});

test('stops checking a verified shop reserve once the reserve is released', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(view(false, [{...onlineReceipt, reserved_minor: 30000, available_minor: 20000}]))
    .mockResolvedValueOnce(view(false, [onlineReceipt]));
  vi.stubGlobal('fetch', fetch);
  vi.useFakeTimers();
  try {
    const {changed} = show();
    await act(async () => {await vi.advanceTimersByTimeAsync(0);});
    const original = screen.getByTestId(`payment-entry-${onlineReceipt.id}`);
    expect(original).toHaveTextContent('Доступно200 ₽');
    await act(async () => {await vi.advanceTimersByTimeAsync(2000);});
    expect(original).toHaveTextContent('Доступно500 ₽');
    expect(changed).toHaveBeenCalledTimes(1);
    await act(async () => {await vi.advanceTimersByTimeAsync(6000);});
    expect(fetch).toHaveBeenCalledTimes(2);
  } finally {
    vi.useRealTimers();
  }
});

test('shows a rejected online decision with the full original amount available for a new decision', async () => {
  const rejected: PaymentEntry = {...onlineRefund, actor_id: receipt.actor_id,
    reason: 'Возврат по решению владельца', status: 'REJECTED'};
  const fetch = vi.fn(async (_url: string, _init: RequestInit) => view(false, [onlineReceipt, rejected]));
  vi.stubGlobal('fetch', fetch);
  const {user} = show();
  const original = await screen.findByTestId(`payment-entry-${onlineReceipt.id}`);
  expect(original).toHaveTextContent('В резерве0 ₽');
  expect(original).toHaveTextContent('Доступно500 ₽');
  expect(screen.getByTestId(`payment-entry-${rejected.id}`)).toHaveTextContent('Возврат отклонён');
  expect(screen.queryByText('Нужна сверка')).not.toBeInTheDocument();
  await user.click(within(original).getByRole('button', {name: 'Вернуть деньги'}));
  expect(screen.getByLabelText('Сумма, ₽')).toHaveValue('500,00');
  await user.type(screen.getByLabelText('Основание'), 'Новое решение');
  expect(screen.getByRole('button', {name: 'Подтвердить возврат'})).toBeEnabled();
  expect(fetch.mock.calls.every(([, init]) => init.method !== 'POST')).toBe(true);
});

test('refreshes the hold summary on a second confirmed payment and stops polling when the card closes', async () => {
  const online: PaymentReceipt = {...receipt, id: id(15), source: 'YOOKASSA', method: null, actor_id: null,
    reason: null, status: 'SUCCEEDED'};
  const fetch = vi.fn().mockResolvedValueOnce(view(true, [receipt])).mockResolvedValueOnce(view(true, [receipt, online]));
  vi.stubGlobal('fetch', fetch);
  vi.useFakeTimers();
  try {
    const {changed, unmount} = show();
    await act(async () => {await vi.advanceTimersByTimeAsync(0);});
    expect(screen.getByTestId(`payment-entry-${receipt.id}`)).toBeVisible();
    await act(async () => {await vi.advanceTimersByTimeAsync(2000);});
    expect(screen.getByTestId(`payment-entry-${online.id}`)).toHaveTextContent('Поступление 500 ₽ · ЮKassa');
    expect(changed).toHaveBeenCalledTimes(1);
    unmount();
    await act(async () => {await vi.advanceTimersByTimeAsync(6000);});
    expect(fetch).toHaveBeenCalledTimes(2);
  } finally {
    vi.useRealTimers();
  }
});
