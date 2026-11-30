import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Badge, Button, ConfirmButton, EmptyState, ErrorState, Input, Select, Skeleton } from '@/components'
import { api, humanize } from '@/lib'

interface Row {
  id: string
  name: string
  code?: string
  is_active?: boolean
  is_system?: boolean
}

interface FieldConfig {
  name: string
  label: string
  options?: string[]
  type?: string
}

interface Props {
  title: string
  path: string
  fields: FieldConfig[]
  /** Platforms and categories are deactivated, never deleted while in use (BR-21). */
  toggleActive?: boolean
}

export function ReferenceList({ title, path, fields, toggleActive }: Props) {
  const [values, setValues] = useState<Record<string, string>>({})
  const rows = useQuery({ queryKey: [path.slice(1)], queryFn: () => api.get<Row[]>(path) })
  const add = useMutation({
    mutationFn: () => api.post(path, Object.fromEntries(Object.entries(values).filter(([, v]) => v))),
    onSuccess: () => setValues({}),
    meta: { success: `${title} added` },
  })
  const patch = useMutation({ mutationFn: (v: { id: string; is_active: boolean }) => api.patch(`${path}/${v.id}`, { is_active: v.is_active }) })
  const remove = useMutation({ mutationFn: (id: string) => api.delete(`${path}/${id}`), meta: { success: `${title} deleted` } })
  const ready = fields.every((f) => f.name === 'color' || values[f.name])

  return (
    <section aria-label={title} className="grid content-start gap-3">
      <h2 className="font-semibold">{title}</h2>
      <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); add.mutate() }}>
        {fields.map((f) =>
          f.options ? (
            <Select key={f.name} aria-label={f.label} className="w-36" value={values[f.name] ?? ''} onChange={(e) => setValues({ ...values, [f.name]: e.target.value })}>
              <option value="">{f.label}…</option>
              {f.options.map((o) => <option key={o} value={o}>{humanize(o)}</option>)}
            </Select>
          ) : (
            <Input key={f.name} aria-label={f.label} placeholder={f.label} type={f.type} className={f.type === 'color' ? 'w-14 p-1' : 'w-40'} value={values[f.name] ?? (f.type === 'color' ? '#2563eb' : '')} onChange={(e) => setValues({ ...values, [f.name]: e.target.value })} />
          ),
        )}
        <Button type="submit" disabled={!ready || add.isPending}>Add</Button>
      </form>
      {rows.isPending && <Skeleton className="h-24" />}
      {rows.isError && <ErrorState message={rows.error.message} onRetry={() => void rows.refetch()} />}
      {rows.data && (rows.data.length ? (
        <ul className="grid gap-1">
          {rows.data.map((r) => (
            <li key={r.id} className="flex items-center gap-3 rounded-md border border-border bg-card px-3 py-1.5 text-sm">
              <span className="flex-1">{r.name}{r.code && <span className="ml-2 text-xs text-muted-foreground">{r.code}</span>}</span>
              {r.is_system && <Badge>Built-in</Badge>}
              {toggleActive && <label className="flex items-center gap-1 text-xs"><input type="checkbox" className="accent-primary" checked={r.is_active} onChange={(e) => patch.mutate({ id: r.id, is_active: e.target.checked })} />Active</label>}
              {!r.is_system && <ConfirmButton danger title={`Delete ${r.name}`} message="Items that are in use cannot be deleted; deactivate them instead." confirmLabel="Delete" onConfirm={() => remove.mutateAsync(r.id)}>Delete</ConfirmButton>}
            </li>
          ))}
        </ul>
      ) : <EmptyState title="Nothing here yet" />)}
    </section>
  )
}
