import { useEffect, useState } from 'react'
import axios from 'axios'
import {
  ShoppingBag, MapPin, Plus, Minus, Trash2, LogIn,
  LogOut, ArrowLeft, Utensils, Clock, Package, X
} from 'lucide-react'
import './App.css'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('tomato_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

type Restaurant = {
  id: number
  name: string
  address: string
  is_open: boolean
}

type MenuItem = {
  id: number
  restaurant_id: number
  name: string
  description?: string
  price_paise: number
  is_available: boolean
}

type CartItem = MenuItem & { quantity: number }

type Order = {
  id: number
  status: string
  total_amount_paise: number
  delivery_address: string
}

function money(paise: number) {
  return `₹${(paise / 100).toFixed(2)}`
}

function App() {
  const [restaurants, setRestaurants] = useState<Restaurant[]>([])
  const [selectedRestaurant, setSelectedRestaurant] = useState<Restaurant | null>(null)
  const [menu, setMenu] = useState<MenuItem[]>([])
  const [cart, setCart] = useState<CartItem[]>([])
  const [token, setToken] = useState(localStorage.getItem('tomato_token') || '')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('')
  const [isRegister, setIsRegister] = useState(false)
  const [showAuth, setShowAuth] = useState(false)
  const [showCart, setShowCart] = useState(false)
  const [address, setAddress] = useState('')
  const [latitude, setLatitude] = useState('')
  const [longitude, setLongitude] = useState('')
  const [order, setOrder] = useState<Order | null>(null)
  const [paymentId, setPaymentId] = useState<number | null>(null)
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [page, setPage] = useState<'home' | 'order'>('home')
  const [tracking, setTracking] = useState<any>(null)
  useEffect(() => {
  const savedOrderId = localStorage.getItem('tomato_order_id')
  const savedPaymentId = localStorage.getItem('tomato_payment_id')

  if (savedPaymentId) {
    setPaymentId(Number(savedPaymentId))
  }

  if (!savedOrderId || !localStorage.getItem('tomato_token')) return

  api.get(`/orders/${savedOrderId}`)
    .then(async (response) => {
      setOrder(response.data)
      setPage('order')
      if (!savedPaymentId && response.data.status === 'pending_payment') {
        try {
          const paymentResponse = await api.post('/payments/initiate', {
            order_id: Number(savedOrderId),
          })
          setPaymentId(paymentResponse.data.id)
          localStorage.setItem('tomato_payment_id', String(paymentResponse.data.id))
        } catch (err: any) {
          setError(err.response?.data?.error?.message || 'Payment start nahi ho paaya. Retry karein.')
        }
      }
    })
    .catch((err) => console.error('Order restore failed:', err))
}, [])
  useEffect(() => {
    loadRestaurants()
  }, [])

  useEffect(() => {
    if (!order || page !== 'order') return

    let active = true

    const loadTracking = async () => {
      try {
        const response = await api.get(`/orders/${order.id}/track`)
        if (active) setTracking(response.data)
      } catch {
        if (active) setTracking(null)
      }
    }

    loadTracking()
    const timer = window.setInterval(loadTracking, 10000)

    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [order, page])

  async function loadRestaurants() {
    setLoading(true)
    setError('')
    try {
      const response = await api.get('/restaurants')
      setRestaurants(response.data)
    } catch (err: any) {
      setError(err.response?.data?.error?.message || 'Restaurants load nahi ho paaye.')
    } finally {
      setLoading(false)
    }
  }

  async function openRestaurant(restaurant: Restaurant) {
    setSelectedRestaurant(restaurant)
    setMenu([])
    setLoading(true)
    setError('')
    try {
      const response = await api.get(`/restaurants/${restaurant.id}/menu`)
      setMenu(response.data)
    } catch (err: any) {
      setError(err.response?.data?.error?.message || 'Menu load nahi ho paaya.')
    } finally {
      setLoading(false)
    }
  }

  async function handleAuth(e: React.FormEvent) {
    e.preventDefault()
    setLoading(true)
    setError('')
    try {
      if (isRegister) {
        await api.post('/auth/register', {
          email,
          full_name: fullName,
          password,
          role: 'customer',
        })
      }

      const response = await api.post('/auth/login', { email, password })
      const newToken = response.data.access_token
      localStorage.setItem('tomato_token', newToken)
      setToken(newToken)
      setShowAuth(false)
      setMessage('Login successful!')
      setPassword('')
    } catch (err: any) {
      setError(err.response?.data?.error?.message || 'Authentication failed. Details check karein.')
    } finally {
      setLoading(false)
    }
  }

  function addToCart(item: MenuItem) {
    if (!selectedRestaurant) return

    if (cart.length > 0 && cart[0].restaurant_id !== selectedRestaurant.id) {
      setError('Ek order mein ek hi restaurant se items add kar sakte hain.')
      return
    }

    setCart((current) => {
      const existing = current.find((x) => x.id === item.id)
      if (existing) {
        return current.map((x) =>
          x.id === item.id ? { ...x, quantity: x.quantity + 1 } : x
        )
      }
      return [...current, { ...item, quantity: 1 }]
    })
    setError('')
  }

  function changeQuantity(id: number, amount: number) {
    setCart((current) =>
      current
        .map((item) =>
          item.id === id ? { ...item, quantity: item.quantity + amount } : item
        )
        .filter((item) => item.quantity > 0)
    )
  }
const visibleRestaurants = restaurants.filter(
  (restaurant) => !restaurant.name.toLowerCase().startsWith('evaluation ')
)
  const total = cart.reduce((sum, item) => sum + item.price_paise * item.quantity, 0)
  const cartCount = cart.reduce((sum, item) => sum + item.quantity, 0)

  function getLocation() {
    if (!navigator.geolocation) {
      setError('Browser geolocation support nahi karta. Coordinates manually enter karein.')
      return
    }

    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLatitude(String(position.coords.latitude))
        setLongitude(String(position.coords.longitude))
        setMessage('Delivery location detected.')
      },
      () => setError('Location permission nahi mili. Coordinates manually enter karein.')
    )
  }

  async function placeOrder() {
    if (!token) {
      setShowAuth(true)
      setError('Order place karne ke liye login karein.')
      return
    }

    if (!address.trim() || !latitude || !longitude) {
      setError('Delivery address aur latitude/longitude fill karein.')
      return
    }

    setLoading(true)
    setError('')
    try {
      const idempotencyKey = crypto.randomUUID()

      const response = await api.post(
        '/orders',
        {
          restaurant_id: selectedRestaurant?.id || cart[0].restaurant_id,
          items: cart.map((item) => ({
            menu_item_id: item.id,
            quantity: item.quantity,
          })),
          delivery_address: address,
          delivery_latitude: Number(latitude),
          delivery_longitude: Number(longitude),
        },
        { headers: { 'Idempotency-Key': idempotencyKey } }
      )

      const newOrder: Order = response.data
      localStorage.setItem('tomato_order_id', String(newOrder.id))
      setOrder(newOrder)
      setCart([])
      setShowCart(false)
      setPage('order')
      setTracking(null)

      const paymentResponse = await api.post('/payments/initiate', {
        order_id: newOrder.id,
      })
      setPaymentId(paymentResponse.data.id)
      localStorage.setItem('tomato_payment_id', String(paymentResponse.data.id))
      setMessage('Order create ho gaya. Ab demo payment select karein.')
    } catch (err: any) {
      setError(err.response?.data?.error?.message || 'Order create nahi ho paaya.')
    } finally {
      setLoading(false)
    }
  }

  async function startPayment() {
    if (!order) return
    setLoading(true)
    setError('')
    try {
      const response = await api.post('/payments/initiate', { order_id: order.id })
      setPaymentId(response.data.id)
      localStorage.setItem('tomato_payment_id', String(response.data.id))
      setMessage('Demo payment ready. Ab successful payment select karein.')
    } catch (err: any) {
      setError(err.response?.data?.error?.message || 'Payment start nahi ho paaya. Retry karein.')
    } finally {
      setLoading(false)
    }
  }

  async function simulatePayment(outcome: 'succeeded' | 'failed') {
    if (!paymentId) return
    setLoading(true)
    setError('')
    try {
      await api.post(`/payments/${paymentId}/simulate`, { outcome })
      if (outcome === 'succeeded') {
        setMessage('Demo payment successful! Order status refresh ho raha hai.')
      } else {
        setMessage('Demo payment failed. Naya order banane se pehle status check karein.')
      }
      const response = await api.get(`/orders/${order?.id}`)
      setOrder(response.data)
    } catch (err: any) {
      setError(err.response?.data?.error?.message || 'Payment simulation failed.')
    } finally {
      setLoading(false)
    }
  }
function goHome() {
  localStorage.removeItem('tomato_order_id')
  localStorage.removeItem('tomato_payment_id')
  setOrder(null)
  setPaymentId(null)
  setTracking(null)
  setPage('home')
  setSelectedRestaurant(null)
}
  function logout() {
    localStorage.removeItem('tomato_token')
    setToken('')
    setMessage('Logged out.')
  }


  return (
    <div className="app">
      <header className="navbar">
        <button className="brand" onClick={goHome}>
          <span className="brand-icon"><Utensils size={22} /></span>
          <span>tomato<span className="brand-light">live</span></span>
        </button>

        <div className="nav-actions">
          {token ? (
            <button className="nav-button" onClick={logout}><LogOut size={17} /> Logout</button>
          ) : (
            <button className="nav-button" onClick={() => setShowAuth(true)}><LogIn size={17} /> Login</button>
          )}
          <button className="cart-button" onClick={() => setShowCart(true)}>
            <ShoppingBag size={19} /> Cart <span>{cartCount}</span>
          </button>
        </div>
      </header>

      <main>
        {page === 'home' && (
          <>
            {!selectedRestaurant ? (
              <>
                <section className="hero">
                  <div className="hero-content">
                    <span className="eyebrow">FRESH FOOD. FAST DELIVERY.</span>
                    <h1>Good food.<br /><span>Good mood.</span></h1>
                    <p>Your favourite meals, delivered fresh to your doorstep.</p>
                    <button className="primary-button" onClick={() => document.getElementById('restaurants')?.scrollIntoView({ behavior: 'smooth' })}>
                      Explore restaurants <ArrowLeft className="arrow-down" size={18} />
                    </button>
                  </div>
                  <div className="hero-art"><div className="food-circle"><span>🍔</span></div><div className="floating-food food-one">🍕</div><div className="floating-food food-two">🥗</div><div className="floating-food food-three">🍟</div></div>
                </section>

                <section className="features">
                  <div><span>⚡</span><strong>Quick ordering</strong><small>Easy and simple checkout</small></div>
                  <div><span>🍅</span><strong>Fresh choices</strong><small>Discover local restaurants</small></div>
                  <div><span>📍</span><strong>Live tracking</strong><small>Follow your order status</small></div>
                </section>

                <section className="restaurant-section" id="restaurants">
                  <div className="section-heading">
                    <div><span className="eyebrow">WHAT'S COOKING?</span><h2>Restaurants near you</h2><p>Choose a restaurant and explore its menu.</p></div>
                    <button className="refresh-button" onClick={loadRestaurants}>Refresh</button>
                  </div>
                  {loading && <p className="notice">Loading restaurants...</p>}
                  <div className="restaurant-grid">
                    {visibleRestaurants.map((restaurant, index) => (
                      <button className="restaurant-card" key={restaurant.id} onClick={() => openRestaurant(restaurant)}>
                        <div className={`restaurant-art art-${index % 4}`}>
                          <span>{['🍛', '🍕', '🥘', '🍜'][index % 4]}</span>
                          <span className="open-label">● Open</span>
                        </div>
                        <div className="restaurant-info">
                          <h3>{restaurant.name}</h3>
                          <p><MapPin size={14} /> {restaurant.address}</p>
                          <span className="menu-link">Explore menu <span>→</span></span>
                        </div>
                      </button>
                    ))}
                  </div>
                  {!loading && restaurants.length === 0 && <p className="notice">Abhi koi open restaurant available nahi hai.</p>}
                </section>
              </>
            ) : (
              <section className="menu-section">
                <button className="back-button" onClick={() => setSelectedRestaurant(null)}><ArrowLeft size={17} /> All restaurants</button>
                <span className="eyebrow">EXPLORE MENU</span>
                <h1>{selectedRestaurant.name}</h1>
                <p className="muted"><MapPin size={15} /> {selectedRestaurant.address}</p>
                {loading && <p className="notice">Loading menu...</p>}
                <div className="menu-grid">
                  {menu.filter((item) => item.is_available).map((item) => (
                    <article className="menu-card" key={item.id}>
                      <div className="menu-emoji">🍽️</div>
                      <div className="menu-info">
                        <h3>{item.name}</h3>
                        <p>{item.description || 'Freshly prepared and delicious.'}</p>
                        <strong>{money(item.price_paise)}</strong>
                      </div>
                      <button className="add-button" onClick={() => addToCart(item)}><Plus size={17} /> Add</button>
                    </article>
                  ))}
                </div>
                {!loading && menu.length === 0 && <p className="notice">Is restaurant ka menu abhi available nahi hai.</p>}
              </section>
            )}
          </>
        )}

        {page === 'order' && order && (
          <section className="order-section">
            <button className="back-button" onClick={goHome}>
              <ArrowLeft size={17} /> Back to restaurants
            </button>
            <div className="order-card">
              <div className="order-success-icon"><Package size={30} /></div>
              <span className="eyebrow">ORDER #{order.id}</span>
              <h1>Your order</h1>
              <div className="order-status"><span>Status</span><strong>{order.status.replaceAll('_', ' ')}</strong></div>
              <div className="order-status"><span>Total</span><strong>{money(order.total_amount_paise)}</strong></div>
              <div className="order-status"><span>Delivery address</span><strong>{order.delivery_address}</strong></div>

              {order.status === 'pending_payment' && (
                <div className="payment-box">
                  <h3>Complete your payment</h3>
                  <p>Demo payment for testing. No real money will be charged.</p>
                  {paymentId ? (
                    <>
                      <button className="primary-button full-button" disabled={loading} onClick={() => simulatePayment('succeeded')}>Simulate successful payment</button>
                      <button className="secondary-button full-button" disabled={loading} onClick={() => simulatePayment('failed')}>Simulate failed payment</button>
                    </>
                  ) : (
                    <button className="primary-button full-button" disabled={loading} onClick={startPayment}>
                      {loading ? 'Please wait...' : 'Start payment'}
                    </button>
                  )}
                </div>
              )}

              <div className="tracking-box">
                <h3><MapPin size={18} /> Rider tracking</h3>
                {tracking ? (
                  <p>Rider location: {JSON.stringify(tracking)}</p>
                ) : (
                  <p>Rider location abhi available nahi hai. Assignment ke baad yahan update hoga.</p>
                )}
                <small><Clock size={13} /> Tracking automatically refreshes every 10 seconds.</small>
              </div>
            </div>
          </section>
        )}
      </main>

      <footer><div className="footer-brand">🍅 tomato<span>live</span></div><p>Good food, delivered with care.</p><small>© 2026 Tomato Live</small></footer>

      {showAuth && (
        <div className="modal-backdrop" onClick={() => setShowAuth(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <button className="close-button" onClick={() => setShowAuth(false)}><X /></button>
            <span className="eyebrow">WELCOME TO TOMATO LIVE</span>
            <h2>{isRegister ? 'Create account' : 'Welcome back'}</h2>
            <form onSubmit={handleAuth}>
              {isRegister && <input placeholder="Full name" value={fullName} onChange={(e) => setFullName(e.target.value)} required />}
              <input type="email" placeholder="Email address" value={email} onChange={(e) => setEmail(e.target.value)} required />
              <input type="password" placeholder="Password" value={password} onChange={(e) => setPassword(e.target.value)} minLength={8} required />
              <button className="primary-button full-button" disabled={loading}>{loading ? 'Please wait...' : isRegister ? 'Create account' : 'Login'}</button>
            </form>
            <p className="switch-auth">{isRegister ? 'Already have an account?' : "Don't have an account?"} <button onClick={() => setIsRegister(!isRegister)}>{isRegister ? 'Login' : 'Register'}</button></p>
          </div>
        </div>
      )}

      {showCart && (
        <div className="modal-backdrop" onClick={() => setShowCart(false)}>
          <div className="modal cart-modal" onClick={(e) => e.stopPropagation()}>
            <button className="close-button" onClick={() => setShowCart(false)}><X /></button>
            <span className="eyebrow">YOUR SELECTION</span>
            <h2>Your cart ({cartCount})</h2>
            {cart.length === 0 ? <p className="notice">Your cart is empty. Add something delicious!</p> : (
              <>
                {cart.map((item) => (
                  <div className="cart-row" key={item.id}>
                    <div><strong>{item.name}</strong><small>{money(item.price_paise)}</small></div>
                    <div className="quantity-control">
                      <button onClick={() => changeQuantity(item.id, -1)}><Minus size={14} /></button>
                      <strong>{item.quantity}</strong>
                      <button onClick={() => changeQuantity(item.id, 1)}><Plus size={14} /></button>
                      <button className="remove-button" onClick={() => changeQuantity(item.id, -item.quantity)}><Trash2 size={15} /></button>
                    </div>
                  </div>
                ))}
                <div className="cart-total"><span>Total</span><strong>{money(total)}</strong></div>
                <div className="checkout-fields">
                  <h3>Delivery details</h3>
                  <textarea placeholder="Full delivery address" value={address} onChange={(e) => setAddress(e.target.value)} />
                  <div className="coordinate-row">
                    <input placeholder="Latitude" value={latitude} onChange={(e) => setLatitude(e.target.value)} />
                    <input placeholder="Longitude" value={longitude} onChange={(e) => setLongitude(e.target.value)} />
                  </div>
                  <button className="location-button" onClick={getLocation}><MapPin size={16} /> Use my current location</button>
                  <button className="primary-button full-button" disabled={loading} onClick={placeOrder}>{loading ? 'Processing...' : `Place order · ${money(total)}`}</button>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {(error || message) && (
        <div className={`toast ${error ? 'toast-error' : ''}`}>
          <span>{error || message}</span>
          <button onClick={() => { setError(''); setMessage('') }}><X size={16} /></button>
        </div>
      )}
    </div>
  )
}

export default App

