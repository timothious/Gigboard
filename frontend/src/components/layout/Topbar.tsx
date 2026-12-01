import { LogOut, Menu, PanelLeft, Search } from 'lucide-react'
import { useLogout, useMe } from '@/lib'
import { TimerWidget } from '../time'
import { Button } from '../ui'
import { ThemeToggle } from './ThemeToggle'

interface Props {
  onMenu: () => void
  onCollapse: () => void
  onSearch: () => void
}

export function Topbar({ onMenu, onCollapse, onSearch }: Props) {
  const me = useMe().data
  const logout = useLogout()
  const isMac = navigator.userAgent.includes('Mac')
  return (
    <header className="flex h-14 items-center gap-2 border-b border-border bg-card px-4">
      <Button variant="ghost" size="sm" className="lg:hidden" onClick={onMenu} aria-label="Open navigation">
        <Menu className="size-4" />
      </Button>
      <Button variant="ghost" size="sm" className="hidden lg:inline-flex" onClick={onCollapse} aria-label="Collapse or expand sidebar">
        <PanelLeft className="size-4" />
      </Button>
      <Button variant="secondary" size="sm" className="w-56 justify-start text-muted-foreground" onClick={onSearch}>
        <Search className="size-4" aria-hidden />
        <span className="flex-1 text-left">Search…</span>
        <kbd className="text-xs">{isMac ? '⌘' : 'Ctrl'} K</kbd>
      </Button>
      <div className="ml-auto flex items-center gap-2">
        <TimerWidget />
        <ThemeToggle />
        <span className="hidden text-sm sm:inline">{me?.user.display_name}</span>
        <Button variant="ghost" size="sm" onClick={() => logout.mutate()} aria-label="Sign out">
          <LogOut className="size-4" />
        </Button>
      </div>
    </header>
  )
}
