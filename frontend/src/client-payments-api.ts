import {businessPath, instant, integer, invalid, object, schedulingRequest, sessionPath, sessionReferences, uuid} from './scheduling-api';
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
const validMoney = (value: unknown) => integer(value, 1, 100000000000);

const bookingIssues = ['HOLD_EXPIRED', 'HOLD_RELEASED', 'AGREEMENT_CHANGED', 'CALENDAR_CONFLICT'] as const;
type ReviewAmount = {id: string; amount_minor: number; currency: string};
type ReconciliationReview = ReviewAmount & (
  {reason: 'UNBOUND_PAYMENT'} |
  {reason: 'PAID_HOLD_NOT_CONFIRMED'; booking_issue: typeof bookingIssues[number];
    hold_id: string; visit_start: string; timezone: string; overpaid_minor: number}
);
export type PaymentReconciliationPage = {
  items: ReconciliationReview[];
  next_cursor: string | null;
};

function parseReconciliationReviews(value: unknown, cursor: string | null): PaymentReconciliationPage {
  const page = object(value, ['items', 'next_cursor']);
  if (!Array.isArray(page.items) || page.items.length > 50) return invalid();
  const items = page.items.map(raw => {
    if (typeof raw === 'object' && raw !== null && 'reason' in raw && raw.reason === 'PAID_HOLD_NOT_CONFIRMED') {
      const paid = object(raw, ['id', 'amount_minor', 'overpaid_minor', 'currency', 'reason', 'booking_issue',
        'hold_id', 'visit_start', 'timezone']);
      if (!uuid(paid.id) || !integer(paid.amount_minor, 1, Number.MAX_SAFE_INTEGER) || paid.currency !== 'RUB' ||
          !integer(paid.overpaid_minor, 0, paid.amount_minor) ||
          !uuid(paid.hold_id) || !instant(paid.visit_start) || typeof paid.timezone !== 'string' || !paid.timezone ||
          !bookingIssues.some(issue => issue === paid.booking_issue)) return invalid();
      return paid as ReconciliationReview;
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
  'CHANNEL_RIGHTS_UNAVAILABLE', 'PROVIDER_UNKNOWN', 'IDEMPOTENCE_EXPIRED'] as const;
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
  async reconciliationReviews({workspace, business}: BusinessScope, cursor: string | null, signal: AbortSignal) {
    const query = cursor === null ? '' : `?cursor=${encodeURIComponent(cursor)}`;
    const result = await schedulingRequest(`${businessPath(workspace, business)}/payment-reconciliation-reviews${query}`, signal);
    return parseReconciliationReviews(result, cursor);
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
    }, ['STALE_STATE']);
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
