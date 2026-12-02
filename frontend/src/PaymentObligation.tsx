import {useEffect, useRef, useState} from 'react';
import {clientPaymentsApi, paymentAmountText as money} from './client-payments-api';
import type {Checkout, HoldPayment, PaymentReview} from './client-payments-api';
import {FiscalReceiptPanel} from './FiscalReceiptPanel';
import type {FiscalHoldView} from './fiscal-receipts-api';
import {IntakeError} from './intake-api';
import {ManualPayment} from './ManualPayment';
import type {Booking, SchedulingScope} from './scheduling-api';
import {deadlineText} from './scheduling-api';

type Props = {
  scope: SchedulingScope;
  booking: {hold_id: string; allocation_id: string; outcome?: Booking['outcome']; expires_at?: string};
  expired: () => void;
  csrf: string;
  focusReceipt?: string;
  fiscalChanged?: () => void;
  focusSummary?: boolean;
  focusRefund?: string;
  paymentChanged?: () => void;
};
type State = HoldPayment | {error: string; retry?: boolean};

function checkoutMessage(attempt: Checkout) {
  if (attempt.delivery === 'SENT') return 'Ссылка на предоплату отправлена клиенту.';
  if (attempt.delivery === 'UNKNOWN') return 'Доставка ссылки не подтверждена.';
  switch (attempt.reason) {
    case 'CARD_MINIMUM': return 'Для оплаты банковской картой нужна сумма от 1 ₽.';
    case 'STORE_UNAVAILABLE': return 'Тестовый магазин недоступен.';
    case 'HOLD_INACTIVE': return 'Удержание больше не действует. Ссылка не отправлена.';
    case 'CONTEXT_CHANGED': return 'Диалог изменился. Ссылка не отправлена.';
    case 'CHANNEL_RIGHTS_UNAVAILABLE': return 'У канала нет права отправить ссылку.';
    case 'FISCAL_REQUISITE_REQUIRED': return 'Для оплаты через магазин не хватает реквизитов чека.';
    case 'FISCAL_PROFILE_ERROR': return 'Тестовый профиль чека требует проверки.';
    case 'IDEMPOTENCE_EXPIRED':
    case 'PROVIDER_UNKNOWN': return 'Результат создания оплаты не подтверждён.';
  }
  if (attempt.status === 'CANCELED') return 'ЮKassa отменила оплату.';
  if (attempt.status === 'NO_LINK') return 'Платёж у ЮKassa без доступной ссылки.';
  if (attempt.delivery === 'FAILED') return 'Ссылка на предоплату не отправлена.';
  return 'Готовим ссылку на предоплату.';
}

const reviewText: Record<Exclude<PaymentReview, 'OVERPAYMENT'>, string> = {
  GET_UNAVAILABLE: 'Магазин недоступен для сверки.',
  ID_MISMATCH: 'Магазин вернул другой идентификатор платежа.',
  MERCHANT_MISMATCH: 'Платёж относится к другому магазину.',
  MODE_MISMATCH: 'Режим платежа не совпадает с тестовым магазином.',
  CURRENCY_MISMATCH: 'Валюта платежа отличается от согласованной.',
  AMOUNT_MISMATCH: 'Сумма платежа отличается от согласованной.',
  UNBOUND_PAYMENT: 'Связь платежа с заказом требует сверки.',
  BINDING_CONFLICT: 'Магазин вернул противоречивую связь с попыткой оплаты.',
  UNCONFIRMED_PAYMENT: 'Магазин ещё не подтвердил завершение оплаты.',
  UNKNOWN_PAYMENT: 'Магазин ещё не подтвердил результат создания оплаты.',
  PAYMENT_UNVERIFIED: 'Исходная оплата по возврату требует сверки.',
  REFUND_MISMATCH: 'Возврат требует сверки с исходной оплатой.',
  INVALID_OBJECT: 'Данные оплаты в магазине требуют сверки.',
  TOTAL_OUT_OF_RANGE: 'Итоговая сумма требует сверки.',
};

export function PaymentObligation({
  scope: {workspace, business, conversation, client, request, quote, order, session},
  booking, expired, csrf, focusReceipt, fiscalChanged, focusSummary, focusRefund, paymentChanged,
}: Props) {
  const {hold_id, allocation_id, outcome} = booking;
  const expiresAt = 'expires_at' in booking ? booking.expires_at : null;
  const [state, setState] = useState<State | null>(null);
  const [retry, setRetry] = useState(0);
  const [summaryRevision, setSummaryRevision] = useState(0);
  const [fiscal, setFiscal] = useState<FiscalHoldView | null>(null);
  const key = useRef<string>(null);
  const [attempt, setAttempt] = useState<Checkout | null>(null);
  const [checkoutError, setCheckoutError] = useState('');
  const [replacing, setReplacing] = useState(false);
  const replaceKey = useRef<{attempt: string; key: string} | null>(null);
  const checkoutScope = useRef<AbortController | null>(null);
  const onExpired = useRef(expired);
  onExpired.current = expired;

  useEffect(() => {
    const controller = new AbortController();
    const {signal} = controller;
    const scope = {workspace, business, conversation, client, request, quote, order, session};
    const hold = {hold_id, allocation_id};
    async function load() {
      try {
        let view = await clientPaymentsApi.read(scope, hold, signal);
        if (signal.aborted) return;
        if (outcome === 'HELD' && view.hold_status === 'HELD' && view.requires_prepayment && view.obligation === null) {
          key.current ??= crypto.randomUUID();
          view = await clientPaymentsApi.open(scope, hold, key.current, csrf, signal);
        }
        if (!signal.aborted) setState(view);
      } catch (cause) {
        if (signal.aborted) return;
        const status = cause instanceof IntakeError ? cause.status : null;
        const code = cause instanceof IntakeError ? cause.code : null;
        if (status === 401) onExpired.current();
        if (code === 'NEEDS_CLARIFICATION') {
          setState({error: 'Согласуйте с клиентом точную сумму предоплаты.'});
        } else if (code === 'STALE_STATE') {
          setState({error: 'Удержание больше не действует.'});
        } else if (status === 403 || status === 404) {
          setState({error: 'Удержание недоступно.'});
        } else {
          setState({error: 'Не удалось прочитать предоплату.', retry: status !== 401});
        }
      }
    }
    void load();
    return () => controller.abort();
  }, [workspace, business, conversation, client, request, quote, order, session, hold_id, allocation_id, outcome, csrf, retry, summaryRevision]);

  useEffect(() => {
    const controller = new AbortController();
    checkoutScope.current = controller;
    const {signal} = controller;
    const scope = {workspace, business, conversation, client, request, quote, order, session};
    let timer: number | undefined;
    async function read() {
      try {
        const view = await clientPaymentsApi.checkout(scope, {hold_id, allocation_id}, signal);
        if (signal.aborted) return;
        setAttempt(view);
        if (view?.delivery === 'PENDING' || view?.delivery === 'DISPATCHING') {
          timer = window.setTimeout(() => void read(), 1500);
        }
      } catch (cause) {
        if (!signal.aborted && cause instanceof IntakeError && cause.status === 401) onExpired.current();
      }
    }
    setAttempt(null);
    setCheckoutError('');
    setReplacing(false);
    if (expiresAt) void read();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [workspace, business, conversation, client, request, quote, order, session, hold_id, allocation_id, expiresAt, retry]);

  async function replace(attempt: Checkout) {
    const signal = checkoutScope.current?.signal;
    if (!signal || signal.aborted || replacing) return;
    setReplacing(true);
    setCheckoutError('');
    if (replaceKey.current?.attempt !== attempt.id) {
      replaceKey.current = {attempt: attempt.id, key: crypto.randomUUID()};
    }
    try {
      const scope = {workspace, business, conversation, client, request, quote, order, session};
      await clientPaymentsApi.replaceCheckout(scope, {hold_id, allocation_id}, attempt.id, replaceKey.current.key, csrf, signal);
      if (!signal.aborted) setRetry(value => value + 1);
    } catch (cause) {
      if (signal.aborted) return;
      if (cause instanceof IntakeError && cause.status === 401) onExpired.current();
      setCheckoutError('Не удалось создать новую ссылку.');
    } finally {
      if (!signal.aborted) setReplacing(false);
    }
  }

  if (state === null) return outcome === 'HELD' ? <p role="status">Проверяем предоплату…</p> : null;
  if ('error' in state) return <div>
    <p role="alert">{state.error}</p>
    {state.retry && <button type="button" className="secondary" onClick={() => setRetry(value => value + 1)}>Повторить</button>}
  </div>;
  const payment = state.obligation;
  const active = outcome === 'HELD' && state.hold_status === 'HELD';
  const paymentDeadline = state.expires_at;
  const deadline = expiresAt && Date.parse(expiresAt) === Date.parse(paymentDeadline) ? expiresAt : paymentDeadline;
  const scope = {workspace, business, conversation, client, request, quote, order, session};
  const due = payment && payment.amount_minor - payment.credited_minor;

  function summary(payment: NonNullable<HoldPayment['obligation']>) {
    const price = payment.price_range === null
      ? `Цена ${money(payment.price_minor)} ₽`
      : `Предварительная цена ${money(payment.price_range.lower_minor)}–${money(payment.price_range.upper_minor)} ₽`;
    const deposit = {
      FIXED_DEPOSIT: 'фиксированная предоплата',
      FULL_PREPAYMENT: 'полная предоплата',
      PERCENT_DEPOSIT: `предоплата ${payment.percent}%`,
    }[payment.mode];
    const checkout = attempt?.obligation_id === payment.id && attempt.hold_id === hold_id ? attempt : null;
    const result = payment.received_minor > 0 ? `Получено ${money(payment.received_minor)} ₽`
      : payment.status === 'CHECKING' ? 'Проверяем предоплату'
      : payment.status === 'REVIEW' ? 'Нужна сверка предоплаты'
      : 'оплата ещё не получена';
    const underpaid = payment.payment_review === 'AMOUNT_MISMATCH' &&
      payment.received_minor > 0 && payment.received_minor < payment.amount_minor;
    return <>
      <p data-testid="payment-obligation" data-obligation-id={payment.id} data-payment-status={payment.status}
        tabIndex={focusSummary ? -1 : undefined} ref={focusSummary ? focusPaymentSummary : undefined}>
        {price} · {deposit} {money(payment.amount_minor)} ₽ · {active && <>
          удержано до <time dateTime={paymentDeadline}>{deadlineText(deadline)}</time> · </>
        }{result}
        {payment.overpaid_minor > 0 && ` · Переплата ${money(payment.overpaid_minor)} ₽`}
        {underpaid && ` · Недоплата ${money(payment.amount_minor - payment.received_minor)} ₽`}
        {payment.refunded_minor > 0 && ` · Возвращено ${money(payment.refunded_minor)} ₽`}
      </p>
      {!active && <p>Срок исходного удержания <time dateTime={paymentDeadline}>{deadlineText(deadline)}</time></p>}
      {payment.payment_review && payment.payment_review !== 'OVERPAYMENT' &&
        <p data-testid="payment-review">{reviewText[payment.payment_review]}</p>}
      {checkout && <div data-testid="payment-checkout" data-attempt-id={checkout.id}>
        <p role="status">{checkoutMessage(checkout)}</p>
        {active && payment.received_minor === 0 && payment.status === 'UNPAID' && checkout.status === 'CANCELED' &&
          <button type="button" className="secondary" disabled={replacing || Boolean(fiscal?.checkout_block_reason)} onClick={() => void replace(checkout)}>
            Создать новую ссылку
          </button>}
        {checkoutError && <p role="alert">{checkoutError}</p>}
      </div>}
    </>;
  }

  function refresh() {
    setSummaryRevision(value => value + 1);
    paymentChanged?.();
  }
  const reason = (block: NonNullable<FiscalHoldView['checkout_block_reason']>) => block === 'FISCAL_REQUISITE_REQUIRED'
    ? 'в тестовом профиле отсутствуют реквизиты чека.' : 'тестовый профиль чека требует проверки.';

  return <>{payment && summary(payment)}
    {state.requires_prepayment && <>
      {fiscal?.checkout_block_reason && <p role="status">Оплата через магазин недоступна — {reason(fiscal.checkout_block_reason)}</p>}
      {fiscal?.refund_block_reason && <p role="status">Возврат через магазин недоступен — {reason(fiscal.refund_block_reason)}</p>}
      <ManualPayment key={[...Object.values(scope), hold_id, allocation_id].join('/')}
        scope={scope} holdId={hold_id} allocationId={allocation_id} csrf={csrf} expired={expired}
        suggestedMinor={due !== null && due > 0 ? due : null} onlineRefundBlocked={Boolean(fiscal?.refund_block_reason)}
        changed={refresh} focusRefund={focusRefund}/>
      <FiscalReceiptPanel scope={scope} holdId={hold_id} csrf={csrf} expired={expired}
        refresh={summaryRevision} focusReceipt={focusReceipt} onView={setFiscal} changed={fiscalChanged}/>
    </>}
  </>;
}

function focusPaymentSummary(node: HTMLParagraphElement | null) {
  node?.focus({preventScroll: true});
  node?.scrollIntoView({block: 'start'});
}
