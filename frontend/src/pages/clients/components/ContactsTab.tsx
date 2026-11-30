import { useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Badge, Button, Checkbox, ConfirmButton, Dialog, EmptyState, Field, Input } from '@/components'
import { applyApiErrors, emptyToNull, type Contact } from '@/lib'
import { useDeleteContact, useSaveContact } from '../api'
import { contactSchema, type ContactValues } from '../schema'

function ContactForm({ clientId, contact, onDone }: { clientId: string; contact?: Contact; onDone: () => void }) {
  const save = useSaveContact(clientId, contact?.id)
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<ContactValues>({
    resolver: zodResolver(contactSchema),
    defaultValues: {
      full_name: contact?.full_name ?? '', role_title: contact?.role_title ?? '', email: contact?.email ?? '',
      phone: contact?.phone ?? '', linkedin_url: contact?.linkedin_url ?? '', is_primary: contact?.is_primary ?? false,
    },
  })
  const onSubmit = handleSubmit(async ({ full_name, is_primary, ...optional }) => {
    try {
      await save.mutateAsync({ full_name, is_primary, ...emptyToNull(optional) })
      onDone()
    } catch (e) {
      applyApiErrors(e, setError)
    }
  })
  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate>
      <Field label="Full name" error={errors.full_name?.message}><Input autoFocus {...register('full_name')} /></Field>
      <Field label="Role"><Input {...register('role_title')} /></Field>
      <Field label="Email" error={errors.email?.message}><Input type="email" {...register('email')} /></Field>
      <Field label="Phone"><Input type="tel" {...register('phone')} /></Field>
      <Field label="LinkedIn URL" error={errors.linkedin_url?.message}><Input type="url" {...register('linkedin_url')} /></Field>
      <Checkbox label="Primary contact" {...register('is_primary')} />
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onDone}>Cancel</Button>
        <Button type="submit" disabled={isSubmitting}>Save contact</Button>
      </div>
    </form>
  )
}

export function ContactsTab({ clientId, contacts }: { clientId: string; contacts: Contact[] }) {
  // undefined = closed, null = new contact, Contact = editing
  const [editing, setEditing] = useState<Contact | null | undefined>()
  const remove = useDeleteContact()
  return (
    <div className="grid gap-4">
      <div><Button onClick={() => setEditing(null)}>Add contact</Button></div>
      {contacts.length === 0 ? (
        <EmptyState title="No contacts yet">Add the people you work with at this client.</EmptyState>
      ) : (
        <ul className="grid gap-2">
          {contacts.map((c) => (
            <li key={c.id} className="flex flex-wrap items-center gap-3 rounded-md border border-border bg-card px-3 py-2 text-sm">
              <div className="min-w-0 flex-1">
                <p className="font-medium">{c.full_name} {c.is_primary && <Badge tone="blue">Primary</Badge>}</p>
                <p className="text-muted-foreground">{[c.role_title, c.email, c.phone].filter(Boolean).join(' · ') || 'No details'}</p>
              </div>
              <Button size="sm" variant="secondary" onClick={() => setEditing(c)}>Edit</Button>
              <ConfirmButton danger title="Remove contact" message={`Remove ${c.full_name} from this client?`} confirmLabel="Remove" onConfirm={() => remove.mutateAsync(c.id)}>
                Remove
              </ConfirmButton>
            </li>
          ))}
        </ul>
      )}
      <Dialog open={editing !== undefined} onClose={() => setEditing(undefined)} title={editing ? 'Edit contact' : 'Add contact'}>
        <ContactForm clientId={clientId} contact={editing ?? undefined} onDone={() => setEditing(undefined)} />
      </Dialog>
    </div>
  )
}
