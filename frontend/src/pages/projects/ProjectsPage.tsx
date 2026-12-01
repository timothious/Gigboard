import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { Button, Checkbox, DataTable, Dialog, PageHeader, Pagination, ProgressBar, SearchInput, Select, StatusBadge, type Column } from '@/components'
import { formatDate, formatMoney, humanize, useClientOptions, useListParams, type Project } from '@/lib'
import { PROJECT_STATUSES, useProjects } from './api'
import { ProjectForm } from './components'

export function ProjectsPage() {
  const navigate = useNavigate()
  const { params, set, page } = useListParams()
  const [creating, setCreating] = useState(false)
  const projects = useProjects({ ...params, page_size: 25 })
  const clients = new Map(useClientOptions().data?.map((c) => [c.id, c.name]))

  const columns: Column<Project>[] = [
    {
      key: 'name', header: 'Project', sortKey: 'name',
      cell: (p) => (
        <Link to={`/projects/${p.id}`} className="font-medium hover:underline">
          {p.name}{p.archived_at && <span className="ml-2 text-xs font-normal text-muted-foreground">(archived)</span>}
        </Link>
      ),
    },
    { key: 'client', header: 'Client', cell: (p) => clients.get(p.client_id) ?? '—' },
    { key: 'status', header: 'Status', sortKey: 'status', cell: (p) => <StatusBadge status={p.status} /> },
    { key: 'progress', header: 'Progress', cell: (p) => <ProgressBar percent={p.progress.percent} label={`Progress of ${p.name}`} /> },
    { key: 'deadline', header: 'Deadline', sortKey: 'deadline', cell: (p) => formatDate(p.deadline) },
    { key: 'budget', header: 'Budget', align: 'right', cell: (p) => formatMoney(p.budget) },
  ]

  return (
    <>
      <PageHeader title="Projects" description="Work in progress, from planning to completion." actions={<Button onClick={() => setCreating(true)}>New project</Button>} />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <SearchInput label="Search projects" value={params.q ?? ''} onChange={(q) => set({ q })} />
        <Select aria-label="Filter by status" className="w-44" value={params.status ?? ''} onChange={(e) => set({ status: e.target.value })}>
          <option value="">All statuses</option>
          {PROJECT_STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
        </Select>
        <Checkbox label="Show archived" checked={params.include_archived === 'true'} onChange={(e) => set({ include_archived: e.target.checked ? 'true' : undefined })} />
      </div>
      <DataTable
        caption="Projects" columns={columns} rows={projects.data?.items} rowKey={(p) => p.id}
        loading={projects.isPending} error={projects.error} onRetry={() => void projects.refetch()}
        sort={params.sort} onSort={(sort) => set({ sort })} onRowClick={(p) => void navigate(`/projects/${p.id}`)}
        empty="Create a project, or turn an accepted proposal into one."
      />
      {projects.data && <Pagination page={page} totalPages={projects.data.total_pages} total={projects.data.total} onPage={(p) => set({ page: String(p) })} />}
      <Dialog open={creating} onClose={() => setCreating(false)} title="New project" size="lg">
        <ProjectForm onCancel={() => setCreating(false)} onSaved={(p) => void navigate(`/projects/${p.id}`)} />
      </Dialog>
    </>
  )
}
