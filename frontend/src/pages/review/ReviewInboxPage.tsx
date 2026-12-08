import { useState } from 'react'
import { Button, EmptyState, ErrorState, PageHeader, Pagination, Skeleton, Tabs } from '@/components'
import { toast, useListParams } from '@/lib'
import { useBulk, useReviewItems } from './api'
import { ReviewCard } from './components'

const TABS = [
  { id: 'pending', label: 'To review' },
  { id: 'accepted', label: 'Accepted' },
  { id: 'rejected', label: 'Rejected' },
  { id: 'ignored', label: 'Ignored' },
]

export function ReviewInboxPage() {
  const { params, set, page } = useListParams()
  const status = params.status ?? 'pending'
  const [selected, setSelected] = useState<string[]>([])
  const items = useReviewItems({ status, page, page_size: 20 })
  const bulk = useBulk()

  const apply = (action: 'accept' | 'reject' | 'ignore') =>
    bulk.mutate({ ids: selected, action }, {
      onSuccess: (r) => {
        setSelected([])
        if (r.failed.length) toast.error(`${r.failed.length} could not be ${action}ed. Open them to choose a proposal or project.`)
        else toast.success(`${r.done} done`)
      },
    })

  return (
    <>
      <PageHeader title="Review inbox" description="Nothing here changes your leads, proposals or revenue until you accept it." />
      <Tabs tabs={TABS} value={status} panels={false} onChange={(s) => { setSelected([]); set({ status: s }) }} />
      <div className="mt-4 grid gap-3">
        {status === 'pending' && selected.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 rounded-md border border-border bg-card p-2 text-sm">
            <span>{selected.length} selected</span>
            <Button onClick={() => apply('accept')} disabled={bulk.isPending}>Accept</Button>
            <Button variant="secondary" onClick={() => apply('reject')} disabled={bulk.isPending}>Reject</Button>
            <Button variant="ghost" onClick={() => apply('ignore')} disabled={bulk.isPending}>Ignore</Button>
          </div>
        )}
        {items.isPending && <Skeleton className="h-40" />}
        {items.isError && <ErrorState message={items.error.message} onRetry={() => void items.refetch()} />}
        {items.data && items.data.items.length === 0 && (
          <EmptyState title={status === 'pending' ? 'Nothing to review' : 'Nothing here'}>
            {status === 'pending' && 'Connect Gmail under Integrations to see new Upwork and Fiverr emails here.'}
          </EmptyState>
        )}
        {items.data?.items.map((item) => (
          <ReviewCard
            key={item.id} item={item} selected={selected.includes(item.id)}
            onSelect={(on) => setSelected((s) => (on ? [...s, item.id] : s.filter((x) => x !== item.id)))}
          />
        ))}
        {items.data && <Pagination page={page} totalPages={items.data.total_pages} total={items.data.total} onPage={(p) => set({ page: String(p) })} />}
      </div>
    </>
  )
}
