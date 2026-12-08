import { Card, EmptyState, ErrorState, Field, Input, PageHeader, Skeleton, Tabs } from '@/components'
import { todayInTimeZone, useListParams } from '@/lib'
import { useReport, useReports } from './api'

const download = (key: string, from: string, to: string, format: 'csv' | 'pdf') => (
  <a
    className="inline-flex h-9 items-center rounded-md border border-border px-3 text-sm font-medium hover:bg-muted"
    href={`/api/v1/reports/${key}?from=${from}&to=${to}&format=${format}`}
  >
    Export {format.toUpperCase()}
  </a>
)

export function ReportsPage() {
  const { params, set } = useListParams()
  const today = todayInTimeZone()
  const from = params.from ?? `${today.slice(0, 4)}-01-01`
  const to = params.to ?? today
  const reports = useReports()
  const key = params.report ?? reports.data?.[0]?.key ?? ''
  const report = useReport(key, from, to)
  const info = reports.data?.find((r) => r.key === key)

  return (
    <>
      <PageHeader title="Reports" description="Predefined tables for a date range, ready to export." />
      {reports.isError && <ErrorState message={reports.error.message} onRetry={() => void reports.refetch()} />}
      {reports.data && (
        <>
          <Tabs tabs={reports.data.map((r) => ({ id: r.key, label: r.title }))} value={key} panels={false} onChange={(report) => set({ report })} />
          <div className="my-4 flex flex-wrap items-end gap-3">
            <Field label="From"><Input type="date" value={from} max={to} onChange={(e) => set({ from: e.target.value })} /></Field>
            <Field label="To"><Input type="date" value={to} min={from} onChange={(e) => set({ to: e.target.value })} /></Field>
            <div className="ml-auto flex gap-2">{download(key, from, to, 'csv')}{download(key, from, to, 'pdf')}</div>
          </div>
          {info && <p className="mb-3 text-sm text-muted-foreground">{info.description}</p>}
          {report.isPending && <Skeleton className="h-48" />}
          {report.isError && <ErrorState message={report.error.message} onRetry={() => void report.refetch()} />}
          {report.data &&
            (report.data.rows.length === 0 ? (
              <EmptyState title="No rows in this period" />
            ) : (
              <Card className="overflow-x-auto p-0">
                <table className="w-full text-sm">
                  <caption className="sr-only">{report.data.title}</caption>
                  <thead className="bg-muted text-left text-muted-foreground">
                    <tr>{report.data.columns.map((c) => <th key={c} scope="col" className="px-3 py-2 font-medium">{c}</th>)}</tr>
                  </thead>
                  <tbody>
                    {report.data.rows.map((row, i) => (
                      <tr key={i} className="border-t border-border">{row.map((cell, j) => <td key={j} className="px-3 py-2">{cell}</td>)}</tr>
                    ))}
                  </tbody>
                </table>
              </Card>
            ))}
        </>
      )}
    </>
  )
}
