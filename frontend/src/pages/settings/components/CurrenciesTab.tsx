import { useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { Button, Checkbox, DataTable, Field, Input, Pagination, Select, type Column } from '@/components'
import { applyApiErrors, formatDate, useCurrencies, type ExchangeRate } from '@/lib'
import { useAddRate, useExchangeRates, useToggleCurrency } from '../api'

const schema = z.object({
  from_currency: z.string().min(1, 'Choose a currency.'),
  to_currency: z.string().min(1, 'Choose a currency.'),
  rate: z.string().regex(/^\d{1,10}(\.\d{1,8})?$/, 'Enter a rate like 1.10.').refine((v) => +v > 0, 'Must be above zero.'),
  rate_date: z.string().min(1, 'Choose a date.'),
})
type Values = z.infer<typeof schema>

const columns: Column<ExchangeRate>[] = [
  { key: 'date', header: 'Date', cell: (r) => formatDate(r.rate_date) },
  { key: 'pair', header: 'Pair', cell: (r) => `${r.from_currency} → ${r.to_currency}` },
  { key: 'rate', header: 'Rate', align: 'right', cell: (r) => r.rate },
  { key: 'source', header: 'Source', cell: (r) => r.source },
]

export function CurrenciesTab() {
  const [page, setPage] = useState(1)
  const currencies = useCurrencies()
  const rates = useExchangeRates(page)
  const toggle = useToggleCurrency()
  const add = useAddRate()
  const enabled = currencies.data?.filter((c) => c.is_enabled) ?? []
  const { register, handleSubmit, setError, reset, formState: { errors, isSubmitting } } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { from_currency: '', to_currency: '', rate: '', rate_date: new Date().toISOString().slice(0, 10) },
  })
  const onSubmit = handleSubmit(async (v) => {
    try {
      await add.mutateAsync(v)
      reset({ ...v, rate: '' })
    } catch (e) {
      applyApiErrors(e, setError)
    }
  })

  return (
    <div className="grid gap-8">
      <section aria-labelledby="cur-h">
        <h2 id="cur-h" className="mb-2 font-semibold">Currencies in use</h2>
        <div className="flex flex-wrap gap-4">
          {currencies.data?.map((c) => (
            <Checkbox key={c.code} label={`${c.code} · ${c.name}`} checked={c.is_enabled} onChange={(e) => toggle.mutate({ code: c.code, is_enabled: e.target.checked })} />
          ))}
        </div>
      </section>
      <section aria-labelledby="fx-h" className="grid gap-3">
        <h2 id="fx-h" className="font-semibold">Exchange rates</h2>
        <p className="text-sm text-muted-foreground">Rates you enter are suggestions; each payment keeps the rate used when it was recorded.</p>
        <form onSubmit={onSubmit} className="grid items-start gap-3 sm:grid-cols-5" noValidate>
          <Field label="From" error={errors.from_currency?.message}>
            <Select {...register('from_currency')}><option value="">Choose…</option>{enabled.map((c) => <option key={c.code}>{c.code}</option>)}</Select>
          </Field>
          <Field label="To" error={errors.to_currency?.message}>
            <Select {...register('to_currency')}><option value="">Choose…</option>{enabled.map((c) => <option key={c.code}>{c.code}</option>)}</Select>
          </Field>
          <Field label="Rate" error={errors.rate?.message}><Input inputMode="decimal" {...register('rate')} /></Field>
          <Field label="Date" error={errors.rate_date?.message}><Input type="date" {...register('rate_date')} /></Field>
          <Button type="submit" className="sm:mt-6" disabled={isSubmitting}>Add rate</Button>
        </form>
        <DataTable caption="Exchange rates" columns={columns} rows={rates.data?.items} rowKey={(r) => r.id} loading={rates.isPending} error={rates.error} empty="No rates yet." />
        {rates.data && <Pagination page={page} totalPages={rates.data.total_pages} total={rates.data.total} onPage={setPage} />}
      </section>
    </div>
  )
}
