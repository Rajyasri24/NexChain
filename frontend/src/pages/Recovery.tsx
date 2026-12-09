import { RefPanel, RefMetric, SegmentMeter, num } from '../components/ReferenceUI'
import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, Check, CheckCircle2, ChevronDown, CircleAlert, PackageCheck, PencilLine, Play, Sparkles, Truck, X } from 'lucide-react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { EmptyState, PageHeader, Panel, StatusPill } from '../components/UI'
import { api } from '../services/api'
import { formatDurationDays } from '../utils/time'
import { needsAction } from '../utils/operations'

export function Recovery() {
  const [params, setParams] = useSearchParams()
  const view = params.get("view") || "plan"
  const qc = useQueryClient()
  const navigate = useNavigate()
  const { data: disruptions = [], isLoading: disruptionsLoading, isError: disruptionsError, error: disruptionsFailure, refetch: reloadDisruptions } = useQuery({ queryKey: ['disruptions'], queryFn: async()=>await api.disruptions() as any[] })
  const actionable = disruptions.filter((d: any) => needsAction(d.predicted_delay_days))
  const disruptionId = Number(params.get('disruption') || actionable[0]?.id || disruptions[0]?.id || 0)
  const selectedDisruption = disruptions.find((d: any) => d.id === disruptionId)
  const { data: impact, isLoading: impactLoading, isError: impactError, error: impactFailure } = useQuery({ queryKey: ['impact', disruptionId], queryFn: () => api.impact(disruptionId), enabled: Boolean(disruptionId) })
  const { data: plans = [] } = useQuery({ queryKey: ['plans'], queryFn: api.plans }) as { data: any[] }
  const [result, setResult] = useState<any>(null)
  const [handoff, setHandoff] = useState<any>(null)
  const [adjustOpen, setAdjustOpen] = useState(false)
  const [customAllocations, setCustomAllocations] = useState<Record<number, number>>({})
  const affected: any[] = (impact as any)?.affected_orders || []

  useEffect(() => {
    setResult(null)
    setHandoff(null)
    setAdjustOpen(false)
  }, [disruptionId])

  const run = useMutation({
    mutationFn: () => api.runRecovery(disruptionId),
    onSuccess: (x: any) => {
      setResult(x)
      setHandoff(null)
      qc.invalidateQueries({ queryKey: ['plans'] })
      qc.invalidateQueries({ queryKey: ['dashboard-shell'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
    },
  })

  const custom = useMutation({
    mutationFn: () => api.createCustomPlan(disruptionId, affected.map(o => ({ production_order_id: o.id, allocated_quantity: Number(customAllocations[o.id] || 0) }))),
    onSuccess: (x: any) => {
      setResult({ requires_recovery: true, plans: [x] })
      setAdjustOpen(false)
      setHandoff(null)
      qc.invalidateQueries({ queryKey: ['plans'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      qc.invalidateQueries({ queryKey: ['dashboard-shell'] })
    },
  })

  const approve = useMutation({
    mutationFn: (id: number) => api.approvePlan(id),
    onSuccess: (x: any) => {
      setResult({requires_recovery:true,plans:[x.plan]})
      setHandoff(x.handoff)
      qc.invalidateQueries({ queryKey: ['plans'] })
      qc.invalidateQueries({ queryKey: ['logistics'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      qc.invalidateQueries({ queryKey: ['dashboard-shell'] })
    },
  })

  const visiblePlan = (result?.plans?.length ? result.plans : plans.filter((p: any) => p.disruption_id === disruptionId))[0]
  const availableByPart = (impact as any)?.inventory_by_part || {}
  const availableTotal = Number((impact as any)?.available_inventory || 0)
  

  function openAdjustment() {
    const next: Record<number, number> = {}
    affected.forEach(o => {
      const existing = visiblePlan?.allocations?.find((a: any) => a.id === o.id)
      next[o.id] = Number(existing?.allocated_quantity || 0)
    })
    setCustomAllocations(next)
    setAdjustOpen(true)
    window.requestAnimationFrame(()=>document.getElementById("allocation-comparison")?.scrollIntoView({behavior:"smooth",block:"start"}))
  }

  if (disruptionsError) return <EmptyState title="Unable to load recovery cases" copy={(disruptionsFailure as Error).message} action={<button className="secondary-button" onClick={()=>reloadDisruptions()}>Retry</button>}/>
  if (disruptionsLoading) return <div className="page-loading">Loading recovery workspace…</div>

  const i:any=impact;const parts=Object.entries(i?.required_by_part||{}).map(([part,required])=>({part,required:Number(required),stock:Number(availableByPart[part]||0)}));
  const recommended=visiblePlan?.source==='recommended'?visiblePlan:plans.find(p=>p.disruption_id===disruptionId&&p.source==='recommended');
  const currentFor=(id:number)=>Number(visiblePlan?.allocations?.find((a:any)=>a.id===id)?.allocated_quantity||0);
  const recFor=(id:number)=>Number(recommended?.allocations?.find((a:any)=>a.id===id)?.allocated_quantity||0);
  const proposedFor=(id:number)=>adjustOpen?Number(customAllocations[id]||0):currentFor(id);
  const full=affected.filter(o=>proposedFor(o.id)===Number(o.quantity_required)).length;
  const used=affected.reduce((sum,o)=>sum+proposedFor(o.id),0);
  const exceeds=parts.some(p=>affected.filter(o=>o.part_code===p.part).reduce((sum,o)=>sum+proposedFor(o.id),0)>p.stock);
  const changeView=(v:string)=>{const next=new URLSearchParams(params);next.set('view',v);next.set('disruption',String(disruptionId));setParams(next)};
  const choose=(id:string)=>{const next=new URLSearchParams(params);next.set('disruption',id);setParams(next)};
  const priority=(o:any)=><StatusPill tone={o.priority==='CRITICAL'?'red':o.priority==='HIGH'?'orange':'gray'}>{o.priority}</StatusPill>;
  const selection=<select aria-label="Delivery order" value={disruptionId} onChange={e=>choose(e.target.value)} disabled={run.isPending||custom.isPending||approve.isPending}>{disruptions.map(d=><option key={d.id} value={d.id}>{d.order_number} · {formatDurationDays(d.predicted_delay_days)} delay</option>)}</select>;
  return <div className="ref-page ref-recovery"><header className="ref-page-title"><div><h1>{view==='impact'?'Impact analysis':'Recovery planning'}</h1><p>{view==='impact'?'Material exposure and production risk':'Allocation decisions and release management'}</p></div><div className="ref-inline">{selection}<button className="secondary-button" onClick={()=>changeView(view==='impact'?'plan':'impact')}>{view==='impact'?'Recovery planning':'Impact analysis'}</button></div></header>
  <section className="ref-risk-header"><div><small>Delivery exception</small><h2>{selectedDisruption?.order_number||'Select an order'}</h2><StatusPill tone={needsAction(selectedDisruption?.predicted_delay_days)?'orange':'green'}>{needsAction(selectedDisruption?.predicted_delay_days)?'Needs action':'Monitor'}</StatusPill></div><div><small>Risk timeframe</small><b className="ref-warning">{formatDurationDays(selectedDisruption?.predicted_delay_days)} delay</b></div><div><small>Product</small><b>{selectedDisruption?.category_name||'—'}</b></div><div><small>Region</small><b>{selectedDisruption?.order_region||'—'}</b></div><div><small>Plan status</small><StatusPill tone={visiblePlan?.approved?'green':'gray'}>{visiblePlan?.approved?'Approved':visiblePlan?'In review':'Not prepared'}</StatusPill></div></section>
  {impactError?<div className="form-error" role="alert">{(impactFailure as Error).message}</div>:impactLoading?<div className="page-loading compact-loading">Checking material exposure…</div>:!i?<EmptyState title="Choose a delivery order" copy="Select an order to inspect affected production."/>:<>
  {view!=='plan'&&<section className="impact-workspace ref-impact"><h2>Overview</h2><div className="ref-impact-overview"><RefPanel title="Summary"><p>{i.affected_order_count} production orders are linked to this delivery. {i.shortage>0?<>Available inventory leaves a <b className="ref-warning">shortage of {num(i.shortage)} units</b> across the required materials.</>:<>Current inventory covers material demand.</>}</p></RefPanel><RefPanel title="Current inventory"><div className="ref-inventory-tiles">{[['Required',i.total_required],['Available',i.available_inventory],['Shortfall',i.shortage]].map(([label,value])=><div key={label}><small>{label}</small><strong>{num(value)}</strong><small>units</small></div>)}</div></RefPanel><RefPanel title="Material coverage"><div className="ref-coverage">{parts.map(p=><span key={p.part} title={`${p.part}: ${p.stock} available / ${p.required} required`} className={p.stock>=p.required?'covered':'short'}>{p.part}</span>)}</div><p className="ref-footnote">Green: covered · Red: shortage</p></RefPanel></div>
  <RefPanel title="Operational impact" className="ref-stock-panel"><div className="ref-table-wrap"><table className="ref-table"><thead><tr><th>Part code</th><th>Required units</th><th>Available units</th><th>Demand coverage</th><th>Shortfall</th></tr></thead><tbody>{parts.map(p=><tr key={p.part}><td><b>{p.part}</b></td><td>{p.required}</td><td>{p.stock}</td><td><div className="ref-block-meter">{Array.from({length:12},(_,j)=><i key={j} className={j<Math.round(Math.min(1,p.stock/Math.max(p.required,1))*12)?'covered':'short'}/>)}</div></td><td><StatusPill tone={p.required>p.stock?'red':'green'}>{Math.max(0,p.required-p.stock)}</StatusPill></td></tr>)}</tbody></table></div></RefPanel>
  <RefPanel title="Affected production orders"><div className="ref-table-wrap"><table className="ref-table"><thead><tr><th>Production order</th><th>Part</th><th>Priority</th><th>Demand</th><th>Deadline</th></tr></thead><tbody>{affected.map(o=><tr key={o.id}><td><b>{o.order_number}</b></td><td>{o.part_code}</td><td>{priority(o)}</td><td>{o.quantity_required}</td><td>{o.deadline}</td></tr>)}</tbody></table></div></RefPanel>
  <RefPanel title="Resolution recommendation"><div className="ref-recommendation"><div><b>{visiblePlan?'Review the prepared allocation':'Prepare a priority-based material allocation'}</b><p>Allocate available stock to affected production orders, subject to inventory and priority constraints.</p></div><button className="primary-button" onClick={()=>changeView('plan')}>Continue to recovery planning <ArrowRight size={16}/></button></div>{visiblePlan&&<div className="ref-before-after"><h3>Allocation comparison</h3><p className="ref-footnote">Based on the recorded plan; stock is not deducted by this view.</p>{['Before allocation','After allocation plan'].map((name,idx)=><section key={name}><h3>{name}</h3><div className="ref-table-wrap"><table className="ref-table"><thead><tr><th>Part</th><th>{idx?'Planned allocation':'Available stock'}</th><th>Required</th><th>{idx?'Planned fulfilment':'Stock coverage'}</th><th>{idx?'Unallocated demand':'Stock shortfall'}</th></tr></thead><tbody>{parts.map(p=>{const qty=idx?affected.filter(o=>o.part_code===p.part).reduce((sum,o)=>sum+currentFor(o.id),0):p.stock;return <tr key={p.part}><td><b>{p.part}</b></td><td>{qty}</td><td>{p.required}</td><td><div className="ref-block-meter">{Array.from({length:12},(_,j)=><i key={j} className={j<Math.round(Math.min(1,qty/Math.max(1,p.required))*12)?'covered':'short'}/>)}</div></td><td>{Math.max(0,p.required-qty)}</td></tr>})}</tbody></table></div></section>)}</div>}</RefPanel></section>}
  {view!=='impact'&&<section className="recovery-plan-section ref-planning"><div className="ref-kpis"><RefMetric label="Affected orders" value={i.affected_order_count} detail="Production work"/><RefMetric label="Available stock" value={num(availableTotal)} detail="Across required materials"/><RefMetric label="Material shortfall" value={num(i.shortage)} detail="Before allocation"/><RefMetric label="Completed by current plan" value={visiblePlan?visiblePlan.completed_orders:'—'} detail={visiblePlan?'Recorded allocation':'Prepare plan to calculate'}/></div>
  <div className="ref-planning-grid"><RefPanel title="Production allocation" action={<button className="primary-button" onClick={()=>run.mutate()} disabled={run.isPending||custom.isPending||approve.isPending||adjustOpen||!needsAction(selectedDisruption?.predicted_delay_days)}><Play size={15}/>{run.isPending?'Preparing…':visiblePlan?'Prepare new plan':'Prepare plan'}</button>}><div className="ref-table-wrap"><table className="ref-table ref-allocation-table"><thead><tr><th>Production order</th><th>Part / demand</th><th>Priority</th><th>Recommended</th><th>{adjustOpen?'Adjusted':'Current'}</th><th>Completion</th></tr></thead><tbody>{affected.map(o=><tr key={o.id}><td><b>{o.order_number}</b><small>Due {o.deadline}</small></td><td>{o.part_code}<small>{o.quantity_required} units</small></td><td>{priority(o)}</td><td>{recommended?recFor(o.id):'—'}</td><td>{adjustOpen?<input aria-label={`Allocation for ${o.order_number}`} type="number" min={0} max={o.quantity_required} step={1} value={proposedFor(o.id)} onChange={e=>setCustomAllocations(old=>({...old,[o.id]:Math.max(0,Math.min(Number(o.quantity_required),Math.trunc(Number(e.target.value)||0)))}))}/>:visiblePlan?currentFor(o.id):'—'}</td><td>{visiblePlan?<StatusPill tone={proposedFor(o.id)===o.quantity_required?'green':'orange'}>{proposedFor(o.id)===o.quantity_required?'Complete':'Deferred'}</StatusPill>:'—'}</td></tr>)}</tbody></table></div>{!affected.length&&<p className="ref-footnote">No production orders affected.</p>}{adjustOpen&&<div className="comparison-workspace ref-end-actions" id="allocation-comparison"><button className="secondary-button" onClick={()=>setAdjustOpen(false)}>Cancel</button><button className="primary-button" disabled={custom.isPending||exceeds} onClick={()=>custom.mutate()}>{custom.isPending?'Saving…':'Save adjusted plan'}</button></div>}</RefPanel>
  <aside className="ref-planning-side"><RefPanel title="Resource availability">{parts.map(p=>{const consumption=affected.filter(o=>o.part_code===p.part).reduce((sum,o)=>sum+proposedFor(o.id),0);return <div className="ref-resource" key={p.part}><div><b>{p.part}</b><span>{consumption}/{p.stock} units</span></div><SegmentMeter value={consumption} max={p.stock}/><small>{consumption>p.stock?'Over available stock':`${Math.max(0,p.stock-consumption)} units unallocated in this plan`}</small></div>})}</RefPanel><RefPanel title="Plan decision">{visiblePlan?<><p><StatusPill tone={visiblePlan.source==='custom'?'blue':'green'}>{visiblePlan.source==='custom'?'Planner adjusted':'Recommended'}</StatusPill></p><div className="ref-action-stack"><button className="secondary-button" onClick={openAdjustment} disabled={visiblePlan.approved||adjustOpen||approve.isPending}><PencilLine size={15}/> Adjust</button><button className="primary-button" disabled={visiblePlan.approved||adjustOpen||approve.isPending||run.isPending} onClick={()=>approve.mutate(visiblePlan.id)}>{visiblePlan.approved?'Approved':approve.isPending?'Approving…':'Approve and release'}</button></div></>:<p>Prepare a plan to review feasible allocations.</p>}</RefPanel></aside></div>
  {visiblePlan&&<RefPanel title="Scenario comparison"><div className="ref-scenario-layout"><div className="ref-scenario-matrix"><div/><b>Recommended</b><b>{adjustOpen?'Adjusted draft':'Current plan'}</b>{[['Completed orders',recommended?.completed_orders,full],['Material allocated',recommended?.material_used,used],['Remaining demand',recommended?.shortage_remaining,Math.max(0,i.total_required-used)]].map(([label,left,right])=><div className="ref-scenario-row" key={label}><span>{label}</span><strong>{left??'—'}</strong><strong>{right}</strong></div>)}</div><div className="ref-scenario-chart"><h3>Allocation by material</h3>{parts.map(p=><div key={p.part}><b>{p.part}</b><div className="ref-scenario-bar"><i style={{width:`${Math.min(100,affected.filter(o=>o.part_code===p.part).reduce((sum,o)=>sum+proposedFor(o.id),0)/Math.max(p.required,1)*100)}%`}}/></div><small>{p.required} units demand</small></div>)}</div></div></RefPanel>}
  {result?.requires_recovery===false&&<div className="quiet-notice">No recovery action required for this delivery.</div>}{[run.error,custom.error,approve.error].filter(Boolean).map((e,index)=><div key={index} className="form-error" role="alert">{(e as Error).message}</div>)}{handoff&&<div className="handoff-success"><CheckCircle2 size={22}/><div><strong>Recovery approved</strong><p>{handoff.message}</p></div><button className="primary-button" onClick={()=>navigate('/logistics')}>Continue to Logistics <ArrowRight size={16}/></button></div>}</section>}
  </>}</div>
}
