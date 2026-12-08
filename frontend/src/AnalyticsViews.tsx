import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Activity, ArrowRight, Check, MapPin, Package, Plus, ShieldCheck, Sparkles, Upload, Users, X, XCircle } from 'lucide-react';
import { api, errorMessage, type Agent, type Item, type User } from './shared';

export function Dashboard({ user }: { user: User }) {
  const [d, setD] = useState<any>(null);
  const [error, setError] = useState('');

  const load = useCallback(() => {
    setError('');
    api.get('/dashboard')
      .then((r) => {
        if (!r.data || typeof r.data !== 'object' || !Array.isArray(r.data.monthly)) {
          setError('Unexpected response from dashboard API.');
          return;
        }
        setD({
          ...r.data,
          recent: Array.isArray(r.data.recent) ? r.data.recent : [],
          agent_activity: Array.isArray(r.data.agent_activity) ? r.data.agent_activity : [],
        });
      })
      .catch((e) => setError(errorMessage(e)));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const pending = d?.pending_verification || 0;
  const unmatched = d?.unmatched || 0;
  const recovered = d?.recovered || 0;
  const hasPieData = recovered + pending + unmatched > 0;
  const pieData = hasPieData
    ? [
        { name: 'Recovered', value: recovered },
        { name: 'Pending verification', value: pending },
        { name: 'Unmatched', value: unmatched },
      ]
    : [{ name: 'No reports yet', value: 1 }];
  const pieColors = hasPieData ? ['#55aa8d', '#e8a74f', '#cbd3e3'] : ['#edf0f5'];

  return (
    <div className="page dashboard">
      <div className="pagehead">
        <div>
          <span className="eyebrow">YOUR CAMPUS SNAPSHOT</span>
          <h1>Welcome back, {d?.name || user.name.split(' ')[0]}</h1>
          <p>Your campus lost and found activity at a glance.</p>
        </div>
        <div className="headactions">
          <Link className="btn secondary" to="/report/lost"><Plus size={16} /> Report lost item</Link>
          <Link className="btn primary" to="/report/found"><Plus size={16} /> Report found item</Link>
        </div>
      </div>

      {error && (
        <div className="error stateerror" role="alert">
          {error}
          <button onClick={load}>Try again</button>
        </div>
      )}

      {!d ? (
        <div className="stats">{[1, 2, 3, 4].map((x) => <div className="stat skeleton" key={x} />)}</div>
      ) : (
        <>
          <div className="stats">
            {[
              ['Lost reports', d.lost, Package, '#edf0ff', unmatched ? `${unmatched} unmatched so far` : 'Your reports', '/my-reports'],
              ['Found reports', d.found, Upload, '#e5f6ef', 'Your reports', '/my-reports'],
              ['Potential matches', d.matches, Sparkles, '#fff4e3', pending ? `${pending} verification pending` : 'Click to inspect', '/matches'],
              ['Successfully recovered', d.recovered, Check, '#f2eafa', 'View recovery history', '/recovery'],
            ].map(([title, count, Icon, color, sub, linkTo]: any) => (
              <Link className="stat statlift" key={title} to={linkTo}>
                <div className="staticon" style={{ background: color }}><Icon size={18} /></div>
                <span>{title}</span>
                <strong>{count}</strong>
                <small>{sub}</small>
              </Link>
            ))}
          </div>

          <div className="analyticsgrid">
            <section className="panel chartpanel">
              <div className="sectionhead">
                <div><h2>Reports over time</h2><p>Monthly lost and found report counts</p></div>
                <span className="livepill"><i /> Live data</span>
              </div>
              <div className="chart">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={d.monthly} barGap={5}>
                    <CartesianGrid stroke="#edf0f5" vertical={false} />
                    <XAxis dataKey="month" axisLine={false} tickLine={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                    <YAxis allowDecimals={false} axisLine={false} tickLine={false} tick={{ fontSize: 10, fill: '#64748b' }} />
                    <Tooltip />
                    <Bar dataKey="lost" name="Lost" fill="#566bc8" radius={[5, 5, 0, 0]} />
                    <Bar dataKey="found" name="Found" fill="#55aa8d" radius={[5, 5, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <div className="legend"><span><i className="lostkey" /> Lost</span><span><i className="foundkey" /> Found</span></div>
            </section>

            <section className="panel chartpanel">
              <div className="sectionhead">
                <div><h2>Recovery overview</h2><p>Current report and claim state</p></div>
                <span className="charticon"><Activity size={17} /></span>
              </div>
              <div className="recoverybody">
                <div className="donut">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie data={pieData} dataKey="value" innerRadius={53} outerRadius={72} stroke="none">
                        {pieColors.map((c, idx) => <Cell key={`${c}-${idx}`} fill={c} />)}
                      </Pie>
                      {hasPieData && <Tooltip />}
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="donutcenter"><strong>{recovered}</strong><small>recovered</small></div>
                </div>
                <div className="recoverylegend">
                  <p><i className="foundkey" />Successfully recovered <b>{recovered}</b></p>
                  <p><i className="pendingkey" />Pending verification <b>{pending}</b></p>
                  <p><i className="mutedkey" />Unmatched reports <b>{unmatched}</b></p>
                </div>
              </div>
            </section>
          </div>

          <div className="dashboardlower">
            <section className="panel recentpanel">
              <div className="sectionhead">
                <div><h2>Recent reports</h2><p>Your latest lost and found items</p></div>
                <Link to="/my-reports">Manage all <ArrowRight size={15} /></Link>
              </div>
              {d.recent.length ? (
                <div className="recentlist">
                  {d.recent.map((item: Item) => (
                    <Link className="reportrow" to="/my-reports" key={item.id}>
                      <div className="rowthumb">{item.image_url ? <img src={item.image_url} alt={item.name} /> : <Package size={20} />}</div>
                      <div className="rowmain"><strong>{item.name}</strong><small>{item.category} <span>·</span> <MapPin size={12} />{item.location}</small></div>
                      <span className={`kindbadge ${item.kind}`}>{item.kind}</span>
                      <span className="rowdate">{new Date(item.occurred_at).toLocaleDateString()}</span>
                      <span className="statusbadge">{item.status}</span>
                    </Link>
                  ))}
                </div>
              ) : (
                <div className="empty">
                  <span><Package size={24} /></span>
                  <h3>No reports yet</h3>
                  <p>Start with a few details. We’ll search for possible connections.</p>
                  <div className="emptyactions">
                    <Link className="btn primary" to="/report/lost">Report lost item</Link>
                    <Link className="btn secondary" to="/report/found">Report found item</Link>
                  </div>
                </div>
              )}
            </section>
            <ActivityWidget logs={d.agent_activity} />
          </div>
        </>
      )}
    </div>
  );
}

function ActivityWidget({ logs }: { logs: Agent[] }) {
  return (
    <section className="panel activitypanel">
      <div className="sectionhead">
        <div><h2>AI Matching Activity</h2><p>Latest recorded analysis events</p></div>
        <Activity size={17} />
      </div>
      {logs?.length ? (
        <div className="activitylist">
          {logs.slice(0, 6).map((a, i) => (
            <div className="activityrow" key={`${a.agent}-${i}`}>
              <span className={`activitydot ${a.status === 'completed' ? 'done' : ''}`} />
              <div><strong>{a.agent}</strong><small>{a.summary}</small></div>
              <em>{a.status.replace(/_/g, ' ')}</em>
            </div>
          ))}
        </div>
      ) : (
        <div className="activityempty">
          <Sparkles size={21} />
          <strong>No agent activity recorded yet</strong>
          <p>Matching activity appears after a report is compared with another report.</p>
        </div>
      )}
    </section>
  );
}

export function AdminDashboard({ onAction }: { onAction?: () => void }) {
  const [stats, setStats] = useState<any>(null);
  const [claims, setClaims] = useState<any[]>([]);
  const [reports, setReports] = useState<Item[]>([]);
  const [analytics, setAnalytics] = useState<any>(null);
  const [tab, setTab] = useState<'claims' | 'reports' | 'logs'>('claims');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const load = useCallback(() => {
    setLoading(true);
    setError('');
    Promise.all([
      api.get('/admin/dashboard'),
      api.get('/admin/claims'),
      api.get('/admin/reports'),
      api.get('/admin/analytics'),
    ])
      .then(([d, c, r, a]) => {
        setStats(d.data);
        setClaims(c.data.claims || []);
        setReports(r.data.reports || []);
        setAnalytics(a.data);
      })
      .catch((e) => setError(errorMessage(e)))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const reviewClaim = async (id: number, decision: 'approve' | 'reject') => {
    try {
      await api.put(`/admin/claims/${id}/review`, { decision });
      setNotice(`Claim ${decision === 'approve' ? 'approved' : 'rejected'}.`);
      load();
      onAction?.();
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  return (
    <div className="page">
      <div className="pagehead">
        <div>
          <span className="eyebrow">ADMINISTRATOR CONSOLE</span>
          <h1>Platform Operations &amp; Claim Review</h1>
          <p>Monitor campus reports, review ownership claims, and inspect agent execution logs.</p>
        </div>
      </div>

      {notice && <div className="notice">{notice}<button type="button" onClick={() => setNotice('')}><X size={14} /></button></div>}
      {error && <div className="error stateerror" role="alert">{error}<button onClick={load}>Try again</button></div>}

      {loading || !stats ? (
        <div className="stats">{[1, 2, 3, 4].map((x) => <div className="stat skeleton" key={x} />)}</div>
      ) : (
        <>
          <div className="stats">
            {[
              ['Registered users', stats.users, Users, '#edf0ff'],
              ['Total reports', stats.reports, Package, '#e5f6ef'],
              ['Pending claims', stats.pending_claims, ShieldCheck, '#fff4e3'],
              ['Successful recoveries', stats.recoveries, Check, '#f2eafa'],
            ].map(([title, count, Icon, color]: any) => (
              <div className="stat" key={title}>
                <div className="staticon" style={{ background: color }}><Icon size={18} /></div>
                <span>{title}</span>
                <strong>{count}</strong>
                <small>Platform total</small>
              </div>
            ))}
          </div>

          {analytics?.categories?.length > 0 && (
            <section className="panel chartpanel" style={{ marginTop: 18 }}>
              <div className="sectionhead">
                <div><h2>Reports by category</h2><p>Lost vs found distribution across categories</p></div>
              </div>
              <div className="chart">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={analytics.categories} barGap={5}>
                    <CartesianGrid stroke="#edf0f5" vertical={false} />
                    <XAxis dataKey="category" axisLine={false} tickLine={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                    <YAxis allowDecimals={false} axisLine={false} tickLine={false} tick={{ fontSize: 10, fill: '#64748b' }} />
                    <Tooltip />
                    <Bar dataKey="lost" name="Lost" fill="#566bc8" radius={[5, 5, 0, 0]} />
                    <Bar dataKey="found" name="Found" fill="#55aa8d" radius={[5, 5, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>
          )}

          <div className="browsecontrols" style={{ marginTop: 24 }}>
            <div className="kindtabs">
              <button className={tab === 'claims' ? 'selected' : ''} onClick={() => setTab('claims')}>Verification claims ({claims.length})</button>
              <button className={tab === 'reports' ? 'selected' : ''} onClick={() => setTab('reports')}>All reports ({reports.length})</button>
              <button className={tab === 'logs' ? 'selected' : ''} onClick={() => setTab('logs')}>Agent logs</button>
            </div>
          </div>

          {tab === 'claims' && (
            <div className="notif-list">
              {claims.length ? claims.map((c) => (
                <article className="panel notif-card" key={c.id}>
                  <div>
                    <div className="notif-card-top">
                      <strong>{c.lost?.name} ↔ {c.found?.name} ({c.score}%)</strong>
                      <span className="statusbadge">{c.status}</span>
                    </div>
                    <p>Claimant: {c.claimant?.name} ({c.claimant?.email})</p>
                    <small>Prompt: {c.question}</small>
                  </div>
                  {c.status === 'Under Admin Review' && (
                    <div className="notif-card-actions">
                      <button className="btn primary" onClick={() => reviewClaim(c.id, 'approve')}><Check size={14} /> Approve</button>
                      <button className="btn secondary" onClick={() => reviewClaim(c.id, 'reject')}><XCircle size={14} /> Reject</button>
                    </div>
                  )}
                </article>
              )) : (
                <div className="empty">
                  <span><Package size={24} /></span>
                  <h3>No verification claims</h3>
                  <p>Submitted ownership verification requests will appear here for review.</p>
                </div>
              )}
            </div>
          )}

          {tab === 'reports' && (
            <div className="notif-list">
              {reports.map((r) => (
                <article className="panel notif-card" key={r.id}>
                  <div>
                    <div className="notif-card-top">
                      <strong>{r.name}</strong>
                      <span className={`kindbadge ${r.kind}`}>{r.kind.toUpperCase()}</span>
                    </div>
                    <p>{r.category} · {r.location} · Status: {r.status}</p>
                    <small>Owner: {r.owner?.name} ({r.owner?.email})</small>
                  </div>
                </article>
              ))}
            </div>
          )}

          {tab === 'logs' && (
            <div className="panel">
              <ActivityWidget logs={analytics?.logs || []} />
            </div>
          )}
        </>
      )}
    </div>
  );
}
