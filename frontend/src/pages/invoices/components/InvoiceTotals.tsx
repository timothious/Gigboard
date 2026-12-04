import { formatAmount, type Invoice } from '@/lib'

export function InvoiceTotals({ invoice: i }: { invoice: Invoice }) {
  const rows: [string, string][] = [['Subtotal', formatAmount(i.subtotal, i.currency)]]
  if (Number(i.discount_amount)) rows.push(['Discount', `−${formatAmount(i.discount_amount, i.currency)}`])
  if (Number(i.tax_percent)) rows.push([`Tax (${Number(i.tax_percent)}%)`, formatAmount(i.tax_amount, i.currency)])
  return (
    <dl className="ml-auto grid w-full max-w-xs gap-1 text-sm">
      {rows.map(([k, v]) => (
        <div key={k} className="flex justify-between"><dt className="text-muted-foreground">{k}</dt><dd className="tabular-nums">{v}</dd></div>
      ))}
      <div className="flex justify-between border-t border-border pt-1 font-semibold">
        <dt>Total</dt><dd className="tabular-nums">{formatAmount(i.total, i.currency)}</dd>
      </div>
      {i.status !== 'draft' && i.status !== 'void' && (
        <div className="flex justify-between text-muted-foreground">
          <dt>Balance due</dt><dd className="tabular-nums">{formatAmount(i.balance, i.currency)}</dd>
        </div>
      )}
    </dl>
  )
}
