/* eslint-disable @typescript-eslint/no-explicit-any */
import { useCallback, useEffect, useState } from "react";
import {
  Activity, CalendarClock, ClipboardCheck, Coins, Gauge, Inbox, LogOut, Orbit, Radar, ScrollText, Settings as Cog, ShieldCheck,
} from "lucide-react";
import { api, fmtDate, getApiUser, setApiUser, User } from "./api";
import { Chip, Kovai, TcsLogo } from "./ui";
import Login from "./pages/Login";
import Queue from "./pages/Queue";
import TaskCockpit from "./pages/TaskCockpit";
import Portfolio from "./pages/Portfolio";
import Scheduler from "./pages/Scheduler";
import Dashboard from "./pages/Dashboard";
import Audit from "./pages/Audit";
import Settings from "./pages/Settings";
import DemoCheck from "./pages/DemoCheck";
import Tokenomics from "./pages/Tokenomics";
import { CopilotDrawer, Orb } from "./Copilot";

export function useHashRoute(): [string[], (to: string) => void] {
  const parse = () => (window.location.hash.replace(/^#\/?/, "") || "").split("/").filter(Boolean);
  const [parts, setParts] = useState(parse());
  useEffect(() => {
    const on = () => setParts(parse());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return [parts, useCallback((to: string) => { window.location.hash = "/" + to; }, [])];
}

const NAV: Record<string, { key: string; label: string; icon: any }[]> = {
  officer: [
    { key: "queue", label: "My Work Queue", icon: Inbox },
    { key: "portfolio", label: "Renewal Radar", icon: Radar },
    { key: "scheduler", label: "Scheduler", icon: CalendarClock },
    { key: "demo", label: "Demo Check", icon: ClipboardCheck },
  ],
  lead: [
    { key: "dashboard", label: "Command Deck", icon: Gauge },
    { key: "queue", label: "Team Queue", icon: Inbox },
    { key: "tokenomics", label: "Tokenomics", icon: Coins },
    { key: "portfolio", label: "Renewal Radar", icon: Radar },
    { key: "scheduler", label: "Scheduler", icon: CalendarClock },
    { key: "audit", label: "Audit & AI Trace", icon: ScrollText },
    { key: "demo", label: "Demo Check", icon: ClipboardCheck },
  ],
  underwriter: [
    { key: "queue", label: "Renewal Tasks", icon: Inbox },
    { key: "portfolio", label: "Renewal Radar", icon: Radar },
  ],
  compliance: [
    { key: "audit", label: "Audit & AI Trace", icon: ScrollText },
    { key: "dashboard", label: "Command Deck", icon: Gauge },
  ],
  admin: [
    { key: "settings", label: "Configuration", icon: Cog },
    { key: "tokenomics", label: "Tokenomics", icon: Coins },
    { key: "scheduler", label: "Scheduler", icon: CalendarClock },
    { key: "portfolio", label: "Renewal Radar", icon: Radar },
    { key: "audit", label: "Audit & AI Trace", icon: ScrollText },
    { key: "demo", label: "Demo Check", icon: ClipboardCheck },
  ],
};

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [health, setHealth] = useState<any>(null);
  const [route, go] = useHashRoute();
  const [tick, setTick] = useState(0); // bump to refresh pages after global actions
  const [copilot, setCopilot] = useState(false);
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setCopilot((v) => !v); }
      if (e.key === "Escape") setCopilot(false);
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, []);

  const loadHealth = useCallback(() => api("/health").then(setHealth).catch(() => setHealth(null)), []);
  useEffect(() => { loadHealth(); const i = setInterval(loadHealth, 15000); return () => clearInterval(i); }, [loadHealth, tick]);

  useEffect(() => {
    if (!getApiUser()) return;
    api<User>("/me").then(setUser).catch(() => setApiUser(""));
  }, []);

  const login = (u: User) => {
    setApiUser(u.id);
    setUser(u);
    go(NAV[u.role][0].key);
  };
  const logout = () => { setApiUser(""); setUser(null); go(""); };

  if (!user) return (<><Bg /><Login onPick={login} health={health} /></>);

  const nav = NAV[user.role] || [];
  const page = route[0] || nav[0]?.key;
  const refresh = () => { setTick((t) => t + 1); };

  let body: JSX.Element;
  let title = nav.find((n) => n.key === page)?.label || "";
  switch (page) {
    case "task": body = <TaskCockpit key={route[1]} taskId={route[1]} user={user} go={go} onChange={refresh} onAsk={() => setCopilot(true)} />; title = "Task Cockpit"; break;
    case "queue": body = <Queue user={user} go={go} tick={tick} onChange={refresh} onAsk={() => setCopilot(true)} initialFocus={route[1]} />; break;
    case "portfolio": body = <Portfolio user={user} go={go} health={health} />; break;
    case "scheduler": body = <Scheduler user={user} onChange={refresh} health={health} />; break;
    case "dashboard": body = <Dashboard user={user} go={go} />; break;
    case "audit": body = <Audit />; break;
    case "tokenomics": body = <Tokenomics user={user} />; title = "Tokenomics · AI usage & cost"; break;
    case "settings": body = <Settings onChange={() => { refresh(); loadHealth(); }} health={health} />; break;
    case "demo": body = <DemoCheck user={user} onChange={() => { refresh(); loadHealth(); }} />; break;
    default: body = <Queue user={user} go={go} tick={tick} onChange={refresh} onAsk={() => setCopilot(true)} />;
  }

  const aiMode = health?.ai?.mode;
  return (
    <>
      <Bg />
      <div className="shell">
        <aside className="side">
          <div className="brand">
            <div className="brand-logo"><div><Orbit size={18} color="#00e5ff" /></div></div>
            <div><h1><Kovai size={19} /></h1><small>Insurance Company</small><small className="brand-sub">MOTO Workbench</small></div>
          </div>
          <div className="nav-label">Navigation</div>
          {nav.map((n) => (
            <div key={n.key} className={`nav-item ${page === n.key || (page === "task" && n.key === "queue") ? "active" : ""}`} onClick={() => go(n.key)}>
              <n.icon size={17} /><span>{n.label}</span>
            </div>
          ))}
          <div className="side-foot">
            <div className="panel" style={{ padding: 12 }}>
              <div className="row" style={{ gap: 10 }}>
                <div className="avatar sm">{user.avatar}</div>
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontWeight: 600, fontSize: 13 }}>{user.name}</div>
                  <div className="role-tag">{user.title}</div>
                </div>
              </div>
            </div>
            <div className="nav-item" onClick={logout}><LogOut size={16} /><span>Switch identity</span></div>
          </div>
        </aside>
        <main className="main">
          <div className="topbar">
            <h2 className="glitch">{title}</h2>
            <span className="crumbs mono">{user.id}</span>
            <div className="spacer" />
            <span className="tcs-chip top-tcs" title="Tata Consultancy Services"><TcsLogo height={22} /></span>
            <div className="telemetry">
              <span className="tele"><CalendarClock size={12} style={{ verticalAlign: -2 }} /> BUSINESS DATE <b>{fmtDate(health?.config?.demo_date)}</b></span>
              <span className="tele">WINDOW <b>{health?.config?.window_min}–{health?.config?.window_max}d</b></span>
              <span className="tele" title={health?.ai?.last_error || ""}>
                <Activity size={12} style={{ verticalAlign: -2 }} /> AI{" "}
                <b style={{ color: aiMode === "live" ? "var(--lime)" : aiMode === "fallback" ? "var(--amber)" : "var(--muted)" }}>
                  {String(health?.ai?.model || health?.ai?.provider || "").replace(/^azure\/genailab-maas-/, "")}
                </b>{" "}
                <Chip tone={aiMode === "live" ? "lime" : aiMode === "fallback" ? "amber" : "slate"}>{aiMode || "?"}</Chip>
              </span>
              <span className="tele"><ShieldCheck size={12} style={{ verticalAlign: -2 }} /> SCOPE <b>{user.role === "officer" ? "OWN POLICIES" : "ALL"}</b></span>
            </div>
          </div>
          <div className="content" key={page + (route[1] || "")}>{body}</div>
        </main>
      </div>
      {!copilot && (
        <button className="orb-launch" onClick={() => setCopilot(true)} title="Ask MOTO (Ctrl+K)">
          <Orb size={40} /><span>ASK MOTO</span><kbd>Ctrl K</kbd>
        </button>
      )}
      <CopilotDrawer open={copilot} onClose={() => setCopilot(false)} user={user} taskId={page === "task" ? route[1] : undefined}
        go={(to) => { go(to); }} />
    </>
  );
}

function Bg() {
  return <div className="bg-fx"><div className="grid" /><div className="scan" /></div>;
}
