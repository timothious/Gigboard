import { z } from 'zod'
import { optionalEmail, optionalUrl, TIME_ZONES, text } from '@/lib'

export const clientSchema = z.object({
  name: text(160).min(1, 'Enter a name.'),
  company: text(160),
  country: z.union([z.literal(''), z.string().regex(/^[A-Z]{2}$/, 'Use a 2-letter country code, e.g. US.')]),
  timezone: z.string().refine((v) => !v || TIME_ZONES.includes(v), 'Choose a valid timezone.'),
  website: optionalUrl,
  acquisition_platform_id: z.string(),
  acquisition_note: z.string(),
  default_currency: z.string(),
  status: z.enum(['active', 'inactive']),
})
export type ClientValues = z.infer<typeof clientSchema>

export const contactSchema = z.object({
  full_name: text(160).min(1, 'Enter a name.'),
  role_title: text(120),
  email: optionalEmail,
  phone: text(40),
  linkedin_url: optionalUrl,
  is_primary: z.boolean(),
})
export type ContactValues = z.infer<typeof contactSchema>
