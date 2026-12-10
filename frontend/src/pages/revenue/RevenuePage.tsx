import { BarChart, BarList, Card, CurrencyPicker, DataTable, ErrorState, Field, FormulaNote, Input, PageHeader, Skeleton, StatCard, Tabs, type Column } from '@/components'
import { formatAmount, todayInTimeZone, useListParams, type RevenueRow } from '@/lib'
import { useRevenue } from './api'

const GROUPS = [
  { id: 'month', label: 'By month' },
  { id: 'platform', label: 'By platform' },
  { id: 'client', label: 'By client' },
]

export function RevenuePage() {
  const { params, set } = useListParams()
  const today = todayInTimeZone()
  const from = params.from ?? `${today.slice(0, 4)}-01-01`
  const to = params.to ?? today
  const basis = params.basis === 'accrual' ? 'accrual' : 'cash'
  const groupBy = params.group_by ?? 'month'
  const revenue = useRevenue({ from, to, basis, group_by: groupBy, currency: params.currency })
  const r = revenue.data
  const money = (amount: string) => formatAmount(amount, r?.currency ?? 'USD')

  const columns: Column<RevenueRow>[] = [
    { key: 'label', header: groupBy === 'month' ? 'Month' : groupBy === 'platform' ? 'Platform' : 'Client', cell: (x) => x.label },
    { key: 'amount', header: 'Revenue', align: 'right', cell: (x) => money(x.amount) },
    { key: 'share', header: 'Share', align: 'right', cell: (x) => (Number(r?.total) ? `${Math.round((Number(x.amount) / Number(r?.total)) * 100)}%` : '—') },
  ]

  return (
    <>
      <PageHeader title="Revenue" description="What you earned, in your base currency." />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Field label="From"><Input type="date" value={from} max={to} onChange={(e) => set({ from: e.target.value })} /></Field>
        <Field label="To"><Input type="date" value={to} min={from} onChange={(e) => set({ to: e.target.value })} /></Field>
        <div role="group" aria-label="Revenue basis" className="flex rounded-md border border-border p-0.5 text-sm">
          {(['cash', 'accrual'] as const).map((b) => (
            <button key={b} type="button" aria-pressed={basis === b} onClick={() => set({ basis: b })} className={`rounded px-3 py-1.5 font-medium ${basis === b ? 'bg-primary text-primary-foreground' : 'text-muted-foreground hover:text-foreground'}`}>
              {b === 'cash' ? 'Received (cash)' : 'Invoiced (accrual)'}
            </button>
          ))}
        </div>
        <Field label="Currency"><CurrencyPicker value={params.currency} onChange={(currency) => set({ currency })} /></Field>
      </div>
      {revenue.isError && <ErrorState message={revenue.error.message} onRetry={() => void revenue.refetch()} />}
      {revenue.isPending && <Skeleton className="h-64" />}
      {r && (
        <div className="grid gap-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <StatCard label={basis === 'cash' ? 'Net received' : 'Invoiced'} value={money(r.total)} />
            {basis === 'cash' && <StatCard label="Platform fees" value={money(r.fees)} note="Already deducted from the net figure." />}
          </div>
          <Tabs tabs={GROUPS} value={groupBy} panels={false} onChange={(g) => set({ group_by: g })} />
          <Card className="grid gap-4">
            {r.rows.length === 0 ? (
              <p className="text-sm text-muted-foreground">No revenue in this period.</p>
            ) : groupBy === 'month' ? (
              <BarChart label="Revenue by month" categories={r.rows.map((x) => x.label)} series={[{ name: 'Revenue', values: r.rows.map((x) => Number(x.amount)) }]} format={(n) => money(String(n))} />
            ) : (
              <BarList items={[...r.rows].sort((a, b) => Number(b.amount) - Number(a.amount)).map((x) => ({ key: x.key, label: x.label, share: Number(r.total) ? Number(x.amount) / Number(r.total) : 0, display: money(x.amount) }))} />
            )}
            <FormulaNote formula={r.formula} />
          </Card>
          {r.rows.length > 0 && <DataTable caption="Revenue" columns={columns} rows={r.rows} rowKey={(x) => x.key} empty="" />}
        </div>
      )}
    </>
  )
}
