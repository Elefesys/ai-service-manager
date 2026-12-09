import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError } from './api';
import { accessTime, opsSupportApi } from './support-access-api';
import type { OpsSupportGrant, SupportRevision } from './support-access-api';

export function SupportAccess({workspace, onSessionFailure}: {
  workspace: string;
  onSessionFailure: (failure: ApiError) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  return <section className="panel support-access" aria-label="Доступ поддержки">
    <button type="button" className="secondary" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
      Разрешённые заявки
    </button>
    {expanded && <SupportGrants workspace={workspace} onSessionFailure={onSessionFailure}/>}
  </section>;
}

function SupportGrants({workspace, onSessionFailure}: {
  workspace: string;
  onSessionFailure: (failure: ApiError) => void;
}) {
  const [items, setItems] = useState<OpsSupportGrant[]>([]);
  const [selected, setSelected] = useState<OpsSupportGrant | null>(null);
  const [revision, setRevision] = useState<SupportRevision | null>(null);
  const [loading, setLoading] = useState(true);
  const [listError, setListError] = useState('');
  const [readError, setReadError] = useState('');
  const listRequest = useRef<AbortController | null>(null);
  const cardRequest = useRef<AbortController | null>(null);

  const load = useCallback(async () => {
    listRequest.current?.abort();
    const controller = new AbortController();
    listRequest.current = controller;
    setLoading(true);
    setListError('');
    try {
      const result = await opsSupportApi.grants(workspace, controller.signal);
      if (!controller.signal.aborted) setItems(result);
    } catch (failure) {
      if (controller.signal.aborted) return;
      setItems([]);
      if (failure instanceof ApiError && [401, 403].includes(failure.status)) onSessionFailure(failure);
      else setListError('Не удалось прочитать разрешённые заявки.');
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, [workspace, onSessionFailure]);

  useEffect(() => {
    void load();
    return () => {
      listRequest.current?.abort();
      cardRequest.current?.abort();
    };
  }, [load]);

  async function open(grant: OpsSupportGrant) {
    cardRequest.current?.abort();
    const controller = new AbortController();
    cardRequest.current = controller;
    setSelected(grant);
    setRevision(null);
    setReadError('');
    try {
      const result = await opsSupportApi.revision(workspace, grant, controller.signal);
      if (!controller.signal.aborted) setRevision(result);
    } catch (failure) {
      if (controller.signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 401) {
        onSessionFailure(failure);
      } else if (failure instanceof ApiError && [403, 404].includes(failure.status)) {
        setSelected(null);
        setItems(previous => previous.filter(item => item.id !== grant.id));
        setReadError('Доступ к заявке закрыт.');
        void load();
      } else {
        setReadError('Не удалось проверить доступ к заявке.');
      }
    }
  }

  return <div className="support-controls">
    <button type="button" className="secondary" onClick={() => {void load(); if (selected) void open(selected);}}>
      Обновить разрешения
    </button>
    {loading && <p role="status">Загружаем разрешения…</p>}
    {listError && <p role="alert" className="error">{listError}</p>}
    {!loading && !listError && items.length === 0 && <p>Нет действующих разрешений.</p>}
    {items.length > 0 && <ul className="support-grants" aria-label="Заявки с разрешением">
      {items.map(grant => <li key={grant.id}>
        <button type="button" className="secondary" aria-pressed={selected?.id === grant.id} onClick={() => void open(grant)}>
          Заявка #{grant.request_id.slice(-12)}
        </button>
        <span>До <time dateTime={grant.expires_at}>{accessTime(grant.expires_at)}</time></span>
      </li>)}
    </ul>}
    {selected && <button type="button" className="secondary" onClick={() => void open(selected)}>Проверить доступ</button>}
    {readError && <p role="alert" className="error">{readError}</p>}
    {revision && <section aria-label="Сведения о заявке">
      <h3>Заявка #{revision.request_id.slice(-12)}</h3>
      <dl className="summary">
        <div><dt>Состояние</dt><dd>{revision.state}</dd></div>
        <div><dt>Редакция</dt><dd>{revision.revision}</dd></div>
      </dl>
    </section>}
  </div>;
}
