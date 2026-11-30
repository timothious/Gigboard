"""Initial schema: foundation, reference data, clients, leads and proposals.

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_table('activities',
    sa.Column('occurred_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('entity_type', sa.Text(), nullable=False),
    sa.Column('entity_id', sa.Uuid(), nullable=False),
    sa.Column('activity_type', sa.String(length=60), nullable=False),
    sa.Column('summary', sa.String(length=300), nullable=False),
    sa.Column('changes', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('actor', sa.String(length=80), server_default=sa.text("'user'"), nullable=False),
    sa.Column('client_id', sa.Uuid(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("entity_type IN ('lead', 'client', 'contact', 'proposal', 'project', 'milestone', 'task', 'time_entry', 'invoice', 'payment', 'expense', 'integration', 'email_event', 'setting', 'note', 'attachment')", name=op.f('ck_activities_entity_type')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_activities'))
    )
    op.create_index('ix_activities_activity_type', 'activities', ['activity_type'], unique=False)
    op.create_index('ix_activities_client', 'activities', ['client_id', sa.literal_column('occurred_at DESC')], unique=False)
    op.create_index('ix_activities_entity', 'activities', ['entity_type', 'entity_id', sa.literal_column('occurred_at DESC')], unique=False)
    op.create_index('ix_activities_occurred_at_id', 'activities', [sa.literal_column('occurred_at DESC'), sa.literal_column('id DESC')], unique=False)
    op.create_table('audit_log',
    sa.Column('occurred_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('event', sa.Text(), nullable=False),
    sa.Column('ip', postgresql.INET(), nullable=True),
    sa.Column('user_agent', sa.Text(), nullable=True),
    sa.Column('details', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("event IN ('setup', 'login_success', 'login_failed', 'password_changed', 'session_revoked', 'token_reuse')", name=op.f('ck_audit_log_event')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_log'))
    )
    op.create_index('ix_audit_log_occurred_at', 'audit_log', [sa.literal_column('occurred_at DESC')], unique=False)
    op.create_table('currencies',
    sa.Column('code', sa.String(length=3), nullable=False),
    sa.Column('name', sa.String(length=60), nullable=False),
    sa.Column('symbol', sa.String(length=8), nullable=True),
    sa.Column('minor_unit', sa.SmallInteger(), server_default=sa.text('2'), nullable=False),
    sa.Column('is_enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.CheckConstraint("code ~ '^[A-Z]{3}$'", name=op.f('ck_currencies_code')),
    sa.CheckConstraint('minor_unit BETWEEN 0 AND 4', name=op.f('ck_currencies_minor_unit')),
    sa.PrimaryKeyConstraint('code', name=op.f('pk_currencies'))
    )
    op.create_table('expense_categories',
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('is_tax_deductible', sa.Boolean(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_expense_categories'))
    )
    op.create_index('uq_expense_categories_name_lower', 'expense_categories', [sa.literal_column('lower(name)')], unique=True)
    op.create_table('notes',
    sa.Column('entity_type', sa.Text(), nullable=False),
    sa.Column('entity_id', sa.Uuid(), nullable=False),
    sa.Column('note_type', sa.Text(), server_default=sa.text("'note'"), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('occurred_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('is_pinned', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('edit_count', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('previous_body', sa.Text(), nullable=True),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("entity_type IN ('lead', 'client', 'contact', 'proposal', 'project', 'milestone', 'task', 'time_entry', 'invoice', 'payment', 'expense', 'integration', 'email_event', 'setting', 'note', 'attachment')", name=op.f('ck_notes_entity_type')),
    sa.CheckConstraint("note_type IN ('note','call','email','meeting','message')", name=op.f('ck_notes_note_type')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_notes'))
    )
    op.create_index('ix_notes_entity', 'notes', ['entity_type', 'entity_id', sa.literal_column('occurred_at DESC')], unique=False)
    op.create_table('platforms',
    sa.Column('code', sa.String(length=40), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('fee_percent', sa.Numeric(precision=5, scale=2), nullable=True),
    sa.Column('color', sa.String(length=7), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('is_system', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("color IS NULL OR color ~ '^#[0-9A-Fa-f]{6}$'", name=op.f('ck_platforms_color')),
    sa.CheckConstraint("kind IN ('marketplace','social','direct','email','other')", name=op.f('ck_platforms_kind')),
    sa.CheckConstraint('fee_percent IS NULL OR fee_percent BETWEEN 0 AND 100', name=op.f('ck_platforms_fee_percent')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_platforms')),
    sa.UniqueConstraint('code', name=op.f('uq_platforms_code'))
    )
    op.create_table('service_categories',
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('parent_id', sa.Uuid(), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['parent_id'], ['service_categories.id'], name=op.f('fk_service_categories_parent_id_service_categories')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_service_categories'))
    )
    op.create_index('uq_service_categories_name_lower', 'service_categories', [sa.literal_column('lower(name)')], unique=True)
    op.create_table('tags',
    sa.Column('name', postgresql.CITEXT(), nullable=False),
    sa.Column('color', sa.String(length=7), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("color IS NULL OR color ~ '^#[0-9A-Fa-f]{6}$'", name=op.f('ck_tags_color')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_tags')),
    sa.UniqueConstraint('name', name=op.f('uq_tags_name'))
    )
    op.create_table('users',
    sa.Column('email', postgresql.CITEXT(), nullable=False),
    sa.Column('display_name', sa.String(length=120), nullable=False),
    sa.Column('password_hash', sa.Text(), nullable=False),
    sa.Column('failed_login_count', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('email', name=op.f('uq_users_email'))
    )
    op.create_index('users_singleton', 'users', [sa.literal_column('(true)')], unique=True)
    op.create_table('attachments',
    sa.Column('entity_type', sa.Text(), nullable=False),
    sa.Column('entity_id', sa.Uuid(), nullable=False),
    sa.Column('original_name', sa.String(length=255), nullable=False),
    sa.Column('mime_type', sa.String(length=120), nullable=False),
    sa.Column('size_bytes', sa.BigInteger(), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('storage_path', sa.Text(), nullable=False),
    sa.Column('uploaded_by', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("entity_type IN ('lead', 'client', 'contact', 'proposal', 'project', 'milestone', 'task', 'time_entry', 'invoice', 'payment', 'expense', 'integration', 'email_event', 'setting', 'note', 'attachment')", name=op.f('ck_attachments_entity_type')),
    sa.CheckConstraint('size_bytes > 0', name=op.f('ck_attachments_size_bytes')),
    sa.ForeignKeyConstraint(['uploaded_by'], ['users.id'], name=op.f('fk_attachments_uploaded_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_attachments'))
    )
    op.create_index('ix_attachments_entity', 'attachments', ['entity_type', 'entity_id'], unique=False)
    op.create_index('ix_attachments_sha256', 'attachments', ['sha256'], unique=False)
    op.create_table('auth_sessions',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('family_id', sa.Uuid(), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('user_agent', sa.Text(), nullable=True),
    sa.Column('ip', postgresql.INET(), nullable=True),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('replaced_by', sa.Uuid(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['replaced_by'], ['auth_sessions.id'], name=op.f('fk_auth_sessions_replaced_by_auth_sessions')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_auth_sessions_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_auth_sessions')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_auth_sessions_token_hash'))
    )
    op.create_index('ix_auth_sessions_expires_at', 'auth_sessions', ['expires_at'], unique=False)
    op.create_index('ix_auth_sessions_family_id', 'auth_sessions', ['family_id'], unique=False)
    op.create_index('ix_auth_sessions_user_id_revoked_at', 'auth_sessions', ['user_id', 'revoked_at'], unique=False)
    op.create_table('clients',
    sa.Column('name', sa.String(length=160), nullable=False),
    sa.Column('company', sa.String(length=160), nullable=True),
    sa.Column('country', sa.String(length=2), nullable=True),
    sa.Column('timezone', sa.String(length=64), nullable=True),
    sa.Column('website', sa.Text(), nullable=True),
    sa.Column('acquisition_platform_id', sa.Uuid(), nullable=True),
    sa.Column('acquisition_note', sa.Text(), nullable=True),
    sa.Column('default_currency', sa.String(length=3), nullable=True),
    sa.Column('status', sa.Text(), server_default=sa.text("'active'"), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('version', sa.Integer(), server_default=sa.text('1'), nullable=False),
    sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("country IS NULL OR country ~ '^[A-Z]{2}$'", name=op.f('ck_clients_country')),
    sa.CheckConstraint("status IN ('active','inactive')", name=op.f('ck_clients_status')),
    sa.ForeignKeyConstraint(['acquisition_platform_id'], ['platforms.id'], name=op.f('fk_clients_acquisition_platform_id_platforms')),
    sa.ForeignKeyConstraint(['default_currency'], ['currencies.code'], name=op.f('fk_clients_default_currency_currencies')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_clients'))
    )
    op.create_index('ix_clients_acquisition_platform_id', 'clients', ['acquisition_platform_id'], unique=False)
    op.create_index('ix_clients_archived_at', 'clients', ['archived_at'], unique=False)
    op.create_index('ix_clients_company_trgm', 'clients', ['company'], unique=False, postgresql_using='gin', postgresql_ops={'company': 'gin_trgm_ops'})
    op.create_index('ix_clients_name_trgm', 'clients', ['name'], unique=False, postgresql_using='gin', postgresql_ops={'name': 'gin_trgm_ops'})
    op.create_table('exchange_rates',
    sa.Column('from_currency', sa.String(length=3), nullable=False),
    sa.Column('to_currency', sa.String(length=3), nullable=False),
    sa.Column('rate', sa.Numeric(precision=18, scale=8), nullable=False),
    sa.Column('rate_date', sa.Date(), nullable=False),
    sa.Column('source', sa.Text(), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("source IN ('manual','fetched')", name=op.f('ck_exchange_rates_source')),
    sa.CheckConstraint('from_currency <> to_currency', name=op.f('ck_exchange_rates_distinct_currencies')),
    sa.CheckConstraint('rate > 0', name=op.f('ck_exchange_rates_rate')),
    sa.ForeignKeyConstraint(['from_currency'], ['currencies.code'], name=op.f('fk_exchange_rates_from_currency_currencies')),
    sa.ForeignKeyConstraint(['to_currency'], ['currencies.code'], name=op.f('fk_exchange_rates_to_currency_currencies')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_exchange_rates')),
    sa.UniqueConstraint('from_currency', 'to_currency', 'rate_date', name=op.f('uq_exchange_rates_from_currency'))
    )
    op.create_index('ix_exchange_rates_lookup', 'exchange_rates', ['from_currency', 'to_currency', sa.literal_column('rate_date DESC')], unique=False)
    op.create_table('settings',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('key', sa.String(length=100), nullable=False),
    sa.Column('value', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_settings_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_settings')),
    sa.UniqueConstraint('user_id', 'key', name=op.f('uq_settings_user_id'))
    )
    op.create_table('taggings',
    sa.Column('tag_id', sa.Uuid(), nullable=False),
    sa.Column('entity_type', sa.Text(), nullable=False),
    sa.Column('entity_id', sa.Uuid(), nullable=False),
    sa.CheckConstraint("entity_type IN ('lead', 'client', 'contact', 'proposal', 'project', 'milestone', 'task', 'time_entry', 'invoice', 'payment', 'expense', 'integration', 'email_event', 'setting', 'note', 'attachment')", name=op.f('ck_taggings_entity_type')),
    sa.ForeignKeyConstraint(['tag_id'], ['tags.id'], name=op.f('fk_taggings_tag_id_tags'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('tag_id', 'entity_type', 'entity_id', name=op.f('pk_taggings'))
    )
    op.create_index('ix_taggings_entity', 'taggings', ['entity_type', 'entity_id'], unique=False)
    op.create_table('contacts',
    sa.Column('client_id', sa.Uuid(), nullable=False),
    sa.Column('full_name', sa.String(length=160), nullable=False),
    sa.Column('role_title', sa.String(length=120), nullable=True),
    sa.Column('email', postgresql.CITEXT(), nullable=True),
    sa.Column('phone', sa.String(length=40), nullable=True),
    sa.Column('linkedin_url', sa.Text(), nullable=True),
    sa.Column('is_primary', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['client_id'], ['clients.id'], name=op.f('fk_contacts_client_id_clients'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_contacts'))
    )
    op.create_index('ix_contacts_client_id', 'contacts', ['client_id'], unique=False)
    op.create_index('ix_contacts_email', 'contacts', ['email'], unique=False)
    op.create_index('uq_contacts_primary', 'contacts', ['client_id'], unique=True, postgresql_where=sa.text('is_primary'))
    op.create_table('leads',
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('contact_name', sa.String(length=160), nullable=True),
    sa.Column('contact_email', postgresql.CITEXT(), nullable=True),
    sa.Column('contact_phone', sa.String(length=40), nullable=True),
    sa.Column('company', sa.String(length=160), nullable=True),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('platform_id', sa.Uuid(), nullable=False),
    sa.Column('external_id', sa.String(length=200), nullable=True),
    sa.Column('external_url', sa.Text(), nullable=True),
    sa.Column('service_category_id', sa.Uuid(), nullable=True),
    sa.Column('potential_value', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('currency', sa.String(length=3), nullable=True),
    sa.Column('status', sa.Text(), server_default=sa.text("'new'"), nullable=False),
    sa.Column('lost_reason', sa.Text(), nullable=True),
    sa.Column('follow_up_date', sa.Date(), nullable=True),
    sa.Column('client_id', sa.Uuid(), nullable=True),
    sa.Column('converted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('version', sa.Integer(), server_default=sa.text('1'), nullable=False),
    sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("status IN ('new', 'contacted', 'qualified', 'proposal_sent', 'negotiating', 'won', 'lost')", name=op.f('ck_leads_status')),
    sa.CheckConstraint('potential_value IS NULL OR currency IS NOT NULL', name=op.f('ck_leads_value_has_currency')),
    sa.CheckConstraint('potential_value IS NULL OR potential_value >= 0', name=op.f('ck_leads_potential_value')),
    sa.ForeignKeyConstraint(['client_id'], ['clients.id'], name=op.f('fk_leads_client_id_clients')),
    sa.ForeignKeyConstraint(['currency'], ['currencies.code'], name=op.f('fk_leads_currency_currencies')),
    sa.ForeignKeyConstraint(['platform_id'], ['platforms.id'], name=op.f('fk_leads_platform_id_platforms')),
    sa.ForeignKeyConstraint(['service_category_id'], ['service_categories.id'], name=op.f('fk_leads_service_category_id_service_categories')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_leads'))
    )
    op.create_index('ix_leads_client_id', 'leads', ['client_id'], unique=False)
    op.create_index('ix_leads_company_trgm', 'leads', ['company'], unique=False, postgresql_using='gin', postgresql_ops={'company': 'gin_trgm_ops'})
    op.create_index('ix_leads_follow_up_date', 'leads', ['follow_up_date'], unique=False, postgresql_where=sa.text("archived_at IS NULL AND status NOT IN ('won','lost')"))
    op.create_index('ix_leads_platform_id', 'leads', ['platform_id'], unique=False)
    op.create_index('ix_leads_status', 'leads', ['status'], unique=False, postgresql_where=sa.text('archived_at IS NULL'))
    op.create_index('ix_leads_title_trgm', 'leads', ['title'], unique=False, postgresql_using='gin', postgresql_ops={'title': 'gin_trgm_ops'})
    op.create_index('uq_leads_platform_external', 'leads', ['platform_id', 'external_id'], unique=True, postgresql_where=sa.text('external_id IS NOT NULL'))
    op.create_table('proposals',
    sa.Column('platform_id', sa.Uuid(), nullable=False),
    sa.Column('client_id', sa.Uuid(), nullable=True),
    sa.Column('lead_id', sa.Uuid(), nullable=True),
    sa.Column('service_category_id', sa.Uuid(), nullable=True),
    sa.Column('job_title', sa.String(length=300), nullable=False),
    sa.Column('job_description', sa.Text(), nullable=True),
    sa.Column('job_url', sa.Text(), nullable=True),
    sa.Column('pricing_type', sa.Text(), server_default=sa.text("'fixed'"), nullable=False),
    sa.Column('proposed_amount', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('hourly_rate', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('connects_used', sa.SmallInteger(), nullable=True),
    sa.Column('status', sa.Text(), server_default=sa.text("'draft'"), nullable=False),
    sa.Column('status_source', sa.Text(), server_default=sa.text("'manual'"), nullable=False),
    sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('status_changed_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('closed_reason', sa.Text(), nullable=True),
    sa.Column('current_version', sa.Integer(), server_default=sa.text('1'), nullable=False),
    sa.Column('external_id', sa.String(length=200), nullable=True),
    sa.Column('external_url', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('version', sa.Integer(), server_default=sa.text('1'), nullable=False),
    sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("pricing_type <> 'hourly' OR hourly_rate IS NOT NULL", name=op.f('ck_proposals_hourly_has_rate')),
    sa.CheckConstraint("pricing_type IN ('fixed','hourly')", name=op.f('ck_proposals_pricing_type')),
    sa.CheckConstraint("status = 'draft' OR submitted_at IS NOT NULL", name=op.f('ck_proposals_submitted_has_date')),
    sa.CheckConstraint("status IN ('draft', 'submitted', 'viewed', 'interviewing', 'negotiating', 'accepted', 'rejected', 'withdrawn', 'expired')", name=op.f('ck_proposals_status')),
    sa.CheckConstraint("status_source IN ('manual', 'api', 'email', 'system')", name=op.f('ck_proposals_status_source')),
    sa.CheckConstraint('connects_used IS NULL OR connects_used >= 0', name=op.f('ck_proposals_connects_used')),
    sa.CheckConstraint('hourly_rate IS NULL OR hourly_rate >= 0', name=op.f('ck_proposals_hourly_rate')),
    sa.CheckConstraint('proposed_amount IS NULL OR proposed_amount >= 0', name=op.f('ck_proposals_proposed_amount')),
    sa.ForeignKeyConstraint(['client_id'], ['clients.id'], name=op.f('fk_proposals_client_id_clients')),
    sa.ForeignKeyConstraint(['currency'], ['currencies.code'], name=op.f('fk_proposals_currency_currencies')),
    sa.ForeignKeyConstraint(['lead_id'], ['leads.id'], name=op.f('fk_proposals_lead_id_leads')),
    sa.ForeignKeyConstraint(['platform_id'], ['platforms.id'], name=op.f('fk_proposals_platform_id_platforms')),
    sa.ForeignKeyConstraint(['service_category_id'], ['service_categories.id'], name=op.f('fk_proposals_service_category_id_service_categories')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_proposals'))
    )
    op.create_index('ix_proposals_client_id', 'proposals', ['client_id'], unique=False)
    op.create_index('ix_proposals_expires_at', 'proposals', ['expires_at'], unique=False, postgresql_where=sa.text("status IN ('submitted','viewed')"))
    op.create_index('ix_proposals_lead_id', 'proposals', ['lead_id'], unique=False)
    op.create_index('ix_proposals_platform_id_status', 'proposals', ['platform_id', 'status'], unique=False)
    op.create_index('ix_proposals_status_submitted_at', 'proposals', ['status', sa.literal_column('submitted_at DESC')], unique=False)
    op.create_index('ix_proposals_submitted_at', 'proposals', ['submitted_at'], unique=False)
    op.create_index('ix_proposals_title_trgm', 'proposals', ['job_title'], unique=False, postgresql_using='gin', postgresql_ops={'job_title': 'gin_trgm_ops'})
    op.create_index('uq_proposals_platform_external', 'proposals', ['platform_id', 'external_id'], unique=True, postgresql_where=sa.text('external_id IS NOT NULL'))
    op.create_table('proposal_events',
    sa.Column('proposal_id', sa.Uuid(), nullable=False),
    sa.Column('event_type', sa.Text(), nullable=False),
    sa.Column('from_status', sa.Text(), nullable=True),
    sa.Column('to_status', sa.Text(), nullable=True),
    sa.Column('source', sa.Text(), nullable=False),
    sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('currency', sa.String(length=3), nullable=True),
    sa.Column('details', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("event_type IN ('status_change', 'interview', 'negotiation', 'message', 'note', 'reopened')", name=op.f('ck_proposal_events_event_type')),
    sa.CheckConstraint("source IN ('manual', 'api', 'email', 'system')", name=op.f('ck_proposal_events_source')),
    sa.ForeignKeyConstraint(['proposal_id'], ['proposals.id'], name=op.f('fk_proposal_events_proposal_id_proposals'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_proposal_events'))
    )
    op.create_index('ix_proposal_events_event_type', 'proposal_events', ['event_type'], unique=False)
    op.create_index('ix_proposal_events_proposal_id_occurred_at', 'proposal_events', ['proposal_id', 'occurred_at'], unique=False)
    op.create_table('proposal_versions',
    sa.Column('proposal_id', sa.Uuid(), nullable=False),
    sa.Column('version_no', sa.Integer(), nullable=False),
    sa.Column('cover_letter', sa.Text(), nullable=False),
    sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('currency', sa.String(length=3), nullable=True),
    sa.Column('hourly_rate', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('change_note', sa.Text(), nullable=True),
    sa.Column('submitted', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint('version_no >= 1', name=op.f('ck_proposal_versions_version_no')),
    sa.ForeignKeyConstraint(['proposal_id'], ['proposals.id'], name=op.f('fk_proposal_versions_proposal_id_proposals'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_proposal_versions')),
    sa.UniqueConstraint('proposal_id', 'version_no', name=op.f('uq_proposal_versions_proposal_id'))
    )

    # Append-only history (BR-08 family, NFR-DI-05).
    op.execute(
        """
        CREATE FUNCTION reject_modification() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION '% is append-only', TG_TABLE_NAME
                USING ERRCODE = 'integrity_constraint_violation';
        END $$
        """
    )
    for table in ("activities", "proposal_events"):
        op.execute(
            f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION reject_modification()"
        )

    # Proposal versions are immutable (BR-26); only the 'submitted' flag may change.
    op.execute(
        """
        CREATE FUNCTION reject_version_edit() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'proposal_versions content is immutable'
                USING ERRCODE = 'integrity_constraint_violation';
        END $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER proposal_versions_immutable BEFORE UPDATE ON proposal_versions
        FOR EACH ROW WHEN (
            (OLD.proposal_id, OLD.version_no, OLD.cover_letter, OLD.amount, OLD.currency,
             OLD.hourly_rate, OLD.change_note)
            IS DISTINCT FROM
            (NEW.proposal_id, NEW.version_no, NEW.cover_letter, NEW.amount, NEW.currency,
             NEW.hourly_rate, NEW.change_note)
        ) EXECUTE FUNCTION reject_version_edit()
        """
    )

    # Seed reference data (DB design section 8).
    op.execute(
        """
        INSERT INTO platforms (code, name, kind, is_system) VALUES
            ('upwork', 'Upwork', 'marketplace', true), ('fiverr', 'Fiverr', 'marketplace', true),
            ('linkedin', 'LinkedIn', 'social', true), ('direct', 'Direct', 'direct', true),
            ('email', 'Email', 'email', true), ('other', 'Other', 'other', true)
        """
    )
    op.execute(
        """
        INSERT INTO currencies (code, name, symbol) VALUES
            ('USD', 'US Dollar', '$'), ('EUR', 'Euro', '€'),
            ('GBP', 'Pound Sterling', '£'), ('PKR', 'Pakistani Rupee', 'Rs')
        """
    )
    op.execute(
        """
        INSERT INTO expense_categories (name) VALUES
            ('Software'), ('Hardware'), ('Platform fees'), ('Taxes'),
            ('Marketing'), ('Education'), ('Office'), ('Other')
        """
    )
    op.execute(
        """
        INSERT INTO service_categories (name) VALUES
            ('Web development'), ('Mobile development'), ('Design'), ('Writing'),
            ('Data/AI'), ('DevOps'), ('Consulting')
        """
    )
