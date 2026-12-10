import { useState } from 'react'
import {
  AttachmentsPanel, Badge, Button, DataTable, Dialog, Field, Input, PageHeader, Pagination, ReasonButton,
  RateButton, SearchInput, Select, StatusBadge, useExpenses, useRecalculateExpense, useVoidExpense, type Column,
} from '@/components'
import { formatAmount, formatDate, useExpenseCategories, useListParams, useProjectOptions, useSettings, type Expense } from '@/lib'
import { ExpenseForm } from './components'

export function ExpensesPage() {
  const { params, set, page } = useListParams()
  const [editing, setEditing] = useState<Expense | 'new' | null>(null)
  const base = useSettings()?.base_currency ?? 'USD'
  const categories = useExpenseCategories().data ?? []
  const names = new Map(categories.map((c) => [c.id, c.name]))
  const projects = new Map(useProjectOptions().data?.map((p) => [p.id, p.name]))
  const expenses = useExpenses({ ...params, page_size: 25 })
  const voidExpense = useVoidExpense()
  const recalculate = useRecalculateExpense()
  const close = () => setEditing(null)

  const columns: Column<Expense>[] = [
    { key: 'date', header: 'Date', sortKey: 'expense_date', cell: (e) => formatDate(e.expense_date) },
    { key: 'category', header: 'Category', cell: (e) => names.get(e.category_id) ?? '—' },
    { key: 'vendor', header: 'Vendor', cell: (e) => <>{e.vendor ?? '—'}{e.is_billable && <span className="ml-2"><Badge tone="blue">Billable</Badge></span>}</> },
    { key: 'project', header: 'Project', cell: (e) => (e.project_id ? projects.get(e.project_id) ?? '—' : '—') },
    { key: 'status', header: 'Status', cell: (e) => <StatusBadge status={e.status === 'recorded' ? 'active' : e.status} /> },
    { key: 'amount', header: 'Amount', sortKey: 'amount', align: 'right', cell: (e) => formatAmount(e.amount, e.currency) },
    { key: 'base', header: `In ${base}`, align: 'right', cell: (e) => (e.currency === base ? '' : formatAmount(e.base_amount, base)) },
  ]

  return (
    <>
      <PageHeader title="Expenses" description="Costs of running your business, with receipts." actions={<Button onClick={() => setEditing('new')}>Add expense</Button>} />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <SearchInput label="Search vendor or description" value={params.q ?? ''} onChange={(q) => set({ q })} />
        <Select aria-label="Filter by category" className="w-48" value={params.category_id ?? ''} onChange={(e) => set({ category_id: e.target.value })}>
          <option value="">All categories</option>
          {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>
        <Select aria-label="Filter by status" className="w-40" value={params.status ?? ''} onChange={(e) => set({ status: e.target.value })}>
          <option value="">All statuses</option>
          <option value="recorded">Recorded</option>
          <option value="void">Void</option>
        </Select>
        <Field label="From"><Input type="date" value={params.date_from ?? ''} onChange={(e) => set({ date_from: e.target.value })} /></Field>
        <Field label="To"><Input type="date" value={params.date_to ?? ''} onChange={(e) => set({ date_to: e.target.value })} /></Field>
      </div>
      <DataTable
        caption="Expenses" columns={columns} rows={expenses.data?.items} rowKey={(e) => e.id}
        loading={expenses.isPending} error={expenses.error} onRetry={() => void expenses.refetch()}
        sort={params.sort} onSort={(sort) => set({ sort })} onRowClick={setEditing} empty="Add an expense, and attach the receipt."
      />
      {expenses.data && <Pagination page={page} totalPages={expenses.data.total_pages} total={expenses.data.total} onPage={(p) => set({ page: String(p) })} />}
      <Dialog open={editing !== null} onClose={close} title={editing === 'new' ? 'Add expense' : 'Expense'} size="lg">
        {editing === 'new' && <ExpenseForm onSaved={close} onCancel={close} />}
        {editing && editing !== 'new' && (
          <div className="grid gap-6">
            {editing.status === 'void' ? (
              <p className="text-sm text-muted-foreground">Voided {formatDate(editing.voided_at)}: {editing.void_reason}</p>
            ) : (
              <ExpenseForm expense={editing} onSaved={close} onCancel={close} />
            )}
            {editing.status === 'recorded' && editing.currency !== base && (
              <div className="flex items-center gap-2 text-sm">
                <span className="text-muted-foreground">Rate {editing.currency} → {base}: {Number(editing.fx_rate_to_base)}</span>
                <RateButton
                  currency={editing.currency} base={base} rate={editing.fx_rate_to_base}
                  onSubmit={async (rate, reason) => {
                    await recalculate.mutateAsync({ id: editing.id, fx_rate_to_base: rate, reason })
                    close()
                  }}
                />
              </div>
            )}
            <section aria-label="Receipts">
              <h3 className="mb-2 font-medium">Receipts</h3>
              <AttachmentsPanel entity="expenses" id={editing.id} />
            </section>
            {editing.status === 'recorded' && (
              <div>
                <ReasonButton
                  title="Void expense" confirmLabel="Void expense"
                  message="A voided expense stays on record but no longer counts towards profit."
                  onSubmit={async (reason) => { await voidExpense.mutateAsync({ id: editing.id, reason }); close() }}
                >
                  Void expense
                </ReasonButton>
              </div>
            )}
          </div>
        )}
      </Dialog>
    </>
  )
}
