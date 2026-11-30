import { z } from 'zod'
import { optionalAmount, optionalEmail, optionalUrl, text } from '@/lib'

export const leadSchema = z
  .object({
    title: text(200).min(1, 'Enter a title.'),
    platform_id: z.string().min(1, 'Choose a platform.'),
    company: text(160),
    contact_name: text(160),
    contact_email: optionalEmail,
    contact_phone: text(40),
    description: z.string(),
    service_category_id: z.string(),
    amount: optionalAmount,
    currency: z.string(),
    follow_up_date: z.string(),
    external_id: text(200),
    external_url: optionalUrl,
    status: z.string(),
    lost_reason: z.string(),
  })
  .refine((v) => !v.amount || v.currency, { path: ['currency'], message: 'Choose a currency.' })

export type LeadValues = z.infer<typeof leadSchema>
