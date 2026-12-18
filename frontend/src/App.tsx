import { useCallback, useEffect, useMemo, useState } from "react";
import { Activity, AlertTriangle, ArrowUpRight, Check, CircleHelp, Clock3, Database, FileSearch, GitCommitHorizontal, LogOut, Plus, Radio, RefreshCw, Search, ShieldCheck, Siren, X } from "lucide-react";

type Evidence = { agent: string; status: string; observations?: any[]; error?: string };
type Report = { summary?: string; root_cause?: { cause?: string; confidence?: string; evidence_refs?: string[]; explanation?: string }; alternative_causes?: any[]; evidence?: Evidence[]; historical_matches?: any[]; recurring_errors?: any[]; affected_requests?: string[]; contradictions?: string[]; limitations?: string[]; recommended_actions?: any[]; approval_status?: string };
type Incident = { incident_id: string; service: string; description: string; priority: string; status: string; created_at?: string; updated_at?: string; plan?: any; report?: Report; timeline?: any[]; audit?: any[] };
type TraceSummary = { trace_count: number; error_count: number; tokens: number; estimated_cost_usd: number; median_latency_ms: number; cache_backend?: string; langfuse_configured?: boolean; circuit_breakers?: Record<string, any> };

const tokenKey = "incidentiq.accessToken";
const base = "";
async function api<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");
  headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`${base}${path}`, {
    ...init,
    headers
  });
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try { const body = await response.json(); detail = body.detail || detail; } catch { /* keep status */ }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

function Badge({ value }: { value: string }) {
  const tone = value.toLowerCase().replaceAll("_", "-");
  return <span className={`badge ${tone}`}>{value.replaceAll("_", " ")}</span>;
}

function App() {
  const [token, setToken] = useState(localStorage.getItem(tokenKey) || "");
  const [user, setUser] = useState("");
  const [password, setPassword] = useState("");
  const [loginError, setLoginError] = useState("");
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [selected, setSelected] = useState<Incident | null>(null);
  const [tab, setTab] = useState<"incidents" | "observability">("incidents");
  const [summary, setSummary] = useState<TraceSummary | null>(null);
  const [traces, setTraces] = useState<any[]>([]);
  const [showCreate, setShowCreate] = useState(false);
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState("MEDIUM");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const reload = useCallback(async (keepSelection = true) => {
    if (!token) return;
    try {
      const list = await api<{ incidents: Incident[] }>("/incidents?limit=100", token);
      setIncidents(list.incidents || []);
      if (keepSelection && selected?.incident_id) {
        const detail = await api<Incident>(`/incidents/${selected.incident_id}`, token);
        setSelected(detail);
      }
      setError("");
    } catch (e) { setError((e as Error).message); }
  }, [token, selected?.incident_id]);

  useEffect(() => { void reload(false); }, [token]);
  useEffect(() => {
    if (!token || tab !== "incidents") return;
    const refresh = async () => {
      try {
        const list = await api<{ incidents: Incident[] }>("/incidents?limit=100", token);
        setIncidents(list.incidents || []);
      } catch (e) { setError((e as Error).message); }
    };
    const timer = window.setInterval(refresh, 4000);
    return () => window.clearInterval(timer);
  }, [token, tab]);
  useEffect(() => {
    if (!token || tab !== "observability") return;
    const load = async () => {
      try {
        const [s, t] = await Promise.all([
          api<TraceSummary>("/observability/summary", token),
          api<{ traces: any[] }>("/observability/traces?limit=100", token)
        ]);
        setSummary(s); setTraces(t.traces || []);
      } catch (e) { setError((e as Error).message); }
    };
    void load();
    const timer = window.setInterval(load, 5000);
    return () => window.clearInterval(timer);
  }, [token, tab]);

  useEffect(() => {
    if (!token || !selected?.incident_id) return;
    const controller = new AbortController();
    let stopped = false;
    const stream = async () => {
      try {
        const response = await fetch(`/incidents/${selected.incident_id}/stream`, {
          headers: { Authorization: `Bearer ${token}`, Accept: "text/event-stream" }, signal: controller.signal
        });
        if (!response.ok || !response.body) return;
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        while (!stopped) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const blocks = buffer.split("\n\n");
          buffer = blocks.pop() || "";
          for (const block of blocks) {
            const eventName = block.split("\n").find(line => line.startsWith("event:"))?.slice(6).trim();
            const data = block.split("\n").filter(line => line.startsWith("data:")).map(line => line.slice(5).trim()).join("\n");
            if (!data) continue;
            try {
              const payload = JSON.parse(data);
              if (eventName === "incident") setSelected(current => current?.incident_id === selected.incident_id ? { ...current, ...payload } : current);
              if (eventName === "audit") setSelected(current => current?.incident_id === selected.incident_id ? { ...current, audit: [...(current.audit || []), payload] } : current);
            } catch { /* ignore incomplete SSE payload */ }
          }
        }
      } catch { /* stream can end when a run reaches a terminal state */ }
    };
    void stream();
    return () => { stopped = true; controller.abort(); };
  }, [token, selected?.incident_id]);

  const counts = useMemo(() => ({
    active: incidents.filter(i => ["queued", "investigating"].includes(i.status)).length,
    approval: incidents.filter(i => i.status === "awaiting_approval").length,
    critical: incidents.filter(i => i.priority === "CRITICAL" && !["resolved", "rejected"].includes(i.status)).length
  }), [incidents]);

  async function login(event: React.FormEvent) {
    event.preventDefault(); setLoginError(""); setBusy(true);
    try {
      const response = await fetch("/auth/token", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username: user, password }) });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || "Sign in failed.");
      localStorage.setItem(tokenKey, body.access_token); setToken(body.access_token); setPassword("");
    } catch (e) { setLoginError((e as Error).message); }
    finally { setBusy(false); }
  }

  async function createIncident(event: React.FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const created = await api<Incident>("/incidents", token, { method: "POST", body: JSON.stringify({ service: "payments", description, priority }) });
      setSelected(created); setShowCreate(false); setDescription(""); setNotice(`Incident ${created.incident_id} created.`); await reload(false);
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  async function investigate() {
    if (!selected) return; setBusy(true); setError("");
    try { const queued = await api<Incident>(`/incidents/${selected.incident_id}/investigate`, token, { method: "POST" }); setSelected({ ...selected, ...queued }); setNotice("Investigation queued. Live progress is connected."); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); void reload(false); }
  }

  async function decide(approved: boolean) {
    if (!selected) return; setBusy(true); setError("");
    try {
      const result = await api<Incident>(`/incidents/${selected.incident_id}/${approved ? "approve" : "reject"}`, token, { method: "POST", body: JSON.stringify({ comment: approved ? "Reviewed in IncidentIQ dashboard" : "Rejected in IncidentIQ dashboard" }) });
      setSelected(result); setNotice(approved ? "Investigation approved." : "Investigation rejected."); await reload();
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  async function remediate(actionId: string) {
    if (!selected || !window.confirm("Run this allowlisted action in the local payment simulator?")) return;
    setBusy(true); setError("");
    try {
      const result = await api<any>(`/incidents/${selected.incident_id}/remediate`, token, { method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ action_id: actionId, acknowledge_local_action: true }) });
      setNotice(result.ok ? "Action completed and health checks passed." : (result.error || "Action did not pass verification.")); await reload();
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  function logout() { localStorage.removeItem(tokenKey); setToken(""); setSelected(null); setIncidents([]); }

  if (!token) return <main className="login-shell"><div className="login-card"><div className="brand-mark"><Activity size={22} /></div><p className="eyebrow">INCIDENT RESPONSE WORKSPACE</p><h1>Welcome to IncidentIQ</h1><p className="muted">Sign in to investigate incidents, review evidence, and approve safe actions.</p><form onSubmit={login} className="stack"><label>Username<input autoComplete="username" value={user} onChange={e => setUser(e.target.value)} required /></label><label>Password<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required /></label>{loginError && <p className="error-text">{loginError}</p>}<button className="primary wide" disabled={busy}>{busy ? "Signing in…" : "Sign in"}<ArrowUpRight size={16} /></button></form><div className="login-foot"><ShieldCheck size={15} /> Protected incident access</div></div></main>;

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><Activity size={20} /></div><div><b>IncidentIQ</b><small>OPERATIONS</small></div></div>
      <div className="workspace-label">WORKSPACE</div>
      <button className={`nav-item ${tab === "incidents" ? "active" : ""}`} onClick={() => setTab("incidents")}><Siren size={17} /> Incident queue</button>
      <button className={`nav-item ${tab === "observability" ? "active" : ""}`} onClick={() => setTab("observability")}><Activity size={17} /> AI observability</button>
      <div className="sidebar-foot"><span className="online-dot" /> API connected <small>v1 · local workspace</small></div>
    </aside>
    <main className="main-area">
      <header className="topbar"><div><p className="eyebrow">INCIDENT MANAGEMENT</p><h1>{tab === "incidents" ? "Incident queue" : "AI observability"}</h1></div><div className="top-actions"><span className="live-chip"><span className="online-dot" /> LIVE</span><button className="icon-button" title="Refresh" onClick={() => void reload()}><RefreshCw size={17} /></button><button className="user-chip" onClick={logout}><span className="avatar">{user.slice(0, 1).toUpperCase() || "O"}</span><span>{user || "Operator"}</span><LogOut size={15} /></button></div></header>
      {notice && <div className="notice"><Check size={16} />{notice}<button onClick={() => setNotice("")}><X size={14} /></button></div>}
      {error && <div className="notice error-notice"><AlertTriangle size={16} />{error}<button onClick={() => setError("")}><X size={14} /></button></div>}

      {tab === "incidents" ? <>
        <section className="stat-grid">
          <div className="stat-card"><div className="stat-icon blue"><Siren size={18} /></div><div><span>Open incidents</span><strong>{incidents.filter(i => !["resolved", "rejected"].includes(i.status)).length}</strong></div><small>All priorities</small></div>
          <div className="stat-card"><div className="stat-icon amber"><Radio size={18} /></div><div><span>Investigating</span><strong>{counts.active}</strong></div><small>Live workflows</small></div>
          <div className="stat-card"><div className="stat-icon violet"><ShieldCheck size={18} /></div><div><span>Needs approval</span><strong>{counts.approval}</strong></div><small>Human review</small></div>
          <div className="stat-card"><div className="stat-icon red"><AlertTriangle size={18} /></div><div><span>Critical</span><strong>{counts.critical}</strong></div><small>Unresolved</small></div>
        </section>
        <section className="content-grid">
          <div className="panel queue-panel">
            <div className="panel-heading"><div><h2>Recent incidents</h2><p>Signal, investigation status, and ownership</p></div><button className="primary" onClick={() => setShowCreate(true)}><Plus size={16} /> New incident</button></div>
            {incidents.length === 0 ? <div className="empty"><div className="empty-icon"><Search size={22} /></div><h3>No incidents yet</h3><p>Create an incident to start an evidence based investigation.</p></div> : <div className="incident-list">{incidents.map(item => <button key={item.incident_id} className={`incident-row ${selected?.incident_id === item.incident_id ? "selected" : ""}`} onClick={() => { setSelected(item); setTab("incidents"); }}><span className={`priority-bar ${item.priority.toLowerCase()}`} /><div className="incident-main"><div className="incident-title"><b>{item.incident_id}</b><Badge value={item.priority} /></div><p>{item.description}</p><div className="incident-meta"><span><Database size={13} />{item.service}</span><span><Clock3 size={13} />{item.created_at ? new Date(item.created_at).toLocaleString() : "Just now"}</span></div></div><Badge value={item.status} /><ArrowUpRight className="row-arrow" size={16} /></button>)}</div>}
          </div>
          <div className="panel detail-panel">
            {!selected ? <div className="empty detail-empty"><div className="empty-icon"><FileSearch size={22} /></div><h3>Select an incident</h3><p>Choose an incident to see its investigation, evidence, and decision history.</p></div> : <>
              <div className="detail-heading"><div><div className="incident-title"><h2>{selected.incident_id}</h2><Badge value={selected.priority} /></div><p>{selected.service} · Updated {selected.updated_at ? new Date(selected.updated_at).toLocaleTimeString() : "now"}</p></div><Badge value={selected.status} /></div>
              <p className="description">{selected.description}</p>
              {selected.status === "created" && <button className="primary wide" onClick={() => void investigate()} disabled={busy}><Radio size={16} /> Start investigation</button>}
              {selected.status === "queued" && <div className="progress-note"><span className="spinner" /> Investigation queued…</div>}
              {selected.status === "investigating" && <div className="progress-note"><span className="spinner" /> Specialists are gathering evidence…</div>}
              {selected.plan && <div className="specialist-strip">{(selected.plan.tasks || []).map((agent: string) => <span key={agent} className="specialist"><span className={`agent-dot ${agent}`} />{agent}</span>)}</div>}
              {selected.report && <>
                <div className="section-divider"><span>ROOT CAUSE ANALYSIS</span><span className="confidence">{selected.report.root_cause?.confidence || "UNCONFIRMED"} CONFIDENCE</span></div>
                <div className="cause-card"><div className="cause-icon"><AlertTriangle size={18} /></div><div><strong>{selected.report.root_cause?.cause || "No root cause established"}</strong><p>{selected.report.summary}</p>{selected.report.root_cause?.evidence_refs?.length ? <div className="refs">{selected.report.root_cause.evidence_refs.map((ref, i) => <code key={i}>{ref}</code>)}</div> : null}</div></div>
                <div className="section-divider"><span>AGENT EVIDENCE</span><span className="sub-count">{selected.report.evidence?.length || 0} sources</span></div>
                <div className="evidence-list">{(selected.report.evidence || []).map((item, i) => <details key={`${item.agent}-${i}`} className="evidence-item"><summary><span className={`agent-dot ${item.agent}`} /><b>{item.agent}</b><Badge value={item.status} />{item.error && <span className="muted">{item.error}</span>}</summary><pre>{JSON.stringify(item.observations || [], null, 2)}</pre></details>)}</div>
                {(selected.report.historical_matches || []).length > 0 && <><div className="section-divider"><span>HISTORICAL KNOWLEDGE</span><span className="sub-count">CITED CONTEXT</span></div><div className="history-list">{selected.report.historical_matches!.map((item, i) => <div className="history-card" key={`${item.citation}-${i}`}><div><FileSearch size={15} /><b>{item.title}</b></div><p>{item.excerpt}</p><code>{item.citation}</code><small>{item.trust_note}</small></div>)}</div></>}
                <div className="section-divider"><span>RECOMMENDED ACTIONS</span><span className="sub-count">Human approval required</span></div>
                <div className="action-list">{(selected.report.recommended_actions || []).map((action, i) => <div className="action-row" key={i}><div><b>{action.action}</b><small>Risk {action.risk} · {action.requires_approval ? "Approval required" : "Review"}</small></div>{action.action_id && selected.status === "approved" && <button className="secondary" disabled={busy} onClick={() => void remediate(action.action_id)}>Execute approved action <ArrowUpRight size={14} /></button>}</div>)}</div>
                {selected.status === "awaiting_approval" && <div className="approval-box"><div><div className="approval-title"><ShieldCheck size={18} /><b>Human decision required</b></div><p>Review evidence and approve or reject this investigation. No change runs automatically.</p></div><div className="approval-actions"><button className="danger-outline" disabled={busy} onClick={() => void decide(false)}><X size={15} /> Reject</button><button className="primary" disabled={busy} onClick={() => void decide(true)}><Check size={15} /> Approve</button></div></div>}
                {selected.report.limitations?.length ? <details className="limitations"><summary><CircleHelp size={15} /> Investigation limitations</summary><ul>{selected.report.limitations.map((text, i) => <li key={i}>{text}</li>)}</ul></details> : null}
              </>}
              <div className="section-divider"><span>LIVE TIMELINE</span><span className="sub-count">Server sent events</span></div>
              <div className="timeline">{[...(selected.audit || [])].slice(-8).reverse().map((item, i) => <div className="timeline-row" key={`${item.audit_id || i}-${item.event}`}><span className="timeline-dot" /><div><b>{item.event?.replaceAll("_", " ")}</b><small>{item.actor} · {item.created_at ? new Date(item.created_at).toLocaleTimeString() : ""}</small></div></div>)}{(selected.timeline || []).slice(-8).reverse().map((item: any, i: number) => <div className="timeline-row" key={`stage-${i}`}><span className="timeline-dot stage" /><div><b>{item.stage?.replaceAll("_", " ") || "workflow"}</b><small>{item.status}{item.elapsed_ms ? ` · ${item.elapsed_ms} ms` : ""}</small></div></div>)}</div>
            </>}
          </div>
        </section>
      </> : <section className="observability-page">
        <div className="panel-heading"><div><h2>Agent execution health</h2><p>Recent local traces and optional Langfuse delivery</p></div><button className="secondary" onClick={() => setTab("observability")}><RefreshCw size={15} /> Refreshing every 5s</button></div>
        <div className="stat-grid obs-grid">
          <div className="stat-card"><div className="stat-icon blue"><Activity size={18} /></div><div><span>Traces</span><strong>{summary?.trace_count ?? 0}</strong></div><small>Last 1,000 spans</small></div>
          <div className="stat-card"><div className="stat-icon red"><AlertTriangle size={18} /></div><div><span>Failures</span><strong>{summary?.error_count ?? 0}</strong></div><small>Recorded errors</small></div>
          <div className="stat-card"><div className="stat-icon violet"><Clock3 size={18} /></div><div><span>Median latency</span><strong>{summary?.median_latency_ms ?? 0}<i>ms</i></strong></div><small>Recent spans</small></div>
          <div className="stat-card"><div className="stat-icon amber"><GitCommitHorizontal size={18} /></div><div><span>Token usage</span><strong>{summary?.tokens ?? 0}</strong></div><small>Estimated ${Number(summary?.estimated_cost_usd || 0).toFixed(5)}</small></div>
        </div>
        <div className="panel trace-panel"><div className="panel-heading"><div><h2>Recent spans</h2><p>Prompts and incident text are excluded from this local ledger</p></div><Badge value={summary?.langfuse_configured ? "langfuse connected" : "local traces"} /></div><div className="trace-table"><div className="trace-header"><span>Operation</span><span>Status</span><span>Duration</span><span>Started</span></div>{traces.length ? traces.map((trace, i) => <div className="trace-row" key={`${trace.trace_id}-${i}`}><b>{trace.name}{trace.specialist ? ` · ${trace.specialist}` : ""}{trace.tool ? ` · ${trace.tool}` : ""}</b><Badge value={trace.status || "ok"} /><span>{trace.duration_ms} ms</span><span>{trace.at ? new Date(trace.at).toLocaleTimeString() : ""}</span></div>) : <div className="empty compact"><Activity size={20} /><p>No traces yet. Run an investigation or assistant query.</p></div>}</div></div>
        <div className="infra-row"><span><Database size={15} /> Cache: <b>{summary?.cache_backend || "memory"}</b></span><span><ShieldCheck size={15} /> Langfuse: <b>{summary?.langfuse_configured ? "configured" : "not configured"}</b></span><span><Radio size={15} /> Circuit breakers: <b>{Object.keys(summary?.circuit_breakers || {}).length} dependencies</b></span></div>
      </section>}
      <footer className="footer"><span>IncidentIQ · Evidence first incident response</span><span>Read only investigation · Approval gated remediation</span></footer>
    </main>
    {showCreate && <div className="modal-backdrop" onMouseDown={e => { if (e.target === e.currentTarget) setShowCreate(false); }}><form className="modal" onSubmit={createIncident}><div className="modal-heading"><div><p className="eyebrow">NEW WORK ITEM</p><h2>Create incident</h2></div><button type="button" className="icon-button" onClick={() => setShowCreate(false)}><X size={18} /></button></div><label>Service<input value="payments" disabled /></label><label>Priority<select value={priority} onChange={e => setPriority(e.target.value)}><option>LOW</option><option>MEDIUM</option><option>HIGH</option><option>CRITICAL</option></select></label><label>Description<textarea minLength={5} maxLength={4000} rows={5} placeholder="Describe the symptoms, affected service, and when the issue started…" value={description} onChange={e => setDescription(e.target.value)} required /></label><div className="modal-foot"><button type="button" className="secondary" onClick={() => setShowCreate(false)}>Cancel</button><button className="primary" disabled={busy || description.trim().length < 5}><Plus size={15} /> Create incident</button></div></form></div>}
  </div>;
}

export default App;
