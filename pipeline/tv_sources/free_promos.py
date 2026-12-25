# pipeline/tv_sources/free_promos.py
from __future__ import annotations

import asyncio
import html as html_lib
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from pipeline.config import AppConfig, ChannelConfig
from pipeline.http_client import AsyncHttpClient
from pipeline.models import BroadcastSighting, Fixture, SourceReport
from pipeline.text_utils import extract_team_pair, norm_team

# Paesi monitorati per DAZN Freemium / "en abierto" / gratis
DAZN_FREE_REGIONS: dict[str, dict[str, str]] = {
    "IT": {
        "country": "DAZN Free Italia",
        "channel": "DAZN App Gratis (IT)",
        "tz": "Europe/Rome",
        "link": "https://www.dazn.com/it-IT/home",
        "explore_url": "https://www.dazn.com/it-IT/home",
    },
    "ES": {
        "country": "DAZN Free Spagna",
        "channel": "DAZN App Gratis (ES)",
        "tz": "Europe/Madrid",
        "link": "https://www.dazn.com/es-ES/home",
        "explore_url": "https://www.dazn.com/es-ES/home",
    },
    "BE": {
        "country": "DAZN Free Belgio",
        "channel": "DAZN App Gratis (BE)",
        "tz": "Europe/Brussels",
        "link": "https://www.dazn.com/en-BE/home",
        "explore_url": "https://www.dazn.com/en-BE/home",
    },
    "DE": {
        "country": "DAZN Free Germania",
        "channel": "DAZN App Gratis (DE)",
        "tz": "Europe/Berlin",
        "link": "https://www.dazn.com/de-DE/home",
        "explore_url": "https://www.dazn.com/de-DE/home",
    },
    "PT": {
        "country": "DAZN Free Portogallo",
        "channel": "DAZN App Gratis (PT)",
        "tz": "Europe/Lisbon",
        "link": "https://www.dazn.com/pt-PT/home",
        "explore_url": "https://www.dazn.com/pt-PT/home",
    },
}

_FREE_RSS_SOURCES: list[tuple[str, str]] = [
    ("IT", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR "in chiaro" OR freemium) when:4d') + "&hl=it&gl=IT&ceid=IT:it"),
    ("IT", "https://www.digital-news.it/rss/"),
    ("IT", "https://www.sportintv.eu/feed/"),
    ("ES", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR "en abierto" OR "App Gratis") (NBA OR "Premier League" OR "Liga Endesa" OR LaLiga OR NFL) when:4d') + "&hl=es&gl=ES&ceid=ES:es"),
    ("BE", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratuit OR gratis OR free) ("FA Cup" OR "Coppa Italia" OR "DFB-Pokal" OR "Pro League") when:7d') + "&hl=fr&gl=BE&ceid=BE:fr"),
    ("DE", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR kostenlos OR "free-to-air") (Bundesliga OR NBA OR NFL OR "Champions League") when:4d') + "&hl=de&gl=DE&ceid=DE:de"),
]

_FREE_KW_RE = re.compile(
    r"\b(?:gratis|gratuit\w*|in\s+chiaro|en\s+abierto|app\s+gratis|free\s+on\s+dazn|freemium|kostenlos|sin\s+coste|senza\s+abbonamento|solo\s+registr\w*)\b",
    re.I,
)
_WHOLE_SLATE_RE = re.compile(
    r"\b(?:todos\s+los|toda\s+la\s+jornada|los\s+(?:cinco|diez|nueve|catorce|\d+)\s+(?:partidos|encuentros|duelos)|"
    r"all\s+(?:matches|games)|tutt[ei]\s+(?:i\s+match|le\s+partite)|boxing\s+day|christmas\s+day|navidad)\b",
    re.I,
)

_COMP_KEYWORDS_FOR_SLATE: list[tuple[str, str, str]] = [
    ("NBA", "NBA", r"\bnba\b"),
    ("Calcio", "Premier League", r"\bpremier\s+league\b"),
    ("Calcio", "FA Cup", r"\bfa\s+cup\b"),
    ("Calcio", "LaLiga", r"\blaliga\b|\bla\s+liga\b"),
    ("Calcio", "Serie A", r"\bserie\s*a\b"),
    ("Calcio", "Serie BKT", r"\bserie\s*b\b"),
    ("Calcio", "Coppa Italia", r"\bcoppa\s+italia\b"),
    ("Basket", "Liga Endesa", r"\bliga\s+endesa\b|\bacb\b"),
    ("Football Americano", "NFL", r"\bnfl\b"),
]

# Regole strutturali DAZN Freemium verificate (es. Belgio: tutte le coppe nazionali gratis su DAZN)
_STRUCTURAL_FREEMIUM: list[tuple[str, str, set[str]]] = [
    ("BE", "Calcio", {"FA Cup", "Coppa Italia", "Coppa di Germania"}),
]


def _ensure_free_channel(cfg: AppConfig, region_code: str) -> ChannelConfig:
    meta = DAZN_FREE_REGIONS[region_code]
    ch = cfg.resolve_channel(meta["channel"], country=meta["country"])
    if ch:
        return ch
    return cfg.register_dynamic_channel(
        name=meta["channel"],
        country=meta["country"],
        tz=meta["tz"],
        tier="free",
        sport_only=True,
        link=meta["link"],
        xmltv_id=f"dazn_free:{region_code.lower()}",
    )


def _to_sighting(
    cfg: AppConfig,
    ch: ChannelConfig,
    dt_utc: datetime,
    sport: str,
    comp: str,
    title: str,
    raw_txt: str,
    source_kind: str = "api_trusted",
) -> BroadcastSighting:
    dt_loc = dt_utc.astimezone(cfg.display_tz)
    return BroadcastSighting(
        channel_id=ch.id,
        channel_name=ch.name,
        country=ch.country,
        tier="free",
        sport_only=True,
        eurosport_strict=False,
        link=ch.link,
        start_utc=dt_utc,
        date_local=dt_loc.strftime("%Y-%m-%d"),
        time_local=dt_loc.strftime("%H:%M"),
        sport=sport,
        competition=comp,
        title=title,
        source_key="dazn_free_promos",
        source_kind=source_kind,  # type: ignore[arg-type]
        raw_text=raw_txt[:260],
        xmltv_previously_shown=False,
        has_live_flag=True,
        pair=extract_team_pair(title),
    )


async def fetch_free_promos(
    client: AsyncHttpClient,
    cfg: AppConfig,
    fixtures: list[Fixture],
) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    active_fx = [
        fx for fx in fixtures
        if not fx.excluded and cfg.window_start_utc <= fx.start_utc <= cfg.window_end_utc
    ]
    out: list[BroadcastSighting] = []
    seen_keys: set[tuple[str, str, str]] = set()

    def _emit(region_code: str, dt_utc: datetime, sport: str, comp: str, title: str, raw: str, kind: str = "api_trusted") -> None:
        ch = _ensure_free_channel(cfg, region_code)
        k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), title.lower())
        if k not in seen_keys:
            seen_keys.add(k)
            out.append(_to_sighting(cfg, ch, dt_utc, sport, comp, title, raw, kind))

    # 1) Regole DAZN Freemium strutturali verificate (es. Coppe nazionali gratis su DAZN Belgio)
    for fx in active_fx:
        for reg_code, sp_req, comps_req in _STRUCTURAL_FREEMIUM:
            if fx.sport == sp_req and fx.competition in comps_req:
                _emit(reg_code, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", "DAZN Freemium Cup")

    # 2) Scan parallelo dei feed RSS + pagine pubbliche DAZN
    async def _fetch_rss(region: str, url: str) -> tuple[str, list[str]]:
        xml_txt = await client.get_text(url, timeout=8.0)
        texts: list[str] = []
        if xml_txt and ("<item>" in xml_txt or "<entry>" in xml_txt):
            try:
                root = ET.fromstring(xml_txt.encode("utf-8", errors="ignore"))
                for it in root.iter():
                    tag = it.tag.split("}", 1)[-1].lower()
                    if tag not in ("item", "entry"):
                        continue
                    tit = html_lib.unescape(it.findtext("title") or "")
                    desc = html_lib.unescape(it.findtext("description") or it.findtext("summary") or "")
                    clean = BeautifulSoup(f"{tit} {desc}", "html.parser").get_text(" ", strip=True)
                    if "dazn" in clean.lower() and _FREE_KW_RE.search(clean):
                        texts.append(clean)
            except ET.ParseError:
                pass
        return region, texts

    async def _fetch_dazn_home(region: str, url: str) -> tuple[str, list[str]]:
        html = await client.get_text(url, timeout=8.0, impersonate=True)
        if not html:
            return region, []
        # Estrae blocchi attorno a "Free on DAZN" / "Gratis en DAZN" / "Gratis"
        snippets: list[str] = []
        for m in re.finditer(r"(?:free\s+on\s+dazn|gratis\s+en\s+dazn|gratis\s+su\s+dazn|gratuit\s+sur\s+dazn|freemium)", html, re.I):
            chunk = html[max(0, m.start() - 200):min(len(html), m.end() + 4000)]
            snippets.append(BeautifulSoup(chunk, "html.parser").get_text(" ", strip=True))
        return region, snippets

    rss_res, home_res = await asyncio.gather(
        asyncio.gather(*(_fetch_rss(r, u) for r, u in _FREE_RSS_SOURCES), return_exceptions=True),
        asyncio.gather(*(_fetch_dazn_home(r, meta["explore_url"]) for r, meta in DAZN_FREE_REGIONS.items()), return_exceptions=True),
    )

    by_region_texts: dict[str, list[str]] = {}
    for res in list(rss_res) + list(home_res):
        if isinstance(res, tuple):
            reg, txts = res
            by_region_texts.setdefault(reg, []).extend(txts)

    # 3) Matching intelligente contro le Fixture reali dei prossimi 3 giorni
    for reg, texts in by_region_texts.items():
        for txt in texts:
            txt_fold = norm_team(txt)
            low = txt.lower()

            # A) Match puntuale squadra A + squadra B dentro lo stesso articolo/sezione
            for fx in active_fx:
                matched_fx = False
                for k1, k2 in fx.pair_keys:
                    if len(k1) >= 4 and len(k2) >= 4 and k1 in txt_fold and k2 in txt_fold:
                        matched_fx = True
                        break
                if matched_fx:
                    _emit(reg, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", txt)

            # B) Match su intera giornata/competizione (es. "10 partidos Premier League gratis", "NBA Christmas Day 5 partidos gratis")
            if _WHOLE_SLATE_RE.search(low):
                for sp_name, comp_name, comp_re in _COMP_KEYWORDS_FOR_SLATE:
                    if re.search(comp_re, low):
                        for fx in active_fx:
                            if fx.sport == sp_name and fx.competition == comp_name:
                                _emit(reg, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", txt)

    return out, SourceReport(
        key="dazn_free_promos",
        kind="tv_source",
        raw_items=len(out),
        latency_ms=int((time.monotonic() - t0) * 1000),
    )
