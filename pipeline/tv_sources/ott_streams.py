# pipeline/tv_sources/ott_streams.py
from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup, Tag

from pipeline.config import AppConfig, ChannelConfig
from pipeline.http_client import AsyncHttpClient
from pipeline.models import BroadcastSighting, SourceReport
from pipeline.text_utils import (
    classify_sport,
    extract_session_tag,
    extract_team_pair,
    extract_venue_tokens,
    has_past_year,
    translate_text_it,
)

PT_TZ = ZoneInfo("Europe/Lisbon")
ES_TZ = ZoneInfo("Europe/Madrid")
GR_TZ = ZoneInfo("Europe/Athens")
CH_TZ = ZoneInfo("Europe/Zurich")
CZ_TZ = ZoneInfo("Europe/Prague")
SE_TZ = ZoneInfo("Europe/Stockholm")
AT_TZ = ZoneInfo("Europe/Vienna")
NZ_TZ = ZoneInfo("Pacific/Auckland")

_REPLAY_GUARD_RE = re.compile(
    r"(?:\(\s*[rRdDeEΜμ]\s*\)|\[\s*[rRdDeE]\s*\]|\b(?:replic[ah]e?|differita|replay|re-?run|re-?air|"
    r"as-?live|delayed|encore|highlights?|sintesi|recap|rediff\w*|en\s+diff[ée]r[ée]|wiederholung|wdh\.?|"
    r"diferido|repetici[óo]n|repeti[çc][ãa]o|compacto|resumo|resumen|magazine|studio|preview|days\s+ago|"
    r"sport\s+in\s+replay|επαν[άα]ληψη|μαγνητοσκ[όο]\w*|αρχε[ίι]ο|ντοκιμαντ[έε]ρ)\b)",
    re.I,
)

_MESI_MULTI: dict[str, int] = {
    "jan": 1, "january": 1, "enero": 1, "janeiro": 1, "gennaio": 1,
    "feb": 2, "february": 2, "febrero": 2, "fevereiro": 2, "febbraio": 2,
    "mar": 3, "march": 3, "marzo": 3, "março": 3, "marco": 3,
    "apr": 4, "april": 4, "abril": 4, "aprile": 4,
    "may": 5, "mayo": 5, "maio": 5, "maggio": 5,
    "jun": 6, "june": 6, "junio": 6, "junho": 6, "giugno": 6,
    "jul": 7, "july": 7, "julio": 7, "julho": 7, "luglio": 7,
    "aug": 8, "august": 8, "agosto": 8,
    "sep": 9, "sept": 9, "september": 9, "septiembre": 9, "setembro": 9, "settembre": 9,
    "oct": 10, "october": 10, "octubre": 10, "outubro": 10, "ottobre": 10,
    "nov": 11, "november": 11, "noviembre": 11, "novembro": 11, "novembre": 11,
    "dec": 12, "december": 12, "diciembre": 12, "dezembro": 12, "dicembre": 12,
}

_WEEKDAY_RE = re.compile(
    r"(?:segunda|ter[çc]a|quarta|quinta|sexta|s[áa]bado|domingo|"
    r"mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?|"
    r"δε[υύ]τ[εέ]ρα|τρ[ίι]τη|τετ[άα]ρτη|π[έε]μπτη|παρασκευ[ήη]|σ[άα]ββατο|κυριακ[ήη]|"
    r"deftera|triti|tetarti|pempti|paraskevi|savvato|kyriaki|"
    r"oggi|domani|hoje|amanh[ãa]|hoy|ma[ñn]ana|today|tomorrow)",
    re.I,
)

_ONLY_WEEKDAY_DATE_RE = re.compile(
    r"^(?:deftera|triti|tetarti|pempti|paraskevi|savvato|kyriaki|"
    r"lunedi|lunedì|martedi|martedì|mercoledi|mercoledì|giovedi|giovedì|venerdi|venerdì|sabato|domenica|"
    r"lunes|martes|miercoles|miércoles|jueves|viernes|sabado|sábado|domingo|"
    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday)\s+\d{1,2}(?:[/.]\d{1,2})?$",
    re.I,
)


def _row_plain(el: Tag) -> str:
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()


def _row_ch_text(el: Tag) -> str:
    parts: list[str] = []
    for node in el.descendants:
        if isinstance(node, Tag) and node.name == "img":
            alt = (node.get("alt") or node.get("title") or "").strip()
            if alt:
                parts.append(f" {alt} ")
        elif isinstance(node, str):
            parts.append(node)
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def _clean_title(text: str) -> str:
    s = re.sub(r"\(\s*\)", " ", text or "")
    if s.count(")") > s.count("("):
        s = s.replace(")", "")
    if s.count("(") > s.count(")"):
        s = s.replace("(", "")
    return re.sub(r"\s+", " ", s).strip(" -–—|•:,.()")


def _meaningful(title: str) -> bool:
    if _ONLY_WEEKDAY_DATE_RE.match((title or "").strip()):
        return False
    return len(re.sub(r"[^a-zA-Z0-9À-ÿα-ωΑ-Ωа-яА-Я]", "", title or "")) >= 4


def _make_ott_sighting(
    cfg: AppConfig,
    ch: ChannelConfig,
    dt_utc: datetime,
    sport: str,
    comp: str,
    title: str,
    source_key: str,
    raw_txt: str,
) -> BroadcastSighting:
    dt_loc = dt_utc.astimezone(cfg.display_tz)
    t_raw = _clean_title(re.sub(r"\s+", " ", title).strip())
    pair = extract_team_pair(t_raw, sport)
    t_clean = translate_text_it(t_raw)
    return BroadcastSighting(
        channel_id=ch.id,
        channel_name=ch.name,
        country=ch.country,
        tier=ch.tier,
        sport_only=ch.sport_only,
        eurosport_strict=ch.eurosport_strict,
        link=ch.link,
        start_utc=dt_utc.astimezone(timezone.utc),
        date_local=dt_loc.strftime("%Y-%m-%d"),
        time_local=dt_loc.strftime("%H:%M"),
        sport=sport,
        competition=comp or sport,
        title=t_clean,
        source_key=source_key,
        source_kind="editorial",
        raw_text=raw_txt[:280],
        xmltv_previously_shown=False,
        has_live_flag=True,
        session_tag=extract_session_tag(f"{comp} {t_raw} {t_clean} {raw_txt}", cfg.multi_session_tokens),
        pair=pair,
        venue_tokens=extract_venue_tokens(f"{comp} {t_raw} {t_clean} {raw_txt}", sport),
    )


def _match_hints(cfg: AppConfig, text_low: str, hints: list[tuple[str, str, str]]) -> list[ChannelConfig]:
    found: list[ChannelConfig] = []
    seen: set[str] = set()
    for ch_name, ch_country, pat in hints:
        if re.search(pat, text_low, re.I):
            ch = cfg.resolve_channel(ch_name, country=ch_country)
            if ch and ch.id not in seen and not cfg.is_channel_blocked(ch.name, ch.country):
                seen.add(ch.id)
                found.append(ch)
    return found


def _parse_date_line(low: str, ref_date: date) -> date | None:
    if re.search(r"\b(?:today|oggi|hoy|hoje|dnes|idag|heute|σήμερα)\b", low) and not re.search(r"\b\d{1,2}[/.]\d{1,2}\b", low):
        return ref_date
    if re.search(r"\b(?:tomorrow|domani|ma[ñn]ana|amanh[ãa]|z[íi]tra|imorgon|morgen|αύριο)\b", low) and not re.search(r"\b\d{1,2}[/.]\d{1,2}\b", low):
        return ref_date + timedelta(days=1)
    m_num = re.search(r"\b(\d{1,2})[/.](\d{1,2})[/.](202\d)\b", low)
    if m_num:
        try:
            return date(int(m_num.group(3)), int(m_num.group(2)), int(m_num.group(1)))
        except ValueError:
            pass
    if len(low) <= 44 and "final" not in low and _WEEKDAY_RE.search(low):
        ms = re.search(r"\b(\d{1,2})[/.](\d{1,2})\b", low)
        if ms:
            dy, mo = int(ms.group(1)), int(ms.group(2))
            if 1 <= dy <= 31 and 1 <= mo <= 12:
                yr = ref_date.year + (1 if ref_date.month == 12 and mo == 1 else (-1 if ref_date.month == 1 and mo == 12 else 0))
                try:
                    return date(yr, mo, dy)
                except ValueError:
                    pass
    pat_m = "|".join(_MESI_MULTI.keys())
    mt = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th|°|º)?\s+(?:de\s+)?({pat_m})(?:\s+(?:de\s+)?(202\d))?\b", low)
    if mt:
        m_n = _MESI_MULTI[mt.group(2)]
        yr = int(mt.group(3)) if mt.group(3) else (ref_date.year + (1 if ref_date.month == 12 and m_n == 1 else 0))
        try:
            return date(yr, m_n, int(mt.group(1)))
        except ValueError:
            pass
    return None


def _walk_json_events(node: Any, out: list[tuple[str, str]], depth: int = 0) -> None:
    if depth > 12:
        return
    if isinstance(node, list):
        for item in node:
            _walk_json_events(item, out, depth + 1)
    elif isinstance(node, dict):
        tit = str(node.get("title") or node.get("name") or "").strip()
        dt_s = str(
            node.get("startDate") or node.get("validFrom") or node.get("startTime")
            or node.get("broadcastDate") or node.get("date") or ""
        ).strip()
        if tit and "T" in dt_s and len(tit) >= 4:
            out.append((tit, dt_s))
        for v in node.values():
            if isinstance(v, (dict, list)):
                _walk_json_events(v, out, depth + 1)


def _extract_embedded_json_events(sp: BeautifulSoup) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for sc in sp.find_all("script"):
        st = str(sc.get("type") or "").lower()
        sid = str(sc.get("id") or "")
        if "ld+json" in st or sid in ("__NEXT_DATA__", "__NUXT_DATA__"):
            raw = sc.string or sc.get_text() or ""
            if not raw.strip():
                continue
            try:
                _walk_json_events(json.loads(raw), found)
            except Exception:
                continue
    return found


def _collect_json_sightings(
    cfg: AppConfig,
    sp: BeautifulSoup,
    ch: ChannelConfig,
    local_tz: ZoneInfo,
    source_key: str,
    seen_sig: set[tuple[str, str, str]],
    out: list[BroadcastSighting],
) -> None:
    for tit, dt_s in _extract_embedded_json_events(sp):
        if _REPLAY_GUARD_RE.search(tit) or cfg.global_block_re.search(tit) or has_past_year(tit, cfg.now_local):
            continue
        try:
            dt_utc = datetime.fromisoformat(dt_s.replace("Z", "+00:00"))
            if dt_utc.tzinfo is None:
                dt_utc = dt_utc.replace(tzinfo=local_tz)
            dt_utc = dt_utc.astimezone(timezone.utc)
        except ValueError:
            continue
        if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
            continue
        sport = classify_sport(tit, tit, ch.sport_only, cfg.sports, ch.name)
        if not sport:
            continue
        ev_t = _clean_title(tit)
        if not _meaningful(ev_t):
            continue
        k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
        if k not in seen_sig:
            seen_sig.add(k)
            out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, sport, ev_t, source_key, tit))


# ── 1. RTP Play / RTP Desporto 1-2 (Portogallo) ──────────────────────────────
_RTP_HINTS: list[tuple[str, str, str]] = [
    ("RTP Desporto 1", "Portogallo", r"rtp\s*desporto\s*1\b"),
    ("RTP Desporto 2", "Portogallo", r"rtp\s*desporto\s*2\b"),
    ("RTP 1", "Portogallo", r"\brtp\s*1\b"),
    ("RTP 2", "Portogallo", r"\brtp\s*2\b"),
    ("RTP Play", "Portogallo", r"rtp\s*play|rtp\s*desporto"),
]


async def fetch_rtp_play_pt(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    default_ch = cfg.resolve_channel("RTP Play", country="Portogallo")
    if not default_ch:
        return out, SourceReport(key="rtp_play_pt", kind="tv_source", raw_items=0, latency_ms=0)

    urls = (
        ("https://desporto.rtp.pt/", default_ch),
        ("https://www.rtp.pt/play/desporto", default_ch),
        ("https://www.rtp.pt/play/direto/rtp-desporto-1", cfg.resolve_channel("RTP Desporto 1", country="Portogallo") or default_ch),
        ("https://www.rtp.pt/play/direto/rtp-desporto-2", cfg.resolve_channel("RTP Desporto 2", country="Portogallo") or default_ch),
    )
    pages = await asyncio.gather(*(client.get_text(u, timeout=10.0, impersonate=True) for u, _ in urls), return_exceptions=True)
    ref_pt = cfg.now_local.astimezone(PT_TZ).date()
    seen_sig: set[tuple[str, str, str]] = set()
    errs = [client.last_errors[u] for u, _ in urls if u in client.last_errors]
    any_ok = any(isinstance(h, str) and len(h) >= 400 for h in pages)

    for (_u, fallback_ch), html in zip(urls, pages):
        if not isinstance(html, str) or len(html) < 400:
            continue
        sp = BeautifulSoup(html, "html.parser")
        _collect_json_sightings(cfg, sp, fallback_ch, PT_TZ, "rtp_play_pt", seen_sig, out)

        cur_date = ref_pt
        for el in sp.find_all(["h2", "h3", "h4", "li", "tr", "article", "a"]):
            if el.name in ("article", "a") and el.find(["li", "tr", "article"]):
                continue
            txt = _row_plain(el)
            if not txt or len(txt) > 300:
                continue
            d_hit = _parse_date_line(txt.lower(), ref_pt)
            if el.name in ("h2", "h3", "h4") or (d_hit and not re.search(r"\b\d{1,2}[:h]\d{2}\b", txt.lower())):
                if d_hit:
                    cur_date = d_hit
                continue
            mt = re.search(r"\b(\d{1,2})[:h](\d{2})\b", txt.lower())
            if not mt:
                continue
            hh, mm = int(mt.group(1)), int(mt.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            if _REPLAY_GUARD_RE.search(txt) or cfg.global_block_re.search(txt) or has_past_year(txt, cfg.now_local):
                continue
            row_date = d_hit or cur_date
            dt_utc = datetime(row_date.year, row_date.month, row_date.day, hh, mm, tzinfo=PT_TZ).astimezone(timezone.utc)
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            chs = _match_hints(cfg, _row_ch_text(el).lower(), _RTP_HINTS) or [fallback_ch]
            sport = classify_sport(txt, txt, True, cfg.sports, chs[0].name)
            if not sport:
                continue
            ev_t = re.sub(r"^\D*\d{1,2}[:h]\d{2}\s*", "", txt, flags=re.I)
            ev_t = re.sub(r"\b(?:rtp\s*(?:play|desporto\s*[12]?|[12])|direto|em\s+direto|ao\s+vivo)\b", "", ev_t, flags=re.I)
            ev_t = re.sub(r"\s+x\s+", " - ", ev_t)
            ev_t = _clean_title(ev_t)
            if not _meaningful(ev_t):
                continue
            for ch in chs:
                k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "rtp_play_pt", txt))

    return out, SourceReport(key="rtp_play_pt", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if (not out and errs and not any_ok) else "")


# ── 2. RTVE Play / TDP Play (Spagna) ─────────────────────────────────────────
_RTVE_HINTS: list[tuple[str, str, str]] = [
    ("Teledeporte", "Spagna", r"teledeporte|\btdp\b"),
    ("La 1", "Spagna", r"\bla\s*1(?:\s*tve)?\b"),
    ("La 2", "Spagna", r"\bla\s*2(?:\s*tve)?\b"),
    ("RTVE Play", "Spagna", r"rtve\s*play|tdp\s*play"),
]


async def fetch_rtve_play_es(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    rtve_ch = cfg.resolve_channel("RTVE Play", country="Spagna")
    if not rtve_ch:
        return out, SourceReport(key="rtve_play_es", kind="tv_source", raw_items=0, latency_ms=0)

    urls = (
        "https://www.rtve.es/play/directos/",
        "https://www.rtve.es/play/videos/directo/teledeporte/",
        "https://www.rtve.es/play/guiatv/",
    )
    pages = await asyncio.gather(*(client.get_text(u, timeout=10.0, impersonate=True) for u in urls), return_exceptions=True)
    ref_es = cfg.now_local.astimezone(ES_TZ).date()
    seen_sig: set[tuple[str, str, str]] = set()
    errs = [client.last_errors[u] for u in urls if u in client.last_errors]
    any_ok = any(isinstance(h, str) and len(h) >= 400 for h in pages)

    for url, html in zip(urls, pages):
        if not isinstance(html, str) or len(html) < 400:
            continue
        is_rtve_play_page = "directo" in url
        sp = BeautifulSoup(html, "html.parser")
        _collect_json_sightings(cfg, sp, rtve_ch, ES_TZ, "rtve_play_es", seen_sig, out)

        cur_date = ref_es
        for el in sp.find_all(["tr", "li", "article", "div", "p"]):
            if el.name == "div" and (el.find(["tr", "article", "li"]) or el.find_parent(["tr", "li", "article"])):
                continue
            if el.name == "p" and el.find_parent(["tr", "li", "article"]):
                continue
            txt = _row_plain(el)
            if not txt or len(txt) > 320:
                continue
            d_hit = _parse_date_line(txt.lower(), ref_es)
            if d_hit and not re.search(r"\b\d{1,2}:\d{2}\b", txt):
                cur_date = d_hit
                continue
            mt = re.search(r"\b(\d{1,2}):(\d{2})\b", txt)
            if not mt:
                continue
            hh, mm = int(mt.group(1)), int(mt.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            if _REPLAY_GUARD_RE.search(txt) or cfg.global_block_re.search(txt) or has_past_year(txt, cfg.now_local):
                continue
            chs = _match_hints(cfg, _row_ch_text(el).lower(), _RTVE_HINTS)
            if is_rtve_play_page and rtve_ch not in chs:
                chs.append(rtve_ch)
            if not chs:
                continue
            sport = classify_sport(txt, txt, any(c.sport_only for c in chs), cfg.sports, chs[0].name)
            if not sport:
                continue
            row_date = d_hit or cur_date
            dt_utc = datetime(row_date.year, row_date.month, row_date.day, hh, mm, tzinfo=ES_TZ).astimezone(timezone.utc)
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue

            team_els = el.select(".equipo, .team, td.local, td.visitante")
            if len(team_els) == 2:
                ev_t = f"{_row_plain(team_els[0])} - {_row_plain(team_els[1])}"
            else:
                ev_t = re.sub(r"^\D*\d{1,2}:\d{2}\s*", "", txt)
                ev_t = re.sub(r"\b(?:rtve\s*play|tdp\s*play|teledeporte|la\s*[12]\s*tve|en\s+directo|ver\s+gratis)\b", "", ev_t, flags=re.I)
            ev_t = _clean_title(ev_t)
            if not _meaningful(ev_t):
                continue
            for ch in chs:
                k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "rtve_play_es", txt))

    return out, SourceReport(key="rtve_play_es", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if (not out and errs and not any_ok) else "")


# ── 3. ERTFLIX / ERT2 ΣΠΟΡ / ERT Sports 1-4 (Grecia) ─────────────────────────
_ERT_HINTS: list[tuple[str, str, str]] = [
    ("ERT Sports 1", "Grecia", r"ert\s*sports?\s*1|ερτ\s*sports?\s*1"),
    ("ERT Sports 2", "Grecia", r"ert\s*sports?\s*2|ερτ\s*sports?\s*2"),
    ("ERT Sports 3", "Grecia", r"ert\s*sports?\s*3|ερτ\s*sports?\s*3"),
    ("ERT Sports 4", "Grecia", r"ert\s*sports?\s*4|ερτ\s*sports?\s*4"),
    ("ERT 2", "Grecia", r"ert\s*2(?:\s*spor)?|ερτ\s*2(?:\s*σπορ)?"),
    ("ERTFLIX", "Grecia", r"ertflix|ert\s*flix"),
]
_ERT_SKIP_HDR_RE = re.compile(r"^(?:ερτ\s*1|ερτ\s*3|ερτ\s*news|ert\s*cosmos|βουλ[ηή])$", re.I)


async def fetch_ertflix_gr(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    default_ch = cfg.resolve_channel("ERTFLIX", country="Grecia") or cfg.resolve_channel("ERT Sports 1", country="Grecia")
    if not default_ch:
        return out, SourceReport(key="ertflix_gr", kind="tv_source", raw_items=0, latency_ms=0)

    urls = (
        "https://www.ert.gr/tv/",
        "https://www.ert.gr/tv/program/",
    )
    pages = await asyncio.gather(*(client.get_text(u, timeout=10.0, impersonate=True) for u in urls), return_exceptions=True)
    ref_gr = cfg.now_local.astimezone(GR_TZ).date()
    seen_sig: set[tuple[str, str, str]] = set()
    errs = [client.last_errors[u] for u in urls if u in client.last_errors]
    any_ok = any(isinstance(h, str) and len(h) >= 400 for h in pages)

    for html in pages:
        if not isinstance(html, str) or len(html) < 400:
            continue
        sp = BeautifulSoup(html, "html.parser")
        _collect_json_sightings(cfg, sp, default_ch, GR_TZ, "ertflix_gr", seen_sig, out)

        cur_date = ref_gr
        cur_ch: ChannelConfig | None = None
        for el in sp.find_all(["h2", "h3", "h4", "div", "li", "tr", "article", "p"]):
            if el.name in ("div", "article") and el.find(["tr", "li", "article"]):
                continue
            if el.name in ("h3", "h4", "p") and el.find_parent(["li", "tr", "article"]):
                continue
            txt = _row_plain(el)
            if not txt or len(txt) > 340 or len(re.findall(r"\b\d{1,2}:\d{2}\b", txt)) > 2:
                continue
            if len(txt) <= 44 and not re.search(r"\b\d{1,2}:\d{2}\b", txt):
                if _ERT_SKIP_HDR_RE.match(txt.strip()):
                    cur_ch = None
                    continue
                hdr_chs = _match_hints(cfg, txt.lower(), _ERT_HINTS)
                if hdr_chs:
                    cur_ch = hdr_chs[0]
                    continue
                d_hit = _parse_date_line(txt.lower(), ref_gr)
                if d_hit:
                    cur_date = d_hit
                continue
            if "περισσότερη αθλητική δράση έρχεται σύντομα" in txt.lower():
                continue
            mt = re.search(r"\b(\d{1,2}):(\d{2})\b", txt)
            if not mt:
                continue
            hh, mm = int(mt.group(1)), int(mt.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            if "(e)" in txt.lower() or "(ε)" in txt.lower() or _REPLAY_GUARD_RE.search(txt) or cfg.global_block_re.search(txt):
                continue
            chs = _match_hints(cfg, _row_ch_text(el).lower(), _ERT_HINTS) or ([cur_ch] if cur_ch else [])
            if not chs:
                continue
            sport = classify_sport(txt, txt, any(c.sport_only for c in chs), cfg.sports, chs[0].name)
            if not sport:
                continue
            dt_utc = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=GR_TZ).astimezone(timezone.utc)
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            ev_t = _clean_title(re.sub(r"^\D*\d{1,2}:\d{2}\s*", "", txt))
            ev_t_tr = translate_text_it(ev_t)
            if not _meaningful(ev_t) or not _meaningful(ev_t_tr):
                continue
            for ch in chs:
                k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "ertflix_gr", txt))

    return out, SourceReport(key="ertflix_gr", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if (not out and errs and not any_ok) else "")


# ── 4. Generic single-channel public OTT helper (Play RSI, iVysílání, SVT Play, ORF ON) ──
async def _fetch_generic_public_ott(
    client: AsyncHttpClient,
    cfg: AppConfig,
    *,
    source_key: str,
    channel_name: str,
    country: str,
    local_tz: ZoneInfo,
    urls: tuple[str, ...],
) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    ch = cfg.resolve_channel(channel_name, country=country)
    if not ch or cfg.is_channel_blocked(ch.name, ch.country):
        return out, SourceReport(key=source_key, kind="tv_source", raw_items=0, latency_ms=0)

    pages = await asyncio.gather(*(client.get_text(u, timeout=9.0, impersonate=True) for u in urls), return_exceptions=True)
    ref_d = cfg.now_local.astimezone(local_tz).date()
    seen_sig: set[tuple[str, str, str]] = set()
    errs = [client.last_errors[u] for u in urls if u in client.last_errors]
    any_ok = any(isinstance(h, str) and len(h) >= 400 for h in pages)

    for html in pages:
        if not isinstance(html, str) or len(html) < 400:
            continue
        sp = BeautifulSoup(html, "html.parser")
        _collect_json_sightings(cfg, sp, ch, local_tz, source_key, seen_sig, out)

        cur_date = ref_d
        for el in sp.find_all(["h2", "h3", "a", "li", "article", "tr"]):
            if el.name == "article" and el.find(["a", "li"]):
                continue
            txt = _row_plain(el)
            if not txt or len(txt) > 260:
                continue
            d_hit = _parse_date_line(txt.lower(), ref_d)
            if el.name in ("h2", "h3") or (d_hit and not re.search(r"\b\d{1,2}:\d{2}\b", txt)):
                if d_hit:
                    cur_date = d_hit
                continue
            if _REPLAY_GUARD_RE.search(txt) or cfg.global_block_re.search(txt) or has_past_year(txt, cfg.now_local):
                continue
            mt = re.search(r"\b(\d{1,2}):(\d{2})\b", txt)
            if not mt:
                continue
            hh, mm = int(mt.group(1)), int(mt.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            row_date = d_hit or cur_date
            dt_utc = datetime(row_date.year, row_date.month, row_date.day, hh, mm, tzinfo=local_tz).astimezone(timezone.utc)
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            sport = classify_sport(txt, txt, True, cfg.sports, ch.name)
            if not sport:
                continue
            ev_t = re.sub(r"\b(?:oggi|domani|idag|imorgon|dnes|z[íi]tra|heute|morgen|\d{1,2}[/.]\d{1,2}[/.]202\d),?\s*\d{1,2}:\d{2}\b", "", txt, flags=re.I)
            ev_t = _clean_title(re.sub(r"^\D*\d{1,2}:\d{2}\s*", "", ev_t))
            if not _meaningful(ev_t):
                continue
            k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
            if k not in seen_sig:
                seen_sig.add(k)
                out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, sport, ev_t, source_key, txt))

    return out, SourceReport(key=source_key, kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if (not out and errs and not any_ok) else "")


# ── 5. TVNZ+ (Nuova Zelanda) ──────────────────────────────────────────────────
async def fetch_tvnz_nz(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    ch = cfg.resolve_channel("TVNZ+", country="Nuova Zelanda")
    if not ch or cfg.is_channel_blocked(ch.name, ch.country):
        return out, SourceReport(key="tvnz_nz", kind="tv_source", raw_items=0, latency_ms=0)

    urls = (
        ("https://www.tvnz.co.nz/sport/nfl", "Football Americano", "NFL"),
        ("https://www.tvnz.co.nz/sport/cricket", "Cricket", "Cricket"),
        ("https://www.tvnz.co.nz/sport/football", "Calcio", "Calcio"),
    )
    pages = await asyncio.gather(*(client.get_text(u, timeout=8.0, impersonate=True) for u, _, _ in urls), return_exceptions=True)
    ref_nz = cfg.now_local.astimezone(NZ_TZ).date()
    pat_m = "|".join(_MESI_MULTI.keys())
    seen_sig: set[tuple[str, str]] = set()
    errs = [client.last_errors[u] for u, _, _ in urls if u in client.last_errors]
    any_ok = any(isinstance(h, str) and len(h) >= 400 for h in pages)

    for (_u, sp_name, comp_name), html in zip(urls, pages):
        if not isinstance(html, str) or len(html) < 400:
            continue
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in BeautifulSoup(html, "html.parser").get_text("\n").splitlines() if ln.strip()]
        for i, ln in enumerate(lines):
            md = re.search(rf"\b(?:mon|tue|wed|thu|fri|sat|sun)\s+(\d{{1,2}})\s+({pat_m})\b", ln.lower())
            mt = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", ln.lower())
            if not md or not mt:
                continue
            full_blk = " ".join(lines[max(0, i - 2):min(len(lines), i + 2)])
            if _REPLAY_GUARD_RE.search(full_blk) or cfg.global_block_re.search(full_blk):
                continue
            m_n = _MESI_MULTI[md.group(2)]
            yr = ref_nz.year + (1 if ref_nz.month == 12 and m_n == 1 else 0)
            try:
                ev_d = date(yr, m_n, int(md.group(1)))
            except ValueError:
                continue
            hh, mm = int(mt.group(1)), int(mt.group(2) or 0)
            if mt.group(3) == "pm" and hh != 12:
                hh += 12
            elif mt.group(3) == "am" and hh == 12:
                hh = 0
            dt_utc = datetime(ev_d.year, ev_d.month, ev_d.day, hh, mm, tzinfo=NZ_TZ).astimezone(timezone.utc)
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            title = _clean_title(lines[i - 1] if i >= 1 and len(lines[i - 1]) >= 4 else ln)
            if not _meaningful(title):
                continue
            k = (dt_utc.strftime("%Y-%m-%d %H:%M"), title.lower()[:40])
            if k not in seen_sig:
                seen_sig.add(k)
                out.append(_make_ott_sighting(cfg, ch, dt_utc, sp_name, comp_name, title, "tvnz_nz", full_blk))

    return out, SourceReport(key="tvnz_nz", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if (not out and errs and not any_ok) else "")


async def fetch_all_ott_streams(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[BroadcastSighting], list[SourceReport]]:
    res = await asyncio.gather(
        fetch_rtp_play_pt(client, cfg),
        fetch_rtve_play_es(client, cfg),
        fetch_ertflix_gr(client, cfg),
        _fetch_generic_public_ott(
            client, cfg,
            source_key="rsi_play_ch", channel_name="RSI Play", country="Svizzera", local_tz=CH_TZ,
            urls=("https://www.rsi.ch/play/tv/live", "https://www.rsi.ch/play/tv", "https://www.rsi.ch/sport/"),
        ),
        _fetch_generic_public_ott(
            client, cfg,
            source_key="ct_ivysilani_cz", channel_name="ČT sport Plus (iVysílání)", country="Rep. Ceca", local_tz=CZ_TZ,
            urls=("https://www.ceskatelevize.cz/ivysilani/zive/",),
        ),
        _fetch_generic_public_ott(
            client, cfg,
            source_key="svt_play_se", channel_name="SVT Play", country="Svezia", local_tz=SE_TZ,
            urls=("https://www.svtplay.se/kategori/sport",),
        ),
        _fetch_generic_public_ott(
            client, cfg,
            source_key="orf_on_at", channel_name="ORF ON", country="Austria", local_tz=AT_TZ,
            urls=("https://on.orf.at/live",),
        ),
        fetch_tvnz_nz(client, cfg),
        return_exceptions=True,
    )
    sightings: list[BroadcastSighting] = []
    reports: list[SourceReport] = []
    for item in res:
        if isinstance(item, tuple):
            sightings.extend(item[0])
            reports.append(item[1])
    return sightings, reports
