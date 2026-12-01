import { useId } from 'react'
import { cn } from '@/lib'

/** The Gigaboard mark: a tilted badge holding three board columns and a spark. */
export function LogoMark({ className }: { className?: string }) {
  const gradient = `logo-${useId().replace(/:/g, '')}`
  return (
    <svg viewBox="0 0 40 40" aria-hidden="true" className={cn('size-8', className)}>
      <defs>
        <linearGradient id={gradient} x1="4" y1="2" x2="36" y2="38" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#6366f1" />
          <stop offset="0.55" stopColor="#d946ef" />
          <stop offset="1" stopColor="#f59e0b" />
        </linearGradient>
      </defs>
      <g transform="rotate(-6 20 20)">
        <rect x="2" y="2" width="36" height="36" rx="11" fill={`url(#${gradient})`} />
        <rect x="9.5" y="18" width="5" height="13" rx="2.5" fill="#fff" />
        <rect x="17.5" y="11" width="5" height="20" rx="2.5" fill="#fff" />
        <rect x="25.5" y="15" width="5" height="16" rx="2.5" fill="#fff" fillOpacity="0.85" />
        <circle cx="29.5" cy="9" r="3" fill="#fde68a" />
      </g>
    </svg>
  )
}

interface Props {
  /** Show only the mark (collapsed sidebar, large screens). */
  compact?: boolean
  className?: string
}

export function Logo({ compact, className }: Props) {
  return (
    <span className={cn('group inline-flex items-center gap-2.5', className)}>
      <LogoMark className="shrink-0 transition-transform duration-300 group-hover:rotate-12 group-hover:scale-110" />
      <span
        className={cn(
          'bg-gradient-to-r from-indigo-600 to-fuchsia-600 bg-clip-text text-xl leading-none tracking-tight text-transparent dark:from-indigo-400 dark:to-fuchsia-400',
          compact && 'lg:sr-only',
        )}
      >
        <span className="font-black">gig</span>
        <span className="font-light">board</span>
      </span>
    </span>
  )
}
