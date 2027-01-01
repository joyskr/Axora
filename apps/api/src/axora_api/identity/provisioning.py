"""Internal transaction-safe registration foundation. No public auth endpoint yet."""

import re
from dataclasses import dataclass
from typing import Annotated, Literal
from uuid import UUID, uuid7

from pydantic import UUID7, BaseModel, ConfigDict, Field, SecretStr, StrictInt, ValidationError
from sqlalchemy import text
from sqlalchemy.engine import Connection

PositiveInt = Annotated[StrictInt, Field(ge=1, le=2**63 - 1)]
NonnegativeInt = Annotated[StrictInt, Field(ge=0, le=2**63 - 1)]
GenerationType = Literal[
    "TEXT_TO_IMAGE",
    "IMAGE_TO_IMAGE",
    "IMAGE_UPSCALE",
    "TEXT_TO_VIDEO",
    "IMAGE_TO_VIDEO",
    "VIDEO_TO_VIDEO",
]


class Entitlements(BaseModel):
    """The frozen Entitlements shape, validated before any provisioning writes."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    model_version_ids: list[UUID7]
    generator_types: list[GenerationType]
    max_concurrent_jobs: PositiveInt
    max_paid_outputs: PositiveInt
    storage_quota_bytes: NonnegativeInt
    media_retention_seconds: PositiveInt
    queue_weight: PositiveInt
    max_resolution_pixels: PositiveInt
    max_video_duration_ms: PositiveInt


class ProvisioningConflict(Exception):
    """Duplicate identity; caller must not turn this into a login."""


class FreePlanUnavailable(Exception):
    """Missing or invalid effective Free configuration; fail closed."""


@dataclass(frozen=True)
class ProvisionedWorkspace:
    user_id: UUID
    org_id: UUID
    billing_account_id: UUID
    wallet_id: UUID
    free_plan_version_id: UUID


def provision_personal_workspace(
    connection: Connection,
    *,
    email: str,
    password_hash: SecretStr,
    display_name: str | None,
    terms_version: str,
    region: str,
    currency: str,
    request_id: UUID,
) -> ProvisionedWorkspace:
    """Use a caller-owned transaction; savepoint prevents partial persistence.

    Trusted Phase 6 caller will validate email syntax, hash the password, check
    current terms, rate-limit, and create the actual verification/session flow.
    This service does not authenticate, issue credits, or accept HTTP input.
    """
    if not connection.in_transaction():
        raise RuntimeError("Provisioning requires a caller-owned transaction")
    normalized = email.strip().casefold()
    if not normalized or len(normalized) > 254 or "@" not in normalized:
        raise ValueError("Invalid normalized email")
    if not password_hash.get_secret_value() or not (1 <= len(terms_version) <= 40):
        raise ValueError("Invalid validated registration input")
    if display_name is not None and len(display_name) > 120:
        raise ValueError("Invalid display name")
    if not re.fullmatch(r"[A-Z0-9-]{1,10}", region) or not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError("Invalid billing configuration")

    with connection.begin_nested():
        # FREE is an internal catalog code, not a fixed commercial plan definition.
        # Paid subscriptions remain separate. No published/effective config -> no signup.
        row = (
            connection.execute(
                text("""
                SELECT v.id, v.entitlements, v.allocation_units
                FROM commerce.subscription_plans p
                JOIN commerce.plan_versions v ON v.plan_id = p.id
                WHERE p.code = 'FREE' AND p.archived_at IS NULL
                  AND v.status = 'PUBLISHED' AND v.effective_at <= CURRENT_TIMESTAMP
                ORDER BY v.effective_at DESC, v.version DESC
                LIMIT 1 FOR SHARE OF p, v
            """)
            )
            .mappings()
            .one_or_none()
        )
        if row is None or row["allocation_units"] != 0:
            raise FreePlanUnavailable("Effective Free configuration unavailable")
        try:
            entitlements = Entitlements.model_validate(row["entitlements"])
        except ValidationError:
            raise FreePlanUnavailable("Invalid Free entitlement configuration") from None

        user_id, org_id, billing_id, wallet_id = (uuid7() for _ in range(4))
        inserted = connection.execute(
            text("""
            INSERT INTO iam.users(id,email_normalized,password_hash,display_name,status)
            VALUES (:id,:email,:password_hash,:display_name,'ACTIVE')
            ON CONFLICT (email_normalized) DO NOTHING RETURNING id
            """),
            {
                "id": user_id,
                "email": normalized,
                "password_hash": password_hash.get_secret_value(),
                "display_name": display_name,
            },
        ).scalar_one_or_none()
        if inserted is None:
            raise ProvisioningConflict("Identity already exists")
        params = {
            "user_id": user_id,
            "org_id": org_id,
            "billing_id": billing_id,
            "wallet_id": wallet_id,
            "name": display_name.strip()
            if display_name and display_name.strip()
            else "Personal workspace",
            "region": region,
            "currency": currency,
            "quota": entitlements.storage_quota_bytes,
        }
        statements = (
            """INSERT INTO iam.organizations(id,owner_user_id,kind,name,status)
               VALUES (:org_id,:user_id,'PERSONAL',:name,'ACTIVE')""",
            """INSERT INTO iam.organization_members(org_id,user_id,role)
               VALUES (:org_id,:user_id,'OWNER')""",
            """INSERT INTO commerce.billing_accounts(id,org_id,region,currency)
               VALUES (:billing_id,:org_id,:region,:currency)""",
            """INSERT INTO commerce.credit_wallets(id,org_id)
               VALUES (:wallet_id,:org_id)""",
            """INSERT INTO assets.storage_usage(org_id,used_bytes,reserved_bytes,quota_bytes)
               VALUES (:org_id,0,0,:quota)""",
            """INSERT INTO iam.user_preferences(user_id,theme,locale)
               VALUES (:user_id,'SYSTEM','en')""",
        )
        for statement in statements:
            connection.execute(text(statement), params)
        # Persist initial catalog provenance and accepted terms without recording
        # email, password, media or learning consent in audit metadata.
        connection.execute(
            text("""
                INSERT INTO ops.audit_logs
                    (id,actor_user_id,org_id,action,target_type,target_id,request_id,metadata)
                VALUES (:id,:user_id,:org_id,'ACCOUNT_PROVISIONED','ORGANIZATION',:org_id,
                        :request_id,jsonb_build_object(
                            'free_plan_version_id',CAST(:plan AS text),
                            'terms_version',CAST(:terms AS text)))
            """),
            {
                "id": uuid7(),
                "user_id": user_id,
                "org_id": org_id,
                "request_id": request_id,
                "plan": row["id"],
                "terms": terms_version,
            },
        )
        return ProvisionedWorkspace(user_id, org_id, billing_id, wallet_id, row["id"])
