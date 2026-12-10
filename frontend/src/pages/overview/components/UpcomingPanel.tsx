import { Link } from 'react-router'
import { Badge, Card, EmptyState, Skeleton } from '@/components'
import { formatDate, humanize, todayInTimeZone, type CalendarItem } from '@/lib'
import { useUpcoming } from '../api'

const DAYS = 14
const LIMIT = 10
const addDays = (iso: string, n: number) => new Date(Date.parse(`${iso}T00:00:00Z`) + n * 86400_000).toISOString().slice(0, 10)

const href = (i: CalendarItem) =>
  ({
    task: `/my-tasks?task=${i.id}`, milestone: `/projects/${i.project_id}?tab=milestones`, project: `/projects/${i.id}`,
    follow_up: `/leads/${i.id}`, invoice: `/invoices/${i.id}`, reminder: '/calendar',
  })[i.type] ?? `/proposals/${i.id}`

export function UpcomingPanel() {
  const today = todayInTimeZone()
  const { data, isPending } = useUpcoming(today, addDays(today, DAYS))
  return (
    <Card className="grid content-start gap-3">
      <h2 className="font-semibold">Next {DAYS} days</h2>
      {isPending ? <Skeleton className="h-32" /> : !data?.length ? (
        <EmptyState title="Nothing due" />
      ) : (
        <ul className="grid gap-1.5 text-sm">
          {data.slice(0, LIMIT).map((i) => (
            <li key={`${i.type}-${i.id}`} className="flex items-center gap-2">
              <Badge>{humanize(i.type)}</Badge>
              <Link to={href(i)} className="min-w-0 flex-1 truncate hover:underline">{i.title}</Link>
              <time dateTime={i.date} className="text-xs text-muted-foreground">{formatDate(i.date)}</time>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
