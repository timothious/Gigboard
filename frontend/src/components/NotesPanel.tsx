import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Pin, Trash2 } from 'lucide-react'
import { api, formatDate, humanize, type EntityPath, type Note } from '@/lib'
import { EmptyState, ErrorState } from './StateViews'
import { Button, Select, Skeleton, Textarea } from './ui'

const NOTE_TYPES = ['note', 'call', 'email', 'meeting', 'message']

function NoteItem({ note }: { note: Note }) {
  const [editing, setEditing] = useState(false)
  const [body, setBody] = useState(note.body)
  const patch = useMutation({
    mutationFn: (changes: Partial<Pick<Note, 'body' | 'is_pinned'>>) => api.patch(`/notes/${note.id}`, changes),
    onSuccess: () => setEditing(false),
  })
  const remove = useMutation({ mutationFn: () => api.delete(`/notes/${note.id}`), meta: { success: 'Note deleted' } })

  return (
    <li className="rounded-md border border-border bg-card p-3 text-sm">
      <div className="mb-1 flex items-center gap-2 text-xs text-muted-foreground">
        <span className="font-medium text-foreground">{humanize(note.note_type)}</span>
        <time dateTime={note.occurred_at}>{formatDate(note.occurred_at, true)}</time>
        {note.edit_count > 0 && <span>(edited {note.edit_count}×)</span>}
        <div className="ml-auto flex gap-1">
          <button
            type="button"
            aria-pressed={note.is_pinned}
            aria-label={note.is_pinned ? 'Unpin note' : 'Pin note'}
            onClick={() => patch.mutate({ is_pinned: !note.is_pinned })}
            className="rounded p-1 hover:bg-muted"
          >
            <Pin className={note.is_pinned ? 'size-4 fill-current' : 'size-4'} />
          </button>
          <button type="button" aria-label="Delete note" onClick={() => remove.mutate()} className="rounded p-1 hover:bg-muted">
            <Trash2 className="size-4" />
          </button>
        </div>
      </div>
      {editing ? (
        <div className="grid gap-2">
          <Textarea aria-label="Note text" value={body} onChange={(e) => setBody(e.target.value)} />
          <div className="flex gap-2">
            <Button size="sm" disabled={!body.trim() || patch.isPending} onClick={() => patch.mutate({ body })}>Save</Button>
            <Button size="sm" variant="secondary" onClick={() => { setEditing(false); setBody(note.body) }}>Cancel</Button>
          </div>
        </div>
      ) : (
        <p className="whitespace-pre-wrap">
          {note.body}{' '}
          <button type="button" className="text-xs text-primary hover:underline" onClick={() => setEditing(true)}>Edit</button>
        </p>
      )}
    </li>
  )
}

export function NotesPanel({ entity, id }: { entity: EntityPath; id: string }) {
  const [body, setBody] = useState('')
  const [type, setType] = useState('note')
  const notes = useQuery({ queryKey: ['notes', entity, id], queryFn: () => api.get<Note[]>(`/${entity}/${id}/notes`) })
  const add = useMutation({
    mutationFn: () => api.post(`/${entity}/${id}/notes`, { body, note_type: type }),
    onSuccess: () => setBody(''),
    meta: { success: 'Note added' },
  })

  return (
    <div className="grid gap-4">
      <form
        className="grid gap-2"
        onSubmit={(e) => { e.preventDefault(); add.mutate() }}
      >
        <Textarea aria-label="New note" placeholder="Write a note…" value={body} onChange={(e) => setBody(e.target.value)} />
        <div className="flex items-center gap-2">
          <Select aria-label="Note type" className="w-36" value={type} onChange={(e) => setType(e.target.value)}>
            {NOTE_TYPES.map((t) => <option key={t} value={t}>{humanize(t)}</option>)}
          </Select>
          <Button type="submit" disabled={!body.trim() || add.isPending}>Add note</Button>
        </div>
      </form>
      {notes.isPending && <Skeleton className="h-20" />}
      {notes.isError && <ErrorState message={notes.error.message} onRetry={() => void notes.refetch()} />}
      {notes.data && (notes.data.length ? <ul className="grid gap-2">{notes.data.map((n) => <NoteItem key={n.id} note={n} />)}</ul> : <EmptyState title="No notes yet" />)}
    </div>
  )
}

