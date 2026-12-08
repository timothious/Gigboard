"""Two-step sign-in and the security events for backups, restore, export and wipe.

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('users', sa.Column('totp_secret_enc', sa.LargeBinary(), nullable=True))
    op.add_column('users', sa.Column('totp_enabled', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.add_column('users', sa.Column('totp_last_step', sa.BigInteger(), nullable=True))
    op.add_column('users', sa.Column('backup_codes', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.drop_constraint(op.f('ck_audit_log_event'), 'audit_log', type_='check')
    op.create_check_constraint(
        op.f('ck_audit_log_event'), 'audit_log',
        "event IN ('setup', 'login_success', 'login_failed', 'password_changed', 'session_revoked', "
        "'token_reuse', 'integration_connected', 'integration_disconnected', 'totp_enabled', 'totp_disabled', "
        "'backup_code_used', 'backup', 'restore', 'export', 'wipe')",
    )
