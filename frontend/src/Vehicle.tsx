/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useRef, useState } from "react";
import { Camera, CheckCircle2, Database, ScanSearch, ShieldCheck, Upload, XCircle } from "lucide-react";
import { api, fmtDate, fmtTime, getApiUser, inr } from "./api";
import { AiBadge, Btn, Chip, errText, Panel, useToast } from "./ui";

export const modelImageUrl = (model: string) => `/api/vehicle-image?model=${encodeURIComponent(model)}`;

/** Drawn hatchback silhouette, used when no reference photo is available (offline / not found). */
function Silhouette({ label }: { label: string }) {
  return (
    <svg viewBox="0 0 320 150" className="veh-svg" role="img" aria-label={label}>
      <defs>
        <linearGradient id="vg" x1="0" x2="1"><stop offset="0" stopColor="#00e5ff" /><stop offset="1" stopColor="#a855f7" /></linearGradient>
      </defs>
      <path d="M30 105 L42 78 Q50 62 72 60 L118 58 Q140 36 172 34 L214 34 Q240 36 258 58 L282 64 Q298 68 300 86 L300 105 Z"
        fill="rgba(0,229,255,.06)" stroke="url(#vg)" strokeWidth="2.2" />
      <path d="M124 58 Q144 42 172 41 L208 41 Q228 43 244 58 Z" fill="rgba(168,85,247,.12)" stroke="url(#vg)" strokeWidth="1.4" />
      <circle cx="88" cy="106" r="19" fill="#05070f" stroke="url(#vg)" strokeWidth="2.2" />
      <circle cx="246" cy="106" r="19" fill="#05070f" stroke="url(#vg)" strokeWidth="2.2" />
      <text x="160" y="140" textAnchor="middle" fill="#7f8fb8" fontSize="11">reference photo unavailable</text>
    </svg>
  );
}

/** Model reference photo (from Wikimedia Commons, cached in the DB) with graceful fallback. */
export function VehiclePhoto({ model, className = "", alt }: { model: string; className?: string; alt?: string }) {
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [model]);
  if (failed) return <div className={`veh-img ${className}`}><Silhouette label={model} /></div>;
  return <div className={`veh-img ${className}`}><img src={modelImageUrl(model)} alt={alt || `${model} reference photo`} loading="lazy" onError={() => setFailed(true)} /></div>;
}

/** Hero card at the top of the cockpit: photo, model, registration and PUC at a glance. */
export function VehicleHero({ d }: { d: any }) {
  const { policy, registry } = d;
  const [meta, setMeta] = useState<any>(d.vehicle_image);
  useEffect(() => {
    if (!meta) { const t = setTimeout(() => api(`/vehicle-image/meta?model=${encodeURIComponent(policy.vehicle)}`).then((m) => !m.missing && setMeta(m)).catch(() => {}), 1500); return () => clearTimeout(t); }
  }, [policy.vehicle]);
  const puc = registry?.puc;
  const accepted = (d.inspections || []).find((i: any) => i.status === "Accepted");
  return (
    <Panel className="veh-hero" glow="cyan">
      <div className="veh-frame">
        <VehiclePhoto model={policy.vehicle} />
        <div className="veh-scan" aria-hidden />
        <div className="veh-plate mono">{registry?.registration_no}</div>
      </div>
      <div className="veh-info">
        <div className="veh-model">{policy.vehicle}</div>
        <div className="muted small">{policy.vehicle_year} · {policy.fuel} · {registry?.emission_norms}</div>
        <div className="row" style={{ gap: 6, marginTop: 8 }}>
          {puc && <Chip tone={puc.status === "Expired" ? "pink" : puc.status === "Valid" ? "lime" : "slate"}>PUC {puc.status === "Not applicable" ? "n/a (EV)" : `${puc.status.toLowerCase()} ${puc.valid_upto ? "· " + fmtDate(puc.valid_upto) : ""}`}</Chip>}
          {registry?.hypothecation !== "None" && <Chip tone="amber">Hypothecated</Chip>}
          {accepted && <Chip tone="lime"><ShieldCheck size={11} /> Photo verified · −{accepted.rule_discount_pct}% OD</Chip>}
        </div>
        {meta && (
          <div className="veh-credit">
            Reference photo: <a href={meta.file_url} target="_blank" rel="noreferrer">{meta.source_title}</a> · {meta.author} · {meta.licence} · Wikimedia Commons
          </div>
        )}
      </div>
    </Panel>
  );
}

/** VAHAN registry lookup (sandbox now; production = MoRTH VAHAN with customer consent). */
export function RegistryPanel({ d }: { d: any }) {
  const [rec, setRec] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const fetchIt = async () => {
    setBusy(true);
    try {
      await new Promise((r) => setTimeout(r, 700)); // feels like a registry round-trip in the demo
      setRec(await api(`/tasks/${d.task.task_id}/registry`, { method: "POST" }));
    } catch (e) { toast("err", errText(e)); } finally { setBusy(false); }
  };
  const puc = rec?.puc;
  return (
    <Panel title="Registration & PUC" icon={<Database size={15} />}
      right={rec ? <Chip tone="violet">{rec.source}</Chip> : <Chip tone="slate">VAHAN</Chip>}>
      {!rec ? (
        <div className="muted small">
          Pull the latest registration, hypothecation, fitness and pollution certificate (PUC) status for this vehicle.
          <div style={{ marginTop: 10 }}><Btn small busy={busy} icon={<Database size={13} />} onClick={fetchIt}>Fetch from VAHAN</Btn></div>
          <div className="tiny dim" style={{ marginTop: 8 }}>Demo uses simulated registry data. Production: MoRTH VAHAN via an authorised integration, with the customer's consent.</div>
        </div>
      ) : (
        <>
          {puc?.status === "Expired" && (
            <div className="callout-pink small" style={{ marginBottom: 10 }}><XCircle size={13} /> PUC expired on {fmtDate(puc.valid_upto)}. {puc.note}</div>
          )}
          <dl className="kv">
            <dt>Registration no.</dt><dd>{rec.registration_no}</dd>
            <dt>Owner (masked)</dt><dd>{rec.owner}</dd>
            <dt>Maker / model</dt><dd>{rec.maker_model}</dd>
            <dt>Registered</dt><dd>{fmtDate(rec.registration_date)}</dd>
            <dt>RC status</dt><dd>{rec.rc_status} · till {fmtDate(rec.rc_valid_upto)}</dd>
            <dt>Emission norms</dt><dd>{rec.emission_norms}</dd>
            <dt>PUC</dt><dd style={{ color: puc.status === "Expired" ? "var(--pink)" : puc.status === "Valid" ? "var(--lime)" : undefined }}>
              {puc.status}{puc.valid_upto ? ` · ${fmtDate(puc.valid_upto)}` : ""}</dd>
            {puc.certificate_no && <><dt>PUC cert no.</dt><dd>{puc.certificate_no}</dd></>}
            <dt>Hypothecation</dt><dd>{rec.hypothecation}</dd>
            <dt>Insurance upto</dt><dd>{fmtDate(rec.insurance_upto)}</dd>
            <dt>Pending challans</dt><dd>{rec.challans_pending}</dd>
            <dt>Blacklist</dt><dd>{rec.blacklist}</dd>
            <dt>Chassis / engine</dt><dd style={{ fontSize: 11 }}>{rec.chassis_no} / {rec.engine_no}</dd>
          </dl>
          <div className="tiny dim" style={{ marginTop: 8 }}>Fetched {fmtDate(rec.fetched_on)} · lookup recorded in the audit log</div>
        </>
      )}
    </Panel>
  );
}

/** Downscale a picked photo in the browser to <=1280px JPEG before upload. */
function toDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const s = Math.min(1, 1280 / Math.max(img.width, img.height));
      const c = document.createElement("canvas");
      c.width = Math.round(img.width * s); c.height = Math.round(img.height * s);
      c.getContext("2d")!.drawImage(img, 0, 0, c.width, c.height);
      URL.revokeObjectURL(img.src);
      resolve(c.toDataURL("image/jpeg", 0.85));
    };
    img.onerror = () => reject(new Error("Could not read that image"));
    img.src = URL.createObjectURL(file);
  });
}

function PrivatePhoto({ id }: { id: number }) {
  const [url, setUrl] = useState<string>("");
  useEffect(() => {
    let u = "";
    fetch(`/api/inspections/${id}/photo`, { headers: { "X-User": getApiUser() } })
      .then((r) => (r.ok ? r.blob() : Promise.reject())).then((b) => { u = URL.createObjectURL(b); setUrl(u); }).catch(() => {});
    return () => { if (u) URL.revokeObjectURL(u); };
  }, [id]);
  return url ? <img src={url} alt="Customer photo" className="insp-photo" /> : <div className="insp-photo ai-shimmer" />;
}

/** Customer photo -> AI vision inspection -> rule-based discount -> officer accepts. */
export function InspectionPanel({ d, canAct, onChange }: { d: any; canAct: boolean; onChange: () => void }) {
  const [busy, setBusy] = useState("");
  const [preview, setPreview] = useState<string>("");
  const [latest, setLatest] = useState<any>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const toast = useToast();
  const list: any[] = d.inspections || [];
  const cur = latest && latest.id === list[0]?.id ? { ...list[0], ...latest } : list[0];
  const pr = d.insights.pricing;

  const pick = async (f?: File) => {
    if (!f) return;
    try { setPreview(await toDataUrl(f)); } catch (e) { toast("err", errText(e)); }
  };
  const run = async () => {
    setBusy("run");
    try {
      const r = await api(`/tasks/${d.task.task_id}/inspection`, { method: "POST", body: { image: preview } });
      setLatest(r); setPreview("");
      toast(r.source === "live" ? "ok" : "warn", r.source === "live" ? `AI inspection done in ${(r.latency_ms / 1000).toFixed(1)} s` : "AI vision unavailable - inspect manually");
      onChange();
    } catch (e) { toast("err", errText(e)); } finally { setBusy(""); }
  };
  const review = async (decision: "Accepted" | "Rejected") => {
    setBusy(decision);
    try {
      const r = await api(`/inspections/${cur.id}/review`, { method: "POST", body: { decision } });
      toast(decision === "Accepted" ? "ok" : "info", decision === "Accepted" ? `Discount applied · new range ${inr(r.pricing.indicative_low)}–${inr(r.pricing.indicative_high)}` : "Inspection rejected");
      setLatest(null); onChange();
    } catch (e) { toast("err", errText(e)); } finally { setBusy(""); }
  };

  const ai = cur?.ai_result;
  return (
    <Panel title="Photo inspection · verified-car discount" icon={<ScanSearch size={15} />} glow={cur?.status === "Accepted" ? "lime" : undefined}
      right={cur ? <AiBadge source={cur.source} model={cur.model} /> : <Chip tone="violet">AI vision</Chip>}>
      {canAct && (
        <div className="insp-upload">
          <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={(e) => pick(e.target.files?.[0])} />
          {preview ? (
            <div className="row" style={{ alignItems: "flex-start" }}>
              <img src={preview} alt="Photo to inspect" className="insp-photo" />
              <div style={{ flex: 1 }}>
                <div className="small">Ready to inspect against the insured <b>{d.policy.vehicle} {d.policy.vehicle_year}</b>.</div>
                <div className="row" style={{ marginTop: 10 }}>
                  <Btn busy={busy === "run"} icon={<ScanSearch size={14} />} onClick={run}>Run AI inspection</Btn>
                  <Btn variant="ghost" onClick={() => setPreview("")}>Cancel</Btn>
                </div>
              </div>
            </div>
          ) : (
            <button type="button" className="dropzone" onClick={() => fileRef.current?.click()}
              onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); pick(e.dataTransfer.files?.[0]); }}>
              <Camera size={18} /> <span><b>Add the customer's current photo of the car</b><br /><span className="tiny muted">drop or click · JPEG / PNG / WebP · resized to 1280px before upload</span></span>
            </button>
          )}
        </div>
      )}

      {!cur && !canAct && <div className="muted small">No photo inspection on this renewal.</div>}

      {cur && (
        <div className="insp-result">
          <div className="row" style={{ alignItems: "flex-start", flexWrap: "nowrap" }}>
            <PrivatePhoto id={cur.id} />
            <div style={{ minWidth: 0, flex: 1 }}>
              <div className="row" style={{ gap: 6 }}>
                <Chip tone={cur.status === "Accepted" ? "lime" : cur.status === "Rejected" ? "pink" : cur.status === "Superseded" ? "slate" : "amber"}>{cur.status}</Chip>
                {ai && <Chip tone={ai.matches_model ? "lime" : "pink"}>{ai.matches_model ? "Matches insured model" : "Model mismatch"}</Chip>}
                {ai && <Chip tone={ai.condition_score >= 4 ? "lime" : ai.condition_score === 3 ? "amber" : "pink"}>Condition {ai.condition_score}/5</Chip>}
              </div>
              {ai ? <div className="small" style={{ marginTop: 8 }}>{ai.summary}</div> : <div className="small muted" style={{ marginTop: 8 }}>AI vision was unavailable - review the photo yourself.</div>}
              {ai && <div className="tiny muted" style={{ marginTop: 4 }}>Seen: {ai.detected_vehicle} · {ai.colour} · {ai.body_type} · plate {ai.plate_visible ? "visible" : "not visible"} · photo {ai.photo_quality}</div>}
            </div>
          </div>
          {ai?.visible_damage?.length > 0 && (
            <div style={{ marginTop: 10 }}>
              <div className="tiny muted">VISIBLE DAMAGE</div>
              {ai.visible_damage.map((x: any, i: number) => <div key={i} className="flag"><span className={`sev sev-${x.severity === "severe" ? "high" : x.severity === "moderate" ? "medium" : "low"}`} /><div className="small"><b>{x.area}</b> · {x.severity} · <span className="muted">{x.note}</span></div></div>)}
            </div>
          )}
          {ai?.authenticity_flags?.length > 0 && <div className="callout-pink small" style={{ marginTop: 10 }}><XCircle size={13} /> {ai.authenticity_flags.join(" · ")}</div>}

          <div className="insp-rule">
            <div className="tiny muted">DISCOUNT RULE (fixed, not AI)</div>
            {cur.rule_reasons.map((r: string) => <div key={r} className="small">• {r}</div>)}
            {cur.rule_discount_pct > 0 && (
              <div className="row between" style={{ marginTop: 8 }}>
                <span className="bignum" style={{ color: "var(--lime)" }}>−{cur.rule_discount_pct}% own damage</span>
                {cur.status === "Accepted" && <span className="small">saving {inr(pr.inspection_saving)} · range now {inr(pr.indicative_low)}–{inr(pr.indicative_high)}</span>}
              </div>
            )}
          </div>

          {canAct && cur.status === "Pending review" && (
            <div className="row" style={{ marginTop: 10 }}>
              {cur.rule_discount_pct > 0 && <Btn variant="success" busy={busy === "Accepted"} icon={<CheckCircle2 size={14} />} onClick={() => review("Accepted")}>Accept & apply −{cur.rule_discount_pct}%</Btn>}
              <Btn variant="ghost" busy={busy === "Rejected"} icon={<XCircle size={14} />} onClick={() => review("Rejected")}>Reject</Btn>
              {canAct && <Btn variant="ghost" icon={<Upload size={14} />} onClick={() => fileRef.current?.click()}>New photo</Btn>}
            </div>
          )}
          <div className="tiny dim" style={{ marginTop: 8 }}>Uploaded {fmtTime(cur.uploaded_at)}{list.length > 1 ? ` · ${list.length} inspections on this task` : ""} · photo stored with the task, prompt and AI output in the audit trail</div>
        </div>
      )}
      <div className="tiny dim" style={{ marginTop: 10 }}>Production: the customer gets a self-inspection link with live capture, time-stamp and GPS checks.</div>
    </Panel>
  );
}
