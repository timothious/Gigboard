import { useState } from 'react'
import { BarChart, BarList, Select } from '@/components'
import { formatAmount, formatPercent } from '@/lib'
import { useBreakdown, useRevenueSeries } from '../api'
import { Panel } from './Panel'

type Period = { from?: string; to?: string }

export function RevenueSeriesPanel({ period }: { period: Period }) {
  const [granularity, setGranularity] = useState('month')
  const { data, isPending, error } = useRevenueSeries(period, granularity)
  return (
    <Panel
      title="Revenue" loading={isPending} error={error} formula={data?.formula}
      actions={
        <Select aria-label="Group revenue by" className="w-28" value={granularity} onChange={(e) => setGranularity(e.target.value)}>
          <option value="month">Monthly</option>
          <option value="year">Yearly</option>
        </Select>
      }
    >
      {data && (data.rows.length ? (
        <BarChart label="Revenue" categories={data.rows.map((r) => r.label)} series={[{ name: 'Revenue', values: data.rows.map((r) => Number(r.amount)) }]} format={(n) => formatAmount(String(n), data.currency)} />
      ) : <p className="text-sm text-muted-foreground">No revenue in this period.</p>)}
    </Panel>
  )
}

export function BreakdownPanel({ period, by }: { period: Period; by: 'platform' | 'client' }) {
  const { data, isPending, error } = useBreakdown(period, by)
  return (
    <Panel title={`Revenue by ${by}`} loading={isPending} error={error} formula={data?.formula}>
      {data && (data.items.length ? (
        <BarList items={data.items.map((i) => ({ key: i.key, label: i.label, share: i.share, display: `${formatAmount(i.amount, data.currency)} · ${formatPercent(i.share)}` }))} />
      ) : <p className="text-sm text-muted-foreground">No revenue in this period.</p>)}
    </Panel>
  )
}
