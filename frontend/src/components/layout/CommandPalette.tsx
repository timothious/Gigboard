import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { api, cn, humanize, useDebounced, type SearchHit } from '@/lib'
import { Dialog, Input } from '../ui'

const ROUTES: Record<string, string> = { lead: '/leads', client: '/clients', proposal: '/proposals', project: '/projects', invoice: '/invoices' }
/** Tasks have no page of their own: My Tasks opens the task in a dialog. */
const hitPath = (hit: SearchHit) => (hit.type === 'task' ? `/my-tasks?task=${hit.id}` : `${ROUTES[hit.type]}/${hit.id}`)

function Palette({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate()
  const [text, setText] = useState('')
  const [active, setActive] = useState(0)
  const q = useDebounced(text.trim())
  const { data: hits = [], isFetching } = useQuery({
    queryKey: ['search', q],
    queryFn: () => api.get<SearchHit[]>('/search', { q, limit: 8 }),
    enabled: q.length > 0,
  })
  const go = (hit: SearchHit) => {
    void navigate(hitPath(hit))
    onClose()
  }

  return (
    <div
      onKeyDown={(e) => {
        if (e.key === 'ArrowDown') setActive((i) => Math.min(i + 1, hits.length - 1))
        else if (e.key === 'ArrowUp') setActive((i) => Math.max(i - 1, 0))
        else if (e.key === 'Enter' && hits[active]) go(hits[active])
        else return
        e.preventDefault()
      }}
    >
      <Input
        autoFocus
        role="combobox"
        aria-expanded={hits.length > 0}
        aria-controls="search-results"
        aria-activedescendant={hits[active] ? `hit-${hits[active].id}` : undefined}
        aria-label="Search leads, clients, proposals, projects, invoices and tasks"
        placeholder="Search leads, clients, proposals, projects, invoices, tasks…"
        value={text}
        onChange={(e) => { setText(e.target.value); setActive(0) }}
      />
      <ul id="search-results" role="listbox" className="mt-2 grid gap-0.5">
        {hits.map((h, i) => (
          <li
            key={h.id}
            id={`hit-${h.id}`}
            role="option"
            aria-selected={i === active}
            onClick={() => go(h)}
            className={cn('flex cursor-pointer items-center gap-3 rounded-md px-3 py-2 text-sm', i === active && 'bg-muted')}
          >
            <span className="w-16 text-xs text-muted-foreground">{humanize(h.type)}</span>
            <span className="flex-1 truncate">{h.title}</span>
            {h.subtitle && <span className="truncate text-xs text-muted-foreground">{humanize(h.subtitle)}</span>}
          </li>
        ))}
      </ul>
      {q && !isFetching && hits.length === 0 && <p className="mt-2 text-sm text-muted-foreground">No matches.</p>}
    </div>
  )
}

export const CommandPalette = ({ open, onClose }: { open: boolean; onClose: () => void }) => (
  <Dialog open={open} onClose={onClose} title="Search">
    <Palette onClose={onClose} />
  </Dialog>
)
