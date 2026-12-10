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

export type RecoveryAction = 'retry' | 'replay' | 'resync';
export type IncidentKind = 'job' | 'event' | 'payment';
export type IncidentSelection = { kind: IncidentKind; id: string };
type AIObservation = {
  run_id: string;
  status: string;
  selected_at: string | null;
  provider_outcome: string | null;
  provider_observed_at: string | null;
  tool_reads: number;
};
type PaymentObservation = {
  business_id: string;
  attempt_id: string | null;
  attempt_status: string | null;
  checkout_provider_status: string | null;
  reconciliation_provider_status: string | null;
  reconciliation_observed_at: string | null;
};
export type OpsIncident = IncidentSelection & {
  state: string;
  reason_code: string;
  occurred_at: string;
  correlation_id: string | null;
  version: string;
  action: RecoveryAction | null;
  blocked_reason: string | null;
  subject_id: string | null;
  job_kind: string | null;
  external_started_at: string | null;
  delivery_status: string | null;
  ai: AIObservation | null;
  payment: PaymentObservation | null;
};
export type OpsDiagnosticSnapshot = {
  as_of: string;
  permissions: RecoveryAction[];
  items: OpsIncident[];
};
export type RecoveryCommand = { reason: string; version: string };
type RecoveryStatus = 'ACCEPTED' | 'COMPLETED' | 'DENIED' | 'UNKNOWN' | 'IN_PROGRESS';
const domainIdKeys = ['conversation_id', 'quote_id', 'acceptance_id', 'order_id', 'session_id'] as const;
type DomainId = typeof domainIdKeys[number];
export type RecoveryReceipt = {
  id: string | null;
  action: RecoveryAction;
  target_id: string;
  status: RecoveryStatus;
  reason_code: string;
  correlation_id: string;
  submitted_at: string;
  result_id: string | null;
  job_id: string | null;
  outbox_id: string | null;
  inbox_id: string | null;
  message_id: string | null;
  domain_correlation_id: string | null;
  event_result: string | null;
  domain_ids: Partial<Record<DomainId, string>>;
};

function record(value: unknown): Record<string, unknown> {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) throw new ApiError(502, 'INVALID_RESPONSE');
  return value as Record<string, unknown>;
}

function checkedText(value: unknown, format: RegExp): string {
  if (typeof value !== 'string' || !format.test(value)) throw new ApiError(502, 'INVALID_RESPONSE');
  return value;
}

const idFormat = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i;
const codeFormat = /^[A-Z][A-Z0-9_]{0,63}$/i;
const id = (value: unknown) => checkedText(value, idFormat);
const machineCode = (value: unknown) => checkedText(value, codeFormat);
const date = (value: unknown) => {
  if (typeof value !== 'string' || !Number.isFinite(Date.parse(value))) throw new ApiError(502, 'INVALID_RESPONSE');
  return value;
};

function optional<T>(value: unknown, parse: (value: unknown) => T): T | null {
  return value === null || value === undefined ? null : parse(value);
}

function recoveryAction(value: unknown): RecoveryAction {
  if (value === 'retry' || value === 'replay' || value === 'resync') return value;
  throw new ApiError(502, 'INVALID_RESPONSE');
}

function aiObservation(value: unknown): AIObservation {
  const data = record(value);
  if (typeof data.tool_reads !== 'number' || !Number.isSafeInteger(data.tool_reads) || data.tool_reads < 0) {
    throw new ApiError(502, 'INVALID_RESPONSE');
  }
  return {
    run_id: id(data.run_id), status: machineCode(data.status), selected_at: optional(data.selected_at, date),
    provider_outcome: optional(data.provider_outcome, machineCode), provider_observed_at: optional(data.provider_observed_at, date),
    tool_reads: data.tool_reads,
  };
}

function paymentObservation(value: unknown): PaymentObservation {
  const data = record(value);
  return {
    business_id: id(data.business_id), attempt_id: optional(data.attempt_id, id),
    attempt_status: optional(data.attempt_status, machineCode),
    checkout_provider_status: optional(data.checkout_provider_status, value =>
      checkedText(value, /^(pending|canceled|succeeded|waiting_for_capture)$/)),
    reconciliation_provider_status: optional(data.reconciliation_provider_status, value =>
      checkedText(value, /^(succeeded|canceled)$/)),
    reconciliation_observed_at: optional(data.reconciliation_observed_at, date),
  };
}

function diagnosticItem(value: unknown): OpsIncident {
  const data = record(value);
  const { kind } = data;
  const action = optional(data.action, recoveryAction);
  if ((kind !== 'job' && kind !== 'event' && kind !== 'payment') ||
      (action !== null && action !== {job: 'retry', event: 'replay', payment: 'resync'}[kind])) {
    throw new ApiError(502, 'INVALID_RESPONSE');
  }
  return {
    kind, action, id: id(data.id), state: machineCode(data.state), reason_code: machineCode(data.reason_code),
    occurred_at: date(data.occurred_at), correlation_id: optional(data.correlation_id, id),
    version: checkedText(data.version, /^[a-f0-9]{1,64}$/i), blocked_reason: optional(data.blocked_reason, machineCode),
    subject_id: optional(data.subject_id, id), job_kind: optional(data.job_kind, machineCode),
    external_started_at: optional(data.external_started_at, date), delivery_status: optional(data.delivery_status, machineCode),
    ai: optional(data.ai, aiObservation), payment: optional(data.payment, paymentObservation),
  };
}

function diagnosticSnapshot(value: unknown): OpsDiagnosticSnapshot {
  const data = record(value);
  if (!Array.isArray(data.items) || !Array.isArray(data.permissions)) throw new ApiError(502, 'INVALID_RESPONSE');
  return { as_of: date(data.as_of), permissions: data.permissions.map(recoveryAction), items: data.items.map(diagnosticItem) };
}

function recoveryReceipt(value: unknown, action: RecoveryAction, target: string): RecoveryReceipt {
  const data = record(value);
  const { status } = data;
  if (data.action !== action || data.target_id !== target ||
      (status !== 'ACCEPTED' && status !== 'COMPLETED' && status !== 'DENIED' && status !== 'UNKNOWN' && status !== 'IN_PROGRESS')) {
    throw new ApiError(502, 'INVALID_RESPONSE');
  }
  const domain = optional(data.domain_ids, record);
  const domainIds: RecoveryReceipt['domain_ids'] = {};
  for (const key of domainIdKeys) {
    const value = optional(domain?.[key], id);
    if (value !== null) domainIds[key] = value;
  }
  return {
    action, status, id: optional(data.id, id), target_id: target, reason_code: machineCode(data.reason_code),
    correlation_id: id(data.correlation_id), submitted_at: date(data.submitted_at), result_id: optional(data.result_id, id),
    job_id: optional(data.job_id, id), outbox_id: optional(data.outbox_id, id), inbox_id: optional(data.inbox_id, id),
    message_id: optional(data.message_id, id), domain_correlation_id: optional(data.domain_correlation_id, id),
    event_result: optional(data.event_result, machineCode), domain_ids: domainIds,
  };
}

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
  async diagnostics(workspace: string, signal: AbortSignal, jobId?: string): Promise<OpsDiagnosticSnapshot> {
    const path = `/ops/workspaces/${encodeURIComponent(workspace)}/diagnostics`;
    const query = jobId ? '?' + new URLSearchParams({job_id: jobId}) : '';
    const response = await request(path + query, {}, signal);
    const snapshot = diagnosticSnapshot(await response.json());
    if (jobId && (snapshot.items.length !== 1 || snapshot.items[0].kind !== 'job' || snapshot.items[0].id !== jobId)) {
      throw new ApiError(502, 'INVALID_RESPONSE');
    }
    return snapshot;
  },
  async recover(
    workspace: string, action: RecoveryAction, target: string, command: RecoveryCommand,
    key: string, csrf: string, signal: AbortSignal,
  ): Promise<RecoveryReceipt> {
    const path = `/ops/workspaces/${encodeURIComponent(workspace)}/recovery/${action}/${encodeURIComponent(target)}`;
    const response = await request(path, jsonPost({ 'X-CSRF-Token': csrf, 'Idempotency-Key': key }, command), signal);
    return recoveryReceipt(await response.json(), action, target);
  },
};
