import { useState } from 'react'
import { Link } from 'react-router'
import { Badge, Button, Card, Checkbox, Field, Input, Select, StatusBadge } from '@/components'
import { formatDate, formatPercent, humanize, useClientOptions, useProjectOptions, type ReviewItem } from '@/lib'
import { useAccept, useDismiss, useLinkableProposals } from '../api'

const TITLES: Record<string, string> = { lead: 'New lead', proposal: 'Proposal update', payment: 'Payment' }

function Summary({ item }: { item: ReviewItem }) {
  const d = item.proposed_data as Record<string, string | null>
  if (item.target_type === 'lead') return <>Create a lead &quot;{d.title}&quot;{d.external_url && <> from <a className="text-primary hover:underline" href={d.external_url} target="_blank" rel="noreferrer noopener">the job post</a></>}.</>
  if (item.target_type === 'payment') return <>Record a payment of {d.amount ? `${d.currency} ${d.amount}` : 'an unknown amount'} received {formatDate(d.received_date)}.</>
  return <>Move the proposal to <strong>{humanize(String(d.to_status))}</strong>.</>
}

export function ReviewCard({ item, selected, onSelect }: { item: ReviewItem; selected: boolean; onSelect: (on: boolean) => void }) {
  const pending = item.status === 'pending'
  const accept = useAccept()
  const dismiss = useDismiss()
  const [link, setLink] = useState(item.matched_entity_id ?? '')
  const [title, setTitle] = useState(String((item.proposed_data as { title?: string }).title ?? ''))
  const [projectId, setProjectId] = useState('')
  const [clientId, setClientId] = useState('')
  const proposals = useLinkableProposals(pending && item.target_type === 'proposal')
  const projects = useProjectOptions().data ?? []
  const clients = useClientOptions().data ?? []
  const candidateIds = new Set(item.match_candidates.map((c) => String(c.id)))
  const src = item.source

  const run = () =>
    accept.mutate({
      id: item.id, link_to_id: link || undefined,
      overrides: {
        ...(item.target_type === 'lead' ? { title } : {}),
        ...(projectId ? { project_id: projectId } : {}), ...(clientId ? { client_id: clientId } : {}),
      },
    })

  return (
    <Card role="article" aria-label={src?.subject ?? TITLES[item.target_type]} className="grid gap-3">
      <div className="flex flex-wrap items-center gap-2">
        {pending && <Checkbox label="" aria-label={`Select ${src?.subject ?? item.id}`} checked={selected} onChange={(e) => onSelect(e.target.checked)} />}
        <Badge tone="blue">{TITLES[item.target_type]}</Badge>
        <span className="text-xs text-muted-foreground">Confidence {formatPercent(item.confidence)}</span>
        {!pending && <StatusBadge status={item.status} />}
        {item.resulting_entity_id && item.target_type !== 'payment' && (
          <Link className="text-sm text-primary hover:underline" to={`/${item.target_type === 'lead' ? 'leads' : 'proposals'}/${item.resulting_entity_id}`}>Open</Link>
        )}
        <time className="ml-auto text-xs text-muted-foreground" dateTime={item.created_at}>{formatDate(item.created_at, true)}</time>
      </div>
      {src && (
        <div className="rounded-md bg-muted p-3 text-sm">
          <p className="font-medium break-words">{src.subject}</p>
          <p className="text-xs text-muted-foreground">{src.sender} · {formatDate(src.received_at, true)}</p>
          {src.snippet && <p className="mt-1 break-words text-muted-foreground">{src.snippet}</p>}
        </div>
      )}
      <p className="text-sm"><Summary item={item} /></p>
      {pending && (
        <div className="grid gap-3 sm:grid-cols-2">
          {item.target_type === 'lead' && <Field label="Lead title"><Input value={title} onChange={(e) => setTitle(e.target.value)} /></Field>}
          {item.target_type === 'proposal' && (
            <Field label="Which proposal?" hint={item.matched_entity_id ? 'Matched automatically.' : 'No certain match. Choose one.'}>
              <Select value={link} onChange={(e) => setLink(e.target.value)}>
                <option value="">Choose…</option>
                {item.match_candidates.map((c) => <option key={String(c.id)} value={String(c.id)}>{`${c.title} (${formatPercent(Number(c.score))}, ${c.reason})`}</option>)}
                {proposals.data?.items.filter((p) => !candidateIds.has(p.id)).map((p) => <option key={p.id} value={p.id}>{p.job_title}</option>)}
              </Select>
            </Field>
          )}
          {item.target_type === 'payment' && (
            <>
              <Field label="Project" hint="Or choose a client instead."><Select value={projectId} onChange={(e) => setProjectId(e.target.value)}><option value="">None</option>{projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select></Field>
              <Field label="Client" hint="Needed only when you pick no project."><Select value={clientId} onChange={(e) => setClientId(e.target.value)}><option value="">None</option>{clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select></Field>
            </>
          )}
        </div>
      )}
      {pending && (
        <div className="flex flex-wrap justify-end gap-2">
          <Button variant="ghost" disabled={dismiss.isPending} onClick={() => dismiss.mutate({ id: item.id, action: 'ignore' })}>Ignore</Button>
          <Button variant="secondary" disabled={dismiss.isPending} onClick={() => dismiss.mutate({ id: item.id, action: 'reject' })}>Reject</Button>
          <Button disabled={accept.isPending} onClick={run}>Accept</Button>
        </div>
      )}
    </Card>
  )
}
