# pipeline/tv_sources/ott_streams.py
from __future__ import annotations

import asyncio
import json
import re
import time
import xml.etree.ElementTree as ET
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
AT_TZ = ZoneInfo("Europe/Vienna")
NZ_TZ = ZoneInfo("Pacific/Auckland")

_REPLAY_GUARD_RE = re.compile(
    r"(?:\(\s*[rRdDeEΜμ]\s*\)|\[\s*[rRdDeE]\s*\]|\b(?:replic[ah]e?|differita|replay|re-?run|re-?air|"
    r"as-?live|delayed|encore|highlights?|sintesi|recap|rediff\w*|en\s+diff[ée]r[ée]|wiederholung|wdh\.?|"
    r"silent\s+sports|diferido|repetici[óo]n|repeti[çc][ãa]o|compacto|resumo|resumen|magazine|magazin|studio|preview|days\s+ago|"
    r"sport\s+in\s+replay|z[áa]znam\w*|repr[íi]za|v[čc]era|souhrn|επαν[άα]ληψη|μαγνητοσκ[όο]\w*|αρχε[ίι]ο|ντοκιμαντ[έε]ρ)\b)",
    re.I,
)
_LIVE_EXPLICIT_RE = re.compile(
    r"\b(?:live|diretta|in\s+corso|on\s*now|direct|en\s+direct|direto|em\s+direto|en\s+directo|živě|zive|přímý\s+přenos|primy\s+prenos|ζωνταν[άα]|απευθε[ίι]ας)\b",
    re.I,
)
_MESI_MULTI: dict[str, int] = {
    "jan": 1, "january": 1, "janvier": 1, "enero": 1, "janeiro": 1, "gennaio": 1, "jänner": 1, "janner": 1, "januar": 1,
    "feb": 2, "february": 2, "febrero": 2, "fevereiro": 2, "febbraio": 2, "februar": 2,
    "mar": 3, "march": 3, "marzo": 3, "março": 3, "marco": 3, "märz": 3,
    "apr": 4, "april": 4, "abril": 4, "aprile": 4,
    "may": 5, "mayo": 5, "maio": 5, "maggio": 5, "maj": 5, "mai": 5,
    "jun": 6, "june": 6, "junio": 6, "junho": 6, "giugno": 6, "juni": 6,
    "jul": 7, "july": 7, "julio": 7, "julho": 7, "luglio": 7, "juli": 7,
    "aug": 8, "august": 8, "agosto": 8,
    "sep": 9, "sept": 9, "september": 9, "septiembre": 9, "setembro": 9, "settembre": 9,
    "oct": 10, "october": 10, "octubre": 10, "outubro": 10, "ottobre": 10, "okt": 10, "oktober": 10,
    "nov": 11, "november": 11, "noviembre": 11, "novembro": 11, "novembre": 11,
    "dec": 12, "december": 12, "diciembre": 12, "dezembro": 12, "dicembre": 12, "dez": 12, "dezember": 12,
}
_WEEKDAY_RE = re.compile(
    r"(?:segunda|ter[çc]a|quarta|quinta|sexta|s[áa]bado|domingo|qui|sex|sab|s[áa]b|dom|seg|ter|qua|"
    r"mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?|"
    r"δε[υύ]τ[εέ]ρα|τρ[ίι]τη|τετ[άα]ρτη|π[έε]μπτη|παρασκευ[ήη]|σ[άα]ββατο|κυριακ[ήη]|"
    r"deftera|triti|tetarti|pempti|pebti|paraskevi|savvato|kyriaki|"
    r"oggi|domani|hoje|amanh[ãa]|hoy|ma[ñn]ana|today|tomorrow|heute|morgen|σήμερα|αύριο)",
    re.I,
)
_WEEKDAY_DATE_ANYWHERE_RE = re.compile(
    r"\b(?:deftera|triti|tetarti|pempti|pebti|paraskevi|savvato|kyriaki|"
    r"δε[υύ]τ[εέ]ρα|τρ[ίι]τη|τετ[άα]ρτη|π[έε]μπτη|παρασκευ[ήη]|σ[άα]ββατο|κυριακ[ήη]|"
    r"mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?|"
    r"luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica|"
    r"mo|di|mi|do|fr|sa|so)\s*,?\s*(\d{1,2})[/.](\d{1,2})\b",
    re.I,
)
_ONLY_WEEKDAY_DATE_RE = re.compile(
    r"^(?:deftera|triti|tetarti|pempti|pebti|paraskevi|savvato|kyriaki|"
    r"δε[υύ]τ[εέ]ρα|τρ[ίι]τη|τετ[άα]ρτη|π[έε]μπτη|παρασκευ[ήη]|σ[άα]ββατο|κυριακ[ήη]|"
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
    t = (title or "").strip()
    if _ONLY_WEEKDAY_DATE_RE.match(t):
        return False
    return len(re.sub(r"[^a-zA-Z0-9À-ÿα-ωΑ-Ωа-яА-Я]", "", t)) >= 4


def _make_ott_sighting(
    cfg: AppConfig, ch: ChannelConfig, dt_utc: datetime, sport: str, comp: str,
    title: str, source_key: str, raw_txt: str, source_kind: str = "editorial", has_live_flag: bool = True,
) -> BroadcastSighting:
    dt_loc = dt_utc.astimezone(cfg.display_tz)
    t_raw = _clean_title(re.sub(r"\s+", " ", title).strip())
    pair = extract_team_pair(t_raw, sport)
    t_clean = translate_text_it(t_raw)
    return BroadcastSighting(
        channel_id=ch.id, channel_name=ch.name, country=ch.country, tier=ch.tier,
        sport_only=ch.sport_only, eurosport_strict=ch.eurosport_strict, link=ch.link,
        start_utc=dt_utc.astimezone(timezone.utc),
        date_local=dt_loc.strftime("%Y-%m-%d"), time_local=dt_loc.strftime("%H:%M"),
        sport=sport, competition=comp or sport, title=t_clean,
        source_key=source_key, source_kind=source_kind,  # type: ignore[arg-type]
        raw_text=raw_txt[:280], xmltv_previously_shown=False, has_live_flag=has_live_flag,
        session_tag=extract_session_tag(f"{comp} {t_raw} {t_clean} {raw_txt}", cfg.multi_session_tokens),
        pair=pair, venue_tokens=extract_venue_tokens(f"{comp} {t_raw} {t_clean} {raw_txt}", sport),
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


def _parse_date_line(low: str, ref_date: date, *, allow_inline: bool = False) -> date | None:
    if re.search(r"\b(?:today|oggi|hoy|hoje|dnes|heute|σήμερα)\b", low) and not re.search(r"\b\d{1,2}[/.]\d{1,2}\b", low):
        return ref_date
    if re.search(r"\b(?:tomorrow|domani|ma[ñn]ana|amanh[ãa]|z[íi]tra|morgen|αύριο)\b", low) and not re.search(r"\b\d{1,2}[/.]\d{1,2}\b", low):
        return ref_date + timedelta(days=1)
    m_num = re.search(r"\b(\d{1,2})[/.](\d{1,2})[/.](202\d)\b", low)
    if m_num:
        try:
            return date(int(m_num.group(3)), int(m_num.group(2)), int(m_num.group(1)))
        except ValueError:
            pass
    mw = _WEEKDAY_DATE_ANYWHERE_RE.search(low)
    if mw and (allow_inline or len(low) <= 48):
        dy, mo = int(mw.group(1)), int(mw.group(2))
        if 1 <= dy <= 31 and 1 <= mo <= 12:
            yr = ref_date.year + (1 if ref_date.month == 12 and mo == 1 else (-1 if ref_date.month == 1 and mo == 12 else 0))
            try:
                return date(yr, mo, dy)
            except ValueError:
                pass
    if len(low) <= 48 and "final" not in low and _WEEKDAY_RE.search(low):
        ms = re.search(r"\b(\d{1,2})[/.](\d{1,2})\b", low)
        if ms:
            dy, mo = int(ms.group(1)), int(ms.group(2))
            if 1 <= dy <= 31 and 1 <= mo <= 12:
                yr = ref_date.year + (1 if ref_date.month == 12 and mo == 1 else (-1 if ref_date.month == 1 and mo == 12 else 0))
                try:
                    return date(yr, mo, dy)
                except ValueError:
                    pass
    pat_m = "|".join(sorted(_MESI_MULTI.keys(), key=len, reverse=True))
    mt = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th|°|º|\.)?\s+(?:de\s+)?({pat_m})\.?(?:\s+(?:de\s+)?(202\d))?\b", low)
    if mt:
        m_n = _MESI_MULTI[mt.group(2)]
        yr = int(mt.group(3)) if mt.group(3) else (ref_date.year + (1 if ref_date.month == 12 and m_n == 1 else 0))
        try:
            return date(yr, m_n, int(mt.group(1)))
        except ValueError:
            pass
    return None


def _parse_iso_dt(raw: str, local_tz: ZoneInfo) -> datetime | None:
    s = (raw or "").strip()
    if not s:
        return None
    if re.fullmatch(r"\d{10,13}", s):
        try:
            return datetime.fromtimestamp(int(s) / (1000.0 if len(s) >= 13 else 1.0), tz=timezone.utc)
        except Exception:
            return None
    m_es = re.match(r"^(\d{2})-(\d{2})-(202\d)\s+(\d{2}):(\d{2})(?::(\d{2}))?$", s)
    if m_es:
        try:
            return datetime(int(m_es.group(3)), int(m_es.group(2)), int(m_es.group(1)), int(m_es.group(4)), int(m_es.group(5)), int(m_es.group(6) or 0), tzinfo=local_tz).astimezone(timezone.utc)
        except ValueError:
            return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=local_tz)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _walk_json_events(node: Any, out: list[tuple[str, str, str]], depth: int = 0) -> None:
    if depth > 14:
        return
    if isinstance(node, list):
        for item in node:
            _walk_json_events(item, out, depth + 1)
    elif isinstance(node, dict):
        tit = str(node.get("title") or node.get("name") or node.get("longTitle") or "").strip()
        dt_s = str(
            node.get("startDate") or node.get("validFrom") or node.get("startTime")
            or node.get("start") or node.get("broadcastDate") or node.get("publicationDate")
            or node.get("dateOfEmission") or node.get("date") or ""
        ).strip()
        extra = " ".join(str(node.get(k) or "") for k in ("sport", "description", "lead", "subtitle", "channel", "videoSrc", "category", "urn") if isinstance(node.get(k), (str, int))).strip()
        if tit and ("T" in dt_s or re.fullmatch(r"\d{10,13}", dt_s)) and len(tit) >= 4:
            out.append((tit, dt_s, extra))
        for v in node.values():
            if isinstance(v, (dict, list)):
                _walk_json_events(v, out, depth + 1)


def _extract_embedded_json_events(sp: BeautifulSoup) -> list[tuple[str, str, str]]:
    found: list[tuple[str, str, str]] = []
    for sc in sp.find_all("script"):
        st, sid = str(sc.get("type") or "").lower(), str(sc.get("id") or "")
        if "ld+json" in st or sid in ("__NEXT_DATA__", "__NUXT_DATA__"):
            raw = sc.string or sc.get_text() or ""
            if raw.strip():
                try:
                    _walk_json_events(json.loads(raw), found)
                except Exception:
                    continue
    return found


def _collect_json_sightings(
    cfg: AppConfig, sp: BeautifulSoup, ch: ChannelConfig, local_tz: ZoneInfo, source_key: str,
    seen_sig: set[tuple[str, str, str]], out: list[BroadcastSighting], *, require_live_word: bool = False,
) -> None:
    for tit, dt_s, extra in _extract_embedded_json_events(sp):
        if _REPLAY_GUARD_RE.search(f"{tit} {extra}") or cfg.global_block_re.search(tit) or has_past_year(tit, cfg.now_local):
            continue
        if require_live_word and not _LIVE_EXPLICIT_RE.search(f"{tit} {extra}"):
            continue
        dt_utc = _parse_iso_dt(dt_s, local_tz)
        if dt_utc is None or not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
            continue
        sport = classify_sport(tit, f"{tit} {extra}", ch.sport_only, cfg.sports, ch.name)
        if not sport:
            continue
        ev_t = _clean_title(tit)
        if not _meaningful(ev_t):
            continue
        k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
        if k not in seen_sig:
            seen_sig.add(k)
            out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, sport, ev_t, source_key, f"{tit} {extra}"))


# ── 1. RTP Play / RTP Desporto / OndeBola (Portogallo — senza Canal 11) ──────
_RTP_HINTS: list[tuple[str, str, str]] = [
    ("RTP Desporto 4", "Portogallo", r"rtp\s*desporto\s*4\b"),
    ("RTP Desporto 3", "Portogallo", r"rtp\s*desporto\s*3\b"),
    ("RTP Desporto 2", "Portogallo", r"rtp\s*desporto\s*2\b"),
    ("RTP Desporto 1", "Portogallo", r"rtp\s*desporto\s*1\b"),
    ("RTP Play", "Portogallo", r"rtp\s*play|rtp\s*desporto"),
    ("RTP 1", "Portogallo", r"\brtp\.?\s*1\b"),
    ("RTP 2", "Portogallo", r"\brtp\.?\s*2\b"),
    ("OPTO SIC", "Portogallo", r"opto|\bsic\b"),
    ("TVI Player", "Portogallo", r"tvi\s*player|\btvi\b"),
    ("LiveModeTV (YouTube)", "Portogallo", r"livemode\s*tv|live\s*mode\s*tv"),
    ("Benfica TV", "Portogallo", r"\bbtv(?:\s*1)?\b|benfica\s*tv"),
    ("DAZN App Gratis (PT)", "DAZN Free Portogallo", r"dazn\s*(?:gratis|gr[áa]tis|v[êe]\s+gr[áa]tis|free|app\s*gratis)"),
    *[(f"Sport TV {i}", "Portogallo", rf"sport\.?\s*tv\.?\s*{i}\b") for i in range(1, 8)],
    *[(f"DAZN {i} PT", "Portogallo", rf"(?:dazn|eleven(?:\s*sports)?)\s*{i}\b") for i in range(1, 7)],
]
_ONDEBOLA_TEAM_FIX: list[tuple[str, str]] = [
    (r"\bray[o0]\s*val\.?(?=\s|$)", "Rayo Vallecano"),
    (r"\batl\.?\s*madrid\b", "Atlético Madrid"),
    (r"\bman\.?\s*united\b", "Manchester Utd"),
    (r"\bman\.?\s*city\b", "Manchester City"),
    (r"\bal\s*ahli\s*jed\b", "Al-Ahli"),
]


async def fetch_rtp_play_pt(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    default_ch = cfg.resolve_channel("RTP Play", country="Portogallo")
    if not default_ch:
        return out, SourceReport(key="rtp_play_pt", kind="tv_source", raw_items=0, latency_ms=0)
    urls = (
        ("https://ondebola.com/", None),
        ("https://www.rtp.pt/play/desporto", default_ch),
        ("https://www.rtp.pt/play/direto/rtp-desporto-1", cfg.resolve_channel("RTP Desporto 1", country="Portogallo") or default_ch),
    )
    pages = await asyncio.gather(*(client.get_text(u, timeout=10.0, impersonate=True) for u, _ in urls), return_exceptions=True)
    ref_pt = cfg.now_local.astimezone(PT_TZ).date()
    seen_sig: set[tuple[str, str, str]] = set()
    errs = [client.last_errors[u] for u, _ in urls if u in client.last_errors]
    any_ok = any(isinstance(h, str) and len(h) >= 400 for h in pages)
    for (u, fallback_ch), html in zip(urls, pages):
        if not isinstance(html, str) or len(html) < 400:
            continue
        sp = BeautifulSoup(html, "html.parser")
        if fallback_ch is not None:
            _collect_json_sightings(cfg, sp, fallback_ch, PT_TZ, "rtp_play_pt", seen_sig, out)
        cur_date = ref_pt
        for el in sp.find_all(["h2", "h3", "h4", "tr", "li", "article", "a"]):
            if el.name in ("article", "a") and el.find(["li", "tr", "article"]):
                continue
            txt = _row_plain(el)
            if not txt or len(txt) > 300:
                continue
            d_hit = _parse_date_line(txt.lower(), ref_pt, allow_inline=("ondebola" in u))
            if el.name in ("h2", "h3", "h4") or (d_hit and not re.search(r"\b\d{1,2}[:h]\d{2}\b", txt.lower())):
                if d_hit:
                    cur_date = d_hit
                continue
            mt = re.search(r"\b(\d{1,2})[:h](\d{2})\b", txt.lower())
            if not mt:
                continue
            hh, mm = int(mt.group(1)), int(mt.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59) or _REPLAY_GUARD_RE.search(txt) or cfg.global_block_re.search(txt) or has_past_year(txt, cfg.now_local):
                continue
            row_date = d_hit or cur_date
            dt_utc = datetime(row_date.year, row_date.month, row_date.day, hh, mm, tzinfo=PT_TZ).astimezone(timezone.utc)
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            chs = _match_hints(cfg, _row_ch_text(el).lower(), _RTP_HINTS)
            if not chs and fallback_ch is not None:
                chs = [fallback_ch]
            if not chs:
                continue
            sport = classify_sport(txt, txt, any(c.sport_only for c in chs), cfg.sports, chs[0].name) or ("Calcio" if "ondebola" in u else None)
            if not sport:
                continue
            ev_t = re.sub(r"^.*?\b\d{1,2}[:h]\d{2}\s*(?:hoje|amanh[ãa])?\s*", "", txt, flags=re.I)
            ev_t = re.sub(r"\b(?:rtp\.?\s*(?:play|desporto\s*[1-4]?|[12])|sport\.?\s*tv\.?\s*\d+|canal\s*11|dazn\s*\d*|btv\s*1?|opto|\bsic\b|tvi(?:\s*player)?|livemodetv|direto|em\s+direto|ao\s+vivo)\b.*", "", ev_t, flags=re.I)
            ev_t = re.sub(r"\b(?:ta[çc]a\s+(?:de\s+)?portugal|liga\s+(?:ar[áa]bia\s+saudita|portugal|espanha|inglaterra|it[áa]lia|alemanha|fran[çc]a|holanda|b[ée]lgica|esc[óo]cia|campe[õo]es|europa)(?:\s*\d)?|saudi\s+pro\s+league)\b.*", "", ev_t, flags=re.I)
            ev_t = re.sub(r"\s+x\s+", " - ", ev_t)
            for pat_f, repl_f in _ONDEBOLA_TEAM_FIX:
                ev_t = re.sub(pat_f, repl_f, ev_t, flags=re.I)
            ev_t = _clean_title(ev_t)
            if not _meaningful(ev_t):
                continue
            for ch in chs:
                k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "rtp_play_pt", txt))
    return out, SourceReport(key="rtp_play_pt", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if (not out and errs and not any_ok) else "")


# ── 2. ERTFLIX / ERT 1 / ERT 2 / ERT 3 / ERT Sports 1-4 (Grecia) ─────────────
_ERT_HINTS: list[tuple[str, str, str]] = [
    ("ERT Sports 1", "Grecia", r"ert\s*sports?\s*1|ερτ\s*sports?\s*1"),
    ("ERT Sports 2", "Grecia", r"ert\s*sports?\s*2|ερτ\s*sports?\s*2"),
    ("ERT Sports 3", "Grecia", r"ert\s*sports?\s*3|ερτ\s*sports?\s*3"),
    ("ERT Sports 4", "Grecia", r"ert\s*sports?\s*4|ερτ\s*sports?\s*4"),
    ("ERT 1", "Grecia", r"ert\s*1|ερτ\s*1"),
    ("ERT 2", "Grecia", r"ert\s*2(?:\s*spor)?|ερτ\s*2(?:\s*σπορ)?"),
    ("ERT 3", "Grecia", r"ert\s*3|ερτ\s*3"),
    ("ERTFLIX", "Grecia", r"ertflix|ert\s*flix"),
]
_ERT_SKIP_HDR_RE = re.compile(r"^(?:ερτ\s*news|ert\s*news|ert\s*cosmos|βουλ[ηή])$", re.I)
_ERT_TAIL_DATE_RE = re.compile(
    r"\s*\b\d{1,2}:\d{2}\s*[-–—]\s*(?:deftera|triti|tetarti|pempti|pebti|paraskevi|savvato|kyriaki|"
    r"δε[υύ]τ[εέ]ρα|τρ[ίι]τη|τετ[άα]ρτη|π[έε]μπτη|παρασκευ[ήη]|σ[άα]ββατο|κυριακ[ήη])\s+\d{1,2}[/.]\d{1,2}\s*$",
    re.I,
)


async def fetch_ertflix_gr(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    default_ch = cfg.resolve_channel("ERTFLIX", country="Grecia") or cfg.resolve_channel("ERT Sports 1", country="Grecia")
    if not default_ch:
        return out, SourceReport(key="ertflix_gr", kind="tv_source", raw_items=0, latency_ms=0)
    urls = ("https://www.ert.gr/tv/", "https://www.ert.gr/tv/program/")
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
        cur_date, cur_ch = ref_gr, None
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
            if not mt or "(e)" in txt.lower() or "(ε)" in txt.lower() or _REPLAY_GUARD_RE.search(txt) or cfg.global_block_re.search(txt):
                continue
            hh, mm = int(mt.group(1)), int(mt.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            chs = _match_hints(cfg, _row_ch_text(el).lower(), _ERT_HINTS) or ([cur_ch] if cur_ch else [])
            if not chs:
                continue
            sport = classify_sport(txt, txt, any(c.sport_only for c in chs), cfg.sports, chs[0].name)
            if not sport:
                continue
            row_date = _parse_date_line(txt.lower(), ref_gr, allow_inline=True) or cur_date
            dt_utc = datetime(row_date.year, row_date.month, row_date.day, hh, mm, tzinfo=GR_TZ).astimezone(timezone.utc)
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            ev_t = _ERT_TAIL_DATE_RE.sub("", txt)
            ev_t = re.sub(r"^\D{0,10}\b\d{1,2}:\d{2}\s*[-–—]?\s*", "", ev_t)
            ev_t = re.sub(r"\b(?:ερτ\s*[123](?:\s*σπορ)?|ert\s*[123](?:\s*spor)?)\b", "", ev_t, flags=re.I)
            ev_t = _clean_title(ev_t)
            if not _meaningful(ev_t) or not _meaningful(translate_text_it(ev_t)):
                continue
            has_live = bool(_LIVE_EXPLICIT_RE.search(txt))
            for ch in chs:
                k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "ertflix_gr", txt, has_live_flag=has_live))
    return out, SourceReport(key="ertflix_gr", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if (not out and errs and not any_ok) else "")


# ── 3. ČT sport / ČT1 / ČT2 (API ufficiale pubblica Česká Televize!) ─────────
async def fetch_ct_ivysilani_cz(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    seen_sig: set[tuple[str, str, str]] = set()
    ct_targets = (
        ("ct4", cfg.resolve_channel("ČT sport", country="Rep. Ceca") or cfg.resolve_channel("ČT sport Plus (iVysílání)", country="Rep. Ceca")),
        ("ct1", cfg.resolve_channel("ČT1", country="Rep. Ceca")),
        ("ct2", cfg.resolve_channel("ČT2", country="Rep. Ceca")),
    )
    days_ahead = int(cfg.defaults.get("fetch_days_ahead", 3))
    ref_cz = cfg.now_local.astimezone(CZ_TZ).date()
    calls = [
        (f"https://www.ceskatelevize.cz/services-old/programme/xml/schedule.php?user=test&date={(ref_cz + timedelta(days=d)).strftime('%d.%m.%Y')}&channel={code}&json=1", ref_cz + timedelta(days=d), ch)
        for code, ch in ct_targets if ch and not cfg.is_channel_blocked(ch.name, ch.country)
        for d in range(days_ahead)
    ]
    bodies = await asyncio.gather(*(client.get_text(u, timeout=9.0, impersonate=True) for u, _, _ in calls), return_exceptions=True)
    errs: list[str] = []
    any_ok = False
    for (u, day_d, ch), body in zip(calls, bodies):
        if not isinstance(body, str) or len(body) < 60:
            if u in client.last_errors:
                errs.append(client.last_errors[u])
            continue
        items: list[tuple[str, str, str]] = []
        stripped = body.lstrip()
        if stripped.startswith(("{", "[")):
            try:
                data = json.loads(body)
                any_ok = True
                porady = data.get("porad") if isinstance(data, dict) else data
                for p in (porady if isinstance(porady, list) else ([porady] if isinstance(porady, dict) else [])):
                    if not isinstance(p, dict):
                        continue
                    naz = p.get("nazvy") if isinstance(p.get("nazvy"), dict) else {}
                    t_main = str(naz.get("nazev") or p.get("nazev") or "").strip()
                    t_sub = str(naz.get("cast") or p.get("nazev_cast") or "").strip()
                    cas = str(p.get("cas") or "").strip()
                    desc = f"{p.get('zanr') or ''} {p.get('popis') or ''}".strip()
                    items.append((f"{t_main}: {t_sub}" if t_sub else t_main, cas, desc))
            except Exception:
                pass
        elif "<porad" in stripped:
            try:
                root = ET.fromstring(body.encode("utf-8", errors="ignore"))
                any_ok = True
                for p in root.findall(".//porad"):
                    t_main = (p.findtext("nazvy/nazev") or p.findtext("nazev") or "").strip()
                    t_sub = (p.findtext("nazvy/cast") or p.findtext("nazev_cast") or "").strip()
                    cas = (p.findtext("cas") or "").strip()
                    desc = f"{p.findtext('zanr') or ''} {p.findtext('popis') or ''}".strip()
                    items.append((f"{t_main}: {t_sub}" if t_sub else t_main, cas, desc))
            except Exception:
                pass
        for title, cas, desc in items:
            if not title or not cas or _REPLAY_GUARD_RE.search(f"{title} {desc}") or cfg.global_block_re.search(title) or has_past_year(title, cfg.now_local):
                continue
            mt = re.match(r"^(\d{1,2}):(\d{2})", cas)
            if not mt:
                continue
            hh, mm = int(mt.group(1)), int(mt.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            dt_utc = datetime(day_d.year, day_d.month, day_d.day, hh, mm, tzinfo=CZ_TZ).astimezone(timezone.utc)
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            sport = classify_sport(title, f"{title} {desc}", ch.sport_only, cfg.sports, ch.name)
            if not sport:
                continue
            has_live = bool(_LIVE_EXPLICIT_RE.search(f"{title} {desc}"))
            ev_t = _clean_title(title)
            if not _meaningful(ev_t):
                continue
            k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
            if k not in seen_sig:
                seen_sig.add(k)
                out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "ct_ivysilani_cz", f"{title} {desc}", source_kind="api_trusted", has_live_flag=has_live))
    return out, SourceReport(key="ct_ivysilani_cz", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if (not out and errs and not any_ok) else "")


# ── 4. RSI Play / SRG SSR (opzionale: report solo se trova extra live) ───────
async def fetch_rsi_play_ch(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport | None]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    rsi_play = cfg.resolve_channel("RSI Play", country="Svizzera")
    if not rsi_play:
        return out, None
    srf_2 = cfg.resolve_channel("SRF 2", country="Svizzera")
    rts_2 = cfg.resolve_channel("RTS 2", country="Svizzera")
    targets: list[tuple[str, ChannelConfig]] = [
        ("https://event.api.swisstxt.ch/v1/events/rsi/live", rsi_play),
        ("https://event.api.swisstxt.ch/v1/events/rsi/upcoming", rsi_play),
    ]
    if srf_2:
        targets.append(("https://event.api.swisstxt.ch/v1/events/srf/live", srf_2))
    if rts_2:
        targets.append(("https://event.api.swisstxt.ch/v1/events/rts/live", rts_2))
    res = await asyncio.gather(*(client.get_text(u, timeout=7.0, headers={"Accept": "application/json"}) for u, _ in targets), return_exceptions=True)
    seen_sig: set[tuple[str, str, str]] = set()
    for (_u, ch), body in zip(targets, res):
        if not isinstance(body, str) or not body.strip().startswith(("[", "{")):
            continue
        try:
            data = json.loads(body)
        except Exception:
            continue
        items = data if isinstance(data, list) else (data.get("events") or data.get("items") or [])
        for ev in (items if isinstance(items, list) else []):
            if not isinstance(ev, dict):
                continue
            tit = str(ev.get("title") or ev.get("eventTitle") or "").strip()
            cat = str(ev.get("sport") or ev.get("category") or "").strip()
            dt_s = str(ev.get("startDate") or ev.get("startTime") or "").strip()
            if not tit or not dt_s or _REPLAY_GUARD_RE.search(tit) or cfg.global_block_re.search(tit):
                continue
            dt_utc = _parse_iso_dt(dt_s, CH_TZ)
            if dt_utc is None or not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            sport = classify_sport(f"{cat} {tit}", f"{cat} {tit}", True, cfg.sports, ch.name)
            if not sport:
                continue
            ev_t = _clean_title(tit)
            if _meaningful(ev_t):
                k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, cat or sport, ev_t, "rsi_play_ch", f"{cat} {tit}", source_kind="api_trusted"))
    if not out:
        return out, None
    return out, SourceReport(key="rsi_play_ch", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


# ── 5. RTVE Play (opzionale: report solo se trova extra live) ────────────────
async def fetch_rtve_play_es(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport | None]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    rtve_ch = cfg.resolve_channel("RTVE Play", country="Spagna")
    if not rtve_ch:
        return out, None
    body = await client.get_text("https://api.rtve.es/api/directos.json?size=40", timeout=8.0)
    seen_sig: set[tuple[str, str, str]] = set()
    if isinstance(body, str) and body.strip().startswith("{"):
        try:
            for it in (json.loads(body).get("page", {}).get("items") or []):
                if not isinstance(it, dict):
                    continue
                tit = str(it.get("longTitle") or it.get("title") or it.get("name") or "").strip()
                dt_s = str(it.get("startDate") or it.get("dateOfEmission") or it.get("emissionDate") or "").strip()
                if not tit or _REPLAY_GUARD_RE.search(tit) or cfg.global_block_re.search(tit):
                    continue
                dt_utc = _parse_iso_dt(dt_s, ES_TZ)
                if dt_utc is None or not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                    continue
                sport = classify_sport(tit, tit, True, cfg.sports, rtve_ch.name)
                if not sport:
                    continue
                ev_t = _clean_title(tit)
                if _meaningful(ev_t):
                    k = (rtve_ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                    if k not in seen_sig:
                        seen_sig.add(k)
                        out.append(_make_ott_sighting(cfg, rtve_ch, dt_utc, sport, sport, ev_t, "rtve_play_es", tit, source_kind="api_trusted"))
        except Exception:
            pass
    if not out:
        return out, None
    return out, SourceReport(key="rtve_play_es", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


# ── 6. TVNZ+ (Nuova Zelanda) ──────────────────────────────────────────────────
async def fetch_tvnz_nz(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    ch = cfg.resolve_channel("TVNZ+", country="Nuova Zelanda")
    if not ch or cfg.is_channel_blocked(ch.name, ch.country):
        return out, SourceReport(key="tvnz_nz", kind="tv_source", raw_items=0, latency_ms=0)
    urls = (("https://www.tvnz.co.nz/sport/nfl", "Football Americano", "NFL"), ("https://www.tvnz.co.nz/sport/cricket", "Cricket", "Cricket"), ("https://www.tvnz.co.nz/sport/football", "Calcio", "Calcio"))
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
            try:
                ev_d = date(ref_nz.year + (1 if ref_nz.month == 12 and m_n == 1 else 0), m_n, int(md.group(1)))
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


async def fetch_all_ott_streams(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], list[SourceReport]]:
    res = await asyncio.gather(
        fetch_rtp_play_pt(client, cfg), fetch_rtve_play_es(client, cfg), fetch_ertflix_gr(client, cfg),
        fetch_rsi_play_ch(client, cfg), fetch_ct_ivysilani_cz(client, cfg), fetch_tvnz_nz(client, cfg),
        return_exceptions=True,
    )
    sightings: list[BroadcastSighting] = []
    reports: list[SourceReport] = []
    for item in res:
        if isinstance(item, tuple):
            sightings.extend(item[0])
            if item[1] is not None:
                reports.append(item[1])
    return sightings, reports
