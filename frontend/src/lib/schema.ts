import { z } from 'zod'
import { AMOUNT_PATTERN } from './forms'

/** Keep in sync with MIN_PASSWORD_LENGTH in backend/app/core/security.py. */
export const MIN_PASSWORD_LENGTH = 8

/** Optional trimmed text field (empty string means "not set"). */
export const text = (max: number) => z.string().trim().max(max, `At most ${max} characters.`)
export const optionalEmail = z.union([z.literal(''), z.email('Enter a valid email address.')])
export const optionalAmount = z.union([z.literal(''), z.string().regex(AMOUNT_PATTERN, 'Use a number like 1500 or 1500.50.')])
export const optionalRate = z.union([z.literal(''), z.string().regex(/^\d{1,10}(\.\d{1,8})?$/, 'Use a number like 1.0850.')])
export const optionalUrl = z.union([z.literal(''), z.string().max(2000).regex(/^https?:\/\/\S+$/, 'Enter a full URL starting with http:// or https://.')])
