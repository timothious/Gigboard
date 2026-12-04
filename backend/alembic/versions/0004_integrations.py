"""Integrations: sync logs, email events and the review inbox.

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('integrations',
    sa.Column('provider', sa.String(length=40), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('is_enabled', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('status', sa.Text(), server_default=sa.text("'disconnected'"), nullable=False),
    sa.Column('config', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('credentials_enc', sa.LargeBinary(), nullable=True),
    sa.Column('cursor', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('auto_accept', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('sync_interval_minutes', sa.Integer(), server_default=sa.text('30'), nullable=False),
    sa.Column('last_sync_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_success_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_error', sa.Text(), nullable=True),
    sa.Column('consecutive_failures', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('paused_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('disconnected', 'idle', 'running', 'failed', 'needs_reauth')", name=op.f('ck_integrations_status')),
    sa.CheckConstraint('sync_interval_minutes >= 5', name=op.f('ck_integrations_sync_interval')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_integrations'))
    )
    op.create_index('uq_integrations_provider_name', 'integrations', ['provider', 'name'], unique=True)
    op.create_table('email_events',
    sa.Column('integration_id', sa.Uuid(), nullable=False),
    sa.Column('provider_message_id', sa.String(length=200), nullable=False),
    sa.Column('thread_id', sa.String(length=200), nullable=True),
    sa.Column('received_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('from_address', postgresql.CITEXT(), nullable=False),
    sa.Column('subject', sa.String(length=500), nullable=False),
    sa.Column('snippet', sa.Text(), nullable=True),
    sa.Column('body_text', sa.Text(), nullable=True),
    sa.Column('event_type', sa.Text(), server_default=sa.text("'unknown'"), nullable=False),
    sa.Column('confidence', sa.Numeric(precision=3, scale=2), server_default=sa.text('0'), nullable=False),
    sa.Column('parser_name', sa.String(length=60), nullable=True),
    sa.Column('extracted', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('processing_status', sa.Text(), server_default=sa.text("'new'"), nullable=False),
    sa.Column('error_count', sa.SmallInteger(), server_default=sa.text('0'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("event_type IN ('new_enquiry', 'proposal_viewed', 'invite', 'offer', 'hired', 'declined', 'payment', 'message', 'unknown')", name=op.f('ck_email_events_event_type')),
    sa.CheckConstraint("processing_status IN ('new', 'parsed', 'pending_review', 'accepted', 'rejected', 'ignored', 'failed')", name=op.f('ck_email_events_processing_status')),
    sa.CheckConstraint('confidence BETWEEN 0 AND 1', name=op.f('ck_email_events_confidence')),
    sa.ForeignKeyConstraint(['integration_id'], ['integrations.id'], name=op.f('fk_email_events_integration_id_integrations'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_email_events'))
    )
    op.create_index('ix_email_events_received', 'email_events', [sa.literal_column('received_at DESC')], unique=False)
    op.create_index('ix_email_events_status', 'email_events', ['processing_status'], unique=False)
    op.create_index('uq_email_events_message', 'email_events', ['integration_id', 'provider_message_id'], unique=True)
    op.create_table('sync_logs',
    sa.Column('integration_id', sa.Uuid(), nullable=False),
    sa.Column('trigger', sa.Text(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('status', sa.Text(), server_default=sa.text("'running'"), nullable=False),
    sa.Column('items_fetched', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('items_created', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('items_skipped', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('items_failed', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('error_message', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("status IN ('running', 'success', 'partial', 'failed')", name=op.f('ck_sync_logs_status')),
    sa.CheckConstraint("trigger IN ('schedule', 'manual')", name=op.f('ck_sync_logs_trigger')),
    sa.ForeignKeyConstraint(['integration_id'], ['integrations.id'], name=op.f('fk_sync_logs_integration_id_integrations'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sync_logs'))
    )
    op.create_index('ix_sync_logs_integration_started', 'sync_logs', ['integration_id', sa.literal_column('started_at DESC')], unique=False)
    op.create_table('pending_records',
    sa.Column('integration_id', sa.Uuid(), nullable=False),
    sa.Column('email_event_id', sa.Uuid(), nullable=True),
    sa.Column('external_id', sa.String(length=200), nullable=True),
    sa.Column('target_type', sa.Text(), nullable=False),
    sa.Column('action', sa.Text(), nullable=False),
    sa.Column('matched_entity_id', sa.Uuid(), nullable=True),
    sa.Column('match_candidates', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('proposed_data', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('confidence', sa.Numeric(precision=3, scale=2), server_default=sa.text('0'), nullable=False),
    sa.Column('status', sa.Text(), server_default=sa.text("'pending'"), nullable=False),
    sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('resulting_entity_id', sa.Uuid(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("action IN ('create', 'update')", name=op.f('ck_pending_records_action')),
    sa.CheckConstraint("status IN ('pending', 'accepted', 'rejected', 'ignored')", name=op.f('ck_pending_records_status')),
    sa.CheckConstraint("target_type IN ('lead', 'proposal', 'payment')", name=op.f('ck_pending_records_target_type')),
    sa.CheckConstraint('confidence BETWEEN 0 AND 1', name=op.f('ck_pending_records_confidence')),
    sa.ForeignKeyConstraint(['email_event_id'], ['email_events.id'], name=op.f('fk_pending_records_email_event_id_email_events'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['integration_id'], ['integrations.id'], name=op.f('fk_pending_records_integration_id_integrations'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_pending_records'))
    )
    op.create_index('ix_pending_records_status', 'pending_records', ['status', 'created_at'], unique=False)
    op.create_index('uq_pending_records_open', 'pending_records', ['integration_id', 'target_type', 'external_id'], unique=True, postgresql_where=sa.text("external_id IS NOT NULL AND status = 'pending'"))

    # Connecting and disconnecting an integration are security events (NFR-LOG-04).
    op.drop_constraint(op.f('ck_audit_log_event'), 'audit_log', type_='check')
    op.create_check_constraint(
        op.f('ck_audit_log_event'), 'audit_log',
        "event IN ('setup', 'login_success', 'login_failed', 'password_changed', 'session_revoked', "
        "'token_reuse', 'integration_connected', 'integration_disconnected')",
    )
