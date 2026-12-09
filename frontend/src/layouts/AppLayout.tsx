import '../reference-workspaces.css'
import { useQuery } from '@tanstack/react-query'
import {
  Bell,
  CheckCircle2,
  ChevronDown,
  CircleAlert,
  Command,
  Database,
  LayoutDashboard,
  LogOut,
  Menu,
  PackageCheck,
  Route,
  Search,
  ShieldCheck,
  Sparkles,
  Truck,
  Workflow,
  X,
} from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { Logo } from '../components/Logo'
import { useAuth } from '../context/AuthContext'
import { api } from '../services/api'

const userNav = [
  { to: '/dashboard', label: 'Dashboard', helper: 'Operational pulse', icon: LayoutDashboard },
  { to: '/operations', label: 'Operations', helper: 'Orders and data', icon: Workflow },
  { to: '/recovery?view=impact', label: 'Impact analysis', helper: 'Material exposure', icon: CircleAlert },
  { to: '/recovery', label: 'Recovery planning', helper: 'Impact and approval', icon: Sparkles },
  { to: '/logistics', label: 'Logistics', helper: 'Dispatch and routes', icon: Route },
]

const pageContext: Record<string, { label: string; helper: string }> = {
  '/dashboard': { label: 'Overview', helper: 'Operational pulse' },
  '/operations': { label: 'Operations', helper: 'Orders and operational data' },
  '/recovery': { label: 'Recovery planning', helper: 'Impact, allocation and approval' },
  '/logistics': { label: 'Logistics', helper: 'Vehicle assignment and routing' },
  '/admin': { label: 'Administration', helper: 'Workspace access and health' },
}

export function AppLayout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [profileOpen, setProfileOpen] = useState(false)
  const [actionsOpen, setActionsOpen] = useState(false)
  const [commandOpen, setCommandOpen] = useState(false)
  const [commandQuery, setCommandQuery] = useState('')
  const profileRef = useRef<HTMLDivElement>(null)
  const actionRef = useRef<HTMLDivElement>(null)

  const { data: dashboard } = useQuery({
    queryKey: ['dashboard-shell'],
    queryFn: api.dashboard,
    refetchInterval: 30_000,
    staleTime: 15_000,
  })

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setCommandOpen(true)
      }
      if (event.key === 'Escape') {
        setCommandOpen(false)
        setProfileOpen(false)
        setActionsOpen(false)
        setSidebarOpen(false)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  useEffect(() => {
    setProfileOpen(false)
    setActionsOpen(false)
    setSidebarOpen(false)
    window.scrollTo({ top: 0, behavior: 'instant' as ScrollBehavior })
  }, [location.pathname])

  useEffect(() => {
    const onPointer = (event: MouseEvent) => {
      const target = event.target as Node
      if (profileOpen && profileRef.current && !profileRef.current.contains(target)) setProfileOpen(false)
      if (actionsOpen && actionRef.current && !actionRef.current.contains(target)) setActionsOpen(false)
    }
    document.addEventListener('mousedown', onPointer)
    return () => document.removeEventListener('mousedown', onPointer)
  }, [profileOpen, actionsOpen])

  async function handleLogout() {
    await logout()
    navigate('/login')
  }

  const d: any = dashboard || { metrics: {} }
  const actions = useMemo(() => [
    {
      label: 'Review delivery exceptions',
      helper: 'Orders expected to exceed the recovery threshold',
      count: Number(d.metrics?.active_disruptions || 0),
      to: '/operations?view=watchlist',
      icon: CircleAlert,
      tone: 'amber',
    },
    {
      label: 'Decide recovery plans',
      helper: 'Plans waiting for planner approval',
      count: Number(d.metrics?.pending_recovery_approvals || 0),
      to: '/recovery',
      icon: PackageCheck,
      tone: 'blue',
    },
    {
      label: 'Plan ready shipments',
      helper: 'Shipments available for vehicle assignment',
      count: Number(d.metrics?.ready_shipments || 0),
      to: '/logistics',
      icon: Truck,
      tone: 'green',
    },
  ], [d.metrics?.active_disruptions, d.metrics?.pending_recovery_approvals, d.metrics?.ready_shipments])

  const actionCount = actions.reduce((sum, item) => sum + item.count, 0)
  const isDataView = location.pathname === '/operations' && new URLSearchParams(location.search).get('view') === 'data'
  const isImpactView = location.pathname === '/recovery' && new URLSearchParams(location.search).get('view') === 'impact'
  const context = isImpactView ? {label:'Impact analysis',helper:'Material exposure'} : isDataView ? {label:'Data management',helper:'Operational datasets'} : pageContext[location.pathname] || pageContext['/dashboard']
  const commands = [
    ...userNav.map(item => ({ label: `Go to ${item.label}`, helper: item.helper, to: item.to, icon: item.icon })),
    { label: 'Open Data Management', helper: 'Upload and maintain operational datasets', to: '/operations?view=data', icon: Database },
    ...(user?.role === 'ADMIN' ? [{ label: 'Open Administration', helper: 'Manage user access and workspace health', to: '/admin', icon: ShieldCheck }] : []),
  ].filter(item => `${item.label} ${item.helper}`.toLowerCase().includes(commandQuery.toLowerCase()))

  return <div className={`app-shell ${location.pathname === "/admin" ? "nex-v3" : "reference-shell"}`} data-ui-release="reference-v4">
    <aside className={`app-sidebar ${sidebarOpen ? 'mobile-open' : ''}`}>
      <div className="sidebar-brand-row">
        <Logo />
        <button className="icon-button sidebar-close-mobile" onClick={() => setSidebarOpen(false)} aria-label="Close navigation"><X size={18} /></button>
      </div>
      <div className="sidebar-workspace-label">Operations</div>
      <nav className="sidebar-nav" aria-label="Primary navigation">
        {userNav.map(({ to, label, helper, icon: Icon }) => <NavLink key={to} to={to} className={({ isActive }) => `sidebar-link ${isActive && !(to === '/operations' && isDataView) && !(to === '/recovery' && isImpactView) && !(to === '/recovery?view=impact' && !isImpactView) ? 'active' : ''}`}>
          <span className="sidebar-link-icon"><Icon size={18} /></span>
          <span><strong>{label}</strong><small>{helper}</small></span>
        </NavLink>)}
        <NavLink to="/operations?view=data" className={`sidebar-link ${isDataView ? 'active' : ''}`}><span className="sidebar-link-icon"><Database size={18}/></span><span><strong>Data management</strong><small>Imports and customers</small></span></NavLink>
      </nav>
      {user?.role === 'ADMIN' && <div className="sidebar-admin-block">
        <div className="sidebar-workspace-label">Administration</div>
        <NavLink to="/admin" className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}>
          <span className="sidebar-link-icon"><ShieldCheck size={18} /></span><span><strong>Administration</strong><small>Access and system status</small></span>
        </NavLink>
      </div>}
      <div className="sidebar-footer-note"><span className="workspace-mark"><Workflow size={18}/></span><div><strong>Operations workspace</strong><small>NexChain control tower</small></div></div>
    </aside>

    {sidebarOpen && <button className="sidebar-scrim" aria-label="Close navigation" onClick={() => setSidebarOpen(false)} />}

    <main className="app-main">
      <header className="app-toolbar">
        <div className="toolbar-left">
          <button className="icon-button mobile-menu-button" onClick={() => setSidebarOpen(true)} aria-label="Open navigation"><Menu size={20} /></button>
          <div className="toolbar-context"><strong>{context.label}</strong><span>{context.helper}</span></div>
        </div>
        <div className="toolbar-actions">
          <button className="command-trigger" onClick={() => setCommandOpen(true)} aria-label="Open command palette"><Search size={16} /><span>Search or jump to…</span><kbd><Command size={12} />K</kbd></button>
          <div className="toolbar-popover-anchor" ref={actionRef}>
            <button className={`icon-button ${actionsOpen ? 'active' : ''}`} onClick={() => { setActionsOpen(v => !v); setProfileOpen(false) }} aria-label="Open action center" aria-expanded={actionsOpen}>
              <Bell size={18} />{actionCount > 0 && <span className="toolbar-badge">{actionCount > 99 ? '99+' : actionCount}</span>}
            </button>
            {actionsOpen && <div className="toolbar-popover action-popover">
              <div className="popover-title"><div><strong>Action center</strong><span>{actionCount ? `${actionCount} items across your workflow` : 'Everything is clear'}</span></div>{actionCount === 0 && <CheckCircle2 size={20} />}</div>
              <div className="action-list">{actions.map(({ label, helper, count, to, icon: Icon, tone }) => <button key={label} onClick={() => { navigate(to); setActionsOpen(false) }}>
                <span className={`action-icon ${tone}`}><Icon size={17} /></span><span><strong>{label}</strong><small>{helper}</small></span><b>{count}</b>
              </button>)}</div>
              <button className="popover-link" onClick={() => { navigate('/dashboard'); setActionsOpen(false) }}>View operational overview</button>
            </div>}
          </div>
          <div className="toolbar-popover-anchor profile-anchor" ref={profileRef}>
            <button aria-label="Open user menu" className={`profile-trigger ${profileOpen ? 'active' : ''}`} onClick={() => { setProfileOpen(v => !v); setActionsOpen(false) }} aria-expanded={profileOpen}>
              <span className="avatar">{user?.name?.split(' ').map(x => x[0]).slice(0, 2).join('')}</span>
              <span className="profile-copy"><strong>{user?.name}</strong><small>{user?.role === 'ADMIN' ? 'Administrator' : 'Operations planner'}</small></span>
              <ChevronDown size={15} />
            </button>
            {profileOpen && <div className="toolbar-popover profile-popover">
              <div className="profile-card"><span className="avatar large">{user?.name?.split(' ').map(x => x[0]).slice(0, 2).join('')}</span><div><strong>{user?.name}</strong><span>{user?.email}</span></div></div>
              <div className="profile-access-row"><ShieldCheck size={15} /><span>{user?.role === 'ADMIN' ? 'Administrator access' : 'Operations access'}</span></div>
              <button className="signout-row" onClick={handleLogout}><LogOut size={16} /><span><strong>Sign out</strong><small>End this workspace session</small></span></button>
            </div>}
          </div>
        </div>
      </header>
      <div className="app-content"><Outlet /></div>
    </main>

    {commandOpen && <div className="command-backdrop" role="presentation" onMouseDown={() => setCommandOpen(false)}>
      <div className="command-dialog" role="dialog" aria-modal="true" aria-label="Command palette" onMouseDown={e => e.stopPropagation()}>
        <div className="command-search"><Search size={19} /><input autoFocus value={commandQuery} onChange={e => setCommandQuery(e.target.value)} placeholder="Search pages and actions" /><kbd>Esc</kbd></div>
        <div className="command-results">
          <span className="command-section-label">Navigate</span>
          {commands.length ? commands.map(({ label, helper, to, icon: Icon }) => <button key={`${label}-${to}`} onClick={() => { navigate(to); setCommandOpen(false); setCommandQuery('') }}><span><Icon size={17} /></span><div><strong>{label}</strong><small>{helper}</small></div></button>) : <div className="command-empty">No matching page or action.</div>}
        </div>
      </div>
    </div>}
  </div>
}
