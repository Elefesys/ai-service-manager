import { describe, expect, it } from 'vitest';
import { OwnerSettingsReadError, parseOwnerUsage } from './owner-settings-api';

const workspace = '01000000-0000-4000-8000-000000000001';
const business = '01000000-0000-4000-8000-000000000002';
const period = { from: '2026-01-01T00:00:00.000Z', to: '2026-01-02T00:00:00.000Z' };
const wireBounds = { from: '2026-01-01T00:00:00.000000Z', to: '2026-01-02T00:00:00.000000Z' };
const zero = { observed_calls: 0, unknown_cost_calls: 0, pending_reservations: 0, unverified_attempts: 0 };
const empty = {
  workspace_id: workspace, business_id: business, period: wireBounds,
  generated_at: '2026-01-02T00:04:00.100111Z', source: 'POSTGRESQL', ...zero, costs: [],
  coverage: [
    { kind: 'DIALOGUE', source: 'AI_PROVIDER_CALLS', ...zero },
    { kind: 'VISION', source: 'VISION_ANALYSES', ...zero },
    { kind: 'EMBEDDING', source: 'KNOWLEDGE_EMBEDDING_CALLS', ...zero },
  ],
};

describe('owner AI usage', () => {
  it('accepts a measured zero and preserves exact monetary groups', () => {
    expect(parseOwnerUsage(empty, workspace, business, period)).toEqual(empty);
    const observed = { ...zero, observed_calls: 2, unknown_cost_calls: 1, pending_reservations: 1 };
    const result = {
      ...empty, ...observed,
      coverage: [empty.coverage[0], { ...empty.coverage[1], ...observed }, empty.coverage[2]],
      costs: [{ status: 'CONFIRMED', currency: 'RUB', amount: '0.010000001', calls: 1 }],
    };
    expect(parseOwnerUsage(result, workspace, business, period)).toEqual(result);
  });

  it.each([
    { business_id: workspace },
    { workspace_id: business },
    { period: { ...wireBounds, to: '2026-01-02T00:01:00.000000Z' } },
    { coverage: [empty.coverage[0], empty.coverage[0], empty.coverage[2]] },
    { pending_reservations: 1 },
    { observed_calls: 1 },
  ])('rejects a mismatched scope, period or projection %j', difference => {
    expect(() => parseOwnerUsage({ ...empty, ...difference }, workspace, business, period)).toThrow(OwnerSettingsReadError);
  });
});
