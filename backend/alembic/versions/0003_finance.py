"""Invoices with items, payments and expenses.

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('expenses',
    sa.Column('project_id', sa.Uuid(), nullable=True),
    sa.Column('category_id', sa.Uuid(), nullable=False),
    sa.Column('vendor', sa.String(length=160), nullable=True),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('fx_rate_to_base', sa.Numeric(precision=18, scale=8), server_default=sa.text('1'), nullable=False),
    sa.Column('base_amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('expense_date', sa.Date(), nullable=False),
    sa.Column('is_billable', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('status', sa.Text(), server_default=sa.text("'recorded'"), nullable=False),
    sa.Column('voided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('void_reason', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('version', sa.Integer(), server_default=sa.text('1'), nullable=False),
    sa.CheckConstraint("(status = 'void') = (voided_at IS NOT NULL)", name=op.f('ck_expenses_void_matches_status')),
    sa.CheckConstraint("status IN ('recorded', 'void')", name=op.f('ck_expenses_status')),
    sa.CheckConstraint('amount > 0', name=op.f('ck_expenses_amount')),
    sa.CheckConstraint('fx_rate_to_base > 0', name=op.f('ck_expenses_fx_rate')),
    sa.ForeignKeyConstraint(['category_id'], ['expense_categories.id'], name=op.f('fk_expenses_category_id_expense_categories')),
    sa.ForeignKeyConstraint(['currency'], ['currencies.code'], name=op.f('fk_expenses_currency_currencies')),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_expenses_project_id_projects')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_expenses'))
    )
    op.create_index('ix_expenses_category_id', 'expenses', ['category_id'], unique=False)
    op.create_index('ix_expenses_expense_date', 'expenses', ['expense_date'], unique=False)
    op.create_index('ix_expenses_project_id', 'expenses', ['project_id'], unique=False)
    op.create_table('invoices',
    sa.Column('number', sa.String(length=40), nullable=True),
    sa.Column('client_id', sa.Uuid(), nullable=False),
    sa.Column('project_id', sa.Uuid(), nullable=True),
    sa.Column('status', sa.Text(), server_default=sa.text("'draft'"), nullable=False),
    sa.Column('issue_date', sa.Date(), nullable=True),
    sa.Column('due_date', sa.Date(), nullable=True),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('subtotal', sa.Numeric(precision=14, scale=2), server_default=sa.text('0'), nullable=False),
    sa.Column('discount_amount', sa.Numeric(precision=14, scale=2), server_default=sa.text('0'), nullable=False),
    sa.Column('tax_percent', sa.Numeric(precision=5, scale=2), server_default=sa.text('0'), nullable=False),
    sa.Column('tax_amount', sa.Numeric(precision=14, scale=2), server_default=sa.text('0'), nullable=False),
    sa.Column('total', sa.Numeric(precision=14, scale=2), server_default=sa.text('0'), nullable=False),
    sa.Column('fx_rate_to_base', sa.Numeric(precision=18, scale=8), nullable=True),
    sa.Column('base_total', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('pdf_attachment_id', sa.Uuid(), nullable=True),
    sa.Column('voided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('void_reason', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('version', sa.Integer(), server_default=sa.text('1'), nullable=False),
    sa.CheckConstraint("(status = 'void') = (voided_at IS NOT NULL)", name=op.f('ck_invoices_void_matches_status')),
    sa.CheckConstraint("status = 'draft' OR (number IS NOT NULL AND issue_date IS NOT NULL AND due_date IS NOT NULL AND fx_rate_to_base IS NOT NULL AND base_total IS NOT NULL)", name=op.f('ck_invoices_issued_is_complete')),
    sa.CheckConstraint("status IN ('draft', 'sent', 'partially_paid', 'paid', 'void')", name=op.f('ck_invoices_status')),
    sa.CheckConstraint('discount_amount >= 0 AND discount_amount <= subtotal', name=op.f('ck_invoices_discount')),
    sa.CheckConstraint('due_date IS NULL OR issue_date IS NULL OR due_date >= issue_date', name=op.f('ck_invoices_due_after_issue')),
    sa.CheckConstraint('tax_percent BETWEEN 0 AND 100', name=op.f('ck_invoices_tax_percent')),
    sa.CheckConstraint('total = subtotal - discount_amount + tax_amount', name=op.f('ck_invoices_total')),
    sa.ForeignKeyConstraint(['client_id'], ['clients.id'], name=op.f('fk_invoices_client_id_clients')),
    sa.ForeignKeyConstraint(['currency'], ['currencies.code'], name=op.f('fk_invoices_currency_currencies')),
    sa.ForeignKeyConstraint(['pdf_attachment_id'], ['attachments.id'], name=op.f('fk_invoices_pdf_attachment_id_attachments')),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_invoices_project_id_projects')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_invoices')),
    sa.UniqueConstraint('number', name=op.f('uq_invoices_number'))
    )
    op.create_index('ix_invoices_client_id', 'invoices', ['client_id'], unique=False)
    op.create_index('ix_invoices_project_id', 'invoices', ['project_id'], unique=False)
    op.create_index('ix_invoices_status_due', 'invoices', ['status', 'due_date'], unique=False)
    op.create_table('invoice_items',
    sa.Column('invoice_id', sa.Uuid(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('quantity', sa.Numeric(precision=10, scale=2), server_default=sa.text('1'), nullable=False),
    sa.Column('unit_price', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint('abs(amount - quantity * unit_price) <= 0.005', name=op.f('ck_invoice_items_amount')),
    sa.CheckConstraint('quantity > 0', name=op.f('ck_invoice_items_quantity')),
    sa.CheckConstraint('unit_price >= 0', name=op.f('ck_invoice_items_unit_price')),
    sa.ForeignKeyConstraint(['invoice_id'], ['invoices.id'], name=op.f('fk_invoice_items_invoice_id_invoices'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_invoice_items')),
    sa.UniqueConstraint('invoice_id', 'position', name=op.f('uq_invoice_items_invoice_id'))
    )
    op.create_table('payments',
    sa.Column('project_id', sa.Uuid(), nullable=True),
    sa.Column('client_id', sa.Uuid(), nullable=False),
    sa.Column('invoice_id', sa.Uuid(), nullable=True),
    sa.Column('platform_id', sa.Uuid(), nullable=True),
    sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('platform_fee', sa.Numeric(precision=14, scale=2), server_default=sa.text('0'), nullable=False),
    sa.Column('net_amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('fx_rate_to_base', sa.Numeric(precision=18, scale=8), server_default=sa.text('1'), nullable=False),
    sa.Column('base_amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('received_date', sa.Date(), nullable=False),
    sa.Column('method', sa.String(length=40), nullable=True),
    sa.Column('reference', sa.String(length=200), nullable=True),
    sa.Column('external_id', sa.String(length=200), nullable=True),
    sa.Column('status', sa.Text(), server_default=sa.text("'received'"), nullable=False),
    sa.Column('reversed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('reversal_reason', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(status = 'reversed') = (reversed_at IS NOT NULL)", name=op.f('ck_payments_reversed_matches_status')),
    sa.CheckConstraint("status IN ('received', 'reversed')", name=op.f('ck_payments_status')),
    sa.CheckConstraint('amount > 0', name=op.f('ck_payments_amount')),
    sa.CheckConstraint('fx_rate_to_base > 0', name=op.f('ck_payments_fx_rate')),
    sa.CheckConstraint('net_amount = amount - platform_fee', name=op.f('ck_payments_net_amount')),
    sa.CheckConstraint('platform_fee >= 0 AND platform_fee <= amount', name=op.f('ck_payments_platform_fee')),
    sa.ForeignKeyConstraint(['client_id'], ['clients.id'], name=op.f('fk_payments_client_id_clients')),
    sa.ForeignKeyConstraint(['currency'], ['currencies.code'], name=op.f('fk_payments_currency_currencies')),
    sa.ForeignKeyConstraint(['invoice_id'], ['invoices.id'], name=op.f('fk_payments_invoice_id_invoices'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['platform_id'], ['platforms.id'], name=op.f('fk_payments_platform_id_platforms')),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_payments_project_id_projects')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_payments'))
    )
    op.create_index('ix_payments_client_id', 'payments', ['client_id'], unique=False)
    op.create_index('ix_payments_invoice_id', 'payments', ['invoice_id'], unique=False)
    op.create_index('ix_payments_project_id', 'payments', ['project_id'], unique=False)
    op.create_index('ix_payments_received_date', 'payments', ['received_date'], unique=False, postgresql_where=sa.text("status = 'received'"))
    op.create_index('uq_payments_platform_external', 'payments', ['platform_id', 'external_id'], unique=True, postgresql_where=sa.text('external_id IS NOT NULL'))

    # Issued invoices are immutable (BR-15): money, parties, dates and number never change, and the
    # line items of a non-draft invoice are frozen. Status, notes and void fields stay editable.
    op.execute(
        """
        CREATE FUNCTION guard_issued_invoice() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                IF OLD.status <> 'draft' THEN
                    RAISE EXCEPTION 'Issued invoices cannot be deleted; void them instead'
                        USING ERRCODE = 'integrity_constraint_violation';
                END IF;
                RETURN OLD;
            END IF;
            IF OLD.status <> 'draft' AND (
                NEW.number IS DISTINCT FROM OLD.number OR NEW.client_id <> OLD.client_id
                OR NEW.project_id IS DISTINCT FROM OLD.project_id OR NEW.currency <> OLD.currency
                OR NEW.issue_date IS DISTINCT FROM OLD.issue_date OR NEW.due_date IS DISTINCT FROM OLD.due_date
                OR NEW.subtotal <> OLD.subtotal OR NEW.discount_amount <> OLD.discount_amount
                OR NEW.tax_percent <> OLD.tax_percent OR NEW.tax_amount <> OLD.tax_amount
                OR NEW.total <> OLD.total OR NEW.fx_rate_to_base IS DISTINCT FROM OLD.fx_rate_to_base
                OR NEW.base_total IS DISTINCT FROM OLD.base_total
            ) THEN
                RAISE EXCEPTION 'Issued invoices are immutable'
                    USING ERRCODE = 'integrity_constraint_violation';
            END IF;
            RETURN NEW;
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER invoices_immutable BEFORE UPDATE OR DELETE ON invoices "
        "FOR EACH ROW EXECUTE FUNCTION guard_issued_invoice()"
    )
    op.execute(
        """
        CREATE FUNCTION guard_issued_invoice_items() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM invoices
                WHERE id = COALESCE(NEW.invoice_id, OLD.invoice_id) AND status <> 'draft'
            ) THEN
                RAISE EXCEPTION 'Items of an issued invoice are immutable'
                    USING ERRCODE = 'integrity_constraint_violation';
            END IF;
            RETURN COALESCE(NEW, OLD);
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER invoice_items_immutable BEFORE INSERT OR UPDATE OR DELETE ON invoice_items "
        "FOR EACH ROW EXECUTE FUNCTION guard_issued_invoice_items()"
    )
