/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useState } from "react";
import { ChevronRight, ShieldCheck, Sparkles, UserCheck } from "lucide-react";
import { api, fmtDate, User } from "../api";
import { TcsLogo } from "../ui";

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
  const cfg = health?.config;
  return (
    <div className="login">
      <div className="login-top">
        <span className="kovai">ko<b>VAI</b></span>
        <span className="co">Insurance Company</span>
        <span className="sp" />
        <span className="tcs-chip"><TcsLogo height={26} /><small>AI Friday · Season 3</small></span>
      </div>

      <div className="login-main">
        <div className="login-copy">
          <div className="kicker">MOTO · Motor renewal workbench</div>
          <h1>Every renewal found on time. Every decision made by people.</h1>
          <p>AI prepares the briefing, the explainable price and the customer message. Officers and underwriters review, approve and record the outcome, with a full audit trail.</p>
          <div className="login-points">
            <div><Sparkles size={16} /> AI-prepared outreach</div>
            <div><UserCheck size={16} /> Human approval at every step</div>
            <div><ShieldCheck size={16} /> Audited and explainable</div>
          </div>
          <div className="login-meta">
            Business date {fmtDate(cfg?.demo_date)} · renewal window {cfg?.window_min}–{cfg?.window_max} days · AI {health?.ai?.provider ?? "…"}
          </div>
        </div>

        <div className="login-card">
          <header>
            <h2>Sign in to the workbench</h2>
            <p>Demo mode: choose an identity. Production uses enterprise single sign-on.</p>
          </header>
          {err && <div className="callout callout-pink" style={{ margin: 14 }}>Backend not reachable: {err}</div>}
          <div className="persona-list">
            {sorted.map((u) => (
              <button type="button" key={u.id} className="persona-row" onClick={() => onPick(u)}>
                <div className={`avatar${u.role === "officer" ? "" : " ai"}`}>{u.avatar}</div>
                <div style={{ minWidth: 0 }}>
                  <div className="ro">{u.title}</div>
                  <div className="nm">{u.name}</div>
                  <div className="ds">{u.role === "officer" ? `${(u as any).policies} policies · ${(u as any).open_tasks} open tasks`
                    : u.role === "underwriter" ? `${(u as any).open_tasks} renewals awaiting approval` : BLURB[u.id]}</div>
                </div>
                <ChevronRight size={18} className="go" />
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="login-foot">
        <span>koVAI Insurance Company is a fictional insurer created for the AI Friday hackathon demo.</span>
        <span>Photo: Mumbai–Pune Expressway, Nikhil.kawale, <a href="https://commons.wikimedia.org/wiki/File:Mumbai-Pune_Expressway_1.JPG" target="_blank" rel="noreferrer">Wikimedia Commons</a>, CC BY-SA 3.0</span>
      </div>
    </div>
  );
}
