import { useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Badge, Button, Dialog, EmptyState, ErrorState, Field, Input, Select, Skeleton, Textarea } from '@/components'
import { applyApiErrors, formatDate, formatMoney, toMoney, useCurrencies, type ProposalDetail } from '@/lib'
import { useNewVersion, useVersions } from '../api'
import { versionSchema, type VersionValues } from '../schema'

function VersionForm({ proposal, currentLetter, onDone }: { proposal: ProposalDetail; currentLetter: string; onDone: () => void }) {
  const currencies = useCurrencies().data ?? []
  const save = useNewVersion(proposal.id)
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<VersionValues>({
    resolver: zodResolver(versionSchema),
    defaultValues: {
      cover_letter: currentLetter, change_note: '', currency: proposal.currency,
      amount: proposal.proposed_amount?.amount ?? '',
    },
  })
  const onSubmit = handleSubmit(async (v) => {
    try {
      await save.mutateAsync({ cover_letter: v.cover_letter, change_note: v.change_note || null, amount: toMoney(v.amount, v.currency) })
      onDone()
    } catch (e) {
      applyApiErrors(e, setError)
    }
  })
  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate>
      <Field label="Cover letter" error={errors.cover_letter?.message}><Textarea autoFocus className="min-h-48" {...register('cover_letter')} /></Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Amount" error={errors.amount?.message}><Input inputMode="decimal" {...register('amount')} /></Field>
        <Field label="Currency">
          <Select {...register('currency')}>{currencies.filter((c) => c.is_enabled).map((c) => <option key={c.code} value={c.code}>{c.code}</option>)}</Select>
        </Field>
      </div>
      <Field label="What changed?"><Input {...register('change_note')} /></Field>
      <p className="text-xs text-muted-foreground">Earlier versions are never edited; this saves a new one.</p>
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onDone}>Cancel</Button>
        <Button type="submit" disabled={isSubmitting}>Save version</Button>
      </div>
    </form>
  )
}

export function VersionsTab({ proposal }: { proposal: ProposalDetail }) {
  const [open, setOpen] = useState(false)
  const versions = useVersions(proposal.id)
  return (
    <div className="grid gap-4">
      <div><Button onClick={() => setOpen(true)}>New version</Button></div>
      {versions.isPending && <Skeleton className="h-24" />}
      {versions.isError && <ErrorState message={versions.error.message} onRetry={() => void versions.refetch()} />}
      {versions.data && (versions.data.length ? (
        <ul className="grid gap-2">
          {versions.data.map((v) => (
            <li key={v.id} className="rounded-md border border-border bg-card p-3 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">Version {v.version_no}</span>
                {v.version_no === proposal.current_version && <Badge tone="blue">Current</Badge>}
                {v.submitted && <Badge tone="green">Sent</Badge>}
                <span className="text-muted-foreground">{formatDate(v.created_at, true)}</span>
                {v.amount && v.currency && <span className="ml-auto tabular-nums">{formatMoney({ amount: v.amount, currency: v.currency })}</span>}
              </div>
              {v.change_note && <p className="mt-1 text-muted-foreground">{v.change_note}</p>}
              <details className="mt-2" open={v.version_no === proposal.current_version}>
                <summary className="cursor-pointer text-primary">Cover letter</summary>
                <p className="mt-2 whitespace-pre-wrap">{v.cover_letter}</p>
              </details>
            </li>
          ))}
        </ul>
      ) : <EmptyState title="No versions" />)}
      <Dialog open={open} onClose={() => setOpen(false)} title="New cover letter version" size="lg">
        <VersionForm proposal={proposal} currentLetter={proposal.current.cover_letter} onDone={() => setOpen(false)} />
      </Dialog>
    </div>
  )
}
