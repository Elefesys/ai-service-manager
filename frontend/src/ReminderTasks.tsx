import {useEffect, useState} from 'react';
import {MessagingError, messagingApi} from './messaging-api';
import type {ReminderTaskItem, ReminderTaskWithExpiry} from './messaging-api';
import {clientLabel} from './owner-calendar-api';
import type {BusinessScope} from './owner-calendar-api';

type Reading = {items: ReminderTaskWithExpiry[]} | {error: string} | null;
export type ReminderTarget = {conversation: string; client: string; reason: string};
const expiryFormat = new Intl.DateTimeFormat('ru-RU', {
  year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit',
  hourCycle: 'h23', timeZoneName: 'shortOffset',
});
const routeMessages: Record<ReminderTaskItem['route_detail'], string> = {
  REPLY_WINDOW_EXPIRED: 'Окно ответа в Telegram закрыто. Дождитесь нового сообщения клиента.',
  REPLY_RIGHTS_MISSING: 'У бизнес-подключения Telegram нет права ответа. Проверьте разрешение на ответы в настройках подключения.',
  SEND_REFUSED: 'Telegram отклонил отправку. Причина отказа неизвестна.',
  UNAVAILABLE: 'Отправка недоступна. Проверьте бизнес-подключение Telegram.',
  HUMAN_REVIEW: 'Диалог ведёт мастер. Проверьте предоплату и срок удержания в диалоге.',
  DELIVERY_UNKNOWN: 'Доставка предупреждения не подтверждена.',
};
const titles: Record<ReminderTaskItem['kind'], string> = {
  APPOINTMENT: 'Напоминание о визите',
  DATE_QUESTION: 'Уточнение даты',
  PAYMENT_HOLD_WARNING: 'Предупреждение о предоплате',
};

export function ReminderTasks({scope, actor, expired, accessDenied, open}: {
  scope: BusinessScope;
  actor: string;
  expired: () => void;
  accessDenied: () => void;
  open: (target: ReminderTarget) => void;
}) {
  const {workspace, business} = scope;
  const [reading, setReading] = useState<Reading>(null);
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    void messagingApi.reminderTasksWithExpiry(workspace, business, controller.signal).then(items => {
      if (!controller.signal.aborted) {
        const assigned = items.filter(task => task.assignee_user_account_id === actor);
        const unique = new Map(assigned.map(task => [`${task.kind}/${task.id}`, task]));
        setReading({items: [...unique.values()]});
      }
    }).catch(error => {
      if (controller.signal.aborted) return;
      if (error instanceof MessagingError && error.status === 401) expired();
      if (error instanceof MessagingError && error.status === 403) accessDenied();
      setReading({error: 'Не удалось прочитать задачи по напоминаниям.'});
    });
    return () => controller.abort();
  }, [workspace, business, actor, expired, accessDenied, revision]);

  return <section aria-label="Напоминания в Action Center" aria-busy={reading === null}>
    <div className="billing-heading">
      <h3>Напоминания</h3>
      <button type="button" className="secondary" disabled={reading === null}
        onClick={() => {setReading(null); setRevision(value => value + 1);}}>Обновить напоминания</button>
    </div>
    {reading === null && <p role="status">Загружаем напоминания…</p>}
    {reading && 'error' in reading && <p role="alert" className="error">{reading.error}</p>}
    {reading && 'items' in reading && (reading.items.length ? <div role="group" className="calendar-entries">
      {reading.items.map(task => {
        const reason = task.kind === 'APPOINTMENT' && task.route_detail === 'UNAVAILABLE'
            ? 'Для этого диалога нет доступного маршрута отправки в Telegram.'
            : routeMessages[task.route_detail];
        return <div role="listitem" className="calendar-row" key={`${task.kind}/${task.id}`}
          data-testid={`reminder-task-${task.id}`}>
          <div>
            <strong>{titles[task.kind]}</strong>
            <p className="muted">{clientLabel(task.client_id)}</p>
            <p>{reason}</p>
            <p>Актуально до <time dateTime={task.expires_at}>{expiryFormat.format(new Date(task.expires_at))}</time></p>
          </div>
          <a href={`#conversation-${task.conversation_id}`}
            onClick={event => {
              if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
              event.preventDefault();
              open({conversation: task.conversation_id, client: task.client_id, reason});
            }}>Открыть диалог</a>
        </div>;
      })}
    </div> : <p className="muted">Задач по напоминаниям нет.</p>)}
  </section>;
}
