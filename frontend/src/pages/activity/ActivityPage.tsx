import { ActivityTimeline, PageHeader, SearchInput, Select } from '@/components'
import { humanize, useListParams } from '@/lib'

const ENTITY_TYPES = ['lead', 'client', 'contact', 'proposal', 'project', 'milestone', 'task', 'time_entry', 'note', 'attachment', 'setting']

export function ActivityPage() {
  const { params, set } = useListParams()
  return (
    <>
      <PageHeader title="Activity" description="Everything that changed, newest first. History is never edited." />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <SearchInput label="Search activity" value={params.q ?? ''} onChange={(q) => set({ q })} />
        <Select aria-label="Filter by type" className="w-44" value={params.entity_type__in ?? ''} onChange={(e) => set({ entity_type__in: e.target.value })}>
          <option value="">All types</option>
          {ENTITY_TYPES.map((t) => <option key={t} value={t}>{humanize(t)}</option>)}
        </Select>
      </div>
      <ActivityTimeline path="/activities" params={{ q: params.q, entity_type__in: params.entity_type__in }} />
    </>
  )
}
