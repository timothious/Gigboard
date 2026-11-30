import { useEffect, useState } from 'react'
import { Search } from 'lucide-react'
import { useDebounced } from '@/lib'
import { Input } from './ui'

interface Props {
  value: string
  onChange: (value: string) => void
  label: string
}

/** Text filter that updates its owner (usually a URL param) after the user pauses typing. */
export function SearchInput({ value, onChange, label }: Props) {
  const [text, setText] = useState(value)
  const debounced = useDebounced(text)
  useEffect(() => {
    if (debounced !== value) onChange(debounced)
  }, [debounced]) // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="relative w-full sm:w-64">
      <Search className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground" aria-hidden />
      <Input type="search" className="pl-8" aria-label={label} placeholder={label} value={text} onChange={(e) => setText(e.target.value)} />
    </div>
  )
}
