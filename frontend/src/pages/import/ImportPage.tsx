import { useState } from 'react'
import { Badge, Button, Card, EmptyState, Field, Input, PageHeader, Select } from '@/components'
import { humanize, type ImportReport } from '@/lib'
import { useImportFields, useRunImport } from './api'
import { csvHeaders, guessMapping } from './csv'

const ENTITIES = ['clients', 'leads', 'proposals', 'payments', 'expenses']

export function ImportPage() {
  const specs = useImportFields().data
  const [entity, setEntity] = useState('leads')
  const [file, setFile] = useState<File | null>(null)
  const [headers, setHeaders] = useState<string[]>([])
  const [chosen, setChosen] = useState<Record<string, string>>({}) // the owner's own picks over the guesses
  const [report, setReport] = useState<ImportReport | null>(null)
  const preview = useRunImport('preview')
  const commit = useRunImport('commit')

  const spec = specs?.[entity]
  const fields = spec ? [...spec.required, ...spec.optional] : []
  // Guessing happens at render time, so it also works when the field list arrives after the file.
  const mapping = { ...guessMapping(fields, headers), ...chosen }
  const missing = spec?.required.filter((f) => !mapping[f]) ?? []
  const clean = (m: Record<string, string>) => Object.fromEntries(Object.entries(m).filter(([, v]) => v))

  const choose = async (f: File | null) => {
    setFile(f)
    setReport(null)
    setChosen({})
    setHeaders(f ? csvHeaders(await f.text()) : [])
  }
  const run = (step: typeof preview) =>
    file && step.mutate({ entity, file, mapping: clean(mapping) }, { onSuccess: setReport, onError: () => setReport(null) })

  return (
    <>
      <PageHeader title="Import data" description="Bring in clients, leads, proposals, payments or expenses from a CSV file. Preview first: nothing is written until you import." />
      <div className="grid gap-4">
        <Card className="grid gap-4 sm:grid-cols-2">
          <Field label="What are you importing?">
            <Select value={entity} onChange={(e) => { setEntity(e.target.value); setChosen({}); setReport(null) }}>
              {ENTITIES.map((e) => <option key={e} value={e}>{humanize(e)}</option>)}
            </Select>
          </Field>
          <Field label="CSV file" hint="UTF-8, first row = column names. Up to 2,000 rows."><Input type="file" accept=".csv,text/csv" onChange={(e) => void choose(e.target.files?.[0] ?? null)} /></Field>
        </Card>
        {file && headers.length > 0 && spec && (
          <Card className="grid gap-3">
            <h2 className="font-semibold">Match your columns</h2>
            <div className="grid gap-3 sm:grid-cols-2">
              {fields.map((f) => (
                <Field key={f} label={`${humanize(f)}${spec.required.includes(f) ? ' *' : ''}`}>
                  <Select value={mapping[f] ?? ''} onChange={(e) => setChosen({ ...chosen, [f]: e.target.value })}>
                    <option value="">{spec.required.includes(f) ? 'Choose…' : 'Not in my file'}</option>
                    {headers.map((h) => <option key={h} value={h}>{h}</option>)}
                  </Select>
                </Field>
              ))}
            </div>
            {entity === 'leads' || entity === 'proposals' || entity === 'payments' ? (
              <p className="text-xs text-muted-foreground">Platform, client and project columns must hold names that already exist (a platform may be its code, such as upwork).</p>
            ) : null}
            <div className="flex flex-wrap justify-end gap-2">
              <Button variant="secondary" disabled={missing.length > 0 || preview.isPending} onClick={() => run(preview)}>Preview</Button>
              <Button disabled={!report || report.new === 0 || !report.dry_run || commit.isPending} onClick={() => run(commit)}>
                Import {report?.dry_run ? `${report.new} rows` : ''}
              </Button>
            </div>
            {missing.length > 0 && <p className="text-sm text-muted-foreground">Still to match: {missing.map(humanize).join(', ')}.</p>}
            {preview.error && <p role="alert" className="text-sm text-danger">{preview.error.message}</p>}
          </Card>
        )}
        {report && (
          <Card className="grid gap-3">
            <h2 className="font-semibold">{report.dry_run ? 'Preview' : 'Import finished'}</h2>
            <div className="flex flex-wrap gap-2">
              <Badge tone="green">{report.dry_run ? `${report.new} new` : `${report.created} created`}</Badge>
              <Badge>{report.duplicates} already there</Badge>
              <Badge tone={report.invalid ? 'red' : 'neutral'}>{report.invalid} with problems</Badge>
              {report.failed.length > 0 && <Badge tone="red">{report.failed.length} failed</Badge>}
            </div>
            {[...report.rows.filter((r) => r.status === 'error'), ...report.failed].length === 0 ? null : (
              <ul className="grid gap-1 text-sm">
                {report.rows.filter((r) => r.status === 'error').map((r) => (
                  <li key={`e${String(r.row)}`}>Row {String(r.row)}: {(r.errors as { field: string; message: string }[]).map((e) => `${e.field} ${e.message}`.trim()).join('; ')}</li>
                ))}
                {report.failed.map((r) => <li key={`f${String(r.row)}`}>Row {String(r.row)}: {(r.errors as { message: string }[])[0]?.message}</li>)}
              </ul>
            )}
          </Card>
        )}
        {!file && <EmptyState title="Choose a file to begin" />}
      </div>
    </>
  )
}
