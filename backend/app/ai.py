"""AI layer: coverage summary, outreach drafts, call-note -> intent.

Guardrails
- Prompts carry ONLY recorded fields (grounding facts); contact details (phone/email) are masked out.
- Every draft is run through a numeric grounding check against the recorded facts.
- Outputs are advisory: the officer edits/approves drafts and confirms parsed intent before anything is saved.
- Every call (prompt, output, model, live/fallback, latency) is written to ai_outputs for compliance review.
- If no LLM is configured/reachable, a deterministic template engine produces the same shapes from the same facts.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from contextvars import ContextVar
from datetime import date, timedelta
from typing import Any

from .config import settings
from .db import get_conn, now_iso

_state: dict[str, Any] = {"last_error": None, "last_ok": None}


# ====================================================================== provider adapters
class LLMUnavailable(Exception):
    pass


# Who triggered the current AI call (set by the API endpoint) and what the provider reported for token usage.
actor: ContextVar[str | None] = ContextVar("ai_actor", default=None)
_usage: ContextVar[dict | None] = ContextVar("ai_usage", default=None)


def _anthropic_json(system: str, user: str, schema: dict, max_tokens: int = 4000, image: tuple[str, str] | None = None) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY or None, timeout=settings.LLM_TIMEOUT,
                                 max_retries=1)
    kwargs: dict[str, Any] = dict(
        model=settings.ANTHROPIC_MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user if not image else [
            {"type": "image", "source": {"type": "base64", "media_type": image[0], "data": image[1]}},
            {"type": "text", "text": user}]}],
        output_config={"effort": settings.ANTHROPIC_EFFORT,
                       "format": {"type": "json_schema", "schema": schema}},
    )
    try:
        if settings.ANTHROPIC_FALLBACKS:
            try:
                resp = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"],
                                                   fallbacks="default", **kwargs)
            except anthropic.BadRequestError:
                resp = client.messages.create(**kwargs)  # model/account without server-side fallbacks
        else:
            resp = client.messages.create(**kwargs)
    except anthropic.AuthenticationError as e:
        raise LLMUnavailable("Claude authentication failed - check ANTHROPIC_API_KEY") from e
    except anthropic.RateLimitError as e:
        raise LLMUnavailable("Claude rate limit reached") from e
    except anthropic.APIStatusError as e:
        raise LLMUnavailable(f"Claude API error {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise LLMUnavailable("Cannot reach the Claude API (network)") from e
    if resp.stop_reason == "refusal":
        raise LLMUnavailable("Claude declined this request")
    if resp.stop_reason == "max_tokens":
        raise LLMUnavailable("Claude response truncated (max_tokens)")
    u = resp.usage
    _usage.set({"input": (u.input_tokens or 0) + (getattr(u, "cache_read_input_tokens", 0) or 0)
                         + (getattr(u, "cache_creation_input_tokens", 0) or 0), "output": u.output_tokens or 0})
    return "".join(b.text for b in resp.content if b.type == "text")


def _openai_json(system: str, user: str, schema: dict, image: tuple[str, str] | None = None) -> str:
    from openai import DefaultHttpxClient, OpenAI

    if not (settings.GENAI_API_BASE_URL and settings.GENAI_API_KEY):
        raise LLMUnavailable("GENAI_API_BASE_URL / GENAI_API_KEY not set")
    base = settings.GENAI_API_BASE_URL if settings.GENAI_API_BASE_URL.endswith("/v1") else settings.GENAI_API_BASE_URL + "/v1"
    client = OpenAI(base_url=base, api_key=settings.GENAI_API_KEY, timeout=settings.LLM_TIMEOUT,
                    http_client=DefaultHttpxClient(verify=settings.GENAI_VERIFY_SSL, timeout=settings.LLM_TIMEOUT))
    sys2 = system + "\n\nRespond with ONLY a JSON object matching this JSON schema:\n" + json.dumps(schema)
    try:
        r = client.chat.completions.create(model=settings.GENAI_MODEL, response_format={"type": "json_object"},
                                           messages=[{"role": "system", "content": sys2},
                                                     {"role": "user", "content": user if not image else [
                                                         {"type": "text", "text": user},
                                                         {"type": "image_url", "image_url": {
                                                             "url": f"data:{image[0]};base64,{image[1]}"}}]}])
    except Exception as e:  # gateway-specific errors vary widely
        raise LLMUnavailable(f"Gateway error: {type(e).__name__}: {str(e)[:160]}") from e
    if r.usage:
        _usage.set({"input": r.usage.prompt_tokens or 0, "output": r.usage.completion_tokens or 0})
    return r.choices[0].message.content or ""


def _parse_json(text: str) -> dict:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise LLMUnavailable("Model did not return JSON")
        return json.loads(m.group(0))


def call_llm(system: str, user: str, schema: dict, image: tuple[str, str] | None = None) -> tuple[dict, str]:
    """Returns (parsed_json, model_name). Raises LLMUnavailable."""
    _usage.set(None)
    if not settings.AI_ENABLED or settings.LLM_PROVIDER == "none":
        raise LLMUnavailable("AI disabled in configuration")
    if settings.LLM_PROVIDER == "anthropic":
        text = _anthropic_json(system, user, schema, image=image)
    elif settings.LLM_PROVIDER == "openai_compatible":
        text = _openai_json(system, user, schema, image=image)
    else:
        raise LLMUnavailable(f"Unknown LLM_PROVIDER '{settings.LLM_PROVIDER}'")
    return _parse_json(text), settings.model_name


def reset_state() -> None:
    _state.update(last_ok=None, last_error=None)


def ai_status() -> dict[str, Any]:
    return {
        "provider": settings.LLM_PROVIDER if settings.AI_ENABLED else "none",
        "model": settings.model_name,
        "effort": settings.ANTHROPIC_EFFORT if settings.LLM_PROVIDER == "anthropic" else None,
        "last_ok": _state["last_ok"],
        "last_error": _state["last_error"],
        "mode": "live" if _state["last_ok"] and not _state["last_error"] else
                ("fallback" if _state["last_error"] else "unverified"),
    }


def ping() -> dict[str, Any]:
    t = time.time()
    try:
        out, model = call_llm("You are a health check.", 'Reply with {"ok": true}.',
                              {"type": "object", "properties": {"ok": {"type": "boolean"}},
                               "required": ["ok"], "additionalProperties": False})
        _state.update(last_ok=now_iso(), last_error=None)
        ms = int((time.time() - t) * 1000)
        with get_conn() as conn:  # health checks cost tokens too, so they are metered
            _log(conn, "-", "health_check", "[connection test]", out, model, "live", ms, None)
        return {"ok": True, "model": model, "latency_ms": ms, "output": out}
    except LLMUnavailable as e:
        _state["last_error"] = str(e)
        return {"ok": False, "error": str(e), "latency_ms": int((time.time() - t) * 1000)}


# ====================================================================== grounding facts
def fmt_date(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d %b %Y")


def build_facts(policy: dict, claims: list[dict], ins: dict, officer_name: str, today: date) -> dict[str, Any]:
    """The ONLY data the model may use. Contact details are deliberately excluded (PII masking)."""
    pr = ins["pricing"]
    c3 = [c for c in claims if date.fromisoformat(c["claim_date"]) >= today - timedelta(days=3 * 365)]
    return {
        "insurer": "koVAI Insurance Company",
        "officer_name": officer_name,
        "customer_first_name": policy["customer_name"].split()[0],
        "policy_id": policy["id"],
        "vehicle": f"{policy['vehicle']} {policy['vehicle_year']}",
        "fuel": policy["fuel"],
        "expiry_date": fmt_date(policy["expiry_date"]),
        "days_to_expiry": policy["days_to_expiry"],
        "current_premium_inr": policy["premium"],
        "idv_inr": policy["idv"],
        "ncb_percent": policy["ncb"],
        "tenure_years": policy["tenure_years"],
        "add_ons": policy["addons"] or ["None"],
        "claims_last_3_years": [{"date": fmt_date(c["claim_date"]), "type": c["type"], "amount_inr": c["amount"],
                                 "status": c["status"]} for c in c3],
        "claims_older": [{"date": fmt_date(c["claim_date"]), "type": c["type"]} for c in claims if c not in c3],
        "renewal_indicative_range_inr": [pr["indicative_low"], pr["indicative_high"]],
        "next_year_ncb_percent": pr["ncb_next"],
        "ncb_saving_next_year_inr": pr["ncb_saving"],
        "claim_in_current_policy_year": pr["claim_in_current_year"],
        "next_year_idv_inr": pr["idv_next"],
        "underwriter_review_needed": pr["needs_underwriter"],
        "suggested_add_ons": [c["addon"] + " - " + c["reason"] for c in ins["cross_sell"]],
        "preferred_channel": policy["contact_pref"],
        "preferred_contact_time": policy["contact_time"],
        "language": policy["language"],
    }


def _numbers_in(obj: Any, acc: set[str]) -> None:
    if isinstance(obj, dict):
        for v in obj.values():
            _numbers_in(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            _numbers_in(v, acc)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        acc.add(str(int(obj)) if float(obj).is_integer() else str(obj))
    elif isinstance(obj, str):
        for n in re.findall(r"\d[\d,]*(?:\.\d+)?", obj):
            acc.add(n.replace(",", ""))


def grounding_check(text: str, facts: dict) -> dict[str, Any]:
    """Flag every number in the draft that is not a recorded value (ignores small counting numbers)."""
    allowed: set[str] = set()
    _numbers_in(facts, allowed)
    found = re.findall(r"\d[\d,]*(?:\.\d+)?", text)
    unsupported, checked = [], 0
    for raw in found:
        n = raw.replace(",", "").rstrip(".")
        if not n or (n.isdigit() and int(n) <= 12):
            continue
        checked += 1
        if n not in allowed and n.lstrip("0") not in allowed:
            unsupported.append(raw)
    for m in re.findall(r"\b(\d+|two|three|four|five)[- ]year (?:term|policy|plan|cover)", text, re.I):
        unsupported.append(f"{m}-year term")
    for phrase in ("underwriter",):
        if phrase in text.lower():
            unsupported.append(f"internal term '{phrase}'")
    return {"checked": checked, "unsupported": sorted(set(unsupported)), "ok": not unsupported}


# ====================================================================== logging helper
def _log(conn: sqlite3.Connection, task_id: str, kind: str, prompt: str, output: Any, model: str, source: str,
         latency_ms: int, error: str | None) -> int:
    u = _usage.get() if source == "live" else None
    cur = conn.execute(
        "INSERT INTO ai_outputs (task_id, kind, prompt, output, model, source, latency_ms, error, created_at,"
        " user_id, input_tokens, output_tokens) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (task_id, kind, prompt, json.dumps(output, default=str), model, source, latency_ms, error, now_iso(),
         actor.get(), u["input"] if u else None, u["output"] if u else None),
    )
    est = source == "live" and not u
    conn.execute(  # append-only usage ledger for tokenomics; never cleared by demo resets
        "INSERT INTO ai_usage (ai_output_id, at, user_id, kind, task_id, model, source, latency_ms, input_tokens,"
        " output_tokens, estimated, error) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (cur.lastrowid, now_iso(), actor.get(), kind, task_id, model, source, latency_ms,
         (u["input"] if u else len(prompt) // 4) if source == "live" else 0,
         (u["output"] if u else len(json.dumps(output, default=str)) // 4) if source == "live" else 0, int(est), error))
    return cur.lastrowid


def _run(conn, task_id: str, kind: str, system: str, user: str, schema: dict, fallback_fn,
         image: tuple[str, str] | None = None) -> dict[str, Any]:
    t = time.time()
    error = None
    try:
        out, model = call_llm(system, user, schema, image=image)
        source = "live"
        _state.update(last_ok=now_iso(), last_error=None)
    except (LLMUnavailable, json.JSONDecodeError) as e:
        error = str(e)
        _state["last_error"] = error
        out, model, source = fallback_fn(), "template-engine", "fallback"
    latency = int((time.time() - t) * 1000)
    img_note = f"\n[IMAGE] {image[0]}, {len(image[1]) * 3 // 4 // 1024} KB (stored with the inspection, not in this log)" if image else ""
    ai_id = _log(conn, task_id, kind, f"[SYSTEM]\n{system}\n\n[USER]\n{user}{img_note}", out, model, source, latency, error)
    return {"id": ai_id, "output": out, "model": model, "source": source, "latency_ms": latency, "error": error}


# ====================================================================== 1. coverage summary
SUMMARY_SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "points": {"type": "array", "items": {
            "type": "object",
            "properties": {"text": {"type": "string"}, "source_fields": {"type": "array", "items": {"type": "string"}}},
            "required": ["text", "source_fields"], "additionalProperties": False}},
        "ncb_explanation": {"type": "string"},
        "claims_explanation": {"type": "string"},
        "talking_points": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["headline", "points", "ncb_explanation", "claims_explanation", "talking_points"],
    "additionalProperties": False,
}

SUMMARY_SYSTEM = (
    "You are a motor-insurance servicing assistant for an Indian insurer. You prepare a policy servicing officer "
    "for a renewal call. Write in plain, friendly language a customer would understand (IDV = the car's insured "
    "value, NCB = no-claim bonus discount). Use ONLY the JSON facts given. Never invent amounts, dates, discounts, "
    "or benefits. Quote rupee amounts exactly as given with the INR prefix. For each point list the fact field "
    "names it relies on in source_fields. 4-6 points, 2-4 talking points, each under 30 words."
)


def _fallback_summary(f: dict) -> dict:
    claims = f["claims_last_3_years"]
    pts = [
        {"text": f"{f['vehicle']} ({f['fuel']}) is insured for INR {f['idv_inr']:,} (IDV); policy expires "
                 f"{f['expiry_date']} - {f['days_to_expiry']} days away.",
         "source_fields": ["vehicle", "fuel", "idv_inr", "expiry_date", "days_to_expiry"]},
        {"text": f"Current premium is INR {f['current_premium_inr']:,} with a {f['ncb_percent']}% no-claim bonus.",
         "source_fields": ["current_premium_inr", "ncb_percent"]},
        {"text": "Add-ons on the policy: " + ", ".join(f["add_ons"]) + ".", "source_fields": ["add_ons"]},
        {"text": f"Indicative renewal premium: INR {f['renewal_indicative_range_inr'][0]:,} to "
                 f"INR {f['renewal_indicative_range_inr'][1]:,}.", "source_fields": ["renewal_indicative_range_inr"]},
        {"text": f"Customer for {f['tenure_years']} year(s); prefers {f['preferred_channel']} "
                 f"({f['preferred_contact_time']}).",
         "source_fields": ["tenure_years", "preferred_channel", "preferred_contact_time"]},
    ]
    ncb = (f"A claim was made in the current policy year, so the NCB resets from {f['ncb_percent']}% to 0% at renewal."
           if f["claim_in_current_policy_year"] else
           f"No claim this policy year, so NCB steps up from {f['ncb_percent']}% to {f['next_year_ncb_percent']}%, "
           f"worth about INR {f['ncb_saving_next_year_inr']:,} off next year's own-damage premium.")
    cl = ("No claims in the last 3 years." if not claims else
          f"{len(claims)} claim(s) in the last 3 years: " +
          "; ".join(f"{c['type']} on {c['date']} (INR {c['amount_inr']:,}, {c['status']})" for c in claims) + ".")
    tps = [ncb.split(",")[0] + ".", "Confirm the add-ons still fit how the car is used."]
    if f["suggested_add_ons"]:
        tps.append("Consider: " + f["suggested_add_ons"][0] + ".")
    return {"headline": f"{f['customer_first_name']}'s {f['vehicle']} renews on {f['expiry_date']}",
            "points": pts, "ncb_explanation": ncb, "claims_explanation": cl, "talking_points": tps}


def coverage_summary(conn, task_id: str, facts: dict) -> dict[str, Any]:
    user = "Facts (JSON):\n" + json.dumps(facts, indent=2) + "\n\nWrite the coverage summary."
    return _run(conn, task_id, "coverage_summary", SUMMARY_SYSTEM, user, SUMMARY_SCHEMA,
                lambda: _fallback_summary(facts))


# ====================================================================== 2. outreach draft
DRAFT_SCHEMA = {
    "type": "object",
    "properties": {"subject": {"type": "string"}, "body": {"type": "string"}},
    "required": ["subject", "body"], "additionalProperties": False,
}

INTERNAL_FIELDS = {"underwriter_review_needed", "claims_older"}

CHANNEL_GUIDE = {
    "call": "a phone CALL SCRIPT for the officer: opening, purpose, 3-5 key points, a question to capture intent "
            "(renew / call back / decline), and a close. Use short lines and [pause] cues.",
    "email": "a renewal EMAIL: subject line plus a body of 120-180 words with a clear call to action.",
    "whatsapp": "a WhatsApp MESSAGE under 80 words, friendly, no markdown tables; subject can be empty.",
}


def _fallback_draft(f: dict, channel: str, tone: str) -> dict:
    lo, hi = f["renewal_indicative_range_inr"]
    ncb_line = (f"Because of a claim this year, your no-claim bonus resets to 0% at renewal."
                if f["claim_in_current_policy_year"] else
                f"Your no-claim bonus rises from {f['ncb_percent']}% to {f['next_year_ncb_percent']}% at renewal.")
    addon = f" You may also want to consider {f['suggested_add_ons'][0].split(' - ')[0]}." if f["suggested_add_ons"] else ""
    if channel == "call":
        body = (f"Hello {f['customer_first_name']}, this is {f['officer_name']} from {f['insurer']}. [pause]\n"
                f"I'm calling about your {f['vehicle']} policy {f['policy_id']}, which expires on {f['expiry_date']}.\n"
                f"- Current cover: IDV INR {f['idv_inr']:,}, add-ons: {', '.join(f['add_ons'])}.\n"
                f"- {ncb_line}\n"
                f"- Indicative renewal premium: INR {lo:,} to INR {hi:,}.{addon}\n"
                f"Would you like to go ahead with the renewal, or should I call you back on a better day? [pause]\n"
                f"Thank you for staying with {f['insurer']}.")
        return {"subject": "", "body": body}
    if channel == "whatsapp":
        return {"subject": "", "body": (
            f"Hi {f['customer_first_name']}, {f['officer_name']} from {f['insurer']} here. Your {f['vehicle']} policy "
            f"{f['policy_id']} expires on {f['expiry_date']}. {ncb_line} Indicative renewal premium: INR {lo:,}-{hi:,}."
            f"{addon} Reply RENEW to proceed or CALL for a callback.")}
    return {"subject": f"Your {f['vehicle']} insurance renews on {f['expiry_date']}", "body": (
        f"Dear {f['customer_first_name']},\n\nYour motor policy {f['policy_id']} for the {f['vehicle']} expires on "
        f"{f['expiry_date']}. Here is a quick view of your cover:\n\n"
        f"- Insured value (IDV): INR {f['idv_inr']:,}\n- Add-ons: {', '.join(f['add_ons'])}\n- {ncb_line}\n"
        f"- Indicative renewal premium: INR {lo:,} to INR {hi:,}\n\n{addon.strip()}\n\n"
        f"Reply to this email or tell us a convenient time and we will complete the renewal for you.\n\n"
        f"Warm regards,\n{f['officer_name']}\n{f['insurer']}")}


def outreach_draft(conn, task_id: str, facts: dict, channel: str, tone: str) -> dict[str, Any]:
    system = (
        "You draft customer outreach for motor-insurance renewal at an Indian insurer. Use ONLY the facts given; "
        "every amount, percentage and date you mention must appear in the facts exactly. Do not promise discounts, "
        "approvals or benefits that are not in the facts. Say 'indicative' for the renewal range. Mention at most one "
        "suggested add-on, and only if listed. Do not include phone numbers, emails or links. Sign off as the "
        "officer. Address the customer by first name. Motor policies renew for 1 year: never mention a multi-year "
        "term. tenure_years is how many years the customer has been with us (mention only as loyalty). Mention an "
        "add-on by its name in plain words, not the internal reason text."
    )
    # customer-facing: drop internal-only fields so they can never leak into the message
    cfacts = {k: v for k, v in facts.items() if k not in INTERNAL_FIELDS}
    cfacts["suggested_add_ons"] = [a.split(" - ")[0] for a in facts["suggested_add_ons"]]
    user = (f"Write {CHANNEL_GUIDE[channel]}\nTone: {tone}. Customer language preference: {facts['language']} "
            f"(write in English).\n\nFacts (JSON):\n{json.dumps(cfacts, indent=2)}")
    res = _run(conn, task_id, f"draft_{channel}", system, user, DRAFT_SCHEMA, lambda: _fallback_draft(facts, channel, tone))
    res["grounding"] = grounding_check(res["output"].get("subject", "") + "\n" + res["output"].get("body", ""), facts)
    return res


# ====================================================================== 3. call notes -> structured intent
INTENT_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": ["Renew", "Follow up", "Decline", "Unclear"]},
        "follow_up_date": {"type": "string", "description": "YYYY-MM-DD or empty"},
        "decline_reason": {"type": "string"},
        "confidence": {"type": "number"},
        "rationale": {"type": "string"},
    },
    "required": ["intent", "follow_up_date", "decline_reason", "confidence", "rationale"],
    "additionalProperties": False,
}

_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _fallback_intent(notes: str, today: date) -> dict:
    t = notes.lower()
    out = {"intent": "Unclear", "follow_up_date": "", "decline_reason": "", "confidence": 0.4,
           "rationale": "Keyword rules (LLM unavailable)."}
    if re.search(r"\b(declin|not interested|cancel|switch|moving to|went with|sold|won't renew|no longer)", t):
        out.update(intent="Decline", confidence=0.7, decline_reason=notes.strip()[:160])
    elif re.search(r"\b(call ?back|follow[- ]?up|later|next week|tomorrow|busy|think about|check with|remind)", t):
        out.update(intent="Follow up", confidence=0.7)
    elif re.search(r"\b(renew|go ahead|proceed|confirm|yes|agreed|pay)", t):
        out.update(intent="Renew", confidence=0.75)
    if out["intent"] == "Follow up":
        d = None
        m = re.search(r"(\d{4}-\d{2}-\d{2})", t)
        if m:
            d = date.fromisoformat(m.group(1))
        elif "tomorrow" in t:
            d = today + timedelta(days=1)
        elif "next week" in t:
            d = today + timedelta(days=7)
        else:
            for i, wd in enumerate(_WEEKDAYS):
                if wd in t:
                    d = today + timedelta(days=((i - today.weekday()) % 7) or 7)
                    break
            m2 = re.search(r"\b(\d{1,2})\s*(dec|jan|feb|mar)", t)
            if m2:
                mon = {"dec": 12, "jan": 1, "feb": 2, "mar": 3}[m2.group(2)]
                yr = today.year if mon >= today.month else today.year + 1
                d = date(yr, mon, int(m2.group(1)))
        out["follow_up_date"] = (d or today + timedelta(days=3)).isoformat()
    return out


def parse_notes(conn, task_id: str, notes: str, today: date) -> dict[str, Any]:
    system = (
        "You convert a motor-insurance officer's call notes into a structured customer intent. Intent is one of "
        "Renew, Follow up, Decline, Unclear. Today's business date is given; resolve relative dates (e.g. 'next "
        "Wednesday') to YYYY-MM-DD after today. follow_up_date only for Follow up, decline_reason only for Decline "
        "(short, in the customer's words). Confidence 0-1. If notes are ambiguous use Unclear. The officer will "
        "confirm before anything is saved."
    )
    user = f"Today ({today.strftime('%A')}): {today.isoformat()}\nCall notes:\n\"\"\"{notes}\"\"\""
    return _run(conn, task_id, "intent_parse", system, user, INTENT_SCHEMA, lambda: _fallback_intent(notes, today))


# ====================================================================== 4. copilot (Ask MOTO)
COPILOT_SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "highlights": {"type": "array", "items": {"type": "string"}},
        "actions": {"type": "array", "items": {
            "type": "object",
            "properties": {"label": {"type": "string"}, "task_id": {"type": "string"}},
            "required": ["label", "task_id"], "additionalProperties": False}},
    },
    "required": ["answer", "highlights", "actions"],
    "additionalProperties": False,
}

COPILOT_SYSTEM = (
    "You are MOTO, the AI copilot inside a motor-insurance renewal workbench used by policy servicing officers "
    "in India. Answer the user's question using ONLY the JSON workspace given (it is already limited to what this "
    "user is allowed to see). Be concise and practical: answer in 2-5 sentences, then 2-4 short highlights. "
    "Never invent policies, amounts, dates or discounts; if the data does not contain the answer, say so. Rules "
    "decide eligibility and officers decide outcomes - you advise. Suggest up to 3 actions that open a specific "
    "task (use the exact task_id from the workspace; label like 'Open Rahul's task'). Use INR for money."
)


def _fallback_copilot(question: str, ws: dict) -> dict:
    q = question.lower()
    tasks = sorted(ws["open_tasks"], key=lambda t: -t["priority_score"])
    focus = ws.get("focus_task")
    if focus and any(k in q for k in ("price", "premium", "cost", "increase", "ncb", "why")):
        f = focus["facts"]
        lo, hi = f["renewal_indicative_range_inr"]
        ans = (f"{f['customer_first_name']}'s indicative renewal is INR {lo:,}-{hi:,} vs INR {f['current_premium_inr']:,} today. "
               + ("A claim in the current policy year resets NCB to 0%. " if f["claim_in_current_policy_year"] else
                  f"NCB steps up to {f['next_year_ncb_percent']}%. ")
               + f"Next-year IDV is INR {f['next_year_idv_inr']:,}.")
        return {"answer": ans, "highlights": f["suggested_add_ons"][:2] or ["No add-on suggestion"],
                "actions": [{"label": f"Open {f['customer_first_name']}'s task", "task_id": focus["task_id"]}]}
    if not tasks:
        return {"answer": "You have no open renewal tasks. Run the renewal check to scan the pre-expiry window.",
                "highlights": [f"Business date {ws['business_date']}", f"Window {ws['window']}"], "actions": []}
    due = [t for t in tasks if t.get("follow_up_date") and t["follow_up_date"] <= ws["business_date"]]
    lines = [f"{t['customer']} ({t['policy_id']}, {t['days_to_expiry']}d, priority {t['priority_score']})" for t in tasks[:3]]
    ans = (f"You have {len(tasks)} open task(s)" + (f", {len(due)} follow-up(s) due today" if due else "")
           + ". Suggested order: " + "; ".join(lines) + ".")
    return {"answer": ans, "highlights": [r for t in tasks[:2] for r in t["priority_reasons"][:2]],
            "actions": [{"label": f"Open {t['customer'].split()[0]}'s task", "task_id": t["task_id"]} for t in tasks[:3]]}


def copilot(conn, user_id: str, question: str, ws: dict) -> dict[str, Any]:
    user = f"Workspace (JSON):\n{json.dumps(ws, indent=1, default=str)}\n\nQuestion from {ws['user']}: {question}"
    res = _run(conn, ws.get("focus_task", {}).get("task_id") or "-", "copilot", COPILOT_SYSTEM, user, COPILOT_SCHEMA,
               lambda: _fallback_copilot(question, ws))
    valid = {t["task_id"] for t in ws["open_tasks"]} | ({ws["focus_task"]["task_id"]} if ws.get("focus_task") else set())
    res["output"]["actions"] = [a for a in res["output"].get("actions", []) if a.get("task_id") in valid][:3]
    return res


# ====================================================================== 6. vehicle photo inspection (vision)
INSPECTION_SCHEMA = {
    "type": "object",
    "properties": {
        "matches_model": {"type": "boolean"},
        "detected_vehicle": {"type": "string"},
        "body_type": {"type": "string"},
        "colour": {"type": "string"},
        "photo_quality": {"type": "string", "enum": ["good", "poor"]},
        "plate_visible": {"type": "boolean"},
        "visible_damage": {"type": "array", "items": {
            "type": "object",
            "properties": {"area": {"type": "string"}, "severity": {"type": "string", "enum": ["minor", "moderate", "severe"]},
                           "note": {"type": "string"}},
            "required": ["area", "severity", "note"], "additionalProperties": False}},
        "condition_score": {"type": "integer", "minimum": 1, "maximum": 5},
        "authenticity_flags": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
    },
    "required": ["matches_model", "detected_vehicle", "body_type", "colour", "photo_quality", "plate_visible",
                 "visible_damage", "condition_score", "authenticity_flags", "summary"],
    "additionalProperties": False,
}

INSPECTION_SYSTEM = (
    "You are a motor-insurance pre-renewal inspection assistant. Look ONLY at the photo and the insured vehicle "
    "details given. Report what is visible; do not guess hidden areas. matches_model: true only if the make/model "
    "in the photo is plausibly the insured model (generation differences are fine). photo_quality: 'poor' if blurry, "
    "dark, cropped or the vehicle is too small to judge. visible_damage: dents, scratches, cracks, broken lights, "
    "rust - with area and severity; empty if none visible. condition_score: 5 excellent, 4 good (minor wear), "
    "3 fair, 2 poor, 1 very poor. authenticity_flags: concerns that the photo may not be a genuine, current photo "
    "of the customer's own car (watermark, studio/brochure render, screenshot, heavy editing, photo of a screen); "
    "empty if none. summary: two plain sentences for the servicing officer. You do NOT decide premiums or discounts."
)


def inspect_photo(conn, task_id: str, vehicle: dict, image: tuple[str, str]) -> dict[str, Any]:
    user = "Insured vehicle details:\n" + json.dumps(vehicle) + "\n\nInspect the attached customer photo."
    # no template fallback for vision: if the model is unavailable the officer inspects the photo manually
    return _run(conn, task_id, "vehicle_inspection", INSPECTION_SYSTEM, user, INSPECTION_SCHEMA, lambda: None,
                image=image)
