export type User = { id: number; name: string; email: string; role: 'USER' | 'ADMIN' }

export type Disruption = {
  id: number
  order_number: string
  scheduled_days: number
  shipping_mode: string
  order_quantity: number
  sales: number
  order_region: string
  category_name: string
  predicted_delay_days: number
  predicted_duration_days: number
  status: string
}

export type Vehicle = {
  id: number
  vehicle_number: string
  capacity_kg: number
  available: boolean
  efficiency_pct: number
  driver_name: string
}

export type Shipment = {
  id: number
  shipment_number: string
  order_number: string
  destination: string
  weight_kg: number
  lat: number
  lon: number
  status: string
  assigned_vehicle?: string | null
}
