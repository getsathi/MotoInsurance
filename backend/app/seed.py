"""Synthetic seed data from the AI Friday design pack (demo date 18 Dec 2026, INR).

Correction vs. the design pack: POL-1005/1006/1009/1011 were listed at 45/55/35/42 days, which sit
INSIDE the 30-60 window and would contradict the demo script ("only POL-1002 and POL-1003 qualify").
They are moved to 75/20/25/100 days so the window edge cases stay 29 / 30 / 60 / 61 as required.
"""
from __future__ import annotations

import json

from .db import audit, get_conn, init_schema, set_config

USERS = [
    ("OFF-01", "Priya Raman", "officer", "Policy Servicing Officer", "PR"),
    ("OFF-02", "Karthik Subramanian", "officer", "Policy Servicing Officer", "KS"),
    ("OFF-03", "Meera Iyer", "officer", "Policy Servicing Officer", "MI"),
    ("LEAD-01", "Rohit Das", "lead", "Servicing Team Lead", "RD"),
    ("UW-01", "Anita George", "underwriter", "Underwriter", "AG"),
    ("COMP-01", "Compliance Reviewer", "compliance", "Compliance Reviewer", "CR"),
    ("ADMIN-01", "Config Admin", "admin", "Configuration Admin", "CA"),
]

# id, customer, vehicle, year, fuel, expiry, premium, tp, idv, ncb, yrs, addons, officer,
# contact_pref, contact_time, language, phone, email, city, parking, annual_km
POLICIES = [
    ("POL-1001", "Arun Kumar", "Hyundai Creta", 2022, "Petrol", "2027-01-16", 18450, 3416, 950000, 25, 3, ["Zero Dep"], "OFF-01",
     "Phone", "Evening 6-8 pm", "Tamil / English", "+91 98400 11001", "arun.kumar@example.in", "Chennai", "Covered", 12000),
    ("POL-1002", "Divya Nair", "Maruti Swift", 2020, "Petrol", "2027-01-17", 11200, 3416, 520000, 35, 5, ["RSA"], "OFF-01",
     "WhatsApp", "Morning 9-11 am", "English", "+91 98470 11002", "divya.nair@example.in", "Kochi", "Street", 9000),
    ("POL-1003", "Rahul Menon", "Honda City", 2021, "Petrol", "2027-02-16", 16800, 3416, 780000, 20, 4, ["Zero Dep", "Engine Protect"], "OFF-02",
     "Email", "Any time", "English", "+91 99000 11003", "rahul.menon@example.in", "Bengaluru", "Street", 18500),
    ("POL-1004", "Sana Fathima", "Tata Nexon EV", 2023, "Electric", "2027-02-17", 21500, 2374, 1100000, 0, 1, ["Zero Dep", "Battery Cover"], "OFF-02",
     "WhatsApp", "Lunch 1-2 pm", "English", "+91 98410 11004", "sana.fathima@example.in", "Chennai", "Basement", 11000),
    ("POL-1005", "Vikram Rao", "Toyota Innova", 2019, "Diesel", "2027-03-03", 19900, 7897, 1050000, 50, 7, ["RSA"], "OFF-03",
     "Phone", "Weekend", "Telugu / English", "+91 98480 11005", "vikram.rao@example.in", "Hyderabad", "Covered", 22000),
    ("POL-1006", "Lakshmi Sundaram", "Kia Seltos", 2022, "Petrol", "2027-01-07", 17600, 3416, 900000, 25, 3, ["Zero Dep"], "OFF-03",
     "Email", "Any time", "Tamil / English", "+91 98940 11006", "lakshmi.s@example.in", "Coimbatore", "Covered", 8000),
    ("POL-1007", "Imran Sheikh", "Maruti Baleno", 2018, "Petrol", "2026-12-28", 9800, 3416, 380000, 45, 8, [], "OFF-01",
     "Phone", "Evening", "Hindi / English", "+91 98200 11007", "imran.sheikh@example.in", "Mumbai", "Street (flood-prone)", 7000),
    ("POL-1008", "Anjali Verma", "VW Taigun", 2023, "Petrol", "2027-03-18", 18200, 3416, 1000000, 0, 1, ["Zero Dep", "Key Replace"], "OFF-02",
     "Email", "Any time", "Hindi / English", "+91 98220 11008", "anjali.verma@example.in", "Pune", "Covered", 10000),
    ("POL-1009", "Suresh Babu", "Mahindra XUV700", 2021, "Diesel", "2027-01-12", 24300, 7897, 1450000, 20, 4, ["Zero Dep", "Engine Protect", "RSA"], "OFF-03",
     "Phone", "Morning", "Tamil / English", "+91 98410 11009", "suresh.babu@example.in", "Chennai", "Basement (flood-prone)", 16000),
    ("POL-1010", "Neha Joshi", "Renault Kwid", 2019, "Petrol", "2027-04-17", 7400, 2094, 250000, 50, 7, [], "OFF-01",
     "WhatsApp", "Evening", "Hindi / English", "+91 98290 11010", "neha.joshi@example.in", "Jaipur", "Covered", 6000),
    ("POL-1011", "Farhan Ali", "Hyundai i20", 2021, "Petrol", "2027-03-28", 12900, 3416, 610000, 35, 4, ["RSA"], "OFF-02",
     "Email", "Any time", "Hindi / English", "+91 98110 11011", "farhan.ali@example.in", "Delhi", "Street", 14000),
    ("POL-1012", "Gayathri Mohan", "Skoda Slavia", 2022, "Petrol", "2027-01-02", 15100, 3416, 820000, 25, 3, ["Zero Dep"], "OFF-03",
     "Phone", "Afternoon", "Tamil / English", "+91 98430 11012", "gayathri.m@example.in", "Madurai", "Covered", 9000),
]

CLAIMS = [
    ("CLM-501", "POL-1001", "2025-06-12", "Own damage - rear bumper", 42000, "Settled"),
    ("CLM-502", "POL-1003", "2024-09-03", "Windshield glass", 15500, "Settled"),
    ("CLM-503", "POL-1003", "2026-03-20", "Own damage - side collision", 96000, "Settled"),
    ("CLM-504", "POL-1005", "2023-11-08", "Third party property", 35000, "Settled"),
    ("CLM-505", "POL-1009", "2025-02-14", "Flood damage - engine", 210000, "Settled"),
    ("CLM-506", "POL-1011", "2026-08-01", "Theft of accessories", 8000, "Settled"),
    ("CLM-507", "POL-1006", "2026-10-05", "Own damage - door", 28000, "Open"),
]

DEFAULT_CONFIG = {"demo_date": "2026-12-18", "window_min": 30, "window_max": 60, "auto_scheduler": False}


def reset_and_seed(actor: str = "system", dataset: str = "full") -> None:
    """dataset='core' -> the 12 design-pack policies only; 'full' -> plus ~100 generated policies with history."""
    init_schema()
    with get_conn() as conn:
        # vehicle_images is a web cache, kept across resets; inspections are demo data and are cleared
        for table in ("contact_attempts", "drafts", "ai_outputs", "tasks", "claims", "policies",
                      "users", "scheduler_runs", "audit_log", "config", "vehicle_inspections"):
            # the AI usage ledger (ai_usage) and the price table are spend records: they survive demo resets
            conn.execute(f"DELETE FROM {table}" + (" WHERE key != 'ai_pricing'" if table == "config" else ""))
        conn.executemany("INSERT INTO users VALUES (?,?,?,?,?)", USERS)
        conn.executemany(
            "INSERT INTO policies (id, customer_name, vehicle, vehicle_year, fuel, expiry_date, premium, tp_premium, idv, ncb,"
            " tenure_years, addons, officer_id, contact_pref, contact_time, language, phone, email, city, parking, annual_km)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [p[:11] + (json.dumps(p[11]),) + p[12:] for p in POLICIES],
        )
        conn.executemany("INSERT INTO claims VALUES (?,?,?,?,?,?)", CLAIMS)
        for k, v in DEFAULT_CONFIG.items():
            set_config(conn, k, v)
        extra = {}
        if dataset == "full":
            from datetime import date
            from .seed_extra import seed_extra
            extra = seed_extra(conn, date.fromisoformat(DEFAULT_CONFIG["demo_date"]))
        set_config(conn, "dataset", dataset)
        audit(conn, actor, "DEMO_DATA_SEEDED", "system",
              {"dataset": dataset, "core_policies": len(POLICIES), "extra": extra})


def ensure_seeded() -> None:
    init_schema()
    with get_conn() as conn:
        n = conn.execute("SELECT COUNT(*) FROM policies").fetchone()[0]
    if n == 0:
        reset_and_seed()
