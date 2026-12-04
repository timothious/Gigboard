import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { Link } from 'react-router'
import { Badge, Button, ErrorState, PageHeader, Skeleton, type Tone } from '@/components'
import { api, cn, formatDate, humanize, todayInTimeZone, useSettings, type CalendarItem } from '@/lib'

const TYPE_TONE: Record<string, Tone> = { task: 'blue', milestone: 'purple', project: 'green', follow_up: 'amber', interview: 'red', invoice: 'neutral' }
const iso = (d: Date) => `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')}`
const addDays = (d: Date, n: number) => new Date(d.getTime() + n * 86400_000)

function link(i: CalendarItem) {
  switch (i.type) {
    case 'task': return `/my-tasks?task=${i.id}`
    case 'milestone': return `/projects/${i.project_id}?tab=milestones`
    case 'project': return `/projects/${i.id}`
    case 'follow_up': return `/leads/${i.id}`
    case 'invoice': return `/invoices/${i.id}`
    default: return `/proposals/${i.id}`
  }
}

function Chip({ item }: { item: CalendarItem }) {
  return (
    <Link to={link(item)} className="flex flex-wrap items-start gap-1 rounded px-1 py-0.5 text-xs hover:bg-muted">
      <Badge tone={TYPE_TONE[item.type]}>{humanize(item.type)}</Badge>
      <span className="min-w-0 break-words">{item.title}</span>
    </Link>
  )
}

export function CalendarPage() {
  const settings = useSettings()
  const today = todayInTimeZone()
  const [month, setMonth] = useState(() => new Date(`${today.slice(0, 7)}-01T00:00:00Z`))
  const [view, setView] = useState<'month' | 'agenda'>('month')

  const first = month
  const last = new Date(Date.UTC(month.getUTCFullYear(), month.getUTCMonth() + 1, 0))
  const lead = settings?.week_start === 'sunday' ? first.getUTCDay() : (first.getUTCDay() + 6) % 7
  const gridStart = addDays(first, -lead)
  const weeks = Math.ceil((lead + last.getUTCDate()) / 7)
  const from = iso(gridStart)
  const to = iso(addDays(gridStart, weeks * 7 - 1))

  const items = useQuery({ queryKey: ['calendar', from, to], queryFn: () => api.get<CalendarItem[]>('/calendar', { from, to }) })
  const byDay = Map.groupBy(items.data ?? [], (i) => i.date)
  const shift = (n: number) => setMonth(new Date(Date.UTC(month.getUTCFullYear(), month.getUTCMonth() + n, 1)))
  const weekdays = Array.from({ length: 7 }, (_, i) => addDays(gridStart, i).toLocaleDateString(undefined, { weekday: 'short', timeZone: 'UTC' }))

  return (
    <>
      <PageHeader
        title="Calendar"
        description="Task due dates, milestones, deadlines, invoices due, follow-ups and interviews."
        actions={
          <div role="group" aria-label="View" className="flex gap-1">
            {(['month', 'agenda'] as const).map((v) => (
              <Button key={v} size="sm" variant={view === v ? 'primary' : 'secondary'} aria-pressed={view === v} onClick={() => setView(v)}>{humanize(v)}</Button>
            ))}
          </div>
        }
      />
      <div className="mb-3 flex items-center gap-2">
        <Button variant="secondary" size="sm" aria-label="Previous month" onClick={() => shift(-1)}><ChevronLeft className="size-4" /></Button>
        <h2 className="min-w-40 text-center font-semibold" aria-live="polite">{month.toLocaleDateString(undefined, { month: 'long', year: 'numeric', timeZone: 'UTC' })}</h2>
        <Button variant="secondary" size="sm" aria-label="Next month" onClick={() => shift(1)}><ChevronRight className="size-4" /></Button>
        <Button variant="ghost" size="sm" onClick={() => setMonth(new Date(`${today.slice(0, 7)}-01T00:00:00Z`))}>Today</Button>
      </div>
      {items.isError && <ErrorState message={items.error.message} onRetry={() => void items.refetch()} />}
      {items.isPending && <Skeleton className="h-96" />}
      {items.data && view === 'month' && (
        <div className="overflow-x-auto">
          <div className="grid min-w-[44rem] grid-cols-7 gap-px rounded-lg border border-border bg-border">
            {weekdays.map((d) => <div key={d} className="bg-muted px-2 py-1 text-xs font-medium text-muted-foreground">{d}</div>)}
            {Array.from({ length: weeks * 7 }, (_, i) => {
              const day = addDays(gridStart, i)
              const key = iso(day)
              const inMonth = day.getUTCMonth() === month.getUTCMonth()
              return (
                <div key={key} aria-label={formatDate(key)} className={cn('min-h-24 min-w-0 bg-card p-1', !inMonth && 'bg-muted/50 text-muted-foreground')}>
                  <p className={cn('mb-1 inline-block rounded px-1 text-xs', key === today && 'bg-primary font-semibold text-primary-foreground')}>{day.getUTCDate()}</p>
                  <ul className="grid gap-0.5">{byDay.get(key)?.map((it) => <li key={`${it.type}-${it.id}`}><Chip item={it} /></li>)}</ul>
                </div>
              )
            })}
          </div>
        </div>
      )}
      {items.data && view === 'agenda' && (
        <div className="grid gap-4">
          {[...byDay].filter(([d]) => d.startsWith(iso(first).slice(0, 7))).map(([d, list]) => (
            <section key={d} aria-label={formatDate(d)}>
              <h3 className={cn('mb-1 text-sm font-semibold', d === today && 'text-primary')}>{formatDate(d)}{d === today && ' (today)'}</h3>
              <ul className="grid gap-1 rounded-md border border-border bg-card p-2">{list.map((it) => <li key={`${it.type}-${it.id}`}><Chip item={it} /></li>)}</ul>
            </section>
          ))}
          {![...byDay.keys()].some((d) => d.startsWith(iso(first).slice(0, 7))) && <p className="text-sm text-muted-foreground">Nothing scheduled this month.</p>}
        </div>
      )}
    </>
  )
}
