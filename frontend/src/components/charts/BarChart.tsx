import { cn } from '@/lib'

export interface Series {
  name: string
  values: number[]
  /** The second series of a comparison is drawn muted so the two never rely on hue alone. */
  muted?: boolean
}

interface Props {
  label: string
  categories: string[]
  series: Series[]
  format: (n: number) => string
}

/** Thin rounded bars on a shared baseline, with hover titles and a table for screen readers. */
export function BarChart({ label, categories, series, format }: Props) {
  const max = Math.max(0, ...series.flatMap((s) => s.values))
  return (
    <figure aria-label={label} className="grid gap-2">
      <div className="flex h-44 items-end gap-2 border-b border-border" role="img" aria-label={label}>
        {categories.map((c, i) => (
          <div key={c} className="flex h-full min-w-0 flex-1 items-end justify-center gap-0.5">
            {series.map((s) => (
              <div
                key={s.name}
                title={`${c} · ${s.name}: ${format(s.values[i])}`}
                className={cn('w-full max-w-8 rounded-t-sm', s.muted ? 'bg-muted-foreground/40' : 'bg-primary')}
                style={{ height: `${max ? (s.values[i] / max) * 100 : 0}%`, minHeight: s.values[i] > 0 ? 3 : 0 }}
              />
            ))}
          </div>
        ))}
      </div>
      <div className="flex gap-2" aria-hidden>
        {categories.map((c) => (
          <span key={c} className="min-w-0 flex-1 truncate text-center text-xs text-muted-foreground">{c}</span>
        ))}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
        <span>Tallest bar: {format(max)}</span>
        {series.length > 1 && (
          <span className="flex gap-3">
            {series.map((s) => (
              <span key={s.name} className="inline-flex items-center gap-1">
                <span className={cn('size-2.5 rounded-sm', s.muted ? 'bg-muted-foreground/40' : 'bg-primary')} />
                {s.name}
              </span>
            ))}
          </span>
        )}
      </div>
      <table className="sr-only">
        <caption>{label}</caption>
        <thead>
          <tr><th>Category</th>{series.map((s) => <th key={s.name}>{s.name}</th>)}</tr>
        </thead>
        <tbody>
          {categories.map((c, i) => (
            <tr key={c}><th>{c}</th>{series.map((s) => <td key={s.name}>{format(s.values[i])}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </figure>
  )
}
