import { z } from 'zod'
import { optionalAmount, optionalUrl, text } from '@/lib'

export const proposalSchema = z
  .object({
    platform_id: z.string().min(1, 'Choose a platform.'),
    client_id: z.string(),
    service_category_id: z.string(),
    job_title: text(300).min(1, 'Enter the job title.'),
    job_description: z.string(),
    job_url: optionalUrl,
    external_id: text(200),
    pricing_type: z.enum(['fixed', 'hourly']),
    amount: optionalAmount,
    currency: z.string().min(1, 'Choose a currency.'),
    hourly_rate: optionalAmount,
    connects_used: z.union([z.literal(''), z.string().regex(/^\d{1,5}$/, 'Enter a whole number.')]),
    cover_letter: z.string(),
    status: z.enum(['draft', 'submitted']),
  })
  .refine((v) => v.pricing_type !== 'hourly' || v.hourly_rate, { path: ['hourly_rate'], message: 'Enter the hourly rate.' })

export type ProposalValues = z.infer<typeof proposalSchema>

export const versionSchema = z.object({
  cover_letter: z.string().trim().min(1, 'Write the cover letter.'),
  change_note: z.string(),
  amount: optionalAmount,
  currency: z.string(),
})
export type VersionValues = z.infer<typeof versionSchema>

export const eventSchema = z.object({
  event_type: z.enum(['interview', 'negotiation', 'message', 'note']),
  occurred_at: z.string(),
  channel: z.string(),
  amount: optionalAmount,
  currency: z.string(),
  notes: z.string(),
})
export type EventValues = z.infer<typeof eventSchema>
