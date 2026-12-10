"""Reminders, subtasks, checklists, recurring tasks and milestone-linked invoice lines.

Revision ID: 0006
Revises: 0005
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('reminders',
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('remind_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('all_day', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('done_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_reminders'))
    )
    op.create_index('ix_reminders_open', 'reminders', ['remind_at'], unique=False, postgresql_where=sa.text('done_at IS NULL'))
    op.create_table('task_checklist_items',
    sa.Column('task_id', sa.Uuid(), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('done', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('position', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], name=op.f('fk_task_checklist_items_task_id_tasks'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_task_checklist_items'))
    )
    op.create_index('ix_task_checklist_task', 'task_checklist_items', ['task_id', 'position'], unique=False)
    op.add_column('invoice_items', sa.Column('milestone_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(op.f('fk_invoice_items_milestone_id_milestones'), 'invoice_items', 'milestones', ['milestone_id'], ['id'], ondelete='RESTRICT')
    op.add_column('tasks', sa.Column('parent_task_id', sa.Uuid(), nullable=True))
    op.add_column('tasks', sa.Column('recurrence', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.create_index('ix_tasks_parent', 'tasks', ['parent_task_id'], unique=False)
    op.create_foreign_key(op.f('fk_tasks_parent_task_id_tasks'), 'tasks', 'tasks', ['parent_task_id'], ['id'], ondelete='CASCADE')
    op.create_check_constraint(
        op.f('ck_tasks_subtasks_do_not_recur'), 'tasks', 'parent_task_id IS NULL OR recurrence IS NULL'
    )

    # Reminders are a new kind of timeline subject: allow them wherever an entity type is checked.
    types = (
        "'lead', 'client', 'contact', 'proposal', 'project', 'milestone', 'task', 'time_entry', 'invoice', "
        "'payment', 'expense', 'integration', 'email_event', 'setting', 'note', 'attachment', 'reminder'"
    )
    for table in ('activities', 'notes', 'attachments', 'taggings'):
        constraint = op.f(f'ck_{table}_entity_type')
        op.drop_constraint(constraint, table, type_='check')
        op.create_check_constraint(constraint, table, f'entity_type IN ({types})')
