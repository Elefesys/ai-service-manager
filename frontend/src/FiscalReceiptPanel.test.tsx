import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {afterEach, expect, test, vi} from 'vitest';
import {FiscalReceiptPanel} from './FiscalReceiptPanel';
import {FiscalReceiptTasks} from './FiscalReceiptTasks';
import type {FiscalReceipt} from './fiscal-receipts-api';
import type {SchedulingScope} from './scheduling-api';

const id = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`;
const scope: SchedulingScope = {workspace: id(1), business: id(2), conversation: id(3), client: id(4),
  request: id(5), quote: id(6), order: id(7), session: id(8)};
const holdId = id(9);
const actor = id(20);
const date = '2026-12-01T10:00:00+07:00';
const receipt: FiscalReceipt = {id: id(11), kind: 'PREPAYMENT', status: 'REQUIRED', amount_minor: 50000, currency: 'RUB',
  profile_version_id: id(12), responsible_id: actor, due_at: date, overdue: false, requires_delivery: true,
  source_movement_id: id(13), related_movement_id: null, related_receipt_id: null,
  registered_by: null, registered_at: null, delivered_by: null, delivered_at: null, error_code: null, can_record_service: false};
const refund: FiscalReceipt = {...receipt, id: id(14), kind: 'REFUND', amount_minor: 30000,
  source_movement_id: id(15), related_movement_id: receipt.source_movement_id, related_receipt_id: receipt.id};
const view = (items: FiscalReceipt[]) => Response.json({items, live_ready: false, checkout_block_reason: null, refund_block_reason: null});

function show() {
  return render(<FiscalReceiptPanel scope={scope} holdId={holdId} csrf="controlled" expired={vi.fn()}/>);
}

afterEach(() => vi.unstubAllGlobals());

test('records proof and delivery separately, then restores only saved authors, dates and status', async () => {
  const registration = `test_${'a'.repeat(32)}`;
  const delivery = `test_${'b'.repeat(32)}`;
  let current = receipt;
  const fetch = vi.fn(async (_url: string, init: RequestInit) => {
    if (init.method !== 'POST') return view([current]);
    const body = JSON.parse(String(init.body));
    if (body.action === 'REGISTER') {
      current = {...current, status: 'REGISTERED', registered_by: actor, registered_at: date};
    } else {
      current = {...current, status: 'DELIVERED', delivered_by: actor, delivered_at: date};
    }
    return Response.json({id: current.id});
  });
  vi.stubGlobal('fetch', fetch);
  const panel = show();
  const user = userEvent.setup();
  const row = await screen.findByTestId(`fiscal-receipt-${receipt.id}`);
  expect(row).toHaveTextContent('Тестовый чек на предоплату 500 ₽ — требуется');
  await user.click(within(row).getByRole('button', {name: 'Зарегистрировать чек'}));
  const enterProof = () => within(row).getByLabelText('Идентификатор тестового доказательства');
  expect(enterProof()).toHaveAttribute('type', 'password');
  expect(within(row).getByRole('button', {name: 'Подтвердить регистрацию'})).toBeDisabled();
  await user.type(enterProof(), registration);
  await user.click(within(row).getByRole('button', {name: 'Подтвердить регистрацию'}));
  expect(await within(row).findByText(/зарегистрирован, ждём передачи/)).toBeVisible();
  expect(within(row).getByText('Автор регистрации')).toBeVisible();
  expect(within(row).queryByText('Автор передачи')).not.toBeInTheDocument();
  await user.click(within(row).getByRole('button', {name: 'Отметить передачу'}));
  expect(enterProof()).toHaveValue('');
  await user.type(enterProof(), delivery);
  await user.click(within(row).getByRole('button', {name: 'Подтвердить передачу'}));
  expect(await within(row).findByText(/Тестовый чек на предоплату 500 ₽ — передан клиенту/)).toBeVisible();
  expect(within(row).getByText('Автор передачи')).toBeVisible();

  panel.unmount();
  show();
  const saved = await screen.findByTestId(`fiscal-receipt-${receipt.id}`);
  expect(saved).toHaveAttribute('data-fiscal-status', 'DELIVERED');
  expect(saved).toHaveTextContent(actor);
  expect(saved.querySelectorAll(`time[datetime="${date}"]`)).toHaveLength(3);
  expect(saved).not.toHaveTextContent(registration);
  expect(saved).not.toHaveTextContent(delivery);
  const requests = fetch.mock.calls.filter(([, init]) => init.method === 'POST');
  expect(requests.map(([url]) => url.endsWith(`/fiscal-receipts/${receipt.id}`))).toEqual([true, true]);
  expect(requests.map(([, init]) => JSON.parse(String(init.body)))).toEqual([
    {client_id: scope.client, quote_id: scope.quote, order_id: scope.order, hold_id: holdId, action: 'REGISTER', evidence_token: registration},
    {client_id: scope.client, quote_id: scope.quote, order_id: scope.order, hold_id: holdId, action: 'DELIVER', evidence_token: delivery},
  ]);
});

test('shows independent overdue return and correction, and records service only with explicit confirmation', async () => {
  let items: FiscalReceipt[] = [{...receipt, can_record_service: true},
    {...refund, overdue: true, status: 'FAILED', error_code: 'TEST_PROCEDURE_FAILED'},
    {...refund, id: id(16), kind: 'CORRECTION', amount_minor: 20000, status: 'WAITING'}];
  const offset: FiscalReceipt = {...refund, id: id(17), kind: 'OFFSET', amount_minor: 20000};
  const fetch = vi.fn(async (_url: string, init: RequestInit) => {
    if (init.method !== 'POST') return view(items);
    items = [receipt, ...items.slice(1), offset];
    return Response.json({id: offset.id});
  });
  vi.stubGlobal('fetch', fetch);
  show();
  const user = userEvent.setup();
  const row = await screen.findByTestId(`fiscal-receipt-${receipt.id}`);
  const returned = screen.getByTestId(`fiscal-receipt-${refund.id}`);
  expect(returned).toHaveTextContent('Тестовый чек на возврат 300 ₽ — ошибка · срок истёк');
  expect(returned).toHaveTextContent('Тестовая процедура завершилась ошибкой.');
  expect(returned).toHaveAttribute('data-related-movement-id', receipt.source_movement_id);
  expect(screen.getByText('Тестовый чек на коррекцию 200 ₽ — в ожидании')).toBeVisible();
  await user.click(within(row).getByRole('button', {name: 'Отметить оказание услуги'}));
  const confirm = within(row).getByRole('button', {name: 'Подтвердить оказание услуги'});
  expect(confirm).toBeDisabled();
  expect(fetch.mock.calls.filter(([, init]) => init.method === 'POST')).toHaveLength(0);
  await user.click(within(row).getByRole('checkbox', {name: 'Услуга оказана'}));
  await user.click(confirm);
  expect(await screen.findByTestId(`fiscal-receipt-${offset.id}`)).toHaveTextContent('Тестовый чек на зачёт предоплаты 200 ₽');
  expect(screen.getByTestId(`fiscal-receipt-${offset.id}`)).toHaveAttribute('data-related-receipt-id', receipt.id);
  const post = fetch.mock.calls.find(([, init]) => init.method === 'POST');
  expect(JSON.parse(String(post?.[1].body))).toMatchObject({hold_id: holdId, action: 'SERVICE_PERFORMED'});
});

test('opens the exact hold card from one refund task with no confirmed execution time', async () => {
  const allocation = id(30);
  const review: FiscalReceipt = {...refund, status: 'REVIEW', profile_version_id: null, responsible_id: null,
    due_at: null, requires_delivery: false, error_code: 'HISTORICAL_OPERATION_TIME_UNKNOWN'};
  const task = {...review, scope: {workspace_id: scope.workspace, business_id: scope.business,
    conversation_id: scope.conversation, client_id: scope.client, request_id: scope.request, quote_id: scope.quote,
    order_id: scope.order, session_id: scope.session, hold_id: holdId, allocation_id: allocation}};
  const fetch = vi.fn(async (url: string) => {
    if (url.endsWith('/fiscal-receipt-tasks')) return Response.json({items: [task], next_cursor: null});
    if (url.includes('/booking?')) return Response.json({request_id: scope.request, quote_id: scope.quote,
      order_id: scope.order, session_id: scope.session, booking: null, history: [], requires_prepayment: true});
    if (url.includes('/payment-obligation?')) return Response.json({hold_id: holdId, allocation_id: allocation,
      expires_at: date, hold_status: 'EXPIRED', requires_prepayment: true, obligation: null});
    if (url.includes('/payment-activity?')) return Response.json({online_payment_uncertain: false, entries: []});
    if (url.includes('/fiscal-receipts?')) return view([receipt, review]);
    throw new Error('Unexpected console request');
  });
  vi.stubGlobal('fetch', fetch);
  render(<FiscalReceiptTasks scope={scope} csrf="controlled" expired={vi.fn()}/>);
  const user = userEvent.setup();
  const unresolved = await screen.findByTestId(`fiscal-task-${review.id}`);
  expect(unresolved).toHaveTextContent('Тестовый чек на возврат 300 ₽ — нужно проверить время возврата');
  expect(unresolved.querySelector('time')).toBeNull();
  expect(within(screen.getByRole('list', {name: 'Задачи по чекам'})).getAllByRole('listitem')).toHaveLength(1);
  await user.click(within(unresolved).getByRole('button', {name: 'Открыть карточку чека'}));
  const card = screen.getByRole('region', {name: 'Карточка чека из Action Center'});
  const returned = await within(card).findByTestId(`fiscal-receipt-${review.id}`);
  expect(returned).toHaveAttribute('data-related-receipt-id', receipt.id);
  expect(returned).toHaveTextContent('Не удалось подтвердить время возврата для выбора профиля и срока чека.');
  expect(returned.querySelector('time')).toBeNull();
  expect(fetch.mock.calls.map(([url]) => url)).toContain(`/api/v1/workspaces/${scope.workspace}/businesses/${scope.business}` +
    `/intake/conversations/${scope.conversation}/service-requests/${scope.request}/sessions/${scope.session}/fiscal-receipts` +
    `?client_id=${scope.client}&quote_id=${scope.quote}&order_id=${scope.order}&hold_id=${holdId}`);
});
