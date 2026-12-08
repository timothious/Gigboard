import { useEffect, useState } from 'react'
import { Link, Outlet } from 'react-router'
import { applyTheme, cn, configureFormat, useAutoLock, useSettings } from '@/lib'
import { CommandPalette } from './CommandPalette'
import { Logo } from './Logo'
import { Sidebar } from './Sidebar'
import { Topbar } from './Topbar'

export function AppShell() {
  const settings = useSettings()
  const [navOpen, setNavOpen] = useState(false)
  const [collapsed, setCollapsed] = useState(false)
  const [searchOpen, setSearchOpen] = useState(false)

  useAutoLock(settings?.auto_lock_minutes ?? 0)

  // Formatting must be configured before children render their dates.
  if (settings) configureFormat(settings)
  useEffect(() => {
    if (settings) applyTheme(settings.theme)
  }, [settings?.theme]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setSearchOpen(true)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <div className="flex min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:z-50 focus:bg-card focus:p-2">
        Skip to content
      </a>
      {navOpen && <div className="fixed inset-0 z-20 bg-black/40 lg:hidden" onClick={() => setNavOpen(false)} />}
      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-30 flex w-60 -translate-x-full flex-col border-r border-border bg-card transition-transform lg:static lg:translate-x-0',
          navOpen && 'translate-x-0',
          collapsed && 'lg:w-16',
        )}
      >
        <Link
          to="/"
          aria-label="Gigboard home"
          onClick={() => setNavOpen(false)}
          className={cn('flex h-14 items-center px-4', collapsed && 'lg:justify-center lg:px-0')}
        >
          <Logo compact={collapsed} />
        </Link>
        <Sidebar collapsed={collapsed} onNavigate={() => setNavOpen(false)} />
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar onMenu={() => setNavOpen(true)} onCollapse={() => setCollapsed((c) => !c)} onSearch={() => setSearchOpen(true)} />
        <main id="main" className="mx-auto w-full max-w-6xl flex-1 p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
      <CommandPalette open={searchOpen} onClose={() => setSearchOpen(false)} />
    </div>
  )
}
