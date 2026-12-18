"""~100 additional synthetic policies with realistic in-flight renewal history ("full portfolio" dataset).

Demo-safety rule: NO extra policy is placed 30-60 days from the business date, so the scheduler's demo
run still creates exactly two tasks (POL-1002 @30d, POL-1003 @60d) and the second run creates none.
Extra policies at 0-29 days already have tasks created on earlier business days (when they entered the
window), with contact attempts, approved drafts, intents, underwriting and audit history.
All data is synthetic and generated deterministically (seeded RNG).
"""
from __future__ import annotations

import json
import random
import sqlite3
from datetime import date, datetime, timedelta

from . import ai, engine

EXTRA_OFFICERS = [
    ("OFF-04", "Arjun Pillai", "officer", "Policy Servicing Officer", "AP"),
    ("OFF-05", "Sneha Kulkarni", "officer", "Policy Servicing Officer", "SK"),
    ("OFF-06", "Rohan Mehta", "officer", "Policy Servicing Officer", "RM"),
]
OFFICERS = ["OFF-01", "OFF-02", "OFF-03", "OFF-04", "OFF-05", "OFF-06"]

# model, fuel, ex-showroom INR, third-party tariff
VEHICLES = [
    ("Maruti Swift", "Petrol", 700000, 3416), ("Maruti Baleno", "Petrol", 780000, 3416),
    ("Maruti Dzire", "CNG", 820000, 3416), ("Maruti Brezza", "Petrol", 1050000, 3416),
    ("Maruti Ertiga", "CNG", 1100000, 3416), ("Maruti Alto K10", "Petrol", 450000, 2094),
    ("Hyundai i20", "Petrol", 850000, 3416), ("Hyundai Venue", "Petrol", 1000000, 3416),
    ("Hyundai Creta", "Diesel", 1500000, 3416), ("Hyundai Verna", "Petrol", 1350000, 3416),
    ("Tata Nexon", "Petrol", 1000000, 3416), ("Tata Punch", "Petrol", 700000, 3416),
    ("Tata Nexon EV", "Electric", 1500000, 2374), ("Tata Tiago EV", "Electric", 950000, 1780),
    ("Tata Harrier", "Diesel", 2000000, 7897), ("Mahindra XUV700", "Diesel", 2200000, 7897),
    ("Mahindra Scorpio-N", "Diesel", 1800000, 7897), ("Mahindra Thar", "Diesel", 1600000, 7897),
    ("Kia Sonet", "Petrol", 950000, 3416), ("Kia Seltos", "Diesel", 1600000, 3416),
    ("Honda City", "Petrol", 1350000, 3416), ("Honda Amaze", "Petrol", 800000, 3416),
    ("Toyota Innova Crysta", "Diesel", 2300000, 7897), ("Toyota Glanza", "Petrol", 800000, 3416),
    ("Toyota Hyryder", "Hybrid", 1600000, 3416), ("Skoda Kushaq", "Petrol", 1400000, 3416),
    ("VW Virtus", "Petrol", 1450000, 3416), ("MG ZS EV", "Electric", 2300000, 2374),
    ("MG Hector", "Petrol", 1800000, 3416), ("Renault Kiger", "Petrol", 750000, 2094),
]
FIRST = ["Aarav", "Vivaan", "Aditya", "Ishaan", "Karan", "Rohit", "Sanjay", "Manoj", "Nikhil", "Pranav", "Rahul",
         "Siddharth", "Varun", "Harish", "Ganesh", "Mohammed", "Joseph", "Thomas", "Gurpreet", "Amitabh",
         "Ananya", "Priyanka", "Kavya", "Meenakshi", "Pooja", "Shreya", "Nandini", "Revathi", "Swati", "Ayesha",
         "Fatima", "Mary", "Harpreet", "Deepa", "Lavanya", "Sunita", "Bhavana", "Ritu", "Zoya", "Kiran"]
LAST = ["Sharma", "Iyer", "Reddy", "Nair", "Patel", "Gupta", "Menon", "Krishnan", "Chatterjee", "Banerjee", "Das",
        "Joshi", "Kulkarni", "Deshpande", "Singh", "Khan", "Fernandes", "D'Souza", "Rao", "Naidu", "Pillai",
        "Bhat", "Hegde", "Mishra", "Agarwal", "Kapoor", "Malhotra", "Thomas", "George", "Varghese"]
CITIES = [("Chennai", "Tamil / English"), ("Bengaluru", "Kannada / English"), ("Hyderabad", "Telugu / English"),
          ("Mumbai", "Marathi / English"), ("Pune", "Marathi / English"), ("Delhi", "Hindi / English"),
          ("Kolkata", "Bengali / English"), ("Kochi", "Malayalam / English"), ("Ahmedabad", "Gujarati / English"),
          ("Jaipur", "Hindi / English"), ("Lucknow", "Hindi / English"), ("Coimbatore", "Tamil / English")]
PARKING = ["Covered", "Covered", "Street", "Basement", "Street (flood-prone)", "Basement (flood-prone)", "Gated society"]
TIMES = ["Morning 9-11 am", "Lunch 1-2 pm", "Evening 6-8 pm", "Weekend", "Any time"]
ADDONS = ["Zero Dep", "RSA", "Engine Protect", "Key Replace", "Consumables", "Return to Invoice"]
CLAIM_TYPES = [("Own damage - front bumper", 18000, 60000), ("Own damage - side collision", 40000, 140000),
               ("Windshield glass", 9000, 25000), ("Flood damage - engine", 90000, 260000),
               ("Theft of accessories", 5000, 20000), ("Third party property", 15000, 60000),
               ("Own damage - parking scrape", 8000, 30000), ("Fire - wiring short circuit", 40000, 120000)]
DECLINE_REASONS = ["Sold the car", "Found a cheaper quote online", "Moving abroad", "Dealer bundled insurance with new car",
                   "Unhappy with last claim settlement time", "Premium increase too high"]
NCB_LADDER = engine.NCB_LADDER


def _dep(age: int) -> float:
    return {0: 0.05, 1: 0.15, 2: 0.20, 3: 0.30, 4: 0.40, 5: 0.50}.get(age, min(0.7, 0.5 + 0.05 * (age - 5)))


def _at(d: date, hour: int, minute: int) -> str:
    return datetime(d.year, d.month, d.day, hour, minute).astimezone().isoformat(timespec="seconds")


def seed_extra(conn: sqlite3.Connection, today: date) -> dict:
    rng = random.Random(20261218)
    conn.executemany("INSERT INTO users VALUES (?,?,?,?,?)", EXTRA_OFFICERS)
    officer_names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM users").fetchall()}

    # ---- day offsets: 45 in-flight (0..29), 10 expired (-20..-1), 45 pipeline (61..150). Never 30..60.
    offsets = [rng.randint(0, 29) for _ in range(45)] + [rng.randint(-20, -1) for _ in range(10)] + \
              [rng.randint(61, 150) for _ in range(45)]
    rng.shuffle(offsets)
    used_names: set[str] = set()
    n_tasks = n_claims = 0
    claim_seq = 600
    for i, d in enumerate(offsets):
        pid = f"POL-{1013 + i}"
        while True:
            name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
            if name not in used_names:
                used_names.add(name)
                break
        model, fuel, ex, tp = rng.choice(VEHICLES)
        year = rng.choice([2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025])
        age = today.year - year
        idv = int(round(ex * (1 - _dep(age)), -3))
        tenure = max(1, min(age + 1, rng.choice([1, 1, 2, 3, 4, 5, 6, 7, 8])))
        expiry = today + timedelta(days=d)
        officer = OFFICERS[i % len(OFFICERS)]
        city, lang = rng.choice(CITIES)

        # claims (~35% of customers)
        claims = []
        if rng.random() < 0.35:
            for _ in range(rng.choice([1, 1, 1, 2])):
                ctype, lo, hi = rng.choice(CLAIM_TYPES)
                cdate = today - timedelta(days=rng.randint(20, 1300))
                status = "Open" if (today - cdate).days < 60 and rng.random() < 0.4 else "Settled"
                claim_seq += 1
                claims.append((f"CLM-{claim_seq}", pid, cdate.isoformat(), ctype, int(round(rng.randint(lo, hi), -2)), status))
        claim_this_year = any(date.fromisoformat(c[2]) >= expiry - timedelta(days=365) for c in claims)
        ncb = 0 if claim_this_year else NCB_LADDER[min(max(tenure - 1, 0), 5)]
        addons = sorted(rng.sample(ADDONS, rng.choice([0, 1, 1, 2, 2, 3])))
        if fuel == "Electric" and rng.random() < 0.7:
            addons = sorted(set(addons) | {"Battery Cover"})
        od_gross = idv * 0.026 * (1 + 0.12 * len(addons))
        premium = int(round(tp + od_gross * (1 - ncb / 100), -1))
        pref = rng.choice(["Phone", "Phone", "WhatsApp", "WhatsApp", "Email"])
        first = name.split()[0].lower()
        conn.execute(
            "INSERT INTO policies (id, customer_name, vehicle, vehicle_year, fuel, expiry_date, premium, tp_premium, idv, ncb,"
            " tenure_years, addons, officer_id, contact_pref, contact_time, language, phone, email, city, parking, annual_km, status)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, name, model, year, fuel, expiry.isoformat(), premium, tp, idv, ncb, tenure, json.dumps(addons), officer,
             pref, rng.choice(TIMES), lang, f"+91 9{rng.randint(100000000, 999999999)}",
             f"{first}.{name.split()[1].lower().replace(chr(39), '')}{i}@example.in", city, rng.choice(PARKING),
             rng.choice([5000, 7000, 9000, 12000, 15000, 18000, 22000, 26000]), "Active"))
        conn.executemany("INSERT INTO claims VALUES (?,?,?,?,?,?)", claims)
        n_claims += len(claims)

        if d >= 30:
            continue  # pipeline: the scheduler has not reached these yet
        n_tasks += _history(conn, rng, pid, d, today, officer, officer_names[officer], pref)
    return {"policies": len(offsets), "claims": n_claims, "tasks": n_tasks}


def _history(conn, rng: random.Random, pid: str, d: int, today: date, officer: str, officer_name: str, pref: str) -> int:
    """Create the task the scheduler made when this policy hit 60 days, plus what happened since."""
    cfg = {"window_min": 30, "window_max": 60}
    raw = dict(conn.execute("SELECT * FROM policies WHERE id=?", (pid,)).fetchone())
    p = engine.hydrate_policy(raw, today, cfg)
    claims = [dict(r) for r in conn.execute("SELECT * FROM claims WHERE policy_id=?", (pid,)).fetchall()]
    ins = engine.insights(p, claims, today)
    created = today - timedelta(days=60 - d)
    task_id = f"TSK-{pid.split('-')[1]}-{p['renewal_cycle']}"
    needs_uw = ins["pricing"]["needs_underwriter"]

    if d < 0:
        state = rng.choice(["renewed", "renewed", "renewed", "lapsed", "lapsed"])
    else:
        state = rng.choices(["new", "no_answer", "follow_up", "renewing", "renewed", "declined"],
                            weights=[4 if d > 10 else 1, 5, 8, 7, 3, 3])[0]
    attempts: list[tuple] = []
    day = created + timedelta(days=rng.randint(1, 6))
    ch = {"Phone": "Phone", "WhatsApp": "WhatsApp", "Email": "Email"}[pref]

    def attempt(outcome: str, notes: str):
        nonlocal day
        attempts.append((day, ch, outcome, notes))
        day = min(today, day + timedelta(days=rng.randint(2, 6)))

    intent, fu, status, task_state, reason, ref = "None", None, "Not started", "Open", None, None
    uw_status = "Pending" if needs_uw else "Not required"
    uw_by = uw_premium = uw_note = uw_at = None
    if state in ("no_answer", "follow_up", "renewing", "renewed", "declined", "lapsed"):
        for _ in range(rng.choice([0, 1, 1, 2])):
            attempt(rng.choice(["No answer", "Left message"]), "Customer unavailable")
    if needs_uw and state in ("renewing", "renewed"):
        uw_status, uw_by, uw_premium = "Approved", "UW-01", ins["pricing"]["indicative_mid"]
        uw_note, uw_at = "Claims history reviewed; approve at mid-band.", _at(day, 11, 15)
    elif needs_uw and state == "follow_up" and rng.random() < 0.3:
        uw_status, uw_by, uw_note, uw_at = "Referred", "UW-01", "Request latest inspection report before pricing.", _at(day, 12, 5)
    if state == "follow_up":
        attempt("Reached", rng.choice(["Customer comparing quotes, asked for a callback",
                                       "Busy at work, call back later this week", "Wants to discuss add-ons with family"]))
        lo = attempts[-1][0] + timedelta(days=1)                       # after the call that asked for it
        hi = date.fromisoformat(p["expiry_date"]) - timedelta(days=1)  # before expiry
        fu = max(lo, min(hi, today + timedelta(days=rng.randint(-3, 8)))).isoformat()  # some overdue, some upcoming
        intent = "Follow up"
    elif state in ("renewing", "renewed"):
        attempt("Reached", "Customer agreed to renew with current add-ons")
        intent, task_state = "Renew", "Completed"
        status = "Renewed" if state == "renewed" else "Renewal In Progress"
        ref = f"REN-{pid.split('-')[1]}-{rng.randint(100000, 999999)}"
    elif state in ("declined", "lapsed"):
        reason = rng.choice(DECLINE_REASONS) if state == "declined" or rng.random() < 0.6 else "No response before expiry"
        attempt("Reached" if reason != "No response before expiry" else "No answer", reason)
        intent = "Decline" if reason != "No response before expiry" else "None"
        task_state, status = "Closed", "Lapsing"
    policy_status = {"Renewed": "Renewed", "Renewal In Progress": "Renewal In Progress", "Lapsing": "Lapsing"}.get(status, "Active")
    if d < 0 and policy_status == "Lapsing":
        policy_status, status = "Lapsed", "Lapsing"
    conn.execute("UPDATE policies SET status=? WHERE id=?", (policy_status, pid))

    draft_id = None
    if attempts:
        channel = {"Phone": "call", "WhatsApp": "whatsapp", "Email": "email"}[pref]
        facts = ai.build_facts(p, claims, ins, officer_name, today)
        dr = ai._fallback_draft(facts, channel, "warm and professional")
        text = (dr["subject"] + "\n\n" if dr["subject"] else "") + dr["body"]
        ratio = rng.choice([0.0, 0.0, 0.0, 0.04, 0.09, 0.15, 0.22])
        cur = conn.execute(
            "INSERT INTO drafts (task_id, channel, tone, ai_text, final_text, status, grounding, model, source, created_at,"
            " approved_at, approved_by, edit_ratio) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (task_id, channel, "warm and professional", text, text, "Approved",
             json.dumps(ai.grounding_check(text, facts)), "template-engine (seeded history)", "fallback",
             _at(attempts[0][0], 9, 40), _at(attempts[0][0], 9, 52), officer, ratio))
        draft_id = cur.lastrowid
    conn.execute(
        "INSERT INTO tasks (task_id, policy_id, renewal_cycle, officer_id, contact_attempts, customer_intent, follow_up_date,"
        " renewal_status, task_state, decline_reason, renewal_ref, priority_score, priority_reasons, days_at_creation,"
        " approved_draft_id, uw_status, uw_premium, uw_note, uw_by, uw_at, created_on, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (task_id, pid, p["renewal_cycle"], officer, len(attempts), intent, fu, status, task_state, reason, ref,
         ins["priority"]["score"], json.dumps(ins["priority"]["reasons"]), 60, draft_id, uw_status, uw_premium,
         uw_note, uw_by, uw_at, created.isoformat(), _at(attempts[-1][0] if attempts else created, 17, 0)))

    log = [(_at(created, 6, 0), "scheduler", "TASK_CREATED", task_id, {"policy_id": pid, "days": 60, "officer_id": officer})]
    if draft_id:
        log.append((_at(attempts[0][0], 9, 52), officer, "DRAFT_APPROVED", task_id, {"draft_id": draft_id, "seeded": True}))
    for (dd, c, o, n) in attempts:
        conn.execute("INSERT INTO contact_attempts (task_id, at, business_date, channel, outcome, notes, officer_id)"
                     " VALUES (?,?,?,?,?,?,?)", (task_id, _at(dd, 10, 30), dd.isoformat(), c, o, n, officer))
        log.append((_at(dd, 10, 30), officer, "CONTACT_LOGGED", task_id, {"channel": c, "outcome": o}))
    if uw_by:
        log.append((uw_at, "UW-01", f"UNDERWRITER_{uw_status.upper()}", task_id, {"premium": uw_premium, "note": uw_note}))
    if intent != "None":
        log.append((_at(attempts[-1][0], 10, 45), officer, "INTENT_RECORDED", task_id,
                    {"intent": intent, "follow_up_date": fu, "decline_reason": reason, "renewal_ref": ref}))
    conn.executemany("INSERT INTO audit_log (at, actor, action, entity, detail) VALUES (?,?,?,?,?)",
                     [(a, b, c, e, json.dumps(f)) for a, b, c, e, f in sorted(log, key=lambda x: x[0])])
    return 1
