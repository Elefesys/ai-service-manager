"""Owner scheduling settings and a computed session availability projection."""

from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Annotated, Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BeforeValidator,
    Field,
    computed_field,
    field_serializer,
    field_validator,
    model_validator,
)

from asm.billing.validation import CanonicalUUID
from asm.configuration.models import ConfigurationModel, DepositPolicy, Nonblank, OccupiedMinutes


def calendar_date(value: object) -> date:
    if type(value) is date:
        return value
    if isinstance(value, str):
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value:
            return parsed
    raise ValueError("Local date requires YYYY-MM-DD")


def zone_name(value: str) -> str:
    if value in {"localtime", "posixrules"} or value.startswith(("posix/", "right/")):
        raise ValueError("IANA time zone required")
    try:
        ZoneInfo(value)
    except (ValueError, ZoneInfoNotFoundError):
        raise ValueError("IANA time zone required") from None
    return value


LocalDate = Annotated[date, BeforeValidator(calendar_date)]
TimeZoneName = Annotated[str, Field(min_length=1, max_length=128), AfterValidator(zone_name)]
Instant = Annotated[AwareDatetime, Field(strict=False)]
ScheduleVersion = Annotated[int, Field(ge=0, le=9_007_199_254_740_991)]
OWNER_CONFLICT_LOOKUP_LIMIT = 32
AppointmentReason = Annotated[Nonblank, Field(max_length=300)]
AvailabilityReason = Literal[
    "NO_WORKING_HOURS", "NO_ACTIVE_POLICY", "DURATION_UNAVAILABLE", "DATE_CLOSED", "NO_WINDOWS"
]


class LocalSpan(ConfigurationModel):
    start_minute: int = Field(ge=0, le=1439)
    end_minute: int = Field(ge=1, le=1440)

    @model_validator(mode="after")
    def forward(self) -> Self:
        if self.end_minute <= self.start_minute:
            raise ValueError("Work interval must end after it starts")
        return self


class WeeklyInterval(LocalSpan):
    weekday: int = Field(ge=0, le=6)


class PolicyInput(ConfigurationModel):
    step_minutes: int = Field(ge=1, le=1440)
    buffer_before_minutes: int = Field(ge=0, le=1440)
    buffer_after_minutes: int = Field(ge=0, le=1440)
    minimum_notice_minutes: int = Field(ge=0, le=525600)
    horizon_days: int = Field(ge=1, le=365)
    offer_ttl_minutes: int = Field(ge=1, le=525600)
    hold_ttl_minutes: int = Field(ge=1, le=525600)


class PolicyView(PolicyInput):
    policy_id: CanonicalUUID


class DateException(ConfigurationModel):
    date: LocalDate
    windows: list[LocalSpan] = Field(max_length=1440)


class OccupiedInterval(ConfigurationModel):
    busy_start: Instant
    busy_end: Instant


class ScheduleSnapshot(ConfigurationModel):
    now: Instant
    date: LocalDate
    timezone: TimeZoneName | None
    resource_id: CanonicalUUID | None
    schedule_version: ScheduleVersion
    week: list[WeeklyInterval] = Field(max_length=10080)
    policy: PolicyView | None
    exception: DateException | None
    occupancy: list[OccupiedInterval] = Field(default_factory=list)

    @property
    def working_intervals(self) -> Sequence[LocalSpan]:
        if self.exception is not None:
            return self.exception.windows
        weekday = self.date.weekday()
        return [span for span in self.week if span.weekday == weekday]


class TimeWindow(ConfigurationModel):
    visit_start: Instant
    visit_end: Instant
    busy_start: Instant
    busy_end: Instant


class ZonedVisit(ConfigurationModel):
    timezone: TimeZoneName
    visit_start: Instant
    visit_end: Instant

    @computed_field
    def date(self) -> date:
        return self.visit_start.astimezone(ZoneInfo(self.timezone)).date()

    @field_serializer("visit_start", "visit_end", when_used="json")
    def local_time(self, value: datetime) -> datetime:
        return value.astimezone(ZoneInfo(self.timezone))

    @model_validator(mode="after")
    def positive_visit(self) -> Self:
        if self.visit_start.astimezone(UTC) >= self.visit_end.astimezone(UTC):
            raise ValueError("Visit must end after it starts")
        return self


class BookingWindow(ZonedVisit):
    allocation_id: CanonicalUUID
    resource_id: CanonicalUUID
    busy_start: Instant
    busy_end: Instant

    @field_serializer("busy_start", "busy_end", when_used="json")
    def local_occupancy_time(self, value: datetime) -> datetime:
        return self.local_time(value)

    @model_validator(mode="after")
    def occupancy_covers_visit(self) -> Self:
        if self.busy_start.astimezone(UTC) > self.visit_start.astimezone(
            UTC
        ) or self.busy_end.astimezone(UTC) < self.visit_end.astimezone(UTC):
            raise ValueError("Occupancy must cover the visit")
        return self


class HeldBooking(BookingWindow):
    outcome: Literal["HELD", "EXPIRED", "RELEASED"]
    hold_id: CanonicalUUID
    expires_at: Instant

    @field_serializer("expires_at", when_used="json")
    def local_deadline(self, value: datetime) -> datetime:
        return self.local_time(value)


class AppointmentBooking(BookingWindow):
    appointment_id: CanonicalUUID
    hold_id: CanonicalUUID | None
    previous_appointment_id: CanonicalUUID | None
    reschedule_option_id: CanonicalUUID | None

    @model_validator(mode="after")
    def appointment_source(self) -> Self:
        if self.hold_id is None:
            if self.previous_appointment_id is None or self.reschedule_option_id is None:
                raise ValueError("Replacement must reference its predecessor and issued option")
        elif self.previous_appointment_id is not None or self.reschedule_option_id is not None:
            raise ValueError("First confirmation must reference its source hold")
        return self


class ConfirmedBooking(AppointmentBooking):
    outcome: Literal["CONFIRMED"]
    cancelled_at: None
    cancelled_by: None
    cancel_reason: None


class CancelledBooking(AppointmentBooking):
    outcome: Literal["CANCELLED"]
    cancelled_at: Instant
    cancelled_by: CanonicalUUID
    cancel_reason: AppointmentReason

    @field_serializer("cancelled_at", when_used="json")
    def local_cancellation_time(self, value: datetime) -> datetime:
        return self.local_time(value)


class BookingProjection(ConfigurationModel):
    session_id: CanonicalUUID
    booking: (
        Annotated[HeldBooking | ConfirmedBooking | CancelledBooking, Field(discriminator="outcome")]
        | None
    )
    history: list[CancelledBooking]
    requires_prepayment: Literal[True] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class SessionBooking(BookingProjection):
    request_id: CanonicalUUID
    quote_id: CanonicalUUID
    order_id: CanonicalUUID


class OwnerDaySelection(ConfigurationModel):
    client_id: CanonicalUUID
    conversation_id: CanonicalUUID
    request_id: CanonicalUUID
    quote_id: CanonicalUUID
    order_id: CanonicalUUID
    session_id: CanonicalUUID


class OwnerDayWork(ConfigurationModel):
    selection: OwnerDaySelection
    work_label: Nonblank = Field(max_length=603)


class OwnerDaySuccessor(ConfigurationModel):
    appointment_id: CanonicalUUID
    date: LocalDate


class OwnerDayAppointment(OwnerDayWork):
    kind: Literal["APPOINTMENT"]
    booking: Annotated[ConfirmedBooking | CancelledBooking, Field(discriminator="outcome")]
    successor: OwnerDaySuccessor | None


class OwnerDayHold(OwnerDayWork):
    kind: Literal["HOLD"]
    booking: HeldBooking


class OwnerDayBlock(ConfigurationModel):
    kind: Literal["BLOCK"]
    block_id: CanonicalUUID
    start: Instant
    end: Instant
    timezone: TimeZoneName = Field(exclude=True)

    @field_serializer("start", "end", when_used="json")
    def local_time(self, value: datetime) -> datetime:
        return value.astimezone(ZoneInfo(self.timezone))


OwnerDayRow = Annotated[
    OwnerDayAppointment | OwnerDayHold | OwnerDayBlock, Field(discriminator="kind")
]


class OwnerDay(ConfigurationModel):
    date: LocalDate
    now: Instant
    timezone: TimeZoneName | None
    resource_id: CanonicalUUID | None
    schedule_version: ScheduleVersion
    working_intervals: list[LocalSpan]
    exception: DateException | None
    entries: list[OwnerDayRow]
    history: list[OwnerDayRow]


class OwnerDayConflicts(ConfigurationModel):
    entries: list[OwnerDayRow] = Field(max_length=OWNER_CONFLICT_LOOKUP_LIMIT)


class AvailabilityPreview(ConfigurationModel):
    request_id: CanonicalUUID
    quote_id: CanonicalUUID
    order_id: CanonicalUUID
    session_id: CanonicalUUID
    service_name: Nonblank = Field(max_length=100)
    occupied_minutes: OccupiedMinutes | None
    duration_reference_id: CanonicalUUID | None
    deposit: DepositPolicy
    date: LocalDate
    timezone: TimeZoneName | None
    resource_id: CanonicalUUID | None
    schedule_version: ScheduleVersion
    week: list[WeeklyInterval]
    policy: PolicyView | None
    exception: DateException | None
    reason: AvailabilityReason | None
    windows: list[TimeWindow]


class ScheduleCommand(ConfigurationModel):
    action: Literal["schedule"]
    expected_version: ScheduleVersion
    timezone: TimeZoneName
    week: list[WeeklyInterval] = Field(max_length=10080)

    @field_validator("week")
    @classmethod
    def non_overlapping_week(cls, week: list[WeeklyInterval]) -> list[WeeklyInterval]:
        ordered = sorted(week, key=lambda span: (span.weekday, span.start_minute))
        for first, second in zip(ordered, ordered[1:]):
            if first.weekday == second.weekday and first.end_minute > second.start_minute:
                raise ValueError("Weekly intervals must not overlap")
        return ordered


class PolicyCommand(PolicyInput):
    action: Literal["policy"]
    expected_version: ScheduleVersion


class DayExceptionInput(ConfigurationModel):
    expected_version: ScheduleVersion
    date: LocalDate
    windows: list[LocalSpan] | None = Field(max_length=1440)

    @field_validator("windows")
    @classmethod
    def non_overlapping_date(cls, windows: list[LocalSpan] | None) -> list[LocalSpan] | None:
        if windows is None:
            return None
        ordered = sorted(windows, key=lambda span: span.start_minute)
        if any(
            first.end_minute > second.start_minute for first, second in zip(ordered, ordered[1:])
        ):
            raise ValueError("Date intervals must not overlap")
        return ordered


class ExceptionCommand(DayExceptionInput):
    action: Literal["exception"]


class OwnerDayException(DayExceptionInput):
    resource_id: CanonicalUUID


AvailabilityCommand = Annotated[
    ScheduleCommand | PolicyCommand | ExceptionCommand, Field(discriminator="action")
]
