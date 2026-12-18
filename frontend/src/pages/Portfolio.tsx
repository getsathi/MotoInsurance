/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useState } from "react";
import { Radar, Table2 } from "lucide-react";
import { api, fmtDate, inr, User } from "../api";
import { Chip, errText, Panel, statusTone, useToast } from "../ui";

export default function Portfolio({ user, go, health }: { user: User; go: (to: string) => void; health: any }) {
  const [ps, setPs] = useState<any[]>([]);
  const [sel, setSel] = useState<string>("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("All");
  const toast = useToast();
  useEffect(() => { api("/policies").then(setPs).catch((e) => toast("err", errText(e))); }, []);
  const min = health?.config?.window_min ?? 30, max = health?.config?.window_max ?? 60;
  const lo = -20, hi = 150;
  const x = (d: number) => `${((Math.max(lo, Math.min(hi, d)) - lo) / (hi - lo)) * 100}%`;
  // spread dots over lanes so a full portfolio stays readable; only in-window / selected dots carry labels
  const lanes = [14, 86, 30, 70, 22, 78, 38, 62, 46, 54];
  const q = query.toLowerCase();
  const rowsShown = ps.filter((p) => (status === "All" || p.status === status) &&
    (!q || `${p.id} ${p.customer_name} ${p.vehicle} ${p.officer_name} ${p.city}`.toLowerCase().includes(q)));
  const statuses = ["All", ...Array.from(new Set(ps.map((p) => p.status)))];

  return (
    <>
      <Panel title="Renewal radar · days to expiry" icon={<Radar size={15} />} glow="cyan"
        right={<span className="hint">Inclusive window <b className="mono" style={{ color: "var(--cyan)" }}>{min}–{max} days</b> from business date {fmtDate(health?.config?.demo_date)}</span>}>
        <div className="track">
          <div className="track-axis" />
          <div className="track-window" style={{ left: x(min), width: `calc(${x(max)} - ${x(min)})` }}><span>ELIGIBLE WINDOW</span></div>
          {[-15, 0, 15, 30, 45, 60, 75, 90, 105, 120, 135, 150].map((t) => <div key={t} className="track-tick" style={{ left: x(t) }}>{t === 0 ? "expiry" : `${t}d`}</div>)}
          {ps.map((p, i) => (
            <div key={p.id} className={`dotp ${p.in_window ? "in" : "out"} ${p.days_to_expiry < 0 ? "past" : ""} ${p.task ? "tasked" : ""}`}
              style={{ left: x(p.days_to_expiry), top: `${p.in_window ? 50 : lanes[i % lanes.length]}%` }}
              onClick={() => { setSel(p.id); setQuery(p.id); }} title={`${p.id} · ${p.customer_name} · ${p.days_to_expiry} days · ${p.status}`}>
              <i />{(p.in_window || sel === p.id) && <b>{p.id.replace("POL-", "")} · {p.days_to_expiry}d</b>}
            </div>
          ))}
        </div>
        <div className="row tiny muted" style={{ gap: 16 }}>
          <span><span style={{ color: "var(--cyan)" }}>●</span> qualifies for an outreach task</span>
          <span><span style={{ color: "var(--dim)" }}>○</span> outside window (skipped)</span>
          <span><span style={{ color: "var(--violet)" }}>●</span> task already in progress (entered the window earlier)</span>
          <span>Edge cases seeded at 29 · 30 · 60 · 61 days</span>
        </div>
      </Panel>

      <Panel title={user.role === "officer" ? "My assigned policies" : "Policy portfolio"} icon={<Table2 size={15} />}
        right={<div className="row">
          <input placeholder="Search policy, customer, vehicle, officer, city…" value={query} onChange={(e) => setQuery(e.target.value)} style={{ width: 300 }} />
          <select value={status} onChange={(e) => setStatus(e.target.value)} style={{ width: 170 }}>{statuses.map((s) => <option key={s}>{s}</option>)}</select>
          <span className="mono tiny muted">{rowsShown.length}/{ps.length}{user.role === "officer" ? " · own" : ""}</span>
        </div>}>
        <table className="t">
          <thead><tr><th>Policy</th><th>Customer</th><th>Vehicle</th><th>Expiry</th><th>Days</th><th>Premium</th><th>IDV</th><th>NCB</th><th>Claims</th><th>Officer</th><th>Policy status</th><th>Task</th></tr></thead>
          <tbody>
            {rowsShown.map((p) => (
              <tr key={p.id} className={`${p.task ? "click" : ""} ${sel === p.id ? "hl" : ""}`} onClick={() => p.task && go(`task/${p.task.task_id}`)}>
                <td className="mono">{p.id}</td>
                <td>{p.customer_name}</td>
                <td className="muted">{p.vehicle} {p.vehicle_year}</td>
                <td className="mono">{fmtDate(p.expiry_date)}</td>
                <td><Chip tone={p.in_window ? "cyan" : p.days_to_expiry < min ? "pink" : "slate"}>{p.days_to_expiry}d</Chip></td>
                <td className="mono">{inr(p.premium)}</td>
                <td className="mono">{inr(p.idv)}</td>
                <td className="mono">{p.ncb}%</td>
                <td className="mono">{p.claims_count}</td>
                <td className="muted">{p.officer_name}</td>
                <td><Chip tone={statusTone(p.status)}>{p.status}</Chip></td>
                <td>{p.task ? <Chip tone={statusTone(p.task.task_state)}>{p.task.task_id}</Chip> : <span className="dim tiny">—</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>
    </>
  );
}
