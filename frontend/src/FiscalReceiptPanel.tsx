import {useEffect, useRef, useState} from 'react';
import type {FormEvent} from 'react';
import {paymentAmountText} from './client-payments-api';
import {fiscalEvidenceToken, fiscalReceiptsApi} from './fiscal-receipts-api';
import type {FiscalAction, FiscalHoldView, FiscalReceipt} from './fiscal-receipts-api';
import {IntakeError} from './intake-api';
import {deadlineText} from './scheduling-api';
import type {SchedulingScope} from './scheduling-api';

const operations = {
  PREPAYMENT: 'Тестовый чек на предоплату', REFUND: 'Тестовый чек на возврат',
  OFFSET: 'Тестовый чек на зачёт предоплаты', CORRECTION: 'Тестовый чек на коррекцию',
};
const statuses = {
  REQUIRED: 'требуется', WAITING: 'в ожидании', FAILED: 'ошибка', REGISTERED: 'зарегистрирован',
  DELIVERED: 'передан клиенту', REVIEW: 'нужна проверка профиля',
};
const captions = {
  WAIT: 'Начать оформление', REGISTER: 'Подтвердить регистрацию', DELIVER: 'Подтвердить передачу',
  FAIL: 'Отметить ошибку', SERVICE_PERFORMED: 'Подтвердить оказание услуги',
};

const errorText: Record<string, string> = {
  TEST_PROCEDURE_FAILED: 'Тестовая процедура завершилась ошибкой.',
  FISCAL_REQUISITE_REQUIRED: 'В тестовом профиле отсутствуют реквизиты для чека.',
  FISCAL_PROFILE_ERROR: 'Тестовый профиль чека требует проверки.',
  HISTORICAL_PROFILE_UNKNOWN: 'Не удалось определить профиль чека на дату операции.',
  EVIDENCE_MISMATCH: 'Доказательство не подходит для выбранного действия с этим чеком.',
  IDEMPOTENCY_KEY_CONFLICT: 'Команда с этим ключом уже сохранена с другими данными. Обновите чеки.',
  STALE_STATE: 'Состояние чека изменилось. Обновите чеки и проверьте действие.',
};

export function fiscalReceiptTitle(receipt: FiscalReceipt) {
  return `${operations[receipt.kind]} ${paymentAmountText(receipt.amount_minor)} ₽`;
}

function operationTime(receipt: FiscalReceipt) {
  return receipt.kind === 'REFUND' ? 'время возврата' : 'время оплаты';
}

export function fiscalReceiptStatus(receipt: FiscalReceipt) {
  if (receipt.status === 'REVIEW' && receipt.error_code === 'HISTORICAL_OPERATION_TIME_UNKNOWN') {
    return `нужно проверить ${operationTime(receipt)}`;
  }
  const status = receipt.status === 'REGISTERED' && receipt.requires_delivery && !receipt.delivered_at
    ? 'зарегистрирован, ждём передачи' : statuses[receipt.status];
  return receipt.overdue ? `${status} · срок истёк` : status;
}

function fiscalActions(receipt: FiscalReceipt): FiscalAction['action'][] {
  const actions: FiscalAction['action'][] = [];
  if (receipt.status === 'REQUIRED') actions.push('WAIT');
  if (receipt.status === 'REQUIRED' || receipt.status === 'WAITING' || receipt.status === 'FAILED') {
    actions.push(receipt.registered_at && receipt.requires_delivery ? 'DELIVER' : 'REGISTER');
    if (receipt.status !== 'FAILED') actions.push('FAIL');
  } else if (receipt.status === 'REGISTERED' && receipt.requires_delivery && !receipt.delivered_at) {
    actions.push('DELIVER', 'FAIL');
  }
  if (receipt.can_record_service) actions.push('SERVICE_PERFORMED');
  return actions;
}

function ReceiptDate({value}: {value: string | null}) {
  return value ? <time dateTime={value}>{deadlineText(value)}</time> : <>Не задан</>;
}

function ReceiptActor({value}: {value: string | null}) {
  return value ? <span className="mono">{value}</span> : <>Не назначен</>;
}

export function FiscalReceiptFacts({receipt}: {receipt: FiscalReceipt}) {
  return <dl className="billing-facts">
    <dt>Ответственный</dt><dd><ReceiptActor value={receipt.responsible_id}/></dd>
    <dt>Срок</dt><dd><ReceiptDate value={receipt.due_at}/></dd>
    {receipt.requires_delivery && !receipt.registered_at && <>
      <dt>Передача клиенту</dt><dd>Требуется подтверждение</dd>
    </>}
  </dl>;
}

type Intent = {id: string; key: string; body: FiscalAction};
type Selection = {id: string; action: FiscalAction['action']};

export function FiscalReceiptPanel({scope, holdId, csrf, expired, changed, refresh = 0, focusReceipt,
  onView}: {
  scope: SchedulingScope;
  holdId: string;
  csrf: string;
  expired: () => void;
  changed?: () => void;
  refresh?: number;
  focusReceipt?: string;
  onView?: (view: FiscalHoldView) => void;
}) {
  const {workspace, business, conversation, client, request, quote, order, session} = scope;
  const [view, setView] = useState<FiscalHoldView | null>(null);
  const [readError, setReadError] = useState('');
  const [revision, setRevision] = useState(0);
  const [selected, setSelected] = useState<Selection | null>(null);
  const [proof, setProof] = useState('');
  const [performed, setPerformed] = useState(false);
  const [error, setError] = useState('');
  const [pending, setPending] = useState<Intent | null>(null);
  const [busy, setBusy] = useState(false);
  const command = useRef<AbortController | null>(null);
  const focus = useRef<HTMLParagraphElement>(null);
  const callbacks = useRef({expired, changed, onView});
  callbacks.current = {expired, changed, onView};

  useEffect(() => () => command.current?.abort(), []);
  useEffect(() => {
    const controller = new AbortController();
    const {signal} = controller;
    void fiscalReceiptsApi.read({workspace, business, conversation, client, request, quote, order, session}, holdId, signal)
      .then(result => {
        if (signal.aborted) return;
        setView(result);
        setReadError('');
        callbacks.current.onView?.(result);
      }).catch(cause => {
        if (signal.aborted) return;
        const status = cause instanceof IntakeError ? cause.status : null;
        if (status === 401) callbacks.current.expired();
        if (status === 401 || status === 403 || status === 404) {
          setView(null);
          setPending(null);
          setSelected(null);
          setProof('');
        }
        setReadError(status === 403 || status === 404 ? 'Чеки по этому удержанию недоступны.' : 'Не удалось прочитать чеки.');
      });
    return () => controller.abort();
  }, [workspace, business, conversation, client, request, quote, order, session, holdId, revision, refresh]);

  const hasFocus = !!focusReceipt && Boolean(view?.items.some(receipt => receipt.id === focusReceipt));
  useEffect(() => {
    if (hasFocus) focus.current?.focus();
  }, [focusReceipt, hasFocus]);

  const refreshView = () => setRevision(value => value + 1);

  async function send(intent: Intent) {
    if (command.current) return;
    const controller = new AbortController();
    const {signal} = controller;
    command.current = controller;
    setBusy(true);
    setError('');
    try {
      await fiscalReceiptsApi.command(scope, holdId, intent.id, intent.body, intent.key, csrf, signal);
      if (signal.aborted) return;
      setPending(null);
      setSelected(null);
      callbacks.current.changed?.();
      refreshView();
    } catch (cause) {
      if (signal.aborted) return;
      if (cause instanceof IntakeError && cause.status < 500) {
        setPending(null);
        if (cause.status === 401) callbacks.current.expired();
        setError(errorText[cause.code] ?? (cause.status === 400 || cause.status === 422
          ? 'Проверьте тестовое доказательство.' : 'Действие с чеком недоступно.'));
        refreshView();
      } else {
        setPending(intent);
        setError('Подтверждение команды не получено. Повторите исходную команду.');
      }
    } finally {
      if (command.current === controller) command.current = null;
      if (!signal.aborted) setBusy(false);
    }
  }

  function choose(id: string, action: FiscalAction['action']) {
    setSelected({id, action});
    setProof('');
    setPerformed(false);
    setError('');
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || pending || busy || readError) return;
    const {id, action} = selected;
    const receipt = view?.items.find(item => item.id === id);
    if (!receipt || !fiscalActions(receipt).includes(action)) return;
    let body: FiscalAction;
    if (action === 'REGISTER' || action === 'DELIVER') {
      if (!fiscalEvidenceToken.test(proof)) return;
      body = {action, evidence_token: proof};
    } else if (action === 'FAIL') {
      body = {action, error_code: 'TEST_PROCEDURE_FAILED'};
    } else {
      if (action === 'SERVICE_PERFORMED' && !performed) return;
      body = {action};
    }
    setProof('');
    void send({id, key: crypto.randomUUID(), body});
  }

  const locked = busy || pending !== null;
  return <section className="conversation-control" aria-label="Тестовые чеки" aria-busy={view === null && !readError}>
    <div className="billing-heading"><h6>Тестовые чеки</h6>
      <button type="button" className="secondary" disabled={busy} onClick={refreshView}>Обновить чеки</button>
    </div>
    {readError && <p className="error" role="alert">{readError}</p>}
    {view === null && !readError && <p role="status">Проверяем чеки…</p>}
    {view?.items.length === 0 && <p className="muted">Обязанностей по чекам пока нет.</p>}
    {view && <ul className="calendar-entries">
      {view.items.map(receipt => {
        const actions = fiscalActions(receipt);
        const action = selected?.id === receipt.id && actions.includes(selected.action) ? selected.action : null;
        const needsProof = action === 'REGISTER' || action === 'DELIVER';
        const related = view.items.find(item => item.id === receipt.related_receipt_id);
        return <li key={receipt.id} className="conversation-control" data-testid={`fiscal-receipt-${receipt.id}`}
          data-fiscal-kind={receipt.kind} data-fiscal-status={receipt.status} data-source-movement-id={receipt.source_movement_id}
          data-related-movement-id={receipt.related_movement_id ?? undefined}
          data-related-receipt-id={receipt.related_receipt_id ?? undefined}>
          <p ref={receipt.id === focusReceipt ? focus : undefined} tabIndex={receipt.id === focusReceipt ? -1 : undefined}>
            <strong>{fiscalReceiptTitle(receipt)} — {fiscalReceiptStatus(receipt)}</strong>
          </p>
          <FiscalReceiptFacts receipt={receipt}/>
          {related && <p className="muted">Исходный чек — {fiscalReceiptTitle(related).toLowerCase()}.</p>}
          {(receipt.registered_at || receipt.delivered_at) && <dl className="billing-facts">
            {receipt.registered_at && <>
              <dt>Зарегистрирован</dt><dd><ReceiptDate value={receipt.registered_at}/></dd>
              <dt>Автор регистрации</dt><dd><ReceiptActor value={receipt.registered_by}/></dd>
            </>}
            {receipt.delivered_at && <>
              <dt>Передан клиенту</dt><dd><ReceiptDate value={receipt.delivered_at}/></dd>
              <dt>Автор передачи</dt><dd><ReceiptActor value={receipt.delivered_by}/></dd>
            </>}
          </dl>}
          {receipt.error_code && <p className="error">{receipt.error_code === 'HISTORICAL_OPERATION_TIME_UNKNOWN'
            ? `Не удалось подтвердить ${operationTime(receipt)} для выбора профиля и срока чека.`
            : errorText[receipt.error_code] ?? 'Не удалось завершить тестовую процедуру.'}</p>}
          {actions.length > 0 && <div className="actions">
            {actions.map(next => <button key={next} type="button" className="secondary" disabled={locked || Boolean(readError)}
              onClick={() => choose(receipt.id, next)}>{next === 'REGISTER' ? 'Зарегистрировать чек' : next === 'DELIVER'
                ? 'Отметить передачу' : next === 'SERVICE_PERFORMED' ? 'Отметить оказание услуги' : captions[next]}</button>)}
          </div>}
          {action && <form className="form" aria-label={captions[action]} onSubmit={submit}>
            {needsProof && <label>Идентификатор тестового доказательства
              <input value={proof} type="password" autoComplete="off" maxLength={69} spellCheck={false} required
                disabled={locked} onChange={event => setProof(event.target.value)}/>
            </label>}
            {action === 'SERVICE_PERFORMED' && <label>
              <input type="checkbox" checked={performed} disabled={locked} style={{width: 'auto', marginInlineEnd: 8}}
                onChange={event => setPerformed(event.target.checked)} required/>Услуга оказана
            </label>}
            <div className="actions">
              <button type="submit" disabled={locked || Boolean(readError) || needsProof && !fiscalEvidenceToken.test(proof) ||
                action === 'SERVICE_PERFORMED' && !performed}>{action === 'WAIT' ? 'Подтвердить начало' : action === 'FAIL'
                  ? 'Сохранить ошибку' : captions[action]}</button>
              <button type="button" className="secondary" disabled={locked} onClick={() => {setSelected(null); setProof(''); setError('');}}>Закрыть форму</button>
            </div>
          </form>}
        </li>;
      })}
    </ul>}
    {error && <p className="error" role="alert">{error}</p>}
    {pending && <button type="button" className="secondary" disabled={busy || Boolean(readError)}
      onClick={() => void send(pending)}>Повторить исходную команду</button>}
  </section>;
}
