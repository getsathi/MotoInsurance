/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useState } from "react";
import { BrainCircuit, Car, Download, RotateCcw, Save, Settings as Cog, Zap } from "lucide-react";
import { VehiclePhoto } from "../Vehicle";
import { api } from "../api";
import { Btn, Chip, errText, Panel, useToast } from "../ui";

export default function Settings({ onChange, health }: { onChange: () => void; health: any }) {
  const [cfg, setCfg] = useState<any>(null);
  const [busy, setBusy] = useState("");
  const [test, setTest] = useState<any>(null);
  const [models, setModels] = useState<any>(null);
  const [ai, setAi] = useState<any>(null);
  useEffect(() => { api("/ai/config").then(setAi).catch(() => {}); }, []);
  const saveAi = async () => {
    setBusy("ai");
    try {
      const r = await api("/ai/config", { method: "PUT", body: ai });
      setAi(r.config); setTest(r.test); onChange();
      toast(r.test.ok ? "ok" : "warn", r.test.ok ? "AI provider saved - connection OK" : "Saved, but the connection test failed");
    } catch (e) { toast("err", errText(e)); } finally { setBusy(""); }
  };
  const listModels = async () => {
    setBusy("models");
    try { setModels(await api("/ai/models")); } finally { setBusy(""); }
  };
  const toast = useToast();
  useEffect(() => { api("/config").then(setCfg); }, []);

  const save = async () => {
    setBusy("save");
    try { setCfg(await api("/config", { method: "PUT", body: cfg })); toast("ok", "Configuration saved & audited"); onChange(); }
    catch (e) { toast("err", errText(e)); } finally { setBusy(""); }
  };
  const reset = async (dataset: "full" | "core") => {
    if (!confirm(`Reset all demo data (tasks, drafts, audit) to the ${dataset === "full" ? "full portfolio (112 policies)" : "core design-pack (12 policies)"}?`)) return;
    setBusy("reset-" + dataset);
    try { await api(`/demo/reset?dataset=${dataset}`, { method: "POST" }); setCfg(await api("/config")); toast("ok", `Demo data reset (${dataset})`); onChange(); }
    catch (e) { toast("err", errText(e)); } finally { setBusy(""); }
  };
  const ping = async () => {
    setBusy("ping");
    try { const r = await api("/ai/test", { method: "POST" }); setTest(r); onChange(); toast(r.ok ? "ok" : "warn", r.ok ? `LLM reachable (${r.latency_ms} ms)` : r.error); }
    finally { setBusy(""); }
  };
  if (!cfg) return null;
  return (
    <div className="grid2">
      <Panel title="Renewal rules" icon={<Cog size={15} />} glow="cyan">
        <div className="grid2" style={{ gap: 12 }}>
          <label className="field">Business (demo) date<input type="date" value={cfg.demo_date} onChange={(e) => setCfg({ ...cfg, demo_date: e.target.value })} /></label>
          <div />
          <label className="field">Window start (days)<input type="number" value={cfg.window_min} onChange={(e) => setCfg({ ...cfg, window_min: +e.target.value })} /></label>
          <label className="field">Window end (days)<input type="number" value={cfg.window_max} onChange={(e) => setCfg({ ...cfg, window_max: +e.target.value })} /></label>
        </div>
        <label className="row small" style={{ marginTop: 14, gap: 8 }}>
          <input type="checkbox" checked={cfg.auto_scheduler} onChange={(e) => setCfg({ ...cfg, auto_scheduler: e.target.checked })} />
          Daily auto-scheduler (keep OFF for the repeatable demo run)
        </label>
        <div className="hint" style={{ marginTop: 10 }}>Window is inclusive on both ends. Fixed business date makes test runs repeatable.</div>
        <div className="row" style={{ marginTop: 16 }}>
          <Btn icon={<Save size={15} />} busy={busy === "save"} onClick={save}>Save</Btn>
          <Btn variant="danger" icon={<RotateCcw size={15} />} busy={busy === "reset-full"} onClick={() => reset("full")}>Reset · full portfolio</Btn>
          <Btn variant="ghost" icon={<RotateCcw size={15} />} busy={busy === "reset-core"} onClick={() => reset("core")}>Reset · core 12</Btn>
        </div>
      </Panel>
      <Panel title="AI provider" icon={<BrainCircuit size={15} />} glow="violet"
        right={<Chip tone={health?.ai?.mode === "live" ? "lime" : health?.ai?.mode === "fallback" ? "amber" : "slate"}>{health?.ai?.mode}</Chip>}>
        {ai && <>
          <div className="seg" style={{ marginBottom: 12 }}>
            {([["openai_compatible", "TCS GenAI Lab"], ["anthropic", "Claude"], ["none", "Offline templates"]] as const).map(([k, l]) => (
              <button key={k} className={ai.provider === k ? "on" : ""} onClick={() => setAi({ ...ai, provider: k })}>{l}</button>
            ))}
          </div>
          {ai.provider === "openai_compatible" && (
            <div className="col" style={{ gap: 10 }}>
              <label className="field">Gateway base URL<input value={ai.base_url} onChange={(e) => setAi({ ...ai, base_url: e.target.value })} /></label>
              <label className="field">API key (LiteLLM virtual key, starts with sk-)
                <input type="password" autoComplete="off" value={ai.genai_key || ""} placeholder={ai.genai_key_hint ? `stored: ${ai.genai_key_hint} — leave blank to keep` : "paste your sk-… key"}
                  onChange={(e) => setAi({ ...ai, genai_key: e.target.value })} />
              </label>
              <label className="field">Model
                <input list="gw-models" value={ai.genai_model} onChange={(e) => setAi({ ...ai, genai_model: e.target.value })} />
                <datalist id="gw-models">{(models?.models || []).map((m: string) => <option key={m} value={m} />)}</datalist>
              </label>
              {ai.genai_key && !ai.genai_key.trim().startsWith("sk-") && <div className="callout callout-amber small">The gateway expects a key starting with <span className="mono">sk-</span>.</div>}
            </div>
          )}
          {ai.provider === "anthropic" && (
            <div className="col" style={{ gap: 10 }}>
              <label className="field">Claude API key
                <input type="password" autoComplete="off" value={ai.anthropic_key || ""} placeholder={ai.anthropic_key_hint ? `stored: ${ai.anthropic_key_hint} — leave blank to keep` : "sk-ant-… (or blank to use `ant auth login`)"}
                  onChange={(e) => setAi({ ...ai, anthropic_key: e.target.value })} />
              </label>
              <label className="field">Model<input value={ai.anthropic_model} onChange={(e) => setAi({ ...ai, anthropic_model: e.target.value })} /></label>
            </div>
          )}
          <div className="row" style={{ marginTop: 14 }}>
            <Btn variant="violet" icon={<Save size={15} />} busy={busy === "ai"} onClick={saveAi}>Save &amp; test</Btn>
            <Btn variant="ghost" icon={<Zap size={15} />} busy={busy === "ping"} onClick={ping}>Test again</Btn>
            {ai.provider === "openai_compatible" && <Btn variant="ghost" busy={busy === "models"} onClick={listModels}>List gateway models</Btn>}
          </div>
        </>}
        {test && <div className={`callout ${test.ok ? "callout-lime" : "callout-pink"} small`} style={{ marginTop: 12 }}>
          {test.ok ? <>Connected · {test.model} · {test.latency_ms} ms — AI features are now live.</> : <>Connection failed: <span className="mono">{test.error}</span></>}
        </div>}
        {models && (models.error ? <div className="callout callout-pink small" style={{ marginTop: 12 }}>{models.error}</div>
          : <pre className="code" style={{ marginTop: 12 }}>{models.models.join("\n")}</pre>)}
        <div className="hint" style={{ marginTop: 12 }}>
          Keys are stored only in <span className="mono">backend/.env</span> on this machine, never returned to the browser (shown masked), and never written to the audit log.
          Applies immediately — no restart. If the LLM is unreachable, AI features fall back to the grounded template engine.
        </div>
      </Panel>
      <VehicleImages />
    </div>
  );
}

function VehicleImages() {
  const [d, setD] = useState<any>(null);
  const toast = useToast();
  const load = () => api("/vehicle-images").then(setD).catch(() => {});
  useEffect(() => { load(); }, []);
  useEffect(() => {
    if (!d?.progress?.running) return;
    const t = setTimeout(load, 2500);
    return () => clearTimeout(t);
  }, [d]);
  const start = async (refresh = false) => {
    try {
      const r = await api(`/vehicle-images/prefetch${refresh ? "?refresh=true" : ""}`, { method: "POST" });
      toast("info", r.queued ? `Downloading ${r.queued} reference photo(s) in the background` : "All models already cached");
      load();
    } catch (e) { toast("err", errText(e)); }
  };
  if (!d) return null;
  const ok = d.items.filter((i: any) => i.status === "ok");
  const pr = d.progress;
  return (
    <Panel title="Vehicle reference photos" icon={<Car size={15} />} className="span2"
      right={<Chip tone={ok.length === d.models.length ? "lime" : "amber"}>{ok.length}/{d.models.length} models cached</Chip>}>
      <div className="row between">
        <div className="small muted" style={{ maxWidth: 720 }}>
          One reference photo per model, fetched from Wikipedia / Wikimedia Commons and stored in the database with its author and licence,
          so the demo also works offline. Only the model name is sent to Wikipedia, never customer data.
        </div>
        <div className="row">
          <Btn icon={<Download size={14} />} busy={pr.running} onClick={() => start(false)}>{pr.running ? `Downloading ${pr.done}/${pr.total}` : "Download missing"}</Btn>
          <Btn variant="ghost" disabled={pr.running} onClick={() => start(true)}>Refresh all</Btn>
        </div>
      </div>
      {pr.running && <div className="tiny muted" style={{ marginTop: 6 }}>Now: {pr.current} · Wikimedia rate limits are respected, so this takes a minute or two</div>}
      {pr.failed?.length > 0 && <div className="callout callout-pink small" style={{ marginTop: 8 }}>Not found: {pr.failed.join(", ")}</div>}
      <div className="veh-gallery">
        {d.models.map((m: string) => {
          const it = d.items.find((i: any) => i.model === m && i.status === "ok");
          return (
            <figure key={m} title={it ? `${it.source_title} · ${it.author} · ${it.licence}` : "not cached yet"}>
              <VehiclePhoto model={m} />
              <figcaption>{m}{it && <a href={it.file_url} target="_blank" rel="noreferrer"> · {it.licence}</a>}</figcaption>
            </figure>
          );
        })}
      </div>
    </Panel>
  );
}

