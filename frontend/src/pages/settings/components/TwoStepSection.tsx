import { useState } from 'react'
import { Badge, Button, Field, Input } from '@/components'
import { useMe, type TotpSetup } from '@/lib'
import { useDisableTotp, useEnableTotp, useStartTotp } from '../api'

export function TwoStepSection() {
  const enabled = useMe().data?.user.totp_enabled ?? false
  const start = useStartTotp()
  const enable = useEnableTotp()
  const disable = useDisableTotp()
  const [setup, setSetup] = useState<TotpSetup | null>(null)
  const [codes, setCodes] = useState<string[] | null>(null)
  const [code, setCode] = useState('')
  const [password, setPassword] = useState('')

  return (
    <section aria-labelledby="totp-h" className="grid max-w-xl gap-3">
      <h2 id="totp-h" className="flex items-center gap-2 font-semibold">Two-step sign-in {enabled ? <Badge tone="green">On</Badge> : <Badge>Off</Badge>}</h2>
      <p className="text-sm text-muted-foreground">After your password, sign-in asks for a 6-digit code from an authenticator app such as Google Authenticator, 1Password or Aegis.</p>
      {codes && (
        <div className="rounded-md border border-border bg-muted p-3 text-sm" role="status">
          <p className="font-medium">Save these backup codes somewhere safe. Each works once if you lose your phone. They are not shown again.</p>
          <ul className="mt-2 grid grid-cols-2 gap-1 font-mono sm:grid-cols-5">{codes.map((c) => <li key={c}>{c}</li>)}</ul>
          <Button variant="secondary" className="mt-2" onClick={() => setCodes(null)}>I saved them</Button>
        </div>
      )}
      {!enabled && !setup && <div><Button disabled={start.isPending} onClick={() => start.mutate(undefined, { onSuccess: setSetup })}>Set up two-step sign-in</Button></div>}
      {!enabled && setup && (
        <div className="grid gap-3 sm:grid-cols-[auto_1fr] sm:items-start">
          <div className="rounded-md bg-white p-2" role="img" aria-label="QR code for your authenticator app" dangerouslySetInnerHTML={{ __html: setup.qr_svg }} />
          <div className="grid gap-3 text-sm">
            <p>Scan the code with your app, or enter this key: <code className="break-all rounded bg-muted px-1">{setup.secret}</code></p>
            <Field label="Code from the app" error={enable.error?.message}><Input inputMode="numeric" autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} /></Field>
            <div className="flex gap-2">
              <Button disabled={code.length < 6 || enable.isPending} onClick={() => enable.mutate(code, { onSuccess: (r) => { setCodes(r.backup_codes); setSetup(null); setCode('') } })}>Turn on</Button>
              <Button variant="secondary" onClick={() => setSetup(null)}>Cancel</Button>
            </div>
          </div>
        </div>
      )}
      {enabled && (
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Password"><Input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
          <Field label="Code or backup code" error={disable.error?.message}><Input autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} /></Field>
          <div><Button variant="secondary" disabled={!password || code.length < 6 || disable.isPending} onClick={() => disable.mutate({ password, code }, { onSuccess: () => { setPassword(''); setCode('') } })}>Turn off</Button></div>
        </div>
      )}
    </section>
  )
}
