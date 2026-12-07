import type { ReactNode } from 'react'

/** Small line icons (24 × 24, stroke = currentColor). */
function Icon({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <svg
      className={className ? `icon ${className}` : 'icon'}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  )
}

type Props = { className?: string }

export const DumbbellIcon = ({ className }: Props) => (
  <Icon className={className}>
    <path d="M6.5 7v10M17.5 7v10M3.5 9.5v5M20.5 9.5v5M6.5 12h11" />
  </Icon>
)

export const UsersIcon = ({ className }: Props) => (
  <Icon className={className}>
    <circle cx="9" cy="8" r="3.2" />
    <path d="M3.5 19c.8-3 3-4.6 5.5-4.6s4.7 1.6 5.5 4.6" />
    <circle cx="16.8" cy="9" r="2.4" />
    <path d="M16.4 14.5c2 .2 3.5 1.6 4.2 4" />
  </Icon>
)

export const TrophyIcon = ({ className }: Props) => (
  <Icon className={className}>
    <path d="M8 4h8v5a4 4 0 0 1-8 0V4z" />
    <path d="M8 6H5.5a2.5 2.5 0 0 0 2.6 3M16 6h2.5a2.5 2.5 0 0 1-2.6 3" />
    <path d="M12 13v4M9 20h6M10 17h4" />
  </Icon>
)

export const UserIcon = ({ className }: Props) => (
  <Icon className={className}>
    <circle cx="12" cy="8" r="3.8" />
    <path d="M4.5 20c1.4-3.8 4.3-5.6 7.5-5.6s6.1 1.8 7.5 5.6" />
  </Icon>
)

export const CheckCircleIcon = ({ className }: Props) => (
  <Icon className={className}>
    <circle cx="12" cy="12" r="9" />
    <path d="M8.2 12.4l2.6 2.6 5-5.2" />
  </Icon>
)

export const BarChartIcon = ({ className }: Props) => (
  <Icon className={className}>
    <path d="M6 20v-7M12 20V5M18 20v-10" strokeWidth={3.2} />
  </Icon>
)

export const ClockIcon = ({ className }: Props) => (
  <Icon className={className}>
    <circle cx="12" cy="12" r="9" />
    <path d="M12 7.2V12l3.2 2" />
  </Icon>
)

export const PlusIcon = ({ className }: Props) => (
  <Icon className={className}>
    <path d="M12 5v14M5 12h14" />
  </Icon>
)

export const LogOutIcon = ({ className }: Props) => (
  <Icon className={className}>
    <path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l4-4-4-4M14 12H4" />
  </Icon>
)
