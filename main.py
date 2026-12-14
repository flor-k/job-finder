"""Run one search: fetch sources, filter, notify new jobs, update the page.

Usage:
  python main.py                 # normal run (what GitHub Actions does every hour)
  python main.py --dry-run       # no notifications, prints what it would send
  python main.py --explain       # also prints why each rejected job was rejected
  python main.py --fixtures tests/fixtures --dry-run   # offline run with saved samples
"""
from __future__ import annotations

import argparse
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from jobfinder.filters import evaluate
from jobfinder.notify import notify
from jobfinder.render import render_page
from jobfinder.sources import collect
from jobfinder.util import iso, to_utc

ROOT = Path(__file__).parent
DATA_DIR = ROOT / "data"
STATE_FILE = DATA_DIR / "state.json"
JOBS_FILE = DATA_DIR / "jobs.json"
PAGE_FILE = ROOT / "docs" / "index.html"

# Sources whose owners ask for gentle polling: fetch at most every N hours.
MIN_INTERVAL_HOURS = {"remotive": 6}

log = logging.getLogger("jobfinder")


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--explain", action="store_true")
    ap.add_argument("--fixtures")
    ap.add_argument("--config", default=str(ROOT / "config.yaml"))
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    first_run = not STATE_FILE.exists() and not args.fixtures
    state = load_json(STATE_FILE, {"seen": {}, "last_fetch": {}})
    stored = {j["id"]: j for j in load_json(JOBS_FILE, [])}

    # Skip sources polled too recently.
    skip = set()
    for name, hours in MIN_INTERVAL_HOURS.items():
        last = to_utc(state["last_fetch"].get(name))
        if last and now - last < timedelta(hours=hours) and not args.fixtures:
            skip.add(name)

    fetched, source_status = collect(cfg.get("sources", {}), skip=skip, fixtures_dir=args.fixtures)
    for name, st in source_status.items():
        if st.get("ok"):
            state["last_fetch"][name] = iso(now)

    new_jobs, rejected = [], {}
    max_age = timedelta(hours=float(cfg.get("max_age_hours", 3)))
    for job in fetched:
        result = evaluate(job, cfg)
        if not result["keep"]:
            key = result["reject"].split(" (")[0]  # group "ubicación restringida (X)" across places
            rejected[key] = rejected.get(key, 0) + 1
            if args.explain:
                log.info("  descartada [%s] %s — %s", result["reject"], job["title"], job["location"])
            continue
        job = {k: v for k, v in job.items() if k != "description"}  # keep the page light
        job["score"], job["why"] = result["score"], result["why"]
        is_new = job["id"] not in state["seen"]
        job["first_seen"] = state["seen"].get(job["id"], iso(now))
        state["seen"].setdefault(job["id"], iso(now))
        stored[job["id"]] = job
        published = to_utc(job.get("published"))
        fresh = published is None or now - published <= max_age
        if is_new and fresh:
            new_jobs.append(job)

    # Drop old jobs from the page and old ids from memory.
    keep_until = now - timedelta(days=int(cfg.get("keep_days", 30)))
    stored = {k: j for k, j in stored.items()
              if (to_utc(j.get("published")) or to_utc(j.get("first_seen")) or now) >= keep_until}
    forget_until = now - timedelta(days=90)
    state["seen"] = {k: v for k, v in state["seen"].items() if (to_utc(v) or now) >= forget_until}

    log.info("Encontradas: %d · aptas en página: %d · nuevas para avisar: %d",
             len(fetched), len(stored), len(new_jobs))
    if rejected:
        top = sorted(rejected.items(), key=lambda kv: -kv[1])
        log.info("Motivos de descarte más comunes: %s", "; ".join(f"{k} ({v})" for k, v in top))

    page_url = os.getenv("PAGE_URL")
    if first_run:
        log.info("Primera corrida: guardo las ofertas actuales sin avisar, para no llenarte de mensajes.")
    elif args.dry_run:
        for j in sorted(new_jobs, key=lambda j: -j["score"]):
            log.info("  [nueva %3d] %s · %s · %s", j["score"], j["title"], j["company"], j["url"])
    else:
        notify(new_jobs, page_url)

    if not any(st.get("ok") for st in source_status.values()) and not args.fixtures:
        log.error("Ninguna fuente respondió; no guardo nada en esta corrida.")
        raise SystemExit(1)

    if args.fixtures and args.dry_run:
        out_page = ROOT / "build" / "index.html"   # don't touch real data during offline tests
    else:
        DATA_DIR.mkdir(exist_ok=True)
        STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
        JOBS_FILE.write_text(json.dumps(list(stored.values()), ensure_ascii=False, indent=1), encoding="utf-8")
        out_page = PAGE_FILE
    out_page.parent.mkdir(parents=True, exist_ok=True)
    jobs_sorted = sorted(stored.values(), key=lambda j: j.get("published") or j.get("first_seen") or "", reverse=True)
    out_page.write_text(render_page(jobs_sorted, iso(now), source_status), encoding="utf-8")
    log.info("Página: %s", out_page)


if __name__ == "__main__":
    main()
