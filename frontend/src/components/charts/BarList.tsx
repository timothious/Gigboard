export interface BarListItem {
  key: string
  label: string
  /** 0 to 1, the length of the bar. */
  share: number
  display: string
}

/** Ranked horizontal bars: names stay readable and every value is printed. */
export const BarList = ({ items }: { items: BarListItem[] }) => (
  <ul className="grid gap-2">
    {items.map((i) => (
      <li key={i.key} className="grid grid-cols-[minmax(0,10rem)_1fr_auto] items-center gap-3 text-sm">
        <span className="truncate" title={i.label}>{i.label}</span>
        <div className="h-2 overflow-hidden rounded-full bg-muted" aria-hidden>
          <div className="h-full rounded-full bg-primary" style={{ width: `${Math.round(i.share * 100)}%` }} />
        </div>
        <span className="text-right tabular-nums">{i.display}</span>
      </li>
    ))}
  </ul>
)
