export type UsagePeriod = { from: string; to: string };

const coverageSources = {
  DIALOGUE: 'AI_PROVIDER_CALLS',
  VISION: 'VISION_ANALYSES',
  EMBEDDING: 'KNOWLEDGE_EMBEDDING_CALLS',
} as const;
type UsageKind = keyof typeof coverageSources;
const countKeys = ['observed_calls', 'unknown_cost_calls', 'pending_reservations', 'unverified_attempts'] as const;
type UsageCounts = Record<typeof countKeys[number], number>;
type UsageCoverage = UsageCounts & { kind: UsageKind; source: typeof coverageSources[UsageKind] };
type UsageCost = { status: 'CONFIRMED' | 'ESTIMATE'; currency: string; amount: string; calls: number };
export type OwnerUsage = UsageCounts & {
  workspace_id: string;
  business_id: string;
  period: UsagePeriod;
  generated_at: string;
  source: 'POSTGRESQL';
  coverage: UsageCoverage[];
  costs: UsageCost[];
};

export class OwnerSettingsReadError extends Error {
  constructor(public status: number) { super('Не удалось получить сводку ИИ.'); }
}

function invalid(): never { throw new OwnerSettingsReadError(502); }

function object(value: unknown, keys: readonly string[]): Record<string, unknown> {
  if (typeof value !== 'object' || value === null || Array.isArray(value)
    || Object.keys(value).length !== keys.length || !keys.every(key => Object.hasOwn(value, key))) invalid();
  return value as Record<string, unknown>;
}

const count = (value: unknown): value is number => typeof value === 'number' && Number.isSafeInteger(value) && value >= 0;
const timestamp = (value: unknown): value is string => typeof value === 'string'
  && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$/.test(value)
  && Number.isFinite(Date.parse(value))
  && new Date(value).toISOString() === value.slice(0, 23) + 'Z';

function counts(value: Record<string, unknown>): value is Record<string, unknown> & UsageCounts {
  return countKeys.every(key => count(value[key])) && (value.unknown_cost_calls as number) <= (value.observed_calls as number);
}

export function parseOwnerUsage(value: unknown, workspace: string, business: string, period: UsagePeriod): OwnerUsage {
  const row = object(value, ['workspace_id', 'business_id', 'period', 'generated_at', 'source', 'coverage', 'costs', ...countKeys]);
  if (row.workspace_id !== workspace || row.business_id !== business || row.source !== 'POSTGRESQL'
    || !timestamp(row.generated_at) || !counts(row) || !Array.isArray(row.coverage) || !Array.isArray(row.costs)) invalid();
  const bounds = object(row.period, ['from', 'to']);
  if (!timestamp(bounds.from) || !timestamp(bounds.to) || Date.parse(bounds.from) !== Date.parse(period.from)
    || Date.parse(bounds.to) !== Date.parse(period.to)) invalid();
  const kinds = new Set<string>();
  const coverage = row.coverage.map((raw: unknown) => {
    const item = object(raw, ['kind', 'source', ...countKeys]);
    if (typeof item.kind !== 'string' || !Object.hasOwn(coverageSources, item.kind) || kinds.has(item.kind)
      || item.source !== coverageSources[item.kind as UsageKind] || !counts(item)) invalid();
    kinds.add(item.kind);
    return item as UsageCoverage;
  });
  if (kinds.size !== Object.keys(coverageSources).length
    || countKeys.some(key => coverage.reduce((sum, item) => sum + item[key], 0) !== row[key])) invalid();
  const groups = new Set<string>();
  const costs = row.costs.map((raw: unknown) => {
    const item = object(raw, ['status', 'currency', 'amount', 'calls']);
    if ((item.status !== 'CONFIRMED' && item.status !== 'ESTIMATE') || typeof item.currency !== 'string'
      || !/^[A-Z]{3}$/.test(item.currency) || typeof item.amount !== 'string'
      || !/^(?:0|[1-9]\d*)(?:\.\d{1,9})?$/.test(item.amount) || !count(item.calls) || item.calls === 0) invalid();
    const key = `${item.status}/${item.currency}`;
    if (groups.has(key)) invalid();
    groups.add(key);
    return item as UsageCost;
  });
  if (costs.reduce((sum, item) => sum + item.calls, row.unknown_cost_calls) !== row.observed_calls) invalid();
  return { ...row, workspace_id: workspace, business_id: business, period: { from: bounds.from, to: bounds.to }, coverage, costs } as OwnerUsage;
}

export async function readOwnerUsage(workspace: string, business: string, period: UsagePeriod, signal: AbortSignal) {
  const query = new URLSearchParams(period);
  const path = `/api/v1/workspaces/${encodeURIComponent(workspace)}/businesses/${encodeURIComponent(business)}/ai-usage`;
  const response = await fetch(`${path}?${query}`, {
    credentials: 'include', cache: 'no-store', signal: AbortSignal.any([signal, AbortSignal.timeout(10_000)]),
  });
  if (!response.ok) throw new OwnerSettingsReadError(response.status);
  return parseOwnerUsage(await response.json(), workspace, business, period);
}
