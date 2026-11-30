import { cloneElement, isValidElement, useId, type ReactElement, type ReactNode } from 'react'

interface Props {
  label: string
  error?: string
  hint?: string
  children: ReactNode
}

/** Label + control + inline message. The control gets the id, aria-invalid and aria-describedby. */
export function Field({ label, error, hint, children }: Props) {
  const id = useId()
  const messageId = `${id}-msg`
  const message = error ?? hint
  return (
    <div className="grid gap-1 text-sm">
      <label htmlFor={id} className="font-medium">
        {label}
      </label>
      {isValidElement(children)
        ? cloneElement(children as ReactElement<Record<string, unknown>>, {
            id,
            'aria-invalid': !!error,
            'aria-describedby': message ? messageId : undefined,
          })
        : children}
      {message && (
        <span id={messageId} role={error ? 'alert' : undefined} className={error ? 'text-xs text-danger' : 'text-xs text-muted-foreground'}>
          {message}
        </span>
      )}
    </div>
  )
}
