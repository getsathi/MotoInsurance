/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useState } from "react";
import { BellRing, BrainCircuit, CalendarClock, Gauge, Inbox, Rocket, TrendingUp, Users } from "lucide-react";
import { api, User } from "../api";
import { Bar, Chip, errText, Panel, Stat, useToast } from "../ui";

export default function Dashboard({ go }: { user: User; go: (to: string) => void }) {
  const [d, setD] = useState<any>(null);
  const toast = useToast();
  useEffect(() => { api("/dashboard").then(setD).catch((e) => toast("err", errText(e))); }, []);
  if (!d) return <div className="panel ai-shimmer" style={{ height: 200 }} />;
  const maxOff = Math.max(1, ...d.by_officer.map((o: any) => o.open + o.completed + o.closed));
  return (
    <>
      <div className="stats">
        <Stat label="Outreach tasks" value={d.total_tasks} tone="cyan" icon={<Inbox size={14} />} sub={`${d.open} open`} onClick={() => go("queue/open")} />
        <Stat label="Renewals initiated" value={d.renewals_initiated} tone="lime" icon={<Rocket size={14} />} onClick={() => go("queue/renewing")} />
        <Stat label="Follow-ups open" value={d.followups} tone="amber" icon={<CalendarClock size={14} />} sub={`${d.overdue_followups.length} overdue`} onClick={() => go("queue/followup")} />
        <Stat label="Lapsing" value={d.lapsing} tone="pink" icon={<BellRing size={14} />} onClick={() => go("queue/lapsing")} />
        <Stat label="Conversion" value={`${d.conversion_pct}%`} tone="violet" icon={<TrendingUp size={14} />} sub="renew / decided" />
      </div>
      <div className="grid2">
        <Panel title="Queue by officer" icon={<Users size={15} />}>
          {d.by_officer.map((o: any) => (
            <div key={o.officer_id} className="hbar-row">
              <span>{o.name}</span>
              <div style={{ display: "flex", gap: 3 }}>
                <div style={{ flex: o.open || 0.0001 }}><Bar value={o.open ? 100 : 0} tone="cyan" /></div>
                <div style={{ flex: o.completed || 0.0001 }}><Bar value={o.completed ? 100 : 0} tone="lime" /></div>
                <div style={{ flex: o.closed || 0.0001 }}><Bar value={o.closed ? 100 : 0} tone="violet" /></div>
                <div style={{ flex: maxOff - (o.open + o.completed + o.closed) + 0.0001 }} />
              </div>
              <span className="mono tiny">{o.open}/{o.completed}/{o.closed}</span>
            </div>
          ))}
          <div className="row tiny muted" style={{ gap: 14, marginTop: 8 }}>
            <span><span style={{ color: "var(--cyan)" }}>■</span> open</span><span><span style={{ color: "var(--lime)" }}>■</span> renewing</span><span><span style={{ color: "var(--violet)" }}>■</span> closed</span>
          </div>
          {d.overdue_followups.length > 0 && (
            <div className="callout callout-pink small" style={{ marginTop: 12 }}>
              Overdue follow-ups: {d.overdue_followups.map((t: string) => <a key={t} href={`#/task/${t}`} style={{ marginRight: 8 }}>{t}</a>)}
            </div>
          )}
        </Panel>
        <Panel title="Customer intent & policy status" icon={<Gauge size={15} />}>
          <div className="tiny muted">INTENT</div>
          <div className="row" style={{ margin: "8px 0 14px" }}>{Object.entries(d.intents).map(([k, v]) => <Chip key={k} tone={k === "Renew" ? "lime" : k === "Follow up" ? "amber" : k === "Decline" ? "pink" : "slate"}>{k}: {v as number}</Chip>)}</div>
          <div className="tiny muted">POLICY STATUS</div>
          <div className="row" style={{ marginTop: 8 }}>{Object.entries(d.policy_status).map(([k, v]) => <Chip key={k} tone={k === "Renewal In Progress" ? "cyan" : k === "Lapsing" ? "pink" : "slate"}>{k}: {v as number}</Chip>)}</div>
        </Panel>
      </div>
      <Panel title="AI governance" icon={<BrainCircuit size={15} />} glow="violet" right={<a href="#/audit" className="small" onClick={() => go("audit")}>Open AI trace →</a>}>
        <div className="stats">
          <Stat label="Drafts approved" value={d.ai.drafts_approved} tone="violet" />
          <Stat label="Accepted unedited" value={d.ai.acceptance_rate == null ? "—" : `${d.ai.acceptance_rate}%`} tone="lime" sub="AI acceptance rate" />
          <Stat label="Human override" value={d.ai.avg_edit_ratio == null ? "—" : `${Math.round(d.ai.avg_edit_ratio * 100)}%`} tone="amber" sub="avg. text changed by officers" />
          {Object.entries(d.ai.calls).map(([k, v]: any) => (
            <Stat key={k} label={k === "live" ? "LLM calls" : "Template fallbacks"} value={v.count} tone={k === "live" ? "cyan" : "amber"} sub={`avg ${v.avg_latency_ms} ms`} />
          ))}
        </div>
      </Panel>
    </>
  );
}
