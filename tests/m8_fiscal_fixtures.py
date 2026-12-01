"""Synthetic, operation-bound profile and proof fixtures for P7."""

import hashlib
import secrets
from uuid import uuid4

from sqlalchemy import text
from test_tenancy_postgres import BA, UA, A


async def seed_fiscal_profile(
    h,
    *,
    workspace=A,
    business=BA,
    responsible=UA,
    effective_from=None,
    status="ACTIVE",
    prepayment_minutes=60,
    refund_minutes=30,
    requires_delivery=True,
    checkout_details_required=False,
    refund_details_required=False,
):
    profile = uuid4()
    async with h.migrator.begin() as connection:
        await connection.execute(
            text("""
                INSERT INTO platform.fiscal_receipt_profiles(
                    workspace_id,business_id,id,effective_from,responsible_id,status,
                    prepayment_minutes,refund_minutes,offset_minutes,correction_minutes,
                    requires_delivery,checkout_details_required,refund_details_required
                ) VALUES (
                    :workspace,:business,:id,coalesce(CAST(:effective AS timestamptz),clock_timestamp()),
                    :responsible,:status,:prepayment_minutes,:refund_minutes,120,45,:delivery,:checkout,:refund
                )
            """),
            {
                "workspace": workspace,
                "business": business,
                "id": profile,
                "effective": effective_from,
                "responsible": responsible,
                "status": status,
                "prepayment_minutes": prepayment_minutes,
                "refund_minutes": refund_minutes,
                "delivery": requires_delivery,
                "checkout": checkout_details_required,
                "refund": refund_details_required,
            },
        )
    return profile


async def issue_fiscal_evidence(h, receipt, kind, *, workspace=A, business=BA):
    token = "test_" + secrets.token_urlsafe(27)
    async with h.migrator.begin() as connection:
        await connection.execute(
            text("""
                INSERT INTO platform.fiscal_receipt_evidence(
                    workspace_id,business_id,receipt_id,kind,evidence_digest,verified_at
                ) VALUES (:workspace,:business,:receipt,:kind,:digest,clock_timestamp())
            """),
            {
                "workspace": workspace,
                "business": business,
                "receipt": receipt,
                "kind": kind,
                "digest": hashlib.sha256(token.encode("ascii")).hexdigest(),
            },
        )
    return token
