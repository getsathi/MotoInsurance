"""SANDBOX stand-in for the MoRTH VAHAN vehicle registry.

In production this would call the national VAHAN registry through an authorised integration (insurer access or a
licensed aggregator), with the customer's consent, keyed on the registration number. Here every record is
generated deterministically from the policy so the demo is repeatable. It returns the fields an insurer needs at
renewal: RC status, hypothecation, fitness and the pollution-under-control (PUC) certificate validity.
"""
from __future__ import annotations

import hashlib
from datetime import date, timedelta
from typing import Any

STATE = {"Chennai": ("TN", "09"), "Coimbatore": ("TN", "37"), "Madurai": ("TN", "58"), "Bengaluru": ("KA", "03"),
         "Mumbai": ("MH", "02"), "Pune": ("MH", "12"), "Delhi": ("DL", "8C"), "Hyderabad": ("TS", "09"),
         "Kochi": ("KL", "07"), "Kolkata": ("WB", "06"), "Ahmedabad": ("GJ", "01"), "Jaipur": ("RJ", "14"),
         "Lucknow": ("UP", "32")}
LENDERS = ["HDFC Bank Ltd", "ICICI Bank Ltd", "State Bank of India", "Axis Bank Ltd", "Mahindra Finance"]
SOURCE = "VAHAN sandbox (simulated)"


def _h(policy_id: str, salt: str) -> int:
    return int(hashlib.sha256(f"{policy_id}:{salt}".encode()).hexdigest(), 16)


def _mask_name(name: str) -> str:
    parts = name.split()
    return " ".join([parts[0]] + [p[0] + "*" * (len(p) - 1) for p in parts[1:]])


def registration_no(policy: dict) -> str:
    st, rto = STATE.get(policy.get("city") or "", ("KA", "01"))
    h = _h(policy["id"], "reg")
    letters = "ABCDEFGHJKLMNPRSTUVWXYZ"
    return f"{st} {rto} {letters[h % 23]}{letters[(h // 23) % 23]} {1000 + h % 9000}"


def lookup(policy: dict, today: date) -> dict[str, Any]:
    pid, year, fuel = policy["id"], int(policy["vehicle_year"]), policy["fuel"]
    reg_date = date(year, 1 + _h(pid, "m") % 12, 1 + _h(pid, "d") % 28)
    electric = fuel == "Electric"
    if electric:
        puc = {"status": "Not applicable", "valid_upto": None, "certificate_no": None,
               "note": "Battery-electric vehicles are exempt from PUC"}
    else:
        # ~1 in 5 lapsed, the rest valid for a few months; a brand-new car is covered by its first-year PUC
        offset = (_h(pid, "puc") % 200) - 45 if _h(pid, "pucx") % 5 == 0 else 20 + _h(pid, "puc") % 160
        valid = max(today + timedelta(days=offset), reg_date + timedelta(days=365)) if year >= today.year - 1 \
            else today + timedelta(days=offset)
        status = "Valid" if valid >= today else "Expired"
        puc = {"status": status, "valid_upto": valid.isoformat(),
               "certificate_no": f"{registration_no(policy).split()[0]}{_h(pid, 'pc') % 10**10:010d}",
               "note": None if status == "Valid" else "Renewing a policy needs a valid PUC certificate - ask the "
                                                       "customer to get the vehicle tested before payment"}
    hyp = LENDERS[_h(pid, "fin") % len(LENDERS)] if _h(pid, "hyp") % 3 == 0 else None
    return {
        "source": SOURCE, "fetched_on": today.isoformat(),
        "registration_no": registration_no(policy),
        "owner": _mask_name(policy["customer_name"]),
        "maker_model": policy["vehicle"], "fuel": fuel, "manufacture_year": year,
        "registration_date": reg_date.isoformat(),
        "rc_status": "Active", "rc_valid_upto": (reg_date + timedelta(days=15 * 365)).isoformat(),
        "emission_norms": "Not applicable" if electric else ("BS-VI" if year >= 2020 else "BS-IV"),
        "hypothecation": hyp or "None",
        "insurance_upto": policy["expiry_date"],
        "blacklist": "None", "challans_pending": _h(pid, "ch") % 4 == 0 and 1 or 0,
        "chassis_no": "MA" + "X" * 10 + f"{_h(pid, 'ch5') % 100000:05d}",
        "engine_no": "X" * 7 + f"{_h(pid, 'en5') % 100000:05d}",
        "puc": puc,
    }
