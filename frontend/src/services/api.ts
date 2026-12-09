const API = import.meta.env.VITE_API_URL || 'http://localhost:8000/api'

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const isForm = init.body instanceof FormData
  const headers = new Headers(init.headers || {})
  if (!isForm && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  const res = await fetch(`${API}${path}`, { ...init, credentials: 'include', headers })
  if (!res.ok) {
    let message = `Request failed (${res.status})`
    try {
      const body = await res.json()
      if (typeof body?.detail === 'string') message = body.detail
      else if (Array.isArray(body?.detail)) message = body.detail.map((item: any) => item?.msg || JSON.stringify(item)).join('; ')
      else if (body?.message) message = String(body.message)
    } catch { /* keep fallback */ }
    throw new Error(message)
  }
  return res.json()
}

export const api = {
  login: (email: string, password: string) => request('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  logout: () => request('/auth/logout', { method: 'POST' }),
  me: () => request('/auth/me'),
  dashboard: () => request('/dashboard'),
  disruptions: () => request('/disruptions'),
  impact: (id: number) => request(`/disruptions/${id}/impact`),
  runRecovery: (id: number) => request('/recovery/run', { method: 'POST', body: JSON.stringify({ disruption_id: id }) }),
  createCustomPlan: (disruptionId: number, allocations: {production_order_id: number; allocated_quantity: number}[]) => request('/recovery/custom', { method: 'POST', body: JSON.stringify({ disruption_id: disruptionId, allocations }) }),
  plans: () => request('/recovery/plans'),
  approvePlan: (planId: number) => request('/recovery/approve', { method: 'POST', body: JSON.stringify({ plan_id: planId }) }),
  logistics: () => request('/logistics'),
  optimizeLogistics: (shipmentIds?: number[], vehicleIds?: number[]) => request('/logistics/optimize', { method: 'POST', body: JSON.stringify({ shipment_ids: shipmentIds?.length ? shipmentIds : null, vehicle_ids: vehicleIds?.length ? vehicleIds : null }) }),
  setVehicleAvailability: (vehicleId: number, available: boolean) => request(`/logistics/vehicles/${vehicleId}/availability`, { method: 'POST', body: JSON.stringify({ available }) }),
  dataManagement: () => request('/data'),
  saveCustomer: (payload: any) => request('/data/customers', { method: 'POST', body: JSON.stringify(payload) }),
  toggleCustomer: (id: number) => request(`/data/customers/${id}/toggle`, { method: 'POST' }),
  importDataset: (kind: string, file: File) => {
    const form = new FormData(); form.append('file', file)
    return request(`/data/imports/${kind}`, { method: 'POST', body: form })
  },
  admin: () => request('/admin'),
  createUser: (payload: {name: string; email: string; password: string; role: string}) => request('/admin/users', { method: 'POST', body: JSON.stringify(payload) }),
}
