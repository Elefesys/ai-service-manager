"""Public payment command conflicts and their bounded database mapping."""

from enum import StrEnum

from sqlalchemy.exc import DBAPIError

from asm.service_requests.errors import ServiceRequestError
from asm.service_requests.errors import database_error as service_request_error


class PaymentConflictCode(StrEnum):
    ONLINE_PAYMENT_UNCERTAIN = "ONLINE_PAYMENT_UNCERTAIN"
    REFUND_BALANCE_INSUFFICIENT = "REFUND_BALANCE_INSUFFICIENT"
    REFUND_CONFIRMATION_REQUIRED = "REFUND_CONFIRMATION_REQUIRED"
    FISCAL_REQUISITE_REQUIRED = "FISCAL_REQUISITE_REQUIRED"
    FISCAL_PROFILE_ERROR = "FISCAL_PROFILE_ERROR"


class PaymentConflict(Exception):
    def __init__(self, code: PaymentConflictCode) -> None:
        super().__init__(code.value)
        self.code = code


def database_error(error: DBAPIError) -> ServiceRequestError | PaymentConflict:
    if getattr(error.orig, "sqlstate", "") == "P3101":
        code = getattr(getattr(error.orig, "diag", None), "message_primary", None)
        if code in set(PaymentConflictCode):
            return PaymentConflict(PaymentConflictCode(code))
    return service_request_error(error)
