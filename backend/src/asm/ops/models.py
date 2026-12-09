from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from asm.auth.models import BootstrapResponse, StrictModel


class OpsBootstrapResponse(BootstrapResponse):
    authenticated: bool


class OpsWorkspace(StrictModel):
    id: UUID
    label: str
    status: Literal["ACTIVE", "ARCHIVED"]


class OpsWorkspaceListItem(OpsWorkspace):
    has_dead_jobs: bool


class OpsWorkspaces(StrictModel):
    items: list[OpsWorkspaceListItem] = Field(max_length=50)
    next_after: UUID | None


class QueueHealth(StrictModel):
    source: Literal["platform.inbox_events", "app.outbox_events"]
    depth: int = Field(ge=0)
    oldest_pending_at: datetime | None
    oldest_age_seconds: int | None = Field(ge=0)


class TelegramHealth(StrictModel):
    connection_id: UUID
    state: Literal["AVAILABLE", "RIGHTS_MISSING", "DISABLED", "UNOBSERVED", "STALE", "UNAVAILABLE"]
    observed_at: datetime | None
    reason_code: (
        Literal["DEPENDENCY_TIMEOUT", "DEPENDENCY_UNAVAILABLE", "NOT_ALLOWED", "INVALID_INPUT"]
        | None
    )


class JobFault(StrictModel):
    id: UUID
    kind: str
    correlation_id: UUID
    occurred_at: datetime
    reason_code: Literal[
        "LEASE_EXPIRED",
        "UNKNOWN_REASON",
        "NOT_ALLOWED",
        "RETRY_EXHAUSTED",
        "DEPENDENCY_TIMEOUT",
        "DEPENDENCY_UNAVAILABLE",
        "UNKNOWN_EXTERNAL_RESULT",
        "INVALID_INPUT",
        "MESSAGE_ID_CONFLICT",
        "CONVERSATION_IDENTITY_CONFLICT",
        "CONTEXT_INPUT_PENDING",
    ]


class JobFaults(StrictModel):
    count: int = Field(ge=0)
    items: list[JobFault] = Field(max_length=20)


class JobsHealth(StrictModel):
    source: Literal["platform.messaging_jobs"]
    dead: JobFaults
    expired_leases: JobFaults


class WorkspaceHealth(StrictModel):
    workspace: OpsWorkspace
    as_of: datetime
    service_mode: Literal["NORMAL", "GRACE", "LIMITED", "SUSPENDED"] | None
    telegram: list[TelegramHealth]
    inbox: QueueHealth
    outbox: QueueHealth
    jobs: JobsHealth
