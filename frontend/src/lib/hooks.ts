import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'

export function useDebounced<T>(value: T, delay = 300) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(id)
  }, [value, delay])
  return debounced
}

/** List filters, sorting and paging live in the URL so links and the back button work. */
export function useListParams() {
  const [search, setSearch] = useSearchParams()
  const params = Object.fromEntries(search)
  const set = useCallback(
    (patch: Record<string, string | undefined>) =>
      setSearch((prev) => {
        const next = new URLSearchParams(prev)
        Object.entries(patch).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)))
        if (!('page' in patch)) next.delete('page') // any filter change returns to page 1
        return next
      }),
    [setSearch],
  )
  return { params, set, page: Number(params.page ?? 1) }
}
