"""Tokenomics: who used how many LLM tokens, on what, and what it cost.

Token counts come from the provider's usage report on every live call (ai_outputs.input_tokens/output_tokens).
Calls logged before metering existed have no usage, so they are estimated at ~4 characters per token and
flagged as estimates. Template-engine (fallback) calls use no tokens. Prices are an editable table in USD per
1M tokens - defaults are public list prices and may differ from the TCS GenAI Lab internal chargeback.
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from .db import rows

DEFAULT_PRICING: dict[str, Any] = {
    "currency_rate_inr_per_usd": 88.0,
    "monthly_budget_inr": 5000,
    # matched as a substring of the logged model name, longest key first; USD per 1M tokens
    "models": {
        "gpt-4.1-mini": {"input": 0.40, "output": 1.60},
        "gpt-4.1-nano": {"input": 0.10, "output": 0.40},
        "gpt-4.1": {"input": 2.00, "output": 8.00},
        "gpt-4o-mini": {"input": 0.15, "output": 0.60},
        "gpt-4o": {"input": 2.50, "output": 10.00},
        "claude-opus-5-5": {"input": 4.00, "output": 20.00},
        "claude-sonnet-5-5": {"input": 2.00, "output": 10.00},
        "claude-haiku-5-5": {"input": 0.10, "output": 0.50},
    },
    "note": "Public list prices as a starting point - replace with the GenAI Lab chargeback rates.",
}

FEATURE_LABEL = {
    "coverage_summary": "Coverage briefing", "draft_call": "Draft · call script", "draft_email": "Draft · email",
    "draft_whatsapp": "Draft · WhatsApp", "intent_parse": "Notes → intent",
    "copilot": "Ask MOTO copilot / mission brief", "vehicle_inspection": "Photo inspection (vision)",
    "health_check": "Connection tests",
}


def get_pricing(conn) -> dict:
    r = conn.execute("SELECT value FROM config WHERE key='ai_pricing'").fetchone()
    if not r:
        return json.loads(json.dumps(DEFAULT_PRICING))
    stored = json.loads(r[0])
    return {**DEFAULT_PRICING, **stored, "models": stored.get("models", DEFAULT_PRICING["models"])}


def set_pricing(conn, pricing: dict) -> None:
    conn.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('ai_pricing', ?)", (json.dumps(pricing),))


def price_for(model: str, pricing: dict) -> dict | None:
    m = (model or "").lower()
    for key in sorted(pricing["models"], key=len, reverse=True):
        if key.lower() in m:
            return {"key": key, **pricing["models"][key]}
    return None


def report(conn, days: int = 30) -> dict[str, Any]:
    pricing = get_pricing(conn)
    fx = float(pricing["currency_rate_inr_per_usd"])
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    users = {u["id"]: u for u in rows(conn, "SELECT id, name, role FROM users")}
    raw = rows(conn, "SELECT * FROM ai_usage WHERE at >= ? ORDER BY id DESC", (since,))
    calls, unpriced = [], set()
    for r in raw:
        tin, tout, est = int(r["input_tokens"] or 0), int(r["output_tokens"] or 0), bool(r["estimated"])
        p = price_for(r["model"], pricing) if r["source"] == "live" else None
        if r["source"] == "live" and not p:
            unpriced.add(r["model"])
        usd = ((tin * p["input"] + tout * p["output"]) / 1_000_000) if p else 0.0
        u = users.get(r["user_id"] or "")
        calls.append({
            "id": r["id"], "at": r["at"], "user_id": r["user_id"], "user": u["name"] if u else "Unattributed",
            "role": u["role"] if u else "-", "feature": r["kind"], "feature_label": FEATURE_LABEL.get(r["kind"], r["kind"]),
            "task_id": r["task_id"], "model": r["model"], "source": r["source"], "latency_ms": r["latency_ms"],
            "input_tokens": tin, "output_tokens": tout, "estimated": est, "cost_usd": usd, "cost_inr": usd * fx,
            "error": r["error"],
        })

    def group(key) -> list[dict]:
        g: dict[str, dict] = defaultdict(lambda: {"calls": 0, "live": 0, "fallback": 0, "input_tokens": 0,
                                                  "output_tokens": 0, "cost_inr": 0.0, "cost_usd": 0.0, "latency": 0})
        for c in calls:
            k = key(c)
            a = g[k]
            a["calls"] += 1
            a["live" if c["source"] == "live" else "fallback"] += 1
            a["input_tokens"] += c["input_tokens"]; a["output_tokens"] += c["output_tokens"]
            a["cost_inr"] += c["cost_inr"]; a["cost_usd"] += c["cost_usd"]
            a["latency"] += (c["latency_ms"] or 0) if c["source"] == "live" else 0
        out = []
        for k, a in g.items():
            a["avg_latency_ms"] = round(a.pop("latency") / a["live"]) if a["live"] else None
            a["total_tokens"] = a["input_tokens"] + a["output_tokens"]
            out.append({"key": k, **a})
        return sorted(out, key=lambda x: (-x["cost_inr"], -x["total_tokens"], -x["calls"]))

    by_user = group(lambda c: c["user_id"] or "-")
    for b in by_user:
        u = users.get(b["key"])
        b["name"], b["role"] = (u["name"], u["role"]) if u else ("Unattributed (before metering)", "-")
    by_feature = group(lambda c: c["feature"])
    for b in by_feature:
        b["name"] = FEATURE_LABEL.get(b["key"], b["key"])
    by_model = group(lambda c: c["model"])
    for b in by_model:
        p = price_for(b["key"], pricing)
        b["name"], b["price"] = b["key"], p

    today = date.today()
    daily_map = {(today - timedelta(days=i)).isoformat(): {"date": (today - timedelta(days=i)).isoformat(), "calls": 0,
                                                            "tokens": 0, "cost_inr": 0.0} for i in range(min(days, 30))}
    for c in calls:
        d = c["at"][:10]
        if d in daily_map:
            daily_map[d]["calls"] += 1; daily_map[d]["tokens"] += c["input_tokens"] + c["output_tokens"]
            daily_map[d]["cost_inr"] += c["cost_inr"]
    month = today.isoformat()[:7]
    month_cost = sum(c["cost_inr"] for c in calls if c["at"][:7] == month)
    live = [c for c in calls if c["source"] == "live"]
    tin, tout = sum(c["input_tokens"] for c in calls), sum(c["output_tokens"] for c in calls)
    total_inr = sum(c["cost_inr"] for c in calls)
    return {
        "days": days, "pricing": pricing, "unpriced_models": sorted(unpriced),
        "totals": {
            "calls": len(calls), "live": len(live), "fallback": len(calls) - len(live),
            "input_tokens": tin, "output_tokens": tout, "total_tokens": tin + tout,
            "cost_inr": total_inr, "cost_usd": sum(c["cost_usd"] for c in calls),
            "avg_cost_per_live_call_inr": total_inr / len(live) if live else 0,
            "avg_latency_ms": round(sum(c["latency_ms"] or 0 for c in live) / len(live)) if live else None,
            "estimated_calls": sum(1 for c in calls if c["estimated"]),
            "unattributed_calls": sum(1 for c in calls if not c["user_id"]),
            "month": month, "month_cost_inr": month_cost,
            "budget_used_pct": round(month_cost / pricing["monthly_budget_inr"] * 100, 3) if pricing["monthly_budget_inr"] else None,
        },
        "by_user": by_user, "by_feature": by_feature, "by_model": by_model,
        "daily": sorted(daily_map.values(), key=lambda x: x["date"]),
        "recent": calls[:100],
    }
