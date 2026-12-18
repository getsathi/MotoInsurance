"""Reference photos of each vehicle model, fetched once from Wikipedia / Wikimedia Commons and cached in SQLite.

Only the model name (e.g. "Hyundai Creta") is sent to Wikipedia - never customer data. Each image is stored with
its source page, author and licence so the UI can show the attribution that Commons licences require.
"""
from __future__ import annotations

import html
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from .db import get_conn, now_iso, row

UA = "MOTO-renewal-workbench/0.1 (hackathon prototype; local demo)"
WIKI_API = "https://en.wikipedia.org/w/api.php"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
THUMB_WIDTH = 500  # Wikimedia only serves standard thumbnail widths (e.g. 250, 330, 500, 960)

# Short names used in the portfolio -> Wikipedia article titles
TITLES = {
    "VW Taigun": "Volkswagen Taigun", "VW Virtus": "Volkswagen Virtus",
    "Maruti Alto K10": "Maruti Suzuki Alto", "Maruti Baleno": "Maruti Suzuki Baleno",
    "Maruti Brezza": "Maruti Suzuki Brezza", "Maruti Dzire": "Maruti Suzuki Dzire",
    "Maruti Ertiga": "Suzuki Ertiga", "Maruti Swift": "Suzuki Swift",
    "Mahindra Scorpio-N": "Mahindra Scorpio N", "Toyota Hyryder": "Toyota Urban Cruiser Hyryder",
    "Toyota Innova Crysta": "Toyota Innova", "Toyota Glanza": "Toyota Glanza",
    "Tata Nexon EV": "Tata Nexon", "Tata Tiago EV": "Tata Tiago", "MG Hector": "MG Hector",
    "Hyundai i20": "Hyundai i20", "Renault Kwid": "Renault Kwid", "Kia Sonet": "Kia Sonet",
}

_lock = threading.Lock()


def _open(url: str, timeout: int = 20):
    """GET with Wikimedia etiquette: identify ourselves and back off when asked (HTTP 429 + Retry-After)."""
    for attempt in range(4):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout)
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 3:
                raise
            time.sleep(min(int(e.headers.get("Retry-After") or 10), 60) + 1)
    raise RuntimeError("unreachable")


def _get_json(url: str, params: dict) -> dict:
    with _open(url + "?" + urllib.parse.urlencode(params), timeout=15) as r:
        return json.load(r)


def _page_image(title: str) -> dict | None:
    d = _get_json(WIKI_API, {"action": "query", "format": "json", "prop": "pageimages|info", "inprop": "url",
                             "piprop": "thumbnail|name", "pithumbsize": THUMB_WIDTH, "redirects": 1, "titles": title})
    for p in d.get("query", {}).get("pages", {}).values():
        if p.get("thumbnail") and p.get("pageimage"):
            return {"title": p["title"], "page_url": p.get("fullurl"), "file": p["pageimage"],
                    "thumb": p["thumbnail"]["source"]}
    return None


def _search_title(model: str) -> str | None:
    d = _get_json(WIKI_API, {"action": "query", "format": "json", "list": "search", "srlimit": 1,
                             "srsearch": f"{model} car"})
    hits = d.get("query", {}).get("search", [])
    return hits[0]["title"] if hits else None


def _strip(s: str | None) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def _licence(file_name: str) -> dict:
    try:
        d = _get_json(COMMONS_API, {"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "extmetadata",
                                    "titles": "File:" + file_name})
        for p in d.get("query", {}).get("pages", {}).values():
            meta = (p.get("imageinfo") or [{}])[0].get("extmetadata", {})
            return {"author": _strip(meta.get("Artist", {}).get("value"))[:120] or "Wikimedia Commons contributor",
                    "licence": _strip(meta.get("LicenseShortName", {}).get("value")) or "see file page",
                    "file_url": "https://commons.wikimedia.org/wiki/File:" + urllib.parse.quote(file_name)}
    except Exception:  # licence lookup is best-effort; the image still links to its file page
        pass
    return {"author": "Wikimedia Commons contributor", "licence": "see file page",
            "file_url": "https://commons.wikimedia.org/wiki/File:" + urllib.parse.quote(file_name)}


def fetch(model: str) -> dict[str, Any]:
    """Download the model's lead image from Wikipedia and store it. Returns the stored metadata."""
    title = TITLES.get(model, model)
    info = _page_image(title)
    if not info:
        alt = _search_title(model)
        info = _page_image(alt) if alt else None
    with get_conn() as conn:
        if not info:
            conn.execute("INSERT OR REPLACE INTO vehicle_images (model, status, fetched_at) VALUES (?, 'missing', ?)",
                         (model, now_iso()))
            return {"model": model, "status": "missing"}
        with _open(info["thumb"]) as r:
            data, mime = r.read(), r.headers.get_content_type()
        lic = _licence(info["file"])
        conn.execute(
            "INSERT OR REPLACE INTO vehicle_images (model, status, mime, data, source_title, source_page, file_url,"
            " author, licence, fetched_at) VALUES (?, 'ok', ?, ?, ?, ?, ?, ?, ?, ?)",
            (model, mime, data, info["title"], info["page_url"], lic["file_url"], lic["author"], lic["licence"], now_iso()))
    return {"model": model, "status": "ok", "bytes": len(data), "source_title": info["title"], **lic}


def get(model: str, allow_fetch: bool = True) -> dict | None:
    """Stored image row for a model; fetches from the web on first use."""
    with get_conn() as conn:
        r = row(conn, "SELECT * FROM vehicle_images WHERE model=?", (model,))
    if r or not allow_fetch:
        return r if r and r["status"] == "ok" else None
    with _lock:  # one download at a time; another request may have stored it meanwhile
        with get_conn() as conn:
            r = row(conn, "SELECT * FROM vehicle_images WHERE model=?", (model,))
        if not r:
            try:
                fetch(model)
            except Exception:
                return None  # offline / blocked: the UI falls back to a drawn silhouette
            with get_conn() as conn:
                r = row(conn, "SELECT * FROM vehicle_images WHERE model=?", (model,))
    return r if r and r["status"] == "ok" else None


def meta(r: dict | None) -> dict | None:
    if not r:
        return None
    return {k: r[k] for k in ("model", "source_title", "source_page", "file_url", "author", "licence", "fetched_at")}


# ---------------------------------------------------------------- background bulk download (admin "prefetch")
progress: dict[str, Any] = {"running": False, "done": 0, "total": 0, "failed": [], "current": None, "finished_at": None}


def prefetch_all(models: list[str], on_finish=None) -> bool:
    if progress["running"]:
        return False
    progress.update(running=True, done=0, total=len(models), failed=[], current=None, finished_at=None)

    def work():
        for m in models:
            progress["current"] = m
            try:
                with _lock:
                    if fetch(m)["status"] != "ok":
                        progress["failed"].append(m)
            except Exception as e:  # keep going; the UI shows a drawn silhouette for any gaps
                progress["failed"].append(f"{m} ({type(e).__name__})")
            progress["done"] += 1
            time.sleep(1.5)  # stay well inside Wikimedia's anonymous rate limit
        progress.update(running=False, current=None, finished_at=now_iso())
        if on_finish:
            on_finish(dict(progress))

    threading.Thread(target=work, daemon=True).start()
    return True
