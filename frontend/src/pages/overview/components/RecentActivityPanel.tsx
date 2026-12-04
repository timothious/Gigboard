import { Link } from 'react-router'
import { Card, EmptyState, Skeleton } from '@/components'
import { formatDate } from '@/lib'
import { useRecentActivity } from '../api'

export function RecentActivityPanel() {
  const { data, isPending } = useRecentActivity()
  return (
    <Card className="grid content-start gap-3">
      <div className="flex items-center justify-between">
        <h2 className="font-semibold">Recent activity</h2>
        <Link to="/activity" className="text-sm text-primary hover:underline">See all</Link>
      </div>
      {isPending ? <Skeleton className="h-32" /> : !data?.length ? (
        <EmptyState title="No activity yet" />
      ) : (
        <ul className="grid gap-1.5 text-sm">
          {data.map((a) => (
            <li key={a.id} className="flex items-baseline gap-2">
              <span className="min-w-0 flex-1 truncate">{a.summary}</span>
              <time dateTime={a.occurred_at} className="text-xs text-muted-foreground">{formatDate(a.occurred_at, true)}</time>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
