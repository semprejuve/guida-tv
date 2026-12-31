# pipeline/tv_sources/ott_streams.py
from __future__ import annotations

import asyncio
import html as html_lib
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote_plus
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
    r"silent\s+sports|diferido|repetici[óo]n|repeti[çc][ãa]o|compacto|resumo|resumen|magazine|magazin|studio|preview|days\s+ago|"
    r"sport\s+in\s+replay|z[áa]znam\w*|v[čc]era|επαν[άα]ληψη|μαγνητοσκ[όο]\w*|αρχε[ίι]ο|ντοκιμαντ[έε]ρ)\b)",
    re.I,
)
_LIVE_EXPLICIT_RE = re.compile(
    r"\b(?:live|diretta|in\s+corso|on\s*now|direct|en\s+direct|direto|em\s+direto|en\s+directo|živě|zive|ζωνταν[άα]|απευθε[ίι]ας)\b",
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
    r"tors?|fre|l[öo]r|s[öo]n|m[åa]n|tis|ons|"
    r"δε[υύ]τ[εέ]ρα|τρ[ίι]τη|τετ[άα]ρτη|π[έε]μπτη|παρασκευ[ήη]|σ[άα]ββατο|κυριακ[ήη]|"
    r"deftera|triti|tetarti|pempti|paraskevi|savvato|kyriaki|"
    r"oggi|domani|hoje|amanh[ãa]|hoy|ma[ñn]ana|today|tomorrow|idag|imorgon|heute|morgen|σήμερα|αύριο)",
    re.I,
)
_WEEKDAY_DATE_ANYWHERE_RE = re.compile(
    r"\b(?:deftera|triti|tetarti|pempti|paraskevi|savvato|kyriaki|"
    r"δε[υύ]τ[εέ]ρα|τρ[ίι]τη|τετ[άα]ρτη|π[έε]μπτη|παρασκευ[ήη]|σ[άα]ββατο|κυριακ[ήη]|"
    r"mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?|"
    r"luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica|"
    r"mo|di|mi|do|fr|sa|so)\s*,?\s*(\d{1,2})[/.](\d{1,2})\b",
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
    source_kind: str = "editorial",
    has_live_flag: bool = True,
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
        source_kind=source_kind,  # type: ignore[arg-type]
        raw_text=raw_txt[:280],
        xmltv_previously_shown=False,
        has_live_flag=has_live_flag,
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


def _parse_date_line(low: str, ref_date: date, *, allow_inline: bool = False) -> date | None:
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
            ts = int(s) / (1000.0 if len(s) >= 13 else 1.0)
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        except Exception:
            return None
    m_es = re.match(r"^(\d{2})-(\d{2})-(202\d)\s+(\d{2}):(\d{2})(?::(\d{2}))?$", s)
    if m_es:
        try:
            return datetime(
                int(m_es.group(3)), int(m_es.group(2)), int(m_es.group(1)),
                int(m_es.group(4)), int(m_es.group(5)), int(m_es.group(6) or 0),
                tzinfo=local_tz,
            ).astimezone(timezone.utc)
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
        extra = " ".join(
            str(node.get(k) or "") for k in ("sport", "description", "lead", "subtitle", "channel", "videoSrc", "category", "urn")
            if isinstance(node.get(k), (str, int))
        ).strip()
        if tit and ("T" in dt_s or re.fullmatch(r"\d{10,13}", dt_s)) and len(tit) >= 4:
            out.append((tit, dt_s, extra))
        for v in node.values():
            if isinstance(v, (dict, list)):
                _walk_json_events(v, out, depth + 1)


def _extract_embedded_json_events(sp: BeautifulSoup) -> list[tuple[str, str, str]]:
    found: list[tuple[str, str, str]] = []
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
    *,
    require_live_word: bool = False,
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


# ── 1. RSI Play / SRF zwei / RTS 2 (Svizzera: Swisstxt + SRG IL 2.0 + SRF Sport tabella) ─
async def fetch_rsi_play_ch(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    rsi_play = cfg.resolve_channel("RSI Play", country="Svizzera")
    rsi_la2 = cfg.resolve_channel("RSI La 2", country="Svizzera") or rsi_play
    srf_2 = cfg.resolve_channel("SRF 2", country="Svizzera")
    rts_2 = cfg.resolve_channel("RTS 2", country="Svizzera")
    if not rsi_play or cfg.is_channel_blocked(rsi_play.name, rsi_play.country):
        return out, SourceReport(key="rsi_play_ch", kind="tv_source", raw_items=0, latency_ms=0)

    seen_sig: set[tuple[str, str, str]] = set()
    errs: list[str] = []
    any_ok = False
    json_hdrs = {"Accept": "application/json"}

    # A) API Swisstxt per tutte e 3 le reti SRG SSR (live / upcoming / scheduled)
    api_targets: list[tuple[str, ChannelConfig, ChannelConfig]] = [
        ("https://event.api.swisstxt.ch/v1/events/rsi/live", rsi_play, rsi_la2 or rsi_play),
        ("https://event.api.swisstxt.ch/v1/events/rsi/upcoming", rsi_play, rsi_la2 or rsi_play),
        ("https://event.api.swisstxt.ch/v1/events/rsi/scheduled", rsi_play, rsi_la2 or rsi_play),
    ]
    if srf_2:
        api_targets.extend([
            ("https://event.api.swisstxt.ch/v1/events/srf/live", srf_2, srf_2),
            ("https://event.api.swisstxt.ch/v1/events/srf/upcoming", srf_2, srf_2),
        ])
    if rts_2:
        api_targets.extend([
            ("https://event.api.swisstxt.ch/v1/events/rts/live", rts_2, rts_2),
            ("https://event.api.swisstxt.ch/v1/events/rts/upcoming", rts_2, rts_2),
        ])

    # B) API pubblica SRG SSR Integration Layer 2.0 (livestreams attivi/programmati)
    il_targets: list[tuple[str, ChannelConfig]] = [
        ("https://il.srgssr.ch/integrationlayer/2.0/rsi/mediaList/video/livestreams.json?vector=portalplay", rsi_play),
    ]
    if srf_2:
        il_targets.append(("https://il.srgssr.ch/integrationlayer/2.0/srf/mediaList/video/livestreams.json?vector=portalplay", srf_2))
    if rts_2:
        il_targets.append(("https://il.srgssr.ch/integrationlayer/2.0/rts/mediaList/video/livestreams.json?vector=portalplay", rts_2))

    api_res, il_res = await asyncio.gather(
        asyncio.gather(*(client.get_text(u, timeout=7.0, headers=json_hdrs) for u, _, _ in api_targets), return_exceptions=True),
        asyncio.gather(*(client.get_text(u, timeout=7.0, headers=json_hdrs) for u, _ in il_targets), return_exceptions=True),
    )

    for (url, web_ch, tv_ch), body in zip(api_targets, api_res):
        if not isinstance(body, str) or not body.strip().startswith(("[", "{")):
            if url in client.last_errors:
                errs.append(client.last_errors[url])
            continue
        try:
            data = json.loads(body)
        except Exception:
            continue
        any_ok = True
        items = data if isinstance(data, list) else (data.get("events") or data.get("items") or [])
        for ev in (items if isinstance(items, list) else []):
            if not isinstance(ev, dict):
                continue
            tit = str(ev.get("title") or ev.get("eventTitle") or ev.get("description") or "").strip()
            cat = str(ev.get("sport") or ev.get("category") or ev.get("discipline") or "").strip()
            dt_s = str(ev.get("startDate") or ev.get("startTime") or ev.get("from") or "").strip()
            if not tit or not dt_s or _REPLAY_GUARD_RE.search(tit) or cfg.global_block_re.search(tit):
                continue
            dt_utc = _parse_iso_dt(dt_s, CH_TZ)
            if dt_utc is None or not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            vsrc = str(ev.get("videoSrc") or ev.get("channel") or ev.get("streamId") or "").lower()
            is_tv = bool(re.search(r"(?:la\s*2|rsila2|rsi_la2|srf\s*2|srfzwei|rts\s*2|rtsdeux)", vsrc))
            sport = classify_sport(f"{cat} {tit}", f"{cat} {tit}", True, cfg.sports, web_ch.name)
            if not sport:
                continue
            ev_t = _clean_title(tit)
            if not _meaningful(ev_t):
                continue
            emit_chs = (tv_ch, web_ch) if is_tv and tv_ch.id != web_ch.id else (web_ch,)
            for ch in emit_chs:
                k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, cat or sport, ev_t, "rsi_play_ch", f"{cat} {tit} {vsrc}", source_kind="api_trusted"))

    for (url, ch), body in zip(il_targets, il_res):
        if not isinstance(body, str) or not body.strip().startswith("{"):
            continue
        try:
            data = json.loads(body)
        except Exception:
            continue
        any_ok = True
        for ev in (data.get("mediaList") or []):
            if not isinstance(ev, dict):
                continue
            tit = str(ev.get("title") or "").strip()
            dt_s = str(ev.get("date") or ev.get("validFrom") or "").strip()
            if not tit or not dt_s or re.search(r"^(?:rsi|srf|rts)\s*(?:la\s*)?[12]$", tit, re.I):
                continue
            if _REPLAY_GUARD_RE.search(tit) or cfg.global_block_re.search(tit):
                continue
            dt_utc = _parse_iso_dt(dt_s, CH_TZ)
            if dt_utc is None or not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            sport = classify_sport(tit, f"{tit} {ev.get('description') or ''}", True, cfg.sports, ch.name)
            if not sport:
                continue
            ev_t = _clean_title(tit)
            if not _meaningful(ev_t):
                continue
            k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
            if k not in seen_sig:
                seen_sig.add(k)
                out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "rsi_play_ch", tit, source_kind="api_trusted"))

    # C) Fallback editoriale SSR: tabelle live pubblicate da srf.ch/sport ("Das SRF-Liveprogramm")
    #    (molti grandi eventi su SRF zwei / Stream vanno in simulcast anche su RSI Play / RSI La 2)
    rss_q = quote_plus('site:srf.ch/sport ("Liveprogramm" OR "im Livestream") when:10d')
    gn_rss = await client.get_text(f"https://news.google.com/rss/search?q={rss_q}&hl=de&gl=CH&ceid=CH:de", timeout=8.0)
    if gn_rss and "<item>" in gn_rss:
        try:
            root = ET.fromstring(gn_rss.encode("utf-8", errors="ignore"))
            art_links = [(it.findtext("link") or "").strip() for it in root.findall("./channel/item")[:3]]
            art_pages = await asyncio.gather(*(client.get_text(u, timeout=8.0, impersonate=True) for u in art_links if u), return_exceptions=True)
            ref_ch = cfg.now_local.astimezone(CH_TZ).date()
            for html in art_pages:
                if not isinstance(html, str) or len(html) < 500:
                    continue
                any_ok = True
                sp = BeautifulSoup(html, "html.parser")
                cur_d = ref_ch
                for tr in sp.find_all("tr"):
                    txt = _row_plain(tr)
                    if not txt or len(txt) > 320:
                        continue
                    d_hit = _parse_date_line(txt.lower(), ref_ch, allow_inline=True)
                    if d_hit:
                        cur_d = d_hit
                    if _REPLAY_GUARD_RE.search(txt) or cfg.global_block_re.search(txt):
                        continue
                    mt = re.search(r"\b(\d{1,2}):(\d{2})\b", txt)
                    if not mt:
                        continue
                    hh, mm = int(mt.group(1)), int(mt.group(2))
                    if not (0 <= hh <= 23 and 0 <= mm <= 59):
                        continue
                    dt_utc = datetime(cur_d.year, cur_d.month, cur_d.day, hh, mm, tzinfo=CH_TZ).astimezone(timezone.utc)
                    if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                        continue
                    sport = classify_sport(txt, txt, True, cfg.sports, (srf_2 or rsi_play).name)
                    if not sport:
                        continue
                    ev_t = _clean_title(re.sub(r"\b(?:srf\s*(?:zwei|1|2|info)|stream|rsi\s*la\s*2|rts\s*2|\d{1,2}:\d{2}|\d{1,2}\.\d{1,2}\.?)\b", "", txt, flags=re.I))
                    if not _meaningful(ev_t):
                        continue
                    chs = [x for x in (srf_2, rsi_play if "stream" in txt.lower() else None) if x]
                    if not chs:
                        chs = [rsi_play]
                    for ch in chs:
                        k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                        if k not in seen_sig:
                            seen_sig.add(k)
                            out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "rsi_play_ch", txt))
        except Exception:
            pass

    return out, SourceReport(
        key="rsi_play_ch",
        kind="tv_source",
        raw_items=len(out),
        latency_ms=int((time.monotonic() - t0) * 1000),
        error=errs[0] if (not out and errs and not any_ok) else "",
    )


# ── 2. RTP Play / RTP Desporto / OndeBola (Portogallo) ───────────────────────
_RTP_HINTS: list[tuple[str, str, str]] = [
    ("RTP Desporto 1", "Portogallo", r"rtp\s*desporto\s*1\b"),
    ("RTP Desporto 2", "Portogallo", r"rtp\s*desporto\s*2\b"),
    ("RTP Play", "Portogallo", r"rtp\s*play|rtp\s*desporto"),
    ("RTP 1", "Portogallo", r"\brtp\.?\s*1\b"),
    ("RTP 2", "Portogallo", r"\brtp\.?\s*2\b"),
    ("Canal 11", "Portogallo", r"canal\s*11\b"),
    ("LiveModeTV (YouTube)", "Portogallo", r"livemode\s*tv|live\s*mode\s*tv"),
    ("Benfica TV", "Portogallo", r"\bbtv(?:\s*1)?\b|benfica\s*tv"),
    ("DAZN App Gratis (PT)", "DAZN Free Portogallo", r"dazn\s*(?:gratis|gr[áa]tis|v[êe]\s+gr[áa]tis|free|app\s*gratis)"),
    *[(f"Sport TV {i}", "Portogallo", rf"sport\.?\s*tv\.?\s*{i}\b") for i in range(1, 8)],
    *[(f"DAZN {i} PT", "Portogallo", rf"(?:dazn|eleven(?:\s*sports)?)\s*{i}\b") for i in range(1, 7)],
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
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            if _REPLAY_GUARD_RE.search(txt) or cfg.global_block_re.search(txt) or has_past_year(txt, cfg.now_local):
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
            is_ondebola_soccer = "ondebola" in u
            sport = classify_sport(txt, txt, any(c.sport_only for c in chs), cfg.sports, chs[0].name) or ("Calcio" if is_ondebola_soccer else None)
            if not sport:
                continue
            ev_t = re.sub(r"^\D*\d{1,2}[:h]\d{2}\s*(?:hoje|amanh[ãa])?\s*", "", txt, flags=re.I)
            ev_t = re.sub(r"\b(?:rtp\.?\s*(?:play|desporto\s*[12]?|[12])|sport\.?\s*tv\.?\s*\d+|canal\s*11|dazn\s*\d*|btv\s*1?|livemodetv|direto|em\s+direto|ao\s+vivo)\b.*", "", ev_t, flags=re.I)
            ev_t = re.sub(r"\b(?:ta[çc]a\s+portugal|liga\s+ar[áa]bia\s+saudita|liga\s+portugal|liga\s+espanha|liga\s+fran[çc]a)\b.*", "", ev_t, flags=re.I)
            ev_t = _clean_title(re.sub(r"\s+x\s+", " - ", ev_t))
            if not _meaningful(ev_t):
                continue
            for ch in chs:
                k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "rtp_play_pt", txt))

    return out, SourceReport(key="rtp_play_pt", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if (not out and errs and not any_ok) else "")


# ── 3. RTVE Play / Teledeporte (API ufficiale + futbolenlatv.es/canal/...) ────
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

    seen_sig: set[tuple[str, str, str]] = set()
    errs: list[str] = []
    any_ok = False

    # A) API pubblica api.rtve.es (/directos.json + per medio ahora/proximos)
    medios_txt, direct_txt = await asyncio.gather(
        client.get_text("https://api.rtve.es/api/medios.json?size=60", timeout=8.0),
        client.get_text("https://api.rtve.es/api/directos.json?size=40", timeout=8.0),
    )

    def _consume_rtve_json(body: str | None, fallback_ch: ChannelConfig) -> None:
        nonlocal any_ok
        if not body or not body.strip().startswith("{"):
            return
        try:
            j = json.loads(body)
        except Exception:
            return
        any_ok = True
        for it in (j.get("page", {}).get("items") or []):
            if not isinstance(it, dict):
                continue
            tit = str(it.get("longTitle") or it.get("title") or it.get("name") or "").strip()
            dt_s = str(
                it.get("startDate") or it.get("dateOfEmission") or it.get("publicationDate")
                or it.get("emissionDate") or it.get("pubDate") or ""
            ).strip()
            if not tit or _REPLAY_GUARD_RE.search(tit) or cfg.global_block_re.search(tit):
                continue
            dt_utc = _parse_iso_dt(dt_s, ES_TZ)
            if dt_utc is None or not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            sport = classify_sport(tit, tit, True, cfg.sports, fallback_ch.name)
            if not sport:
                continue
            ev_t = _clean_title(tit)
            if not _meaningful(ev_t):
                continue
            for ch in ((fallback_ch, rtve_ch) if fallback_ch.id != rtve_ch.id else (rtve_ch,)):
                k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "rtve_play_es", tit, source_kind="api_trusted"))

    _consume_rtve_json(direct_txt, rtve_ch)

    target_ids: list[tuple[str, ChannelConfig]] = []
    if medios_txt and medios_txt.strip().startswith("{"):
        try:
            mdata = json.loads(medios_txt)
            any_ok = True
            for it in (mdata.get("page", {}).get("items") or []):
                mid = str(it.get("id") or "").strip()
                mname = str(it.get("name") or it.get("title") or it.get("uid") or "").lower()
                if not mid:
                    continue
                if "teledeporte" in mname or "tdp" in mname:
                    target_ids.append((mid, cfg.resolve_channel("Teledeporte", country="Spagna") or rtve_ch))
                elif "play" in mname or "deporte" in mname:
                    target_ids.append((mid, rtve_ch))
                elif mname in ("la 1", "la1", "la 2", "la2"):
                    ch_l = cfg.resolve_channel("La 1" if "1" in mname else "La 2", country="Spagna")
                    if ch_l:
                        target_ids.append((mid, ch_l))
        except Exception:
            pass

    if target_ids:
        ep_calls: list[tuple[str, ChannelConfig]] = []
        for mid, ch in target_ids[:8]:
            ep_calls.append((f"https://api.rtve.es/api/medios/{mid}/directos/en-vivo/ahora.json", ch))
            ep_calls.append((f"https://api.rtve.es/api/medios/{mid}/directos/en-vivo/proximos.json", ch))
            ep_calls.append((f"https://api.rtve.es/api/medios/{mid}/directos/todos/proximos.json", ch))
        ep_res = await asyncio.gather(*(client.get_text(u, timeout=7.0) for u, _ in ep_calls), return_exceptions=True)
        for (_u, fallback_ch), body in zip(ep_calls, ep_res):
            if isinstance(body, str):
                _consume_rtve_json(body, fallback_ch)

    # B) Fallback solido su futbolenlatv.es/canal/rtve-play e /teledeporte (28 + 17 dirette verificate!)
    urls = (
        "https://www.futbolenlatv.es/canal/rtve-play",
        "https://www.futbolenlatv.es/canal/teledeporte",
        "https://www.rtve.es/play/directos/",
    )
    pages = await asyncio.gather(*(client.get_text(u, timeout=9.0, impersonate=True) for u in urls), return_exceptions=True)
    ref_es = cfg.now_local.astimezone(ES_TZ).date()
    errs.extend(client.last_errors[u] for u in urls if u in client.last_errors)
    if any(isinstance(h, str) and len(h) >= 400 for h in pages):
        any_ok = True
    for url, html in zip(urls, pages):
        if not isinstance(html, str) or len(html) < 400:
            continue
        sp = BeautifulSoup(html, "html.parser")
        _collect_json_sightings(cfg, sp, rtve_ch, ES_TZ, "rtve_play_es", seen_sig, out)
        cur_date = ref_es
        for el in sp.find_all(["tr", "li", "article", "p"]):
            if el.name == "p" and el.find_parent(["tr", "li", "article"]):
                continue
            txt = _row_plain(el)
            if not txt or len(txt) > 320:
                continue
            d_hit = _parse_date_line(txt.lower(), ref_es, allow_inline=True)
            if d_hit and not re.search(r"\b\d{1,2}:\d{2}\b", txt):
                cur_date = d_hit
                continue
            mt = re.search(r"\b(\d{1,2}):(\d{2})\b", txt)
            if not mt or _REPLAY_GUARD_RE.search(txt) or cfg.global_block_re.search(txt):
                continue
            hh, mm = int(mt.group(1)), int(mt.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            chs = _match_hints(cfg, _row_ch_text(el).lower(), _RTVE_HINTS)
            if "rtve-play" in url and rtve_ch not in chs:
                chs.append(rtve_ch)
            if "teledeporte" in url:
                tdp_ch = cfg.resolve_channel("Teledeporte", country="Spagna")
                if tdp_ch and tdp_ch not in chs:
                    chs.append(tdp_ch)
            if not chs:
                continue
            sport = classify_sport(txt, txt, any(c.sport_only for c in chs), cfg.sports, chs[0].name)
            if not sport:
                continue
            row_date = d_hit or cur_date
            dt_utc = datetime(row_date.year, row_date.month, row_date.day, hh, mm, tzinfo=ES_TZ).astimezone(timezone.utc)
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            ev_t = _clean_title(re.sub(r"\b(?:rtve\s*play|tdp\s*play|teledeporte|la\s*[12]\s*tve|en\s+directo|ver\s+gratis)\b", "", re.sub(r"^\D*\d{1,2}:\d{2}\s*", "", txt), flags=re.I))
            if not _meaningful(ev_t):
                continue
            for ch in chs:
                k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "rtve_play_es", txt))

    return out, SourceReport(key="rtve_play_es", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if (not out and errs and not any_ok) else "")


# ── 4. ERTFLIX / ERT2 ΣΠΟΡ / ERT Sports 1-4 (Grecia) ─────────────────────────
_ERT_HINTS: list[tuple[str, str, str]] = [
    ("ERT Sports 1", "Grecia", r"ert\s*sports?\s*1|ερτ\s*sports?\s*1"),
    ("ERT Sports 2", "Grecia", r"ert\s*sports?\s*2|ερτ\s*sports?\s*2"),
    ("ERT Sports 3", "Grecia", r"ert\s*sports?\s*3|ερτ\s*sports?\s*3"),
    ("ERT Sports 4", "Grecia", r"ert\s*sports?\s*4|ερτ\s*sports?\s*4"),
    ("ERT 2", "Grecia", r"ert\s*2(?:\s*spor)?|ερτ\s*2(?:\s*σπορ)?"),
    ("ERTFLIX", "Grecia", r"ertflix|ert\s*flix"),
]
_ERT_SKIP_HDR_RE = re.compile(r"^(?:ερτ\s*1|ερτ\s*3|ερτ\s*news|ert\s*cosmos|βουλ[ηή])$", re.I)
_ERT_TAIL_DATE_RE = re.compile(
    r"\s*\b\d{1,2}:\d{2}\s*[-–—]\s*(?:deftera|triti|tetarti|pempti|paraskevi|savvato|kyriaki|"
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
            row_date = _parse_date_line(txt.lower(), ref_gr, allow_inline=True) or cur_date
            dt_utc = datetime(row_date.year, row_date.month, row_date.day, hh, mm, tzinfo=GR_TZ).astimezone(timezone.utc)
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            ev_t = _ERT_TAIL_DATE_RE.sub("", re.sub(r"^\D*\d{1,2}:\d{2}\s*", "", txt))
            ev_t = _clean_title(ev_t)
            ev_t_tr = translate_text_it(ev_t)
            if not _meaningful(ev_t) or not _meaningful(ev_t_tr):
                continue
            has_live = bool(_LIVE_EXPLICIT_RE.search(txt))
            for ch in chs:
                k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "ertflix_gr", txt, has_live_flag=has_live))

    return out, SourceReport(key="ertflix_gr", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if (not out and errs and not any_ok) else "")


# ── 5. ORF ON / ORF SPORT + (Austria: API v4.3 + tvheute.at SSR!) ────────────
async def fetch_orf_on_at(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    orf_on = cfg.resolve_channel("ORF ON", country="Austria")
    orf_sp = cfg.resolve_channel("ORF SPORT +", country="Austria") or orf_on
    orf_1 = cfg.resolve_channel("ORF 1", country="Austria") or orf_on
    if not orf_on or cfg.is_channel_blocked(orf_on.name, orf_on.country):
        return out, SourceReport(key="orf_on_at", kind="tv_source", raw_items=0, latency_ms=0)

    seen_sig: set[tuple[str, str, str]] = set()
    api_urls = (
        "https://api-tvthek.orf.at/api/v4.3/public/livestreams",
        "https://api-tvthek.orf.at/api/v4.3/public/collection/13870213",
    )
    tvheute_urls = (
        ("https://tvheute.at/tv-programm/orf-sport-plus", orf_sp),
        ("https://tvheute.at/tv-programm/orf1", orf_1),
    )
    api_res, th_res = await asyncio.gather(
        asyncio.gather(*(client.get_text(u, timeout=7.0, headers={"Accept": "application/json"}) for u in api_urls), return_exceptions=True),
        asyncio.gather(*(client.get_text(u, timeout=10.0, impersonate=True) for u, _ in tvheute_urls), return_exceptions=True),
    )
    any_ok = False
    errs = [client.last_errors[u] for u in (*api_urls, *(u for u, _ in tvheute_urls)) if u in client.last_errors]

    for api_body in api_res:
        if not isinstance(api_body, str) or not api_body.strip().startswith(("{", "[")):
            continue
        try:
            any_ok = True
            found: list[tuple[str, str, str]] = []
            _walk_json_events(json.loads(api_body), found)
            for tit, dt_s, extra in found:
                if _REPLAY_GUARD_RE.search(tit) or cfg.global_block_re.search(tit):
                    continue
                dt_utc = _parse_iso_dt(dt_s, AT_TZ)
                if dt_utc is None or not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                    continue
                sport = classify_sport(tit, f"{tit} {extra}", True, cfg.sports, orf_on.name)
                if not sport:
                    continue
                ev_t = _clean_title(tit)
                if not _meaningful(ev_t):
                    continue
                k = (orf_on.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    out.append(_make_ott_sighting(cfg, orf_on, dt_utc, sport, sport, ev_t, "orf_on_at", f"{tit} {extra}", source_kind="api_trusted"))
        except Exception:
            pass

    # B) tvheute.at (HTML SSR aggiornato oggi: SOLO righe marcate esplicitamente LIVE!)
    ref_at = cfg.now_local.astimezone(AT_TZ).date()
    for (_u, tv_ch), html in zip(tvheute_urls, th_res):
        if not isinstance(html, str) or len(html) < 500 or tv_ch is None:
            continue
        any_ok = True
        sp = BeautifulSoup(html, "html.parser")
        cur_date = ref_at
        for el in sp.find_all(["h2", "h3", "tr", "li", "article", "div"]):
            if el.name == "div" and (el.find(["tr", "li", "article"]) or el.find_parent(["tr", "li", "article"])):
                continue
            txt = _row_plain(el)
            if not txt or len(txt) > 320:
                continue
            d_hit = _parse_date_line(txt.lower(), ref_at)
            if el.name in ("h2", "h3") or (d_hit and not re.search(r"\b\d{1,2}:\d{2}\b", txt)):
                if d_hit:
                    cur_date = d_hit
                continue
            if not re.search(r"\bLIVE\b", txt) or _REPLAY_GUARD_RE.search(txt) or cfg.global_block_re.search(txt):
                continue
            mt = re.search(r"\b(\d{1,2}):(\d{2})\b", txt)
            if not mt:
                continue
            hh, mm = int(mt.group(1)), int(mt.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            row_d = _parse_date_line(txt.lower(), ref_at, allow_inline=True) or cur_date
            dt_utc = datetime(row_d.year, row_d.month, row_d.day, hh, mm, tzinfo=AT_TZ).astimezone(timezone.utc)
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            sport = classify_sport(txt, txt, True, cfg.sports, tv_ch.name)
            if not sport:
                continue
            ev_t = re.sub(r".*?\bLIVE\b\s*", "", txt, count=1)
            ev_t = re.sub(r"\b(?:jetzt\s+live\s+streamen|mehr\s+zur\s+sendung|clock\s+icon|erinnerung)\b.*", "", ev_t, flags=re.I)
            ev_t = _clean_title(ev_t)
            if not _meaningful(ev_t):
                continue
            emit_chs = (tv_ch, orf_on) if tv_ch.id != orf_on.id else (orf_on,)
            for ch in emit_chs:
                k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "orf_on_at", txt))

    return out, SourceReport(key="orf_on_at", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if (not out and errs and not any_ok) else "")


# ── 6. ČT sport Plus / iVysílání (SOLO JSON live player, zero news!) ──────────
async def fetch_ct_ivysilani_cz(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    ch = cfg.resolve_channel("ČT sport Plus (iVysílání)", country="Rep. Ceca")
    if not ch or cfg.is_channel_blocked(ch.name, ch.country):
        return out, SourceReport(key="ct_ivysilani_cz", kind="tv_source", raw_items=0, latency_ms=0)

    seen_sig: set[tuple[str, str, str]] = set()
    urls = (
        "https://sport.ceskatelevize.cz/",
        "https://www.ceskatelevize.cz/ivysilani/zive/",
    )
    pages = await asyncio.gather(*(client.get_text(u, timeout=10.0, impersonate=True) for u in urls), return_exceptions=True)
    errs = [client.last_errors[u] for u in urls if u in client.last_errors]
    any_ok = any(isinstance(h, str) and len(h) >= 400 for h in pages)

    for html in pages:
        if not isinstance(html, str) or len(html) < 400:
            continue
        sp = BeautifulSoup(html, "html.parser")
        _collect_json_sightings(cfg, sp, ch, CZ_TZ, "ct_ivysilani_cz", seen_sig, out)

        for fig in sp.find_all(attrs={"data-ctcomp-data": True}):
            raw_attr = html_lib.unescape(str(fig.get("data-ctcomp-data") or ""))
            if not raw_attr.strip().startswith(("{", "[")):
                continue
            try:
                found: list[tuple[str, str, str]] = []
                _walk_json_events(json.loads(raw_attr), found)
                for tit, dt_s, extra in found:
                    if len(tit) > 100 or _REPLAY_GUARD_RE.search(tit) or cfg.global_block_re.search(tit):
                        continue
                    dt_utc = _parse_iso_dt(dt_s, CZ_TZ)
                    if dt_utc is None or not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                        continue
                    sport = classify_sport(tit, f"{tit} {extra}", True, cfg.sports, ch.name)
                    if not sport:
                        continue
                    ev_t = _clean_title(tit)
                    if not _meaningful(ev_t):
                        continue
                    k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                    if k not in seen_sig:
                        seen_sig.add(k)
                        out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "ct_ivysilani_cz", f"{tit} {extra}", source_kind="api_trusted"))
            except Exception:
                continue

    return out, SourceReport(key="ct_ivysilani_cz", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if (not out and errs and not any_ok) else "")


# ── 7. SVT Play (Svezia: GraphQL ufficiale + tvmatchen.nu /svt1 /svt2 /svt24!) ─
_SVT_TVM_HINTS: list[tuple[str, str, str]] = [
    ("SVT 1", "Svezia", r"\bsvt\s*1\b"),
    ("SVT 2", "Svezia", r"\bsvt\s*2\b"),
    ("SVT24", "Svezia", r"\bsvt\s*24\b"),
    ("SVT Play", "Svezia", r"svt\s*play"),
]


async def fetch_svt_play_se(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    svt_play = cfg.resolve_channel("SVT Play", country="Svezia")
    if not svt_play or cfg.is_channel_blocked(svt_play.name, svt_play.country):
        return out, SourceReport(key="svt_play_se", kind="tv_source", raw_items=0, latency_ms=0)

    seen_sig: set[tuple[str, str, str]] = set()
    any_ok = False
    errs: list[str] = []

    # A) TVmatchen.nu (/svt1, /svt2, /svt24 hanno SSR HTML completo e tag espliciti "SVT Play"!)
    tvm_urls = (
        ("https://www.tvmatchen.nu/kanal/svt1", cfg.resolve_channel("SVT 1", country="Svezia") or svt_play),
        ("https://www.tvmatchen.nu/kanal/svt2", cfg.resolve_channel("SVT 2", country="Svezia") or svt_play),
        ("https://www.tvmatchen.nu/kanal/svt24", cfg.resolve_channel("SVT24", country="Svezia") or svt_play),
    )
    pages = await asyncio.gather(
        *(client.get_text(u, timeout=9.0, headers={"Accept-Language": "sv-SE,sv;q=0.9"}, impersonate=True) for u, _ in tvm_urls),
        return_exceptions=True,
    )
    ref_se = cfg.now_local.astimezone(SE_TZ).date()
    errs.extend(client.last_errors[u] for u, _ in tvm_urls if u in client.last_errors)

    for (_u, lin_ch), html in zip(tvm_urls, pages):
        if not isinstance(html, str) or len(html) < 500:
            continue
        any_ok = True
        sp = BeautifulSoup(html, "html.parser")
        # Preferisce sempre timestamp UTC incorporati (__NEXT_DATA__ / JSON-LD / <time datetime>)
        before_json = len(out)
        _collect_json_sightings(cfg, sp, svt_play, SE_TZ, "svt_play_se", seen_sig, out)
        # Aggiunge anche il canale lineare corrispondente se trovato nel JSON
        for s_it in out[before_json:]:
            if lin_ch.id != svt_play.id:
                k_l = (lin_ch.id, s_it.start_utc.strftime("%Y-%m-%d %H:%M"), s_it.title.lower()[:40])
                if k_l not in seen_sig:
                    seen_sig.add(k_l)
                    out.append(_make_ott_sighting(cfg, lin_ch, s_it.start_utc, s_it.sport, s_it.competition, s_it.title, "svt_play_se", s_it.raw_text))

        # Fallback su <time datetime="..."> o HTML testuale della scheda tvmatchen
        cur_date = ref_se
        for el in sp.find_all(["h2", "h3", "li", "article", "tr"]):
            if el.name == "article" and el.find(["li", "tr"]):
                continue
            txt = _row_plain(el)
            if not txt or len(txt) > 280 or "vinterstudion" in txt.lower():
                continue
            d_hit = _parse_date_line(txt.lower(), ref_se)
            if el.name in ("h2", "h3") or (d_hit and not re.search(r"\b\d{1,2}:\d{2}\b", txt)):
                if d_hit:
                    cur_date = d_hit
                continue
            if _REPLAY_GUARD_RE.search(txt) or cfg.global_block_re.search(txt) or "tbd - tbd" in txt.lower():
                continue
            # Cerca prima <time datetime="...Z"> (evita drift fuso orario server US/UTC!)
            t_el = el.find("time", attrs={"datetime": True})
            dt_utc: datetime | None = None
            if t_el:
                dt_utc = _parse_iso_dt(str(t_el.get("datetime") or ""), SE_TZ)
            if dt_utc is None:
                continue  # evita orari ambigui senza fuso su runner GitHub US/UTC
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            chs = _match_hints(cfg, _row_ch_text(el).lower(), _SVT_TVM_HINTS) or [svt_play, lin_ch]
            if svt_play not in chs:
                chs.append(svt_play)
            sport = classify_sport(txt, txt, True, cfg.sports, svt_play.name)
            if not sport:
                continue
            ev_t = re.sub(r"\b(?:svt\s*(?:play|[12]|24)|expressen\s*\+allt|allente|liveodds|dbet|vinterstudio)\b", "", txt, flags=re.I)
            ev_t = _clean_title(re.sub(r"^\D*\d{1,2}:\d{2}\s*", "", ev_t))
            if not _meaningful(ev_t):
                continue
            for ch in chs:
                k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    out.append(_make_ott_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "svt_play_se", txt))

    return out, SourceReport(key="svt_play_se", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if (not out and errs and not any_ok) else "")


# ── 8. TVNZ+ (Nuova Zelanda) ──────────────────────────────────────────────────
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
        fetch_rsi_play_ch(client, cfg),
        fetch_ct_ivysilani_cz(client, cfg),
        fetch_svt_play_se(client, cfg),
        fetch_orf_on_at(client, cfg),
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
