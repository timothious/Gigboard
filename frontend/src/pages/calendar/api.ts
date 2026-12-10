import { useMutation, useQuery } from '@tanstack/react-query'
import { api, type CalendarItem, type Reminder } from '@/lib'

export const useCalendarItems = (from: string, to: string) =>
  useQuery({ queryKey: ['calendar', from, to], queryFn: () => api.get<CalendarItem[]>('/calendar', { from, to }) })

/** Dragging an item to another day changes its own date through that record's normal update route (FR-155). */
const RESCHEDULE: Record<string, (item: CalendarItem, date: string) => Promise<unknown>> = {
  task: (i, date) => api.patch(`/tasks/${i.id}`, { due_date: date }),
  milestone: (i, date) => api.patch(`/milestones/${i.id}`, { due_date: date }),
  project: (i, date) => api.patch(`/projects/${i.id}`, { deadline: date }),
  follow_up: (i, date) => api.patch(`/leads/${i.id}`, { follow_up_date: date }),
  reminder: (i, date) => api.patch(`/reminders/${i.id}`, { remind_on: date }),
}

/** Invoices are locked once issued and interviews belong to a proposal, so neither moves by dragging. */
export const canReschedule = (item: CalendarItem) => item.type in RESCHEDULE

export const useReschedule = () =>
  useMutation({
    mutationFn: (v: { item: CalendarItem; date: string }) => RESCHEDULE[v.item.type](v.item, v.date),
    meta: { inline: true }, // the page shows the reason itself, e.g. a due date before the start date
  })

export const useReminder = (id?: string) =>
  useQuery({ queryKey: ['reminders', id], queryFn: () => api.get<Reminder>(`/reminders/${id}`), enabled: !!id })

export interface ReminderBody {
  title: string
  notes: string | null
  remind_on: string
  remind_time: string | null
}

export const useSaveReminder = (id?: string) =>
  useMutation({
    mutationFn: (body: ReminderBody) => (id ? api.patch<Reminder>(`/reminders/${id}`, { ...body, all_day: body.remind_time === null }) : api.post<Reminder>('/reminders', body)),
    meta: { inline: true, success: 'Reminder saved' },
  })

export const useCompleteReminder = () =>
  useMutation({
    mutationFn: (v: { id: string; done: boolean }) => api.patch<Reminder>(`/reminders/${v.id}`, { done: v.done }),
    meta: { success: 'Reminder updated' },
  })

export const useDeleteReminder = () =>
  useMutation({ mutationFn: (id: string) => api.delete(`/reminders/${id}`), meta: { success: 'Reminder deleted' } })
