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
    "CA": {
        "country": "DAZN Free Canada",
        "channel": "DAZN App Gratis (CA)",
        "tz": "America/Toronto",
        "link": "https://www.dazn.com/en-CA/home",
        "explore_url": "https://www.dazn.com/en-CA/home",
    },
    "FR": {
        "country": "DAZN Free Francia",
        "channel": "DAZN App Gratis (FR)",
        "tz": "Europe/Paris",
        "link": "https://www.dazn.com/fr-FR/home",
        "explore_url": "https://www.dazn.com/fr-FR/home",
    },
    "GB": {
        "country": "DAZN Free UK",
        "channel": "DAZN App Gratis (UK)",
        "tz": "Europe/London",
        "link": "https://www.dazn.com/en-GB/home",
        "explore_url": "https://www.dazn.com/en-GB/home",
    },
}

_FREE_RSS_SOURCES: list[tuple[str, str]] = [
    ("IT", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR "in chiaro" OR freemium) when:5d') + "&hl=it&gl=IT&ceid=IT:it"),
    ("IT", "https://www.digital-news.it/rss/"),
    ("IT", "https://www.sportintv.eu/feed/"),
    ("ES", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR "en abierto" OR "App Gratis") (NBA OR "Premier League" OR "Liga Endesa" OR LaLiga OR NFL) when:5d') + "&hl=es&gl=ES&ceid=ES:es"),
    ("BE", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratuit OR gratis OR free) ("FA Cup" OR "Coppa Italia" OR "DFB-Pokal" OR "Pro League") when:7d') + "&hl=fr&gl=BE&ceid=BE:fr"),
    ("DE", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR kostenlos OR "free-to-air") (Bundesliga OR NBA OR NFL OR "Champions League") when:5d') + "&hl=de&gl=DE&ceid=DE:de"),
    ("PT", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR grátis OR aberto) ("Premier League" OR LaLiga OR NBA OR NFL) when:5d') + "&hl=pt-PT&gl=PT&ceid=PT:pt-150"),
    ("CA", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (free OR gratis) (NCAA OR "college football" OR bowl OR NFL) when:7d') + "&hl=en-CA&gl=CA&ceid=CA:en"),
    ("FR", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratuit OR "en clair" OR free) (Ligue OR NFL OR NBA OR Serie) when:5d') + "&hl=fr&gl=FR&ceid=FR:fr"),
    ("GB", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (free OR "free-to-air") (Serie OR NFL OR NBA OR boxing OR football) when:5d') + "&hl=en-GB&gl=GB&ceid=GB:en"),
]

# RSS aggiuntivi per canali gratuiti non-DAZN (YouTube / OTT pubblici)
_SPECIAL_FREE_CHANNELS_RSS: list[tuple[str, str, str, str]] = [
    ("Italia", "Lega Volley Femminile (YouTube IT)", "https://news.google.com/rss/search?q=" + quote_plus('("Serie A1" OR "Lega Volley Femminile") (YouTube OR gratis OR "in chiaro") when:7d') + "&hl=it&gl=IT&ceid=IT:it", r"youtube|gratis|in\s+chiaro"),
    ("Italia", "Corriere dello Sport TV (YouTube)", "https://news.google.com/rss/search?q=" + quote_plus('"Corriere dello Sport" (YouTube OR diretta OR Supercoppa) when:14d') + "&hl=it&gl=IT&ceid=IT:it", r"youtube|diretta|supercoppa"),
    ("Spagna", "CayoTV (YouTube)", "https://news.google.com/rss/search?q=" + quote_plus('(CayoTV OR "Cayo TV") NFL when:10d') + "&hl=es&gl=ES&ceid=ES:es", r"cayo\s*tv|nfl"),
    ("Spagna", "Cuatro", "https://news.google.com/rss/search?q=" + quote_plus('(Cuatro OR "Be Mad" OR Mediaset) NFL "en abierto" when:10d') + "&hl=es&gl=ES&ceid=ES:es", r"cuatro|be\s*mad|nfl"),
    ("Spagna", "Be Mad", "https://news.google.com/rss/search?q=" + quote_plus('"Be Mad" NFL when:10d') + "&hl=es&gl=ES&ceid=ES:es", r"be\s*mad|nfl"),
    ("Brasile", "GE TV (YouTube)", "https://news.google.com/rss/search?q=" + quote_plus('("GE TV" OR CazéTV OR CazeTV) NFL when:7d') + "&hl=pt-BR&gl=BR&ceid=BR:pt-419", r"ge\s*tv|nfl"),
    ("Nuova Zelanda", "TVNZ+", "https://news.google.com/rss/search?q=" + quote_plus('("TVNZ+" OR TVNZ) NFL free when:10d') + "&hl=en-NZ&gl=NZ&ceid=NZ:en", r"tvnz|nfl"),
    ("Inghilterra", "BBC iPlayer", "https://news.google.com/rss/search?q=" + quote_plus('"BBC iPlayer" URC rugby when:10d') + "&hl=en-GB&gl=GB&ceid=GB:en", r"iplayer|urc|rugby"),
    ("Inghilterra", "S4C", "https://news.google.com/rss/search?q=" + quote_plus('S4C URC rugby live when:10d') + "&hl=en-GB&gl=GB&ceid=GB:en", r"s4c|urc|rugby"),
    ("Grecia", "ERT 2", "https://news.google.com/rss/search?q=" + quote_plus('(ERT2 OR ERT) NFL when:10d') + "&hl=en&gl=GR&ceid=GR:en", r"ert|nfl"),
    ("Francia", "L'Équipe", "https://news.google.com/rss/search?q=" + quote_plus('"L\'Équipe" NFL direct gratuit when:10d') + "&hl=fr&gl=FR&ceid=FR:fr", r"equipe|nfl"),
    ("Rep. Ceca", "ČT sport Plus (iVysílání)", "https://news.google.com/rss/search?q=" + quote_plus('("iVysílání" OR "ČT sport Plus") (MS U20 OR hokej) when:10d') + "&hl=cs&gl=CZ&ceid=CZ:cs", r"ivys|čt\s*sport|u20|hokej"),
]

_FREE_KW_RE = re.compile(
    r"\b(?:gratis|gr[áa]tis|gratuit\w*|in\s+chiaro|en\s+abierto|aberto|app\s+gratis|free\s+on\s+dazn|"
    r"free-to-air|freemium|kostenlos|sin\s+coste|senza\s+abbonamento|solo\s+registr\w*|\bfree\b)\b",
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

    def _emit_ch(ch: ChannelConfig, dt_utc: datetime, sport: str, comp: str, title: str, raw: str, kind: str = "api_trusted") -> None:
        k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), title.lower())
        if k not in seen_keys:
            seen_keys.add(k)
            out.append(_to_sighting(cfg, ch, dt_utc, sport, comp, title, raw, kind))

    def _emit(region_code: str, dt_utc: datetime, sport: str, comp: str, title: str, raw: str, kind: str = "api_trusted") -> None:
        _emit_ch(_ensure_free_channel(cfg, region_code), dt_utc, sport, comp, title, raw, kind)

    # 1) Regole strutturali verificate
    for fx in active_fx:
        for reg_code, sp_req, comps_req in _STRUCTURAL_FREEMIUM:
            if fx.sport == sp_req and fx.competition in comps_req:
                _emit(reg_code, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", "DAZN Freemium Cup")
        # Serie A1 Femminile Volley: TUTTE le gare gratis su YouTube Lega Volley nel mondo
        if fx.sport == "Pallavolo" and fx.competition == "Serie A1 Femminile":
            ch_mondo = cfg.resolve_channel("Lega Volley Femminile (YouTube Mondo)", country="Italia")
            if ch_mondo:
                _emit_ch(ch_mondo, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", "LVF YouTube Mondo (free)")

    # 2) Scan parallelo RSS DAZN Free + canali gratuiti speciali + home DAZN
    async def _fetch_rss(region: str, url: str, require_dazn: bool = True, kw_re: re.Pattern[str] = _FREE_KW_RE) -> tuple[str, list[str]]:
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
                    if require_dazn and "dazn" not in clean.lower():
                        continue
                    if kw_re.search(clean):
                        texts.append(clean)
            except ET.ParseError:
                pass
        return region, texts

    async def _fetch_dazn_home(region: str, url: str) -> tuple[str, list[str]]:
        html = await client.get_text(url, timeout=8.0, impersonate=True)
        if not html:
            return region, []
        snippets: list[str] = []
        for m in re.finditer(r"(?:free\s+on\s+dazn|gratis\s+en\s+dazn|gratis\s+su\s+dazn|gratuit\s+sur\s+dazn|gr[áa]tis\s+na\s+dazn|freemium)", html, re.I):
            chunk = html[max(0, m.start() - 200):min(len(html), m.end() + 4000)]
            snippets.append(BeautifulSoup(chunk, "html.parser").get_text(" ", strip=True))
        return region, snippets

    rss_res, home_res, spec_res = await asyncio.gather(
        asyncio.gather(*(_fetch_rss(r, u) for r, u in _FREE_RSS_SOURCES), return_exceptions=True),
        asyncio.gather(*(_fetch_dazn_home(r, meta["explore_url"]) for r, meta in DAZN_FREE_REGIONS.items()), return_exceptions=True),
        asyncio.gather(*(
            _fetch_rss(f"{country}|{ch_name}", u, require_dazn=False, kw_re=re.compile(pat, re.I))
            for country, ch_name, u, pat in _SPECIAL_FREE_CHANNELS_RSS
        ), return_exceptions=True),
    )

    by_region_texts: dict[str, list[str]] = {}
    for res in list(rss_res) + list(home_res):
        if isinstance(res, tuple):
            reg, txts = res
            by_region_texts.setdefault(reg, []).extend(txts)

    # 3) Matching DAZN Free per regione contro le fixture reali
    for reg, texts in by_region_texts.items():
        for txt in texts:
            txt_fold = norm_team(txt)
            # Match puntuale squadra A + squadra B
            for fx in active_fx:
                if any(len(k1) >= 4 and len(k2) >= 4 and k1 in txt_fold and k2 in txt_fold for k1, k2 in fx.pair_keys):
                    _emit(reg, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", txt)

            # Match su intera giornata / promo Christmas Day / Boxing Day (controllato per singola frase!)
            for sent in re.split(r"[.!?\n]+", txt):
                sent_low = sent.lower()
                if not (_FREE_KW_RE.search(sent_low) or "dazn" in sent_low):
                    continue
                if not _WHOLE_SLATE_RE.search(sent_low):
                    continue
                for sp_name, comp_name, comp_re in _COMP_KEYWORDS_FOR_SLATE:
                    if re.search(comp_re, sent_low):
                        for fx in active_fx:
                            if fx.sport == sp_name and fx.competition == comp_name:
                                _emit(reg, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", sent)

    # 4) Matching news canali gratuiti speciali (LVF YT IT, CdS YT, CayoTV, Cuatro, Be Mad, GE TV, TVNZ+, BBC iPlayer, S4C, ERT2, L'Équipe, ČT sport Plus)
    for res in spec_res:
        if not isinstance(res, tuple):
            continue
        key, txts = res
        country, ch_name = key.split("|", 1)
        ch = cfg.resolve_channel(ch_name, country=country)
        if not ch:
            continue
        for txt in txts:
            txt_fold = norm_team(txt)
            for fx in active_fx:
                if any(len(k1) >= 4 and len(k2) >= 4 and k1 in txt_fold and k2 in txt_fold for k1, k2 in fx.pair_keys):
                    _emit_ch(ch, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", txt, kind="editorial")

    return out, SourceReport(
        key="dazn_free_promos",
        kind="tv_source",
        raw_items=len(out),
        latency_ms=int((time.monotonic() - t0) * 1000),
    )
