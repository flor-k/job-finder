"""Decide whether a job fits, and how well (0-100)."""
from __future__ import annotations

from .util import contains_term


def _location_ok(job: dict, cfg: dict) -> tuple[bool, str]:
    loc = (job.get("location") or "").lower()
    if job["modality"] != "remote":
        return False, "no es 100% remoto (híbrido/presencial)"
    if job.get("scope") == "other":
        return False, "remoto restringido a otro país"
    if job.get("scope") == "argentina":
        return False, "remoto solo para Argentina (no internacional)"

    # Titles often carry the region too: "Operations Associate (LATAM)".
    latam = any(contains_term(f"{loc} {job.get('title', '')}", t) for t in cfg["latam_locations"])
    if latam:
        return True, ""
    if cfg.get("require_explicit_latam", False):
        return False, f"no menciona LATAM ({job['location'] or 'sin ubicación'})"

    # Open to anyone: empty / "remote" / "worldwide" / "anywhere".
    stripped = loc.replace("remote", "").replace("remoto", "").strip(" ,·-/()")
    if not stripped:
        return True, ""
    if any(contains_term(loc, t) for t in cfg["worldwide_locations"]):
        return True, ""
    if any(contains_term(loc, t) for t in cfg["remote_blocked_locations"]):
        return False, f"ubicación restringida ({job['location']})"
    # Any other place (a country or city not on the lists): not confirmed open to LATAM.
    return False, f"ubicación no confirmada ({job['location']})"


def evaluate(job: dict, cfg: dict) -> dict:
    """Return {"keep": bool, "score": int, "why": [..], "reject": str}."""
    title = f" {job.get('title', '').lower()} "
    desc = (job.get("description") or "").lower()

    for bad in cfg["exclude_title"]:
        if contains_term(title, bad):  # whole words: 'intern' must not hit 'International'
            return {"keep": False, "score": 0, "why": [], "reject": f"título contiene '{bad.strip()}'"}

    if job.get("full_time") is False:
        return {"keep": False, "score": 0, "why": [], "reject": f"no es full-time ({job.get('job_type')})"}
    if job.get("full_time") is None and not cfg.get("allow_unknown_job_type", True):
        return {"keep": False, "score": 0, "why": [], "reject": "jornada sin informar"}

    ok, reason = _location_ok(job, cfg)
    if not ok:
        return {"keep": False, "score": 0, "why": [], "reject": reason}

    for bad in cfg["exclude_description"]:
        if bad.lower() in desc:
            return {"keep": False, "score": 0, "why": [], "reject": f"requisito: '{bad}'"}

    # --- score ---
    why = []
    title_pts = 0
    for kw, pts in cfg["title_keywords"].items():
        if kw.lower() in title:
            title_pts = max(title_pts, int(pts))  # best single match, not a sum
            label = kw.strip()
            if not any(label in w or w in label for w in why):
                why.append(label)
    if title_pts == 0:
        return {"keep": False, "score": 0, "why": [], "reject": "título no relacionado"}

    skill_pts = 0
    for kw, pts in cfg["skill_keywords"].items():
        if kw.lower() in desc:
            skill_pts += int(pts)
            why.append(kw)
    skill_pts = min(skill_pts, 35)

    bonus = 0
    loc = (job.get("location") or "").lower()
    if any(contains_term(f"{loc} {title}", t) for t in cfg["latam_locations"]):
        bonus += 10
        why.append("pide LATAM")
    if job.get("full_time") is True:
        bonus += 5

    score = min(100, title_pts + skill_pts + bonus)
    keep = score >= int(cfg.get("min_score", 40))
    return {"keep": keep, "score": score, "why": why, "reject": "" if keep else f"puntaje bajo ({score})"}
