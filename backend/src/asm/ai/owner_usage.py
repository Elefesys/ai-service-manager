"""Wire models for the OWNER's aggregate view of persisted AI usage."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field

from asm.ai.contracts import Currency
from asm.billing.models import StrictModel
from asm.billing.validation import CanonicalUUID, Timestamp, timestamp

_MAX_EXACT_JSON_INTEGER = 9007199254740991
UsageCount = Annotated[int, Field(ge=0, le=_MAX_EXACT_JSON_INTEGER)]


def _projection_timestamp(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Invalid projection timestamp")
    try:
        return timestamp(datetime.fromisoformat(value))
    except OverflowError as error:
        raise ValueError("Invalid projection timestamp") from error


ProjectionTimestamp = Annotated[Timestamp, BeforeValidator(_projection_timestamp)]


class OwnerAIUsagePeriod(StrictModel):
    from_: ProjectionTimestamp = Field(alias="from", description="Inclusive UTC bound.")
    to: ProjectionTimestamp = Field(description="Exclusive UTC bound.")


class OwnerAIUsageCounts(StrictModel):
    observed_calls: UsageCount = Field(description="Calls supported by stored provider evidence.")
    unknown_cost_calls: UsageCount = Field(description="Observed calls with no usable stored cost.")
    pending_reservations: UsageCount = Field(description="Unfinished attempts with a reservation.")
    unverified_attempts: UsageCount = Field(
        description="Finished attempts whose stored evidence does not establish a provider call."
    )


class OwnerAIUsageCoverage(OwnerAIUsageCounts):
    kind: Literal["DIALOGUE", "VISION", "EMBEDDING"]
    source: Literal["AI_PROVIDER_CALLS", "VISION_ANALYSES", "KNOWLEDGE_EMBEDDING_CALLS"]


class OwnerAIUsageCost(StrictModel):
    status: Literal["CONFIRMED", "ESTIMATE"]
    currency: Currency
    amount: Annotated[
        str,
        Field(
            pattern=r"^(0|[1-9][0-9]*)(\.[0-9]{1,9})?$",
            description="Exact decimal sum of recorded costs in this currency and status.",
        ),
    ]
    calls: UsageCount = Field(gt=0)


class OwnerAIUsage(OwnerAIUsageCounts):
    workspace_id: CanonicalUUID
    business_id: CanonicalUUID
    period: OwnerAIUsagePeriod
    generated_at: ProjectionTimestamp
    source: Literal["POSTGRESQL"]
    coverage: list[OwnerAIUsageCoverage] = Field(min_length=3, max_length=3)
    costs: list[OwnerAIUsageCost]
