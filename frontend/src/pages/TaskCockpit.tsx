/* eslint-disable @typescript-eslint/no-explicit-any */
import { Fragment, useEffect, useRef, useState } from "react";
import {
  AlertTriangle, ArrowLeft, Gavel, Bot, BrainCircuit, CalendarClock, CheckCircle2, FileText, IndianRupee, Lock, Mail,
  MessageCircle, Phone, PhoneCall, Rocket, ShieldAlert, ShieldCheck, Sparkles, Undo2, Wand2, XCircle,
} from "lucide-react";
import { api, ApiError, fmtDate, fmtTime, inr, User } from "../api";
import { AiBadge, Btn, Chip, DaysRing, errText, Panel, statusTone, useToast } from "../ui";
import { InspectionPanel, RegistryPanel, VehicleHero } from "../Vehicle";

type Ch = "call" | "email" | "whatsapp";
const prefToCh = (p: string): Ch => (p === "Email" ? "email" : p === "WhatsApp" ? "whatsapp" : "call");
const chToContact: Record<Ch, string> = { call: "Phone", email: "Email", whatsapp: "WhatsApp" };

export default function TaskCockpit({ taskId, user, go, onChange, onAsk }: { taskId: string; user: User; go: (to: string) => void; onChange: () => void; onAsk: () => void }) {
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState<string>("");
  const toast = useToast();
  const load = () => api(`/tasks/${taskId}`).then(setD).catch((e: ApiError) => setErr(e.status === 403 ? "403 · " + errText(e) : errText(e)));
  useEffect(() => { load(); }, [taskId]);

  if (err) return (
    <Panel glow="pink">
      <div className="row"><Lock color="var(--pink)" /><div><div className="glitch" style={{ color: "var(--pink)" }}>ACCESS RESTRICTED</div><div className="muted">{err}</div></div></div>
      <div style={{ marginTop: 14 }}><Btn variant="ghost" icon={<ArrowLeft size={14} />} onClick={() => go("queue")}>Back to queue</Btn></div>
    </Panel>
  );
  if (!d) return <div className="panel ai-shimmer" style={{ height: 300 }} />;

  const { task, policy, claims, insights } = d;
  const isOwner = user.role === "officer" && user.id === task.officer_id;
  const isOpen = task.task_state === "Open";
  const refresh = () => { load(); onChange(); };

  return (
    <>
      <div className="row between">
        <div className="row">
          <Btn variant="ghost" small icon={<ArrowLeft size={14} />} onClick={() => go("queue")}>Queue</Btn>
          <span className="glitch" style={{ fontSize: 18 }}>{policy.customer_name}</span>
          <span className="muted">{policy.vehicle} {policy.vehicle_year} · {policy.id} · cycle {task.renewal_cycle}</span>
        </div>
        <div className="row">
          <Chip tone={statusTone(task.task_state)}>{task.task_state}</Chip>
          <Chip tone={statusTone(task.renewal_status)}>{task.renewal_status}</Chip>
          <Chip tone={statusTone(task.customer_intent)}>Intent: {task.customer_intent}</Chip>
          {task.follow_up_date && <Chip tone="amber"><CalendarClock size={11} /> {fmtDate(task.follow_up_date)}</Chip>}
          {task.renewal_ref && <Chip tone="lime">Ref {task.renewal_ref}</Chip>}
          {task.uw_status !== "Not required" && <Chip tone={task.uw_status === "Approved" ? "lime" : task.uw_status === "Referred" ? "pink" : "amber"}><Gavel size={11} /> UW {task.uw_status}</Chip>}
          {!isOwner && <Chip tone="violet"><Lock size={11} /> read-only ({user.role})</Chip>}
          <Btn small variant="violet" icon={<Sparkles size={13} />} onClick={onAsk}>Ask MOTO about this customer</Btn>
        </div>
      </div>

      <div className="cockpit">
        {/* ---------------- left: recorded facts ---------------- */}
        <div className="col">
          <VehicleHero d={d} />
          <Panel title="Policy record" icon={<FileText size={15} />} right={<DaysRing days={policy.days_to_expiry} size={54} />}>
            <dl className="kv">
              <dt>Expiry</dt><dd>{fmtDate(policy.expiry_date)}</dd>
              <dt>Premium</dt><dd>{inr(policy.premium)}</dd>
              <dt>IDV</dt><dd>{inr(policy.idv)}</dd>
              <dt>NCB</dt><dd>{policy.ncb}%</dd>
              <dt>Tenure</dt><dd>{policy.tenure_years} yrs</dd>
              <dt>Fuel</dt><dd>{policy.fuel}</dd>
              <dt>Add-ons</dt><dd>{policy.addons.length ? policy.addons.join(", ") : "None"}</dd>
              <dt>City / parking</dt><dd>{policy.city} · {policy.parking}</dd>
              <dt>Usage</dt><dd>{policy.annual_km?.toLocaleString("en-IN")} km/yr</dd>
              <dt>Officer</dt><dd>{d.officer_name}</dd>
            </dl>
            <div className="divider" />
            <div className="tiny muted" style={{ marginBottom: 6 }}>CONTACT PREFERENCES</div>
            <dl className="kv">
              <dt>Channel</dt><dd>{policy.contact_pref}</dd>
              <dt>Best time</dt><dd>{policy.contact_time}</dd>
              <dt>Language</dt><dd>{policy.language}</dd>
              <dt>Phone</dt><dd>{policy.phone}</dd>
              <dt>Email</dt><dd style={{ fontSize: 11 }}>{policy.email}</dd>
            </dl>
            <div className="tiny dim" style={{ marginTop: 8 }}><ShieldCheck size={11} /> Contact details are masked from AI prompts.</div>
          </Panel>

          <RegistryPanel d={d} />

          <Panel title="Claim history" icon={<ShieldAlert size={15} />} right={<span className="mono tiny muted">{claims.length} total</span>}>
            {claims.length === 0 ? <div className="muted small">No claims on record.</div> : (
              <div className="tl">
                {claims.map((c: any) => (
                  <div key={c.id} className={`tl-item ${c.status === "Open" ? "pink" : c.amount > 90000 ? "amber" : ""}`}>
                    <div className="row between"><b>{c.type}</b><Chip tone={c.status === "Open" ? "pink" : "slate"}>{c.status}</Chip></div>
                    <div className="mono tiny muted">{c.id} · {fmtDate(c.claim_date)} · {inr(c.amount)}</div>
                  </div>
                ))}
              </div>
            )}
          </Panel>

          <Panel title="Why this priority" icon={<Sparkles size={15} />} right={<span className="bignum" style={{ color: "var(--cyan)" }}>{task.priority_score}</span>}>
            <ul className="points small">{task.priority_reasons.map((r: string) => <li key={r}><span>{r}</span></li>)}</ul>
            <div className="tiny dim" style={{ marginTop: 8 }}>Rules decide eligibility; the score only orders the queue.</div>
          </Panel>

          {user.role === "lead" && isOpen && <Reassign task={task} onDone={refresh} />}
        </div>

        {/* ---------------- center: AI insight ---------------- */}
        <div className="col">
          <CoverageSummary taskId={taskId} initial={d.summary} />
          <Pricing p={insights.pricing} />
          <InspectionPanel d={d} canAct={isOwner && isOpen} onChange={refresh} />
          <div className="grid2">
            <Panel title="Risk flags" icon={<AlertTriangle size={15} />} right={<Chip tone="amber">advisory</Chip>}>
              {insights.risk_flags.length === 0 ? <div className="muted small">No risk flags.</div> :
                insights.risk_flags.map((f: any) => (
                  <div key={f.code + f.evidence} className="flag">
                    <span className={`sev sev-${f.severity}`} />
                    <div><div style={{ fontWeight: 600 }}>{f.label}</div><div className="mono tiny dim">{f.evidence}</div></div>
                  </div>
                ))}
            </Panel>
            <Panel title="Next best action" icon={<Rocket size={15} />} right={<span className="tiny dim">max 2</span>}>
              {insights.cross_sell.length === 0 ? <div className="muted small">No add-on suggestion.</div> :
                insights.cross_sell.map((c: any) => (
                  <div key={c.addon} className="flag">
                    <span className="sev sev-low" />
                    <div><div style={{ fontWeight: 600 }}>{c.addon}</div><div className="tiny muted">{c.reason}</div></div>
                  </div>
                ))}
              {insights.risk_tips.length > 0 && <>
                <div className="divider" />
                <div className="tiny muted" style={{ marginBottom: 4 }}>RISK MITIGATION TIPS</div>
                {insights.risk_tips.map((t: any) => <div key={t.tip} className="small" style={{ margin: "5px 0" }}>• {t.tip} <span className="mono tiny dim">({t.evidence})</span></div>)}
              </>}
            </Panel>
          </div>
        </div>

        {/* ---------------- right: action ---------------- */}
        <div className="col col-right">
          {task.uw_status !== "Not required" && <Underwriting d={d} user={user} onChange={refresh} />}
          <DraftStudio d={d} canAct={isOwner && isOpen} onChange={refresh} />
          {(isOwner || !isOpen) && <ContactAndOutcome d={d} canAct={isOwner && isOpen} onChange={refresh} />}
          <Panel title="Activity" icon={<PhoneCall size={15} />}>
            {d.attempts.length === 0 ? <div className="muted small">No contact attempts yet.</div> : (
              <div className="tl">
                {d.attempts.map((a: any) => (
                  <div key={a.id} className="tl-item">
                    <div className="row between"><b>{a.channel} · {a.outcome}</b><span className="mono tiny dim">{fmtTime(a.at)}</span></div>
                    {a.notes && <div className="tiny muted">{a.notes}</div>}
                  </div>
                ))}
              </div>
            )}
          </Panel>
        </div>
      </div>
    </>
  );
}

/* ====================================================================== coverage summary */
function CoverageSummary({ taskId, initial }: { taskId: string; initial: any }) {
  const [res, setRes] = useState<any>(initial ? { output: initial.output, source: initial.source, model: initial.model, latency_ms: initial.latency_ms } : null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const started = useRef(false);
  const gen = async () => {
    setBusy(true);
    try { setRes(await api(`/tasks/${taskId}/summary`, { method: "POST" })); }
    catch (e) { toast("err", errText(e)); } finally { setBusy(false); }
  };
  useEffect(() => { if (!initial && !started.current) { started.current = true; gen(); } }, []);
  const o = res?.output;
  return (
    <Panel title="AI coverage briefing" icon={<BrainCircuit size={15} />} glow="violet"
      right={<div className="row"><AiBadge source={res?.source} model={res?.model} latency={res?.latency_ms} />
        <Btn small variant="ghost" icon={<Wand2 size={13} />} busy={busy} onClick={gen}>Regenerate</Btn></div>}>
      {busy && !o ? (
        <div className="ai-shimmer">{[90, 75, 82, 60].map((w) => <div key={w} className="skel" style={{ width: `${w}%` }} />)}</div>
      ) : o ? (
        <div style={{ opacity: busy ? 0.5 : 1, transition: "opacity .2s" }}>
          <div style={{ fontSize: 17, fontWeight: 600, marginBottom: 12 }}>{o.headline}</div>
          <ul className="points">
            {o.points.map((p: any, i: number) => (
              <li key={i}><div>{p.text}<div className="src-tags">{p.source_fields.map((s: string) => <span key={s}>{s}</span>)}</div></div></li>
            ))}
          </ul>
          <div className="grid2" style={{ marginTop: 14, gap: 12 }}>
            <div className="callout callout-cyan"><b>NCB · </b>{o.ncb_explanation}</div>
            <div className="callout callout-violet"><b>Claims · </b>{o.claims_explanation}</div>
          </div>
          {o.talking_points?.length > 0 && (
            <div style={{ marginTop: 12 }}>
              <div className="tiny muted" style={{ marginBottom: 6 }}>TALKING POINTS</div>
              <div className="row" style={{ gap: 6 }}>{o.talking_points.map((t: string) => <Chip key={t} tone="cyan">{t}</Chip>)}</div>
            </div>
          )}
          <div className="tiny dim" style={{ marginTop: 10 }}>Grounded only in recorded fields shown as source tags. Advisory - verify against the policy record.</div>
        </div>
      ) : <div className="muted">No briefing yet.</div>}
    </Panel>
  );
}

/* ====================================================================== pricing */
function Pricing({ p }: { p: any }) {
  const lo = Math.min(p.current_premium, p.indicative_low) * 0.85, hi = Math.max(p.current_premium, p.indicative_high) * 1.1;
  const pos = (v: number) => `${((v - lo) / (hi - lo)) * 100}%`;
  return (
    <Panel title="Explainable renewal price" icon={<IndianRupee size={15} />}
      right={p.needs_underwriter ? <Chip tone="pink"><ShieldAlert size={11} /> underwriter review</Chip> : <Chip tone="lime">within band</Chip>}>
      <div className="row between">
        <div>
          <div className="tiny muted">INDICATIVE RANGE</div>
          <div className="bignum" style={{ color: "var(--cyan)" }}>{inr(p.indicative_low)} – {inr(p.indicative_high)}</div>
        </div>
        <div style={{ textAlign: "right" }}>
          <div className="tiny muted">VS CURRENT {inr(p.current_premium)}</div>
          <div className="bignum" style={{ color: p.change_pct > 0 ? "var(--pink)" : "var(--lime)" }}>{p.change_pct > 0 ? "+" : ""}{p.change_pct}%</div>
        </div>
      </div>
      <div className="price-scale">
        <div className="rail" />
        <div className="band" style={{ left: pos(p.indicative_low), width: `calc(${pos(p.indicative_high)} - ${pos(p.indicative_low)})` }} />
        <div className="cur" style={{ left: pos(p.current_premium) }}><span>current</span></div>
      </div>
      <div className="grid2" style={{ gap: 14, marginTop: 8 }}>
        <dl className="kv">
          {p.components.map((c: any) => <Fragment key={c.label}><dt>{c.label}</dt><dd>{c.value < 0 ? "−" : ""}{inr(Math.abs(c.value))}</dd></Fragment>)}
        </dl>
        <dl className="kv">
          <dt>NCB now → next</dt><dd>{p.ncb_current}% → <b style={{ color: p.ncb_next < p.ncb_current ? "var(--pink)" : "var(--lime)" }}>{p.ncb_next}%</b></dd>
          <dt>Claim this policy year</dt><dd>{p.claim_in_current_year ? "Yes" : "No"}</dd>
          <dt>Claims (3 yrs)</dt><dd>{p.claims_last_3y}</dd>
          <dt>IDV next year</dt><dd>{inr(p.idv_next)}</dd>
          <dt>NCB saving next yr</dt><dd>{inr(p.ncb_saving)}</dd>
        </dl>
      </div>
      <div className="tiny dim" style={{ marginTop: 10 }}>{p.note} Deterministic model: fixed TP tariff + OD × IDV depreciation × claims loading × (1 − NCB). Excludes GST.</div>
    </Panel>
  );
}

/* ====================================================================== draft studio */
function DraftStudio({ d, canAct, onChange }: { d: any; canAct: boolean; onChange: () => void }) {
  const approved = d.drafts.find((x: any) => x.status === "Approved");
  const latest = d.drafts[0];
  const [channel, setChannel] = useState<Ch>(latest?.channel || prefToCh(d.policy.contact_pref));
  const [tone, setTone] = useState("warm and professional");
  const [draft, setDraft] = useState<any>(latest ? { draft_id: latest.id, grounding: latest.grounding, source: latest.source, model: latest.model } : null);
  const [text, setText] = useState<string>(latest?.final_text || "");
  const [busy, setBusy] = useState<"" | "gen" | "ok">("");
  const [ack, setAck] = useState(false);
  const toast = useToast();

  const gen = async () => {
    setBusy("gen");
    try {
      const r = await api(`/tasks/${d.task.task_id}/draft`, { body: { channel, tone } });
      setDraft(r); setText(r.text); setAck(false);
      toast(r.grounding.ok ? "ok" : "warn", r.grounding.ok ? "Draft generated - all figures match the record" : `Draft has unverified figures: ${r.grounding.unsupported.join(", ")}`);
    } catch (e) { toast("err", errText(e)); } finally { setBusy(""); }
  };
  const approve = async () => {
    setBusy("ok");
    try {
      const r = await api(`/tasks/${d.task.task_id}/draft/approve`, { body: { draft_id: draft.draft_id, final_text: text, acknowledge_warnings: ack } });
      toast("ok", `Draft approved by officer (edit ratio ${(r.edit_ratio * 100).toFixed(0)}%) - outreach unlocked`);
      onChange();
    } catch (e: any) {
      if (e.detail?.grounding) { setDraft({ ...draft, grounding: e.detail.grounding }); toast("warn", `${e.detail.message}: ${e.detail.grounding.unsupported.join(", ")} - tick acknowledge to override`); }
      else toast("err", errText(e));
    } finally { setBusy(""); }
  };
  const dirty = latest && text !== latest.final_text;
  if (!canAct) {
    const shown = approved || latest;
    return (
      <Panel title="Outreach draft" icon={<Bot size={15} />} right={shown && <AiBadge source={shown.source} model={shown.model} />}>
        {!shown ? <div className="muted small">The assigned officer ({d.officer_name}) has not drafted outreach yet.</div> : <>
          <div className="row" style={{ marginBottom: 8 }}>
            {approved ? <Chip tone="lime"><ShieldCheck size={12} /> Approved by {d.officer_name} · {fmtTime(approved.approved_at)}</Chip>
              : <Chip tone="amber">Draft - awaiting officer approval</Chip>}
            <Chip tone="slate">{shown.channel}</Chip>
            {approved && <Chip tone="slate">edited {Math.round((approved.edit_ratio || 0) * 100)}%</Chip>}
          </div>
          <pre className="code" style={{ maxHeight: 260 }}>{shown.final_text}</pre>
          <div className="tiny dim" style={{ marginTop: 8 }}>Read-only: only the assigned officer can edit, approve and send outreach.</div>
        </>}
      </Panel>
    );
  }
  const isApproved = approved && latest && approved.id === latest.id && !dirty;

  return (
    <Panel title="Outreach draft studio" icon={<Bot size={15} />} glow="cyan" right={<AiBadge source={draft?.source} model={draft?.model} />}>
      <div className="row between" style={{ marginBottom: 10 }}>
        <div className="seg">
          {(["call", "email", "whatsapp"] as Ch[]).map((c) => (
            <button key={c} className={channel === c ? "on" : ""} onClick={() => setChannel(c)} disabled={!canAct}>
              {c === "call" ? <Phone size={12} /> : c === "email" ? <Mail size={12} /> : <MessageCircle size={12} />}{c === "call" ? "Call script" : c === "email" ? "Email" : "WhatsApp"}
            </button>
          ))}
        </div>
        <select value={tone} onChange={(e) => setTone(e.target.value)} style={{ width: 170 }} disabled={!canAct}>
          <option>warm and professional</option><option>concise and direct</option><option>reassuring, simple words</option><option>loyalty appreciation</option>
        </select>
      </div>
      <div className="hint" style={{ marginBottom: 8 }}>Customer prefers <b>{d.policy.contact_pref}</b> ({d.policy.contact_time}). Drafts use recorded terms only.</div>
      <Btn variant="violet" icon={<Wand2 size={15} />} busy={busy === "gen"} disabled={!canAct} onClick={gen}>{draft ? "Regenerate draft" : "Generate with AI"}</Btn>
      {draft && <>
        <textarea style={{ marginTop: 12 }} rows={13} value={text} onChange={(e) => setText(e.target.value)} disabled={!canAct} />
        <div style={{ marginTop: 10 }}>
          {draft.grounding?.ok ? (
            <div className="callout callout-lime small"><CheckCircle2 size={13} /> Grounding check: {draft.grounding.checked} figure(s) all match recorded values.</div>
          ) : draft.grounding && (
            <div className="callout callout-amber small">
              <AlertTriangle size={13} /> Figures not on record: <b className="mono">{draft.grounding.unsupported.join(", ")}</b>
              {canAct && <label className="row" style={{ marginTop: 6, gap: 6 }}><input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} /> I verified these values with the policy record</label>}
            </div>
          )}
        </div>
        <div className="row between" style={{ marginTop: 10 }}>
          {isApproved ? <Chip tone="lime"><ShieldCheck size={12} /> Approved {fmtTime(approved.approved_at)}</Chip>
            : <span className="lock"><Lock size={13} /> Officer approval required before outreach</span>}
          <Btn variant="success" icon={<CheckCircle2 size={15} />} busy={busy === "ok"} disabled={!canAct || !!isApproved} onClick={approve}>Approve</Btn>
        </div>
      </>}
    </Panel>
  );
}

/* ====================================================================== contact + outcome */
function ContactAndOutcome({ d, canAct, onChange }: { d: any; canAct: boolean; onChange: () => void }) {
  const t = d.task;
  const approved = d.drafts.find((x: any) => x.status === "Approved");
  const [channel, setChannel] = useState(approved ? chToContact[approved.channel as Ch] : d.policy.contact_pref);
  const [outcome, setOutcome] = useState("Reached");
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState("");
  const [sugg, setSugg] = useState<any>(null);
  const [intent, setIntent] = useState<"Renew" | "Follow up" | "Decline">("Renew");
  const [fu, setFu] = useState("");
  const [reason, setReason] = useState("");
  const toast = useToast();

  const logContact = async () => {
    setBusy("contact");
    try {
      const r = await api(`/tasks/${t.task_id}/contact`, { body: { channel, outcome, notes } });
      toast(r.warning ? "warn" : "ok", r.warning || `Contact attempt logged (${channel} · ${outcome})`);
      onChange();
    } catch (e) { toast("err", errText(e)); } finally { setBusy(""); }
  };
  const parse = async () => {
    setBusy("parse");
    try {
      const r = await api(`/tasks/${t.task_id}/parse-notes`, { body: { notes } });
      setSugg(r);
      const o = r.output;
      if (o.intent !== "Unclear") setIntent(o.intent);
      setFu(o.follow_up_date || ""); setReason(o.decline_reason || "");
    } catch (e) { toast("err", errText(e)); } finally { setBusy(""); }
  };
  const save = async () => {
    setBusy("intent");
    try {
      const r = await api(`/tasks/${t.task_id}/intent`, {
        body: { intent, follow_up_date: intent === "Follow up" ? fu : null, decline_reason: intent === "Decline" ? reason : null, notes, ai_suggestion_id: sugg?.id },
      });
      toast("ok", intent === "Renew" ? `Renewal initiated · ${r.renewal_ref} · status ${r.renewal_status}` :
        intent === "Follow up" ? `Follow-up scheduled for ${fmtDate(r.follow_up_date)} - visible in work queue` : "Decline recorded · status Lapsing");
      setSugg(null); onChange();
    } catch (e) { toast("err", errText(e)); } finally { setBusy(""); }
  };

  if (t.task_state !== "Open") return (
    <Panel title="Outcome" icon={<CheckCircle2 size={15} />} glow={t.customer_intent === "Renew" ? "lime" : "pink"}>
      <div className={`callout ${t.customer_intent === "Renew" ? "callout-lime" : "callout-pink"}`}>
        {t.customer_intent === "Renew" ? <>Renewal processing initiated in policy admin system · <b className="mono">{t.renewal_ref}</b> · status <b>{t.renewal_status}</b></>
          : <>Customer declined: “{t.decline_reason}” · status <b>{t.renewal_status}</b></>}
      </div>
    </Panel>
  );

  const locked = !approved;
  const uwBlocked = t.uw_status === "Pending" || t.uw_status === "Referred";
  return (
    <Panel title="Contact & intent capture" icon={<PhoneCall size={15} />}>
      {locked && <div className="lock" style={{ marginBottom: 10 }}><Lock size={13} /> Approve a script/draft to unlock outreach</div>}
      <div className="grid2" style={{ gap: 10 }}>
        <label className="field">Channel
          <select value={channel} onChange={(e) => setChannel(e.target.value)} disabled={!canAct || locked}>
            <option>Phone</option><option>WhatsApp</option><option>Email</option><option>SMS</option>
          </select>
        </label>
        <label className="field">Outcome
          <select value={outcome} onChange={(e) => setOutcome(e.target.value)} disabled={!canAct || locked}>
            <option>Reached</option><option>No answer</option><option>Left message</option><option>Sent</option>
          </select>
        </label>
      </div>
      <label className="field" style={{ marginTop: 10 }}>Call notes
        <textarea rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} disabled={!canAct || locked}
          placeholder='e.g. "Customer happy with cover, wants to renew" or "Busy, call back on 23 Dec"' />
      </label>
      <div className="row" style={{ marginTop: 10 }}>
        <Btn icon={<Phone size={14} />} busy={busy === "contact"} disabled={!canAct || locked} onClick={logContact}>Log attempt</Btn>
        <Btn variant="violet" icon={<Sparkles size={14} />} busy={busy === "parse"} disabled={!canAct || locked || notes.trim().length < 3} onClick={parse}>AI: notes → intent</Btn>
        <span className="mono tiny muted">attempts: {t.contact_attempts}</span>
      </div>

      {sugg && (
        <div className="callout callout-violet small" style={{ marginTop: 12 }}>
          <div className="row between"><b><BrainCircuit size={13} /> AI suggests: {sugg.output.intent}</b><AiBadge source={sugg.source} model={sugg.model} /></div>
          <div className="muted" style={{ marginTop: 4 }}>{sugg.output.rationale} · confidence {Math.round(sugg.output.confidence * 100)}%</div>
          <div className="tiny" style={{ marginTop: 4 }}>Review the fields below and confirm - nothing is saved until you do.</div>
        </div>
      )}

      <div className="divider" />
      <div className="tiny muted" style={{ marginBottom: 8 }}>RECORD CUSTOMER INTENT</div>
      <div className="seg" style={{ marginBottom: 10 }}>
        {(["Renew", "Follow up", "Decline"] as const).map((i) => (
          <button key={i} className={intent === i ? "on" : ""} onClick={() => setIntent(i)} disabled={!canAct}>
            {i === "Renew" ? <Rocket size={12} /> : i === "Follow up" ? <CalendarClock size={12} /> : <XCircle size={12} />}{i}
          </button>
        ))}
      </div>
      {intent === "Follow up" && (
        <label className="field">Follow-up date
          <input type="date" value={fu} min={d.demo_date} max={d.policy.expiry_date} onChange={(e) => setFu(e.target.value)} disabled={!canAct} />
        </label>
      )}
      {intent === "Decline" && (
        <label className="field">Decline reason
          <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Sold the car / found cheaper quote" disabled={!canAct} />
        </label>
      )}
      {intent === "Renew" && uwBlocked && <div className="callout callout-amber small" style={{ marginBottom: 8 }}><Gavel size={13} /> Renewal price needs underwriter approval ({t.uw_status}). Record a follow-up meanwhile.</div>}
      {intent === "Renew" && t.uw_status === "Approved" && <div className="callout callout-lime small" style={{ marginBottom: 8 }}><Gavel size={13} /> Underwriter approved premium {inr(t.uw_premium)}.</div>}
      {intent === "Renew" && <div className="hint">Confirming triggers renewal processing in the policy admin system (mocked) and sets status to <b>Renewal In Progress</b>.</div>}
      <div className="row between" style={{ marginTop: 12 }}>
        {t.contact_attempts < 1 ? <span className="lock"><Lock size={13} /> Log a contact attempt first</span> : <span />}
        <Btn variant={intent === "Decline" ? "danger" : "success"} icon={intent === "Renew" ? <Rocket size={14} /> : intent === "Follow up" ? <CalendarClock size={14} /> : <Undo2 size={14} />}
          busy={busy === "intent"} disabled={!canAct || t.contact_attempts < 1 || (intent === "Renew" && uwBlocked) || (intent === "Follow up" && !fu) || (intent === "Decline" && !reason.trim())} onClick={save}>
          Confirm {intent}
        </Btn>
      </div>
    </Panel>
  );
}

/* ====================================================================== lead reassignment */
function Reassign({ task, onDone }: { task: any; onDone: () => void }) {
  const [to, setTo] = useState(task.officer_id);
  const [officers, setOfficers] = useState<any[]>([]);
  const toast = useToast();
  useEffect(() => { api("/users").then((u: any[]) => setOfficers(u.filter((x) => x.role === "officer"))); }, []);
  return (
    <Panel title="Reassign (team lead)" icon={<Undo2 size={15} />}>
      <div className="row" style={{ flexWrap: "nowrap" }}>
        <select value={to} onChange={(e) => setTo(e.target.value)}>{officers.map((o) => <option key={o.id} value={o.id}>{o.name} ({o.id})</option>)}</select>
        <Btn small disabled={to === task.officer_id} onClick={async () => {
          try { await api(`/tasks/${task.task_id}/reassign`, { body: { officer_id: to } }); toast("ok", "Task reassigned"); onDone(); } catch (e) { toast("err", errText(e)); }
        }}>Move</Btn>
      </div>
    </Panel>
  );
}

/* ====================================================================== underwriter approval */
function Underwriting({ d, user, onChange }: { d: any; user: User; onChange: () => void }) {
  const t = d.task, p = d.insights.pricing;
  const canDecide = user.role === "underwriter" && t.task_state === "Open";
  const [premium, setPremium] = useState<number>(t.uw_premium || p.indicative_mid);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState("");
  const toast = useToast();
  const decide = async (decision: "Approved" | "Referred") => {
    setBusy(decision);
    try {
      await api(`/tasks/${t.task_id}/underwrite`, { body: { decision, premium: decision === "Approved" ? premium : null, note } });
      toast(decision === "Approved" ? "ok" : "warn", decision === "Approved" ? `Renewal premium ${inr(premium)} approved - officer can now renew` : "Referred back to the officer");
      onChange();
    } catch (e) { toast("err", errText(e)); } finally { setBusy(""); }
  };
  const tone = t.uw_status === "Approved" ? "lime" : t.uw_status === "Referred" ? "pink" : "amber";
  const outside = premium < p.indicative_low || premium > p.indicative_high;
  return (
    <Panel title="Underwriter approval" icon={<Gavel size={15} />} glow={t.uw_status === "Pending" ? "pink" : t.uw_status === "Approved" ? "lime" : "violet"}
      right={<Chip tone={tone}>{t.uw_status}</Chip>}>
      <div className="hint" style={{ marginBottom: 10 }}>
        Flagged because {[p.claims_last_3y >= 2 && `${p.claims_last_3y} claims in 3 yrs`, Math.abs(p.change_pct) > 15 && `price change ${p.change_pct > 0 ? "+" : ""}${p.change_pct}%`].filter(Boolean).join(" and ")}.
        Indicative band <b className="mono">{inr(p.indicative_low)} – {inr(p.indicative_high)}</b> vs current {inr(p.current_premium)}.
      </div>
      {t.uw_status !== "Pending" && t.uw_by && (
        <div className={`callout callout-${tone} small`} style={{ marginBottom: canDecide ? 12 : 0 }}>
          {t.uw_status === "Approved" ? <>Approved premium <b>{inr(t.uw_premium)}</b></> : <>Referred</>} by {t.uw_by_name} · {fmtTime(t.uw_at)}<div className="muted" style={{ marginTop: 4 }}>“{t.uw_note}”</div>
        </div>
      )}
      {canDecide ? (
        <>
          <div className="grid2" style={{ gap: 10 }}>
            <label className="field">Final renewal premium (INR)
              <input type="number" value={premium} onChange={(e) => setPremium(+e.target.value)} />
            </label>
            <div className="row" style={{ alignItems: "flex-end", gap: 6 }}>
              {[p.indicative_low, p.indicative_mid, p.indicative_high].map((v: number) => (
                <button key={v} className="action-chip" onClick={() => setPremium(v)}>{inr(v)}</button>
              ))}
            </div>
          </div>
          {outside && <div className="callout callout-amber small" style={{ marginTop: 8 }}>Outside the indicative band - record the justification in the note.</div>}
          <label className="field" style={{ marginTop: 10 }}>Underwriting note (audited)
            <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Two settled own-damage claims; NCB reset justified; approve at mid-band." />
          </label>
          <div className="row" style={{ marginTop: 10, justifyContent: "flex-end" }}>
            <Btn variant="danger" icon={<Undo2 size={14} />} busy={busy === "Referred"} disabled={note.trim().length < 3} onClick={() => decide("Referred")}>Refer back</Btn>
            <Btn variant="success" icon={<CheckCircle2 size={14} />} busy={busy === "Approved"} disabled={note.trim().length < 3 || !premium} onClick={() => decide("Approved")}>Approve premium</Btn>
          </div>
        </>
      ) : t.uw_status === "Pending" && <div className="lock"><Lock size={13} /> Awaiting underwriter (Anita George). Renewal is blocked until approved.</div>}
    </Panel>
  );
}
