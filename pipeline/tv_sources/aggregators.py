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
from urllib.parse import quote_plus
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
from pipeline.tv_sources.eu_guides import fetch_all_eu_guides

ET_TZ = ZoneInfo("America/New_York")
UK_TZ = ZoneInfo("Europe/London")

FOTMOB_COUNTRIES: list[tuple[str, str]] = [
    ("it", "Italia"), ("ch", "Svizzera"), ("de", "Germania"), ("fr", "Francia"), ("gb", "Inghilterra"),
    ("es", "Spagna"), ("pt", "Portogallo"), ("be", "Belgio"), ("pl", "Polonia"),
    ("tr", "Turchia"), ("gr", "Grecia"), ("cy", "Cipro"), ("il", "Israele"),
    ("ro", "Romania"), ("rs", "Serbia"), ("hr", "Croazia"), ("ba", "Bosnia"),
    ("al", "Albania"), ("xk", "Kosovo"), ("si", "Slovenia"), ("me", "Montenegro"),
    ("mk", "Macedonia del Nord"), ("md", "Moldavia"), ("lu", "Lussemburgo"),
    ("is", "Islanda"), ("ee", "Estonia"), ("ru", "Russia"), ("az", "Azerbaigian"),
    ("us", "USA"), ("ca", "Canada"), ("br", "Brasile"), ("au", "Australia"),
    ("nz", "Nuova Zelanda"), ("jp", "Giappone"),
    ("at", "Austria"), ("nl", "Olanda"), ("no", "Norvegia"), ("dk", "Danimarca"),
    ("se", "Svezia"), ("fi", "Finlandia"), ("ie", "Irlanda"), ("cz", "Rep. Ceca"),
    ("hu", "Ungheria"), ("sk", "Slovacchia"), ("bg", "Bulgaria"),
    ("qa", "MENA"), ("sa", "MENA"), ("ae", "MENA"), ("eg", "MENA"),
    ("ge", "Setanta Eurasia"),
    ("lv", "Lettonia"), ("lt", "Lituania"),
    ("ci", "Africa"), ("cm", "Africa"), ("sn", "Africa"), ("gh", "Africa"),
    ("ke", "Africa"), ("ng", "Africa"), ("za", "Africa"), ("bj", "Africa"),
    ("ml", "Africa"), ("bw", "Africa"), ("mz", "Africa"), ("ao", "Africa"),
    ("gm", "Africa"), ("gn", "Africa"), ("bf", "Africa"), ("ga", "Africa"),
    ("cg", "Africa"), ("cd", "Africa"), ("ir", "Asia"), ("af", "Asia"),
]

_FOTMOB_EXCL_DIV_RE = re.compile(
    r"\b(?:league\s+one|league\s+two|national\s+league|serie\s*d|primavera|youth\s+league|"
    r"u-?(?:17|18|19|21|23)|under\s*(?:17|18|19|21|23)|2\.?\s*bundesliga|3\.?\s*liga|regionalliga|"
    r"ligue\s*[23]|segunda\s+divisi[óo]n|laliga\s*(?:2|hypermotion)|challenger\s+pro|eerste\s+divisie|"
    r"liga\s+portugal\s*2|wsl|nwsl|a-?league(?:\s+(?:men|women))?)\b",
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
    ("ziggo-sport-select", "Ziggo Sport 1", "Olanda"),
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

_OA_TITLE_RE = re.compile(
    r"sport in tv|sport invernali|oggi|domani|dove vedere|orari|programma|ciclocross|sci|slalom|salto|biathlon|volley|basket|rugby|cricket|hockey|supercoppa",
    re.I,
)
_OA_SKIP_RE = re.compile(
    r"\b(?:quando\s+ricomincia|dopo\s+le\s+feste|calendario\s+completo|risultati|classifica|cronaca|pagelle|trionfa|vince|battut[oa]|buon\s+natale)\b",
    re.I,
)
_MESI_IT_PAT = r"gennaio|gen|febbraio|feb|marzo|mar|aprile|apr|maggio|mag|giugno|giu|luglio|lug|agosto|ago|settembre|sett?|ottobre|ott|novembre|nov|dicembre|dic"
_IT_DATE_RE = re.compile(rf"\b(\d{{1,2}})[°º]?\s+({_MESI_IT_PAT})(?:\s+(202\d))?\b", re.I)

_OA_CHANNEL_HINTS: list[tuple[str, str, str]] = [
    ("Rai Sport", "Italia", r"rai\s*sport"),
    ("RaiPlay", "Italia", r"rai\s*play(?:\s*sport)?"),
    ("Rai 1", "Italia", r"\brai\s*(?:1|uno)\b"),
    ("Rai 2", "Italia", r"\brai\s*(?:2|due)\b"),
    ("Canale 5", "Italia", r"canale\s*5"),
    ("Italia 1", "Italia", r"italia\s*1"),
    ("La7", "Italia", r"\bla\s*7\b"),
    ("TV8", "Italia", r"\btv8\b"),
    ("Cielo", "Italia", r"\bcielo\b"),
    ("Nove", "Italia", r"\bnove\b"),
    ("SuperTennis", "Italia", r"\bsupertennis\b"),
    ("Sportitalia", "Italia", r"\bsportitalia\b"),
    ("SoloCalcio", "Italia", r"\bsolocalcio\b"),
    ("ACI Sport TV", "Italia", r"aci\s*sport"),
    ("Como TV", "Italia", r"como\s*tv"),
    ("LBA TV", "Italia", r"lba\s*tv"),
    ("RSI La 2", "Svizzera", r"rsi\s*la\s*2"),
    ("RSI La 1", "Svizzera", r"rsi\s*la\s*1"),
    ("Corriere dello Sport TV (YouTube)", "Italia", r"corriere\s+dello\s+sport"),
    ("Lega Volley Femminile (YouTube IT)", "Italia", r"(?:lega\s+volley\s+femminile|lvf)[^.,;]{0,25}youtube|youtube[^.,;]{0,25}(?:lega\s+volley|serie\s*a1)"),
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
    ("DAZN 2 IT", "Italia", r"dazn\s*2\b"),
    ("DAZN 3 IT", "Italia", r"dazn\s*3\b"),
    ("DAZN App Gratis (IT)", "DAZN Free Italia", r"dazn[^.,;]{0,20}(?:gratis|free|chiaro)"),
    ("Prime Video IT", "Italia", r"prime\s*video|amazon\s+prime"),
    ("Disney+ IT", "Italia", r"disney\s*\+"),
    ("Discovery+", "Italia", r"discovery\s*\+"),
    ("HBO Max IT", "Italia", r"hbo\s*max"),
]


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
    t_clean = re.sub(r"\s+", " ", title).strip()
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
        pair=extract_team_pair(t_clean),
        venue_tokens=extract_venue_tokens(f"{competition} {t_clean} {raw_text}", sport),
    )


def _resolve_loose_channel(cfg: AppConfig, raw_name: str, country: str) -> ChannelConfig | None:
    cleaned = re.sub(r"\b(?:hd|fhd|uhd|4k|sd|live|mena|en|ar|fr|es|pt|pl|ro|rs|hr|ba|al|ch|cz|bg|tr|nl|dk|cy|il|ru)\b", " ", raw_name or "", flags=re.I)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -|/:")
    ch = cfg.resolve_channel(raw_name, country=country) or cfg.resolve_channel(cleaned, country=country)
    if ch:
        return None if cfg.is_channel_blocked(ch.name, ch.country) else ch

    low = (raw_name or "").lower()

    if "setanta" in low:
        if country != "Setanta Eurasia" or re.search(r"\b(?:kz|kazakh\w*)\b", low):
            return None
        m_st = re.search(r"setanta\s*(?:sports?)?\s*([12])?", low)
        num = m_st.group(1) if (m_st and m_st.group(1)) else "1"
        return cfg.resolve_channel(f"Setanta Sports {num} Eurasia", country="Setanta Eurasia")

    if country == "Africa":
        for pat, name in (
            (r"sporty\s*tv", "SportyTV (Africa)"),
            (r"crtv", "CRTV Sports Cameroon"),
            (r"\bnci\b|nouvelle\s+cha[îi]ne\s+ivoir", "La Nouvelle Chaîne Ivoirienne"),
            (r"ortb|srtb\s*benin", "ORTB Benin"),
            (r"btv\s*benin", "BTV Benin"),
            (r"rts\s*1\s*senegal|rts1", "RTS 1 Senegal"),
            (r"rts\s*2\s*senegal|rts2", "RTS 2 Senegal"),
            (r"miramar", "TV Miramar Mozambique"),
            (r"\bytv\b", "YTV Botswana"),
            (r"\bortm\b", "ORTM Mali"),
            (r"\bk24\b", "K24 Kenya"),
            (r"\brtg\b", "RTG Guinea"),
            (r"gtv\s*sports", "GTV Sports+ Ghana"),
            (r"\bgrts\b", "GRTS Gambia"),
            (r"gabon\s*1", "Gabon 1ère"),
            (r"t[ée]l[ée]\s*congo|telecongo", "Télé Congo"),
            (r"\brtnc\b", "RTNC Congo"),
            (r"\brtb\b", "RTB Burkina Faso"),
            (r"\btpa\b", "TPA Angola"),
        ):
            if re.search(pat, low):
                return cfg.resolve_channel(name, country="Africa")

    if country == "Asia":
        if "varzesh" in low:
            return cfg.resolve_channel("IRIB Varzesh", country="Asia")
        if "solh" in low:
            return cfg.resolve_channel("Solh TV", country="Asia")

    if country == "Italia" and "como tv" in low:
        return cfg.resolve_channel("Como TV", country="Italia")

    if country == "Francia":
        m_bm = re.search(r"bein\s*sports?\s*max\s*(10|[4-9])\b", low)
        if m_bm:
            return cfg.resolve_channel(f"beIN SPORTS MAX {m_bm.group(1)}", country="Francia")
        m_bf = re.search(r"bein\s*sports?\s*([1-3])\b", low)
        if m_bf:
            return cfg.resolve_channel(f"beIN SPORTS {m_bf.group(1)} FR", country="Francia")

    if country == "MENA" and "bein" in low:
        m_en = re.search(r"bein\s*sports?\s*([1-3])\s*(?:english|en)\b|bein\s*sports?\s*(?:english|en)\s*([1-3])\b", low)
        if m_en:
            n = m_en.group(1) or m_en.group(2)
            return cfg.resolve_channel(f"beIN SPORTS {n} English", country="MENA")
        m = re.search(r"bein\s*sports?\s*(max|xtra)?\s*(\d+)", low)
        if m:
            sub = f"{m.group(1).upper()} " if m.group(1) else ""
            return cfg.resolve_channel(f"beIN SPORTS {sub}{m.group(2)} MENA", country="MENA")

    if country == "Svizzera":
        m_ms = re.search(r"my\s*sports?\s*([1-9])\b", low)
        if m_ms:
            return cfg.resolve_channel(f"MySports {m_ms.group(1)}", country="Svizzera")
        if "mysports edge" in low:
            return cfg.resolve_channel("MySports Edge", country="Svizzera")
        if "rsi la 2" in low or "rsi la2" in low:
            return cfg.resolve_channel("RSI La 2", country="Svizzera")
        if "rsi la 1" in low or "rsi la1" in low:
            return cfg.resolve_channel("RSI La 1", country="Svizzera")
        if "srf zwei" in low or "srf 2" in low or "srf2" in low:
            return cfg.resolve_channel("SRF zwei", country="Svizzera")
        if "srf 1" in low or "srf1" in low:
            return cfg.resolve_channel("SRF 1", country="Svizzera")
        if "rts deux" in low or "rts 2" in low:
            return cfg.resolve_channel("RTS Deux", country="Svizzera")
        if "rts un" in low or "rts 1" in low:
            return cfg.resolve_channel("RTS Un", country="Svizzera")

    if country == "Cipro":
        m_cy = re.search(r"cytavision\s*(?:sports?\s*)?([1-7])\b", low)
        if m_cy:
            return cfg.resolve_channel(f"Cytavision Sports {m_cy.group(1)}", country="Cipro")
        m_cb = re.search(r"cablenet\s*(?:sports?\s*)?([1-3])\b", low)
        if m_cb:
            return cfg.resolve_channel(f"Cablenet Sports {m_cb.group(1)}", country="Cipro")

    if country == "Russia":
        m_mf = re.search(r"match!?\s*football\s*([1-3])\b", low)
        if m_mf:
            return cfg.resolve_channel(f"Match! Football {m_mf.group(1)}", country="Russia")
        if "match" in low and "premier" in low:
            return cfg.resolve_channel("Match! Premier", country="Russia")
        if "match" in low and "arena" in low:
            return cfg.resolve_channel("Match! Arena", country="Russia")
        if "match" in low and "game" in low:
            return cfg.resolve_channel("Match! Game", country="Russia")
        if "match" in low and "strana" in low:
            return cfg.resolve_channel("Match! Strana", country="Russia")
        if "match tv" in low:
            return cfg.resolve_channel("Match TV", country="Russia")

    if country == "Israele":
        m_il = re.search(r"\bsport\s*([1-4])\b", low)
        if m_il:
            return cfg.resolve_channel(f"Sport {m_il.group(1)} IL", country="Israele")
        if "5sport" in low or "sport 5" in low:
            return cfg.resolve_channel("5Sport", country="Israele")
        if "5plus" in low or "5 plus" in low:
            return cfg.resolve_channel("5Plus", country="Israele")
        if "5live" in low or "5 live" in low:
            return cfg.resolve_channel("5Live", country="Israele")

    if country == "Bulgaria":
        m_ds = re.search(r"diema\s*sport\s*([1-3])?\b", low)
        if m_ds:
            return cfg.resolve_channel(f"Diema Sport {m_ds.group(1) or '1'}", country="Bulgaria")
        if "nova sport" in low:
            return cfg.resolve_channel("Nova Sport BG", country="Bulgaria")

    if country == "Rep. Ceca":
        m_ncz = re.search(r"nova\s*sport\s*([1-6])\b", low)
        if m_ncz:
            return cfg.resolve_channel(f"Nova Sport {m_ncz.group(1)} CZ", country="Rep. Ceca")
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
        m_bt = re.search(r"bein\s*sports?\s*max\s*([12])\b", low)
        if m_bt:
            return cfg.resolve_channel(f"beIN Sports MAX {m_bt.group(1)} TR", country="Turchia")
        m_b = re.search(r"bein\s*sports?\s*([1-5])\b", low)
        if m_b:
            return cfg.resolve_channel(f"beIN Sports {m_b.group(1)} TR", country="Turchia")
        if re.search(r"\bs\s*sport\s*2\b", low):
            return cfg.resolve_channel("S Sport 2", country="Turchia")
        if re.search(r"\bs\s*sport(?:\s*1)?\b", low):
            return cfg.resolve_channel("S Sport", country="Turchia")

    if country == "Olanda":
        if "ziggo" in low and ("free" in low or "open" in low):
            return cfg.resolve_channel("Ziggo Sport Free", country="Olanda")
        m_zg = re.search(r"ziggo\s*sport\s*([1-6])?\b", low)
        if m_zg:
            return cfg.resolve_channel(f"Ziggo Sport {m_zg.group(1) or '1'}", country="Olanda")

    if country == "Danimarca":
        if "tv3+" in low or "tv3 plus" in low:
            return cfg.resolve_channel("TV3+ DK", country="Danimarca")
        if "tv3 sport" in low:
            return cfg.resolve_channel("TV3 Sport DK", country="Danimarca")
        if "tv3 max" in low:
            return cfg.resolve_channel("TV3 MAX DK", country="Danimarca")
        if "viaplay" in low:
            return cfg.resolve_channel("Viaplay DK", country="Danimarca")

    if country == "Romania" and "prima tv" in low:
        return cfg.resolve_channel("Prima TV", country="Romania")

    if country in ("Lettonia", "Lituania"):
        m_go = re.search(r"(?:go3\s*(?:extra\s*)?sport|tv3\s*sport)\s*([1-3])?", low)
        if m_go:
            n = m_go.group(1) or "1"
            nm = f"Go3 Sport {n}" if country == "Lettonia" else "Go3 Sport 1 LT"
            return cfg.resolve_channel(nm, country=country)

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

    if country in ("Serbia", "Croazia", "Bosnia"):
        sfx = "RS" if country == "Serbia" else ("HR" if country == "Croazia" else "BA")
        m_p = re.search(r"arena\s*(?:sport\s*)?(?:premium\s*([1-5])|([1-5])\s*premium)", low)
        if m_p:
            return cfg.resolve_channel(f"Arena Premium {m_p.group(1) or m_p.group(2)} {sfx}", country=country)
        m_as = re.search(r"arena\s*sport\s*(10|[1-9])\b", low)
        if m_as:
            return cfg.resolve_channel(f"Arena Sport {m_as.group(1)} {sfx}", country=country)
        if country == "Croazia":
            m_sk = re.search(r"(?:sport\s*klub|\bsk)\s*([1-6])\b", low)
            if m_sk:
                return cfg.resolve_channel(f"SportKlub {m_sk.group(1)} HR", country="Croazia")

    if country == "Canada":
        m_tsn = re.search(r"\btsn\s*([1-5])\b", low)
        if m_tsn:
            return cfg.resolve_channel(f"TSN {m_tsn.group(1)}", country="Canada")
        if "sportsnet one" in low or "sn one" in low:
            return cfg.resolve_channel("Sportsnet One", country="Canada")
        if "sportsnet 360" in low or "sn 360" in low:
            return cfg.resolve_channel("Sportsnet 360", country="Canada")
        if "sportsnet" in low and "youtube" in low:
            return cfg.resolve_channel("Sportsnet (YouTube)", country="Canada")
        if "sportsnet" in low:
            return cfg.resolve_channel("Sportsnet Ontario", country="Canada")

    if country == "Giappone" and "abema" in low:
        return cfg.resolve_channel("ABEMA", country="Giappone")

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

    if country == "Svezia":
        if "eurosport 1" in low:
            return cfg.resolve_channel("Eurosport 1 SE", country="Svezia")
        if "eurosport 2" in low:
            return cfg.resolve_channel("Eurosport 2 SE", country="Svezia")

    if country == "Inghilterra" and "iplayer" in low:
        return cfg.resolve_channel("BBC iPlayer", country="Inghilterra")

    if country == "Nuova Zelanda" and "tvnz" in low:
        return cfg.resolve_channel("TVNZ+", country="Nuova Zelanda")

    if country == "Spagna":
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

    async def _one(cc: str, country: str) -> list[BroadcastSighting]:
        local: list[BroadcastSighting] = []
        html = await client.get_text(
            f"https://www.fotmob.com/it/tv-guide/{cc}",
            timeout=10.0,
            impersonate=True,
        )
        if not html:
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
                        local.append(
                            _make_sighting(
                                cfg, ch, dt_utc, "Calcio", comp_name, title,
                                "fotmob_tv", "api_trusted", f"{comp_name} {title}", True,
                            )
                        )
        return local

    chunks = await asyncio.gather(*(_one(cc, c) for cc, c in FOTMOB_COUNTRIES), return_exceptions=True)
    for ch_list in chunks:
        if isinstance(ch_list, list):
            out.extend(ch_list)
    return out, SourceReport(key="fotmob_tv", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


async def fetch_livesportsontv(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    now_et = cfg.now_local.astimezone(ET_TZ)

    async def _one(slug: str, ch_name: str, country: str) -> list[BroadcastSighting]:
        local: list[BroadcastSighting] = []
        ch = cfg.resolve_channel(ch_name, country=country)
        if not ch or cfg.is_channel_blocked(ch.name, ch.country):
            return local
        html = await client.get_text(
            f"https://www.livesportsontv.com/channel/{slug}",
            timeout=7.0,
            headers={"Accept-Language": "en-US,en;q=0.9"},
        )
        if not html:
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
            if (
                not ev_title
                or _ARCHIVE_RE.search(full)
                or cfg.global_block_re.search(full)
                or has_past_year(full, cfg.now_local)
            ):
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
    return out, SourceReport(key="livesportsontv", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


def _parse_italian_guide_html(cfg: AppConfig, art_date: date, body: str, source_key: str) -> list[BroadcastSighting]:
    out: list[BroadcastSighting] = []
    if len(body) < 180:
        return out
    sp = BeautifulSoup(body, "html.parser")
    art = sp.find("article") or sp
    for br in art.find_all("br"):
        br.replace_with("\n")
    cur_date = art_date
    for el in art.find_all(["p", "li", "h2", "h3", "tr"]):
        if el.find(["p", "li"]):
            continue
        for raw_ln in el.get_text(" ").splitlines():
            ln = re.sub(r"\s+", " ", raw_ln).strip()
            md_ln = _IT_DATE_RE.match(ln.lower())
            if md_ln and len(ln) <= 45:
                m_num = MESI_IT[md_ln.group(2).lower()]
                yr = int(md_ln.group(3)) if md_ln.group(3) else (cur_date.year + (1 if cur_date.month == 12 and m_num == 1 else 0))
                try:
                    cur_date = date(yr, m_num, int(md_ln.group(1)))
                except ValueError:
                    pass
                continue
            if "in replica" in ln.lower() or "live match" in ln.lower() or ("differita" in ln.lower() and "diretta" not in ln.lower()):
                continue
            mt = re.match(r"^(?:ore\s+|dalle\s+|circa\s+)?(\d{1,2})[.:](\d{2})\s*[,:\-–—]?\s+(.+)$", ln, re.I)
            if not mt:
                continue
            hh, mm, rest = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            
            # Supporto sia per parentesi (...) sia per diciture con "su RaiSport", "su DAZN", ecc.
            ev_desc = rest
            ch_txt = rest
            m_par = re.search(r"\(([^)]+)\)\s*\.?$", rest)
            if m_par:
                ev_desc, ch_txt = rest[:m_par.start()].strip(), m_par.group(1).strip()
            else:
                m_su = re.search(r"\b(?:su|in streaming su|diretta tv su|canale)\s+([^,;.]+)", rest, re.I)
                if m_su:
                    ch_txt = m_su.group(1).strip()
                    ev_desc = rest[:m_su.start()].strip(" -–—.,")
                else:
                    parts = [p.strip(" .") for p in rest.split(",")]
                    if len(parts) >= 2:
                        ev_desc, ch_txt = " - ".join(parts[:-1]), parts[-1]

            ch_low = ch_txt.lower()
            if _ARCHIVE_RE.search(ev_desc) or cfg.global_block_re.search(ev_desc) or has_past_year(ev_desc, cfg.now_local):
                continue
            sport = classify_sport(ev_desc, ev_desc, False, cfg.sports)
            if not sport:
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

    rss_xmls = await asyncio.gather(
        client.get_text("https://www.oasport.it/tag/sport-in-tv-oggi/feed/", timeout=10.0, impersonate=True),
        client.get_text("https://www.oasport.it/tag/sport-in-tv/feed/", timeout=10.0, impersonate=True),
        return_exceptions=True,
    )

    articles: list[tuple[str, date, str]] = []
    seen_urls: set[str] = set()
    for xml_txt in rss_xmls:
        if not isinstance(xml_txt, str) or "<item>" not in xml_txt:
            continue
        try:
            root = ET.fromstring(xml_txt.encode("utf-8", errors="ignore"))
        except ET.ParseError:
            continue
        for it in root.findall("./channel/item")[:8]:
            link = (it.findtext("link") or "").strip().split("#")[0]
            tit = html_lib.unescape(it.findtext("title") or "")
            if not link or link in seen_urls or not _OA_TITLE_RE.search(tit) or _OA_SKIP_RE.search(tit):
                continue
            seen_urls.add(link)
            try:
                pub_dt = parsedate_to_datetime(it.findtext("pubDate") or "").astimezone(cfg.display_tz)
            except Exception:
                pub_dt = cfg.now_local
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
        if len(body) >= 300:
            return art_date, body
        return art_date, (await client.get_text(link, timeout=8.0, impersonate=True)) or body

    filled = await asyncio.gather(*(_fill(a) for a in articles[:6]), return_exceptions=True)
    for res in filled:
        if isinstance(res, tuple):
            out.extend(_parse_italian_guide_html(cfg, res[0], res[1], "oasport_rss"))

    return out, SourceReport(key="oasport_rss", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


async def fetch_it_extra_guides(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[BroadcastSighting], SourceReport]:
    """Fonti italiane complementari ad OA Sport: Sportface.it e Virgilio Sport (esclude automaticamente le repliche)."""
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    feed_urls = [
        "https://www.sportface.it/feed/",
        "https://news.google.com/rss/search?q=" + quote_plus('(site:sport.virgilio.it OR site:sportface.it OR site:datasport.it) "sport in tv" oggi when:2d') + "&hl=it&gl=IT&ceid=IT:it",
    ]
    xmls = await asyncio.gather(*(client.get_text(u, timeout=8.0, impersonate=True) for u in feed_urls), return_exceptions=True)
    links: list[tuple[str, date]] = []
    seen_u: set[str] = set()
    for xml_txt in xmls:
        if not isinstance(xml_txt, str) or "<item>" not in xml_txt:
            continue
        try:
            root = ET.fromstring(xml_txt.encode("utf-8", errors="ignore"))
        except ET.ParseError:
            continue
        for it in root.findall("./channel/item")[:10]:
            tit = html_lib.unescape(it.findtext("title") or "")
            link = (it.findtext("link") or "").strip()
            if not link or link in seen_u or "news.google.com" in link or not re.search(r"sport\s+in\s+tv|programma\s+tv|dirette", tit, re.I):
                continue
            seen_u.add(link)
            links.append((link, cfg.now_local.date()))

    bodies = await asyncio.gather(*(client.get_text(u, timeout=8.0, impersonate=True) for u, _ in links[:5]), return_exceptions=True)
    for (_u, d_art), b in zip(links[:5], bodies):
        if isinstance(b, str) and b:
            out.extend(_parse_italian_guide_html(cfg, d_art, b, "it_extra_guides"))
    return out, SourceReport(key="it_extra_guides", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


async def fetch_liveonsat(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[BroadcastSighting], SourceReport]:
    """Scraper opzionale LiveOnSat per catturare canali africani/asiatici/OTT."""
    t0 = time.monotonic()
    out: list[BroadcastSighting] = []
    html = await client.get_text(
        "https://liveonsat.com/quickindex.html",
        timeout=7.0,
        headers={"Accept-Language": "en-GB,en;q=0.9"},
        impersonate=True,
    )
    if not html or "liveonsat" not in html.lower():
        return out, SourceReport(key="liveonsat", kind="tv_source", raw_items=0, latency_ms=int((time.monotonic() - t0) * 1000))

    sp = BeautifulSoup(html, "html.parser")
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in sp.get_text("\n").splitlines() if ln.strip()]
    today_uk = cfg.now_local.astimezone(UK_TZ).date()
    cur_date = today_uk
    cur_pair_title = ""
    cur_dt_utc: datetime | None = None

    for ln in lines:
        md = re.search(r"\b(\d{1,2})\s+(january|february|march|april|may|june|july|august|september|october|november|december)\b", ln.lower())
        if md and len(ln) < 40:
            m_num = MESI_EN[md.group(2)]
            yr = today_uk.year + (1 if today_uk.month == 12 and m_num == 1 else 0)
            try:
                cur_date = date(yr, m_num, int(md.group(1)))
            except ValueError:
                pass
            continue
        mt = re.match(r"^(\d{1,2}):(\d{2})\s+(.+)$", ln)
        if mt:
            hh, mm, rest = int(mt.group(1)), int(mt.group(2)), mt.group(3)
            if 0 <= hh <= 23 and 0 <= mm <= 59 and extract_team_pair(rest):
                cur_dt_utc = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=UK_TZ).astimezone(timezone.utc)
                cur_pair_title = rest
                continue
        if cur_pair_title and cur_dt_utc and (cfg.window_start_utc <= cur_dt_utc <= cfg.window_end_utc):
            if _ARCHIVE_RE.search(ln):
                continue
            ch = None
            for hint_c in ("Africa", "Asia", "Italia", "Francia", "Rep. Ceca", "Bulgaria", "Olanda", "Danimarca", "Svizzera", "Turchia", "Grecia", "Setanta Eurasia"):
                ch = _resolve_loose_channel(cfg, ln, hint_c)
                if ch:
                    break
            if ch and not cfg.is_channel_blocked(ch.name, ch.country):
                out.append(_make_sighting(cfg, ch, cur_dt_utc, "Calcio", "Calcio", cur_pair_title, "liveonsat", "api_trusted", ln, True))

    return out, SourceReport(key="liveonsat", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


async def fetch_all_tv_aggregators(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[BroadcastSighting], list[SourceReport]]:
    (fm, fm_rep), (ls, ls_rep), (oa, oa_rep), (ex, ex_rep), (los, los_rep), (eu_s, eu_reps) = await asyncio.gather(
        fetch_fotmob_tv_guide(client, cfg),
        fetch_livesportsontv(client, cfg),
        fetch_oasport_rss(client, cfg),
        fetch_it_extra_guides(client, cfg),
        fetch_liveonsat(client, cfg),
        fetch_all_eu_guides(client, cfg),
    )
    return fm + ls + oa + ex + los + eu_s, [fm_rep, ls_rep, oa_rep, ex_rep, los_rep, *eu_reps]
