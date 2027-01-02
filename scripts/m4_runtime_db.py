"""C3-M4.3-RUNTIME-INTEGRATION-R11: separate owned PG18 application carrier."""

import asyncio
import contextlib
import functools
import hashlib
import inspect
import json
import os
import platform
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import NamedTuple
from uuid import UUID

# C0's exact M5.3A assignment; historical task routes remain unchanged.
M5_INTAKE_BASE = "220606193208a1ef082732e4dfcdf1f2ffbea857"
M5_INTAKE_TREE = "d15f9a75346ab881449010745cbe0216081b78cf"
M5_INTAKE_ASSIGNMENT = "c0b0800341ff6cf7b6d79a5012696f47ea717f64"
M5_INTAKE_ASSIGNMENT_TREE = "45c858d34d4098384b5f9e393af48e40e80b568e"
M5_INTAKE_SCOPE_AMENDMENT = "2c4baae377abd65bc3c807b265f123c23f3e818d"
M5_INTAKE_SCOPE_AMENDMENT_TREE = "196dc2c89f4ad8bdcb8b6bac44178a91b20412b3"
M5_INTAKE_SCOPE_AMENDMENT_PARENT = "5ccd2f84ab3eb036ac602240b3eda7924aa818a9"
M5_INTAKE_BRANCH = "c1/m5-3a-intake-duration-r1"
M5_INTAKE_C0_DOCS = {
    "AGENTS.md",
    "README.md",
    "docs/TASK_REGISTER.md",
    "docs/decisions/IMPL-005-m5-pilot-knowledge.md",
}
M5_INTAKE_PATHS = {
    "tests/test_auth_contract.py",
    "AGENTS.md",
    "README.md",
    "backend/src/asm/ai/agent.py",
    "backend/src/asm/ai/context.py",
    "backend/src/asm/ai/contracts.py",
    "backend/src/asm/ai/database.py",
    "backend/src/asm/ai/fake.py",
    "backend/src/asm/ai/gateway.py",
    "backend/src/asm/ai/intake.py",
    "backend/src/asm/ai/knowledge.py",
    "backend/src/asm/ai/portfolio.py",
    "backend/src/asm/ai/portfolio_delivery.py",
    "backend/src/asm/ai/prompts/conversation_v7.txt",
    "backend/src/asm/ai/provider_runtime.py",
    "backend/src/asm/ai/runtime.py",
    "backend/src/asm/ai/runtime_contracts.py",
    "backend/src/asm/ai/runtime_settings.py",
    "backend/src/asm/ai/schemas/conversation_result_v3.json",
    "backend/src/asm/ai/settings.py",
    "backend/src/asm/billing/models.py",
    "backend/src/asm/configuration/errors.py",
    "backend/src/asm/configuration/http.py",
    "backend/src/asm/configuration/models.py",
    "backend/src/asm/configuration/permissions.py",
    "backend/src/asm/configuration/repository.py",
    "backend/src/asm/configuration/service.py",
    "backend/src/asm/configuration/validation.py",
    "backend/src/asm/conversations/escalation_http.py",
    "backend/src/asm/conversations/escalation_http_models.py",
    "backend/src/asm/conversations/escalations.py",
    "backend/src/asm/conversations/guards.py",
    "backend/src/asm/conversations/http_models.py",
    "backend/src/asm/conversations/material.py",
    "backend/src/asm/conversations/turns.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/intake/__init__.py",
    "backend/src/asm/intake/duration_cases.py",
    "backend/src/asm/intake/errors.py",
    "backend/src/asm/intake/http.py",
    "backend/src/asm/intake/models.py",
    "backend/src/asm/intake/projection.py",
    "backend/src/asm/intake/repository.py",
    "backend/src/asm/intake/service.py",
    "backend/src/asm/intake/templates.py",
    "backend/src/asm/intake/validation.py",
    "backend/src/asm/messaging/database.py",
    "backend/src/asm/messaging/errors.py",
    "backend/src/asm/messaging/http.py",
    "backend/src/asm/messaging/http_models.py",
    "backend/src/asm/messaging/http_service.py",
    "backend/src/asm/messaging/models.py",
    "backend/src/asm/messaging/results.py",
    "backend/src/asm/messaging/worker.py",
    "backend/src/asm/portfolio/errors.py",
    "backend/src/asm/portfolio/http.py",
    "backend/src/asm/portfolio/models.py",
    "backend/src/asm/portfolio/repository.py",
    "backend/src/asm/portfolio/service.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "docs/TASK_REGISTER.md",
    "docs/decisions/IMPL-005-m5-pilot-knowledge.md",
    "docs/tasks/M5_HANDOFF.md",
    "frontend/e2e/intake-duration.spec.ts",
    "frontend/e2e/messaging.spec.ts",
    "frontend/e2e/portfolio-delivery.spec.ts",
    "frontend/e2e/portfolio.spec.ts",
    "frontend/src/App.test.tsx",
    "frontend/src/App.tsx",
    "frontend/src/ConfigurationPanel.test.tsx",
    "frontend/src/ConfigurationPanel.tsx",
    "frontend/src/DurationCasesPanel.test.tsx",
    "frontend/src/DurationCasesPanel.tsx",
    "frontend/src/EscalationsPanel.test.tsx",
    "frontend/src/EscalationsPanel.tsx",
    "frontend/src/IntakePanel.test.tsx",
    "frontend/src/IntakePanel.tsx",
    "frontend/src/MessagingPanel.test.tsx",
    "frontend/src/MessagingPanel.tsx",
    "frontend/src/PortfolioPanel.test.tsx",
    "frontend/src/PortfolioPanel.tsx",
    "frontend/src/configuration-api.test.ts",
    "frontend/src/configuration-api.ts",
    "frontend/src/configuration-fixtures.test-helper.ts",
    "frontend/src/escalation-api.test.ts",
    "frontend/src/escalation-api.ts",
    "frontend/src/escalation-fixtures.test-helper.ts",
    "frontend/src/intake-api.test.ts",
    "frontend/src/intake-api.ts",
    "frontend/src/intake-fixtures.test-helper.ts",
    "frontend/src/messaging-api.test.ts",
    "frontend/src/messaging-api.ts",
    "frontend/src/messaging-fixtures.test-helper.ts",
    "frontend/src/portfolio-api.test.ts",
    "frontend/src/portfolio-api.ts",
    "frontend/src/portfolio-fixtures.test-helper.ts",
    "frontend/src/style.css",
    "migrations/versions/0023_intake_duration.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/fixtures/businesses.v1.json",
    "tests/generic_pg_schema.py",
    "tests/m5_configuration_fixtures.py",
    "tests/m5_intake_fixtures.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_delivery_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations.py",
    "tests/test_m3_2_escalations_api_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m3_2_escalations_postgres.py",
    "tests/test_m4_agent.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_gateway.py",
    "tests/test_m4_gateway_failures.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_database.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration.py",
    "tests/test_m5_configuration_api_postgres.py",
    "tests/test_m5_configuration_migrations.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_duration_cases.py",
    "tests/test_m5_duration_cases_postgres.py",
    "tests/test_m5_intake.py",
    "tests/test_m5_intake_api_postgres.py",
    "tests/test_m5_intake_migrations.py",
    "tests/test_m5_intake_postgres.py",
    "tests/test_m5_intake_runtime.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_auth_boundary.py",
    "tests/test_m5_portfolio_context.py",
    "tests/test_m5_portfolio_delivery.py",
    "tests/test_m5_portfolio_delivery_migrations.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m5_portfolio_migrations.py",
    "tests/test_m5_portfolio_runtime.py",
    "tests/test_m5_portfolio_runtime_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_migration.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}

# C0's prepared M5.3B branch and the complete write set from its assignment.
M5_V7_FIX_BASE = "c0641147fb9bf703afb69ecd6a7ce6bb6e7c5cba"
M5_V7_FIX_TREE = "11c987fb12e4f88d27da3737911c468d520269b8"
M5_V7_FIX_ASSIGNMENT = "ba80e2500e56f45059c89eda0127362ffbfe1464"
M5_V7_FIX_ASSIGNMENT_TREE = "930c174f98015a1a706e033a8ea7b416b72acaf1"
M5_V7_FIX_BRANCH = "c1/m5-3b-v7-fixes-r1"
M5_V7_FIX_DOCS = M5_INTAKE_C0_DOCS | {"docs/tasks/M5_HANDOFF.md"}
M5_V7_FIX_PATHS = M5_V7_FIX_DOCS | {
    "backend/src/asm/ai/agent.py",
    "backend/src/asm/ai/context.py",
    "backend/src/asm/ai/contracts.py",
    "backend/src/asm/ai/database.py",
    "backend/src/asm/ai/intake.py",
    "backend/src/asm/ai/portfolio.py",
    "backend/src/asm/ai/portfolio_delivery.py",
    "backend/src/asm/ai/runtime.py",
    "backend/src/asm/ai/runtime_contracts.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/intake/models.py",
    "backend/src/asm/intake/projection.py",
    "backend/src/asm/intake/repository.py",
    "backend/src/asm/intake/service.py",
    "backend/src/asm/intake/templates.py",
    "backend/src/asm/intake/validation.py",
    "backend/src/asm/telegram/provisioning.py",
    "frontend/e2e/configuration.spec.ts",
    "frontend/e2e/intake-duration.spec.ts",
    "migrations/versions/0024_intake_v7_repair.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_intake_fixtures.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_delivery_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake.py",
    "tests/test_m5_intake_api_postgres.py",
    "tests/test_m5_intake_migrations.py",
    "tests/test_m5_intake_postgres.py",
    "tests/test_m5_intake_runtime.py",
    "tests/test_m5_intake_v7_integration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}

BASE = "6851b8f1c12b50cf0051353f29a41cf89c94a280"
BASE_TREE = "ffed6f5c7560d080baa672d50850c56eba4060ba"
BRANCH = "c3/m4-precommit-rights-r1"
TARGETED_BRANCH = "c3/m4-3-runtime-targeted-run-r10"
# C0-approved planning PR45; no M5 application or migration changes are admitted.
M5_PLAN_BASE = "c9d42878ebfaf6def59d24cf7f95b1f74646eb83"
M5_PLAN_TREE = "19c7a2fe16ab40c88b71980b44d16e6582d2aa92"
M5_PLAN_BRANCH = "c0/m5-pilot-plan-20261112"
M5_PLAN_PATHS = {
    "AGENTS.md",
    "README.md",
    "docs/TASK_REGISTER.md",
    "docs/tasks/M4_HANDOFF.md",
    "docs/tasks/M5_HANDOFF.md",
    "docs/decisions/IMPL-005-m5-pilot-knowledge.md",
    "docs/runbooks/M4_RUNTIME_PILOT.md",
    "scripts/m4_runtime_db.py",
    "tests/test_m4_runtime_db_runner.py",
}


class PlanningSource(NamedTuple):
    prefix: str
    pr: int
    branch: str
    base: str
    base_tree: str
    initial: str
    revision: str
    review_paths: frozenset[str]
    inherited_paths: frozenset[str]

    @property
    def candidate_key(self):
        return self.prefix.lower() + "_candidate"

    @property
    def paths(self):
        return self.review_paths | self.inherited_paths


# The pinned initial commit includes the previous milestone's handoff. Only
# review_paths may change between that plan and the candidate being merged.
M6_PLAN = PlanningSource(
    prefix="M6_PLAN",
    pr=55,
    branch="c0/m6-pilot-plan-20261119",
    base="aee17b90ca2283688904da0d07992d9504f4dc33",
    base_tree="cf2710c69fdd3823ed0a8b12b89d139b509ea13f",
    initial="65471bc23ec4ceb69fa603237d0b2a4b51dc271c",
    revision="0024",
    review_paths=frozenset(
        {
            "docs/TASK_REGISTER.md",
            "docs/tasks/M6_HANDOFF.md",
            "docs/decisions/IMPL-006-m6-pilot-agreement.md",
            "scripts/m4_runtime_db.py",
            "tests/test_m4_runtime_db_runner.py",
        }
    ),
    inherited_paths=frozenset(
        {
            "AGENTS.md",
            "README.md",
            "docs/tasks/M5_HANDOFF.md",
            "docs/decisions/IMPL-005-m5-pilot-knowledge.md",
        }
    ),
)
M7_PLAN = PlanningSource(
    prefix="M7_PLAN",
    pr=64,
    branch="c0/m7-pilot-plan-20261124",
    base="6fdd7d8347e8f8970c2a406dfb7a0e24bc588cf7",
    base_tree="169c8928c206f01e2892a6e02172dbeb8aad8147",
    initial="6aee5e8b0d1660ac494444b57b09c9df4e3fb568",
    revision="0031",
    review_paths=frozenset(
        {
            "AGENTS.md",
            "README.md",
            "docs/TASK_REGISTER.md",
            "docs/tasks/M7_HANDOFF.md",
            "docs/decisions/IMPL-007-m7-pilot-scheduling.md",
            ".github/workflows/ci.yml",
            "scripts/m4_runtime_db.py",
            "scripts/native_context_db_catalog.py",
            "scripts/test_browser.sh",
            "tests/test_m4_runtime_db_runner.py",
            "tests/test_native_context_db_runner.py",
        }
    ),
    inherited_paths=frozenset(
        {
            "docs/tasks/M6_HANDOFF.md",
            "docs/decisions/IMPL-006-m6-pilot-agreement.md",
        }
    ),
)
M8_PLAN = PlanningSource(
    prefix="M8_PLAN",
    pr=72,
    branch="c0/m8-pilot-plan-20261127",
    base="c698025b866746455b5873575431f12315a28ec2",
    base_tree="d89a0297f9e89cb575cdbd666a8845d77c6f1515",
    initial="d9bb3b83d791b03425c4db4c2515579bdc0b75ea",
    revision="0037",
    review_paths=frozenset(
        {
            "AGENTS.md",
            "README.md",
            "docs/TASK_REGISTER.md",
            "docs/tasks/M8_HANDOFF.md",
            "docs/decisions/IMPL-008-m8-pilot-payments.md",
            "scripts/m4_runtime_db.py",
            "tests/test_m4_runtime_db_runner.py",
        }
    ),
    inherited_paths=frozenset(
        {
            "docs/tasks/M7_HANDOFF.md",
            "docs/decisions/IMPL-007-m7-pilot-scheduling.md",
        }
    ),
)
# This post-merge repair keeps schema 0042. The pinned commit changes one test fixture.
M8_REFUND_CI = PlanningSource(
    prefix="M8_REFUND_CI",
    pr=78,
    branch="c0/m8-2c-foundation",
    base="99dd12f7b636f2b83eac0dbc673776c4d61f8187",
    base_tree="f5e325e59b2e7b9089a39d761079501f688d9d8f",
    initial="aac1c17f11bcf933b093418ac84252a14bdb3ce5",
    revision="0042",
    review_paths=frozenset({"scripts/m4_runtime_db.py", "tests/test_m4_runtime_db_runner.py"}),
    inherited_paths=frozenset({"tests/test_m8_refund_postgres.py"}),
)
# M8's accepted closeout pins the inherited C8 evidence (#81 stays open).
M9_PLAN = PlanningSource(
    prefix="M9_PLAN",
    pr=82,
    branch="c0/m9-pilot-plan-20261203",
    base="611494a7617bc347469afa89e471ccdbb7800d77",
    base_tree="cd894eb75226a8270681d3d46f9a0694986bb9cf",
    initial="5144631a671af0f05d8809572954b72e78f366fd",
    revision="0044",
    review_paths=frozenset(
        {
            "AGENTS.md",
            "README.md",
            "docs/TASK_REGISTER.md",
            "docs/tasks/M9_HANDOFF.md",
            "docs/decisions/IMPL-009-m9-pilot-reminders.md",
            "scripts/m4_runtime_db.py",
            "tests/test_m4_runtime_db_runner.py",
        }
    ),
    inherited_paths=frozenset(
        {
            "docs/tasks/M8_HANDOFF.md",
            "docs/tasks/M8_4B_ACCEPTANCE.md",
            "docs/decisions/IMPL-008-m8-pilot-payments.md",
        }
    ),
)
# The pinned closeout preserves the M9 acceptance record; this PR stays on schema 0050.
M10_PLAN = PlanningSource(
    prefix="M10_PLAN",
    pr=90,
    branch="c0/m10-pilot-plan-20261207",
    base="b903cab26459ef41d76f0ced7f12e08e49b275ef",
    base_tree="057502dc051c98154ed088b9c36a9f997a4796d5",
    initial="ab0636fddff7329571b69347423fe817b8ec53d6",
    revision="0050",
    review_paths=frozenset(
        {
            "AGENTS.md",
            "README.md",
            "docs/TASK_REGISTER.md",
            "docs/tasks/M10_HANDOFF.md",
            "docs/decisions/IMPL-010-m10-pilot-consoles.md",
            "scripts/m4_runtime_db.py",
            "tests/test_m4_runtime_db_runner.py",
        }
    ),
    inherited_paths=frozenset(
        {
            "docs/tasks/M9_HANDOFF.md",
            "docs/tasks/M9_3_ACCEPTANCE.md",
            "docs/decisions/IMPL-009-m9-pilot-reminders.md",
        }
    ),
)
# Pin the M10 closeout, original plan and one E03 test repair. None of the
# inherited evidence or the repaired fixture may change during plan review.
M11_PLAN = PlanningSource(
    prefix="M11_PLAN",
    pr=97,
    branch="c0/m11-pilot-plan-20261211",
    base="5c60f1a16f3316c0ca7b0bd2a99f9d9e46c71eee",
    base_tree="1ecb3df140b117b83faa9a973e2fb3d6d2055b3d",
    initial="cf675c5564b40dfab58af9cac22019d54ff840b0",
    revision="0055",
    review_paths=frozenset(
        {
            "AGENTS.md",
            "README.md",
            "docs/TASK_REGISTER.md",
            "docs/tasks/M11_HANDOFF.md",
            "docs/decisions/IMPL-011-m11-integration-freeze.md",
            "scripts/m4_runtime_db.py",
            "tests/test_m4_runtime_db_runner.py",
        }
    ),
    inherited_paths=frozenset(
        {
            "docs/tasks/M10_HANDOFF.md",
            "docs/tasks/M10_3_ACCEPTANCE.md",
            "docs/decisions/IMPL-010-m10-pilot-consoles.md",
            "tests/test_telegram_egress_postgres.py",
        }
    ),
)
PLANNING_SOURCES = (M6_PLAN, M7_PLAN, M8_PLAN, M8_REFUND_CI, M9_PLAN, M10_PLAN, M11_PLAN)

# M7.1A handoff scope on the accepted M7.0 base. Historical lanes stay closed.
M7_SCHEDULING_BASE = "ac30da7897cbf088cd8c9fb9262a52d67a278582"
M7_SCHEDULING_TREE = "a6d1536ed6974e994a59b4fd790eb4dd85de481e"
M7_SCHEDULING_ASSIGNMENT = "653f7259c283dec7fd028023433870ffeb1bdf1c"
M7_SCHEDULING_ASSIGNMENT_TREE = "7b9385bd5ecdf1d97f606f1743ae5584c230eea9"
M7_SCHEDULING_BRANCH = "c1/m7-1a-session-availability"
M7_SCHEDULING_DOCS = {"AGENTS.md", "docs/TASK_REGISTER.md", "docs/tasks/M7_HANDOFF.md"}
M7_SCHEDULING_MIGRATION = "migrations/versions/0032_scheduling_availability.py"
M7_SCHEDULING_IMPLEMENTATION_PATHS = {
    M7_SCHEDULING_MIGRATION,
    "backend/src/asm/foundation.py",
    "backend/src/asm/scheduling/__init__.py",
    "backend/src/asm/scheduling/availability.py",
    "backend/src/asm/scheduling/http.py",
    "backend/src/asm/scheduling/models.py",
    "backend/src/asm/scheduling/repository.py",
    "backend/src/asm/scheduling/service.py",
    "backend/src/asm/service_requests/errors.py",
    "backend/src/asm/service_requests/repository.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "frontend/e2e/intake-duration.spec.ts",
    "frontend/e2e/scheduling-availability.spec.ts",
    "frontend/src/IntakePanel.test.tsx",
    "frontend/src/IntakePanel.tsx",
    "frontend/src/QuotePanel.test.tsx",
    "frontend/src/QuotePanel.tsx",
    "frontend/src/SchedulingAvailability.test.tsx",
    "frontend/src/SchedulingAvailability.tsx",
    "frontend/src/intake-fixtures.test-helper.ts",
    "frontend/src/scheduling-api.test.ts",
    "frontend/src/scheduling-api.ts",
    "frontend/src/style.css",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_migrations.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_owner_decisions_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_calculation.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_schema.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}

# Exact M7.1B assignment from the accepted M7.1A merge.
M7_HOLDS_BASE = "0574c8c033d6508341fb34cbdc2c572c7de91633"
M7_HOLDS_TREE = "831defe72edb756f05554d5a415b98c1b92cb3a5"
M7_HOLDS_ASSIGNMENT = "08141719225cdde1ae5ba95e3b502246480390c3"
M7_HOLDS_ASSIGNMENT_TREE = "8d766375077192166673ec79fb35900f832dfa9c"
M7_HOLDS_BRANCH = "c2/m7-1b-offer-hold-allocation"
M7_HOLDS_DOCS = M7_SCHEDULING_DOCS
M7_HOLDS_MIGRATION = "migrations/versions/0033_scheduling_holds.py"
M7_HOLDS_IMPLEMENTATION_PATHS = {
    M7_HOLDS_MIGRATION,
    "backend/src/asm/foundation.py",
    "backend/src/asm/service_requests/errors.py",
    "backend/src/asm/service_requests/repository.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_migrations.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_owner_decisions_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}
M7_APPOINTMENTS_BASE = "daf0e97920ff73cde9c3b5f137c26761cf246fe1"
M7_APPOINTMENTS_TREE = "8f1c2a7a2e69075a7170d15dcceb973be271fc23"
M7_APPOINTMENTS_ASSIGNMENT = "5df8c4e391eea636ab495ccb7e4b05dc5bc17e26"
M7_APPOINTMENTS_ASSIGNMENT_TREE = "e1dee0af8a59e0c8456defae0365bb11bee5553e"
M7_APPOINTMENTS_BRANCH = "c1/m7-2a-hold-to-appointment"
M7_APPOINTMENTS_DOCS = M7_SCHEDULING_DOCS
M7_APPOINTMENTS_MIGRATION = "migrations/versions/0034_scheduling_appointments.py"
M7_APPOINTMENTS_IMPLEMENTATION_PATHS = (M7_HOLDS_IMPLEMENTATION_PATHS - {M7_HOLDS_MIGRATION}) | {
    M7_APPOINTMENTS_MIGRATION,
    "frontend/e2e/intake-duration.spec.ts",
    "frontend/e2e/scheduling-booking.spec.ts",
    "frontend/src/IntakePanel.test.tsx",
    "frontend/src/IntakePanel.tsx",
    "frontend/src/QuotePanel.test.tsx",
    "frontend/src/QuotePanel.tsx",
    "frontend/src/SchedulingAvailability.test.tsx",
    "frontend/src/SchedulingAvailability.tsx",
    "frontend/src/SessionBooking.test.tsx",
    "frontend/src/SessionBooking.tsx",
    "frontend/src/intake-api.test.ts",
    "frontend/src/intake-api.ts",
    "frontend/src/intake-fixtures.test-helper.ts",
    "frontend/src/scheduling-api.test.ts",
    "frontend/src/scheduling-api.ts",
    "frontend/src/style.css",
    "scripts/m5_intake_fixture.py",
}
M7_RESCHEDULE_BASE = "eb8d43e038fc5935a19771193c35ce275d517fac"
M7_RESCHEDULE_TREE = "e74210828ac3d9d6f83b79dfb2d49ba30930c4ac"
M7_RESCHEDULE_ASSIGNMENT = "15a222983e6f97b995be16b33a156d4c504f47c8"
M7_RESCHEDULE_ASSIGNMENT_TREE = "fd6f4a73e98e0f6b359fe68693e0905b03a363f7"
M7_RESCHEDULE_BRANCH = "c1/m7-2b-reschedule-cancel"
M7_RESCHEDULE_DOCS = M7_SCHEDULING_DOCS
M7_RESCHEDULE_MIGRATION = "migrations/versions/0035_scheduling_reschedule_cancel.py"
M7_RESCHEDULE_IMPLEMENTATION_PATHS = {
    M7_RESCHEDULE_MIGRATION,
    "backend/src/asm/foundation.py",
    "backend/src/asm/service_requests/errors.py",
    "backend/src/asm/service_requests/repository.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "frontend/e2e/intake-duration.spec.ts",
    "frontend/e2e/scheduling-booking.spec.ts",
    "frontend/src/SessionBooking.test.tsx",
    "frontend/src/SessionBooking.tsx",
    "frontend/src/intake-fixtures.test-helper.ts",
    "frontend/src/scheduling-api.test.ts",
    "frontend/src/scheduling-api.ts",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/test_auth_contract.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m6_owner_decisions_postgres.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_migrations.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}
# M7.3A begins at the accepted M7.2B merge and the exact C0 assignment.
M7_OWNER_DAY_BASE = "bfb831c3132b2af79d2970f2ffe16b7beedc0857"
M7_OWNER_DAY_TREE = "521c02ef03ac68f3d7870e6b30a6314d2061831d"
M7_OWNER_DAY_ASSIGNMENT = "066bc3010685e3b1fcae6a2933a3639ebe5aecec"
M7_OWNER_DAY_ASSIGNMENT_TREE = "af22d6ab9654d41e5ae17614ee71b26769a78d8b"
M7_OWNER_DAY_BRANCH = "c5/m7-3a-owner-calendar"
M7_OWNER_DAY_DOCS = M7_SCHEDULING_DOCS
M7_OWNER_DAY_MIGRATION = "migrations/versions/0036_scheduling_owner_day.py"
M7_OWNER_DAY_IMPLEMENTATION_PATHS = {
    M7_OWNER_DAY_MIGRATION,
    "backend/src/asm/foundation.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "frontend/e2e/intake-duration.spec.ts",
    "frontend/e2e/scheduling-day.spec.ts",
    "frontend/src/App.tsx",
    "frontend/src/IntakePanel.tsx",
    "frontend/src/OwnerCalendar.test.tsx",
    "frontend/src/OwnerCalendar.tsx",
    "frontend/src/OwnerCalendarActions.tsx",
    "frontend/src/OwnerCalendarWork.tsx",
    "frontend/src/QuotePanel.tsx",
    "frontend/src/SchedulingAvailability.tsx",
    "frontend/src/SessionBooking.tsx",
    "frontend/src/owner-calendar-api.test.ts",
    "frontend/src/owner-calendar-api.ts",
    "frontend/src/scheduling-api.ts",
    "frontend/src/style.css",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_browser.sh",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_migrations.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}
# M7.3B inherits the exact three-file C0 assignment on the verified M7.3A tree.
M7_SCHEDULING_INTENTS_BASE = "fa12eb8e10b92607ceba9d9b71d86f0f74a7ced7"
M7_SCHEDULING_INTENTS_TREE = "48047c951acde749da5f80e342c6e003f6770e42"
M7_SCHEDULING_INTENTS_ASSIGNMENT = "bebcaa2081f5c1eca41aae72e9219e86a6bbd536"
M7_SCHEDULING_INTENTS_ASSIGNMENT_TREE = "b710c20376da3d834cd837f6c106eca50f2e3a1d"
M7_SCHEDULING_INTENTS_BRANCH = "c4/m7-3b-scheduling-intents"
M7_SCHEDULING_INTENTS_DOCS = M7_SCHEDULING_DOCS
M7_SCHEDULING_INTENTS_MIGRATION = "migrations/versions/0037_scheduling_intents.py"
M7_SCHEDULING_INTENTS_PATHS = {
    M7_SCHEDULING_INTENTS_MIGRATION,
    ".github/workflows/ci.yml",
    "backend/src/asm/foundation.py",
    "backend/src/asm/tenancy/database.py",
    "backend/src/asm/telegram/provisioning.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m2_4_browser_worker.py",
    "scripts/m5_intake_fixture.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_browser.sh",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_intake_fixtures.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_migrations.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_agent_intents_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_intents.py",
    "tests/test_m7_scheduling_intents_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}
M7_SCHEDULING_INTENTS_MODULE_PATH = re.compile(
    r"backend/src/asm/(?:ai|service_requests|messaging|conversations|telegram)/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+\.py"
    r"|backend/src/asm/ai/(?:prompts/conversation_v9\.txt|schemas/conversation_result_v5\.json)"
    r"|tests/(?:test_m4_(?:agent|gateway|runtime[A-Za-z0-9_]*)|test_m5_intake[A-Za-z0-9_]*|m5_intake_fixtures)\.py"
)
M7_SCHEDULING_MODULE_PATH = re.compile(
    r"backend/src/asm/scheduling/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+\.py"
    r"|tests/test_m7_scheduling[A-Za-z0-9_]*\.py"
)


# The M7.3C acceptance branch starts on the verified 0037 catalog.
M7_SCHEDULING_ACCEPTANCE_BASE = "60b1162e15f5d31cfa09d4a2976417aa833e82b4"
M7_SCHEDULING_ACCEPTANCE_TREE = "3cd104b3da8199b7a9c845244cbfb163a5e08f2d"
M7_SCHEDULING_ACCEPTANCE_ASSIGNMENT = "432e4985ce5da692b2840866c19316402ad03bae"
M7_SCHEDULING_ACCEPTANCE_ASSIGNMENT_TREE = "546354a6e65181e6a2f481460e880e188feb50b1"
M7_SCHEDULING_ACCEPTANCE_BRANCH = "c8/m7-3c-acceptance"
M7_SCHEDULING_ACCEPTANCE_DOCS = M7_SCHEDULING_DOCS
M7_SCHEDULING_ACCEPTANCE_MIGRATION = None
M7_SCHEDULING_ACCEPTANCE_PATHS = {
    ".github/workflows/ci.yml",
    "docs/tasks/M7_3C_ACCEPTANCE.md",
    "frontend/e2e/intake-duration.spec.ts",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "scripts/native_context_db_catalog.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m7_scheduling_acceptance_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_intents_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_reschedule_api_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_native_context_db_runner.py",
}


# M8.1A starts at the verified M8 plan merge and the exact C0 assignment.
M8_PAYMENT_OBLIGATION_BASE = "5ea3a1dabf108652c8e9f5891ca1719a8617a115"
M8_PAYMENT_OBLIGATION_TREE = "da4e77b39c741e75802203aa2b777807b201e791"
M8_PAYMENT_OBLIGATION_ASSIGNMENT = "eb215b316ef8f5fc4fadb30c7cae80b5390be503"
M8_PAYMENT_OBLIGATION_ASSIGNMENT_TREE = "be36c86accedb5087f23317a04c7e33e353efddd"
M8_PAYMENT_OBLIGATION_BRANCH = "c7/m8-1a-payment-obligation"
M8_PAYMENT_OBLIGATION_DOCS = {"AGENTS.md", "docs/TASK_REGISTER.md", "docs/tasks/M8_HANDOFF.md"}
M8_PAYMENT_OBLIGATION_MIGRATION = "migrations/versions/0038_payment_obligations.py"
M8_PAYMENT_OBLIGATION_PATHS = {
    "backend/src/asm/client_payments/__init__.py",
    "backend/src/asm/client_payments/http.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/service_requests/quotes.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "frontend/e2e/intake-duration.spec.ts",
    "frontend/src/PaymentObligation.tsx",
    "frontend/src/QuotePanel.tsx",
    "frontend/src/SessionBooking.tsx",
    "frontend/src/client-payments-api.ts",
    "frontend/src/intake-api.ts",
    "frontend/src/scheduling-api.ts",
    "migrations/versions/0038_payment_obligations.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_browser.sh",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/m8_payment_obligation_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_migrations.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_owner_decisions_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_quote_delivery_postgres.py",
    "tests/test_m6_quote_terms.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_payment_obligation_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


M8_PAYMENT_CHECKOUT_BASE = "e35e99a4df570d47b2af7b99ddf96e2f75eb849f"
M8_PAYMENT_CHECKOUT_TREE = "a89a66d0c56596837b4f04989f2fb451dea235ce"
M8_PAYMENT_CHECKOUT_ASSIGNMENT = "89decdb922c8b52b7e7131ddabed34136cbae357"
M8_PAYMENT_CHECKOUT_ASSIGNMENT_TREE = "ba5401ea6783697f02037aa2eb54c3c432c0e8df"
M8_PAYMENT_CHECKOUT_BRANCH = "c7/m8-1b-hosted-checkout"
M8_PAYMENT_CHECKOUT_DOCS = M8_PAYMENT_OBLIGATION_DOCS
M8_PAYMENT_CHECKOUT_MIGRATION = "migrations/versions/0039_payment_checkout_attempts.py"
M8_PAYMENT_CHECKOUT_PATHS = {
    "backend/src/asm/foundation.py",
    "backend/src/asm/service_requests/agent.py",
    "backend/src/asm/telegram/adapter.py",
    "backend/src/asm/telegram/client.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "frontend/e2e/intake-duration.spec.ts",
    "frontend/e2e/payment-checkout.spec.ts",
    "frontend/src/App.tsx",
    "frontend/src/PaymentObligation.tsx",
    "frontend/src/PaymentReturn.tsx",
    "frontend/src/SessionBooking.tsx",
    "frontend/src/client-payments-api.ts",
    "migrations/versions/0039_payment_checkout_attempts.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m2_4_browser_worker.py",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "scripts/m8_yookassa_test_shop.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_browser.sh",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/m8_payment_checkout_fixtures.py",
    "tests/m8_payment_obligation_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_migrations.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_owner_decisions_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_payment_obligation_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}
M8_PAYMENT_CHECKOUT_MODULE_PATH = re.compile(
    r"backend/src/asm/(?:client_payments/[a-z_][a-z_0-9]*|"
    r"scheduling/(?:conversation|commands|service|repository|offer_store)|"
    r"messaging/(?:worker|database|results|models|commands|adapter))\.py"
    r"|tests/test_m(?:8_payment_checkout|7_scheduling_intents)[a-z_0-9]*\.py"
    r"|frontend/src/(?:PaymentObligation|PaymentReturn|SessionBooking|App)\.test\.tsx"
    r"|frontend/src/client-payments-api\.test\.ts"
)


M8_PAYMENT_RECONCILIATION_BASE = "9f0529737d5f6924f00c1697af2d0683b26ba586"
M8_PAYMENT_RECONCILIATION_TREE = "b12838d55099a91fb6a096e96b42c98d67ba0c7e"
M8_PAYMENT_RECONCILIATION_ASSIGNMENT = "4938130cc4baf77644e230f7e504b72127671e1e"
M8_PAYMENT_RECONCILIATION_ASSIGNMENT_TREE = "ef89c81d457faec6ec946e137f87fe2e826cbb9f"
M8_PAYMENT_RECONCILIATION_BRANCH = "c7/m8-2a-payment-reconciliation"
M8_PAYMENT_RECONCILIATION_DOCS = M8_PAYMENT_OBLIGATION_DOCS
M8_PAYMENT_RECONCILIATION_MIGRATION = "migrations/versions/0040_payment_reconciliation.py"
M8_PAYMENT_RECONCILIATION_PATHS = {
    "backend/src/asm/foundation.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "frontend/e2e/intake-duration.spec.ts",
    "frontend/e2e/payment-reconciliation.spec.ts",
    "frontend/src/App.test.tsx",
    "frontend/src/App.tsx",
    "frontend/src/PaymentObligation.test.tsx",
    "frontend/src/PaymentObligation.tsx",
    "frontend/src/PaymentReconciliationReview.tsx",
    "frontend/src/client-payments-api.test.ts",
    "frontend/src/client-payments-api.ts",
    "migrations/versions/0040_payment_reconciliation.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m2_4_browser_worker.py",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_browser.sh",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/m8_payment_checkout_fixtures.py",
    "tests/m8_payment_obligation_fixtures.py",
    "tests/m8_payment_reconciliation_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_owner_decisions_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_payment_checkout_postgres.py",
    "tests/test_m8_payment_obligation_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}
M8_PAYMENT_RECONCILIATION_MODULE_PATH = re.compile(
    r"backend/src/asm/(?:client_payments/[a-z_][a-z_0-9]*|"
    r"messaging/(?:worker|database|results|models|commands))\.py"
    r"|tests/test_m8_payment_(?:reconciliation|checkout)[a-z_0-9]*\.py"
)


M8_PAID_HOLD_BASE = "4f2fc6d83fffa64d940413c193eec997ca8f6447"
M8_PAID_HOLD_TREE = "d4dbd7b607da35476044c1831c586e73feb36423"
M8_PAID_HOLD_ASSIGNMENT = "fcbc7612d8b7ff4d2b72fcc3dc71c540b762ee5f"
M8_PAID_HOLD_ASSIGNMENT_TREE = "433d5190a034b946d1a89464651733e040b72585"
M8_PAID_HOLD_BRANCH = "c1/m8-2b-paid-hold-confirmation"
M8_PAID_HOLD_DOCS = {"AGENTS.md", "docs/TASK_REGISTER.md", "docs/tasks/M8_HANDOFF.md"}
M8_PAID_HOLD_MIGRATION = "migrations/versions/0041_paid_hold_confirmation.py"
M8_PAID_HOLD_PATHS = {
    M8_PAID_HOLD_MIGRATION,
    "backend/src/asm/foundation.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "frontend/e2e/intake-duration.spec.ts",
    "frontend/e2e/paid-hold-confirmation.spec.ts",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m2_4_browser_worker.py",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_browser.sh",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/m8_paid_hold_fixtures.py",
    "tests/m8_payment_checkout_fixtures.py",
    "tests/m8_payment_obligation_fixtures.py",
    "tests/m8_payment_reconciliation_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_owner_decisions_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_payment_checkout_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}

M8_PAID_HOLD_MODULE_PATH = re.compile(
    r"backend/src/asm/(?:(?:client_payments|scheduling)/[a-z_][a-z_0-9]*|"
    r"messaging/(?:worker|database|models|results|commands)|"
    r"conversations/(?:escalations|escalation_http|escalation_http_models))\.py"
    r"|frontend/src/(?:SessionBooking|PaymentObligation|PaymentReconciliationReview|"
    r"OwnerCalendar|OwnerCalendarWork|EscalationsPanel|App)(?:\.test)?\.tsx"
    r"|frontend/src/(?:client-payments-api|scheduling-api|escalation-api)(?:\.test)?\.ts"
    r"|tests/test_m8_(?:paid_hold|payment_reconciliation)[a-z_0-9]*\.py"
)


M8_MANUAL_PAYMENTS_REFUNDS_BASE = "8626e6ac8f0b37faff04f1fb8ef8a34ae0b65389"
M8_MANUAL_PAYMENTS_REFUNDS_TREE = "146adafa2139d44d4c3c10f955635757a1359feb"
M8_MANUAL_PAYMENTS_REFUNDS_ASSIGNMENT = "a24b4d9d4bca8d19fa2c427173914dbea3344939"
M8_MANUAL_PAYMENTS_REFUNDS_ASSIGNMENT_TREE = "8ab06f6aac44223460bdfe4bab2ff84c212789f1"
M8_MANUAL_PAYMENTS_REFUNDS_BRANCH = "c7/m8-2c-manual-payments-refunds"
M8_MANUAL_PAYMENTS_REFUNDS_DOCS = {"AGENTS.md", "docs/TASK_REGISTER.md", "docs/tasks/M8_HANDOFF.md"}
M8_MANUAL_PAYMENTS_REFUNDS_MIGRATION = "migrations/versions/0042_manual_payments_refunds.py"
M8_MANUAL_PAYMENTS_REFUNDS_PATHS = {
    M8_MANUAL_PAYMENTS_REFUNDS_MIGRATION,
    "backend/src/asm/auth/http.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "frontend/e2e/intake-duration.spec.ts",
    "frontend/e2e/manual-payments-refunds.spec.ts",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m2_4_browser_worker.py",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_browser.sh",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/m8_manual_payment_fixtures.py",
    "tests/m8_paid_hold_fixtures.py",
    "tests/m8_payment_checkout_fixtures.py",
    "tests/m8_payment_obligation_fixtures.py",
    "tests/m8_payment_reconciliation_fixtures.py",
    "tests/m8_refund_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_owner_decisions_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_paid_hold_postgres.py",
    "tests/test_m8_payment_checkout_postgres.py",
    "tests/test_m8_payment_checkout_provider.py",
    "tests/test_m8_payment_obligation_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}
M8_MANUAL_PAYMENTS_REFUNDS_MODULE_PATH = re.compile(
    r"backend/src/asm/(?:client_payments/[a-z_][a-z_0-9]*|"
    r"scheduling/(?:commands|models|repository)|messaging/(?:worker|database|models|commands|results))\.py"
    r"|frontend/src/(?:ManualPayment|PaymentRefund|PaymentObligation|PaymentReconciliationReview|SessionBooking)(?:\.test)?\.tsx"
    r"|frontend/src/client-payments-api(?:\.test)?\.ts"
    r"|tests/test_m8_(?:manual_payment|refund|paid_hold|payment_reconciliation)[a-z_0-9]*\.py"
)


M8_FISCAL_RECEIPTS_BASE = "dda0f88e125a4cfd4b803161b3ff04bb0e6338dc"
M8_FISCAL_RECEIPTS_TREE = "39e9b88e709f556129052e45c21d98961e3a79ec"
M8_FISCAL_RECEIPTS_ASSIGNMENT = "a22f0ba5e846ffa02412e5af7040b667e9b838ef"
M8_FISCAL_RECEIPTS_ASSIGNMENT_TREE = "ceec5d7d9dada53a005370d63648eb0a6a12f6dc"
M8_FISCAL_RECEIPTS_BRANCH = "c7/m8-3-manual-fiscal-receipts"
M8_FISCAL_RECEIPTS_DOCS = {"AGENTS.md", "docs/TASK_REGISTER.md", "docs/tasks/M8_HANDOFF.md"}
M8_FISCAL_RECEIPTS_MIGRATION = "migrations/versions/0043_fiscal_receipt_obligations.py"
M8_FISCAL_RECEIPTS_PATHS = {
    M8_FISCAL_RECEIPTS_MIGRATION,
    # Approved for the billing fixture's transactional reset of receipt references.
    "tests/test_m1_3_c0_acceptance.py",
    "backend/src/asm/auth/http.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "frontend/e2e/fiscal-receipts.spec.ts",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m2_4_browser_worker.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_browser.sh",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_paid_hold_postgres.py",
    "tests/test_m8_payment_checkout_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}
M8_FISCAL_RECEIPTS_MODULE_PATH = re.compile(
    r"backend/src/asm/(?:(?:fiscalization|client_payments)/[a-z_][a-z_0-9]*|"
    r"messaging/(?:worker|database|models|commands|results))\.py"
    r"|frontend/src/(?:App|PaymentObligation|PaymentReconciliationReview|ManualPayment|SessionBooking|FiscalReceipt[A-Za-z0-9]*)(?:\.test)?\.tsx"
    r"|frontend/src/(?:fiscal-receipts-api|client-payments-api)(?:\.test)?\.ts"
    r"|tests/test_m8_(?:fiscal|payment|manual_payment|refund|paid_hold)[a-z_0-9]*\.py"
    r"|tests/m8_(?:fiscal[a-z_0-9]*|payment[a-z_0-9]*|paid_hold|manual_payment|refund)_fixtures\.py"
)

M8_PAYMENT_FISCAL_UI_BASE = "b0bb919b46ad13a410b1184e93f90b9cdc4abe7e"
M8_PAYMENT_FISCAL_UI_TREE = "b8a4915685e4d254f747e00b75e07243f5f5835b"
M8_PAYMENT_FISCAL_UI_ASSIGNMENT = "eaa26a547fb20ee952a0efefaa53d77ce253a23d"
M8_PAYMENT_FISCAL_UI_ASSIGNMENT_TREE = "7bf61560ef1e1d088ab172bff5278efa2d14c9c9"
M8_PAYMENT_FISCAL_UI_BRANCH = "c5/m8-4a-payment-fiscal-ui"
M8_PAYMENT_FISCAL_UI_DOCS = M8_FISCAL_RECEIPTS_DOCS
M8_PAYMENT_FISCAL_UI_MIGRATION = "migrations/versions/0044_payment_review_navigation.py"
M8_PAYMENT_FISCAL_UI_PATHS = {
    M8_PAYMENT_FISCAL_UI_MIGRATION,
    ".github/workflows/ci.yml",
    "AGENTS.md",
    "backend/src/asm/client_payments/http.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/telegram/provisioning.py",
    "contracts/openapi.json",
    "frontend/e2e/fiscal-receipts.spec.ts",
    "frontend/e2e/intake-duration.spec.ts",
    "frontend/src/App.tsx",
    "frontend/src/ManualPayment.tsx",
    "frontend/src/OwnerCalendar.tsx",
    "frontend/src/OwnerCalendarWork.tsx",
    "frontend/src/OwnerWork.tsx",
    "frontend/src/PaymentObligation.tsx",
    "frontend/src/PaymentReconciliationReview.test.tsx",
    "frontend/src/PaymentReconciliationReview.tsx",
    "frontend/src/QuotePanel.tsx",
    "frontend/src/SessionBooking.tsx",
    "frontend/src/client-payments-api.ts",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m2_4_browser_worker.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_browser.sh",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_capability_probe.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_paid_hold_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


# C0's M9.1A assignment and the current-schema test paths on its exact base.
M9_APPOINTMENT_REMINDER_BASE = "cdaf96c5403bbe59309d632a4c3f5c8226e28995"
M9_APPOINTMENT_REMINDER_TREE = "8007178e6d3f007eb52631ecaf4b208ce11d75c8"
M9_APPOINTMENT_REMINDER_ASSIGNMENT = "26c180fdc9d6413f32ae37b8e5638306826adfb9"
M9_APPOINTMENT_REMINDER_ASSIGNMENT_TREE = "cb10fdb2730678f6d62132ba5c2ff5c3128ef019"
M9_APPOINTMENT_REMINDER_BRANCH = "c1/m9-1a-appointment-reminder"
M9_APPOINTMENT_REMINDER_PR = 83
M9_APPOINTMENT_REMINDER_DOCS = {
    "AGENTS.md",
    "README.md",
    "docs/TASK_REGISTER.md",
    "docs/decisions/IMPL-009-m9-pilot-reminders.md",
    "docs/tasks/M9_HANDOFF.md",
}
M9_APPOINTMENT_REMINDER_MIGRATION = "migrations/versions/0045_appointment_reminders.py"
M9_APPOINTMENT_REMINDER_PATHS = {
    M9_APPOINTMENT_REMINDER_MIGRATION,
    "backend/src/asm/conversations/control.py",
    "backend/src/asm/conversations/escalations.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/messaging/adapter.py",
    "backend/src/asm/messaging/commands.py",
    "backend/src/asm/messaging/database.py",
    "backend/src/asm/messaging/errors.py",
    "backend/src/asm/messaging/models.py",
    "backend/src/asm/messaging/policy.py",
    "backend/src/asm/messaging/results.py",
    "backend/src/asm/messaging/worker.py",
    "backend/src/asm/scheduling/commands.py",
    "backend/src/asm/scheduling/conversation.py",
    "backend/src/asm/scheduling/models.py",
    "backend/src/asm/scheduling/reminders.py",
    "backend/src/asm/scheduling/repository.py",
    "backend/src/asm/scheduling/service.py",
    "backend/src/asm/telegram/adapter.py",
    "backend/src/asm/telegram/client.py",
    "backend/src/asm/telegram/provisioning.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/m9_appointment_reminder_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_owner_decisions_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_intents_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


# M9.1B gets its own base, assignment, paths and PR identity.
M9_APPOINTMENT_REMINDER_POLICY_BASE = "7163d8f82b27a1aea3012a89970c5de5b163c3ab"
M9_APPOINTMENT_REMINDER_POLICY_TREE = "27dc55c99617dee2515b968dee200aa7c86f7720"
M9_APPOINTMENT_REMINDER_POLICY_ASSIGNMENT = "75a46441ad9b019c6b81803b62835ad5228e2480"
M9_APPOINTMENT_REMINDER_POLICY_ASSIGNMENT_TREE = "2bc233e63cda24ce3eb8aee2125ff8fd6259b2b6"
M9_APPOINTMENT_REMINDER_POLICY_BRANCH = "c2/m9-1b-appointment-reminder-policy"
M9_APPOINTMENT_REMINDER_POLICY_PR = 84
M9_APPOINTMENT_REMINDER_POLICY_DOCS = M9_APPOINTMENT_REMINDER_DOCS
M9_APPOINTMENT_REMINDER_POLICY_MIGRATION = "migrations/versions/0046_appointment_reminder_policy.py"
M9_APPOINTMENT_REMINDER_POLICY_PATHS = {
    M9_APPOINTMENT_REMINDER_POLICY_MIGRATION,
    "backend/src/asm/foundation.py",
    "backend/src/asm/telegram/provisioning.py",
    *(
        "backend/src/asm/scheduling/" + name + ".py"
        for name in (
            "reminders",
            "commands",
            "models",
            "repository",
            "service",
        )
    ),
    *(
        "backend/src/asm/messaging/" + name + ".py"
        for name in (
            "worker",
            "database",
            "commands",
            "models",
            "results",
            "errors",
            "adapter",
            "policy",
        )
    ),
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/m8_paid_hold_fixtures.py",
    "tests/m9_appointment_reminder_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_api_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_paid_hold_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_m9_appointment_reminder_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


M9_CLIENT_QUESTION_FOLLOWUP_BASE = "0fa6c5db8cd231f7a6334df193c18715ac9f2bed"
M9_CLIENT_QUESTION_FOLLOWUP_TREE = "524641fdcb5f35d89877fafff79030671e060e64"
M9_CLIENT_QUESTION_FOLLOWUP_ASSIGNMENT = "fc5ec55a5bf009ce9ed2d6732d9b38b8fd988008"
M9_CLIENT_QUESTION_FOLLOWUP_ASSIGNMENT_TREE = "80285eee9b76377254a268ff7b64429f1c17b28a"
M9_CLIENT_QUESTION_FOLLOWUP_CLARIFICATION = {
    "sha": "3979d9591a0ed804818927961c9ecc1caf59fb6f",
    "tree": "93678c6af53dbafd7dac14534999371934b9cc6d",
    "parent": M9_CLIENT_QUESTION_FOLLOWUP_ASSIGNMENT,
    "paths": ["docs/tasks/M9_HANDOFF.md"],
}
M9_CLIENT_QUESTION_FOLLOWUP_BRANCH = "c3/m9-2a-client-question-followup"
M9_CLIENT_QUESTION_FOLLOWUP_PR = 85
M9_CLIENT_QUESTION_FOLLOWUP_DOCS = {
    "AGENTS.md",
    "README.md",
    "docs/TASK_REGISTER.md",
    "docs/tasks/M9_HANDOFF.md",
}
M9_CLIENT_QUESTION_FOLLOWUP_MIGRATION = "migrations/versions/0047_client_question_followups.py"
M9_CLIENT_QUESTION_FOLLOWUP_MODULE_PATH = re.compile(
    r"backend/src/asm/(?:"
    r"scheduling/(?:conversation|repository|service|models|http)|"
    r"conversations/(?:turns|control|guards|escalations|escalation_http|escalation_http_models)|"
    r"messaging/(?:worker|database|commands|models|results|errors|adapter|policy|followups|http|http_models|http_service)"
    r")[.]py"
)
M9_CLIENT_QUESTION_FOLLOWUP_UI_PATH = re.compile(
    r"frontend/src/(?:"
    r"(?:App|EscalationsPanel|MessagingPanel|OwnerWork|OwnerCalendar|ReminderTasks)[.](?:tsx|test[.][^/]+)|"
    r"(?:escalation-api|messaging-api|reminder-tasks-api)[.](?:ts|test[.][^/]+)"
    r")"
)
M9_CLIENT_QUESTION_FOLLOWUP_PATHS = {
    "backend/src/asm/foundation.py",
    "backend/src/asm/telegram/provisioning.py",
    "contracts/openapi.json",
    "frontend/e2e/m9-client-question-followup.spec.ts",
    "frontend/src/style.css",
    "migrations/versions/0047_client_question_followups.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m2_4_browser_worker.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/m9_appointment_reminder_fixtures.py",
    "tests/m9_client_question_followup_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m1_3_http_contract.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_intents_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_m9_appointment_reminder_policy_postgres.py",
    "tests/test_m9_appointment_reminder_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


M9_OWNER_DECISION_WAIT_BASE = "b8be105d4ff112430d9792be36fed5216d74b9ee"
M9_OWNER_DECISION_WAIT_TREE = "0355ff7cd1013493979c55e860a86094572f2c2b"
M9_OWNER_DECISION_WAIT_ASSIGNMENT = "e1d61014ad00bc0ef130dfc8a3ef4c065f8bc0ad"
M9_OWNER_DECISION_WAIT_ASSIGNMENT_TREE = "4b97e468c6b1c17ab6f6304520ce9bdd4aa12121"
M9_OWNER_DECISION_WAIT_BRANCH = "c1/m9-2b-owner-decision-wait"
M9_OWNER_DECISION_WAIT_PR = 86
M9_OWNER_DECISION_WAIT_DOCS = {
    "AGENTS.md",
    "README.md",
    "docs/TASK_REGISTER.md",
    "docs/decisions/IMPL-009-m9-pilot-reminders.md",
    "docs/tasks/M9_HANDOFF.md",
}
M9_OWNER_DECISION_WAIT_MIGRATION = "migrations/versions/0048_owner_decision_waits.py"
M9_OWNER_DECISION_WAIT_MODULE_PATH = re.compile(
    r"backend/src/asm/(?:"
    r"service_requests/(?:approvals|owner_waits|repository|http|models|errors)|"
    r"conversations/(?:escalations|escalation_http|escalation_http_models)|"
    r"messaging/(?:worker|database|commands|models|results|errors|owner_waits)"
    r")[.]py"
)
M9_OWNER_DECISION_WAIT_UI_PATH = re.compile(
    r"frontend/src/(?:"
    r"(?:App|EscalationsPanel|OwnerApprovals|IntakePanel|OwnerWork)[.](?:tsx|test[.]tsx?)|"
    r"(?:escalation-api|intake-api)[.](?:ts|test[.]tsx?)"
    r")"
)
M9_OWNER_DECISION_WAIT_PATHS = {
    ".github/workflows/ci.yml",
    "backend/src/asm/foundation.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "frontend/e2e/m9-owner-decision-wait.spec.ts",
    "frontend/src/escalation-fixtures.test-helper.ts",
    "frontend/src/intake-fixtures.test-helper.ts",
    "frontend/src/style.css",
    "migrations/versions/0048_owner_decision_waits.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m2_4_browser_worker.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/m9_client_question_followup_fixtures.py",
    "tests/m9_owner_decision_wait_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m1_3_http_contract.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_owner_decisions_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_m9_appointment_reminder_policy_postgres.py",
    "tests/test_m9_appointment_reminder_postgres.py",
    "tests/test_m9_client_question_followup_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


M9_PAYMENT_HOLD_WARNING_BASE = "7db435c5aa4b05c75e1fee53cb45b697b2638ee7"
M9_PAYMENT_HOLD_WARNING_TREE = "f1768ccbc9f420bc4d3aa4f94a3fdb60ced8dcee"
M9_PAYMENT_HOLD_WARNING_ASSIGNMENT = "8c6d16336e24f973e83e40a7d7195f85566f2642"
M9_PAYMENT_HOLD_WARNING_ASSIGNMENT_TREE = "da78032db3ea2c6c00bfee18ac1d42c2365f1c98"
M9_PAYMENT_HOLD_WARNING_BRANCH = "c1/m9-2c-payment-hold-warning"
M9_PAYMENT_HOLD_WARNING_PR = 87
M9_PAYMENT_HOLD_WARNING_DOCS = {
    "AGENTS.md",
    "README.md",
    "docs/TASK_REGISTER.md",
    "docs/decisions/IMPL-009-m9-pilot-reminders.md",
    "docs/tasks/M9_HANDOFF.md",
}
M9_PAYMENT_HOLD_WARNING_MIGRATION = "migrations/versions/0049_payment_hold_warnings.py"
M9_PAYMENT_HOLD_WARNING_MODULE_PATH = re.compile(
    r"backend/src/asm/(?:"
    r"messaging/(?:worker|database|commands|models|results|errors|policy|hold_warnings|http|http_models|http_service)|"
    r"client_payments/(?:checkout|reconciliation)"
    r")[.]py"
)
M9_PAYMENT_HOLD_WARNING_UI_PATH = re.compile(
    r"frontend/src/(?:"
    r"(?:ReminderTasks|PaymentObligation|App)[.](?:tsx|test[.]tsx?)|"
    r"(?:messaging-api|client-payments-api)[.](?:ts|test[.]tsx?)"
    r")"
)
M9_PAYMENT_HOLD_WARNING_PATHS = {
    "backend/src/asm/foundation.py",
    "backend/src/asm/telegram/client.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "frontend/e2e/m9-payment-hold-warning.spec.ts",
    "frontend/src/messaging-fixtures.test-helper.ts",
    "migrations/versions/0049_payment_hold_warnings.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m2_4_browser_worker.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/m8_paid_hold_fixtures.py",
    "tests/m8_payment_checkout_fixtures.py",
    "tests/m8_payment_obligation_fixtures.py",
    "tests/m9_appointment_reminder_fixtures.py",
    "tests/m9_client_question_followup_fixtures.py",
    "tests/m9_payment_hold_warning_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m1_3_http_contract.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_manual_payment_api_postgres.py",
    "tests/test_m8_paid_hold_postgres.py",
    "tests/test_m8_payment_checkout_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_payment_reconciliation_postgres.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_m9_appointment_reminder_policy_postgres.py",
    "tests/test_m9_appointment_reminder_postgres.py",
    "tests/test_m9_client_question_followup_postgres.py",
    "tests/test_m9_owner_decision_wait_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


M9_SCHEDULING_REMINDER_ROUTE_BASE = "d2171b351c9365220ddd5489ea8ba36de315fbba"
M9_SCHEDULING_REMINDER_ROUTE_TREE = "0600ffec9fc97fd078393068b1f1cb1dcb03c60f"
M9_SCHEDULING_REMINDER_ROUTE_ASSIGNMENT = "46a2f79df545d95d8fa8342ce2ed5ed70cfa9eaa"
M9_SCHEDULING_REMINDER_ROUTE_ASSIGNMENT_TREE = "9dc0b011ad3558c3745a6a73e77da6b3f3db61b0"
M9_SCHEDULING_REMINDER_ROUTE_BRANCH = "c1/m9-3-r1-scheduling-reminder-route"
M9_SCHEDULING_REMINDER_ROUTE_PR = 89
M9_SCHEDULING_REMINDER_ROUTE_DOCS = {
    "AGENTS.md",
    "README.md",
    "docs/TASK_REGISTER.md",
    "docs/decisions/IMPL-009-m9-pilot-reminders.md",
    "docs/tasks/M9_3_ACCEPTANCE.md",
    "docs/tasks/M9_HANDOFF.md",
}
M9_SCHEDULING_REMINDER_ROUTE_MIGRATION = "migrations/versions/0050_scheduling_reminder_routes.py"
M9_SCHEDULING_REMINDER_ROUTE_MODULE_PATH = re.compile(
    r"backend/src/asm/(?:ai/(?:database|intake)|scheduling/conversation|tenancy/database|"
    r"messaging/(?:database|worker|results|http|http_models|http_service))[.]py"
)
M9_SCHEDULING_REMINDER_ROUTE_UI_PATH = re.compile(
    r"frontend/src/(?:ReminderTasks[.](?:tsx|test[.]tsx?)|messaging-api[.](?:ts|test[.]tsx?))"
)
M9_SCHEDULING_REMINDER_ROUTE_PATHS = {
    "backend/src/asm/foundation.py",
    "backend/src/asm/telegram/provisioning.py",
    "contracts/openapi.json",
    "frontend/e2e/m9-3-reminder-route.spec.ts",
    "frontend/src/messaging-fixtures.test-helper.ts",
    "migrations/versions/0050_scheduling_reminder_routes.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m2_4_browser_worker.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/m8_paid_hold_fixtures.py",
    "tests/m8_payment_checkout_fixtures.py",
    "tests/m9_3_reminder_route_fixtures.py",
    "tests/m9_appointment_reminder_fixtures.py",
    "tests/m9_client_question_followup_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_intents_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_m9_appointment_reminder_policy_postgres.py",
    "tests/test_m9_appointment_reminder_postgres.py",
    "tests/test_m9_client_question_followup_postgres.py",
    "tests/test_m9_owner_decision_wait_postgres.py",
    "tests/test_m9_payment_hold_warning_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


M10_OWNER_ATTENTION_BASE = "a12c4392dc1a4daf65f5d0000a02b51e48894ecf"
M10_OWNER_ATTENTION_TREE = "643e6a79e5f34c91e05291e709e9acf879770175"
M10_OWNER_ATTENTION_ASSIGNMENT = "41adfbc256f8417e0652247673b22024bb4413a4"
M10_OWNER_ATTENTION_ASSIGNMENT_TREE = "0bbeb11720edba131be59561bcb47c92107783df"
M10_OWNER_ATTENTION_BRANCH = "c5/m10-1a-owner-attention"
M10_OWNER_ATTENTION_PR = 91
M10_OWNER_ATTENTION_R1_START = "4b33a30e29801919ad65101d57976c7a14306f6b"
M10_OWNER_ATTENTION_R1_START_TREE = "4312e2ad4d4b605849e305990b2a4ffb80c20ecf"
M10_OWNER_ATTENTION_DOCS = {
    "docs/TASK_REGISTER.md",
    "docs/decisions/IMPL-010-m10-pilot-consoles.md",
    "docs/tasks/M10_HANDOFF.md",
}
M10_OWNER_ATTENTION_MIGRATION = "migrations/versions/0051_owner_reminder_task_expiry.py"
M10_OWNER_ATTENTION_PATHS = {
    "backend/src/asm/foundation.py",
    "backend/src/asm/messaging/http.py",
    "backend/src/asm/messaging/http_models.py",
    "backend/src/asm/messaging/http_service.py",
    "backend/src/asm/telegram/provisioning.py",
    "contracts/openapi.json",
    "frontend/src/App.tsx",
    "frontend/src/App.test.tsx",
    "frontend/src/ReminderTasks.tsx",
    "frontend/src/ReminderTasks.test.tsx",
    "frontend/src/PaymentReconciliationReview.tsx",
    "frontend/src/PaymentReconciliationReview.test.tsx",
    "frontend/src/MessagingPanel.tsx",
    "frontend/src/MessagingPanel.test.tsx",
    "frontend/src/messaging-api.ts",
    "frontend/src/messaging-api.test.ts",
    "frontend/e2e/m10-owner-attention.spec.ts",
    M10_OWNER_ATTENTION_MIGRATION,
    "scripts/m4_runtime_db.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m10_owner_reminder_task_expiry_postgres.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_m9_3_reminder_route_browser.py",
    "tests/test_m9_3_reminder_route_postgres.py",
    "tests/test_m9_appointment_reminder_policy_postgres.py",
    "tests/test_m9_appointment_reminder_postgres.py",
    "tests/test_m9_client_question_followup_postgres.py",
    "tests/test_m9_owner_decision_wait_postgres.py",
    "tests/test_m9_payment_hold_warning_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


M10_CLIENT_WORK_NAVIGATION_BASE = "ff5f8a68aaa97314409c75140bb92402717ba36b"
M10_CLIENT_WORK_NAVIGATION_TREE = "6a74c4061f9ca7c5065863c03f1ecc5cf51ff3dd"
M10_CLIENT_WORK_NAVIGATION_ASSIGNMENT = "4f02f167168ebe2d494dbb16ea31fb523391c336"
M10_CLIENT_WORK_NAVIGATION_ASSIGNMENT_TREE = "b55f993df17bf1ed11f307e579d3669044222614"
M10_CLIENT_WORK_NAVIGATION_BRANCH = "c5/m10-1b-client-work-navigation"
M10_CLIENT_WORK_NAVIGATION_PR = 92
M10_CLIENT_WORK_NAVIGATION_DOCS = {
    "README.md",
    "docs/TASK_REGISTER.md",
    "docs/tasks/M10_HANDOFF.md",
}
M10_CLIENT_WORK_NAVIGATION_MIGRATION = None
M10_CLIENT_WORK_NAVIGATION_PATHS = {
    "frontend/e2e/m10-client-work-navigation.spec.ts",
    "frontend/src/App.test.tsx",
    "frontend/src/App.tsx",
    "frontend/src/EscalationsPanel.test.tsx",
    "frontend/src/EscalationsPanel.tsx",
    "frontend/src/FiscalReceiptTasks.tsx",
    "frontend/src/IntakePanel.test.tsx",
    "frontend/src/IntakePanel.tsx",
    "frontend/src/MessagingPanel.tsx",
    "frontend/src/OwnerApprovals.tsx",
    "frontend/src/OwnerCalendar.tsx",
    "frontend/src/OwnerWork.tsx",
    "frontend/src/PaymentReconciliationReview.tsx",
    "frontend/src/QuotePanel.tsx",
    "frontend/src/SessionBooking.tsx",
    "frontend/src/style.css",
    "scripts/m4_runtime_db.py",
    "tests/m10_client_work_navigation_fixtures.py",
    "tests/test_m10_client_work_navigation_browser.py",
    "tests/test_m4_runtime_db_runner.py",
}


M10_OWNER_SETTINGS_OVERVIEW_BASE = "153b064f47174537ecc1b324575d2a988847ef9a"
M10_OWNER_SETTINGS_OVERVIEW_TREE = "1d6b29cf3a86b38717cd5a368b2a65050f4991ba"
M10_OWNER_SETTINGS_OVERVIEW_ASSIGNMENT = "7a9649ba93e31b68883f0f7be06713771781500b"
M10_OWNER_SETTINGS_OVERVIEW_ASSIGNMENT_TREE = "6824af0b0d9091f4adaca7b066ce8f48f9def126"
M10_OWNER_SETTINGS_OVERVIEW_BRANCH = "c5/m10-1c-owner-settings-overview"
M10_OWNER_SETTINGS_OVERVIEW_PR = 93
M10_OWNER_SETTINGS_OVERVIEW_DOCS = {
    "README.md",
    "docs/TASK_REGISTER.md",
    "docs/tasks/M10_HANDOFF.md",
}
M10_OWNER_SETTINGS_OVERVIEW_MIGRATION = "migrations/versions/0052_owner_ai_usage.py"
M10_OWNER_SETTINGS_OVERVIEW_PATHS = {
    M10_OWNER_SETTINGS_OVERVIEW_MIGRATION,
    "backend/src/asm/ai/owner_usage.py",
    "backend/src/asm/ai/owner_usage_http.py",
    "backend/src/asm/billing/http.py",
    "backend/src/asm/billing/repository.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "frontend/e2e/m10-owner-settings-overview.spec.ts",
    "frontend/src/App.tsx",
    "frontend/src/BillingPanel.tsx",
    "frontend/src/ConfigurationPanel.tsx",
    "frontend/src/MessagingPanel.tsx",
    "frontend/src/OwnerSettingsOverview.tsx",
    "frontend/src/PortfolioPanel.tsx",
    "frontend/src/billing-api.ts",
    "frontend/src/messaging-api.ts",
    "frontend/src/owner-settings-api.test.ts",
    "frontend/src/owner-settings-api.ts",
    "frontend/src/style.css",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m10_owner_settings_overview_fixtures.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m10_owner_ai_usage_http.py",
    "tests/test_m10_owner_ai_usage_postgres.py",
    "tests/test_m10_owner_reminder_task_expiry_postgres.py",
    "tests/test_m10_owner_settings_overview_browser.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_m9_3_reminder_route_browser.py",
    "tests/test_m9_3_reminder_route_postgres.py",
    "tests/test_m9_appointment_reminder_policy_postgres.py",
    "tests/test_m9_appointment_reminder_postgres.py",
    "tests/test_m9_client_question_followup_postgres.py",
    "tests/test_m9_owner_decision_wait_postgres.py",
    "tests/test_m9_payment_hold_warning_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


M10_OPS_RECOVERY_BASE = "2e6c2670042696477133bf353209ffe313d0d32a"
M10_OPS_RECOVERY_TREE = "120f93605f16e2d8e65b5caf43475351b5c69c1b"
M10_OPS_RECOVERY_ASSIGNMENT = "fe910ed195a0d1c22f31287ce5706d36683fd4d5"
M10_OPS_RECOVERY_ASSIGNMENT_TREE = "3e88b57d4dade88875e81b2cc0a3ce800e71b391"
M10_OPS_RECOVERY_BRANCH = "c1/m10-2c-ops-recovery"
M10_OPS_RECOVERY_PR = 96
M10_OPS_RECOVERY_DOCS = {"README.md", "docs/TASK_REGISTER.md", "docs/tasks/M10_HANDOFF.md"}
M10_OPS_RECOVERY_MIGRATION = "migrations/versions/0055_platform_ops_recovery.py"
M10_OPS_RECOVERY_PATHS = {
    M10_OPS_RECOVERY_MIGRATION,
    "backend/src/asm/client_payments/reconciliation.py",
    "backend/src/asm/client_payments/yookassa.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/ops/diagnostics.py",
    "backend/src/asm/ops/http.py",
    "backend/src/asm/ops/recovery.py",
    "backend/src/asm/telegram/provisioning.py",
    "contracts/openapi.json",
    "frontend/e2e/m10-ops-recovery.spec.ts",
    "frontend/src/OpsDiagnostics.test.tsx",
    "frontend/src/OpsDiagnostics.tsx",
    "frontend/src/OpsRecovery.tsx",
    "frontend/src/PlatformOps.tsx",
    "frontend/src/ops-api.ts",
    "frontend/src/style.css",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/provision_local_ops.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m10_ops_recovery_fixtures.py",
    "tests/m10_ops_recovery_payment_fixtures.py",
    "tests/m10_platform_ops_fixtures.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m10_ops_diagnostics_postgres.py",
    "tests/test_m10_ops_recovery_browser.py",
    "tests/test_m10_ops_recovery_payment.py",
    "tests/test_m10_ops_recovery_payment_postgres.py",
    "tests/test_m10_ops_recovery_postgres.py",
    "tests/test_m10_ops_recovery_schema_postgres.py",
    "tests/test_m10_owner_ai_usage_postgres.py",
    "tests/test_m10_owner_reminder_task_expiry_postgres.py",
    "tests/test_m10_platform_ops_postgres.py",
    "tests/test_m10_support_access_postgres.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_paid_hold_postgres.py",
    "tests/test_m8_payment_checkout_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_m9_3_reminder_route_browser.py",
    "tests/test_m9_3_reminder_route_postgres.py",
    "tests/test_m9_appointment_reminder_policy_postgres.py",
    "tests/test_m9_appointment_reminder_postgres.py",
    "tests/test_m9_client_question_followup_postgres.py",
    "tests/test_m9_owner_decision_wait_postgres.py",
    "tests/test_m9_payment_hold_warning_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


M10_SUPPORT_ACCESS_BASE = "0bc919871f1102417a3542c34781beadb13f10f3"
M10_SUPPORT_ACCESS_TREE = "d70eec5aeb8d6093cda83b12bc71f906d51e1d2b"
M10_SUPPORT_ACCESS_ASSIGNMENT = "419632dd0c07907ce0f4e8c2720b55f2d2d8a939"
M10_SUPPORT_ACCESS_ASSIGNMENT_TREE = "de23556589e168d4185ba0d8355f38fdf374be0c"
M10_SUPPORT_ACCESS_BRANCH = "c1/m10-2b-support-access-grants"
M10_SUPPORT_ACCESS_PR = 95
M10_SUPPORT_ACCESS_DOCS = {"README.md", "docs/TASK_REGISTER.md", "docs/tasks/M10_HANDOFF.md"}
M10_SUPPORT_ACCESS_MIGRATION = "migrations/versions/0054_support_access_grants.py"
M10_SUPPORT_ACCESS_PATHS = {
    M10_SUPPORT_ACCESS_MIGRATION,
    "backend/src/asm/foundation.py",
    "backend/src/asm/ops/http.py",
    "backend/src/asm/ops/repository.py",
    "backend/src/asm/ops/support_access.py",
    "backend/src/asm/telegram/provisioning.py",
    "contracts/openapi.json",
    "frontend/e2e/m10-support-access.spec.ts",
    "frontend/src/IntakePanel.tsx",
    "frontend/src/OwnerSupportAccess.tsx",
    "frontend/src/PlatformOps.tsx",
    "frontend/src/SupportAccess.tsx",
    "frontend/src/style.css",
    "frontend/src/support-access-api.ts",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m10_platform_ops_fixtures.py",
    "tests/m10_support_access_fixtures.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m10_owner_ai_usage_postgres.py",
    "tests/test_m10_owner_reminder_task_expiry_postgres.py",
    "tests/test_m10_platform_ops_postgres.py",
    "tests/test_m10_support_access_browser.py",
    "tests/test_m10_support_access_postgres.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_m9_3_reminder_route_browser.py",
    "tests/test_m9_3_reminder_route_postgres.py",
    "tests/test_m9_appointment_reminder_policy_postgres.py",
    "tests/test_m9_appointment_reminder_postgres.py",
    "tests/test_m9_client_question_followup_postgres.py",
    "tests/test_m9_owner_decision_wait_postgres.py",
    "tests/test_m9_payment_hold_warning_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}

M10_PLATFORM_OPS_HEALTH_BASE = "a8412716eea3e2355e3026556350e119e1c9a4ed"
M10_PLATFORM_OPS_HEALTH_TREE = "cf70e8ab8c5d3f801201d70b91517eec989c5737"
M10_PLATFORM_OPS_HEALTH_ASSIGNMENT = "5f784d91e5b42e0116adfc8b8ab13ec7b95dd800"
M10_PLATFORM_OPS_HEALTH_ASSIGNMENT_TREE = "4107b213d4e9e923edcc2d4a4589650b8d287db5"
M10_PLATFORM_OPS_HEALTH_BRANCH = "c1/m10-2a-platform-ops-health"
M10_PLATFORM_OPS_HEALTH_PR = 94
M10_PLATFORM_OPS_HEALTH_DOCS = {"README.md", "docs/TASK_REGISTER.md", "docs/tasks/M10_HANDOFF.md"}
M10_PLATFORM_OPS_HEALTH_MIGRATION = "migrations/versions/0053_platform_ops_health.py"
M10_PLATFORM_OPS_HEALTH_PATHS = {
    M10_PLATFORM_OPS_HEALTH_MIGRATION,
    "backend/src/asm/auth/http.py",
    "backend/src/asm/auth/service.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/ops/__init__.py",
    "backend/src/asm/ops/auth.py",
    "backend/src/asm/ops/http.py",
    "backend/src/asm/ops/models.py",
    "backend/src/asm/ops/repository.py",
    "backend/src/asm/ops/service.py",
    "backend/src/asm/telegram/provisioning.py",
    "contracts/openapi.json",
    "frontend/e2e/m10-platform-ops-health.spec.ts",
    "frontend/src/App.test.tsx",
    "frontend/src/App.tsx",
    "frontend/src/PlatformOps.tsx",
    "frontend/src/api.ts",
    "frontend/src/ops-api.ts",
    "frontend/src/style.css",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/provision_local_ops.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m10_platform_ops_fixtures.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m10_owner_ai_usage_postgres.py",
    "tests/test_m10_owner_reminder_task_expiry_postgres.py",
    "tests/test_m10_platform_ops_browser.py",
    "tests/test_m10_platform_ops_postgres.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_m9_3_reminder_route_browser.py",
    "tests/test_m9_3_reminder_route_postgres.py",
    "tests/test_m9_appointment_reminder_policy_postgres.py",
    "tests/test_m9_appointment_reminder_postgres.py",
    "tests/test_m9_client_question_followup_postgres.py",
    "tests/test_m9_owner_decision_wait_postgres.py",
    "tests/test_m9_payment_hold_warning_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


M11_TURN_VISION_PR = 98
M11_TURN_VISION_BASE = "dafdd79f1c2891d846038f980928574ea4062be3"
M11_TURN_VISION_TREE = "e6f7847f942a0c0b8458a7a1223c31395e02a2e2"
M11_TURN_VISION_ASSIGNMENT = "4e4e812cfbda8283d04cf00b41c570127c2d99ed"
M11_TURN_VISION_ASSIGNMENT_TREE = "be8cfc9c3c41bdf66a146142b26b6edd8fb45be4"
M11_TURN_VISION_START = "9231d720d4a54129473d3b20b10f4c63e7eac4dd"
M11_TURN_VISION_START_TREE = "e8d5bdcc7a9bc361edd375152a219f08588065b0"
M11_TURN_VISION_REPRODUCER = "tests/m11_a1.py"
M11_TURN_VISION_C8_COMMIT = "c2484ff732671dda8818265e3a6041f8629e1dc9"
M11_TURN_VISION_C8_BLOB = "bf9eaeccefd7530275e69cc0704ebc51e6400013"
M11_TURN_VISION_BRANCH = "c4/m11-1a-r1-automatic-vision"
M11_TURN_VISION_DOCS = {
    "docs/TASK_REGISTER.md",
    "docs/tasks/M11_HANDOFF.md",
    "docs/tasks/M11_1A_ACCEPTANCE.md",
}
M11_TURN_VISION_MIGRATION = "migrations/versions/0056_turn_vision.py"
M11_TURN_VISION_PATHS = {
    M11_TURN_VISION_MIGRATION,
    M11_TURN_VISION_REPRODUCER,
    "backend/src/asm/ai/database.py",
    "backend/src/asm/ai/runtime.py",
    "backend/src/asm/ai/turn_vision.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/messaging/database.py",
    "backend/src/asm/portfolio/repository.py",
    "backend/src/asm/portfolio/service.py",
    "backend/src/asm/telegram/provisioning.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m10_platform_ops_fixtures.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m10_ops_recovery_schema_postgres.py",
    "tests/test_m10_owner_ai_usage_postgres.py",
    "tests/test_m10_owner_reminder_task_expiry_postgres.py",
    "tests/test_m10_platform_ops_postgres.py",
    "tests/test_m10_support_access_postgres.py",
    "tests/test_m11_turn_vision.py",
    "tests/test_m11_turn_vision_postgres.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_m9_3_reminder_route_browser.py",
    "tests/test_m9_3_reminder_route_postgres.py",
    "tests/test_m9_appointment_reminder_policy_postgres.py",
    "tests/test_m9_appointment_reminder_postgres.py",
    "tests/test_m9_client_question_followup_postgres.py",
    "tests/test_m9_owner_decision_wait_postgres.py",
    "tests/test_m9_payment_hold_warning_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


M11_TELEGRAM_SERVICE_REQUEST_PR = 99
M11_TELEGRAM_SERVICE_REQUEST_BASE = "5ba660ef6d5a43f30ab6cf14e2956c58f24754ed"
M11_TELEGRAM_SERVICE_REQUEST_TREE = "9a957452bb0568d9b62c8f6f32e251c0231c802e"
M11_TELEGRAM_SERVICE_REQUEST_ASSIGNMENT = "61c4921641e930e38edbaf84cec0fa32fbedd82b"
M11_TELEGRAM_SERVICE_REQUEST_ASSIGNMENT_TREE = "81deb75fe65c1d7e8f0f84e02205b369bc53bd80"
M11_TELEGRAM_SERVICE_REQUEST_BRANCH = "c4/m11-1a-r2-telegram-service-request"
M11_TELEGRAM_SERVICE_REQUEST_MIGRATION = "migrations/versions/0057_telegram_service_request.py"
M11_TELEGRAM_SERVICE_REQUEST_BASE_BLOB = "a4a5b4817027c42bd01cb7c07e2f770087cfd75e"
M11_TELEGRAM_SERVICE_REQUEST_DOCS = {
    "docs/TASK_REGISTER.md",
    "docs/tasks/M11_1A_R1_C8_ACCEPTANCE.md",
    "docs/tasks/M11_HANDOFF.md",
}
M11_TELEGRAM_SERVICE_REQUEST_PATHS = {
    "backend/src/asm/ai/database.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/messaging/database.py",
    "backend/src/asm/telegram/provisioning.py",
    "migrations/versions/0057_telegram_service_request.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m10_platform_ops_fixtures.py",
    "tests/m11_a1.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m10_ops_recovery_schema_postgres.py",
    "tests/test_m10_owner_ai_usage_postgres.py",
    "tests/test_m10_owner_reminder_task_expiry_postgres.py",
    "tests/test_m10_platform_ops_postgres.py",
    "tests/test_m10_support_access_postgres.py",
    "tests/test_m11_telegram_service_request.py",
    "tests/test_m11_telegram_service_request_postgres.py",
    "tests/test_m11_turn_vision_postgres.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_m9_3_reminder_route_browser.py",
    "tests/test_m9_3_reminder_route_postgres.py",
    "tests/test_m9_appointment_reminder_policy_postgres.py",
    "tests/test_m9_appointment_reminder_postgres.py",
    "tests/test_m9_client_question_followup_postgres.py",
    "tests/test_m9_owner_decision_wait_postgres.py",
    "tests/test_m9_payment_hold_warning_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


M11_FOUNDATION_BUDGET_PR = 100
M11_FOUNDATION_BUDGET_BASE = "890efd72636179d758611faad218c76cb6790bd7"
M11_FOUNDATION_BUDGET_TREE = "c2c74b71e04e93a6afc1a279476a0acc9c63a374"
M11_FOUNDATION_BUDGET_ASSIGNMENT = "7e32699c8b8be1790864e14f607e701e21be5285"
M11_FOUNDATION_BUDGET_ASSIGNMENT_TREE = "7ea67f26d574f75481290d7f217ca57f0259aca7"
M11_FOUNDATION_BUDGET_BRANCH = "c0/m11-1a-r2-foundation-budget"
M11_FOUNDATION_BUDGET_DOCS = {"docs/TASK_REGISTER.md", "docs/tasks/M11_HANDOFF.md"}
M11_FOUNDATION_BUDGET_MIGRATION = None
M11_FOUNDATION_BUDGET_PATHS = {
    ".github/workflows/ci.yml",
    "scripts/native_context_db_catalog.py",
    "scripts/m4_runtime_db.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_m4_runtime_db_runner.py",
}

M11_ACCEPTED_QUOTE_TURN_PR = 101
M11_ACCEPTED_QUOTE_TURN_BASE = "5da99ddde1c9d84450853268c41f8b407b47add7"
M11_ACCEPTED_QUOTE_TURN_TREE = "1b0dc3266e10c3133316376fbdd744df128c7977"
M11_ACCEPTED_QUOTE_TURN_ASSIGNMENT = "157ed4a5b3d8cfeb99b7ed1053b3c944f22f2692"
M11_ACCEPTED_QUOTE_TURN_ASSIGNMENT_TREE = "f9932fb2e92762bdd493c41a14ded5f787774f50"
M11_ACCEPTED_QUOTE_TURN_BRANCH = "c4/m11-1a-r3-accepted-quote-turn"
M11_ACCEPTED_QUOTE_TURN_MIGRATION = "migrations/versions/0058_accepted_quote_turn.py"
M11_ACCEPTED_QUOTE_TURN_REPRODUCER = "tests/m11_a1.py"
M11_ACCEPTED_QUOTE_TURN_SCHEMA_PIN = (
    b'assert await scalar(h, "SELECT version_num FROM platform.alembic_version") == "0057"\n'
)
M11_ACCEPTED_QUOTE_TURN_DOCS = {
    "docs/TASK_REGISTER.md",
    "docs/tasks/M11_1A_ACCEPTANCE.md",
    "docs/tasks/M11_HANDOFF.md",
    "frontend/e2e/m11-a1.mjs",
    M11_ACCEPTED_QUOTE_TURN_REPRODUCER,
    "tests/m11_a1_fixtures.py",
}
M11_ACCEPTED_QUOTE_TURN_PATHS = {
    M11_ACCEPTED_QUOTE_TURN_MIGRATION,
    M11_ACCEPTED_QUOTE_TURN_REPRODUCER,
    "backend/src/asm/foundation.py",
    "backend/src/asm/messaging/database.py",
    "backend/src/asm/telegram/provisioning.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m10_platform_ops_fixtures.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m10_ops_recovery_schema_postgres.py",
    "tests/test_m10_owner_ai_usage_postgres.py",
    "tests/test_m10_owner_reminder_task_expiry_postgres.py",
    "tests/test_m10_platform_ops_postgres.py",
    "tests/test_m10_support_access_postgres.py",
    "tests/test_m11_accepted_quote_turn.py",
    "tests/test_m11_accepted_quote_turn_postgres.py",
    "tests/test_m11_telegram_service_request_postgres.py",
    "tests/test_m11_turn_vision_postgres.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_m9_3_reminder_route_browser.py",
    "tests/test_m9_3_reminder_route_postgres.py",
    "tests/test_m9_appointment_reminder_policy_postgres.py",
    "tests/test_m9_appointment_reminder_postgres.py",
    "tests/test_m9_client_question_followup_postgres.py",
    "tests/test_m9_owner_decision_wait_postgres.py",
    "tests/test_m9_payment_hold_warning_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


M11_CLIENT_WITHDRAWAL_PR = 102
M11_CLIENT_WITHDRAWAL_BASE = "9cf3f57ee14bf161d5f4bb94e9caf9716e2b1822"
M11_CLIENT_WITHDRAWAL_TREE = "7675fb4cc748ab67da47f3e4a8aa43306bb204fc"
M11_CLIENT_WITHDRAWAL_ASSIGNMENT = "1383e0e6e655ff7d38145ae2f8d37a10fe552bfa"
M11_CLIENT_WITHDRAWAL_ASSIGNMENT_TREE = "6cf11a816449a683b49b7a3fda1ccb71c972e547"
M11_CLIENT_WITHDRAWAL_BRANCH = "c1/m11-1b-r1-client-withdrawal"
M11_CLIENT_WITHDRAWAL_MIGRATION = "migrations/versions/0059_client_request_withdrawal.py"
M11_CLIENT_WITHDRAWAL_SCHEMA_PIN = (
    b'assert await scalar(h, "SELECT version_num FROM platform.alembic_version") == "0058"\n'
)
M11_CLIENT_WITHDRAWAL_SCHEMA_FIXTURES = ("tests/m11_a1.py", "tests/m11_1b_fixtures.py")
M11_CLIENT_WITHDRAWAL_DOCS = {
    "docs/TASK_REGISTER.md",
    "docs/tasks/M11_1A_R3_C8_ACCEPTANCE.md",
    "docs/tasks/M11_1B_ACCEPTANCE.md",
    "docs/tasks/M11_HANDOFF.md",
    "frontend/e2e/m11-1b.mjs",
    "tests/m11_1b.py",
    "tests/m11_1b_fixtures.py",
}
M11_CLIENT_WITHDRAWAL_PATHS = {
    M11_CLIENT_WITHDRAWAL_MIGRATION,
    *M11_CLIENT_WITHDRAWAL_SCHEMA_FIXTURES,
    "backend/src/asm/foundation.py",
    "backend/src/asm/messaging/database.py",
    "backend/src/asm/telegram/provisioning.py",
    "frontend/e2e/m11-1b-withdrawal.mjs",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m11_client_request_withdrawal.py",
    "tests/test_m11_client_request_withdrawal_postgres.py",
} | {
    path
    for path in M11_ACCEPTED_QUOTE_TURN_PATHS
    if path.startswith("tests/") and path != "tests/test_m11_accepted_quote_turn.py"
}

M11_COVER_UP_HANDOFF_PR = 103
M11_COVER_UP_HANDOFF_BASE = "04bb27b9174c0230a4ddf652455380d688ae416c"
M11_COVER_UP_HANDOFF_TREE = "9b10933edc1a48033008813f11b1b1d25b408309"
M11_COVER_UP_HANDOFF_ASSIGNMENT = "39c4ca177321152c1fb73d30d88e715a7cf626a9"
M11_COVER_UP_HANDOFF_ASSIGNMENT_TREE = "ce7b688ca3a7160a6d8d282c7d00a1590ab7a90f"
M11_COVER_UP_HANDOFF_BRANCH = "c4/m11-1b-r4-cover-up-handoff"
M11_COVER_UP_HANDOFF_MIGRATION = "migrations/versions/0060_telegram_cover_up_handoff.py"
M11_COVER_UP_HANDOFF_SCHEMA_FIXTURES = ("tests/m11_a1.py", "tests/m11_1b_fixtures.py")
M11_COVER_UP_HANDOFF_M8 = {"tests/test_m8_fiscal_postgres.py", "tests/test_m8_refund_postgres.py"}
M11_COVER_UP_HANDOFF_DOCS = {
    "docs/TASK_REGISTER.md",
    "docs/tasks/M11_1B_C1_ACCEPTANCE.md",
    "docs/tasks/M11_1B_R3_C8_ACCEPTANCE.md",
    "docs/tasks/M11_HANDOFF.md",
    "frontend/e2e/fiscal-receipts.spec.ts",
    "frontend/e2e/intake-duration.spec.ts",
    "frontend/e2e/m11-1b-c1.mjs",
    "scripts/provision_browser_test.py",
    "tests/m11_1b_c1.py",
    "tests/m11_1b_withdrawal_order.py",
    "tests/m11_1b_withdrawal_revision.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_refund_postgres.py",
}
M11_COVER_UP_HANDOFF_R4 = "4a20a6fa91c680cbb6873efe6144f67a5a17f2ef"
M11_COVER_UP_HANDOFF_R4_TREE = "59cf227da3fcb35b45c31dd0ef1c810e843dc4fb"
M11_COVER_UP_HANDOFF_UI = {
    "frontend/src/App.tsx",
    "frontend/src/App.test.tsx",
    "frontend/src/EscalationsPanel.tsx",
    "frontend/src/EscalationsPanel.test.tsx",
    "frontend/src/MessagingPanel.tsx",
    "frontend/src/MessagingPanel.test.tsx",
}
M11_COVER_UP_HANDOFF_PATHS = {
    *M11_COVER_UP_HANDOFF_UI,
    "backend/src/asm/ai/database.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/messaging/database.py",
    "backend/src/asm/telegram/provisioning.py",
    "migrations/versions/0060_telegram_cover_up_handoff.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m10_platform_ops_fixtures.py",
    "tests/m11_1b_fixtures.py",
    "tests/m11_a1.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m10_ops_recovery_schema_postgres.py",
    "tests/test_m10_owner_ai_usage_postgres.py",
    "tests/test_m10_owner_reminder_task_expiry_postgres.py",
    "tests/test_m10_platform_ops_postgres.py",
    "tests/test_m10_support_access_postgres.py",
    "tests/test_m11_accepted_quote_turn_postgres.py",
    "tests/test_m11_client_request_withdrawal_postgres.py",
    "tests/test_m11_cover_up_handoff.py",
    "tests/test_m11_cover_up_handoff_postgres.py",
    "tests/test_m11_telegram_service_request_postgres.py",
    "tests/test_m11_turn_vision_postgres.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_m9_3_reminder_route_browser.py",
    "tests/test_m9_3_reminder_route_postgres.py",
    "tests/test_m9_appointment_reminder_policy_postgres.py",
    "tests/test_m9_appointment_reminder_postgres.py",
    "tests/test_m9_client_question_followup_postgres.py",
    "tests/test_m9_owner_decision_wait_postgres.py",
    "tests/test_m9_payment_hold_warning_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


M11_PAID_CONFIRMATION_CONTEXT_PR = 104
M11_PAID_CONFIRMATION_CONTEXT_BASE = "09e7e2c8dacc5300a30ca321f4a9faef640d52d5"
M11_PAID_CONFIRMATION_CONTEXT_TREE = "c5b6aaa9c62bee4a1a6387605dcb4cb76e1e1d83"
M11_PAID_CONFIRMATION_CONTEXT_ASSIGNMENT = "0ac880c3ad2b4423b26cc8b18f594cfe1bbf21b4"
M11_PAID_CONFIRMATION_CONTEXT_ASSIGNMENT_TREE = "87e27d2c2dbb3dc27385fcea70a14de3eeece394"
M11_PAID_CONFIRMATION_CONTEXT_BRANCH = "c2/m11-2b-r1-paid-confirmation-context"
M11_PAID_CONFIRMATION_CONTEXT_MIGRATION = "migrations/versions/0061_paid_confirmation_context.py"
M11_PAID_CONFIRMATION_CONTEXT_SCHEMA_FIXTURES = ("tests/m11_a1.py", "tests/m11_1b_fixtures.py")
M11_PAID_CONFIRMATION_CONTEXT_DOCS = {
    "docs/TASK_REGISTER.md",
    "docs/decisions/IMPL-011-m11-integration-freeze.md",
    "docs/tasks/M11_2A_D1_ACCEPTANCE.md",
    "docs/tasks/M11_2B_D2_ACCEPTANCE.md",
    "docs/tasks/M11_HANDOFF.md",
    "frontend/e2e/m11-2a-d1.mjs",
    "frontend/e2e/m11-2b-d2.mjs",
    "tests/m11_2a_d1.py",
    "tests/m11_2a_d1_fixtures.py",
    "tests/m11_2b_d2.py",
    "tests/m11_2b_d2_fixtures.py",
}
M11_PAID_CONFIRMATION_CONTEXT_PATHS = {
    "backend/src/asm/foundation.py",
    "backend/src/asm/telegram/provisioning.py",
    "migrations/versions/0061_paid_confirmation_context.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m10_platform_ops_fixtures.py",
    "tests/m11_1b_fixtures.py",
    "tests/m11_a1.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m10_ops_recovery_schema_postgres.py",
    "tests/test_m10_owner_ai_usage_postgres.py",
    "tests/test_m10_owner_reminder_task_expiry_postgres.py",
    "tests/test_m10_platform_ops_postgres.py",
    "tests/test_m10_support_access_postgres.py",
    "tests/test_m11_accepted_quote_turn_postgres.py",
    "tests/test_m11_client_request_withdrawal_postgres.py",
    "tests/test_m11_cover_up_handoff_postgres.py",
    "tests/test_m11_paid_confirmation_context.py",
    "tests/test_m11_paid_confirmation_context_postgres.py",
    "tests/test_m11_telegram_service_request_postgres.py",
    "tests/test_m11_turn_vision_postgres.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_m9_3_reminder_route_browser.py",
    "tests/test_m9_3_reminder_route_postgres.py",
    "tests/test_m9_appointment_reminder_policy_postgres.py",
    "tests/test_m9_appointment_reminder_postgres.py",
    "tests/test_m9_client_question_followup_postgres.py",
    "tests/test_m9_owner_decision_wait_postgres.py",
    "tests/test_m9_payment_hold_warning_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


M11_CANCELLED_APPOINTMENT_REMINDER_PR = 105
M11_CANCELLED_APPOINTMENT_REMINDER_BASE = "f1e18fd877406f07f3c1fe0ed9880d6d5591da86"
M11_CANCELLED_APPOINTMENT_REMINDER_TREE = "cc55d002dda4466ddb3a43b4172a97de540dc807"
M11_CANCELLED_APPOINTMENT_REMINDER_ASSIGNMENT = "54221dda8654a580fe9437b76060908dc5569715"
M11_CANCELLED_APPOINTMENT_REMINDER_ASSIGNMENT_TREE = "f8fe844de5c42d61eb9590050306257e232f1114"
M11_CANCELLED_APPOINTMENT_REMINDER_BRANCH = "c2/m11-2e-r1-cancelled-reminder"
M11_CANCELLED_APPOINTMENT_REMINDER_MIGRATION = (
    "migrations/versions/0062_cancelled_appointment_reminder.py"
)
M11_CANCELLED_APPOINTMENT_REMINDER_SCHEMA_FIXTURES = ("tests/m11_a1.py", "tests/m11_1b_fixtures.py")
M11_CANCELLED_APPOINTMENT_REMINDER_DOCS = {
    "docs/TASK_REGISTER.md",
    "docs/decisions/IMPL-011-m11-integration-freeze.md",
    "docs/tasks/M11_2E_F1_ACCEPTANCE.md",
    "docs/tasks/M11_HANDOFF.md",
    "frontend/e2e/m11-2e-f1.mjs",
    "tests/m11_2e_f1.py",
    "tests/m11_2e_f1_fixtures.py",
}
M11_CANCELLED_APPOINTMENT_REMINDER_PATHS = {
    "backend/src/asm/foundation.py",
    "backend/src/asm/telegram/provisioning.py",
    "migrations/versions/0062_cancelled_appointment_reminder.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m10_platform_ops_fixtures.py",
    "tests/m11_1b_fixtures.py",
    "tests/m11_a1.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m10_ops_recovery_schema_postgres.py",
    "tests/test_m10_owner_ai_usage_postgres.py",
    "tests/test_m10_owner_reminder_task_expiry_postgres.py",
    "tests/test_m10_platform_ops_postgres.py",
    "tests/test_m10_support_access_postgres.py",
    "tests/test_m11_accepted_quote_turn_postgres.py",
    "tests/test_m11_cancelled_appointment_reminder.py",
    "tests/test_m11_cancelled_appointment_reminder_postgres.py",
    "tests/test_m11_client_request_withdrawal_postgres.py",
    "tests/test_m11_cover_up_handoff_postgres.py",
    "tests/test_m11_paid_confirmation_context_postgres.py",
    "tests/test_m11_telegram_service_request_postgres.py",
    "tests/test_m11_turn_vision_postgres.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_m9_3_reminder_route_browser.py",
    "tests/test_m9_3_reminder_route_postgres.py",
    "tests/test_m9_appointment_reminder_policy_postgres.py",
    "tests/test_m9_appointment_reminder_postgres.py",
    "tests/test_m9_client_question_followup_postgres.py",
    "tests/test_m9_owner_decision_wait_postgres.py",
    "tests/test_m9_payment_hold_warning_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


M11_HUMAN_TURN_ROUTING_PR = 106
M11_HUMAN_TURN_ROUTING_BASE = "0dbb5d2f08bda936bede87c2fd25dadbc39fae95"
M11_HUMAN_TURN_ROUTING_TREE = "f8a138f61134fb3ce54c5667b8a4e0b481f52ea2"
M11_HUMAN_TURN_ROUTING_ASSIGNMENT = "28ce2d27334b12c61a269af9e82597e74d0ef75e"
M11_HUMAN_TURN_ROUTING_ASSIGNMENT_TREE = "9423d4bfafce3f1e065265c7c7526d2ac4bd01a0"
M11_HUMAN_TURN_ROUTING_BRANCH = "c3/m11-3a-r1-human-turn-routing"
M11_HUMAN_TURN_ROUTING_R2 = "ae22aca03e011daa36703bcaa645131ea82c5240"
M11_HUMAN_TURN_ROUTING_R2_TREE = "005a9eb382dce746027e8a97f97c859b6676d091"
M11_HUMAN_TURN_ROUTING_R2_MIGRATION = "migrations/versions/0063_human_turn_routing.py"
M11_HUMAN_TURN_ROUTING_R2_MIGRATION_BLOB = "c9fed3407e14f1f6c8dedb428c9d9b069909eff7"
M11_HUMAN_TURN_ROUTING_MIGRATION = "migrations/versions/0064_stale_ai_generation.py"
M11_HUMAN_TURN_ROUTING_SCHEMA_FIXTURES = ("tests/m11_a1.py", "tests/m11_1b_fixtures.py")
M11_HUMAN_TURN_ROUTING_DOCS = {
    "docs/TASK_REGISTER.md",
    "docs/tasks/M11_3A_G1_ACCEPTANCE.md",
    "docs/tasks/M11_HANDOFF.md",
    "frontend/e2e/m11-3a-g1.mjs",
    "tests/m11_3a_g1.py",
    "tests/m11_3a_g1_fixtures.py",
}
M11_HUMAN_TURN_ROUTING_PATHS = {
    "backend/src/asm/foundation.py",
    "backend/src/asm/messaging/database.py",
    "backend/src/asm/messaging/results.py",
    "backend/src/asm/messaging/worker.py",
    "backend/src/asm/telegram/provisioning.py",
    M11_HUMAN_TURN_ROUTING_R2_MIGRATION,
    M11_HUMAN_TURN_ROUTING_MIGRATION,
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m10_platform_ops_fixtures.py",
    "tests/m11_1b_fixtures.py",
    "tests/m11_a1.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m10_ops_recovery_schema_postgres.py",
    "tests/test_m10_owner_ai_usage_postgres.py",
    "tests/test_m10_owner_reminder_task_expiry_postgres.py",
    "tests/test_m10_platform_ops_postgres.py",
    "tests/test_m10_support_access_postgres.py",
    "tests/test_m11_accepted_quote_turn_postgres.py",
    "tests/test_m11_cancelled_appointment_reminder_postgres.py",
    "tests/test_m11_client_request_withdrawal_postgres.py",
    "tests/test_m11_cover_up_handoff_postgres.py",
    "tests/test_m11_human_turn_routing.py",
    "tests/test_m11_human_turn_routing_postgres.py",
    "tests/test_m11_paid_confirmation_context_postgres.py",
    "tests/test_m11_telegram_service_request_postgres.py",
    "tests/test_m11_turn_vision_postgres.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_m9_3_reminder_route_browser.py",
    "tests/test_m9_3_reminder_route_postgres.py",
    "tests/test_m9_appointment_reminder_policy_postgres.py",
    "tests/test_m9_appointment_reminder_postgres.py",
    "tests/test_m9_client_question_followup_postgres.py",
    "tests/test_m9_owner_decision_wait_postgres.py",
    "tests/test_m9_payment_hold_warning_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


M11_HUMAN_TURN_ROUTING_R3_PATHS = {
    M11_HUMAN_TURN_ROUTING_MIGRATION,
    "backend/src/asm/foundation.py",
    "backend/src/asm/messaging/database.py",
    "backend/src/asm/messaging/worker.py",
    "backend/src/asm/telegram/provisioning.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/test_m11_human_turn_routing.py",
    "tests/test_m11_human_turn_routing_postgres.py",
    "tests/test_m4_runtime_db_runner.py",
}


M11_REPLIED_CLIENT_FOLLOWUP_PR = 107
M11_REPLIED_CLIENT_FOLLOWUP_BASE = "9db8709cb3882f047508317ad80c565f457bbe1f"
M11_REPLIED_CLIENT_FOLLOWUP_TREE = "40f8c9f99772807ce66e682bb62135f719a15f49"
M11_REPLIED_CLIENT_FOLLOWUP_ASSIGNMENT = "393b2e6ddef16b185e287b9c4225cba15051ac1c"
M11_REPLIED_CLIENT_FOLLOWUP_ASSIGNMENT_TREE = "b101711d971bb9db8236e41ffd2dd4d09a5d410a"
M11_REPLIED_CLIENT_FOLLOWUP_BRANCH = "c2/m11-3c-r1-replied-followup"
M11_REPLIED_CLIENT_FOLLOWUP_MIGRATION = "migrations/versions/0065_replied_client_followup.py"
M11_REPLIED_CLIENT_FOLLOWUP_SCHEMA_FIXTURES = ("tests/m11_a1.py", "tests/m11_1b_fixtures.py")
M11_REPLIED_CLIENT_FOLLOWUP_DOCS = {
    "docs/TASK_REGISTER.md",
    "docs/decisions/IMPL-011-m11-integration-freeze.md",
    "docs/tasks/M11_3A_G1_R4_ACCEPTANCE.md",
    "docs/tasks/M11_3B_G2_ACCEPTANCE.md",
    "docs/tasks/M11_HANDOFF.md",
    "frontend/e2e/m11-3a-g1-r4.mjs",
    "frontend/e2e/m11-3b-g2.mjs",
    "tests/m11_3a_enable_before_finalize.py",
    "tests/m11_3a_g1_r4.py",
    "tests/m11_3a_g1_r4_fixtures.py",
    "tests/m11_3a_off_unused_before_enqueue.py",
    "tests/m11_3a_stale_before_enqueue.py",
    "tests/m11_3a_stale_generation_contract.py",
    "tests/m11_3b_g2.py",
    "tests/m11_3b_g2_fixtures.py",
    "tests/m11_3c_replied_before_due.py",
}
M11_REPLIED_CLIENT_FOLLOWUP_PATHS = {
    "backend/src/asm/foundation.py",
    "backend/src/asm/telegram/provisioning.py",
    "migrations/versions/0065_replied_client_followup.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m10_platform_ops_fixtures.py",
    "tests/m11_1b_fixtures.py",
    "tests/m11_a1.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m7_scheduling_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m10_ops_recovery_schema_postgres.py",
    "tests/test_m10_owner_ai_usage_postgres.py",
    "tests/test_m10_owner_reminder_task_expiry_postgres.py",
    "tests/test_m10_platform_ops_postgres.py",
    "tests/test_m10_support_access_postgres.py",
    "tests/test_m11_accepted_quote_turn_postgres.py",
    "tests/test_m11_cancelled_appointment_reminder_postgres.py",
    "tests/test_m11_client_request_withdrawal_postgres.py",
    "tests/test_m11_cover_up_handoff_postgres.py",
    "tests/test_m11_human_turn_routing_postgres.py",
    "tests/test_m11_paid_confirmation_context_postgres.py",
    "tests/test_m11_replied_client_followup.py",
    "tests/test_m11_replied_client_followup_postgres.py",
    "tests/test_m11_telegram_service_request_postgres.py",
    "tests/test_m11_turn_vision_postgres.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_m7_scheduling_appointments_postgres.py",
    "tests/test_m7_scheduling_holds_postgres.py",
    "tests/test_m7_scheduling_owner_day_postgres.py",
    "tests/test_m7_scheduling_postgres.py",
    "tests/test_m7_scheduling_reschedule_postgres.py",
    "tests/test_m8_fiscal_postgres.py",
    "tests/test_m8_payment_reconciliation_database.py",
    "tests/test_m8_refund_postgres.py",
    "tests/test_m9_3_reminder_route_browser.py",
    "tests/test_m9_3_reminder_route_postgres.py",
    "tests/test_m9_appointment_reminder_policy_postgres.py",
    "tests/test_m9_appointment_reminder_postgres.py",
    "tests/test_m9_client_question_followup_postgres.py",
    "tests/test_m9_owner_decision_wait_postgres.py",
    "tests/test_m9_payment_hold_warning_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}


M11_H1_FOUNDATION_BUDGET_PR = 108
M11_H1_FOUNDATION_BUDGET_BASE = "95b50394c6184bdc03c4bbf536657cf6046491ca"
M11_H1_FOUNDATION_BUDGET_TREE = "bea475057b825f178fdcc4470eaf1882d2c03ba3"
M11_H1_FOUNDATION_BUDGET_ASSIGNMENT = "307be500d871a48702302a2494ab73a0eadc0e57"
M11_H1_FOUNDATION_BUDGET_ASSIGNMENT_TREE = "645911ba60219ace1052d20555ac34132d62cd71"
M11_H1_FOUNDATION_BUDGET_BRANCH = "c0/m11-3c-foundation-budget"
M11_H1_FOUNDATION_BUDGET_DOCS = M11_FOUNDATION_BUDGET_DOCS
M11_H1_FOUNDATION_BUDGET_MIGRATION = None
M11_H1_FOUNDATION_BUDGET_PATHS = M11_FOUNDATION_BUDGET_PATHS

M11_FOUNDATION_BUDGET_LIMITS = {
    "m11_foundation_budget": (180, 240),
    "m11_h1_foundation_budget": (240, 300),
}


class SchedulingSource(NamedTuple):
    prefix: str
    base: str
    base_tree: str
    assignment: str
    assignment_tree: str
    branch: str
    docs: set[str]
    migration: str | None
    paths: set[str]
    revision: str

    def proof(self):
        assignment = {
            "sha": self.assignment,
            "tree": self.assignment_tree,
            "parent": self.base,
            "paths": sorted(self.docs),
        }
        if self.revision == "0047":
            assignment["clarification"] = M9_CLIENT_QUESTION_FOLLOWUP_CLARIFICATION
        if self.revision == "0056":
            assignment["reproducer"] = {
                "sha": M11_TURN_VISION_START,
                "tree": M11_TURN_VISION_START_TREE,
                "parent": self.assignment,
                "path": M11_TURN_VISION_REPRODUCER,
                "origin": M11_TURN_VISION_C8_COMMIT,
                "blob": M11_TURN_VISION_C8_BLOB,
            }
        if self.prefix == "m11_telegram_service_request":
            assignment["reproducer_base"] = {
                "path": M11_TURN_VISION_REPRODUCER,
                "blob": M11_TELEGRAM_SERVICE_REQUEST_BASE_BLOB,
            }
        return assignment

    def permits(self, paths: set[str]) -> bool:
        if self.prefix in M11_FOUNDATION_BUDGET_LIMITS or self.prefix in {
            "m11_human_turn_routing",
            "m11_replied_client_followup",
        }:
            return paths == self.paths
        if self.migration is None:
            return paths <= self.paths
        return all(
            path in self.paths
            or self.revision in {"0033", "0034", "0035", "0036", "0037"}
            and M7_SCHEDULING_MODULE_PATH.fullmatch(path)
            or self.revision == "0037"
            and M7_SCHEDULING_INTENTS_MODULE_PATH.fullmatch(path)
            or self.revision == "0039"
            and M8_PAYMENT_CHECKOUT_MODULE_PATH.fullmatch(path)
            or self.revision == "0040"
            and M8_PAYMENT_RECONCILIATION_MODULE_PATH.fullmatch(path)
            or self.revision == "0041"
            and M8_PAID_HOLD_MODULE_PATH.fullmatch(path)
            or self.revision == "0042"
            and M8_MANUAL_PAYMENTS_REFUNDS_MODULE_PATH.fullmatch(path)
            or self.revision == "0043"
            and M8_FISCAL_RECEIPTS_MODULE_PATH.fullmatch(path)
            or self.revision in {"0045", "0046", "0047"}
            and re.fullmatch(r"tests/test_m9_appointment_reminder[a-z0-9_]*\.py", path)
            or self.revision == "0047"
            and (
                M9_CLIENT_QUESTION_FOLLOWUP_MODULE_PATH.fullmatch(path)
                or M9_CLIENT_QUESTION_FOLLOWUP_UI_PATH.fullmatch(path)
                or re.fullmatch(r"tests/test_m9_client_question_followup[a-z0-9_]*[.]py", path)
            )
            or self.revision == "0048"
            and (
                M9_OWNER_DECISION_WAIT_MODULE_PATH.fullmatch(path)
                or M9_OWNER_DECISION_WAIT_UI_PATH.fullmatch(path)
                or re.fullmatch(r"tests/test_m9_owner_decision_wait[a-z0-9_]*[.]py", path)
                or re.fullmatch(r"tests/test_m3_2_escalations[a-z0-9_]*[.]py", path)
            )
            or self.revision == "0049"
            and (
                M9_PAYMENT_HOLD_WARNING_MODULE_PATH.fullmatch(path)
                or M9_PAYMENT_HOLD_WARNING_UI_PATH.fullmatch(path)
                or re.fullmatch(r"tests/test_m9_payment_hold_warning[a-z0-9_]*[.]py", path)
            )
            or self.revision == "0050"
            and (
                M9_SCHEDULING_REMINDER_ROUTE_MODULE_PATH.fullmatch(path)
                or M9_SCHEDULING_REMINDER_ROUTE_UI_PATH.fullmatch(path)
                or re.fullmatch(r"tests/test_m9_3_reminder_route[a-z0-9_]*[.]py", path)
            )
            for path in paths
        )

    def candidate(self, event):
        migration_prs = {
            "0045": M9_APPOINTMENT_REMINDER_PR,
            "0046": M9_APPOINTMENT_REMINDER_POLICY_PR,
            "0047": M9_CLIENT_QUESTION_FOLLOWUP_PR,
            "0048": M9_OWNER_DECISION_WAIT_PR,
            "0049": M9_PAYMENT_HOLD_WARNING_PR,
            "0050": M9_SCHEDULING_REMINDER_ROUTE_PR,
            "0051": M10_OWNER_ATTENTION_PR,
            "0052": M10_OWNER_SETTINGS_OVERVIEW_PR,
            "0053": M10_PLATFORM_OPS_HEALTH_PR,
            "0054": M10_SUPPORT_ACCESS_PR,
            "0055": M10_OPS_RECOVERY_PR,
            "0056": M11_TURN_VISION_PR,
            "0057": M11_TELEGRAM_SERVICE_REQUEST_PR,
            "0058": M11_ACCEPTED_QUOTE_TURN_PR,
            "0059": M11_CLIENT_WITHDRAWAL_PR,
            "0060": M11_COVER_UP_HANDOFF_PR,
            "0061": M11_PAID_CONFIRMATION_CONTEXT_PR,
            "0062": M11_CANCELLED_APPOINTMENT_REMINDER_PR,
            "0063": M11_HUMAN_TURN_ROUTING_PR,
            "0064": M11_HUMAN_TURN_ROUTING_PR,
            "0065": M11_REPLIED_CLIENT_FOLLOWUP_PR,
        }
        number = migration_prs.get(self.revision) if self.migration is not None else None
        if self.prefix == "m10_client_work_navigation":
            number = M10_CLIENT_WORK_NAVIGATION_PR
        number = {
            "m11_foundation_budget": M11_FOUNDATION_BUDGET_PR,
            "m11_h1_foundation_budget": M11_H1_FOUNDATION_BUDGET_PR,
        }.get(self.prefix, number)
        if number is not None and event["event"] == "pull_request":
            require(
                event["pr_number"] == number,
                self.prefix.upper() + "_PR_NUMBER",
            )
        start = (
            M9_CLIENT_QUESTION_FOLLOWUP_CLARIFICATION["sha"]
            if self.revision == "0047"
            else self.assignment
        )
        if self.prefix == "m10_owner_attention":
            start = M10_OWNER_ATTENTION_R1_START
            require(
                capture(["git", "rev-parse", start + "^{tree}"])
                == M10_OWNER_ATTENTION_R1_START_TREE
                and commit_parents(start) == [self.assignment],
                "M10_OWNER_ATTENTION_R1_START_IDENTITY",
            )
        if self.revision == "0056":
            start = M11_TURN_VISION_START
        return merge_candidate(event, self.base, self.branch, start, self.prefix.upper())


M6_REQUEST_BASE = "67129e43a5947f6eadea88b268b603fec5f22949"
M6_REQUEST_TREE = "2c235f6551524450a27bb7cd01959228ec06ac3c"
M6_REQUEST_ASSIGNMENT = "5c5c1b07ba34d37d8ef1486fbbba18efd93fad77"
M6_REQUEST_ASSIGNMENT_TREE = "097ae6fb66d4d95f5348cac280a68d5ab6fd97a9"
M6_REQUEST_BRANCH = "c1/m6-1a-request-draft"
M6_REQUEST_DOCS = {"docs/TASK_REGISTER.md", "docs/tasks/M6_HANDOFF.md"}
M6_REQUEST_MIGRATION = "migrations/versions/0025_service_requests.py"
M6_REQUEST_IMPLEMENTATION_PATHS = {
    "backend/src/asm/foundation.py",
    "backend/src/asm/service_requests/__init__.py",
    "backend/src/asm/service_requests/errors.py",
    "backend/src/asm/service_requests/http.py",
    "backend/src/asm/service_requests/models.py",
    "backend/src/asm/service_requests/repository.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "frontend/e2e/intake-duration.spec.ts",
    "frontend/e2e/service-requests.spec.ts",
    "frontend/src/IntakePanel.test.tsx",
    "frontend/src/IntakePanel.tsx",
    "frontend/src/intake-api.test.ts",
    "frontend/src/intake-api.ts",
    "frontend/src/intake-fixtures.test-helper.ts",
    M6_REQUEST_MIGRATION,
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/m6_service_requests_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_migrations.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_service_requests_api_postgres.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}
M6_4B_BASE = "5d4b773c977eadcf9ccaa002c3c41aa213b097fa"
M6_4B_TREE = "3690ac13e799237affdf973399fe075f71eb494e"
M6_4B_ASSIGNMENT = "16f44e57816bd53386f0e578042e559790d3c87d"
M6_4B_ASSIGNMENT_TREE = "1623c4e0cfeab8746ac125fc7492d35ff6648627"
M6_4B_BRANCH = "c8/m6-4b-acceptance"
M6_4B_DOCS = {"docs/TASK_REGISTER.md", "docs/tasks/M6_HANDOFF.md"}
M6_4B_IMPLEMENTATION_PATHS = {
    "docs/tasks/M6_4B_ACCEPTANCE.md",
    "frontend/e2e/intake-duration.spec.ts",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m6_quote_delivery_postgres.py",
}
M6_INTENTS_BASE = "202816a5b0a9dc30e9161a94184813eb9f1c06fd"
M6_INTENTS_TREE = "8de3c811f872cbd921260b684e655e998505d972"
M6_INTENTS_ASSIGNMENT = "802d4b58de84034566463b12870f0056254c752c"
M6_INTENTS_ASSIGNMENT_TREE = "97c4692c7b13426654df09e3c8ba2401a951fad6"
M6_INTENTS_BRANCH = "c4/m6-4a-agent-intents"
M6_INTENTS_MIGRATION = "migrations/versions/0031_service_intents.py"
M6_INTENTS_DOCS = {"docs/TASK_REGISTER.md", "docs/tasks/M6_HANDOFF.md"}
M6_INTENTS_IMPLEMENTATION_PATHS = {
    M6_INTENTS_MIGRATION,
    "backend/src/asm/ai/agent.py",
    "backend/src/asm/ai/contracts.py",
    "backend/src/asm/ai/database.py",
    "backend/src/asm/ai/fake.py",
    "backend/src/asm/ai/gateway.py",
    "backend/src/asm/ai/intake.py",
    "backend/src/asm/ai/portfolio_delivery.py",
    "backend/src/asm/ai/prompts/conversation_v8.txt",
    "backend/src/asm/ai/runtime_contracts.py",
    "backend/src/asm/ai/runtime_settings.py",
    "backend/src/asm/ai/schemas/conversation_result_v4.json",
    "backend/src/asm/foundation.py",
    "backend/src/asm/messaging/database.py",
    "backend/src/asm/messaging/errors.py",
    "backend/src/asm/service_requests/agent.py",
    "backend/src/asm/telegram/provisioning.py",
    "frontend/e2e/intake-duration.spec.ts",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_migrations.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_agent_intents_postgres.py",
    "tests/test_m6_owner_decisions_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_intents_migrations.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}
M6_ACCEPTANCE_BASE = "3fa9af54225c7f0806aa0eb199441a0aa225b2d5"
M6_ACCEPTANCE_TREE = "c5b76ef1cd2636f53680f5e4e029892bf3b1a985"
M6_ACCEPTANCE_ASSIGNMENT = "edc59e7846989eee253bdfe89663cc8e9c676157"
M6_ACCEPTANCE_ASSIGNMENT_TREE = "ee5ef85999185997c860662ed7effc81758dec15"
M6_ACCEPTANCE_BRANCH = "c1/m6-3c-quote-acceptance"
M6_ACCEPTANCE_MIGRATION = "migrations/versions/0030_quote_acceptance.py"
M6_ACCEPTANCE_DOCS = {"docs/TASK_REGISTER.md", "docs/tasks/M6_HANDOFF.md"}
M6_ACCEPTANCE_IMPLEMENTATION_PATHS = {
    M6_ACCEPTANCE_MIGRATION,
    "backend/src/asm/foundation.py",
    "backend/src/asm/messaging/database.py",
    "backend/src/asm/messaging/results.py",
    "backend/src/asm/service_requests/quotes.py",
    "backend/src/asm/service_requests/repository.py",
    "backend/src/asm/telegram/database.py",
    "backend/src/asm/telegram/normalization.py",
    "backend/src/asm/telegram/provisioning.py",
    "contracts/openapi.json",
    "frontend/e2e/intake-duration.spec.ts",
    "frontend/src/App.tsx",
    "frontend/src/IntakePanel.test.tsx",
    "frontend/src/IntakePanel.tsx",
    "frontend/src/MessagingPanel.test.tsx",
    "frontend/src/MessagingPanel.tsx",
    "frontend/src/QuotePanel.tsx",
    "frontend/src/intake-api.ts",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_migrations.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_acceptance_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}
M6_QUOTE_BASE = "248dd3a8ecfc2fb372b12f22f60585235b9e244e"
M6_QUOTE_TREE = "3785de58180475a8efaa29386928fc697ebb1e55"
M6_QUOTE_ASSIGNMENT = "32f6a91ad372285e5c232d1d98c449bc88a879da"
M6_QUOTE_ASSIGNMENT_TREE = "f520443210da866357aa475387beb0c7a921e8a5"
M6_QUOTE_BRANCH = "c3/m6-3b-quote-delivery"
M6_QUOTE_DOCS = {"docs/TASK_REGISTER.md", "docs/tasks/M6_HANDOFF.md"}
M6_QUOTE_MIGRATION = "migrations/versions/0029_quote_delivery.py"
M6_QUOTE_IMPLEMENTATION_PATHS = {
    M6_QUOTE_MIGRATION,
    ".github/workflows/ci.yml",
    "backend/src/asm/foundation.py",
    "backend/src/asm/messaging/database.py",
    "backend/src/asm/messaging/results.py",
    "backend/src/asm/messaging/worker.py",
    "backend/src/asm/service_requests/http.py",
    "backend/src/asm/service_requests/pricing.py",
    "backend/src/asm/service_requests/quotes.py",
    "backend/src/asm/service_requests/repository.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "frontend/e2e/intake-duration.spec.ts",
    "frontend/src/App.tsx",
    "frontend/src/ConversationControl.tsx",
    "frontend/src/EscalationsPanel.tsx",
    "frontend/src/IntakePanel.test.tsx",
    "frontend/src/IntakePanel.tsx",
    "frontend/src/OwnerApprovals.tsx",
    "frontend/src/QuotePanel.tsx",
    "frontend/src/intake-api.test.ts",
    "frontend/src/intake-api.ts",
    "frontend/src/intake-fixtures.test-helper.ts",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_browser.sh",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_migrations.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_owner_decisions_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_quote_authority_postgres.py",
    "tests/test_m6_quote_delivery_postgres.py",
    "tests/test_m6_quote_terms.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}
M6_DECISION_BASE = "f8d05b5befe33a5f4081a3f749f458336180678d"
M6_DECISION_TREE = "6a7628e381c8639f93a37e72fcb63db8b392df36"
M6_DECISION_ASSIGNMENT = "f3bbabef1ae09c240219bb89c61d201c0fd03f09"
M6_DECISION_ASSIGNMENT_TREE = "417918e256d392d13f1d09df668a0ab3b3096e49"
M6_DECISION_BRANCH = "c1/m6-3a-owner-decision"
M6_DECISION_DOCS = M6_REQUEST_DOCS
M6_DECISION_MIGRATION = "migrations/versions/0028_owner_decisions.py"
M6_DECISION_IMPLEMENTATION_PATHS = {
    "backend/src/asm/foundation.py",
    "backend/src/asm/service_requests/approvals.py",
    "backend/src/asm/service_requests/errors.py",
    "backend/src/asm/service_requests/http.py",
    "backend/src/asm/service_requests/repository.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "frontend/e2e/intake-duration.spec.ts",
    "frontend/src/App.tsx",
    "frontend/src/EscalationsPanel.tsx",
    "frontend/src/IntakePanel.tsx",
    "frontend/src/OwnerApprovals.tsx",
    "frontend/src/escalation-api.ts",
    "frontend/src/intake-api.ts",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_browser.sh",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_migrations.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_owner_decisions_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
    M6_DECISION_MIGRATION,
}
M6_PRICING_BASE = "82044525485266dfba645c0ed50b681373a8643f"
M6_PRICING_TREE = "c1f4f5f793eef2ba0a3b93b60735be38f3689412"
M6_PRICING_ASSIGNMENT = "04d9d9bfee1b59a05f7fd21ee5d25b79f9cbe79a"
M6_PRICING_ASSIGNMENT_TREE = "ab296c898e7f517b0bced825a181cdab2d8809e1"
M6_PRICING_BRANCH = "c1/m6-2-pricing"
M6_PRICING_DOCS = M6_REQUEST_DOCS
M6_PRICING_MIGRATION = "migrations/versions/0027_price_calculations.py"
M6_PRICING_IMPLEMENTATION_PATHS = {
    "backend/src/asm/configuration/models.py",
    "backend/src/asm/configuration/validation.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/service_requests/http.py",
    "backend/src/asm/service_requests/pricing.py",
    "backend/src/asm/service_requests/repository.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "frontend/e2e/intake-duration.spec.ts",
    "frontend/src/ConfigurationPanel.tsx",
    "frontend/src/IntakePanel.test.tsx",
    "frontend/src/IntakePanel.tsx",
    "frontend/src/configuration-api.ts",
    "frontend/src/intake-api.ts",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_migrations.py",
    "tests/test_m5_intake_postgres.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_pricing_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
    M6_PRICING_MIGRATION,
}
M6_ASSESSMENT_BASE = "54350ddb3a8fc00076f7e065acb19c733e4f29a8"
M6_ASSESSMENT_TREE = "3b993281f8864022ddba461beb94285ee145dda1"
M6_ASSESSMENT_ASSIGNMENT = "add308854ddde3f5dd648dfd32216d4b7a0f9e8f"
M6_ASSESSMENT_ASSIGNMENT_TREE = "5c3cabc468129ac9549688390fc84e81eb39c457"
M6_ASSESSMENT_BRANCH = "c1/m6-1b-assessment-duration"
M6_ASSESSMENT_DOCS = M6_REQUEST_DOCS
M6_ASSESSMENT_MIGRATION = "migrations/versions/0026_service_assessments.py"
M6_ASSESSMENT_IMPLEMENTATION_PATHS = {
    "backend/src/asm/configuration/models.py",
    "backend/src/asm/configuration/validation.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/service_requests/assessment.py",
    "backend/src/asm/service_requests/http.py",
    "backend/src/asm/service_requests/models.py",
    "backend/src/asm/service_requests/repository.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "frontend/e2e/intake-duration.spec.ts",
    "frontend/src/ConfigurationPanel.test.tsx",
    "frontend/src/ConfigurationPanel.tsx",
    "frontend/src/IntakePanel.test.tsx",
    "frontend/src/IntakePanel.tsx",
    "frontend/src/configuration-api.test.ts",
    "frontend/src/configuration-api.ts",
    "frontend/src/intake-api.test.ts",
    "frontend/src/intake-api.ts",
    "frontend/src/intake-fixtures.test-helper.ts",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/m5_intake_fixture.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_intake_migrations.py",
    "tests/test_m5_intake_v7_repair_migrations.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m6_service_assessment.py",
    "tests/test_m6_service_assessments_api_postgres.py",
    "tests/test_m6_service_assessments_postgres.py",
    "tests/test_m6_service_requests_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
    M6_ASSESSMENT_MIGRATION,
}

# C0's bounded M5.1A implementation assignment; not a general M5 allowance.
M5_CONFIGURATION_BASE = "49d3e25968507ac41037f369fce5bd7080475a8f"
M5_CONFIGURATION_TREE = "699bd90777771c5d22d37029336c3e0f8909fb5c"
M5_CONFIGURATION_BRANCH = "c1/m5-1a-configuration-r1"
M5_CONFIGURATION_PATHS = {
    "AGENTS.md",
    "README.md",
    "docs/TASK_REGISTER.md",
    "docs/decisions/IMPL-005-m5-pilot-knowledge.md",
    "docs/tasks/M5_HANDOFF.md",
    "backend/src/asm/configuration/__init__.py",
    "backend/src/asm/configuration/errors.py",
    "backend/src/asm/configuration/models.py",
    "backend/src/asm/configuration/validation.py",
    "backend/src/asm/configuration/permissions.py",
    "backend/src/asm/configuration/repository.py",
    "backend/src/asm/configuration/service.py",
    "backend/src/asm/configuration/http.py",
    "migrations/versions/0018_business_configuration.py",
    "tests/test_m5_configuration.py",
    "tests/test_m5_configuration_migrations.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_configuration_api_postgres.py",
    "tests/m5_configuration_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_postgres.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "backend/src/asm/telegram/provisioning.py",
    "scripts/native_context_db_catalog.py",
    "scripts/m4_runtime_db.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/test_foundation.py",
    "tests/generic_pg_schema.py",
    "tests/test_tenancy_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_reply_rights_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
}
# C0's single bounded M5.1B task, preserving its immutable docs assignment.
M5_KNOWLEDGE_BASE = "6c27be8487f3f8792cf01ed2a0fcdde130ea7a52"
M5_KNOWLEDGE_TREE = "1aa2959f1ba28438304ef758947ba241f6d0b729"
M5_KNOWLEDGE_ASSIGNMENT = "3b2a28a192753103017dab5452288cde61226d95"
M5_KNOWLEDGE_ASSIGNMENT_TREE = "0d93ec5242def3e31b6a650b1c0b24d2766cf343"
M5_KNOWLEDGE_BRANCH = "c4/m5-1b-published-knowledge-r1"
M5_KNOWLEDGE_PATHS = {
    "AGENTS.md",
    "README.md",
    "backend/src/asm/ai/agent.py",
    "backend/src/asm/ai/context.py",
    "backend/src/asm/ai/contracts.py",
    "backend/src/asm/ai/database.py",
    "backend/src/asm/ai/fake.py",
    "backend/src/asm/ai/gateway.py",
    "backend/src/asm/ai/knowledge.py",
    "backend/src/asm/ai/prompts/conversation_v3.txt",
    "backend/src/asm/ai/provider_runtime.py",
    "backend/src/asm/ai/runtime.py",
    "backend/src/asm/ai/runtime_contracts.py",
    "backend/src/asm/ai/runtime_settings.py",
    "backend/src/asm/ai/schemas/conversation_result_v2.json",
    "backend/src/asm/ai/settings.py",
    "backend/src/asm/configuration/models.py",
    "backend/src/asm/configuration/repository.py",
    "backend/src/asm/configuration/service.py",
    "backend/src/asm/configuration/validation.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/messaging/database.py",
    "backend/src/asm/messaging/errors.py",
    "backend/src/asm/messaging/results.py",
    "backend/src/asm/messaging/worker.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "docs/TASK_REGISTER.md",
    "docs/decisions/IMPL-005-m5-pilot-knowledge.md",
    "docs/tasks/M5_HANDOFF.md",
    "frontend/e2e/configuration.spec.ts",
    "frontend/e2e/messaging.spec.ts",
    "frontend/src/App.test.tsx",
    "frontend/src/App.tsx",
    "frontend/src/ConfigurationPanel.test.tsx",
    "frontend/src/ConfigurationPanel.tsx",
    "frontend/src/configuration-api.test.ts",
    "frontend/src/configuration-api.ts",
    "frontend/src/configuration-fixtures.test-helper.ts",
    "frontend/src/style.css",
    "migrations/versions/0019_published_knowledge.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m2_4_browser_worker.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_browser.sh",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_configuration_fixtures.py",
    "tests/m5_knowledge_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_browser_compose.py",
    "tests/test_foundation.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_agent.py",
    "tests/test_m4_context.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_gateway.py",
    "tests/test_m4_polza_runtime.py",
    "tests/test_m4_polza_runtime_migrations.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_reply_rights_postgres.py",
    "tests/test_m4_runtime_database.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_runtime_postgres.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration.py",
    "tests/test_m5_configuration_api_postgres.py",
    "tests/test_m5_configuration_migrations.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_knowledge.py",
    "tests/test_m5_knowledge_migrations.py",
    "tests/test_m5_knowledge_postgres.py",
    "tests/test_m5_knowledge_runtime.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}
# C0's M5.2A assignment is immutable; this admits only the standalone probe.
M5_CAPABILITY_BASE = "6942150e9a4ab96222f49702b2e9977178b04e74"
M5_CAPABILITY_TREE = "12e4481c8a54d219e5bae7acb94b5484cf0b166c"
M5_CAPABILITY_ASSIGNMENT = "64e80b214b3404728de73030acab4cd1fdc28a4e"
M5_CAPABILITY_ASSIGNMENT_TREE = "e1ab83979b090a1faa23ef4fd50d10be61a0e962"
# C0 separately approved this docs revision; the original assignment stays pinned.
M5_CAPABILITY_C0_DOCS_REVISION = "40641f310a42cc35b4ea01e0817ba6374fc92400"
M5_CAPABILITY_C0_DOCS_TREE = "e695db04d5dd17d3f262694d8eb997ee4ff0dbce"
M5_CAPABILITY_BRANCH = "c4/m5-2a-capability-probe-r1"
M5_CAPABILITY_C0_DOCS = {
    "AGENTS.md",
    "README.md",
    "docs/TASK_REGISTER.md",
    "docs/decisions/IMPL-005-m5-pilot-knowledge.md",
}
M5_CAPABILITY_PATHS = M5_CAPABILITY_C0_DOCS | {
    "backend/src/asm/ai/capability_probe.py",
    "backend/src/asm/ai/polza.py",
    "tests/test_m5_capability_probe.py",
    "tests/fixtures/m5_capability_cases.json",
    "tests/test_m4_polza.py",
    "scripts/m4_runtime_db.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_telegram_egress_migration.py",
    "docs/tasks/M5_HANDOFF.md",
}
# C0's bounded M5.2B assignment; retain the older admission routes verbatim.
M5_SEARCH_BASE = "8eeeede1b4a05537b0afb8c29992e8b681eaeb65"
M5_SEARCH_TREE = "df31d522ff862a0af58f1876fd8f16ddcda7bdc1"
M5_SEARCH_ASSIGNMENT = "4ce066b171090a8f0716623cc2cd8a6a79fa6139"
M5_SEARCH_ASSIGNMENT_TREE = "b8bd004fece6faf3f758a932f8855fcc99e51e47"
M5_SEARCH_BRANCH = "c4/m5-2b-knowledge-search-r1"
M5_SEARCH_C0_DOCS = M5_CAPABILITY_C0_DOCS
M5_SEARCH_PATHS = M5_SEARCH_C0_DOCS | {
    "backend/src/asm/ai/agent.py",
    "backend/src/asm/ai/context.py",
    "backend/src/asm/ai/contracts.py",
    "backend/src/asm/ai/database.py",
    "backend/src/asm/ai/fake.py",
    "backend/src/asm/ai/gateway.py",
    "backend/src/asm/ai/knowledge.py",
    "backend/src/asm/ai/polza.py",
    "backend/src/asm/ai/prompts/conversation_v4.txt",
    "backend/src/asm/ai/provider_runtime.py",
    "backend/src/asm/ai/runtime.py",
    "backend/src/asm/ai/runtime_contracts.py",
    "backend/src/asm/ai/runtime_settings.py",
    "backend/src/asm/ai/schemas/conversation_result_v2.json",
    "backend/src/asm/ai/settings.py",
    # C0 publication R2: closed linked-build refusal only.
    "backend/src/asm/configuration/errors.py",
    "backend/src/asm/configuration/http.py",
    "backend/src/asm/configuration/models.py",
    "backend/src/asm/configuration/repository.py",
    "backend/src/asm/configuration/service.py",
    "backend/src/asm/configuration/validation.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/knowledge/__init__.py",
    "backend/src/asm/knowledge/embeddings.py",
    "backend/src/asm/knowledge/errors.py",
    "backend/src/asm/knowledge/http.py",
    "backend/src/asm/knowledge/models.py",
    "backend/src/asm/knowledge/permissions.py",
    "backend/src/asm/knowledge/repository.py",
    "backend/src/asm/knowledge/service.py",
    "backend/src/asm/knowledge/validation.py",
    "backend/src/asm/messaging/database.py",
    "backend/src/asm/messaging/errors.py",
    "backend/src/asm/messaging/results.py",
    "backend/src/asm/messaging/worker.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "docs/tasks/M5_HANDOFF.md",
    "frontend/e2e/configuration.spec.ts",
    "frontend/src/App.test.tsx",
    "frontend/src/App.tsx",
    "frontend/src/ConfigurationPanel.test.tsx",
    "frontend/src/ConfigurationPanel.tsx",
    "frontend/src/configuration-api.test.ts",
    "frontend/src/configuration-api.ts",
    "frontend/src/configuration-fixtures.test-helper.ts",
    "frontend/src/style.css",
    "migrations/versions/0020_knowledge_search.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m2_4_browser_worker.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_configuration_fixtures.py",
    "tests/m5_knowledge_fixtures.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    # Owner-approved 2026-11-15: current-schema TRUNCATE compatibility only.
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_agent.py",
    "tests/test_m4_context.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_gateway.py",
    "tests/test_m4_polza_runtime.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_reply_rights_postgres.py",
    "tests/test_m4_runtime_database.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_runtime_postgres.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration.py",
    "tests/test_m5_configuration_api_postgres.py",
    "tests/test_m5_configuration_migrations.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_knowledge.py",
    "tests/test_m5_knowledge_migrations.py",
    "tests/test_m5_knowledge_postgres.py",
    "tests/test_m5_knowledge_runtime.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_knowledge_search.py",
    "tests/test_m5_knowledge_search_api_postgres.py",
    "tests/test_m5_knowledge_search_embeddings.py",
    "tests/test_m5_knowledge_search_migrations.py",
    "tests/test_m5_knowledge_search_postgres.py",
    "tests/test_m5_knowledge_search_runtime.py",
    "tests/test_m5_knowledge_search_runtime_postgres.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}

# C0's single M5.2C assignment and approved upload continuation. No later M5 scope.
M5_PORTFOLIO_BASE = "70804866f6838f77c12bd281febae47887559d75"
M5_PORTFOLIO_TREE = "a6ee68b5a6b0cd2091b4cecc89614bada4db2585"
M5_PORTFOLIO_ASSIGNMENT = "031af2b091d40800c103d182d135f0677e4fca53"
M5_PORTFOLIO_ASSIGNMENT_TREE = "e439d994f60c30e0fc1a56326a79eb26bb1eb0b6"
M5_PORTFOLIO_CONTRACT = "9bd32fbd2bb7bb27a0dca84334bd3e2d0039a567"
M5_PORTFOLIO_CONTRACT_TREE = "c9de945f45669183094ba48489c93ecfa837e3f4"
M5_PORTFOLIO_CONTINUATION = "a34834e004320de7257e7c9f98dcb4ac178b6c66"
M5_PORTFOLIO_CONTINUATION_TREE = "ec72c51acece599264e8a9048047e4d4f661eaa6"
M5_PORTFOLIO_CHECKPOINT = "93174249527c055f3a975ba097a8646b2d14f450"
M5_PORTFOLIO_CHECKPOINT_TREE = "bad38d145fcf368f5b98c9f609e872722d418258"
M5_PORTFOLIO_FINISH_ASSIGNMENT = "114a027be3417998360bb939690b55f5815bdaf1"
M5_PORTFOLIO_FINISH_ASSIGNMENT_TREE = "2107bd20f2929fd931befb9d38850a3d6a0dfbab"
M5_PORTFOLIO_REVIEW_BASE = "da3007ae464d505f2d7c98b57f0f88836709d87d"
M5_PORTFOLIO_REVIEW_BASE_TREE = "cc433bed24cab28e641ddb72c2f09431bcf32f26"
M5_PORTFOLIO_CI_FIX_ASSIGNMENT = "cecb92c5edd073f9b9d924c01d391d07f5373436"
M5_PORTFOLIO_CI_FIX_ASSIGNMENT_TREE = "8f4668dacb0e39e281f79341a9a52b1e197069ad"
M5_PORTFOLIO_UNIT_REVIEW_BASE = "4ddf6b0650480cf0ac935bb5b141ce5a399d5311"
M5_PORTFOLIO_UNIT_REVIEW_BASE_TREE = "b039985cf19f2ef8c5b49664febd648cdeba7dbf"
M5_PORTFOLIO_UNIT_FIX_ASSIGNMENT = "f7ef6215ef7121984aa7b8fc4293b7496b85ed3b"
M5_PORTFOLIO_UNIT_FIX_ASSIGNMENT_TREE = "8a4c9e885f4c70193c9269bbc2d8305bd594d2e8"
M5_PORTFOLIO_CORE_REVIEW_BASE = "30127f143349645fa1c75d00cf34a4bd3b5e6d03"
M5_PORTFOLIO_CORE_REVIEW_BASE_TREE = "edf04c471782439a78391ce2c7065b99b1dff470"
M5_PORTFOLIO_CORE_FIX_ASSIGNMENT = "5ac931f65264b8cc7b4a77c1fff034814891ee66"
M5_PORTFOLIO_CORE_FIX_ASSIGNMENT_TREE = "d4dab0dc4db1f5ac86a0253b3986b4c2391bf63d"
M5_PORTFOLIO_BRANCH = "c4/m5-2c-vision-portfolio-r1"
M5_PORTFOLIO_C0_DOCS = {
    "AGENTS.md",
    "README.md",
    "docs/TASK_REGISTER.md",
    "docs/decisions/IMPL-005-m5-pilot-knowledge.md",
}
M5_PORTFOLIO_PATHS = M5_PORTFOLIO_C0_DOCS | {
    "backend/src/asm/ai/agent.py",
    "backend/src/asm/ai/contracts.py",
    "backend/src/asm/ai/database.py",
    "backend/src/asm/ai/gateway.py",
    "backend/src/asm/ai/portfolio.py",
    "backend/src/asm/ai/prompts/conversation_v5.txt",
    "backend/src/asm/ai/prompts/vision_v1.txt",
    "backend/src/asm/ai/runtime.py",
    "backend/src/asm/ai/runtime_contracts.py",
    "backend/src/asm/ai/runtime_settings.py",
    "backend/src/asm/ai/schemas/vision_result_v1.json",
    "backend/src/asm/ai/vision.py",
    "backend/src/asm/ai/vision_contracts.py",
    "backend/src/asm/auth/http.py",
    "backend/src/asm/configuration/errors.py",
    "backend/src/asm/files/models.py",
    "backend/src/asm/files/storage.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/knowledge/errors.py",
    "backend/src/asm/messaging/database.py",
    "backend/src/asm/messaging/worker.py",
    "backend/src/asm/portfolio/__init__.py",
    "backend/src/asm/portfolio/errors.py",
    "backend/src/asm/portfolio/http.py",
    "backend/src/asm/portfolio/models.py",
    "backend/src/asm/portfolio/repository.py",
    "backend/src/asm/portfolio/service.py",
    "backend/src/asm/portfolio/storage.py",
    "backend/src/asm/portfolio/validation.py",
    "backend/src/asm/telegram/provisioning.py",
    "backend/src/asm/tenancy/database.py",
    "contracts/openapi.json",
    "docs/tasks/M5_HANDOFF.md",
    "frontend/e2e/portfolio.spec.ts",
    "frontend/src/ConfigurationPanel.test.tsx",
    "frontend/src/ConfigurationPanel.tsx",
    "frontend/src/PortfolioPanel.test.tsx",
    "frontend/src/PortfolioPanel.tsx",
    "frontend/src/configuration-api.test.ts",
    "frontend/src/configuration-api.ts",
    "frontend/src/portfolio-api.test.ts",
    "frontend/src/portfolio-api.ts",
    "frontend/src/portfolio-fixtures.test-helper.ts",
    "frontend/src/style.css",
    "migrations/versions/0021_vision_portfolio.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "scripts/test_browser.sh",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/test_auth_contract.py",
    "tests/test_foundation.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_portfolio_api_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m1_3_http_contract.py",
    "tests/test_m4_probe.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_telegram_egress_migration.py",
    "tests/test_telegram_egress.py",
    "tests/test_m5_portfolio_auth_boundary.py",
    "tests/test_m5_portfolio_context.py",
    "tests/test_m5_portfolio_migrations.py",
    "tests/test_m5_portfolio_postgres.py",
    "tests/test_m5_portfolio_runtime.py",
    "tests/test_m5_portfolio_runtime_postgres.py",
    "tests/test_m5_portfolio_storage_postgres.py",
    "tests/test_m5_portfolio_unit.py",
    "tests/test_m5_vision_pixels.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_tenancy_postgres.py",
    "backend/src/asm/files/config.py",
    "compose.browser.yaml",
    "scripts/check_browser_compose.py",
    "tests/test_browser_compose.py",
    "tests/test_m2_2_media.py",
    "frontend/src/App.tsx",
    "frontend/src/App.test.tsx",
    "frontend/src/MessagingPanel.tsx",
    "frontend/src/MessagingPanel.test.tsx",
}

M5_DELIVERY_BASE = "8d98593bc739666176968c5d76b9c01a2a711686"
M5_DELIVERY_TREE = "a14ed9b69e3529ac060bc015b9a24dcea515ef9b"
M5_DELIVERY_ASSIGNMENT = "63bb7147ec899eda1a538388aff18a01fc054e57"
M5_DELIVERY_ASSIGNMENT_TREE = "9de6138d28298cb2ece968fee472e5bca78994d5"
M5_DELIVERY_SCOPE_AMENDMENT = "37a92eece23452ac8d8715efa078db34d9cc10ff"
M5_DELIVERY_SCOPE_AMENDMENT_TREE = "130f9466bea8e0e15feb537b5b1e6f817cc883ef"
M5_DELIVERY_SCOPE_AMENDMENT_02 = "55a6f09cacecc85490e79d096b48a433932fd746"
M5_DELIVERY_SCOPE_AMENDMENT_02_TREE = "c00bb1334704be2e88031f38d926b01ab720d153"
M5_DELIVERY_SCOPE_AMENDMENT_02_PARENT = "b4871ef1ad5a46ae7244397727f30629957470bb"
M5_DELIVERY_BRANCH = "c3/m5-2d-portfolio-photo-r1"
M5_DELIVERY_C0_DOCS = {
    "docs/TASK_REGISTER.md",
    "README.md",
    "AGENTS.md",
    "docs/decisions/IMPL-005-m5-pilot-knowledge.md",
}
M5_DELIVERY_PATHS = {
    "AGENTS.md",
    "README.md",
    "backend/src/asm/ai/agent.py",
    "backend/src/asm/ai/context.py",
    "backend/src/asm/ai/contracts.py",
    "backend/src/asm/ai/database.py",
    "backend/src/asm/ai/fake.py",
    "backend/src/asm/ai/gateway.py",
    "backend/src/asm/ai/portfolio.py",
    "backend/src/asm/ai/portfolio_delivery.py",
    "backend/src/asm/ai/prompts/conversation_v6.txt",
    "backend/src/asm/ai/provider_runtime.py",
    "backend/src/asm/ai/runtime.py",
    "backend/src/asm/ai/runtime_contracts.py",
    "backend/src/asm/ai/runtime_settings.py",
    "backend/src/asm/ai/schemas/conversation_result_v2.json",
    "backend/src/asm/ai/settings.py",
    "backend/src/asm/billing/models.py",
    "backend/src/asm/conversations/guards.py",
    "backend/src/asm/conversations/http_models.py",
    "backend/src/asm/conversations/material.py",
    "backend/src/asm/conversations/turns.py",
    "backend/src/asm/files/models.py",
    "backend/src/asm/files/storage.py",
    "backend/src/asm/foundation.py",
    "backend/src/asm/messaging/adapter.py",
    "backend/src/asm/messaging/database.py",
    "backend/src/asm/messaging/errors.py",
    "backend/src/asm/messaging/http.py",
    "backend/src/asm/messaging/http_models.py",
    "backend/src/asm/messaging/http_service.py",
    "backend/src/asm/messaging/models.py",
    "backend/src/asm/messaging/policy.py",
    "backend/src/asm/messaging/results.py",
    "backend/src/asm/messaging/worker.py",
    "backend/src/asm/portfolio/delivery.py",
    "backend/src/asm/portfolio/errors.py",
    "backend/src/asm/portfolio/http.py",
    "backend/src/asm/portfolio/models.py",
    "backend/src/asm/portfolio/repository.py",
    "backend/src/asm/portfolio/service.py",
    "backend/src/asm/portfolio/storage.py",
    "backend/src/asm/telegram/adapter.py",
    "backend/src/asm/telegram/client.py",
    "backend/src/asm/telegram/database.py",
    "backend/src/asm/telegram/normalization.py",
    "backend/src/asm/telegram/provisioning.py",
    "contracts/openapi.json",
    "docs/TASK_REGISTER.md",
    "docs/decisions/IMPL-005-m5-pilot-knowledge.md",
    "docs/tasks/M5_HANDOFF.md",
    "frontend/e2e/messaging.spec.ts",
    "frontend/e2e/portfolio-delivery.spec.ts",
    "frontend/e2e/portfolio.spec.ts",
    "frontend/src/MessagingPanel.test.tsx",
    "frontend/src/MessagingPanel.tsx",
    "frontend/src/messaging-api.test.ts",
    "frontend/src/messaging-api.ts",
    "frontend/src/messaging-fixtures.test-helper.ts",
    "frontend/src/portfolio-api.test.ts",
    "frontend/src/portfolio-api.ts",
    "frontend/src/portfolio-fixtures.test-helper.ts",
    "frontend/src/style.css",
    "migrations/versions/0022_portfolio_delivery.py",
    "scripts/m2_4_browser_fixture.py",
    "scripts/m4_runtime_db.py",
    "scripts/native_context_db_catalog.py",
    "scripts/prepare_telegram_egress.py",
    "scripts/test_telegram_egress.sh",
    "tests/fixtures/businesses.v1.json",
    "tests/generic_pg_schema.py",
    "tests/m5_knowledge_search_fixtures.py",
    "tests/m5_portfolio_delivery_fixtures.py",
    "tests/m5_portfolio_fixtures.py",
    "tests/test_foundation.py",
    "tests/test_m2_3_db_postgres.py",
    "tests/test_m2_3_schema_postgres.py",
    "tests/test_m2_3_setup.py",
    "tests/test_m2_4_browser_fixture.py",
    "tests/test_m3_1_guards_migrations.py",
    "tests/test_m3_1_native_context_postgres.py",
    "tests/test_m3_1_native_context_runtime_postgres.py",
    "tests/test_m3_2_escalations_migrations.py",
    "tests/test_m4_agent.py",
    "tests/test_m4_delivery.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_gateway.py",
    "tests/test_m4_gateway_failures.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights.py",
    "tests/test_m4_runtime_database.py",
    "tests/test_m4_runtime_db_runner.py",
    "tests/test_m4_runtime_migrations.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m5_configuration_postgres.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
    "tests/test_m5_portfolio_auth_boundary.py",
    "tests/test_m5_portfolio_context.py",
    "tests/test_m5_portfolio_delivery.py",
    "tests/test_m5_portfolio_delivery_migrations.py",
    "tests/test_m5_portfolio_delivery_postgres.py",
    "tests/test_m5_portfolio_delivery_transport.py",
    "tests/test_m5_portfolio_migrations.py",
    "tests/test_m5_portfolio_runtime.py",
    "tests/test_native_context_db_runner.py",
    "tests/test_postgres.py",
    "tests/test_m1_3_c0_acceptance.py",
    "tests/test_telegram_egress.py",
    "tests/test_telegram_egress_migration.py",
    "tests/test_telegram_egress_postgres.py",
    "tests/test_tenancy_postgres.py",
}

M5_FOUNDATION_BASE = "84ad8e4c954005801f115aa8e6c0c6f7edef40db"
M5_FOUNDATION_TREE = "bf8992e20260e56f8d84884fc65fa3febcafc053"
M5_FOUNDATION_ASSIGNMENT = "eb64476e9c399eaefe8d6eaf3889098c04e949dd"
M5_FOUNDATION_ASSIGNMENT_TREE = "d2c67aa516bcbbd353ad2eea9d15b0f7eb83b4cf"
M5_FOUNDATION_BRANCH = "c4/m5-2c-foundation-budget-r1"
M5_FOUNDATION_C0_DOCS = {
    "AGENTS.md",
    "README.md",
    "docs/TASK_REGISTER.md",
    "docs/decisions/IMPL-005-m5-pilot-knowledge.md",
}
M5_FOUNDATION_PATHS = M5_FOUNDATION_C0_DOCS | {
    "docs/tasks/M5_HANDOFF.md",
    ".github/workflows/ci.yml",
    "scripts/native_context_db_catalog.py",
    "tests/test_native_context_db_runner.py",
    "scripts/m4_runtime_db.py",
    "tests/test_m4_runtime_db_runner.py",
}

DB_IMAGE = (
    "pgvector/pgvector@sha256:2ba9ca5f2e7daa0f0e7723cba1ee9167bab54efd3640516a44ac1a928dd67e7a"
)
MODULES = [
    "tests/test_m4_runtime_postgres.py",
    "tests/test_m4_delivery_postgres.py",
    "tests/test_m4_schema_postgres.py",
    "tests/test_m4_polza_runtime_postgres.py",
    "tests/test_m4_reply_rights_postgres.py",
    "tests/test_m5_knowledge_postgres.py",
    "tests/test_m5_knowledge_runtime_postgres.py",
]
CURRENT_NATIVE_MODULE = "tests/test_m3_1_native_context_runtime_postgres.py"
# Exactly the six R1 cases blocked by the current0015 schema prerequisite.
# In full CI they remain in the complete native lane, outside the M4 partition.
CURRENT_NATIVE_NODES = [
    CURRENT_NATIVE_MODULE + "::test_native_host_" + name
    for name in (
        "policy_enable_noop_pause_old_replay_and_current",
        "policy_wrong_cas_and_key_conflict_roll_back[stale]",
        "policy_wrong_cas_and_key_conflict_roll_back[key]",
        "policy_catalog_drift_refuses_without_new_authority",
        "committed_receipt_survives_current_failure_then_read_only_retry",
        "unreadable_result_rolls_back_real_capability",
    )
]
COMMAND_REPORT = "runtime-command"
SUMMARY_REPORT = "runtime-summary.json"
COLLECTED = []
DOCKER = ["docker", "--host", "unix:///var/run/docker.sock"]
CASE = None
CASES = []
EVENT_LIMIT = 8192
PROBE_CONSTRAINTS = {
    "messaging_jobs_telegram_probe_check",
    "messaging_jobs_telegram_probe_generation_check",
    "messaging_jobs_telegram_probe_version_check",
}


class Refusal(RuntimeError):
    """A known carrier predicate, safe to preserve without exception values."""


def require(condition, code):
    if not condition:
        raise Refusal(code)


def failure_details(error):
    return {
        "error_type": type(error).__name__[:80],
        "code": str(error)
        if isinstance(error, Refusal) and re.fullmatch(r"[A-Z0-9_]{1,80}", str(error))
        else "OPERATION_FAILED",
        "frames": [
            {
                "file": Path(frame.filename).name[:120],
                "function": frame.name[:120],
                "line": frame.lineno,
            }
            for frame in traceback.extract_tb(error.__traceback__, limit=-8)
        ],
    }


def case_failure_details(excinfo):
    """Keep only bounded locations and known SQL diagnostics, never exception values."""
    from asm.messaging.errors import MessagingError
    from sqlalchemy.exc import DBAPIError

    data = {"exception_type": excinfo.typename[:80]}
    error = excinfo.value
    if isinstance(error, MessagingError):
        data["error_code"] = error.code.value
    if isinstance(error, DBAPIError):
        sqlstate = getattr(error.orig, "sqlstate", None)
        if type(sqlstate) is str and re.fullmatch(r"[0-9A-Z]{5}", sqlstate):
            data["sqlstate"] = sqlstate
        constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
        if type(constraint) is str and constraint in PROBE_CONSTRAINTS:
            data["constraint_name"] = constraint
    frames = traceback.extract_tb(error.__traceback__)
    data["frames"] = [
        {"file": Path(f.filename).name[:120], "function": f.name[:120], "line": f.lineno}
        for f in frames[-12:]
    ]
    application = []
    root = Path(__file__).resolve().parents[1]
    for frame in frames:
        try:
            path = Path(frame.filename).resolve().relative_to(root).as_posix()
        except ValueError:
            continue
        if (
            (path.startswith("backend/src/asm/") or path.startswith("tests/"))
            and path.endswith(".py")
            and len(path) <= 180
            and re.fullmatch(r"[A-Za-z0-9_<>]{1,120}", frame.name)
        ):
            location = {"file": path, "function": frame.name, "line": frame.lineno}
            if location not in application:
                application.append(location)
    data["application_frames"] = application[-8:]
    return data


def evidence_path():
    return Path(os.environ.get("ASM_M4_EVIDENCE", "/evidence"))


def delivery_scope_amendment():
    return {
        "sha": M5_DELIVERY_SCOPE_AMENDMENT,
        "tree": M5_DELIVERY_SCOPE_AMENDMENT_TREE,
        "parent": M5_DELIVERY_ASSIGNMENT,
    }


def delivery_scope_amendment_02():
    return {
        "sha": M5_DELIVERY_SCOPE_AMENDMENT_02,
        "tree": M5_DELIVERY_SCOPE_AMENDMENT_02_TREE,
        "parent": M5_DELIVERY_SCOPE_AMENDMENT_02_PARENT,
    }


def source_tree_from_evidence(path=None):
    """Bind the DB-only fixture to this executor's checked source, without Git in the image."""

    path = path or evidence_path() / "source.json"

    def unique_object(pairs):
        value = {}
        for key, item in pairs:
            require(key not in value, "SOURCE_IDENTITY_DUPLICATE_KEY")
            value[key] = item
        return value

    try:
        with path.open("rb") as stream:
            raw = stream.read(65537)
        require(len(raw) <= 65536, "SOURCE_IDENTITY_TOO_LARGE")
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    except OSError:
        raise RuntimeError("SOURCE_IDENTITY_MISSING") from None
    except (UnicodeDecodeError, ValueError):
        raise RuntimeError("SOURCE_IDENTITY_MALFORMED") from None
    keys = {
        "base",
        "base_tree",
        "source",
        "tree",
        "paths",
        "run_id",
        "attempt",
        "event",
        "branch",
        "pins",
        "uv_lock_sha256",
    }
    require(type(value) is dict, "SOURCE_IDENTITY_SHAPE")
    scheduling = scheduling_source(branch=value.get("branch"))
    m6_4b = value.get("branch") == M6_4B_BRANCH
    m6_intents = value.get("branch") == M6_INTENTS_BRANCH
    m6_acceptance = value.get("branch") == M6_ACCEPTANCE_BRANCH
    m6_quote = value.get("branch") == M6_QUOTE_BRANCH
    m6_decision = value.get("branch") == M6_DECISION_BRANCH
    m6_pricing = value.get("branch") == M6_PRICING_BRANCH
    m6_assessment = value.get("branch") == M6_ASSESSMENT_BRANCH
    m6_request = value.get("branch") == M6_REQUEST_BRANCH
    plan = plan_for_branch(value.get("branch"))
    v7_fix = value.get("branch") == M5_V7_FIX_BRANCH
    intake = value.get("branch") == M5_INTAKE_BRANCH
    delivery = value.get("branch") == M5_DELIVERY_BRANCH
    if v7_fix:
        keys.update({"v7_fix_assignment", "v7_fix_candidate"})
    if plan:
        keys.add(plan.candidate_key)
    if scheduling:
        keys.update({scheduling.prefix + "_assignment", scheduling.prefix + "_candidate"})
    if m6_4b:
        keys.update({"m6_4b_assignment", "m6_4b_candidate"})
    if m6_intents:
        keys.update({"m6_intents_assignment", "m6_intents_candidate"})
    if m6_acceptance:
        keys.update({"m6_acceptance_assignment", "m6_acceptance_candidate"})
    if m6_quote:
        keys.update({"m6_quote_assignment", "m6_quote_candidate"})
    if m6_decision:
        keys.update({"m6_decision_assignment", "m6_decision_candidate"})
    if m6_pricing:
        keys.update({"m6_pricing_assignment", "m6_pricing_candidate"})
    if m6_assessment:
        keys.update({"m6_assessment_assignment", "m6_assessment_candidate"})
    if m6_request:
        keys.update({"m6_request_assignment", "m6_request_candidate"})
    if intake:
        keys.add("intake_assignment")
        keys.add("intake_scope_amendment")
    if delivery:
        keys.add("scope_amendment")
        keys.add("scope_amendment_02")
    require(set(value) == keys, "SOURCE_IDENTITY_SHAPE")
    if (
        scheduling
        or m6_4b
        or m6_intents
        or m6_acceptance
        or m6_quote
        or m6_decision
        or m6_pricing
        or m6_assessment
        or m6_request
    ):
        if scheduling:
            prefix, assignment = scheduling.prefix, scheduling.proof()
        elif m6_4b:
            prefix, assignment = "m6_4b", m6_4b_assignment_proof()
        elif m6_intents:
            prefix, assignment = "m6_intents", m6_intents_assignment_proof()
        elif m6_acceptance:
            prefix, assignment = "m6_acceptance", m6_acceptance_assignment_proof()
        elif m6_quote:
            prefix, assignment = "m6_quote", m6_quote_assignment_proof()
        elif m6_decision:
            prefix, assignment = "m6_decision", m6_decision_assignment_proof()
        elif m6_pricing:
            prefix, assignment = "m6_pricing", m6_pricing_assignment_proof()
        elif m6_assessment:
            prefix, assignment = "m6_assessment", m6_assessment_assignment_proof()
        else:
            prefix, assignment = "m6_request", m6_request_assignment_proof()
        require(
            value[prefix + "_assignment"] == assignment,
            f"SOURCE_IDENTITY_{prefix.upper()}_ASSIGNMENT",
        )
        candidate = value[prefix + "_candidate"]
        require(
            type(candidate) is dict
            and set(candidate) == {"sha", "tree", "merge_parents"}
            and type(candidate["sha"]) is str
            and re.fullmatch(r"[0-9a-f]{40}", candidate["sha"])
            and candidate["sha"] not in (assignment["parent"], assignment["sha"], value["source"])
            and candidate["tree"] == value["tree"]
            and candidate["merge_parents"] == [assignment["parent"], candidate["sha"]],
            f"SOURCE_IDENTITY_{prefix.upper()}_CANDIDATE",
        )
    if v7_fix:
        require(
            value["v7_fix_assignment"] == v7_fix_assignment_proof(),
            "SOURCE_IDENTITY_V7_FIX_ASSIGNMENT",
        )
    if plan or v7_fix:
        candidate = value[plan.candidate_key if plan else "v7_fix_candidate"]
        candidate_base = plan.base if plan else M5_V7_FIX_BASE
        initial = plan.initial if plan else M5_V7_FIX_ASSIGNMENT
        require(
            type(candidate) is dict
            and set(candidate) == {"sha", "tree", "merge_parents"}
            and type(candidate["sha"]) is str
            and re.fullmatch(r"[0-9a-f]{40}", candidate["sha"])
            and candidate["sha"] not in (candidate_base, initial, value["source"])
            and candidate["tree"] == value["tree"]
            and candidate["merge_parents"] == [candidate_base, candidate["sha"]],
            f"SOURCE_IDENTITY_{plan.prefix if plan else 'V7_FIX'}_CANDIDATE",
        )
    if intake:
        require(
            value["intake_assignment"] == intake_assignment_proof(),
            "SOURCE_IDENTITY_INTAKE_ASSIGNMENT",
        )
        require(
            type(value["intake_scope_amendment"]) is dict
            and value["intake_scope_amendment"] == intake_scope_amendment_proof(),
            "SOURCE_IDENTITY_INTAKE_SCOPE_AMENDMENT",
        )
    if delivery:
        require(
            type(value["scope_amendment"]) is dict
            and value["scope_amendment"] == delivery_scope_amendment(),
            "SOURCE_IDENTITY_SCOPE_AMENDMENT",
        )
        require(
            type(value["scope_amendment_02"]) is dict
            and value["scope_amendment_02"] == delivery_scope_amendment_02(),
            "SOURCE_IDENTITY_SCOPE_AMENDMENT_02",
        )
    foundation_budget = value["branch"] == M5_FOUNDATION_BRANCH
    planning = value["branch"] == M5_PLAN_BRANCH
    configuration = value["branch"] == M5_CONFIGURATION_BRANCH
    knowledge = value["branch"] == M5_KNOWLEDGE_BRANCH
    portfolio = value["branch"] == M5_PORTFOLIO_BRANCH
    search = value["branch"] == M5_SEARCH_BRANCH
    capability = value["branch"] == M5_CAPABILITY_BRANCH
    base, base_tree = (
        (scheduling.base, scheduling.base_tree)
        if scheduling
        else (M6_4B_BASE, M6_4B_TREE)
        if m6_4b
        else (M6_INTENTS_BASE, M6_INTENTS_TREE)
        if m6_intents
        else (M6_ACCEPTANCE_BASE, M6_ACCEPTANCE_TREE)
        if m6_acceptance
        else (M6_QUOTE_BASE, M6_QUOTE_TREE)
        if m6_quote
        else (M6_DECISION_BASE, M6_DECISION_TREE)
        if m6_decision
        else (M6_PRICING_BASE, M6_PRICING_TREE)
        if m6_pricing
        else (M6_ASSESSMENT_BASE, M6_ASSESSMENT_TREE)
        if m6_assessment
        else (M6_REQUEST_BASE, M6_REQUEST_TREE)
        if m6_request
        else (plan.base, plan.base_tree)
        if plan
        else (M5_V7_FIX_BASE, M5_V7_FIX_TREE)
        if v7_fix
        else (M5_INTAKE_BASE, M5_INTAKE_TREE)
        if intake
        else (M5_DELIVERY_BASE, M5_DELIVERY_TREE)
        if delivery
        else (M5_FOUNDATION_BASE, M5_FOUNDATION_TREE)
        if foundation_budget
        else (M5_PORTFOLIO_BASE, M5_PORTFOLIO_TREE)
        if portfolio
        else (M5_SEARCH_BASE, M5_SEARCH_TREE)
        if search
        else (M5_CAPABILITY_BASE, M5_CAPABILITY_TREE)
        if capability
        else (M5_KNOWLEDGE_BASE, M5_KNOWLEDGE_TREE)
        if knowledge
        else (M5_CONFIGURATION_BASE, M5_CONFIGURATION_TREE)
        if configuration
        else (M5_PLAN_BASE, M5_PLAN_TREE)
        if planning
        else (BASE, BASE_TREE)
    )
    expected = {
        name: os.environ.get("ASM_M4_" + name)
        for name in ("SOURCE_SHA", "SOURCE_TREE", "RUN_ID", "RUN_ATTEMPT")
    }
    require(
        all(
            type(expected[k]) is str and re.fullmatch(r"[0-9a-f]{40}", expected[k])
            for k in ("SOURCE_SHA", "SOURCE_TREE")
        )
        and type(expected["RUN_ID"]) is str
        and re.fullmatch(r"[1-9][0-9]{0,19}", expected["RUN_ID"])
        and expected["RUN_ATTEMPT"] == "1",
        "SOURCE_IDENTITY_ENVIRONMENT",
    )
    require(
        all(
            type(value[k]) is str and re.fullmatch(r"[0-9a-f]{40}", value[k])
            for k in ("base", "base_tree", "source", "tree")
        )
        and value["base"] == base
        and value["base_tree"] == base_tree
        and value["source"] == expected["SOURCE_SHA"]
        and value["source"] != base
        and value["tree"] == expected["SOURCE_TREE"]
        and (
            value["branch"] == BRANCH
            and value["event"] in {"pull_request", "push"}
            or value["branch"] == TARGETED_BRANCH
            and value["event"] == "push"
            or planning
            and value["event"] == "pull_request"
            or configuration
            and value["event"] in {"pull_request", "push"}
            or knowledge
            and value["event"] in {"pull_request", "push"}
            or capability
            and value["event"] in {"pull_request", "push"}
            or search
            and value["event"] in {"pull_request", "push"}
            or (
                intake
                or v7_fix
                or plan
                or m6_request
                or m6_assessment
                or m6_pricing
                or m6_decision
                or m6_quote
                or m6_acceptance
                or m6_intents
                or m6_4b
                or scheduling
            )
            and value["event"] in {"pull_request", "push"}
            or delivery
            and value["event"] in {"pull_request", "push"}
            or foundation_budget
            and value["event"] in {"pull_request", "push"}
            or portfolio
            and value["event"] in {"pull_request", "push"}
        )
        and type(value["attempt"]) is int
        and value["attempt"] == 1
        and value["run_id"] == expected["RUN_ID"],
        "SOURCE_IDENTITY_MISMATCH",
    )
    paths = value["paths"]
    require(
        type(paths) is list
        and bool(paths)
        and all(type(p) is str for p in paths)
        and paths == sorted(set(paths))
        and type(value["pins"]) is dict
        and value["pins"].get("DB_IMAGE") == DB_IMAGE
        and all(type(k) is str and type(v) is str for k, v in value["pins"].items())
        and type(value["uv_lock_sha256"]) is str
        and re.fullmatch(r"[0-9a-f]{64}", value["uv_lock_sha256"]),
        "SOURCE_IDENTITY_SHAPE",
    )
    if scheduling:
        changed = set(paths) - scheduling.docs
        require(
            scheduling.docs < set(paths)
            and (scheduling.migration is None or scheduling.migration in changed)
            and scheduling.permits(changed),
            "SOURCE_IDENTITY_WRITE_SET",
        )
    elif m6_4b:
        require(
            M6_4B_DOCS < set(paths) <= M6_4B_DOCS | M6_4B_IMPLEMENTATION_PATHS,
            "SOURCE_IDENTITY_WRITE_SET",
        )
    elif m6_intents:
        require(
            M6_INTENTS_DOCS | {M6_INTENTS_MIGRATION}
            <= set(paths)
            <= M6_INTENTS_DOCS | M6_INTENTS_IMPLEMENTATION_PATHS,
            "SOURCE_IDENTITY_WRITE_SET",
        )
    elif m6_acceptance:
        require(
            M6_ACCEPTANCE_DOCS | {M6_ACCEPTANCE_MIGRATION}
            <= set(paths)
            <= M6_ACCEPTANCE_DOCS | M6_ACCEPTANCE_IMPLEMENTATION_PATHS,
            "SOURCE_IDENTITY_WRITE_SET",
        )
    elif m6_quote:
        require(
            M6_QUOTE_DOCS | {M6_QUOTE_MIGRATION}
            <= set(paths)
            <= M6_QUOTE_DOCS | M6_QUOTE_IMPLEMENTATION_PATHS,
            "SOURCE_IDENTITY_WRITE_SET",
        )
    elif m6_decision:
        require(
            M6_DECISION_DOCS | {M6_DECISION_MIGRATION}
            <= set(paths)
            <= M6_DECISION_DOCS | M6_DECISION_IMPLEMENTATION_PATHS,
            "SOURCE_IDENTITY_WRITE_SET",
        )
    elif m6_pricing:
        require(
            M6_PRICING_DOCS | {M6_PRICING_MIGRATION}
            <= set(paths)
            <= M6_PRICING_DOCS | M6_PRICING_IMPLEMENTATION_PATHS,
            "SOURCE_IDENTITY_WRITE_SET",
        )
    elif m6_assessment:
        require(
            M6_ASSESSMENT_DOCS | {M6_ASSESSMENT_MIGRATION}
            <= set(paths)
            <= M6_ASSESSMENT_DOCS | M6_ASSESSMENT_IMPLEMENTATION_PATHS,
            "SOURCE_IDENTITY_WRITE_SET",
        )
    elif m6_request:
        require(
            M6_REQUEST_DOCS | {M6_REQUEST_MIGRATION}
            <= set(paths)
            <= M6_REQUEST_DOCS | M6_REQUEST_IMPLEMENTATION_PATHS,
            "SOURCE_IDENTITY_WRITE_SET",
        )
    elif plan:
        require(set(paths) <= plan.paths, "SOURCE_IDENTITY_WRITE_SET")
    elif v7_fix:
        require(M5_V7_FIX_DOCS <= set(paths) <= M5_V7_FIX_PATHS, "SOURCE_IDENTITY_WRITE_SET")
    elif intake:
        require(set(paths) <= M5_INTAKE_PATHS, "SOURCE_IDENTITY_WRITE_SET")
    elif delivery:
        require(set(paths) <= M5_DELIVERY_PATHS, "SOURCE_IDENTITY_WRITE_SET")
    elif foundation_budget:
        require(set(paths) <= M5_FOUNDATION_PATHS, "SOURCE_IDENTITY_WRITE_SET")
    elif portfolio:
        require(set(paths) <= M5_PORTFOLIO_PATHS, "SOURCE_IDENTITY_WRITE_SET")
    elif search:
        require(set(paths) <= M5_SEARCH_PATHS, "SOURCE_IDENTITY_WRITE_SET")
    elif capability:
        require(set(paths) <= M5_CAPABILITY_PATHS, "SOURCE_IDENTITY_WRITE_SET")
    elif planning:
        require(set(paths) <= M5_PLAN_PATHS, "SOURCE_IDENTITY_WRITE_SET")
    elif configuration:
        require(set(paths) <= M5_CONFIGURATION_PATHS, "SOURCE_IDENTITY_WRITE_SET")
    elif knowledge:
        require(set(paths) <= M5_KNOWLEDGE_PATHS, "SOURCE_IDENTITY_WRITE_SET")
    return value["tree"]


def write(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")
    temporary.replace(path)


def preparation(stage, **facts):
    """Record only bounded synthetic preparation identities, never claims or snapshots."""
    if CASE is None:
        return
    if len(CASE["events"]) >= EVENT_LIMIT:
        CASE["overflow"] += 1
        return
    if stage not in {
        "INGRESS",
        "RECONCILE",
        "RESUME",
        "AI_INGRESS",
        "PRE_SEAL",
        "POST_SEAL",
        "SOURCE_CLAIM",
        "ENQUEUE",
        "AI_CLAIM",
        "PREPARE",
        "PREPARED",
        "STALE_REVISION_REJECTED",
        "DOWNGRADE_READY",
        "SELECTION",
        "MODEL_ENTER",
        "TIMEOUT",
        "REPLAY",
        "SEND",
        "STALE_OBSERVATION",
        "SEND_ATTEMPT",
        "SEND_REPLAY",
        "OLD_CHECK_REJECTION",
    }:
        CASE["invalid_fields"] += 1
        return
    event = {"stage": stage}
    for name, value in facts.items():
        if (
            name
            in {
                "workspace_id",
                "connection_id",
                "conversation_id",
                "turn_id",
                "source_job_id",
                "job_id",
                "run_id",
            }
            and type(value) is UUID
        ):
            event[name] = str(value)
        elif (
            name in {"before_revision", "turn_revision"}
            and type(value) is int
            and 0 < value <= 9223372036854775807
        ):
            event[name] = value
        elif (
            name == "state"
            and type(value) is str
            and value in {"COLLECTING", "WAITING_MEDIA", "READY", "FAILED"}
        ):
            event[name] = value
        elif name == "selected_kind" and (
            value is None or type(value) is str and value in {"reply", "handoff", "no_reply"}
        ):
            event[name] = value
        elif (
            name in {"call_count", "reservation_count", "observe_count", "send_count"}
            and type(value) is int
            and 0 <= value <= 2
        ):
            event[name] = value
        elif (
            name
            in {
                "adapter_entered",
                "adapter_cancelled",
                "has_result",
                "has_outbox",
                "reserve_held",
                "completion_unknown_metering",
                "send_completed",
            }
            and type(value) is bool
        ):
            event[name] = value
        elif (
            name == "job_state"
            and type(value) is str
            and value in {"READY", "RUNNING", "SUCCEEDED", "DEAD"}
        ):
            event[name] = value
        elif name == "error_code" and (
            value is None
            or type(value) is str
            and value
            in {
                "DEPENDENCY_UNAVAILABLE",
                "UNKNOWN_EXTERNAL_RESULT",
                "NOT_ALLOWED",
                "STALE_CLAIM",
                "AI_STALE",
                "AI_BUDGET",
                "AI_INCOMPLETE",
                "TIMEOUT",
                "CANCELLED",
            }
        ):
            event[name] = value
        elif name == "constraint_name" and type(value) is str and value in PROBE_CONSTRAINTS:
            event[name] = value
        elif name == "sqlstate" and type(value) is str and value == "23514":
            event[name] = value
        else:
            CASE["invalid_fields"] += 1
            return
    CASE["events"].append(event)
    flush_cases()


if os.environ.get("ASM_M4_PG_PLUGIN") == "1":
    import pytest

    def pytest_collection_modifyitems(session, config, items):
        global COLLECTED
        COLLECTED = [item.nodeid for item in items]
        write(evidence_path() / "collected.json", COLLECTED)
        validate_collection(COLLECTED)
        if os.environ.get("ASM_M4_CURRENT_NATIVE") == "1":
            guard_current_native(items)

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_setup(item):
        global CASE
        CASE = {
            "nodeid": item.nodeid,
            "events": [],
            "overflow": 0,
            "invalid_fields": 0,
            "phases": [],
        }
        CASES.append(CASE)
        active_case("setup")

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_call(item):
        active_case("call")

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_teardown(item):
        active_case("teardown")

    @pytest.hookimpl(hookwrapper=True, tryfirst=True)
    def pytest_runtest_makereport(item, call):
        result = yield
        report = result.get_result()
        data = {
            "phase": report.when,
            "outcome": report.outcome,
            "duration_seconds": report.duration,
            "xfail": hasattr(report, "wasxfail"),
        }
        if call.excinfo is not None:
            data.update(case_failure_details(call.excinfo))
            # Preserve failure and stack locations, never exception values,
            # cookies, query parameters, fixture reprs, captured logs or DSNs.
            report.longrepr = json.dumps(data, sort_keys=True)
        report.sections = []
        report.user_properties = []
        CASE["phases"].append(data)
        flush_cases()
        if report.when == "teardown":
            write(
                evidence_path() / "active-case.json", {"nodeid": item.nodeid, "phase": "completed"}
            )

    def pytest_collectreport(report):
        if report.failed:
            report.longrepr = "M4_OBSERVATION_COLLECTION_FAILED"
        report.sections = []

    def pytest_sessionfinish(session, exitstatus):
        flush_cases()
        summary = summarize(CASES, COLLECTED, int(exitstatus))
        write(evidence_path() / SUMMARY_REPORT, summary)
        if summary["result"] != "PASS" and session.exitstatus == 0:
            session.exitstatus = 1


def validate_collection(actual):
    expected = json.loads((evidence_path() / "inventory.json").read_text())["nodeids"]
    require(
        bool(actual) and actual == expected and len(set(actual)) == len(actual),
        "SOURCE_COLLECTION_MISMATCH",
    )


def native_identity():
    """The native reset runs only in the namespace of our fresh owned server."""
    import psycopg
    from sqlalchemy.engine import make_url

    admin = make_url(os.environ["ASM_NATIVE_TEST_ADMIN_URL"])
    require(
        os.environ.get("ASM_NATIVE_TEST_ALLOW_RESET") == "1"
        and admin.host == "127.0.0.1"
        and admin.port == 5432
        and admin.database == "postgres"
        and admin.username == "asm_admin",
        "CURRENT_NATIVE_ADMIN_TARGET",
    )
    for key, user in (
        ("ASM_DATABASE_URL", "asm_runtime"),
        ("ASM_MIGRATION_DATABASE_URL", "asm_migrator"),
    ):
        url = make_url(os.environ[key])
        require(
            (url.host, url.port, url.database, url.username)
            == (admin.host, admin.port, "asm_test", user),
            "CURRENT_NATIVE_TARGET",
        )
    with psycopg.connect(admin.render_as_string(hide_password=False), connect_timeout=5) as c:
        c.execute("SET LOCAL statement_timeout='5s'")
        row = c.execute(
            "SELECT system_identifier::text,pg_postmaster_start_time()::text,current_setting('server_version_num'),session_user,current_database() FROM pg_control_system()"
        ).fetchone()
    require(row[2:] == ("180006", "asm_admin", "postgres"), "CURRENT_NATIVE_SERVER")
    return {"system_identifier": row[0], "postmaster_start": row[1], "server_version_num": row[2]}


def guard_current_native(items):
    from scripts import native_context_db_catalog as catalog

    require([item.nodeid for item in items] == CURRENT_NATIVE_NODES, "CURRENT_NATIVE_SELECTION")
    module = sys.modules["test_m3_1_native_context_postgres"]
    native = inspect.unwrap(module.native)
    original = module.reset_disposable
    original_identity = module.source_tree_identity
    require(
        Path(original.__code__.co_filename).resolve() == catalog.ROOT / catalog.MODULES[1]
        and native.__globals__ is vars(module)
        and inspect.isfunction(original_identity)
        and original_identity.__name__ == "source_tree_identity"
        and Path(original_identity.__code__.co_filename).resolve()
        == catalog.ROOT / catalog.MODULES[1]
        and original_identity.__globals__ is vars(module)
        and native.__globals__["source_tree_identity"] is original_identity
        and all(
            inspect.unwrap(item._fixtureinfo.name2fixturedefs["native"][-1].func) is native
            for item in items
        ),
        "CURRENT_NATIVE_RESET_IMPLEMENTATION",
    )
    baseline = json.loads((evidence_path() / "native-owner.json").read_text())
    proofs = []
    identities = []

    def checked_source_tree():
        tree, _ = catalog.require_source(catalog.ROOT, os.environ["ASM_M4_SOURCE_SHA"])
        require(tree == source_tree_from_evidence(), "CURRENT_NATIVE_SOURCE")
        return tree

    @functools.wraps(original_identity)
    def checked_identity():
        # The historical fixture writes a temporary Git index. This carrier has
        # a read-only checkout; prove all actual bytes/modes again at point of use.
        tree = checked_source_tree()
        identities.append({"identity": len(identities) + 1, "source_tree": tree})
        write(evidence_path() / "native-identity-proofs.json", identities)
        return tree

    @functools.wraps(original)
    def checked_reset():
        tree = checked_source_tree()
        actual = native_identity()
        require(actual == baseline, "CURRENT_NATIVE_SERVER_CHANGED")
        proofs.append({"reset": len(proofs) + 1, "source_tree": tree, **actual})
        write(evidence_path() / "before-reset-proofs.json", proofs)
        return original()

    module.reset_disposable = checked_reset
    module.source_tree_identity = checked_identity
    write(
        evidence_path() / "fixture-guards.json",
        {
            "nodeids": CURRENT_NATIVE_NODES,
            "reset": catalog.MODULES[1] + "::reset_disposable",
            "source_and_server_before_each_reset": True,
            "identity": catalog.MODULES[1] + "::source_tree_identity",
            "full_source_check_at_identity_use": True,
        },
    )


def summarize(cases, expected, exitstatus):
    complete = (
        bool(expected)
        and [case["nodeid"] for case in cases] == expected
        and all(
            [p["phase"] for p in case["phases"]] == ["setup", "call", "teardown"]
            and all(p["outcome"] in {"passed", "failed"} and not p["xfail"] for p in case["phases"])
            and not case["overflow"]
            and not case["invalid_fields"]
            for case in cases
        )
    )
    passed = (
        complete
        and exitstatus == 0
        and all(p["outcome"] == "passed" for case in cases for p in case["phases"])
    )
    completed = [c["nodeid"] for c in cases if any(p["phase"] == "teardown" for p in c["phases"])]
    started = [c["nodeid"] for c in cases]
    called = [c["nodeid"] for c in cases if any(p["phase"] == "call" for p in c["phases"])]
    return {
        "completed": completed,
        "active": [n for n in started if n not in completed],
        "missing": [n for n in expected if n not in completed],
        "not_reached": [n for n in expected if n not in started],
        "call_reached": called,
        "missing_call_phases": [n for n in expected if n not in called],
        "pytest_exit": exitstatus,
        "cases": len(cases),
        "expected": len(expected),
        "complete": complete,
        "result": "PASS" if passed else "FAIL",
        "scope": "retained0014 and current0015 synthetic application; no live/paid transport",
        "paid_http": 0,
    }


def active_case(phase):
    write(
        evidence_path() / "active-case.json",
        {"nodeid": CASE["nodeid"], "phase": phase, "utc": time.time()},
    )
    flush_cases()


def flush_cases():
    write(
        evidence_path() / "cases.json",
        [{k: v for k, v in case.items() if k not in {"pending", "engine"}} for case in CASES],
    )


def versions():
    import psycopg
    import sqlalchemy
    from sqlalchemy.engine import make_url

    value = {
        "python": platform.python_version(),
        "psycopg": psycopg.__version__,
        "sqlalchemy": sqlalchemy.__version__,
        "libpq": psycopg.pq.version(),
    }
    for kind, env in (("migrator", "ASM_MIGRATION_DATABASE_URL"), ("runtime", "ASM_DATABASE_URL")):
        url = make_url(os.environ[env])
        require(url.database == "asm_test", "VERSION_PROBE_TARGET")
        with psycopg.connect(
            url.set(drivername="postgresql").render_as_string(hide_password=False)
        ) as c:
            identity = c.execute(
                "SELECT session_user,current_user,current_database(),current_setting('server_version'),current_setting('server_version_num')"
            ).fetchone()
            require(identity[:3] == ("asm_" + kind, "asm_" + kind, "asm_test"), "VERSION_IDENTITY")
            require(int(identity[4]) // 10000 == 18, "PG_MAJOR_MISMATCH")
            value[kind] = dict(
                zip(
                    (
                        "session_user",
                        "current_user",
                        "database",
                        "server_version",
                        "server_version_num",
                    ),
                    identity,
                    strict=True,
                )
            )
            if kind == "migrator":
                value["schema"] = c.execute(
                    "SELECT version_num FROM platform.alembic_version"
                ).fetchall()
                require(value["schema"] == [("0014",)], "SCHEMA_MISMATCH")
                value["roles"] = c.execute(
                    "SELECT rolname,rolsuper,rolbypassrls,rolcreaterole,rolcreatedb,rolcanlogin FROM pg_roles WHERE rolname IN ('asm_runtime','asm_migrator') ORDER BY rolname"
                ).fetchall()
                require(
                    [row[0] for row in value["roles"]] == ["asm_migrator", "asm_runtime"]
                    and all(
                        row[1:5] == (False, False, False, False) and row[5]
                        for row in value["roles"]
                    ),
                    "ROLE_MISMATCH",
                )
                value["extensions"] = c.execute(
                    "SELECT extname,extversion FROM pg_extension WHERE extname IN ('vector','btree_gist') ORDER BY extname"
                ).fetchall()
                value["ai_tables"] = c.execute(
                    "SELECT relname,relowner::regrole::text,relrowsecurity,relforcerowsecurity,has_table_privilege('asm_runtime',c.oid,'SELECT,INSERT,UPDATE,DELETE') FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='platform' AND relname IN ('ai_runs','ai_provider_calls') ORDER BY relname"
                ).fetchall()
                require(
                    len(value["ai_tables"]) == 2
                    and all(
                        row[1:] == ("asm_migrator", True, True, False) for row in value["ai_tables"]
                    ),
                    "AI_DDL_SECURITY",
                )
    write(evidence_path() / "database-versions.json", value)


def root_path():
    run, attempt = os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_RUN_ATTEMPT"]
    require(re.fullmatch(r"[1-9][0-9]{0,19}", run) and attempt == "1", "RUN_IDENTITY")
    return Path(os.environ["RUNNER_TEMP"]) / ("m4-runtime-" + run + "-" + attempt)


def v7_fix_assignment_proof():
    return {
        "sha": M5_V7_FIX_ASSIGNMENT,
        "tree": M5_V7_FIX_ASSIGNMENT_TREE,
        "parent": M5_V7_FIX_BASE,
        "paths": sorted(M5_V7_FIX_DOCS),
    }


def commit_parents(revision):
    headers = capture(["git", "cat-file", "commit", revision]).split("\n\n", 1)[0]
    return [
        line.removeprefix("parent ") for line in headers.splitlines() if line.startswith("parent ")
    ]


def v7_fix_event(event):
    if event.get("head_ref") == M5_V7_FIX_BRANCH:
        return True
    if event["ref"] != "refs/heads/main" or event["head"] == M5_V7_FIX_BASE:
        return False
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", M5_V7_FIX_BASE, "HEAD"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    require(result.returncode in (0, 1, 128), "V7_FIX_SOURCE_ANCESTRY")
    return result.returncode == 0


def merge_candidate(event, base, branch, initial, prefix):
    require(
        event["event"] == "pull_request"
        and event.get("head_ref") == branch
        and event.get("base_sha") == base
        or event["event"] == "push"
        and event["ref"] == "refs/heads/main",
        prefix + "_EVENT",
    )
    parents = commit_parents("HEAD")
    require(len(parents) == 2 and parents[0] == base, prefix + "_MERGE_PARENTS")
    candidate = parents[1]
    if event["event"] == "pull_request":
        require(candidate == event["head_sha"], prefix + "_MERGE_CANDIDATE")
    require(
        candidate != initial and capture(["git", "merge-base", initial, candidate]) == initial,
        prefix + "_ASSIGNMENT_ANCESTRY",
    )
    candidate_tree = capture(["git", "rev-parse", candidate + "^{tree}"])
    require(candidate_tree == event["tree"], prefix + "_MERGE_TREE")
    return {"sha": candidate, "tree": candidate_tree, "merge_parents": parents}


def v7_fix_candidate(event):
    return merge_candidate(event, M5_V7_FIX_BASE, M5_V7_FIX_BRANCH, M5_V7_FIX_ASSIGNMENT, "V7_FIX")


def plan_for_branch(branch):
    return next((plan for plan in PLANNING_SOURCES if plan.branch == branch), None)


def plan_for_event(event):
    if event.get("event") == "push" and event["ref"] == "refs/heads/main":
        parents = commit_parents("HEAD")
        return next((plan for plan in PLANNING_SOURCES if parents[:1] == [plan.base]), None)
    return plan_for_branch(event.get("head_ref"))


def m6_request_event(event):
    return event.get("head_ref") == M6_REQUEST_BRANCH or (
        event.get("event") == "push"
        and event["ref"] == "refs/heads/main"
        and commit_parents("HEAD")[:1] == [M6_REQUEST_BASE]
    )


def m6_request_assignment_proof():
    return {
        "sha": M6_REQUEST_ASSIGNMENT,
        "tree": M6_REQUEST_ASSIGNMENT_TREE,
        "parent": M6_REQUEST_BASE,
        "paths": sorted(M6_REQUEST_DOCS),
    }


def m6_request_candidate(event):
    return merge_candidate(
        event, M6_REQUEST_BASE, M6_REQUEST_BRANCH, M6_REQUEST_ASSIGNMENT, "M6_REQUEST"
    )


def m6_assessment_event(event):
    return event.get("head_ref") == M6_ASSESSMENT_BRANCH or (
        event.get("event") == "push"
        and event["ref"] == "refs/heads/main"
        and commit_parents("HEAD")[:1] == [M6_ASSESSMENT_BASE]
    )


def m6_assessment_assignment_proof():
    return {
        "sha": M6_ASSESSMENT_ASSIGNMENT,
        "tree": M6_ASSESSMENT_ASSIGNMENT_TREE,
        "parent": M6_ASSESSMENT_BASE,
        "paths": sorted(M6_ASSESSMENT_DOCS),
    }


def m6_assessment_candidate(event):
    return merge_candidate(
        event, M6_ASSESSMENT_BASE, M6_ASSESSMENT_BRANCH, M6_ASSESSMENT_ASSIGNMENT, "M6_ASSESSMENT"
    )


def require_m11_human_turn_routing_r3(assignment, candidate):
    r2 = M11_HUMAN_TURN_ROUTING_R2
    require(
        capture(["git", "rev-parse", r2 + "^{tree}"]) == M11_HUMAN_TURN_ROUTING_R2_TREE
        and capture(["git", "merge-base", r2, candidate]) == r2,
        "M11_HUMAN_TURN_ROUTING_R2_IDENTITY",
    )
    r2_migration = M11_HUMAN_TURN_ROUTING_R2_MIGRATION
    require(
        capture(["git", "ls-tree", candidate, "--", r2_migration])
        == f"100644 blob {M11_HUMAN_TURN_ROUTING_R2_MIGRATION_BLOB}\t{r2_migration}",
        "M11_HUMAN_TURN_ROUTING_R2_MIGRATION",
    )
    schema_tests = {
        path.removeprefix(r2 + ":")
        for path in capture(
            ["git", "grep", "-l", "-w", "0063", r2, "--", "tests/*.py"]
        ).splitlines()
    }
    after_r2 = {
        path: status
        for status, path in (
            line.split("\t", 1)
            for line in capture(
                ["git", "diff", "--no-renames", "--name-status", r2, candidate]
            ).splitlines()
        )
    }
    migration = M11_HUMAN_TURN_ROUTING_MIGRATION
    require(
        after_r2.get(migration) == "A"
        and after_r2.keys() <= M11_HUMAN_TURN_ROUTING_R3_PATHS | schema_tests
        and all(status == "M" for path, status in after_r2.items() if path != migration),
        "M11_HUMAN_TURN_ROUTING_R3_WRITE_SET",
    )
    pin_0062, pin_0063, pin_0064 = (
        M11_CLIENT_WITHDRAWAL_SCHEMA_PIN.replace(b"0058", version)
        for version in (b"0062", b"0063", b"0064")
    )
    for path in M11_HUMAN_TURN_ROUTING_SCHEMA_FIXTURES:
        revisions = (assignment, r2, candidate)
        original, before, after = (
            subprocess.check_output(["git", "cat-file", "blob", f"{ref}:{path}"], timeout=30)
            for ref in revisions
        )
        require(
            original.count(pin_0062) == before.count(pin_0063) == 1
            and before == original.replace(pin_0062, pin_0063, 1)
            and after == before.replace(pin_0063, pin_0064, 1)
            and all(
                capture(["git", "ls-tree", ref, "--", path]).startswith("100644 blob ")
                for ref in revisions
            ),
            "M11_HUMAN_TURN_ROUTING_FIXTURE_SCHEMA_PIN",
        )
    for path, revision, predecessor in (
        (r2_migration, "0063", "0062"),
        (migration, "0064", "0063"),
    ):
        schema = capture(["git", "show", f"{candidate}:{path}"]).splitlines()
        pins = [line for line in schema if re.match(r"(?:down_)?revision\s*=", line)]
        require(
            pins == [f'revision = "{revision}"', f'down_revision = "{predecessor}"']
            and capture(["git", "ls-tree", candidate, "--", path]).startswith("100644 blob "),
            "M11_HUMAN_TURN_ROUTING_MIGRATION",
        )


def admit_m6_slice_source(
    event,
    evidence,
    *,
    assessment=False,
    pricing=False,
    decision=False,
    quote=False,
    acceptance=False,
    intents=False,
    m6_4b=False,
    scheduling: SchedulingSource | None = None,
):
    require(event["attempt"] == "1", "RUN_ATTEMPT")
    if scheduling:
        prefix, base_tree = scheduling.prefix, scheduling.base_tree
        migration = scheduling.migration
        assignment = scheduling.proof()
        candidate = scheduling.candidate(event)
    elif m6_4b:
        prefix, base_tree = "m6_4b", M6_4B_TREE
        # The accepted base already carries 0031.
        migration, allowed = None, M6_4B_IMPLEMENTATION_PATHS
        assignment = m6_4b_assignment_proof()
        candidate = m6_4b_candidate(event)
    elif intents:
        prefix, base_tree = "m6_intents", M6_INTENTS_TREE
        migration, allowed = M6_INTENTS_MIGRATION, M6_INTENTS_IMPLEMENTATION_PATHS
        assignment = m6_intents_assignment_proof()
        candidate = m6_intents_candidate(event)
    elif acceptance:
        prefix, base_tree = "m6_acceptance", M6_ACCEPTANCE_TREE
        migration, allowed = M6_ACCEPTANCE_MIGRATION, M6_ACCEPTANCE_IMPLEMENTATION_PATHS
        assignment = m6_acceptance_assignment_proof()
        candidate = m6_acceptance_candidate(event)
    elif quote:
        prefix, base_tree = "m6_quote", M6_QUOTE_TREE
        migration, allowed = M6_QUOTE_MIGRATION, M6_QUOTE_IMPLEMENTATION_PATHS
        assignment = m6_quote_assignment_proof()
        candidate = m6_quote_candidate(event)
    elif decision:
        prefix, base_tree = "m6_decision", M6_DECISION_TREE
        migration, allowed = M6_DECISION_MIGRATION, M6_DECISION_IMPLEMENTATION_PATHS
        assignment = m6_decision_assignment_proof()
        candidate = m6_decision_candidate(event)
    elif pricing:
        prefix, base_tree = "m6_pricing", M6_PRICING_TREE
        migration, allowed = M6_PRICING_MIGRATION, M6_PRICING_IMPLEMENTATION_PATHS
        assignment = m6_pricing_assignment_proof()
        candidate = m6_pricing_candidate(event)
    elif assessment:
        prefix, base_tree = "m6_assessment", M6_ASSESSMENT_TREE
        migration, allowed = M6_ASSESSMENT_MIGRATION, M6_ASSESSMENT_IMPLEMENTATION_PATHS
        assignment = m6_assessment_assignment_proof()
        candidate = m6_assessment_candidate(event)
    else:
        prefix, base_tree = "m6_request", M6_REQUEST_TREE
        migration, allowed = M6_REQUEST_MIGRATION, M6_REQUEST_IMPLEMENTATION_PATHS
        assignment = m6_request_assignment_proof()
        candidate = m6_request_candidate(event)
    base, assignment_sha, docs = assignment["parent"], assignment["sha"], set(assignment["paths"])
    require(capture(["git", "rev-parse", base + "^{tree}"]) == base_tree, "BASE_TREE")
    require(
        capture(["git", "rev-parse", assignment_sha + "^{tree}"]) == assignment["tree"]
        and commit_parents(assignment_sha) == [base],
        f"{prefix.upper()}_ASSIGNMENT_IDENTITY",
    )
    diff = ["git", "diff", "--no-renames", "--name-only"]
    require(
        set(capture([*diff, base, assignment_sha]).splitlines()) == docs,
        f"{prefix.upper()}_ASSIGNMENT_WRITE_SET",
    )
    implementation_base = assignment_sha
    if amendment := assignment.get("clarification"):
        implementation_base = amendment["sha"]
        require(
            capture(["git", "rev-parse", implementation_base + "^{tree}"]) == amendment["tree"]
            and commit_parents(implementation_base) == [assignment_sha]
            and amendment["parent"] == assignment_sha,
            f"{prefix.upper()}_CLARIFICATION_IDENTITY",
        )
        amendment_paths = set(amendment["paths"])
        require(
            set(capture([*diff, assignment_sha, implementation_base]).splitlines())
            == amendment_paths,
            f"{prefix.upper()}_CLARIFICATION_WRITE_SET",
        )
        docs |= amendment_paths
    if reproducer := assignment.get("reproducer"):
        implementation_base = reproducer["sha"]
        path = reproducer["path"]
        require(
            capture(["git", "rev-parse", implementation_base + "^{tree}"]) == reproducer["tree"]
            and commit_parents(implementation_base) == [assignment_sha],
            "M11_TURN_VISION_START_IDENTITY",
        )
        require(
            capture([*diff, assignment_sha, implementation_base]).splitlines() == [path]
            and capture(["git", "rev-parse", f"{implementation_base}:{path}"])
            == capture(["git", "rev-parse", f"{reproducer['origin']}:{path}"])
            == reproducer["blob"],
            "M11_TURN_VISION_REPRODUCER_ORIGIN",
        )
        docs.add(path)
    if reproducer_base := assignment.get("reproducer_base"):
        path = reproducer_base["path"]
        require(
            capture(["git", "rev-parse", f"{base}:{path}"])
            == capture(["git", "rev-parse", f"{assignment_sha}:{path}"])
            == reproducer_base["blob"],
            f"{prefix.upper()}_REPRODUCER_BASE",
        )
    implementation = set(capture([*diff, implementation_base, candidate["sha"]]).splitlines())
    if prefix == "m11_replied_client_followup":
        require(implementation.isdisjoint(docs), "M11_REPLIED_CLIENT_FOLLOWUP_ASSIGNMENT_EVIDENCE")
    if prefix == "m11_human_turn_routing":
        require(implementation.isdisjoint(docs), "M11_HUMAN_TURN_ROUTING_ASSIGNMENT_EVIDENCE")
    if prefix == "m11_cancelled_appointment_reminder":
        require(
            implementation.isdisjoint(docs),
            "M11_CANCELLED_APPOINTMENT_REMINDER_ASSIGNMENT_EVIDENCE",
        )
    if prefix == "m11_paid_confirmation_context":
        require(
            implementation.isdisjoint(docs),
            "M11_PAID_CONFIRMATION_CONTEXT_ASSIGNMENT_EVIDENCE",
        )
    require(
        bool(implementation)
        and (migration is None or migration in implementation)
        and (scheduling.permits(implementation) if scheduling else implementation <= allowed),
        f"{prefix.upper()}_WRITE_SET",
    )
    if prefix == "m11_paid_confirmation_context":
        pin = M11_CLIENT_WITHDRAWAL_SCHEMA_PIN.replace(b"0058", b"0060")
        for path in M11_PAID_CONFIRMATION_CONTEXT_SCHEMA_FIXTURES:
            revisions = (assignment_sha, candidate["sha"])
            before, after = (
                subprocess.check_output(["git", "cat-file", "blob", f"{rev}:{path}"], timeout=30)
                for rev in revisions
            )
            require(
                before.count(pin) == 1
                and after == before.replace(pin, pin.replace(b"0060", b"0061"), 1)
                and all(
                    capture(["git", "ls-tree", rev, "--", path]).startswith("100644 blob ")
                    for rev in revisions
                ),
                "M11_PAID_CONFIRMATION_CONTEXT_FIXTURE_SCHEMA_PIN",
            )
        schema = capture(["git", "show", f"{candidate['sha']}:{migration}"]).splitlines()
        pins = [line for line in schema if re.match(r"(?:down_)?revision\s*=", line)]
        require(
            pins == ['revision = "0061"', 'down_revision = "0060"'],
            "M11_PAID_CONFIRMATION_CONTEXT_MIGRATION",
        )
    if prefix == "m11_cancelled_appointment_reminder":
        pin = M11_CLIENT_WITHDRAWAL_SCHEMA_PIN.replace(b"0058", b"0061")
        for path in M11_CANCELLED_APPOINTMENT_REMINDER_SCHEMA_FIXTURES:
            revisions = (assignment_sha, candidate["sha"])
            before, after = (
                subprocess.check_output(["git", "cat-file", "blob", f"{rev}:{path}"], timeout=30)
                for rev in revisions
            )
            require(
                before.count(pin) == 1
                and after == before.replace(pin, pin.replace(b"0061", b"0062"), 1)
                and all(
                    capture(["git", "ls-tree", rev, "--", path]).startswith("100644 blob ")
                    for rev in revisions
                ),
                "M11_CANCELLED_APPOINTMENT_REMINDER_FIXTURE_SCHEMA_PIN",
            )
        schema = capture(["git", "show", f"{candidate['sha']}:{migration}"]).splitlines()
        pins = [line for line in schema if re.match(r"(?:down_)?revision\s*=", line)]
        require(
            pins == ['revision = "0062"', 'down_revision = "0061"'],
            "M11_CANCELLED_APPOINTMENT_REMINDER_MIGRATION",
        )
    if prefix == "m11_replied_client_followup":
        pin = M11_CLIENT_WITHDRAWAL_SCHEMA_PIN.replace(b"0058", b"0064")
        for path in M11_REPLIED_CLIENT_FOLLOWUP_SCHEMA_FIXTURES:
            revisions = (assignment_sha, candidate["sha"])
            before, after = (
                subprocess.check_output(["git", "cat-file", "blob", f"{rev}:{path}"], timeout=30)
                for rev in revisions
            )
            require(
                before.count(pin) == 1
                and after == before.replace(pin, pin.replace(b"0064", b"0065"), 1)
                and all(
                    capture(["git", "ls-tree", rev, "--", path]).startswith("100644 blob ")
                    for rev in revisions
                ),
                "M11_REPLIED_CLIENT_FOLLOWUP_FIXTURE_SCHEMA_PIN",
            )
        schema = capture(["git", "show", f"{candidate['sha']}:{migration}"]).splitlines()
        pins = [line for line in schema if re.match(r"(?:down_)?revision\s*=", line)]
        require(
            pins == ['revision = "0065"', 'down_revision = "0064"']
            and capture(["git", "ls-tree", candidate["sha"], "--", migration]).startswith(
                "100644 blob "
            ),
            "M11_REPLIED_CLIENT_FOLLOWUP_MIGRATION",
        )
    if prefix == "m11_human_turn_routing":
        require_m11_human_turn_routing_r3(assignment_sha, candidate["sha"])
    if prefix == "m11_cover_up_handoff":
        if implementation & M11_COVER_UP_HANDOFF_UI:
            # The owner UI follows the reviewed R4 product. Keep its non-UI changes intact.
            r4 = M11_COVER_UP_HANDOFF_R4
            require(
                capture(["git", "rev-parse", r4 + "^{tree}"]) == M11_COVER_UP_HANDOFF_R4_TREE
                and capture(["git", "merge-base", r4, candidate["sha"]]) == r4,
                "M11_COVER_UP_HANDOFF_R4_IDENTITY",
            )
            after_r4 = set(capture([*diff, r4, candidate["sha"]]).splitlines())
            allowed_r5 = M11_COVER_UP_HANDOFF_UI | {
                "scripts/m4_runtime_db.py",
                "tests/test_m4_runtime_db_runner.py",
            }
            require(after_r4 <= allowed_r5, "M11_COVER_UP_HANDOFF_R5_WRITE_SET")
        # The pinned assignment tree includes the original C8 scenario and reports.
        require(
            not (implementation & (docs - M11_COVER_UP_HANDOFF_M8)),
            "M11_COVER_UP_HANDOFF_ASSIGNMENT_EVIDENCE",
        )
        proof_revisions = (assignment_sha, candidate["sha"])
        for path in M11_COVER_UP_HANDOFF_SCHEMA_FIXTURES + tuple(sorted(M11_COVER_UP_HANDOFF_M8)):
            before, after = (
                subprocess.check_output(["git", "cat-file", "blob", f"{rev}:{path}"], timeout=30)
                for rev in proof_revisions
            )
            if path in M11_COVER_UP_HANDOFF_M8:
                expected = before.replace(b'"0059"', b'"0060"').replace(
                    b"client_request_withdrawal_schema_profile",
                    b"telegram_cover_up_handoff_schema_profile",
                )
            else:
                pin = M11_CLIENT_WITHDRAWAL_SCHEMA_PIN.replace(b"0058", b"0059")
                require(before.count(pin) == 1, "M11_COVER_UP_HANDOFF_FIXTURE_SCHEMA_PIN")
                expected = before.replace(pin, pin.replace(b"0059", b"0060"), 1)
            require(
                after == expected
                and all(
                    capture(["git", "ls-tree", rev, "--", path]).startswith("100644 blob ")
                    for rev in proof_revisions
                ),
                "M11_COVER_UP_HANDOFF_FIXTURE_SCHEMA_PIN",
            )
        schema = capture(["git", "show", f"{candidate['sha']}:{migration}"]).splitlines()
        require(
            'revision = "0060"' in schema and 'down_revision = "0059"' in schema,
            "M11_COVER_UP_HANDOFF_MIGRATION",
        )
    workflow = ".github/workflows/ci.yml"
    if prefix == "m11_accepted_quote_turn":
        path = M11_ACCEPTED_QUOTE_TURN_REPRODUCER
        before, after = (
            subprocess.check_output(["git", "cat-file", "blob", f"{rev}:{path}"], timeout=30)
            for rev in (assignment_sha, candidate["sha"])
        )
        pin = M11_ACCEPTED_QUOTE_TURN_SCHEMA_PIN
        require(
            before.count(pin) == 1
            and after == before.replace(pin, pin.replace(b"0057", b"0058"), 1)
            and all(
                capture(["git", "ls-tree", rev, "--", path]).startswith("100644 blob ")
                for rev in (assignment_sha, candidate["sha"])
            ),
            "M11_ACCEPTED_QUOTE_TURN_REPRODUCER_SCHEMA_PIN",
        )
    if prefix == "m11_client_withdrawal":
        pin = M11_CLIENT_WITHDRAWAL_SCHEMA_PIN
        for path in M11_CLIENT_WITHDRAWAL_SCHEMA_FIXTURES:
            before, after = (
                subprocess.check_output(["git", "cat-file", "blob", f"{rev}:{path}"], timeout=30)
                for rev in (assignment_sha, candidate["sha"])
            )
            require(
                before.count(pin) == 1
                and after == before.replace(pin, pin.replace(b"0058", b"0059"), 1)
                and all(
                    capture(["git", "ls-tree", rev, "--", path]).startswith("100644 blob ")
                    for rev in (assignment_sha, candidate["sha"])
                ),
                "M11_CLIENT_WITHDRAWAL_FIXTURE_SCHEMA_PIN",
            )
        schema = capture(["git", "show", f"{candidate['sha']}:{migration}"]).splitlines()
        require(
            'revision = "0059"' in schema and 'down_revision = "0058"' in schema,
            "M11_CLIENT_WITHDRAWAL_MIGRATION",
        )
    if limits := M11_FOUNDATION_BUDGET_LIMITS.get(prefix):
        # The input pin alone would also accept an unrelated edit paired with a new pin.
        before, after = (
            subprocess.check_output(["git", "cat-file", "blob", f"{rev}:{workflow}"], timeout=30)
            for rev in (base, candidate["sha"])
        )
        job = b"  foundation:\n    needs: [foundation-durable]\n    runs-on: ubuntu-24.04\n"
        old, new = (job + f"    timeout-minutes: {value}\n".encode() for value in limits)
        require(
            before.count(old) == 1 and after == before.replace(old, new, 1),
            f"{prefix.upper()}_WORKFLOW",
        )
    if scheduling and scheduling.revision == "0048" and workflow in implementation:
        before = capture(["git", "show", f"{base}:{workflow}"])
        after = capture(["git", "show", f"{candidate['sha']}:{workflow}"])
        foundation = "  foundation:\n    needs: [foundation-durable]\n    runs-on: ubuntu-24.04\n"
        old_budget = foundation + "    timeout-minutes: 150\n"
        require(
            before.count(old_budget) == 1
            and after == before.replace(old_budget, foundation + "    timeout-minutes: 180\n", 1),
            "M9_OWNER_DECISION_WAIT_FOUNDATION_BUDGET",
        )
    paths = capture([*diff, base, "HEAD"]).splitlines()
    require(set(paths) == docs | implementation, f"{prefix.upper()}_MERGE_WRITE_SET")
    write(
        evidence / "source-admission.json",
        {
            "base": base,
            "base_tree": base_tree,
            "source": event["head"],
            "tree": event["tree"],
            "paths": paths,
            "result": "PASS",
            prefix + "_assignment": assignment,
            prefix + "_candidate": candidate,
        },
    )


def scheduling_source(*, branch=None, base=None) -> SchedulingSource | None:
    candidates = (
        SchedulingSource(
            "m7_scheduling",
            M7_SCHEDULING_BASE,
            M7_SCHEDULING_TREE,
            M7_SCHEDULING_ASSIGNMENT,
            M7_SCHEDULING_ASSIGNMENT_TREE,
            M7_SCHEDULING_BRANCH,
            M7_SCHEDULING_DOCS,
            M7_SCHEDULING_MIGRATION,
            M7_SCHEDULING_IMPLEMENTATION_PATHS,
            "0032",
        ),
        SchedulingSource(
            "m7_holds",
            M7_HOLDS_BASE,
            M7_HOLDS_TREE,
            M7_HOLDS_ASSIGNMENT,
            M7_HOLDS_ASSIGNMENT_TREE,
            M7_HOLDS_BRANCH,
            M7_HOLDS_DOCS,
            M7_HOLDS_MIGRATION,
            M7_HOLDS_IMPLEMENTATION_PATHS,
            "0033",
        ),
        SchedulingSource(
            "m7_appointments",
            M7_APPOINTMENTS_BASE,
            M7_APPOINTMENTS_TREE,
            M7_APPOINTMENTS_ASSIGNMENT,
            M7_APPOINTMENTS_ASSIGNMENT_TREE,
            M7_APPOINTMENTS_BRANCH,
            M7_APPOINTMENTS_DOCS,
            M7_APPOINTMENTS_MIGRATION,
            M7_APPOINTMENTS_IMPLEMENTATION_PATHS,
            "0034",
        ),
        SchedulingSource(
            "m7_reschedule",
            M7_RESCHEDULE_BASE,
            M7_RESCHEDULE_TREE,
            M7_RESCHEDULE_ASSIGNMENT,
            M7_RESCHEDULE_ASSIGNMENT_TREE,
            M7_RESCHEDULE_BRANCH,
            M7_RESCHEDULE_DOCS,
            M7_RESCHEDULE_MIGRATION,
            M7_RESCHEDULE_IMPLEMENTATION_PATHS,
            "0035",
        ),
        SchedulingSource(
            "m7_owner_day",
            M7_OWNER_DAY_BASE,
            M7_OWNER_DAY_TREE,
            M7_OWNER_DAY_ASSIGNMENT,
            M7_OWNER_DAY_ASSIGNMENT_TREE,
            M7_OWNER_DAY_BRANCH,
            M7_OWNER_DAY_DOCS,
            M7_OWNER_DAY_MIGRATION,
            M7_OWNER_DAY_IMPLEMENTATION_PATHS,
            "0036",
        ),
        SchedulingSource(
            "m7_scheduling_intents",
            M7_SCHEDULING_INTENTS_BASE,
            M7_SCHEDULING_INTENTS_TREE,
            M7_SCHEDULING_INTENTS_ASSIGNMENT,
            M7_SCHEDULING_INTENTS_ASSIGNMENT_TREE,
            M7_SCHEDULING_INTENTS_BRANCH,
            M7_SCHEDULING_INTENTS_DOCS,
            M7_SCHEDULING_INTENTS_MIGRATION,
            M7_SCHEDULING_INTENTS_PATHS,
            "0037",
        ),
        SchedulingSource(
            "m7_scheduling_acceptance",
            M7_SCHEDULING_ACCEPTANCE_BASE,
            M7_SCHEDULING_ACCEPTANCE_TREE,
            M7_SCHEDULING_ACCEPTANCE_ASSIGNMENT,
            M7_SCHEDULING_ACCEPTANCE_ASSIGNMENT_TREE,
            M7_SCHEDULING_ACCEPTANCE_BRANCH,
            M7_SCHEDULING_ACCEPTANCE_DOCS,
            M7_SCHEDULING_ACCEPTANCE_MIGRATION,
            M7_SCHEDULING_ACCEPTANCE_PATHS,
            "0037",
        ),
        SchedulingSource(
            "m8_payment_obligation",
            M8_PAYMENT_OBLIGATION_BASE,
            M8_PAYMENT_OBLIGATION_TREE,
            M8_PAYMENT_OBLIGATION_ASSIGNMENT,
            M8_PAYMENT_OBLIGATION_ASSIGNMENT_TREE,
            M8_PAYMENT_OBLIGATION_BRANCH,
            M8_PAYMENT_OBLIGATION_DOCS,
            M8_PAYMENT_OBLIGATION_MIGRATION,
            M8_PAYMENT_OBLIGATION_PATHS,
            "0038",
        ),
        SchedulingSource(
            "m8_payment_checkout",
            M8_PAYMENT_CHECKOUT_BASE,
            M8_PAYMENT_CHECKOUT_TREE,
            M8_PAYMENT_CHECKOUT_ASSIGNMENT,
            M8_PAYMENT_CHECKOUT_ASSIGNMENT_TREE,
            M8_PAYMENT_CHECKOUT_BRANCH,
            M8_PAYMENT_CHECKOUT_DOCS,
            M8_PAYMENT_CHECKOUT_MIGRATION,
            M8_PAYMENT_CHECKOUT_PATHS,
            "0039",
        ),
        SchedulingSource(
            "m8_payment_reconciliation",
            M8_PAYMENT_RECONCILIATION_BASE,
            M8_PAYMENT_RECONCILIATION_TREE,
            M8_PAYMENT_RECONCILIATION_ASSIGNMENT,
            M8_PAYMENT_RECONCILIATION_ASSIGNMENT_TREE,
            M8_PAYMENT_RECONCILIATION_BRANCH,
            M8_PAYMENT_RECONCILIATION_DOCS,
            M8_PAYMENT_RECONCILIATION_MIGRATION,
            M8_PAYMENT_RECONCILIATION_PATHS,
            "0040",
        ),
        SchedulingSource(
            "m8_paid_hold",
            M8_PAID_HOLD_BASE,
            M8_PAID_HOLD_TREE,
            M8_PAID_HOLD_ASSIGNMENT,
            M8_PAID_HOLD_ASSIGNMENT_TREE,
            M8_PAID_HOLD_BRANCH,
            M8_PAID_HOLD_DOCS,
            M8_PAID_HOLD_MIGRATION,
            M8_PAID_HOLD_PATHS,
            "0041",
        ),
        SchedulingSource(
            "m8_manual_payments_refunds",
            M8_MANUAL_PAYMENTS_REFUNDS_BASE,
            M8_MANUAL_PAYMENTS_REFUNDS_TREE,
            M8_MANUAL_PAYMENTS_REFUNDS_ASSIGNMENT,
            M8_MANUAL_PAYMENTS_REFUNDS_ASSIGNMENT_TREE,
            M8_MANUAL_PAYMENTS_REFUNDS_BRANCH,
            M8_MANUAL_PAYMENTS_REFUNDS_DOCS,
            M8_MANUAL_PAYMENTS_REFUNDS_MIGRATION,
            M8_MANUAL_PAYMENTS_REFUNDS_PATHS,
            "0042",
        ),
        SchedulingSource(
            "m8_fiscal_receipts",
            M8_FISCAL_RECEIPTS_BASE,
            M8_FISCAL_RECEIPTS_TREE,
            M8_FISCAL_RECEIPTS_ASSIGNMENT,
            M8_FISCAL_RECEIPTS_ASSIGNMENT_TREE,
            M8_FISCAL_RECEIPTS_BRANCH,
            M8_FISCAL_RECEIPTS_DOCS,
            M8_FISCAL_RECEIPTS_MIGRATION,
            M8_FISCAL_RECEIPTS_PATHS,
            "0043",
        ),
        SchedulingSource(
            "m8_payment_fiscal_ui",
            M8_PAYMENT_FISCAL_UI_BASE,
            M8_PAYMENT_FISCAL_UI_TREE,
            M8_PAYMENT_FISCAL_UI_ASSIGNMENT,
            M8_PAYMENT_FISCAL_UI_ASSIGNMENT_TREE,
            M8_PAYMENT_FISCAL_UI_BRANCH,
            M8_PAYMENT_FISCAL_UI_DOCS,
            M8_PAYMENT_FISCAL_UI_MIGRATION,
            M8_PAYMENT_FISCAL_UI_PATHS,
            "0044",
        ),
        SchedulingSource(
            "m9_appointment_reminder",
            M9_APPOINTMENT_REMINDER_BASE,
            M9_APPOINTMENT_REMINDER_TREE,
            M9_APPOINTMENT_REMINDER_ASSIGNMENT,
            M9_APPOINTMENT_REMINDER_ASSIGNMENT_TREE,
            M9_APPOINTMENT_REMINDER_BRANCH,
            M9_APPOINTMENT_REMINDER_DOCS,
            M9_APPOINTMENT_REMINDER_MIGRATION,
            M9_APPOINTMENT_REMINDER_PATHS,
            "0045",
        ),
        SchedulingSource(
            "m9_appointment_reminder_policy",
            M9_APPOINTMENT_REMINDER_POLICY_BASE,
            M9_APPOINTMENT_REMINDER_POLICY_TREE,
            M9_APPOINTMENT_REMINDER_POLICY_ASSIGNMENT,
            M9_APPOINTMENT_REMINDER_POLICY_ASSIGNMENT_TREE,
            M9_APPOINTMENT_REMINDER_POLICY_BRANCH,
            M9_APPOINTMENT_REMINDER_POLICY_DOCS,
            M9_APPOINTMENT_REMINDER_POLICY_MIGRATION,
            M9_APPOINTMENT_REMINDER_POLICY_PATHS,
            "0046",
        ),
        SchedulingSource(
            "m9_client_question_followup",
            M9_CLIENT_QUESTION_FOLLOWUP_BASE,
            M9_CLIENT_QUESTION_FOLLOWUP_TREE,
            M9_CLIENT_QUESTION_FOLLOWUP_ASSIGNMENT,
            M9_CLIENT_QUESTION_FOLLOWUP_ASSIGNMENT_TREE,
            M9_CLIENT_QUESTION_FOLLOWUP_BRANCH,
            M9_CLIENT_QUESTION_FOLLOWUP_DOCS,
            M9_CLIENT_QUESTION_FOLLOWUP_MIGRATION,
            M9_CLIENT_QUESTION_FOLLOWUP_PATHS,
            "0047",
        ),
        SchedulingSource(
            "m9_owner_decision_wait",
            M9_OWNER_DECISION_WAIT_BASE,
            M9_OWNER_DECISION_WAIT_TREE,
            M9_OWNER_DECISION_WAIT_ASSIGNMENT,
            M9_OWNER_DECISION_WAIT_ASSIGNMENT_TREE,
            M9_OWNER_DECISION_WAIT_BRANCH,
            M9_OWNER_DECISION_WAIT_DOCS,
            M9_OWNER_DECISION_WAIT_MIGRATION,
            M9_OWNER_DECISION_WAIT_PATHS,
            "0048",
        ),
        SchedulingSource(
            "m9_payment_hold_warning",
            M9_PAYMENT_HOLD_WARNING_BASE,
            M9_PAYMENT_HOLD_WARNING_TREE,
            M9_PAYMENT_HOLD_WARNING_ASSIGNMENT,
            M9_PAYMENT_HOLD_WARNING_ASSIGNMENT_TREE,
            M9_PAYMENT_HOLD_WARNING_BRANCH,
            M9_PAYMENT_HOLD_WARNING_DOCS,
            M9_PAYMENT_HOLD_WARNING_MIGRATION,
            M9_PAYMENT_HOLD_WARNING_PATHS,
            "0049",
        ),
        SchedulingSource(
            "m9_scheduling_reminder_route",
            M9_SCHEDULING_REMINDER_ROUTE_BASE,
            M9_SCHEDULING_REMINDER_ROUTE_TREE,
            M9_SCHEDULING_REMINDER_ROUTE_ASSIGNMENT,
            M9_SCHEDULING_REMINDER_ROUTE_ASSIGNMENT_TREE,
            M9_SCHEDULING_REMINDER_ROUTE_BRANCH,
            M9_SCHEDULING_REMINDER_ROUTE_DOCS,
            M9_SCHEDULING_REMINDER_ROUTE_MIGRATION,
            M9_SCHEDULING_REMINDER_ROUTE_PATHS,
            "0050",
        ),
        SchedulingSource(
            "m10_owner_attention",
            M10_OWNER_ATTENTION_BASE,
            M10_OWNER_ATTENTION_TREE,
            M10_OWNER_ATTENTION_ASSIGNMENT,
            M10_OWNER_ATTENTION_ASSIGNMENT_TREE,
            M10_OWNER_ATTENTION_BRANCH,
            M10_OWNER_ATTENTION_DOCS,
            M10_OWNER_ATTENTION_MIGRATION,
            M10_OWNER_ATTENTION_PATHS,
            "0051",
        ),
        SchedulingSource(
            "m10_client_work_navigation",
            M10_CLIENT_WORK_NAVIGATION_BASE,
            M10_CLIENT_WORK_NAVIGATION_TREE,
            M10_CLIENT_WORK_NAVIGATION_ASSIGNMENT,
            M10_CLIENT_WORK_NAVIGATION_ASSIGNMENT_TREE,
            M10_CLIENT_WORK_NAVIGATION_BRANCH,
            M10_CLIENT_WORK_NAVIGATION_DOCS,
            M10_CLIENT_WORK_NAVIGATION_MIGRATION,
            M10_CLIENT_WORK_NAVIGATION_PATHS,
            "0051",
        ),
        SchedulingSource(
            "m10_owner_settings_overview",
            M10_OWNER_SETTINGS_OVERVIEW_BASE,
            M10_OWNER_SETTINGS_OVERVIEW_TREE,
            M10_OWNER_SETTINGS_OVERVIEW_ASSIGNMENT,
            M10_OWNER_SETTINGS_OVERVIEW_ASSIGNMENT_TREE,
            M10_OWNER_SETTINGS_OVERVIEW_BRANCH,
            M10_OWNER_SETTINGS_OVERVIEW_DOCS,
            M10_OWNER_SETTINGS_OVERVIEW_MIGRATION,
            M10_OWNER_SETTINGS_OVERVIEW_PATHS,
            "0052",
        ),
        SchedulingSource(
            "m10_platform_ops_health",
            M10_PLATFORM_OPS_HEALTH_BASE,
            M10_PLATFORM_OPS_HEALTH_TREE,
            M10_PLATFORM_OPS_HEALTH_ASSIGNMENT,
            M10_PLATFORM_OPS_HEALTH_ASSIGNMENT_TREE,
            M10_PLATFORM_OPS_HEALTH_BRANCH,
            M10_PLATFORM_OPS_HEALTH_DOCS,
            M10_PLATFORM_OPS_HEALTH_MIGRATION,
            M10_PLATFORM_OPS_HEALTH_PATHS,
            "0053",
        ),
        SchedulingSource(
            "m10_support_access",
            M10_SUPPORT_ACCESS_BASE,
            M10_SUPPORT_ACCESS_TREE,
            M10_SUPPORT_ACCESS_ASSIGNMENT,
            M10_SUPPORT_ACCESS_ASSIGNMENT_TREE,
            M10_SUPPORT_ACCESS_BRANCH,
            M10_SUPPORT_ACCESS_DOCS,
            M10_SUPPORT_ACCESS_MIGRATION,
            M10_SUPPORT_ACCESS_PATHS,
            "0054",
        ),
        SchedulingSource(
            "m10_ops_recovery",
            M10_OPS_RECOVERY_BASE,
            M10_OPS_RECOVERY_TREE,
            M10_OPS_RECOVERY_ASSIGNMENT,
            M10_OPS_RECOVERY_ASSIGNMENT_TREE,
            M10_OPS_RECOVERY_BRANCH,
            M10_OPS_RECOVERY_DOCS,
            M10_OPS_RECOVERY_MIGRATION,
            M10_OPS_RECOVERY_PATHS,
            "0055",
        ),
        SchedulingSource(
            "m11_turn_vision",
            M11_TURN_VISION_BASE,
            M11_TURN_VISION_TREE,
            M11_TURN_VISION_ASSIGNMENT,
            M11_TURN_VISION_ASSIGNMENT_TREE,
            M11_TURN_VISION_BRANCH,
            M11_TURN_VISION_DOCS,
            M11_TURN_VISION_MIGRATION,
            M11_TURN_VISION_PATHS,
            "0056",
        ),
        SchedulingSource(
            "m11_telegram_service_request",
            M11_TELEGRAM_SERVICE_REQUEST_BASE,
            M11_TELEGRAM_SERVICE_REQUEST_TREE,
            M11_TELEGRAM_SERVICE_REQUEST_ASSIGNMENT,
            M11_TELEGRAM_SERVICE_REQUEST_ASSIGNMENT_TREE,
            M11_TELEGRAM_SERVICE_REQUEST_BRANCH,
            M11_TELEGRAM_SERVICE_REQUEST_DOCS,
            M11_TELEGRAM_SERVICE_REQUEST_MIGRATION,
            M11_TELEGRAM_SERVICE_REQUEST_PATHS,
            "0057",
        ),
        SchedulingSource(
            "m11_foundation_budget",
            M11_FOUNDATION_BUDGET_BASE,
            M11_FOUNDATION_BUDGET_TREE,
            M11_FOUNDATION_BUDGET_ASSIGNMENT,
            M11_FOUNDATION_BUDGET_ASSIGNMENT_TREE,
            M11_FOUNDATION_BUDGET_BRANCH,
            M11_FOUNDATION_BUDGET_DOCS,
            M11_FOUNDATION_BUDGET_MIGRATION,
            M11_FOUNDATION_BUDGET_PATHS,
            "0057",
        ),
        SchedulingSource(
            "m11_accepted_quote_turn",
            M11_ACCEPTED_QUOTE_TURN_BASE,
            M11_ACCEPTED_QUOTE_TURN_TREE,
            M11_ACCEPTED_QUOTE_TURN_ASSIGNMENT,
            M11_ACCEPTED_QUOTE_TURN_ASSIGNMENT_TREE,
            M11_ACCEPTED_QUOTE_TURN_BRANCH,
            M11_ACCEPTED_QUOTE_TURN_DOCS,
            M11_ACCEPTED_QUOTE_TURN_MIGRATION,
            M11_ACCEPTED_QUOTE_TURN_PATHS,
            "0058",
        ),
        SchedulingSource(
            "m11_client_withdrawal",
            M11_CLIENT_WITHDRAWAL_BASE,
            M11_CLIENT_WITHDRAWAL_TREE,
            M11_CLIENT_WITHDRAWAL_ASSIGNMENT,
            M11_CLIENT_WITHDRAWAL_ASSIGNMENT_TREE,
            M11_CLIENT_WITHDRAWAL_BRANCH,
            M11_CLIENT_WITHDRAWAL_DOCS,
            M11_CLIENT_WITHDRAWAL_MIGRATION,
            M11_CLIENT_WITHDRAWAL_PATHS,
            "0059",
        ),
        SchedulingSource(
            "m11_cover_up_handoff",
            M11_COVER_UP_HANDOFF_BASE,
            M11_COVER_UP_HANDOFF_TREE,
            M11_COVER_UP_HANDOFF_ASSIGNMENT,
            M11_COVER_UP_HANDOFF_ASSIGNMENT_TREE,
            M11_COVER_UP_HANDOFF_BRANCH,
            M11_COVER_UP_HANDOFF_DOCS,
            M11_COVER_UP_HANDOFF_MIGRATION,
            M11_COVER_UP_HANDOFF_PATHS,
            "0060",
        ),
        SchedulingSource(
            "m11_paid_confirmation_context",
            M11_PAID_CONFIRMATION_CONTEXT_BASE,
            M11_PAID_CONFIRMATION_CONTEXT_TREE,
            M11_PAID_CONFIRMATION_CONTEXT_ASSIGNMENT,
            M11_PAID_CONFIRMATION_CONTEXT_ASSIGNMENT_TREE,
            M11_PAID_CONFIRMATION_CONTEXT_BRANCH,
            M11_PAID_CONFIRMATION_CONTEXT_DOCS,
            M11_PAID_CONFIRMATION_CONTEXT_MIGRATION,
            M11_PAID_CONFIRMATION_CONTEXT_PATHS,
            "0061",
        ),
        SchedulingSource(
            "m11_cancelled_appointment_reminder",
            M11_CANCELLED_APPOINTMENT_REMINDER_BASE,
            M11_CANCELLED_APPOINTMENT_REMINDER_TREE,
            M11_CANCELLED_APPOINTMENT_REMINDER_ASSIGNMENT,
            M11_CANCELLED_APPOINTMENT_REMINDER_ASSIGNMENT_TREE,
            M11_CANCELLED_APPOINTMENT_REMINDER_BRANCH,
            M11_CANCELLED_APPOINTMENT_REMINDER_DOCS,
            M11_CANCELLED_APPOINTMENT_REMINDER_MIGRATION,
            M11_CANCELLED_APPOINTMENT_REMINDER_PATHS,
            "0062",
        ),
        SchedulingSource(
            "m11_human_turn_routing",
            M11_HUMAN_TURN_ROUTING_BASE,
            M11_HUMAN_TURN_ROUTING_TREE,
            M11_HUMAN_TURN_ROUTING_ASSIGNMENT,
            M11_HUMAN_TURN_ROUTING_ASSIGNMENT_TREE,
            M11_HUMAN_TURN_ROUTING_BRANCH,
            M11_HUMAN_TURN_ROUTING_DOCS,
            M11_HUMAN_TURN_ROUTING_MIGRATION,
            M11_HUMAN_TURN_ROUTING_PATHS,
            "0064",
        ),
        SchedulingSource(
            "m11_replied_client_followup",
            M11_REPLIED_CLIENT_FOLLOWUP_BASE,
            M11_REPLIED_CLIENT_FOLLOWUP_TREE,
            M11_REPLIED_CLIENT_FOLLOWUP_ASSIGNMENT,
            M11_REPLIED_CLIENT_FOLLOWUP_ASSIGNMENT_TREE,
            M11_REPLIED_CLIENT_FOLLOWUP_BRANCH,
            M11_REPLIED_CLIENT_FOLLOWUP_DOCS,
            M11_REPLIED_CLIENT_FOLLOWUP_MIGRATION,
            M11_REPLIED_CLIENT_FOLLOWUP_PATHS,
            "0065",
        ),
        SchedulingSource(
            "m11_h1_foundation_budget",
            M11_H1_FOUNDATION_BUDGET_BASE,
            M11_H1_FOUNDATION_BUDGET_TREE,
            M11_H1_FOUNDATION_BUDGET_ASSIGNMENT,
            M11_H1_FOUNDATION_BUDGET_ASSIGNMENT_TREE,
            M11_H1_FOUNDATION_BUDGET_BRANCH,
            M11_H1_FOUNDATION_BUDGET_DOCS,
            M11_H1_FOUNDATION_BUDGET_MIGRATION,
            M11_H1_FOUNDATION_BUDGET_PATHS,
            "0065",
        ),
    )
    return next((row for row in candidates if row.branch == branch or row.base == base), None)


def scheduling_event(event) -> SchedulingSource | None:
    if event.get("event") == "push" and event["ref"] == "refs/heads/main":
        parents = commit_parents("HEAD")
        return scheduling_source(base=parents[0]) if parents else None
    return scheduling_source(branch=event.get("head_ref"))


def m6_4b_event(event):
    return event.get("head_ref") == M6_4B_BRANCH or (
        event.get("event") == "push"
        and event["ref"] == "refs/heads/main"
        and commit_parents("HEAD")[:1] == [M6_4B_BASE]
    )


def m6_4b_assignment_proof():
    return {
        "sha": M6_4B_ASSIGNMENT,
        "tree": M6_4B_ASSIGNMENT_TREE,
        "parent": M6_4B_BASE,
        "paths": sorted(M6_4B_DOCS),
    }


def m6_4b_candidate(event):
    require(event["event"] != "pull_request" or event["pr_number"] == 63, "M6_4B_PR_NUMBER")
    return merge_candidate(event, M6_4B_BASE, M6_4B_BRANCH, M6_4B_ASSIGNMENT, "M6_4B")


def m6_intents_event(event):
    return event.get("head_ref") == M6_INTENTS_BRANCH or (
        event.get("event") == "push"
        and event["ref"] == "refs/heads/main"
        and commit_parents("HEAD")[:1] == [M6_INTENTS_BASE]
    )


def m6_intents_assignment_proof():
    return {
        "sha": M6_INTENTS_ASSIGNMENT,
        "tree": M6_INTENTS_ASSIGNMENT_TREE,
        "parent": M6_INTENTS_BASE,
        "paths": sorted(M6_INTENTS_DOCS),
    }


def m6_intents_candidate(event):
    return merge_candidate(
        event, M6_INTENTS_BASE, M6_INTENTS_BRANCH, M6_INTENTS_ASSIGNMENT, "M6_INTENTS"
    )


def m6_acceptance_event(event):
    return event.get("head_ref") == M6_ACCEPTANCE_BRANCH or (
        event.get("event") == "push"
        and event["ref"] == "refs/heads/main"
        and commit_parents("HEAD")[:1] == [M6_ACCEPTANCE_BASE]
    )


def m6_acceptance_assignment_proof():
    return {
        "sha": M6_ACCEPTANCE_ASSIGNMENT,
        "tree": M6_ACCEPTANCE_ASSIGNMENT_TREE,
        "parent": M6_ACCEPTANCE_BASE,
        "paths": sorted(M6_ACCEPTANCE_DOCS),
    }


def m6_acceptance_candidate(event):
    return merge_candidate(
        event, M6_ACCEPTANCE_BASE, M6_ACCEPTANCE_BRANCH, M6_ACCEPTANCE_ASSIGNMENT, "M6_ACCEPTANCE"
    )


def m6_quote_event(event):
    return event.get("head_ref") == M6_QUOTE_BRANCH or (
        event.get("event") == "push"
        and event["ref"] == "refs/heads/main"
        and commit_parents("HEAD")[:1] == [M6_QUOTE_BASE]
    )


def m6_quote_assignment_proof():
    return {
        "sha": M6_QUOTE_ASSIGNMENT,
        "tree": M6_QUOTE_ASSIGNMENT_TREE,
        "parent": M6_QUOTE_BASE,
        "paths": sorted(M6_QUOTE_DOCS),
    }


def m6_quote_candidate(event):
    return merge_candidate(event, M6_QUOTE_BASE, M6_QUOTE_BRANCH, M6_QUOTE_ASSIGNMENT, "M6_QUOTE")


def m6_decision_event(event):
    return event.get("head_ref") == M6_DECISION_BRANCH or (
        event.get("event") == "push"
        and event["ref"] == "refs/heads/main"
        and commit_parents("HEAD")[:1] == [M6_DECISION_BASE]
    )


def m6_decision_assignment_proof():
    return {
        "sha": M6_DECISION_ASSIGNMENT,
        "tree": M6_DECISION_ASSIGNMENT_TREE,
        "parent": M6_DECISION_BASE,
        "paths": sorted(M6_DECISION_DOCS),
    }


def m6_decision_candidate(event):
    return merge_candidate(
        event, M6_DECISION_BASE, M6_DECISION_BRANCH, M6_DECISION_ASSIGNMENT, "M6_DECISION"
    )


def m6_pricing_event(event):
    return event.get("head_ref") == M6_PRICING_BRANCH or (
        event.get("event") == "push"
        and event["ref"] == "refs/heads/main"
        and commit_parents("HEAD")[:1] == [M6_PRICING_BASE]
    )


def m6_pricing_assignment_proof():
    return {
        "sha": M6_PRICING_ASSIGNMENT,
        "tree": M6_PRICING_ASSIGNMENT_TREE,
        "parent": M6_PRICING_BASE,
        "paths": sorted(M6_PRICING_DOCS),
    }


def m6_pricing_candidate(event):
    return merge_candidate(
        event, M6_PRICING_BASE, M6_PRICING_BRANCH, M6_PRICING_ASSIGNMENT, "M6_PRICING"
    )


def plan_candidate(plan, event):
    return merge_candidate(event, plan.base, plan.branch, plan.initial, plan.prefix)


def admit_plan_source(plan, event, evidence):
    require(event["attempt"] == "1", "RUN_ATTEMPT")
    require(
        event["event"] != "pull_request" or event["pr_number"] == plan.pr,
        plan.prefix + "_PR_NUMBER",
    )
    require(capture(["git", "rev-parse", plan.base + "^{tree}"]) == plan.base_tree, "BASE_TREE")
    candidate = plan_candidate(plan, event)
    diff = ["git", "diff", "--no-renames", "--name-only"]
    review_paths = capture([*diff, plan.initial, candidate["sha"]]).splitlines()
    require(set(review_paths) <= plan.review_paths, plan.prefix + "_REVIEW_WRITE_SET")
    paths = capture([*diff, plan.base, "HEAD"]).splitlines()
    require(bool(paths) and set(paths) <= plan.paths, plan.prefix + "_WRITE_SET")
    write(
        evidence / "source-admission.json",
        {
            "base": plan.base,
            "base_tree": plan.base_tree,
            "source": event["head"],
            "tree": event["tree"],
            "paths": paths,
            "result": "PASS",
            plan.candidate_key: candidate,
        },
    )


def admit_v7_fix_source(event, manifest, evidence):
    require(event["attempt"] == "1", "RUN_ATTEMPT")
    require(
        capture(["git", "rev-parse", M5_V7_FIX_BASE + "^{tree}"]) == M5_V7_FIX_TREE,
        "V7_FIX_BASE_TREE",
    )
    require(
        capture(["git", "rev-parse", M5_V7_FIX_ASSIGNMENT + "^{tree}"])
        == M5_V7_FIX_ASSIGNMENT_TREE,
        "V7_FIX_ASSIGNMENT_TREE",
    )
    require(commit_parents(M5_V7_FIX_ASSIGNMENT) == [M5_V7_FIX_BASE], "V7_FIX_ASSIGNMENT_PARENT")
    assignment = v7_fix_assignment_proof()
    require(
        capture(["git", "diff", "--name-only", M5_V7_FIX_BASE, M5_V7_FIX_ASSIGNMENT]).splitlines()
        == assignment["paths"],
        "V7_FIX_ASSIGNMENT_PATHS",
    )
    candidate = v7_fix_candidate(event)
    require(
        not capture(
            [
                "git",
                "diff",
                "--name-only",
                M5_V7_FIX_ASSIGNMENT,
                candidate["sha"],
                "--",
                *sorted(M5_INTAKE_C0_DOCS),
            ]
        ),
        "V7_FIX_C0_DOCS_IMMUTABLE",
    )
    paths = capture(["git", "diff", "--name-only", M5_V7_FIX_BASE, "HEAD"]).splitlines()
    require(M5_V7_FIX_DOCS <= set(paths) <= M5_V7_FIX_PATHS, "V7_FIX_WRITE_SET")
    require(
        not capture(["git", "status", "--porcelain", "--untracked-files=all"]),
        "V7_FIX_CLEAN_SOURCE",
    )
    write(
        evidence / "source-admission.json",
        {
            "base": M5_V7_FIX_BASE,
            "base_tree": M5_V7_FIX_TREE,
            "source": event["head"],
            "tree": event["tree"],
            "paths": paths,
            "result": "PASS",
            "v7_fix_assignment": assignment,
            "v7_fix_candidate": candidate,
        },
    )
    return event, manifest


def intake_assignment_proof():
    return {
        "sha": M5_INTAKE_ASSIGNMENT,
        "tree": M5_INTAKE_ASSIGNMENT_TREE,
        "parent": M5_INTAKE_BASE,
        "paths": sorted(M5_INTAKE_C0_DOCS | {"docs/tasks/M5_HANDOFF.md"}),
    }


def intake_scope_amendment_proof():
    return {
        "sha": M5_INTAKE_SCOPE_AMENDMENT,
        "tree": M5_INTAKE_SCOPE_AMENDMENT_TREE,
        "parent": M5_INTAKE_SCOPE_AMENDMENT_PARENT,
        "paths": ["docs/tasks/M5_HANDOFF.md"],
    }


def intake_event(event):
    if event.get("head_ref") == M5_INTAKE_BRANCH:
        return True
    if event["ref"] != "refs/heads/main":
        return False
    # A damaged assignment cannot silently fall back through an older main route.
    for revision in (M5_INTAKE_BASE, M5_INTAKE_ASSIGNMENT):
        result = subprocess.run(
            ["git", "merge-base", "--is-ancestor", revision, "HEAD"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        require(result.returncode in (0, 1, 128), "INTAKE_SOURCE_ANCESTRY")
        if result.returncode == 0:
            return True
    return False


def admit_intake_source(event, manifest, evidence):
    require(event["attempt"] == "1", "RUN_ATTEMPT")
    require(event["event"] in {"pull_request", "push"}, "INTAKE_EVENT")
    if event["event"] == "pull_request":
        require(event["base_sha"] == M5_INTAKE_BASE, "INTAKE_EVENT_BASE")
    else:
        require(event["ref"] == "refs/heads/main", "INTAKE_MAIN_ONLY")
    require(
        capture(["git", "rev-parse", M5_INTAKE_BASE + "^{tree}"]) == M5_INTAKE_TREE,
        "INTAKE_BASE_TREE",
    )
    require(
        capture(["git", "rev-parse", M5_INTAKE_ASSIGNMENT + "^{tree}"])
        == M5_INTAKE_ASSIGNMENT_TREE,
        "INTAKE_ASSIGNMENT_TREE",
    )
    require(
        capture(["git", "rev-list", "--parents", "-n", "1", M5_INTAKE_ASSIGNMENT]).split()
        == [M5_INTAKE_ASSIGNMENT, M5_INTAKE_BASE],
        "INTAKE_ASSIGNMENT_PARENT",
    )
    require(
        capture(["git", "merge-base", M5_INTAKE_ASSIGNMENT, "HEAD"]) == M5_INTAKE_ASSIGNMENT,
        "INTAKE_ASSIGNMENT_ANCESTRY",
    )
    require(
        capture(["git", "diff", "--name-only", M5_INTAKE_BASE, M5_INTAKE_ASSIGNMENT]).splitlines()
        == intake_assignment_proof()["paths"],
        "INTAKE_ASSIGNMENT_PATHS",
    )
    require(
        capture(["git", "rev-parse", M5_INTAKE_SCOPE_AMENDMENT + "^{tree}"])
        == M5_INTAKE_SCOPE_AMENDMENT_TREE,
        "INTAKE_SCOPE_AMENDMENT_TREE",
    )
    require(
        capture(["git", "rev-list", "--parents", "-n", "1", M5_INTAKE_SCOPE_AMENDMENT]).split()
        == [M5_INTAKE_SCOPE_AMENDMENT, M5_INTAKE_SCOPE_AMENDMENT_PARENT],
        "INTAKE_SCOPE_AMENDMENT_PARENT",
    )
    require(
        capture(["git", "merge-base", M5_INTAKE_SCOPE_AMENDMENT, "HEAD"])
        == M5_INTAKE_SCOPE_AMENDMENT,
        "INTAKE_SCOPE_AMENDMENT_ANCESTRY",
    )
    require(
        capture(
            [
                "git",
                "diff",
                "--name-only",
                M5_INTAKE_SCOPE_AMENDMENT_PARENT,
                M5_INTAKE_SCOPE_AMENDMENT,
            ]
        ).splitlines()
        == intake_scope_amendment_proof()["paths"],
        "INTAKE_SCOPE_AMENDMENT_PATHS",
    )
    require(
        not capture(
            [
                "git",
                "diff",
                "--name-only",
                M5_INTAKE_ASSIGNMENT,
                "HEAD",
                "--",
                *sorted(M5_INTAKE_C0_DOCS),
            ]
        ),
        "INTAKE_C0_DOCS_IMMUTABLE",
    )
    paths = capture(["git", "diff", "--name-only", M5_INTAKE_BASE, "HEAD"]).splitlines()
    require(bool(paths) and set(paths) <= M5_INTAKE_PATHS, "INTAKE_WRITE_SET")
    require(
        not capture(["git", "status", "--porcelain", "--untracked-files=all"]),
        "INTAKE_CLEAN_SOURCE",
    )
    write(
        evidence / "source-admission.json",
        {
            "base": M5_INTAKE_BASE,
            "base_tree": M5_INTAKE_TREE,
            "source": event["head"],
            "tree": event["tree"],
            "paths": paths,
            "result": "PASS",
            "intake_assignment": intake_assignment_proof(),
            "intake_scope_amendment": intake_scope_amendment_proof(),
        },
    )
    return event, manifest


def delivery_event(event):
    if event.get("head_ref") == M5_DELIVERY_BRANCH:
        return True
    if event["ref"] != "refs/heads/main":
        return False
    # Either known anchor selects this route; a damaged other anchor must not
    # fall back to historical main admission before its exact checks.
    for revision in (M5_DELIVERY_BASE, M5_DELIVERY_ASSIGNMENT):
        result = subprocess.run(
            ["git", "merge-base", "--is-ancestor", revision, "HEAD"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        require(result.returncode in (0, 1, 128), "DELIVERY_SOURCE_ANCESTRY")
        if result.returncode == 0:
            return True
    return False


def foundation_budget_event(event):
    if event.get("head_ref") == M5_FOUNDATION_BRANCH:
        return True
    if event["ref"] != "refs/heads/main":
        return False
    # Either known anchor selects this route; a damaged other anchor must not
    # fall back to historical main admission before its exact checks.
    for revision in (M5_FOUNDATION_BASE, M5_FOUNDATION_ASSIGNMENT):
        result = subprocess.run(
            ["git", "merge-base", "--is-ancestor", revision, "HEAD"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        require(result.returncode in (0, 1, 128), "FOUNDATION_BUDGET_SOURCE_ANCESTRY")
        if result.returncode == 0:
            return True
    return False


def portfolio_event(event):
    if event.get("head_ref") == M5_PORTFOLIO_BRANCH:
        return True
    if event["ref"] != "refs/heads/main":
        return False
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", M5_PORTFOLIO_ASSIGNMENT, "HEAD"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    require(result.returncode in (0, 1, 128), "PORTFOLIO_ASSIGNMENT_ANCESTRY")
    return result.returncode == 0


def search_event(event):
    if event.get("head_ref") == M5_SEARCH_BRANCH:
        return True
    if event["ref"] != "refs/heads/main":
        return False
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", M5_SEARCH_ASSIGNMENT, "HEAD"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    require(result.returncode in (0, 1, 128), "SEARCH_ASSIGNMENT_ANCESTRY")
    return result.returncode == 0


def capability_event(event):
    if event.get("head_ref") == M5_CAPABILITY_BRANCH:
        return True
    if event["ref"] != "refs/heads/main":
        return False
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", M5_CAPABILITY_ASSIGNMENT, "HEAD"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    require(result.returncode in (0, 1, 128), "CAPABILITY_ASSIGNMENT_ANCESTRY")
    return result.returncode == 0


def knowledge_event(event):
    if event.get("head_ref") == M5_KNOWLEDGE_BRANCH:
        return True
    if event["ref"] != "refs/heads/main":
        return False
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", M5_KNOWLEDGE_ASSIGNMENT, "HEAD"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    require(result.returncode in (0, 1, 128), "KNOWLEDGE_ASSIGNMENT_ANCESTRY")
    return result.returncode == 0


def configuration_event(event):
    if event.get("head_ref") == M5_CONFIGURATION_BRANCH:
        return True
    if event["ref"] != "refs/heads/main":
        return False
    # The ordinary main route follows the same accepted implementation base.
    # Older source fixtures retain their historical route and closed write-set.
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", M5_CONFIGURATION_BASE, "HEAD"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    require(result.returncode in (0, 1, 128), "CONFIGURATION_BASE_ANCESTRY")
    return result.returncode == 0


def admit_source(evidence):
    from scripts import native_context_db_catalog as catalog

    event, manifest = catalog.admit_event(evidence, entrypoint="run")
    if scheduling := scheduling_event(event):
        admit_m6_slice_source(event, evidence, scheduling=scheduling)
        return event, manifest
    if m6_4b_event(event):
        admit_m6_slice_source(event, evidence, m6_4b=True)
        return event, manifest
    if m6_intents_event(event):
        admit_m6_slice_source(event, evidence, intents=True)
        return event, manifest
    if m6_acceptance_event(event):
        admit_m6_slice_source(event, evidence, acceptance=True)
        return event, manifest
    if m6_quote_event(event):
        admit_m6_slice_source(event, evidence, quote=True)
        return event, manifest
    decision = m6_decision_event(event)
    pricing = m6_pricing_event(event)
    assessment = m6_assessment_event(event)
    if decision or pricing or assessment or m6_request_event(event):
        admit_m6_slice_source(
            event, evidence, assessment=assessment, pricing=pricing, decision=decision
        )
        return event, manifest
    plan = plan_for_event(event)
    if plan:
        admit_plan_source(plan, event, evidence)
        return event, manifest
    if v7_fix_event(event):
        return admit_v7_fix_source(event, manifest, evidence)
    if intake_event(event):
        return admit_intake_source(event, manifest, evidence)
    require(event["attempt"] == "1", "RUN_ATTEMPT")
    planning = event.get("head_ref") == M5_PLAN_BRANCH
    intake = intake_event(event)
    delivery = not intake and delivery_event(event)
    foundation_budget = not (intake or delivery) and foundation_budget_event(event)
    portfolio = not (intake or delivery or foundation_budget) and portfolio_event(event)
    search = not (intake or delivery or foundation_budget or portfolio) and search_event(event)
    capability = not (
        intake or delivery or foundation_budget or portfolio or search
    ) and capability_event(event)
    knowledge = not (
        intake or delivery or foundation_budget or portfolio or search or capability
    ) and knowledge_event(event)
    configuration = not (
        intake or delivery or foundation_budget or portfolio or search or capability or knowledge
    ) and configuration_event(event)
    require(
        event["ref"] in {"refs/heads/" + TARGETED_BRANCH, "refs/heads/main"}
        or event.get("head_ref") == BRANCH
        or planning
        or delivery
        or foundation_budget
        or configuration
        or knowledge
        or capability
        or search
        or portfolio,
        "POLZA_RUNTIME_EVENT_BRANCH",
    )
    base, base_tree = (
        (M5_INTAKE_BASE, M5_INTAKE_TREE)
        if intake
        else (M5_DELIVERY_BASE, M5_DELIVERY_TREE)
        if delivery
        else (M5_FOUNDATION_BASE, M5_FOUNDATION_TREE)
        if foundation_budget
        else (M5_PORTFOLIO_BASE, M5_PORTFOLIO_TREE)
        if portfolio
        else (M5_SEARCH_BASE, M5_SEARCH_TREE)
        if search
        else (M5_CAPABILITY_BASE, M5_CAPABILITY_TREE)
        if capability
        else (M5_KNOWLEDGE_BASE, M5_KNOWLEDGE_TREE)
        if knowledge
        else (M5_CONFIGURATION_BASE, M5_CONFIGURATION_TREE)
        if configuration
        else (M5_PLAN_BASE, M5_PLAN_TREE)
        if planning
        else (BASE, BASE_TREE)
    )
    if delivery:
        if event["event"] == "pull_request":
            require(event["base_sha"] == base, "DELIVERY_EVENT_BASE")
        require(
            capture(["git", "rev-parse", M5_DELIVERY_ASSIGNMENT + "^{tree}"])
            == M5_DELIVERY_ASSIGNMENT_TREE,
            "DELIVERY_ASSIGNMENT_TREE",
        )
        require(
            capture(["git", "merge-base", M5_DELIVERY_ASSIGNMENT, "HEAD"])
            == M5_DELIVERY_ASSIGNMENT,
            "DELIVERY_ASSIGNMENT_ANCESTRY",
        )
        require(
            capture(["git", "rev-parse", M5_DELIVERY_ASSIGNMENT + "^"]) == M5_DELIVERY_BASE,
            "DELIVERY_ASSIGNMENT_PARENT",
        )
        require(
            capture(["git", "rev-parse", M5_DELIVERY_SCOPE_AMENDMENT + "^{tree}"])
            == M5_DELIVERY_SCOPE_AMENDMENT_TREE,
            "DELIVERY_SCOPE_AMENDMENT_TREE",
        )
        require(
            capture(
                ["git", "rev-list", "--parents", "-n", "1", M5_DELIVERY_SCOPE_AMENDMENT]
            ).split()
            == [M5_DELIVERY_SCOPE_AMENDMENT, M5_DELIVERY_ASSIGNMENT],
            "DELIVERY_SCOPE_AMENDMENT_PARENT",
        )
        require(
            capture(["git", "merge-base", M5_DELIVERY_SCOPE_AMENDMENT, "HEAD"])
            == M5_DELIVERY_SCOPE_AMENDMENT,
            "DELIVERY_SCOPE_AMENDMENT_ANCESTRY",
        )
        require(
            capture(
                ["git", "diff", "--name-only", M5_DELIVERY_ASSIGNMENT, M5_DELIVERY_SCOPE_AMENDMENT]
            ).splitlines()
            == ["docs/tasks/M5_HANDOFF.md"],
            "DELIVERY_SCOPE_AMENDMENT_PATHS",
        )
        require(
            capture(["git", "rev-parse", M5_DELIVERY_SCOPE_AMENDMENT_02 + "^{tree}"])
            == M5_DELIVERY_SCOPE_AMENDMENT_02_TREE,
            "DELIVERY_SCOPE_AMENDMENT_02_TREE",
        )
        require(
            capture(
                ["git", "rev-list", "--parents", "-n", "1", M5_DELIVERY_SCOPE_AMENDMENT_02]
            ).split()
            == [M5_DELIVERY_SCOPE_AMENDMENT_02, M5_DELIVERY_SCOPE_AMENDMENT_02_PARENT],
            "DELIVERY_SCOPE_AMENDMENT_02_PARENT",
        )
        require(
            capture(["git", "merge-base", M5_DELIVERY_SCOPE_AMENDMENT_02, "HEAD"])
            == M5_DELIVERY_SCOPE_AMENDMENT_02,
            "DELIVERY_SCOPE_AMENDMENT_02_ANCESTRY",
        )
        require(
            capture(
                [
                    "git",
                    "diff",
                    "--name-only",
                    M5_DELIVERY_SCOPE_AMENDMENT_02_PARENT,
                    M5_DELIVERY_SCOPE_AMENDMENT_02,
                ]
            ).splitlines()
            == ["docs/tasks/M5_HANDOFF.md"],
            "DELIVERY_SCOPE_AMENDMENT_02_PATHS",
        )
        require(
            not capture(
                [
                    "git",
                    "diff",
                    "--name-only",
                    M5_DELIVERY_ASSIGNMENT,
                    "HEAD",
                    "--",
                    *sorted(M5_DELIVERY_C0_DOCS),
                ]
            ),
            "DELIVERY_C0_DOCS_IMMUTABLE",
        )
    if foundation_budget:
        if event["event"] == "pull_request":
            require(event["base_sha"] == base, "FOUNDATION_BUDGET_EVENT_BASE")
        require(
            capture(["git", "rev-parse", M5_FOUNDATION_ASSIGNMENT + "^{tree}"])
            == M5_FOUNDATION_ASSIGNMENT_TREE,
            "FOUNDATION_BUDGET_ASSIGNMENT_TREE",
        )
        require(
            capture(["git", "merge-base", M5_FOUNDATION_ASSIGNMENT, "HEAD"])
            == M5_FOUNDATION_ASSIGNMENT,
            "FOUNDATION_BUDGET_ASSIGNMENT_ANCESTRY",
        )
        require(
            capture(["git", "rev-parse", M5_FOUNDATION_ASSIGNMENT + "^"]) == M5_FOUNDATION_BASE,
            "FOUNDATION_BUDGET_ASSIGNMENT_PARENT",
        )
        require(
            not capture(
                [
                    "git",
                    "diff",
                    "--name-only",
                    M5_FOUNDATION_ASSIGNMENT,
                    "HEAD",
                    "--",
                    *sorted(M5_FOUNDATION_C0_DOCS),
                ]
            ),
            "FOUNDATION_BUDGET_C0_DOCS_IMMUTABLE",
        )
    if configuration and event["event"] == "pull_request":
        require(event["base_sha"] == base, "CONFIGURATION_EVENT_BASE")
    if portfolio:
        if event["event"] == "pull_request":
            require(event["base_sha"] == base, "PORTFOLIO_EVENT_BASE")
        for name, revision, tree in (
            ("ASSIGNMENT", M5_PORTFOLIO_ASSIGNMENT, M5_PORTFOLIO_ASSIGNMENT_TREE),
            ("CONTRACT", M5_PORTFOLIO_CONTRACT, M5_PORTFOLIO_CONTRACT_TREE),
            ("CONTINUATION", M5_PORTFOLIO_CONTINUATION, M5_PORTFOLIO_CONTINUATION_TREE),
            ("CHECKPOINT", M5_PORTFOLIO_CHECKPOINT, M5_PORTFOLIO_CHECKPOINT_TREE),
            (
                "FINISH_ASSIGNMENT",
                M5_PORTFOLIO_FINISH_ASSIGNMENT,
                M5_PORTFOLIO_FINISH_ASSIGNMENT_TREE,
            ),
            ("REVIEW_BASE", M5_PORTFOLIO_REVIEW_BASE, M5_PORTFOLIO_REVIEW_BASE_TREE),
            (
                "CI_FIX_ASSIGNMENT",
                M5_PORTFOLIO_CI_FIX_ASSIGNMENT,
                M5_PORTFOLIO_CI_FIX_ASSIGNMENT_TREE,
            ),
            ("UNIT_REVIEW_BASE", M5_PORTFOLIO_UNIT_REVIEW_BASE, M5_PORTFOLIO_UNIT_REVIEW_BASE_TREE),
            (
                "UNIT_FIX_ASSIGNMENT",
                M5_PORTFOLIO_UNIT_FIX_ASSIGNMENT,
                M5_PORTFOLIO_UNIT_FIX_ASSIGNMENT_TREE,
            ),
            ("CORE_REVIEW_BASE", M5_PORTFOLIO_CORE_REVIEW_BASE, M5_PORTFOLIO_CORE_REVIEW_BASE_TREE),
            (
                "CORE_FIX_ASSIGNMENT",
                M5_PORTFOLIO_CORE_FIX_ASSIGNMENT,
                M5_PORTFOLIO_CORE_FIX_ASSIGNMENT_TREE,
            ),
        ):
            require(
                capture(["git", "rev-parse", revision + "^{tree}"]) == tree,
                "PORTFOLIO_" + name + "_TREE",
            )
            require(
                capture(["git", "merge-base", revision, "HEAD"]) == revision,
                "PORTFOLIO_" + name + "_ANCESTRY",
            )
        require(
            capture(["git", "merge-base", M5_PORTFOLIO_ASSIGNMENT, M5_PORTFOLIO_CONTRACT])
            == M5_PORTFOLIO_ASSIGNMENT,
            "PORTFOLIO_CONTRACT_ASSIGNMENT",
        )
        require(
            capture(["git", "rev-parse", M5_PORTFOLIO_CONTINUATION + "^"]) == M5_PORTFOLIO_CONTRACT,
            "PORTFOLIO_CONTINUATION_PARENT",
        )
        require(
            capture(["git", "rev-parse", M5_PORTFOLIO_CHECKPOINT + "^"])
            == M5_PORTFOLIO_CONTINUATION,
            "PORTFOLIO_CHECKPOINT_PARENT",
        )
        require(
            capture(["git", "rev-parse", M5_PORTFOLIO_FINISH_ASSIGNMENT + "^"])
            == M5_PORTFOLIO_CHECKPOINT,
            "PORTFOLIO_FINISH_ASSIGNMENT_PARENT",
        )
        require(
            capture(["git", "rev-parse", M5_PORTFOLIO_CI_FIX_ASSIGNMENT + "^"])
            == M5_PORTFOLIO_REVIEW_BASE,
            "PORTFOLIO_CI_FIX_ASSIGNMENT_PARENT",
        )
        require(
            capture(["git", "rev-parse", M5_PORTFOLIO_UNIT_FIX_ASSIGNMENT + "^"])
            == M5_PORTFOLIO_UNIT_REVIEW_BASE,
            "PORTFOLIO_UNIT_FIX_ASSIGNMENT_PARENT",
        )
        require(
            capture(["git", "rev-parse", M5_PORTFOLIO_CORE_FIX_ASSIGNMENT + "^"])
            == M5_PORTFOLIO_CORE_REVIEW_BASE,
            "PORTFOLIO_CORE_FIX_ASSIGNMENT_PARENT",
        )
        require(
            not capture(
                [
                    "git",
                    "diff",
                    "--name-only",
                    M5_PORTFOLIO_ASSIGNMENT,
                    "HEAD",
                    "--",
                    *sorted(M5_PORTFOLIO_C0_DOCS),
                ]
            ),
            "PORTFOLIO_C0_DOCS_IMMUTABLE",
        )
    if search:
        if event["event"] == "pull_request":
            require(event["base_sha"] == base, "SEARCH_EVENT_BASE")
        require(
            capture(["git", "rev-parse", M5_SEARCH_ASSIGNMENT + "^{tree}"])
            == M5_SEARCH_ASSIGNMENT_TREE,
            "SEARCH_ASSIGNMENT_TREE",
        )
        require(
            capture(["git", "merge-base", M5_SEARCH_ASSIGNMENT, "HEAD"]) == M5_SEARCH_ASSIGNMENT,
            "SEARCH_ASSIGNMENT_ANCESTRY",
        )
        require(
            not capture(
                [
                    "git",
                    "diff",
                    "--name-only",
                    M5_SEARCH_ASSIGNMENT,
                    "HEAD",
                    "--",
                    *sorted(M5_SEARCH_C0_DOCS),
                ]
            ),
            "SEARCH_C0_DOCS_IMMUTABLE",
        )
    if capability:
        if event["event"] == "pull_request":
            require(event["base_sha"] == base, "CAPABILITY_EVENT_BASE")
        require(
            capture(["git", "rev-parse", M5_CAPABILITY_ASSIGNMENT + "^{tree}"])
            == M5_CAPABILITY_ASSIGNMENT_TREE,
            "CAPABILITY_ASSIGNMENT_TREE",
        )
        require(
            capture(["git", "merge-base", M5_CAPABILITY_ASSIGNMENT, "HEAD"])
            == M5_CAPABILITY_ASSIGNMENT,
            "CAPABILITY_ASSIGNMENT_ANCESTRY",
        )
        require(
            capture(["git", "rev-parse", M5_CAPABILITY_C0_DOCS_REVISION + "^{tree}"])
            == M5_CAPABILITY_C0_DOCS_TREE,
            "CAPABILITY_C0_DOCS_TREE",
        )
        require(
            capture(["git", "merge-base", M5_CAPABILITY_C0_DOCS_REVISION, "HEAD"])
            == M5_CAPABILITY_C0_DOCS_REVISION,
            "CAPABILITY_C0_DOCS_ANCESTRY",
        )
        require(
            not capture(
                [
                    "git",
                    "diff",
                    "--name-only",
                    M5_CAPABILITY_C0_DOCS_REVISION,
                    "HEAD",
                    "--",
                    *sorted(M5_CAPABILITY_C0_DOCS),
                ]
            ),
            "CAPABILITY_C0_DOCS_IMMUTABLE",
        )
    if knowledge:
        if event["event"] == "pull_request":
            require(event["base_sha"] == base, "KNOWLEDGE_EVENT_BASE")
        require(
            capture(["git", "rev-parse", M5_KNOWLEDGE_ASSIGNMENT + "^{tree}"])
            == M5_KNOWLEDGE_ASSIGNMENT_TREE,
            "KNOWLEDGE_ASSIGNMENT_TREE",
        )
        require(
            capture(["git", "merge-base", M5_KNOWLEDGE_ASSIGNMENT, "HEAD"])
            == M5_KNOWLEDGE_ASSIGNMENT,
            "KNOWLEDGE_ASSIGNMENT_ANCESTRY",
        )
    require(capture(["git", "rev-parse", base + "^{tree}"]) == base_tree, "BASE_TREE")
    require(capture(["git", "merge-base", base, "HEAD"]) == base, "BASE_ANCESTRY")
    allowed = {
        "AGENTS.md",
        "tests/test_m2_4_browser_fixture.py",
        "tests/generic_pg_schema.py",
        "backend/src/asm/ai/runtime.py",
        "tests/test_m4_delivery.py",
        "backend/src/asm/telegram/client.py",
        "scripts/m4_runtime_pilot.py",
        "docs/runbooks/M4_RUNTIME_PILOT.md",
        "tests/test_m4_schema_postgres.py",
        "backend/src/asm/messaging/worker.py",
        "tests/test_m2_3_db_postgres.py",
        "backend/src/asm/ai/database.py",
        "backend/src/asm/ai/runtime_settings.py",
        "docs/runbooks/M4_POLZA_PROBE.md",
        "tests/test_m4_polza_runtime_postgres.py",
        "scripts/m4_runtime_db.py",
        "backend/src/asm/ai/provider_runtime.py",
        "backend/src/asm/ai/polza.py",
        "tests/test_foundation.py",
        "tests/test_postgres.py",
        "tests/test_m1_3_c0_acceptance.py",
        "tests/test_m1_3_api_postgres.py",
        "tests/test_auth_postgres.py",
        "scripts/native_context_db_catalog.py",
        "docs/TASK_REGISTER.md",
        "tests/test_m3_2_escalations_migrations.py",
        "tests/test_tenancy_postgres.py",
        "backend/src/asm/messaging/results.py",
        "tests/test_telegram_egress_postgres.py",
        "tests/test_m4_runtime_db_runner.py",
        "tests/test_m4_runtime_migrations.py",
        "backend/src/asm/telegram/provisioning.py",
        "tests/test_m4_polza_runtime.py",
        "backend/src/asm/foundation.py",
        "tests/test_m4_delivery_postgres.py",
        "docs/decisions/IMPL-004-m4-pilot-ai.md",
        "scripts/m2_4_browser_fixture.py",
        "tests/test_m3_1_native_context_postgres.py",
        "tests/test_m3_1_native_context_runtime_postgres.py",
        "backend/src/asm/messaging/database.py",
        "scripts/prepare_telegram_egress.py",
        "scripts/test_telegram_egress.sh",
        "tests/test_m3_1_guards_migrations.py",
        "tests/test_telegram_egress.py",
        "migrations/versions/0016_polza_runtime.py",
        "migrations/versions/0017_ai_reply_rights.py",
        "tests/test_m4_reply_rights_postgres.py",
        "tests/test_m4_reply_rights.py",
        "tests/polling/test_receiver.py",
        "tests/test_m4_polza_runtime_migrations.py",
        "tests/test_m2_3_setup.py",
        "docs/tasks/M4_HANDOFF.md",
        "tests/test_native_context_db_runner.py",
        "tests/test_m2_3_schema_postgres.py",
    }
    if delivery:
        allowed = M5_DELIVERY_PATHS
    elif foundation_budget:
        allowed = M5_FOUNDATION_PATHS
    elif portfolio:
        allowed = M5_PORTFOLIO_PATHS
    elif search:
        allowed = M5_SEARCH_PATHS
    elif capability:
        allowed = M5_CAPABILITY_PATHS
    elif knowledge:
        allowed = M5_KNOWLEDGE_PATHS
    elif configuration:
        allowed = M5_CONFIGURATION_PATHS
    elif planning:
        allowed = M5_PLAN_PATHS
    elif event["ref"] == "refs/heads/main":
        # The ordinary post-merge lane retains its original ancestry and checks.
        allowed = allowed | M5_PLAN_PATHS
    paths = capture(["git", "diff", "--name-only", base, "HEAD"]).splitlines()
    require(bool(paths) and set(paths) <= allowed, "POLZA_RUNTIME_WRITE_SET")
    admission = {
        "base": base,
        "base_tree": base_tree,
        "source": event["head"],
        "tree": event["tree"],
        "paths": paths,
        "result": "PASS",
    }
    if delivery:
        admission["scope_amendment"] = delivery_scope_amendment()
        admission["scope_amendment_02"] = delivery_scope_amendment_02()
    write(evidence / "source-admission.json", admission)
    return event, manifest


def catalog_comparison(expected, digest, nonfunction, declared):
    from asm.foundation import NATIVE_CONTEXT_PROFILE_SHA256, NATIVE_PROFILE_BODY_SHA256

    revision = expected["revision"]
    profile = (
        "platform.replied_client_followup_schema_profile()"
        if revision == "0065"
        else "platform.stale_ai_generation_schema_profile()"
        if revision == "0064"
        else "platform.human_turn_routing_schema_profile()"
        if revision == "0063"
        else "platform.cancelled_appointment_reminder_schema_profile()"
        if revision == "0062"
        else "platform.paid_confirmation_context_schema_profile()"
        if revision == "0061"
        else "platform.telegram_cover_up_handoff_schema_profile()"
        if revision == "0060"
        else "platform.client_request_withdrawal_schema_profile()"
        if revision == "0059"
        else "platform.accepted_quote_turn_schema_profile()"
        if revision == "0058"
        else "platform.telegram_service_request_schema_profile()"
        if revision == "0057"
        else "platform.turn_vision_schema_profile()"
        if revision == "0056"
        else "platform.ops_recovery_schema_profile()"
        if revision == "0055"
        else "platform.support_access_schema_profile()"
        if revision == "0054"
        else "platform.platform_ops_health_schema_profile()"
        if revision == "0053"
        else "platform.owner_ai_usage_schema_profile()"
        if revision == "0052"
        else "platform.owner_reminder_task_expiry_schema_profile()"
        if revision == "0051"
        else "platform.scheduling_reminder_routes_schema_profile()"
        if revision == "0050"
        else "platform.payment_hold_warning_schema_profile()"
        if revision == "0049"
        else "platform.owner_decision_wait_schema_profile()"
        if revision == "0048"
        else "platform.client_question_followup_schema_profile()"
        if revision == "0047"
        else "platform.appointment_reminder_policy_schema_profile()"
        if revision == "0046"
        else "platform.appointment_reminder_schema_profile()"
        if revision == "0045"
        else "platform.payment_review_schema_profile()"
        if revision == "0044"
        else "platform.fiscal_receipt_schema_profile()"
        if revision == "0043"
        else "platform.manual_payments_refunds_schema_profile()"
        if revision == "0042"
        else "platform.paid_hold_schema_profile()"
        if revision == "0041"
        else "platform.payment_reconciliation_schema_profile()"
        if revision == "0040"
        else "platform.payment_checkout_schema_profile()"
        if revision == "0039"
        else "platform.payment_obligation_schema_profile()"
        if revision == "0038"
        else "platform.scheduling_intent_schema_profile()"
        if revision == "0037"
        else "platform.scheduling_owner_day_schema_profile()"
        if revision == "0036"
        else "platform.scheduling_reschedule_schema_profile()"
        if revision == "0035"
        else "platform.scheduling_appointment_schema_profile()"
        if revision == "0034"
        else "platform.scheduling_hold_schema_profile()"
        if revision == "0033"
        else "platform.scheduling_availability_schema_profile()"
        if revision == "0032"
        else "platform.service_intent_schema_profile()"
        if revision == "0031"
        else "platform.quote_acceptance_schema_profile()"
        if revision == "0030"
        else "platform.quote_schema_profile()"
        if revision == "0029"
        else "platform.owner_decision_schema_profile()"
        if revision == "0028"
        else "platform.price_schema_profile()"
        if revision == "0027"
        else "platform.service_assessment_schema_profile()"
        if revision == "0026"
        else "platform.service_request_schema_profile()"
        if revision == "0025"
        else "platform.intake_v7_schema_profile()"
        if revision == "0024"
        else "platform.intake_schema_profile()"
        if revision == "0023"
        else "platform.portfolio_delivery_schema_profile()"
        if revision == "0022"
        else "platform.portfolio_schema_profile()"
        if revision == "0021"
        else "platform.knowledge_search_schema_profile()"
        if revision == "0020"
        else "platform.published_knowledge_schema_profile()"
        if revision == "0019"
        else "platform.business_configuration_schema_profile()"
        if revision == "0018"
        else "platform.ai_reply_rights_schema_profile()"
        if revision == "0017"
        else "platform.human_context_schema_profile()"
    )
    body_hash = expected["functions"][profile]["body_sha256"]
    declared_matches = (
        declared == {"schema_revision": revision, "valid": True, "profile_sha256": digest}
        and type(declared.get("valid")) is bool
    )
    profile_pin, body_pin = NATIVE_CONTEXT_PROFILE_SHA256, NATIVE_PROFILE_BODY_SHA256
    if revision == "0064":
        profile_pin = "e0f8a97ca10fb5eac2cb49b4e361337c4540a290a90a55e4474f6a6aa5f29ad6"
        body_pin = "8c12d39fd81432b03deed57bde3069cbac1cb796f7a53756fa7b72a19805eb74"
    if revision == "0063":
        profile_pin = "598d3543603466074b404fe702adb487957feb17abc66973eafc18c479c9bbb2"
        body_pin = "0d76c7bfb70c96911099e6a02a16521130f8fdf41b4a6304045290bb284aee25"
    if revision == "0062":
        profile_pin = "f19e441826c524c7b647ea8ecb6d9baa989152d7a5a5dd5daa05b32954ff1b4a"
        body_pin = "dfd107c4332f5420e26610bd049a5724c493a8ea12e84e1cde95673770af00b9"
    if revision == "0061":
        profile_pin = "21e104fb79af27acc5535156fe07fd304b497d2e0ae97a94dad788ecb15917e4"
        body_pin = "cbcfa61c0ea7b1ee81f06346c36336097b71adb364d00e62947a57fcf65f8112"
    if revision == "0060":
        profile_pin = "9a743a5bb0ad6bd0d0465732c8cd05b6b0c582eb4611c3061f4761f3d261490a"
        body_pin = "55865dc07d7acb527e6ab85e1ca6b7ff6907ee07b5e2a0831de57fc778dc447f"
    if revision == "0059":
        profile_pin = "1807f114431f53627589ddad330753385bd5de56e376187388fc07c0523fc3e0"
        body_pin = "588c12d3949622647d0b4d0c596c1f7acc47c64de7803f781e929d782aaa8f9b"
    if revision == "0058":
        profile_pin = "df47292847c985ea30124e99b156c0df02d387ad90ea467ccf8b75307eed4836"
        body_pin = "6261a2a603737a7f754f926ebe8f1db7bb43367fd16bcc92aa8e13c740689b44"
    if revision == "0056":
        profile_pin = "68757c3f3646c528365a22d12aa9d1caa1b9ba9d9d458d11e8865c54bb593204"
        body_pin = "db53944808b8748d48ab7cd523850a760ae702ec0e42022a46084e56ce9d6330"
    if revision == "0055":
        profile_pin = "ccc8870b92cdface61d9de6f95074ee941b99dd0c654270dfc616593c3260075"
        body_pin = "b8c7ecef719640658352ab3265a806e19823f53330c1ed8957a78296c8c47e85"
    if revision == "0054":
        profile_pin = "5f074066d5d4a7e0060429a2cf26321495667877ed2577b6788ba57f8bf9fb73"
        body_pin = "bf94857efcb6fbff48e4c05b93c2b8978901081b55d7756c078b03cebdad82f4"
    if revision == "0052":
        profile_pin = "69542fc6f42668333526844a322622e92cd08c90753a185a96bd66e41f586847"
        body_pin = "b8787f83b7c605c04633d55c9fa6152eb872835ff3dff656b36f5731ab48d5c1"
    if revision == "0051":
        profile_pin = "53c084d7c25612636907f5b394fca1f24131a0b06dfeef53fb46301dd51c0c0d"
        body_pin = "6abab279bda10e508936b814312631d6886a55abbe02583fa92ef68ea6b3418e"
    if revision == "0050":
        profile_pin = "3829ac0db0bf741e4d8ac9c137442f3cb33245a755c4b6ed989e7d1be132b8dd"
        body_pin = "dde2fa46e3f95cc9febee0b35915eb8a72df5c43c4ef59074f59117f8926dbd2"
    if revision == "0048":
        profile_pin = "dd3734c482dda34f3c0d2cd79b4b3d7b868f0891f656bf406f728d1339340866"
        body_pin = "b124dbacd592e3c70ff13d4857ed37664d099de5a28b8fb9bbd594afa29825ab"
    if revision == "0045":
        profile_pin = "9afd56cafe26d9c599c74e4db1d1791c4855cba4cc84a9a6232e218885b58efa"
        body_pin = "32a767927a58a2f25bbe15ee39e219c04463ff50b3191291887dc8c7802adfeb"
    if revision == "0044":
        profile_pin = "38380f89f6d57cf45e212215817c98344e5c241c62cab3c06a05bbb4ea9af8f4"
        body_pin = "4e09d7f0d416d1a6e00dd0cf2bd32718a38026baefbdc06df2eac9a39a500979"
    if revision == "0043":
        profile_pin = "e401b8965cbee2c5d7c28e85fdaf86dbde89a42ccc565ca88a6f7d4b2f2241b8"
        body_pin = "14bd33e8e0185727fb5a59cfea5aada3cc3c1f7c82cde1c96a1638ce88cf37c6"
    if revision == "0042":
        profile_pin = "7ec29f7ffe3b427f732806551dcdcc24e43ad207ab20cab5843cfe9c9bbfa858"
        body_pin = "1fc304adf3f2e63981017e575a2de14b9486c818710f20d93fbe6fa4b44a1108"
    if revision == "0041":
        profile_pin = "7d3a75509217597e9fb2a4e9d374432aeb8498f45da5c2b43a0fc12420a89f4d"
        body_pin = "638ae12b1fc9ecb5176bf0aeb5ef072b8d347b3ca6733deb3db04c29089f99d7"
    if revision == "0040":
        profile_pin = "6b8fbd0191ca89fd069253685f6134593c1d91f7a8b0cd096f208fc19059c3c3"
        body_pin = "7ded2c9bf20c8cc5ccda59c0ba8a3393dbff9f761ac8ff76035aaa1847b96bb2"
    if revision == "0039":
        profile_pin = "9ef9419aa9bf8b3df5bb4a55cb625139d26e84ddd52f7661212035eb48054745"
        body_pin = "0b0e4178b728080b7c079c044b3dd2c170793a38a98069b4d7905cc38efcaee9"
    if revision == "0038":
        profile_pin = "04ff0becf89d4d64797d6fa9dd9dccc95d32456f2b30638d63db9bd078a3d8f1"
        body_pin = "98159969ac96c1a4859404a3ac916a8ae784facdde2696b946dec14533a83738"
    if revision == "0037":
        profile_pin = "91923a224190e212d3731ba2821bb58889a40a4a2a69d254268fb0b40a866608"
        body_pin = "e2764dac3006d15df4c8b92212daa3889262cc93bb22c5f3a575f7c28c4aa3eb"
    if revision == "0035":
        profile_pin = "7cbed2658b9da13d3a1d2d824db38a661688db5726979a79c12ea09cd29b4a9c"
        body_pin = "96d5725c3f8115f0b5ae57d21971d20114bd2c592e370e078faea014349c251c"
    if revision == "0034":
        profile_pin = "653aba94259bf7fca5a7850759e8e6ff1e502aee4ffcfcdbdb09f0d99f7920e9"
        body_pin = "a1b45e3cba90f7c74a605bdd96a7e826d896ae3e476bdf33bb67f84123c95a6e"
    if revision == "0033":
        profile_pin = "e4b8a3c8948809a551a0ae498c82c18de7234c65c4cec91bed3e119d9ab56549"
        body_pin = "673880b331e339002341a5c68d309f8773ad0b5e25c0d497bcbb7ef090af9ed8"
    if revision == "0032":
        profile_pin = "725cf0747670fa80ce466c1a3d7d5c4fff067b20511d25fce2b5a27bf5ffa4be"
        body_pin = "23427da17dafa22d38cbbbbde6373ad0e8d5797ea66e8296a3f988c7d5d79dc0"
    if revision == "0031":
        profile_pin = "8195438f71fbd1974693c455563ffb59c316e8ccc8322d91bf22094b6a58160f"
        body_pin = "5137696e913ec4c7e2611c3037d14a41788f9d5901190637b0a5e323a85e478e"
    if revision == "0030":
        profile_pin = "381ad09d9d2605a0dec1b588801d0c7860a5c637ea96a42fdb045fb7488ecafa"
        body_pin = "d0667d174310adceddd05fbb476fbe3e5694d3dee4d048f34d4e664ae19c7dd9"
    if revision == "0029":
        profile_pin = "09f4e715939c5ebb4024d0d992f8dbc8f09a5129c87187ea3267cf26f2a6fb87"
        body_pin = "44596761e8003b068323bccc1f0937cb4fcb1116543796096a78de0e267f3f0f"
    if revision == "0026":
        profile_pin = "4c51a6773a39f4596dbf6da3dcc36e4ff0dfa0e0ed8eadaa399734aff2ed9910"
        body_pin = "c7c9624fcc55e4ff00a3b4abf7ec8e907f099898ec41a21fc3fbfef5d68493f8"
    if revision == "0025":
        profile_pin = "98be26f6a296c95d4e9a489d0a63db6f1c0e8b36df391c6cb7ab6b32058c6bde"
        body_pin = "b6fb012dec5fcc2e74b1ed83ff11a3c2d02ac82cdb819a7062a6d70abdbd95a0"
    if revision == "0024":
        profile_pin = "33fbfcc9e3c09021ea7bc38de857706a8f23270d7c1dcd79d55ed20f3a5b63c0"
        body_pin = "ab79bb829f4c2262557732cd4bfff38145231038c5504d0edfca58845a98ceac"
    if revision == "0023":
        profile_pin = "4732ea9f9b0039b8616daf081f78e0ce4731a63884605eb88fe22bfb5851179d"
        body_pin = "87197672ba2e5476ec2657e5c1d96c49ef78eff6892c26258f0fb3eb8c07e899"
    if revision == "0022":
        profile_pin = "5e4191f74a2eba509085072acc5d4fc62366207d4b434a33a770d504273a2bc7"
        body_pin = "499d3b25887b3dd50f0a2f8f7e7b324d8cca226a270a3dd99e5506e376733bf0"
    if revision == "0019":
        profile_pin = "e2bfd685188e1b67430de02c03eb3cef3af8f13de74e13d641032085b3b23c36"
        body_pin = "93c1c8615c17619929194606686ebd21b7f99afa7698cfd425bb6b65035137f5"
    if revision == "0018":
        profile_pin = "01bb105b2012725a3905cf5fcf9826f9f58afd21897caf237645dbd7a88c0999"
        body_pin = "0f9dcf5d0a11c56e4d78f76626c70ea7f705962aa6bbd71a1cde183f5c530498"
    if revision == "0017":
        # Accepted0017 pins stay closed for its historical checker. They are
        # never substituted for the successor application's readiness gate.
        profile_pin = "b01e35c20cf91788c863ddebd78de8c1c54ac19896f6f16388e2295eba5c3538"
        body_pin = "6b635b12b8d2e7f0f69500792d7ec3b1c71cd0f85c51e810e3332b910b6189c0"
    pin_matches = revision == "0013" or digest == profile_pin
    body_matches = revision == "0013" or body_hash == body_pin
    return {
        "revision": revision,
        "independent_profile_sha256": digest,
        "nonfunction_sha256": hashlib.sha256(nonfunction.encode()).hexdigest(),
        "functions_checked": len(expected["functions"]),
        "tables_checked": len(expected["columns"]),
        "verifier_body_sha256": body_hash,
        "application_body_pin_matches": body_matches,
        "application_profile_pin": profile_pin,
        "application_body_pin": body_pin,
        "all_source_bodies_security_roles_nonfunction": "PASS",
        "declared_equals_independent": declared_matches,
        "application_pin_matches": pin_matches,
        "failed_predicate": "CATALOG_DECLARED_PROFILE"
        if not declared_matches
        else "APPLICATION_VERIFIER_BODY_PIN"
        if not body_matches
        else "APPLICATION_FULL_CATALOG_PIN"
        if not pin_matches
        else None,
    }


def stock_catalog():
    """Independent stock facts before consulting the installed verifier/pin."""
    import psycopg
    from psycopg.rows import dict_row
    from sqlalchemy.engine import make_url

    from scripts import native_context_db_catalog as catalog

    url = make_url(os.environ["ASM_MIGRATION_DATABASE_URL"])
    require(url.database == "asm_test" and url.username == "asm_migrator", "CATALOG_TARGET")
    with psycopg.connect(
        url.set(drivername="postgresql").render_as_string(hide_password=False)
    ) as c:
        c.execute("SET TRANSACTION READ ONLY")
        for sql in (
            "SET LOCAL search_path=pg_catalog,pg_temp",
            "SET LOCAL timezone='UTC'",
            "SET LOCAL extra_float_digits=3",
            "SET LOCAL statement_timeout='10s'",
        ):
            c.execute(sql)
        revision = c.execute("SELECT version_num FROM platform.alembic_version").fetchone()[0]
        require(
            revision
            in {
                "0013",
                "0017",
                "0018",
                "0019",
                "0020",
                "0021",
                "0022",
                "0023",
                "0024",
                "0025",
                "0026",
                "0027",
                "0028",
                "0029",
                "0030",
                "0031",
                "0032",
                "0033",
                "0034",
                "0035",
                "0036",
                "0037",
                "0038",
                "0039",
                "0040",
                "0041",
                "0042",
                "0043",
                "0044",
                "0045",
                "0046",
                "0047",
                "0048",
                "0049",
                "0050",
                "0051",
                "0052",
                "0053",
                "0054",
                "0055",
                "0056",
                "0057",
                "0058",
                "0059",
                "0060",
                "0061",
                "0062",
                "0063",
                "0064",
                "0065",
            },
            "CATALOG_REVISION",
        )
        destination = evidence_path() / ("catalog-" + revision)
        destination.mkdir(mode=0o700)
        expected = catalog.source_catalog(catalog.ROOT, revision)
        write(destination / "expected-source-catalog.json", expected)
        if revision in {
            "0017",
            "0018",
            "0019",
            "0020",
            "0021",
            "0022",
            "0023",
            "0024",
            "0025",
            "0026",
            "0027",
            "0028",
            "0029",
            "0030",
            "0031",
            "0032",
            "0033",
            "0034",
            "0035",
            "0036",
            "0037",
            "0038",
            "0039",
            "0040",
            "0041",
            "0042",
            "0043",
            "0044",
            "0045",
            "0046",
            "0047",
            "0048",
            "0049",
            "0050",
            "0051",
            "0052",
            "0053",
            "0054",
            "0055",
            "0056",
            "0057",
            "0058",
            "0059",
            "0060",
            "0061",
            "0062",
            "0063",
            "0064",
            "0065",
        }:
            write(
                destination / "embedded-invariant.json", catalog.compare_embedded_profile(expected)
            )
        (destination / "independent-catalog.sql").write_text(
            catalog.CATALOG_SQL + ";\n" + catalog.FUNCTION_SQL + ";\n" + catalog.ROLE_SQL
        )
        full, nonfunction = c.execute(catalog.CATALOG_SQL).fetchone()
        (destination / "installed-catalog.pg-json.txt").write_text(full)
        (destination / "installed-nonfunction.pg-json.txt").write_text(nonfunction)
        locale = c.execute(
            "SELECT jsonb_build_object('server_version',current_setting('server_version'),'server_version_num',current_setting('server_version_num'),'lc_collate',datcollate,'lc_ctype',datctype,'provider',datlocprovider,'locale',to_jsonb(d)->'datlocale','collation_version',datcollversion,'encoding',pg_encoding_to_char(encoding)) FROM pg_database d WHERE datname=current_database()"
        ).fetchone()[0]
        locale["function_order"] = [row[0] for row in json.loads(full)["functions"]]
        locale["function_order_C"] = c.execute(
            "SELECT p.oid::regprocedure::text FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname IN ('app','platform') AND p.prokind='f' ORDER BY p.oid::regprocedure::text COLLATE \"C\""
        ).fetchall()
        write(destination / "locale-and-order.json", locale)
        require(locale["server_version_num"] == "180006", "CATALOG_SERVER_VERSION")
        c.row_factory = dict_row
        functions = c.execute(catalog.FUNCTION_SQL).fetchall()
        resolved = {
            r["signature"]: r["oid"]
            for r in c.execute(
                "SELECT signature,to_regprocedure(signature)::oid::bigint AS oid FROM unnest(%s::text[]) AS source(signature) ORDER BY signature",
                (sorted(expected["functions"]),),
            ).fetchall()
        }
        write(
            destination / "installed-function-oids.json",
            {"functions": functions, "resolved": resolved},
        )
        roles = c.execute(catalog.ROLE_SQL).fetchall()
        memberships = c.execute(
            "SELECT roleid,member FROM pg_auth_members WHERE roleid IN ('asm_runtime'::regrole,'asm_migrator'::regrole) OR member IN ('asm_runtime'::regrole,'asm_migrator'::regrole)"
        ).fetchall()
        owned = c.execute(
            "SELECT (SELECT count(*) FROM pg_database WHERE datdba='asm_runtime'::regrole) + (SELECT count(*) FROM pg_namespace WHERE nspowner='asm_runtime'::regrole) + (SELECT count(*) FROM pg_class WHERE relowner='asm_runtime'::regrole) + (SELECT count(*) FROM pg_proc WHERE proowner='asm_runtime'::regrole) AS count"
        ).fetchone()["count"]
        write(
            destination / "roles.json",
            {"roles": roles, "memberships": memberships, "owned_by_runtime": owned},
        )
        catalog.compare_roles(roles, memberships, owned)
        catalog.compare_functions(expected["functions"], functions, resolved)
        digest = catalog.compare_snapshot(expected["columns"], full, nonfunction, revision=revision)
        profile = (
            "platform.replied_client_followup_schema_profile()"
            if revision == "0065"
            else "platform.stale_ai_generation_schema_profile()"
            if revision == "0064"
            else "platform.human_turn_routing_schema_profile()"
            if revision == "0063"
            else "platform.cancelled_appointment_reminder_schema_profile()"
            if revision == "0062"
            else "platform.paid_confirmation_context_schema_profile()"
            if revision == "0061"
            else "platform.telegram_cover_up_handoff_schema_profile()"
            if revision == "0060"
            else "platform.client_request_withdrawal_schema_profile()"
            if revision == "0059"
            else "platform.accepted_quote_turn_schema_profile()"
            if revision == "0058"
            else "platform.telegram_service_request_schema_profile()"
            if revision == "0057"
            else "platform.turn_vision_schema_profile()"
            if revision == "0056"
            else "platform.ops_recovery_schema_profile()"
            if revision == "0055"
            else "platform.support_access_schema_profile()"
            if revision == "0054"
            else "platform.platform_ops_health_schema_profile()"
            if revision == "0053"
            else "platform.owner_ai_usage_schema_profile()"
            if revision == "0052"
            else "platform.owner_reminder_task_expiry_schema_profile()"
            if revision == "0051"
            else "platform.scheduling_reminder_routes_schema_profile()"
            if revision == "0050"
            else "platform.payment_hold_warning_schema_profile()"
            if revision == "0049"
            else "platform.owner_decision_wait_schema_profile()"
            if revision == "0048"
            else "platform.client_question_followup_schema_profile()"
            if revision == "0047"
            else "platform.appointment_reminder_policy_schema_profile()"
            if revision == "0046"
            else "platform.appointment_reminder_schema_profile()"
            if revision == "0045"
            else "platform.payment_review_schema_profile()"
            if revision == "0044"
            else "platform.fiscal_receipt_schema_profile()"
            if revision == "0043"
            else "platform.manual_payments_refunds_schema_profile()"
            if revision == "0042"
            else "platform.paid_hold_schema_profile()"
            if revision == "0041"
            else "platform.payment_reconciliation_schema_profile()"
            if revision == "0040"
            else "platform.payment_checkout_schema_profile()"
            if revision == "0039"
            else "platform.payment_obligation_schema_profile()"
            if revision == "0038"
            else "platform.scheduling_intent_schema_profile()"
            if revision == "0037"
            else "platform.scheduling_owner_day_schema_profile()"
            if revision == "0036"
            else "platform.scheduling_reschedule_schema_profile()"
            if revision == "0035"
            else "platform.scheduling_appointment_schema_profile()"
            if revision == "0034"
            else "platform.scheduling_hold_schema_profile()"
            if revision == "0033"
            else "platform.scheduling_availability_schema_profile()"
            if revision == "0032"
            else "platform.service_intent_schema_profile()"
            if revision == "0031"
            else "platform.quote_acceptance_schema_profile()"
            if revision == "0030"
            else "platform.quote_schema_profile()"
            if revision == "0029"
            else "platform.owner_decision_schema_profile()"
            if revision == "0028"
            else "platform.price_schema_profile()"
            if revision == "0027"
            else "platform.service_assessment_schema_profile()"
            if revision == "0026"
            else "platform.service_request_schema_profile()"
            if revision == "0025"
            else "platform.intake_v7_schema_profile()"
            if revision == "0024"
            else "platform.intake_schema_profile()"
            if revision == "0023"
            else "platform.portfolio_delivery_schema_profile()"
            if revision == "0022"
            else "platform.portfolio_schema_profile()"
            if revision == "0021"
            else "platform.knowledge_search_schema_profile()"
            if revision == "0020"
            else "platform.published_knowledge_schema_profile()"
            if revision == "0019"
            else "platform.business_configuration_schema_profile()"
            if revision == "0018"
            else "platform.ai_reply_rights_schema_profile()"
            if revision == "0017"
            else catalog.PROFILE
        )
        declared = c.execute("SELECT " + profile + " AS profile").fetchone()["profile"]
        write(destination / "declared-profile.json", declared)
        comparison = catalog_comparison(expected, digest, nonfunction, declared)
        write(destination / "comparison.json", comparison)
        require(comparison["failed_predicate"] is None, comparison["failed_predicate"])


async def readiness():
    from asm.foundation import RuntimeDatabase, Settings

    runtime = RuntimeDatabase(Settings())
    try:
        await runtime.check()
        from asm.foundation import DATABASE_SCHEMA_REVISION

        write(
            evidence_path() / "readiness.json",
            {"revision": DATABASE_SCHEMA_REVISION, "runtime_check": "PASS"},
        )
    finally:
        await runtime.close()


def compose(root):
    return DOCKER + [
        "compose",
        "--project-name",
        "asm-" + root.name,
        "--env-file",
        str(root / "private/test.env"),
        "--env-file",
        "infra/images.lock.env",
        "-f",
        "compose.yaml",
        "--profile",
        "test",
    ]


def capture(args):
    result = subprocess.run(args, capture_output=True, timeout=30)
    require(result.returncode == 0 and len(result.stdout) < 1048576, "INSPECTION_FAILED")
    return result.stdout.decode().strip()


def sanitize(raw, root):
    value = raw.decode(errors="replace")
    env = root / "private/test.env"
    if env.exists():
        for line in env.read_text().splitlines():
            secret = line.partition("=")[2]
            if secret:
                value = value.replace(secret, "[REDACTED]")
    value = re.sub(r"postgres(?:ql)?(?:\+[a-z]+)?://[^\s\"']+", "[REDACTED_DSN]", value)
    return value


def phase(root, label, args, budget, *, separate_stdout=False):
    reports = root / "evidence/phases"
    reports.mkdir(exist_ok=True, mode=0o700)
    start = time.monotonic()
    entry = {"phase": label, "command": args, "budget_seconds": budget, "started_utc": time.time()}
    write(reports / "active.json", entry)
    private = root / ("private/" + label + ".log")
    with (
        private.open("wb") as output,
        (
            (root / ("private/" + label + ".stdout")).open("wb")
            if separate_stdout
            else contextlib.nullcontext(output)
        ) as stdout,
    ):
        process = subprocess.Popen(args, stdout=stdout, stderr=output, start_new_session=True)
        try:
            code = process.wait(timeout=budget)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=10)
            code = 124
    entry.update(exit_code=code, seconds=time.monotonic() - start)
    write(reports / (label + ".json"), entry)
    with private.open("rb") as stream:
        raw = stream.read(8388609)
    if len(raw) > 8388608:
        raw = raw[:8388608]
        entry["log_incomplete"] = True
        write(reports / (label + ".json"), entry)
    (reports / (label + ".log")).write_text(sanitize(raw, root))
    print("M4_PG_PHASE=" + label + " EXIT=" + str(code), flush=True)
    require(code == 0, label.upper().replace("-", "_") + "_FAILED")


def stack_diagnostics(root, prefix):
    """Bounded startup evidence: states and known schema-refusal fields only."""
    evidence = root / "evidence"
    evidence.mkdir(exist_ok=True, mode=0o700)
    result = {"services": [], "schema_refusals": [], "probe_errors": []}
    for kind, tail in (
        ("states", ["ps", "--all", "--format", "json"]),
        ("logs", ["logs", "--no-color", "--tail", "80", "api", "worker", "migrate"]),
    ):
        try:
            proc = subprocess.run([*prefix, *tail], capture_output=True, timeout=10)
            if proc.returncode or len(proc.stdout) > 262144:
                result["probe_errors"].append(
                    {"probe": kind, "exit": proc.returncode, "bounded": len(proc.stdout) <= 262144}
                )
                continue
            raw = proc.stdout.decode(errors="replace")
            if kind == "states":
                rows = (
                    json.loads(raw)
                    if raw.lstrip().startswith("[")
                    else [json.loads(line) for line in raw.splitlines() if line.strip()]
                )
                for row in rows[:32]:
                    service = row.get("Service", "")
                    if re.fullmatch(r"[a-z][a-z0-9-]{0,48}", service):
                        result["services"].append(
                            {
                                "service": service,
                                "state": row.get("State")
                                if row.get("State")
                                in {
                                    "running",
                                    "exited",
                                    "created",
                                    "restarting",
                                    "dead",
                                    "removing",
                                    "paused",
                                }
                                else "UNKNOWN",
                                "health": row.get("Health")
                                if row.get("Health") in {"", "healthy", "unhealthy", "starting"}
                                else "UNKNOWN",
                                "exit_code": row.get("ExitCode")
                                if type(row.get("ExitCode")) is int
                                else None,
                            }
                        )
            else:
                for line in raw.splitlines():
                    if "{" not in line:
                        continue
                    try:
                        row = json.loads(line[line.index("{") :])
                    except ValueError:
                        continue
                    if (
                        type(row) is dict
                        and row.get("component") == "schema-admission"
                        and row.get("event") == "refused"
                        and row.get("stage")
                        in {"VERIFIER_BODY_OR_SECURITY", "DECLARED_PROFILE_OR_FULL_PIN"}
                    ):
                        error = row.get("error_type", "")
                        if re.fullmatch(r"[A-Za-z][A-Za-z0-9]{0,60}", error):
                            result["schema_refusals"].append(
                                {"stage": row["stage"], "error_type": error}
                            )
        except Exception as error:
            result["probe_errors"].append({"probe": kind, "error_type": type(error).__name__})
    write(evidence / "stack-diagnostics.json", result)


def checks(root, *args, plugin=False):
    command = compose(root) + [
        "run",
        "--rm",
        "--no-deps",
        "-T",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "--volume",
        str(root / "evidence") + ":/evidence",
    ]
    if plugin:
        command += ["-e", "ASM_M4_PG_PLUGIN=1"]
        expected = {
            "SOURCE_SHA": os.environ["GITHUB_SHA"],
            "SOURCE_TREE": capture(["git", "rev-parse", "HEAD^{tree}"]),
            "RUN_ID": os.environ["GITHUB_RUN_ID"],
            "RUN_ATTEMPT": os.environ["GITHUB_RUN_ATTEMPT"],
        }
        for name, value in expected.items():
            command += ["-e", "ASM_M4_" + name + "=" + value]
    return command + ["checks", *args]


def inventory(root):
    project = "asm-" + root.name
    return {
        "containers": capture(
            DOCKER + ["ps", "-aq", "--filter", "label=com.docker.compose.project=" + project]
        ).split(),
        "networks": capture(
            DOCKER + ["network", "ls", "-q", "--filter", "name=^" + project + "_default$"]
        ).split(),
        "volumes": capture(DOCKER + ["volume", "ls", "-q", "--filter", "name=" + project]).split(),
    }


def current_native_checks(root, label, *args):
    """Use the built locked image, actual read-only Git checkout and owned DB namespace."""
    values = dict(
        line.split("=", 1) for line in (root / "private/test.env").read_text().splitlines()
    )
    env = {
        "ASM_ENVIRONMENT": "TEST",
        "ASM_NATIVE_TEST_ALLOW_RESET": "1",
        "ASM_M4_CURRENT_NATIVE": "1",
        "ASM_M4_PG_PLUGIN": "1",
        "GIT_OPTIONAL_LOCKS": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
        "ASM_M4_SOURCE_SHA": os.environ["GITHUB_SHA"],
        "ASM_M4_SOURCE_TREE": capture(["git", "rev-parse", "HEAD^{tree}"]),
        "ASM_M4_RUN_ID": os.environ["GITHUB_RUN_ID"],
        "ASM_M4_RUN_ATTEMPT": "1",
    }
    for name, user, key, database, driver in (
        (
            "ASM_DATABASE_URL",
            "asm_runtime",
            "PG_RUNTIME_PASSWORD",
            "asm_test",
            "postgresql+psycopg",
        ),
        (
            "ASM_MIGRATION_DATABASE_URL",
            "asm_migrator",
            "PG_MIGRATION_PASSWORD",
            "asm_test",
            "postgresql+psycopg",
        ),
        ("ASM_NATIVE_TEST_ADMIN_URL", "asm_admin", "PG_ADMIN_PASSWORD", "postgres", "postgresql"),
    ):
        env[name] = f"{driver}://{user}:{values[key]}@127.0.0.1:5432/{database}"
    env_path = root / "private/native.env"
    env_path.write_text("".join(k + "=" + v + "\n" for k, v in env.items()))
    identity = capture(compose(root) + ["ps", "-q", "postgres-test"])
    image = capture(
        DOCKER + ["image", "inspect", "--format", "{{.Id}}", "asm-" + root.name + "-checks"]
    )
    return DOCKER + [
        "run",
        "--rm",
        "--cidfile",
        str(root / ("private/" + label + ".cid")),
        "--label",
        "com.docker.compose.project=asm-" + root.name,
        "--label",
        "asm.m4.run=" + os.environ["GITHUB_RUN_ID"],
        "--label",
        "asm.m4.attempt=1",
        "--network",
        "container:" + identity,
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "--env-file",
        str(env_path),
        "--volume",
        str(Path.cwd()) + ":/app:ro",
        "--volume",
        str(root / "evidence") + ":/evidence",
        image,
        *args,
    ]


def collect_current_native():
    import pytest

    require(not os.environ.get("PYTEST_ADDOPTS"), "CURRENT_NATIVE_EXTERNAL_SELECTION")
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    data = {"nodeids": [], "deselected": []}

    class Inventory:
        def pytest_collection_finish(self, session):
            data["nodeids"] = [item.nodeid for item in session.items]
            require(data["nodeids"] == CURRENT_NATIVE_NODES, "CURRENT_NATIVE_SELECTION")
            require(
                all(
                    not item.get_closest_marker(m)
                    for item in session.items
                    for m in ("skip", "skipif", "xfail")
                ),
                "CURRENT_NATIVE_SKIP",
            )

        def pytest_deselected(self, items):
            data["deselected"].extend(item.nodeid for item in items)

        def pytest_runtest_setup(self, item):
            raise RuntimeError("INVENTORY_MUST_NOT_EXECUTE")

    code = 1
    try:
        code = int(
            pytest.main(
                [
                    *CURRENT_NATIVE_NODES,
                    "--collect-only",
                    "-q",
                    "-p",
                    "pytest_asyncio.plugin",
                    "-p",
                    "no:cacheprovider",
                ],
                plugins=[Inventory()],
            )
        )
    finally:
        write(evidence_path() / "current-native-inventory.json", {**data, "collection_exit": code})
    require(code == 0 and not data["deselected"], "CURRENT_NATIVE_COLLECTION")


def cleanup(root):
    evidence = root / "evidence"
    if not (root / "owned.json").exists():
        if evidence.exists():
            write(evidence / "cleanup.json", {"outcome": "NOT_OWNED_NOT_TOUCHED"})
        return
    attempts = []
    if (evidence / "cleanup.json").exists():
        old = json.loads((evidence / "cleanup.json").read_text())
        attempts = old.get("attempts", [])
        if old.get("outcome") == "PASS":
            require(not any(inventory(root).values()), "RESOURCES_REAPPEARED")
            return
    owner = json.loads((root / "owned.json").read_text())
    require(
        owner
        == {"project": "asm-" + root.name, "run_id": os.environ["GITHUB_RUN_ID"], "attempt": 1},
        "CLEANUP_OWNERSHIP",
    )
    try:
        # A cancelled docker-run client need not have stopped its container.
        # Its cidfile and exact run/project labels bind this cleanup authority.
        for cidfile in sorted((root / "private").glob("*.cid")):
            cid = cidfile.read_text().strip()
            require(re.fullmatch(r"[0-9a-f]{64}", cid), "NATIVE_CLEANUP_ID")
            if capture(DOCKER + ["ps", "-aq", "--filter", "id=" + cid]):
                labels = json.loads(
                    capture(DOCKER + ["inspect", "--format", "{{json .Config.Labels}}", cid])
                )
                require(
                    all(
                        labels.get(k) == v
                        for k, v in {
                            "com.docker.compose.project": "asm-" + root.name,
                            "asm.m4.run": os.environ["GITHUB_RUN_ID"],
                            "asm.m4.attempt": "1",
                        }.items()
                    ),
                    "NATIVE_CLEANUP_OWNERSHIP",
                )
                phase(root, "native-cleanup-" + cidfile.stem, DOCKER + ["rm", "-f", cid], 30)
        phase(
            root,
            "cleanup-command-" + str(len(attempts) + 1),
            compose(root)
            + ["down", "--volumes", "--remove-orphans", "--rmi", "local", "--timeout", "10"],
            60,
        )
        remaining = inventory(root)
        require(not any(remaining.values()), "CLEANUP_INCOMPLETE")
        attempts.append({"outcome": "PASS", "remaining": remaining})
        write(evidence / "cleanup.json", {"outcome": "PASS", "attempts": attempts})
        shutil.rmtree(root / "private")
    except Exception as error:
        attempts.append({"outcome": "FAIL", **failure_details(error)})
        write(evidence / "cleanup.json", {"outcome": "FAIL", "attempts": attempts})
        raise


def run(root):
    # Each complete module owns a fresh cluster. In particular, used 0014/0015
    # downgrade guards are observed before destruction, never bypassed by row reset.
    require(not root.exists(), "RUN_ALREADY_STARTED")
    (root / "evidence").mkdir(parents=True, mode=0o700)
    (root / "private").mkdir(mode=0o700)
    event, manifest = admit_source(root / "evidence")
    mode = "targeted" if event["ref"] == "refs/heads/" + TARGETED_BRANCH else "runtime"
    write(root / "evidence/mode.json", {"mode": mode})
    # This finite extension is selected only after exact source admission. No
    # environment/CLI override, and the historical/targeted routes remain 600s.
    sql_test_budget_seconds = (
        900
        if mode == "runtime"
        and (
            scheduling_event(event)
            or m6_4b_event(event)
            or m6_intents_event(event)
            or m6_acceptance_event(event)
            or m6_quote_event(event)
            or m6_decision_event(event)
            or m6_pricing_event(event)
            or m6_assessment_event(event)
            or m6_request_event(event)
            or plan_for_event(event)
            or v7_fix_event(event)
            or intake_event(event)
            or delivery_event(event)
            or foundation_budget_event(event)
            or portfolio_event(event)
            or search_event(event)
            or capability_event(event)
            or knowledge_event(event)
        )
        else 600
    )
    run_admitted(root, event, manifest, mode, sql_test_budget_seconds=sql_test_budget_seconds)


def run_admitted(root, event, manifest, mode, *, sql_test_budget_seconds=600):
    # No resource access or credentials before the complete source admission.
    require(mode in {"targeted", "runtime"}, "R5_MODE")
    modules = ["preflight", *MODULES]
    planned = dict(zip(MODULES[:3], (35, 22, 9), strict=True)) | {m: 0 for m in MODULES[3:]}
    native_nodes = CURRENT_NATIVE_NODES if mode == "targeted" else []
    if mode == "targeted":
        modules.append(CURRENT_NATIVE_MODULE)
        planned[CURRENT_NATIVE_MODULE] = len(native_nodes)
    pins = dict(
        line.split("=", 1) for line in Path("infra/images.lock.env").read_text().splitlines()
    )
    require(pins["DB_IMAGE"] == DB_IMAGE, "DB_IMAGE_PIN")
    planning = event.get("head_ref") == M5_PLAN_BRANCH
    scheduling = scheduling_event(event)
    m6_4b = not scheduling and m6_4b_event(event)
    m6_intents = not m6_4b and m6_intents_event(event)
    m6_acceptance = not m6_intents and m6_acceptance_event(event)
    m6_quote = not m6_acceptance and m6_quote_event(event)
    m6_decision = not (m6_acceptance or m6_quote) and m6_decision_event(event)
    m6_pricing = not (m6_acceptance or m6_quote or m6_decision) and m6_pricing_event(event)
    m6_assessment = not (
        m6_acceptance or m6_quote or m6_decision or m6_pricing
    ) and m6_assessment_event(event)
    m6_request = not (
        m6_acceptance or m6_quote or m6_decision or m6_pricing or m6_assessment
    ) and m6_request_event(event)
    m6_slice = (
        scheduling
        or m6_4b
        or m6_intents
        or m6_acceptance
        or m6_quote
        or m6_decision
        or m6_pricing
        or m6_assessment
        or m6_request
    )
    plan = None if m6_slice else plan_for_event(event)
    v7_fix = not (m6_slice or plan) and v7_fix_event(event)
    intake = not (m6_slice or plan or v7_fix) and intake_event(event)
    intake_carrier = intake or v7_fix or plan or m6_slice
    delivery = not intake_carrier and delivery_event(event)
    foundation_budget = not (intake_carrier or delivery) and foundation_budget_event(event)
    portfolio = not (intake_carrier or delivery or foundation_budget) and portfolio_event(event)
    search = not (intake_carrier or delivery or foundation_budget or portfolio) and search_event(
        event
    )
    capability = not (
        intake_carrier or delivery or foundation_budget or portfolio or search
    ) and capability_event(event)
    knowledge = not (
        intake_carrier or delivery or foundation_budget or portfolio or search or capability
    ) and knowledge_event(event)
    configuration = not (
        intake_carrier
        or delivery
        or foundation_budget
        or portfolio
        or search
        or capability
        or knowledge
    ) and configuration_event(event)
    require(
        sql_test_budget_seconds == 600
        or sql_test_budget_seconds == 900
        and mode == "runtime"
        and (
            intake_carrier
            or delivery
            or foundation_budget
            or portfolio
            or search
            or knowledge
            or capability
        ),
        "SQL_TEST_BUDGET_ADMISSION",
    )
    base, base_tree = (
        (scheduling.base, scheduling.base_tree)
        if scheduling
        else (M6_4B_BASE, M6_4B_TREE)
        if m6_4b
        else (M6_INTENTS_BASE, M6_INTENTS_TREE)
        if m6_intents
        else (M6_ACCEPTANCE_BASE, M6_ACCEPTANCE_TREE)
        if m6_acceptance
        else (M6_QUOTE_BASE, M6_QUOTE_TREE)
        if m6_quote
        else (M6_DECISION_BASE, M6_DECISION_TREE)
        if m6_decision
        else (M6_PRICING_BASE, M6_PRICING_TREE)
        if m6_pricing
        else (M6_ASSESSMENT_BASE, M6_ASSESSMENT_TREE)
        if m6_assessment
        else (M6_REQUEST_BASE, M6_REQUEST_TREE)
        if m6_request
        else (plan.base, plan.base_tree)
        if plan
        else (M5_V7_FIX_BASE, M5_V7_FIX_TREE)
        if v7_fix
        else (M5_INTAKE_BASE, M5_INTAKE_TREE)
        if intake
        else (M5_DELIVERY_BASE, M5_DELIVERY_TREE)
        if delivery
        else (M5_FOUNDATION_BASE, M5_FOUNDATION_TREE)
        if foundation_budget
        else (M5_PORTFOLIO_BASE, M5_PORTFOLIO_TREE)
        if portfolio
        else (M5_SEARCH_BASE, M5_SEARCH_TREE)
        if search
        else (M5_CAPABILITY_BASE, M5_CAPABILITY_TREE)
        if capability
        else (M5_KNOWLEDGE_BASE, M5_KNOWLEDGE_TREE)
        if knowledge
        else (M5_CONFIGURATION_BASE, M5_CONFIGURATION_TREE)
        if configuration
        else (M5_PLAN_BASE, M5_PLAN_TREE)
        if planning
        else (BASE, BASE_TREE)
    )
    require(capture(["git", "rev-parse", base + "^{tree}"]) == base_tree, "BASE_TREE")
    require(not Path(".env").exists(), "UNEXPECTED_ENV_FILE")
    source = {
        "base": base,
        "base_tree": base_tree,
        "source": os.environ["GITHUB_SHA"],
        "tree": capture(["git", "rev-parse", "HEAD^{tree}"]),
        "paths": capture(["git", "diff", "--name-only", base, "HEAD"]).splitlines(),
        "run_id": os.environ["GITHUB_RUN_ID"],
        "attempt": 1,
        "event": os.environ["GITHUB_EVENT_NAME"],
        "branch": event.get("head_ref")
        or (
            event["ref"][11:]
            if event["ref"] != "refs/heads/main"
            else scheduling.branch
            if scheduling
            else M6_4B_BRANCH
            if m6_4b
            else M6_INTENTS_BRANCH
            if m6_intents
            else M6_ACCEPTANCE_BRANCH
            if m6_acceptance
            else M6_QUOTE_BRANCH
            if m6_quote
            else M6_DECISION_BRANCH
            if m6_decision
            else M6_PRICING_BRANCH
            if m6_pricing
            else M6_ASSESSMENT_BRANCH
            if m6_assessment
            else M6_REQUEST_BRANCH
            if m6_request
            else plan.branch
            if plan
            else M5_V7_FIX_BRANCH
            if v7_fix
            else M5_INTAKE_BRANCH
            if intake
            else M5_DELIVERY_BRANCH
            if delivery
            else M5_FOUNDATION_BRANCH
            if foundation_budget
            else M5_PORTFOLIO_BRANCH
            if portfolio
            else M5_SEARCH_BRANCH
            if search
            else M5_CAPABILITY_BRANCH
            if capability
            else M5_KNOWLEDGE_BRANCH
            if knowledge
            else M5_CONFIGURATION_BRANCH
            if configuration
            else BRANCH
        ),
        "pins": pins,
        "uv_lock_sha256": hashlib.sha256(Path("uv.lock").read_bytes()).hexdigest(),
    }
    if scheduling:
        source[scheduling.prefix + "_assignment"] = scheduling.proof()
        source[scheduling.prefix + "_candidate"] = scheduling.candidate(event)
    if m6_4b:
        source["m6_4b_assignment"] = m6_4b_assignment_proof()
        source["m6_4b_candidate"] = m6_4b_candidate(event)
    if m6_intents:
        source["m6_intents_assignment"] = m6_intents_assignment_proof()
        source["m6_intents_candidate"] = m6_intents_candidate(event)
    if m6_acceptance:
        source["m6_acceptance_assignment"] = m6_acceptance_assignment_proof()
        source["m6_acceptance_candidate"] = m6_acceptance_candidate(event)
    if m6_quote:
        source["m6_quote_assignment"] = m6_quote_assignment_proof()
        source["m6_quote_candidate"] = m6_quote_candidate(event)
    if m6_decision:
        source["m6_decision_assignment"] = m6_decision_assignment_proof()
        source["m6_decision_candidate"] = m6_decision_candidate(event)
    if m6_pricing:
        source["m6_pricing_assignment"] = m6_pricing_assignment_proof()
        source["m6_pricing_candidate"] = m6_pricing_candidate(event)
    if m6_assessment:
        source["m6_assessment_assignment"] = m6_assessment_assignment_proof()
        source["m6_assessment_candidate"] = m6_assessment_candidate(event)
    if m6_request:
        source["m6_request_assignment"] = m6_request_assignment_proof()
        source["m6_request_candidate"] = m6_request_candidate(event)
    if plan:
        source[plan.candidate_key] = plan_candidate(plan, event)
    if v7_fix:
        source["v7_fix_assignment"] = v7_fix_assignment_proof()
        source["v7_fix_candidate"] = v7_fix_candidate(event)
    if intake:
        source["intake_assignment"] = intake_assignment_proof()
        source["intake_scope_amendment"] = intake_scope_amendment_proof()
    if delivery:
        source["scope_amendment"] = delivery_scope_amendment()
        source["scope_amendment_02"] = delivery_scope_amendment_02()
    write(root / "evidence/source.json", source)
    write(root / "evidence/event.json", event)
    write(root / "evidence/source-manifest.json", manifest)
    subprocess.run(
        ["git", "archive", "--format=tar.gz", "-o", str(root / "evidence/source.tar.gz"), "HEAD"],
        check=True,
    )
    outcomes, all_nodes, collected_nodes = [], list(native_nodes), []
    test_seconds = sql_test_seconds = 0.0

    def inventory_record():
        return {
            "mode": mode,
            "planned_cases_by_module": planned,
            "expected_cases": sum(planned.values()),
            "nodeids": all_nodes,
            "inventory_complete": len(all_nodes) == sum(planned.values()),
            "unknown_inventory_cases": sum(planned.values()) - len(all_nodes),
            "collected_nodeids": collected_nodes,
            "collected_cases": len(collected_nodes),
            "collection_complete": len(collected_nodes) == sum(planned.values()),
        }

    write(root / "evidence/inventory.json", inventory_record())

    def sql_phase(group, name, command, cap):
        nonlocal sql_test_seconds, test_seconds
        require(sql_test_seconds < sql_test_budget_seconds, "TOTAL_SQL_TEST_BUDGET_EXHAUSTED")
        start = time.monotonic()
        try:
            phase(group, name, command, min(cap, sql_test_budget_seconds - sql_test_seconds))
        finally:
            elapsed = time.monotonic() - start
            sql_test_seconds += elapsed
            if name == COMMAND_REPORT:
                test_seconds += elapsed
        require(sql_test_seconds <= sql_test_budget_seconds, "TOTAL_SQL_TEST_BUDGET_EXHAUSTED")

    for index, module in enumerate(modules):
        group = root / (root.name + "-group-" + str(index))
        (group / "evidence").mkdir(parents=True, mode=0o700)
        (group / "private").mkdir(mode=0o700)
        write(group / "evidence/source.json", source)
        nodes = (
            [] if module == "preflight" else [n for n in all_nodes if n.startswith(module + "::")]
        )
        write(group / "evidence/inventory.json", {"nodeids": nodes})
        result = {"module": module, "outcome": "NOT_REACHED"}
        try:
            require(not any(inventory(group).values()), "RESOURCE_NAME_CONFLICT")
            credentials = {
                name: secrets.token_hex(24)
                for name in (
                    "PG_ADMIN_PASSWORD",
                    "PG_MIGRATION_PASSWORD",
                    "PG_RUNTIME_PASSWORD",
                    "STORAGE_ROOT_USER",
                    "STORAGE_ROOT_PASSWORD",
                    "STORAGE_ACCESS_KEY",
                    "STORAGE_SECRET_KEY",
                )
            }
            (group / "private/test.env").write_text(
                "".join(k + "=" + v + "\n" for k, v in credentials.items())
            )
            write(
                group / "owned.json",
                {
                    "project": "asm-" + group.name,
                    "run_id": os.environ["GITHUB_RUN_ID"],
                    "attempt": 1,
                },
            )
            phase(group, "build", compose(group) + ["build", "checks"], 420)
            if module == "preflight":
                phase(
                    group,
                    "inventory",
                    checks(
                        group,
                        "python",
                        "scripts/native_context_db_catalog.py",
                        "collect-m4",
                        "--inventory",
                        "/evidence/all-m4.json",
                    ),
                    90,
                )
                expected = json.loads((group / "evidence/all-m4.json").read_text())
                require(
                    expected["collection_exit"] == 0 and not expected["deselected"],
                    "INVENTORY_FAILED",
                )
                m4_nodes = expected["nodeids"]
                require(
                    {n.split("::", 1)[0] for n in m4_nodes} == set(MODULES), "INVENTORY_MODULES"
                )
                require(
                    all(
                        sum(n.startswith(m + "::") for n in m4_nodes) == planned[m]
                        for m in MODULES[:3]
                    ),
                    "RETAINED_CASES_LOST",
                )
                for carrier_module in MODULES[3:]:
                    planned[carrier_module] = sum(
                        n.startswith(carrier_module + "::") for n in m4_nodes
                    )
                    require(planned[carrier_module] > 0, "PROVIDER_CASES_EMPTY")
                planned_nodes = [*m4_nodes, *native_nodes]
                require(len(planned_nodes) == len(set(planned_nodes)), "INVENTORY_DUPLICATE")
                all_nodes = planned_nodes
                collected_nodes = list(m4_nodes)
                write(root / "evidence/inventory.json", inventory_record())
                if mode == "targeted":
                    phase(
                        group,
                        "current-native-inventory",
                        checks(
                            group, "python", "scripts/m4_runtime_db.py", "collect-current-native"
                        ),
                        60,
                    )
                    native = json.loads(
                        (group / "evidence/current-native-inventory.json").read_text()
                    )
                    require(
                        native["collection_exit"] == 0
                        and not native["deselected"]
                        and native["nodeids"] == CURRENT_NATIVE_NODES,
                        "CURRENT_NATIVE_SELECTION",
                    )
                    collected_nodes.extend(native["nodeids"])
                write(root / "evidence/inventory.json", inventory_record())
            phase(
                group,
                "database-start",
                compose(group) + ["up", "-d", "--wait", "--wait-timeout", "80", "postgres-test"],
                120,
            )
            identity = capture(compose(group) + ["ps", "-q", "postgres-test"])
            status = capture(DOCKER + ["exec", identity, "cat", "/proc/1/status"])
            uid = int(
                next(line.split()[1] for line in status.splitlines() if line.startswith("Uid:"))
            )
            image_id = capture(DOCKER + ["inspect", "--format", "{{.Image}}", identity])
            require(
                uid != 0
                and image_id
                == capture(DOCKER + ["image", "inspect", "--format", "{{.Id}}", DB_IMAGE]),
                "SERVER_IDENTITY",
            )
            write(
                group / "evidence/server-process.json",
                {"uid": uid, "image_id": image_id, "pin": DB_IMAGE, "container_id": identity},
            )
            if module == "preflight":
                current_revision = (
                    scheduling.revision
                    if scheduling
                    else "0031"
                    if m6_4b or m6_intents
                    else "0030"
                    if m6_acceptance
                    else "0029"
                    if m6_quote
                    else "0028"
                    if m6_decision
                    else "0027"
                    if m6_pricing
                    else "0026"
                    if m6_assessment
                    else "0025"
                    if m6_request
                    else plan.revision
                    if plan
                    else "0024"
                    if v7_fix
                    else "0023"
                    if intake
                    else "0022"
                    if delivery
                    else "0021"
                )
                sql_phase(
                    group,
                    "schema-" + current_revision,
                    checks(group, "alembic", "upgrade", current_revision),
                    120,
                )
                sql_phase(
                    group,
                    "catalog-" + current_revision,
                    checks(group, "python", "scripts/m4_runtime_db.py", "catalog-snapshot"),
                    60,
                )
                sql_phase(
                    group,
                    "readiness",
                    checks(group, "python", "scripts/m4_runtime_db.py", "readiness"),
                    30,
                )
            else:
                require(bool(nodes), "EMPTY_MODULE_INVENTORY")
                if module == CURRENT_NATIVE_MODULE:
                    sql_phase(
                        group,
                        "native-owner",
                        current_native_checks(
                            group,
                            "native-owner",
                            "python",
                            "scripts/m4_runtime_db.py",
                            "native-owner",
                        ),
                        30,
                    )
                else:
                    sql_phase(group, "schema", checks(group, "alembic", "upgrade", "0014"), 120)
                    sql_phase(
                        group,
                        "versions",
                        checks(group, "python", "scripts/m4_runtime_db.py", "versions"),
                        30,
                    )
                arguments = [
                    "pytest",
                    "-p",
                    "scripts.m4_runtime_db",
                    "-q",
                    "--tb=short",
                    "--show-capture=no",
                    "-p",
                    "no:cacheprovider",
                    "--junitxml=/evidence/junit.xml",
                ]
                command = (
                    current_native_checks(group, "native-tests", *arguments, *nodes)
                    if module == CURRENT_NATIVE_MODULE
                    else checks(group, *arguments, module, plugin=True)
                )
                sql_phase(group, COMMAND_REPORT, command, 600)
                summary = json.loads((group / "evidence" / SUMMARY_REPORT).read_text())
                require(
                    summary["result"] == "PASS" and summary["complete"],
                    "RUNTIME_EVIDENCE_INCOMPLETE",
                )
                if module == CURRENT_NATIVE_MODULE:
                    proofs = json.loads((group / "evidence/before-reset-proofs.json").read_text())
                    require(
                        len(proofs) == len(CURRENT_NATIVE_NODES),
                        "CURRENT_NATIVE_RESET_COMPLETENESS",
                    )
                    identities = json.loads(
                        (group / "evidence/native-identity-proofs.json").read_text()
                    )
                    require(
                        len(identities) == len(CURRENT_NATIVE_NODES),
                        "CURRENT_NATIVE_IDENTITY_COMPLETENESS",
                    )
            result["outcome"] = "PASS"
        except Exception as error:
            result.update(outcome="FAIL", **failure_details(error))
            active_phase = group / "evidence/phases/active.json"
            if active_phase.exists():
                result["last_phase"] = json.loads(active_phase.read_text())["phase"]
        finally:
            if module != "preflight":
                cases_path = group / "evidence/cases.json"
                summary_path = group / "evidence" / SUMMARY_REPORT
                if not summary_path.exists():
                    cases = json.loads(cases_path.read_text()) if cases_path.exists() else []
                    write(summary_path, summarize(cases, nodes, None))
                result["tests"] = json.loads(summary_path.read_text())
            write(group / "evidence/primary.json", result)
            try:
                cleanup(group)
            except Exception as error:
                result.update(outcome="FAIL", cleanup=failure_details(error))
            outcomes.append(result)
            completed = {n for v in outcomes for n in v.get("tests", {}).get("completed", [])}
            started = {
                n
                for v in outcomes
                for n in v.get("tests", {}).get("completed", [])
                + v.get("tests", {}).get("active", [])
            }
            called = {n for v in outcomes for n in v.get("tests", {}).get("call_reached", [])}
            write(root / "evidence/inventory.json", inventory_record())
            write(
                root / "evidence/summary.json",
                {
                    "groups": outcomes,
                    "test_seconds": test_seconds,
                    "sql_test_seconds": sql_test_seconds,
                    "sql_test_budget_seconds": sql_test_budget_seconds,
                    "groups_visited": len(outcomes),
                    "groups_expected": modules,
                    "not_reached_modules": modules[len(outcomes) :],
                    "planned_cases_by_module": planned,
                    "expected_cases": sum(planned.values()),
                    "inventory_complete": len(all_nodes) == sum(planned.values()),
                    "unknown_inventory_cases": sum(planned.values()) - len(all_nodes),
                    "collected_cases": len(collected_nodes),
                    "collection_complete": len(collected_nodes) == sum(planned.values()),
                    "missing_count": sum(planned.values()) - len(completed),
                    "not_reached_count": sum(planned.values()) - len(started),
                    "missing_call_phase_count": sum(planned.values()) - len(called),
                    "missing_call_phases": [n for n in all_nodes if n not in called],
                    "missing": [n for n in all_nodes if n not in completed],
                    "not_reached": [n for n in all_nodes if n not in started],
                    "complete": len(outcomes) == len(modules)
                    and all(
                        v.get("tests", {}).get(
                            "complete", v["module"] == "preflight" and v["outcome"] == "PASS"
                        )
                        for v in outcomes
                    ),
                    "result": "PASS"
                    if len(outcomes) == len(modules)
                    and all(v["outcome"] == "PASS" for v in outcomes)
                    and sql_test_seconds <= sql_test_budget_seconds
                    else "FAIL",
                },
            )
            shutil.copytree(group / "evidence", root / "evidence" / group.name, dirs_exist_ok=True)
        # A failed prerequisite cannot authorize destructive runtime fixtures.
        # Other test modules still report their independent outcomes within budget.
        if (
            module == "preflight"
            and result["outcome"] != "PASS"
            or sql_test_seconds >= sql_test_budget_seconds
        ):
            break
    clean = not capture(["git", "status", "--porcelain", "--untracked-files=all"])
    write(root / "evidence/source-preservation.json", {"clean": clean})
    require(clean, "SOURCE_CHANGED")
    require(
        len(outcomes) == len(modules)
        and all(v["outcome"] == "PASS" for v in outcomes)
        and sql_test_seconds <= sql_test_budget_seconds,
        "PRIMARY_FAILED",
    )


def main():
    os.umask(0o077)
    if sys.argv[1:] == ["collect-current-native"]:
        collect_current_native()
        return
    if sys.argv[1:] == ["native-owner"]:
        write(evidence_path() / "native-owner.json", native_identity())
        return
    if sys.argv[1:] == ["readiness"]:
        asyncio.run(readiness())
        return
    if sys.argv[1:] == ["catalog-snapshot"]:
        stock_catalog()
        return
    if sys.argv[1:] == ["versions"]:
        versions()
        return
    require(sys.argv[1:] in (["run"], ["cleanup"]), "USAGE")
    root = root_path()
    if sys.argv[1] == "run":
        run(root)
    else:
        try:
            for group in sorted(root.glob("*-group-*")):
                cleanup(group)
                shutil.copytree(
                    group / "evidence", root / "evidence" / group.name, dirs_exist_ok=True
                )
        finally:
            if (root / "evidence").exists():
                files = {
                    str(p.relative_to(root / "evidence")): {
                        "bytes": p.stat().st_size,
                        "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                    }
                    for p in (root / "evidence").rglob("*")
                    if p.is_file() and p.name != "manifest.json"
                }
                write(root / "evidence/manifest.json", files)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    try:
        main()
    except Exception as error:
        code = str(error)
        print(
            "M4_PG_STOP="
            + (code if re.fullmatch(r"[A-Z0-9_]{1,80}", code) else type(error).__name__)
        )
        raise SystemExit(1) from None
