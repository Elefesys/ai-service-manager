"""Fiscal command errors use the existing bounded service request boundary."""

from sqlalchemy.exc import DBAPIError

from asm.service_requests.errors import ServiceRequestError
from asm.service_requests.errors import database_error as service_request_error


class FiscalEvidenceMismatch(Exception):
    """The attestation does not belong to this receipt and stage."""


def database_error(error: DBAPIError) -> ServiceRequestError | FiscalEvidenceMismatch:
    primary = getattr(getattr(error.orig, "diag", None), "message_primary", None)
    if getattr(error.orig, "sqlstate", "") == "P3101" and primary == "EVIDENCE_MISMATCH":
        return FiscalEvidenceMismatch()
    return service_request_error(error)
