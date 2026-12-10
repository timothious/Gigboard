import { useState } from 'react'
import { ChevronLeft, ChevronRight, Plus } from 'lucide-react'
import { Button, ErrorState, PageHeader, Skeleton } from '@/components'
import { cn, formatDate, humanize, toast, todayInTimeZone, useSettings, type CalendarItem } from '@/lib'
import { useCalendarItems, useReschedule } from './api'
import { Chip, ReminderDialog } from './components'

type View = 'month' | 'week' | 'agenda'
const VIEWS: View[] = ['month', 'week', 'agenda']
const iso = (d: Date) => `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')}`
const day = (value: string) => new Date(`${value}T00:00:00Z`)
const addDays = (d: Date, n: number) => new Date(d.getTime() + n * 86400_000)

export function CalendarPage() {
  const settings = useSettings()
  const today = todayInTimeZone()
  const [anchor, setAnchor] = useState(today) // any date inside the period on screen
  const [view, setView] = useState<View>('month')
  const [dragging, setDragging] = useState<CalendarItem | null>(null)
  const [reminder, setReminder] = useState<{ id?: string; date?: string } | null>(null)
  const reschedule = useReschedule()

  const a = day(anchor)
  const monthStart = new Date(Date.UTC(a.getUTCFullYear(), a.getUTCMonth(), 1))
  const monthEnd = new Date(Date.UTC(a.getUTCFullYear(), a.getUTCMonth() + 1, 0))
  const weekLead = (d: Date) => (settings?.week_start === 'sunday' ? d.getUTCDay() : (d.getUTCDay() + 6) % 7)
  // The month view shows whole weeks; the week view and the agenda show what their name says.
  const gridStart = view === 'week' ? addDays(a, -weekLead(a)) : addDays(monthStart, -weekLead(monthStart))
  const dayCount = view === 'week' ? 7 : Math.ceil((weekLead(monthStart) + monthEnd.getUTCDate()) / 7) * 7
  const from = iso(gridStart)
  const to = iso(addDays(gridStart, dayCount - 1))

  const items = useCalendarItems(from, to)
  const byDay = Map.groupBy(items.data ?? [], (i) => i.date)
  const days = Array.from({ length: dayCount }, (_, i) => addDays(gridStart, i))
  const weekdays = days.slice(0, 7).map((d) => d.toLocaleDateString(undefined, { weekday: 'short', timeZone: 'UTC' }))
  const step = (n: number) => setAnchor(iso(view === 'week' ? addDays(a, 7 * n) : new Date(Date.UTC(a.getUTCFullYear(), a.getUTCMonth() + n, 1))))
  const title = view === 'week'
    ? `${formatDate(from)} – ${formatDate(to)}`
    : a.toLocaleDateString(undefined, { month: 'long', year: 'numeric', timeZone: 'UTC' })

  const drop = (target: string) => {
    const item = dragging
    setDragging(null)
    if (!item || item.date === target) return
    reschedule.mutate({ item, date: target }, { onError: (e) => toast.error(e.message) })
  }
  const chip = (it: CalendarItem) => (
    <Chip key={`${it.type}-${it.id}`} item={it} onOpenReminder={(id) => setReminder({ id })} onDragStart={setDragging} onDragEnd={() => setDragging(null)} />
  )
  const cell = (d: Date, className: string) => {
    const key = iso(d)
    return (
      <div
        key={key} aria-label={formatDate(key)}
        onDragOver={(e) => dragging && e.preventDefault()} onDrop={(e) => { e.preventDefault(); drop(key) }}
        className={cn('group min-w-0 bg-card p-1', view === 'month' ? 'min-h-24' : 'min-h-56', className, dragging && 'outline-dashed outline-1 -outline-offset-2 outline-border')}
      >
        <div className="mb-1 flex items-center justify-between">
          <p className={cn('inline-block rounded px-1 text-xs', key === today && 'bg-primary font-semibold text-primary-foreground')}>{d.getUTCDate()}</p>
          <button type="button" aria-label={`Add a reminder on ${formatDate(key)}`} onClick={() => setReminder({ date: key })} className="rounded p-0.5 text-muted-foreground opacity-0 group-focus-within:opacity-100 group-hover:opacity-100 hover:bg-muted focus-visible:opacity-100">
            <Plus className="size-3.5" aria-hidden />
          </button>
        </div>
        <ul className="grid gap-0.5">{byDay.get(key)?.map((it) => <li key={`${it.type}-${it.id}`}>{chip(it)}</li>)}</ul>
      </div>
    )
  }
  const inPeriod = (d: string) => d.startsWith(iso(monthStart).slice(0, 7))

  return (
    <>
      <PageHeader
        title="Calendar"
        description="Task due dates, milestones, deadlines, invoices due, follow-ups, interviews and your reminders. Drag a task, milestone, deadline, follow-up or reminder to another day to reschedule it."
        actions={
          <>
            <Button variant="secondary" size="sm" onClick={() => setReminder({ date: today })}><Plus className="mr-1 size-4" aria-hidden />Add reminder</Button>
            <div role="group" aria-label="View" className="flex gap-1">
              {VIEWS.map((v) => <Button key={v} size="sm" variant={view === v ? 'primary' : 'secondary'} aria-pressed={view === v} onClick={() => setView(v)}>{humanize(v)}</Button>)}
            </div>
          </>
        }
      />
      <div className="mb-3 flex items-center gap-2">
        <Button variant="secondary" size="sm" aria-label={view === 'week' ? 'Previous week' : 'Previous month'} onClick={() => step(-1)}><ChevronLeft className="size-4" /></Button>
        <h2 className="min-w-40 text-center font-semibold" aria-live="polite">{title}</h2>
        <Button variant="secondary" size="sm" aria-label={view === 'week' ? 'Next week' : 'Next month'} onClick={() => step(1)}><ChevronRight className="size-4" /></Button>
        <Button variant="ghost" size="sm" onClick={() => setAnchor(today)}>Today</Button>
      </div>
      {items.isError && <ErrorState message={items.error.message} onRetry={() => void items.refetch()} />}
      {items.isPending && <Skeleton className="h-96" />}
      {items.data && view !== 'agenda' && (
        <div className="overflow-x-auto">
          <div className="grid min-w-[44rem] grid-cols-7 gap-px rounded-lg border border-border bg-border">
            {weekdays.map((d) => <div key={d} className="bg-muted px-2 py-1 text-xs font-medium text-muted-foreground">{d}</div>)}
            {days.map((d) => cell(d, view === 'month' && d.getUTCMonth() !== a.getUTCMonth() ? 'bg-muted/50 text-muted-foreground' : ''))}
          </div>
        </div>
      )}
      {items.data && view === 'agenda' && (
        <div className="grid gap-4">
          {[...byDay].filter(([d]) => inPeriod(d)).map(([d, list]) => (
            <section key={d} aria-label={formatDate(d)}>
              <h3 className={cn('mb-1 text-sm font-semibold', d === today && 'text-primary')}>{formatDate(d)}{d === today && ' (today)'}</h3>
              <ul className="grid gap-1 rounded-md border border-border bg-card p-2">{list.map((it) => <li key={`${it.type}-${it.id}`}>{chip(it)}</li>)}</ul>
            </section>
          ))}
          {![...byDay.keys()].some(inPeriod) && <p className="text-sm text-muted-foreground">Nothing scheduled this month.</p>}
        </div>
      )}
      {reminder && <ReminderDialog id={reminder.id} date={reminder.date} onClose={() => setReminder(null)} />}
    </>
  )
}
