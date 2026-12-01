import { z } from 'zod'
import { optionalAmount, text } from '@/lib'

export const projectSchema = z
  .object({
    client_id: z.string().min(1, 'Choose a client.'),
    name: text(200).min(1, 'Enter a name.'),
    description: z.string(),
    pricing_model: z.enum(['fixed', 'hourly', 'retainer']),
    budget: optionalAmount,
    hourly_rate: optionalAmount,
    currency: z.string().min(1, 'Choose a currency.'),
    status: z.enum(['planned', 'active']),
    start_date: z.string(),
    deadline: z.string(),
    platform_id: z.string(),
    service_category_id: z.string(),
  })
  .refine((v) => !v.start_date || !v.deadline || v.deadline >= v.start_date, {
    path: ['deadline'],
    message: 'The deadline cannot be before the start date.',
  })

export type ProjectValues = z.infer<typeof projectSchema>

export const milestoneSchema = z.object({
  title: text(200).min(1, 'Enter a title.'),
  description: z.string(),
  due_date: z.string(),
  amount: optionalAmount,
})
export type MilestoneValues = z.infer<typeof milestoneSchema>
