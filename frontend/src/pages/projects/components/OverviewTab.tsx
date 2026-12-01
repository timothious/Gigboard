import { Card, ProgressBar } from '@/components'
import type { Project } from '@/lib'
import { ProjectForm } from './ProjectForm'

export function OverviewTab({ project }: { project: Project }) {
  const p = project.progress
  const variance = p.variance_percent
  return (
    <div className="grid gap-6">
      <Card className="grid gap-3">
        <ProgressBar percent={p.percent} label="Project progress" />
        <dl className="grid gap-3 text-sm sm:grid-cols-4">
          <div><dt className="text-muted-foreground">Tasks done</dt><dd className="font-medium tabular-nums">{p.tasks_completed} of {p.tasks_total}</dd></div>
          <div><dt className="text-muted-foreground">Estimated</dt><dd className="font-medium tabular-nums">{p.estimated_hours} h</dd></div>
          <div><dt className="text-muted-foreground">Tracked</dt><dd className="font-medium tabular-nums">{p.actual_hours} h</dd></div>
          <div>
            <dt className="text-muted-foreground">Variance</dt>
            <dd className="font-medium tabular-nums">{variance === null ? '—' : `${variance > 0 ? '+' : ''}${variance}%`}</dd>
          </div>
        </dl>
        <p className="text-xs text-muted-foreground">
          Progress is weighted by estimated hours when every task has an estimate, otherwise by task count.
        </p>
      </Card>
      <ProjectForm key={project.version} project={project} onSaved={() => undefined} />
    </div>
  )
}
