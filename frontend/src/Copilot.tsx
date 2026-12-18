/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, CornerDownLeft, RotateCcw, Sparkles, X } from "lucide-react";
import { api, User } from "./api";
import { AiBadge, errText } from "./ui";

/** The animated AI core - used for the launcher, the drawer header and the mission brief. */
export function Orb({ size = 56, thinking = false }: { size?: number; thinking?: boolean }) {
  return (
    <div className={`orb ${thinking ? "thinking" : ""}`} style={{ width: size, height: size }}>
      <div className="orb-ring r1" /><div className="orb-ring r2" /><div className="orb-core" /><div className="orb-glint" />
    </div>
  );
}

/** Reveals text progressively, like a model streaming tokens. */
export function TypeOut({ text, speed = 12 }: { text: string; speed?: number }) {
  const [n, setN] = useState(0);
  useEffect(() => {
    setN(0);
    const i = setInterval(() => setN((v) => { if (v >= text.length) { clearInterval(i); return v; } return v + 3; }), speed);
    return () => clearInterval(i);
  }, [text, speed]);
  return <>{text.slice(0, n)}{n < text.length && <span className="caret">▍</span>}</>;
}

type Msg = { role: "user" | "ai"; text: string; res?: any };

const PROMPTS: Record<string, string[]> = {
  officer: ["Who should I call first today, and why?", "Which of my customers face a price increase?", "Summarise my follow-ups", "What add-ons should I pitch?"],
  lead: ["Where is the team at risk of missing renewals?", "Which tasks need attention today?", "Summarise intents captured so far"],
  underwriter: ["Which renewals need underwriter review?", "Explain the riskiest renewal"],
  compliance: ["What did the AI generate today?", "Any renewals that are lapsing?"],
  admin: ["Is the renewal window catching the right policies?", "How many tasks exist and for whom?"],
};
const TASK_PROMPTS = ["Why did the premium change?", "Brief me in 3 lines before the call", "Handle the objection: 'it's too expensive'", "Which add-on fits best and why?"];

export function CopilotDrawer({ open, onClose, user, taskId, go }: { open: boolean; onClose: () => void; user: User; taskId?: string; go: (to: string) => void }) {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs, busy]);
  useEffect(() => { if (open) setTimeout(() => inputRef.current?.focus(), 150); }, [open]);

  const ask = async (question: string) => {
    if (!question.trim() || busy) return;
    setMsgs((m) => [...m, { role: "user", text: question }]);
    setQ(""); setBusy(true);
    try {
      const res = await api("/copilot", { body: { question, task_id: taskId || null } });
      setMsgs((m) => [...m, { role: "ai", text: res.output.answer, res }]);
    } catch (e) {
      setMsgs((m) => [...m, { role: "ai", text: "⚠ " + errText(e) }]);
    } finally { setBusy(false); }
  };
  const prompts = taskId ? TASK_PROMPTS : PROMPTS[user.role] || [];

  return (
    <aside className={`copilot ${open ? "open" : ""}`}>
      <header className="copilot-head">
        <Orb size={38} thinking={busy} />
        <div style={{ flex: 1 }}>
          <div className="glitch" style={{ fontSize: 14 }}>ASK MOTO</div>
          <div className="tiny muted">{taskId ? <>Focused on <b className="mono">{taskId}</b></> : "Your renewal copilot · scoped to your access"}</div>
        </div>
        <button className="icon-btn" title="Clear" onClick={() => setMsgs([])}><RotateCcw size={15} /></button>
        <button className="icon-btn" title="Close (Esc)" onClick={onClose}><X size={16} /></button>
      </header>
      <div className="copilot-body">
        {msgs.length === 0 && (
          <div className="copilot-empty">
            <Orb size={92} />
            <div className="glitch" style={{ marginTop: 18 }}>HOW CAN I HELP, {user.name.split(" ")[0].toUpperCase()}?</div>
            <div className="tiny muted" style={{ margin: "6px 0 16px" }}>Grounded in your policies, claims and tasks. I advise; you decide.</div>
            <div className="prompt-list">
              {prompts.map((p) => <button key={p} className="prompt" onClick={() => ask(p)}><Sparkles size={12} />{p}</button>)}
            </div>
          </div>
        )}
        {msgs.map((m, i) => (
          <div key={i} className={`msg msg-${m.role}`}>
            {m.role === "ai" ? (
              <>
                <div className="msg-text">{i === msgs.length - 1 ? <TypeOut text={m.text} /> : m.text}</div>
                {m.res?.output?.highlights?.length > 0 && (
                  <ul className="msg-hl">{m.res.output.highlights.map((h: string) => <li key={h}>{h}</li>)}</ul>
                )}
                {m.res?.output?.actions?.length > 0 && (
                  <div className="row" style={{ gap: 6, marginTop: 8 }}>
                    {m.res.output.actions.map((a: any) => (
                      <button key={a.task_id + a.label} className="action-chip" onClick={() => { go(`task/${a.task_id}`); }}>
                        {a.label}<ArrowUpRight size={12} />
                      </button>
                    ))}
                  </div>
                )}
                {m.res && <div style={{ marginTop: 8 }}><AiBadge source={m.res.source} model={m.res.model} latency={m.res.latency_ms} /></div>}
              </>
            ) : <div className="msg-text">{m.text}</div>}
          </div>
        ))}
        {busy && <div className="msg msg-ai"><div className="thinking-dots"><span /><span /><span /></div></div>}
        <div ref={endRef} />
      </div>
      {msgs.length > 0 && (
        <div className="row" style={{ gap: 6, padding: "0 14px 8px", flexWrap: "nowrap", overflowX: "auto" }}>
          {prompts.slice(0, 3).map((p) => <button key={p} className="prompt sm" onClick={() => ask(p)}>{p}</button>)}
        </div>
      )}
      <div className="copilot-input">
        <textarea ref={inputRef} rows={2} value={q} placeholder="Ask anything about your renewals…" onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(q); } }} />
        <button className="send" disabled={busy || !q.trim()} onClick={() => ask(q)}><CornerDownLeft size={16} /></button>
      </div>
    </aside>
  );
}

/** AI-generated daily brief shown at the top of the work queue. */
const briefCache: Record<string, any> = {};
export function MissionBrief({ user, signature, go, onAsk }: { user: User; signature: string; go: (to: string) => void; onAsk: () => void }) {
  const key = user.id + "|" + signature;
  const [res, setRes] = useState<any>(briefCache[key] || null);
  const [busy, setBusy] = useState(false);
  const load = async (force = false) => {
    if (!force && briefCache[key]) { setRes(briefCache[key]); return; }
    setBusy(true);
    try {
      const r = await api("/copilot", { body: { question: user.role === "officer"
        ? "Give me my mission brief for today: who to contact first, in what order, and the one thing to say to each. Be brief."
        : "Give a team mission brief for today: risks, due follow-ups and where to focus. Be brief." } });
      briefCache[key] = r; setRes(r);
    } catch { /* drawer will show errors; keep brief silent */ } finally { setBusy(false); }
  };
  useEffect(() => { load(); }, [key]);
  const o = res?.output;
  return (
    <section className="brief">
      <div className="brief-orb"><Orb size={86} thinking={busy} /></div>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div className="row between">
          <div className="brief-kicker">AI MISSION BRIEF · {new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}</div>
          <div className="row">
            {res && <AiBadge source={res.source} model={res.model} latency={res.latency_ms} />}
            <button className="icon-btn" title="Regenerate" onClick={() => load(true)}><RotateCcw size={14} /></button>
          </div>
        </div>
        <div className="brief-text">
          {busy && !o ? <span className="muted">Analysing your queue, claims and expiry dates<span className="caret">▍</span></span>
            : o ? <TypeOut text={o.answer} speed={10} /> : <span className="muted">No brief yet.</span>}
        </div>
        {o && (
          <div className="row" style={{ gap: 8, marginTop: 12 }}>
            {o.actions.map((a: any) => (
              <button key={a.task_id + a.label} className="action-chip" onClick={() => go(`task/${a.task_id}`)}>{a.label}<ArrowUpRight size={12} /></button>
            ))}
            <button className="action-chip ghost" onClick={onAsk}><Sparkles size={12} />Ask a follow-up</button>
          </div>
        )}
      </div>
    </section>
  );
}
