import { useEffect, useState, type ReactNode } from 'react';
import { ApiError } from './api';
import { OpsReason, OpsRecovery, OpsTime, type RecoveryAttempts } from './OpsRecovery';
import { opsApi, type IncidentSelection, type OpsDiagnosticSnapshot, type OpsIncident, type RecoveryAction } from './ops-api';

const kindLabel: Record<OpsIncident['kind'], string> = {
  job: 'Задание', event: 'Входящее событие', payment: 'Платёж',
};

function selectedItem(item: OpsIncident, selected: IncidentSelection | null) {
  return selected?.id === item.id && selected.kind === item.kind;
}

type Props = {
  workspace: string;
  csrf: string;
  enabled: boolean;
  selected: IncidentSelection | null;
  attempts: RecoveryAttempts;
  onSelect: (item: IncidentSelection | null) => void;
  onSessionFailure: (failure: unknown) => void;
  onSessionChange: (csrf: string) => void;
};

export function OpsDiagnostics({workspace, csrf, enabled, selected, attempts, onSelect, onSessionFailure, onSessionChange}: Props) {
  const [snapshot, setSnapshot] = useState<OpsDiagnosticSnapshot | null>(null);
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    setSnapshot(null);
    setError('');
    if (!enabled) return;
    const controller = new AbortController();
    void opsApi.diagnostics(workspace, controller.signal).then(value => {
      if (!controller.signal.aborted) setSnapshot(value);
    }).catch(failure => {
      if (controller.signal.aborted) return;
      if (failure instanceof ApiError && [401, 403].includes(failure.status)) onSessionFailure(failure);
      else setError(failure instanceof ApiError && failure.status === 404
        ? 'Рабочее пространство недоступно.' : 'Не удалось загрузить инциденты.');
    });
    return () => controller.abort();
  }, [workspace, enabled, revision, onSessionFailure]);

  function reload() {
    setSnapshot(null);
    setError('');
    setRevision(value => value + 1);
  }

  function renderCard(item: OpsIncident, permissions: RecoveryAction[]) {
    return <section className="ops-incident-card" aria-label="Карточка инцидента">
      <IncidentFacts item={item} />
      <OpsRecovery workspace={workspace} csrf={csrf} item={item} permissions={permissions}
        attempts={attempts} onSessionFailure={onSessionFailure} onSessionChange={onSessionChange}
        onScopeChange={reload} />
    </section>;
  }

  if (!enabled) return null;
  const outsideSnapshot = selected && snapshot && !snapshot.items.some(item => selectedItem(item, selected))
    ? selected : null;
  return <section className="panel ops-incidents" aria-labelledby="ops-incidents-heading">
    <h2 id="ops-incidents-heading">Инциденты и восстановление</h2>
    <button type="button" className="secondary" onClick={reload}>Обновить инциденты</button>
    {error && <p role="alert" className="error">{error}</p>}
    {!snapshot && !error && <p role="status">Загружаем инциденты…</p>}
    {snapshot && <>
      <p className="muted">Снимок на <OpsTime value={snapshot.as_of} /></p>
      {snapshot.items.length === 0 && <p>Записей для диагностики и восстановления нет.</p>}
      {outsideSnapshot?.kind === 'job' && <SelectedJob key={`${workspace}/${outsideSnapshot.id}`}
        workspace={workspace} jobId={outsideSnapshot.id} onSessionFailure={onSessionFailure} renderCard={renderCard} />}
      {outsideSnapshot && outsideSnapshot.kind !== 'job' && <p role="status">Исходная запись отсутствует в снимке инцидентов.</p>}
      {snapshot.items.length > 0 && <ul className="ops-incident-list">
        {snapshot.items.map(item => {
          const open = selectedItem(item, selected);
          return <li key={`${item.kind}/${item.id}`}>
            <div className="ops-incident-row">
              <button type="button" className="secondary" aria-expanded={open}
                onClick={() => onSelect(open ? null : {kind: item.kind, id: item.id})}>
                {kindLabel[item.kind]} #{item.id.slice(-12)}
              </button>
              <span><OpsReason code={item.reason_code} /></span>
            </div>
            {open && renderCard(item, snapshot.permissions)}
          </li>;
        })}
      </ul>}
    </>}
  </section>;
}

function SelectedJob({workspace, jobId, onSessionFailure, renderCard}: {
  workspace: string; jobId: string;
  onSessionFailure: Props['onSessionFailure'];
  renderCard: (item: OpsIncident, permissions: RecoveryAction[]) => ReactNode;
}) {
  const [result, setResult] = useState<OpsDiagnosticSnapshot | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    void opsApi.diagnostics(workspace, controller.signal, jobId).then(value => {
      if (!controller.signal.aborted) setResult(value);
    }).catch(failure => {
      if (controller.signal.aborted) return;
      if (failure instanceof ApiError && [401, 403].includes(failure.status)) onSessionFailure(failure);
      else setError(failure instanceof ApiError && failure.status === 404
        ? 'Исходное задание недоступно.' : 'Не удалось загрузить исходное задание.');
    });
    return () => controller.abort();
  }, [workspace, jobId, onSessionFailure]);
  if (error) return <p role="alert" className="error">{error}</p>;
  if (!result) return <p role="status">Загружаем исходное задание…</p>;
  return renderCard(result.items[0], result.permissions);
}

function IncidentFacts({item}: {item: OpsIncident}) {
  const { ai, payment } = item;
  return <>
    <dl className="summary">
      <div><dt>{kindLabel[item.kind]}</dt><dd className="mono">{item.id}</dd></div>
      {item.subject_id && <div><dt>Связанная запись</dt><dd className="mono">{item.subject_id}</dd></div>}
      {item.job_kind && <div><dt>Вид задания</dt><dd><code>{item.job_kind}</code></dd></div>}
      <div><dt>Состояние</dt><dd><code>{item.state}</code></dd></div>
      {item.delivery_status && <div><dt>Состояние отправки</dt><dd><code>{item.delivery_status}</code></dd></div>}
      <div><dt>Причина</dt><dd><OpsReason code={item.reason_code} /></dd></div>
      <div><dt>Время записи</dt><dd><OpsTime value={item.occurred_at} /></dd></div>
      {item.external_started_at && <div><dt>Начало внешней отправки</dt><dd><OpsTime value={item.external_started_at} /></dd></div>}
      {item.correlation_id && <div><dt>Корреляция</dt><dd className="mono">{item.correlation_id}</dd></div>}
    </dl>
    {ai && <section aria-label="Метаданные ИИ и инструментов">
      <h3>Метаданные ИИ и инструментов</h3>
      <dl className="summary">
        <div><dt>Запуск ИИ</dt><dd className="mono">{ai.run_id}</dd></div>
        <div><dt>Состояние запуска</dt><dd><code>{ai.status}</code></dd></div>
        <div><dt>Чтения инструментов</dt><dd>{ai.tool_reads}</dd></div>
        {ai.selected_at && <div><dt>Выбран</dt><dd><OpsTime value={ai.selected_at} /></dd></div>}
        {ai.provider_outcome && <div><dt>Результат провайдера</dt><dd><code>{ai.provider_outcome}</code></dd></div>}
        {ai.provider_observed_at && <div><dt>Наблюдение провайдера</dt><dd><OpsTime value={ai.provider_observed_at} /></dd></div>}
      </dl>
    </section>}
    {payment && <section aria-label="Метаданные платёжной сверки">
      <h3>Метаданные платёжной сверки</h3>
      <dl className="summary">
        <div><dt>Бизнес</dt><dd className="mono">{payment.business_id}</dd></div>
        {payment.attempt_id && <div><dt>Платёжная попытка</dt><dd className="mono">{payment.attempt_id}</dd></div>}
        {payment.attempt_status && <div><dt>Состояние попытки</dt><dd><code>{payment.attempt_status}</code></dd></div>}
        {payment.checkout_provider_status && <div><dt>Статус checkout</dt><dd><code>{payment.checkout_provider_status}</code></dd></div>}
        {payment.reconciliation_provider_status && <div><dt>Результат сверки</dt><dd><code>{payment.reconciliation_provider_status}</code></dd></div>}
        {payment.reconciliation_observed_at && <div><dt>Время подтверждения сверки</dt><dd><OpsTime value={payment.reconciliation_observed_at} /></dd></div>}
      </dl>
    </section>}
  </>;
}
