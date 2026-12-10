import { BarChart, BarList, Card, DataTable, ErrorState, Field, Input, PageHeader, Skeleton, StatCard, Tabs, type Column } from '@/components'
import { formatAmount, todayInTimeZone, useListParams, type TimeReportRow } from '@/lib'
import { useEffectiveRate, useTimeReport } from './api'

const GROUPS = [
  { id: 'day', label: 'By day' },
  { id: 'week', label: 'By week' },
  { id: 'project', label: 'By project' },
  { id: 'client', label: 'By client' },
  { id: 'category', label: 'By category' },
]
const HEADERS: Record<string, string> = { day: 'Day', week: 'Week starting', project: 'Project', client: 'Client', category: 'Category' }
const hours = (seconds: number) => Math.round((seconds / 3600) * 100) / 100

export function TimeReportsPage() {
  const { params, set } = useListParams()
  const today = todayInTimeZone()
  const from = params.from ?? `${today.slice(0, 7)}-01`
  const to = params.to ?? today
  const groupBy = GROUPS.some((g) => g.id === params.group_by) ? params.group_by! : 'day'
  const report = useTimeReport({ group_by: groupBy, from, to })
  const rate = useEffectiveRate(from, to)
  const r = report.data
  const timeline = groupBy === 'day' || groupBy === 'week'
  const maxHours = Math.max(0, ...(r?.rows.map((x) => x.hours) ?? []))

  const columns: Column<TimeReportRow>[] = [
    { key: 'label', header: HEADERS[groupBy], cell: (x) => x.label },
    { key: 'hours', header: 'Hours', align: 'right', cell: (x) => hours(x.total_seconds) },
    { key: 'billable', header: 'Billable', align: 'right', cell: (x) => hours(x.billable_seconds) },
    { key: 'non', header: 'Non-billable', align: 'right', cell: (x) => hours(x.non_billable_seconds) },
  ]

  return (
    <>
      <PageHeader
        title="Time reports"
        description="Where your hours went. Running timers are not counted until they stop."
        actions={<a className="inline-flex h-9 items-center rounded-md border border-border px-3 text-sm font-medium hover:bg-muted" href={`/api/v1/time/export.csv?from=${from}&to=${to}`}>Export CSV</a>}
      />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Field label="From"><Input type="date" value={from} max={to} onChange={(e) => set({ from: e.target.value })} /></Field>
        <Field label="To"><Input type="date" value={to} min={from} onChange={(e) => set({ to: e.target.value })} /></Field>
      </div>
      {report.isError && <ErrorState message={report.error.message} onRetry={() => void report.refetch()} />}
      {report.isPending && <Skeleton className="h-64" />}
      {r && (
        <div className="grid gap-4">
          <div className="grid gap-3 sm:grid-cols-4">
            <StatCard label="Total hours" value={hours(r.total_seconds)} />
            <StatCard label="Billable" value={hours(r.billable_seconds)} note={r.total_seconds ? `${Math.round((r.billable_seconds / r.total_seconds) * 100)}% of the time` : undefined} />
            <StatCard label="Non-billable" value={hours(r.non_billable_seconds)} />
            <StatCard
              label="Effective hourly rate"
              value={rate.data?.hourly_rate ? formatAmount(rate.data.hourly_rate, rate.data.currency) : '—'}
              note="Net revenue received ÷ hours tracked, same period"
            />
          </div>
          <Tabs tabs={GROUPS} value={groupBy} panels={false} onChange={(g) => set({ group_by: g })} />
          <Card className="grid gap-3">
            {r.rows.length === 0 ? (
              <p className="text-sm text-muted-foreground">No time was tracked in this period.</p>
            ) : timeline ? (
              <BarChart
                label={`Hours ${HEADERS[groupBy].toLowerCase()}`} categories={r.rows.map((x) => x.label)} format={(n) => `${n} h`}
                series={[{ name: 'Billable', values: r.rows.map((x) => hours(x.billable_seconds)) }, { name: 'Non-billable', values: r.rows.map((x) => hours(x.non_billable_seconds)), muted: true }]}
              />
            ) : (
              <BarList items={[...r.rows].sort((a, b) => b.total_seconds - a.total_seconds).map((x) => ({ key: x.key, label: x.label, share: maxHours ? x.hours / maxHours : 0, display: `${hours(x.total_seconds)} h` }))} />
            )}
          </Card>
          {r.rows.length > 0 && <DataTable caption="Time report" columns={columns} rows={r.rows} rowKey={(x) => x.key} empty="" />}
        </div>
      )}
    </>
  )
}
