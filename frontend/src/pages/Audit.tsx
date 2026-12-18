/* eslint-disable @typescript-eslint/no-explicit-any */
import { Fragment, useEffect, useState } from "react";
import { BrainCircuit, ScrollText } from "lucide-react";
import { api, fmtTime } from "../api";
import { AiBadge, Chip, errText, Panel, useToast } from "../ui";

const actionTone = (a: string) =>
  a.includes("DENIED") ? "pink" : a.startsWith("AI_") ? "violet" : a.includes("APPROVED") || a.includes("RENEWAL") ? "lime" : a.includes("SCHEDULER") || a.includes("TASK_CREATED") ? "cyan" : "slate";

export default function Audit() {
  const [tab, setTab] = useState<"audit" | "ai">("audit");
  const [log, setLog] = useState<any[]>([]);
  const [ai, setAi] = useState<any[]>([]);
  const [open, setOpen] = useState<number | null>(null);
  const toast = useToast();
  useEffect(() => {
    api("/audit").then(setLog).catch((e) => toast("err", errText(e)));
    api("/ai/outputs").then(setAi).catch(() => {});
  }, []);
  return (
    <>
      <div className="seg" style={{ alignSelf: "flex-start" }}>
        <button className={tab === "audit" ? "on" : ""} onClick={() => setTab("audit")}><ScrollText size={12} /> Audit log ({log.length})</button>
        <button className={tab === "ai" ? "on" : ""} onClick={() => setTab("ai")}><BrainCircuit size={12} /> AI prompt / output trace ({ai.length})</button>
      </div>
      {tab === "audit" ? (
        <Panel title="Immutable audit log" icon={<ScrollText size={15} />}>
          <table className="t">
            <thead><tr><th>#</th><th>Time</th><th>Actor</th><th>Action</th><th>Entity</th><th>Detail</th></tr></thead>
            <tbody>
              {log.map((r) => (
                <Fragment key={r.id}>
                  <tr className="click" onClick={() => setOpen(open === r.id ? null : r.id)}>
                    <td className="mono dim">{r.id}</td><td className="mono tiny">{fmtTime(r.at)}</td><td className="mono">{r.actor}</td>
                    <td><Chip tone={actionTone(r.action)}>{r.action}</Chip></td><td className="mono">{r.entity}</td>
                    <td className="tiny muted" style={{ maxWidth: 420, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{JSON.stringify(r.detail)}</td>
                  </tr>
                  {open === r.id && (
                    <tr><td colSpan={6}>
                      {r.action === "DRAFT_APPROVED" ? (
                        <div className="grid2">
                          <div><div className="tiny muted">AI DRAFT</div><pre className="code">{r.detail.ai_text}</pre></div>
                          <div><div className="tiny muted">OFFICER-APPROVED FINAL · edit ratio {Math.round(r.detail.edit_ratio * 100)}%</div><pre className="code">{r.detail.final_text}</pre></div>
                        </div>
                      ) : <pre className="code">{JSON.stringify(r.detail, null, 2)}</pre>}
                    </td></tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </Panel>
      ) : (
        <div className="col">
          {ai.map((r) => (
            <Panel key={r.id} title={`${r.kind} · ${r.task_id}`} icon={<BrainCircuit size={15} />}
              right={<div className="row"><AiBadge source={r.source} model={r.model} latency={r.latency_ms} /><span className="mono tiny dim">{fmtTime(r.created_at)}</span></div>}>
              {r.error && <div className="callout callout-amber small" style={{ marginBottom: 8 }}>LLM error → fallback: {r.error}</div>}
              <div className="grid2">
                <div><div className="tiny muted">PROMPT (grounded facts, PII-masked)</div><pre className="code">{r.prompt}</pre></div>
                <div><div className="tiny muted">OUTPUT</div><pre className="code">{JSON.stringify(r.output, null, 2)}</pre></div>
              </div>
            </Panel>
          ))}
        </div>
      )}
    </>
  );
}
