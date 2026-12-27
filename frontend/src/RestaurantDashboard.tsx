import { useEffect, useState } from 'react'
import axios from 'axios'
import { ArrowLeft, RefreshCw, Store, ClipboardList } from 'lucide-react'
import './RestaurantDashboard.css'

const api = axios.create({ baseURL: import.meta.env.VITE_API_BASE_URL || '/api' })
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('tomato_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

type Order = { id: number; restaurant_id: number; restaurant_name: string; status: string; total_amount_paise: number; delivery_address: string }

const nextStatus: Record<string, string> = { placed: 'accepted', accepted: 'preparing', preparing: 'ready' }

export default function RestaurantDashboard({ onBack }: { onBack: () => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [orders, setOrders] = useState<Order[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [loggedIn, setLoggedIn] = useState(false)

  async function loadOrders() {
    setLoading(true); setError('')
    try {
      const response = await api.get('/restaurants/owner/orders')
      setOrders(response.data)
      setLoggedIn(true)
    } catch (e: any) {
      setError(e.response?.data?.error?.message || 'Orders load nahi hue. Restaurant owner account se login karein.')
    } finally { setLoading(false) }
  }

  async function login(e: React.FormEvent) {
    e.preventDefault(); setLoading(true); setError('')
    try {
      const response = await axios.post(`${import.meta.env.VITE_API_BASE_URL || '/api'}/auth/login`, { email, password })
      localStorage.setItem('tomato_token', response.data.access_token)
      await loadOrders()
    } catch (e: any) {
      setError(e.response?.data?.error?.message || 'Login failed')
    } finally { setLoading(false) }
  }

  async function updateStatus(orderId: number, status: string) {
    setLoading(true); setError(''); setMessage('')
    try {
      await api.patch(`/orders/${orderId}/status`, { status })
      setMessage(`Order #${orderId} updated: ${status}`)
      await loadOrders()
    } catch (e: any) {
      setError(e.response?.data?.error?.message || 'Status update failed')
    } finally { setLoading(false) }
  }

  useEffect(() => { if (localStorage.getItem('tomato_token')) loadOrders() }, [])

  return <section className="restaurant-dashboard">
    <button className="back-button" onClick={onBack}><ArrowLeft size={17}/> Back to customer app</button>
    <div className="rd-heading"><div><span className="eyebrow">TOMATO LIVE · PARTNER</span><h1><Store size={27}/> Restaurant dashboard</h1><p>Incoming orders and preparation status</p></div><button className="rd-refresh" onClick={loadOrders}><RefreshCw size={16}/> Refresh</button></div>
    {!loggedIn && <form className="rd-login" onSubmit={login}><h2>Restaurant owner login</h2><input type="email" placeholder="Owner email" value={email} onChange={e=>setEmail(e.target.value)} required/><input type="password" placeholder="Password" value={password} onChange={e=>setPassword(e.target.value)} required/><button disabled={loading}>{loading ? 'Please wait…' : 'Login and view orders'}</button></form>}
    {error && <p className="rd-error">{error}</p>}{message && <p className="rd-message">{message}</p>}
    {loggedIn && <><div className="rd-summary"><ClipboardList/><strong>{orders.length}</strong><span>Orders for your restaurant(s)</span></div>
      {orders.length === 0 ? <p className="rd-empty">Abhi koi order nahi hai. Pending payment orders yahan processing ke liye nahi aayenge.</p> : <div className="rd-orders">{orders.map(order=><article className="rd-order" key={order.id}><div className="rd-order-top"><strong>Order #{order.id}</strong><span>{order.status.replaceAll('_',' ')}</span></div><p>{order.restaurant_name} · ₹{(order.total_amount_paise/100).toFixed(2)}</p><p>{order.delivery_address}</p>{nextStatus[order.status] && <button disabled={loading} onClick={()=>updateStatus(order.id,nextStatus[order.status])}>{nextStatus[order.status] === 'accepted' ? 'Accept order' : nextStatus[order.status] === 'preparing' ? 'Start preparing' : 'Mark ready'}</button>}</article>)}</div>}
    </>}
  </section>
}
