import {businessPath, instant, integer, invalid, object, record, schedulingRequest, sessionPath, sessionReferences, uuid} from './scheduling-api';
import type {BusinessScope} from './owner-calendar-api';
import type {SchedulingScope} from './scheduling-api';

const paymentStatuses = ['UNPAID', 'CHECKING', 'PAID', 'REVIEW'] as const;
const paymentReviews = ['GET_UNAVAILABLE', 'ID_MISMATCH', 'MERCHANT_MISMATCH', 'MODE_MISMATCH',
  'CURRENCY_MISMATCH', 'AMOUNT_MISMATCH', 'UNBOUND_PAYMENT', 'BINDING_CONFLICT', 'UNCONFIRMED_PAYMENT',
  'UNKNOWN_PAYMENT', 'PAYMENT_UNVERIFIED', 'REFUND_MISMATCH', 'INVALID_OBJECT', 'OVERPAYMENT',
  'TOTAL_OUT_OF_RANGE'] as const;

export type PaymentReview = typeof paymentReviews[number];
type Obligation = {
  id: string;
  status: typeof paymentStatuses[number];
  quote_version: string;
  terms_sha256: string;
  deposit_terms_version: string;
  acceptance_id: string;
  currency: 'RUB';
  mode: 'FIXED_DEPOSIT' | 'PERCENT_DEPOSIT' | 'FULL_PREPAYMENT';
  amount_minor: number;
  percent: number | null;
  rounding_version: 'HALF_UP_V1' | null;
  received_minor: number;
  credited_minor: number;
  overpaid_minor: number;
  refunded_minor: number;
  payment_review: PaymentReview | null;
} & (
  | {price_minor: number; price_range: null}
  | {price_minor: null; price_range: {authority: 'PROVISIONAL'; lower_minor: number; upper_minor: number}}
);

export type HoldPayment = {
  hold_id: string;
  allocation_id: string;
  expires_at: string;
  hold_status: 'HELD' | 'EXPIRED' | 'RELEASED' | 'CONFIRMED';
  requires_prepayment: boolean;
  obligation: Obligation | null;
};

type Hold = {hold_id: string; allocation_id: string};
export const maxPaymentMinor = 100_000_000_000;
export const maxPaymentReason = 300;
const validMoney = (value: unknown) => integer(value, 1, maxPaymentMinor);

export function paymentAmountMinor(input: string) {
  const match = /^(\d{1,10})(?:[,.](\d{1,2}))?$/.exec(input.trim());
  if (!match) return null;
  const minor = Number(match[1]) * 100 + Number((match[2] ?? '').padEnd(2, '0'));
  return validMoney(minor) ? minor : null;
}

export function paymentAmountText(minor: number) {
  const absolute = Math.abs(minor);
  const kopecks = absolute % 100;
  const rubles = ((absolute - kopecks) / 100).toLocaleString('ru-RU');
  const sign = minor < 0 ? '−' : '';
  return sign + rubles + (kopecks ? `,${String(kopecks).padStart(2, '0')}` : '');
}

export type PaymentMethod = 'CASH' | 'TRANSFER';
type PaymentSource = 'MANUAL' | 'YOOKASSA';
type PaymentEntryStatus = 'RECORDED' | 'PENDING' | 'UNKNOWN' | 'SUCCEEDED' | 'REJECTED';

type PaymentEntryBase = {
  id: string;
  source: PaymentSource;
  method: PaymentMethod | null;
  amount_minor: number;
  actor_id: string | null;
  recorded_at: string;
  reason: string | null;
  status: PaymentEntryStatus;
};
export type PaymentReceipt = PaymentEntryBase & {
  kind: 'PAYMENT';
  payment_id: null;
  refunded_minor: number;
  reserved_minor: number;
  available_minor: number;
};
export type PaymentEntry = PaymentReceipt | (PaymentEntryBase & {
  kind: 'CORRECTION' | 'REFUND';
  payment_id: string;
  refunded_minor: null;
  reserved_minor: null;
  available_minor: null;
});
export type PaymentActivity = {online_payment_uncertain: boolean; entries: PaymentEntry[]};

type AmountAndReason = {amount_minor: number; reason: string};
export type PaymentCommand = AmountAndReason & (
  {kind: 'receipt'; method: PaymentMethod; acknowledge_online_risk: boolean} |
  {kind: 'correction'; payment_id: string} |
  {kind: 'refund'; payment_id: string; confirm_offline: boolean}
);

const paymentCommands = {receipt: 'payment-receipts', correction: 'payment-corrections', refund: 'payment-refunds'} as const;
const paymentCommandConflicts = ['ONLINE_PAYMENT_UNCERTAIN', 'REFUND_BALANCE_INSUFFICIENT',
  'REFUND_CONFIRMATION_REQUIRED', 'IDEMPOTENCY_KEY_CONFLICT', 'STALE_STATE',
  'FISCAL_REQUISITE_REQUIRED', 'FISCAL_PROFILE_ERROR'] as const;
const paymentEntryStatuses = ['RECORDED', 'PENDING', 'UNKNOWN', 'SUCCEEDED', 'REJECTED'] as const;

export function parsePaymentActivity(value: unknown): PaymentActivity {
  const response = object(value, ['online_payment_uncertain', 'entries']);
  if (typeof response.online_payment_uncertain !== 'boolean' || !Array.isArray(response.entries)) return invalid();
  const ids = new Set<string>();
  const entries = response.entries.map(raw => {
    const entry = object(raw, ['id', 'kind', 'source', 'method', 'amount_minor', 'actor_id', 'recorded_at',
      'reason', 'payment_id', 'status', 'refunded_minor', 'reserved_minor', 'available_minor']);
    if (!uuid(entry.id) || typeof entry.id !== 'string' || ids.has(entry.id) || !instant(entry.recorded_at) ||
        !paymentEntryStatuses.some(status => status === entry.status) ||
        (entry.actor_id !== null && !uuid(entry.actor_id)) ||
        (entry.reason !== null && (typeof entry.reason !== 'string' || !entry.reason.trim() ||
          Array.from(entry.reason).length > maxPaymentReason))) return invalid();
    if (entry.source === 'MANUAL') {
      if ((entry.method !== 'CASH' && entry.method !== 'TRANSFER') || entry.actor_id === null || entry.reason === null) return invalid();
    } else if (entry.source !== 'YOOKASSA' || entry.method !== null) return invalid();
    const totals = [entry.refunded_minor, entry.reserved_minor, entry.available_minor];
    if (entry.kind === 'PAYMENT') {
      if (entry.payment_id !== null || !totals.every(total => integer(total, 0, Number.MAX_SAFE_INTEGER))) return invalid();
    } else if ((entry.kind !== 'CORRECTION' && entry.kind !== 'REFUND') ||
        !uuid(entry.payment_id) || !totals.every(total => total === null)) return invalid();
    if (entry.kind === 'CORRECTION' ? entry.source !== 'MANUAL' || !integer(entry.amount_minor, -maxPaymentMinor, -1)
      : !integer(entry.amount_minor, 1, Number.MAX_SAFE_INTEGER)) return invalid();
    ids.add(entry.id);
    return entry as PaymentEntry;
  });
  return {online_payment_uncertain: response.online_payment_uncertain, entries};
}

export const bookingIssueLabel = {
  HOLD_EXPIRED: 'Срок удержания истёк.',
  HOLD_RELEASED: 'Удержание больше не действует.',
  AGREEMENT_CHANGED: 'Согласованные условия изменились.',
  CALENDAR_CONFLICT: 'Время занято.',
};
export type BookingIssue = keyof typeof bookingIssueLabel;
type ReviewAmount = {id: string; amount_minor: number; currency: string};
export type PaidHoldReview = ReviewAmount & {
  reason: 'PAID_HOLD_NOT_CONFIRMED'; booking_issue: BookingIssue;
  hold_id: string; visit_start: string; timezone: string; overpaid_minor: number;
};
export type LinkedPaymentReview = ReviewAmount & Hold & {scope: SchedulingScope} & (
  {reason: 'OVERPAYMENT'; overpaid_minor: number} | {reason: 'REFUND_UNKNOWN'}
);
type ReconciliationReview = (ReviewAmount & {reason: 'UNBOUND_PAYMENT'}) | PaidHoldReview | LinkedPaymentReview;
export type PaymentReconciliationPage = {
  items: ReconciliationReview[];
  next_cursor: string | null;
};

function parseReconciliationReviews(value: unknown, scope: BusinessScope, cursor: string | null): PaymentReconciliationPage {
  const page = object(value, ['items', 'next_cursor']);
  if (!Array.isArray(page.items) || page.items.length > 50) return invalid();
  const items = page.items.map(raw => {
    const reason = record(raw) ? raw.reason : undefined;
    if (reason === 'PAID_HOLD_NOT_CONFIRMED') {
      const paid = object(raw, ['id', 'amount_minor', 'overpaid_minor', 'currency', 'reason', 'booking_issue',
        'hold_id', 'visit_start', 'timezone']);
      if (!uuid(paid.id) || !integer(paid.amount_minor, 1, Number.MAX_SAFE_INTEGER) || paid.currency !== 'RUB' ||
          !integer(paid.overpaid_minor, 0, paid.amount_minor) ||
          !uuid(paid.hold_id) || !instant(paid.visit_start) || typeof paid.timezone !== 'string' || !paid.timezone ||
          typeof paid.booking_issue !== 'string' || !Object.hasOwn(bookingIssueLabel, paid.booking_issue)) return invalid();
      try { new Intl.DateTimeFormat('ru-RU', {timeZone: paid.timezone}); } catch { return invalid(); }
      return paid as PaidHoldReview;
    }
    if (reason === 'OVERPAYMENT' || reason === 'REFUND_UNKNOWN') {
      const {scope: selection, ...item} = object(raw, ['id', 'amount_minor', 'currency', 'reason', 'scope',
        ...(reason === 'OVERPAYMENT' ? ['overpaid_minor'] : [])]);
      const work = object(selection, ['workspace_id', 'business_id', 'client_id', 'conversation_id',
        'request_id', 'quote_id', 'order_id', 'session_id', 'hold_id', 'allocation_id']);
      if (!uuid(item.id) || !integer(item.amount_minor, 1, Number.MAX_SAFE_INTEGER) || item.currency !== 'RUB' ||
          reason === 'OVERPAYMENT' && !integer(item.overpaid_minor, 1, item.amount_minor) ||
          work.workspace_id !== scope.workspace || work.business_id !== scope.business || !Object.values(work).every(uuid)) return invalid();
      const ids = work as Record<string, string>;
      return {...item, hold_id: ids.hold_id, allocation_id: ids.allocation_id, scope: {
        ...scope, client: ids.client_id, conversation: ids.conversation_id, request: ids.request_id,
        quote: ids.quote_id, order: ids.order_id, session: ids.session_id,
      }} as LinkedPaymentReview;
    }
    const item = object(raw, ['id', 'amount_minor', 'currency', 'reason']);
    if (!uuid(item.id) || !integer(item.amount_minor, 1, 9_999_999_999_999) ||
        typeof item.currency !== 'string' || !/^[A-Z]{3}$/.test(item.currency) ||
        item.reason !== 'UNBOUND_PAYMENT') return invalid();
    return item as ReconciliationReview;
  });
  let before = cursor;
  for (const {id} of items) {
    if (before !== null && id >= before) return invalid();
    before = id;
  }
  if (page.next_cursor !== null && (items.length !== 50 || page.next_cursor !== before)) return invalid();
  return {items, next_cursor: page.next_cursor as string | null};
}

export function parseHoldPayment(value: unknown, hold: Hold): HoldPayment {
  const view = object(value, ['hold_id', 'allocation_id', 'expires_at', 'hold_status', 'requires_prepayment', 'obligation']);
  if (view.hold_id !== hold.hold_id || view.allocation_id !== hold.allocation_id || !instant(view.expires_at) ||
      !['HELD', 'EXPIRED', 'RELEASED', 'CONFIRMED'].some(status => status === view.hold_status) ||
      typeof view.requires_prepayment !== 'boolean') return invalid();
  if (view.obligation === null) return view as HoldPayment;

  const payment = object(view.obligation, ['id', 'status', 'quote_version', 'terms_sha256', 'deposit_terms_version',
    'acceptance_id', 'currency', 'price_minor', 'price_range', 'mode', 'amount_minor', 'percent', 'rounding_version',
    'received_minor', 'credited_minor', 'overpaid_minor', 'refunded_minor', 'payment_review']);
  if (!view.requires_prepayment || !uuid(payment.id) || !paymentStatuses.some(status => status === payment.status) ||
      ![payment.received_minor, payment.credited_minor, payment.overpaid_minor, payment.refunded_minor]
        .every(value => integer(value, 0, Number.MAX_SAFE_INTEGER)) ||
      (payment.payment_review !== null && !paymentReviews.some(reason => reason === payment.payment_review)) ||
      !uuid(payment.deposit_terms_version) || !uuid(payment.acceptance_id) ||
      typeof payment.quote_version !== 'string' || !/^[1-9]\d{0,18}$/.test(payment.quote_version) ||
      typeof payment.terms_sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(payment.terms_sha256) ||
      payment.currency !== 'RUB' || !validMoney(payment.amount_minor) ||
      !['FIXED_DEPOSIT', 'PERCENT_DEPOSIT', 'FULL_PREPAYMENT'].some(mode => mode === payment.mode)) return invalid();
  if (payment.price_range === null) {
    if (!validMoney(payment.price_minor)) return invalid();
  } else {
    const range = object(payment.price_range, ['authority', 'lower_minor', 'upper_minor']);
    if (payment.mode !== 'FIXED_DEPOSIT' || payment.price_minor !== null || range.authority !== 'PROVISIONAL' ||
        !validMoney(range.lower_minor) || !validMoney(range.upper_minor) || range.lower_minor >= range.upper_minor) return invalid();
  }
  if (payment.mode === 'PERCENT_DEPOSIT') {
    if (!integer(payment.percent, 1, 100) ||
        (payment.rounding_version !== null && payment.rounding_version !== 'HALF_UP_V1')) return invalid();
  } else if (payment.percent !== null || payment.rounding_version !== null) return invalid();
  return view as HoldPayment;
}

const checkoutStatuses = ['QUEUED', 'UNKNOWN', 'WAITING', 'READY', 'NO_LINK', 'CANCELED', 'BLOCKED'] as const;
const checkoutReasons = ['CARD_MINIMUM', 'STORE_UNAVAILABLE', 'HOLD_INACTIVE', 'CONTEXT_CHANGED',
  'CHANNEL_RIGHTS_UNAVAILABLE', 'PROVIDER_UNKNOWN', 'IDEMPOTENCE_EXPIRED',
  'FISCAL_REQUISITE_REQUIRED', 'FISCAL_PROFILE_ERROR'] as const;
const deliveryStatuses = ['PENDING', 'DISPATCHING', 'SENT', 'FAILED', 'UNKNOWN'] as const;

export type Checkout = {
  id: string;
  obligation_id: string;
  hold_id: string;
  expires_at: string;
  status: typeof checkoutStatuses[number];
  reason: typeof checkoutReasons[number] | null;
  delivery: typeof deliveryStatuses[number] | null;
};

function parseCheckout(value: unknown, hold: Hold, opening: boolean): Checkout | null {
  const response = object(value, opening ? ['checkout', 'confirmation_url'] : ['checkout']);
  if (response.checkout === null) return null;
  const view = object(response.checkout, ['id', 'obligation_id', 'hold_id', 'expires_at', 'status', 'reason', 'delivery']);
  if (!uuid(view.id) || !uuid(view.obligation_id) || view.hold_id !== hold.hold_id || !instant(view.expires_at) ||
      !checkoutStatuses.some(status => status === view.status) ||
      (view.reason !== null && !checkoutReasons.some(reason => reason === view.reason)) ||
      (view.delivery !== null && !deliveryStatuses.some(status => status === view.delivery))) return invalid();
  return view as Checkout;
}

export const clientPaymentsApi = {
  async activity(scope: SchedulingScope, hold: Hold, signal: AbortSignal) {
    const query = new URLSearchParams({...sessionReferences(scope), hold_id: hold.hold_id});
    return parsePaymentActivity(await schedulingRequest(`${sessionPath(scope)}/payment-activity?${query}`, signal));
  },
  async command(scope: SchedulingScope, hold: Hold, command: PaymentCommand, key: string, csrf: string, signal: AbortSignal) {
    const {kind, ...body} = command;
    const result = object(await schedulingRequest(`${sessionPath(scope)}/${paymentCommands[kind]}`, signal, {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf, 'Idempotency-Key': key},
      body: JSON.stringify({...sessionReferences(scope), hold_id: hold.hold_id, ...body}),
    }, paymentCommandConflicts), ['id']);
    if (!uuid(result.id) || typeof result.id !== 'string') return invalid();
    return {id: result.id};
  },
  async reconciliationReviews(scope: BusinessScope, cursor: string | null, signal: AbortSignal) {
    const {workspace, business} = scope;
    const query = cursor === null ? '' : `?cursor=${encodeURIComponent(cursor)}`;
    const result = await schedulingRequest(`${businessPath(workspace, business)}/payment-reconciliation-reviews${query}`, signal);
    return parseReconciliationReviews(result, scope, cursor);
  },
  async checkout(scope: SchedulingScope, hold: Hold, signal: AbortSignal) {
    const query = new URLSearchParams({...sessionReferences(scope), hold_id: hold.hold_id});
    return parseCheckout(await schedulingRequest(`${sessionPath(scope)}/payment-checkout?${query}`, signal), hold, false);
  },
  async replaceCheckout(
    scope: SchedulingScope, hold: Hold, attemptId: string, key: string, csrf: string, signal: AbortSignal,
  ) {
    const response = await schedulingRequest(`${sessionPath(scope)}/payment-checkout`, signal, {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf, 'Idempotency-Key': key},
      body: JSON.stringify({...sessionReferences(scope), hold_id: hold.hold_id, replace_attempt_id: attemptId}),
    }, ['STALE_STATE', 'FISCAL_REQUISITE_REQUIRED', 'FISCAL_PROFILE_ERROR']);
    return parseCheckout(response, hold, true);
  },
  async read(scope: SchedulingScope, hold: Hold, signal: AbortSignal) {
    const query = new URLSearchParams({...sessionReferences(scope), hold_id: hold.hold_id});
    return parseHoldPayment(await schedulingRequest(`${sessionPath(scope)}/payment-obligation?${query}`, signal), hold);
  },
  async open(scope: SchedulingScope, hold: Hold, key: string, csrf: string, signal: AbortSignal) {
    const result = await schedulingRequest(`${sessionPath(scope)}/payment-obligation`, signal, {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf, 'Idempotency-Key': key},
      body: JSON.stringify({...sessionReferences(scope), hold_id: hold.hold_id}),
    }, ['STALE_STATE', 'NEEDS_CLARIFICATION']);
    return parseHoldPayment(result, hold);
  },
};
