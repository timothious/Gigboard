import { useState } from 'react'
import { Button, Input, useCreateTask } from '@/components'

/** One-line capture of a personal task. */
export function QuickAdd() {
  const [title, setTitle] = useState('')
  const create = useCreateTask()
  return (
    <form
      className="flex gap-2"
      onSubmit={(e) => {
        e.preventDefault()
        create.mutate({ title: title.trim() }, { onSuccess: () => setTitle('') })
      }}
    >
      <Input aria-label="Quick add a task" placeholder="Add a task and press Enter…" value={title} onChange={(e) => setTitle(e.target.value)} />
      <Button type="submit" disabled={!title.trim() || create.isPending}>Add</Button>
    </form>
  )
}
