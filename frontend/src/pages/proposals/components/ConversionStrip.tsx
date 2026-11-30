import { Card, Skeleton } from '@/components'
import { formatPercent } from '@/lib'
import { useConversion } from '../api'

export function ConversionStrip() {
  const { data, isPending } = useConversion()
  if (isPending) return <Skeleton className="mb-4 h-20" />
  if (!data || data.totals.submitted === 0) return null
  const t = data.totals
  const tiles = [
    { label: 'Submitted', value: String(t.submitted) },
    { label: 'Viewed', value: formatPercent(t.viewed_rate), note: data.viewed_rate_note },
    { label: 'Interviewing', value: formatPercent(t.interview_rate) },
    { label: 'Accepted', value: formatPercent(t.accepted_rate) },
  ]
  return (
    <section aria-label="Conversion" className="mb-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {tiles.map((x) => (
          <Card key={x.label}>
            <p className="text-xs text-muted-foreground">{x.label}</p>
            <p className="text-2xl font-semibold tabular-nums">{x.value}</p>
            {x.note && <p className="text-xs text-muted-foreground">{x.note}</p>}
          </Card>
        ))}
      </div>
      <details className="mt-2 text-xs text-muted-foreground">
        <summary className="cursor-pointer">How calculated</summary>
        <p className="mt-1">{data.formula}</p>
      </details>
    </section>
  )
}
