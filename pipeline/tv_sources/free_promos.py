# pipeline/tv_sources/free_promos.py
from __future__ import annotations

import asyncio
import html as html_lib
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from pipeline.config import AppConfig, ChannelConfig
from pipeline.http_client import AsyncHttpClient
from pipeline.models import BroadcastSighting, Fixture, SourceReport
from pipeline.text_utils import extract_team_pair, norm_text_spaced

# Paesi monitorati per DAZN Freemium / "en abierto" / "vê grátis" / "B Free!"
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
    ("IT", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/it-IT/news (gratis OR gratuita OR "in chiaro" OR FreeZone OR "B Free") when:10d') + "&hl=it&gl=IT&ceid=IT:it"),
    ("ES", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/es-ES/news (gratis OR "ver gratis" OR "en abierto" OR "App Gratis") when:10d') + "&hl=es&gl=ES&ceid=ES:es"),
    ("PT", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/pt-PT/news (grátis OR gratis OR gratuito OR gratuitamente OR "Boxing Week") when:10d') + "&hl=pt-PT&gl=PT&ceid=PT:pt-150"),
    ("BE", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/fr-BE/news (gratuit OR gratis OR free OR "FA Cup") when:10d') + "&hl=fr&gl=BE&ceid=BE:fr"),
    ("DE", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/de-DE/news (gratis OR kostenlos OR "free") when:10d') + "&hl=de&gl=DE&ceid=DE:de"),
    ("FR", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/fr-FR/news (gratuit OR "en clair" OR free) when:10d') + "&hl=fr&gl=FR&ceid=FR:fr"),
    ("GB", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/en-GB/news (free OR "free-to-air" OR "watch free") when:10d') + "&hl=en-GB&gl=GB&ceid=GB:en"),
    ("CA", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/en-CA/news (free OR "watch free" OR gratis) when:10d') + "&hl=en-CA&gl=CA&ceid=CA:en"),
    ("IT", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR "in chiaro" OR "modalità gratuita" OR freemium OR "B Free" OR "FreeZone") when:10d') + "&hl=it&gl=IT&ceid=IT:it"),
    ("IT", "https://news.google.com/rss/search?q=" + quote_plus('site:digital-news.it DAZN ("modalità gratuita" OR gratis OR "in chiaro" OR "B Free") when:10d') + "&hl=it&gl=IT&ceid=IT:it"),
    ("IT", "https://news.google.com/rss/search?q=" + quote_plus('DAZN ("Serie B" OR "Serie BKT") (gratis OR "in chiaro" OR gratuita OR "B Free") when:10d') + "&hl=it&gl=IT&ceid=IT:it"),
    ("IT", "https://www.digital-news.it/rss/"),
    ("IT", "https://www.sportintv.eu/feed/"),
    ("ES", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR "ver gratis" OR "en abierto" OR "App Gratis") (NBA OR "Premier League" OR "Liga Endesa" OR LaLiga OR NFL OR "Pro League") when:7d') + "&hl=es&gl=ES&ceid=ES:es"),
    ("BE", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratuit OR gratis OR free) ("FA Cup" OR "Coppa Italia" OR "DFB-Pokal" OR "Pro League") when:7d') + "&hl=fr&gl=BE&ceid=BE:fr"),
    ("BE", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR free) ("FA Cup" OR "Coppa Italia" OR "Pro League" OR "DFB-Pokal") when:7d') + "&hl=nl&gl=BE&ceid=BE:nl"),
    ("DE", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR kostenlos OR "free-to-air") (Bundesliga OR NBA OR NFL OR "Champions League") when:7d') + "&hl=de&gl=DE&ceid=DE:de"),
    ("PT", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR grátis OR gratuitamente OR "vê grátis" OR aberto) ("Premier League" OR "todos os jogos" OR LaLiga OR NBA OR NFL) when:10d') + "&hl=pt-PT&gl=PT&ceid=PT:pt-150"),
    ("CA", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (free OR gratis) (NCAA OR "college football" OR bowl OR NFL) when:7d') + "&hl=en-CA&gl=CA&ceid=CA:en"),
    ("FR", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratuit OR "en clair" OR free) (Ligue OR NFL OR NBA OR Serie) when:7d') + "&hl=fr&gl=FR&ceid=FR:fr"),
    ("GB", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (free OR "free-to-air") (Serie OR NFL OR NBA OR boxing OR football) when:7d') + "&hl=en-GB&gl=GB&ceid=GB:en"),
]

_SPECIAL_CHANNELS_RSS: list[tuple[str, str, str, str, str]] = [
    ("Italia", "Lega Volley Femminile (YouTube IT)", "https://news.google.com/rss/search?q=" + quote_plus('("Serie A1" OR "Lega Volley Femminile") (YouTube OR gratis OR "in chiaro") when:7d') + "&hl=it&gl=IT&ceid=IT:it", r"youtube|gratis|in\s+chiaro", "free"),
    ("Italia", "Rai Sport", "https://news.google.com/rss/search?q=" + quote_plus('("Coppa Italia SuperLega" OR "SuperLega") ("Rai Sport" OR RaiSport) when:7d') + "&hl=it&gl=IT&ceid=IT:it", r"rai\s*sport", "free"),
    ("Italia", "PallamanoTV", "https://news.google.com/rss/search?q=" + quote_plus('(PallamanoTV OR "Pallamano TV" OR FIGH) (diretta OR gratis OR YouTube) when:7d') + "&hl=it&gl=IT&ceid=IT:it", r"pallamano\s*tv|figh|diretta|youtube", "free"),
    ("Italia", "Corriere dello Sport TV (YouTube)", "https://news.google.com/rss/search?q=" + quote_plus('"Corriere dello Sport" (YouTube OR diretta OR Supercoppa) when:14d') + "&hl=it&gl=IT&ceid=IT:it", r"youtube|diretta|supercoppa", "free"),
    ("Italia", "Prime Video IT", "https://news.google.com/rss/search?q=" + quote_plus('"Prime Video" NBA (diretta OR "prima serata" OR orari OR Rockets OR Lakers OR Thunder OR Knicks OR Celtics) when:10d') + "&hl=it&gl=IT&ceid=IT:it", r"prime\s*video|amazon", "pay"),
    ("Spagna", "CayoTV (YouTube)", "https://news.google.com/rss/search?q=" + quote_plus('(CayoTV OR "Cayo TV") NFL when:10d') + "&hl=es&gl=ES&ceid=ES:es", r"cayo\s*tv|nfl", "free"),
    ("Spagna", "Cuatro", "https://news.google.com/rss/search?q=" + quote_plus('(Cuatro OR "Be Mad" OR Mediaset) NFL "en abierto" when:10d') + "&hl=es&gl=ES&ceid=ES:es", r"cuatro|be\s*mad|nfl", "free"),
    ("Spagna", "Be Mad", "https://news.google.com/rss/search?q=" + quote_plus('"Be Mad" NFL when:10d') + "&hl=es&gl=ES&ceid=ES:es", r"be\s*mad|nfl", "free"),
    ("Brasile", "GE TV (YouTube)", "https://news.google.com/rss/search?q=" + quote_plus('("GE TV" OR CazéTV OR CazeTV) NFL when:7d') + "&hl=pt-BR&gl=BR&ceid=BR:pt-419", r"ge\s*tv|nfl", "free"),
    ("Giappone", "ABEMA", "https://news.google.com/rss/search?q=" + quote_plus('ABEMA (NFL OR "Sunday Night Football" OR "Serie A" OR "Jupiler" OR "Liga Portugal") when:14d') + "&hl=en-US&gl=US&ceid=US:en", r"abema|nfl|serie\s*a|jupiler|portugal", "free"),
    ("Nuova Zelanda", "TVNZ+", "https://news.google.com/rss/search?q=" + quote_plus('("TVNZ+" OR TVNZ) NFL free when:10d') + "&hl=en-NZ&gl=NZ&ceid=NZ:en", r"tvnz|nfl", "free"),
    ("Inghilterra", "BBC iPlayer", "https://news.google.com/rss/search?q=" + quote_plus('"BBC iPlayer" URC rugby when:10d') + "&hl=en-GB&gl=GB&ceid=GB:en", r"iplayer|urc|rugby", "free"),
    ("Inghilterra", "S4C", "https://news.google.com/rss/search?q=" + quote_plus('S4C URC rugby live when:10d') + "&hl=en-GB&gl=GB&ceid=GB:en", r"s4c|urc|rugby", "free"),
    ("Grecia", "ERT 2", "https://news.google.com/rss/search?q=" + quote_plus('(ERT2 OR ERT) NFL when:10d') + "&hl=en&gl=GR&ceid=GR:en", r"ert|nfl", "free"),
    ("Francia", "L'Équipe", "https://news.google.com/rss/search?q=" + quote_plus('"L\'Équipe" NFL direct gratuit when:10d') + "&hl=fr&gl=FR&ceid=FR:fr", r"equipe|nfl", "free"),
    ("Rep. Ceca", "ČT sport Plus (iVysílání)", "https://news.google.com/rss/search?q=" + quote_plus('("iVysílání" OR "ČT sport Plus") (MS U20 OR hokej) when:10d') + "&hl=cs&gl=CZ&ceid=CZ:cs", r"ivys|čt\s*sport|u20|hokej", "free"),
]

_FREE_KW_RE = re.compile(
    r"\b(?:gratis|gr[áa]tis|gratuitamente|gratuit\w*|modalit[àa]\s+gratuit\w*|a\s+titolo\s+gratuito|"
    r"in\s+chiaro|en\s+abierto|ver\s+gratis|v[êe]\s+gr[áa]tis|b\s+free|aberto|app\s+gratis|"
    r"free\s+on\s+dazn|free\s+game\s+of\s+the\s+week|free-to-air|freemium|kostenlos|sin\s+coste|"
    r"senza\s+abbonamento|solo\s+registr\w*|\bfree\b)\b",
    re.I,
)
_FREE_NEG_RE = re.compile(
    r"\b(?:non\s+(?:è|sono)\s+gratis|no\s+(?:es|son)\s+gratis|n[ãa]o\s+(?:é|s[ãa]o)\s+gr[áa]tis|"
    r"solo\s+con\s+abbonamento|apenas\s+subscritores|solo\s+suscriptores|paid\s+only|niet\s+gratis)\b",
    re.I,
)
_WHOLE_SLATE_RE = re.compile(
    r"\b(?:todos\s+los\s+partidos|toda\s+la\s+jornada|todos\s+os\s+jogos|toda\s+a\s+jornada|"
    r"duas\s+jornadas\s+completas|dos\s+jornadas\s+completas|jornada\s+completa|"
    r"gratuitamente\s+todos|all\s+(?:matches|games|fixtures)|"
    r"tutt[ei]\s+(?:i\s+match|le\s+partite|gli\s+incontri))\b",
    re.I,
)

_COMP_KEYWORDS_FOR_SLATE: list[tuple[str, str, str]] = [
    ("NBA", "NBA", r"\bnba\b"),
    ("Football Americano", "NFL", r"\bnfl\b"),
    ("Calcio", "Premier League", r"\bpremier\s+league\b"),
    ("Calcio", "FA Cup", r"\bfa\s+cup\b"),
    ("Calcio", "LaLiga", r"\blaliga\b|\bla\s+liga\b"),
    ("Calcio", "Liga Portugal", r"\bliga\s+portugal\b"),
    ("Calcio", "Serie A", r"\bserie\s*a\b"),
    ("Calcio", "Serie BKT", r"\bserie\s*b\b"),
    ("Calcio", "Coppa Italia", r"\bcoppa\s+italia\b"),
    ("Basket", "Liga Endesa", r"\bliga\s+endesa\b|\bacb\b"),
    ("Pallavolo", "Serie A1 Femminile", r"\bserie\s*a1\b"),
    ("Pallavolo", "SuperLega", r"\bsuperlega\b"),
    ("Pallavolo", "Coppa Italia SuperLega", r"\bcoppa\s+italia\s+superlega\b"),
]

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
    tier: str = "free",
) -> BroadcastSighting:
    dt_loc = dt_utc.astimezone(cfg.display_tz)
    return BroadcastSighting(
        channel_id=ch.id,
        channel_name=ch.name,
        country=ch.country,
        tier=tier,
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


def _team_match_tokens(fx: Fixture) -> list[tuple[str, str]]:
    h = norm_text_spaced(fx.home)
    a = norm_text_spaced(fx.away)
    out: list[tuple[str, str]] = []
    if len(h) >= 4 and len(a) >= 4:
        out.append((h, a))
    h_short = (
        h.replace("manchester ", "man ").replace("nottingham ", "")
        .replace(" city", "").replace(" town", "").replace(" united", "")
        .replace(" rovers", "").replace(" wanderers", "")
        .replace("tottenham", "spurs").replace("wolverhampton", "wolves")
        .replace("c d ", "").strip()
    )
    a_short = (
        a.replace("manchester ", "man ").replace("nottingham ", "")
        .replace(" city", "").replace(" town", "").replace(" united", "")
        .replace(" rovers", "").replace(" wanderers", "")
        .replace("tottenham", "spurs").replace("wolverhampton", "wolves")
        .replace("c d ", "").strip()
    )
    if len(h_short) >= 4 and len(a_short) >= 4 and (h_short, a_short) not in out:
        out.append((h_short, a_short))
    return out


def _pair_in_spaced_text(spaced_txt: str, fx_tokens: list[tuple[str, str]]) -> bool:
    for h_tok, a_tok in fx_tokens:
        if re.search(rf"\b{re.escape(h_tok)}\b", spaced_txt) and re.search(rf"\b{re.escape(a_tok)}\b", spaced_txt):
            return True
    return False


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
    fx_tokens_map: dict[str, list[tuple[str, str]]] = {fx.id: _team_match_tokens(fx) for fx in active_fx}
    out: list[BroadcastSighting] = []
    seen_keys: set[tuple[str, str, str]] = set()

    def _emit_ch(
        ch: ChannelConfig,
        dt_utc: datetime,
        sport: str,
        comp: str,
        title: str,
        raw: str,
        kind: str = "api_trusted",
        tier: str | None = None,
    ) -> None:
        k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), title.lower())
        if k not in seen_keys:
            seen_keys.add(k)
            out.append(_to_sighting(cfg, ch, dt_utc, sport, comp, title, raw, kind, tier or ch.tier))

    def _emit(region_code: str, dt_utc: datetime, sport: str, comp: str, title: str, raw: str, kind: str = "api_trusted") -> None:
        _emit_ch(_ensure_free_channel(cfg, region_code), dt_utc, sport, comp, title, raw, kind, tier="free")

    for fx in active_fx:
        for reg_code, sp_req, comps_req in _STRUCTURAL_FREEMIUM:
            if fx.sport == sp_req and fx.competition in comps_req:
                _emit(reg_code, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", "DAZN Freemium Cup")
        if fx.sport == "Pallavolo" and fx.competition == "Serie A1 Femminile":
            ch_mondo = cfg.resolve_channel("Lega Volley Femminile (YouTube Mondo)", country="Italia")
            if ch_mondo:
                _emit_ch(ch_mondo, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", "LVF YouTube Mondo (free)", tier="free")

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
                    if kw_re.search(clean) and not _FREE_NEG_RE.search(clean):
                        texts.append(clean)
            except ET.ParseError:
                pass
        return region, texts

    async def _fetch_dazn_home(region: str, url: str) -> tuple[str, list[str]]:
        html = await client.get_text(url, timeout=8.0, impersonate=True)
        if not html:
            return region, []
        snippets: list[str] = []
        for m in re.finditer(r"(?:free\s+on\s+dazn|ver\s+gratis|gratis\s+en\s+dazn|v[êe]\s+gr[áa]tis|gratis\s+su\s+dazn|gratuit\s+sur\s+dazn|gr[áa]tis\s+na\s+dazn|b\s+free|freemium)", html, re.I):
            chunk = html[max(0, m.start() - 200):min(len(html), m.end() + 4000)]
            snippets.append(BeautifulSoup(chunk, "html.parser").get_text(" ", strip=True))
        return region, snippets

    rss_res, home_res, spec_res = await asyncio.gather(
        asyncio.gather(*(_fetch_rss(r, u) for r, u in _FREE_RSS_SOURCES), return_exceptions=True),
        asyncio.gather(*(_fetch_dazn_home(r, meta["explore_url"]) for r, meta in DAZN_FREE_REGIONS.items()), return_exceptions=True),
        asyncio.gather(*(
            _fetch_rss(f"{country}|{ch_name}|{tier_s}", u, require_dazn=False, kw_re=re.compile(pat, re.I))
            for country, ch_name, u, pat, tier_s in _SPECIAL_CHANNELS_RSS
        ), return_exceptions=True),
    )

    by_region_texts: dict[str, list[str]] = {}
    for res in list(rss_res) + list(home_res):
        if isinstance(res, tuple):
            reg, txts = res
            by_region_texts.setdefault(reg, []).extend(txts)

    for reg, texts in by_region_texts.items():
        for txt in texts:
            spaced_txt = norm_text_spaced(txt)
            for fx in active_fx:
                if _pair_in_spaced_text(spaced_txt, fx_tokens_map[fx.id]):
                    _emit(reg, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", txt)

            for sent in re.split(r"[.!?\n]+", txt):
                sent_low = sent.lower()
                if not _FREE_KW_RE.search(sent_low) or _FREE_NEG_RE.search(sent_low):
                    continue
                if "dazn" not in txt.lower():
                    continue
                if not _WHOLE_SLATE_RE.search(sent_low):
                    continue
                for sp_name, comp_name, comp_re in _COMP_KEYWORDS_FOR_SLATE:
                    if re.search(comp_re, sent_low):
                        for fx in active_fx:
                            if fx.sport == sp_name and fx.competition == comp_name:
                                _emit(reg, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", sent)

    for res in spec_res:
        if not isinstance(res, tuple):
            continue
        key, txts = res
        country, ch_name, tier_s = key.split("|", 2)
        ch = cfg.resolve_channel(ch_name, country=country)
        if not ch:
            continue
        for txt in txts:
            spaced_txt = norm_text_spaced(txt)
            for fx in active_fx:
                if _pair_in_spaced_text(spaced_txt, fx_tokens_map[fx.id]):
                    _emit_ch(ch, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", txt, kind="editorial", tier=tier_s)

    return out, SourceReport(
        key="dazn_free_promos",
        kind="tv_source",
        raw_items=len(out),
        latency_ms=int((time.monotonic() - t0) * 1000),
    )
