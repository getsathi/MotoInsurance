/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useMemo, useState } from "react";
import { Coins, Cpu, Gauge, RotateCcw, Save, Users, Wallet, Zap } from "lucide-react";
import { api, fmtTime, User } from "../api";
import { Btn, Chip, errText, Panel, Stat, useToast } from "../ui";

const rs = (x: number) => (x == null ? "-" : x === 0 ? "₹0" : x < 1 ? "₹" + x.toFixed(3) : x < 100 ? "₹" + x.toFixed(2) : "₹" + Math.round(x).toLocaleString("en-IN"));
const usd = (x: number) => (x < 0.01 ? "$" + x.toFixed(4) : "$" + x.toFixed(2));
const tk = (n: number) => (n >= 1_000_000 ? (n / 1_000_000).toFixed(2) + "M" : n >= 10_000 ? (n / 1000).toFixed(1) + "k" : n.toLocaleString("en-IN"));

/** One horizontal bar row: label, bar (share of the largest), value. Single series, so one hue. */
function BarRow({ label, sub, value, max, right, title, active, onClick }: {
  label: React.ReactNode; sub?: React.ReactNode; value: number; max: number; right: React.ReactNode; title: string; active?: boolean; onClick?: () => void;
}) {
  const pct = max > 0 ? Math.max(2, (value / max) * 100) : 0;
  return (
    <div className={`tk-row${onClick ? " clickable" : ""}${active ? " on" : ""}`} title={title} onClick={onClick}
      role={onClick ? "button" : undefined} tabIndex={onClick ? 0 : undefined} onKeyDown={(e) => onClick && (e.key === "Enter" || e.key === " ") && onClick()}>
      <div className="tk-label"><div className="tk-name">{label}</div>{sub && <div className="tiny muted">{sub}</div>}</div>
      <div className="tk-track"><div className="tk-fill" style={{ width: pct + "%" }} /></div>
      <div className="tk-val mono">{right}</div>
    </div>
  );
}

export default function Tokenomics({ user }: { user: User }) {
  const [days, setDays] = useState(30);
  const [d, setD] = useState<any>(null);
  const [who, setWho] = useState<string>("");
  const [feat, setFeat] = useState<string>("");
  const toast = useToast();
  const load = () => api(`/tokenomics?days=${days}`).then(setD).catch((e) => toast("err", errText(e)));
  useEffect(() => { load(); }, [days]);

  const recent = useMemo(() => (d?.recent || []).filter((c: any) => (!who || (c.user_id || "-") === who) && (!feat || c.feature === feat)), [d, who, feat]);
  if (!d) return <div className="panel ai-shimmer" style={{ height: 260 }} />;
  const t = d.totals;
  const maxUser = Math.max(...d.by_user.map((b: any) => b.cost_inr || b.total_tokens / 1e6), 0);
  const maxFeat = Math.max(...d.by_feature.map((b: any) => b.cost_inr), 0);
  const maxDay = Math.max(...d.daily.map((x: any) => x.cost_inr), 0);
  const budgetPct = t.budget_used_pct ?? 0;

  return (
    <>
      <div className="row between">
        <div className="seg">
          {[7, 30, 90].map((n) => <button key={n} className={days === n ? "on" : ""} onClick={() => setDays(n)}>Last {n} days</button>)}
        </div>
        <div className="row">
          <span className="hint">Exact token counts from each provider response · attributed to the signed-in user · ledger survives demo resets</span>
          <Btn variant="ghost" small icon={<RotateCcw size={13} />} onClick={load}>Refresh</Btn>
        </div>
      </div>

      <div className="stats stats5">
        <Stat label="AI spend" value={rs(t.cost_inr)} tone="cyan" icon={<Wallet size={14} />} sub={`${usd(t.cost_usd)} · last ${d.days} days`} />
        <Stat label="Tokens" value={tk(t.total_tokens)} tone="violet" icon={<Coins size={14} />} sub={`${tk(t.input_tokens)} in · ${tk(t.output_tokens)} out`} />
        <Stat label="AI calls" value={t.calls} tone="lime" icon={<Zap size={14} />} sub={`${t.live} live · ${t.fallback} template fallback`} />
        <Stat label="Cost per live call" value={rs(t.avg_cost_per_live_call_inr)} tone="amber" icon={<Gauge size={14} />} sub={t.avg_latency_ms ? `avg ${(t.avg_latency_ms / 1000).toFixed(1)} s latency` : "no live calls"} />
        <div className={`stat stat-${budgetPct >= 90 ? "pink" : budgetPct >= 70 ? "amber" : "cyan"}`}>
          <div className="stat-top"><Wallet size={14} /><span>Budget · {t.month}</span></div>
          <div className="stat-value">{budgetPct > 0 && budgetPct < 1 ? budgetPct.toFixed(2) : budgetPct}%</div>
          <div className="tk-budget"><div style={{ width: Math.min(100, budgetPct) + "%" }} /></div>
          <div className="stat-sub">{rs(t.month_cost_inr)} of {rs(d.pricing.monthly_budget_inr)}</div>
        </div>
      </div>

      {(t.estimated_calls > 0 || d.unpriced_models.length > 0) && (
        <div className="callout callout-amber small">
          {t.estimated_calls > 0 && <>{t.estimated_calls} call(s) were made before metering started: their tokens are estimated (~4 characters per token) and marked ≈, and they show as unattributed. </>}
          {d.unpriced_models.length > 0 && <>No price set for: <span className="mono">{d.unpriced_models.join(", ")}</span>. Add it in the price table below.</>}
        </div>
      )}

      <div className="grid2">
        <Panel title="Spend by user" icon={<Users size={15} />} right={who ? <Btn small variant="ghost" onClick={() => setWho("")}>Clear user ✕</Btn> : <span className="tiny dim">click a user to filter the ledger</span>}>
          {d.by_user.length === 0 ? <div className="muted small">No AI calls in this period.</div> :
            d.by_user.map((b: any) => (
              <BarRow key={b.key} label={b.name} sub={`${b.role} · ${b.calls} calls · ${tk(b.total_tokens)} tokens`}
                value={b.cost_inr || b.total_tokens / 1e6} max={maxUser} right={rs(b.cost_inr)} active={who === b.key}
                title={`${b.name}\n${b.calls} calls (${b.live} live, ${b.fallback} fallback)\n${b.input_tokens.toLocaleString("en-IN")} input + ${b.output_tokens.toLocaleString("en-IN")} output tokens\n${rs(b.cost_inr)} · ${usd(b.cost_usd)}`}
                onClick={() => setWho(who === b.key ? "" : b.key)} />
            ))}
        </Panel>
        <Panel title="Spend by AI feature" icon={<Cpu size={15} />} right={feat ? <Btn small variant="ghost" onClick={() => setFeat("")}>Clear feature ✕</Btn> : <span className="tiny dim">click to filter</span>}>
          {d.by_feature.length === 0 ? <div className="muted small">No AI calls in this period.</div> :
            d.by_feature.map((b: any) => (
              <BarRow key={b.key} label={b.name} sub={`${b.calls} calls · ${tk(b.total_tokens)} tokens${b.avg_latency_ms ? ` · ${(b.avg_latency_ms / 1000).toFixed(1)} s avg` : ""}`}
                value={b.cost_inr} max={maxFeat} right={rs(b.cost_inr)} active={feat === b.key}
                title={`${b.name}\n${b.input_tokens.toLocaleString("en-IN")} in + ${b.output_tokens.toLocaleString("en-IN")} out tokens\n${rs(b.cost_inr / Math.max(1, b.live))} per live call`}
                onClick={() => setFeat(feat === b.key ? "" : b.key)} />
            ))}
        </Panel>
      </div>

      <div className="grid2">
        <Panel title={`Daily spend · last ${d.daily.length} days`} icon={<Coins size={15} />} right={<span className="tiny dim">hover a day for details</span>}>
          <div className="tk-days" role="img" aria-label="Daily AI spend bar chart">
            {d.daily.map((x: any) => (
              <div key={x.date} className="tk-day" title={`${x.date}\n${rs(x.cost_inr)} · ${x.calls} calls · ${x.tokens.toLocaleString("en-IN")} tokens`}>
                <div className="tk-col" style={{ height: maxDay > 0 ? Math.max(x.cost_inr > 0 ? 3 : 0, (x.cost_inr / maxDay) * 100) + "%" : 0 }} />
              </div>
            ))}
          </div>
          <div className="row between tiny dim" style={{ marginTop: 6 }}><span>{d.daily[0]?.date}</span><span>peak {rs(maxDay)} / day</span><span>{d.daily[d.daily.length - 1]?.date}</span></div>
        </Panel>
        <Panel title="By model" icon={<Cpu size={15} />}>
          <table className="t">
            <thead><tr><th>Model</th><th>Calls</th><th>Tokens</th><th>USD / 1M in · out</th><th>Spend</th></tr></thead>
            <tbody>
              {d.by_model.map((b: any) => (
                <tr key={b.key}>
                  <td className="mono tiny">{b.key}</td><td>{b.calls}</td><td>{tk(b.total_tokens)}</td>
                  <td className="mono tiny">{b.price ? `$${b.price.input} · $${b.price.output}` : b.live ? <Chip tone="amber">no price</Chip> : "free (template)"}</td>
                  <td className="mono">{rs(b.cost_inr)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
      </div>

      <Panel title="Call ledger" icon={<Zap size={15} />} right={<span className="tiny muted">{recent.length} of {d.recent.length} most recent{who || feat ? " · filtered" : ""}</span>}>
        <div className="scroll">
          <table className="t">
            <thead><tr><th>Time</th><th>User</th><th>Feature</th><th>Task</th><th>Model</th><th>Input</th><th>Output</th><th>Cost</th><th>Latency</th><th>Source</th></tr></thead>
            <tbody>
              {recent.map((c: any) => (
                <tr key={c.id}>
                  <td className="mono tiny">{fmtTime(c.at)}</td>
                  <td>{c.user}</td>
                  <td>{c.feature_label}</td>
                  <td className="mono tiny">{c.task_id}</td>
                  <td className="mono tiny">{c.model.replace("azure/genailab-maas-", "")}</td>
                  <td className="mono">{c.estimated ? "≈" : ""}{c.input_tokens.toLocaleString("en-IN")}</td>
                  <td className="mono">{c.estimated ? "≈" : ""}{c.output_tokens.toLocaleString("en-IN")}</td>
                  <td className="mono">{rs(c.cost_inr)}</td>
                  <td className="mono tiny">{c.latency_ms ? (c.latency_ms / 1000).toFixed(1) + " s" : "-"}</td>
                  <td><Chip tone={c.source === "live" ? "lime" : "amber"}>{c.source}</Chip></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      {user.role === "admin" && <PricingEditor pricing={d.pricing} onSaved={load} />}
    </>
  );
}

function PricingEditor({ pricing, onSaved }: { pricing: any; onSaved: () => void }) {
  const [p, setP] = useState<any>(pricing);
  const [busy, setBusy] = useState(false);
  const [newModel, setNewModel] = useState("");
  const toast = useToast();
  useEffect(() => setP(pricing), [pricing]);
  const setModel = (k: string, f: "input" | "output", v: string) => setP({ ...p, models: { ...p.models, [k]: { ...p.models[k], [f]: Number(v) } } });
  const save = async () => {
    setBusy(true);
    try {
      await api("/tokenomics/pricing", { method: "PUT", body: { currency_rate_inr_per_usd: Number(p.currency_rate_inr_per_usd), monthly_budget_inr: Number(p.monthly_budget_inr), models: p.models } });
      toast("ok", "Prices saved · costs recalculated"); onSaved();
    } catch (e) { toast("err", errText(e)); } finally { setBusy(false); }
  };
  const reset = async () => { try { await api("/tokenomics/pricing/reset", { method: "POST" }); toast("info", "Default list prices restored"); onSaved(); } catch (e) { toast("err", errText(e)); } };
  return (
    <Panel title="Price table" icon={<Coins size={15} />} glow="violet"
      right={<div className="row"><Btn variant="ghost" small onClick={reset}>Restore defaults</Btn><Btn small busy={busy} icon={<Save size={13} />} onClick={save}>Save prices</Btn></div>}>
      <div className="grid2" style={{ gap: 12, maxWidth: 520 }}>
        <label className="field"><span>INR per USD</span><input type="number" step="0.01" value={p.currency_rate_inr_per_usd} onChange={(e) => setP({ ...p, currency_rate_inr_per_usd: e.target.value })} /></label>
        <label className="field"><span>Monthly AI budget (₹)</span><input type="number" step="100" value={p.monthly_budget_inr} onChange={(e) => setP({ ...p, monthly_budget_inr: e.target.value })} /></label>
      </div>
      <table className="t" style={{ marginTop: 12, maxWidth: 640 }}>
        <thead><tr><th>Model (matches any name containing it)</th><th>USD / 1M input</th><th>USD / 1M output</th></tr></thead>
        <tbody>
          {Object.keys(p.models).map((k) => (
            <tr key={k}>
              <td className="mono tiny">{k}</td>
              <td><input className="tk-in" type="number" step="0.01" min="0" value={p.models[k].input} onChange={(e) => setModel(k, "input", e.target.value)} aria-label={`${k} input price`} /></td>
              <td><input className="tk-in" type="number" step="0.01" min="0" value={p.models[k].output} onChange={(e) => setModel(k, "output", e.target.value)} aria-label={`${k} output price`} /></td>
            </tr>
          ))}
          <tr>
            <td><input className="tk-in" style={{ width: "100%" }} placeholder="add model, e.g. gpt-5.4" value={newModel} onChange={(e) => setNewModel(e.target.value)} /></td>
            <td colSpan={2}><Btn small variant="ghost" disabled={!newModel.trim()} onClick={() => { setP({ ...p, models: { ...p.models, [newModel.trim()]: { input: 0, output: 0 } } }); setNewModel(""); }}>Add model</Btn></td>
          </tr>
        </tbody>
      </table>
      <div className="hint" style={{ marginTop: 10 }}>{p.note} Changes apply to all past calls in the ledger and are recorded in the audit log.</div>
    </Panel>
  );
}
