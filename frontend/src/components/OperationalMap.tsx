import { useEffect, useMemo, useState } from 'react'
import L from 'leaflet'
import { CircleMarker, MapContainer, Marker, Polyline, Popup, TileLayer, useMap } from 'react-leaflet'
import { Layers3, Maximize2, Minimize2, Navigation } from 'lucide-react'
import 'leaflet/dist/leaflet.css'

type Stop = { id: number; destination: string; lat: number; lon: number; shipment_number?: string; order_number?: string; status?: string; weight_kg?: number }
type Route = { vehicle_number: string; sequence: string[]; stops?: Stop[] }

const HUB: [number, number] = [12.9716, 77.5946]

function FitOperationalBounds({ points }: { points: Stop[] }) {
  const map = useMap()
  useEffect(() => {
    const bounds: [number, number][] = [HUB, ...points.map(p => [Number(p.lat), Number(p.lon)] as [number, number])]
    if (bounds.length > 1) map.fitBounds(bounds, { padding: [42, 42], maxZoom: 12 })
  }, [map, points])
  return null
}

function pinIcon(label: string, tone: string) {
  return L.divIcon({
    className: 'nexchain-pin-wrap',
    html: `<div class="nexchain-pin" style="--pin:${tone}"><span>${label}</span></div>`,
    iconSize: [32, 42],
    iconAnchor: [16, 40],
    popupAnchor: [0, -38],
  })
}

function LiveMap({ points, routes, title }: { points: Stop[]; routes: Route[]; title: string }) {
  const [layer, setLayer] = useState<'street' | 'light'>('street')
  const routeColors = ['#27707f', '#db9024', '#585b6c', '#3e9e94', '#9ebcd9', '#b39985']
  const routeStopOrder = useMemo(() => {
    const order = new Map<number, string>()
    routes.forEach(route => (route.stops || []).forEach((stop, idx) => order.set(Number(stop.id), String(idx + 1))))
    return order
  }, [routes])

  return <div className="leaflet-map-wrap">
    <MapContainer center={HUB} zoom={10} scrollWheelZoom className="leaflet-map" aria-label={title}>
      {layer === 'street' ? <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      /> : <TileLayer
        attribution='&copy; OpenStreetMap contributors &copy; CARTO'
        url="https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png"
      />}
      <CircleMarker center={HUB} radius={9} pathOptions={{ color: '#ffffff', weight: 3, fillColor: '#313738', fillOpacity: 1 }}>
        <Popup><strong>Operations hub</strong><br />Dispatch starting point</Popup>
      </CircleMarker>
      {routes.map((route, idx) => {
        const routeStops = (route.stops || []).filter(s => Number.isFinite(Number(s.lat)) && Number.isFinite(Number(s.lon)))
        if (!routeStops.length) return null
        const positions: [number, number][] = [HUB, ...routeStops.map(s => [Number(s.lat), Number(s.lon)] as [number, number]), HUB]
        return <Polyline key={`${route.vehicle_number}-${idx}`} positions={positions} pathOptions={{ color: routeColors[idx % routeColors.length], weight: 5, opacity: .82 }} />
      })}
      {points.map((s, idx) => {
        const label = routeStopOrder.get(Number(s.id)) || String(idx + 1)
        const tone = s.status === 'HOLD' ? '#db9024' : s.status === 'PLANNED' ? '#27707f' : '#3e9e94'
        return <Marker key={`${s.id}-${idx}`} position={[Number(s.lat), Number(s.lon)] as [number, number]} icon={pinIcon(label, tone)}>
          <Popup>
            <div className="map-popup-content">
              <strong>{s.destination}</strong>
              <span>{s.shipment_number || 'Delivery stop'}{s.order_number ? ` · ${s.order_number}` : ''}</span>
              <span>{s.weight_kg ? `${Math.round(Number(s.weight_kg))} kg · ` : ''}{s.status === 'PLANNED' ? 'Planned' : s.status === 'READY' ? 'Ready' : s.status || 'Active'}</span>
            </div>
          </Popup>
        </Marker>
      })}
      <FitOperationalBounds points={points} />
    </MapContainer>
    <button className="map-layer-toggle" onClick={() => setLayer(x => x === 'street' ? 'light' : 'street')} title="Change map style"><Layers3 size={15} /> {layer === 'street' ? 'Street' : 'Light'}</button>
    <div className="map-refresh-note"><Navigation size={15} /> Recorded delivery locations · estimated routes</div>
  </div>
}

export function OperationalMap({ shipments = [], routes = [], title = 'Delivery map' }: { shipments?: Stop[]; routes?: Route[]; title?: string }) {
  const [expanded, setExpanded] = useState(false)
  const points = useMemo(() => shipments
    .filter(s => Number.isFinite(Number(s.lat)) && Number.isFinite(Number(s.lon)))
    .slice(0, 100), [shipments])

  return <>
    <div className="map-shell real-map-shell">
      <button className="map-expand" onClick={() => setExpanded(true)} title="Expand map"><Maximize2 size={19} /></button>
      <LiveMap points={points} routes={routes} title={title} />
    </div>
    {expanded && <div className="map-modal" role="dialog" aria-modal="true">
      <div className="map-modal-card map-modal-large">
        <div className="map-modal-head"><div><strong>{title}</strong><span>Zoom, pan, inspect delivery stops and switch between street and light map styles.</span></div><button className="map-expand modal-close" onClick={() => setExpanded(false)}><Minimize2 size={19} /></button></div>
        <LiveMap points={points} routes={routes} title={title} />
      </div>
    </div>}
  </>
}
