import { useState } from 'react'
import { BarChart, Select, StatCard } from '@/components'
import { formatAmount, formatPercent } from '@/lib'
import { useHours, useProjectValues, useRetention, useTaskRates } from '../api'
import { Panel } from './Panel'

type Period = { from?: string; to?: string }
const rate = (r: number | null) => (r === null ? '—' : formatPercent(r))

export function ProjectValuesPanel({ period }: { period: Period }) {
  const { data, isPending, error } = useProjectValues(period)
  return (
    <Panel title="Project value" loading={isPending} error={error} formula={data?.formula}>
      {data && (
        <div className="grid gap-3 sm:grid-cols-3">
          <StatCard label="Completed projects" value={data.count} />
          <StatCard label="Average" value={data.average ? formatAmount(data.average, data.currency) : '—'} />
          <StatCard label="Median" value={data.median ? formatAmount(data.median, data.currency) : '—'} />
        </div>
      )}
    </Panel>
  )
}

export function RetentionPanel() {
  const { data, isPending, error } = useRetention()
  return (
    <Panel title="Client retention" loading={isPending} error={error} formula={data?.formula}>
      {data && (
        <div className="grid gap-3 sm:grid-cols-3">
          <StatCard label="Repeat clients" value={rate(data.repeat_rate)} note={`${data.repeat_clients} of ${data.clients}`} />
          <StatCard label="Repeat revenue share" value={rate(data.repeat_revenue_share)} />
          <StatCard label="Churned" value={data.churned_clients} note={`No activity in ${data.churn_months} months`} />
        </div>
      )}
    </Panel>
  )
}

export function TaskRatesPanel({ period }: { period: Period }) {
  const { data, isPending, error } = useTaskRates(period)
  return (
    <Panel title="Task delivery" loading={isPending} error={error} formula={data?.formula}>
      {data && (
        <div className="grid gap-3 sm:grid-cols-3">
          <StatCard label="Due in period" value={data.due} />
          <StatCard label="Completion rate" value={rate(data.completion_rate)} note={`${data.completed} completed`} />
          <StatCard label="On-time rate" value={rate(data.on_time_rate)} note={`${data.on_time} on time`} />
        </div>
      )}
    </Panel>
  )
}

export function HoursPanel() {
  const [groupBy, setGroupBy] = useState('project')
  const { data, isPending, error } = useHours(groupBy)
  return (
    <Panel
      title="Estimated vs actual hours" loading={isPending} error={error} formula={data?.formula}
      actions={
        <Select aria-label="Group hours by" className="w-32" value={groupBy} onChange={(e) => setGroupBy(e.target.value)}>
          <option value="project">By project</option>
          <option value="category">By category</option>
        </Select>
      }
    >
      {data && (data.rows.length ? (
        <>
          <BarChart
            label="Estimated and actual hours" categories={data.rows.map((r) => r.label)} format={(n) => `${n} h`}
            series={[{ name: 'Estimated', values: data.rows.map((r) => r.estimated_hours), muted: true }, { name: 'Actual', values: data.rows.map((r) => r.actual_hours) }]}
          />
          <ul className="grid gap-1 text-sm">
            {data.rows.map((r) => (
              <li key={r.key} className="flex justify-between gap-3">
                <span className="truncate">{r.label}</span>
                <span className="tabular-nums text-muted-foreground">{r.variance_percent === null ? 'no estimate' : `${r.variance_percent > 0 ? '+' : ''}${r.variance_percent}% vs estimate`}</span>
              </li>
            ))}
          </ul>
        </>
      ) : <p className="text-sm text-muted-foreground">Add task estimates and track time to compare.</p>)}
    </Panel>
  )
}
