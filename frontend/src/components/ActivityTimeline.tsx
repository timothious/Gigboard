import { useInfiniteQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { api, formatDate, humanize, type Activity, type ActivityPage } from '@/lib'
import { EmptyState, ErrorState } from './StateViews'
import { Badge, Button, Skeleton } from './ui'

const LINKS: Record<string, string> = { lead: '/leads', client: '/clients', proposal: '/proposals', project: '/projects', invoice: '/invoices' }
const show = (v: unknown) => {
  const text = v === null || v === undefined ? '—' : String(v)
  return text.length > 80 ? `${text.slice(0, 80)}…` : text
}

function Item({ a }: { a: Activity }) {
  const changes = Object.entries((a.changes ?? {}) as Record<string, { old: unknown; new: unknown }>)
  const href = LINKS[a.entity_type] && `${LINKS[a.entity_type]}/${a.entity_id}`
  return (
    <li className="rounded-md border border-border bg-card px-3 py-2 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        {href ? <Link to={href} className="font-medium hover:underline">{a.summary}</Link> : <span className="font-medium">{a.summary}</span>}
        {a.actor !== 'user' && <Badge>{humanize(a.actor)}</Badge>}
        <time dateTime={a.occurred_at} className="ml-auto text-xs text-muted-foreground">
          {formatDate(a.occurred_at, true)}
        </time>
      </div>
      {changes.length > 0 && (
        <details className="mt-1 text-xs text-muted-foreground">
          <summary className="cursor-pointer">{changes.length} {changes.length === 1 ? 'change' : 'changes'}</summary>
          <ul className="mt-1 grid gap-0.5">
            {changes.map(([field, c]) => (
              <li key={field}>
                <span className="font-medium text-foreground">{humanize(field)}:</span> {show(c.old)} → {show(c.new)}
              </li>
            ))}
          </ul>
        </details>
      )}
    </li>
  )
}

interface Props {
  /** An activities endpoint, e.g. /activities or /leads/{id}/activities. */
  path: string
  params?: Record<string, string | undefined>
}

export function ActivityTimeline({ path, params }: Props) {
  const q = useInfiniteQuery({
    queryKey: ['activities', path, params],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => api.get<ActivityPage>(path, { ...params, cursor: pageParam, limit: 25 }),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })

  if (q.isPending) return <Skeleton className="h-32" />
  if (q.isError) return <ErrorState message={q.error.message} onRetry={() => void q.refetch()} />
  const items = q.data.pages.flatMap((p) => p.items)
  if (!items.length) return <EmptyState title="No activity yet" />

  const days = Map.groupBy(items, (a) => formatDate(a.occurred_at))
  return (
    <div className="grid gap-4">
      {[...days].map(([day, list]) => (
        <section key={day} aria-label={day}>
          <h3 className="mb-2 text-xs font-semibold tracking-wide text-muted-foreground uppercase">{day}</h3>
          <ul className="grid gap-2">{list.map((a) => <Item key={a.id} a={a} />)}</ul>
        </section>
      ))}
      {q.hasNextPage && (
        <Button variant="secondary" className="justify-self-center" disabled={q.isFetchingNextPage} onClick={() => void q.fetchNextPage()}>
          Load more
        </Button>
      )}
    </div>
  )
}
