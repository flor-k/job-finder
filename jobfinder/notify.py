"""Send new jobs by Telegram and/or e-mail. Each channel is used only if its secrets are set."""
from __future__ import annotations

import html
import logging
import os
import smtplib
from email.mime.text import MIMEText

import requests

log = logging.getLogger(__name__)


def _label(job: dict) -> str:
    return f"Remoto · {job.get('location') or 'Sin restricción'}"


def _telegram_chunks(jobs: list[dict], page_url: str | None) -> list[str]:
    header = f"<b>{len(jobs)} oferta(s) nueva(s)</b>"
    blocks = []
    for j in jobs:
        blocks.append(
            f"<b>{html.escape(j['title'])}</b>\n"
            f"{html.escape(j.get('company') or '—')} · {html.escape(_label(j))}\n"
            f"Puntaje {j['score']} · {html.escape(j['source_name'])}\n"
            f"<a href=\"{html.escape(j['url'], quote=True)}\">Ver oferta</a>"
        )
    footer = f"\n<a href=\"{html.escape(page_url, quote=True)}\">Abrir todas</a>" if page_url else ""
    chunks, cur = [], header
    for b in blocks:
        if len(cur) + len(b) + 2 > 3800:  # Telegram limit is 4096 chars
            chunks.append(cur)
            cur = ""
        cur += "\n\n" + b
    chunks.append(cur + footer)
    return chunks


def send_telegram(jobs: list[dict], page_url: str | None) -> bool:
    token, chat_id = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not (token and chat_id):
        return False
    for text in _telegram_chunks(jobs, page_url):
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True},
            timeout=30,
        )
        if not r.ok:
            log.error("Telegram error %s: %s", r.status_code, r.text[:300])
            return False
    log.info("Telegram: enviadas %d ofertas", len(jobs))
    return True


def _email_html(jobs: list[dict], page_url: str | None) -> str:
    rows = []
    for j in jobs:
        rows.append(
            "<tr><td style='padding:12px 0;border-bottom:1px solid #e5e5e5'>"
            f"<a href=\"{html.escape(j['url'], quote=True)}\" style='font-size:16px;font-weight:600;color:#1a56db;text-decoration:none'>"
            f"{html.escape(j['title'])}</a><br>"
            f"<span style='color:#333'>{html.escape(j.get('company') or '—')}</span> · "
            f"<span style='color:#666'>{html.escape(_label(j))}</span><br>"
            f"<span style='color:#666;font-size:13px'>Puntaje {j['score']} · vía "
            f"<a href=\"{html.escape(j['source_home'], quote=True)}\" style='color:#666'>{html.escape(j['source_name'])}</a></span>"
            "</td></tr>"
        )
    link = (f"<p><a href=\"{html.escape(page_url, quote=True)}\">Ver todas las ofertas en tu página</a></p>"
            if page_url else "")
    return (
        "<div style='font-family:Arial,sans-serif;max-width:640px'>"
        f"<h2 style='margin:0 0 8px'>{len(jobs)} oferta(s) nueva(s)</h2>"
        f"<table style='width:100%;border-collapse:collapse'>{''.join(rows)}</table>{link}</div>"
    )


def send_email(jobs: list[dict], page_url: str | None) -> bool:
    user, password = os.getenv("EMAIL_USER"), os.getenv("EMAIL_APP_PASSWORD")
    to = os.getenv("EMAIL_TO") or user
    if not (user and password):
        return False
    msg = MIMEText(_email_html(jobs, page_url), "html", "utf-8")
    msg["Subject"] = f"{len(jobs)} oferta(s) nueva(s): {jobs[0]['title'][:60]}"
    msg["From"], msg["To"] = user, to
    host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    port = int(os.getenv("SMTP_PORT", "465"))
    try:
        with smtplib.SMTP_SSL(host, port, timeout=30) as s:
            s.login(user, password)
            s.sendmail(user, [a.strip() for a in to.split(",")], msg.as_string())
    except Exception as exc:
        log.error("Email error: %s", exc)
        return False
    log.info("Email: enviadas %d ofertas a %s", len(jobs), to)
    return True


def notify(jobs: list[dict], page_url: str | None = None) -> None:
    if not jobs:
        return
    jobs = sorted(jobs, key=lambda j: -j["score"])
    sent = [send_telegram(jobs, page_url), send_email(jobs, page_url)]
    if not any(sent):
        log.warning("No hay canal de notificación configurado (Telegram o e-mail). Revisá los secrets.")
