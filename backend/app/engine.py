"""Deterministic rules: eligibility, idempotent task creation, explainable pricing, risk, cross-sell, priority.

Rules decide eligibility; the AI layer never changes who gets a task, it only explains and drafts.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
from typing import Any

from .db import audit, get_config, now_iso, row, rows

NCB_LADDER = [0, 20, 25, 35, 45, 50]


# ---------------------------------------------------------------- basics
def demo_date(conn: sqlite3.Connection) -> date:
    return date.fromisoformat(get_config(conn)["demo_date"])


def days_to_expiry(policy: dict, today: date) -> int:
    return (date.fromisoformat(policy["expiry_date"]) - today).days


def renewal_cycle(policy: dict) -> str:
    return f"{date.fromisoformat(policy['expiry_date']).year}-R1"


def vehicle_age(policy: dict, today: date) -> int:
    return max(0, today.year - int(policy["vehicle_year"]))


def hydrate_policy(p: dict, today: date, cfg: dict) -> dict:
    p = dict(p)
    p["addons"] = json.loads(p.get("addons") or "[]")
    p["days_to_expiry"] = days_to_expiry(p, today)
    p["renewal_cycle"] = renewal_cycle(p)
    p["in_window"] = cfg["window_min"] <= p["days_to_expiry"] <= cfg["window_max"]
    return p


# ---------------------------------------------------------------- scheduler
def run_scheduler(conn: sqlite3.Connection, actor: str) -> dict[str, Any]:
    cfg = get_config(conn)
    today = date.fromisoformat(cfg["demo_date"])
    created, duplicates, outside, detail = [], [], [], []
    for raw in rows(conn, "SELECT * FROM policies ORDER BY id"):
        p = hydrate_policy(raw, today, cfg)
        d = p["days_to_expiry"]
        entry = {"policy_id": p["id"], "customer": p["customer_name"], "days": d,
                 "renewal_cycle": p["renewal_cycle"], "officer_id": p["officer_id"]}
        if not p["in_window"]:
            entry["result"] = "skipped_window"
            outside.append(p["id"])
        else:
            existing = row(conn, "SELECT task_id FROM tasks WHERE policy_id=? AND renewal_cycle=?",
                           (p["id"], p["renewal_cycle"]))
            if existing:
                entry["result"] = "skipped_duplicate"
                entry["task_id"] = existing["task_id"]
                duplicates.append(p["id"])
            else:
                claims = rows(conn, "SELECT * FROM claims WHERE policy_id=? ORDER BY claim_date", (p["id"],))
                prio = priority(p, claims, today)
                uw = "Pending" if price_band(p, claims, today)["needs_underwriter"] else "Not required"
                task_id = f"TSK-{p['id'].split('-')[1]}-{p['renewal_cycle']}"
                # INSERT OR IGNORE + UNIQUE(policy_id, renewal_cycle) keeps this idempotent even under races
                cur = conn.execute(
                    "INSERT OR IGNORE INTO tasks (task_id, policy_id, renewal_cycle, officer_id, priority_score,"
                    " priority_reasons, days_at_creation, uw_status, created_on, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (task_id, p["id"], p["renewal_cycle"], p["officer_id"], prio["score"],
                     json.dumps(prio["reasons"]), d, uw, today.isoformat(), now_iso()),
                )
                if cur.rowcount:
                    entry["result"] = "created"
                    entry["task_id"] = task_id
                    created.append(p["id"])
                    audit(conn, "scheduler", "TASK_CREATED", task_id,
                          {"policy_id": p["id"], "days": d, "officer_id": p["officer_id"], "priority": prio["score"],
                           "underwriter": uw})
                else:
                    entry["result"] = "skipped_duplicate"
                    duplicates.append(p["id"])
        detail.append(entry)
    run = {
        "at": now_iso(), "actor": actor, "demo_date": cfg["demo_date"], "window_min": cfg["window_min"],
        "window_max": cfg["window_max"], "evaluated": len(detail), "created": len(created),
        "duplicates": len(duplicates), "out_of_window": len(outside),
    }
    cur = conn.execute(
        "INSERT INTO scheduler_runs (at, actor, demo_date, window_min, window_max, evaluated, created, duplicates,"
        " out_of_window, detail) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (run["at"], actor, run["demo_date"], run["window_min"], run["window_max"], run["evaluated"],
         run["created"], run["duplicates"], run["out_of_window"], json.dumps(detail)),
    )
    audit(conn, actor, "SCHEDULER_RUN", f"run-{cur.lastrowid}",
          {k: run[k] for k in ("demo_date", "window_min", "window_max", "created", "duplicates", "out_of_window")})
    run["id"] = cur.lastrowid
    run["detail"] = detail
    return run


# ---------------------------------------------------------------- claims helpers
def claims_within(claims: list[dict], today: date, days: int) -> list[dict]:
    start = today - timedelta(days=days)
    return [c for c in claims if date.fromisoformat(c["claim_date"]) >= start]


def claims_current_policy_year(policy: dict, claims: list[dict]) -> list[dict]:
    expiry = date.fromisoformat(policy["expiry_date"])
    start = expiry - timedelta(days=365)
    return [c for c in claims if start <= date.fromisoformat(c["claim_date"]) <= expiry]


def next_ncb(current: int, claim_this_year: bool) -> int:
    if claim_this_year:
        return 0
    idx = NCB_LADDER.index(current) if current in NCB_LADDER else 0
    return NCB_LADDER[min(idx + 1, len(NCB_LADDER) - 1)]


def idv_drop(age_next: int) -> float:
    """Simplified IRDAI-style IDV depreciation step for one more year of vehicle age."""
    if age_next <= 1:
        return 0.15
    if age_next <= 5:
        return 0.10
    return 0.05


# ---------------------------------------------------------------- pricing
def price_band(policy: dict, claims: list[dict], today: date, inspection_pct: float = 0) -> dict[str, Any]:
    premium, tp, idv, ncb = policy["premium"], policy["tp_premium"], policy["idv"], policy["ncb"]
    od_net = premium - tp
    od_gross = od_net / (1 - ncb / 100)
    age_next = vehicle_age(policy, today) + 1
    drop = idv_drop(age_next)
    idv_next = round(idv * (1 - drop), -3)
    cy = claims_current_policy_year(policy, claims)
    n3 = len(claims_within(claims, today, 3 * 365))
    ncb_next = next_ncb(ncb, bool(cy))
    loading = 0.0 if n3 == 0 else (0.05 if n3 == 1 else 0.15)
    od_gross_next = od_gross * (idv_next / idv) * (1 + loading)
    od_net_pre = od_gross_next * (1 - ncb_next / 100)
    inspection_saving = od_net_pre * inspection_pct / 100  # verified-photo discount applies to own damage only
    od_net_next = od_net_pre - inspection_saving
    mid = tp + od_net_next
    low, high = round(mid * 0.95, -1), round(mid * 1.05, -1)
    change_pct = round((mid - premium) / premium * 100, 1)
    ncb_saving = round(od_gross_next * ncb_next / 100, -1)
    needs_uw = abs(change_pct) > 15 or n3 >= 2
    return {
        "current_premium": premium,
        "indicative_low": int(low), "indicative_mid": int(round(mid, -1)), "indicative_high": int(high),
        "change_pct": change_pct,
        "idv_current": idv, "idv_next": int(idv_next), "idv_depreciation_pct": round(drop * 100),
        "ncb_current": ncb, "ncb_next": ncb_next, "ncb_saving": int(ncb_saving),
        "claims_last_3y": n3, "claim_in_current_year": bool(cy), "claims_loading_pct": round(loading * 100),
        "needs_underwriter": needs_uw,
        "inspection_discount_pct": inspection_pct, "inspection_saving": int(round(inspection_saving, -1)),
        "components": [c for c in [
            {"label": "Third-party premium (fixed tariff)", "value": tp},
            {"label": f"Own-damage base, IDV {int(idv_next):,} (-{round(drop * 100)}%)",
             "value": int(round(od_gross * (idv_next / idv)))},
            {"label": f"Claims loading ({n3} claim(s) in 3 yrs)",
             "value": int(round(od_gross * (idv_next / idv) * loading))},
            {"label": f"NCB discount at {ncb_next}%", "value": -int(round(od_gross_next * ncb_next / 100))},
            {"label": f"Verified photo inspection ({inspection_pct:g}% of own damage)",
             "value": -int(round(inspection_saving))} if inspection_pct else None,
        ] if c],
        "note": "Indicative band only. Underwriter approval required outside the band"
                + (" - this case is flagged for underwriter review." if needs_uw else "."),
    }


# ---------------------------------------------------------------- risk, cross-sell, tips
def risk_flags(policy: dict, claims: list[dict], today: date) -> list[dict]:
    flags = []
    age = vehicle_age(policy, today)
    c3 = claims_within(claims, today, 3 * 365)
    if age >= 6:
        flags.append({"code": "OLD_VEHICLE", "label": f"Vehicle is {age} years old", "severity": "medium",
                      "evidence": f"vehicle_year={policy['vehicle_year']}"})
    if len(c3) >= 2:
        flags.append({"code": "REPEAT_CLAIMS", "label": f"{len(c3)} claims in last 3 years", "severity": "high",
                      "evidence": ", ".join(c["id"] for c in c3)})
    for c in claims:
        if "flood" in c["type"].lower():
            flags.append({"code": "FLOOD_CLAIM", "label": "Past flood claim", "severity": "high",
                          "evidence": f"{c['id']} {c['type']} INR {c['amount']:,}"})
        if c["status"].lower() == "open":
            flags.append({"code": "OPEN_CLAIM", "label": "Claim still open", "severity": "high",
                          "evidence": f"{c['id']} {c['type']}"})
        if "theft" in c["type"].lower():
            flags.append({"code": "THEFT_CLAIM", "label": "Theft-related claim", "severity": "medium",
                          "evidence": f"{c['id']} {c['type']}"})
    if policy["idv"] >= 1_000_000:
        flags.append({"code": "HIGH_IDV", "label": f"High IDV (INR {policy['idv']:,})", "severity": "low",
                      "evidence": f"idv={policy['idv']}"})
    if "flood" in (policy.get("parking") or "").lower():
        flags.append({"code": "FLOOD_PRONE_PARKING", "label": "Parks in a flood-prone spot", "severity": "medium",
                      "evidence": f"parking={policy['parking']}"})
    return flags


def cross_sell(policy: dict, claims: list[dict], today: date) -> list[dict]:
    held = {a.lower() for a in policy["addons"]}
    age = vehicle_age(policy, today)
    c3 = claims_within(claims, today, 3 * 365)
    ideas = []
    if any("flood" in c["type"].lower() for c in claims) or "flood" in (policy.get("parking") or "").lower():
        ideas.append(("Engine Protect", "Flood exposure on record (claim or parking)", 90))
    if policy["fuel"] == "Electric":
        ideas.append(("Battery Cover", "Electric vehicle - battery is the costliest component", 85))
    if age <= 3:
        ideas.append(("Zero Dep", f"Car is {age} yrs old - depreciation cover still good value", 80))
    if (policy.get("annual_km") or 0) >= 15000:
        ideas.append(("RSA", f"Long commute ({policy['annual_km']:,} km/yr)", 75))
    if policy["tenure_years"] >= 5 and not c3:
        ideas.append(("Multi-year plan", f"{policy['tenure_years']} yrs loyal, claim-free in 3 yrs", 70))
    if any("theft" in c["type"].lower() for c in claims):
        ideas.append(("Key Replace", "Theft claim on record", 60))
    out = [{"addon": n, "reason": r, "score": s} for n, r, s in ideas if n.lower() not in held]
    return sorted(out, key=lambda x: -x["score"])[:2]  # guardrail: suggest max 2


def risk_tips(policy: dict, claims: list[dict]) -> list[dict]:
    tips = []
    parking = (policy.get("parking") or "").lower()
    if "flood" in parking or "basement" in parking:
        tips.append({"tip": "Move to raised/covered parking during monsoon alerts", "evidence": f"parking={policy['parking']}"})
    if (policy.get("annual_km") or 0) <= 8000:
        tips.append({"tip": "Eligible to explore a pay-as-you-drive / telematics discount",
                     "evidence": f"annual_km={policy['annual_km']}"})
    if any("collision" in c["type"].lower() or "own damage" in c["type"].lower() for c in claims):
        tips.append({"tip": "Dashcam helps faster own-damage claim settlement", "evidence": "own-damage claim history"})
    if any("theft" in c["type"].lower() for c in claims):
        tips.append({"tip": "Anti-theft device / wheel locks; ARAI-approved devices may earn a discount",
                     "evidence": "theft claim history"})
    if policy["fuel"] == "Electric":
        tips.append({"tip": "Use certified chargers and keep battery health reports", "evidence": "fuel=Electric"})
    return tips[:3]


def priority(policy: dict, claims: list[dict], today: date) -> dict[str, Any]:
    """Explainable priority (0-100). Orders the queue only; never decides eligibility."""
    d = days_to_expiry(policy, today)
    reasons, score = [], 0
    urgency = max(0, min(35, round((60 - d) / 30 * 35)))
    score += urgency
    reasons.append(f"Expiry in {d} days (+{urgency})")
    n3 = len(claims_within(claims, today, 3 * 365))
    if n3:
        pts = min(20, n3 * 10)
        score += pts
        reasons.append(f"{n3} claim(s) in 3 yrs (+{pts})")
    if policy["tenure_years"] <= 1:
        score += 15
        reasons.append("First renewal - higher lapse risk (+15)")
    elif policy["tenure_years"] <= 3:
        score += 8
        reasons.append("Short tenure (+8)")
    pb = price_band(policy, claims, today)
    if pb["change_pct"] > 10:
        score += 15
        reasons.append(f"Expected premium change {pb['change_pct']:+}% (+15)")
    if any(c["status"] == "Open" for c in claims):
        score += 10
        reasons.append("Open claim (+10)")
    if policy["contact_pref"] == "Email":
        score += 5
        reasons.append("Email-only reach, slower response (+5)")
    return {"score": min(100, score), "reasons": reasons}


def inspection_rule(ai: dict | None) -> tuple[float, list[str]]:
    """Deterministic discount from an AI photo inspection. The AI only reports what it sees; this rule decides.

    5% of own-damage premium for condition 5/5, 3% for 4/5 - only when the photo is clear, matches the insured
    model, shows no moderate/severe damage and raises no authenticity concern. Third-party premium is never
    discounted (fixed tariff)."""
    if not ai:
        return 0.0, ["AI inspection unavailable - inspect the photo manually; no automatic discount"]
    reasons, ok = [], True
    if not ai.get("matches_model"):
        ok = False; reasons.append(f"Photo does not match the insured model (looks like {ai.get('detected_vehicle') or 'another vehicle'})")
    if ai.get("photo_quality") != "good":
        ok = False; reasons.append("Photo quality too poor to verify condition - ask for a clearer photo")
    if ai.get("authenticity_flags"):
        ok = False; reasons.append("Authenticity concern: " + "; ".join(ai["authenticity_flags"][:3]))
    serious = [d for d in ai.get("visible_damage") or [] if d.get("severity") in ("moderate", "severe")]
    if serious:
        ok = False; reasons.append("Visible damage: " + "; ".join(f"{d.get('area')} ({d.get('severity')})" for d in serious[:3])
                                   + " - record as pre-existing; underwriter to endorse")
    score = int(ai.get("condition_score") or 0)
    if ok and score >= 5:
        return 5.0, ["Clear photo of the insured model, excellent condition (5/5): 5% off own-damage premium"]
    if ok and score == 4:
        return 3.0, ["Clear photo of the insured model, good condition (4/5): 3% off own-damage premium"]
    if ok:
        reasons.append(f"Condition {score}/5 is below the 4/5 needed for a discount")
    return 0.0, reasons


def insights(policy: dict, claims: list[dict], today: date, inspection_pct: float = 0) -> dict[str, Any]:
    return {
        "pricing": price_band(policy, claims, today, inspection_pct),
        "risk_flags": risk_flags(policy, claims, today),
        "cross_sell": cross_sell(policy, claims, today),
        "risk_tips": risk_tips(policy, claims),
        "priority": priority(policy, claims, today),
    }
