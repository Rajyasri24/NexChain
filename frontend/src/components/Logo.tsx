export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="brand-lockup">
      <div className="brand-mark" aria-hidden="true">
        <span className="brand-wing wing-a" />
        <span className="brand-wing wing-b" />
      </div>
      {!compact && <div><strong>NexChain</strong><small>Recovery OS</small></div>}
    </div>
  )
}
