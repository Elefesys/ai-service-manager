import {fireEvent, render, screen, within} from '@testing-library/react';
import {afterEach, expect, test, vi} from 'vitest';
import {ReminderTasks} from './ReminderTasks';
import {actor, conversationId, id, ws} from './messaging-fixtures.test-helper';
import type {ReminderTask} from './messaging-api';

afterEach(() => vi.unstubAllGlobals());

test('keeps task kinds distinct, deduplicates reads and opens the stored conversation', async () => {
  const task: ReminderTask = {
    id: id(10), kind: 'APPOINTMENT', reason: 'ROUTE_UNAVAILABLE', route_detail: 'REPLY_WINDOW_EXPIRED',
    assignee_user_account_id: actor, conversation_id: conversationId, client_id: id(20),
    appointment_id: id(30), question_outbox_id: null,
  };
  const question: ReminderTask = {...task, kind: 'DATE_QUESTION', appointment_id: null, question_outbox_id: id(31)};
  const fetch = vi.fn(async () => Response.json({
    items: [task, task, question, {...task, id: id(11), assignee_user_account_id: id(99)}],
  }));
  vi.stubGlobal('fetch', fetch);
  const open = vi.fn();
  render(<ReminderTasks scope={{workspace: ws, business: id(5)}} actor={actor}
    expired={vi.fn()} accessDenied={vi.fn()} open={open}/>);

  await screen.findByText('Напоминание о визите');
  fireEvent.click(screen.getByRole('button', {name: 'Обновить напоминания'}));
  const rows = await screen.findAllByRole('listitem');
  expect(rows).toHaveLength(2);
  expect(rows[0]).toHaveTextContent(`Клиент №${task.client_id}`);
  expect(rows[1]).toHaveTextContent('Уточнение даты');
  fireEvent.click(within(rows[0]).getByRole('link', {name: 'Открыть диалог'}));
  expect(open).toHaveBeenCalledExactlyOnceWith({
    conversation: conversationId, client: task.client_id,
    reason: 'Окно ответа в Telegram закрыто. Дождитесь нового сообщения клиента.',
  });
  expect(fetch).toHaveBeenCalledTimes(2);
});
