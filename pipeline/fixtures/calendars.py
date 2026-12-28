# pipeline/fixtures/calendars.py
from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from pipeline.config import AppConfig
from pipeline.http_client import AsyncHttpClient
from pipeline.models import CalendarSlot, Fixture, SourceReport
from pipeline.text_utils import (
    CX_CALENDAR_26_27,
    canon_pair,
    extract_session_tag,
    extract_team_pair,
    extract_venue_tokens,
    translate_team_it,
)

LONDON_TZ = ZoneInfo("Europe/London")
ET_TZ = ZoneInfo("America/New_York")
MESI_EN = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
MESI_IT = {
    "gennaio": 1, "gen": 1, "febbraio": 2, "feb": 2, "marzo": 3, "mar": 3,
    "aprile": 4, "apr": 4, "maggio": 5, "mag": 5, "giugno": 6, "giu": 6,
    "luglio": 7, "lug": 7, "agosto": 8, "ago": 8, "settembre": 9, "set": 9, "sett": 9,
    "ottobre": 10, "ott": 10, "novembre": 11, "nov": 11, "dicembre": 12, "dic": 12,
}
_MESI_IT_PAT = "|".join(sorted(MESI_IT.keys(), key=len, reverse=True))

_IT_SPONSOR_CLEAN_RE = re.compile(
    r"\b(?:banca\s+valsabbina\s+millenium|millenium|cda\s+volley|fvg|ond\.?\s*savio|ondulati\s+del\s+savio|"
    r"granda\s+volley|volley\s+1907|a\.?\s*carraro|prosecco\s+doc|imoco|choruslife|savino\s+del\s+bene|"
    r"igor\s+gorgonzola|reale\s+mutua\s+fenera|il\s+bisonte|laica\s+cioccolato|eurotek|megabox|"
    r"cbf\s+balducci(?:\s+hr)?|honda\s+olivero|omag(?:-?mt)?|numia\s+vero\s+volley|vero\s+volley|"
    r"gas\s+sales(?:\s+bluenergy)?|cucine\s+lube|sir\s+susa(?:\s+scai|\s+vim)?|itas|valsa\s+group|"
    r"sonepar|ma\s+acqua\s+s\.?\s*bernardo|acqua\s+sant['’]?anna|tinet|prata\s+di\s+pordenone|"
    r"rana|mint|virtus\s+(?:costa|olidata|segafredo)|armani|ea7\s+emporio\s+armani|emporio\s+armani|"
    r"longobardi|openjobmetis|nutribullet|una\s*hotels|apu\s+old\s+wild\s+west|bertram|dolomiti\s+energia|"
    r"umana\s+reyer|acqua\s+s\.?\s*bernardo|basket|pallacanestro|volley)\b|'76",
    re.I,
)

PDC_WORLD_CH_START = date(2026, 12, 11)
PDC_WORLD_CH_END = date(2027, 1, 3)
PDC_WORLD_CH_REST_DAYS = {
    date(2026, 12, 24),
    date(2026, 12, 25),
    date(2026, 12, 26),
    date(2026, 12, 31),
}

# Calendario ufficiale NHL.com — Mondiali Hockey U20 2027 (Edmonton & Red Deer, orari ET)
WORLD_JUNIORS_2027: list[tuple[int, int, int, int, int, str, str, str, str]] = [
    (2026, 12, 26, 13, 0, "Repubblica Ceca", "Norvegia", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 26, 15, 30, "Svezia", "Finlandia", "Marchant Crane Centrium, Red Deer", "Girone A"),
    (2026, 12, 26, 18, 0, "Canada", "Svizzera", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 26, 20, 30, "Stati Uniti", "Germania", "Marchant Crane Centrium, Red Deer", "Girone A"),
    (2026, 12, 27, 13, 0, "Lettonia", "Repubblica Ceca", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 27, 15, 30, "Slovacchia", "Svezia", "Marchant Crane Centrium, Red Deer", "Girone A"),
    (2026, 12, 27, 18, 0, "Svizzera", "Norvegia", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 27, 20, 30, "Germania", "Finlandia", "Marchant Crane Centrium, Red Deer", "Girone A"),
    (2026, 12, 28, 15, 30, "Slovacchia", "Stati Uniti", "Marchant Crane Centrium, Red Deer", "Girone A"),
    (2026, 12, 28, 18, 0, "Canada", "Lettonia", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 29, 13, 0, "Svizzera", "Repubblica Ceca", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 29, 15, 30, "Finlandia", "Stati Uniti", "Marchant Crane Centrium, Red Deer", "Girone A"),
    (2026, 12, 29, 18, 0, "Norvegia", "Canada", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 29, 20, 30, "Svezia", "Germania", "Marchant Crane Centrium, Red Deer", "Girone A"),
    (2026, 12, 30, 14, 0, "Norvegia", "Lettonia", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 30, 17, 30, "Germania", "Slovacchia", "Marchant Crane Centrium, Red Deer", "Girone A"),
    (2026, 12, 31, 13, 0, "Lettonia", "Svizzera", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 31, 15, 30, "Finlandia", "Slovacchia", "Marchant Crane Centrium, Red Deer", "Girone A"),
    (2026, 12, 31, 18, 0, "Repubblica Ceca", "Canada", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 31, 20, 30, "Stati Uniti", "Svezia", "Marchant Crane Centrium, Red Deer", "Girone A"),
]

# 98ª Coppa Spengler Davos 2026 (26-31 dic, Eisstadion Davos, orari CET, free su RSI La 2 / SRF 2 / RTS 2)
SPENGLER_CUP_2026: list[tuple[int, int, int, int, int, str, str, str]] = [
    (2026, 12, 28, 15, 10, "SCL Tigers", "Ilves Tampere", "Gruppo Torriani"),
    (2026, 12, 28, 20, 15, "Frölunda HC", "HC Davos", "Gruppo Cattini"),
    (2026, 12, 29, 15, 10, "Ilves Tampere", "3ª Gruppo Cattini", "Pre-Semifinale"),
    (2026, 12, 29, 20, 15, "2ª Gruppo Cattini", "Adler Mannheim", "Pre-Semifinale"),
    (2026, 12, 30, 15, 10, "1ª Gruppo Cattini", "Vincente Pre-Semifinale 1", "Semifinale"),
    (2026, 12, 30, 20, 15, "SCL Tigers", "Vincente Pre-Semifinale 2", "Semifinale"),
    (2026, 12, 31, 12, 10, "Finale 98ª Coppa Spengler", "Davos", "Finale"),
]

# Six Kings Slam 2026 (Riad, 27-30 dicembre 2026, diretta esclusiva Netflix, orari IT)
SIX_KINGS_SLAM_2026: list[tuple[int, int, int, int, int, str, str, str]] = [
    (2026, 12, 27, 17, 30, "Lorenzo Musetti", "Daniil Medvedev", "Quarti di finale"),
    (2026, 12, 27, 19, 0, "Alexander Zverev", "Casper Ruud", "Quarti di finale"),
    (2026, 12, 28, 17, 30, "Carlos Alcaraz", "Lorenzo Musetti", "Semifinale"),
    (2026, 12, 28, 19, 0, "Novak Djokovic", "Alexander Zverev", "Semifinale"),
    (2026, 12, 30, 17, 30, "Alexander Zverev", "Carlos Alcaraz", "Finale 3°/4° posto"),
    (2026, 12, 30, 19, 0, "Lorenzo Musetti", "Novak Djokovic", "Finale 1°/2° posto"),
]

# Del Monte® Coppa Italia SuperLega 2026/27 — Quarti di Finale (orari CET ufficiali legavolley.it)
VERIFIED_VOLLEY_CUPS_2026: list[tuple[int, int, int, int, int, str, str, str, str, str, set[str]]] = [
    (2026, 12, 29, 20, 45, "Coppa Italia SuperLega", "Quarti di Finale", "Piacenza", "Modena", "PalabancaSport, Piacenza", {"RAI SPORT", "VBTV"}),
    (2026, 12, 30, 20, 0, "Coppa Italia SuperLega", "Quarti di Finale", "Perugia", "Monza", "Pala Barton Energy, Perugia", {"VBTV"}),
    (2026, 12, 30, 20, 30, "Coppa Italia SuperLega", "Quarti di Finale", "Civitanova", "Cisterna", "Eurosuole Forum, Civitanova Marche", {"VBTV"}),
    (2026, 12, 30, 20, 30, "Coppa Italia SuperLega", "Quarti di Finale", "Trento", "Verona", "Il T quotidiano Arena, Trento", {"RAI SPORT", "VBTV"}),
]

# Orari ufficiali FIS Coppa del Mondo, 75° 4 Trampolini & Biathlon World Team Challenge (ora IT)
# (anno, mese, giorno, ora, min, sport, competition, title, venue_tokens, session_tag, subdisc)
VERIFIED_WINTER_SLOTS: list[tuple[int, int, int, int, int, str, str, str, set[str], str, str]] = [
    (2026, 12, 28, 10, 0, "Sci Alpino", "Coppa del Mondo • Gosau", "Gigante Femminile (1ª Manche) - Dachstein West / Gosau", {"gosau", "dachstein", "dachstein west", "giant slalom", "gigante"}, "run1", ""),
    (2026, 12, 28, 11, 30, "Sci Alpino", "Coppa del Mondo • Bormio", "Discesa Libera Maschile - Bormio", {"bormio", "stelvio", "downhill", "discesa"}, "m", ""),
    (2026, 12, 28, 13, 0, "Sci Alpino", "Coppa del Mondo • Gosau", "Gigante Femminile (2ª Manche) - Dachstein West / Gosau", {"gosau", "dachstein", "dachstein west", "giant slalom", "gigante"}, "run2", ""),
    (2026, 12, 28, 13, 30, "Salto con gli Sci", "4 Trampolini • Oberstdorf", "4 Trampolini: Qualificazioni Femminili HS137 - Oberstdorf", {"oberstdorf", "schattenberg", "4 trampolini", "four hills", "vierschanzentournee", "hs137"}, "w_qual", ""),
    (2026, 12, 28, 15, 15, "Salto con gli Sci", "4 Trampolini • Oberstdorf", "4 Trampolini: Gara Femminile HS137 - Oberstdorf", {"oberstdorf", "schattenberg", "4 trampolini", "four hills", "vierschanzentournee", "hs137"}, "w", ""),
    (2026, 12, 28, 17, 45, "Salto con gli Sci", "4 Trampolini • Oberstdorf", "4 Trampolini: Qualificazioni Maschili HS137 - Oberstdorf", {"oberstdorf", "schattenberg", "4 trampolini", "four hills", "vierschanzentournee", "hs137"}, "m_qual", ""),
    (2026, 12, 29, 10, 0, "Sci Alpino", "Coppa del Mondo • Gosau", "Slalom Femminile (1ª Manche) - Dachstein West / Gosau", {"gosau", "dachstein", "dachstein west", "slalom"}, "run1", ""),
    (2026, 12, 29, 11, 30, "Sci Alpino", "Coppa del Mondo • Bormio", "Super-G Maschile - Bormio", {"bormio", "stelvio", "super-g", "super g"}, "m", ""),
    (2026, 12, 29, 13, 0, "Sci Alpino", "Coppa del Mondo • Gosau", "Slalom Femminile (2ª Manche) - Dachstein West / Gosau", {"gosau", "dachstein", "dachstein west", "slalom"}, "run2", ""),
    (2026, 12, 29, 16, 30, "Salto con gli Sci", "4 Trampolini • Oberstdorf", "4 Trampolini: Gara Maschile HS137 - Oberstdorf", {"oberstdorf", "schattenberg", "4 trampolini", "four hills", "vierschanzentournee", "hs137"}, "m", ""),
    (2026, 12, 30, 18, 15, "Biathlon & Fondo", "World Team Challenge • Schalke", "Biathlon World Team Challenge: Mass Start - Gelsenkirchen", {"schalke", "gelsenkirchen", "veltins", "world team challenge", "biathlon auf schalke"}, "wtc_ms", "biathlon"),
    (2026, 12, 30, 19, 12, "Biathlon & Fondo", "World Team Challenge • Schalke", "Biathlon World Team Challenge: Pursuit - Gelsenkirchen", {"schalke", "gelsenkirchen", "veltins", "world team challenge", "biathlon auf schalke"}, "wtc_pu", "biathlon"),
    (2026, 12, 31, 12, 15, "Salto con gli Sci", "4 Trampolini • Garmisch-Partenkirchen", "4 Trampolini: Qualificazioni Femminili HS142 - Garmisch", {"garmisch", "partenkirchen", "olympiaschanze", "4 trampolini", "four hills", "vierschanzentournee"}, "w_qual", ""),
    (2026, 12, 31, 14, 0, "Salto con gli Sci", "4 Trampolini • Garmisch-Partenkirchen", "4 Trampolini: Gara Femminile HS142 - Garmisch", {"garmisch", "partenkirchen", "olympiaschanze", "4 trampolini", "four hills", "vierschanzentournee"}, "w", ""),
    (2026, 12, 31, 16, 30, "Salto con gli Sci", "4 Trampolini • Garmisch-Partenkirchen", "4 Trampolini: Qualificazioni Maschili HS142 - Garmisch", {"garmisch", "partenkirchen", "olympiaschanze", "4 trampolini", "four hills", "vierschanzentournee"}, "m_qual", ""),
    (2027, 1, 1, 16, 30, "Salto con gli Sci", "4 Trampolini • Garmisch-Partenkirchen", "4 Trampolini: Gara Maschile HS142 - Garmisch", {"garmisch", "partenkirchen", "olympiaschanze", "4 trampolini", "four hills", "vierschanzentournee"}, "m", ""),
    (2027, 1, 2, 13, 30, "Salto con gli Sci", "4 Trampolini • Innsbruck", "4 Trampolini: Qualificazioni Femminili HS128 - Innsbruck", {"innsbruck", "bergisel", "4 trampolini", "four hills", "vierschanzentournee"}, "w_qual", ""),
    (2027, 1, 2, 15, 30, "Salto con gli Sci", "4 Trampolini • Innsbruck", "4 Trampolini: Gara Femminile HS128 - Innsbruck", {"innsbruck", "bergisel", "4 trampolini", "four hills", "vierschanzentournee"}, "w", ""),
    (2027, 1, 2, 17, 45, "Salto con gli Sci", "4 Trampolini • Innsbruck", "4 Trampolini: Qualificazioni Maschili HS128 - Innsbruck", {"innsbruck", "bergisel", "4 trampolini", "four hills", "vierschanzentournee"}, "m_qual", ""),
    (2027, 1, 3, 16, 30, "Salto con gli Sci", "4 Trampolini • Innsbruck", "4 Trampolini: Gara Maschile HS128 - Innsbruck", {"innsbruck", "bergisel", "4 trampolini", "four hills", "vierschanzentournee"}, "m", ""),
    (2027, 1, 5, 12, 15, "Salto con gli Sci", "4 Trampolini • Bischofshofen", "4 Trampolini: Qualificazioni Femminili HS142 - Bischofshofen", {"bischofshofen", "ausserleitner", "4 trampolini", "four hills", "vierschanzentournee"}, "w_qual", ""),
    (2027, 1, 5, 14, 15, "Salto con gli Sci", "4 Trampolini • Bischofshofen", "4 Trampolini: Gara Femminile HS142 - Bischofshofen", {"bischofshofen", "ausserleitner", "4 trampolini", "four hills", "vierschanzentournee"}, "w", ""),
    (2027, 1, 5, 16, 40, "Salto con gli Sci", "4 Trampolini • Bischofshofen", "4 Trampolini: Qualificazioni Maschili HS142 - Bischofshofen", {"bischofshofen", "ausserleitner", "4 trampolini", "four hills", "vierschanzentournee"}, "m_qual", ""),
    (2027, 1, 6, 16, 30, "Salto con gli Sci", "4 Trampolini • Bischofshofen", "4 Trampolini: Gara Maschile HS142 - Bischofshofen", {"bischofshofen", "ausserleitner", "4 trampolini", "four hills", "vierschanzentournee"}, "m", ""),
]

# (start, end, sport, competition, venues, subdisc)
VERIFIED_SEASONAL_WINDOWS: list[tuple[date, date, str, str, set[str], str]] = [
    (date(2026, 12, 27), date(2026, 12, 28), "Snooker & Darts", "British Seniors Open", {"british seniors", "british seniors open", "derby snooker"}, "snooker"),
    (date(2027, 1, 9), date(2027, 1, 23), "Motorsport", "Dakar 2027", {"dakar", "rally raid"}, "dakar"),
    (date(2026, 12, 27), date(2026, 12, 27), "Motorsport", "FIM X-Trial • Pamplona", {"x-trial", "xtrial", "pamplona"}, "xtrial"),
    (date(2027, 1, 23), date(2027, 1, 23), "Motorsport", "FIM X-Trial • Leeds", {"x-trial", "xtrial", "leeds"}, "xtrial"),
    (date(2027, 1, 30), date(2027, 1, 30), "Motorsport", "FIM X-Trial • Chambéry", {"x-trial", "xtrial", "chambery"}, "xtrial"),
    (date(2027, 2, 7), date(2027, 2, 7), "Motorsport", "FIM X-Trial • Barcelona", {"x-trial", "xtrial", "barcelona"}, "xtrial"),
    (date(2027, 2, 19), date(2027, 2, 19), "Motorsport", "FIM X-Trial • Marseille", {"x-trial", "xtrial", "marseille"}, "xtrial"),
    (date(2027, 3, 5), date(2027, 3, 5), "Motorsport", "FIM X-Trial • Clermont-Ferrand", {"x-trial", "xtrial", "clermont"}, "xtrial"),
    (date(2027, 1, 20), date(2027, 1, 25), "Motorsport", "WRC • Rallye Monte-Carlo", {"wrc", "monte-carlo", "monte carlo"}, "wrc"),
    (date(2027, 2, 17), date(2027, 2, 22), "Motorsport", "WRC • Rally Sweden", {"wrc", "rally sweden", "svezia"}, "wrc"),
    (date(2027, 3, 17), date(2027, 3, 22), "Motorsport", "WRC • Safari Rally Kenya", {"wrc", "safari", "kenya"}, "wrc"),
]

_FIS_WC_SECTORS: tuple[tuple[str, str, str], ...] = (
    ("AL", "Sci Alpino", ""),
    ("CC", "Biathlon & Fondo", "cross_country"),
    ("JP", "Salto con gli Sci", ""),
    ("NK", "Biathlon & Fondo", "nordic_combined"),
    ("SB", "Snowboard", ""),
)

_FISI_SECTOR_MAP = {
    "sci alpino": "Sci Alpino",
    "sci di fondo": "Biathlon & Fondo",
    "biathlon": "Biathlon & Fondo",
    "salto con gli sci": "Salto con gli Sci",
    "salto": "Salto con gli Sci",
    "combinata nordica": "Biathlon & Fondo",
    "snowboard": "Snowboard",
    "freestyle": "Snowboard",
    "slittino": "Bob & Skeleton",
    "bob": "Bob & Skeleton",
    "skeleton": "Bob & Skeleton",
}

_FISI_WC_EXPLICIT_RE = re.compile(
    r"\b(?:coppa\s+del\s+mondo|world\s+cup|tour\s+de\s+ski|quattro\s+trampolini|four\s+hills|ibu\s+world\s+cup|ibsf[\s_]*wc|\bwc\b)\b",
    re.I,
)
_FISI_MINOR_RE = re.compile(
    r"\b(?:prova|training|ricognizion|coppa\s+europa|europa\s+cup|europe\s+cup|"
    r"continental(?:\s+cup)?|\bcoc\b|fis\s+cup|alpen\s+cup|\bfesa\b|\bopa\b|far\s+east|nor-am|"
    r"ibsf[\s_]*ec|north\s+american\s+cup|ibsf[\s_]*nac|junior|njr|eyof|universiad|"
    r"citizen|masters|gran\s+premio\s+italia|allenament)\b",
    re.I,
)
_FISI_WC_VENUES_RE = re.compile(
    r"\b(?:bormio|gosau|oberstdorf|garmisch|innsbruck|bischofshofen|toblach|dobbiaco|"
    r"val\s+di\s+fiemme|fiemme|davos|cortina|kranjska\s+gora|flachau|adelboden|wengen|"
    r"kitzb[uü]hel|schladming|val\s+d['’]?is[eè]re|alta\s+badia|val\s+gardena|semering|"
    r"madonna\s+di\s+campiglio|st\.?\s*moritz|oberhof|ruhpolding|antholz|anterselva|"
    r"nove\s+mesto|kontiolahti|hochfilzen|grand[\s-]bornand|lenzerheide|planica|"
    r"lillehammer|holmenkollen|oslo|lahti|falun|altenberg|k[oö]nigssee|koenigssee|"
    r"sigulda|winterberg|igls|park\s+city|beaver\s+creek|lake\s+louise|killington|"
    r"tremblant|levi|ruka|kuusamo|[oö]stersund|oestersund|pokljuka|s[oö]lden|gurgl|"
    r"crans[\s-]montana|zauchensee|tarvisio|kronplatz|val\s+di\s+fassa|sestriere|"
    r"sun\s+valley|saalbach|kulm|willingen|vikersund|titisee|engelberg|zakopane|"
    r"klingenthal|sapporo|rasnov|åre)\b",
    re.I,
)


def _active_dates(cfg: AppConfig) -> list[date]:
    days_ahead = int(cfg.defaults.get("fetch_days_ahead", 3))
    return [(cfg.window_start_local + timedelta(days=d)).date() for d in range(days_ahead)]


def _clean_it_club_display(name: str) -> str:
    n = re.sub(r"\s+", " ", (name or "").replace("’", "'")).strip()
    if re.search(r"\b(?:bc\s+roma|bc\s+spqr)\b", n, re.I):
        return "BC Roma"
    if re.search(r"\bmaxima\s+roma\b", n, re.I):
        return "Maxima Roma"
    if re.search(r"\ballianz\s+milano\b", n, re.I):
        return "Milano"
    if re.search(r"\bvero\s+volley\s+milano\b", n, re.I):
        return "Vero Volley Milano"
    if re.search(r"\bvero\s+volley\s+monza\b", n, re.I):
        return "Monza"
    if re.search(r"\bprata\s+di\s+pordenone\b", n, re.I):
        return "Prata di Pordenone"
    if re.search(r"\bvirtus\s+(?:costa|olidata|segafredo)?\s*bologna\b", n, re.I):
        return "Virtus Bologna"
    if re.search(r"\bolimpia\s+milano\b", n, re.I):
        return "Olimpia Milano"
    cleaned = _IT_SPONSOR_CLEAN_RE.sub(" ", n)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -–—.,'")
    if len(cleaned) >= 3:
        return translate_team_it(cleaned)
    return translate_team_it(n)


def _extract_it_tv_tags(text: str, *, allow_vbtv: bool = False, allow_lvf_yt: bool = False) -> set[str]:
    low = (text or "").lower()
    tags: set[str] = set()
    if "rai sport" in low or "raisport" in low:
        tags.add("RAI SPORT")
    if re.search(r"\bdazn\s*1\b", low):
        tags.add("DAZN 1 IT")
    if re.search(r"\bdazn\b(?!\s*[1-3]\b)", low):
        tags.add("DAZN IT")
    if allow_vbtv and ("vbtv" in low or "volleyball world" in low):
        tags.add("VBTV")
    if allow_lvf_yt and ("youtube" in low or "yt" in low):
        tags.add("LVF YT IT")
    if "lbatv" in low or "lba tv" in low:
        tags.add("LBA TV")
    if "skysportbasket" in low or "sky sport basket" in low:
        tags.add("SKY SPORT BASKET")
    if "sky sport uno" in low or "skysportuno" in low:
        tags.add("SKY SPORT UNO")
    if re.search(r"\bcielo\b", low):
        tags.add("CIELO")
    return tags


def _parse_it_date_str(text: str, ref_year: int) -> date | None:
    low = (text or "").lower()
    m_num = re.search(r"\b(\d{1,2})/(\d{1,2})/(202\d)\b", low)
    if m_num:
        try:
            return date(int(m_num.group(3)), int(m_num.group(2)), int(m_num.group(1)))
        except ValueError:
            pass
    m_short = re.search(r"\b(\d{1,2})/(\d{1,2})\b", low)
    if m_short and not re.search(r"\b\d{1,2}:\d{2}\b", m_short.group(0)):
        mo, dy = int(m_short.group(2)), int(m_short.group(1))
        if 1 <= mo <= 12 and 1 <= dy <= 31:
            try:
                return date(ref_year, mo, dy)
            except ValueError:
                pass
    m_txt = re.search(rf"\b(\d{{1,2}})\s+({_MESI_IT_PAT})(?:\s+(202\d))?\b", low)
    if m_txt:
        m_n = MESI_IT[m_txt.group(2)]
        yr = int(m_txt.group(3)) if m_txt.group(3) else ref_year
        try:
            return date(yr, m_n, int(m_txt.group(1)))
        except ValueError:
            pass
    return None


def _parse_it_time_str(text: str) -> tuple[int, int] | None:
    m = re.search(r"(?:ore\s+)?(\d{1,2})[:.](\d{2})", (text or "").lower())
    if not m:
        return None
    hh, mm = int(m.group(1)), int(m.group(2))
    if 0 <= hh <= 23 and 0 <= mm <= 59:
        return hh, mm
    return None


def _split_match_safe(text: str) -> tuple[str, str] | None:
    s = re.sub(r"\s+", " ", (text or "").replace("\\,", ",").strip())
    if not s:
        return None
    for pat in (r"\s+[-–—]\s+", r"\s+(?:vs\.?|v\.?)\s+"):
        parts = re.split(pat, s, maxsplit=1, flags=re.I)
        if len(parts) == 2 and parts[0].strip() and parts[1].strip():
            return parts[0].strip(), parts[1].strip()
    parts = re.split(r"\s*[-–—]\s*", s, maxsplit=1)
    if len(parts) == 2 and parts[0].strip() and parts[1].strip():
        return parts[0].strip(), parts[1].strip()
    return None


def build_world_juniors_fixtures(cfg: AppConfig) -> list[Fixture]:
    out: list[Fixture] = []
    for yr, mo, dy, hh, mm, home, away, venue, grp in WORLD_JUNIORS_2027:
        dt_utc = datetime(yr, mo, dy, hh, mm, tzinfo=ET_TZ).astimezone(timezone.utc)
        if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
            continue
        pair = canon_pair(home, away)
        if not pair:
            continue
        d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
        nets = {"NHL NETWORK"}
        if "Germania" in (home, away):
            nets.add("MAGENTASPORT DE")
        note = f"Impianto: {venue}"
        out.append(
            Fixture(
                id=f"hockey_su_ghiaccio:{d_rome}:{pair[0]}-{pair[1]}",
                sport="Hockey su ghiaccio",
                competition="Mondiali Hockey U20",
                start_utc=dt_utc,
                duration_min=155,
                home=home,
                away=away,
                venue=venue,
                round_label=grp,
                source="iihf_u20",
                pair_keys=[pair],
                us_broadcasts=nets,
                extra_note=note,
            )
        )
    return out


def build_spengler_cup_fixtures(cfg: AppConfig) -> list[Fixture]:
    out: list[Fixture] = []
    for yr, mo, dy, hh, mm, home, away, rnd in SPENGLER_CUP_2026:
        dt_utc = datetime(yr, mo, dy, hh, mm, tzinfo=cfg.display_tz).astimezone(timezone.utc)
        if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
            continue
        d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
        pair = canon_pair(home, away)
        slug = f"{pair[0]}-{pair[1]}" if pair else re.sub(r"[^a-z0-9]+", "", home.lower())[:24]
        out.append(
            Fixture(
                id=f"hockey_su_ghiaccio:{d_rome}:spengler_{slug}_{hh:02d}{mm:02d}",
                sport="Hockey su ghiaccio",
                competition="Coppa Spengler (Davos)",
                start_utc=dt_utc,
                duration_min=155,
                home=home,
                away=away,
                venue="Eisstadion Davos",
                round_label=rnd,
                source="spengler_cup",
                pair_keys=[pair] if pair else [],
                us_broadcasts={"RSI LA 2", "SRF 2", "RTS 2", "SPORTEUROPE.TV"},
                extra_note="98ª edizione del torneo natalizio di hockey più antico al mondo • Impianto: Eisstadion Davos • Free in Svizzera su RSI La 2 / SRF 2 / RTS 2",
            )
        )
    return out


def build_six_kings_slam_fixtures(cfg: AppConfig) -> list[Fixture]:
    out: list[Fixture] = []
    for yr, mo, dy, hh, mm, p1, p2, rnd in SIX_KINGS_SLAM_2026:
        dt_utc = datetime(yr, mo, dy, hh, mm, tzinfo=cfg.display_tz).astimezone(timezone.utc)
        if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
            continue
        d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
        pair = canon_pair(p1, p2)
        slug = f"{pair[0]}-{pair[1]}" if pair else re.sub(r"[^a-z0-9]+", "", p1.lower())[:24]
        out.append(
            Fixture(
                id=f"tennis:{d_rome}:sks_{slug}",
                sport="Tennis",
                competition="Six Kings Slam",
                start_utc=dt_utc,
                duration_min=120,
                home=p1,
                away=p2,
                venue="ANB Arena, Riad",
                round_label=rnd,
                source="six_kings_slam",
                pair_keys=[pair] if pair else [],
                us_broadcasts={"NETFLIX"},
                extra_note="Impianto: ANB Arena, Riad • Diretta esclusiva Netflix",
            )
        )
    return out


def build_verified_volley_cups_fixtures(cfg: AppConfig) -> list[Fixture]:
    out: list[Fixture] = []
    for yr, mo, dy, hh, mm, comp, rnd, home, away, venue, nets in VERIFIED_VOLLEY_CUPS_2026:
        dt_utc = datetime(yr, mo, dy, hh, mm, tzinfo=cfg.display_tz).astimezone(timezone.utc)
        if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
            continue
        pair = canon_pair(home, away, "Pallavolo")
        if not pair:
            continue
        d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
        note = f"49ª Del Monte® Coppa Italia SuperLega (gara unica) • Impianto: {venue}"
        out.append(
            Fixture(
                id=f"pallavolo:{d_rome}:{pair[0]}-{pair[1]}",
                sport="Pallavolo",
                competition=comp,
                start_utc=dt_utc,
                duration_min=120,
                home=home,
                away=away,
                venue=venue,
                round_label=rnd,
                source="verified_volley_cups",
                pair_keys=[pair],
                us_broadcasts=set(nets),
                extra_note=note,
            )
        )
    return out


def build_verified_static_slots(cfg: AppConfig) -> list[CalendarSlot]:
    slots: list[CalendarSlot] = []
    active_d_strs = {d.strftime("%Y-%m-%d") for d in _active_dates(cfg)}

    for yr, mo, dy, hh, mm, sp, comp, tit, v_toks, s_tag, sdisc in VERIFIED_WINTER_SLOTS:
        dt_w = datetime(yr, mo, dy, hh, mm, tzinfo=cfg.display_tz).astimezone(timezone.utc)
        d_s = f"{yr:04d}-{mo:02d}-{dy:02d}"
        if d_s not in active_d_strs:
            continue
        slots.append(
            CalendarSlot(
                sport=sp,
                competition=comp,
                date_local=d_s,
                source="verified_winter",
                venues=set(v_toks),
                subdisc=sdisc,
                session_tag=s_tag,
                start_utc=dt_w,
                title=tit,
                raw=f"{comp} {tit}",
            )
        )

    for d in _active_dates(cfg):
        d_s = d.strftime("%Y-%m-%d")

        if d_s in CX_CALENDAR_26_27:
            city, comp_cx = CX_CALENDAR_26_27[d_s]
            v_tokens = extract_venue_tokens(city, "Ciclismo") | {city.lower()}
            for sess_tag, h_cx, m_cx, gen_lbl in (("w", 13, 30, "Donne Élite"), ("m", 15, 0, "Uomini Élite")):
                dt_cx = datetime(d.year, d.month, d.day, h_cx, m_cx, tzinfo=cfg.display_tz).astimezone(timezone.utc)
                slots.append(
                    CalendarSlot(
                        sport="Ciclismo",
                        competition=f"{comp_cx} • {city}",
                        date_local=d_s,
                        source="cx_calendar",
                        venues=v_tokens,
                        subdisc="cyclocross",
                        session_tag=sess_tag,
                        start_utc=dt_cx,
                        title=f"Ciclocross {gen_lbl} - {city}",
                        raw=f"{comp_cx} {city} {gen_lbl}",
                    )
                )

        if PDC_WORLD_CH_START <= d <= PDC_WORLD_CH_END:
            if d in PDC_WORLD_CH_REST_DAYS:
                slots.append(
                    CalendarSlot(
                        sport="Snooker & Darts",
                        competition="Mondiali PDC Darts",
                        date_local=d_s,
                        source="pdc_calendar",
                        venues={"pdc", "darts", "alexandra palace"},
                        subdisc="darts",
                        is_rest_day=True,
                        raw="Pausa ufficiale PDC",
                    )
                )
            else:
                for sess_tag, hour_uk, minute_uk, label in (
                    ("aft", 12, 30, "Sessione Pomeridiana"),
                    ("eve", 19, 0, "Sessione Serale"),
                ):
                    if d == date(2027, 1, 3) and sess_tag == "aft":
                        continue
                    dt_s = datetime(d.year, d.month, d.day, hour_uk, minute_uk, tzinfo=LONDON_TZ).astimezone(timezone.utc)
                    slots.append(
                        CalendarSlot(
                            sport="Snooker & Darts",
                            competition="Mondiali PDC Darts",
                            date_local=d_s,
                            source="pdc_calendar",
                            venues={"pdc", "darts", "mondiali pdc", "freccette", "alexandra palace"},
                            subdisc="darts",
                            session_tag=sess_tag,
                            start_utc=dt_s,
                            title=f"Mondiali PDC • {label}",
                            raw=f"PDC World Darts Championship {label}",
                        )
                    )

        for d_ini, d_fin, sp, comp, v_toks, sdisc in VERIFIED_SEASONAL_WINDOWS:
            if d_ini <= d <= d_fin:
                if sp == "Motorsport" and sdisc == "dakar" and d == date(2027, 1, 17):
                    continue
                slots.append(
                    CalendarSlot(
                        sport=sp,
                        competition=comp,
                        date_local=d_s,
                        source="verified_calendar",
                        venues=set(v_toks),
                        subdisc=sdisc,
                        title=comp,
                        raw=comp,
                    )
                )
    return slots


def _parse_iso_dt(raw: str, fallback_tz: ZoneInfo) -> datetime | None:
    s = (raw or "").strip()
    if not s or "T" not in s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=fallback_tz)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


async def fetch_biathlon_ics(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[CalendarSlot], SourceReport]:
    """Biathlon Coppa del Mondo: primario API ufficiale IBU (api.biathlonresults.com) + fallback .ics."""
    t0 = time.monotonic()
    slots: list[CalendarSlot] = []
    win_s = cfg.window_start_local.strftime("%Y-%m-%d")
    win_e = cfg.window_end_local.strftime("%Y-%m-%d")
    win_d_ini, win_d_fin = cfg.window_start_local.date(), cfg.window_end_local.date()
    seas_yr = cfg.now_local.year if cfg.now_local.month >= 8 else cfg.now_local.year - 1
    season_id = f"{seas_yr % 100:02d}{(seas_yr + 1) % 100:02d}"
    errs: list[str] = []

    # 1) API JSON ufficiale IBU / Siwidata (zero auth)
    ev_url = f"https://api.biathlonresults.com/modules/sportapi/api/Events?SeasonId={season_id}&Level=1"
    ev_raw = await client.get_bytes_cached(ev_url, timeout=10.0, max_age_sec=21600, persist_blob=True)
    if ev_raw:
        try:
            ev_list = json.loads(ev_raw.decode("utf-8", errors="replace"))
            active_events: list[tuple[str, str]] = []
            for ev in (ev_list if isinstance(ev_list, list) else []):
                if not isinstance(ev, dict):
                    continue
                ev_id = str(ev.get("EventId") or "").strip()
                sd = str(ev.get("StartDate") or "")[:10]
                ed = str(ev.get("EndDate") or "")[:10]
                if not ev_id or not sd:
                    continue
                try:
                    d1 = date.fromisoformat(sd)
                    d2 = date.fromisoformat(ed) if ed else d1
                except ValueError:
                    continue
                if d2 < win_d_ini or d1 > win_d_fin:
                    continue
                place = str(ev.get("ShortDescription") or ev.get("Organizer") or ev.get("Description") or "").strip()
                active_events.append((ev_id, place))

            async def _load_comps(ev_id: str, place: str) -> None:
                c_url = f"https://api.biathlonresults.com/modules/sportapi/api/Competitions?EventId={ev_id}"
                c_raw = await client.get_bytes_cached(c_url, timeout=10.0, max_age_sec=7200, persist_blob=True)
                if not c_raw:
                    return
                try:
                    comps = json.loads(c_raw.decode("utf-8", errors="replace"))
                except Exception:
                    return
                for comp in (comps if isinstance(comps, list) else []):
                    if not isinstance(comp, dict):
                        continue
                    dt_utc = _parse_iso_dt(str(comp.get("StartTime") or ""), timezone.utc)
                    if not dt_utc:
                        continue
                    d_loc = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                    if not (win_s <= d_loc <= win_e):
                        continue
                    desc = str(comp.get("ShortDescription") or comp.get("Description") or "Gara").strip()
                    loc_lbl = str(comp.get("Location") or place).strip()
                    v_toks = extract_venue_tokens(f"{loc_lbl} {desc}", "Biathlon & Fondo")
                    if loc_lbl:
                        v_toks.add(loc_lbl.lower())
                    slots.append(
                        CalendarSlot(
                            sport="Biathlon & Fondo",
                            competition=f"Coppa del Mondo Biathlon • {loc_lbl}" if loc_lbl else "Coppa del Mondo Biathlon",
                            date_local=d_loc,
                            source="ibu_api",
                            venues=v_toks,
                            subdisc="biathlon",
                            session_tag=extract_session_tag(desc),
                            start_utc=dt_utc,
                            title=f"Biathlon {desc} - {loc_lbl}" if loc_lbl else f"Biathlon {desc}",
                            raw=f"Biathlon {desc} {loc_lbl}".strip(),
                        )
                    )

            if active_events:
                await asyncio.gather(*(_load_comps(eid, plc) for eid, plc in active_events), return_exceptions=True)
        except Exception as e:
            errs.append(f"ibu_api:{type(e).__name__}")
    elif ev_url in client.last_errors:
        errs.append(f"ibu_api:{client.last_errors[ev_url]}")

    # 2) Fallback: calendario pubblico .ics
    if not slots:
        url = "https://biathlonpredictor.eu/kalender.ics"
        raw_b = await client.get_bytes_cached(url, timeout=12.0, max_age_sec=21600, persist_blob=True)
        if raw_b:
            ics = raw_b.decode("utf-8", errors="replace")
            if "BEGIN:VCALENDAR" in ics:
                unfolded = re.sub(r"\r?\n[ \t]", "", ics)
                for blk in unfolded.split("BEGIN:VEVENT")[1:]:
                    body = blk.split("END:VEVENT")[0]
                    m_dt = re.search(r"DTSTART(?:;([^:\r\n]+))?:([0-9]{8}T[0-9]{6}Z?)", body)
                    m_sum = re.search(r"SUMMARY(?:;[^:\r\n]+)?:([^\r\n]+)", body)
                    if not m_dt or not m_sum:
                        continue
                    raw_dt, params = m_dt.group(2), m_dt.group(1) or ""
                    try:
                        if raw_dt.endswith("Z"):
                            dt_utc = datetime.strptime(raw_dt, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
                        else:
                            m_tz = re.search(r"TZID=([^;:]+)", params)
                            tz_src = ZoneInfo(m_tz.group(1)) if m_tz else cfg.display_tz
                            dt_utc = datetime.strptime(raw_dt, "%Y%m%dT%H%M%S").replace(tzinfo=tz_src).astimezone(timezone.utc)
                    except Exception:
                        continue
                    d_loc = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                    if not (win_s <= d_loc <= win_e):
                        continue
                    summary = m_sum.group(1).replace("\\,", ",").strip()
                    m_loc = re.search(r"LOCATION(?:;[^:\r\n]+)?:([^\r\n]+)", body)
                    venue = m_loc.group(1).replace("\\,", ",").strip() if m_loc else ""
                    v_toks = extract_venue_tokens(f"{venue} {summary}", "Biathlon & Fondo")
                    if venue:
                        v_toks.add(venue.lower())
                    slots.append(
                        CalendarSlot(
                            sport="Biathlon & Fondo",
                            competition=f"Coppa del Mondo Biathlon • {venue}" if venue else "Coppa del Mondo Biathlon",
                            date_local=d_loc,
                            source="biathlon_ics",
                            venues=v_toks,
                            subdisc="biathlon",
                            session_tag=extract_session_tag(summary),
                            start_utc=dt_utc,
                            title=f"Biathlon {summary}",
                            raw=f"Biathlon {summary} {venue}".strip(),
                        )
                    )
        elif url in client.last_errors:
            errs.append(f"ics:{client.last_errors[url]}")

    return slots, SourceReport(
        key="biathlon_ics",
        kind="fixture",
        raw_items=len(slots),
        latency_ms=int((time.monotonic() - t0) * 1000),
        error="; ".join(errs) if not slots and errs else "",
    )


def _parse_fis_date_range(txt: str, default_yr: int) -> tuple[date, date] | None:
    s = re.sub(r"\s+", " ", (txt or "").strip().lower())
    m_rng = re.search(r"\b(\d{1,2})\s*[-–]\s*(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\s+(202\d)\b", s)
    if m_rng:
        mo, yr = MESI_EN[m_rng.group(3)], int(m_rng.group(4))
        try:
            return date(yr, mo, int(m_rng.group(1))), date(yr, mo, int(m_rng.group(2)))
        except ValueError:
            return None
    m_rng2 = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\s*[-–]\s*(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\s+(202\d)\b", s)
    if m_rng2:
        yr = int(m_rng2.group(5))
        m1, m2 = MESI_EN[m_rng2.group(2)], MESI_EN[m_rng2.group(4)]
        try:
            return date(yr - (1 if m1 > m2 else 0), m1, int(m_rng2.group(1))), date(yr, m2, int(m_rng2.group(3)))
        except ValueError:
            return None
    m_one = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)(?:\s+(202\d))?\b", s)
    if m_one:
        mo = MESI_EN[m_one.group(2)]
        yr = int(m_one.group(3)) if m_one.group(3) else default_yr
        try:
            d1 = date(yr, mo, int(m_one.group(1)))
            return d1, d1
        except ValueError:
            return None
    return None


async def fetch_fis_official(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[CalendarSlot], SourceReport]:
    """Calendario ufficiale Coppa del Mondo FIS (AL, CC, JP, NK, SB) da fis-ski.com."""
    t0 = time.monotonic()
    slots: list[CalendarSlot] = []
    seen_slots: set[tuple[str, str, str, str]] = set()
    win_ini, win_fin = cfg.window_start_local.date(), cfg.window_end_local.date()
    season_code = cfg.now_local.year + (1 if cfg.now_local.month >= 7 else 0)
    errs: list[str] = []

    async def _one_sector(sec_code: str, sport: str, sdisc: str) -> None:
        url = (
            f"https://www.fis-ski.com/DB/general/calendar-results.html"
            f"?eventselection=&place=&sectorcode={sec_code}&seasoncode={season_code}&categorycode=WC"
        )
        raw_b = await client.get_bytes_cached(url, timeout=12.0, max_age_sec=21600, persist_blob=True)
        if not raw_b:
            if url in client.last_errors:
                errs.append(f"{sec_code}:{client.last_errors[url]}")
            return
        sp = BeautifulSoup(raw_b.decode("utf-8", errors="replace"), "html.parser")
        for row in sp.select(".table-row, a.table-row"):
            row_txt = re.sub(r"\s+", " ", row.get_text(" ", strip=True)).strip()
            if not row_txt or len(row_txt) < 8:
                continue
            rng = _parse_fis_date_range(row_txt, cfg.now_local.year)
            if not rng:
                continue
            d_ini, d_fin = rng
            if d_fin < win_ini or d_ini > win_fin:
                continue
            place_el = row.select_one(".clip-xs, .g-md-5, .g-lg-5, [class*='place']")
            place = re.sub(r"\s+", " ", place_el.get_text(" ", strip=True)).strip() if place_el else ""
            if not place:
                continue
            place_clean = re.sub(r"\b(?:WC|QUA|TRA|IND|DH|SG|GS|SL|AC|SP|MS|PU|RL)\b.*$", "", place).strip(" •-,/")
            if len(place_clean) < 3:
                continue
            v_toks = extract_venue_tokens(place_clean, sport) | {place_clean.lower()}
            cur_d = max(d_ini, win_ini)
            while cur_d <= min(d_fin, win_fin):
                d_s = cur_d.strftime("%Y-%m-%d")
                sig = (sport, d_s, sdisc, place_clean.lower())
                if sig not in seen_slots:
                    seen_slots.add(sig)
                    slots.append(
                        CalendarSlot(
                            sport=sport,
                            competition=f"Coppa del Mondo • {place_clean}",
                            date_local=d_s,
                            source="fis_official",
                            venues=v_toks,
                            subdisc=sdisc,
                            title=f"{sport} - {place_clean}",
                            raw=f"{row_txt[:140]}",
                        )
                    )
                cur_d += timedelta(days=1)

    await asyncio.gather(*(_one_sector(sc, sp, sd) for sc, sp, sd in _FIS_WC_SECTORS), return_exceptions=True)

    return slots, SourceReport(
        key="fis_official",
        kind="fixture",
        raw_items=len(slots),
        latency_ms=int((time.monotonic() - t0) * 1000),
        error="; ".join(errs) if not slots and errs else "",
    )


async def fetch_fisi_db(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[CalendarSlot], SourceReport]:
    t0 = time.monotonic()
    slots: list[CalendarSlot] = []
    seen_slots: set[tuple[str, str, str, str]] = set()
    url = "https://onlinepubblico.fisi.org/calendario.aspx?vista=tabella"
    html = await client.get_text(url, timeout=12.0)
    if not html:
        return slots, SourceReport(key="fisi_db", kind="fixture", error=client.last_errors.get(url, "nessuna risposta"), latency_ms=int((time.monotonic() - t0) * 1000))

    win_ini, win_fin = cfg.window_start_local.date(), cfg.window_end_local.date()
    try:
        for tr in BeautifulSoup(html, "html.parser").find_all("tr"):
            cols = [re.sub(r"\s+", " ", td.get_text(" ", strip=True)).strip() for td in tr.find_all("td")]
            if len(cols) < 8:
                continue
            m1 = re.search(r"(\d{2}/\d{2}/202\d)", cols[0])
            m2 = re.search(r"(\d{2}/\d{2}/202\d)", cols[1])
            if not m1:
                continue
            d_ini = datetime.strptime(m1.group(1), "%d/%m/%Y").date()
            d_fin = datetime.strptime(m2.group(1), "%d/%m/%Y").date() if m2 else d_ini
            if d_fin < win_ini or d_ini > win_fin:
                continue
            denom, liv, sett, spec, loc = cols[3], cols[4].lower(), cols[5].lower(), cols[6], cols[7]
            if re.match(r"^(?:\d{4,6}\s*-|\()", loc) and spec and spec.lower() not in _FISI_SECTOR_MAP:
                loc = spec
            dl_low = f"{denom} {liv} {spec} {loc}".lower()
            if _FISI_MINOR_RE.search(dl_low):
                continue
            is_wc = bool(_FISI_WC_EXPLICIT_RE.search(dl_low))
            if not is_wc and not ("internazionale" in liv and _FISI_WC_VENUES_RE.search(f"{denom} {spec} {loc}")):
                continue
            sport_f = _FISI_SECTOR_MAP.get(sett) or _FISI_SECTOR_MAP.get(spec.lower())
            if not sport_f:
                continue
            if "biathlon" in sett:
                sdisc = "biathlon"
            elif "combinata" in sett:
                sdisc = "nordic_combined"
            elif "fondo" in sett:
                sdisc = "cross_country"
            else:
                sdisc = ""
            loc_clean = re.sub(r"\s*\([^)]*\)\s*", " ", loc).strip(" -")
            v_toks = extract_venue_tokens(loc_clean, sport_f) | ({loc_clean.lower()} if len(loc_clean) >= 3 else set())
            cur_d = max(d_ini, win_ini)
            while cur_d <= min(d_fin, win_fin):
                d_s = cur_d.strftime("%Y-%m-%d")
                sig = (sport_f, d_s, sdisc, loc_clean.lower())
                if sig not in seen_slots:
                    seen_slots.add(sig)
                    slots.append(
                        CalendarSlot(
                            sport=sport_f,
                            competition=f"Coppa del Mondo • {loc_clean}" if loc_clean else "Coppa del Mondo",
                            date_local=d_s,
                            source="fisi_db",
                            venues=v_toks,
                            subdisc=sdisc,
                            title=f"{sport_f} - {loc_clean}".strip(" -"),
                            raw=f"{spec} {denom} {loc_clean}".strip(),
                        )
                    )
                cur_d += timedelta(days=1)
    except Exception as e:
        return slots, SourceReport(key="fisi_db", kind="fixture", error=f"{type(e).__name__}: {e}", latency_ms=int((time.monotonic() - t0) * 1000))

    return slots, SourceReport(key="fisi_db", kind="fixture", raw_items=len(slots), latency_ms=int((time.monotonic() - t0) * 1000))


def _parse_legavolley_html(
    html: str,
    cfg: AppConfig,
    comp_lbl: str,
    out: list[Fixture],
    seen_ids: set[str],
) -> None:
    sp = BeautifulSoup(html, "html.parser")
    cur_date: date | None = None
    cur_time: tuple[int, int] | None = None
    for el in sp.find_all(["h2", "h3", "h4", "th", "tr"]):
        row_txt = re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()
        if not row_txt:
            continue
        if el.name in ("h2", "h3", "h4", "th"):
            dh = _parse_it_date_str(row_txt, cfg.now_local.year)
            if dh:
                cur_date = dh
                th = _parse_it_time_str(row_txt)
                if th:
                    cur_time = th
            continue
        cols = [re.sub(r"\s+", " ", td.get_text(" ", strip=True)).strip() for td in el.find_all("td")]
        if len(cols) < 4:
            dh = _parse_it_date_str(row_txt, cfg.now_local.year)
            if dh and len(cols) <= 2:
                cur_date = dh
                cur_time = _parse_it_time_str(row_txt) or cur_time
            continue
        row_date = _parse_it_date_str(row_txt, cfg.now_local.year) or cur_date
        row_time = _parse_it_time_str(cols[-1]) or _parse_it_time_str(row_txt) or cur_time
        if not row_date or not row_time:
            continue
        dt_utc = datetime(row_date.year, row_date.month, row_date.day, row_time[0], row_time[1], tzinfo=cfg.display_tz).astimezone(timezone.utc)
        if not (cfg.window_start_utc - timedelta(hours=6) <= dt_utc <= cfg.window_end_utc + timedelta(hours=6)):
            continue
        res_idx = next((idx for idx, c in enumerate(cols) if re.match(r"^\d+-\d+$", c) or c in ("-", "")), -1)
        if res_idx >= 1 and res_idx + 1 < len(cols) and len(cols[res_idx - 1]) >= 3 and len(cols[res_idx + 1]) >= 3:
            h_raw, a_raw = cols[res_idx - 1], cols[res_idx + 1]
        else:
            pair_raw = _split_match_safe(" - ".join(cols[:3]))
            if not pair_raw:
                continue
            h_raw, a_raw = pair_raw
        t1, t2 = _clean_it_club_display(h_raw), _clean_it_club_display(a_raw)
        pair = canon_pair(t1, t2, "Pallavolo")
        if not pair:
            continue
        d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
        fx_id = f"pallavolo:{d_rome}:{pair[0]}-{pair[1]}"
        if fx_id in seen_ids:
            continue
        seen_ids.add(fx_id)
        venue = cols[-2] if len(cols) >= 6 else ""
        tv_tags = _extract_it_tv_tags(row_txt, allow_vbtv=True) | {"VBTV"}
        out.append(
            Fixture(
                id=fx_id,
                sport="Pallavolo",
                competition=comp_lbl,
                start_utc=dt_utc,
                duration_min=120,
                home=t1,
                away=t2,
                venue=venue,
                source="superlega_ics",
                pair_keys=[pair],
                us_broadcasts=tv_tags,
                extra_note=f"Impianto: {venue}" if venue else "",
            )
        )


async def fetch_superlega_ics(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], SourceReport]:
    """SuperLega + Coppa Italia + Supercoppa da legavolley.it (scoperta dinamica IdCampionato) + fallback .ics."""
    t0 = time.monotonic()
    out: list[Fixture] = []
    seen_ids: set[str] = set()
    errs: list[str] = []

    lv_url = "https://www.legavolley.it/calendario/"
    html = await client.get_text(lv_url, timeout=12.0, impersonate=True)
    extra_pages: list[tuple[str, str]] = []

    if html:
        _parse_legavolley_html(html, cfg, "SuperLega", out, seen_ids)
        sp = BeautifulSoup(html, "html.parser")
        seen_urls: set[str] = {lv_url}
        seas_yr = cfg.now_local.year if cfg.now_local.month >= 8 else cfg.now_local.year - 1
        # Scopri dinamicamente Coppa Italia SuperLega e Supercoppa dalle <option> o <a>
        for opt in sp.find_all("option"):
            txt = re.sub(r"\s+", " ", opt.get_text(" ", strip=True)).strip()
            val = str(opt.get("value") or "").strip()
            if not val.isdigit():
                continue
            if re.search(r"coppa\s+italia\s+superlega", txt, re.I):
                u = f"https://www.legavolley.it/calendario/?Anno={seas_yr}&IdCampionato={val}"
                if u not in seen_urls:
                    seen_urls.add(u)
                    extra_pages.append((u, "Coppa Italia SuperLega"))
            elif re.search(r"supercoppa", txt, re.I) and not re.search(r"\ba[23]\b", txt, re.I):
                u = f"https://www.legavolley.it/calendario/?Anno={seas_yr}&IdCampionato={val}"
                if u not in seen_urls:
                    seen_urls.add(u)
                    extra_pages.append((u, "Supercoppa SuperLega"))
        for a_el in sp.find_all("a", href=True):
            href = urljoin(lv_url, str(a_el["href"]))
            txt = re.sub(r"\s+", " ", a_el.get_text(" ", strip=True)).strip()
            if "IdCampionato=" in href and href not in seen_urls:
                if re.search(r"coppa\s+italia\s+superlega", txt, re.I):
                    seen_urls.add(href)
                    extra_pages.append((href, "Coppa Italia SuperLega"))
                elif re.search(r"supercoppa", txt, re.I) and not re.search(r"\ba[23]\b", txt, re.I):
                    seen_urls.add(href)
                    extra_pages.append((href, "Supercoppa SuperLega"))
        # Fallback URL ufficiale Coppa Italia SuperLega 2026/27 verificato su legavolley.it
        if seas_yr == 2026:
            ci_26 = "https://www.legavolley.it/calendario/?Anno=2026&IdCampionato=1015"
            if ci_26 not in seen_urls:
                extra_pages.append((ci_26, "Coppa Italia SuperLega"))
    elif lv_url in client.last_errors:
        errs.append(f"legavolley:{client.last_errors[lv_url]}")

    if extra_pages:
        async def _load_extra(u: str, c_lbl: str) -> None:
            h_ex = await client.get_text(u, timeout=12.0, impersonate=True)
            if h_ex:
                _parse_legavolley_html(h_ex, cfg, c_lbl, out, seen_ids)

        await asyncio.gather(*(_load_extra(u, c) for u, c in extra_pages[:4]), return_exceptions=True)

    ics_url = "https://calendar.google.com/calendar/ical/7nqd1t2thot1erft82077v19ac@group.calendar.google.com/public/basic.ics"
    if not out:
        ics = await client.get_text(ics_url, timeout=10.0)
        if ics and "BEGIN:VCALENDAR" in ics:
            unfolded = re.sub(r"\r?\n[ \t]", "", ics)
            for blk in unfolded.split("BEGIN:VEVENT")[1:]:
                body = blk.split("END:VEVENT")[0]
                m_dt = re.search(r"DTSTART(?:;([^:\r\n]+))?:([0-9]{8}T[0-9]{6}Z?)", body)
                m_sum = re.search(r"SUMMARY(?:;[^:\r\n]+)?:([^\r\n]+)", body)
                if not m_dt or not m_sum:
                    continue
                raw_dt, params = m_dt.group(2), m_dt.group(1) or ""
                try:
                    if raw_dt.endswith("Z"):
                        dt_utc = datetime.strptime(raw_dt, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
                    else:
                        m_tz = re.search(r"TZID=([^;:]+)", params)
                        tz_src = ZoneInfo(m_tz.group(1)) if m_tz else cfg.display_tz
                        dt_utc = datetime.strptime(raw_dt, "%Y%m%dT%H%M%S").replace(tzinfo=tz_src).astimezone(timezone.utc)
                except Exception:
                    continue
                if not (cfg.window_start_utc - timedelta(hours=6) <= dt_utc <= cfg.window_end_utc + timedelta(hours=6)):
                    continue
                parts = _split_match_safe(m_sum.group(1))
                if not parts:
                    continue
                t1, t2 = _clean_it_club_display(parts[0]), _clean_it_club_display(parts[1])
                pair = canon_pair(t1, t2, "Pallavolo")
                if not pair:
                    continue
                d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                fx_id = f"pallavolo:{d_rome}:{pair[0]}-{pair[1]}"
                if fx_id in seen_ids:
                    continue
                seen_ids.add(fx_id)
                out.append(
                    Fixture(
                        id=fx_id,
                        sport="Pallavolo",
                        competition="SuperLega",
                        start_utc=dt_utc,
                        duration_min=120,
                        home=t1,
                        away=t2,
                        source="superlega_ics",
                        pair_keys=[pair],
                        us_broadcasts={"VBTV"},
                    )
                )
        elif ics_url in client.last_errors:
            errs.append(f"gcal:{client.last_errors[ics_url]}")

    return out, SourceReport(
        key="superlega_ics",
        kind="fixture",
        raw_items=len(out),
        latency_ms=int((time.monotonic() - t0) * 1000),
        error="; ".join(errs) if not out and errs else "",
    )


def _parse_lvf_html(
    html: str,
    cfg: AppConfig,
    comp_lbl: str,
    out: list[Fixture],
    seen_ids: set[str],
) -> None:
    sp = BeautifulSoup(html, "html.parser")
    cur_date: date | None = None
    cur_time: tuple[int, int] | None = None

    # Parser 1: tabelle classiche <tr><td>
    for el in sp.find_all(["h2", "h3", "h4", "th", "tr"]):
        row_txt = re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()
        if not row_txt:
            continue
        if el.name in ("h2", "h3", "h4", "th"):
            dh = _parse_it_date_str(row_txt, cfg.now_local.year)
            if dh:
                cur_date = dh
                th = _parse_it_time_str(row_txt)
                if th:
                    cur_time = th
            continue
        cols = [re.sub(r"\s+", " ", td.get_text(" ", strip=True)).strip() for td in el.find_all("td")]
        if len(cols) < 2:
            dh = _parse_it_date_str(row_txt, cfg.now_local.year)
            if dh:
                cur_date = dh
                cur_time = _parse_it_time_str(row_txt) or cur_time
            continue
        note_col = cols[-1] if len(cols) >= 4 else ""
        row_date = _parse_it_date_str(note_col, cfg.now_local.year) or _parse_it_date_str(row_txt, cfg.now_local.year) or cur_date
        row_time = _parse_it_time_str(note_col) or _parse_it_time_str(row_txt) or cur_time
        if not row_date or not row_time:
            continue
        dt_utc = datetime(row_date.year, row_date.month, row_date.day, row_time[0], row_time[1], tzinfo=cfg.display_tz).astimezone(timezone.utc)
        if not (cfg.window_start_utc - timedelta(hours=6) <= dt_utc <= cfg.window_end_utc + timedelta(hours=6)):
            continue

        match_pair: tuple[str, str] | None = None
        for col in cols[:3]:
            cand = _split_match_safe(col)
            if cand and len(cand[0]) >= 3 and len(cand[1]) >= 3 and not re.search(r"giornata|arbitri|impianto", col, re.I):
                match_pair = cand
                break
        if not match_pair:
            continue
        t1, t2 = _clean_it_club_display(match_pair[0]), _clean_it_club_display(match_pair[1])
        pair = canon_pair(t1, t2, "Pallavolo")
        if not pair:
            continue
        d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
        fx_id = f"pallavolo:{d_rome}:a1f_{pair[0]}-{pair[1]}"
        if fx_id in seen_ids:
            continue
        seen_ids.add(fx_id)
        venue = cols[-2] if len(cols) >= 5 else ""
        tv_tags = _extract_it_tv_tags(note_col or row_txt, allow_vbtv=False, allow_lvf_yt=True) | {"DAZN IT"}
        out.append(
            Fixture(
                id=fx_id,
                sport="Pallavolo",
                competition=comp_lbl,
                start_utc=dt_utc,
                duration_min=120,
                home=t1,
                away=t2,
                venue=venue,
                source="lvf_a1_html",
                pair_keys=[pair],
                us_broadcasts=tv_tags,
                extra_note=f"Impianto: {venue}" if venue else "",
            )
        )

    # Parser 2 (fallback per layout moderni a card/div)
    if not out:
        for blk in sp.select("article, .match-row, .card-match, [class*='calendar-item'], [class*='gara']"):
            txt = re.sub(r"\s+", " ", blk.get_text(" ", strip=True)).strip()
            if len(txt) < 12 or len(txt) > 260:
                continue
            d_p = _parse_it_date_str(txt, cfg.now_local.year)
            t_p = _parse_it_time_str(txt)
            if not d_p or not t_p:
                continue
            dt_utc = datetime(d_p.year, d_p.month, d_p.day, t_p[0], t_p[1], tzinfo=cfg.display_tz).astimezone(timezone.utc)
            if not (cfg.window_start_utc - timedelta(hours=6) <= dt_utc <= cfg.window_end_utc + timedelta(hours=6)):
                continue
            pair_raw = _split_match_safe(txt)
            if not pair_raw:
                continue
            t1, t2 = _clean_it_club_display(pair_raw[0]), _clean_it_club_display(pair_raw[1])
            pair = canon_pair(t1, t2, "Pallavolo")
            if not pair:
                continue
            d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
            fx_id = f"pallavolo:{d_rome}:a1f_{pair[0]}-{pair[1]}"
            if fx_id in seen_ids:
                continue
            seen_ids.add(fx_id)
            tv_tags = _extract_it_tv_tags(txt, allow_vbtv=False, allow_lvf_yt=True) | {"DAZN IT"}
            out.append(
                Fixture(
                    id=fx_id,
                    sport="Pallavolo",
                    competition=comp_lbl,
                    start_utc=dt_utc,
                    duration_min=120,
                    home=t1,
                    away=t2,
                    source="lvf_a1_html",
                    pair_keys=[pair],
                    us_broadcasts=tv_tags,
                )
            )


async def fetch_lvf_a1_html(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], SourceReport]:
    """Lega Volley Femminile Serie A1 Fineco + Coppa Italia A1 (legavolleyfemminile.it)."""
    t0 = time.monotonic()
    out: list[Fixture] = []
    seen_ids: set[str] = set()
    seas_yr = cfg.now_local.year if cfg.now_local.month >= 8 else cfg.now_local.year - 1
    url = f"https://www.legavolleyfemminile.it/calendario/?serie=1&stagione={seas_yr}"
    html = await client.get_text(url, timeout=12.0, impersonate=True)
    if not html:
        return out, SourceReport(
            key="lvf_a1_html",
            kind="fixture",
            raw_items=0,
            latency_ms=int((time.monotonic() - t0) * 1000),
            error=client.last_errors.get(url, "nessuna risposta"),
        )

    _parse_lvf_html(html, cfg, "Serie A1 Femminile", out, seen_ids)

    # Scopri dinamicamente il calendario Coppa Italia A1 dal menu
    sp = BeautifulSoup(html, "html.parser")
    extra_urls: list[str] = []
    for a_el in sp.find_all("a", href=True):
        href = urljoin(url, str(a_el["href"]))
        txt = re.sub(r"\s+", " ", a_el.get_text(" ", strip=True)).strip()
        if "calendario" in href.lower() and href != url:
            if re.search(r"coppa\s+italia\s+a1", f"{txt} {href}", re.I) or ("campionato=" in href.lower() and "coppa" in txt.lower() and "a2" not in txt.lower()):
                if href not in extra_urls:
                    extra_urls.append(href)
    if extra_urls:
        extras = await asyncio.gather(
            *(client.get_text(u, timeout=12.0, impersonate=True) for u in extra_urls[:2]),
            return_exceptions=True,
        )
        for h_ex in extras:
            if isinstance(h_ex, str) and h_ex:
                _parse_lvf_html(h_ex, cfg, "Coppa Italia A1 Femminile", out, seen_ids)

    return out, SourceReport(
        key="lvf_a1_html",
        kind="fixture",
        raw_items=len(out),
        latency_ms=int((time.monotonic() - t0) * 1000),
    )


def _walk_json_for_lba_games(node: Any, out_raw: list[dict[str, Any]]) -> None:
    if isinstance(node, list):
        for item in node:
            _walk_json_for_lba_games(item, out_raw)
    elif isinstance(node, dict):
        keys_l = {str(k).lower() for k in node.keys()}
        has_teams = (
            ("home_team" in keys_l and "visitor_team" in keys_l)
            or ("h_team_name" in keys_l and "v_team_name" in keys_l)
            or ("home" in keys_l and "away" in keys_l)
            or ("hometeam" in keys_l and "awayteam" in keys_l)
        )
        has_dt = any(k in keys_l for k in ("match_datetime", "gamedate", "match_date", "date", "utcdate", "datetime"))
        if has_teams and has_dt:
            out_raw.append(node)
            return
        for v in node.values():
            if isinstance(v, (dict, list)):
                _walk_json_for_lba_games(v, out_raw)


def _parse_lba_match_dict(g: dict[str, Any], cfg: AppConfig) -> Fixture | None:
    raw_dt = str(
        g.get("match_datetime") or g.get("matchDate") or g.get("gameDate")
        or g.get("utcDate") or g.get("datetime") or g.get("date") or ""
    ).strip()
    dt_utc: datetime | None = _parse_iso_dt(raw_dt, cfg.display_tz)
    if not dt_utc:
        d_p = _parse_it_date_str(raw_dt, cfg.now_local.year)
        t_p = _parse_it_time_str(raw_dt)
        if d_p and t_p:
            dt_utc = datetime(d_p.year, d_p.month, d_p.day, t_p[0], t_p[1], tzinfo=cfg.display_tz).astimezone(timezone.utc)
    if not dt_utc or not (cfg.window_start_utc - timedelta(hours=6) <= dt_utc <= cfg.window_end_utc + timedelta(hours=6)):
        return None

    def _team_str(val: Any) -> str:
        if isinstance(val, dict):
            return str(val.get("name") or val.get("team_name") or val.get("short_name") or "").strip()
        return str(val or "").strip()

    h_raw = _team_str(g.get("home_team") or g.get("h_team_name") or g.get("homeTeam") or g.get("home"))
    a_raw = _team_str(g.get("visitor_team") or g.get("v_team_name") or g.get("awayTeam") or g.get("away"))
    if not h_raw or not a_raw:
        return None
    t1, t2 = _clean_it_club_display(h_raw), _clean_it_club_display(a_raw)
    pair = canon_pair(t1, t2)
    if not pair:
        return None

    venue = str(g.get("plant_name") or g.get("venue") or "").strip()
    b_raw = g.get("broadcasters") or g.get("tv") or g.get("watch") or []
    if isinstance(b_raw, list):
        b_txt = " ".join(
            str(x.get("name") or x.get("title") or x.get("code") or "") if isinstance(x, dict) else str(x)
            for x in b_raw
        )
    else:
        b_txt = str(b_raw)
    tv_tags = _extract_it_tv_tags(b_txt) | {"LBA TV"}
    d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
    return Fixture(
        id=f"basket:{d_rome}:{pair[0]}-{pair[1]}",
        sport="Basket",
        competition="Serie A SisalClub",
        start_utc=dt_utc,
        duration_min=125,
        home=t1,
        away=t2,
        venue=venue,
        source="lba_italy",
        pair_keys=[pair],
        us_broadcasts=tv_tags,
        extra_note=f"Impianto: {venue}" if venue else "",
    )


async def fetch_lba_italy(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], SourceReport]:
    """LBA Serie A SisalClub via API JSON ufficiale legabasket.it/api/... (+ fallback __NEXT_DATA__)."""
    t0 = time.monotonic()
    out: list[Fixture] = []
    seen_ids: set[str] = set()
    api_headers = {"Accept": "application/json"}
    seas_yr = cfg.now_local.year if cfg.now_local.month >= 8 else cfg.now_local.year - 1
    errs: list[str] = []

    champ_id = 602
    cs_url = "https://www.legabasket.it/api/v1/championships?items=50&cs_id=1&page=1"
    cs_txt = await client.get_text(cs_url, timeout=10.0, headers=api_headers)
    if cs_txt:
        try:
            cs_payload = json.loads(cs_txt)
            items = cs_payload.get("data") or cs_payload.get("championships") or []
            if isinstance(items, dict):
                items = items.get("championships") or items.get("data") or []
            best_score = -1
            for ch in (items if isinstance(items, list) else []):
                if not isinstance(ch, dict):
                    continue
                cid = ch.get("id") or ch.get("championship_id")
                if not str(cid).isdigit():
                    continue
                yr_match = str(ch.get("year")) == str(seas_yr)
                focus = bool(ch.get("focus_on"))
                is_rs = str(ch.get("ctype_code") or "").upper() == "RS" or "regular season" in str(ch.get("full_name") or "").lower()
                is_po = str(ch.get("ctype_code") or "").upper() == "PO" or "play off" in str(ch.get("full_name") or "").lower()
                score = (10 if yr_match else 0) + (5 if focus else 0) + (3 if is_rs else (2 if is_po else 0))
                if score > best_score and (yr_match or focus):
                    best_score = score
                    champ_id = int(cid)
        except json.JSONDecodeError:
            pass

    cal_base = f"https://www.legabasket.it/api/championships/get-championships-calendar-by-id?id={champ_id}"
    cur_txt = await client.get_text(cal_base, timeout=12.0, headers=api_headers)
    cur_day: int | None = None
    valid_days: list[int] = []

    def _consume_lba_payload(raw_txt: str) -> None:
        nonlocal cur_day
        try:
            payload = json.loads(raw_txt)
        except json.JSONDecodeError:
            return
        data_obj = payload.get("data") if isinstance(payload, dict) else None
        matches: list[Any] = []
        if isinstance(data_obj, dict) and isinstance(data_obj.get("matches"), list):
            matches = data_obj["matches"]
        elif isinstance(payload, dict) and isinstance(payload.get("matches"), list):
            matches = payload["matches"]
        elif isinstance(data_obj, list):
            matches = data_obj

        if not valid_days and isinstance(payload, dict):
            flt = payload.get("filters") or (data_obj.get("filters") if isinstance(data_obj, dict) else None)
            if isinstance(flt, dict):
                for d_item in (flt.get("days") or []):
                    if isinstance(d_item, dict):
                        ds = d_item.get("day_serial") or d_item.get("d")
                        if str(ds).isdigit():
                            valid_days.append(int(ds))

        for g in matches:
            if not isinstance(g, dict):
                continue
            if cur_day is None:
                ds = g.get("day_serial") or g.get("day")
                if str(ds).isdigit():
                    cur_day = int(ds)
            fx = _parse_lba_match_dict(g, cfg)
            if fx and fx.id not in seen_ids:
                seen_ids.add(fx.id)
                out.append(fx)

    if cur_txt:
        _consume_lba_payload(cur_txt)
        neighbor_days: list[int] = []
        if cur_day is not None:
            if valid_days and cur_day in valid_days:
                idx = valid_days.index(cur_day)
                for n_idx in (idx - 1, idx + 1):
                    if 0 <= n_idx < len(valid_days):
                        neighbor_days.append(valid_days[n_idx])
            else:
                if cur_day > 1:
                    neighbor_days.append(cur_day - 1)
                neighbor_days.append(cur_day + 1)
        if neighbor_days:
            extra_txts = await asyncio.gather(
                *(client.get_text(f"{cal_base}&d={nd}", timeout=10.0, headers=api_headers) for nd in neighbor_days)
            )
            for et in extra_txts:
                if et:
                    _consume_lba_payload(et)
    elif cal_base in client.last_errors:
        errs.append(client.last_errors[cal_base])

    if not out and errs:
        html_url = "https://www.legabasket.it/calendario"
        html = await client.get_text(html_url, timeout=12.0, impersonate=True)
        if html:
            nd = BeautifulSoup(html, "html.parser").find("script", id="__NEXT_DATA__")
            if nd and nd.string:
                try:
                    raw_games: list[dict[str, Any]] = []
                    _walk_json_for_lba_games(json.loads(nd.string), raw_games)
                    for g in raw_games:
                        fx = _parse_lba_match_dict(g, cfg)
                        if fx and fx.id not in seen_ids:
                            seen_ids.add(fx.id)
                            out.append(fx)
                except json.JSONDecodeError:
                    pass

    return out, SourceReport(
        key="lba_italy",
        kind="fixture",
        raw_items=len(out),
        latency_ms=int((time.monotonic() - t0) * 1000),
        error=errs[0] if not out and errs else "",
    )


async def fetch_epcr_rugby_bbc(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], SourceReport]:
    t0 = time.monotonic()
    out: list[Fixture] = []
    errs: list[str] = []
    for url, comp_lbl in (
        ("https://www.bbc.com/sport/rugby-union/european-champions-cup/scores-fixtures", "Champions Cup"),
        ("https://www.bbc.com/sport/rugby-union/european-challenge-cup/scores-fixtures", "Challenge Cup"),
    ):
        html = await client.get_text(url, timeout=10.0, headers={"Accept-Language": "en-GB,en;q=0.9"}, impersonate=True)
        if not html:
            if url in client.last_errors:
                errs.append(client.last_errors[url])
            continue
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in BeautifulSoup(html, "html.parser").get_text("\n").splitlines() if ln.strip()]
        cur_d: date | None = None
        for i, ln in enumerate(lines):
            md = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sep|october|oct|november|nov|december|dec)(?:\s+(202\d))?\b", ln.lower())
            if md and len(ln) < 42:
                m_num = MESI_EN[md.group(2)]
                yr = int(md.group(3)) if md.group(3) else (cfg.now_local.year + (1 if cfg.now_local.month == 12 and m_num == 1 else 0))
                cur_d = date(yr, m_num, int(md.group(1)))
                continue
            mt = re.match(r"^(\d{1,2}):(\d{2})$", ln)
            if cur_d and mt and 1 <= i and i + 1 < len(lines):
                t1 = lines[i - 1]
                t2 = lines[i + 2] if re.match(r"^(?:vs\.?|-)$", lines[i + 1], re.I) and i + 2 < len(lines) else lines[i + 1]
                if 2 <= len(t1) <= 38 and 2 <= len(t2) <= 38 and not re.search(r"\d{1,2}:\d{2}|pool|round|bbc", f"{t1} {t2}".lower()):
                    dt_utc = datetime(cur_d.year, cur_d.month, cur_d.day, int(mt.group(1)), int(mt.group(2)), tzinfo=LONDON_TZ).astimezone(timezone.utc)
                    pair = canon_pair(t1, t2)
                    if pair and cfg.window_start_utc <= dt_utc <= cfg.window_end_utc:
                        d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                        out.append(
                            Fixture(
                                id=f"rugby:{d_rome}:{pair[0]}-{pair[1]}",
                                sport="Rugby",
                                competition=comp_lbl,
                                start_utc=dt_utc,
                                duration_min=115,
                                home=translate_team_it(t1),
                                away=translate_team_it(t2),
                                source="bbc_epcr",
                                pair_keys=[pair],
                            )
                        )
    return out, SourceReport(key="bbc_epcr", kind="fixture", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if not out and errs else "")


async def enrich_nfl_tv_from_506sports(
    client: AsyncHttpClient, fixtures: list[Fixture]
) -> SourceReport:
    t0 = time.monotonic()
    nfl_fx = [fx for fx in fixtures if fx.sport == "Football Americano" and fx.competition == "NFL"]
    if not nfl_fx:
        return SourceReport(key="506sports_nfl", kind="fixture", raw_items=0, latency_ms=0)

    by_pair: dict[tuple[str, str], list[Fixture]] = {}
    for fx in nfl_fx:
        for pk in fx.pair_keys:
            by_pair.setdefault(pk, []).append(fx)

    net_pats = (
        ("ESPN DEPORTES", r"\bespn\s+deportes\b"),
        ("ESPN2", r"\bespn\s*2\b"),
        ("ESPN", r"\bespn\b(?![\s+]*(?:2|deportes|\+|news|u))"),
        ("ABC", r"\babc\b"),
        ("NFL NETWORK", r"\bnfl\s*net(?:work)?\b"),
        ("CBS", r"\bcbs\b"),
        ("FOX", r"\bfox\b(?!\s+deportes)"),
        ("NBC", r"\bnbc\b|\bpeacock\b"),
        ("NETFLIX", r"\bnetflix\b"),
    )
    hits = 0
    errs: list[str] = []
    for url in ("https://506sports.com/nfl.php", "https://www.sportsmediawatch.com/tv-schedules/nfl-tv-schedule/"):
        html = await client.get_text(url, timeout=9.0, headers={"Accept-Language": "en-US,en;q=0.9"}, impersonate=True)
        if not html:
            if url in client.last_errors:
                errs.append(client.last_errors[url])
            continue
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in BeautifulSoup(html, "html.parser").get_text("\n").splitlines() if ln.strip()]
        for i, ln in enumerate(lines):
            pair = extract_team_pair(ln)
            if not pair or pair not in by_pair:
                continue
            blk = " ".join(lines[i:min(len(lines), i + 3)]).lower()
            found = {lbl for lbl, pat in net_pats if re.search(pat, blk)}
            if found:
                for fx in by_pair[pair]:
                    fx.us_broadcasts.update(found)
                hits += 1
    return SourceReport(key="506sports_nfl", kind="fixture", raw_items=hits, latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if hits == 0 and errs else "")


async def fetch_all_calendars(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], list[CalendarSlot], list[SourceReport]]:
    static_slots = build_verified_static_slots(cfg)
    wjc_fx = build_world_juniors_fixtures(cfg)
    sp_fx = build_spengler_cup_fixtures(cfg)
    sks_fx = build_six_kings_slam_fixtures(cfg)
    vc_fx = build_verified_volley_cups_fixtures(cfg)

    (
        (bio_slots, bio_rep),
        (fis_slots, fis_rep),
        (fisi_slots, fisi_rep),
        (sl_fx, sl_rep),
        (lvf_fx, lvf_rep),
        (lba_fx, lba_rep),
        (epcr_fx, epcr_rep),
    ) = await asyncio.gather(
        fetch_biathlon_ics(client, cfg),
        fetch_fis_official(client, cfg),
        fetch_fisi_db(client, cfg),
        fetch_superlega_ics(client, cfg),
        fetch_lvf_a1_html(client, cfg),
        fetch_lba_italy(client, cfg),
        fetch_epcr_rugby_bbc(client, cfg),
    )

    # Deduplica Coppa Italia SuperLega: se lo scraper live l'ha presa, mantiene la versione live
    sl_ids = {fx.id for fx in sl_fx}
    volley_fx = sl_fx + [fx for fx in vc_fx if fx.id not in sl_ids] + lvf_fx

    # Non aggiunge slot FIS/FISI generici (senza ora) su sport+giorno già coperti da slot con ora esatta
    covered_winter = {(sl.sport, sl.date_local) for sl in static_slots if sl.source == "verified_winter"}
    fis_filtered = [sl for sl in fis_slots if (sl.sport, sl.date_local) not in covered_winter]
    covered_fis = covered_winter | {(sl.sport, sl.date_local) for sl in fis_filtered}
    fisi_filtered = [sl for sl in fisi_slots if (sl.sport, sl.date_local) not in covered_fis]

    return (
        wjc_fx + sp_fx + sks_fx + volley_fx + lba_fx + epcr_fx,
        static_slots + bio_slots + fis_filtered + fisi_filtered,
        [
            SourceReport(key="verified_calendars", kind="fixture", raw_items=len(static_slots) + len(sp_fx) + len(vc_fx)),
            SourceReport(key="iihf_u20", kind="fixture", raw_items=len(wjc_fx)),
            SourceReport(key="six_kings_slam", kind="fixture", raw_items=len(sks_fx)),
            bio_rep,
            fis_rep,
            fisi_rep,
            sl_rep,
            lvf_rep,
            lba_rep,
            epcr_rep,
        ],
    )
