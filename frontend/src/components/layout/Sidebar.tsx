import { NavLink } from 'react-router'
import { Activity, CalendarDays, FileText, FolderKanban, ListTodo, Settings, Target, Users, type LucideIcon } from 'lucide-react'
import { cn } from '@/lib'

const GROUPS: { label: string; items: { to: string; label: string; icon: LucideIcon }[] }[] = [
  {
    label: 'Workspace',
    items: [
      { to: '/my-tasks', label: 'My Tasks', icon: ListTodo },
      { to: '/calendar', label: 'Calendar', icon: CalendarDays },
      { to: '/activity', label: 'Activity', icon: Activity },
    ],
  },
  {
    label: 'Business',
    items: [
      { to: '/leads', label: 'Leads', icon: Target },
      { to: '/clients', label: 'Clients', icon: Users },
      { to: '/proposals', label: 'Proposals', icon: FileText },
      { to: '/projects', label: 'Projects', icon: FolderKanban },
    ],
  },
  { label: 'System', items: [{ to: '/settings', label: 'Settings', icon: Settings }] },
]

interface Props {
  collapsed: boolean
  onNavigate: () => void
}

export function Sidebar({ collapsed, onNavigate }: Props) {
  return (
    <nav aria-label="Main" className="flex-1 overflow-y-auto p-3">
      {GROUPS.map((g) => (
        <div key={g.label} className="mb-4">
          <p className={cn('mb-1 px-2 text-xs font-semibold tracking-wide text-muted-foreground uppercase', collapsed && 'lg:sr-only')}>
            {g.label}
          </p>
          <ul className="grid gap-0.5">
            {g.items.map(({ to, label, icon: Icon }) => (
              <li key={to}>
                <NavLink
                  to={to}
                  onClick={onNavigate}
                  title={collapsed ? label : undefined}
                  className={({ isActive }) =>
                    cn(
                      'flex items-center gap-3 rounded-md px-2 py-2 text-sm font-medium hover:bg-muted',
                      isActive && 'bg-muted text-primary',
                    )
                  }
                >
                  <Icon className="size-4 shrink-0" aria-hidden />
                  <span className={cn(collapsed && 'lg:sr-only')}>{label}</span>
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  )
}
