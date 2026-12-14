"""Build docs/index.html: a single self-contained page that GitHub Pages serves."""
from __future__ import annotations

import json

TEMPLATE = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mis ofertas de trabajo</title>
<style>
  :root {
    --bg: #f6f5f1; --card: #ffffff; --ink: #1d1d1b; --muted: #6b6a66; --line: #e4e2dc;
    --accent: #2f5d50; --accent-soft: #e3ece8; --warn: #9a5b13; --new: #b3261e;
  }
  @media (prefers-color-scheme: dark) {
    :root { --bg: #161615; --card: #1f1f1d; --ink: #ecebe6; --muted: #a3a29c; --line: #34332f;
            --accent: #8cc4b2; --accent-soft: #24332e; --warn: #e2a35a; --new: #ff8a80; }
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--ink);
         font: 15px/1.5 -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
  header { max-width: 920px; margin: 0 auto; padding: 32px 20px 8px; }
  h1 { font-size: 26px; margin: 0 0 4px; letter-spacing: -0.01em; }
  .sub { color: var(--muted); margin: 0; }
  .controls { max-width: 920px; margin: 0 auto; padding: 16px 20px; display: flex; flex-wrap: wrap; gap: 8px;
              position: sticky; top: 0; background: var(--bg); z-index: 2; border-bottom: 1px solid var(--line); }
  .chip { border: 1px solid var(--line); background: var(--card); color: var(--ink); border-radius: 999px;
          padding: 6px 12px; cursor: pointer; font: inherit; font-size: 14px; }
  .chip[aria-pressed="true"] { background: var(--accent); color: var(--bg); border-color: var(--accent); }
  input[type=search], select { border: 1px solid var(--line); background: var(--card); color: var(--ink);
          border-radius: 8px; padding: 6px 10px; font: inherit; font-size: 14px; }
  input[type=search] { flex: 1 1 200px; }
  label.toggle { display: flex; align-items: center; gap: 6px; font-size: 14px; color: var(--muted); }
  main { max-width: 920px; margin: 0 auto; padding: 12px 20px 48px; }
  .count { color: var(--muted); font-size: 14px; margin: 4px 0 12px; }
  .job { background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 16px 18px;
         margin-bottom: 10px; display: grid; grid-template-columns: 1fr auto; gap: 6px 16px; }
  .job.dim { opacity: .5; }
  .title { font-size: 17px; font-weight: 600; color: var(--ink); text-decoration: none; }
  .title:hover { text-decoration: underline; }
  .meta { color: var(--muted); font-size: 14px; }
  .score { grid-row: 1 / span 2; grid-column: 2; text-align: center; min-width: 56px; }
  .score b { display: block; font-size: 22px; color: var(--accent); line-height: 1.1; }
  .score span { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .05em; }
  .tags { display: flex; flex-wrap: wrap; gap: 6px; grid-column: 1 / -1; }
  .tag { font-size: 12px; background: var(--accent-soft); color: var(--accent); padding: 2px 8px; border-radius: 6px; }
  .tag.warn { background: transparent; color: var(--warn); border: 1px solid var(--warn); }
  .tag.new { background: transparent; color: var(--new); border: 1px solid var(--new); font-weight: 600; }
  .actions { grid-column: 1 / -1; display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-top: 4px; }
  .actions select { font-size: 13px; padding: 4px 8px; }
  .src { font-size: 13px; color: var(--muted); margin-left: auto; }
  .src a { color: var(--muted); }
  footer { max-width: 920px; margin: 0 auto; padding: 0 20px 40px; color: var(--muted); font-size: 13px; }
  .empty { text-align: center; color: var(--muted); padding: 48px 0; }
</style>
</head>
<body>
<header>
  <h1>Mis ofertas de trabajo</h1>
  <p class="sub">Administración, operaciones y automatización · full-time · 100% remoto internacional, abierto a LATAM.
     Actualizado: <span id="updated"></span></p>
</header>

<div class="controls" role="toolbar">
  <button class="chip" data-mod="all" aria-pressed="true">Todas</button>
  <button class="chip" data-mod="latam" aria-pressed="false">Piden LATAM</button>
  <button class="chip" data-mod="world" aria-pressed="false">Todo el mundo</button>
  <input type="search" id="q" placeholder="Buscar título, empresa…">
  <select id="sort" aria-label="Ordenar">
    <option value="date">Más nuevas</option>
    <option value="score">Mejor puntaje</option>
  </select>
  <label class="toggle"><input type="checkbox" id="hideDone" checked> Ocultar aplicadas/descartadas</label>
</div>

<main>
  <p class="count" id="count"></p>
  <div id="list"></div>
</main>
<footer id="footer"></footer>

<script id="data" type="application/json">__DATA__</script>
<script>
const DATA = JSON.parse(document.getElementById('data').textContent);
const KEY = 'jobfinder-status-v1';
let status = {};
try { status = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) { status = {}; }
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(status)); } catch (e) {} };

let mod = 'all';
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

function ago(iso) {
  if (!iso) return 'fecha sin informar';
  const h = (Date.now() - new Date(iso).getTime()) / 36e5;
  if (h < 1) return 'hace menos de 1 h';
  if (h < 24) return `hace ${Math.floor(h)} h`;
  const d = Math.floor(h / 24);
  return d === 1 ? 'hace 1 día' : `hace ${d} días`;
}
function group(j) {
  return (j.why || []).includes('pide LATAM') ? 'latam' : 'world';
}

function render() {
  const q = $('#q').value.trim().toLowerCase();
  const hide = $('#hideDone').checked;
  let jobs = DATA.jobs.filter(j =>
    (mod === 'all' || group(j) === mod) &&
    (!q || `${j.title} ${j.company} ${j.location}`.toLowerCase().includes(q)) &&
    (!hide || !['applied', 'discarded'].includes(status[j.id])));
  const by = $('#sort').value;
  jobs.sort((a, b) => by === 'score'
    ? b.score - a.score
    : (b.published || b.first_seen || '').localeCompare(a.published || a.first_seen || ''));

  $('#count').textContent = `${jobs.length} oferta${jobs.length === 1 ? '' : 's'}`;
  $('#list').innerHTML = jobs.length ? jobs.map(j => {
    const st = status[j.id] || 'pending';
    const fresh = j.published && (Date.now() - new Date(j.published)) < 864e5;
    const where = j.location || 'Sin restricción';
    const tags = [
      fresh ? '<span class="tag new">Nueva</span>' : '',
      j.full_time === null ? '<span class="tag warn">Jornada sin informar</span>' : '',
      ...(j.why || []).slice(0, 6).map(w => `<span class="tag">${esc(w)}</span>`),
    ].join('');
    return `<article class="job ${st !== 'pending' ? 'dim' : ''}">
      <div><a class="title" href="${esc(j.url)}" target="_blank" rel="noopener">${esc(j.title)}</a></div>
      <div class="score"><b>${j.score}</b><span>puntaje</span></div>
      <div class="meta">${esc(j.company || '—')} · Remoto · ${esc(where)} · ${ago(j.published || j.first_seen)}</div>
      <div class="tags">${tags}</div>
      <div class="actions">
        <select data-id="${esc(j.id)}" aria-label="Estado">
          <option value="pending" ${st === 'pending' ? 'selected' : ''}>Pendiente</option>
          <option value="applied" ${st === 'applied' ? 'selected' : ''}>Aplicada</option>
          <option value="discarded" ${st === 'discarded' ? 'selected' : ''}>Descartada</option>
        </select>
        <span class="src">vía <a href="${esc(j.source_home)}" target="_blank" rel="noopener">${esc(j.source_name)}</a></span>
      </div>
    </article>`;
  }).join('') : '<p class="empty">No hay ofertas con estos filtros.</p>';
}

document.querySelectorAll('.chip').forEach(b => b.addEventListener('click', () => {
  mod = b.dataset.mod;
  document.querySelectorAll('.chip').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
  render();
}));
$('#q').addEventListener('input', render);
$('#sort').addEventListener('change', render);
$('#hideDone').addEventListener('change', render);
$('#list').addEventListener('change', e => {
  if (e.target.matches('select[data-id]')) { status[e.target.dataset.id] = e.target.value; save(); render(); }
});

$('#updated').textContent = new Date(DATA.updated).toLocaleString('es-AR', { dateStyle: 'medium', timeStyle: 'short' });
const st = Object.entries(DATA.sources || {}).map(([k, v]) => v.ok ? `${k}: ${v.count}` : `${k}: error`).join(' · ');
$('#footer').innerHTML = `Fuentes en la última corrida — ${esc(st)}. Los botones de cada oferta llevan al aviso original.
  El estado (aplicada/descartada) se guarda solo en este navegador.`;
render();
</script>
</body>
</html>
"""


def render_page(jobs: list[dict], updated_iso: str, source_status: dict) -> str:
    payload = {"updated": updated_iso, "sources": source_status, "jobs": jobs}
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return TEMPLATE.replace("__DATA__", data)
