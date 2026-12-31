# pipeline/tv_sources/aggregators.py
from __future__ import annotations

import asyncio
import html as html_lib
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote_plus, urljoin
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from pipeline.config import AppConfig, ChannelConfig
from pipeline.http_client import AsyncHttpClient
from pipeline.models import BroadcastSighting, SourceReport
from pipeline.text_utils import (
    classify_sport,
    extract_session_tag,
    extract_team_pair,
    extract_venue_tokens,
    has_past_year,
    translate_team_it,
)

ET_TZ = ZoneInfo("America/New_York")
UK_TZ = ZoneInfo("Europe/London")
PARIS_TZ = ZoneInfo("Europe/Paris")

FOTMOB_COUNTRIES: list[tuple[str, str]] = [
    ("it", "Italia"), ("ch", "Svizzera"), ("de", "Germania"), ("fr", "Francia"), ("gb", "Inghilterra"),
    ("es", "Spagna"), ("pt", "Portogallo"), ("be", "Belgio"), ("pl", "Polonia"),
    ("tr", "Turchia"), ("gr", "Grecia"), ("ro", "Romania"), ("rs", "Serbia"),
    ("hr", "Croazia"), ("ba", "Bosnia"), ("si", "Slovenia"), ("al", "Albania"),
    ("us", "USA"), ("ca", "Canada"), ("br", "Brasile"), ("au", "Australia"),
    ("nz", "Nuova Zelanda"), ("jp", "Giappone"), ("id", "Indonesia"),
    ("in", "India"), ("pk", "Pakistan"), ("bd", "Bangladesh"), ("lk", "Sri Lanka"),
    ("th", "Thailandia"), ("my", "Malesia"), ("sg", "Singapore"), ("mm", "Myanmar"),
    ("kr", "Corea del Sud"), ("hk", "Hong Kong"),
    ("kz", "Kazakistan"), ("tj", "Tagikistan"), ("uz", "Uzbekistan"),
    ("at", "Austria"), ("nl", "Olanda"), ("no", "Norvegia"), ("dk", "Danimarca"),
    ("se", "Svezia"), ("fi", "Finlandia"), ("is", "Islanda"), ("ie", "Irlanda"),
    ("cz", "Rep. Ceca"), ("hu", "Ungheria"), ("sk", "Slovacchia"), ("bg", "Bulgaria"),
    ("il", "Israele"), ("qa", "MENA"), ("sa", "MENA"), ("ae", "MENA"), ("eg", "MENA"),
    ("ge", "Setanta Eurasia"), ("ee", "Estonia"), ("lv", "Lettonia"), ("lt", "Lituania"),
    ("ng", "Africa"), ("za", "Africa"),
]

_FOTMOB_EXCL_DIV_RE = re.compile(
    r"\b(?:league\s+one|league\s+two|national\s+league|serie\s*d|primavera|youth\s+league|"
    r"u-?(?:17|18|19|21|23)|under\s*(?:17|18|19|21|23)|2\.?\s*bundesliga|3\.?\s*liga|regionalliga|"
    r"ligue\s*[23]|segunda\s+divisi[óo]n|laliga\s*(?:2|hypermotion)|challenger\s+pro|eerste\s+divisie|"
    r"liga\s+portugal\s*2|cymru\s+premier|welsh\s+premier|leumit\s+league|primera\s+federaci[óo]n|"
    r"i[\s-]league|wsl|nwsl|a-?league(?:\s+(?:men|women))?|major\s+arena\s+soccer|\bmasl\b)\b",
    re.I,
)
_CYMRU_CLUBS_RE = re.compile(
    r"\b(?:cardiff\s+met|barry\s+town|new\s+saints|penybont|connah'?s\s+quay|caernarfon|"
    r"bala\s+town|haverfordwest|newtown|flint\s+town|colwyn\s+bay|llanelli|briton\s+ferry)\b",
    re.I,
)

_ARCHIVE_RE = re.compile(
    r"(?:\(\s*[rRdD]\s*\)|\[\s*[rRdD]\s*\]|\b(?:replic[ah]e?|in\s+replica|differita|replay|re-?run|re-?air|as-?live|"
    r"delayed|encore|highlights?|sintesi|recap|rediff\w*|reprise|wiederholung|wdh\.?|wh\.|"
    r"powt[óo]rka|reluare|rezumat|diferido|repetici[óo]n|repeti[çc][ãa]o|z[áa]znam\w*|snimka|repriza|"
    r"eurofighters|dunk\s+the\s+halls|live\s+match|diretta\s+studio|pre-?partita|post-?partita|pre-?game|post-?game|"
    r"pre-?match|post-?match|studio|najava|uvod|pregled|analiza|emisija|classic\s+match\w*|best\s+of)\b)",
    re.I,
)

LSOTV_TARGETS: list[tuple[str, str, str]] = [
    ("cbs-sports-golazo-network", "CBS Sports Golazo", "USA"),
    ("bein-sports-xtra", "beIN SPORTS XTRA", "USA"),
    ("destination-calcio", "Destination Calcio TV", "USA"),
    ("tennis-channel", "Tennis Channel", "USA"),
    ("willow-tv", "Willow TV", "USA"),
    ("willow-extra", "Willow Xtra", "USA"),
    ("espn-plus", "ESPN+", "USA"),
    ("prime-video", "Prime Video US", "USA"),
    ("flobikes", "FloBikes", "USA"),
    ("fox", "FOX", "USA"),
    ("cbs", "CBS", "USA"),
    ("nbc", "NBC", "USA"),
    ("abc", "ABC", "USA"),
    ("the-cw", "The CW", "USA"),
    ("usa-network", "USA Network", "USA"),
    ("cbs-sports-network", "CBS Sports Network", "USA"),
    ("tnt", "TNT", "USA"),
    ("trutv", "truTV", "USA"),
    ("peacock", "Peacock", "USA"),
    ("espn", "ESPN", "USA"),
    ("espn2", "ESPN2", "USA"),
    ("espn-deportes", "ESPN Deportes", "USA"),
    ("fs1", "FS1", "USA"),
    ("fs2", "FS2", "USA"),
    ("fox-deportes", "FOX Deportes", "USA"),
    ("nba-tv", "NBA TV", "USA"),
    ("nfl-network", "NFL Network", "USA"),
    ("nhl-network", "NHL Network", "USA"),
    ("mlb-network", "MLB Network", "USA"),
    ("cbc-gem", "CBC Gem", "Canada"),
    ("tsn1", "TSN 1", "Canada"),
    ("tsn2", "TSN 2", "Canada"),
    ("tsn3", "TSN 3", "Canada"),
    ("tsn4", "TSN 4", "Canada"),
    ("tsn5", "TSN 5", "Canada"),
    ("tsn-plus", "TSN+", "Canada"),
    ("rds", "RDS", "Canada"),
    ("rds-2", "RDS2", "Canada"),
    ("rds-info", "RDS Info", "Canada"),
    ("tva-sports", "TVA Sports", "Canada"),
    ("sportsnet-one", "Sportsnet One", "Canada"),
    ("sportsnet-360", "Sportsnet 360", "Canada"),
    ("sportsnet-ontario", "Sportsnet Ontario", "Canada"),
    ("sportsnet-east", "Sportsnet East", "Canada"),
    ("sportsnet-west", "Sportsnet West", "Canada"),
    ("sportsnet-pacific", "Sportsnet Pacific", "Canada"),
    ("como-tv", "Como TV", "Italia"),
    ("bein-sports-max-4", "beIN SPORTS MAX 4", "Francia"),
    ("bein-sports-max-5", "beIN SPORTS MAX 5", "Francia"),
    ("nova-sport-1", "Nova Sport 1 CZ", "Rep. Ceca"),
    ("nova-sport-2", "Nova Sport 2 CZ", "Rep. Ceca"),
    ("tv3-sport", "TV3 Sport DK", "Danimarca"),
]

MESI_IT = {
    "gennaio": 1, "gen": 1, "febbraio": 2, "feb": 2, "marzo": 3, "mar": 3,
    "aprile": 4, "apr": 4, "maggio": 5, "mag": 5, "giugno": 6, "giu": 6,
    "luglio": 7, "lug": 7, "agosto": 8, "ago": 8, "settembre": 9, "set": 9, "sett": 9,
    "ottobre": 10, "ott": 10, "novembre": 11, "nov": 11, "dicembre": 12, "dic": 12,
}
MESI_EN = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
MESI_FR = {
    "janvier": 1, "janv": 1, "février": 2, "fevrier": 2, "févr": 2, "mars": 3,
    "avril": 4, "avr": 4, "mai": 5, "juin": 6, "juillet": 7, "juil": 7,
    "août": 8, "aout": 8, "septembre": 9, "sept": 9, "octobre": 10, "oct": 10,
    "novembre": 11, "nov": 11, "décembre": 12, "decembre": 12, "déc": 12,
}

_FR_DATE_RE = re.compile(
    r"\b(\d{1,2})(?:er)?\s+(janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[ûu]t|septembre|octobre|novembre|d[ée]cembre)(?:\s+(202\d))?\b",
    re.I,
)
_FR_TEAM_FIX: list[tuple[str, str]] = [
    ("valence", "Valencia"),
    ("barcelone", "Barcellona"),
    ("bologne", "Bologna"),
    ("milan", "Olimpia Milano"),
    ("étoile rouge belgrade", "Stella Rossa"),
    ("etoile rouge belgrade", "Stella Rossa"),
    ("etoile rouge", "Stella Rossa"),
    ("étoile rouge", "Stella Rossa"),
    ("étoile rouge de belgrade", "Stella Rossa"),
    ("olympiakos", "Olympiacos"),
    ("panathinaïkos", "Panathinaikos"),
    ("panathinaikos", "Panathinaikos"),
    ("fenerbahçe", "Fenerbahçe"),
    ("fenerbahce", "Fenerbahçe"),
    ("munich", "Bayern Munich"),
]
_FR_CHANNEL_PAT: list[tuple[str, str, str]] = [
    ("beIN SPORTS MAX 10", "Francia", r"bein\s*sports?\s*max\s*10\b"),
    ("beIN SPORTS MAX 9", "Francia", r"bein\s*sports?\s*max\s*9\b"),
    ("beIN SPORTS MAX 8", "Francia", r"bein\s*sports?\s*max\s*8\b"),
    ("beIN SPORTS MAX 7", "Francia", r"bein\s*sports?\s*max\s*7\b"),
    ("beIN SPORTS MAX 6", "Francia", r"bein\s*sports?\s*max\s*6\b"),
    ("beIN SPORTS MAX 5", "Francia", r"bein\s*sports?\s*max\s*5\b"),
    ("beIN SPORTS MAX 4", "Francia", r"bein\s*sports?\s*max\s*4\b"),
    ("beIN SPORTS 1 FR", "Francia", r"bein\s*sports?\s*1\b"),
    ("beIN SPORTS 2 FR", "Francia", r"bein\s*sports?\s*2\b"),
    ("beIN SPORTS 3 FR", "Francia", r"bein\s*sports?\s*3\b"),
    ("L'Équipe", "Francia", r"l'[ée]quipe"),
    ("Canal+ Sport 360", "Francia", r"canal\s*\+\s*sport\s*360"),
    ("Canal+ Sport", "Francia", r"canal\s*\+\s*sport\b(?!\s*360)"),
    ("Prime Video FR", "Francia", r"prime\s*video|amazon"),
    ("Eurosport 1 FR", "Francia", r"eurosport\s*1\b"),
    ("Eurosport 2 FR", "Francia", r"eurosport\s*2\b"),
]

_OA_TITLE_RE = re.compile(
    r"sport (?:oggi )?in tv|calcio in tv|guida tv|sport invernali|oggi|domani|dove vedere|orari|programma|programmazione|ciclocross|sci|slalom|salto|biathlon|curling|volley|basket|rugby|cricket|hockey|supercoppa|six kings",
    re.I,
)
_OA_SKIP_RE = re.compile(
    r"\b(?:quando\s+ricomincia|dopo\s+le\s+feste|calendario\s+completo|risultati|classifica|cronaca|pagelle|trionfa|vince|battut[oa]|buon\s+natale)\b",
    re.I,
)
_MESI_IT_PAT = r"gennaio|gen|febbraio|feb|marzo|mar|aprile|apr|maggio|mag|giugno|giu|luglio|lug|agosto|ago|settembre|sett?|ottobre|ott|novembre|nov|dicembre|dic"
_IT_DATE_RE = re.compile(rf"\b(\d{{1,2}})[°º]?\s+({_MESI_IT_PAT})(?:\s+(202\d))?\b", re.I)
_TRAILING_IT_NOISE_RE = re.compile(r"[.\-–—\s]+\b(?:diretta\s+streaming|diretta\s+tv|in\s+diretta|live\s+streaming)\s*\.?\s*$", re.I)
_LEADING_GENRE_PREFIX_RE = re.compile(
    r"^(?:basket|pallacanestro|volley|pallavolo|tennis|calcio|pallanuoto|pallamano|curling)\s+(?:femminile|maschile)\s*[,:\-–—]?\s*",
    re.I,
)
_IT_TRAILING_LEAGUE_RE = re.compile(
    r"\s+(?:saudi\s+(?:pro\s+)?league|efl\s+championship|championship|premier\s+league|"
    r"campionato\s+(?:scozzese|belga|portoghese|turco|saudita|inglese|francese|tedesco|spagnolo|olandese)|"
    r"scottish\s+premiership|liga\s+portugal|serie\s*[abc](?:\s*(?:enilive|bkt|now))?|"
    r"la\s*liga|laliga|bundesliga|ligue\s*1|eredivisie|jupiler\s+pro\s+league|"
    r"coppa\s+italia|fa\s+cup|carabao\s+cup|europa\s+league|champions\s+league|conference\s+league)\s*$",
    re.I,
)
_IT_EXCL_YOUTH_RE = re.compile(r"\b(?:campionato\s+primavera|primavera(?:\s*[12])?|u-?(?:17|18|19|21|23))\b", re.I)

_OA_CHANNEL_HINTS: list[tuple[str, str, str]] = [
    ("Rai Sport", "Italia", r"rai\s*sport"),
    ("Rai 1", "Italia", r"\brai\s*(?:1|uno)\b"),
    ("Rai 2", "Italia", r"\brai\s*(?:2|due)\b"),
    ("Rai 3", "Italia", r"\brai\s*(?:3|tre)\b"),
    ("RaiPlay Sport 1", "Italia", r"rai\s*play\s*sport\s*1"),
    ("RaiPlay Sport 2", "Italia", r"rai\s*play\s*sport\s*2"),
    ("RaiPlay", "Italia", r"rai\s*play(?!\s*sport)"),
    ("Canale 5", "Italia", r"canale\s*5"),
    ("Italia 1", "Italia", r"italia\s*1"),
    ("La7", "Italia", r"\bla\s*7\b"),
    ("TV8", "Italia", r"\btv8\b"),
    ("TV33", "Italia", r"\btv\s*33\b"),
    ("Cielo", "Italia", r"\bcielo\b"),
    ("Nove", "Italia", r"\bnove\b"),
    ("SuperTennis", "Italia", r"\bsupertennis\b"),
    ("Sportitalia", "Italia", r"\bsportitalia\b|\bsport\s*italia\b"),
    ("SoloCalcio", "Italia", r"\bsolocalcio\b|\bsolo\s*calcio\b"),
    ("ACI Sport TV", "Italia", r"aci\s*sport"),
    ("Sportface TV", "Italia", r"sportface\s*tv|sportface"),
    ("FIN TV", "Italia", r"\bfin\s*tv\b|fintv|waterpolo\s*channel"),
    ("PallamanoTV", "Italia", r"pallamano\s*tv|youtube[^.,;]{0,20}(?:figh|pallamano)"),
    ("Netflix", "Italia", r"\bnetflix\b"),
    ("RSI La 2", "Svizzera", r"rsi\s*la\s*2"),
    ("RSI La 1", "Svizzera", r"rsi\s*la\s*1"),
    ("RSI Play", "Svizzera", r"rsi\s*play|play\s*rsi"),
    ("Corriere dello Sport TV (YouTube)", "Italia", r"corriere\s+dello\s+sport"),
    ("Lega Volley Femminile (YouTube IT)", "Italia", r"(?:lega\s+volley\s+femminile|lvf)[^.,;]{0,25}youtube|youtube[^.,;]{0,25}(?:lega\s+volley|serie\s*a1)"),
    ("Sky Sport 4K", "Italia", r"sky\s*sport\s*4k|sky\s*sport\s*213"),
    ("Sky Sport Uno", "Italia", r"sky\s*sport\s*(?:uno|1)\b"),
    ("Sky Sport Calcio", "Italia", r"sky\s*sport\s*calcio"),
    ("Sky Sport Arena", "Italia", r"sky\s*sport\s*arena"),
    ("Sky Sport Basket", "Italia", r"sky\s*sport\s*(?:basket|nba)"),
    ("Sky Sport F1", "Italia", r"sky\s*sport\s*f1"),
    ("Sky Sport MotoGP", "Italia", r"sky\s*sport\s*moto\s*gp"),
    ("Sky Sport Tennis", "Italia", r"sky\s*sport\s*tennis"),
    ("Sky Sport Max", "Italia", r"sky\s*sport\s*max"),
    ("Sky Sport Mix", "Italia", r"sky\s*sport\s*mix"),
    ("Sky Sport Golf", "Italia", r"sky\s*sport\s*golf"),
    ("Eurosport 1 IT", "Italia", r"eurosport\s*1\b"),
    ("Eurosport 2 IT", "Italia", r"eurosport\s*2\b"),
    ("DAZN 1 IT", "Italia", r"dazn\s*1\b|zona\s+dazn\b"),
    ("DAZN IT", "Italia", r"\bdazn\b(?![\s_]*[1-3]\b)(?![^.,;]{0,20}(?:gratis|free|chiaro|nfl))"),
    ("DAZN 2 IT", "Italia", r"dazn\s*2\b"),
    ("DAZN 3 IT", "Italia", r"dazn\s*3\b"),
    ("DAZN App Gratis (IT)", "DAZN Free Italia", r"dazn[^.,;]{0,20}(?:gratis|free|chiaro)"),
    ("Prime Video IT", "Italia", r"prime\s*video|amazon\s+prime"),
    ("Disney+ IT", "Italia", r"disney\s*\+"),
    ("Discovery+", "Italia", r"discovery\s*\+|discovery\s+plus"),
    ("HBO Max IT", "Italia", r"hbo\s*max"),
]

_INLINE_TAIL_CH_RE = re.compile(
    r"(?:[\s,;:\-–—]+)(?:sky\s*sport(?:\s*(?:4k|uno|calcio|arena|basket|nba|f1|moto\s*gp|tennis|max|mix|golf|\d{3}|[1]))?|"
    r"dazn(?:\s*[1-3])?|eurosport\s*[12]?|rai\s*(?:sport|[1-3])|rai\s*play(?:\s*sport\s*[12]?)?|"
    r"discovery\s*\+|hbo\s*max|prime\s*video|disney\s*\+|now(?:\s*tv)?|vbtv|lba\s*tv|lnp\s*pass|sportface(?:\s*tv)?|"
    r"como\s*tv|sportitalia|solocalcio|fin\s*tv|pallamano\s*tv|netflix|youtube)\s*$",
    re.I,
)


def _make_sighting(
    cfg: AppConfig,
    ch: ChannelConfig,
    dt_utc: datetime,
    sport: str,
    competition: str,
    title: str,
    source_key: str,
    source_kind: str,
    raw_text: str,
    has_live_flag: bool = True,
) -> BroadcastSighting:
    dt_loc = dt_utc.astimezone(cfg.display_tz)
    t_clean = _TRAILING_IT_NOISE_RE.sub("", re.sub(r"\s+", " ", title).strip()).strip(" .,-–—:")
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
        competition=competition,
        title=t_clean,
        source_key=source_key,
        source_kind=source_kind,  # type: ignore[arg-type]
        raw_text=raw_text[:280],
        xmltv_previously_shown=False,
        has_live_flag=has_live_flag,
        session_tag=extract_session_tag(f"{competition} {t_clean} {raw_text}", cfg.multi_session_tokens),
        pair=extract_team_pair(t_clean, sport),
        venue_tokens=extract_venue_tokens(f"{competition} {t_clean} {raw_text}", sport),
    )


def _resolve_loose_channel(cfg: AppConfig, raw_name: str, country: str) -> ChannelConfig | None:
    low = re.sub(r"\s+", " ", (raw_name or "").strip().lower())
    if not low:
        return None

    # ── FIX 1: Parsing ESATTO balcanico PRIMA del fallback fuzzy ─────────────
    if country in ("Serbia", "Croazia", "Bosnia", "Slovenia"):
        if re.search(r"arena\s*(?:cloud|fight|1x2|tenis|tennis|adrenalin|esport|e-?sport)", low):
            return None
        if country == "Serbia" and re.search(r"\b(?:hr|cro|croatia|hrvatska|ba|bih|bosnia|si|slo|slovenia|cg|mne|montenegro|mk|macedonia|sq|kosovo)\b", low):
            return None
        if country == "Croazia" and re.search(r"\b(?:rs|srb|serbia|srbija|ba|bih|bosnia|si|slo|slovenia|cg|mne|mk)\b", low):
            return None
        if country == "Bosnia" and re.search(r"\b(?:rs|srb|serbia|srbija|hr|cro|croatia|hrvatska|si|slo|slovenia|cg|mne|mk)\b", low):
            return None
        if country == "Slovenia" and re.search(r"\b(?:rs|srb|serbia|srbija|hr|cro|croatia|hrvatska|ba|bih|bosnia|cg|mne|mk)\b", low):
            return None

        sfx = {"Serbia": "RS", "Croazia": "HR", "Bosnia": "BA", "Slovenia": "SI"}[country]
        if country != "Slovenia":
            m_p = re.search(r"\barena\s*(?:sport\s*)?(?:premium\s*([1-5])|([1-5])\s*premium)\b", low)
            if m_p:
                return cfg.resolve_channel(f"Arena Premium {m_p.group(1) or m_p.group(2)} {sfx}", country=country)
        m_as = re.search(r"\barena\s*sport\s*(10|[1-9])\b", low)
        if m_as:
            return cfg.resolve_channel(f"Arena Sport {m_as.group(1)} {sfx}", country=country)
        if country in ("Croazia", "Slovenia"):
            m_sk = re.search(r"(?:sport\s*klub|\bsk)\s*([1-6])\b", low)
            if m_sk:
                return cfg.resolve_channel(f"SportKlub {m_sk.group(1)} {sfx}", country=country)
        if country == "Croazia":
            if re.search(r"\bhrt\s*2\b", low):
                return cfg.resolve_channel("HRT 2", country=country)
            if re.search(r"\bsptv\b", low):
                return cfg.resolve_channel("SPTV", country=country)
        if country == "Bosnia":
            if re.search(r"\bbht\s*1\b", low):
                return cfg.resolve_channel("BHT 1", country=country)
            if re.search(r"\brtrs\b", low):
                return cfg.resolve_channel("RTRS", country=country)
        if country == "Slovenia" and re.search(r"tv\s*slo\s*2|slo\s*2", low):
            return cfg.resolve_channel("TV SLO 2", country=country)
        return None

    # ── FIX 2: Parsing ESATTO israeliano PRIMA del fallback fuzzy ────────────
    if country == "Israele":
        for pat, name in (
            (r"\b(?:sport\s*)?5\s*plus\b|\bsport\s*5\+", "Sport 5 Plus"),
            (r"\b(?:sport\s*)?5\s*live\b", "Sport 5 Live"),
            (r"\b(?:sport\s*)?5\s*gold\b", "Sport 5 Gold"),
            (r"\b(?:sport\s*)?5\s*stars\b", "Sport 5 Stars"),
            (r"\b(?:sport\s*5|5\s*sport|sport5|5sport)(?:\s*hd)?\s*$", "Sport 5"),
            (r"\bone\s*2\b", "ONE 2"),
            (r"\bone(?:\s*1)?(?:\s*hd|\s*il)?\s*$", "ONE"),
            (r"\bkan\s*11\b", "Kan 11"),
        ):
            if re.search(pat, low):
                return cfg.resolve_channel(name, country="Israele")
        m_il = re.search(r"\bsport\s*([1-4])(?:\s*il|\s*hd)?\s*$", low)
        if m_il:
            return cfg.resolve_channel(f"Sport {m_il.group(1)} IL", country="Israele")
        return None

    cleaned = re.sub(r"\b(?:hd|fhd|uhd|4k|sd|live|mena|en|ar|fr|es|pt|pl|ro|rs|hr|ba|si|al|ch|cz|bg|tr|nl|dk|se|no|fi|is|ee|il|id|ru)\b", " ", raw_name or "", flags=re.I)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -|/:")
    ch = cfg.resolve_channel(raw_name, country=country) or cfg.resolve_channel(cleaned, country=country)
    if ch:
        return None if cfg.is_channel_blocked(ch.name, ch.country) else ch

    if "setanta" in low:
        if country != "Setanta Eurasia" or re.search(r"\b(?:kz|kazakh\w*)\b", low):
            return None
        m_st = re.search(r"setanta\s*(?:sports?)?\s*\b([12])\b", low)
        return cfg.resolve_channel(f"Setanta Sports {m_st.group(1)} Eurasia", country="Setanta Eurasia") if m_st else None

    if country == "Portogallo":
        if "livemode" in low or "live mode" in low:
            return cfg.resolve_channel("LiveModeTV (YouTube)", country="Portogallo")
        if re.search(r"\bbtv(?:\s*1)?\b|benfica\s*tv", low):
            return cfg.resolve_channel("Benfica TV", country="Portogallo")
        if "rtp desporto 1" in low:
            return cfg.resolve_channel("RTP Desporto 1", country="Portogallo")
        if "rtp desporto 2" in low:
            return cfg.resolve_channel("RTP Desporto 2", country="Portogallo")
        if "rtp play" in low:
            return cfg.resolve_channel("RTP Play", country="Portogallo")

    if country == "Africa" and "sporty" in low:
        return cfg.resolve_channel("SportyTV (Africa)", country="Africa")

    if country == "Italia":
        if "sky sport 4k" in low:
            return cfg.resolve_channel("Sky Sport 4K", country="Italia")
        if "como tv" in low:
            return cfg.resolve_channel("Como TV", country="Italia")
        if "sportitalia" in low or "sport italia" in low:
            return cfg.resolve_channel("Sportitalia", country="Italia")
        if "solocalcio" in low or "solo calcio" in low:
            return cfg.resolve_channel("SoloCalcio", country="Italia")
        if "lab channel" in low:
            return cfg.resolve_channel("LaB Channel (Prime Video)", country="Italia")
        if "lba tv" in low or "lbatv" in low:
            return cfg.resolve_channel("LBA TV", country="Italia")
        if "lnp pass" in low:
            return cfg.resolve_channel("LNP Pass", country="Italia")
        if "vbtv" in low or "volleyball world" in low:
            return cfg.resolve_channel("VBTV", country="Italia")
        if "netflix" in low:
            return cfg.resolve_channel("Netflix", country="Italia")

    if country == "Bulgaria":
        m_ms = re.search(r"(?:max\s*sport|макс\s*спорт)\s*([1-4])\b", low)
        if m_ms:
            return cfg.resolve_channel(f"MAX Sport {m_ms.group(1)}", country="Bulgaria")

    if country == "Francia":
        m_bm = re.search(r"bein\s*sports?\s*max\s*(10|[4-9])\b", low)
        if m_bm:
            return cfg.resolve_channel(f"beIN SPORTS MAX {m_bm.group(1)}", country="Francia")
        m_bf = re.search(r"bein\s*sports?\s*([1-3])\b", low)
        if m_bf:
            return cfg.resolve_channel(f"beIN SPORTS {m_bf.group(1)} FR", country="Francia")
        if "prime video" in low or "amazon" in low:
            return cfg.resolve_channel("Prime Video FR", country="Francia")

    if country == "MENA" and "bein" in low:
        if re.search(r"digital|logos?[_-]|new[_-]bein", low):
            return None
        if re.search(r"\b(?:fta|news|open)\b", low):
            return cfg.resolve_channel("beIN SPORTS MENA FTA", country="MENA")
        m_en = re.search(r"bein\s*sports?\s*([1-3])\s*(?:english|en)\b|bein\s*sports?\s*(?:english|en)\s*([1-3])\b", low)
        if m_en:
            return cfg.resolve_channel(f"beIN SPORTS {m_en.group(1) or m_en.group(2)} English", country="MENA")
        m = re.search(r"bein\s*sports?\s*(max|xtra)?\s*(\d+)", low)
        if m:
            sub = f"{m.group(1).upper()} " if m.group(1) else ""
            return cfg.resolve_channel(f"beIN SPORTS {sub}{m.group(2)} MENA", country="MENA")

    if country == "Svizzera":
        if "rsi la 2" in low or "rsi la2" in low:
            return cfg.resolve_channel("RSI La 2", country="Svizzera")
        if "rsi la 1" in low or "rsi la1" in low:
            return cfg.resolve_channel("RSI La 1", country="Svizzera")
        if "rsi play" in low or "play rsi" in low:
            return cfg.resolve_channel("RSI Play", country="Svizzera")
        if "blue zoom" in low:
            return cfg.resolve_channel("blue Zoom", country="Svizzera")
        m_bs = re.search(r"blue\s*sport\s*([1-5])\b", low)
        if m_bs:
            return cfg.resolve_channel(f"blue Sport {m_bs.group(1)}", country="Svizzera")
        m_ms = re.search(r"my\s*sports\s*(10|[1-9])\b", low)
        if m_ms:
            return cfg.resolve_channel(f"MySports {m_ms.group(1)}", country="Svizzera")
        if "mysports" in low or "my sports" in low:
            return cfg.resolve_channel("MySports 1", country="Svizzera")
        return None

    if country == "Belgio":
        m_ps = re.search(r"play\s*sports?\s*([1-3])\b", low)
        if m_ps:
            return cfg.resolve_channel(f"Play Sports {m_ps.group(1)}", country="Belgio")
        if "vrt max" in low or "sporza" in low:
            return cfg.resolve_channel("VRT MAX", country="Belgio")

    if country == "Rep. Ceca":
        m_ncz = re.search(r"nova\s*sport\s*([1-6])\b", low)
        if m_ncz:
            return cfg.resolve_channel(f"Nova Sport {m_ncz.group(1)} CZ", country="Rep. Ceca")
        m_cp = re.search(r"canal\s*\+\s*sport\s*([2-8])\b", low)
        if m_cp:
            return cfg.resolve_channel(f"Canal+ Sport {m_cp.group(1)} CZ", country="Rep. Ceca")
        if re.search(r"canal\s*\+\s*sport\b", low):
            return cfg.resolve_channel("Canal+ Sport CZ", country="Rep. Ceca")
        if "ivysilani" in low or "ivysílání" in low or "ct sport plus" in low or "čt sport plus" in low:
            return cfg.resolve_channel("ČT sport Plus (iVysílání)", country="Rep. Ceca")

    if country == "Grecia":
        if "novasports prime" in low or "nova sports prime" in low:
            return cfg.resolve_channel("Nova Sports Prime", country="Grecia")
        if "novasports start" in low or "nova sports start" in low:
            return cfg.resolve_channel("Nova Sports Start", country="Grecia")
        if "novasports news" in low or "nova sports news" in low:
            return cfg.resolve_channel("Nova Sports News", country="Grecia")
        m_ns = re.search(r"nova\s*sports?\s*([1-6])\b", low)
        if m_ns:
            return cfg.resolve_channel(f"Nova Sports {m_ns.group(1)}", country="Grecia")

    if country == "Turchia":
        m_bt = re.search(r"bein\s*sports?\s*([1-5])\b", low)
        if m_bt:
            return cfg.resolve_channel(f"beIN SPORTS {m_bt.group(1)} TR", country="Turchia")
        if re.search(r"\bs\s*sport\s*2\b", low):
            return cfg.resolve_channel("S Sport 2", country="Turchia")
        if re.search(r"\bs\s*sport(?:\s*1)?\b", low):
            return cfg.resolve_channel("S Sport", country="Turchia")

    if country == "Islanda":
        m_sy = re.search(r"(?:s[ýy]n|st[öo][ðd]\s*2)\s*sport\s*([1-5])\b", low)
        if m_sy:
            return cfg.resolve_channel(f"Sýn Sport {m_sy.group(1)}", country="Islanda")
        if "ruv 2" in low or "rúv 2" in low:
            return cfg.resolve_channel("RÚV 2", country="Islanda")
        if "ruv" in low or "rúv" in low:
            return cfg.resolve_channel("RÚV", country="Islanda")

    if country == "Finlandia":
        for pat, name in (
            (r"viaplay\s*tv", "Viaplay TV Finland"),
            (r"viaplay\s*1\s*urheilu|v[\s-]*sport\s*1\s*suomi|sport\s*1\s*suomi", "Viaplay 1 Urheilu"),
            (r"viaplay\s*2\s*urheilu|v[\s-]*sport\s*2\s*suomi|sport\s*2\s*suomi", "Viaplay 2 Urheilu"),
            (r"viaplay\s*3\s*urheilu|v[\s-]*sport\s*\+\s*suomi", "Viaplay 3 Urheilu"),
            (r"v[\s-]*sport\s*premium", "V Sport Premium FI"),
            (r"v[\s-]*sport\s*football", "V Sport Football FI"),
            (r"v[\s-]*sport\s*golf", "V Sport Golf FI"),
            (r"v[\s-]*sport\s*vinter", "V Sport Vinter FI"),
            (r"v[\s-]*sport\s*(?:ultra|uhd)", "V Sport Ultra HD FI"),
            (r"\bviaplay\b", "Viaplay FI"),
            (r"mtv\s*katsomo|\bkatsomo\b", "MTV Katsomo"),
            (r"mtv\s*sub|\bsub\b", "MTV Sub"),
            (r"mtv\s*3\b", "MTV3"),
            (r"nelonen", "Nelonen"),
        ):
            if re.search(pat, low):
                return cfg.resolve_channel(name, country="Finlandia")
        m_mu = re.search(r"mtv\s*urheilu\s*([1-3])\b", low)
        if m_mu:
            return cfg.resolve_channel(f"MTV Urheilu {m_mu.group(1)}", country="Finlandia")
        m_vl = re.search(r"v[\s-]*sport\s*live\s*([1-5])\b", low)
        if m_vl:
            return cfg.resolve_channel(f"V Sport Live {m_vl.group(1)} FI", country="Finlandia")

    if country == "Indonesia":
        for pat, name in (
            (r"\bvidio\b|champions\s*tv", "Vidio"),
            (r"indihome|useetv", "IndiHome"),
            (r"\bantv\b", "ANTV"),
            (r"gtv\s*sports|youtube.*gtv", "GTV Sports (YouTube)"),
            (r"\bgtv\b|global\s*tv", "GTV"),
            (r"\binews\b", "iNews"),
            (r"kompas", "Kompas TV"),
            (r"\bsctv\b", "SCTV"),
            (r"indosiar", "Indosiar"),
            (r"\bmoji\b", "Moji"),
            (r"\brcti\b", "RCTI"),
            (r"tvri", "TVRI Sport"),
        ):
            if re.search(pat, low):
                return cfg.resolve_channel(name, country="Indonesia")

    if country == "India":
        for pat, name in ((r"dd\s*sports|doordarshan", "DD Sports"), (r"\bwaves\b", "WAVES OTT"), (r"zee\s*5", "ZEE5")):
            if re.search(pat, low):
                return cfg.resolve_channel(name, country="India")

    if country == "Pakistan":
        for pat, name in ((r"ptv\s*sports", "PTV Sports"), (r"\ba\s*sports\b", "A Sports"), (r"tamasha", "Tamasha"), (r"tapmad", "tapmad")):
            if re.search(pat, low):
                return cfg.resolve_channel(name, country="Pakistan")

    if country == "Bangladesh":
        if "t sports football" in low:
            return cfg.resolve_channel("T Sports Football (YouTube)", country="Bangladesh")
        if "t sports" in low or "tsports" in low:
            return cfg.resolve_channel("T Sports (YouTube)", country="Bangladesh")

    if country == "Sri Lanka" and ("channel eye" in low or "rupavahini" in low):
        return cfg.resolve_channel("Channel Eye (Rupavahini)", country="Sri Lanka")

    if country == "Thailandia":
        if "pptv" in low:
            return cfg.resolve_channel("PPTV HD 36", country="Thailandia")
        if "thairath" in low:
            return cfg.resolve_channel("Thairath TV", country="Thailandia")

    if country == "Malesia":
        if "sukan rtm" in low or "rtm sukan" in low:
            return cfg.resolve_channel("Sukan RTM", country="Malesia")
        if "tv okey" in low:
            return cfg.resolve_channel("TV Okey", country="Malesia")
        if re.search(r"\btv\s*2\b", low):
            return cfg.resolve_channel("TV2 (MY)", country="Malesia")

    if country == "Singapore":
        if "mewatch" in low:
            return cfg.resolve_channel("mewatch", country="Singapore")
        if re.search(r"channel\s*5", low):
            return cfg.resolve_channel("Channel 5 (SG)", country="Singapore")

    if country == "Myanmar" and "bundesliga" in low and "youtube" in low:
        return cfg.resolve_channel("Bundesliga (YouTube MM)", country="Myanmar")

    if country == "Corea del Sud":
        for pat, name in ((r"naver", "NAVER Sports"), (r"chzzk", "CHZZK"), (r"\bjtbc\b", "JTBC"), (r"\bkbs\s*2\b", "KBS2"), (r"\bmbc\b", "MBC"), (r"\bsbs\b", "SBS")):
            if re.search(pat, low):
                return cfg.resolve_channel(name, country="Corea del Sud")

    if country == "Hong Kong":
        for pat, name in ((r"viu\s*tv", "ViuTV"), (r"hoy\s*tv", "HOY TV"), (r"rthk", "RTHK TV 32")):
            if re.search(pat, low):
                return cfg.resolve_channel(name, country="Hong Kong")

    if country == "Giappone":
        if "abema" in low:
            return cfg.resolve_channel("ABEMA", country="Giappone")
        if "tver" in low:
            return cfg.resolve_channel("TVer", country="Giappone")
        if "nhk" in low:
            return cfg.resolve_channel("NHK General", country="Giappone")

    if country == "Kazakistan":
        if "qazsport" in low or "kazsport" in low:
            return cfg.resolve_channel("Qazsport", country="Kazakistan")
        if "qazaqstan" in low:
            return cfg.resolve_channel("Qazaqstan", country="Kazakistan")

    if country == "Tagikistan":
        if "varzish" in low:
            return cfg.resolve_channel("Varzish TV", country="Tagikistan")
        if "football" in low:
            return cfg.resolve_channel("TV Football (TJ)", country="Tagikistan")

    if country == "Uzbekistan" and ("zo'r" in low or "zor tv" in low):
        return cfg.resolve_channel("Zo'r TV", country="Uzbekistan")

    if country == "Austria":
        m_sa = re.search(r"sky\s*sport\s*austria\s*([1-7])\b", low)
        if m_sa:
            return cfg.resolve_channel(f"Sky Sport Austria {m_sa.group(1)}", country="Austria")

    if country == "Danimarca":
        if "tv3+" in low or "tv3 plus" in low:
            return cfg.resolve_channel("TV3+ DK", country="Danimarca")
        if "tv3 sport" in low:
            return cfg.resolve_channel("TV3 Sport DK", country="Danimarca")
        if "tv3 max" in low:
            return cfg.resolve_channel("TV3 MAX DK", country="Danimarca")
        if re.search(r"\btv3\b", low):
            return cfg.resolve_channel("TV3", country="Danimarca")
        if re.search(r"\bsee(?:\s*tv|\s*dk)?\b", low):
            return cfg.resolve_channel("See DK", country="Danimarca")
        if "tv 2 sport x" in low or "tv2 sport x" in low:
            return cfg.resolve_channel("TV 2 Sport X DK", country="Danimarca")
        if "tv 2 sport" in low or "tv2 sport" in low:
            return cfg.resolve_channel("TV 2 Sport DK", country="Danimarca")
        if re.search(r"\btv\s*2\b", low):
            return cfg.resolve_channel("TV 2 DK", country="Danimarca")

    if country == "Svezia":
        if "eurosport 1" in low:
            return cfg.resolve_channel("Eurosport 1 SE", country="Svezia")
        if "eurosport 2" in low:
            return cfg.resolve_channel("Eurosport 2 SE", country="Svezia")
        m_tv4l = re.search(r"(?:tv4(?:\s*sport)?|c\s*more)\s*live\s*([1-4])\b", low)
        if m_tv4l:
            return cfg.resolve_channel(f"TV4 Sport Live {m_tv4l.group(1)}", country="Svezia")
        for pat, name in (
            (r"tv4\s*fotboll|c\s*more\s*fotboll", "TV4 Fotboll"),
            (r"tv4\s*hockey|c\s*more\s*hockey", "TV4 Hockey"),
            (r"tv4\s*motor|c\s*more\s*motor", "TV4 Motor"),
            (r"tv4\s*tennis|c\s*more\s*tennis", "TV4 Tennis"),
            (r"tv4\s*play", "TV4 Play"),
            (r"sportkanalen|tv4\s*sport", "TV4 Sportkanalen"),
            (r"v[\s-]*sport\s*premium", "V Sport Premium"),
            (r"v[\s-]*sport\s*football", "V Sport Football"),
            (r"v[\s-]*sport\s*extra", "V Sport Extra"),
            (r"v[\s-]*sport\s*motor", "V Sport Motor"),
            (r"v[\s-]*sport\s*vinter", "V Sport Vinter"),
            (r"v[\s-]*sport\s*golf", "V Sport Golf"),
            (r"v[\s-]*sport\s*(?:ultra|uhd)", "V Sport Ultra HD"),
            (r"v[\s-]*sport\s*1\b", "V Sport 1 SE"),
            (r"viaplay\s*sport", "Viaplay Sport SE"),
        ):
            if re.search(pat, low):
                return cfg.resolve_channel(name, country="Svezia")

    if country in ("Estonia", "Lettonia", "Lituania"):
        m_go = re.search(r"(?:go3\s*sport|tv3\s*sport)\s*\b([1-3])\b", low)
        if not m_go:
            return None
        n = m_go.group(1)
        if country == "Estonia":
            return cfg.resolve_channel(f"Go3 Sport {n} EE", country="Estonia")
        nm = f"Go3 Sport {n}" if country == "Lettonia" else ("Go3 Sport 1 LT" if n == "1" else "")
        return cfg.resolve_channel(nm, country=country) if nm else None

    if country == "Albania":
        m_a = re.search(r"(?:art\s*sport|artmotion(?:\s*sport)?)\s*([1-6])|sport\s*([1-6])\s*ks", low)
        if m_a:
            return cfg.resolve_channel(f"Art Sport {m_a.group(1) or m_a.group(2)}", country="Albania")
        m_s = re.search(r"super\s*sport\s*([1-7])", low)
        if m_s:
            return cfg.resolve_channel(f"SuperSport {m_s.group(1)}", country="Albania")
        m_t = re.search(r"tring\s*(?:sport\s*)?([1-7])", low)
        if m_t:
            return cfg.resolve_channel(f"Tring Sport {m_t.group(1)}", country="Albania")

    if country == "Canada":
        if "tsn+" in low or "tsn plus" in low:
            return cfg.resolve_channel("TSN+", country="Canada")
        m_tsn = re.search(r"\btsn\s*([1-5])\b", low)
        if m_tsn:
            return cfg.resolve_channel(f"TSN {m_tsn.group(1)}", country="Canada")
        if "rds info" in low:
            return cfg.resolve_channel("RDS Info", country="Canada")
        if re.search(r"\brds\s*2\b", low):
            return cfg.resolve_channel("RDS2", country="Canada")
        if re.search(r"\brds\b", low):
            return cfg.resolve_channel("RDS", country="Canada")
        m_tva = re.search(r"tva\s*sports?\s*([23])\b", low)
        if m_tva:
            return cfg.resolve_channel(f"TVA Sports {m_tva.group(1)}", country="Canada")
        if "tva sport" in low:
            return cfg.resolve_channel("TVA Sports", country="Canada")
        if "sportsnet one" in low or "sn one" in low:
            return cfg.resolve_channel("Sportsnet One", country="Canada")
        if "sportsnet 360" in low or "sn 360" in low:
            return cfg.resolve_channel("Sportsnet 360", country="Canada")
        if "sportsnet" in low and "youtube" in low:
            return cfg.resolve_channel("Sportsnet (YouTube)", country="Canada")
        if "sportsnet" in low:
            return cfg.resolve_channel("Sportsnet Ontario", country="Canada")

    if country == "USA":
        if "espn+" in low or "espn plus" in low:
            return cfg.resolve_channel("ESPN+", country="USA")
        if "prime video" in low or "amazon" in low:
            return cfg.resolve_channel("Prime Video US", country="USA")
        if "flobikes" in low or "flo bikes" in low:
            return cfg.resolve_channel("FloBikes", country="USA")
        if "fandango" in low:
            return cfg.resolve_channel("Fandango at Home", country="USA")
        if "telemundo deportes ahora" in low:
            return cfg.resolve_channel("Telemundo Deportes Ahora", country="USA")
        if "tennis channel" in low:
            return cfg.resolve_channel("Tennis Channel", country="USA")
        if "willow 2" in low:
            return cfg.resolve_channel("Willow 2", country="USA")
        if "willow xtra" in low or "willow extra" in low:
            return cfg.resolve_channel("Willow Xtra", country="USA")
        if "willow" in low:
            return cfg.resolve_channel("Willow TV", country="USA")
        if "destination calcio" in low:
            return cfg.resolve_channel("Destination Calcio TV", country="USA")

    if country == "Brasile":
        if "caze" in low or "cazé" in low:
            return cfg.resolve_channel("CazéTV (YouTube)", country="Brasile")
        if "ge tv" in low or "getv" in low:
            return cfg.resolve_channel("GE TV (YouTube)", country="Brasile")
        if "jovem pan" in low:
            return cfg.resolve_channel("Jovem Pan Esportes (YouTube)", country="Brasile")
        if "romario" in low or "romário" in low:
            return cfg.resolve_channel("Romário TV (YouTube)", country="Brasile")
        if "sportynet" in low or "sporty net" in low:
            return cfg.resolve_channel("SportyNet (YouTube)", country="Brasile")

    if country == "Inghilterra":
        if "bundesliga" in low and "youtube" in low:
            return cfg.resolve_channel("Bundesliga (YouTube UK)", country="Inghilterra")
        if "iplayer" in low:
            return cfg.resolve_channel("BBC iPlayer", country="Inghilterra")

    if country == "Irlanda" and "bundesliga" in low and "youtube" in low:
        return cfg.resolve_channel("Bundesliga (YouTube IE)", country="Irlanda")

    if country == "Nuova Zelanda":
        m_snz = re.search(r"sky\s*sport\s*([1-9])\b", low)
        if m_snz:
            return cfg.resolve_channel(f"Sky Sport {m_snz.group(1)} NZ", country="Nuova Zelanda")
        if "tvnz" in low:
            return cfg.resolve_channel("TVNZ+", country="Nuova Zelanda")

    if country == "Spagna":
        if "rtve play" in low:
            return cfg.resolve_channel("RTVE Play", country="Spagna")
        if "disney" in low:
            return cfg.resolve_channel("Disney+ ES", country="Spagna")
        if "cayo" in low:
            return cfg.resolve_channel("CayoTV (YouTube)", country="Spagna")
        if "be mad" in low or "bemad" in low:
            return cfg.resolve_channel("Be Mad", country="Spagna")
        if "cuatro" in low:
            return cfg.resolve_channel("Cuatro", country="Spagna")

    return None


async def fetch_fotmob_tv_guide(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    errs: list[str] = []

    async def _one(cc: str, country: str) -> list[BroadcastSighting]:
        local: list[BroadcastSighting] = []
        url = f"https://www.fotmob.com/it/tv-guide/{cc}"
        html = await client.get_text(url, timeout=10.0, impersonate=True)
        if not html:
            if url in client.last_errors:
                errs.append(client.last_errors[url])
            return local
        nd = BeautifulSoup(html, "html.parser").find("script", id="__NEXT_DATA__")
        if not nd or not nd.string:
            return local
        try:
            fallback = ((json.loads(nd.string).get("props") or {}).get("pageProps") or {}).get("fallback") or {}
        except json.JSONDecodeError:
            return local
        tv_groups = fallback.get(f"tvguide-groups:{cc}") or next(
            (v for k, v in fallback.items() if k.startswith("tvguide-groups:") and isinstance(v, dict)),
            None,
        )
        if not isinstance(tv_groups, dict):
            return local
        for leagues in tv_groups.values():
            if not isinstance(leagues, list):
                continue
            for lg in leagues:
                comp_name = str(lg.get("leagueName") or "Calcio").strip()
                if re.search(r"\bfirst\s+division\s+a\b|\bcampionato\s+belga\b", comp_name, re.I):
                    comp_name = "Jupiler Pro League"
                if cfg.global_block_re.search(comp_name) or _FOTMOB_EXCL_DIV_RE.search(comp_name):
                    continue
                for mt in lg.get("matches") or []:
                    utc_s = str(mt.get("utcTime") or "").strip()
                    h_raw = str((mt.get("home") or {}).get("name") or "").strip()
                    a_raw = str((mt.get("away") or {}).get("name") or "").strip()
                    if not h_raw or not a_raw or "T" not in utc_s:
                        continue
                    if comp_name == "Premier League" and _CYMRU_CLUBS_RE.search(f"{h_raw} {a_raw}"):
                        continue
                    try:
                        dt_utc = datetime.fromisoformat(utc_s.replace("Z", "+00:00")).astimezone(timezone.utc)
                    except ValueError:
                        continue
                    if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                        continue
                    title = f"{translate_team_it(h_raw)} - {translate_team_it(a_raw)}"
                    raw_chans = [
                        it if isinstance(it, str) else str(it.get("name") or it.get("channelName") or "")
                        for ck in ("channels", "tv", "tvs", "tvChannels", "broadcasters")
                        if isinstance(mt.get(ck), list)
                        for it in mt.get(ck)
                    ]
                    seen_ch: set[str] = set()
                    for raw_ch in raw_chans:
                        ch = _resolve_loose_channel(cfg, raw_ch, country)
                        if not ch or ch.id in seen_ch or cfg.is_channel_blocked(ch.name, ch.country):
                            continue
                        seen_ch.add(ch.id)
                        local.append(_make_sighting(cfg, ch, dt_utc, "Calcio", comp_name, title, "fotmob_tv", "api_trusted", f"{comp_name} {title}", True))
        return local

    chunks = await asyncio.gather(*(_one(cc, c) for cc, c in FOTMOB_COUNTRIES), return_exceptions=True)
    for ch_list in chunks:
        if isinstance(ch_list, list):
            out.extend(ch_list)
    return out, SourceReport(key="fotmob_tv", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if not out and errs else "")


# ── NUOVO: tv-sports.fr/basket/ (solo dirette, per NBA/Eurolega su beIN FR) ──
def _norm_fr_team(name: str) -> str:
    n = re.sub(r"[\u2600-\u27bf\U0001f300-\U0001faff✨⭐]+", " ", name or "")
    n = re.sub(r"\s+", " ", n).strip(" -–—.,:")
    low = n.lower()
    for fr_k, it_v in _FR_TEAM_FIX:
        if low == fr_k:
            return it_v
    return translate_team_it(n)


async def fetch_tv_sports_fr_basket(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    url = "https://tv-sports.fr/basket/"
    html = await client.get_text(url, timeout=12.0, headers={"Accept-Language": "fr-FR,fr;q=0.9"}, impersonate=True)
    if not html or len(html) < 500:
        err = client.last_errors.get(url, "")
        return out, SourceReport(key="tv_sports_fr", kind="tv_source", raw_items=0, latency_ms=int((time.monotonic() - t0) * 1000), error=err)

    sp = BeautifulSoup(html, "html.parser")
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in sp.get_text("\n").splitlines() if ln.strip()]
    now_fr = cfg.now_local.astimezone(PARIS_TZ)
    cur_date: date | None = None
    seen_sig: set[tuple[str, str, str]] = set()

    for i, ln in enumerate(lines):
        low = ln.lower()
        md = _FR_DATE_RE.search(low)
        if md and len(ln) <= 55 and not re.search(r"\b\d{1,2}h\d{2}\b", low):
            m_num = MESI_FR.get(md.group(2).lower())
            if m_num:
                yr = int(md.group(3)) if md.group(3) else (now_fr.year + (1 if now_fr.month == 12 and m_num == 1 else 0))
                try:
                    cur_date = date(yr, m_num, int(md.group(1)))
                except ValueError:
                    pass
            continue

        if cur_date is None:
            continue

        mt = re.search(r"\b(\d{1,2})h(\d{2})\b", low)
        if not mt:
            continue
        if "direct" not in low or re.search(r"\brediff\w*|\bmagazine\b|\bstreaming\b", low):
            continue

        hh, mm = int(mt.group(1)), int(mt.group(2))
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            continue

        chunk: list[str] = []
        for off in range(1, 8):
            if i + off >= len(lines):
                break
            nxt = lines[i + off]
            if re.search(r"\b\d{1,2}h\d{2}\b", nxt.lower()) or (_FR_DATE_RE.search(nxt.lower()) and len(nxt) <= 55):
                break
            chunk.append(nxt)
        if not chunk:
            continue

        joined = " | ".join(chunk)
        joined_low = joined.lower()
        if re.search(r"\b(?:rediff\w*|magazine|ncaa)\b", joined_low):
            continue

        comp_hint = "Basket"
        for c_ln in chunk:
            mc = re.search(r"basket\s*[·•:\-]\s*([A-Za-zÀ-ÿ0-9\s]+)", c_ln, re.I)
            if mc:
                c_raw = re.sub(r"[\u2600-\u27bf\U0001f300-\U0001faff]+", "", mc.group(1)).strip()
                if c_raw:
                    comp_hint = "Eurolega" if "euroligue" in c_raw.lower() else c_raw
                break

        matchup_raw = next(
            (c for c in chunk if re.search(r"\s+[–—-]\s+|\s+vs\.?\s+", c, re.I) and "basket" not in c.lower()),
            "",
        )
        if not matchup_raw:
            continue
        parts = re.split(r"\s+[–—-]\s+|\s+vs\.?\s+", matchup_raw, maxsplit=1, flags=re.I)
        if len(parts) != 2:
            continue
        ev_title = f"{_norm_fr_team(parts[0])} - {_norm_fr_team(parts[1])}"
        if _ARCHIVE_RE.search(f"{comp_hint} {ev_title}") or cfg.global_block_re.search(f"{comp_hint} {ev_title}"):
            continue

        dt_utc = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=PARIS_TZ).astimezone(timezone.utc)
        if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
            continue

        sport = "NBA" if comp_hint.upper() == "NBA" else "Basket"
        ch_hits: list[ChannelConfig] = []
        for ch_name, ch_country, pat in _FR_CHANNEL_PAT:
            if re.search(pat, joined_low):
                ch = cfg.resolve_channel(ch_name, country=ch_country)
                if ch and ch.id not in {x.id for x in ch_hits} and not cfg.is_channel_blocked(ch.name, ch.country):
                    ch_hits.append(ch)
        for ch in ch_hits:
            sig = (dt_utc.strftime("%Y-%m-%d %H:%M"), ch.id, ev_title.lower()[:32])
            if sig in seen_sig:
                continue
            seen_sig.add(sig)
            out.append(_make_sighting(cfg, ch, dt_utc, sport, comp_hint, ev_title, "tv_sports_fr", "editorial", f"{comp_hint} {ev_title} {joined}", True))

    return out, SourceReport(key="tv_sports_fr", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


async def fetch_livesportsontv(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    errs: list[str] = []
    now_et = cfg.now_local.astimezone(ET_TZ)

    async def _one(slug: str, ch_name: str, country: str) -> list[BroadcastSighting]:
        local: list[BroadcastSighting] = []
        ch = cfg.resolve_channel(ch_name, country=country)
        if not ch or cfg.is_channel_blocked(ch.name, ch.country):
            return local
        url = f"https://www.livesportsontv.com/channel/{slug}"
        html = await client.get_text(url, timeout=10.0, headers={"Accept-Language": "en-US,en;q=0.9"}, impersonate=True)
        if not html:
            if url in client.last_errors:
                errs.append(client.last_errors[url])
            return local
        lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(html, "html.parser").get_text("\n").splitlines() if x.strip()]
        cur_date: date | None = None
        for i, ln in enumerate(lines):
            low = ln.lower()
            if low == "today":
                cur_date = now_et.date()
                continue
            if low == "tomorrow":
                cur_date = (now_et + timedelta(days=1)).date()
                continue
            md = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\b", low) or re.search(
                r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\b", low
            )
            if md and len(ln) < 30:
                g1, g2 = md.group(1), md.group(2)
                m_num, d_num = (MESI_EN[g2], int(g1)) if g1.isdigit() else (MESI_EN[g1], int(g2))
                cur_date = date(now_et.year + (1 if now_et.month == 12 and m_num == 1 else 0), m_num, d_num)
                continue
            if cur_date is None:
                continue
            mt = re.match(r"^(\d{1,2}):(\d{2})\s*(am|pm)?$", low)
            if not mt:
                continue
            hh, mm = int(mt.group(1)), int(mt.group(2))
            if mt.group(3) == "pm" and hh != 12:
                hh += 12
            elif mt.group(3) == "am" and hh == 12:
                hh = 0
            chunk: list[str] = []
            for off in range(1, 6):
                if i + off >= len(lines):
                    break
                nxt = lines[i + off]
                if re.match(r"^\d{1,2}:\d{2}\s*(?:am|pm)?$", nxt, re.I) or nxt.lower() in ("today", "tomorrow", "live"):
                    break
                chunk.append(nxt)
            if not chunk:
                continue
            if len(chunk) >= 3 and re.match(r"^(?:vs\.?|v|@|x|×|-|–)$", chunk[1].strip(), re.I):
                ev_title = f"{chunk[0]} - {chunk[2]}"
            else:
                ev_title = next((c for c in chunk if re.search(r"\bvs\.?\b|\s-\s|\s@\s", c.lower()) or len(c) >= 5), "")
            comp_hint = next((c for c in chunk if c != ev_title and len(c) < 45), "")
            full = f"{ev_title} {comp_hint}".strip()
            if not ev_title or _ARCHIVE_RE.search(full) or cfg.global_block_re.search(full) or has_past_year(full, cfg.now_local):
                continue
            sport = classify_sport(full, full, True, cfg.sports, ch.name)
            if not sport:
                continue
            dt_utc = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ET_TZ).astimezone(timezone.utc)
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            has_live = bool(cfg.global_live_re.search(full))
            local.append(_make_sighting(cfg, ch, dt_utc, sport, comp_hint or sport, ev_title, "livesportsontv", "api_trusted", full, has_live))
        return local

    chunks = await asyncio.gather(*(_one(*t) for t in LSOTV_TARGETS), return_exceptions=True)
    for ch_list in chunks:
        if isinstance(ch_list, list):
            out.extend(ch_list)
    return out, SourceReport(key="livesportsontv", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if not out and errs else "")


# ── TrillerTV / Willow (auto-discovery senza URL 404!) ───────────────────────
def _walk_ldjson_events(node: Any, out: list[tuple[str, str, str]], depth: int = 0) -> None:
    if depth > 10:
        return
    if isinstance(node, list):
        for item in node:
            _walk_ldjson_events(item, out, depth + 1)
    elif isinstance(node, dict):
        tp = str(node.get("@type") or "").lower()
        name = str(node.get("name") or "").strip()
        start = str(node.get("startDate") or "").strip()
        desc = str(node.get("description") or "").strip()
        if name and start and "T" in start and ("event" in tp or "broadcast" in tp):
            out.append((name, start, desc))
        for v in node.values():
            if isinstance(v, (dict, list)):
                _walk_ldjson_events(v, out, depth + 1)


async def fetch_trillertv_willow(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    willow_ch = cfg.resolve_channel("Willow TV", country="USA")
    if not willow_ch:
        return out, SourceReport(key="trillertv_willow", kind="tv_source", raw_items=0, latency_ms=0)

    seed_urls = ["https://www.trillertv.com/schedule/cricket/", "https://www.trillertv.com/"]
    seed_pages = await asyncio.gather(*(client.get_text(u, timeout=10.0, impersonate=True) for u in seed_urls), return_exceptions=True)
    extra_urls: list[str] = []
    html_docs: list[str] = []
    for base_u, html in zip(seed_urls, seed_pages):
        if isinstance(html, str) and len(html) >= 400:
            html_docs.append(html)
            if base_u.endswith("/"):
                for a_el in BeautifulSoup(html, "html.parser").find_all("a", href=True):
                    href = str(a_el["href"]).strip()
                    txt_a = a_el.get_text(" ", strip=True).lower()
                    if ("willow" in href.lower() or "willow" in txt_a) and "/vl/" in href.lower():
                        full_u = urljoin(base_u, href)
                        if full_u not in extra_urls:
                            extra_urls.append(full_u)

    if extra_urls:
        ex_pages = await asyncio.gather(*(client.get_text(u, timeout=10.0, impersonate=True) for u in extra_urls[:2]), return_exceptions=True)
        html_docs.extend(h for h in ex_pages if isinstance(h, str) and len(h) >= 400)

    seen_sig: set[tuple[str, str]] = set()
    now_et = cfg.now_local.astimezone(ET_TZ).date()
    for html in html_docs:
        sp = BeautifulSoup(html, "html.parser")
        ld_evs: list[tuple[str, str, str]] = []
        for sc in sp.find_all("script", type=re.compile(r"ld\+json", re.I)):
            raw = sc.string or sc.get_text() or ""
            if not raw.strip():
                continue
            try:
                _walk_ldjson_events(json.loads(raw), ld_evs)
            except Exception:
                continue

        for name, start_s, desc in ld_evs:
            if not re.search(r"cricket|big\s+bash|\bbbl\b|\bt20|test|willow", f"{name} {desc}", re.I):
                continue
            if _ARCHIVE_RE.search(f"{name} {desc}") or cfg.global_block_re.search(name) or has_past_year(name, cfg.now_local):
                continue
            try:
                dt_utc = datetime.fromisoformat(start_s.replace("Z", "+00:00")).astimezone(timezone.utc)
            except ValueError:
                continue
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            clean_name = re.sub(r"^(?:big\s+bash\s+league\s+202\d[-/]\d{2},?\s*match\s*\d+:?\s*)", "", name, flags=re.I).strip()
            k = (dt_utc.strftime("%Y-%m-%d %H:%M"), clean_name.lower()[:40])
            if k not in seen_sig:
                seen_sig.add(k)
                comp_h = "Big Bash League" if "big bash" in f"{name} {desc}".lower() else "Cricket"
                out.append(_make_sighting(cfg, willow_ch, dt_utc, "Cricket", comp_h, clean_name, "trillertv_willow", "api_trusted", f"{name} {desc}", True))

        if not ld_evs:
            txt_lines = [re.sub(r"\s+", " ", ln).strip() for ln in sp.get_text("\n").splitlines() if ln.strip()]
            for i, ln in enumerate(txt_lines):
                m_air = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\s+(\d{1,2})\s*\|\s*(\d{1,2}):(\d{2})\s*(am|pm)\b", ln.lower())
                if not m_air:
                    continue
                mo, dy = MESI_EN[m_air.group(1)], int(m_air.group(2))
                hh, mm = int(m_air.group(3)), int(m_air.group(4))
                if m_air.group(5) == "pm" and hh != 12:
                    hh += 12
                elif m_air.group(5) == "am" and hh == 12:
                    hh = 0
                yr = now_et.year + (1 if now_et.month == 12 and mo == 1 else 0)
                try:
                    dt_utc = datetime(yr, mo, dy, hh, mm, tzinfo=ET_TZ).astimezone(timezone.utc)
                except ValueError:
                    continue
                if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                    continue
                blk = " ".join(txt_lines[i + 1:min(len(txt_lines), i + 4)])
                if not blk or _ARCHIVE_RE.search(blk) or cfg.global_block_re.search(blk):
                    continue
                ev_t = re.sub(r"^(?:big\s+bash\s+league\s+202\d[-/]\d{2},?\s*match\s*\d+:?\s*)", "", blk, flags=re.I)
                ev_t = re.split(r"\s+(?:Willow|Channel:|Category:)\b", ev_t, maxsplit=1, flags=re.I)[0].strip(" -–—:.")
                if len(ev_t) < 6:
                    continue
                k = (dt_utc.strftime("%Y-%m-%d %H:%M"), ev_t.lower()[:40])
                if k not in seen_sig:
                    seen_sig.add(k)
                    comp_h = "Big Bash League" if "big bash" in blk.lower() else "Cricket"
                    out.append(_make_sighting(cfg, willow_ch, dt_utc, "Cricket", comp_h, ev_t, "trillertv_willow", "api_trusted", blk, True))

    return out, SourceReport(key="trillertv_willow", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


def _split_oa_event_and_channels(rest: str) -> tuple[str, str]:
    m_par = re.search(r"\(([^)]+)\)\s*\.?$", rest)
    if m_par and any(re.search(pat, m_par.group(1), re.I) for _, _, pat in _OA_CHANNEL_HINTS):
        return rest[:m_par.start()].strip(), m_par.group(1).strip()
    m_dash = re.search(r"\s+[-–—]\s+([^-–—]+)$", rest)
    if m_dash and any(re.search(pat, m_dash.group(1), re.I) for _, _, pat in _OA_CHANNEL_HINTS):
        return rest[:m_dash.start()].strip(), m_dash.group(1).strip()
    m_su = re.search(r"\b(?:su|in\s+streaming\s+su|diretta\s+tv\s+su|canale)\s+([^,;.]+)", rest, re.I)
    if m_su:
        return rest[:m_su.start()].strip(" -–—.,"), m_su.group(1).strip()
    parts = [p.strip(" .") for p in rest.split(",")]
    if len(parts) >= 2 and any(re.search(pat, parts[-1], re.I) for _, _, pat in _OA_CHANNEL_HINTS):
        split_at = len(parts) - 1
        while split_at > 1 and any(re.search(pat, parts[split_at - 1], re.I) for _, _, pat in _OA_CHANNEL_HINTS):
            split_at -= 1
        return ", ".join(parts[:split_at]).strip(), ", ".join(parts[split_at:]).strip()
    stripped = rest
    removed: list[str] = []
    for _ in range(4):
        m_tail = _INLINE_TAIL_CH_RE.search(stripped)
        if not m_tail:
            break
        removed.append(m_tail.group(0).strip(" ,;:-–—"))
        stripped = stripped[:m_tail.start()].strip(" ,;:-–—")
    if removed and len(stripped) >= 5:
        return stripped, ", ".join(reversed(removed))
    return rest, rest


def _extract_article_date_from_html(body: str, cfg: AppConfig, fallback: date | None = None) -> date | None:
    sp = BeautifulSoup(body, "html.parser")
    hdr_parts: list[str] = []
    if sp.title and sp.title.string:
        hdr_parts.append(sp.title.string)
    h1 = sp.find("h1")
    if h1:
        hdr_parts.append(h1.get_text(" ", strip=True))
    m_d = _IT_DATE_RE.search(" ".join(hdr_parts).lower())
    if m_d:
        m_num = MESI_IT[m_d.group(2).lower()]
        yr = int(m_d.group(3)) if m_d.group(3) else (cfg.now_local.year + (1 if cfg.now_local.month == 12 and m_num == 1 else 0))
        try:
            return date(yr, m_num, int(m_d.group(1)))
        except ValueError:
            pass
    for meta_prop in ("article:published_time", "og:updated_time"):
        m_el = sp.find("meta", property=meta_prop)
        if m_el and m_el.get("content"):
            try:
                return datetime.fromisoformat(str(m_el["content"])[:19].replace("Z", "+00:00")).date()
            except ValueError:
                pass
    t_el = sp.find("time")
    if t_el and t_el.get("datetime"):
        try:
            return datetime.fromisoformat(str(t_el["datetime"])[:19].replace("Z", "+00:00")).date()
        except ValueError:
            pass
    return fallback


def _parse_italian_guide_html(
    cfg: AppConfig,
    art_date: date | None,
    body: str,
    source_key: str,
    *,
    require_verified_date: bool = False,
) -> list[BroadcastSighting]:
    out: list[BroadcastSighting] = []
    if len(body) < 180:
        return out
    eff_date = _extract_article_date_from_html(body, cfg, art_date)
    if eff_date is None:
        return out
    if require_verified_date and not (cfg.window_start_local.date() <= eff_date <= cfg.window_end_local.date()):
        return out

    sp = BeautifulSoup(body, "html.parser")
    art = sp.find("article") or sp
    for br in art.find_all("br"):
        br.replace_with("\n")
    cur_date = eff_date
    for el in art.find_all(["p", "li", "h2", "h3", "tr"]):
        if el.find(["p", "li"]):
            continue
        for raw_ln in el.get_text(" ").splitlines():
            ln = re.sub(r"\s+", " ", raw_ln).strip()
            md_ln = _IT_DATE_RE.search(ln.lower())
            if md_ln and len(ln) <= 45 and not re.search(r"\b\d{1,2}[.:]\d{2}\b", ln):
                m_num = MESI_IT[md_ln.group(2).lower()]
                yr = int(md_ln.group(3)) if md_ln.group(3) else (cur_date.year + (1 if cur_date.month == 12 and m_num == 1 else 0))
                try:
                    cur_date = date(yr, m_num, int(md_ln.group(1)))
                except ValueError:
                    pass
                continue
            low_ln = ln.lower()
            if "replica" in low_ln or "live match" in low_ln or ("differita" in low_ln and "diretta" not in low_ln):
                continue
            mt = re.match(r"^(?:ore\s+|dalle\s+|circa\s+)?(\d{1,2})[.:](\d{2})\s*[,:\-–—]?\s+(.+)$", ln, re.I)
            if not mt:
                continue
            hh, mm, rest = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue

            raw_ev_desc, ch_txt = _split_oa_event_and_channels(rest)
            raw_ev_desc = _TRAILING_IT_NOISE_RE.sub("", raw_ev_desc).strip(" -–—.,:()")
            if raw_ev_desc.count(")") > raw_ev_desc.count("("):
                raw_ev_desc = raw_ev_desc.replace(")", "").strip()
            if raw_ev_desc.count("(") > raw_ev_desc.count(")"):
                raw_ev_desc = raw_ev_desc.replace("(", "").strip()
            ch_low = ch_txt.lower()
            if not raw_ev_desc or _ARCHIVE_RE.search(raw_ev_desc) or _IT_EXCL_YOUTH_RE.search(raw_ev_desc) or cfg.global_block_re.search(raw_ev_desc) or has_past_year(raw_ev_desc, cfg.now_local):
                continue
            sport = classify_sport(raw_ev_desc, raw_ev_desc, False, cfg.sports)
            if not sport and re.search(r"como\s*tv|sportitalia|solocalcio", ch_low):
                sport = "Calcio"
            if not sport and re.search(r"\bvbtv\b|volleyball\s*world|lega\s+volley", ch_low):
                sport = classify_sport(f"Volley {raw_ev_desc}", f"Volley {raw_ev_desc}", False, cfg.sports)
            if not sport and "pallamanotv" in ch_low:
                sport = classify_sport(f"Pallamano {raw_ev_desc}", f"Pallamano {raw_ev_desc}", False, cfg.sports)
            if not sport and "sardinia cup" in raw_ev_desc.lower():
                sport = "Pallanuoto"
            if not sport:
                continue
            ev_desc = _LEADING_GENRE_PREFIX_RE.sub("", raw_ev_desc).strip(" -–—.,:()")
            ev_desc = _IT_TRAILING_LEAGUE_RE.sub("", ev_desc).strip(" -–—.,:()")
            if ev_desc.lower() in (sport.lower(), "femminile", "maschile", "") or len(re.findall(r"[a-zA-Z0-9À-ÿ]{3,}", ev_desc)) < 2:
                continue
            dt_utc = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=cfg.display_tz).astimezone(timezone.utc)
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            for ch_name, ch_country, pat in _OA_CHANNEL_HINTS:
                if re.search(pat, ch_low):
                    ch = cfg.resolve_channel(ch_name, country=ch_country)
                    if ch and not cfg.is_channel_blocked(ch.name, ch.country):
                        out.append(_make_sighting(cfg, ch, dt_utc, sport, sport, ev_desc, source_key, "editorial", ln, True))
    return out


async def fetch_oasport_rss(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
    feed_urls = ("https://www.oasport.it/tag/sport-in-tv-oggi/feed/", "https://www.oasport.it/tag/sport-in-tv/feed/")
    rss_xmls = await asyncio.gather(*(client.get_text(u, timeout=10.0, impersonate=True) for u in feed_urls), return_exceptions=True)
    errs = [client.last_errors[u] for u in feed_urls if u in client.last_errors]

    articles: list[tuple[str, date, str]] = []
    seen_urls: set[str] = set()
    for xml_txt in rss_xmls:
        if not isinstance(xml_txt, str) or "<item>" not in xml_txt:
            continue
        try:
            root = ET.fromstring(xml_txt.encode("utf-8", errors="ignore"))
        except ET.ParseError:
            continue
        for it in root.findall("./channel/item")[:12]:
            link = (it.findtext("link") or "").strip().split("#")[0]
            tit = html_lib.unescape(it.findtext("title") or "")
            if not link or link in seen_urls or not _OA_TITLE_RE.search(tit) or _OA_SKIP_RE.search(tit):
                continue
            seen_urls.add(link)
            try:
                pub_dt = parsedate_to_datetime(it.findtext("pubDate") or "").astimezone(cfg.display_tz)
            except Exception:
                continue
            if (cfg.now_local.date() - pub_dt.date()).days > 2:
                continue
            m_d = _IT_DATE_RE.search(tit.lower())
            art_date = pub_dt.date()
            if m_d:
                m_num = MESI_IT[m_d.group(2).lower()]
                yr = int(m_d.group(3)) if m_d.group(3) else (pub_dt.year + (1 if pub_dt.month == 12 and m_num == 1 else 0))
                try:
                    art_date = date(yr, m_num, int(m_d.group(1)))
                except ValueError:
                    pass
            body = it.findtext("c:encoded", namespaces=ns) or ""
            articles.append((link, art_date, body))

    async def _fill(item: tuple[str, date, str]) -> tuple[date, str]:
        link, art_date, body = item
        return art_date, body if len(body) >= 300 else ((await client.get_text(link, timeout=8.0, impersonate=True)) or body)

    filled = await asyncio.gather(*(_fill(a) for a in articles[:10]), return_exceptions=True)
    for res in filled:
        if isinstance(res, tuple):
            out.extend(_parse_italian_guide_html(cfg, res[0], res[1], "oasport_rss"))

    return out, SourceReport(key="oasport_rss", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if not out and errs else "")


async def fetch_it_extra_guides(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
    rss_urls = (
        "https://www.sportface.it/feed/",
        "https://www.volleynews.it/feed/",
        "https://sport.periodicodaily.com/feed/",
        "https://news.google.com/rss/search?q=" + quote_plus('site:goal.com/it "Guida TV" "COMO TV" OR SPORTITALIA when:2d') + "&hl=it&gl=IT&ceid=IT:it",
    )
    index_urls = (
        "https://sport.periodicodaily.com/",
        "https://www.virgilio.it/sport/",
        "https://www.goal.com/it/notizie",
    )

    rss_xmls, idx_htmls = await asyncio.gather(
        asyncio.gather(*(client.get_text(u, timeout=9.0, impersonate=True) for u in rss_urls), return_exceptions=True),
        asyncio.gather(*(client.get_text(u, timeout=9.0, impersonate=True) for u in index_urls), return_exceptions=True),
    )
    errs = [client.last_errors[u] for u in (*rss_urls, *index_urls) if u in client.last_errors]
    articles: list[tuple[str, date | None, str, bool]] = []
    seen_u: set[str] = set()

    for xml_txt in rss_xmls:
        if not isinstance(xml_txt, str) or "<item>" not in xml_txt:
            continue
        try:
            root = ET.fromstring(xml_txt.encode("utf-8", errors="ignore"))
        except ET.ParseError:
            continue
        for it in root.findall("./channel/item")[:30]:
            tit = html_lib.unescape(it.findtext("title") or "")
            link = (it.findtext("link") or "").strip().split("#")[0]
            if not link or link in seen_u:
                continue
            if not _OA_TITLE_RE.search(tit) or not re.search(r"in\s+tv|guida\s+tv|programma|programmazione|dirette|dove\s+veder|palinsesto", tit, re.I):
                continue
            try:
                pub_dt = parsedate_to_datetime(it.findtext("pubDate") or "").astimezone(cfg.display_tz)
            except Exception:
                continue
            is_vn = "volleynews.it" in link.lower()
            is_goal = "goal.com" in link.lower() or "guida tv" in tit.lower()
            if (cfg.now_local.date() - pub_dt.date()).days > (4 if is_vn else 2):
                continue
            m_d = _IT_DATE_RE.search(tit.lower())
            art_date = pub_dt.date()
            if m_d:
                m_num = MESI_IT[m_d.group(2).lower()]
                yr = int(m_d.group(3)) if m_d.group(3) else (pub_dt.year + (1 if pub_dt.month == 12 and m_num == 1 else 0))
                try:
                    art_date = date(yr, m_num, int(m_d.group(1)))
                except ValueError:
                    pass
            if not (cfg.window_start_local.date() <= art_date <= cfg.window_end_local.date()) and not is_vn and not is_goal:
                continue
            seen_u.add(link)
            body = it.findtext("c:encoded", namespaces=ns) or ""
            articles.append((link, art_date, body, not is_vn))

    for base_url, html in zip(index_urls, idx_htmls):
        if not isinstance(html, str) or len(html) < 400:
            continue
        sp = BeautifulSoup(html, "html.parser")
        for a_el in sp.find_all("a", href=True):
            txt = re.sub(r"\s+", " ", a_el.get_text(" ", strip=True)).strip()
            href = urljoin(base_url, str(a_el["href"])).split("#")[0]
            if not href or href in seen_u or not re.search(r"sport[\s-]+(?:oggi[\s-]+)?in[\s-]+tv|guida[\s-]+tv.*calcio|programmazione", f"{txt} {href}", re.I):
                continue
            m_d = _IT_DATE_RE.search(f"{txt} {href}".lower())
            art_date = None
            if m_d:
                m_num = MESI_IT[m_d.group(2).lower()]
                yr = int(m_d.group(3)) if m_d.group(3) else (cfg.now_local.year + (1 if cfg.now_local.month == 12 and m_num == 1 else 0))
                try:
                    art_date = date(yr, m_num, int(m_d.group(1)))
                except ValueError:
                    pass
            if art_date is not None and not (cfg.window_start_local.date() <= art_date <= cfg.window_end_local.date()):
                continue
            seen_u.add(href)
            articles.append((href, art_date, "", "goal.com" not in href.lower()))

    async def _fill(item: tuple[str, date | None, str, bool]) -> tuple[date | None, str, bool]:
        link, art_date, body, req_v = item
        return art_date, body if len(body) >= 300 else ((await client.get_text(link, timeout=8.0, impersonate=True)) or body), req_v

    filled = await asyncio.gather(*(_fill(a) for a in articles[:16]), return_exceptions=True)
    for res in filled:
        if isinstance(res, tuple):
            out.extend(_parse_italian_guide_html(cfg, res[0], res[1], "it_extra_guides", require_verified_date=res[2]))
    return out, SourceReport(key="it_extra_guides", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if not out and errs else "")


async def fetch_all_tv_aggregators(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[BroadcastSighting], list[SourceReport]]:
    (fm, fm_rep), (ls, ls_rep), (tw, tw_rep), (oa, oa_rep), (ex, ex_rep), (fr, fr_rep) = await asyncio.gather(
        fetch_fotmob_tv_guide(client, cfg),
        fetch_livesportsontv(client, cfg),
        fetch_trillertv_willow(client, cfg),
        fetch_oasport_rss(client, cfg),
        fetch_it_extra_guides(client, cfg),
        fetch_tv_sports_fr_basket(client, cfg),
    )
    return fm + ls + tw + oa + ex + fr, [fm_rep, ls_rep, tw_rep, oa_rep, ex_rep, fr_rep]
