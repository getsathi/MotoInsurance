/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useState } from "react";
import { BellRing, CalendarClock, Inbox, Mail, MessageCircle, Phone, Rocket, Sparkles, Zap } from "lucide-react";
import { api, fmtDate, inr, User } from "../api";
import { MissionBrief } from "../Copilot";
import { VehiclePhoto } from "../Vehicle";
import { Bar, Btn, Chip, DaysRing, Empty, errText, Panel, Stat, statusTone, useToast } from "../ui";

const channelIcon = (c: string) => (c === "Phone" ? <Phone size={13} /> : c === "Email" ? <Mail size={13} /> : <MessageCircle size={13} />);

type Focus = "open" | "followup" | "due" | "renewing" | "lapsing";
const FOCUS: Record<Focus, { label: string; test: (t: any) => boolean }> = {
  open: { label: "Open tasks", test: (t) => t.task_state === "Open" },
  followup: { label: "Open follow-ups", test: (t) => t.task_state === "Open" && t.customer_intent === "Follow up" },
  due: { label: "Follow-ups due or overdue", test: (t) => t.task_state === "Open" && t.follow_up_due },
  renewing: { label: "Renewals initiated", test: (t) => t.renewal_status === "Renewal In Progress" },
  lapsing: { label: "Lapsing (declined)", test: (t) => t.renewal_status === "Lapsing" },
};

export default function Queue({ user, go, tick, onChange, onAsk, initialFocus }: { user: User; go: (to: string) => void; tick: number; onChange: () => void; onAsk: () => void; initialFocus?: string }) {
  const [focus, setFocusState] = useState<Focus | null>(initialFocus && initialFocus in FOCUS ? (initialFocus as Focus) : null);
  const setFocus = (f: Focus | null) => {
    const next = f === focus ? null : f;
    setFocusState(next);
    // keep the address bookmarkable without a hashchange (which would remount the page)
    history.replaceState(null, "", "#/queue" + (next ? "/" + next : ""));
  };
  const [view, setView] = useState<"active" | "followup" | "closed" | "all">("active");
  const [tasks, setTasks] = useState<any[] | null>(null);
  const [all, setAll] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);
  const toast = useToast();

  const load = () => {
    api(`/tasks?view=${view}`).then(setTasks).catch((e) => toast("err", errText(e)));
    api(`/tasks?view=all`).then(setAll).catch(() => {});
  };
  useEffect(load, [view, tick]);

  const runScheduler = async () => {
    setBusy(true);
    try {
      const r = await api("/scheduler/run", { method: "POST" });
      toast(r.created ? "ok" : "info", `Scheduler: ${r.created} new task(s), ${r.duplicates} duplicate(s) skipped, ${r.out_of_window} outside window`);
      onChange(); load();
    } catch (e) { toast("err", errText(e)); } finally { setBusy(false); }
  };

  const open = all.filter((t) => t.task_state === "Open");
  const due = open.filter((t) => t.follow_up_due).length;
  const shown = focus ? (tasks === null ? null : all.filter(FOCUS[focus].test)) : tasks;
  const signature = open.map((t) => t.task_id + t.customer_intent + t.contact_attempts).join(",");
  return (
    <>
      <div className="stats">
        <Stat label="Open tasks" value={open.length} tone="cyan" icon={<Inbox size={14} />} sub={user.role === "officer" ? "assigned to you" : "across team"}
          onClick={() => setFocus("open")} active={focus === "open"} />
        <Stat label="Follow-ups" value={open.filter((t) => t.customer_intent === "Follow up").length} tone="amber" icon={<CalendarClock size={14} />}
          sub={due ? <span className="linkish" onClick={(e) => { e.stopPropagation(); setFocus("due"); }}>{due} due or overdue</span> : "none due"}
          onClick={() => setFocus("followup")} active={focus === "followup" || focus === "due"} />
        <Stat label="Renewals initiated" value={all.filter(FOCUS.renewing.test).length} tone="lime" icon={<Rocket size={14} />} sub="Renewal In Progress"
          onClick={() => setFocus("renewing")} active={focus === "renewing"} />
        <Stat label="Lapsing" value={all.filter(FOCUS.lapsing.test).length} tone="pink" icon={<BellRing size={14} />} sub="declined · win-back"
          onClick={() => setFocus("lapsing")} active={focus === "lapsing"} />
      </div>

      {open.length > 0 && <MissionBrief user={user} signature={signature} go={go} onAsk={onAsk} />}

      {focus ? (
        <div className="focusbar">
          <span>Reviewing <b>{FOCUS[focus].label}</b> · {shown?.length ?? 0} record{shown?.length === 1 ? "" : "s"}</span>
          <span className="hint">click a card to open the task</span>
          <span style={{ marginLeft: "auto" }} />
          <Btn small variant="ghost" onClick={() => setFocus(null)}>Clear filter ✕</Btn>
        </div>
      ) : (
      <div className="row between">
        <div className="seg">
          {(["active", "followup", "closed", "all"] as const).map((v) => (
            <button key={v} className={view === v ? "on" : ""} onClick={() => setView(v)}>
              {{ active: "Active", followup: "Follow-ups", closed: "Completed / Closed", all: "All" }[v]}
            </button>
          ))}
        </div>
        <div className="row">
          <span className="hint">Queue ordered by due follow-ups, then explainable priority score</span>
          <Btn icon={<Zap size={15} />} busy={busy} onClick={runScheduler}>Run renewal check</Btn>
        </div>
      </div>
      )}

      {shown === null ? <div className="panel ai-shimmer" style={{ height: 160 }} /> :
        shown.length === 0 ? (
          <Empty>
            {focus ? <>No records for {FOCUS[focus].label.toLowerCase()}.</> : <>No tasks in this view. {view === "active" && <>Run the renewal check to scan policies inside the pre-expiry window.</>}</>}
          </Empty>
        ) : (
          <div className="cards">
            {shown.map((t) => (
              <Panel key={t.task_id} className="tcard" glow={t.follow_up_due ? "pink" : t.customer_intent === "Follow up" ? "violet" : "cyan"}>
                <DaysRing days={t.days_to_expiry} />
                <div onClick={() => go(`task/${t.task_id}`)} style={{ minWidth: 0 }}>
                  <div className="row between" style={{ flexWrap: "nowrap" }}>
                    <h3>{t.customer_name}</h3>
                    <span className="mono tiny dim">{t.task_id}</span>
                  </div>
                  <div className="row" style={{ flexWrap: "nowrap", gap: 10, marginTop: 4 }}>
                    <VehiclePhoto model={t.vehicle} className="veh-thumb" />
                    <div className="meta" style={{ marginTop: 0 }}>{t.vehicle} {t.vehicle_year}<br />{t.policy_id} · expires {fmtDate(t.expiry_date)}</div>
                  </div>
                  <div className="row" style={{ marginTop: 10, gap: 6 }}>
                    <Chip tone={statusTone(t.renewal_status)}>{t.renewal_status}</Chip>
                    <Chip tone={statusTone(t.customer_intent)}>Intent: {t.customer_intent}</Chip>
                    {t.follow_up_date && <Chip tone={t.follow_up_due ? "pink" : "amber"}><CalendarClock size={11} /> {fmtDate(t.follow_up_date)}</Chip>}
                    <Chip tone="slate">{channelIcon(t.contact_pref)} {t.contact_pref}</Chip>
                    {t.uw_status !== "Not required" && <Chip tone={t.uw_status === "Approved" ? "lime" : t.uw_status === "Referred" ? "pink" : "amber"}>UW {t.uw_status}</Chip>}
                  </div>
                  <div style={{ marginTop: 12 }}>
                    <div className="row between tiny muted"><span><Sparkles size={11} /> Priority</span><span className="mono">{t.priority_score}/100</span></div>
                    <Bar value={t.priority_score} tone={t.priority_score >= 60 ? "violet" : "cyan"} />
                    <div className="tiny dim" style={{ marginTop: 6 }} title={t.priority_reasons.join("\n")}>{t.priority_reasons.slice(0, 2).join(" · ")}</div>
                  </div>
                  <div className="row between tiny muted" style={{ marginTop: 10 }}>
                    <span>Premium {inr(t.premium)} · attempts {t.contact_attempts}</span>
                    {user.role !== "officer" && <span>Officer: {t.officer_name}</span>}
                  </div>
                </div>
              </Panel>
            ))}
          </div>
        )}
    </>
  );
}
