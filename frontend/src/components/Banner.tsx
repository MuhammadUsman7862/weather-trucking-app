import type { ReactNode } from 'react'

type Tone = 'error' | 'warning' | 'info'

interface BannerProps {
  tone: Tone
  title: string
  children?: ReactNode
  actions?: ReactNode
  onDismiss?: () => void
}

const ICONS: Record<Tone, string> = { error: '!', warning: '!', info: 'i' }

/** Errors are announced at once (role=alert); warnings and notes politely. */
export function Banner({ tone, title, children, actions, onDismiss }: BannerProps) {
  return (
    <div className={`banner banner--${tone}`} role={tone === 'error' ? 'alert' : 'status'}>
      <span className="banner__icon" aria-hidden="true">
        {ICONS[tone]}
      </span>
      <div className="banner__body">
        <p className="banner__title">{title}</p>
        {children && <div className="banner__text">{children}</div>}
        {actions && <div className="banner__actions">{actions}</div>}
      </div>
      {onDismiss && (
        <button type="button" className="banner__close" onClick={onDismiss} aria-label="Dismiss">
          ×
        </button>
      )}
    </div>
  )
}
