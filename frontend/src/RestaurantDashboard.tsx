import { useEffect, useState } from 'react'
import axios from 'axios'
import {
  ArrowLeft, RefreshCw, Store, ClipboardList, Utensils,
  Plus, Pencil, Trash2, Eye, EyeOff
} from 'lucide-react'
import './RestaurantDashboard.css'

const photoSrc = (path: string) => `${(import.meta.env.VITE_API_BASE_URL || '').replace(/\/api\/?$/, '')}${path}`

const api = axios.create({ baseURL: import.meta.env.VITE_API_BASE_URL || '/api' })
api.interceptors.request.use((config) => {
  // Keep restaurant-owner auth separate from the customer's session.
  const token = localStorage.getItem('tomato_owner_token') || localStorage.getItem('tomato_token')
  if (token) {
    config.headers = config.headers || {}
    config.headers.Authorization = `Bearer ${token}`
  } else {
    delete config.headers?.Authorization
  }
  return config
})

type Order = {
  id: number
  restaurant_id: number
  restaurant_name: string
  status: string
  total_amount_paise: number
  delivery_address: string
}
type Restaurant = { id: number; name: string; address: string; is_open: boolean }
type MenuItem = {
  id: number
  restaurant_id: number
  name: string
  description?: string | null
  price_paise: number
  is_available: boolean
  photo_url?: string | null
}

const nextStatus: Record<string, string> = {
  placed: 'accepted',
  accepted: 'preparing',
  preparing: 'ready',
}

export default function RestaurantDashboard({ onBack }: { onBack: () => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [orders, setOrders] = useState<Order[]>([])
  const [restaurants, setRestaurants] = useState<Restaurant[]>([])
  const [menu, setMenu] = useState<MenuItem[]>([])
  const [selectedRestaurantId, setSelectedRestaurantId] = useState<number | ''>('')
  const [itemName, setItemName] = useState('')
  const [itemDescription, setItemDescription] = useState('')
  const [itemPrice, setItemPrice] = useState('')
  const [photoFile, setPhotoFile] = useState<File | null>(null)
  const [photoPreview, setPhotoPreview] = useState('')
  const [editingId, setEditingId] = useState<number | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [loggedIn, setLoggedIn] = useState(false)
  const [ownerTheme, setOwnerTheme] = useState(() => localStorage.getItem('tomato_owner_theme') || 'light')
  useEffect(() => { localStorage.setItem('tomato_owner_theme', ownerTheme) }, [ownerTheme])

  async function loadDashboard() {
    setLoading(true)
    setError('')
    try {
      const [orderResponse, restaurantResponse, menuResponse] = await Promise.all([
        api.get('/restaurants/owner/orders'),
        api.get('/restaurants/owner'),
        api.get('/restaurants/owner/menu'),
      ])
      setOrders(orderResponse.data)
      setRestaurants(restaurantResponse.data)
      setMenu(menuResponse.data)
      setSelectedRestaurantId((current) => current || restaurantResponse.data[0]?.id || '')
      setLoggedIn(true)
    } catch (e: any) {
      setLoggedIn(false)
      if (e.response?.status === 401) {
        localStorage.removeItem('tomato_owner_token')
        localStorage.removeItem('tomato_token')
      }
      setError(e.response?.data?.error?.message || e.message || 'Dashboard load nahi hua. Restaurant owner account se login karein.')
    } finally {
      setLoading(false)
    }
  }

  async function login(e: React.FormEvent) {
    e.preventDefault()
    setLoading(true)
    setError('')
    try {
      const response = await api.post('/auth/login', { email, password })
      const accessToken = response.data?.access_token
      if (typeof accessToken !== 'string' || !accessToken.trim()) {
        throw new Error('Login response did not contain an access token.')
      }
      // Store the owner token independently so an old customer token cannot
      // accidentally be sent to protected restaurant menu endpoints.
      localStorage.setItem('tomato_owner_token', accessToken)
      localStorage.setItem('tomato_token', accessToken)
      setPassword('')
      await loadDashboard()
    } catch (e: any) {
      setError(e.response?.data?.error?.message || 'Login failed')
    } finally {
      setLoading(false)
    }
  }

  function resetItemForm() {
    setEditingId(null)
    setItemName('')
    setItemDescription('')
    setItemPrice('')
    setPhotoFile(null)
    setPhotoPreview('')
  }

  async function saveMenuItem(e: React.FormEvent) {
    e.preventDefault()
    if (!selectedRestaurantId) {
      setError('Pehle restaurant select karein.')
      return
    }
    const price = Number(itemPrice)
    if (!Number.isFinite(price) || price <= 0) {
      setError('Valid price enter karein.')
      return
    }
    setLoading(true)
    setError('')
    setMessage('')
    try {
      let savedItemId = editingId
      if (editingId !== null) {
        await api.patch(`/menu/${editingId}`, {
          name: itemName.trim(),
          description: itemDescription.trim() || null,
          price_paise: Math.round(price * 100),
        })
        setMessage('Menu item updated.')
      } else {
        const created = await api.post('/menu', {
          restaurant_id: Number(selectedRestaurantId),
          name: itemName.trim(),
          description: itemDescription.trim() || null,
          price_paise: Math.round(price * 100),
        })
        savedItemId = created.data.id
        setMessage('New menu item added.')
      }
      if (photoFile && savedItemId !== null) {
        const formData = new FormData()
        formData.append('photo', photoFile)
        await api.post(`/menu/${savedItemId}/photo`, formData)
      }
      resetItemForm()
      const response = await api.get('/restaurants/owner/menu')
      setMenu(response.data)
    } catch (e: any) {
      setError(e.response?.data?.error?.message || 'Menu item save nahi hua.')
    } finally {
      setLoading(false)
    }
  }

  function startEdit(item: MenuItem) {
    setEditingId(item.id)
    setSelectedRestaurantId(item.restaurant_id)
    setItemName(item.name)
    setItemDescription(item.description || '')
    setItemPrice((item.price_paise / 100).toFixed(2))
    setPhotoFile(null)
    setPhotoPreview('')
    setError('')
    setMessage('')
  }

  async function toggleAvailability(item: MenuItem) {
    setLoading(true)
    setError('')
    setMessage('')
    try {
      await api.patch(`/menu/${item.id}`, { is_available: !item.is_available })
      const response = await api.get('/restaurants/owner/menu')
      setMenu(response.data)
      setMessage(item.is_available ? 'Item marked unavailable.' : 'Item is now available.')
    } catch (e: any) {
      setError(e.response?.data?.error?.message || 'Availability update failed.')
    } finally {
      setLoading(false)
    }
  }

  async function deleteItem(item: MenuItem) {
    if (!window.confirm(`Delete "${item.name}" from menu?`)) return
    setLoading(true)
    setError('')
    setMessage('')
    try {
      await api.delete(`/menu/${item.id}`)
      setMenu((current) => current.filter((x) => x.id !== item.id))
      if (editingId === item.id) resetItemForm()
      setMessage('Menu item deleted.')
    } catch (e: any) {
      setError(e.response?.data?.error?.message || 'Menu item delete nahi hua.')
    } finally {
      setLoading(false)
    }
  }

  async function updateStatus(orderId: number, status: string) {
    setLoading(true)
    setError('')
    setMessage('')
    try {
      await api.patch(`/orders/${orderId}/status`, { status })
      setMessage(`Order #${orderId} updated: ${status}`)
      const response = await api.get('/restaurants/owner/orders')
      setOrders(response.data)
    } catch (e: any) {
      setError(e.response?.data?.error?.message || 'Status update failed')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (localStorage.getItem('tomato_token')) loadDashboard()
  }, [])

  const visibleMenu = menu.filter((item) => item.restaurant_id === Number(selectedRestaurantId))

  return (
    <section className="restaurant-dashboard" data-theme={ownerTheme}>
      <button className="back-button" onClick={onBack}><ArrowLeft size={17} /> Back to customer app</button>
      <div className="rd-heading">
        <div>
          <span className="eyebrow">TOMATO LIVE · PARTNER</span>
          <h1><Store size={27} /> Restaurant dashboard</h1>
          <p>Manage your menu and incoming orders</p>
        </div>
        <div className="rd-heading-actions"><label className="rd-theme-control">Theme<select value={ownerTheme} onChange={(e) => setOwnerTheme(e.target.value)}><option value="light">Light</option><option value="dark">Dark</option><option value="warm">Warm</option></select></label><button className="rd-refresh" onClick={loadDashboard} disabled={loading}><RefreshCw size={16} /> Refresh</button></div>
      </div>

      {!loggedIn && (
        <form className="rd-login" onSubmit={login}>
          <h2>Restaurant owner login</h2>
          <input type="email" placeholder="Owner email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <input type="password" placeholder="Password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          <button disabled={loading}>{loading ? 'Please wait…' : 'Login and view dashboard'}</button>
        </form>
      )}

      {error && <p className="rd-error">{error}</p>}
      {message && <p className="rd-message">{message}</p>}

      {loggedIn && (
        <>
          <section className="rd-menu-panel">
            <div className="rd-section-heading">
              <div><span className="eyebrow">YOUR FOOD CATALOG</span><h2><Utensils size={21} /> Menu management</h2></div>
              <span className="rd-count">{menu.length} items</span>
            </div>
            {restaurants.length > 1 && (
              <label className="rd-restaurant-select">
                Select restaurant
                <select value={selectedRestaurantId} onChange={(e) => { setSelectedRestaurantId(Number(e.target.value)); resetItemForm() }}>
                  {restaurants.map((restaurant) => <option key={restaurant.id} value={restaurant.id}>{restaurant.name}</option>)}
                </select>
              </label>
            )}
            {restaurants.length === 1 && <p className="rd-selected-name">{restaurants[0].name}</p>}

            <form className="rd-menu-form" onSubmit={saveMenuItem}>
              <h3>{editingId === null ? 'Add a new food item' : 'Edit food item'}</h3>
              <input placeholder="Food name (e.g. Paneer Butter Masala)" value={itemName} onChange={(e) => setItemName(e.target.value)} minLength={2} maxLength={160} required />
              <textarea placeholder="Description (optional)" value={itemDescription} onChange={(e) => setItemDescription(e.target.value)} maxLength={500} rows={2} />
              <label className="rd-photo-label">Food photo (JPG, PNG, WebP · max 5 MB)
                <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => {
                  const file = e.target.files?.[0] || null
                  setPhotoFile(file)
                  setPhotoPreview(file ? URL.createObjectURL(file) : '')
                }} />
              </label>
              {photoPreview && <img className="rd-photo-preview" src={photoPreview} alt="Selected food preview" />}
              <input type="number" placeholder="Price in ₹" value={itemPrice} onChange={(e) => setItemPrice(e.target.value)} min="0.01" step="0.01" required />
              <div className="rd-form-actions">
                <button type="submit" disabled={loading || !selectedRestaurantId}><Plus size={16} /> {loading ? 'Saving…' : editingId === null ? 'Add menu item' : 'Save changes'}</button>
                {editingId !== null && <button type="button" className="rd-cancel" onClick={resetItemForm}>Cancel edit</button>}
              </div>
            </form>

            <div className="rd-menu-list">
              {visibleMenu.map((item) => (
                <article className="rd-menu-item" key={item.id}>
                  {item.photo_url && <img className="rd-menu-thumb" src={photoSrc(item.photo_url)} alt={item.name} />}
                  <div className="rd-menu-item-info">
                    <strong>{item.name}</strong>
                    <span>{item.description || 'No description'}</span>
                    <b>₹{(item.price_paise / 100).toFixed(2)}</b>
                    <small className={item.is_available ? 'rd-available' : 'rd-unavailable'}>{item.is_available ? 'Available to customers' : 'Hidden from customers'}</small>
                  </div>
                  <div className="rd-item-actions">
                    <button type="button" title="Edit item" onClick={() => startEdit(item)} disabled={loading}><Pencil size={16} /></button>
                    <button type="button" title={item.is_available ? 'Make unavailable' : 'Make available'} onClick={() => toggleAvailability(item)} disabled={loading}>{item.is_available ? <EyeOff size={16} /> : <Eye size={16} />}</button>
                    <button type="button" title="Delete item" onClick={() => deleteItem(item)} disabled={loading}><Trash2 size={16} /></button>
                  </div>
                </article>
              ))}
              {visibleMenu.length === 0 && <p className="rd-empty">Menu abhi empty hai. Upar form se pehla food item add karein.</p>}
            </div>
          </section>

          <section className="rd-orders-panel">
            <div className="rd-section-heading"><div><span className="eyebrow">LIVE OPERATIONS</span><h2><ClipboardList size={21} /> Incoming orders</h2></div></div>
            <div className="rd-summary"><ClipboardList /><strong>{orders.length}</strong><span>Orders for your restaurant(s)</span></div>
            {orders.length === 0 ? <p className="rd-empty">Abhi koi order nahi hai.</p> : (
              <div className="rd-orders">
                {orders.map((order) => (
                  <article className="rd-order" key={order.id}>
                    <div className="rd-order-top"><strong>Order #{order.id}</strong><span>{order.status.replaceAll('_', ' ')}</span></div>
                    <p>{order.restaurant_name} · ₹{(order.total_amount_paise / 100).toFixed(2)}</p>
                    <p>{order.delivery_address}</p>
                    {nextStatus[order.status] && <button disabled={loading} onClick={() => updateStatus(order.id, nextStatus[order.status])}>{nextStatus[order.status] === 'accepted' ? 'Accept order' : nextStatus[order.status] === 'preparing' ? 'Start preparing' : 'Mark ready'}</button>}
                  </article>
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </section>
  )
}
