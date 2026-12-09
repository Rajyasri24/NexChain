import { RefPanel } from './ReferenceUI'
import { useMemo, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Building2, CheckCircle2, Database, FileText, FileUp, Plus, TriangleAlert, X } from 'lucide-react'
import { EmptyState, Panel, StatusPill } from './UI'
import { api } from '../services/api'

import { parseCsvPreview } from '../utils/csv'

export function DataManagement() {
  const qc = useQueryClient()
  const { data, isLoading, isError, error, refetch } = useQuery({ queryKey: ['data-management'], queryFn: api.dataManagement })
  const d: any = data
  const [section, setSection] = useState<'Upload' | 'Customers'>('Upload')
  const [datasetType, setDatasetType] = useState('disruptions')
  const [file, setFile] = useState<File | null>(null)
  const [preview,setPreview]=useState<string[][]>([])
  const [fileError,setFileError]=useState('')
  const [reading,setReading]=useState(false)
  const readVersion=useRef(0)
  const [fileColumns, setFileColumns] = useState<string[]>([])
  const [notice, setNotice] = useState('')
  const [previewSearch,setPreviewSearch]=useState('')
  const [onlyErrors,setOnlyErrors]=useState(false)
  const [customerForm, setCustomerForm] = useState({ client_code: '', name: '', destination: '', contact_name: '', contact_email: '', service_window_start: '09:00', service_window_end: '18:00', priority: 'NORMAL', lat: '', lon: '', active: true })

  const schema: string[] = useMemo(() => d?.import_schemas?.[datasetType] || [], [d, datasetType])
  const missingColumns = useMemo(() => schema.filter((column: string) => !fileColumns.includes(column)), [schema, fileColumns])
  
  const malformedRows=preview.filter(row=>row.length!==fileColumns.length).length
  const preflightReady = Boolean(file && !reading && !fileError && fileColumns.length && missingColumns.length === 0 && !malformedRows)

  async function chooseFile(next: File | null) {
    const version=++readVersion.current
    upload.reset(); setFile(next); setNotice(''); setPreviewSearch('');setOnlyErrors(false); setFileColumns([]); setPreview([]); setFileError(''); setReading(Boolean(next))
    if (!next) return
    if (!next.name.toLowerCase().endsWith('.csv')) { setFileError('Select a CSV file.');setReading(false);return }
    try {
      const sample=await next.slice(0,64*1024).text()
      if(version!==readVersion.current) return
      const rows=parseCsvPreview(sample,next.size>64*1024)
      setFileColumns((rows[0]||[]));setPreview(rows.slice(1))
      if(!rows.length) setFileError('No readable CSV header found.')
    } catch { if(version===readVersion.current) setFileError('Unable to read this file.') }
    finally { if(version===readVersion.current) setReading(false) }
  }

  const upload = useMutation({
    mutationFn: () => {
      if (!file) throw new Error('Choose a CSV file first')
      if (malformedRows) throw new Error('Preview contains inconsistent row lengths')
      if (missingColumns.length) throw new Error(`Missing required columns: ${missingColumns.join(', ')}`)
      return api.importDataset(datasetType, file)
    },
    onSuccess: (x: any) => {
      chooseFile(null)
      setNotice(x.message)
      qc.invalidateQueries({ queryKey: ['data-management'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      qc.invalidateQueries({ queryKey: ['dashboard-shell'] })
      qc.invalidateQueries({ queryKey: ['disruptions'] })
      qc.invalidateQueries({ queryKey: ['logistics'] })
    },
  })

  const saveCustomer = useMutation({
    mutationFn: () => api.saveCustomer({ ...customerForm, contact_name: customerForm.contact_name || null, contact_email: customerForm.contact_email || null, lat: customerForm.lat ? Number(customerForm.lat) : null, lon: customerForm.lon ? Number(customerForm.lon) : null }),
    onSuccess: () => {
      setCustomerForm({ client_code: '', name: '', destination: '', contact_name: '', contact_email: '', service_window_start: '09:00', service_window_end: '18:00', priority: 'NORMAL', lat: '', lon: '', active: true })
      qc.invalidateQueries({ queryKey: ['data-management'] })
      qc.invalidateQueries({ queryKey: ['logistics'] })
    },
  })

  const toggleCustomer = useMutation({ mutationFn: (id: number) => api.toggleCustomer(id), onSuccess: () => qc.invalidateQueries({ queryKey: ['data-management'] }) })
  const datasetCards = d ? [
    ['disruptions', 'Delivery orders', d.metrics.orders],
    ['materials', 'Materials', d.metrics.materials],
    ['production_orders', 'Production orders', d.metrics.production_orders],
    ['customers', 'Customers', d.metrics.customers],
    ['shipments', 'Shipments', d.metrics.shipments],
    ['vehicles', 'Vehicles', d.metrics.vehicles],
  ] : []

  if (isError && !data) return <EmptyState title="Unable to load operational data" copy={(error as Error).message} action={<button className="secondary-button" onClick={()=>refetch()}>Retry</button>}/>
  if (isLoading || !d) return <div className="page-loading compact-loading">Loading operational data…</div>

  return <div className="ref-import-workspace">
    <div className="ref-fleet-tabs" role="tablist"><button role="tab" aria-selected={section==='Upload'} className={section==='Upload'?'active':''} onClick={()=>setSection('Upload')}><FileUp size={16}/> Import CSV</button><button role="tab" aria-selected={section==='Customers'} className={section==='Customers'?'active':''} onClick={()=>setSection('Customers')}><Building2 size={16}/> Delivery customers</button></div>
    {section==='Upload'&&<><div className="ref-dataset-strip">{datasetCards.map(([key,label,count]:any)=><button key={key} className={datasetType===key?'active':''} disabled={upload.isPending} onClick={()=>{setDatasetType(key);void chooseFile(null)}}><Database size={17}/><span>{label}<strong>{count}</strong></span></button>)}</div>
    <section className="ref-import-card"><div className="ref-import-title"><h2>Import {datasetType.replaceAll('_',' ')}</h2><a className="secondary-button" href={`/templates/${datasetType}_template.csv`} download>Download CSV template</a></div><div className="ref-import-stepper"><span><i>{file?<CheckCircle2 size={19}/>:1}</i> Upload file</span><div/><span className={file?'active':''}><i>2</i> Import preview</span></div>
    {!file&&<div className="ref-upload-screen"><label className="field-label">Dataset type<select value={datasetType} onChange={e=>{setDatasetType(e.target.value);void chooseFile(null)}}>{Object.keys(d.import_schemas).map((x:string)=><option key={x} value={x}>{x.replaceAll('_',' ')}</option>)}</select></label><label className="ref-drop" onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();void chooseFile(e.dataTransfer.files[0]||null)}}><FileUp size={35}/><b>Drag and drop your CSV file here</b><span>or click to browse files</span><input type="file" accept=".csv,text/csv" onChange={e=>chooseFile(e.target.files?.[0]||null)}/></label><h3>Required columns</h3><div className="ref-schema">{schema.map(c=><code key={c}>{c}</code>)}</div><p className="ref-footnote">Import order: Delivery orders → Materials → Production orders → Customers → Shipments → Vehicles</p></div>}
    {file&&<div className="ref-preview-screen"><div className="ref-import-file"><FileText size={20}/><div><b>{file.name}</b><small>{fileColumns.length} columns detected</small></div><button aria-label="Remove selected file" className="icon-button" disabled={upload.isPending} onClick={()=>chooseFile(null)}><X size={18}/></button></div><h3>Import result</h3>{reading?<p>Reading CSV…</p>:<div className={`ref-validation-banner ${fileError||missingColumns.length||malformedRows||upload.error?'invalid':'valid'}`}>{fileError||missingColumns.length||malformedRows||upload.error?<><TriangleAlert size={22}/><div><b>Fix the CSV before upload</b><p>{fileError|| (upload.error as Error)?.message||[missingColumns.length?`Missing: ${missingColumns.join(', ')}`:'',malformedRows?`${malformedRows} preview rows have inconsistent field counts`:''].filter(Boolean).join('; ')}</p></div><strong>{missingColumns.length+malformedRows>0?`${missingColumns.length+malformedRows} preview issues`:'Validation issue'}</strong></>:<><CheckCircle2 size={22}/><div><b>Header check passed</b><p>Required columns present. Full type and reference validation runs on import.</p></div><strong>Ready for validation</strong></>}</div>}
    <div className="ref-preview-tools"><input aria-label="Search preview" placeholder="Search preview" value={previewSearch} onChange={e=>setPreviewSearch(e.target.value)}/><label><input type="checkbox" checked={onlyErrors} onChange={e=>setOnlyErrors(e.target.checked)}/> Show only rows with errors</label></div><h3>File preview <small>· first {preview.length} records</small></h3><div className="ref-table-wrap"><table className="ref-table ref-preview-table"><thead><tr><th>#</th>{fileColumns.map((c,j)=><th key={j}>{c}</th>)}{missingColumns.map(c=><th key={c} className="ref-missing">{c} (missing)</th>)}</tr></thead><tbody>{preview.map((row,index)=>({row,index})).filter(({row})=>(!onlyErrors||row.length!==fileColumns.length||missingColumns.length>0)&&row.join(' ').toLowerCase().includes(previewSearch.toLowerCase())).map(({row,index})=><tr key={index}><td>{index+1}</td>{fileColumns.map((_,j)=><td key={j}><span className={`ref-cell ${j>=row.length?'invalid':''}`}>{row[j]??'Missing field'}</span></td>)}{missingColumns.map(c=><td key={c}><span className="ref-cell invalid">Missing column</span></td>)}</tr>)}</tbody></table></div><p className="ref-footnote">Preview only · Correct errors in your CSV and upload the corrected file. No records are changed before import.</p></div>}
    {notice&&<div className="success-note" role="status">{notice}</div>}<footer className="ref-import-footer"><button className="secondary-button" disabled={upload.isPending||!file} onClick={()=>chooseFile(null)}>Cancel</button><button className="primary-button" disabled={!preflightReady||upload.isPending} onClick={()=>upload.mutate()}>{upload.isPending?'Applying data…':'Upload and apply'}</button></footer></section>
      <Panel title="Recent imports" eyebrow="Applied operational files" className="recent-imports-panel">{d.imports.length ? <div className="import-list market-import-list">{d.imports.map((i: any) => <div key={i.id}><span className="system-icon"><Database size={17} /></span><div><strong>{i.file_name}</strong><small>{i.dataset_type.replaceAll('_', ' ')} · {i.rows_loaded} rows</small></div><StatusPill tone="green">Loaded</StatusPill></div>)}</div> : <EmptyState icon={<Database size={22} />} title="No CSV imports yet" copy="The built-in sample data remains available for local testing." />}</Panel>
    </>}
    {section === 'Customers' && <>
      <Panel title="Add delivery customer" eyebrow="Destination and service-window master" className="customer-form-panel"><form className="client-form market-client-form" onSubmit={e => { e.preventDefault(); saveCustomer.mutate() }}>
        <label>Client code<input placeholder="e.g. CL-061" value={customerForm.client_code} onChange={e => setCustomerForm({ ...customerForm, client_code: e.target.value })} required /></label>
        <label>Customer / site name<input value={customerForm.name} onChange={e => setCustomerForm({ ...customerForm, name: e.target.value })} required /></label>
        <label className="span-2">Delivery destination<input value={customerForm.destination} onChange={e => setCustomerForm({ ...customerForm, destination: e.target.value })} required /></label>
        <label>Contact name<input value={customerForm.contact_name} onChange={e => setCustomerForm({ ...customerForm, contact_name: e.target.value })} /></label>
        <label>Contact email<input type="email" value={customerForm.contact_email} onChange={e => setCustomerForm({ ...customerForm, contact_email: e.target.value })} /></label>
        <label>Delivery from<input type="time" value={customerForm.service_window_start} onChange={e => setCustomerForm({ ...customerForm, service_window_start: e.target.value })} /></label>
        <label>Delivery until<input type="time" value={customerForm.service_window_end} onChange={e => setCustomerForm({ ...customerForm, service_window_end: e.target.value })} /></label>
        <label>Latitude<input value={customerForm.lat} onChange={e => setCustomerForm({ ...customerForm, lat: e.target.value })} /></label>
        <label>Longitude<input value={customerForm.lon} onChange={e => setCustomerForm({ ...customerForm, lon: e.target.value })} /></label>
        <label>Priority<select value={customerForm.priority} onChange={e => setCustomerForm({ ...customerForm, priority: e.target.value })}><option value="NORMAL">Normal</option><option value="HIGH">High</option><option value="CRITICAL">Urgent</option></select></label>
        <div className="form-submit-cell">{saveCustomer.error && <span className="form-error">{(saveCustomer.error as Error).message}</span>}<button className="primary-button" disabled={saveCustomer.isPending}><Plus size={16} /> {saveCustomer.isPending ? 'Adding…' : 'Add customer'}</button></div>
      </form></Panel>

      <Panel title="Delivery customer directory" eyebrow={`${d.customers.length} customer/site records`} className="customer-directory-panel">{d.customers.length ? <div className="customer-list market-customer-list">{d.customers.map((c: any) => <div key={c.id}><span className="customer-icon"><Building2 size={17} /></span><div><strong>{c.name}</strong><small>{c.client_code} · {c.destination} · {c.service_window_start}–{c.service_window_end}</small></div><StatusPill tone={c.priority === 'CRITICAL' ? 'red' : c.priority === 'HIGH' ? 'orange' : 'gray'}>{c.priority === 'CRITICAL' ? 'Urgent' : c.priority === 'HIGH' ? 'High' : 'Normal'}</StatusPill><button className="text-button" onClick={() => toggleCustomer.mutate(c.id)} disabled={toggleCustomer.isPending}>{c.active ? 'Deactivate' : 'Activate'}</button></div>)}</div> : <EmptyState icon={<Building2 size={22} />} title="No customers yet" copy="Add a delivery customer or import the customers CSV." />}</Panel>
    </>}
  </div>
}
