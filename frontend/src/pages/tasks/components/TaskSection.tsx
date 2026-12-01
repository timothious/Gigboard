import { TaskList, useTasks } from '@/components'
import type { Task } from '@/lib'

interface Props {
  title: string
  section: string
  filters: Record<string, string | undefined>
  onOpen: (task: Task) => void
}

export function TaskSection({ title, section, filters, onOpen }: Props) {
  const tasks = useTasks({ ...filters, section, page_size: 50 })
  const count = tasks.data?.total
  return (
    <section aria-label={title} className="grid gap-2">
      <h2 className="font-semibold">
        {title} {count !== undefined && <span className="text-sm font-normal text-muted-foreground">({count})</span>}
      </h2>
      <TaskList tasks={tasks.data?.items} loading={tasks.isPending} error={tasks.error} empty={`Nothing in "${title}".`} onOpen={onOpen} />
    </section>
  )
}
