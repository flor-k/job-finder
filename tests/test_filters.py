"""Offline tests: python -m pytest -q"""
import json
from pathlib import Path

import yaml

from jobfinder import sources
from jobfinder.filters import evaluate
from jobfinder.util import contains_term, to_utc

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
CFG = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))


def load(name, kind="json"):
    raw = (FIX / f"{name}.{kind}").read_text(encoding="utf-8")
    return json.loads(raw) if kind == "json" else raw


def by_title(jobs):
    return {j["title"]: evaluate(j, CFG) for j in jobs}


def test_remoteok_rules():
    r = by_title(sources.parse_remoteok(load("remoteok")))
    assert r["Administrative Assistant"]["keep"] and "pide LATAM" in r["Administrative Assistant"]["why"]
    assert "ubicación" in r["Operations Specialist"]["reject"]          # US Only
    assert "senior" in r["Senior Operations Manager"]["reject"]
    assert "developer" in r["Frontend Developer"]["reject"]
    assert "5+ years" in r["Business Operations Analyst"]["reject"]
    assert r["International Operations Coordinator"]["keep"]            # 'intern' is a whole word only
    ea = r["Executive Assistant (LATAM)"]
    assert ea["keep"] and "pide LATAM" in ea["why"]                     # region read from the title
    assert "sr" in r["Sr. Operations Analyst"]["reject"]
    assert "system" in r["Systems Administrator"]["reject"]
    assert "full-time" in r["Billing Specialist"]["reject"]             # part time
    # 'uk' must not match 'Ukraine'; Ukraine is simply not confirmed as open to Argentina
    assert "no confirmada" in r["Admin & Operations Coordinator"]["reject"]


def test_getonboard_rules():
    jobs = sources.parse_getonboard(load("getonboard"))
    r = by_title(jobs)
    assert "100% remoto" in r["Analista Administrativo Contable"]["reject"]   # hybrid CABA
    assert not r["Administrativo/a de Remuneraciones"]["keep"]               # on-site Chile
    assert r["Analista de Procesos y Automatización"]["keep"]                # fully remote, no country limit
    assert "full-time" in r["Asistente de Operaciones"]["reject"]            # modality 2 = part time
    assert "solo para Argentina" in r["Coordinador de Operaciones"]["reject"]  # remote, Argentina only
    assert r["Operations Analyst LATAM"]["keep"]                             # remote, several LATAM countries
    company = {j["title"]: j["company"] for j in jobs}
    assert company["Analista Administrativo Contable"] == "Fintech AR"


def test_other_sources_parse_and_filter():
    wwr = by_title(sources.parse_weworkremotely(load("weworkremotely", "xml")))
    assert wwr["Operations & Process Improvement Associate"]["keep"]
    assert not wwr["General Counsel"]["keep"]
    him = by_title(sources.parse_himalayas(load("himalayas")))
    assert him["Finance & Admin Associate"]["keep"]
    assert not him["Office Manager"]["keep"]                             # United States
    assert by_title(sources.parse_jobicy(load("jobicy")))["Back Office Specialist"]["keep"]
    assert by_title(sources.parse_remotive(load("remotive")))["Revenue Operations Specialist"]["keep"]


def test_helpers():
    assert contains_term("UK only", "uk") and not contains_term("Ukraine", "uk")
    assert to_utc("Wed, 09 Dec 2026 15:54:32 +0000").hour == 15
    assert to_utc("2026-12-10 08:00:00").day == 10
    assert to_utc(1797259710000).year == 2026
