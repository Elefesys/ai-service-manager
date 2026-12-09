import { ApiError, jsonPost, parseBootstrap, request } from './api';

export type OpsWorkspace = { id: string; label: string; status: 'ACTIVE' | 'ARCHIVED' };
export type OpsWorkspaceListItem = OpsWorkspace & { has_dead_jobs: boolean };
type OpsWorkspaces = { items: OpsWorkspaceListItem[]; next_after: string | null };
export type QueueHealth = {
  source: 'platform.inbox_events' | 'app.outbox_events';
  depth: number;
  oldest_pending_at: string | null;
  oldest_age_seconds: number | null;
};
type TelegramState = 'AVAILABLE' | 'RIGHTS_MISSING' | 'DISABLED' | 'UNOBSERVED' | 'STALE' | 'UNAVAILABLE';
type TelegramHealth = {
  connection_id: string;
  state: TelegramState;
  observed_at: string | null;
  reason_code: string | null;
};
export type JobFaults = {
  count: number;
  items: { id: string; kind: string; correlation_id: string; occurred_at: string; reason_code: string }[];
};
export type WorkspaceHealth = {
  workspace: OpsWorkspace;
  as_of: string;
  service_mode: 'NORMAL' | 'GRACE' | 'LIMITED' | 'SUSPENDED' | null;
  telegram: TelegramHealth[];
  inbox: QueueHealth;
  outbox: QueueHealth;
  jobs: { source: 'platform.messaging_jobs'; dead: JobFaults; expired_leases: JobFaults };
};

export const opsApi = {
  async bootstrap(signal: AbortSignal) {
    const response = await request('/ops/auth/bootstrap', jsonPost({ 'X-CSRF-Bootstrap': '1' }), signal);
    const value: unknown = await response.json();
    if (typeof value !== 'object' || value === null || !('authenticated' in value) ||
        typeof value.authenticated !== 'boolean') {
      throw new ApiError(502, 'INVALID_RESPONSE');
    }
    const { authenticated, ...challenge } = value;
    return { ...parseBootstrap(challenge), authenticated };
  },
  async login(login: string, password: string, csrf: string, signal: AbortSignal) {
    return parseBootstrap(await (await request('/ops/auth/login', jsonPost({ 'X-CSRF-Token': csrf }, { login, password }), signal)).json());
  },
  async session(signal: AbortSignal) {
    return parseBootstrap(await (await request('/ops/auth/session', {}, signal)).json());
  },
  async logout(csrf: string, signal: AbortSignal) {
    await request('/ops/auth/logout', jsonPost({ 'X-CSRF-Token': csrf }), signal);
  },
  async workspaces(query: string, after: string | null, signal: AbortSignal): Promise<OpsWorkspaces> {
    const params = new URLSearchParams({ q: query });
    if (after) params.set('after', after);
    return (await request('/ops/workspaces?' + params, {}, signal)).json() as Promise<OpsWorkspaces>;
  },
  async health(id: string, signal: AbortSignal): Promise<WorkspaceHealth> {
    const response = await request('/ops/workspaces/' + encodeURIComponent(id) + '/health', {}, signal);
    const detail = await response.json() as WorkspaceHealth;
    if (detail.workspace?.id !== id) throw new ApiError(502, 'INVALID_RESPONSE');
    return detail;
  },
};
