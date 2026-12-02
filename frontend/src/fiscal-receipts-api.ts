import {businessPath, instant, integer, invalid, object, schedulingRequest, sessionPath, sessionReferences, uuid} from './scheduling-api';
import type {BusinessScope} from './owner-calendar-api';
import type {SchedulingScope} from './scheduling-api';

const kinds = ['PREPAYMENT', 'REFUND', 'OFFSET', 'CORRECTION'] as const;
const statuses = ['REQUIRED', 'WAITING', 'FAILED', 'REGISTERED', 'DELIVERED', 'REVIEW'] as const;
const blocks = ['FISCAL_REQUISITE_REQUIRED', 'FISCAL_PROFILE_ERROR'] as const;

export type FiscalBlock = typeof blocks[number];
export type FiscalReceipt = {
  id: string;
  kind: typeof kinds[number];
  status: typeof statuses[number];
  amount_minor: number;
  currency: 'RUB';
  profile_version_id: string | null;
  responsible_id: string | null;
  due_at: string | null;
  overdue: boolean;
  requires_delivery: boolean;
  source_movement_id: string;
  related_movement_id: string | null;
  related_receipt_id: string | null;
  registered_by: string | null;
  registered_at: string | null;
  delivered_by: string | null;
  delivered_at: string | null;
  error_code: string | null;
  can_record_service: boolean;
};

const receiptKeys = ['id', 'kind', 'status', 'amount_minor', 'currency', 'profile_version_id', 'responsible_id',
  'due_at', 'overdue', 'requires_delivery', 'source_movement_id', 'related_movement_id', 'related_receipt_id', 'registered_by',
  'registered_at', 'delivered_by', 'delivered_at', 'error_code', 'can_record_service'] as const;

export type FiscalHoldView = {
  items: FiscalReceipt[];
  live_ready: false;
  checkout_block_reason: FiscalBlock | null;
  refund_block_reason: FiscalBlock | null;
};

export type FiscalTask = FiscalReceipt & {scope: SchedulingScope; hold_id: string; allocation_id: string};
export type FiscalTaskPage = {items: FiscalTask[]; next_cursor: string | null};
export type FiscalAction = {action: 'WAIT' | 'SERVICE_PERFORMED'} |
  {action: 'REGISTER' | 'DELIVER'; evidence_token: string} |
  {action: 'FAIL'; error_code: 'TEST_PROCEDURE_FAILED'};

export const fiscalEvidenceToken = /^test_[A-Za-z0-9_-]{32,64}$/;

function parseReceipt(value: unknown): FiscalReceipt {
  const row = object(value, receiptKeys);
  if (!uuid(row.id) || !uuid(row.source_movement_id) || row.currency !== 'RUB' ||
      !integer(row.amount_minor, 1, Number.MAX_SAFE_INTEGER) ||
      !kinds.some(kind => kind === row.kind) || !statuses.some(status => status === row.status) ||
      typeof row.overdue !== 'boolean' || typeof row.requires_delivery !== 'boolean' ||
      typeof row.can_record_service !== 'boolean' ||
      ![row.profile_version_id, row.responsible_id, row.related_movement_id, row.related_receipt_id, row.registered_by, row.delivered_by]
        .every(id => id === null || uuid(id)) ||
      ![row.due_at, row.registered_at, row.delivered_at].every(date => date === null || instant(date)) ||
      (row.error_code !== null && (typeof row.error_code !== 'string' || !/^[A-Z_]{1,60}$/.test(row.error_code)))) return invalid();
  return row as FiscalReceipt;
}

export function parseFiscalHold(value: unknown): FiscalHoldView {
  const view = object(value, ['items', 'live_ready', 'checkout_block_reason', 'refund_block_reason']);
  if (view.live_ready !== false || !Array.isArray(view.items) ||
      ![view.checkout_block_reason, view.refund_block_reason].every(reason => reason === null || blocks.some(block => block === reason))) return invalid();
  const items = view.items.map(parseReceipt);
  if (new Set(items.map(item => item.id)).size !== items.length) return invalid();
  return {...view, items} as FiscalHoldView;
}

function parseTaskPage(value: unknown, scope: BusinessScope): FiscalTaskPage {
  const page = object(value, ['items', 'next_cursor']);
  if (!Array.isArray(page.items) || (page.next_cursor !== null && !uuid(page.next_cursor))) return invalid();
  const items = page.items.map(raw => {
    const {scope: selected, ...row} = object(raw, [...receiptKeys, 'scope']);
    const task = object(selected, ['workspace_id', 'business_id', 'conversation_id', 'request_id', 'session_id',
      'client_id', 'quote_id', 'order_id', 'hold_id', 'allocation_id']);
    if (task.workspace_id !== scope.workspace || task.business_id !== scope.business || !Object.values(task).every(uuid)) return invalid();
    const ids = task as Record<string, string>;
    return {...parseReceipt(row), hold_id: ids.hold_id, allocation_id: ids.allocation_id, scope: {
      ...scope, conversation: ids.conversation_id, request: ids.request_id, session: ids.session_id,
      client: ids.client_id, quote: ids.quote_id, order: ids.order_id,
    }};
  });
  if (new Set(items.map(item => item.id)).size !== items.length) return invalid();
  return {items, next_cursor: page.next_cursor as string | null};
}

const receiptConflicts = ['STALE_STATE', 'EVIDENCE_MISMATCH', 'IDEMPOTENCY_KEY_CONFLICT',
  'FISCAL_REQUISITE_REQUIRED', 'FISCAL_PROFILE_ERROR'];

export const fiscalReceiptsApi = {
  async read(scope: SchedulingScope, holdId: string, signal: AbortSignal) {
    const query = new URLSearchParams({...sessionReferences(scope), hold_id: holdId});
    return parseFiscalHold(await schedulingRequest(`${sessionPath(scope)}/fiscal-receipts?${query}`, signal));
  },
  async tasks(scope: BusinessScope, cursor: string | null, signal: AbortSignal) {
    const query = cursor === null ? '' : `?cursor=${encodeURIComponent(cursor)}`;
    return parseTaskPage(await schedulingRequest(`${businessPath(scope.workspace, scope.business)}/fiscal-receipt-tasks${query}`, signal), scope);
  },
  async command(scope: SchedulingScope, holdId: string, receiptId: string, command: FiscalAction,
    key: string, csrf: string, signal: AbortSignal) {
    const view = object(await schedulingRequest(`${sessionPath(scope)}/fiscal-receipts/${encodeURIComponent(receiptId)}`, signal, {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf, 'Idempotency-Key': key},
      body: JSON.stringify({...sessionReferences(scope), hold_id: holdId, ...command}),
    }, receiptConflicts), ['id']);
    if (typeof view.id !== 'string' || !uuid(view.id)) return invalid();
    return {id: view.id};
  },
};
