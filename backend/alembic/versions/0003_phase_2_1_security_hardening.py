"""Add revoked_reason to refresh_tokens for accurate reuse/theft detection.

Revision ID: 0003_p2_1_security_hardening
Revises: 0002_auth_rbac_audit
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_p2_1_security_hardening"
down_revision: str | None = "0002_auth_rbac_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "refresh_tokens",
        sa.Column("revoked_reason", sa.String(length=32), nullable=True),
    )
    # Backfill existing revoked rows accurately without discarding data
    op.execute(
        """
        UPDATE refresh_tokens
        SET revoked_reason = CASE
            WHEN replaced_by_id IS NOT NULL THEN 'rotated'
            ELSE 'logout'
        END
        WHERE revoked_at IS NOT NULL AND revoked_reason IS NULL;
        """
    )
    op.create_check_constraint(
        "ck_refresh_tokens_revoked_reason_valid",
        "refresh_tokens",
        "revoked_reason IS NULL OR revoked_reason IN "
        "('rotated', 'logout', 'expired', 'password_change', "
        "'role_change', 'reuse_detected', 'inactive_user')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_refresh_tokens_revoked_reason_valid",
        "refresh_tokens",
        type_="check",
    )
    op.drop_column("refresh_tokens", "revoked_reason")
