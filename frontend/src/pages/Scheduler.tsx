/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useState } from "react";
import { CalendarClock, History, Zap } from "lucide-react";
import { api, fmtDate, fmtTime, User } from "../api";
import { Btn, Chip, Empty, errText, Panel, Stat, useToast } from "../ui";

const tone = (r: string) => (r === "created" ? "lime" : r === "skipped_duplicate" ? "amber" : "slate");
const label = (r: string) => ({ created: "TASK CREATED", skipped_duplicate: "DUPLICATE · SKIPPED", skipped_window: "OUTSIDE WINDOW" } as any)[r];

export default function Scheduler({ user, onChange, health }: { user: User; onChange: () => void; health: any }) {
  const [runs, setRuns] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const load = () => api("/scheduler/runs").then(setRuns).catch((e) => toast("err", errText(e)));
  useEffect(() => { load(); }, []);
  const run = async () => {
    setBusy(true);
    try {
      const r = await api("/scheduler/run", { method: "POST" });
      toast(r.created ? "ok" : "info", `Run #${r.id}: ${r.created} created · ${r.duplicates} duplicates · ${r.out_of_window} outside window`);
      load(); onChange();
    } catch (e) { toast("err", errText(e)); } finally { setBusy(false); }
  };
  const last = runs[0];
  return (
    <>
      <Panel title="Renewal check" icon={<CalendarClock size={15} />} glow="cyan"
        right={<Btn icon={<Zap size={15} />} busy={busy} onClick={run}>Run check now</Btn>}>
        <div className="hint">
          Scans every policy, computes days to expiry from business date <b className="mono">{fmtDate(health?.config?.demo_date)}</b>, and creates one outreach task per
          policy + renewal cycle inside the inclusive <b className="mono">{health?.config?.window_min}–{health?.config?.window_max}</b> day window.
          Idempotent: a unique key on <span className="mono">(policy_id, renewal_cycle)</span> guarantees re-runs never duplicate.
          Daily auto-run is <b>{health?.config?.auto_scheduler ? "ON" : "OFF"}</b> (Config Admin).
        </div>
      </Panel>

      {last && (
        <div className="stats">
          <Stat label={`Last run #${last.id}`} value={last.evaluated} sub={`policies evaluated · ${fmtTime(last.at)}`} tone="violet" />
          <Stat label="Tasks created" value={last.created} tone="lime" />
          <Stat label="Duplicates skipped" value={last.duplicates} tone="amber" />
          <Stat label="Outside window" value={last.out_of_window} tone="slate" />
        </div>
      )}

      {runs.length === 0 ? <Empty>No runs yet. Press “Run check now”.</Empty> : runs.map((r, idx) => (
        <Panel key={r.id} title={`Run #${r.id} · ${fmtTime(r.at)} · by ${r.actor}`} icon={<History size={15} />}
          right={<div className="row"><Chip tone="lime">{r.created} created</Chip><Chip tone="amber">{r.duplicates} dup</Chip><Chip tone="slate">{r.out_of_window} out</Chip></div>}>
          {idx < 2 ? (
            <table className="t">
              <thead><tr><th>Policy</th><th>Customer</th><th>Days</th><th>Cycle</th><th>Officer</th><th>Result</th><th>Task</th></tr></thead>
              <tbody>
                {r.detail.map((e: any) => (
                  <tr key={e.policy_id}>
                    <td className="mono">{e.policy_id}</td><td>{e.customer}</td>
                    <td className="mono">{e.days}</td><td className="mono">{e.renewal_cycle}</td><td className="mono">{e.officer_id}</td>
                    <td><Chip tone={tone(e.result)}>{label(e.result)}</Chip></td>
                    <td className="mono tiny">{e.task_id || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <div className="hint">window {r.window_min}–{r.window_max} · business date {r.demo_date}</div>}
        </Panel>
      ))}
    </>
  );
}
