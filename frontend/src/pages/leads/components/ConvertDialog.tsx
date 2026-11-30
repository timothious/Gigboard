import { useState } from 'react'
import { useNavigate } from 'react-router'
import { Button, Checkbox, Dialog, Field, Input } from '@/components'
import type { Lead } from '@/lib'
import { useConvertLead } from '../api'

export function ConvertDialog({ lead }: { lead: Lead }) {
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [copyContact, setCopyContact] = useState(true)
  const convert = useConvertLead(lead.id)

  const submit = async () => {
    const result = await convert.mutateAsync({ client_name: name.trim() || undefined, copy_contact: copyContact })
    void navigate(`/clients/${result.client.id}`)
  }

  return (
    <>
      <Button onClick={() => setOpen(true)}>Convert to client</Button>
      <Dialog open={open} onClose={() => setOpen(false)} title="Convert to client">
        <div className="grid gap-4">
          <p className="text-sm text-muted-foreground">Creates a client from this lead and marks the lead as won. History is kept.</p>
          <Field label="Client name" hint="Defaults to the company, then the contact, then the lead title.">
            <Input value={name} placeholder={lead.company ?? lead.contact_name ?? lead.title} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Checkbox label="Copy the contact as the primary contact" checked={copyContact} onChange={(e) => setCopyContact(e.target.checked)} />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button disabled={convert.isPending} onClick={() => void submit().catch(() => undefined)}>Convert</Button>
          </div>
        </div>
      </Dialog>
    </>
  )
}
