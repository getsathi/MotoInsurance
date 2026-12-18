"""MOTO Renewal Workbench API (koVAI Insurance Company)."""
from __future__ import annotations

import asyncio
import difflib
import json
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Literal, Optional

import base64

from fastapi import Depends, FastAPI, Header, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import ai, engine, tokenomics, vahan, vehicle_media
from .config import BASE_DIR, mask, settings, update_env
from .db import audit, get_config, get_conn, now_iso, row, rows, set_config
from .seed import ensure_seeded, reset_and_seed


# ====================================================================== lifecycle
async def _auto_scheduler() -> None:
    """Daily scheduler. Off by default so the demo run stays manual and repeatable."""
    last_day = None
    while True:
        await asyncio.sleep(60)
        with get_conn() as conn:
            if get_config(conn)["auto_scheduler"] and last_day != date.today():
                engine.run_scheduler(conn, "auto-scheduler")
                last_day = date.today()


def _backfill_underwriting() -> None:
    """Tasks created before underwriter approval existed: flag the ones whose price needs review."""
    with get_conn() as conn:
        for t in rows(conn, "SELECT task_id, policy_id FROM tasks WHERE task_state='Open' AND uw_by IS NULL"
                            " AND uw_status='Not required'"):
            p, claims, today, _ = policy_bundle(conn, t["policy_id"])
            if engine.price_band(p, claims, today)["needs_underwriter"]:
                conn.execute("UPDATE tasks SET uw_status='Pending' WHERE task_id=?", (t["task_id"],))


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_seeded()
    _backfill_underwriting()
    task = asyncio.create_task(_auto_scheduler())
    yield
    task.cancel()


app = FastAPI(title=settings.APP_NAME, version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ====================================================================== auth / scope
class User(BaseModel):
    id: str
    name: str
    role: str
    title: Optional[str] = None
    avatar: Optional[str] = None


def current_user(x_user: str = Header(default="")) -> User:
    if not x_user:
        raise HTTPException(401, "Select a user (X-User header missing)")
    with get_conn() as conn:
        u = row(conn, "SELECT * FROM users WHERE id=?", (x_user,))
    if not u:
        raise HTTPException(401, f"Unknown user {x_user}")
    return User(**u)


def require_role(user: User, *roles: str) -> None:
    if user.role not in roles:
        raise HTTPException(403, f"Role '{user.role}' cannot perform this action")


def scope_clause(user: User, alias: str = "") -> tuple[str, tuple]:
    """Officers only ever see their own assigned policies/tasks."""
    if user.role == "officer":
        return f" AND {alias}officer_id = ?", (user.id,)
    return "", ()


def load_task(conn, task_id: str, user: User) -> dict:
    t = row(conn, "SELECT * FROM tasks WHERE task_id=?", (task_id,))
    if not t:
        raise HTTPException(404, "Task not found")
    if user.role == "officer" and t["officer_id"] != user.id:
        audit(conn, user.id, "ACCESS_DENIED", task_id, {"reason": "not assigned officer"})
        raise HTTPException(403, "This task is assigned to another officer")
    return t


def require_owner(t: dict, user: User) -> None:
    if user.role != "officer" or t["officer_id"] != user.id:
        raise HTTPException(403, "Only the assigned officer can act on this task")


def require_open(t: dict) -> None:
    if t["task_state"] != "Open":
        raise HTTPException(409, f"Task is {t['task_state']}")


def policy_bundle(conn, policy_id: str) -> tuple[dict, list[dict], date, dict]:
    cfg = get_config(conn)
    today = date.fromisoformat(cfg["demo_date"])
    p = engine.hydrate_policy(row(conn, "SELECT * FROM policies WHERE id=?", (policy_id,)), today, cfg)
    claims = rows(conn, "SELECT * FROM claims WHERE policy_id=? ORDER BY claim_date DESC", (policy_id,))
    return p, claims, today, cfg


# ====================================================================== meta
@app.get("/api/health")
def health():
    with get_conn() as conn:
        cfg = get_config(conn)
    return {"ok": True, "app": settings.APP_NAME, "config": cfg, "ai": ai.ai_status()}


@app.get("/api/users")
def list_users():
    with get_conn() as conn:
        out = rows(conn, "SELECT * FROM users ORDER BY role, id")
        pol = {r["officer_id"]: r["n"] for r in rows(conn, "SELECT officer_id, COUNT(*) n FROM policies GROUP BY officer_id")}
        opn = {r["officer_id"]: r["n"] for r in rows(conn, "SELECT officer_id, COUNT(*) n FROM tasks WHERE task_state='Open' GROUP BY officer_id")}
        uw = row(conn, "SELECT COUNT(*) n FROM tasks WHERE uw_status='Pending' AND task_state='Open'")["n"]
    for u in out:
        u["policies"], u["open_tasks"] = pol.get(u["id"], 0), opn.get(u["id"], 0)
        if u["role"] == "underwriter":
            u["open_tasks"] = uw
    return out


@app.get("/api/me")
def me(user: User = Depends(current_user)):
    return user


# ====================================================================== config
class ConfigIn(BaseModel):
    demo_date: Optional[str] = None
    window_min: Optional[int] = Field(default=None, ge=0, le=365)
    window_max: Optional[int] = Field(default=None, ge=0, le=365)
    auto_scheduler: Optional[bool] = None


@app.get("/api/config")
def read_config(user: User = Depends(current_user)):
    with get_conn() as conn:
        return get_config(conn)


@app.put("/api/config")
def update_config(body: ConfigIn, user: User = Depends(current_user)):
    require_role(user, "admin")
    with get_conn() as conn:
        cfg = get_config(conn)
        new = {**cfg, **{k: v for k, v in body.model_dump().items() if v is not None}}
        if new["window_min"] > new["window_max"]:
            raise HTTPException(422, "window_min must be <= window_max")
        date.fromisoformat(new["demo_date"])
        for k, v in new.items():
            set_config(conn, k, v)
        audit(conn, user.id, "CONFIG_UPDATED", "config", {"before": cfg, "after": new})
        return new


@app.post("/api/demo/reset")
def demo_reset(dataset: Literal["full", "core"] = "full", user: User = Depends(current_user)):
    require_role(user, "admin", "lead")
    reset_and_seed(actor=user.id, dataset=dataset)
    return {"ok": True, "dataset": dataset}


# ====================================================================== scheduler
@app.post("/api/scheduler/run")
def scheduler_run(user: User = Depends(current_user)):
    with get_conn() as conn:
        return engine.run_scheduler(conn, user.id)


@app.get("/api/scheduler/runs")
def scheduler_runs(user: User = Depends(current_user)):
    with get_conn() as conn:
        out = rows(conn, "SELECT * FROM scheduler_runs ORDER BY id DESC LIMIT 20")
    for r in out:
        r["detail"] = json.loads(r["detail"] or "[]")
    return out


# ====================================================================== policies
@app.get("/api/policies")
def list_policies(user: User = Depends(current_user)):
    with get_conn() as conn:
        cfg = get_config(conn)
        today = date.fromisoformat(cfg["demo_date"])
        sc, params = scope_clause(user)
        ps = rows(conn, "SELECT * FROM policies WHERE 1=1" + sc + " ORDER BY expiry_date", params)
        tasks = {t["policy_id"]: t for t in rows(conn, "SELECT * FROM tasks")}
        claims = rows(conn, "SELECT policy_id, COUNT(*) n FROM claims GROUP BY policy_id")
        cmap = {c["policy_id"]: c["n"] for c in claims}
        officers = {u["id"]: u["name"] for u in rows(conn, "SELECT id, name FROM users")}
    out = []
    for p in ps:
        hp = engine.hydrate_policy(p, today, cfg)
        hp.pop("phone", None) if user.role == "underwriter" else None
        hp["officer_name"] = officers.get(hp["officer_id"])
        hp["claims_count"] = cmap.get(hp["id"], 0)
        t = tasks.get(hp["id"])
        hp["task"] = ({k: t[k] for k in ("task_id", "renewal_status", "customer_intent", "task_state", "follow_up_date")}
                      if t else None)
        out.append(hp)
    return out


@app.get("/api/policies/{policy_id}")
def get_policy(policy_id: str, user: User = Depends(current_user)):
    with get_conn() as conn:
        p0 = row(conn, "SELECT officer_id FROM policies WHERE id=?", (policy_id,))
        if not p0:
            raise HTTPException(404, "Policy not found")
        if user.role == "officer" and p0["officer_id"] != user.id:
            audit(conn, user.id, "ACCESS_DENIED", policy_id, {"reason": "not assigned officer"})
            raise HTTPException(403, "This policy is assigned to another officer")
        p, claims, today, _ = policy_bundle(conn, policy_id)
        return {"policy": p, "claims": claims, "insights": _ins(conn, p, claims, today)}


# ====================================================================== tasks
@app.get("/api/tasks")
def list_tasks(view: Literal["active", "followup", "closed", "all"] = "active", user: User = Depends(current_user)):
    with get_conn() as conn:
        cfg = get_config(conn)
        today = date.fromisoformat(cfg["demo_date"])
        sc, params = scope_clause(user, "t.")
        q = ("SELECT t.*, p.customer_name, p.vehicle, p.vehicle_year, p.expiry_date, p.premium, p.contact_pref,"
             " p.status AS policy_status, u.name AS officer_name FROM tasks t JOIN policies p ON p.id = t.policy_id"
             " JOIN users u ON u.id = t.officer_id WHERE 1=1" + sc)
        if view == "active":
            q += " AND t.task_state = 'Open'"
        elif view == "followup":
            q += " AND t.task_state = 'Open' AND t.customer_intent = 'Follow up'"
        elif view == "closed":
            q += " AND t.task_state != 'Open'"
        out = rows(conn, q, params)
    for t in out:
        t["days_to_expiry"] = (date.fromisoformat(t["expiry_date"]) - today).days
        t["priority_reasons"] = json.loads(t["priority_reasons"] or "[]")
        t["follow_up_due"] = bool(t["follow_up_date"] and t["follow_up_date"] <= today.isoformat())
    # follow-ups that are due float to the top, then by priority
    out.sort(key=lambda t: (not t["follow_up_due"], t["follow_up_date"] or "9999", -(t["priority_score"] or 0)))
    return out


@app.get("/api/tasks/{task_id}")
def get_task(task_id: str, user: User = Depends(current_user)):
    with get_conn() as conn:
        t = load_task(conn, task_id, user)
        p, claims, today, cfg = policy_bundle(conn, t["policy_id"])
        t["priority_reasons"] = json.loads(t["priority_reasons"] or "[]")
        officer = row(conn, "SELECT name FROM users WHERE id=?", (t["officer_id"],))
        uw_user = row(conn, "SELECT name FROM users WHERE id=?", (t["uw_by"],)) if t.get("uw_by") else None
        t["uw_by_name"] = uw_user["name"] if uw_user else None
        attempts = rows(conn, "SELECT * FROM contact_attempts WHERE task_id=? ORDER BY id DESC", (task_id,))
        drafts = rows(conn, "SELECT * FROM drafts WHERE task_id=? ORDER BY id DESC", (task_id,))
        for d in drafts:
            d["grounding"] = json.loads(d["grounding"] or "{}")
        summary = row(conn, "SELECT * FROM ai_outputs WHERE task_id=? AND kind='coverage_summary' ORDER BY id DESC LIMIT 1",
                      (task_id,))
        if summary:
            summary["output"] = json.loads(summary["output"])
            summary.pop("prompt", None)
        ins = _ins(conn, p, claims, today)
        return {"task": t, "policy": p, "claims": claims, "insights": ins, "officer_name": officer["name"],
                "attempts": attempts, "drafts": drafts, "summary": summary, "demo_date": cfg["demo_date"],
                "facts": _facts(p, claims, ins, officer["name"], today),
                "registry": vahan.lookup(p, today),
                "vehicle_image": vehicle_media.meta(vehicle_media.get(p["vehicle"], allow_fetch=False)),
                "inspections": _inspections(conn, task_id)}


# ====================================================================== vehicle: photo discount, registry facts
def accepted_discount(conn, policy_id: str) -> float:
    r = row(conn, "SELECT rule_discount_pct FROM vehicle_inspections WHERE policy_id=? AND status='Accepted'"
                  " ORDER BY id DESC LIMIT 1", (policy_id,))
    return float(r["rule_discount_pct"]) if r else 0.0


def _ins(conn, p: dict, claims: list[dict], today: date) -> dict:
    return engine.insights(p, claims, today, accepted_discount(conn, p["id"]))


def _facts(p: dict, claims: list[dict], ins: dict, officer_name: str, today: date) -> dict:
    f = ai.build_facts(p, claims, ins, officer_name, today)
    puc = vahan.lookup(p, today)["puc"]
    f["pollution_certificate"] = (f"valid until {ai.fmt_date(puc['valid_upto'])}" if puc["status"] == "Valid" else
                                  f"EXPIRED on {ai.fmt_date(puc['valid_upto'])} - must be renewed before the policy"
                                  if puc["status"] == "Expired" else "not required (electric vehicle)")
    pr = ins["pricing"]
    if pr["inspection_discount_pct"]:
        f["verified_photo_discount"] = (f"{pr['inspection_discount_pct']:g}% off own-damage premium, "
                                        f"INR {pr['inspection_saving']:,} already included in the renewal range")
    return f


def _inspections(conn, task_id: str) -> list[dict]:
    out = rows(conn, "SELECT id, task_id, policy_id, mime, size_bytes, uploaded_by, uploaded_at, ai_output_id, ai_result,"
                     " source, model, rule_discount_pct, rule_reasons, status, reviewed_by, reviewed_at, review_note"
                     " FROM vehicle_inspections WHERE task_id=? ORDER BY id DESC", (task_id,))
    for r in out:
        r["ai_result"] = json.loads(r["ai_result"] or "null")
        r["rule_reasons"] = json.loads(r["rule_reasons"] or "[]")
    return out


def _facts_for(conn, t: dict) -> tuple[dict, date]:
    p, claims, today, _ = policy_bundle(conn, t["policy_id"])
    officer = row(conn, "SELECT name FROM users WHERE id=?", (t["officer_id"],))
    return _facts(p, claims, _ins(conn, p, claims, today), officer["name"], today), today


@app.post("/api/tasks/{task_id}/summary")
def gen_summary(task_id: str, user: User = Depends(current_user)):
    with get_conn() as conn:
        t = load_task(conn, task_id, user)
        facts, _ = _facts_for(conn, t)
    # the LLM call happens outside the DB transaction; logging opens a new short one
    with get_conn() as conn:
        ai.actor.set(user.id)
        res = ai.coverage_summary(conn, task_id, facts)
        audit(conn, user.id, "AI_SUMMARY_GENERATED", task_id, {"ai_output_id": res["id"], "source": res["source"],
                                                                 "model": res["model"]})
    return res


class DraftIn(BaseModel):
    channel: Literal["call", "email", "whatsapp"] = "call"
    tone: str = "warm and professional"


@app.post("/api/tasks/{task_id}/draft")
def gen_draft(task_id: str, body: DraftIn, user: User = Depends(current_user)):
    with get_conn() as conn:
        t = load_task(conn, task_id, user)
        require_owner(t, user)
        require_open(t)
        facts, _ = _facts_for(conn, t)
    with get_conn() as conn:
        ai.actor.set(user.id)
        res = ai.outreach_draft(conn, task_id, facts, body.channel, body.tone)
        text = (res["output"].get("subject") + "\n\n" if res["output"].get("subject") else "") + res["output"]["body"]
        cur = conn.execute(
            "INSERT INTO drafts (task_id, channel, tone, ai_text, final_text, status, grounding, model, source, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (task_id, body.channel, body.tone, text, text, "Draft", json.dumps(res["grounding"]), res["model"],
             res["source"], now_iso()),
        )
        res["draft_id"] = cur.lastrowid
        res["text"] = text
        audit(conn, user.id, "AI_DRAFT_GENERATED", task_id, {"draft_id": cur.lastrowid, "channel": body.channel,
                                                               "source": res["source"], "grounding": res["grounding"]})
    return res


class ApproveIn(BaseModel):
    draft_id: int
    final_text: str = Field(min_length=10)
    acknowledge_warnings: bool = False


@app.post("/api/tasks/{task_id}/draft/approve")
def approve_draft(task_id: str, body: ApproveIn, user: User = Depends(current_user)):
    with get_conn() as conn:
        t = load_task(conn, task_id, user)
        require_owner(t, user)
        require_open(t)
        d = row(conn, "SELECT * FROM drafts WHERE id=? AND task_id=?", (body.draft_id, task_id))
        if not d:
            raise HTTPException(404, "Draft not found")
        facts, _ = _facts_for(conn, t)
        g = ai.grounding_check(body.final_text, facts)
        if not g["ok"] and not body.acknowledge_warnings:
            raise HTTPException(422, {"message": "Draft contains figures not on record", "grounding": g})
        ratio = round(1 - difflib.SequenceMatcher(None, d["ai_text"], body.final_text).ratio(), 3)
        conn.execute("UPDATE drafts SET status='Superseded' WHERE task_id=? AND status='Approved'", (task_id,))
        conn.execute("UPDATE drafts SET final_text=?, status='Approved', grounding=?, approved_at=?, approved_by=?,"
                     " edit_ratio=? WHERE id=?",
                     (body.final_text, json.dumps(g), now_iso(), user.id, ratio, body.draft_id))
        conn.execute("UPDATE tasks SET approved_draft_id=?, updated_at=? WHERE task_id=?",
                     (body.draft_id, now_iso(), task_id))
        audit(conn, user.id, "DRAFT_APPROVED", task_id, {
            "draft_id": body.draft_id, "channel": d["channel"], "edit_ratio": ratio, "ai_source": d["source"],
            "grounding": g, "ai_text": d["ai_text"], "final_text": body.final_text})
        return {"ok": True, "edit_ratio": ratio, "grounding": g}


class ContactIn(BaseModel):
    channel: Literal["Phone", "Email", "WhatsApp", "SMS"]
    outcome: Literal["Reached", "No answer", "Left message", "Sent"]
    notes: str = ""


@app.post("/api/tasks/{task_id}/contact")
def log_contact(task_id: str, body: ContactIn, user: User = Depends(current_user)):
    with get_conn() as conn:
        t = load_task(conn, task_id, user)
        require_owner(t, user)
        require_open(t)
        if not t["approved_draft_id"]:
            raise HTTPException(409, "Officer review required: approve a script or draft before contacting the customer")
        today = engine.demo_date(conn).isoformat()
        same_day = row(conn, "SELECT COUNT(*) n FROM contact_attempts WHERE task_id=? AND business_date=? AND outcome='Reached'",
                       (task_id, today))["n"]
        conn.execute("INSERT INTO contact_attempts (task_id, at, business_date, channel, outcome, notes, officer_id)"
                     " VALUES (?,?,?,?,?,?,?)", (task_id, now_iso(), today, body.channel, body.outcome, body.notes, user.id))
        conn.execute("UPDATE tasks SET contact_attempts = contact_attempts + 1, updated_at=? WHERE task_id=?",
                     (now_iso(), task_id))
        audit(conn, user.id, "CONTACT_LOGGED", task_id, body.model_dump())
        return {"ok": True, "warning": "Customer already reached today - avoid double contact" if same_day else None}


class NotesIn(BaseModel):
    notes: str = Field(min_length=3)


@app.post("/api/tasks/{task_id}/parse-notes")
def parse_notes(task_id: str, body: NotesIn, user: User = Depends(current_user)):
    with get_conn() as conn:
        t = load_task(conn, task_id, user)
        require_owner(t, user)
        today = engine.demo_date(conn)
    with get_conn() as conn:
        ai.actor.set(user.id)
        res = ai.parse_notes(conn, task_id, body.notes, today)
        audit(conn, user.id, "AI_INTENT_SUGGESTED", task_id, {"ai_output_id": res["id"], "suggestion": res["output"]})
    return res


class IntentIn(BaseModel):
    intent: Literal["Renew", "Follow up", "Decline"]
    follow_up_date: Optional[str] = None
    decline_reason: Optional[str] = None
    notes: str = ""
    ai_suggestion_id: Optional[int] = None


@app.post("/api/tasks/{task_id}/intent")
def record_intent(task_id: str, body: IntentIn, user: User = Depends(current_user)):
    with get_conn() as conn:
        t = load_task(conn, task_id, user)
        require_owner(t, user)
        require_open(t)
        if t["contact_attempts"] < 1:
            raise HTTPException(409, "Log a contact attempt before recording customer intent")
        today = engine.demo_date(conn)
        result: dict = {"intent": body.intent}
        if body.intent == "Renew":
            if t["uw_status"] in ("Pending", "Referred"):
                raise HTTPException(409, "Underwriter approval required: the renewal price is outside the indicative band "
                                         "or the case is high-risk")
            # renewal initiation strictly follows the captured intent -> mocked policy admin system
            ref = f"REN-{t['policy_id'].split('-')[1]}-{datetime.now().strftime('%H%M%S')}"
            conn.execute("UPDATE tasks SET customer_intent='Renew', renewal_status='Renewal In Progress',"
                         " task_state='Completed', follow_up_date=NULL, renewal_ref=?, updated_at=? WHERE task_id=?",
                         (ref, now_iso(), task_id))
            conn.execute("UPDATE policies SET status='Renewal In Progress' WHERE id=?", (t["policy_id"],))
            audit(conn, "policy-admin-system", "RENEWAL_INITIATED", t["policy_id"], {"renewal_ref": ref, "task_id": task_id})
            result.update(renewal_ref=ref, renewal_status="Renewal In Progress")
        elif body.intent == "Follow up":
            if not body.follow_up_date:
                raise HTTPException(422, "Follow-up date is required")
            fu = date.fromisoformat(body.follow_up_date)
            p = row(conn, "SELECT expiry_date FROM policies WHERE id=?", (t["policy_id"],))
            if fu <= today:
                raise HTTPException(422, "Follow-up date must be after the business date")
            if fu > date.fromisoformat(p["expiry_date"]):
                raise HTTPException(422, "Follow-up date must be before policy expiry")
            conn.execute("UPDATE tasks SET customer_intent='Follow up', follow_up_date=?, updated_at=? WHERE task_id=?",
                         (fu.isoformat(), now_iso(), task_id))
            result.update(follow_up_date=fu.isoformat(), renewal_status=t["renewal_status"])
        else:
            if not (body.decline_reason or "").strip():
                raise HTTPException(422, "Decline reason is required")
            conn.execute("UPDATE tasks SET customer_intent='Decline', decline_reason=?, renewal_status='Lapsing',"
                         " task_state='Closed', follow_up_date=NULL, updated_at=? WHERE task_id=?",
                         (body.decline_reason, now_iso(), task_id))
            conn.execute("UPDATE policies SET status='Lapsing' WHERE id=?", (t["policy_id"],))
            result.update(renewal_status="Lapsing")
        audit(conn, user.id, "INTENT_RECORDED", task_id, {**body.model_dump(), **result})
        return result


class UnderwriteIn(BaseModel):
    decision: Literal["Approved", "Referred"]
    premium: Optional[int] = Field(default=None, gt=0)
    note: str = Field(min_length=3, max_length=500)


@app.post("/api/tasks/{task_id}/underwrite")
def underwrite(task_id: str, body: UnderwriteIn, user: User = Depends(current_user)):
    """Underwriter approves (with the final renewal premium) or refers a flagged renewal."""
    require_role(user, "underwriter")
    with get_conn() as conn:
        t = load_task(conn, task_id, user)
        require_open(t)
        if t["uw_status"] == "Not required":
            raise HTTPException(409, "This renewal is within the band - no underwriter decision needed")
        if body.decision == "Approved" and not body.premium:
            raise HTTPException(422, "Approved premium is required")
        p, claims, today, _ = policy_bundle(conn, t["policy_id"])
        band = engine.price_band(p, claims, today, accepted_discount(conn, p["id"]))
        conn.execute("UPDATE tasks SET uw_status=?, uw_premium=?, uw_note=?, uw_by=?, uw_at=?, updated_at=? WHERE task_id=?",
                     (body.decision, body.premium if body.decision == "Approved" else None, body.note, user.id, now_iso(),
                      now_iso(), task_id))
        audit(conn, user.id, f"UNDERWRITER_{body.decision.upper()}", task_id,
              {**body.model_dump(), "indicative_low": band["indicative_low"], "indicative_high": band["indicative_high"],
               "current_premium": band["current_premium"]})
        return {"ok": True, "uw_status": body.decision}


class ReassignIn(BaseModel):
    officer_id: str


@app.post("/api/tasks/{task_id}/reassign")
def reassign(task_id: str, body: ReassignIn, user: User = Depends(current_user)):
    require_role(user, "lead")
    with get_conn() as conn:
        t = load_task(conn, task_id, user)
        o = row(conn, "SELECT * FROM users WHERE id=? AND role='officer'", (body.officer_id,))
        if not o:
            raise HTTPException(422, "Target must be an officer")
        conn.execute("UPDATE tasks SET officer_id=?, updated_at=? WHERE task_id=?", (o["id"], now_iso(), task_id))
        conn.execute("UPDATE policies SET officer_id=? WHERE id=?", (o["id"], t["policy_id"]))
        audit(conn, user.id, "TASK_REASSIGNED", task_id, {"from": t["officer_id"], "to": o["id"]})
        return {"ok": True}


# ====================================================================== AI copilot
class CopilotIn(BaseModel):
    question: str = Field(min_length=2, max_length=600)
    task_id: Optional[str] = None


def _workspace(conn, user: User, task_id: Optional[str]) -> dict:
    """Everything the copilot may see - already filtered to the user's scope, contact details excluded."""
    cfg = get_config(conn)
    today = date.fromisoformat(cfg["demo_date"])
    sc, params = scope_clause(user, "t.")
    ts = rows(conn, "SELECT t.*, p.customer_name FROM tasks t JOIN policies p ON p.id=t.policy_id"
                    " WHERE t.task_state='Open'" + sc, params)
    open_tasks = []
    for t in ts:
        p, claims, _, _ = policy_bundle(conn, t["policy_id"])
        ins = _ins(conn, p, claims, today)
        open_tasks.append({
            "task_id": t["task_id"], "policy_id": t["policy_id"], "customer": t["customer_name"],
            "vehicle": f"{p['vehicle']} {p['vehicle_year']}", "days_to_expiry": p["days_to_expiry"],
            "priority_score": t["priority_score"], "priority_reasons": json.loads(t["priority_reasons"] or "[]"),
            "intent": t["customer_intent"], "follow_up_date": t["follow_up_date"], "attempts": t["contact_attempts"],
            "draft_approved": bool(t["approved_draft_id"]), "underwriter_status": t["uw_status"], "preferred_channel": p["contact_pref"],
            "premium_now": p["premium"], "renewal_range": [ins["pricing"]["indicative_low"], ins["pricing"]["indicative_high"]],
            "risk_flags": [f["label"] for f in ins["risk_flags"]], "suggested_add_ons": [c["addon"] for c in ins["cross_sell"]],
        })
    closed = rows(conn, "SELECT t.task_id, t.customer_intent, t.renewal_status, p.customer_name FROM tasks t JOIN policies p"
                        " ON p.id=t.policy_id WHERE t.task_state!='Open'" + sc, params)
    ws = {"user": f"{user.name} ({user.title})", "role": user.role, "business_date": today.isoformat(),
          "window": f"{cfg['window_min']}-{cfg['window_max']} days", "open_tasks": open_tasks, "closed_tasks": closed}
    if task_id:
        t = load_task(conn, task_id, user)
        facts, _ = _facts_for(conn, t)
        ws["focus_task"] = {"task_id": task_id, "facts": facts}
    return ws


@app.post("/api/copilot")
def copilot(body: CopilotIn, user: User = Depends(current_user)):
    with get_conn() as conn:
        ws = _workspace(conn, user, body.task_id)
    with get_conn() as conn:
        ai.actor.set(user.id)
        res = ai.copilot(conn, user.id, body.question, ws)
        audit(conn, user.id, "AI_COPILOT_QUERY", body.task_id or "workspace",
              {"question": body.question, "ai_output_id": res["id"], "source": res["source"]})
    return res


# ====================================================================== dashboard / audit / AI
@app.get("/api/dashboard")
def dashboard(user: User = Depends(current_user)):
    with get_conn() as conn:
        cfg = get_config(conn)
        today = cfg["demo_date"]
        sc, params = scope_clause(user, "t.")
        tasks = rows(conn, "SELECT t.*, u.name officer_name FROM tasks t JOIN users u ON u.id=t.officer_id WHERE 1=1" + sc, params)
        drafts = rows(conn, "SELECT d.* FROM drafts d JOIN tasks t ON t.task_id=d.task_id WHERE d.status IN ('Approved','Superseded')" + sc, params)
        ai_rows = rows(conn, "SELECT source, COUNT(*) n, AVG(latency_ms) lat FROM ai_outputs GROUP BY source")
        policies = rows(conn, "SELECT status, COUNT(*) n FROM policies GROUP BY status")
        officers = rows(conn, "SELECT id, name FROM users WHERE role='officer'")
    by_officer = []
    for o in officers:
        mine = [t for t in tasks if t["officer_id"] == o["id"]]
        by_officer.append({"officer_id": o["id"], "name": o["name"], "open": sum(t["task_state"] == "Open" for t in mine),
                           "completed": sum(t["task_state"] == "Completed" for t in mine),
                           "closed": sum(t["task_state"] == "Closed" for t in mine)})
    intents = {}
    for t in tasks:
        intents[t["customer_intent"]] = intents.get(t["customer_intent"], 0) + 1
    overdue = [t["task_id"] for t in tasks if t["follow_up_date"] and t["follow_up_date"] <= today and t["task_state"] == "Open"]
    unedited = sum(1 for d in drafts if (d["edit_ratio"] or 0) < 0.02)
    return {
        "demo_date": today, "total_tasks": len(tasks), "open": sum(t["task_state"] == "Open" for t in tasks),
        "renewals_initiated": sum(t["renewal_status"] == "Renewal In Progress" for t in tasks),
        "lapsing": sum(t["renewal_status"] == "Lapsing" for t in tasks),
        "followups": sum(t["customer_intent"] == "Follow up" and t["task_state"] == "Open" for t in tasks),
        "overdue_followups": overdue, "by_officer": by_officer, "intents": intents,
        "policy_status": {p["status"]: p["n"] for p in policies},
        "conversion_pct": round(100 * sum(t["customer_intent"] == "Renew" for t in tasks) /
                                max(1, sum(t["customer_intent"] != "None" for t in tasks))),
        "ai": {"drafts_approved": len(drafts), "accepted_unedited": unedited,
               "acceptance_rate": round(100 * unedited / len(drafts)) if drafts else None,
               "avg_edit_ratio": round(sum((d["edit_ratio"] or 0) for d in drafts) / len(drafts), 3) if drafts else None,
               "calls": {r["source"]: {"count": r["n"], "avg_latency_ms": int(r["lat"] or 0)} for r in ai_rows}},
    }


@app.get("/api/audit")
def audit_log(limit: int = 200, user: User = Depends(current_user)):
    require_role(user, "compliance", "admin", "lead")
    with get_conn() as conn:
        out = rows(conn, "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,))
    for r in out:
        r["detail"] = json.loads(r["detail"] or "{}")
    return out


@app.get("/api/ai/outputs")
def ai_outputs(limit: int = 100, user: User = Depends(current_user)):
    require_role(user, "compliance", "admin", "lead")
    with get_conn() as conn:
        out = rows(conn, "SELECT * FROM ai_outputs ORDER BY id DESC LIMIT ?", (limit,))
    for r in out:
        r["output"] = json.loads(r["output"] or "{}")
    return out


@app.get("/api/ai/status")
def ai_status_ep():
    return ai.ai_status()


@app.post("/api/ai/test")
def ai_test(user: User = Depends(current_user)):
    ai.actor.set(user.id)
    return ai.ping()


class AIConfigIn(BaseModel):
    provider: Literal["openai_compatible", "anthropic", "none"]
    base_url: Optional[str] = None
    genai_key: Optional[str] = None        # blank/None keeps the stored key
    genai_model: Optional[str] = None
    anthropic_key: Optional[str] = None
    anthropic_model: Optional[str] = None


def _ai_config_view() -> dict:
    return {"provider": settings.LLM_PROVIDER, "base_url": settings.GENAI_API_BASE_URL,
            "genai_model": settings.GENAI_MODEL, "genai_key_hint": mask(settings.GENAI_API_KEY),
            "anthropic_model": settings.ANTHROPIC_MODEL, "anthropic_key_hint": mask(settings.ANTHROPIC_API_KEY)}


@app.get("/api/ai/config")
def get_ai_config(user: User = Depends(current_user)):
    require_role(user, "admin")
    return _ai_config_view()


@app.put("/api/ai/config")
def put_ai_config(body: AIConfigIn, user: User = Depends(current_user)):
    """Store provider settings in backend/.env (server side only), reload, and test the connection."""
    require_role(user, "admin")
    vals = {"LLM_PROVIDER": body.provider}
    if body.base_url is not None and body.base_url.strip():
        vals["GENAI_API_BASE_URL"] = body.base_url.strip()
    if body.genai_model and body.genai_model.strip():
        vals["GENAI_MODEL"] = body.genai_model.strip()
    if body.genai_key and body.genai_key.strip():
        vals["GENAI_API_KEY"] = body.genai_key.strip()
    if body.anthropic_model and body.anthropic_model.strip():
        vals["ANTHROPIC_MODEL"] = body.anthropic_model.strip()
    if body.anthropic_key and body.anthropic_key.strip():
        vals["ANTHROPIC_API_KEY"] = body.anthropic_key.strip()
    update_env(vals)
    ai.reset_state()
    ai.actor.set(user.id)
    test = ai.ping() if body.provider != "none" else {"ok": True, "note": "template engine only"}
    with get_conn() as conn:  # never log secrets
        audit(conn, user.id, "AI_PROVIDER_UPDATED", "ai-config",
              {**{k: v for k, v in vals.items() if "KEY" not in k},
               "keys_changed": [k for k in vals if "KEY" in k], "test_ok": test.get("ok")})
    return {"config": _ai_config_view(), "test": test}


@app.get("/api/ai/models")
def ai_models(user: User = Depends(current_user)):
    """List models offered by the configured OpenAI-compatible gateway (e.g. genailab.tcs.in)."""
    if settings.LLM_PROVIDER != "openai_compatible":
        return {"provider": settings.LLM_PROVIDER, "models": [settings.model_name]}
    try:
        from openai import DefaultHttpxClient, OpenAI
        base = settings.GENAI_API_BASE_URL if settings.GENAI_API_BASE_URL.endswith("/v1") else settings.GENAI_API_BASE_URL + "/v1"
        c = OpenAI(base_url=base, api_key=settings.GENAI_API_KEY or "none",
                   http_client=DefaultHttpxClient(verify=settings.GENAI_VERIFY_SSL, timeout=20))
        return {"provider": settings.LLM_PROVIDER, "models": sorted(m.id for m in c.models.list())}
    except Exception as e:
        return {"provider": settings.LLM_PROVIDER, "models": [], "error": f"{type(e).__name__}: {str(e)[:160]}"}


# ====================================================================== serve built frontend (single-port demo)
# ====================================================================== vehicle images, registry, inspection
@app.get("/api/vehicle-image")
def vehicle_image(model: str):
    """Reference photo of a model (no customer data). Fetched from Wikipedia on first use, then served from SQLite."""
    r = vehicle_media.get(model)
    if not r:
        raise HTTPException(404, "No reference image for this model")
    return Response(content=r["data"], media_type=r["mime"], headers={"Cache-Control": "public, max-age=86400"})


@app.get("/api/vehicle-image/meta")
def vehicle_image_meta(model: str):
    return vehicle_media.meta(vehicle_media.get(model)) or {"model": model, "missing": True}


@app.post("/api/vehicle-images/prefetch")
def vehicle_images_prefetch(refresh: bool = False, user: User = Depends(current_user)):
    """Admin: download reference photos for every model in the portfolio (so the demo works offline)."""
    require_role(user, "admin")
    with get_conn() as conn:
        models = [r["vehicle"] for r in rows(conn, "SELECT DISTINCT vehicle FROM policies ORDER BY vehicle")]
        have = {r["model"] for r in rows(conn, "SELECT model FROM vehicle_images WHERE status='ok'")}
    todo = [m for m in models if refresh or m not in have]

    def finished(pr: dict) -> None:
        with get_conn() as c:
            audit(c, user.id, "VEHICLE_IMAGES_PREFETCHED", "vehicle_images",
                  {"requested": pr["total"], "failed": pr["failed"]})

    started = vehicle_media.prefetch_all(todo, finished) if todo else False
    return {"models": len(models), "already_cached": len(models) - len(todo), "queued": len(todo) if started else 0,
            "progress": vehicle_media.progress}


@app.get("/api/vehicle-images")
def vehicle_images_list(user: User = Depends(current_user)):
    with get_conn() as conn:
        items = rows(conn, "SELECT model, status, source_title, source_page, file_url, author, licence, fetched_at,"
                           " length(data) bytes FROM vehicle_images ORDER BY model")
        models = [r["vehicle"] for r in rows(conn, "SELECT DISTINCT vehicle FROM policies ORDER BY vehicle")]
    return {"models": models, "items": items, "progress": vehicle_media.progress}


@app.post("/api/tasks/{task_id}/registry")
def registry_lookup(task_id: str, user: User = Depends(current_user)):
    """Registration + PUC lookup. Sandbox data now; production calls the VAHAN registry with customer consent."""
    with get_conn() as conn:
        t = load_task(conn, task_id, user)
        p, _, today, _ = policy_bundle(conn, t["policy_id"])
        rec = vahan.lookup(p, today)
        audit(conn, user.id, "REGISTRY_LOOKUP", task_id, {"registration_no": rec["registration_no"],
                                                         "source": rec["source"], "puc": rec["puc"]["status"]})
        return rec


class InspectionIn(BaseModel):
    image: str = Field(min_length=100, max_length=8_000_000)  # data URL; the browser downsizes to ~1280px JPEG


ALLOWED_IMG = {"image/jpeg", "image/png", "image/webp"}


@app.post("/api/tasks/{task_id}/inspection")
def create_inspection(task_id: str, body: InspectionIn, user: User = Depends(current_user)):
    """Officer uploads the customer's current photo of the car. AI inspects it; a fixed rule proposes a discount
    that the officer must accept before it touches the price."""
    try:
        head, b64 = body.image.split(",", 1)
        mime = head.removeprefix("data:").split(";")[0]
        raw = base64.b64decode(b64, validate=True)
    except Exception:
        raise HTTPException(422, "Send the photo as a base64 data URL")
    if mime not in ALLOWED_IMG:
        raise HTTPException(415, "Use a JPEG, PNG or WebP photo")
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(413, "Photo larger than 5 MB")
    with get_conn() as conn:
        t = load_task(conn, task_id, user)
        require_owner(t, user)
        require_open(t)
        p, _, _, _ = policy_bundle(conn, t["policy_id"])
        vehicle = {"insured_model": p["vehicle"], "manufacture_year": p["vehicle_year"], "fuel": p["fuel"]}
    with get_conn() as conn:  # vision call outside the transaction above; logging opens a short one
        ai.actor.set(user.id)
        res = ai.inspect_photo(conn, task_id, vehicle, (mime, b64))
        pct, reasons = engine.inspection_rule(res["output"])
        cur = conn.execute(
            "INSERT INTO vehicle_inspections (task_id, policy_id, mime, data, size_bytes, uploaded_by, uploaded_at,"
            " ai_output_id, ai_result, source, model, rule_discount_pct, rule_reasons, status)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?, 'Pending review')",
            (task_id, t["policy_id"], mime, raw, len(raw), user.id, now_iso(), res["id"], json.dumps(res["output"]),
             res["source"], res["model"], pct, json.dumps(reasons)))
        audit(conn, user.id, "PHOTO_INSPECTION_RUN", task_id,
              {"inspection_id": cur.lastrowid, "source": res["source"], "model": res["model"], "proposed_discount_pct": pct,
               "condition": (res["output"] or {}).get("condition_score"), "kb": len(raw) // 1024})
        insp = _inspections(conn, task_id)[0]
    return {**insp, "latency_ms": res["latency_ms"], "error": res["error"]}


@app.get("/api/inspections/{insp_id}/photo")
def inspection_photo(insp_id: int, user: User = Depends(current_user)):
    with get_conn() as conn:
        r = row(conn, "SELECT task_id, mime, data FROM vehicle_inspections WHERE id=?", (insp_id,))
        if not r:
            raise HTTPException(404, "Inspection not found")
        load_task(conn, r["task_id"], user)  # same scope rules as the task
    return Response(content=r["data"], media_type=r["mime"], headers={"Cache-Control": "private, max-age=3600"})


class InspectionReviewIn(BaseModel):
    decision: Literal["Accepted", "Rejected"]
    note: str = Field(default="", max_length=300)


@app.post("/api/inspections/{insp_id}/review")
def review_inspection(insp_id: int, body: InspectionReviewIn, user: User = Depends(current_user)):
    with get_conn() as conn:
        r = row(conn, "SELECT * FROM vehicle_inspections WHERE id=?", (insp_id,))
        if not r:
            raise HTTPException(404, "Inspection not found")
        t = load_task(conn, r["task_id"], user)
        require_owner(t, user)
        require_open(t)
        if r["status"] != "Pending review":
            raise HTTPException(409, f"Inspection already {r['status'].lower()}")
        if body.decision == "Accepted" and not r["rule_discount_pct"]:
            raise HTTPException(409, "This inspection does not qualify for a discount - reject it or upload a new photo")
        if body.decision == "Accepted":  # only one accepted inspection per policy counts
            conn.execute("UPDATE vehicle_inspections SET status='Superseded' WHERE policy_id=? AND status='Accepted'",
                         (r["policy_id"],))
        conn.execute("UPDATE vehicle_inspections SET status=?, reviewed_by=?, reviewed_at=?, review_note=? WHERE id=?",
                     (body.decision, user.id, now_iso(), body.note, insp_id))
        p, claims, today, _ = policy_bundle(conn, r["policy_id"])
        band = engine.price_band(p, claims, today, accepted_discount(conn, r["policy_id"]))
        audit(conn, user.id, f"PHOTO_DISCOUNT_{body.decision.upper()}", r["task_id"],
              {"inspection_id": insp_id, "discount_pct": r["rule_discount_pct"], "note": body.note,
               "renewal_range": [band["indicative_low"], band["indicative_high"]]})
        return {"ok": True, "status": body.decision, "pricing": band}


# ====================================================================== tokenomics (AI usage & cost)
@app.get("/api/tokenomics")
def get_tokenomics(days: int = 30, user: User = Depends(current_user)):
    require_role(user, "admin", "lead")
    with get_conn() as conn:
        return tokenomics.report(conn, max(1, min(days, 365)))


class ModelPrice(BaseModel):
    input: float = Field(ge=0, le=1000)
    output: float = Field(ge=0, le=1000)


class PricingIn(BaseModel):
    currency_rate_inr_per_usd: float = Field(gt=0, le=500)
    monthly_budget_inr: float = Field(ge=0, le=10_000_000)
    models: dict[str, ModelPrice]


@app.put("/api/tokenomics/pricing")
def put_pricing(body: PricingIn, user: User = Depends(current_user)):
    require_role(user, "admin")
    with get_conn() as conn:
        before = tokenomics.get_pricing(conn)
        new = {**before, **body.model_dump()}
        tokenomics.set_pricing(conn, new)
        audit(conn, user.id, "AI_PRICING_UPDATED", "ai_pricing", {"before": {k: before[k] for k in ("currency_rate_inr_per_usd", "monthly_budget_inr", "models")},
                                                               "after": body.model_dump()})
        return new


@app.post("/api/tokenomics/pricing/reset")
def reset_pricing(user: User = Depends(current_user)):
    require_role(user, "admin")
    with get_conn() as conn:
        conn.execute("DELETE FROM config WHERE key='ai_pricing'")
        audit(conn, user.id, "AI_PRICING_RESET", "ai_pricing", {})
        return tokenomics.get_pricing(conn)


_DIST = BASE_DIR.parent.parent / "frontend" / "dist"
if _DIST.exists():
    app.mount("/assets", StaticFiles(directory=_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = _DIST / path
        return FileResponse(f if path and f.is_file() else _DIST / "index.html")
