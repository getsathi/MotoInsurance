/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useState } from "react";
import { Orbit } from "lucide-react";
import { api, fmtDate, User } from "../api";
import { Panel, TcsLogo } from "../ui";

const BLURB: Record<string, string> = {
  "OFF-01": "Owns POL-1001, 1002, 1007, 1010",
  "OFF-02": "Owns POL-1003, 1004, 1008, 1011",
  "OFF-03": "Owns POL-1005, 1006, 1009, 1012",
  "LEAD-01": "Queue ageing, follow-ups, conversion, reassignment",
  "UW-01": "Explainable pricing & risk for renewals",
  "COMP-01": "Full trace of prompts, outputs and officer edits",
  "ADMIN-01": "Window, business date, scheduler, demo reset",
};

export default function Login({ onPick, health }: { onPick: (u: User) => void; health: any }) {
  const [users, setUsers] = useState<User[]>([]);
  const [err, setErr] = useState("");
  useEffect(() => { api<User[]>("/users", { as: "" }).then(setUsers).catch((e) => setErr(String(e))); }, []);
  const order = ["officer", "lead", "underwriter", "compliance", "admin"];
  const sorted = [...users].sort((a, b) => order.indexOf(a.role) - order.indexOf(b.role) || a.id.localeCompare(b.id));
  return (
    <div className="login">
      <div className="login-tcs tcs-chip"><TcsLogo height={34} /><small>AI Friday · Season 3</small></div>
      <div className="login-hero">
        <div className="brand-logo" style={{ width: 64, height: 64, margin: "0 auto", borderRadius: 20 }}>
          <div style={{ width: 52, height: 52, borderRadius: 16 }}><Orbit size={30} color="#00e5ff" /></div>
        </div>
        <h1 className="login-kovai">ko<b>VAI</b></h1>
        <div className="login-company">Insurance Company</div>
        <p>MOTO · AI-assisted motor insurance renewal &amp; customer engagement</p>
        <p className="mono" style={{ marginTop: 10, letterSpacing: 1, textTransform: "none" }}>
          business date {fmtDate(health?.config?.demo_date)} · window {health?.config?.window_min}–{health?.config?.window_max} days · AI {health?.ai?.provider}
        </p>
      </div>
      <div className="hint" style={{ letterSpacing: 3, textTransform: "uppercase" }}>Select identity to enter the workbench</div>
      {err && <div className="callout callout-pink">Backend not reachable: {err}</div>}
      <div className="persona-grid">
        {sorted.map((u) => (
          <Panel key={u.id} className="persona" glow={u.role === "officer" ? "cyan" : "violet"}>
            <div onClick={() => onPick(u)} className="row" style={{ gap: 14, width: "100%", flexWrap: "nowrap" }}>
              <div className="avatar">{u.avatar}</div>
              <div style={{ minWidth: 0 }}>
                <div className="role-tag">{u.title}</div>
                <div style={{ fontWeight: 600, fontSize: 15, margin: "2px 0" }}>{u.name}</div>
                <div className="tiny muted">{u.role === "officer" ? `${(u as any).policies} policies · ${(u as any).open_tasks} open tasks`
                  : u.role === "underwriter" ? `${(u as any).open_tasks} renewals awaiting approval · ${BLURB[u.id]}` : BLURB[u.id]}</div>
              </div>
            </div>
          </Panel>
        ))}
      </div>
    </div>
  );
}
