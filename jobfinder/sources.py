"""Job sources.

Each source has two parts:
  * fetch_*  -> downloads the raw payloads (one or more JSON/XML responses)
  * parse_*  -> turns ONE raw payload into a list of normalized jobs

Keeping them apart lets the tests run the parsers on saved samples, offline.

A normalized job is a dict with these keys:
  id, source, source_name, source_home, title, company, url, published (ISO UTC or None),
  location, modality ("remote" | "hybrid" | "onsite"), scope ("international" | "argentina"),
  job_type, full_time (True / False / None = unknown), description (plain text)
"""
from __future__ import annotations

import json
import logging
import xml.etree.ElementTree as ET

import requests

from .util import fix_mojibake, iso, strip_html, to_utc

log = logging.getLogger(__name__)

USER_AGENT = "job-finder/1.0 (personal job alerts; github.com/flor-k)"
TIMEOUT = 30


def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json, application/xml, */*"})
    return s


def _full_time_from_text(text: str | None) -> bool | None:
    if not text:
        return None
    t = text.lower().replace("-", " ").replace("_", " ")
    if "full time" in t or "fulltime" in t or "tiempo completo" in t or "jornada completa" in t:
        return True
    if any(k in t for k in ("part time", "contract", "freelance", "internship", "temporary", "medio tiempo", "pasant")):
        return False
    return None


def _job(**kw) -> dict:
    base = {
        "id": "", "source": "", "source_name": "", "source_home": "", "title": "", "company": "",
        "url": "", "published": None, "location": "", "modality": "remote", "scope": "international",
        "job_type": "", "full_time": None, "description": "",
    }
    base.update(kw)
    base["title"] = fix_mojibake(strip_html(base["title"]))
    base["company"] = fix_mojibake(strip_html(base["company"]))
    base["description"] = fix_mojibake(strip_html(base["description"]))[:6000]
    return base


# --------------------------------------------------------------------------- Get on Board
# https://www.getonbrd.com/api/v0  — LATAM job board, includes hybrid / on-site roles.
GETONBOARD_MODALITY = {1: "Full time", 2: "Part time", 3: "Freelance", 4: "Internship"}
_GOB_REMOTE = {"fully_remote": "remote", "remote_local": "remote", "hybrid": "hybrid", "no_remote": "onsite"}


def fetch_getonboard(session, cfg) -> list:
    payloads = []
    for q in cfg.get("queries", []):
        r = session.get(
            "https://www.getonbrd.com/api/v0/search/jobs",
            params={"query": q, "per_page": 50, "page": 1, "expand": '["company","modality"]'},
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        payloads.append(r.json())
    return payloads


def parse_getonboard(payload) -> list[dict]:
    jobs = []
    for item in payload.get("data", []):
        a = item.get("attributes", {})
        countries = [c for c in (a.get("countries") or []) if c]
        remote_mod = a.get("remote_modality") or ("fully_remote" if a.get("remote") else "no_remote")
        modality = _GOB_REMOTE.get(remote_mod, "remote")

        # Fully remote with no country list, or explicitly open to LATAM -> international.
        if remote_mod == "fully_remote" and (not countries or len(countries) > 1):
            scope = "international"
        else:
            scope = "argentina" if "Argentina" in countries else "other"

        # Company / modality may come expanded ({"data": {"attributes": {...}}}) or as ids only.
        comp = (a.get("company") or {}).get("data") or {}
        company = (comp.get("attributes") or {}).get("name", "")
        mod = (a.get("modality") or {}).get("data") or {}
        job_type = (mod.get("attributes") or {}).get("name") or GETONBOARD_MODALITY.get(mod.get("id"), "")

        location_bits = []
        if countries:
            location_bits.append(", ".join(countries))
        if a.get("remote_zone"):
            location_bits.append(str(a["remote_zone"]))
        if modality != "remote":
            location_bits.append({"hybrid": "Híbrido", "onsite": "Presencial"}[modality])

        description = " ".join(
            str(a.get(k) or "") for k in ("description_headline", "description", "functions", "desirable")
        )
        jobs.append(_job(
            id=f"getonboard:{item.get('id')}",
            source="getonboard", source_name="Get on Board", source_home="https://www.getonbrd.com",
            title=a.get("title", ""), company=company,
            url=(item.get("links") or {}).get("public_url", ""),
            published=iso(to_utc(a.get("published_at"))),
            location=" · ".join(location_bits), modality=modality, scope=scope,
            job_type=job_type, full_time=_full_time_from_text(job_type),
            description=description,
        ))
    return jobs


# --------------------------------------------------------------------------- Remote OK
# https://remoteok.com/api — terms: credit Remote OK and link back to the job URL.
def fetch_remoteok(session, cfg) -> list:
    r = session.get("https://remoteok.com/api", timeout=TIMEOUT)
    r.raise_for_status()
    return [r.json()]


def parse_remoteok(payload) -> list[dict]:
    jobs = []
    for item in payload:
        if not isinstance(item, dict) or "position" not in item:
            continue  # first element is the legal notice
        tags = " ".join(item.get("tags") or [])
        jobs.append(_job(
            id=f"remoteok:{item.get('id')}",
            source="remoteok", source_name="Remote OK", source_home="https://remoteok.com",
            title=item.get("position", ""), company=item.get("company", ""),
            url=item.get("url") or item.get("apply_url", ""),
            published=iso(to_utc(item.get("epoch") or item.get("date"))),
            location=item.get("location", ""), job_type=tags,
            full_time=_full_time_from_text(tags), description=item.get("description", ""),
        ))
    return jobs


# --------------------------------------------------------------------------- We Work Remotely
def fetch_weworkremotely(session, cfg) -> list:
    payloads = []
    for feed in cfg.get("feeds", ["remote-jobs"]):
        try:
            r = session.get(f"https://weworkremotely.com/{feed}.rss", timeout=TIMEOUT)
            r.raise_for_status()
            payloads.append(r.text)
        except requests.RequestException as exc:
            log.warning("weworkremotely: feed %s falló (%s)", feed, exc)
    if not payloads:
        raise RuntimeError("ningún feed de We Work Remotely respondió")
    return payloads


def parse_weworkremotely(payload: str) -> list[dict]:
    root = ET.fromstring(payload.encode("utf-8") if isinstance(payload, str) else payload)
    jobs = []
    for it in root.iter("item"):
        def g(tag):
            el = it.find(tag)
            return (el.text or "").strip() if el is not None and el.text else ""
        raw_title = g("title")
        company, _, title = raw_title.partition(": ")
        if not title:
            company, title = "", raw_title
        job_type = g("type")
        link = g("guid") or g("link")
        jobs.append(_job(
            id=f"wwr:{link}",
            source="weworkremotely", source_name="We Work Remotely", source_home="https://weworkremotely.com",
            title=title, company=company, url=g("link") or link,
            published=iso(to_utc(g("pubDate"))),
            location=", ".join(x for x in (g("region"), g("country"), g("state")) if x),
            job_type=job_type, full_time=_full_time_from_text(job_type),
            description=g("description"),
        ))
    return jobs


# --------------------------------------------------------------------------- Himalayas
def fetch_himalayas(session, cfg) -> list:
    """Search endpoint: only jobs open to Argentina (worldwide included), full-time, newest first."""
    payloads = []
    for q in cfg.get("queries", []):
        for page in range(1, int(cfg.get("pages_per_query", 2)) + 1):
            try:
                r = session.get(
                    "https://himalayas.app/jobs/api/search",
                    params={"q": q, "country": "AR", "employment_type": "Full Time", "sort": "recent", "page": page},
                    timeout=TIMEOUT,
                )
                r.raise_for_status()
                data = r.json()
            except (requests.RequestException, ValueError) as exc:
                log.warning("himalayas: búsqueda '%s' falló (%s)", q, exc)
                break
            payloads.append(data)
            if not (data.get("jobs") or data.get("data")):
                break
    if not payloads:
        raise RuntimeError("ninguna búsqueda de Himalayas respondió")
    return payloads


def parse_himalayas(payload) -> list[dict]:
    jobs = []
    for item in payload.get("jobs") or payload.get("data") or []:
        restr = item.get("locationRestrictions") or []
        names = []
        for r in restr:
            names.append(r.get("name", "") if isinstance(r, dict) else str(r))
        job_type = item.get("employmentType", "") or ""
        jobs.append(_job(
            id=f"himalayas:{item.get('guid') or item.get('applicationLink')}",
            source="himalayas", source_name="Himalayas", source_home="https://himalayas.app",
            title=item.get("title", ""), company=item.get("companyName", ""),
            url=item.get("applicationLink") or item.get("guid", ""),
            published=iso(to_utc(item.get("pubDate"))),
            location=", ".join(n for n in names if n) or "Worldwide",
            job_type=job_type, full_time=_full_time_from_text(job_type),
            description=item.get("description") or item.get("excerpt", ""),
        ))
    return jobs


# --------------------------------------------------------------------------- Jobicy
# Terms: credit Jobicy and link apply buttons to the original job URL.
def fetch_jobicy(session, cfg) -> list:
    payloads = []
    for geo in cfg.get("geos", ["latam"]):
        for tag in cfg.get("tags") or [None]:
            params = {"count": 100, "geo": geo}
            if tag:
                params["tag"] = tag
            try:
                r = session.get("https://jobicy.com/api/v2/remote-jobs", params=params, timeout=TIMEOUT)
                r.raise_for_status()
                payloads.append(r.json())
            except (requests.RequestException, ValueError) as exc:
                log.warning("jobicy: %s falló (%s)", params, exc)
    if not payloads:
        raise RuntimeError("ninguna búsqueda de Jobicy respondió")
    return payloads


def parse_jobicy(payload) -> list[dict]:
    jobs = []
    for item in payload.get("jobs", []):
        jt = item.get("jobType") or []
        job_type = ", ".join(jt) if isinstance(jt, list) else str(jt)
        jobs.append(_job(
            id=f"jobicy:{item.get('id')}",
            source="jobicy", source_name="Jobicy", source_home="https://jobicy.com",
            title=item.get("jobTitle", ""), company=item.get("companyName", ""),
            url=item.get("url", ""), published=iso(to_utc(item.get("pubDate"))),
            location=item.get("jobGeo", ""), job_type=job_type,
            full_time=_full_time_from_text(job_type),
            description=item.get("jobDescription") or item.get("jobExcerpt", ""),
        ))
    return jobs


# --------------------------------------------------------------------------- Remotive
# Remotive asks clients not to poll too often: config sets min_interval_hours.
def fetch_remotive(session, cfg) -> list:
    payloads = []
    for term in cfg.get("searches") or [None]:
        params = {"search": term} if term else {}
        r = session.get("https://remotive.com/api/remote-jobs", params=params, timeout=TIMEOUT)
        r.raise_for_status()
        payloads.append(r.json())
    return payloads


def parse_remotive(payload) -> list[dict]:
    jobs = []
    for item in payload.get("jobs", []):
        job_type = item.get("job_type", "") or ""
        jobs.append(_job(
            id=f"remotive:{item.get('id')}",
            source="remotive", source_name="Remotive", source_home="https://remotive.com",
            title=item.get("title", ""), company=item.get("company_name", ""),
            url=item.get("url", ""), published=iso(to_utc(item.get("publication_date"))),
            location=item.get("candidate_required_location", ""), job_type=job_type,
            full_time=_full_time_from_text(job_type), description=item.get("description", ""),
        ))
    return jobs


SOURCES = {
    "getonboard": (fetch_getonboard, parse_getonboard, "json"),
    "remoteok": (fetch_remoteok, parse_remoteok, "json"),
    "weworkremotely": (fetch_weworkremotely, parse_weworkremotely, "xml"),
    "himalayas": (fetch_himalayas, parse_himalayas, "json"),
    "jobicy": (fetch_jobicy, parse_jobicy, "json"),
    "remotive": (fetch_remotive, parse_remotive, "json"),
}


def collect(source_cfgs: dict, skip: set[str] = frozenset(), fixtures_dir: str | None = None) -> tuple[list[dict], dict]:
    """Fetch and parse every enabled source. Returns (jobs, status_per_source)."""
    session = _session()
    jobs, status = [], {}
    for name, (fetch, parse, kind) in SOURCES.items():
        cfg = source_cfgs.get(name, {}) or {}
        if not cfg.get("enabled", True) or name in skip:
            continue
        try:
            if fixtures_dir:
                path = f"{fixtures_dir}/{name}.{kind}"
                try:
                    with open(path, encoding="utf-8") as f:
                        raw = f.read()
                except FileNotFoundError:
                    continue
                payloads = [json.loads(raw) if kind == "json" else raw]
            else:
                payloads = fetch(session, cfg)
            found = [j for p in payloads for j in parse(p)]
            jobs.extend(found)
            status[name] = {"ok": True, "count": len(found)}
            log.info("%-15s %4d ofertas", name, len(found))
        except Exception as exc:  # one broken source must not stop the rest
            status[name] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}
            log.warning("%-15s ERROR %s", name, exc)
    # De-duplicate by id (Get on Board queries overlap).
    unique = {}
    for j in jobs:
        unique.setdefault(j["id"], j)
    return list(unique.values()), status
