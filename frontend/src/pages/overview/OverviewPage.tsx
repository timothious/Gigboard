import { BarChart, BarList, Card, CurrencyPicker, ErrorState, FormulaNote, PageHeader, Select, Skeleton, StatCard } from '@/components'
import { formatAmount, formatPercent, useListParams } from '@/lib'
import { useDashboard } from './api'
import { RecentActivityPanel, UpcomingPanel } from './components'

export function OverviewPage() {
  const { params, set } = useListParams()
  const period = ['month', 'quarter', 'year'].includes(params.period ?? '') ? params.period! : 'month'
  const { data: d, isPending, error, refetch } = useDashboard(period, params.currency)

  const money = (amount: string) => formatAmount(amount, d?.currency ?? 'USD')

  return (
    <>
      <PageHeader
        title="Overview" description="Where your business stands today."
        actions={
          <>
            <CurrencyPicker value={params.currency} onChange={(currency) => set({ currency })} />
            <Select aria-label="Period" className="w-36" value={period} onChange={(e) => set({ period: e.target.value })}>
              <option value="month">This month</option>
              <option value="quarter">This quarter</option>
              <option value="year">This year</option>
            </Select>
          </>
        }
      />
      {error ? (
        <ErrorState message={error.message} onRetry={() => void refetch()} />
      ) : isPending ? (
        <div className="grid gap-3"><Skeleton className="h-24" /><Skeleton className="h-64" /></div>
      ) : (
        <div className="grid gap-4">
          <div className="relative grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
            <StatCard label="Clients" value={d.kpis.total_clients} to="/clients" />
            <StatCard label="Active projects" value={d.kpis.active_projects} to="/projects?status=active" />
            <StatCard label="Pending proposals" value={d.kpis.pending_proposals} to="/proposals" />
            <StatCard label="Accepted proposals" value={d.kpis.accepted_proposals} to="/proposals?status=accepted" />
            <StatCard label="Completed projects" value={d.kpis.completed_projects} to="/projects?status=completed" />
            <StatCard label="Pending tasks" value={d.kpis.pending_tasks} to="/my-tasks" />
            <StatCard label="Overdue tasks" value={d.kpis.overdue_tasks} to="/my-tasks" />
            <StatCard label="Revenue this month" value={money(d.kpis.monthly_revenue)} to="/revenue" />
            <StatCard label="To review" value={d.kpis.pending_review} to="/review-inbox" note="Imported items waiting" />
            <StatCard label="Outstanding" value={money(d.kpis.outstanding)} to="/invoices?status=sent,partially_paid" note="Unpaid, issued invoices" />
          </div>
          <div className="grid gap-4 lg:grid-cols-3">
            <Card className="grid content-start gap-3 lg:col-span-2">
              <h2 className="font-semibold">Revenue, last 6 months</h2>
              <BarChart label="Revenue by month" categories={d.revenue_trend.map((r) => r.label)} series={[{ name: 'Revenue', values: d.revenue_trend.map((r) => Number(r.amount)) }]} format={(n) => money(String(n))} />
              <FormulaNote formula="Sum of net payments received in each month, in the base currency." />
            </Card>
            <div className="grid content-start gap-4">
              <Card className="grid gap-1">
                <h2 className="font-semibold">Proposal conversion</h2>
                <p className="text-2xl font-semibold tabular-nums">{d.conversion.rate === null ? '—' : formatPercent(d.conversion.rate)}</p>
                <p className="text-xs text-muted-foreground">{d.conversion.accepted} accepted of {d.conversion.submitted} submitted</p>
                <FormulaNote formula={d.conversion.formula} />
              </Card>
              <Card className="grid gap-3">
                <h2 className="font-semibold">Revenue by platform</h2>
                {d.revenue_by_platform.length ? (
                  <BarList items={d.revenue_by_platform.map((r) => ({ key: r.key, label: r.label, share: Number(r.amount) / Math.max(1, ...d.revenue_by_platform.map((x) => Number(x.amount))), display: money(r.amount) }))} />
                ) : <p className="text-sm text-muted-foreground">No revenue in this period.</p>}
              </Card>
            </div>
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <UpcomingPanel />
            <RecentActivityPanel />
          </div>
        </div>
      )}
    </>
  )
}
