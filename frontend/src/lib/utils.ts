import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export const cn = (...inputs: ClassValue[]) => twMerge(clsx(inputs))

export const humanize = (value: string) =>
  value.charAt(0).toUpperCase() + value.slice(1).replaceAll('_', ' ')
