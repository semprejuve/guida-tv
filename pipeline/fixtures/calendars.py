# pipeline/fixtures/calendars.py
from __future__ import annotations

import asyncio
import html as html_lib
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from pipeline.config import AppConfig
from pipeline.http_client import AsyncHttpClient
from pipeline.models import CalendarSlot, Fixture, SourceReport
from pipeline.text_utils import (
    CX_CALENDAR_26_27,
    canon_pair,
    extract_session_tag,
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
    r"rana|mint|pallavolo|virtus\s+(?:costa|olidata|segafredo)|armani|ea7\s+emporio\s+armani|emporio\s+armani|"
    r"longobardi|openjobmetis|nutribullet|una\s*hotels|apu\s+old\s+wild\s+west|bertram|dolomiti\s+energia|"
    r"umana\s+reyer|acqua\s+s\.?\s*bernardo|basket|pallacanestro|volley)\b|'76",
    re.I,
)

PDC_WORLD_CH_START = date(2026, 12, 11)
PDC_WORLD_CH_END = date(2027, 1, 3)
PDC_WORLD_CH_REST_DAYS = {date(2026, 12, 24), date(2026, 12, 25), date(2026, 12, 26), date(2026, 12, 31)}
PDC_NO_AFT_DAYS = {date(2027, 1, 2), date(2027, 1, 3)}
FOUR_HILLS_REST_DAYS = {date(2026, 12, 30), date(2027, 1, 4)}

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

SPENGLER_CUP_2026: list[tuple[int, int, int, int, int, str, str, str]] = [
    (2026, 12, 28, 15, 10, "SCL Tigers", "Ilves Tampere", "Gruppo Torriani"),
    (2026, 12, 28, 20, 15, "Frölunda HC", "HC Davos", "Gruppo Cattini"),
    (2026, 12, 29, 15, 10, "Ilves Tampere", "HC Davos", "Pre-Semifinale"),
    (2026, 12, 29, 20, 15, "U.S. Collegiate Selects", "Adler Mannheim", "Pre-Semifinale"),
    (2026, 12, 30, 15, 10, "Frölunda HC", "Ilves Tampere", "Semifinale"),
    (2026, 12, 30, 20, 15, "SCL Tigers", "U.S. Collegiate Selects", "Semifinale"),
    (2026, 12, 31, 12, 10, "Frölunda HC", "U.S. Collegiate Selects", "Finale"),
]

SIX_KINGS_SLAM_2026: list[tuple[int, int, int, int, int, str, str, str]] = [
    (2026, 12, 27, 17, 30, "Lorenzo Musetti", "Daniil Medvedev", "Quarti di finale"),
    (2026, 12, 27, 19, 0, "Alexander Zverev", "Casper Ruud", "Quarti di finale"),
    (2026, 12, 28, 17, 30, "Carlos Alcaraz", "Lorenzo Musetti", "Semifinale"),
    (2026, 12, 28, 19, 0, "Novak Djokovic", "Alexander Zverev", "Semifinale"),
    (2026, 12, 30, 17, 30, "Alexander Zverev", "Carlos Alcaraz", "Finale 3°/4° posto"),
    (2026, 12, 30, 19, 0, "Lorenzo Musetti", "Novak Djokovic", "Finale 1°/2° posto"),
]

_UC_NETS = {
    "SUPERTENNIS", "TSN+", "TENNIS CHANNEL", "SKY SPORTS TENNIS", "SKY SPORTS MAIN EVENT",
    "SKY SPORT 2 NZ", "ELEVEN SPORTS 2 PL", "MAX SPORT 2 BG", "SPORT 5 PLUS",
    "BEIN SPORTS 2 FR", "DIGI SPORT 2 RO",
}

UNITED_CUP_2027: list[tuple[int, int, int, int, int, str, str, str, str]] = [
    (2027, 1, 1, 3, 0, "Croazia", "Kazakistan", "RAC Arena, Perth", "Gruppo A"),
    (2027, 1, 1, 10, 0, "Polonia", "Svizzera", "RAC Arena, Perth", "Gruppo E"),
    (2027, 1, 2, 0, 30, "Francia", "Gran Bretagna", "Ken Rosewall Arena, Sydney", "Gruppo D"),
    (2027, 1, 2, 3, 0, "Italia", "Danimarca", "RAC Arena, Perth", "Gruppo C"),
    (2027, 1, 2, 7, 30, "Repubblica Ceca", "Grecia", "Ken Rosewall Arena, Sydney", "Gruppo B"),
    (2027, 1, 2, 10, 0, "Stati Uniti", "Kazakistan", "RAC Arena, Perth", "Gruppo A"),
    (2027, 1, 3, 0, 30, "Belgio", "Argentina", "Ken Rosewall Arena, Sydney", "Gruppo F"),
    (2027, 1, 3, 3, 0, "Germania", "Svizzera", "RAC Arena, Perth", "Gruppo E"),
    (2027, 1, 3, 7, 30, "Australia", "Gran Bretagna", "Ken Rosewall Arena, Sydney", "Gruppo D"),
    (2027, 1, 3, 10, 0, "Canada", "Italia", "RAC Arena, Perth", "Gruppo C"),
    (2027, 1, 4, 0, 30, "Repubblica Ceca", "Ungheria", "Ken Rosewall Arena, Sydney", "Gruppo B"),
    (2027, 1, 4, 3, 0, "Polonia", "Germania", "RAC Arena, Perth", "Gruppo E"),
    (2027, 1, 4, 7, 30, "Spagna", "Argentina", "Ken Rosewall Arena, Sydney", "Gruppo F"),
    (2027, 1, 4, 10, 0, "Stati Uniti", "Croazia", "RAC Arena, Perth", "Gruppo A"),
    (2027, 1, 5, 0, 30, "Grecia", "Ungheria", "Ken Rosewall Arena, Sydney", "Gruppo B"),
    (2027, 1, 5, 3, 0, "Canada", "Danimarca", "RAC Arena, Perth", "Gruppo C"),
    (2027, 1, 5, 7, 30, "Francia", "Australia", "Ken Rosewall Arena, Sydney", "Gruppo D"),
    (2027, 1, 6, 0, 30, "Belgio", "Spagna", "Ken Rosewall Arena, Sydney", "Gruppo F"),
]

CURLING_MIXED_DOUBLES_2027: list[tuple[int, int, int, int, int, str, str, set[str], str]] = [
    (2027, 1, 4, 19, 0, "Italia", "Corea del Sud", {"RAI SPORT"}, "Round Robin • Mosaner & Constantini"),
    (2027, 1, 5, 11, 30, "Italia", "Scozia", {"RAI SPORT"}, "Round Robin • Mosaner & Constantini"),
    (2027, 1, 5, 18, 30, "Italia", "Lettonia", {"RAIPLAY", "RAI SPORT"}, "Round Robin • Mosaner & Constantini • RaiPlay 18:30, Rai Sport dalle 19:10"),
    (2027, 1, 6, 13, 0, "Italia", "Germania", {"RAI SPORT"}, "Round Robin • Mosaner & Constantini"),
    (2027, 1, 7, 8, 0, "Italia", "Giappone", {"RAI SPORT"}, "Round Robin • Mosaner & Constantini"),
    (2027, 1, 7, 15, 0, "Italia", "Paesi Bassi", {"RAI SPORT"}, "Round Robin • Mosaner & Constantini"),
    (2027, 1, 8, 9, 0, "Italia", "Ungheria", {"RAI SPORT"}, "Round Robin • Mosaner & Constantini"),
    (2027, 1, 8, 17, 0, "Italia", "Stati Uniti", {"RAI SPORT"}, "Round Robin • Mosaner & Constantini"),
    (2027, 1, 9, 11, 30, "Italia", "Estonia", {"RAIPLAY"}, "Round Robin • Mosaner & Constantini"),
]

VERIFIED_VOLLEY_CUPS_2026: list[tuple[int, int, int, int, int, str, str, str, str, str, set[str]]] = [
    (2026, 12, 29, 20, 45, "Coppa Italia SuperLega", "Quarti di Finale", "Piacenza", "Modena", "PalabancaSport, Piacenza", {"RAI SPORT", "VBTV"}),
    (2026, 12, 30, 20, 0, "Coppa Italia SuperLega", "Quarti di Finale", "Perugia", "Monza", "Pala Barton Energy, Perugia", {"VBTV"}),
    (2026, 12, 30, 20, 30, "Coppa Italia SuperLega", "Quarti di Finale", "Civitanova", "Cisterna", "Eurosuole Forum, Civitanova Marche", {"VBTV"}),
    (2026, 12, 30, 20, 30, "Coppa Italia SuperLega", "Quarti di Finale", "Trento", "Verona", "Il T quotidiano Arena, Trento", {"RAI SPORT", "VBTV"}),
]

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
    (2027, 1, 1, 11, 45, "Biathlon & Fondo", "Tour de Ski • Les Rousses", "Tour de Ski: Sprint Qualificazioni (CL) - Les Rousses", {"les rousses", "premanon", "les tuffes", "tour de ski"}, "qual", "cross_country"),
    (2027, 1, 1, 14, 15, "Biathlon & Fondo", "Tour de Ski • Les Rousses", "Tour de Ski: Sprint Finali (CL) - Les Rousses", {"les rousses", "premanon", "les tuffes", "tour de ski"}, "fin", "cross_country"),
    (2027, 1, 1, 16, 30, "Salto con gli Sci", "4 Trampolini • Garmisch-Partenkirchen", "4 Trampolini: Gara Maschile HS142 - Garmisch", {"garmisch", "partenkirchen", "olympiaschanze", "4 trampolini", "four hills", "vierschanzentournee"}, "m", ""),
    (2027, 1, 2, 10, 25, "Biathlon & Fondo", "Tour de Ski • Les Rousses", "Tour de Ski: 20 km Mass Start Femminile (CL) - Les Rousses", {"les rousses", "premanon", "les tuffes", "tour de ski"}, "w", "cross_country"),
    (2027, 1, 2, 13, 30, "Salto con gli Sci", "4 Trampolini • Innsbruck", "4 Trampolini: Qualificazioni Femminili HS128 - Innsbruck", {"innsbruck", "bergisel", "4 trampolini", "four hills", "vierschanzentournee"}, "w_qual", ""),
    (2027, 1, 2, 14, 15, "Biathlon & Fondo", "Tour de Ski • Les Rousses", "Tour de Ski: 20 km Mass Start Maschile (CL) - Les Rousses", {"les rousses", "premanon", "les tuffes", "tour de ski"}, "m", "cross_country"),
    (2027, 1, 2, 15, 30, "Salto con gli Sci", "4 Trampolini • Innsbruck", "4 Trampolini: Gara Femminile HS128 - Innsbruck", {"innsbruck", "bergisel", "4 trampolini", "four hills", "vierschanzentournee"}, "w", ""),
    (2027, 1, 2, 17, 45, "Salto con gli Sci", "4 Trampolini • Innsbruck", "4 Trampolini: Qualificazioni Maschili HS128 - Innsbruck", {"innsbruck", "bergisel", "4 trampolini", "four hills", "vierschanzentournee"}, "m_qual", ""),
    (2027, 1, 3, 13, 20, "Biathlon & Fondo", "Tour de Ski • Les Rousses", "Tour de Ski: 15 km Pursuit Femminile (TL) - Les Rousses", {"les rousses", "premanon", "les tuffes", "tour de ski"}, "w", "cross_country"),
    (2027, 1, 3, 15, 30, "Biathlon & Fondo", "Tour de Ski • Les Rousses", "Tour de Ski: 15 km Pursuit Maschile (TL) - Les Rousses", {"les rousses", "premanon", "les tuffes", "tour de ski"}, "m", "cross_country"),
    (2027, 1, 3, 16, 30, "Salto con gli Sci", "4 Trampolini • Innsbruck", "4 Trampolini: Gara Maschile HS128 - Innsbruck", {"innsbruck", "bergisel", "4 trampolini", "four hills", "vierschanzentournee"}, "m", ""),
    (2027, 1, 5, 12, 15, "Salto con gli Sci", "4 Trampolini • Bischofshofen", "4 Trampolini: Qualificazioni Femminili HS142 - Bischofshofen", {"bischofshofen", "ausserleitner", "4 trampolini", "four hills", "vierschanzentournee"}, "w_qual", ""),
    (2027, 1, 5, 13, 15, "Biathlon & Fondo", "Tour de Ski • Oberstdorf", "Tour de Ski: 15 km Mass Start Maschile (CL) - Oberstdorf", {"oberstdorf", "tour de ski"}, "m", "cross_country"),
    (2027, 1, 5, 14, 15, "Salto con gli Sci", "4 Trampolini • Bischofshofen", "4 Trampolini: Gara Femminile HS142 - Bischofshofen", {"bischofshofen", "ausserleitner", "4 trampolini", "four hills", "vierschanzentournee"}, "w", ""),
    (2027, 1, 5, 15, 40, "Biathlon & Fondo", "Tour de Ski • Oberstdorf", "Tour de Ski: 15 km Mass Start Femminile (CL) - Oberstdorf", {"oberstdorf", "tour de ski"}, "w", "cross_country"),
    (2027, 1, 5, 16, 40, "Salto con gli Sci", "4 Trampolini • Bischofshofen", "4 Trampolini: Qualificazioni Maschili HS142 - Bischofshofen", {"bischofshofen", "ausserleitner", "4 trampolini", "four hills", "vierschanzentournee"}, "m_qual", ""),
    (2027, 1, 6, 16, 30, "Salto con gli Sci", "4 Trampolini • Bischofshofen", "4 Trampolini: Gara Maschile HS142 - Bischofshofen", {"bischofshofen", "ausserleitner", "4 trampolini", "four hills", "vierschanzentournee"}, "m", ""),
]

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
    ("AL", "Sci Alpino", ""), ("CC", "Biathlon & Fondo", "cross_country"),
    ("JP", "Salto con gli Sci", ""), ("NK", "Biathlon & Fondo", "nordic_combined"), ("SB", "Snowboard", ""),
)
_FISI_SECTOR_MAP = {
    "sci alpino": "Sci Alpino", "sci di fondo": "Biathlon & Fondo", "biathlon": "Biathlon & Fondo",
    "salto con gli sci": "Salto con gli Sci", "salto": "Salto con gli Sci", "combinata nordica": "Biathlon & Fondo",
    "snowboard": "Snowboard", "freestyle": "Snowboard", "slittino": "Bob & Skeleton", "bob": "Bob & Skeleton", "skeleton": "Bob & Skeleton",
}
_FISI_WC_EXPLICIT_RE = re.compile(r"\b(?:coppa\s+del\s+mondo|world\s+cup|tour\s+de\s+ski|quattro\s+trampolini|four\s+hills|ibu\s+world\s+cup|ibsf[\s_]*wc|\bwc\b)\b", re.I)
_FISI_MINOR_RE = re.compile(r"\b(?:prova|training|ricognizion|coppa\s+europa|europa\s+cup|europe\s+cup|continental(?:\s+cup)?|\bcoc\b|fis\s+cup|alpen\s+cup|\bfesa\b|\bopa\b|far\s+east|nor-am|ibsf[\s_]*ec|north\s+american\s+cup|ibsf[\s_]*nac|junior|njr|eyof|universiad|citizen|masters|gran\s+premio\s+italia|allenament)\b", re.I)
_FISI_WC_VENUES_RE = re.compile(r"\b(?:bormio|gosau|les\s+rousses|pr[ée]manon|oberstdorf|garmisch|innsbruck|bischofshofen|toblach|dobbiaco|val\s+di\s+fiemme|fiemme|davos|cortina|kranjska\s+gora|flachau|adelboden|wengen|kitzb[uü]hel|schladming|val\s+d['’]?is[eè]re|alta\s+badia|val\s+gardena|semering|madonna\s+di\s+campiglio|st\.?\s*moritz|oberhof|ruhpolding|antholz|anterselva|nove\s+mesto|kontiolahti|hochfilzen|grand[\s-]bornand|lenzerheide|planica|lillehammer|holmenkollen|oslo|lahti|falun|altenberg|k[oö]nigssee|koenigssee|sigulda|winterberg|igls|park\s+city|beaver\s+creek|lake\s+louise|killington|tremblant|levi|ruka|kuusamo|[oö]stersund|oestersund|pokljuka|s[oö]lden|gurgl|crans[\s-]montana|zauchensee|tarvisio|kronplatz|val\s+di\s+fassa|sestriere|sun\s+valley|saalbach|kulm|willingen|vikersund|titisee|engelberg|zakopane|klingenthal|sapporo|rasnov|åre)\b", re.I)


def _active_dates(cfg: AppConfig) -> list[date]:
    days_ahead = int(cfg.defaults.get("fetch_days_ahead", 3))
    return [(cfg.window_start_local + timedelta(days=d)).date() for d in range(days_ahead)]


def _clean_it_club_display(name: str) -> str:
    n = re.sub(r"\s+", " ", (name or "").replace("’", "'")).strip()
    for pat, repl in (
        (r"\b(?:bc\s+roma|bc\s+spqr)\b", "BC Roma"), (r"\bmaxima\s+roma\b", "Maxima Roma"),
        (r"\ballianz\s+milano\b", "Milano"), (r"\bvero\s+volley\s+milano\b", "Vero Volley Milano"),
        (r"\bvero\s+volley\s+monza\b", "Monza"), (r"\bprata\s+di\s+pordenone\b", "Prata di Pordenone"),
        (r"\bvirtus\s+(?:costa|olidata|segafredo)?\s*bologna\b", "Virtus Bologna"),
        (r"\bolimpia\s+milano\b", "Olimpia Milano"),
    ):
        if re.search(pat, n, re.I):
            return repl
    cleaned = re.sub(r"\s+", " ", _IT_SPONSOR_CLEAN_RE.sub(" ", n)).strip(" -–—.,'")
    return translate_team_it(cleaned if len(cleaned) >= 3 else n)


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
    return (hh, mm) if (0 <= hh <= 23 and 0 <= mm <= 59) else None


def _split_match_safe(text: str) -> tuple[str, str] | None:
    s = re.sub(r"\s+", " ", (text or "").replace("\\,", ",").strip())
    if not s:
        return None
    for pat in (r"\s+[-–—]\s+", r"\s+(?:vs\.?|v\.?)\s+", r"\s*[-–—]\s*"):
        parts = re.split(pat, s, maxsplit=1, flags=re.I)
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
        nets = {"NHL NETWORK"} | ({"MAGENTASPORT DE"} if "Germania" in (home, away) else set())
        out.append(Fixture(id=f"hockey_su_ghiaccio:{d_rome}:{pair[0]}-{pair[1]}", sport="Hockey su ghiaccio", competition="Mondiali Hockey U20", start_utc=dt_utc, duration_min=155, home=home, away=away, venue=venue, round_label=grp, source="iihf_u20", pair_keys=[pair], us_broadcasts=nets, extra_note=f"Impianto: {venue}"))
    return out


def build_spengler_cup_fixtures(cfg: AppConfig) -> list[Fixture]:
    out: list[Fixture] = []
    for yr, mo, dy, hh, mm, home, away, rnd in SPENGLER_CUP_2026:
        dt_utc = datetime(yr, mo, dy, hh, mm, tzinfo=cfg.display_tz).astimezone(timezone.utc)
        if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
            continue
        d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
        pair = canon_pair(home, away, "Hockey su ghiaccio")
        slug = f"{pair[0]}-{pair[1]}" if pair else re.sub(r"[^a-z0-9]+", "", home.lower())[:24]
        out.append(Fixture(
            id=f"hockey_su_ghiaccio:{d_rome}:spengler_{slug}_{hh:02d}{mm:02d}",
            sport="Hockey su ghiaccio", competition="Coppa Spengler (Davos)", start_utc=dt_utc, duration_min=155,
            home=home, away=away, venue="Eisstadion Davos", round_label=rnd, source="spengler_cup",
            pair_keys=[pair] if pair else [],
            us_broadcasts={"RSI LA 2", "SRF 2", "RTS 2", "SPORTEUROPE.TV", "TSN 1", "TSN 3", "TSN+", "ESPN+"},
            extra_note="98ª edizione del torneo natalizio di hockey più antico al mondo • Impianto: Eisstadion Davos • Free in Svizzera su RSI La 2 / SRF 2 / RTS 2",
        ))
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
        out.append(Fixture(id=f"tennis:{d_rome}:sks_{slug}", sport="Tennis", competition="Six Kings Slam", start_utc=dt_utc, duration_min=120, home=p1, away=p2, venue="ANB Arena, Riad", round_label=rnd, source="six_kings_slam", pair_keys=[pair] if pair else [], us_broadcasts={"NETFLIX"}, extra_note="Impianto: ANB Arena, Riad • Diretta esclusiva Netflix"))
    return out


def build_united_cup_fixtures(cfg: AppConfig) -> list[Fixture]:
    out: list[Fixture] = []
    for yr, mo, dy, hh, mm, h, a, venue, grp in UNITED_CUP_2027:
        dt_utc = datetime(yr, mo, dy, hh, mm, tzinfo=cfg.display_tz).astimezone(timezone.utc)
        if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
            continue
        pair = canon_pair(h, a, "Tennis")
        if not pair:
            continue
        d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
        out.append(Fixture(
            id=f"tennis:{d_rome}:uc_{pair[0]}-{pair[1]}",
            sport="Tennis", competition="United Cup", start_utc=dt_utc, duration_min=210,
            home=h, away=a, venue=venue, round_label=grp, source="united_cup", pair_keys=[pair],
            us_broadcasts=set(_UC_NETS),
            extra_note=f"Impianto: {venue} • In chiaro in Italia su SuperTennis",
        ))
    return out


def build_curling_wc_fixtures(cfg: AppConfig) -> list[Fixture]:
    out: list[Fixture] = []
    for yr, mo, dy, hh, mm, h, a, nets, note_txt in CURLING_MIXED_DOUBLES_2027:
        dt_utc = datetime(yr, mo, dy, hh, mm, tzinfo=cfg.display_tz).astimezone(timezone.utc)
        if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
            continue
        pair = canon_pair(h, a, "Curling")
        if not pair:
            continue
        d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
        out.append(Fixture(
            id=f"curling:{d_rome}:cmd_{pair[0]}-{pair[1]}",
            sport="Curling", competition="Mondiali Curling Doppio Misto", start_utc=dt_utc, duration_min=180,
            home=h, away=a, venue="Kisakallio Sports Institute, Lohja", round_label="Round Robin",
            source="world_curling", pair_keys=[pair], us_broadcasts=set(nets), extra_note=note_txt,
        ))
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
        out.append(Fixture(id=f"pallavolo:{d_rome}:{pair[0]}-{pair[1]}", sport="Pallavolo", competition=comp, start_utc=dt_utc, duration_min=120, home=home, away=away, venue=venue, round_label=rnd, source="verified_volley_cups", pair_keys=[pair], us_broadcasts=set(nets), extra_note=f"49ª Del Monte® Coppa Italia SuperLega (gara unica) • Impianto: {venue}"))
    return out


def build_verified_static_slots(cfg: AppConfig) -> list[CalendarSlot]:
    slots: list[CalendarSlot] = []
    active_d_strs = {d.strftime("%Y-%m-%d") for d in _active_dates(cfg)}

    for yr, mo, dy, hh, mm, sp, comp, tit, v_toks, s_tag, sdisc in VERIFIED_WINTER_SLOTS:
        d_s = f"{yr:04d}-{mo:02d}-{dy:02d}"
        if d_s not in active_d_strs:
            continue
        dt_w = datetime(yr, mo, dy, hh, mm, tzinfo=cfg.display_tz).astimezone(timezone.utc)
        slots.append(CalendarSlot(sport=sp, competition=comp, date_local=d_s, source="verified_winter", venues=set(v_toks), subdisc=sdisc, session_tag=s_tag, start_utc=dt_w, title=tit, raw=f"{comp} {tit}"))

    for d in _active_dates(cfg):
        d_s = d.strftime("%Y-%m-%d")
        if d in FOUR_HILLS_REST_DAYS:
            slots.append(CalendarSlot(sport="Salto con gli Sci", competition="Torneo dei 4 Trampolini", date_local=d_s, source="verified_winter", venues={"4 trampolini", "four hills", "vierschanzentournee", "oberstdorf", "garmisch", "innsbruck", "bischofshofen"}, is_rest_day=True, raw="Giorno di riposo / trasferimento ufficiale"))
        if d_s in CX_CALENDAR_26_27:
            city, comp_cx, (wh, wm), (mh, mm) = CX_CALENDAR_26_27[d_s]
            v_tokens = extract_venue_tokens(city, "Ciclismo") | {city.lower()}
            for sess_tag, h_cx, m_cx, gen_lbl in (("w", wh, wm, "Donne Élite"), ("m", mh, mm, "Uomini Élite")):
                dt_cx = datetime(d.year, d.month, d.day, h_cx, m_cx, tzinfo=cfg.display_tz).astimezone(timezone.utc)
                slots.append(CalendarSlot(sport="Ciclismo", competition=f"{comp_cx} • {city}", date_local=d_s, source="cx_calendar", venues=v_tokens, subdisc="cyclocross", session_tag=sess_tag, start_utc=dt_cx, title=f"Ciclocross {gen_lbl} - {city}", raw=f"{comp_cx} {city} {gen_lbl}"))
        if PDC_WORLD_CH_START <= d <= PDC_WORLD_CH_END:
            if d in PDC_WORLD_CH_REST_DAYS:
                slots.append(CalendarSlot(sport="Snooker & Darts", competition="Mondiali PDC Darts", date_local=d_s, source="pdc_calendar", venues={"pdc", "darts", "alexandra palace"}, subdisc="darts", is_rest_day=True, raw="Pausa ufficiale PDC"))
            else:
                for sess_tag, hour_uk, minute_uk, label in (("aft", 12, 30, "Sessione Pomeridiana"), ("eve", 19, 0, "Sessione Serale")):
                    if d in PDC_NO_AFT_DAYS and sess_tag == "aft":
                        continue
                    dt_s = datetime(d.year, d.month, d.day, hour_uk, minute_uk, tzinfo=LONDON_TZ).astimezone(timezone.utc)
                    slots.append(CalendarSlot(sport="Snooker & Darts", competition="Mondiali PDC Darts", date_local=d_s, source="pdc_calendar", venues={"pdc", "darts", "mondiali pdc", "freccette", "alexandra palace"}, subdisc="darts", session_tag=sess_tag, start_utc=dt_s, title=f"Mondiali PDC • {label}", raw=f"PDC World Darts Championship {label}"))
        for d_ini, d_fin, sp, comp, v_toks, sdisc in VERIFIED_SEASONAL_WINDOWS:
            if d_ini <= d <= d_fin and not (sp == "Motorsport" and sdisc == "dakar" and d == date(2027, 1, 17)):
                slots.append(CalendarSlot(sport=sp, competition=comp, date_local=d_s, source="verified_calendar", venues=set(v_toks), subdisc=sdisc, title=comp, raw=comp))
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


async def fetch_biathlon_ics(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[CalendarSlot], SourceReport]:
    t0 = time.monotonic()
    slots: list[CalendarSlot] = []
    url = "https://biathlonpredictor.eu/kalender.ics"
    raw_b = await client.get_bytes_cached(url, timeout=10.0, max_age_sec=3600, persist_blob=False)
    if not raw_b:
        return slots, SourceReport(key="biathlon_ics", kind="fixture", raw_items=0, latency_ms=int((time.monotonic() - t0) * 1000), error=client.last_errors.get(url, "nessuna risposta"))
    ics = raw_b.decode("utf-8", errors="replace")
    if "BEGIN:VCALENDAR" not in ics:
        return slots, SourceReport(key="biathlon_ics", kind="fixture", raw_items=0, latency_ms=int((time.monotonic() - t0) * 1000), error="formato .ics non valido")
    win_s, win_e = cfg.window_start_local.strftime("%Y-%m-%d"), cfg.window_end_local.strftime("%Y-%m-%d")
    for blk in re.sub(r"\r?\n[ \t]", "", ics).split("BEGIN:VEVENT")[1:]:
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
                dt_utc = datetime.strptime(raw_dt, "%Y%m%dT%H%M%S").replace(tzinfo=ZoneInfo(m_tz.group(1)) if m_tz else cfg.display_tz).astimezone(timezone.utc)
        except Exception:
            continue
        d_loc = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
        if not (win_s <= d_loc <= win_e):
            continue
        summary = m_sum.group(1).replace("\\,", ",").strip()
        m_loc = re.search(r"LOCATION(?:;[^:\r\n]+)?:([^\r\n]+)", body)
        venue = m_loc.group(1).replace("\\,", ",").strip() if m_loc else ""
        v_toks = extract_venue_tokens(f"{venue} {summary}", "Biathlon & Fondo") | ({venue.lower()} if venue else set())
        clean_tit = summary if "biathlon" in summary.lower() else f"Biathlon {summary}"
        slots.append(CalendarSlot(sport="Biathlon & Fondo", competition=f"Coppa del Mondo Biathlon • {venue}" if venue else "Coppa del Mondo Biathlon", date_local=d_loc, source="biathlon_ics", venues=v_toks, subdisc="biathlon", session_tag=extract_session_tag(summary), start_utc=dt_utc, title=clean_tit, raw=f"{clean_tit} {venue}".strip()))
    return slots, SourceReport(key="biathlon_ics", kind="fixture", raw_items=len(slots), latency_ms=int((time.monotonic() - t0) * 1000))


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
        yr, m1, m2 = int(m_rng2.group(5)), MESI_EN[m_rng2.group(2)], MESI_EN[m_rng2.group(4)]
        try:
            return date(yr - (1 if m1 > m2 else 0), m1, int(m_rng2.group(1))), date(yr, m2, int(m_rng2.group(3)))
        except ValueError:
            return None
    m_one = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)(?:\s+(202\d))?\b", s)
    if m_one:
        mo, yr = MESI_EN[m_one.group(2)], (int(m_one.group(3)) if m_one.group(3) else default_yr)
        try:
            d1 = date(yr, mo, int(m_one.group(1)))
            return d1, d1
        except ValueError:
            return None
    return None


async def fetch_fis_official(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[CalendarSlot], SourceReport]:
    t0 = time.monotonic()
    slots: list[CalendarSlot] = []
    seen_slots: set[tuple[str, str, str, str]] = set()
    win_ini, win_fin = cfg.window_start_local.date(), cfg.window_end_local.date()
    season_code = cfg.now_local.year + (1 if cfg.now_local.month >= 7 else 0)
    errs: list[str] = []

    async def _one_sector(sec_code: str, sport: str, sdisc: str) -> None:
        url = f"https://www.fis-ski.com/DB/general/calendar-results.html?eventselection=&place=&sectorcode={sec_code}&seasoncode={season_code}&categorycode=WC"
        raw_b = await client.get_bytes_cached(url, timeout=10.0, max_age_sec=21600, persist_blob=True)
        if not raw_b:
            if url in client.last_errors:
                errs.append(f"{sec_code}:{client.last_errors[url]}")
            return
        for row in BeautifulSoup(raw_b.decode("utf-8", errors="replace"), "html.parser").select(".table-row, a.table-row"):
            row_txt = re.sub(r"\s+", " ", row.get_text(" ", strip=True)).strip()
            rng = _parse_fis_date_range(row_txt, cfg.now_local.year) if len(row_txt) >= 8 else None
            if not rng or rng[1] < win_ini or rng[0] > win_fin:
                continue
            place_el = row.select_one(".clip-xs, .g-md-5, .g-lg-5, [class*='place']")
            place = re.sub(r"\s+", " ", place_el.get_text(" ", strip=True)).strip() if place_el else ""
            place_clean = re.sub(r"\b(?:WC|QUA|TRA|IND|DH|SG|GS|SL|AC|SP|MS|PU|RL)\b.*$", "", place).strip(" •-,/")
            if len(place_clean) < 3:
                continue
            v_toks = extract_venue_tokens(place_clean, sport) | {place_clean.lower()}
            cur_d = max(rng[0], win_ini)
            while cur_d <= min(rng[1], win_fin):
                d_s = cur_d.strftime("%Y-%m-%d")
                sig = (sport, d_s, sdisc, place_clean.lower())
                if sig not in seen_slots:
                    seen_slots.add(sig)
                    slots.append(CalendarSlot(sport=sport, competition=f"Coppa del Mondo • {place_clean}", date_local=d_s, source="fis_official", venues=v_toks, subdisc=sdisc, title=f"{sport} - {place_clean}", raw=row_txt[:140]))
                cur_d += timedelta(days=1)

    await asyncio.gather(*(_one_sector(sc, sp, sd) for sc, sp, sd in _FIS_WC_SECTORS), return_exceptions=True)
    return slots, SourceReport(key="fis_official", kind="fixture", raw_items=len(slots), latency_ms=int((time.monotonic() - t0) * 1000), error="; ".join(errs) if not slots and errs else "")


async def fetch_fisi_db(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[CalendarSlot], SourceReport]:
    t0 = time.monotonic()
    slots: list[CalendarSlot] = []
    seen_slots: set[tuple[str, str, str, str]] = set()
    url = "https://onlinepubblico.fisi.org/calendario.aspx?vista=tabella"
    html = await client.get_text(url, timeout=10.0)
    if not html:
        return slots, SourceReport(key="fisi_db", kind="fixture", error=client.last_errors.get(url, "nessuna risposta"), latency_ms=int((time.monotonic() - t0) * 1000))
    win_ini, win_fin = cfg.window_start_local.date(), cfg.window_end_local.date()
    try:
        for tr in BeautifulSoup(html, "html.parser").find_all("tr"):
            cols = [re.sub(r"\s+", " ", td.get_text(" ", strip=True)).strip() for td in tr.find_all("td")]
            if len(cols) < 8:
                continue
            m1, m2 = re.search(r"(\d{2}/\d{2}/202\d)", cols[0]), re.search(r"(\d{2}/\d{2}/202\d)", cols[1])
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
            if _FISI_MINOR_RE.search(dl_low) or (not _FISI_WC_EXPLICIT_RE.search(dl_low) and not ("internazionale" in liv and _FISI_WC_VENUES_RE.search(f"{denom} {spec} {loc}"))):
                continue
            sport_f = _FISI_SECTOR_MAP.get(sett) or _FISI_SECTOR_MAP.get(spec.lower())
            if not sport_f:
                continue
            sdisc = "biathlon" if "biathlon" in sett else ("nordic_combined" if "combinata" in sett else ("cross_country" if "fondo" in sett else ""))
            loc_clean = re.sub(r"\s*\([^)]*\)\s*", " ", loc).strip(" -")
            v_toks = extract_venue_tokens(loc_clean, sport_f) | ({loc_clean.lower()} if len(loc_clean) >= 3 else set())
            cur_d = max(d_ini, win_ini)
            while cur_d <= min(d_fin, win_fin):
                d_s = cur_d.strftime("%Y-%m-%d")
                sig = (sport_f, d_s, sdisc, loc_clean.lower())
                if sig not in seen_slots:
                    seen_slots.add(sig)
                    slots.append(CalendarSlot(sport=sport_f, competition=f"Coppa del Mondo • {loc_clean}" if loc_clean else "Coppa del Mondo", date_local=d_s, source="fisi_db", venues=v_toks, subdisc=sdisc, title=f"{sport_f} - {loc_clean}".strip(" -"), raw=f"{spec} {denom} {loc_clean}".strip()))
                cur_d += timedelta(days=1)
    except Exception as e:
        return slots, SourceReport(key="fisi_db", kind="fixture", error=f"{type(e).__name__}: {e}", latency_ms=int((time.monotonic() - t0) * 1000))
    return slots, SourceReport(key="fisi_db", kind="fixture", raw_items=len(slots), latency_ms=int((time.monotonic() - t0) * 1000))


# ── Parser universale tabelle ufficiali Lega Volley (SuperLega + LVF A1) ─────
def _parse_legavolley_html(
    html: str, cfg: AppConfig, *, comp_lbl: str, source_key: str, id_prefix: str,
    default_nets: set[str], allow_lvf_yt: bool, out: list[Fixture], seen_ids: set[str],
) -> None:
    sp = BeautifulSoup(html, "html.parser")
    cur_date: date | None = None
    cur_time: tuple[int, int] | None = None

    for el in sp.find_all(["h1", "h2", "h3", "h4", "th", "div", "tr"]):
        if el.name == "div" and (el.find(["tr", "table"]) or len(el.get_text(" ", strip=True)) > 140):
            continue
        row_txt = re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()
        if not row_txt:
            continue
        if el.name != "tr":
            dh = _parse_it_date_str(row_txt, cfg.now_local.year)
            if dh:
                cur_date = dh
                cur_time = _parse_it_time_str(row_txt) or cur_time
            continue

        cols = [re.sub(r"\s+", " ", td.get_text(" ", strip=True)).strip() for td in el.find_all(["td", "th"])]
        if len(cols) < 3:
            dh = _parse_it_date_str(row_txt, cfg.now_local.year)
            if dh:
                cur_date = dh
                cur_time = _parse_it_time_str(row_txt) or cur_time
            continue

        # Nota / TV / Variazioni (anche alt text delle icone broadcaster dentro la riga!)
        img_alts = " ".join(str(img.get("alt") or img.get("title") or img.get("src") or "") for img in el.find_all("img"))
        note_col = cols[-1] if len(cols) >= 4 else ""
        row_date = _parse_it_date_str(note_col, cfg.now_local.year) or _parse_it_date_str(row_txt, cfg.now_local.year) or cur_date
        row_time = _parse_it_time_str(note_col) or _parse_it_time_str(row_txt) or cur_time
        if not row_date or not row_time:
            continue
        dt_utc = datetime(row_date.year, row_date.month, row_date.day, row_time[0], row_time[1], tzinfo=cfg.display_tz).astimezone(timezone.utc)
        if not (cfg.window_start_utc - timedelta(hours=6) <= dt_utc <= cfg.window_end_utc + timedelta(hours=6)):
            continue

        # Layout A (SuperLega & Coppa Italia): [#, Casa, Ris., Ospite, Arbitri, Impianto, Note]
        match_pair: tuple[str, str] | None = None
        for idx_ris in (2, 1):
            if idx_ris + 1 < len(cols) and re.fullmatch(r"(?:\d{1,2}\s*[-–:]\s*\d{1,2}|vs\.?|-|0-0)", cols[idx_ris], re.I):
                c_h, c_a = cols[idx_ris - 1].strip(), cols[idx_ris + 1].strip()
                if len(c_h) >= 3 and len(c_a) >= 3 and not re.search(r"casa|ospite|arbitr|impianto", f"{c_h} {c_a}", re.I):
                    match_pair = (c_h, c_a)
                    break
        # Layout B: una colonna unica "Casa - Ospite"
        if not match_pair:
            match_pair = next((c for c in (_split_match_safe(col) for col in cols[:3] if not re.search(r"giornata|arbitri|impianto", col, re.I)) if c and len(c[0]) >= 3 and len(c[1]) >= 3), None)
        if not match_pair:
            continue

        t1, t2 = _clean_it_club_display(match_pair[0]), _clean_it_club_display(match_pair[1])
        pair = canon_pair(t1, t2, "Pallavolo")
        if not pair:
            continue

        d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
        fx_id = f"pallavolo:{d_rome}:{id_prefix}_{pair[0]}-{pair[1]}"
        venue = cols[-2] if len(cols) >= 6 else (cols[-1] if len(cols) >= 5 else "")
        if re.search(r"^\d{1,2}/\d{1,2}|ore\s+\d", venue, re.I):
            venue = ""
        tv_tags = _extract_it_tv_tags(f"{note_col} {img_alts} {row_txt}", allow_vbtv=True, allow_lvf_yt=allow_lvf_yt) or set(default_nets)
        tv_tags |= set(default_nets)

        if fx_id not in seen_ids:
            seen_ids.add(fx_id)
            out.append(Fixture(
                id=fx_id, sport="Pallavolo", competition=comp_lbl, start_utc=dt_utc, duration_min=125,
                home=t1, away=t2, venue=venue, source=source_key, pair_keys=[pair],
                us_broadcasts=tv_tags, extra_note=f"Impianto: {venue}" if venue else "",
            ))


def _enrich_volley_from_rss_xml(xml_txt: str, cfg: AppConfig, out: list[Fixture], seen_ids: set[str], *, comp_default: str, source_key: str, default_nets: set[str], allow_lvf_yt: bool) -> None:
    if not xml_txt or "<item>" not in xml_txt:
        return
    try:
        root = ET.fromstring(xml_txt.encode("utf-8", errors="ignore"))
    except ET.ParseError:
        return
    ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
    for it in root.findall("./channel/item")[:10]:
        body = html_lib.unescape(it.findtext("c:encoded", namespaces=ns) or it.findtext("description") or "")
        if len(body) < 120:
            continue
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in BeautifulSoup(body, "html.parser").get_text("\n").splitlines() if ln.strip()]
        cur_date: date | None = None
        cur_time: tuple[int, int] | None = None
        for ln in lines:
            d_hit = _parse_it_date_str(ln, cfg.now_local.year)
            t_hit = _parse_it_time_str(ln)
            if d_hit and len(ln) <= 65:
                cur_date = d_hit
                cur_time = t_hit or cur_time
            elif t_hit and len(ln) <= 35:
                cur_time = t_hit
            eff_d = d_hit or cur_date
            eff_t = t_hit or cur_time
            if not eff_d or not eff_t:
                continue
            m_pair = re.search(r"([A-Za-zÀ-ÿ0-9.'’\-\s]{4,48}?)\s+[–—-]\s+([A-Za-zÀ-ÿ0-9.'’\-\s]{4,48}?)(?:\s*\(([^)]+)\)|\s*$)", ln)
            if not m_pair:
                continue
            raw_l, raw_r, tv_br = m_pair.group(1).strip(), m_pair.group(2).strip(), (m_pair.group(3) or "").strip()
            if re.search(r"\b(?:giornata|sabato|domenica|luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|ore)\b", raw_l, re.I):
                continue
            dt_utc = datetime(eff_d.year, eff_d.month, eff_d.day, eff_t[0], eff_t[1], tzinfo=cfg.display_tz).astimezone(timezone.utc)
            if not (cfg.window_start_utc - timedelta(hours=4) <= dt_utc <= cfg.window_end_utc + timedelta(hours=4)):
                continue
            t1, t2 = _clean_it_club_display(raw_l), _clean_it_club_display(raw_r)
            pair = canon_pair(t1, t2, "Pallavolo")
            if not pair:
                continue
            tv_tags = _extract_it_tv_tags(f"{tv_br} {ln}", allow_vbtv=True, allow_lvf_yt=allow_lvf_yt) | set(default_nets)
            d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
            fx_id = f"pallavolo:{d_rome}:{pair[0]}-{pair[1]}"
            matched_prev = next((fx for fx in out if pair in fx.pair_keys and abs((fx.start_utc - dt_utc).total_seconds()) <= 4 * 3600), None)
            if matched_prev is not None:
                matched_prev.us_broadcasts.update(tv_tags)
            elif fx_id not in seen_ids:
                seen_ids.add(fx_id)
                out.append(Fixture(id=fx_id, sport="Pallavolo", competition=comp_default, start_utc=dt_utc, duration_min=125, home=t1, away=t2, source=source_key, pair_keys=[pair], us_broadcasts=tv_tags))


async def fetch_superlega_html(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[Fixture], SourceReport]:
    t0 = time.monotonic()
    out: list[Fixture] = []
    seen_ids: set[str] = set()
    urls = (
        ("https://www.legavolley.it/calendario/", "SuperLega"),
        ("https://www.legavolley.it/calendario/?idCampionato=980", "SuperLega"),
        ("https://www.legavolley.it/coppa-italia/", "Coppa Italia SuperLega"),
    )
    pages_res, rss_xml = await asyncio.gather(
        asyncio.gather(*(client.get_text(u, timeout=10.0, impersonate=True) for u, _ in urls), return_exceptions=True),
        client.get_text("https://www.legavolley.it/feed/", timeout=8.0, impersonate=True),
    )
    for (_u, comp_l), html in zip(urls, pages_res):
        if isinstance(html, str) and len(html) >= 500:
            _parse_legavolley_html(html, cfg, comp_lbl=comp_l, source_key="superlega_ics", id_prefix="sl", default_nets={"VBTV"}, allow_lvf_yt=False, out=out, seen_ids=seen_ids)
    if isinstance(rss_xml, str):
        _enrich_volley_from_rss_xml(rss_xml, cfg, out, seen_ids, comp_default="SuperLega", source_key="superlega_ics", default_nets={"VBTV"}, allow_lvf_yt=False)
    return out, SourceReport(key="superlega_ics", kind="fixture", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


async def fetch_lvf_a1_html(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[Fixture], SourceReport | None]:
    t0 = time.monotonic()
    out: list[Fixture] = []
    seen_ids: set[str] = set()
    seas_yr = cfg.now_local.year if cfg.now_local.month >= 8 else cfg.now_local.year - 1
    urls = (
        "https://www.legavolleyfemminile.it/calendario/",
        f"https://www.legavolleyfemminile.it/calendario/?serie=1&stagione={seas_yr}",
        "https://www.legavolleyfemminile.it/calendario/?serie=1",
    )
    pages_res, rss_xml = await asyncio.gather(
        asyncio.gather(*(client.get_text(u, timeout=10.0, impersonate=True) for u in urls), return_exceptions=True),
        client.get_text("https://www.legavolleyfemminile.it/feed/", timeout=8.0, impersonate=True),
    )
    any_ok = any(isinstance(h, str) and len(h) >= 400 for h in pages_res)
    for html in pages_res:
        if isinstance(html, str) and len(html) >= 400:
            _parse_legavolley_html(html, cfg, comp_lbl="Serie A1 Femminile", source_key="lvf_a1_html", id_prefix="a1f", default_nets={"DAZN IT", "VBTV"}, allow_lvf_yt=True, out=out, seen_ids=seen_ids)
    if isinstance(rss_xml, str):
        _enrich_volley_from_rss_xml(rss_xml, cfg, out, seen_ids, comp_default="Serie A1 Femminile", source_key="lvf_a1_html", default_nets={"DAZN IT", "VBTV"}, allow_lvf_yt=True)
    if not out and any_ok:
        return out, None
    return out, SourceReport(key="lvf_a1_html", kind="fixture", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


def _parse_lba_match_dict(g: dict[str, Any], cfg: AppConfig) -> Fixture | None:
    raw_dt = str(g.get("match_datetime") or g.get("matchDate") or g.get("gameDate") or g.get("utcDate") or g.get("datetime") or g.get("date") or "").strip()
    dt_utc = _parse_iso_dt(raw_dt, cfg.display_tz)
    if not dt_utc:
        d_p, t_p = _parse_it_date_str(raw_dt, cfg.now_local.year), _parse_it_time_str(raw_dt)
        if d_p and t_p:
            dt_utc = datetime(d_p.year, d_p.month, d_p.day, t_p[0], t_p[1], tzinfo=cfg.display_tz).astimezone(timezone.utc)
    if not dt_utc or not (cfg.window_start_utc - timedelta(hours=6) <= dt_utc <= cfg.window_end_utc + timedelta(hours=6)):
        return None
    _t = lambda v: str(v.get("name") or v.get("team_name") or v.get("short_name") or "").strip() if isinstance(v, dict) else str(v or "").strip()
    h_raw = _t(g.get("home_team") or g.get("h_team_name") or g.get("homeTeam") or g.get("home"))
    a_raw = _t(g.get("visitor_team") or g.get("v_team_name") or g.get("awayTeam") or g.get("away"))
    if not h_raw or not a_raw:
        return None
    t1, t2 = _clean_it_club_display(h_raw), _clean_it_club_display(a_raw)
    pair = canon_pair(t1, t2)
    if not pair:
        return None
    venue = str(g.get("plant_name") or g.get("venue") or "").strip()
    b_raw = g.get("broadcasters") or g.get("tv") or g.get("watch") or []
    b_txt = " ".join(str(x.get("name") or x.get("title") or x.get("code") or "") if isinstance(x, dict) else str(x) for x in b_raw) if isinstance(b_raw, list) else str(b_raw)
    d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
    return Fixture(id=f"basket:{d_rome}:{pair[0]}-{pair[1]}", sport="Basket", competition="Serie A SisalClub", start_utc=dt_utc, duration_min=125, home=t1, away=t2, venue=venue, source="lba_italy", pair_keys=[pair], us_broadcasts=_extract_it_tv_tags(b_txt) | {"LBA TV"}, extra_note=f"Impianto: {venue}" if venue else "")


async def fetch_lba_italy(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[Fixture], SourceReport]:
    t0 = time.monotonic()
    out: list[Fixture] = []
    seen_ids: set[str] = set()
    api_headers = {"Accept": "application/json"}
    seas_yr = cfg.now_local.year if cfg.now_local.month >= 8 else cfg.now_local.year - 1
    season_end_yr = seas_yr + 1
    errs: list[str] = []

    lba_cs_url = f"https://www.legabasket.it/api/championships/get-championships?cs_id=1&items=1000&s={season_end_yr}"
    tsdb_url = f"https://www.thesportsdb.com/api/v1/json/3/eventsseason.php?id=4433&s={seas_yr}-{season_end_yr}"
    tsdb_next_url = "https://www.thesportsdb.com/api/v1/json/3/eventsnextleague.php?id=4433"
    sofa_url = "https://api.sofascore.com/api/v1/unique-tournament/262/events/next/0"

    cs_txt, tsdb_txt, tsdb_next_txt, sofa_txt = await asyncio.gather(
        client.get_text(lba_cs_url, timeout=6.0, headers=api_headers),
        client.get_text(tsdb_url, timeout=6.0, headers=api_headers),
        client.get_text(tsdb_next_url, timeout=6.0, headers=api_headers),
        client.get_text(sofa_url, timeout=6.0, impersonate=True),
        return_exceptions=True,
    )

    champ_id = 602 if seas_yr == 2026 else 0
    if isinstance(cs_txt, str) and cs_txt.strip().startswith(("{", "[")):
        try:
            cs_payload = json.loads(cs_txt)
            items = cs_payload.get("data") or cs_payload.get("championships") or [] if isinstance(cs_payload, dict) else cs_payload
            if isinstance(items, dict):
                items = items.get("championships") or items.get("data") or []
            best_score = -1
            for ch in (items if isinstance(items, list) else []):
                if not isinstance(ch, dict):
                    continue
                raw_cid = ch.get("id") or ch.get("championship_id")
                if not str(raw_cid or "").isdigit():
                    continue
                yr_m = str(ch.get("year")) == str(seas_yr) or str(ch.get("season")) == str(season_end_yr)
                sc = (10 if yr_m else 0) + (5 if ch.get("focus_on") else 0) + (3 if str(ch.get("ctype_code") or "").upper() == "RS" else 0)
                if sc > best_score and (yr_m or ch.get("focus_on")):
                    best_score = sc
                    champ_id = int(raw_cid)
        except Exception:
            pass
    elif lba_cs_url in client.last_errors:
        errs.append(f"lba:{client.last_errors[lba_cs_url]}")

    def _extract_lba_matches(raw_json_txt: str) -> tuple[list[dict[str, Any]], int]:
        p = json.loads(raw_json_txt)
        d_obj = p.get("data") if isinstance(p, dict) else None
        if isinstance(d_obj, dict) and isinstance(d_obj.get("matches"), list):
            ms = d_obj["matches"]
        elif isinstance(p, dict) and isinstance(p.get("matches"), list):
            ms = p["matches"]
        elif isinstance(d_obj, list):
            ms = d_obj
        else:
            ms = []
        rnd_num = max((int(g.get("number") or g.get("day_serial")) for g in ms if isinstance(g, dict) and str(g.get("number") or g.get("day_serial") or "").isdigit()), default=0)
        return ms, rnd_num

    if champ_id:
        cal_url = f"https://www.legabasket.it/api/championships/get-championships-calendar-by-id?id={champ_id}"
        cal_txt = await client.get_text(cal_url, timeout=6.0, headers=api_headers)
        if isinstance(cal_txt, str) and cal_txt.strip().startswith("{"):
            try:
                matches, cur_round = _extract_lba_matches(cal_txt)
                for g in matches:
                    fx = _parse_lba_match_dict(g, cfg) if isinstance(g, dict) else None
                    if fx and fx.id not in seen_ids:
                        seen_ids.add(fx.id)
                        out.append(fx)
                if cur_round > 0:
                    next_txt = await client.get_text(f"{cal_url}&d={cur_round + 1}", timeout=5.0, headers=api_headers)
                    if isinstance(next_txt, str) and next_txt.strip().startswith("{"):
                        n_matches, _ = _extract_lba_matches(next_txt)
                        for g in n_matches:
                            fx = _parse_lba_match_dict(g, cfg) if isinstance(g, dict) else None
                            if fx and fx.id not in seen_ids:
                                seen_ids.add(fx.id)
                                out.append(fx)
            except Exception:
                pass
        elif cal_url in client.last_errors:
            errs.append(f"lba_cal:{client.last_errors[cal_url]}")

    if not out:
        for raw_t in (tsdb_next_txt, tsdb_txt):
            if not isinstance(raw_t, str) or not raw_t.strip().startswith("{"):
                continue
            try:
                evs = (json.loads(raw_t) or {}).get("events") or []
            except Exception:
                continue
            for ev in evs:
                if not isinstance(ev, dict):
                    continue
                dt_s = str(ev.get("strTimestamp") or "").strip() or (f"{ev['dateEvent']}T{str(ev.get('strTime') or '18:00:00')[:8]}Z" if ev.get("dateEvent") else "")
                dt_utc = _parse_iso_dt(dt_s, timezone.utc)
                if not dt_utc or not (cfg.window_start_utc - timedelta(hours=6) <= dt_utc <= cfg.window_end_utc + timedelta(hours=6)):
                    continue
                t1, t2 = _clean_it_club_display(str(ev.get("strHomeTeam") or "")), _clean_it_club_display(str(ev.get("strAwayTeam") or ""))
                pair = canon_pair(t1, t2)
                if not pair:
                    continue
                d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                fx_id = f"basket:{d_rome}:{pair[0]}-{pair[1]}"
                if fx_id not in seen_ids:
                    seen_ids.add(fx_id)
                    venue = str(ev.get("strVenue") or "").strip()
                    out.append(Fixture(id=fx_id, sport="Basket", competition="Serie A SisalClub", start_utc=dt_utc, duration_min=125, home=t1, away=t2, venue=venue, source="lba_tsdb", pair_keys=[pair], us_broadcasts={"LBA TV"}, extra_note=f"Impianto: {venue}" if venue else ""))

    if not out and isinstance(sofa_txt, str) and sofa_txt.strip().startswith("{"):
        try:
            for ev in (json.loads(sofa_txt).get("events") or []):
                ts = ev.get("startTimestamp")
                if not ts:
                    continue
                dt_utc = datetime.fromtimestamp(int(ts), tz=timezone.utc)
                if not (cfg.window_start_utc - timedelta(hours=6) <= dt_utc <= cfg.window_end_utc + timedelta(hours=6)):
                    continue
                t1 = _clean_it_club_display(str((ev.get("homeTeam") or {}).get("name") or ""))
                t2 = _clean_it_club_display(str((ev.get("awayTeam") or {}).get("name") or ""))
                pair = canon_pair(t1, t2)
                if not pair:
                    continue
                d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                fx_id = f"basket:{d_rome}:{pair[0]}-{pair[1]}"
                if fx_id not in seen_ids:
                    seen_ids.add(fx_id)
                    out.append(Fixture(id=fx_id, sport="Basket", competition="Serie A SisalClub", start_utc=dt_utc, duration_min=125, home=t1, away=t2, source="lba_sofascore", pair_keys=[pair], us_broadcasts={"LBA TV"}))
        except Exception:
            pass

    return out, SourceReport(key="lba_italy", kind="fixture", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error="; ".join(errs) if (not out and errs) else "")


async def fetch_epcr_rugby_bbc(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[Fixture], SourceReport | None]:
    t0 = time.monotonic()
    out: list[Fixture] = []
    errs: list[str] = []
    any_ok = False
    for url, comp_lbl in (
        ("https://www.bbc.com/sport/rugby-union/european-champions-cup/scores-fixtures", "Champions Cup"),
        ("https://www.bbc.com/sport/rugby-union/european-challenge-cup/scores-fixtures", "Challenge Cup"),
    ):
        html = await client.get_text(url, timeout=9.0, headers={"Accept-Language": "en-GB,en;q=0.9"}, impersonate=True)
        if not html:
            if url in client.last_errors:
                errs.append(client.last_errors[url])
            continue
        any_ok = True
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in BeautifulSoup(html, "html.parser").get_text("\n").splitlines() if ln.strip()]
        cur_d: date | None = None
        for i, ln in enumerate(lines):
            md = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sep|october|oct|november|nov|december|dec)(?:\s+(202\d))?\b", ln.lower())
            if md and len(ln) < 42:
                m_num = MESI_EN[md.group(2)]
                cur_d = date(int(md.group(3)) if md.group(3) else (cfg.now_local.year + (1 if cfg.now_local.month == 12 and m_num == 1 else 0)), m_num, int(md.group(1)))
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
                        out.append(Fixture(id=f"rugby:{d_rome}:{pair[0]}-{pair[1]}", sport="Rugby", competition=comp_lbl, start_utc=dt_utc, duration_min=115, home=translate_team_it(t1), away=translate_team_it(t2), source="bbc_epcr", pair_keys=[pair]))
    if not out and any_ok:
        return out, None
    return out, SourceReport(key="bbc_epcr", kind="fixture", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=errs[0] if not out and errs else "")


async def fetch_all_calendars(client: AsyncHttpClient, cfg: AppConfig) -> tuple[list[Fixture], list[CalendarSlot], list[SourceReport]]:
    static_slots = build_verified_static_slots(cfg)
    wjc_fx = build_world_juniors_fixtures(cfg)
    sp_fx = build_spengler_cup_fixtures(cfg)
    sks_fx = build_six_kings_slam_fixtures(cfg)
    uc_fx = build_united_cup_fixtures(cfg)
    cu_fx = build_curling_wc_fixtures(cfg)
    vc_fx = build_verified_volley_cups_fixtures(cfg)
    (bio_slots, bio_rep), (fis_slots, fis_rep), (fisi_slots, fisi_rep), (sl_fx, sl_rep), (lvf_fx, lvf_rep), (lba_fx, lba_rep), (epcr_fx, epcr_rep) = await asyncio.gather(
        fetch_biathlon_ics(client, cfg), fetch_fis_official(client, cfg), fetch_fisi_db(client, cfg),
        fetch_superlega_html(client, cfg), fetch_lvf_a1_html(client, cfg), fetch_lba_italy(client, cfg), fetch_epcr_rugby_bbc(client, cfg),
    )
    volley_fx = vc_fx + sl_fx + lvf_fx
    covered_winter = {(sl.sport, sl.subdisc, sl.date_local) for sl in static_slots if sl.source == "verified_winter" and not sl.is_rest_day}
    fis_filtered = [sl for sl in fis_slots if (sl.sport, sl.subdisc, sl.date_local) not in covered_winter]
    covered_fis = covered_winter | {(sl.sport, sl.subdisc, sl.date_local) for sl in fis_filtered}
    fisi_filtered = [sl for sl in fisi_slots if (sl.sport, sl.subdisc, sl.date_local) not in covered_fis]

    reps: list[SourceReport] = [
        SourceReport(key="verified_calendars", kind="fixture", raw_items=len(static_slots) + len(sp_fx) + len(vc_fx) + len(uc_fx) + len(cu_fx)),
        bio_rep, fis_rep, fisi_rep, sl_rep, lba_rep,
    ]
    if wjc_fx:
        reps.append(SourceReport(key="iihf_u20", kind="fixture", raw_items=len(wjc_fx)))
    if sks_fx:
        reps.append(SourceReport(key="six_kings_slam", kind="fixture", raw_items=len(sks_fx)))
    for opt_rep in (lvf_rep, epcr_rep):
        if opt_rep is not None:
            reps.append(opt_rep)

    return (
        wjc_fx + sp_fx + sks_fx + uc_fx + cu_fx + volley_fx + lba_fx + epcr_fx,
        static_slots + bio_slots + fis_filtered + fisi_filtered,
        reps,
    )
