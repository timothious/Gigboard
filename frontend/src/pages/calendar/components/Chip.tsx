import { Link } from 'react-router'
import { Badge, type Tone } from '@/components'
import { formatTime, humanize, type CalendarItem } from '@/lib'
import { canReschedule } from '../api'

const TYPE_TONE: Record<string, Tone> = { task: 'blue', milestone: 'purple', project: 'green', follow_up: 'amber', interview: 'red', invoice: 'neutral', reminder: 'amber' }
const CLASS = 'flex flex-wrap items-start gap-1 rounded px-1 py-0.5 text-left text-xs hover:bg-muted'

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

interface Props {
  item: CalendarItem
  onOpenReminder: (id: string) => void
  onDragStart: (item: CalendarItem) => void
  onDragEnd: () => void
}

/** One calendar entry. Items with their own date can be dragged to another day. */
export function Chip({ item, onOpenReminder, onDragStart, onDragEnd }: Props) {
  const drag = canReschedule(item)
  const body = (
    <>
      <Badge tone={TYPE_TONE[item.type]}>{humanize(item.type)}</Badge>
      {item.starts_at && item.type === 'reminder' && <span className="tabular-nums">{formatTime(item.starts_at)}</span>}
      <span className="min-w-0 break-words">{item.title}</span>
    </>
  )
  const handlers = { draggable: drag, onDragStart: () => onDragStart(item), onDragEnd }
  return item.type === 'reminder' ? (
    <button type="button" className={`${CLASS} w-full`} onClick={() => onOpenReminder(item.id)} {...handlers}>{body}</button>
  ) : (
    <Link to={link(item)} className={CLASS} {...handlers}>{body}</Link>
  )
}
