import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { ArrowRight, Eye, EyeOff, LockKeyhole, Mail, ShieldCheck, Boxes, Truck, Route } from 'lucide-react'
import { Logo } from '../components/Logo'
import { useAuth } from '../context/AuthContext'

export function Login() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  if (user) return <Navigate to="/dashboard" replace />

  async function submit(e: React.FormEvent) {
    e.preventDefault(); setError(''); setBusy(true)
    try { await login(email, password); navigate('/dashboard') }
    catch (e) { setError(e instanceof Error ? e.message : 'Login failed') }
    finally { setBusy(false) }
  }

  return <div className="login-page">
    <section className="login-story"><Logo/><div className="login-story-copy"><span className="login-story-kicker">SUPPLY CHAIN INTELLIGENCE</span><h2>Keep your supply chain moving.</h2><p>From early warning to recovery and dispatch, manage exceptions in one connected workspace.</p><div className="login-journey"><div><Boxes/><span>Predict</span></div><ArrowRight/><div><Route/><span>Recover</span></div><ArrowRight/><div><Truck/><span>Dispatch</span></div></div></div><div className="login-cargo" aria-hidden="true">{Array.from({length: 9}, (_,i) => <span key={i}/>)}</div><small>Operations workspace · NexChain</small></section>
    
    <main className="login-card">
      <div className="login-intro"><span className="login-security"><ShieldCheck size={15} /> Secure operations workspace</span><h1>Welcome back</h1><p>Sign in to monitor delivery exceptions, approve recovery actions and prepare dispatch plans.</p></div>
      <form onSubmit={submit} className="login-form">
        <label><span>Email</span><div className="field-with-icon"><Mail size={17} /><input aria-label="Email" type="email" value={email} onChange={e => setEmail(e.target.value)} autoComplete="email" required /></div></label>
        <label><span>Password</span><div className="field-with-icon"><LockKeyhole size={17} /><input aria-label="Password" type={showPassword ? 'text' : 'password'} value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" minLength={8} required /><button type="button" className="field-icon-button" onClick={() => setShowPassword(v => !v)} aria-label={showPassword ? 'Hide password' : 'Show password'}>{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></div></label>
        {error && <div className="form-error" role="alert">{error}</div>}
        <button className="primary-button login-submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}<ArrowRight size={17} /></button>
      </form>
      
    </main>
    
  </div>
}
