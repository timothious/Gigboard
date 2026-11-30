import type { Settings } from './types'

/** Applies and remembers the theme; index.html reads the same key before first paint. */
export function applyTheme(theme: Settings['theme']) {
  localStorage.setItem('theme', theme)
  const dark = theme === 'dark' || (theme === 'system' && matchMedia('(prefers-color-scheme: dark)').matches)
  document.documentElement.classList.toggle('dark', dark)
}
