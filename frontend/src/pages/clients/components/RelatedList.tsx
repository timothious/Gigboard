import { Link } from 'react-router'
import { EmptyState, ErrorState, Skeleton, StatusBadge } from '@/components'
import { formatDate } from '@/lib'

export interface RelatedItem {
  id: string
  to: string
  title: string
  status: string
  date?: string | null
}

interface Props {
  items?: RelatedItem[]
  loading: boolean
  error?: Error | null
  empty: string
}

export function RelatedList({ items, loading, error, empty }: Props) {
  if (loading) return <Skeleton className="h-20" />
  if (error) return <ErrorState message={error.message} />
  if (!items?.length) return <EmptyState title={empty} />
  return (
    <ul className="grid gap-2">
      {items.map((i) => (
        <li key={i.id} className="flex items-center gap-3 rounded-md border border-border bg-card px-3 py-2 text-sm">
          <Link to={i.to} className="min-w-0 flex-1 truncate font-medium hover:underline">{i.title}</Link>
          <StatusBadge status={i.status} />
          <span className="text-muted-foreground">{formatDate(i.date)}</span>
        </li>
      ))}
    </ul>
  )
}
