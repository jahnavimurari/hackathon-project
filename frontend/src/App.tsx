import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react';
import { Link, NavLink, Navigate, Route, Routes, useLocation, useNavigate, useParams } from 'react-router-dom';
import {
  ArrowRight, Bell, Check, CheckCircle2, ChevronDown, CircleHelp, Clock3,
  Eye, Filter, History, Image as ImageIcon, LogOut, MapPin, Menu, Package, Plus,
  Search, ShieldCheck, Sparkles, Trash2, Upload, X,
} from 'lucide-react';
import RouteErrorBoundary from './RouteErrorBoundary';
import { api, categories, errorMessage, type Agent, type Item, type User } from './shared';

const Dashboard = lazy(() => import('./AnalyticsViews').then((m) => ({ default: m.Dashboard })));
const AdminDashboard = lazy(() => import('./AnalyticsViews').then((m) => ({ default: m.AdminDashboard })));
type Match = {
  id: number;
  score: number;
  status: string;
  can_claim: boolean;
  can_confirm_recovery?: boolean;
  verification_status?: string | null;
  lost: Item;
  found: Item;
  explanation?: {
    classification?: string;
    method?: string;
    components?: Record<string, number | null>;
    note?: string;
    agent_activity?: Agent[];
  };
};
type AppNotification = {
  id: number;
  title: string;
  message: string;
  kind: string;
  link: string;
  is_read: boolean;
  created_at: string;
};

function readStoredUser(): User | null {
  try {
    const token = localStorage.getItem('token');
    const raw = localStorage.getItem('user');
    if (!token || !raw || token === 'undefined' || raw === 'undefined') return null;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object' || typeof parsed.name !== 'string') {
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      return null;
    }
    return parsed;
  } catch {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    return null;
  }
}

export default function App() {
  const [user, setUser] = useState<User | null>(readStoredUser);
  const [mobile, setMobile] = useState(false);
  const [menu, setMenu] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<AppNotification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [notice, setNotice] = useState('');
  const location = useLocation();
  const navigate = useNavigate();
  const menuWrapRef = useRef<HTMLDivElement>(null);
  const notifWrapRef = useRef<HTMLDivElement>(null);

  const loadNotifications = useCallback(() => {
    if (!localStorage.getItem('token')) return;
    api.get('/notifications')
      .then((r) => {
        setNotifications(r.data.notifications || []);
        setUnreadCount(r.data.unread_count || 0);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    const handleExpired = () => {
      setUser(null);
      setMenu(false);
      setNotifOpen(false);
      setNotice('Your session expired. Please sign in again.');
      if (window.location.pathname !== '/login') {
        navigate('/login', { replace: true });
      }
    };
    window.addEventListener('foundwise-auth-expired', handleExpired);
    return () => window.removeEventListener('foundwise-auth-expired', handleExpired);
  }, [navigate]);

  useEffect(() => {
    setMobile(false);
    setMenu(false);
    setNotifOpen(false);
    if (user) {
      loadNotifications();
    }
  }, [location.pathname, user, loadNotifications]);

  useEffect(() => {
    const onDocClick = (event: MouseEvent) => {
      const target = event.target as Node;
      if (menuWrapRef.current && !menuWrapRef.current.contains(target)) {
        setMenu(false);
      }
      if (notifWrapRef.current && !notifWrapRef.current.contains(target)) {
        setNotifOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, []);

  const signOut = () => {
    localStorage.removeItem('user');
    localStorage.removeItem('token');
    setUser(null);
    setMenu(false);
    setNotifOpen(false);
    setNotifications([]);
    setUnreadCount(0);
    setNotice('Signed out.');
    navigate('/');
  };

  const openNotification = async (n: AppNotification) => {
    if (!n.is_read) {
      try {
        await api.put(`/notifications/${n.id}/read`);
        setNotifications((prev) => prev.map((item) => (item.id === n.id ? { ...item, is_read: true } : item)));
        setUnreadCount((c) => Math.max(0, c - 1));
      } catch {
        // Ignore read error and still navigate
      }
    }
    setNotifOpen(false);
    navigate(n.link || '/matches');
  };

  const markAllRead = async () => {
    try {
      await api.put('/notifications/read-all');
      setNotifications((prev) => prev.map((item) => ({ ...item, is_read: true })));
      setUnreadCount(0);
    } catch (e) {
      setNotice(errorMessage(e));
    }
  };

  return (
    <div className="app">
      <a className="skiplink" href="#main-content">Skip to content</a>
      <header className="topbar">
        <Link to="/" className="brand" aria-label="Foundwise home">
          <span className="brandmark" aria-hidden="true"><Search size={20} /></span>
          <span>Found<span className="brandlight">wise</span><small>THE LOST &amp; FOUND DETECTIVE</small></span>
        </Link>
        <button className="mobiletoggle" aria-label="Toggle navigation" aria-expanded={mobile} onClick={() => setMobile(!mobile)}>
          <Menu />
        </button>
        <nav aria-label="Main navigation" className={mobile ? 'nav open' : 'nav'}>
          <NavLink to="/dashboard" onClick={() => setMobile(false)}>Dashboard</NavLink>
          <NavLink to="/reports" onClick={() => setMobile(false)}>Browse items</NavLink>
          <NavLink to="/matches" onClick={() => setMobile(false)}>My matches</NavLink>
          {user && <NavLink to="/my-reports" onClick={() => setMobile(false)}>My reports</NavLink>}
          {user?.role === 'admin' && <NavLink to="/admin" onClick={() => setMobile(false)}>Admin</NavLink>}
        </nav>
        <div className="topactions">
          {user ? (
            <>
              <div className="notifwrap" ref={notifWrapRef}>
                <button
                  className="iconbtn notifbtn"
                  title="Notifications"
                  aria-label={`Notifications${unreadCount ? ` (${unreadCount} unread)` : ''}`}
                  aria-expanded={notifOpen}
                  onClick={() => {
                    const next = !notifOpen;
                    setNotifOpen(next);
                    if (next) loadNotifications();
                  }}
                >
                  <Bell size={18} />
                  {unreadCount > 0 && <span className="notifbadge">{unreadCount > 9 ? '9+' : unreadCount}</span>}
                </button>
                {notifOpen && (
                  <div className="notifmenu" role="region" aria-label="Recent notifications">
                    <div className="notifmenu-head">
                      <strong>Notifications</strong>
                      {unreadCount > 0 && (
                        <button type="button" className="textaction" onClick={markAllRead}>Mark all read</button>
                      )}
                    </div>
                    {notifications.length ? (
                      <div className="notifmenu-list">
                        {notifications.slice(0, 5).map((n) => (
                          <button
                            type="button"
                            key={n.id}
                            className={`notifitem ${n.is_read ? '' : 'unread'}`}
                            onClick={() => openNotification(n)}
                          >
                            <strong>{n.title}</strong>
                            <small>{n.message}</small>
                            <span>{new Date(n.created_at).toLocaleDateString()}</span>
                          </button>
                        ))}
                      </div>
                    ) : (
                      <p className="notifempty">No notifications yet. Match updates appear here.</p>
                    )}
                    <Link className="notifall" to="/notifications" onClick={() => setNotifOpen(false)}>
                      View notification center <ArrowRight size={13} />
                    </Link>
                  </div>
                )}
              </div>
              <div className="profilewrap" ref={menuWrapRef}>
                <button className="profilebutton" aria-expanded={menu} aria-haspopup="true" onClick={() => setMenu(!menu)}>
                  <span className="avatar" aria-hidden="true">{user.name.slice(0, 1).toUpperCase()}</span>
                  <span className="profilename">{user.name.split(' ')[0]}</span>
                  <ChevronDown size={14} />
                </button>
                {menu && (
                  <div className="profilemenu">
                    <strong>{user.name}</strong>
                    <small>{user.email}</small>
                    <Link to="/my-reports" onClick={() => setMenu(false)}><Package size={14} /> My reports</Link>
                    <Link to="/recovery" onClick={() => setMenu(false)}><History size={14} /> Recovery history</Link>
                    <Link to="/notifications" onClick={() => setMenu(false)}><Bell size={14} /> Notifications</Link>
                    {user.role === 'admin' && <Link to="/admin" onClick={() => setMenu(false)}><ShieldCheck size={14} /> Admin console</Link>}
                    <button onClick={signOut}><LogOut size={15} /> Sign out</button>
                  </div>
                )}
              </div>
            </>
          ) : (
            <Link to="/login" className="loginlink">Sign in</Link>
          )}
        </div>
      </header>

      {notice && (
        <button className="toast" aria-label={`${notice} Dismiss notification`} onClick={() => setNotice('')}>
          <Check size={16} />{notice}<X size={14} />
        </button>
      )}

      <main id="main-content" tabIndex={-1} aria-label="Page content">
        <RouteErrorBoundary resetKey={location.pathname}>
          <div className="route-stage" key={location.pathname}>
            <Suspense fallback={<div className="page"><div className="stats">{[1, 2, 3, 4].map((x) => <div className="stat skeleton" key={x} />)}</div></div>}>
              <Routes>
                <Route path="/" element={<Landing user={user} />} />
                <Route path="/login" element={user ? <Navigate to="/dashboard" replace /> : <Auth setUser={setUser} />} />
                <Route path="/dashboard" element={user ? <Dashboard user={user} /> : <Navigate to="/login" replace />} />
                <Route path="/report/:kind" element={user ? <Report onSubmitted={loadNotifications} /> : <Navigate to="/login" replace />} />
                <Route path="/reports" element={user ? <Browse /> : <Navigate to="/login" replace />} />
                <Route path="/matches" element={user ? <Matches onDataChange={loadNotifications} /> : <Navigate to="/login" replace />} />
                <Route path="/my-reports" element={user ? <MyReports /> : <Navigate to="/login" replace />} />
                <Route path="/notifications" element={user ? <NotificationsPage onReadChange={loadNotifications} /> : <Navigate to="/login" replace />} />
                <Route path="/recovery" element={user ? <RecoveryHistory /> : <Navigate to="/login" replace />} />
                <Route
                  path="/admin"
                  element={user ? (user.role === 'admin' ? <AdminDashboard onAction={loadNotifications} /> : <Navigate to="/dashboard" replace />) : <Navigate to="/login" replace />}
                />
                <Route path="*" element={<Landing user={user} />} />
              </Routes>
            </Suspense>
          </div>
        </RouteErrorBoundary>
      </main>

      <footer>
        <div className="footbrand">Foundwise <span>© 2026</span></div>
        <p>Helping every lost thing find its way home.</p>
        <span><ShieldCheck size={15} /> Private by design</span>
      </footer>
    </div>
  );
}

function Landing({ user }: { user: User | null }) {
  return (
    <div className="home-page">
      <section className="homehero" aria-labelledby="home-title">
        <div className="homehero-copy">
          <span className="home-kicker"><Sparkles size={14} /> THE CAMPUS LOST &amp; FOUND NETWORK</span>
          <h1 id="home-title">Lost something?<br /><em>Let’s bring it back.</em></h1>
          <p className="home-intro">A better way to report lost belongings, spot possible matches, and reunite people with the things they care about.</p>
          <div className="home-actions">
            <Link className="home-primary" to={user ? '/report/lost' : '/login'}>Report lost item <ArrowRight size={17} /></Link>
            <Link className="home-secondary" to={user ? '/report/found' : '/login'}>Report found item <span>↗</span></Link>
          </div>
          <div className="home-trust">
            <span><ShieldCheck size={16} /> Private by design</span>
            <i />
            <span><Sparkles size={16} /> Every match explained</span>
          </div>
        </div>
        <div className="home-visual" aria-hidden="true">
          <div className="visual-glow" />
          <div className="visual-orbit orbit-a" />
          <div className="visual-orbit orbit-b" />
          <div className="preview-window">
            <div className="preview-top">
              <span className="preview-brand"><span className="preview-mark"><Search size={13} /></span> foundwise</span>
              <span className="preview-live"><i /> CAMPUS NETWORK</span>
            </div>
            <div className="preview-heading">
              <div><small>YOUR ACTIVITY</small><strong>Recent reports</strong></div>
              <span className="preview-menu">•••</span>
            </div>
            <article className="preview-report">
              <span className="preview-item-icon backpack"><Package size={21} /></span>
              <span className="preview-item-copy"><strong>Navy backpack</strong><small><MapPin size={12} /> West Library · Lost</small></span>
              <span className="preview-tag">OPEN</span>
            </article>
            <article className="preview-match">
              <span className="preview-match-icon"><Sparkles size={16} /></span>
              <span><strong>A possible connection</strong><small>Similar place and description</small></span>
              <ArrowRight size={15} />
            </article>
            <div className="preview-foot"><ShieldCheck size={14} /> Personal details stay private until verified</div>
          </div>
          <div className="visual-note note-match">
            <span><span className="note-icon"><Check size={15} /></span><span><strong>Clues connected</strong><small>See why a match fits</small></span></span>
            <ArrowRight size={15} />
          </div>
          <div className="visual-note note-safe">
            <span className="safe-icon"><ShieldCheck size={16} /></span>
            <span><strong>Private by design</strong><small>Ownership is always verified</small></span>
          </div>
          <div className="visual-spark spark-one">✳</div>
          <div className="visual-spark spark-two">✦</div>
        </div>
      </section>
      <section className="home-proof" aria-label="How Foundwise helps">
        <article><span className="proof-icon purple"><Search size={18} /></span><div><strong>One place to look</strong><p>Lost and found reports, organized for your campus.</p></div></article>
        <article><span className="proof-icon coral"><Sparkles size={18} /></span><div><strong>Useful connections</strong><p>Compare the details that help identify a possible match.</p></div></article>
        <article><span className="proof-icon gold"><ShieldCheck size={18} /></span><div><strong>Reunions with care</strong><p>Keep identifying details private through verification.</p></div></article>
      </section>
      <section className="home-process">
        <div className="process-heading">
          <span className="home-kicker">SIMPLE FROM START TO FINISH</span>
          <h2>From missing to<br /><em>back where it belongs.</em></h2>
          <p>Every step is clear, considered, and built around bringing people together.</p>
        </div>
        <div className="process-list">
          <article><span>01</span><div><strong>Share the details</strong><p>Tell your campus what you lost or found.</p></div><ArrowRight size={17} /></article>
          <article><span>02</span><div><strong>Follow the clues</strong><p>Review possible connections and see what lines up.</p></div><ArrowRight size={17} /></article>
          <article><span>03</span><div><strong>Verify and reunite</strong><p>Confirm ownership privately before arranging a handoff.</p></div><ArrowRight size={17} /></article>
        </div>
      </section>
      <section className="home-cta">
        <div>
          <span className="home-kicker">A LITTLE CLOSER TO FOUND</span>
          <h2>Ready to start looking?</h2>
          <p>Post a report and let the campus network help connect the clues.</p>
        </div>
        <Link className="home-primary" to={user ? '/reports' : '/login'}>Explore reports <ArrowRight size={17} /></Link>
      </section>
    </div>
  );
}

function Auth({ setUser }: { setUser: (u: User) => void }) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const nav = useNavigate();

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError('');
    setBusy(true);
    const d = Object.fromEntries(new FormData(e.currentTarget));
    try {
      const r = await api.post(`/auth/${mode}`, d);
      if (!r.data || typeof r.data !== 'object' || typeof r.data.token !== 'string' || !r.data.user?.name) {
        setError('Unexpected response from authentication service.');
        return;
      }
      localStorage.setItem('token', r.data.token);
      localStorage.setItem('user', JSON.stringify(r.data.user));
      setUser(r.data.user);
      nav('/dashboard');
    } catch (x) {
      setError(errorMessage(x));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="authwrap">
      <form className="authcard" onSubmit={submit}>
        <div className="eyebrow">WELCOME TO FOUNDWISE</div>
        <h2>{mode === 'login' ? 'Good to see you.' : 'Create your account.'}</h2>
        <p>Sign in to report, track, and reunite.</p>
        {mode === 'register' && (
          <label>
            Your name
            <input name="name" required placeholder="Jordan Lee" autoComplete="name" />
          </label>
        )}
        <label>
          Email address
          <input name="email" type="email" required placeholder="you@campus.edu" autoComplete="email" />
        </label>
        <label>
          Password
          <input
            name="password"
            type="password"
            minLength={10}
            required
            placeholder="At least 10 characters"
            autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
          />
        </label>
        {error && <div className="error" role="alert">{error}</div>}
        <button className="btn primary full" disabled={busy}>
          {busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'} <ArrowRight size={17} />
        </button>
        <button
          type="button"
          className="switch"
          onClick={() => {
            setError('');
            setMode(mode === 'login' ? 'register' : 'login');
          }}
        >
          {mode === 'login' ? 'New here? Create an account' : 'Already registered? Sign in'}
        </button>
      </form>
    </div>
  );
}

function Browse() {
  const [filters, setFilters] = useState({ q: '', kind: '', category: '', location: '', date_from: '', date_to: '', status: '', sort: 'newest' });
  const [debouncedQ, setDebouncedQ] = useState('');
  const [debouncedLocation, setDebouncedLocation] = useState('');
  const [items, setItems] = useState<Item[]>([]);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selected, setSelected] = useState<Item | null>(null);
  const [showFilters, setShowFilters] = useState(false);

  useEffect(() => {
    const t = setTimeout(() => setDebouncedQ(filters.q), 250);
    return () => clearTimeout(t);
  }, [filters.q]);

  useEffect(() => {
    const t = setTimeout(() => setDebouncedLocation(filters.location), 250);
    return () => clearTimeout(t);
  }, [filters.location]);

  const load = useCallback(() => {
    setLoading(true);
    setError('');
    api.get('/items', {
      params: {
        ...filters,
        q: debouncedQ,
        location: debouncedLocation,
        page,
      },
    })
      .then((r) => {
        if (!Array.isArray(r.data?.items)) {
          setItems([]);
          setError('Unexpected response from reports API.');
          return;
        }
        setItems(r.data.items);
        setPages(Number(r.data.pages) || 1);
        setTotal(Number(r.data.total) || 0);
      })
      .catch((e) => setError(errorMessage(e)))
      .finally(() => setLoading(false));
  }, [filters.kind, filters.category, filters.date_from, filters.date_to, filters.status, filters.sort, debouncedQ, debouncedLocation, page]);

  useEffect(() => {
    load();
  }, [load]);

  const update = (key: string, value: string) => {
    setPage(1);
    setFilters((f) => ({ ...f, [key]: value }));
  };

  return (
    <div className="page browsepage">
      <div className="eyebrow">CAMPUS LOST &amp; FOUND</div>
      <h1>Discover Lost &amp; Found Items</h1>
      <p>Explore reported belongings and help reconnect them with their owners.</p>
      <div className="searchbar">
        <Search size={19} />
        <input
          value={filters.q}
          onChange={(e) => update('q', e.target.value)}
          placeholder="Search by item, description, category, or location"
          aria-label="Search reports"
        />
        <button className="filtertoggle" onClick={() => setShowFilters(!showFilters)}>
          <Filter size={16} />{showFilters ? 'Hide filters' : 'Filters'}
        </button>
      </div>
      <div className="browsecontrols">
        <div className="kindtabs">
          {[['', 'All items'], ['lost', 'Lost'], ['found', 'Found']].map(([v, label]) => (
            <button className={filters.kind === v ? 'selected' : ''} onClick={() => update('kind', v)} key={v}>{label}</button>
          ))}
        </div>
        <label className="sortcontrol">
          Sort
          <select value={filters.sort} onChange={(e) => update('sort', e.target.value)}>
            <option value="newest">Newest first</option>
            <option value="oldest">Oldest first</option>
            <option value="relevant">Most relevant</option>
            <option value="name">Name A–Z</option>
          </select>
        </label>
      </div>

      {showFilters && (
        <div className="filterpanel">
          <label>Category<select value={filters.category} onChange={(e) => update('category', e.target.value)}><option value="">Any category</option>{categories.map((c) => <option key={c}>{c}</option>)}</select></label>
          <label>Location<input value={filters.location} onChange={(e) => update('location', e.target.value)} placeholder="Any campus location" /></label>
          <label>From<input type="date" value={filters.date_from} onChange={(e) => update('date_from', e.target.value)} /></label>
          <label>To<input type="date" value={filters.date_to} onChange={(e) => update('date_to', e.target.value)} /></label>
          <label>Status<select value={filters.status} onChange={(e) => update('status', e.target.value)}><option value="">Any status</option><option>Open</option><option>Matching</option><option>Recovered</option><option>Closed</option></select></label>
          <button
            className="clearfilters"
            onClick={() => {
              setFilters({ q: '', kind: '', category: '', location: '', date_from: '', date_to: '', status: '', sort: 'newest' });
              setPage(1);
            }}
          >
            Clear filters
          </button>
        </div>
      )}

      {error && <div className="error stateerror">{error}<button onClick={load}>Try again</button></div>}
      <div className="resultsline">
        <span>{total} {total === 1 ? 'report' : 'reports'}</span>
        <span>Found-item ownership details stay private.</span>
      </div>

      {loading ? (
        <div className="itemgrid">{[1, 2, 3, 4, 5, 6].map((n) => <div className="itemcard skeletoncard" key={n} />)}</div>
      ) : items.length ? (
        <>
          <div className="itemgrid">{items.map((item) => <ItemCard item={item} key={item.id} onOpen={() => setSelected(item)} />)}</div>
          <div className="pagination">
            <button disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
            <span>Page {page} of {Math.max(pages, 1)}</span>
            <button disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
          </div>
        </>
      ) : (
        <Empty title="No items match these filters" text="Try changing your search or clear the filters to explore all reports." />
      )}

      {selected && <ItemDetails item={selected} onClose={() => setSelected(null)} />}
    </div>
  );
}

function ItemCard({ item, onOpen }: { item: Item; onOpen: () => void }) {
  const [imgFailed, setImgFailed] = useState(false);
  return (
    <article className="itemcard">
      <button className="itemopen" onClick={onOpen} aria-label={`View details for ${item.name}`}>
        <div className={'itemvisual ' + (item.kind === 'found' ? 'greenbg' : 'bluebg')}>
          {item.image_url && !imgFailed ? (
            <img loading="lazy" src={item.image_url} alt={item.name} onError={() => setImgFailed(true)} />
          ) : (
            <span className="noimage"><ImageIcon size={25} /><small>No photo provided</small></span>
          )}
          <span className={`kindbadge ${item.kind}`}>{item.kind.toUpperCase()}</span>
        </div>
        <div className="itembody">
          <div className="itemcat">{item.category} <span>· {item.status}</span></div>
          <h3>{item.name}</h3>
          <p>{item.description}</p>
          <div className="itemmeta">
            <span><MapPin size={14} />{item.location}</span>
            <span><Clock3 size={14} />{new Date(item.occurred_at).toLocaleDateString()}</span>
          </div>
          <span className="viewdetail">View details <ArrowRight size={14} /></span>
        </div>
      </button>
    </article>
  );
}

function ItemDetails({ item, onClose }: { item: Item; onClose: () => void }) {
  const [lostReports, setLostReports] = useState<Item[]>([]);
  const [loadingLost, setLoadingLost] = useState(false);
  const [lostId, setLostId] = useState('');
  const [question, setQuestion] = useState('');
  const [verificationId, setVerificationId] = useState<number | null>(null);
  const [answer, setAnswer] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [imgFailed, setImgFailed] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  useEffect(() => {
    if (item.kind === 'found') {
      setLoadingLost(true);
      api.get('/items/mine')
        .then((r) => setLostReports((r.data.items || []).filter((x: Item) => x.kind === 'lost')))
        .catch(() => {})
        .finally(() => setLoadingLost(false));
    }
  }, [item]);

  async function startClaim() {
    setError('');
    setBusy(true);
    try {
      const r = await api.post(`/items/${item.id}/claim`, { lost_item_id: Number(lostId) });
      setQuestion(r.data.question);
      setVerificationId(r.data.verification_id);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      await api.post(`/verification/${verificationId}/submit`, { answer });
      setDone(true);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modalshade" onMouseDown={onClose}>
      <section className="detailmodal" role="dialog" aria-modal="true" aria-label="Report details" onMouseDown={(e) => e.stopPropagation()}>
        <button className="modalclose" aria-label="Close" onClick={onClose}><X /></button>
        <div className="detailimage">
          {item.image_url && !imgFailed ? (
            <img src={item.image_url} alt={item.name} onError={() => setImgFailed(true)} />
          ) : (
            <ImageIcon size={38} />
          )}
          <span className={`kindbadge ${item.kind}`}>{item.kind.toUpperCase()}</span>
        </div>
        <div className="detailbody">
          <div className="eyebrow">{item.category} · {item.status}</div>
          <h2>{item.name}</h2>
          <p>{item.description}</p>
          <div className="detailfacts">
            <span><MapPin size={15} />{item.location}</span>
            <span><Clock3 size={15} />{new Date(item.occurred_at).toLocaleString()}</span>
          </div>
          {item.kind === 'found' && !done && !verificationId && (
            <div className="claimbox">
              <h3>This might be yours?</h3>
              <p>Choose your lost report to start a private ownership verification. The found item’s identifying details remain hidden.</p>
              {loadingLost ? (
                <small>Loading your lost reports…</small>
              ) : lostReports.length ? (
                <>
                  <select value={lostId} onChange={(e) => setLostId(e.target.value)}>
                    <option value="">Select one of your lost reports</option>
                    {lostReports.map((r) => <option value={r.id} key={r.id}>{r.name} · {r.category}</option>)}
                  </select>
                  <button className="btn primary" disabled={!lostId || busy} onClick={startClaim}>
                    {busy ? 'Starting verification…' : 'Start ownership verification'} <ArrowRight size={15} />
                  </button>
                </>
              ) : (
                <div className="emptyclaim">
                  <p>You don’t have a lost report yet. File one first to verify ownership.</p>
                  <Link className="btn secondary" to="/report/lost" onClick={onClose}>Report a lost item</Link>
                </div>
              )}
            </div>
          )}
          {verificationId && !done && (
            <form className="claimbox" onSubmit={submit}>
              <h3>Answer privately</h3>
              <p>{question}</p>
              <textarea value={answer} onChange={(e) => setAnswer(e.target.value)} minLength={12} required rows={3} placeholder="Describe a private identifying detail." />
              <button className="btn primary" disabled={busy}>{busy ? 'Submitting…' : 'Submit for review'}</button>
            </form>
          )}
          {done && <div className="notice"><Check size={16} /> Submitted for administrator review. Similarity is not proof of ownership.</div>}
          {error && <div className="error">{error}</div>}
        </div>
      </section>
    </div>
  );
}

function Matches({ onDataChange }: { onDataChange?: () => void }) {
  const [data, setData] = useState<Match[]>([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [verify, setVerify] = useState<{ id: number; question: string } | null>(null);
  const [answer, setAnswer] = useState('');
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState('');
  const [detail, setDetail] = useState<Match | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError('');
    api.get('/matches')
      .then((r) => setData(r.data.matches || []))
      .catch((e) => setError(errorMessage(e)))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!verify) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setVerify(null);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [verify]);

  async function claim(id: number) {
    try {
      const r = await api.post(`/matches/${id}/claim`);
      setAnswer('');
      setVerify({ id: r.data.verification_id, question: r.data.question });
      onDataChange?.();
    } catch (e) {
      setToast(errorMessage(e));
    }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!verify) return;
    setBusy(true);
    try {
      await api.post(`/verification/${verify.id}/submit`, { answer });
      setToast('Submitted for administrator review.');
      setVerify(null);
      setAnswer('');
      load();
      onDataChange?.();
    } catch (e) {
      setToast(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  async function confirmRecovery(id: number) {
    const note = window.prompt('Optional handover note (e.g., Picked up at Library desk):', 'Picked up in person and verified.');
    if (note === null) return;
    try {
      await api.post(`/recovery/${id}/confirm`, { handover_note: note });
      setToast('Item marked as successfully recovered!');
      load();
      onDataChange?.();
    } catch (e) {
      setToast(errorMessage(e));
    }
  }

  async function dismiss(id: number) {
    if (!window.confirm('Dismiss this potential match?')) return;
    try {
      await api.post(`/matches/${id}/dismiss`);
      setData((x) => x.filter((m) => m.id !== id));
      setToast('Match dismissed.');
    } catch (e) {
      setToast(errorMessage(e));
    }
  }

  const visibleMatches = data.filter((m) => m.status !== 'Dismissed');

  return (
    <div className="page matchspage">
      <div className="eyebrow"><Sparkles size={14} /> EXPLAINABLE MATCHING</div>
      <h1>Your Potential Matches</h1>
      <p>Our matching workflow compares descriptions, locations, timestamps, and available attributes to surface possible connections.</p>

      {toast && <div className="notice">{toast}<button type="button" onClick={() => setToast('')} aria-label="Dismiss message"><X size={14} /></button></div>}
      {error && <div className="error stateerror" role="alert">{error}<button onClick={load}>Try again</button></div>}

      {verify && (
        <div className="modalshade" onMouseDown={() => setVerify(null)}>
          <form className="verifybox verify-modal" role="dialog" aria-modal="true" aria-label="Ownership verification" onMouseDown={(e) => e.stopPropagation()} onSubmit={submit}>
            <button type="button" className="modalclose" aria-label="Close verification dialog" onClick={() => setVerify(null)}><X /></button>
            <div className="eyebrow">PRIVATE OWNERSHIP CHECK</div>
            <h3>Ownership verification</h3>
            <p>{verify.question}</p>
            <textarea
              value={answer}
              onChange={(e) => setAnswer(e.target.value)}
              minLength={12}
              required
              rows={4}
              placeholder="Provide private details that only the rightful owner would know (at least 12 characters)."
            />
            <button className="btn primary" disabled={busy}>{busy ? 'Submitting…' : 'Submit for review'}</button>
          </form>
        </div>
      )}

      {loading ? (
        <div className="matchskeleton skeleton" />
      ) : visibleMatches.length ? (
        <div className="matcheslist">
          {visibleMatches.map((m) => (
            <MatchCard
              key={m.id}
              match={m}
              onVerify={() => claim(m.id)}
              onRecover={() => confirmRecovery(m.id)}
              onDismiss={() => dismiss(m.id)}
              onDetails={() => setDetail(m)}
            />
          ))}
        </div>
      ) : (
        <div className="empty matchsempty">
          <span><Sparkles size={23} /></span>
          <h3>No potential matches yet.</h3>
          <p>Foundwise is ready to analyse new reports and discover possible connections.</p>
          <div className="emptyactions">
            <Link className="btn primary" to="/report/lost">Report lost item</Link>
            <Link className="btn secondary" to="/report/found">Report found item</Link>
          </div>
          <div className="howmatch">
            <CircleHelp size={17} />
            <span>Possible matches are ranked by similarity. A score is a clue, never proof of ownership.</span>
          </div>
        </div>
      )}

      {detail && (
        <MatchDetail
          match={detail}
          onClose={() => setDetail(null)}
          onVerify={() => {
            setDetail(null);
            claim(detail.id);
          }}
          onRecover={() => {
            setDetail(null);
            confirmRecovery(detail.id);
          }}
        />
      )}
    </div>
  );
}

function MatchCard({
  match: m,
  onVerify,
  onRecover,
  onDismiss,
  onDetails,
}: {
  match: Match;
  onVerify: () => void;
  onRecover: () => void;
  onDismiss: () => void;
  onDetails: () => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const comp = m.explanation?.components || {};
  const classification = m.explanation?.classification || (m.score >= 85 ? 'high' : m.score >= 65 ? 'medium' : 'low');
  const method = (m.explanation?.method || 'rule_based_fallback').replace(/_/g, ' ');
  const note = m.explanation?.note || 'Similarity is not proof of ownership.';
  const parts: [string, number | null | undefined][] = [
    ['Image similarity', comp.image_similarity],
    ['Description similarity', comp.description],
    ['Location compatibility', comp.location],
    ['Time compatibility', comp.time],
    ['Attribute similarity', comp.attributes],
  ];
  const circumference = 2 * Math.PI * 27;
  const safeScore = Math.max(0, Math.min(100, Number(m.score) || 0));

  return (
    <article className="matchvisualcard">
      <div className="matchcompare">
        <CompareItem item={m.lost} side="lost" />
        <div className="connection">
          <span className="connectionline" />
          <div className="matchscore">
            <svg viewBox="0 0 64 64" aria-label={`${safeScore}% similarity`}>
              <circle className="scoretrack" cx="32" cy="32" r="27" />
              <circle
                className="scoreprogress"
                cx="32"
                cy="32"
                r="27"
                strokeDasharray={circumference}
                strokeDashoffset={circumference * (1 - safeScore / 100)}
              />
            </svg>
            <div className="matchscorelabel"><strong>{safeScore}%</strong><small>similarity</small></div>
          </div>
          <span className={`confidence ${classification}`}>{classification} confidence</span>
          <span className="connectionline" />
        </div>
        <CompareItem item={m.found} side="found" />
      </div>

      <div className="matchwhy">
        <button aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
          <span><Sparkles size={16} /> Why this match?</span>
          <ChevronDown size={16} className={expanded ? 'rotated' : ''} />
        </button>
        {expanded && (
          <div className="whybody">
            <div className="scoresgrid">
              {parts.map(([label, value]) => (
                <div className="scorepart" key={label}>
                  <span>{label}</span>
                  <strong>{typeof value === 'number' ? `${value}%` : 'Not available'}</strong>
                  <div className="scorebar"><i style={{ width: `${typeof value === 'number' ? value : 0}%` }} /></div>
                </div>
              ))}
            </div>
            <p>{note} Scoring method: {method}.</p>
            <div className="agentdetails">
              <strong>Agent evaluation</strong>
              {m.explanation?.agent_activity?.map((a, i) => (
                <div key={`${a.agent}${i}`}>
                  <span className={`agentstatus ${a.status}`} />
                  <span><b>{a.agent}</b><small>{a.task} · {a.summary}</small></span>
                  <em>{a.status.replace(/_/g, ' ')}</em>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      <div className="matchactions">
        <button className="textaction" onClick={onDetails}><Eye size={15} /> View Match Details</button>
        <div>
          {m.status !== 'Recovered' && <button className="dismissaction" onClick={onDismiss}>Dismiss</button>}
          {m.can_confirm_recovery ? (
            <button className="btn primary" onClick={onRecover}>Confirm item recovery <Check size={15} /></button>
          ) : m.can_claim ? (
            <button className="btn primary" onClick={onVerify}>Start ownership verification <ArrowRight size={15} /></button>
          ) : (
            <span className="waitclaim">
              {m.status === 'Recovered'
                ? 'Recovered'
                : m.status === 'Approved'
                  ? 'Approved · awaiting owner handover confirmation'
                  : m.status === 'Verification Pending' || m.status === 'Under Admin Review'
                    ? 'Verification in progress'
                    : 'Waiting on the lost-item owner'}
            </span>
          )}
        </div>
      </div>
    </article>
  );
}

function CompareItem({ item, side }: { item: Item; side: string }) {
  const [imgFailed, setImgFailed] = useState(false);
  return (
    <div className="compareitem">
      <div className="compareimg">
        {item.image_url && !imgFailed ? (
          <img loading="lazy" src={item.image_url} alt={item.name} onError={() => setImgFailed(true)} />
        ) : (
          <ImageIcon size={24} />
        )}
        <span className={`kindbadge ${side}`}>{side.toUpperCase()}</span>
      </div>
      <div className="comparetext">
        <strong>{item.name}</strong>
        <small>{item.category}</small>
        <span><MapPin size={12} />{item.location}</span>
        <span><Clock3 size={12} />{new Date(item.occurred_at).toLocaleDateString()}</span>
      </div>
    </div>
  );
}

function MatchDetail({
  match: m,
  onClose,
  onVerify,
  onRecover,
}: {
  match: Match;
  onClose: () => void;
  onVerify: () => void;
  onRecover: () => void;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const classification = (m.explanation?.classification || 'medium').toUpperCase();
  const note = m.explanation?.note || 'Similarity is not proof of ownership.';

  return (
    <div className="modalshade" onMouseDown={onClose}>
      <section className="detailmodal matchmodal" role="dialog" aria-modal="true" aria-labelledby="match-detail-title" onMouseDown={(e) => e.stopPropagation()}>
        <button className="modalclose" aria-label="Close match details" onClick={onClose}><X /></button>
        <div className="eyebrow">MATCH DETAILS · {classification} CONFIDENCE · {m.status.toUpperCase()}</div>
        <h2 id="match-detail-title">{m.score}% similarity</h2>
        <div className="matchcompare modalcompare">
          <CompareItem item={m.lost} side="lost" />
          <CompareItem item={m.found} side="found" />
        </div>
        <p>{note}</p>
        {m.can_confirm_recovery ? (
          <button className="btn primary" onClick={onRecover}>Confirm item recovery</button>
        ) : m.can_claim ? (
          <button className="btn primary" onClick={onVerify}>Start ownership verification</button>
        ) : (
          <div className="notice">{m.status === 'Recovered' ? 'This item has been recovered.' : `Current status: ${m.status}.`}</div>
        )}
      </section>
    </div>
  );
}

function Report({ onSubmitted }: { onSubmitted?: () => void }) {
  const { kind: rawKind } = useParams<{ kind: string }>();
  const kind = rawKind === 'found' ? 'found' : 'lost';
  const nav = useNavigate();

  const [name, setName] = useState('');
  const [category, setCategory] = useState(categories[0]);
  const [description, setDescription] = useState('');
  const [color, setColor] = useState('');
  const [brand, setBrand] = useState('');
  const [locationText, setLocationText] = useState('');
  const [occurredAt, setOccurredAt] = useState('');
  const [imageUrl, setImageUrl] = useState('');

  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadMsg, setUploadMsg] = useState('');
  const [drag, setDrag] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [successMsg, setSuccessMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    setName('');
    setCategory(categories[0]);
    setDescription('');
    setColor('');
    setBrand('');
    setLocationText('');
    setOccurredAt('');
    setImageUrl('');
    setUploadMsg('');
    setSuccessMsg('');
    setErrorMsg('');
  }, [kind]);

  async function uploadFile(file?: File) {
    if (!file) return;
    setUploadMsg('');
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
      setUploadMsg('Choose a JPG, PNG, or WEBP image.');
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      setUploadMsg('Image must be 5 MB or smaller.');
      return;
    }
    setUploading(true);
    setUploadProgress(0);
    try {
      const form = new FormData();
      form.append('file', file);
      const result = await api.post('/uploads', form, {
        onUploadProgress: (e) => {
          if (e.total) setUploadProgress(Math.round((e.loaded / e.total) * 100));
        },
      });
      setImageUrl(result.data.image_url);
      setUploadMsg('Photo uploaded and attached to this report.');
    } catch (e) {
      setUploadMsg(errorMessage(e));
    } finally {
      setUploading(false);
    }
  }

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSuccessMsg('');
    setErrorMsg('');
    setSubmitting(true);
    try {
      const payload = {
        name,
        category,
        description,
        color,
        brand,
        location: locationText,
        occurred_at: new Date(occurredAt).toISOString(),
        image_url: imageUrl.trim(),
      };
      const res = await api.post(`/items/${kind}`, payload);
      const matchesFound = Number(res.data?.matches_found || 0);
      setSuccessMsg(res.data?.message || 'Report saved. We’ll check for possible matches.');
      onSubmitted?.();
      setTimeout(() => nav(matchesFound > 0 ? '/matches' : '/dashboard'), 900);
    } catch (x) {
      setErrorMsg(errorMessage(x));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="page formpage">
      <span className="eyebrow">{kind === 'lost' ? 'HELP US FIND IT' : 'THANK YOU FOR FINDING IT'}</span>
      <h1>{kind === 'lost' ? 'Report a lost item' : 'Report a found item'}</h1>
      <p>Share a few details so we can search for a possible match.</p>

      <form className="reportform" onSubmit={submit}>
        <div className="formgrid">
          <label>
            Item name
            <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={140} placeholder="e.g. Canvas backpack" />
          </label>
          <label>
            Category
            <select value={category} onChange={(e) => setCategory(e.target.value)} required>
              {categories.map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
          <label className="wide">
            Description
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              required
              rows={3}
              maxLength={3000}
              placeholder="Describe what it looks like. Keep private identifying details to yourself."
            />
          </label>
          <label>
            Color
            <input value={color} onChange={(e) => setColor(e.target.value)} maxLength={80} placeholder="e.g. navy blue" />
          </label>
          <label>
            Brand
            <input value={brand} onChange={(e) => setBrand(e.target.value)} maxLength={100} placeholder="If known" />
          </label>
          <label>
            Location
            <input
              value={locationText}
              onChange={(e) => setLocationText(e.target.value)}
              required
              maxLength={180}
              placeholder={kind === 'lost' ? 'Where was it last seen?' : 'Where was it found?'}
            />
          </label>
          <label>
            Date and approximate time
            <input value={occurredAt} onChange={(e) => setOccurredAt(e.target.value)} type="datetime-local" required />
          </label>

          <div className="wide upload-slot">
            <div
              className={`upload-assist ${drag ? 'dragging' : ''}`}
              onDragOver={(e) => {
                e.preventDefault();
                setDrag(true);
              }}
              onDragLeave={() => setDrag(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDrag(false);
                uploadFile(e.dataTransfer.files[0]);
              }}
            >
              <div className="upload-assist-icon"><Upload size={17} /></div>
              <div className="upload-assist-copy">
                <strong>Item photo <small>Optional</small></strong>
                <span>JPG, PNG, WEBP · Max 5 MB</span>
                {uploadMsg && <em role="status">{uploadMsg}</em>}
              </div>
              <label className="uploadpick">
                {uploading ? `Uploading ${uploadProgress}%` : imageUrl ? 'Replace photo' : 'Choose photo'}
                <input type="file" accept="image/jpeg,image/png,image/webp" disabled={uploading} onChange={(e) => uploadFile(e.target.files?.[0])} />
              </label>
              {imageUrl && (
                <div className="upload-thumb">
                  <img src={imageUrl} alt="Uploaded item preview" />
                  <button
                    type="button"
                    aria-label="Remove uploaded photo"
                    onClick={() => {
                      setImageUrl('');
                      setUploadMsg('Photo removed from the report.');
                    }}
                  >
                    ×
                  </button>
                </div>
              )}
              {uploading && <div className="upload-assist-progress"><i style={{ width: `${uploadProgress}%` }} /></div>}
            </div>
          </div>

          <label className="wide">
            Or paste an image URL <span className="muted">(optional)</span>
            <input
              name="image_url"
              type="text"
              value={imageUrl}
              maxLength={500}
              onChange={(e) => setImageUrl(e.target.value)}
              placeholder="https://... or uploaded photo path"
            />
          </label>
        </div>

        <div className="privacy-note">
          <ShieldCheck size={18} />
          <span><strong>Keep identifying details private.</strong> We share sensitive clues only during verification.</span>
        </div>

        {errorMsg && <div className="error" role="alert">{errorMsg}</div>}
        {successMsg && <div className="notice" role="status">{successMsg}</div>}

        <button className="btn primary" disabled={submitting || uploading}>
          {submitting ? 'Submitting report…' : 'Submit report'} <ArrowRight size={16} />
        </button>
      </form>
    </div>
  );
}

function MyReports() {
  const [items, setItems] = useState<Item[]>([]);
  const [kindFilter, setKindFilter] = useState<'all' | 'lost' | 'found'>('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const load = useCallback(() => {
    setLoading(true);
    setError('');
    api.get('/items/mine')
      .then((r) => setItems(r.data.items || []))
      .catch((e) => setError(errorMessage(e)))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const updateStatus = async (item: Item, status: string) => {
    try {
      const r = await api.put(`/items/${item.id}`, { status });
      setItems((prev) => prev.map((x) => (x.id === item.id ? r.data.item : x)));
      setNotice(`"${item.name}" marked as ${status}.`);
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  const remove = async (item: Item) => {
    if (!window.confirm(`Delete "${item.name}"? This also removes related match records.`)) return;
    try {
      await api.delete(`/items/${item.id}`);
      setItems((prev) => prev.filter((x) => x.id !== item.id));
      setNotice(`Deleted "${item.name}".`);
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  const filtered = items.filter((i) => kindFilter === 'all' || i.kind === kindFilter);

  return (
    <div className="page">
      <div className="pagehead">
        <div>
          <span className="eyebrow">YOUR SUBMISSIONS</span>
          <h1>My Reports</h1>
          <p>Track, update, or close the lost and found reports you submitted.</p>
        </div>
        <div className="headactions">
          <Link className="btn secondary" to="/report/lost"><Plus size={16} /> Report lost</Link>
          <Link className="btn primary" to="/report/found"><Plus size={16} /> Report found</Link>
        </div>
      </div>

      <div className="browsecontrols">
        <div className="kindtabs">
          {([['all', 'All reports'], ['lost', 'Lost'], ['found', 'Found']] as const).map(([v, label]) => (
            <button key={v} className={kindFilter === v ? 'selected' : ''} onClick={() => setKindFilter(v)}>{label}</button>
          ))}
        </div>
        <Link className="textaction" to="/recovery"><History size={15} /> Recovery history</Link>
      </div>

      {notice && <div className="notice">{notice}<button type="button" onClick={() => setNotice('')}><X size={14} /></button></div>}
      {error && <div className="error stateerror" role="alert">{error}<button onClick={load}>Try again</button></div>}

      {loading ? (
        <div className="stats">{[1, 2, 3].map((n) => <div className="stat skeleton" key={n} />)}</div>
      ) : filtered.length ? (
        <div className="myreports-list">
          {filtered.map((item) => (
            <article className="panel myreport-card" key={item.id}>
              <div className="rowthumb">{item.image_url ? <img src={item.image_url} alt={item.name} /> : <Package size={20} />}</div>
              <div className="myreport-info">
                <div className="myreport-top">
                  <span className={`kindbadge ${item.kind}`}>{item.kind.toUpperCase()}</span>
                  <span className="statusbadge">{item.status}</span>
                  <small>{item.category}</small>
                </div>
                <h3>{item.name}</h3>
                <p>{item.description}</p>
                <div className="myreport-meta">
                  <span><MapPin size={13} />{item.location}</span>
                  <span><Clock3 size={13} />{new Date(item.occurred_at).toLocaleString()}</span>
                </div>
              </div>
              <div className="myreport-actions">
                {item.status !== 'Recovered' && (
                  <button className="btn secondary" onClick={() => updateStatus(item, 'Recovered')}>
                    <CheckCircle2 size={14} /> Mark recovered
                  </button>
                )}
                {item.status === 'Open' && (
                  <button className="btn secondary" onClick={() => updateStatus(item, 'Closed')}>
                    Close
                  </button>
                )}
                <button className="dismissaction" onClick={() => remove(item)} aria-label={`Delete ${item.name}`}>
                  <Trash2 size={15} /> Delete
                </button>
              </div>
            </article>
          ))}
        </div>
      ) : (
        <Empty title="No reports in this view" text="Submit a lost or found report to start matching." actions />
      )}
    </div>
  );
}

function NotificationsPage({ onReadChange }: { onReadChange?: () => void }) {
  const [items, setItems] = useState<AppNotification[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const navigate = useNavigate();

  const load = useCallback(() => {
    setLoading(true);
    setError('');
    api.get('/notifications')
      .then((r) => setItems(r.data.notifications || []))
      .catch((e) => setError(errorMessage(e)))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const markRead = async (n: AppNotification, go = false) => {
    if (!n.is_read) {
      await api.put(`/notifications/${n.id}/read`);
      setItems((prev) => prev.map((x) => (x.id === n.id ? { ...x, is_read: true } : x)));
      onReadChange?.();
    }
    if (go) navigate(n.link || '/matches');
  };

  const markAll = async () => {
    await api.put('/notifications/read-all');
    setItems((prev) => prev.map((x) => ({ ...x, is_read: true })));
    onReadChange?.();
  };

  return (
    <div className="page">
      <div className="pagehead">
        <div>
          <span className="eyebrow">ALERTS &amp; UPDATES</span>
          <h1>Notifications</h1>
          <p>Stay informed on new potential matches, verification updates, and recoveries.</p>
        </div>
        {items.some((i) => !i.is_read) && (
          <button className="btn secondary" onClick={markAll}><Check size={15} /> Mark all as read</button>
        )}
      </div>

      {error && <div className="error stateerror">{error}<button onClick={load}>Try again</button></div>}

      {loading ? (
        <div className="matchskeleton skeleton" />
      ) : items.length ? (
        <div className="notif-list">
          {items.map((n) => (
            <article key={n.id} className={`panel notif-card ${n.is_read ? '' : 'unread'}`}>
              <div>
                <div className="notif-card-top">
                  <strong>{n.title}</strong>
                  <small>{new Date(n.created_at).toLocaleString()}</small>
                </div>
                <p>{n.message}</p>
              </div>
              <div className="notif-card-actions">
                {!n.is_read && <button className="textaction" onClick={() => markRead(n, false)}>Mark read</button>}
                <button className="btn secondary" onClick={() => markRead(n, true)}>Open <ArrowRight size={14} /></button>
              </div>
            </article>
          ))}
        </div>
      ) : (
        <Empty title="No notifications yet" text="When a match or verification update occurs, it will appear here." />
      )}
    </div>
  );
}

function RecoveryHistory() {
  const [records, setRecords] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get('/recovery/history')
      .then((r) => setRecords(r.data.recoveries || []))
      .catch((e) => setError(errorMessage(e)))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="page">
      <div className="pagehead">
        <div>
          <span className="eyebrow">SUCCESSFUL REUNIONS</span>
          <h1>Recovery History</h1>
          <p>Completed ownership verifications and recovered belongings.</p>
        </div>
        <Link className="btn secondary" to="/matches">View matches</Link>
      </div>

      {error && <div className="error">{error}</div>}
      {loading ? (
        <div className="matchskeleton skeleton" />
      ) : records.length ? (
        <div className="notif-list">
          {records.map((rec) => {
            const title = rec.lost_item?.name || rec.found_item?.name || 'Recovered item';
            const cat = rec.lost_item?.category || rec.found_item?.category || 'Item';
            return (
              <article className="panel notif-card" key={rec.id}>
                <div>
                  <div className="notif-card-top">
                    <strong>{title}</strong>
                    <span className="statusbadge">Recovered</span>
                  </div>
                  <p>{cat} · {rec.handover_note}</p>
                  <small>Recovered on {new Date(rec.recovered_at).toLocaleString()}</small>
                </div>
              </article>
            );
          })}
        </div>
      ) : (
        <Empty title="No recovered items yet" text="Once ownership is verified and handover is confirmed, recoveries appear here." actions />
      )}
    </div>
  );
}

function Empty({ title, text, actions = false }: { title: string; text: string; actions?: boolean }) {
  return (
    <div className="empty">
      <span><Package size={24} /></span>
      <h3>{title}</h3>
      <p>{text}</p>
      {actions && (
        <div className="emptyactions">
          <Link className="btn primary" to="/report/lost">Report lost item</Link>
          <Link className="btn secondary" to="/report/found">Report found item</Link>
        </div>
      )}
    </div>
  );
}

export function UploadAssist() {
  return null;
}
