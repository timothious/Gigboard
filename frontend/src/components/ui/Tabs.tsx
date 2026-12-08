import type { KeyboardEvent, ReactNode } from 'react'
import { cn } from '@/lib'

interface TabItem {
  id: string
  label: string
}

interface Props {
  tabs: TabItem[]
  value: string
  onChange: (id: string) => void
  /** False when the tabs filter one shared view instead of switching between TabPanels. */
  panels?: boolean
}

export function Tabs({ tabs, value, onChange, panels = true }: Props) {
  const move = (e: KeyboardEvent) => {
    const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
    if (!step) return
    const i = tabs.findIndex((t) => t.id === value)
    const next = tabs[(i + step + tabs.length) % tabs.length]
    onChange(next.id)
    document.getElementById(`tab-${next.id}`)?.focus()
  }
  return (
    <div role="tablist" onKeyDown={move} className="flex gap-1 overflow-x-auto border-b border-border">
      {tabs.map((t) => (
        <button
          key={t.id}
          id={`tab-${t.id}`}
          role="tab"
          type="button"
          aria-selected={value === t.id}
          aria-controls={panels ? `panel-${t.id}` : undefined}
          tabIndex={value === t.id ? 0 : -1}
          onClick={() => onChange(t.id)}
          className={cn(
            '-mb-px border-b-2 px-3 py-2 text-sm font-medium whitespace-nowrap',
            value === t.id
              ? 'border-primary text-primary'
              : 'border-transparent text-muted-foreground hover:text-foreground',
          )}
        >
          {t.label}
        </button>
      ))}
    </div>
  )
}

export const TabPanel = ({ id, value, children }: { id: string; value: string; children: ReactNode }) =>
  value === id ? (
    <div role="tabpanel" id={`panel-${id}`} aria-labelledby={`tab-${id}`} className="pt-4">
      {children}
    </div>
  ) : null
