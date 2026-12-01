"""Projects, milestones, tasks with history, and time entries.

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('projects',
    sa.Column('client_id', sa.Uuid(), nullable=False),
    sa.Column('proposal_id', sa.Uuid(), nullable=True),
    sa.Column('platform_id', sa.Uuid(), nullable=True),
    sa.Column('service_category_id', sa.Uuid(), nullable=True),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('pricing_model', sa.Text(), server_default=sa.text("'fixed'"), nullable=False),
    sa.Column('budget', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('hourly_rate', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('status', sa.Text(), server_default=sa.text("'planned'"), nullable=False),
    sa.Column('start_date', sa.Date(), nullable=True),
    sa.Column('deadline', sa.Date(), nullable=True),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('external_id', sa.String(length=200), nullable=True),
    sa.Column('external_url', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('version', sa.Integer(), server_default=sa.text('1'), nullable=False),
    sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("pricing_model IN ('fixed','hourly','retainer')", name=op.f('ck_projects_pricing_model')),
    sa.CheckConstraint("status <> 'completed' OR completed_at IS NOT NULL", name=op.f('ck_projects_completed_has_date')),
    sa.CheckConstraint("status IN ('planned', 'active', 'on_hold', 'completed', 'cancelled')", name=op.f('ck_projects_status')),
    sa.CheckConstraint('budget IS NULL OR budget >= 0', name=op.f('ck_projects_budget')),
    sa.CheckConstraint('deadline IS NULL OR start_date IS NULL OR deadline >= start_date', name=op.f('ck_projects_deadline_after_start')),
    sa.CheckConstraint('hourly_rate IS NULL OR hourly_rate >= 0', name=op.f('ck_projects_hourly_rate')),
    sa.ForeignKeyConstraint(['client_id'], ['clients.id'], name=op.f('fk_projects_client_id_clients')),
    sa.ForeignKeyConstraint(['currency'], ['currencies.code'], name=op.f('fk_projects_currency_currencies')),
    sa.ForeignKeyConstraint(['platform_id'], ['platforms.id'], name=op.f('fk_projects_platform_id_platforms')),
    sa.ForeignKeyConstraint(['proposal_id'], ['proposals.id'], name=op.f('fk_projects_proposal_id_proposals')),
    sa.ForeignKeyConstraint(['service_category_id'], ['service_categories.id'], name=op.f('fk_projects_service_category_id_service_categories')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_projects')),
    sa.UniqueConstraint('proposal_id', name=op.f('uq_projects_proposal_id'))
    )
    op.create_index('ix_projects_client_id', 'projects', ['client_id'], unique=False)
    op.create_index('ix_projects_deadline', 'projects', ['deadline'], unique=False, postgresql_where=sa.text("status IN ('planned','active','on_hold')"))
    op.create_index('ix_projects_platform_id', 'projects', ['platform_id'], unique=False)
    op.create_index('ix_projects_status', 'projects', ['status'], unique=False, postgresql_where=sa.text('archived_at IS NULL'))
    op.create_index('uq_projects_platform_external', 'projects', ['platform_id', 'external_id'], unique=True, postgresql_where=sa.text('external_id IS NOT NULL'))
    op.create_table('milestones',
    sa.Column('project_id', sa.Uuid(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('sort_order', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('due_date', sa.Date(), nullable=True),
    sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('status', sa.Text(), server_default=sa.text("'not_started'"), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('not_started', 'in_progress', 'completed')", name=op.f('ck_milestones_status')),
    sa.CheckConstraint('amount IS NULL OR amount >= 0', name=op.f('ck_milestones_amount')),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_milestones_project_id_projects'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_milestones'))
    )
    op.create_index('ix_milestones_due_date', 'milestones', ['due_date'], unique=False, postgresql_where=sa.text("status <> 'completed'"))
    op.create_index('ix_milestones_project_sort', 'milestones', ['project_id', 'sort_order'], unique=False)
    op.create_table('tasks',
    sa.Column('project_id', sa.Uuid(), nullable=True),
    sa.Column('milestone_id', sa.Uuid(), nullable=True),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('priority', sa.Text(), server_default=sa.text("'medium'"), nullable=False),
    sa.Column('status', sa.Text(), server_default=sa.text("'todo'"), nullable=False),
    sa.Column('blocked_reason', sa.Text(), nullable=True),
    sa.Column('start_date', sa.Date(), nullable=True),
    sa.Column('due_date', sa.Date(), nullable=True),
    sa.Column('estimated_hours', sa.Numeric(precision=7, scale=2), nullable=True),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('board_position', sa.Numeric(precision=20, scale=10), server_default=sa.text('0'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('version', sa.Integer(), server_default=sa.text('1'), nullable=False),
    sa.CheckConstraint("priority IN ('low', 'medium', 'high', 'urgent')", name=op.f('ck_tasks_priority')),
    sa.CheckConstraint("status <> 'blocked' OR blocked_reason IS NOT NULL", name=op.f('ck_tasks_blocked_has_reason')),
    sa.CheckConstraint("status IN ('todo', 'in_progress', 'in_review', 'blocked', 'completed')", name=op.f('ck_tasks_status')),
    sa.CheckConstraint('due_date IS NULL OR start_date IS NULL OR due_date >= start_date', name=op.f('ck_tasks_due_after_start')),
    sa.CheckConstraint('estimated_hours IS NULL OR estimated_hours >= 0', name=op.f('ck_tasks_estimated_hours')),
    sa.ForeignKeyConstraint(['milestone_id'], ['milestones.id'], name=op.f('fk_tasks_milestone_id_milestones'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_tasks_project_id_projects')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_tasks'))
    )
    op.create_index('ix_tasks_due_date', 'tasks', ['due_date'], unique=False, postgresql_where=sa.text("status <> 'completed' AND deleted_at IS NULL"))
    op.create_index('ix_tasks_milestone_id', 'tasks', ['milestone_id'], unique=False)
    op.create_index('ix_tasks_project_status', 'tasks', ['project_id', 'status'], unique=False)
    op.create_index('ix_tasks_status_position', 'tasks', ['status', 'board_position'], unique=False)
    op.create_index('ix_tasks_title_trgm', 'tasks', ['title'], unique=False, postgresql_using='gin', postgresql_ops={'title': 'gin_trgm_ops'})
    op.create_table('task_history',
    sa.Column('task_id', sa.Uuid(), nullable=False),
    sa.Column('field', sa.String(length=40), server_default=sa.text("'status'"), nullable=False),
    sa.Column('from_value', sa.Text(), nullable=True),
    sa.Column('to_value', sa.Text(), nullable=False),
    sa.Column('changed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('source', sa.Text(), server_default=sa.text("'user'"), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], name=op.f('fk_task_history_task_id_tasks'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_task_history'))
    )
    op.create_index('ix_task_history_task', 'task_history', ['task_id', sa.literal_column('changed_at DESC')], unique=False)
    op.create_table('time_entries',
    sa.Column('task_id', sa.Uuid(), nullable=True),
    sa.Column('project_id', sa.Uuid(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('duration_seconds', sa.Integer(), nullable=True),
    sa.Column('is_running', sa.Boolean(), sa.Computed('ended_at IS NULL', persisted=True), nullable=False),
    sa.Column('billable', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('(ended_at IS NULL) = (duration_seconds IS NULL)', name=op.f('ck_time_entries_duration_matches_end')),
    sa.CheckConstraint('duration_seconds IS NULL OR duration_seconds >= 0', name=op.f('ck_time_entries_duration')),
    sa.CheckConstraint('ended_at IS NULL OR ended_at >= started_at', name=op.f('ck_time_entries_ended_after_start')),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_time_entries_project_id_projects')),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], name=op.f('fk_time_entries_task_id_tasks')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_time_entries'))
    )
    op.create_index('ix_time_entries_project_started', 'time_entries', ['project_id', 'started_at'], unique=False)
    op.create_index('ix_time_entries_started_at', 'time_entries', ['started_at'], unique=False)
    op.create_index('ix_time_entries_task_id', 'time_entries', ['task_id'], unique=False)
    op.create_index('uq_time_entries_one_running', 'time_entries', [sa.literal_column('(true)')], unique=True, postgresql_where=sa.text('ended_at IS NULL'))
    op.add_column('activities', sa.Column('project_id', sa.Uuid(), nullable=True))
    op.create_index('ix_activities_project', 'activities', ['project_id', sa.literal_column('occurred_at DESC')], unique=False)

    # Task status history is append-only (BR-08); reuses the function from revision 0001.
    op.execute(
        "CREATE TRIGGER task_history_append_only BEFORE UPDATE OR DELETE ON task_history "
        "FOR EACH ROW EXECUTE FUNCTION reject_modification()"
    )
