import {useEffect, useState} from 'react';
import {MessagingError, messagingApi} from './messaging-api';
import type {ReminderTaskItem} from './messaging-api';
import type {BusinessScope} from './owner-calendar-api';

type Reading = {items: ReminderTaskItem[]} | {error: string} | null;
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

export function ReminderTasks({scope, actor, expired, open}: {
  scope: BusinessScope;
  actor: string;
  expired: () => void;
  open: (conversation: string) => void;
}) {
  const {workspace, business} = scope;
  const [reading, setReading] = useState<Reading>(null);
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    void messagingApi.reminderTasks(workspace, business, controller.signal).then(items => {
      if (!controller.signal.aborted) {
        setReading({items: items.filter(task => task.assignee_user_account_id === actor)});
      }
    }).catch(error => {
      if (controller.signal.aborted) return;
      if (error instanceof MessagingError && error.status === 401) expired();
      setReading({error: 'Не удалось прочитать задачи по напоминаниям.'});
    });
    return () => controller.abort();
  }, [workspace, business, actor, expired, revision]);

  return <section className="panel owner-calendar" aria-label="Напоминания в Action Center" aria-busy={reading === null}>
    <div className="billing-heading">
      <h2>Напоминания в Action Center</h2>
      <button type="button" className="secondary" disabled={reading === null}
        onClick={() => {setReading(null); setRevision(value => value + 1);}}>Обновить напоминания</button>
    </div>
    {reading && 'error' in reading && <p className="error">{reading.error}</p>}
    {reading && 'items' in reading && (reading.items.length ? <ul className="calendar-entries">
      {reading.items.map(task => <li className="calendar-row" key={task.id} data-testid={`reminder-task-${task.id}`}>
        <div>
          <strong>{titles[task.kind]}</strong>
          <p>{task.kind === 'APPOINTMENT' && task.route_detail === 'UNAVAILABLE'
            ? 'Для этого диалога нет доступного маршрута отправки в Telegram.'
            : routeMessages[task.route_detail]}</p>
        </div>
        <a href={`#conversation-${task.conversation_id}`}
          onClick={event => {
            if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
            event.preventDefault();
            open(task.conversation_id);
          }}>Открыть диалог</a>
      </li>)}
    </ul> : <p className="muted">Задач по напоминаниям нет.</p>)}
  </section>;
}
