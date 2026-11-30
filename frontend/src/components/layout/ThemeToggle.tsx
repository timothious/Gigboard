import { useMutation } from '@tanstack/react-query'
import { Moon, Sun } from 'lucide-react'
import { api, applyTheme, type Settings } from '@/lib'
import { Button } from '../ui'

export function ThemeToggle() {
  const save = useMutation({ mutationFn: (theme: Settings['theme']) => api.patch('/settings', { theme }) })
  const toggle = () => {
    const next = document.documentElement.classList.contains('dark') ? 'light' : 'dark'
    applyTheme(next)
    save.mutate(next)
  }
  return (
    <Button variant="ghost" size="sm" onClick={toggle} aria-label="Toggle light and dark theme">
      <Sun className="hidden size-4 dark:block" />
      <Moon className="size-4 dark:hidden" />
    </Button>
  )
}
