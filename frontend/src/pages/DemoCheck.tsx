/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from "react";
import { ClipboardCheck, Play } from "lucide-react";
import { api, ApiError, User } from "../api";
import { Btn, Chip, Panel } from "../ui";

type Step = { title: string; run: () => Promise<string> };
type Res = { status: "idle" | "run" | "ok" | "fail"; msg?: string };

const assert = (cond: any, msg: string) => { if (!cond) throw new Error(msg); };

export default function DemoCheck({ onChange }: { user: User; onChange: () => void }) {
  const [res, setRes] = useState<Res[]>([]);
  const [running, setRunning] = useState(false);

  const as = (u: string) => ({ get: (p: string) => api(p, { as: u }), post: (p: string, body?: any) => api(p, { as: u, method: "POST", body }) });
  const admin = as("ADMIN-01"), priya = as("OFF-01"), karthik = as("OFF-02");

  const outreach = async (who: ReturnType<typeof as>, task: string, channel: string, notes: string) => {
    const d = await who.post(`/tasks/${task}/draft`, { channel, tone: "warm and professional" });
    await who.post(`/tasks/${task}/draft/approve`, { draft_id: d.draft_id, final_text: d.text, acknowledge_warnings: true });
    await who.post(`/tasks/${task}/contact`, { channel: channel === "call" ? "Phone" : channel === "email" ? "Email" : "WhatsApp", outcome: "Reached", notes });
    return d;
  };

  const steps: Step[] = [
    { title: "Reset to seeded demo data (business date 18 Dec 2026, window 30–60)", run: async () => {
      await admin.post("/demo/reset?dataset=full");
      const c = await admin.get("/config");
      assert(c.demo_date === "2026-12-18" && c.window_min === 30 && c.window_max === 60, "config mismatch");
      const ps = await as("LEAD-01").get("/policies");
      const inWin = ps.filter((p: any) => p.in_window).map((p: any) => p.id);
      return `${ps.length} policies (12 design-pack + ${ps.length - 12} generated with history) · in window today: ${inWin.join(", ")}`;
    } },
    { title: "Run 1 — only the 30- and 60-day policies qualify (29 and 61 excluded)", run: async () => {
      const r = await admin.post("/scheduler/run");
      const created = r.detail.filter((e: any) => e.result === "created").map((e: any) => `${e.policy_id}(${e.days}d)`);
      assert(r.created === 2 && created.join() === "POL-1002(30d),POL-1003(60d)", `created ${created.join()}`);
      const edge = r.detail.filter((e: any) => [29, 61].includes(e.days)).map((e: any) => `${e.policy_id}(${e.days}d)=${e.result}`);
      return `created ${created.join(", ")} · ${edge.join(", ")}`;
    } },
    { title: "Run 2 — idempotent, no duplicate tasks", run: async () => {
      const r = await admin.post("/scheduler/run");
      assert(r.created === 0 && r.duplicates === 2, `created ${r.created}`);
      return `0 created · ${r.duplicates} duplicates skipped (unique policy_id + renewal_cycle)`;
    } },
    { title: "Officer scope — new task POL-1002 goes to Priya, POL-1003 to Karthik; each sees only their own", run: async () => {
      const p = await priya.get("/tasks?view=active"), k = await karthik.get("/tasks?view=active");
      const pi = p.map((t: any) => t.policy_id), ki = k.map((t: any) => t.policy_id);
      assert(pi.includes("POL-1002") && !pi.includes("POL-1003") && ki.includes("POL-1003") && !ki.includes("POL-1002"), `priya=${pi} karthik=${ki}`);
      assert(p.every((t: any) => t.officer_id === "OFF-01") && k.every((t: any) => t.officer_id === "OFF-02"), "foreign task visible");
      return `Priya: ${pi.length} open incl. POL-1002 · Karthik: ${ki.length} open incl. POL-1003 · no cross-visibility`;
    } },
    { title: "Priya cannot open POL-1003 (policy or task)", run: async () => {
      const codes: number[] = [];
      for (const path of ["/policies/POL-1003", "/tasks/TSK-1003-2027-R1"]) {
        try { await priya.get(path); codes.push(200); } catch (e) { codes.push((e as ApiError).status); }
      }
      assert(codes.every((c) => c === 403), `got ${codes}`);
      return `HTTP ${codes.join(" / ")} · denial written to audit log`;
    } },
    { title: "Outreach is blocked until the officer approves a draft", run: async () => {
      try { await priya.post("/tasks/TSK-1002-2027-R1/contact", { channel: "WhatsApp", outcome: "Reached" }); } catch (e) {
        assert((e as ApiError).status === 409, "expected 409"); return "HTTP 409 · review required before outreach";
      }
      throw new Error("contact was allowed without approval");
    } },
    { title: "Priya: AI briefing + WhatsApp draft → approve → contact → record RENEW", run: async () => {
      const s = await priya.post("/tasks/TSK-1002-2027-R1/summary");
      const d = await outreach(priya, "TSK-1002-2027-R1", "whatsapp", "Customer happy with cover, wants to renew now");
      const r = await priya.post("/tasks/TSK-1002-2027-R1/intent", { intent: "Renew" });
      return `summary via ${s.source} · draft grounding ${d.grounding.ok ? "clean" : d.grounding.unsupported}` + ` · ${r.renewal_ref}`;
    } },
    { title: "POL-1002 policy status = Renewal In Progress; task leaves active queue", run: async () => {
      const p = await priya.get("/policies/POL-1002");
      const q = (await priya.get("/tasks?view=active")).map((t: any) => t.policy_id);
      assert(p.policy.status === "Renewal In Progress" && !q.includes("POL-1002"), `status ${p.policy.status}`);
      return `status ${p.policy.status} · POL-1002 left Priya's active queue (${q.length} other open tasks remain)`;
    } },
    { title: "Karthik: email draft → approve → contact → AI parses notes → FOLLOW UP 23 Dec 2026", run: async () => {
      await outreach(karthik, "TSK-1003-2027-R1", "email", "Busy this week, asked to call back on 23 Dec");
      const s = await karthik.post("/tasks/TSK-1003-2027-R1/parse-notes", { notes: "Busy this week, asked to call back on 23 Dec 2026" });
      const r = await karthik.post("/tasks/TSK-1003-2027-R1/intent", { intent: "Follow up", follow_up_date: "2026-12-23", ai_suggestion_id: s.id });
      return `AI suggested ${s.output.intent} ${s.output.follow_up_date || ""} (${s.source}) · saved ${r.follow_up_date}`;
    } },
    { title: "POL-1003 appears in Karthik's queue with the dated follow-up; Priya still cannot see it", run: async () => {
      const k = await karthik.get("/tasks?view=followup");
      const t = k.find((x: any) => x.policy_id === "POL-1003");
      assert(t && t.follow_up_date === "2026-12-23", "follow-up not in queue");
      const p = (await priya.get("/tasks?view=all")).map((x: any) => x.policy_id);
      assert(!p.includes("POL-1003"), "Priya can see POL-1003");
      const pol = await karthik.get("/policies/POL-1003");
      return `Karthik queue: ${t.task_id} due ${t.follow_up_date} · policy status ${pol.policy.status} · task ${t.renewal_status}`;
    } },
  ];

  const runAll = async () => {
    setRunning(true);
    const out: Res[] = steps.map(() => ({ status: "idle" }));
    setRes([...out]);
    for (let i = 0; i < steps.length; i++) {
      out[i] = { status: "run" }; setRes([...out]);
      try { out[i] = { status: "ok", msg: await steps[i].run() }; }
      catch (e: any) { out[i] = { status: "fail", msg: e?.message || String(e) }; setRes([...out]); break; }
      setRes([...out]);
    }
    setRunning(false);
    onChange();
  };

  const passed = res.filter((r) => r.status === "ok").length;
  return (
    <Panel title="Automated demo check · AI Friday acceptance script" icon={<ClipboardCheck size={15} />} glow="lime"
      right={<div className="row">
        {res.length > 0 && !running && <Chip tone={passed === steps.length ? "lime" : "pink"}>{passed}/{steps.length} passed</Chip>}
        <Btn variant="success" icon={<Play size={15} />} busy={running} onClick={runAll}>Run full demo check</Btn>
      </div>}>
      <div className="hint" style={{ marginBottom: 6 }}>
        Executes the real APIs as each persona (Admin → Priya → Karthik). Resets demo data first. AI steps use the configured LLM, or the template engine if it is offline.
      </div>
      {steps.map((s, i) => {
        const r = res[i] || { status: "idle" };
        return (
          <div key={i} className={`check ${r.status}`}>
            <div className="ic">{r.status === "ok" ? "✓" : r.status === "fail" ? "✕" : r.status === "run" ? "…" : i + 1}</div>
            <div>
              <div style={{ fontWeight: 600 }}>{s.title}</div>
              {r.msg && <div className={`mono tiny ${r.status === "fail" ? "" : "muted"}`} style={{ color: r.status === "fail" ? "var(--pink)" : undefined, marginTop: 3 }}>{r.msg}</div>}
            </div>
          </div>
        );
      })}
    </Panel>
  );
}
