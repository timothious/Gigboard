import { useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm, useWatch } from 'react-hook-form'
import { Badge, Button, Dialog, EmptyState, ErrorState, Field, Input, Select, Skeleton, Textarea } from '@/components'
import { applyApiErrors, formatDate, formatMoney, humanize, toMoney, useCurrencies, type ProposalDetail } from '@/lib'
import { useAddEvent, useEvents } from '../api'
import { eventSchema, type EventValues } from '../schema'

function EventForm({ proposal, onDone }: { proposal: ProposalDetail; onDone: () => void }) {
  const currencies = useCurrencies().data ?? []
  const add = useAddEvent(proposal.id)
  const { register, handleSubmit, setError, control, formState: { errors, isSubmitting } } = useForm<EventValues>({
    resolver: zodResolver(eventSchema),
    defaultValues: { event_type: 'interview', occurred_at: '', channel: '', amount: '', currency: proposal.currency, notes: '' },
  })
  const type = useWatch({ control, name: 'event_type' })
  const onSubmit = handleSubmit(async (v) => {
    try {
      await add.mutateAsync({
        event_type: v.event_type,
        occurred_at: v.occurred_at ? new Date(v.occurred_at).toISOString() : undefined,
        notes: v.notes || null,
        amount: v.event_type === 'negotiation' ? toMoney(v.amount, v.currency) : null,
        details: v.event_type === 'interview' && v.channel ? { channel: v.channel } : undefined,
      })
      onDone()
    } catch (e) {
      applyApiErrors(e, setError)
    }
  })
  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Type">
          <Select {...register('event_type')}>
            {['interview', 'negotiation', 'message', 'note'].map((t) => <option key={t} value={t}>{humanize(t)}</option>)}
          </Select>
        </Field>
        <Field label="When" hint="Leave empty for now."><Input type="datetime-local" {...register('occurred_at')} /></Field>
        {type === 'interview' && <Field label="Channel"><Input placeholder="Zoom, phone, in person…" {...register('channel')} /></Field>}
        {type === 'negotiation' && (
          <>
            <Field label="Counter amount" error={errors.amount?.message}><Input inputMode="decimal" {...register('amount')} /></Field>
            <Field label="Currency">
              <Select {...register('currency')}>{currencies.filter((c) => c.is_enabled).map((c) => <option key={c.code} value={c.code}>{c.code}</option>)}</Select>
            </Field>
          </>
        )}
      </div>
      <Field label="Notes"><Textarea {...register('notes')} /></Field>
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onDone}>Cancel</Button>
        <Button type="submit" disabled={isSubmitting}>Record event</Button>
      </div>
    </form>
  )
}

export function EventsTab({ proposal }: { proposal: ProposalDetail }) {
  const [open, setOpen] = useState(false)
  const events = useEvents(proposal.id)
  return (
    <div className="grid gap-4">
      <div className="flex items-center gap-3">
        <Button disabled={proposal.status === 'draft'} onClick={() => setOpen(true)}>Record event</Button>
        {proposal.status === 'draft' && <span className="text-xs text-muted-foreground">Submit the proposal first.</span>}
      </div>
      {events.isPending && <Skeleton className="h-24" />}
      {events.isError && <ErrorState message={events.error.message} onRetry={() => void events.refetch()} />}
      {events.data && (events.data.length ? (
        <ol className="grid gap-2">
          {events.data.map((e) => (
            <li key={e.id} className="rounded-md border border-border bg-card p-3 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">
                  {e.event_type === 'status_change' ? `${humanize(e.from_status ?? 'created')} → ${humanize(e.to_status ?? '')}` : humanize(e.event_type)}
                </span>
                <Badge>{e.source}</Badge>
                {e.amount && e.currency && <span className="tabular-nums">{formatMoney({ amount: e.amount, currency: e.currency })}</span>}
                <time dateTime={e.occurred_at} className="ml-auto text-muted-foreground">{formatDate(e.occurred_at, true)}</time>
              </div>
              {e.details && Object.entries(e.details).map(([k, v]) => <p key={k} className="text-muted-foreground">{humanize(k)}: {String(v)}</p>)}
              {e.notes && <p className="mt-1 whitespace-pre-wrap">{e.notes}</p>}
            </li>
          ))}
        </ol>
      ) : <EmptyState title="No events yet" />)}
      <Dialog open={open} onClose={() => setOpen(false)} title="Record event">
        <EventForm proposal={proposal} onDone={() => setOpen(false)} />
      </Dialog>
    </div>
  )
}
