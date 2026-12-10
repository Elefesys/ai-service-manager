import { useState } from 'react';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, test, vi } from 'vitest';
import { OpsDiagnostics } from './OpsDiagnostics';
import { PlatformOps } from './PlatformOps';
import type { RecoveryAttempts } from './OpsRecovery';
import type { IncidentSelection, OpsDiagnosticSnapshot, OpsIncident } from './ops-api';

const workspace = '00000000-0000-4000-8000-000000000001';
const neighbor = '00000000-0000-4000-8000-000000000002';
const target = '00000000-0000-4000-8000-000000000003';
const ambiguous = '00000000-0000-4000-8000-000000000004';
const correlation = '00000000-0000-4000-8000-000000000005';
const outbox = '00000000-0000-4000-8000-000000000006';
const receiptId = '00000000-0000-4000-8000-000000000007';
const now = '2026-12-10T09:00:00Z';
const started = '2026-12-10T08:55:40Z';
const csrf = 'operator-session-csrf';
const base = `/api/v1/ops/workspaces/${workspace}`;
const retryPath = `${base}/recovery/retry/${target}`;
const diagPath = `${base}/diagnostics`;
const job: OpsIncident = {
  kind: 'job', id: target, state: 'READY', reason_code: 'DEPENDENCY_UNAVAILABLE', occurred_at: now,
  correlation_id: correlation, version: '5', action: 'retry', blocked_reason: null, subject_id: outbox,
  job_kind: 'SEND_MANUAL_TEXT', external_started_at: null, delivery_status: 'PENDING', ai: null, payment: null,
};
const unresolved: OpsIncident = {
  ...job, id: ambiguous, state: 'UNKNOWN', action: null, reason_code: 'UNKNOWN_EXTERNAL_RESULT',
  blocked_reason: 'UNKNOWN_EXTERNAL_RESULT', external_started_at: started, delivery_status: 'UNKNOWN',
};
const snapshot: OpsDiagnosticSnapshot = {as_of: now, permissions: ['retry'], items: [job, unresolved]};
const receipt = {
  id: receiptId, action: 'retry', target_id: target, status: 'ACCEPTED', reason_code: 'RETRY_SCHEDULED',
  correlation_id: correlation, submitted_at: now, result_id: target, job_id: target, outbox_id: outbox,
};
const session = {expires_at: '2030-01-01T00:00:00Z', csrf_token: csrf};

function deferred<T>() {
  let complete!: (value: T) => void;
  const promise = new Promise<T>(resolve => { complete = resolve; });
  return {promise, complete};
}

function mountDiagnostics() {
  const onSessionFailure = vi.fn();
  const onSessionChange = vi.fn();
  const attempts: RecoveryAttempts = new Map();
  function Harness() {
    const [selected, setSelected] = useState<IncidentSelection | null>(null);
    return <OpsDiagnostics enabled workspace={workspace} csrf={csrf} selected={selected} onSelect={setSelected}
      attempts={attempts} onSessionChange={onSessionChange} onSessionFailure={onSessionFailure} />;
  }
  render(<Harness />);
  return {onSessionFailure, onSessionChange};
}

test('blocks a started UNKNOWN send and preserves the same Retry command after a lost response', async () => {
  const delayed = deferred<Response>();
  const fetch = vi.fn((path: string, _init?: RequestInit) => {
    if (path === diagPath) return Promise.resolve(Response.json({
      ...snapshot, items: [{...job, payload: 'CLIENT_TEXT_FIXTURE'}, unresolved],
    }));
    if (path === retryPath) {
      const posts = fetch.mock.calls.filter(([url]) => url === retryPath).length;
      return posts === 1 ? delayed.promise : Promise.resolve(Response.json(receipt));
    }
    throw new Error(`unexpected path ${path}`);
  });
  vi.stubGlobal('fetch', fetch);
  mountDiagnostics();
  const user = userEvent.setup();

  await user.click(await screen.findByRole('button', {name: `Задание #${ambiguous.slice(-12)}`}));
  const unknown = within(screen.getByRole('region', {name: 'Карточка инцидента'}));
  expect(unknown.getByText('UNKNOWN_EXTERNAL_RESULT')).toBeVisible();
  expect(unknown.getByText('Начало внешней отправки').nextElementSibling?.querySelector('time')).toHaveAttribute('datetime', started);
  expect(unknown.queryByRole('button', {name: 'Подтвердить Retry'})).toBeNull();
  expect(fetch.mock.calls.filter(([url]) => url === retryPath)).toHaveLength(0);

  await user.click(screen.getByRole('button', {name: `Задание #${target.slice(-12)}`}));
  await user.type(screen.getByLabelText('Основание'), 'Проверено по инциденту');
  const form = screen.getByRole('button', {name: 'Подтвердить Retry'}).closest('form')!;
  fireEvent.submit(form);
  fireEvent.submit(form);
  expect(fetch.mock.calls.filter(([url]) => url === retryPath)).toHaveLength(1);
  delayed.complete(Response.json({error: {code: 'UNAVAILABLE'}}, {status: 503}));
  expect(await screen.findByRole('alert')).toHaveTextContent('Ответ не получен');
  await user.click(screen.getByRole('button', {name: 'Проверить результат'}));
  const result = await screen.findByRole('region', {name: 'Результат команды'});
  expect(result).toHaveTextContent('Команда принята');
  expect(result).toHaveTextContent(receiptId);
  expect(document.body).not.toHaveTextContent('CLIENT_TEXT_FIXTURE');
  const posts = fetch.mock.calls.filter(([url]) => url === retryPath).map(([, init]) => init);
  const first = new Headers(posts[0]?.headers);
  expect(first.get('Idempotency-Key')).toMatch(/^[a-f0-9-]{36}$/i);
  expect(first.get('X-CSRF-Token')).toBe(csrf);
  expect(posts).toHaveLength(2);
  expect(posts[1]?.headers).toEqual(posts[0]?.headers);
  expect(posts[0]?.body).toBe(JSON.stringify({reason: 'Проверено по инциденту', version: '5'}));
  expect(posts[1]?.body).toBe(posts[0]?.body);
  expect(localStorage).toHaveLength(0);
  expect(sessionStorage).toHaveLength(0);
});

test('refreshes dependent permissions after a command 403 while the Ops session is active', async () => {
  let reads = 0;
  const fetch = vi.fn((path: string) => {
    if (path === diagPath) return Promise.resolve(Response.json(++reads === 1 ? snapshot : {...snapshot, permissions: []}));
    if (path === retryPath) return Promise.resolve(Response.json({error: {code: 'ACCESS_DENIED'}}, {status: 403}));
    if (path === '/api/v1/ops/auth/session') return Promise.resolve(Response.json(session));
    throw new Error(`unexpected path ${path}`);
  });
  vi.stubGlobal('fetch', fetch);
  const {onSessionFailure, onSessionChange} = mountDiagnostics();
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', {name: `Задание #${target.slice(-12)}`}));
  await user.type(screen.getByLabelText('Основание'), 'Проверено по журналу');
  await user.click(screen.getByRole('button', {name: 'Подтвердить Retry'}));
  expect(await screen.findByRole('alert')).toHaveTextContent('Команда недоступна с текущими правами');
  expect(screen.getByRole('region', {name: 'Карточка инцидента'})).toBeVisible();
  expect(screen.queryByRole('button', {name: 'Подтвердить Retry'})).toBeNull();
  expect(screen.queryByRole('button', {name: 'Проверить результат'})).toBeNull();
  expect(onSessionFailure).not.toHaveBeenCalled();
  expect(onSessionChange).not.toHaveBeenCalled();
  expect(fetch.mock.calls.map(([path]) => path)).toEqual([diagPath, retryPath, '/api/v1/ops/auth/session', diagPath]);
});

test.each(['list', 'job'])('discards a late %s read after a Workspace switch', async scope => {
  const late = deferred<Response>();
  const requestedPath = scope === 'job' ? `${diagPath}?job_id=${ambiguous}` : diagPath;
  const tag = (id: string) => ({id, label: id === workspace ? 'Первая мастерская' : 'Соседняя мастерская', status: 'ACTIVE', has_dead_jobs: false});
  const queue = (source: string) => ({source, depth: 0, oldest_pending_at: null, oldest_age_seconds: null});
  const health = (id: string) => ({
    workspace: tag(id), service_mode: null, as_of: now, telegram: [],
    inbox: queue('platform.inbox_events'), outbox: queue('app.outbox_events'),
    jobs: {
      source: 'platform.messaging_jobs',
      dead: id === workspace && scope === 'job'
        ? {count: 1, items: [{id: ambiguous, correlation_id: correlation, kind: 'SEND_MANUAL_TEXT', occurred_at: now, reason_code: 'UNKNOWN_EXTERNAL_RESULT'}]}
        : {count: 0, items: []},
      expired_leases: {count: 0, items: []},
    },
  });
  window.history.replaceState({}, '');
  const fetch = vi.fn((path: string, _init?: RequestInit) => {
    if (path === '/health/ready') return Promise.resolve(Response.json({status: 'ok', component: 'database'}));
    if (path === '/api/v1/ops/auth/session') return Promise.resolve(Response.json(session));
    if (path === '/api/v1/ops/workspaces?q=') return Promise.resolve(Response.json({items: [tag(workspace), tag(neighbor)], next_after: null}));
    if (path.endsWith('/health')) return Promise.resolve(Response.json(health(path.split('/').at(-2)!)));
    if (path === requestedPath) return late.promise;
    if (path === diagPath) return Promise.resolve(Response.json({...snapshot, items: [job]}));
    if (path.endsWith('/diagnostics')) return Promise.resolve(Response.json({...snapshot, items: [], permissions: []}));
    throw new Error(`unexpected path ${path}`);
  });
  vi.stubGlobal('fetch', fetch);
  render(<PlatformOps />);
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', {name: 'Первая мастерская'}));
  if (scope === 'job') await user.click(await screen.findByRole('button', {name: 'Открыть исходное задание'}));
  await waitFor(() => expect(fetch.mock.calls.some(([path]) => path === requestedPath)).toBe(true));
  const signal = fetch.mock.calls.find(([path]) => path === requestedPath)![1]?.signal;
  await user.click(screen.getByRole('button', {name: 'Соседняя мастерская'}));
  expect(await screen.findByText('Записей для диагностики и восстановления нет.')).toBeVisible();
  expect(signal?.aborted).toBe(true);
  late.complete(Response.json(scope === 'job' ? {...snapshot, items: [unresolved]} : snapshot));
  await late.promise;
  expect(screen.queryByRole('button', {name: `Задание #${target.slice(-12)}`})).toBeNull();
  expect(screen.queryByRole('region', {name: 'Карточка инцидента'})).toBeNull();
});
