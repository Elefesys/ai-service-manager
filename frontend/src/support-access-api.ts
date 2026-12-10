import { ApiError, jsonPost, request } from './api';

export type SupportSubject = { workspace: string; business: string; request: string };
export type SupportStaff = { id: string; login: string };
export type SupportCommand = {
  operator_id: string;
  scope: 'REQUEST_REVISION_READ';
  reason: string;
  ttl_minutes: number;
};
export type OwnerSupportGrant = {
  id: string;
  request_id: string;
  operator_id: string;
  operator_login: string | null;
  scope: 'REQUEST_REVISION_READ';
  reason: string;
  issued_at: string;
  expires_at: string;
  revoked_at: string | null;
  status: 'ACTIVE' | 'EXPIRED' | 'REVOKED' | 'ROLE_INACTIVE';
};
export type OpsSupportGrant = {
  id: string;
  business_id: string;
  request_id: string;
  expires_at: string;
};
export type SupportRevision = { request_id: string; state: 'DRAFT'; revision: string };

function subjectPath(subject: SupportSubject) {
  return `/workspaces/${encodeURIComponent(subject.workspace)}/businesses/${encodeURIComponent(subject.business)}`
    + `/service-requests/${encodeURIComponent(subject.request)}/support-access`;
}

export const ownerSupportApi = {
  async grants(subject: SupportSubject, signal: AbortSignal) {
    const value: {items: OwnerSupportGrant[]} = await (await request(subjectPath(subject), {}, signal)).json();
    return value.items;
  },
  async staff(subject: SupportSubject, login: string, signal: AbortSignal): Promise<SupportStaff | null> {
    const path = subjectPath(subject) + '/staff?' + new URLSearchParams({login});
    return (await request(path, {}, signal)).json();
  },
  async issue(subject: SupportSubject, command: SupportCommand, key: string, csrf: string, signal: AbortSignal): Promise<OwnerSupportGrant> {
    return (await request(subjectPath(subject), jsonPost({'X-CSRF-Token': csrf, 'Idempotency-Key': key}, command), signal)).json();
  },
  async revoke(subject: SupportSubject, grant: string, csrf: string, signal: AbortSignal): Promise<OwnerSupportGrant> {
    const path = subjectPath(subject) + '/' + encodeURIComponent(grant) + '/revoke';
    return (await request(path, jsonPost({'X-CSRF-Token': csrf}), signal)).json();
  },
};

export const opsSupportApi = {
  async grants(workspace: string, signal: AbortSignal) {
    const value: {items: OpsSupportGrant[]} = await (
      await request(`/ops/workspaces/${encodeURIComponent(workspace)}/support-access`, {}, signal)
    ).json();
    return value.items;
  },
  async revision(workspace: string, grant: OpsSupportGrant, signal: AbortSignal): Promise<SupportRevision> {
    const path = '/ops' + subjectPath({workspace, business: grant.business_id, request: grant.request_id})
      + '/' + encodeURIComponent(grant.id);
    const result: SupportRevision = await (await request(path, {}, signal)).json();
    if (result.request_id !== grant.request_id || result.state !== 'DRAFT' ||
        typeof result.revision !== 'string' || !/^[1-9]\d{0,18}$/.test(result.revision)) {
      throw new ApiError(502, 'INVALID_RESPONSE');
    }
    return result;
  },
};

export function accessTime(value: string) {
  return new Intl.DateTimeFormat('ru', {dateStyle: 'short', timeStyle: 'short'}).format(new Date(value));
}
