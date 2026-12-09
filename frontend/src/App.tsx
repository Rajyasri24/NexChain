import { Navigate, Route, Routes } from 'react-router-dom'
import { ProtectedRoute } from './components/ProtectedRoute'
import { AppLayout } from './layouts/AppLayout'
import { Login } from './pages/Login'
import { Dashboard } from './pages/Dashboard'
import { Disruptions } from './pages/Disruptions'
import { Recovery } from './pages/Recovery'
import { Logistics } from './pages/Logistics'
import { Admin } from './pages/Admin'

export default function App() {
  return <Routes>
    <Route path="/login" element={<Login />} />
    <Route element={<ProtectedRoute />}><Route element={<AppLayout />}>
      <Route path="/dashboard" element={<Dashboard />} />
      <Route path="/operations" element={<Disruptions />} />
      <Route path="/disruptions" element={<Navigate to="/operations" replace />} />
      <Route path="/recovery" element={<Recovery />} />
      <Route path="/logistics" element={<Logistics />} />
    </Route></Route>
    <Route element={<ProtectedRoute adminOnly />}><Route element={<AppLayout />}><Route path="/admin" element={<Admin />} /></Route></Route>
    <Route path="/" element={<Navigate to="/dashboard" replace />} />
    <Route path="*" element={<Navigate to="/dashboard" replace />} />
  </Routes>
}
