import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, ServerCog, ShieldCheck, Users, X, Search } from 'lucide-react'
import { EmptyState, PageHeader, Panel, StatusPill } from '../components/UI'
import { api } from '../services/api'

export function Admin() {
  const qc = useQueryClient()
  const { data, isLoading, isError, error, refetch } = useQuery({ queryKey: ['admin'], queryFn: api.admin })
  const d: any = data
  const [search,setSearch]=useState('')
  const [selected,setSelected]=useState<any>(null)
  const [form, setForm] = useState({ name: '', email: '', password: '', role: 'USER' })
  const create = useMutation({ mutationFn: () => api.createUser(form), onSuccess: () => { setForm({ name: '', email: '', password: '', role: 'USER' }); qc.invalidateQueries({ queryKey: ['admin'] }) } })
  if (isError && !data) return <EmptyState title="Unable to load administration" copy={(error as Error).message} action={<button className="secondary-button" onClick={()=>refetch()}>Retry</button>}/>
  if (isLoading || !d) return <div className="page-loading">Loading administration…</div>

  const filteredUsers=d.users.filter((u:any)=>`${u.name} ${u.email} ${u.role}`.toLowerCase().includes(search.toLowerCase()))
  return <>
    <PageHeader eyebrow="Administration" title="Access and workspace health" copy="Manage user access and verify that the core operational services are available. Client business data remains in Operations." />

    <section className="admin-status-strip">
      <div><span>Users</span><strong>{d.metrics.users}</strong><small>{d.metrics.active_users} active</small></div>
      <div><span>Recovery plans</span><strong>{d.metrics.recovery_runs}</strong><small>recorded decisions</small></div>
      <div><span>Vehicles</span><strong>{d.metrics.vehicles}</strong><small>registered fleet</small></div>
      <div className="service-health"><span>Service overview</span><strong><i /> {d.system.status}</strong><small>workspace service configuration</small></div>
    </section>

    <Panel title="System services" eyebrow="Operational readiness" className="admin-service-panel"><div className="service-list">
      <div><span className="service-icon"><ShieldCheck size={18} /></span><span><strong>Delivery monitoring</strong><small>Prediction and watchlist service</small></span><span className="service-value">{d.system.prediction}</span><StatusPill tone="green">Ready</StatusPill></div>
      <div><span className="service-icon"><ServerCog size={18} /></span><span><strong>Recovery workflow</strong><small>Impact, allocation and approval service</small></span><span className="service-value">{d.system.recovery}</span><StatusPill tone="green">Ready</StatusPill></div>
      <div><span className="service-icon"><ServerCog size={18} /></span><span><strong>Dispatch workflow</strong><small>Assignment and route-planning service</small></span><span className="service-value">{d.system.dispatch}</span><StatusPill tone="green">Ready</StatusPill></div>
    </div></Panel>

    <Panel title="User directory" eyebrow="Workspace access" action={<span className="panel-count">{d.users.length} users</span>} className="admin-directory-panel"><label className="search-box market-search"><Search size={17}/><input aria-label="Search users" placeholder="Search name, email or role" value={search} onChange={e=>setSearch(e.target.value)}/></label>{filteredUsers.length ? <div className="admin-user-list">{filteredUsers.map((u: any) => <button className="admin-directory-row" key={u.id} onClick={()=>setSelected(u)}><span className="avatar">{u.name.split(' ').map((x: string) => x[0]).slice(0, 2).join('')}</span><span><strong>{u.name}</strong><small>{u.email}</small></span><StatusPill tone={u.role === 'ADMIN' ? 'blue' : 'gray'}>{u.role === 'ADMIN' ? 'Administrator' : 'Operations'}</StatusPill><StatusPill tone={u.is_active ? 'green' : 'red'}>{u.is_active ? 'Active' : 'Disabled'}</StatusPill></button>)}</div> : <EmptyState icon={<Users size={22} />} title="No users found" copy="Create the first workspace user below." />}</Panel>

    {selected && <div className="detail-drawer-backdrop" onMouseDown={()=>setSelected(null)}><aside className="detail-drawer" role="dialog" aria-modal="true" aria-label="Account details" onMouseDown={e=>e.stopPropagation()}><div className="drawer-head"><div><span className="drawer-kicker">Account details</span><h2>{selected.name}</h2><p>{selected.email}</p></div><button className="icon-button" aria-label="Close account details" onClick={()=>setSelected(null)}><X size={19}/></button></div><dl className="drawer-definition-list"><div><dt>Role</dt><dd>{selected.role}</dd></div><div><dt>Status</dt><dd>{selected.is_active?'Active':'Disabled'}</dd></div></dl><p>{selected.role==='ADMIN'?'Administration and operations access':'Operations workspace access'}</p></aside></div>}
    <Panel title="Create user" eyebrow="Grant workspace access" className="admin-create-panel"><form className="admin-form market-admin-form" onSubmit={e => { e.preventDefault(); create.mutate() }}>
      <label>Full name<input value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} required minLength={2} /></label>
      <label>Email<input type="email" value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} required /></label>
      <label>Temporary password<input type="password" value={form.password} onChange={e => setForm({ ...form, password: e.target.value })} minLength={8} required /></label>
      <label>Role<select value={form.role} onChange={e => setForm({ ...form, role: e.target.value })}><option value="USER">Operations user</option><option value="ADMIN">Administrator</option></select></label>
      {create.error && <div className="form-error span-all">{(create.error as Error).message}</div>}
      <div className="span-all form-end"><span>Use Administrator only for users who need access and system controls.</span><button className="primary-button" disabled={create.isPending}><Plus size={16} /> {create.isPending ? 'Creating…' : 'Create user'}</button></div>
    </form></Panel>
  </>
}
