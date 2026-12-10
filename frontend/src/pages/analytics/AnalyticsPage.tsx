import { Button, CurrencyPicker, Field, Input, PageHeader } from '@/components'
import { useListParams } from '@/lib'
import {
  BreakdownPanel, CategoriesPanel, HoursPanel, ProjectValuesPanel, RetentionPanel, RevenuePerHourPanel, RevenueSeriesPanel,
  TaskRatesPanel,
} from './components'

export function AnalyticsPage() {
  const { params, set } = useListParams()
  const period = { from: params.from, to: params.to, currency: params.currency }
  return (
    <>
      <PageHeader title="Analytics" description="Revenue, delivery and yield. Revenue charts show the last 12 months unless you pick a range." />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Field label="From"><Input type="date" value={params.from ?? ''} onChange={(e) => set({ from: e.target.value })} /></Field>
        <Field label="To"><Input type="date" value={params.to ?? ''} onChange={(e) => set({ to: e.target.value })} /></Field>
        <Field label="Currency"><CurrencyPicker value={params.currency} onChange={(currency) => set({ currency })} /></Field>
        {(params.from || params.to) && <Button variant="secondary" onClick={() => set({ from: undefined, to: undefined })}>Clear range</Button>}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="lg:col-span-2"><RevenueSeriesPanel period={period} /></div>
        <BreakdownPanel period={period} by="platform" />
        <BreakdownPanel period={period} by="client" />
        <RevenuePerHourPanel period={period} />
        <CategoriesPanel period={period} />
        <ProjectValuesPanel period={period} />
        <TaskRatesPanel period={period} />
        <RetentionPanel />
        <HoursPanel />
      </div>
    </>
  )
}
