import { Card, StatCard } from '@/components'
import { formatAmount, formatPercent } from '@/lib'
import { useCategories, useRevenuePerHour } from '../api'
import { Panel } from './Panel'

type Period = { from?: string; to?: string }

export function RevenuePerHourPanel({ period }: { period: Period }) {
  const { data, isPending, error } = useRevenuePerHour(period)
  return (
    <Panel title="Revenue per hour" loading={isPending} error={error} formula={data?.formula}>
      {data && (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            <StatCard label="Hourly rate" value={data.hourly_rate ? formatAmount(data.hourly_rate, data.currency) : '—'} />
            <StatCard label="Revenue" value={formatAmount(data.revenue, data.currency)} />
            <StatCard label="Hours tracked" value={`${data.hours} h`} />
          </div>
          {data.rows.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <caption className="sr-only">Revenue per hour by project</caption>
                <thead className="text-left text-muted-foreground"><tr><th className="py-1 font-medium">Project</th><th className="py-1 text-right font-medium">Revenue</th><th className="py-1 text-right font-medium">Hours</th><th className="py-1 text-right font-medium">Rate</th></tr></thead>
                <tbody>
                  {data.rows.map((r) => (
                    <tr key={r.key} className="border-t border-border">
                      <td className="py-1.5">{r.label}</td>
                      <td className="py-1.5 text-right tabular-nums">{formatAmount(r.revenue, data.currency)}</td>
                      <td className="py-1.5 text-right tabular-nums">{r.hours}</td>
                      <td className="py-1.5 text-right tabular-nums">{r.hourly_rate ? formatAmount(r.hourly_rate, data.currency) : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </Panel>
  )
}

export function CategoriesPanel({ period }: { period: Period }) {
  const { data, isPending, error } = useCategories(period)
  return (
    <Panel title="Service categories" loading={isPending} error={error} formula={data?.formula}>
      {data && (data.rows.length ? (
        <Card className="overflow-x-auto border-0 p-0">
          <table className="w-full text-sm">
            <caption className="sr-only">Performance by service category</caption>
            <thead className="text-left text-muted-foreground">
              <tr>
                <th className="py-1 font-medium">Category</th><th className="py-1 text-right font-medium">Projects</th><th className="py-1 text-right font-medium">Revenue</th>
                <th className="py-1 text-right font-medium">Hours</th><th className="py-1 text-right font-medium">Yield / h</th><th className="py-1 text-right font-medium">Win rate</th>
              </tr>
            </thead>
            <tbody>
              {data.rows.map((r) => (
                <tr key={r.key} className="border-t border-border">
                  <td className="py-1.5">{r.label}</td>
                  <td className="py-1.5 text-right tabular-nums">{r.projects}</td>
                  <td className="py-1.5 text-right tabular-nums">{formatAmount(r.revenue, data.currency)}</td>
                  <td className="py-1.5 text-right tabular-nums">{r.hours}</td>
                  <td className="py-1.5 text-right tabular-nums">{r.hourly_yield ? formatAmount(r.hourly_yield, data.currency) : '—'}</td>
                  <td className="py-1.5 text-right tabular-nums">{r.win_rate === null ? '—' : `${formatPercent(r.win_rate)} (${r.proposals_accepted}/${r.proposals_submitted})`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      ) : <p className="text-sm text-muted-foreground">No category data yet.</p>)}
    </Panel>
  )
}
