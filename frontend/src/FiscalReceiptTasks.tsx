import {useEffect, useRef, useState} from 'react';
import {FiscalReceiptFacts, fiscalReceiptStatus, fiscalReceiptTitle} from './FiscalReceiptPanel';
import {fiscalReceiptsApi} from './fiscal-receipts-api';
import type {FiscalTask, FiscalTaskPage} from './fiscal-receipts-api';
import {IntakeError} from './intake-api';
import type {BusinessScope} from './owner-calendar-api';
import {SessionBooking} from './SessionBooking';

type Reading = FiscalTaskPage | {error: string};

export function FiscalReceiptTasks({scope: {workspace, business}, expired, accessDenied, csrf}: {
  scope: BusinessScope; expired: () => void; accessDenied?: () => void; csrf: string;
}) {
  const [reading, setReading] = useState<Reading | null>(null);
  const [opened, setOpened] = useState<FiscalTask | null>(null);
  const [cursors, setCursors] = useState<string[]>([]);
  const [revision, setRevision] = useState(0);
  const onExpired = useRef(expired);
  onExpired.current = expired;
  const onAccessDenied = useRef(accessDenied);
  onAccessDenied.current = accessDenied;
  const opener = useRef<HTMLButtonElement|null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const {signal} = controller;
    void fiscalReceiptsApi.tasks({workspace, business}, cursors.at(-1) ?? null, signal).then(result => {
      if (!signal.aborted) setReading(result);
    }).catch(cause => {
      if (signal.aborted) return;
      const status = cause instanceof IntakeError ? cause.status : null;
      if (status === 401) onExpired.current();
      if (status === 403) onAccessDenied.current?.();
      if (status === 401 || status === 403 || status === 404) setOpened(null);
      setReading({error: status === 403 || status === 404 ? 'Задачи этого бизнеса недоступны.' : 'Не удалось прочитать задачи по чекам.'});
    });
    return () => controller.abort();
  }, [workspace, business, cursors, revision]);

  function readPage(next: string[]) {
    setReading(null);
    setCursors(next);
  }

  const page = reading && 'items' in reading ? reading : null;
  const selected = opened?.scope.workspace === workspace && opened.scope.business === business ? opened : null;
  return <section className="owner-decision-tasks" aria-label="Чеки в Action Center" aria-busy={reading === null}>
    <div className="billing-heading"><h3>Чеки в Action Center</h3>
      <button type="button" className="secondary" disabled={reading === null} onClick={() => readPage([])}>Обновить задачи по чекам</button>
    </div>
    {reading === null && <p role="status">Проверяем задачи по чекам…</p>}
    {reading && 'error' in reading && <p className="error" role="alert">{reading.error}</p>}
    {page && <>
      {page.items.length === 0 ? <p className="muted">Задач по чекам нет.</p> : <ul className="calendar-entries" aria-label="Задачи по чекам">
        {page.items.map(task => <li className="calendar-row" key={task.id} data-testid={`fiscal-task-${task.id}`}>
          <div>
            <p><strong>{fiscalReceiptTitle(task)} — {fiscalReceiptStatus(task)}</strong></p>
            <FiscalReceiptFacts receipt={task}/>
          </div>
          <button type="button" className="secondary" onClick={event => {opener.current=event.currentTarget;setOpened(task);}}>Открыть карточку чека</button>
        </li>)}
      </ul>}
      {(cursors.length > 0 || page.next_cursor) && <div className="actions">
        {cursors.length > 0 && <button type="button" onClick={() => readPage(cursors.slice(0, -1))}>Предыдущая страница</button>}
        {page.next_cursor && <button type="button" onClick={() => readPage([...cursors, page.next_cursor!])}>Следующая страница</button>}
      </div>}
    </>}
    {selected && <section className="calendar-work" aria-label="Карточка чека из Action Center">
      <button type="button" className="secondary" onClick={() => {setOpened(null);opener.current?.focus();}}>Закрыть карточку чека</button>
      <SessionBooking key={selected.id} scope={selected.scope} expired={expired} accessDenied={accessDenied} csrf={csrf}
        fiscalTask={{receiptId: selected.id, holdId: selected.hold_id, allocationId: selected.allocation_id}}
        fiscalChanged={() => setRevision(value => value + 1)}/>
    </section>}
  </section>;
}
