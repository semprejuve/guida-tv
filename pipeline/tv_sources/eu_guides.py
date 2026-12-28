# pipeline/tv_sources/eu_guides.py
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

UK_TZ = ZoneInfo("Europe/London")
FR_TZ = ZoneInfo("Europe/Paris")
ES_TZ = ZoneInfo("Europe/Madrid")
PT_TZ = ZoneInfo("Europe/Lisbon")
GR_TZ = ZoneInfo("Europe/Athens")
CH_TZ = ZoneInfo("Europe/Zurich")
NZ_TZ = ZoneInfo("Pacific/Auckland")

_REPLAY_GUARD_RE = re.compile(
    r"(?:\(\s*[rRdDeEΜμ]\s*\)|\[\s*[rRdDeE]\s*\]|\b(?:replic[ah]e?|differita|replay|re-?run|re-?air|"
    r"as-?live|delayed|encore|highlights?|sintesi|recap|rediff\w*|en\s+diff[ée]r[ée]|wiederholung|wdh\.?|"
    r"diferido|repetici[óo]n|repeti[çc][ãa]o|compacto|resumo|resumen|magazine|studio|preview|days\s+ago|"
    r"sport\s+in\s+replay|επαν[άα]ληψη|μαγνητοσκ[όο]\w*|αρχε[ίι]ο|ντοκιμαντ[έε]ρ)\b)",
    re.I,
)

_WEEKDAY_PREFIX_RE = re.compile(
    r"(?:segunda|ter[çc]a|quarta|quinta|sexta|s[áa]bado|domingo|"
    r"mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?|"
    r"luned[ìi]|marted[ìi]|mercoled[ìi]|gioved[ìi]|venerd[ìi]|sabato|"
    r"lunes|martes|mi[ée]rcoles|jueves|viernes|"
    r"lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|hoje|amanh[ãa]|today|tomorrow|oggi|domani|·)",
    re.I,
)

_PAY_ES_OVERRIDE_RE = re.compile(
    r"\b(?:dazn\s*[1-4]|m\+\s*\w+|movistar|nba\s+league\s+pass|eurosport|laliga\s*tv)\b",
    re.I,
)
_FREE_ES_EXPLICIT_RE = re.compile(r"\b(?:gratis|gratuito|en\s+abierto|free|ver\s+gratis)\b", re.I)

_MESI_MULTI: dict[str, int] = {
    "jan": 1, "january": 1, "janvier": 1, "enero": 1, "janeiro": 1, "gennaio": 1, "gen": 1,
    "feb": 2, "february": 2, "février": 2, "fevrier": 2, "febrero": 2, "fevereiro": 2, "febbraio": 2,
    "mar": 3, "march": 3, "mars": 3, "marzo": 3, "março": 3, "marco": 3,
    "apr": 4, "april": 4, "avril": 4, "abril": 4, "aprile": 4,
    "may": 5, "mai": 5, "mayo": 5, "maio": 5, "maggio": 5, "mag": 5,
    "jun": 6, "june": 6, "juin": 6, "junio": 6, "junho": 6, "giugno": 6, "giu": 6,
    "jul": 7, "july": 7, "juillet": 7, "julio": 7, "julho": 7, "luglio": 7, "lug": 7,
    "aug": 8, "august": 8, "août": 8, "aout": 8, "agosto": 8, "ago": 8,
    "sep": 9, "sept": 9, "september": 9, "septembre": 9, "septiembre": 9, "setembro": 9, "settembre": 9, "set": 9,
    "oct": 10, "october": 10, "octobre": 10, "octubre": 10, "outubro": 10, "ottobre": 10, "ott": 10,
    "nov": 11, "november": 11, "novembre": 11, "noviembre": 11, "novembro": 11,
    "dec": 12, "december": 12, "décembre": 12, "decembre": 12, "diciembre": 12, "dezembro": 12, "dicembre": 12, "dic": 12,
}


def _row_text_plain(el: Tag) -> str:
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()


def _row_channel_text(el: Tag) -> str:
    parts: list[str] = []
    for node in el.descendants:
        if isinstance(node, Tag) and node.name == "img":
            alt = (node.get("alt") or node.get("title") or "").strip()
            if alt:
                parts.append(f" {alt} ")
        elif isinstance(node, str):
            parts.append(node)
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def _has_meaningful_title(title: str) -> bool:
    return len(re.sub(r"[^a-zA-Z0-9À-ÿα-ωΑ-Ωа-яА-Я]", "", title or "")) >= 4


def _clean_unbalanced_parens(text: str) -> str:
    s = re.sub(r"\(\s*\)", " ", text or "")
    if s.count(")") > s.count("("):
        s = s.replace(")", "")
    if s.count("(") > s.count(")"):
        s = s.replace("(", "")
    return re.sub(r"\s+", " ", s).strip(" -–—|•:,.()")


def _make_ed_sighting(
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
    t_raw_clean = _clean_unbalanced_parens(re.sub(r"\s+", " ", title).strip())
    pair = extract_team_pair(t_raw_clean, sport)
    t_clean = translate_text_it(t_raw_clean)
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
        session_tag=extract_session_tag(f"{comp} {t_raw_clean} {t_clean} {raw_txt}", cfg.multi_session_tokens),
        pair=pair,
        venue_tokens=extract_venue_tokens(f"{comp} {t_raw_clean} {t_clean} {raw_txt}", sport),
    )


def _match_hints(cfg: AppConfig, text_low: str, hints: list[tuple[str, str, str]]) -> list[ChannelConfig]:
    found: list[ChannelConfig] = []
    seen: set[str] = set()
    for ch_name, ch_country, pat in hints:
        if re.search(pat, text_low, re.I):
            ch = cfg.resolve_channel(ch_name, country=ch_country)
            if ch is None and ch_name == "BTV":
                ch = cfg.resolve_channel("Benfica TV", country=ch_country)
            if ch and ch.id not in seen and not cfg.is_channel_blocked(ch.name, ch.country):
                seen.add(ch.id)
                found.append(ch)
    return found


def _parse_date_line(low: str, ref_date: date) -> date | None:
    if re.search(r"\b(?:today|oggi|aujourd'hui|hoy|hoje|σήμερα)\b", low):
        if not re.search(r"\b(\d{1,2})[/.](\d{1,2})\b", low):
            return ref_date
    if re.search(r"\b(?:tomorrow|domani|demain|mañana|manana|amanhã|amanha|αύριο)\b", low):
        if not re.search(r"\b(\d{1,2})[/.](\d{1,2})\b", low):
            return ref_date + timedelta(days=1)
    m_num_d = re.search(r"\b(\d{1,2})[/.](\d{1,2})[/.](202\d)\b", low)
    if m_num_d:
        try:
            return date(int(m_num_d.group(3)), int(m_num_d.group(2)), int(m_num_d.group(1)))
        except ValueError:
            pass
    if len(low) <= 44 and ("final" not in low) and _WEEKDAY_PREFIX_RE.search(low):
        m_short = re.search(r"\b(\d{1,2})[/.](\d{1,2})\b", low)
        if m_short:
            dy, mo = int(m_short.group(1)), int(m_short.group(2))
            if 1 <= dy <= 31 and 1 <= mo <= 12:
                yr = ref_date.year + (1 if ref_date.month == 12 and mo == 1 else (-1 if ref_date.month == 1 and mo == 12 else 0))
                try:
                    return date(yr, mo, dy)
                except ValueError:
                    pass
    pat_m = "|".join(_MESI_MULTI.keys())
    m_txt = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th|°|º)?\s+(?:de\s+)?({pat_m})(?:\s+(?:de\s+)?(202\d))?\b", low)
    if m_txt:
        m_n = _MESI_MULTI[m_txt.group(2)]
        yr = int(m_txt.group(3)) if m_txt.group(3) else (ref_date.year + (1 if ref_date.month == 12 and m_n == 1 else 0))
        try:
            return date(yr, m_n, int(m_txt.group(1)))
        except ValueError:
            pass
    return None


def _walk_json_for_events(node: Any, out: list[tuple[str, str]], depth: int = 0) -> None:
    if depth > 12:
        return
    if isinstance(node, list):
        for item in node:
            _walk_json_for_events(item, out, depth + 1)
    elif isinstance(node, dict):
        tit = str(node.get("title") or node.get("name") or "").strip()
        dt_s = str(
            node.get("startDate") or node.get("validFrom") or node.get("startTime")
            or node.get("date") or ""
        ).strip()
        if tit and "T" in dt_s and len(tit) >= 4:
            out.append((tit, dt_s))
        for v in node.values():
            if isinstance(v, (dict, list)):
                _walk_json_for_events(v, out, depth + 1)


def _extract_embedded_json_events(sp: BeautifulSoup) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for sc in sp.find_all("script"):
        s_type = str(sc.get("type") or "").lower()
        s_id = str(sc.get("id") or "")
        if "ld+json" in s_type or s_id == "__NEXT_DATA__":
            raw = sc.string or sc.get_text() or ""
            if not raw.strip():
                continue
            try:
                _walk_json_for_events(json.loads(raw), found)
            except Exception:
                continue
    return found


# ── 1. WherestheMatch (UK multi-sport) ───────────────────────────────────────
_WTM_HINTS: list[tuple[str, str, str]] = [
    ("BBC iPlayer", "Inghilterra", r"bbc\s*iplayer|iplayer"),
    ("BBC Red Button", "Inghilterra", r"bbc\s*red\s*button|red\s*button"),
    ("BBC One", "Inghilterra", r"\bbbc\s*(?:one|1)\b"),
    ("BBC Two", "Inghilterra", r"\bbbc\s*(?:two|2)\b"),
    ("BBC Three", "Inghilterra", r"\bbbc\s*(?:three|3)\b"),
    ("S4C", "Inghilterra", r"\bs4c\b"),
    ("ITV1", "Inghilterra", r"\bitv\s*1?\b(?!\s*[234])"),
    ("ITV4", "Inghilterra", r"\bitv\s*4\b"),
    ("Channel 4", "Inghilterra", r"\bchannel\s*4\b"),
    ("Channel 5", "Inghilterra", r"\bchannel\s*5\b"),
    ("Sky Sports Main Event", "Inghilterra", r"sky\s*sports?\s*main\s*event"),
    ("Sky Sports Premier League", "Inghilterra", r"sky\s*sports?\s*premier\s*league"),
    ("Sky Sports Football", "Inghilterra", r"sky\s*sports?\s*football"),
    ("Sky Sports NFL", "Inghilterra", r"sky\s*sports?\s*nfl"),
    ("Sky Sports F1", "Inghilterra", r"sky\s*sports?\s*f1"),
    ("Sky Sports Darts", "Inghilterra", r"sky\s*sports?\s*darts"),
    ("Sky Sports Cricket", "Inghilterra", r"sky\s*sports?\s*cricket"),
    ("Sky Sports Tennis", "Inghilterra", r"sky\s*sports?\s*tennis"),
    ("Sky Sports Golf", "Inghilterra", r"sky\s*sports?\s*golf"),
    ("Sky Sports Action", "Inghilterra", r"sky\s*sports?\s*action"),
    ("Sky Sports Arena", "Inghilterra", r"sky\s*sports?\s*arena"),
    ("Sky Sports Mix", "Inghilterra", r"sky\s*sports?\s*mix"),
    ("Sky Sports+", "Inghilterra", r"sky\s*sports?\s*(?:\+|plus)"),
    ("Premier Sports 1", "Inghilterra", r"premier\s*sports?\s*1\b"),
    ("Premier Sports 2", "Inghilterra", r"premier\s*sports?\s*2\b"),
    ("TNT Sports 1", "Inghilterra", r"tnt\s*sports?\s*1\b"),
    ("TNT Sports 2", "Inghilterra", r"tnt\s*sports?\s*2\b"),
    ("TNT Sports 3", "Inghilterra", r"tnt\s*sports?\s*3\b"),
    ("TNT Sports 4", "Inghilterra", r"tnt\s*sports?\s*4\b"),
]


async def fetch_wheresthematch(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    url = "https://www.wheresthematch.com/live-sport-on-tv/"
    html = await client.get_text(
        url,
        timeout=10.0,
        headers={"Accept-Language": "en-GB,en;q=0.9"},
        impersonate=True,
    )
    if not html or "wheresthematch" not in html.lower():
        return out, SourceReport(
            key="wheresthematch",
            kind="tv_source",
            raw_items=0,
            latency_ms=int((time.monotonic() - t0) * 1000),
            error=client.last_errors.get(url, ""),
        )

    sp = BeautifulSoup(html, "html.parser")
    ref_uk = cfg.now_local.astimezone(UK_TZ).date()
    cur_date = ref_uk
    for tr in sp.find_all(["tr", "h2", "h3", "div"]):
        if tr.name == "div" and (tr.find(["tr", "li", "article"]) or tr.find_parent(["tr", "li", "article"])):
            continue
        txt_plain = _row_text_plain(tr)
        if not txt_plain or len(txt_plain) > 320:
            continue
        txt_ch = _row_channel_text(tr)
        d_hit = _parse_date_line(txt_plain.lower(), ref_uk)
        if d_hit and not re.search(r"\b\d{1,2}:\d{2}\b", txt_plain):
            cur_date = d_hit
            continue
        row_date = d_hit or cur_date
        mt = re.search(r"\b(\d{1,2}):(\d{2})\b", txt_plain)
        if not mt:
            continue
        hh, mm = int(mt.group(1)), int(mt.group(2))
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            continue
        if _REPLAY_GUARD_RE.search(txt_plain) or cfg.global_block_re.search(txt_plain) or has_past_year(txt_plain, cfg.now_local):
            continue
        chs = _match_hints(cfg, txt_ch.lower(), _WTM_HINTS)
        if not chs:
            continue
        sport = classify_sport(txt_plain, txt_plain, any(c.sport_only for c in chs), cfg.sports, chs[0].name)
        if not sport:
            continue
        dt_utc = datetime(row_date.year, row_date.month, row_date.day, hh, mm, tzinfo=UK_TZ).astimezone(timezone.utc)
        if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
            continue
        title_clean = re.sub(r"\b(?:mon|tue|wed|thu|fri|sat|sun)(?:day)?\s+\d{1,2}(?:st|nd|rd|th)?\s+[a-z]+\s+202\d\b", "", txt_plain, flags=re.I)
        title_clean = re.sub(r"\b(?:broadcast\s+on|tv\s+channels?\s+and\s+start\s+time)\b.*", "", title_clean, flags=re.I)
        title_clean = re.sub(r"\b(?:bbc|itv|s4c|sky\s*sports|tnt\s*sports|premier\s*sports|channel\s*[45]|iplayer|red\s*button).*", "", title_clean, flags=re.I)
        title_clean = re.sub(r"^\D*\d{1,2}:\d{2}\s*", "", title_clean)
        title_clean = re.sub(r"\s+\d{1,2}:\d{2}\b.*$", "", title_clean).strip(" -|•:")
        title_clean = _clean_unbalanced_parens(title_clean)
        if not _has_meaningful_title(title_clean):
            continue
        for ch in chs:
            out.append(_make_ed_sighting(cfg, ch, dt_utc, sport, sport, title_clean, "wheresthematch", txt_plain))

    return out, SourceReport(key="wheresthematch", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


# ── 2. TV-SPORTS.fr / MediaSportif (Francia) ─────────────────────────────────
_TVSFR_HINTS: list[tuple[str, str, str]] = [
    ("L'Équipe", "Francia", r"l['’]?[eé]quipe|chaine\s+l['’]?[eé]quipe"),
    ("France 2", "Francia", r"france\s*2\b"),
    ("France 3", "Francia", r"france\s*3\b"),
    ("France 4", "Francia", r"france\s*4\b"),
    ("TF1", "Francia", r"\btf1\b"),
    ("TMC", "Francia", r"\btmc\b"),
    ("M6", "Francia", r"\bm6\b"),
    ("W9", "Francia", r"\bw9\b"),
    ("Canal+", "Francia", r"canal\s*\+(?!\s*(?:sport|foot|live))"),
    ("Canal+ Foot", "Francia", r"canal\s*\+\s*foot"),
    ("Canal+ Sport 360", "Francia", r"canal\s*\+\s*sport\s*360"),
    ("Canal+ Sport", "Francia", r"canal\s*\+\s*sport(?!\s*360)"),
    ("RMC Sport 1", "Francia", r"rmc\s*sport\s*1\b"),
    ("RMC Sport 2", "Francia", r"rmc\s*sport\s*2\b"),
    ("DAZN 1 FR", "Francia", r"\bdazn\s*1\b|\bdazn\b"),
    ("Ligue 1+", "Francia", r"ligue\s*1\s*\+"),
    ("Eurosport 1 FR", "Francia", r"eurosport\s*1\b"),
    ("Eurosport 2 FR", "Francia", r"eurosport\s*2\b"),
    *[(f"beIN SPORTS {i} FR", "Francia", rf"bein\s*sports?\s*{i}\b") for i in range(1, 4)],
    *[(f"beIN SPORTS MAX {i}", "Francia", rf"bein\s*sports?\s*max\s*{i}\b") for i in range(4, 11)],
    *[(f"Canal+ Live {i}", "Francia", rf"canal\s*\+\s*live\s*{i}\b") for i in range(1, 11)],
]


async def fetch_tvsports_fr(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    ref_fr = cfg.now_local.astimezone(FR_TZ).date()
    urls = (
        "https://tv-sports.fr/direct",
        "https://tv-sports.fr/",
        "https://www.mediasportif.fr/programme-tv-sport/",
    )
    pages = await asyncio.gather(*(client.get_text(u, timeout=9.0, impersonate=True) for u in urls), return_exceptions=True)
    seen_sig: set[tuple[str, str, str]] = set()
    errs = [client.last_errors[u] for u in urls if u in client.last_errors]
    for html in pages:
        if not isinstance(html, str) or len(html) < 400:
            continue
        sp = BeautifulSoup(html, "html.parser")
        cur_date = ref_fr
        for el in sp.find_all(["h2", "h3", "h4", "li", "tr", "article", "p"]):
            if el.name == "article" and el.find(["li", "tr", "p"]):
                continue
            if el.name == "p" and el.find_parent(["li", "tr", "article"]):
                continue
            txt_plain = _row_text_plain(el)
            if not txt_plain or len(txt_plain) > 320:
                continue
            txt_ch = _row_channel_text(el)
            d_hit = _parse_date_line(txt_plain.lower(), ref_fr)
            if d_hit and not re.search(r"\b\d{1,2}[:h]\d{2}\b", txt_plain.lower()):
                cur_date = d_hit
                continue
            row_date = d_hit or cur_date
            mt = re.search(r"\b(\d{1,2})[:h](\d{2})\b", txt_plain.lower())
            if not mt:
                continue
            hh, mm = int(mt.group(1)), int(mt.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            if _REPLAY_GUARD_RE.search(txt_plain) or cfg.global_block_re.search(txt_plain) or has_past_year(txt_plain, cfg.now_local):
                continue
            chs = _match_hints(cfg, txt_ch.lower(), _TVSFR_HINTS)
            if not chs:
                continue
            sport = classify_sport(txt_plain, txt_plain, any(c.sport_only for c in chs), cfg.sports, chs[0].name)
            if not sport:
                continue
            dt_utc = datetime(row_date.year, row_date.month, row_date.day, hh, mm, tzinfo=FR_TZ).astimezone(timezone.utc)
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            ev_t = re.sub(r"^\D*\d{1,2}[:h]\d{2}\s*", "", txt_plain, flags=re.I)
            ev_t = re.sub(r"^(?:en\s+cours|à\s+suivre|a\s+suivre|direct)\s*[-–—:·•]?\s*", "", ev_t, flags=re.I)
            ev_t = re.sub(r"^(?:foot(?:ball)?|basket|rugby|tennis|hockey|handball|volley|cyclisme|ski)\s*[·•:\-–—]\s*", "", ev_t, flags=re.I)
            ev_t = re.sub(
                r"\b(?:direct|streaming|en\s+direct|canal\s*\+\s*(?:foot|sport(?:\s*360)?|live\s*\d+)?|"
                r"bein\s*sports?\s*(?:max\s*)?\d*|l['’]?[eé]quipe|france\s*[2-4]|eurosport\s*[12]?|rmc\s*sport\s*[12]?)\b",
                "",
                ev_t,
                flags=re.I,
            )
            ev_t = _clean_unbalanced_parens(ev_t)
            if not _has_meaningful_title(ev_t):
                continue
            for ch in chs:
                k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    out.append(_make_ed_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "tvsports_fr", txt_plain))

    return out, SourceReport(key="tvsports_fr", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if not out and errs else "")


# ── 3. FutbolEnLaTV / DAZN App Gratis / RTVE (Spagna) ────────────────────────
_ES_HINTS: list[tuple[str, str, str]] = [
    ("Teledeporte", "Spagna", r"teledeporte|\btdp\b"),
    ("La 1", "Spagna", r"\bla\s*1(?:\s*tve)?\b"),
    ("La 2", "Spagna", r"\bla\s*2(?:\s*tve)?\b"),
    ("Cuatro", "Spagna", r"\bcuatro\b"),
    ("Be Mad", "Spagna", r"\bbe\s*mad\b"),
    ("GOL PLAY", "Spagna", r"\bgol\s*play\b"),
    ("Esport3", "Spagna", r"\besport\s*3\b"),
    ("DAZN App Gratis (ES)", "DAZN Free Spagna", r"dazn\s*(?:app\s*gratis|gratis|ver\s+gratis|en\s+abierto)"),
]


async def fetch_rtve_spain_guides(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    ref_es = cfg.now_local.astimezone(ES_TZ).date()
    urls = (
        "https://www.futbolenlatv.es/",
        "https://www.futbolenlatv.es/deporte",
        "https://www.futbolenlatv.es/canal/dazn-app-gratis",
        "https://www.rtve.es/play/guiatv/",
    )
    pages = await asyncio.gather(*(client.get_text(u, timeout=8.0, impersonate=True) for u in urls), return_exceptions=True)
    seen_sig: set[tuple[str, str, str]] = set()
    errs = [client.last_errors[u] for u in urls if u in client.last_errors]
    dazn_free_ch = cfg.resolve_channel("DAZN App Gratis (ES)", country="DAZN Free Spagna")

    for url, html in zip(urls, pages):
        if not isinstance(html, str) or len(html) < 400:
            continue
        is_dazn_free_page = "dazn-app-gratis" in url
        sp = BeautifulSoup(html, "html.parser")
        cur_date = ref_es
        for el in sp.find_all(["tr", "li", "article", "div", "p"]):
            if el.name == "div" and (el.find(["tr", "article", "li"]) or el.find_parent(["tr", "li", "article"])):
                continue
            if el.name == "p" and el.find_parent(["tr", "li", "article"]):
                continue
            txt_plain = _row_text_plain(el)
            if not txt_plain or len(txt_plain) > 320:
                continue
            txt_ch = _row_channel_text(el)
            d_hit = _parse_date_line(txt_plain.lower(), ref_es)
            if d_hit and not re.search(r"\b\d{1,2}:\d{2}\b", txt_plain):
                cur_date = d_hit
                continue
            row_date = d_hit or cur_date
            mt = re.search(r"\b(\d{1,2}):(\d{2})\b", txt_plain)
            if not mt:
                continue
            hh, mm = int(mt.group(1)), int(mt.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            if _REPLAY_GUARD_RE.search(txt_plain) or cfg.global_block_re.search(txt_plain) or has_past_year(txt_plain, cfg.now_local):
                continue
            chs = _match_hints(cfg, txt_ch.lower(), _ES_HINTS)
            if is_dazn_free_page and dazn_free_ch and dazn_free_ch not in chs:
                if _FREE_ES_EXPLICIT_RE.search(txt_ch) or not _PAY_ES_OVERRIDE_RE.search(txt_ch):
                    chs.append(dazn_free_ch)
            if not chs:
                continue
            sport = classify_sport(txt_plain, txt_plain, any(c.sport_only for c in chs), cfg.sports, chs[0].name)
            if not sport:
                continue
            dt_utc = datetime(row_date.year, row_date.month, row_date.day, hh, mm, tzinfo=ES_TZ).astimezone(timezone.utc)
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue

            # Se la riga contiene esplicitamente 2 span squadra (.local/.visitante o .equipo), costruisci "A - B"
            team_els = el.select(".equipo, .team, td.local, td.visitante")
            if len(team_els) == 2:
                t1_dom = _row_text_plain(team_els[0])
                t2_dom = _row_text_plain(team_els[1])
                ev_t = f"{t1_dom} - {t2_dom}" if t1_dom and t2_dom else ""
            else:
                ev_t = ""

            if not ev_t:
                ev_t = re.sub(r"^\D*\d{1,2}:\d{2}\s*", "", txt_plain)
                ev_t = re.sub(r"\(\s*(?:ver\s+gratis|ver\s+en\s+directo|m\d+|o\d+|[\s,;/]+)*\)", "", ev_t, flags=re.I)
                ev_t = re.sub(r"^(?:nba\s+liga\s+regular|nfl\s+liga\s+regular|liga\s+endesa\s+liga\s+regular|laliga\s+futures)\s+", "", ev_t, flags=re.I)
                ev_t = re.sub(
                    r"\b(?:rtve\s*play|teledeporte|la\s*[12]\s*tve|cuatro|be\s*mad|gol\s*play|esport\s*3|"
                    r"dazn\s*(?:app\s*gratis|\d+|es)?|m\+\s*basket\s*\d*|nba\s+league\s+pass|ver\s+gratis|ver\s+partido|en\s+directo)\b",
                    "",
                    ev_t,
                    flags=re.I,
                )
            ev_t = _clean_unbalanced_parens(ev_t)
            if not _has_meaningful_title(ev_t):
                continue
            for ch in chs:
                k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    out.append(_make_ed_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "futbolenlatv_es", txt_plain))

    return out, SourceReport(key="futbolenlatv_es", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if not out and errs else "")


# ── 4. Bola na TV (Portogallo) ───────────────────────────────────────────────
_PT_HINTS: list[tuple[str, str, str]] = [
    ("RTP 1", "Portogallo", r"\brtp\s*1\b"),
    ("RTP 2", "Portogallo", r"\brtp\s*2\b"),
    ("Canal 11", "Portogallo", r"canal\s*11\b"),
    ("BTV", "Portogallo", r"\bbtv(?:\s*1)?\b|benfica\s*tv"),
    ("DAZN App Gratis (PT)", "DAZN Free Portogallo", r"dazn\s*(?:gratis|gr[áa]tis|v[êe]\s+gr[áa]tis|free|app\s*gratis)"),
    ("Eurosport 1 PT", "Portogallo", r"eurosport\s*1\b"),
    ("Eurosport 2 PT", "Portogallo", r"eurosport\s*2\b"),
    ("Sport TV NBA", "Portogallo", r"sport\s*tv\s*nba"),
    *[(f"Sport TV {i}", "Portogallo", rf"sport\s*tv\s*{i}\b") for i in range(1, 8)],
    *[(f"DAZN {i} PT", "Portogallo", rf"(?:dazn|eleven(?:\s*sports)?)\s*{i}\b") for i in range(1, 7)],
]


async def fetch_bolanatv_pt(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    ref_pt = cfg.now_local.astimezone(PT_TZ).date()
    urls = (
        "https://www.bolanatv.pt/",
        "https://www.bolanatv.pt/canais",
    )
    pages = await asyncio.gather(*(client.get_text(u, timeout=10.0, impersonate=True) for u in urls), return_exceptions=True)
    seen_sig: set[tuple[str, str, str]] = set()
    errs = [client.last_errors[u] for u in urls if u in client.last_errors]
    for html in pages:
        if not isinstance(html, str) or len(html) < 300:
            continue
        sp = BeautifulSoup(html, "html.parser")
        cur_date = ref_pt
        for el in sp.find_all(["h2", "h3", "h4", "tr", "li", "article", "a", "p"]):
            if el.name in ("article", "a") and el.find(["li", "tr", "p"]):
                continue
            if el.name == "p" and el.find_parent(["tr", "li", "article"]):
                continue
            txt_plain = _row_text_plain(el)
            if not txt_plain or len(txt_plain) > 300:
                continue
            txt_ch = _row_channel_text(el)
            d_hit = _parse_date_line(txt_plain.lower(), ref_pt)
            if el.name in ("h2", "h3", "h4") or (d_hit and not re.search(r"\b\d{1,2}[:h]\d{2}\b", txt_plain.lower())):
                if d_hit:
                    cur_date = d_hit
                continue
            row_date = d_hit or cur_date
            mt = re.search(r"\b(\d{1,2})[:h](\d{2})\b", txt_plain.lower())
            if not mt:
                continue
            hh, mm = int(mt.group(1)), int(mt.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            if _REPLAY_GUARD_RE.search(txt_plain) or cfg.global_block_re.search(txt_plain) or has_past_year(txt_plain, cfg.now_local):
                continue
            chs = _match_hints(cfg, txt_ch.lower(), _PT_HINTS)
            if not chs:
                continue
            sport = classify_sport(txt_plain, txt_plain, any(c.sport_only for c in chs), cfg.sports, chs[0].name)
            if not sport:
                continue
            dt_utc = datetime(row_date.year, row_date.month, row_date.day, hh, mm, tzinfo=PT_TZ).astimezone(timezone.utc)
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            ev_t = re.sub(r"^\D*\d{1,2}[:h]\d{2}\s*", "", txt_plain, flags=re.I)
            ev_t = re.sub(r"\b(?:rtp\s*(?:1|2|play)|canal\s*11|sport\s*tv\s*(?:nba|\d+)|dazn\s*\d*|btv\s*1?|benfica\s*tv|direto|ao\s*vivo|gr[áa]tis)\b", "", ev_t, flags=re.I)
            ev_t = re.sub(r"\b(?:liga\s+portugal|premier\s+league|la\s+liga|serie\s+a|bundesliga|ligue\s+1|ta[çc]a\s+de\s+portugal|ta[çc]a\s+da\s+liga)\s*$", "", ev_t, flags=re.I)
            ev_t = re.sub(r"\s+x\s+", " - ", ev_t)
            ev_t = _clean_unbalanced_parens(ev_t)
            if not _has_meaningful_title(ev_t):
                continue
            for ch in chs:
                k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    out.append(_make_ed_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "bolanatv_pt", txt_plain))

    return out, SourceReport(key="bolanatv_pt", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if not out and errs else "")


# ── 5. ERT.gr (Grecia) ───────────────────────────────────────────────────────
_ERT_HINTS: list[tuple[str, str, str]] = [
    ("ERT Sports 1", "Grecia", r"ertflix|ert\s*sports\s*1|ερτ\s*sports\s*1"),
    ("ERT 2", "Grecia", r"ert\s*2(?:\s*spor)?|ερτ\s*2(?:\s*σπορ)?"),
    ("Nova Sports Prime", "Grecia", r"novasports?\s*prime"),
    ("Nova Sports Start", "Grecia", r"novasports?\s*start"),
    *[(f"Nova Sports {i}", "Grecia", rf"novasports?\s*{i}\b") for i in range(1, 7)],
]
_ERT_OTHER_CH_HDR_RE = re.compile(r"^(?:ερτ\s*1|ερτ\s*3|ερτ\s*news|ert\s*cosmos|βουλ[ηή]|ερτ\s*sports\s*[2-4]|ert\s*sports\s*[2-4])$", re.I)


async def fetch_ert_gr(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    ref_gr = cfg.now_local.astimezone(GR_TZ).date()
    url = "https://www.ert.gr/tv/program/"
    html = await client.get_text(url, timeout=10.0, impersonate=True)
    if not html or len(html) < 400:
        return out, SourceReport(
            key="ert_gr",
            kind="tv_source",
            raw_items=0,
            latency_ms=int((time.monotonic() - t0) * 1000),
            error=client.last_errors.get(url, "nessuna risposta"),
        )

    sp = BeautifulSoup(html, "html.parser")
    seen_sig: set[tuple[str, str, str]] = set()
    cur_date = ref_gr
    cur_ch: ChannelConfig | None = None

    for el in sp.find_all(["h2", "h3", "h4", "div", "li", "tr", "article", "p"]):
        if el.name in ("div", "article") and el.find(["tr", "li", "article"]):
            continue
        if el.name in ("h3", "h4", "p") and el.find_parent(["li", "tr", "article"]):
            continue
        txt_plain = _row_text_plain(el)
        if not txt_plain or len(txt_plain) > 340:
            continue
        if len(re.findall(r"\b\d{1,2}:\d{2}\b", txt_plain)) > 2:
            continue
        if len(txt_plain) <= 44 and not re.search(r"\b\d{1,2}:\d{2}\b", txt_plain):
            if _ERT_OTHER_CH_HDR_RE.match(txt_plain.strip()):
                cur_ch = None
                continue
            hdr_chs = _match_hints(cfg, txt_plain.lower(), _ERT_HINTS)
            if hdr_chs:
                cur_ch = hdr_chs[0]
                continue
            d_hit = _parse_date_line(txt_plain.lower(), ref_gr)
            if d_hit:
                cur_date = d_hit
            continue
        if "περισσότερη αθλητική δράση έρχεται σύντομα" in txt_plain.lower():
            continue
        mt = re.search(r"\b(\d{1,2}):(\d{2})\b", txt_plain)
        if not mt:
            continue
        hh, mm = int(mt.group(1)), int(mt.group(2))
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            continue
        if "(e)" in txt_plain.lower() or "(ε)" in txt_plain.lower() or _REPLAY_GUARD_RE.search(txt_plain) or cfg.global_block_re.search(txt_plain):
            continue
        chs = _match_hints(cfg, _row_channel_text(el).lower(), _ERT_HINTS)
        if not chs and cur_ch is not None:
            chs = [cur_ch]
        if not chs:
            continue
        sport = classify_sport(txt_plain, txt_plain, any(c.sport_only for c in chs), cfg.sports, chs[0].name)
        if not sport:
            continue
        dt_utc = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=GR_TZ).astimezone(timezone.utc)
        if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
            continue
        ev_t = _clean_unbalanced_parens(re.sub(r"^\D*\d{1,2}:\d{2}\s*", "", txt_plain))
        if not _has_meaningful_title(ev_t):
            continue
        for ch in chs:
            k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
            if k not in seen_sig:
                seen_sig.add(k)
                out.append(_make_ed_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "ert_gr", txt_plain))

    if not out:
        ert_default = cfg.resolve_channel("ERT Sports 1", country="Grecia")
        if ert_default:
            for tit, dt_s in _extract_embedded_json_events(sp):
                if _REPLAY_GUARD_RE.search(tit) or cfg.global_block_re.search(tit):
                    continue
                try:
                    dt_utc = datetime.fromisoformat(dt_s.replace("Z", "+00:00"))
                    if dt_utc.tzinfo is None:
                        dt_utc = dt_utc.replace(tzinfo=GR_TZ)
                    dt_utc = dt_utc.astimezone(timezone.utc)
                except ValueError:
                    continue
                if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                    continue
                sport = classify_sport(tit, tit, True, cfg.sports, ert_default.name)
                if not sport:
                    continue
                k = (ert_default.id, dt_utc.strftime("%Y-%m-%d %H:%M"), tit.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    out.append(_make_ed_sighting(cfg, ert_default, dt_utc, sport, sport, tit, "ert_gr", tit))

    return out, SourceReport(key="ert_gr", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


# ── 6. Play RSI (Svizzera) ───────────────────────────────────────────────────
async def fetch_rsi_play_ch(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    ch = cfg.resolve_channel("RSI Play", country="Svizzera")
    if not ch or cfg.is_channel_blocked(ch.name, ch.country):
        return out, SourceReport(key="rsi_play_ch", kind="tv_source", raw_items=0, latency_ms=0)

    urls = (
        "https://www.rsi.ch/play/tv/live",
        "https://www.rsi.ch/play/tv",
        "https://www.rsi.ch/sport/",
    )
    pages = await asyncio.gather(*(client.get_text(u, timeout=10.0, impersonate=True) for u in urls), return_exceptions=True)
    ref_ch = cfg.now_local.astimezone(CH_TZ).date()
    seen_sig: set[tuple[str, str]] = set()
    errs = [client.last_errors[u] for u in urls if u in client.last_errors]

    for html in pages:
        if not isinstance(html, str) or len(html) < 400:
            continue
        sp = BeautifulSoup(html, "html.parser")

        # 1) JSON-LD / __NEXT_DATA__ (utile su pagine SPA Play RSI)
        for tit, dt_s in _extract_embedded_json_events(sp):
            if _REPLAY_GUARD_RE.search(tit) or cfg.global_block_re.search(tit):
                continue
            try:
                dt_utc = datetime.fromisoformat(dt_s.replace("Z", "+00:00"))
                if dt_utc.tzinfo is None:
                    dt_utc = dt_utc.replace(tzinfo=CH_TZ)
                dt_utc = dt_utc.astimezone(timezone.utc)
            except ValueError:
                continue
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            sport = classify_sport(tit, tit, True, cfg.sports, ch.name)
            if not sport:
                continue
            ev_t = _clean_unbalanced_parens(tit)
            if not _has_meaningful_title(ev_t):
                continue
            k = (dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
            if k not in seen_sig:
                seen_sig.add(k)
                out.append(_make_ed_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "rsi_play_ch", tit))

        # 2) HTML standard
        for el in sp.find_all(["a", "li", "article", "tr"]):
            if el.name == "article" and el.find(["a", "li"]):
                continue
            txt_plain = _row_text_plain(el)
            if not txt_plain or len(txt_plain) > 240:
                continue
            if _REPLAY_GUARD_RE.search(txt_plain) or cfg.global_block_re.search(txt_plain):
                continue
            d_hit = _parse_date_line(txt_plain.lower(), ref_ch)
            mt = re.search(r"\b(\d{1,2}):(\d{2})\b", txt_plain)
            if not d_hit or not mt:
                continue
            hh, mm = int(mt.group(1)), int(mt.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            dt_utc = datetime(d_hit.year, d_hit.month, d_hit.day, hh, mm, tzinfo=CH_TZ).astimezone(timezone.utc)
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            sport = classify_sport(txt_plain, txt_plain, True, cfg.sports, ch.name)
            if not sport:
                continue
            ev_t = re.sub(r"\b(?:oggi|domani|\d{1,2}[/.]\d{1,2}[/.]202\d),?\s*\d{1,2}:\d{2}\b", "", txt_plain, flags=re.I)
            ev_t = _clean_unbalanced_parens(ev_t)
            if not _has_meaningful_title(ev_t):
                continue
            k = (dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
            if k not in seen_sig:
                seen_sig.add(k)
                out.append(_make_ed_sighting(cfg, ch, dt_utc, sport, sport, ev_t, "rsi_play_ch", txt_plain))

    return out, SourceReport(key="rsi_play_ch", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if not out and errs else "")


# ── 7. TVNZ+ (Nuova Zelanda: NFL, Cricket, Football) ─────────────────────────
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
            title = _clean_unbalanced_parens(lines[i - 1] if i >= 1 and len(lines[i - 1]) >= 4 else ln)
            if not _has_meaningful_title(title):
                continue
            k = (dt_utc.strftime("%Y-%m-%d %H:%M"), title.lower()[:40])
            if k not in seen_sig:
                seen_sig.add(k)
                out.append(_make_ed_sighting(cfg, ch, dt_utc, sp_name, comp_name, title, "tvnz_nz", full_blk))

    return out, SourceReport(key="tvnz_nz", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if not out and errs else "")


async def fetch_all_eu_guides(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[BroadcastSighting], list[SourceReport]]:
    res = await asyncio.gather(
        fetch_wheresthematch(client, cfg),
        fetch_tvsports_fr(client, cfg),
        fetch_rtve_spain_guides(client, cfg),
        fetch_bolanatv_pt(client, cfg),
        fetch_ert_gr(client, cfg),
        fetch_rsi_play_ch(client, cfg),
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
