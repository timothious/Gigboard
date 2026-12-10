import type { ButtonHTMLAttributes } from 'react'
import { cn } from '@/lib'

const variants = {
  primary: 'bg-primary text-primary-foreground hover:brightness-90 dark:hover:brightness-110',
  secondary: 'border border-input bg-card hover:bg-muted',
  ghost: 'hover:bg-muted',
  danger: 'bg-danger text-danger-foreground hover:brightness-90 dark:hover:brightness-110',
}

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: keyof typeof variants
  size?: 'sm' | 'md'
}

export function Button({ variant = 'primary', size = 'md', className, type = 'button', ...props }: Props) {
  return (
    <button
      type={type}
      className={cn(
        'inline-flex items-center justify-center gap-2 rounded-md font-medium whitespace-nowrap disabled:pointer-events-none disabled:opacity-50',
        size === 'sm' ? 'h-8 px-3 text-sm' : 'h-9 px-4 text-sm',
        variants[variant],
        className,
      )}
      {...props}
    />
  )
}
