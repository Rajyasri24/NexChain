import { FleetTruck,RefMetric,RefPanel,SegmentMeter,num } from '../components/ReferenceUI'
import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, Check, CheckCircle2, Circle, MapPinned, PackageCheck, Play, RefreshCw, Truck, XCircle } from 'lucide-react'
import { EmptyState, PageHeader, Panel, StatusPill } from '../components/UI'
import { OperationalMap } from '../components/OperationalMap'
import { api } from '../services/api'
import { formatMinutes } from '../utils/time'

export function Logistics() {
  const qc = useQueryClient()
  const { data, isLoading, refetch, isFetching, isError, error } = useQuery({ queryKey: ['logistics'], queryFn: api.logistics, refetchInterval: 30_000 })
  const [selectedShipments, setSelectedShipments] = useState<number[]>([])
  const [selectedVehicles, setSelectedVehicles] = useState<number[]>([])
  const [activeRoute, setActiveRoute] = useState<string | null>(null)
  const [initialized, setInitialized] = useState(false)
  const [tab,setTab]=useState<'fleet'|'routes'|'shipments'>('fleet')
  const [search,setSearch]=useState('')
  const [filter,setFilter]=useState('all')
  const [fleetPage,setFleetPage]=useState(1)

  const d: any = data || { shipments: [], vehicles: [], latest_dispatch: null }
  const candidateShipments = useMemo(() => d.shipments.filter((s: any) => s.status === 'READY' || s.status === 'PLANNED'), [d.shipments])
  const availableVehicles = useMemo(() => d.vehicles.filter((v: any) => v.available), [d.vehicles])

  useEffect(() => {
    if (initialized || !data) return
    setSelectedShipments(candidateShipments.map((s: any) => s.id))
    setSelectedVehicles(availableVehicles.map((v: any) => v.id))
    setInitialized(true)
  }, [data, initialized, candidateShipments.length, availableVehicles.length])

  const opt = useMutation({
    mutationFn: () => api.optimizeLogistics(candidateShipments.filter((s:any)=>selectedShipments.includes(s.id)).map((s:any)=>s.id), availableVehicles.filter((v:any)=>selectedVehicles.includes(v.id)).map((v:any)=>v.id)),
    onSuccess: (x: any) => {
      setActiveRoute(x?.routes?.[0]?.vehicle_number || null)
      setTab('routes')
      qc.invalidateQueries({ queryKey: ['logistics'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      qc.invalidateQueries({ queryKey: ['dashboard-shell'] })
    },
  })

  const availability = useMutation({
    mutationFn: ({ id, available }: { id: number; available: boolean }) => api.setVehicleAvailability(id, available),
    onSuccess: (_x: any, vars) => {
      opt.reset()
      if (!vars.available) setSelectedVehicles(ids => ids.filter(id => id !== vars.id))
      qc.invalidateQueries({ queryKey: ['logistics'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      qc.invalidateQueries({ queryKey: ['dashboard-shell'] })
    },
  })

  if (isError && !data) return <EmptyState title="Unable to load logistics" copy={(error as Error).message} action={<button className="secondary-button" onClick={()=>refetch()}>Retry</button>}/>
  if (isLoading || !data) return <div className="page-loading">Loading dispatch workspace…</div>

  const currentPlan: any = opt.data || d.latest_dispatch
  const routes = currentPlan?.routes || []
  const summary = currentPlan?.summary
  const assignments = currentPlan?.assignments || []
  const selectedShipmentRows = candidateShipments.filter((s: any) => selectedShipments.includes(s.id))
  const selectedLoad = selectedShipmentRows.reduce((sum: number, s: any) => sum + Number(s.weight_kg || 0), 0)
  const selectedCapacity = availableVehicles.filter((v: any) => selectedVehicles.includes(v.id)).reduce((sum: number, v: any) => sum + Number(v.capacity_kg || 0), 0)
  const capacityDelta = selectedCapacity - selectedLoad
  const unassigned = assignments.filter((a: any) => !a.assigned)
  const filteredRoutes = activeRoute ? routes.filter((r: any) => r.vehicle_number === activeRoute) : routes
  const mapPoints = filteredRoutes.length ? filteredRoutes.flatMap((r: any) => r.stops || []) : activeRoute ? [] : assignments.filter((a: any) => a.assigned)

  const toggleShipment = (id: number) => setSelectedShipments(ids => ids.includes(id) ? ids.filter(x => x !== id) : [...ids, id])
  const toggleVehicle = (id: number) => setSelectedVehicles(ids => ids.includes(id) ? ids.filter(x => x !== id) : [...ids, id])
  const canBuild = selectedShipmentRows.length > 0 && availableVehicles.some((v:any)=>selectedVehicles.includes(v.id))

  const fleet=d.vehicles.filter((v:any)=>`${v.vehicle_number} ${v.driver_name}`.toLowerCase().includes(search.toLowerCase())&&(filter==='all'||filter==='available'&&v.available||filter==='unavailable'&&!v.available||filter==='planned'&&routes.some((r:any)=>r.vehicle_number===v.vehicle_number)));
  const fleetPages=Math.max(1,Math.ceil(fleet.length/9));const visibleFleetPage=Math.min(fleetPage,fleetPages);
  return <div className="ref-page ref-logistics">
    <header className="ref-page-title"><div><h1>Fleet management</h1><p>Vehicle availability, shipment allocation and delivery routes</p></div><div className="ref-inline"><button className="secondary-button" onClick={()=>refetch()} disabled={isFetching}><RefreshCw size={15}/> Refresh</button><button className="primary-button" onClick={()=>opt.mutate()} disabled={opt.isPending||!canBuild}><Play size={16}/>{opt.isPending?'Building plan…':summary?'Rebuild plan':'Build dispatch plan'}</button></div></header>
    <RefPanel title="Vehicles overview"><div className="ref-kpis"><RefMetric label="Available vehicles" value={`${availableVehicles.length}/${d.vehicles.length}`} detail="Available for dispatch" icon={<Truck/>}><SegmentMeter value={availableVehicles.length} max={d.vehicles.length}/></RefMetric><RefMetric label="Eligible shipments" value={candidateShipments.length} detail="Ready or planned" icon={<PackageCheck/>}><SegmentMeter value={candidateShipments.length} max={d.shipments.length}/></RefMetric><RefMetric label="Selected load" value={`${num(selectedLoad)} kg`} detail={`Capacity ${num(selectedCapacity)} kg`}><SegmentMeter value={selectedLoad} max={selectedCapacity}/></RefMetric><RefMetric label={capacityDelta<0?'Capacity shortfall':'Capacity headroom'} value={`${num(Math.abs(capacityDelta))} kg`} detail={`${selectedVehicles.length} vehicles selected`}><SegmentMeter value={Math.max(0,capacityDelta)} max={selectedCapacity}/></RefMetric></div></RefPanel>
    <div className="ref-fleet-tabs" role="tablist" aria-label="Logistics views">{([{v:'fleet',label:'All vehicles'},{v:'routes',label:'Route planner'},{v:'shipments',label:'Shipments to move'}] as const).map(x=><button key={x.v} role="tab" aria-selected={tab===x.v} className={tab===x.v?'active':''} onClick={()=>setTab(x.v)}>{x.label}</button>)}</div>
    {tab==='fleet'&&<RefPanel title="Vehicles for this run" action={<div className="ref-inline"><input aria-label="Search vehicles" placeholder="Search vehicle ID or driver" value={search} onChange={e=>{setSearch(e.target.value);setFleetPage(1)}}/><select aria-label="Filter vehicles" value={filter} onChange={e=>{setFilter(e.target.value);setFleetPage(1)}}><option value="all">All vehicles</option><option value="available">Available</option><option value="planned">Planned</option><option value="unavailable">Unavailable</option></select></div>}><div className="ref-fleet-control"><span>{selectedVehicles.length} vehicles included in this run</span><button className="text-button" onClick={()=>setSelectedVehicles([])}>Clear vehicle selection</button><button className="text-button" onClick={()=>setSelectedVehicles(availableVehicles.map((v:any)=>v.id))}>Select available vehicles</button></div><div className="ref-fleet-grid">{fleet.slice((visibleFleetPage-1)*9,visibleFleetPage*9).map((v:any)=>{const selected=selectedVehicles.includes(v.id);const r=routes.find((x:any)=>x.vehicle_number===v.vehicle_number);const pct=Number(r?.utilization_pct||0);return <article key={v.id} className={`ref-vehicle ${selected?'selected':''}`}><div className="ref-vehicle-top"><div><b>{v.vehicle_number}</b><small>{num(v.capacity_kg)} kg capacity</small></div><StatusPill tone={!v.available?'gray':r?'blue':'green'}>{!v.available?'Unavailable':r?'Planned':'Available'}</StatusPill></div><FleetTruck/><div className="ref-vehicle-body"><small>Driver</small><b>{v.driver_name}</b><div className="ref-vehicle-util"><span>Planned load utilization</span><b>{r?`${pct}%`:'—'}</b></div><SegmentMeter value={pct} max={100}/><div className="ref-vehicle-actions"><button className="vehicle-select-button" aria-pressed={selected} disabled={!v.available} onClick={()=>toggleVehicle(v.id)}>{selected?<CheckCircle2 size={16}/>:<Circle size={16}/>} {selected?'Included':'Include'}</button><button className="text-button" disabled={availability.isPending} onClick={()=>availability.mutate({id:v.id,available:!v.available})}>{v.available?'Set unavailable':'Set available'}</button>{r&&<button className="text-button" onClick={()=>{setActiveRoute(v.vehicle_number);setTab('routes')}}>View route</button>}</div></div></article>})}</div>{!fleet.length&&<p>No matching vehicles.</p>}{fleet.length>0&&<div className="ref-fleet-control"><span>{fleet.length} vehicles · Page {visibleFleetPage} of {fleetPages}</span><button className="secondary-button" disabled={visibleFleetPage===1} onClick={()=>setFleetPage(visibleFleetPage-1)}>Previous</button><button className="secondary-button" disabled={visibleFleetPage===fleetPages} onClick={()=>setFleetPage(visibleFleetPage+1)}>Next</button></div>}</RefPanel>}
    {tab==='routes'&&<div className="ref-route-layout"><RefPanel title="Route vehicles"><button className="ref-route-item" onClick={()=>setActiveRoute(null)}>All routes</button>{routes.map((r:any)=><button className={`ref-route-item ${activeRoute===r.vehicle_number?'active':''}`} key={r.vehicle_number} onClick={()=>setActiveRoute(r.vehicle_number)}><Truck size={18}/><span><b>{r.vehicle_number}</b><small>{r.stops?.length||0} stops · {r.total_distance_km} km</small></span></button>)}</RefPanel><div>    {!summary && <Panel title="Dispatch map" eyebrow="Shipment locations" className="dispatch-map-first"><OperationalMap shipments={candidateShipments} routes={filteredRoutes} title="Dispatch overview"/></Panel>}
    {summary && <Panel title="Route plan" eyebrow="Latest recorded dispatch · estimated delivery circuit" className="route-review-panel">
        <div className="route-selector market-route-selector"><button className={!activeRoute ? 'active' : ''} onClick={() => setActiveRoute(null)}>All routes</button>{routes.map((r: any) => <button className={activeRoute === r.vehicle_number ? 'active' : ''} key={r.vehicle_number} onClick={() => setActiveRoute(r.vehicle_number)}>{r.vehicle_number}</button>)}</div>
        <OperationalMap shipments={mapPoints} routes={filteredRoutes} title={activeRoute ? `${activeRoute} delivery route` : 'Dispatch delivery routes'} />
        <div className="route-summary-list">{routes.map((r: any) => <button onClick={() => setActiveRoute(r.vehicle_number)} className={activeRoute === r.vehicle_number ? 'active' : ''} key={r.vehicle_number}><span className="route-summary-icon"><MapPinned size={17} /></span><span><strong>{r.vehicle_number}</strong><small>{r.driver_name} · {r.stops?.length || 0} stops · {Math.round(r.total_load_kg || 0)} kg</small></span><span><strong>{r.total_distance_km} km</strong><small>{r.utilization_pct || 0}% capacity</small></span><ArrowRight size={15} /></button>)}</div>
      {activeRoute && filteredRoutes[0] && <div className="route-stops"><h4>Stop sequence · {activeRoute}</h4><ol>{(filteredRoutes[0].stops||[]).map((stop:any,i:number)=><li key={`${stop.id}-${i}`}><span>{stop.destination}</span><small>{stop.shipment_number} · {Math.round(stop.weight_kg||0)} kg</small></li>)}</ol></div>}</Panel>}
</div></div>}
    {tab==='shipments'&&<Panel title="Shipments to move" eyebrow="Step 1 · Select work for this run" action={<button className="text-button" onClick={() => setSelectedShipments(selectedShipments.length === candidateShipments.length ? [] : candidateShipments.map((s: any) => s.id))}>{selectedShipments.length === candidateShipments.length && candidateShipments.length ? 'Clear all' : 'Select all'}</button>} className="logistics-selection-panel">
      {candidateShipments.length ? <div className="shipment-select-table">
        <div className="shipment-select-head"><span /><span>Shipment</span><span>Destination</span><span>Window</span><span>Load</span><span>Status</span></div>
        {candidateShipments.map((s: any) => <button key={s.id} className={`shipment-select-row ${selectedShipments.includes(s.id) ? 'selected' : ''}`} onClick={() => toggleShipment(s.id)}>
          <span className="selection-check">{selectedShipments.includes(s.id) ? <Check size={14} /> : <Circle size={14} />}</span>
          <span><strong>{s.shipment_number}</strong><small>{s.order_number}</small></span><span>{s.destination}</span><span>{s.time_window_start || '—'}–{s.time_window_end || '—'}</span><span><strong>{Math.round(s.weight_kg)} kg</strong></span><span><StatusPill tone={s.status === 'READY' ? 'green' : 'blue'}>{s.status === 'READY' ? 'Ready' : 'Planned'}</StatusPill></span>
        </button>)}
      </div> : <EmptyState icon={<PackageCheck size={22} />} title="No shipments are ready" copy="Approve a recovery plan or upload READY shipments before building a dispatch plan." />}
    </Panel>}
    {availability.error && <div className="form-error" role="alert">{(availability.error as Error).message}</div>}
    {opt.error && <div className="form-error action-error">{(opt.error as Error).message}</div>}

    {summary && tab==='routes' && <>
      <section className="dispatch-success"><span className="handoff-check"><CheckCircle2 size={21} /></span><div><strong>Latest dispatch plan</strong><p>{summary.shipments_assigned} shipment(s) assigned across {summary.vehicles_used} vehicle(s).</p></div><div className="dispatch-success-stats"><span><small>Distance</small><strong>{summary.total_distance_km} km</strong></span><span><small>Estimated completion</small><strong>{formatMinutes(summary.estimated_minutes)}</strong></span><span><small>Unassigned</small><strong>{summary.shipments_unassigned}</strong></span></div></section>


      <Panel title="Shipment assignments" eyebrow="Capacity-feasible result" className="assignment-review-panel">
        <div className="market-table compact"><div className="market-table-head assignment-head"><span>Shipment</span><span>Destination</span><span>Load</span><span>Vehicle</span></div>{assignments.map((s: any) => <div className="market-table-row static assignment-row" key={s.id}><span><strong>{s.shipment_number}</strong><small>{s.order_number}</small></span><span>{s.destination}</span><span>{Math.round(s.weight_kg)} kg</span><span>{s.assigned ? <StatusPill tone="green">{s.vehicle_number}</StatusPill> : <StatusPill tone="orange">Unassigned</StatusPill>}</span></div>)}</div>
      </Panel>
    </>}

    {tab==='routes' && unassigned.length > 0 && <Panel title="Needs follow-up" eyebrow="Not forced into an infeasible assignment" className="unassigned-panel"><div className="unassigned-list">{unassigned.map((s: any) => <div key={s.id}><PackageCheck size={18} /><div><strong>{s.shipment_number} · {s.destination}</strong><small>{s.assignment_note || 'No selected vehicle could take this shipment within capacity.'}</small></div><span>{Math.round(s.weight_kg)} kg</span></div>)}</div></Panel>}
  </div>
}
