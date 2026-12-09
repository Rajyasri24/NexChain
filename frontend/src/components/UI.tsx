import type { ReactNode } from 'react'

export function MetricCard({ label, value, meta, tone = 'neutral' }: { label: string; value: string | number; meta?: string; tone?: 'neutral' | 'blue' | 'green' | 'dark' | 'peach' | 'lavender' | 'mint' | 'sky' }) {
  return <article className={`metric-card tone-${tone}`}><div className="metric-label">{label}</div><div className="metric-value">{value}</div>{meta && <div className="metric-meta">{meta}</div>}</article>
}

export function Panel({ title, action, children, className = '', eyebrow }: { title: string; action?: ReactNode; children: ReactNode; className?: string; eyebrow?: string }) {
  return <section className={`panel ${className}`}><div className="panel-head"><div>{eyebrow && <span className="panel-eyebrow">{eyebrow}</span>}<h3>{title}</h3></div>{action}</div>{children}</section>
}

export function StatusPill({ children, tone = 'gray' }: { children: ReactNode; tone?: 'gray' | 'green' | 'orange' | 'blue' | 'red' }) {
  return <span className={`status-pill ${tone}`}>{children}</span>
}

export function PageHeader({ eyebrow, title, copy, action }: { eyebrow: string; title: string; copy: string; action?: ReactNode }) {
  return <header className="page-header"><div><span className="page-eyebrow">{eyebrow}</span><h1>{title}</h1><p>{copy}</p></div>{action && <div className="page-header-action">{action}</div>}</header>
}

export function EmptyState({ icon, title, copy, action }: { icon?: ReactNode; title: string; copy: string; action?: ReactNode }) {
  return <div className="empty-state">{icon && <span className="empty-state-icon">{icon}</span>}<strong>{title}</strong><span>{copy}</span>{action}</div>
}
